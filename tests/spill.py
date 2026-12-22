"""Test pending-record rollover, error handling and deterministic output."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

binary=Path(sys.argv[1]).resolve()
def invoke(*args,data=None,code=0,**opts):
    result=subprocess.run([binary,*args],capture_output=True,input=data,timeout=60,**opts)
    assert result.returncode==code,(args,result.returncode,result.stderr[:300])
    return result

with tempfile.TemporaryDirectory() as tmp:
    base=Path(tmp)
    src=base/'data.xml'
    out=base/'result.jsonl'
    spool=base/'spool'
    spool.mkdir()
    tempvar={**os.environ,'TMPDIR':str(spool),'TMP':str(spool),'TEMP':str(spool)}
    # Records include empty and multiline messages, escaped text and late overrides.
    rows=[]
    for i in range(10000):
        status='SKIP' if i%20==0 else 'PASS'
        msg='' if i%5==0 else ('é&lt;&amp;\\' + 'z'*140 + '\nend')
        rows.append(f'<test id="t{i}" name="C{i}"><status status="{status}" elapsed="0.12">{msg}</status></test>')
    doc=('<robot generator="Robot 7.5" schemaversion="5"><suite name="S">'+''.join(rows)+
         '<kw type="TEARDOWN"><status status="FAIL">late</status></kw><status status="FAIL"/></suite>'+
         '<statistics><total><stat pass="0" fail="9500" skip="500"/></total></statistics></robot>').encode()
    src.write_bytes(doc)
    expected=invoke('export','--memory-only',src).stdout
    assert len(expected.splitlines())==10000
    assert json.loads(expected.splitlines()[1])['message'].endswith('Also parent suite teardown failed:\nlate')
    assert json.loads(expected.splitlines()[0])['status']=='SKIP'
    assert invoke('export',src,env=tempvar).stdout==expected
    assert invoke('export','--jobs','3',src,src,src,env=tempvar).stdout==expected*3
    assert invoke('export','-',data=doc,env=tempvar).stdout==invoke('export','--memory-only','-',data=doc).stdout
    for cmd in ['summary','failures','html','history','compare','flaky']:
        assert invoke(cmd,src,src,env=tempvar).stdout==invoke(cmd,'--memory-only',src,src).stdout
    for damaged in [doc[:-15],doc.replace(b'9500',b'8500'),doc.replace(b'</robot>',b'<errors><msg level="ERROR">late</msg></errors></robot>')]:
        assert not invoke('export','-',data=damaged,env=tempvar,code=2).stdout
    assert not list(spool.iterdir())
    if sys.platform.startswith('linux'):
        import resource
        import signal
        bad_env={**tempvar,'TMPDIR':str(base/'missing')}
        assert invoke('export',src,env=bad_env,code=2).stdout==b''
        assert invoke('export','--memory-only',src,env=bad_env).stdout==expected
        invoke('summary',src,env=bad_env)
        def small_files():
            signal.signal(signal.SIGXFSZ,signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE,(1200000,1200000))
        result=invoke('export',src,'-o',out,preexec_fn=small_files,env=tempvar,code=2)
        assert not out.exists() and not list(spool.iterdir()) and b'panicked' not in result.stderr
        with open('/dev/full','wb') as full:
            r=subprocess.run([binary,'export','--jobs','4',*[src]*4],stdout=full,stderr=subprocess.PIPE,timeout=30,env=tempvar)
            assert r.returncode==2 and b'panicked' not in r.stderr and not list(spool.iterdir())
print('Spill and memory-only outputs matched, late errors rejected, temporary cleanup checked')
