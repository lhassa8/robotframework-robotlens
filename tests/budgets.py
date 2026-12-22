"""Exact byte boundaries, destination safety, short writes and parser limits."""
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import time

exe = Path(sys.argv[1]).resolve()
flags = ['--max-field-bytes','--max-event-bytes','--max-spool-bytes','--max-output-bytes']
field, event, spool, output = flags
calls = 0

def run(*args, data=b'', code=0, reason=None, **kwargs):
    global calls
    calls += 1
    p = subprocess.run([exe,*map(str,args)],input=data,capture_output=True,timeout=20,**kwargs)
    assert p.returncode == code and b'panicked' not in p.stderr, (args,p.returncode,p.stderr[:300])
    if reason:
        assert reason.encode() in p.stderr, (args,p.stderr)
    return p.stdout

def document(text,extra=''):
    return ('<robot schemaversion="5"><suite name="S"><test name="é" id="t">'+extra+
            '<status status="FAIL">'+text+'</status></test><status status="FAIL"/></suite></robot>').encode()

doc = document('é&amp;<!--split--><![CDATA[abc]]>&#13;')
# 2 + 5 + 3 + 5 raw bytes, seven decoded bytes.
for cmd in ['summary','export','failures','html','analyze']:
    run(cmd,field,15,'-',data=doc)
    run(cmd,field,14,'-',data=doc,code=2,reason=field)
    attr = document('', '<kw><msg key="ééé&amp;"/></kw>')
    run(cmd,field,11,'-',data=attr)
    run(cmd,field,10,'-',data=attr,code=2,reason=field)

assert json.loads(run('export','-',data=doc))['message']=='é&abc\r'
size = 5*struct.calcsize('P') + 8 + 1 + 2 + 4 + 7
for opt in [[],['--memory-only']]:
    run('export',*opt,spool,size,'-',data=doc)
    run('export',*opt,spool,size-1,'-',data=doc,code=2,reason=spool)
run('summary',spool,1,'-',data=doc)
for flag in flags:
    for n in [0,-1,'NaN',2**80]:
        run('summary',flag,n,'-',data=doc,code=2)
    run('summary',flag,1,flag,2,'-',data=doc,code=2)
    run('summary','-',flag,code=2)

for n in [100,65535,65536,65537]:
    data = document('x'*n)
    run('summary',event,n,'--max-bytes',len(data),'-',data=data)
    run('summary',event,n-1,'-',data=data,code=2,reason=event)
    run('summary',event,n,'--max-bytes',len(data)-1,'-',data=data,code=2,reason='--max-bytes')
for fragment in [b'<!--', b'<?pi ', b'<element id="', b'<![CDATA[', b'&', b'']:
    run('summary',event,4096,'-',data=b'<robot schemaversion="5">'+fragment+b'a'*100000,code=2,reason=event)
for malformed in [b'&unknown;',b'&#0;',b'&#xD800;',b'&amp',b'\xff']:
    run('export','-',data=document('MARK').replace(b'MARK',malformed),code=2)
for extra in [b'&amp;', b'&#13;', b'&bogus;']:
    run('summary','-',data=doc+extra,code=2)

with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    target = base/'report'
    runs = sorted(Path('examples/history').glob('*.xml'))
    for opts in [['summary'],['export'],['failures'],['compare'],['html'],['flaky','--json'],
                 ['analyze'],['analyze','--json'],['analyze','--html'],['history'],['history','--html'],['history','--json']]:
        args = opts + (runs[:2] if opts[0] in ('compare','analyze') else ['--jobs',3,*runs])
        expected = run(*args)
        assert len(expected)>1
        assert run(*args,output,len(expected)) == expected
        for limit in [1,len(expected)-1]:
            partial = run(*args,output,limit,code=2,reason=output)
            assert len(partial)<=limit and expected.startswith(partial)
            run(*args,output,limit,'-o',target,code=2,reason=output)
            assert not list(base.iterdir())
    # Larger than the output buffer and both bounded worker channels.
    big = base/'big.xml'
    big.write_bytes(document('a'*1500000))
    run('export','--jobs',4,*([big]*4),output,200000,'-o',target,code=2,reason=output)
    assert list(base.iterdir()) == [big]
    if sys.platform.startswith('linux'):
        import resource
        import signal
        def file_cap():
            signal.signal(signal.SIGXFSZ,signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE,(4096,4096))
        run('export','--memory-only',big,'-o',target,preexec_fn=file_cap,code=2)
        assert list(base.iterdir()) == [big]
        def address_cap():
            resource.setrlimit(resource.RLIMIT_AS,(24<<20,24<<20))
        longfile = base/'long.xml'
        with longfile.open('wb') as f:
            f.write(b'<robot schemaversion="5"><!--')
            for _ in range(48):
                f.write(b'x'*(1<<20))
        run('summary',event,65536,longfile,code=2,reason=event,preexec_fn=address_cap)
        longfile.unlink()
        p = subprocess.run([os.fsencode(exe),b'summary',b'\xff'],capture_output=True,timeout=10)
        assert p.returncode==2 and b'panicked' not in p.stderr
    if os.name=='posix':
        target.symlink_to(base/'absent')
        run('summary',big,'-o',target,code=2)
        assert target.is_symlink() and not (base/'absent').exists()
        target.unlink()
        # Keep both writers waiting on stdin until both have staged their files.
        children = [subprocess.Popen([exe,'summary','-','-o',target],stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,umask=0) for _ in range(2)]
        try:
            for _ in range(400):
                staged = list(base.glob('.robotlens-*'))
                if len(staged)==2:
                    break
                time.sleep(.01)
            assert len(staged)==2 and not target.exists()
            assert all(p.stat().st_mode & 0o777 == 0o600 for p in staged)
            for child in children:
                child.communicate(doc,timeout=10)
            assert [p.returncode for p in children]==[0,2]
            assert target.read_bytes()==run('summary','-',data=doc)
            assert target.stat().st_mode & 0o777 == 0o600
            assert not list(base.glob('.robotlens-*'))
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
                    child.wait()
print('Resource limits and staged output checks passed,',calls,'CLI calls plus platform-specific checks')
