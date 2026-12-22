"""End-to-end investigation advisor, history and unverified evidence."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

exe = Path(sys.argv[1]).resolve()

def run(*args, code=0, stdin=None):
    p=subprocess.run([exe,*args],capture_output=True,input=stdin,timeout=30)
    assert p.returncode==code,(args,p.returncode,p.stderr[:300])
    if code==2:
        assert p.stderr and not p.stdout
    return p.stdout

def kw(name='Work',cost=1,body='',status='PASS'):
    return f'<kw name="{name}">{body}<status elapsed="{cost}" status="{status}"/></kw>'

def report(body,name='Case',msg='',extra='',generator='Robot 7.5'):
    status='FAIL' if msg else 'PASS'
    return (f'<robot generator="{generator}" schemaversion="5"><suite name="Suite" id="s1">'
            f'<test name="{name}" id="s1-t1">{body}<status status="{status}">{msg}</status></test>'
            f'{extra}<status status="{status}"/></suite></robot>').encode()

def data(*files,stdin=None,code=0):
    return json.loads(run('advise','--json',*files,stdin=stdin,code=code))

def find(r,kind):
    return next(v for v in r['findings'] if v['kind']==kind)

with tempfile.TemporaryDirectory() as d:
    root=Path(d)
    files=[]
    for n,x in enumerate([1,1.01,.98,1.04,3,6]):
        f=root/str(n)
        f.write_bytes(report(kw(cost=x)))
        files.append(f)
    a,b,c,noise,slow,slower=files
    assert not data(a,b,c,noise)['findings']
    assert not data(a,slow,slower,noise)['findings']
    m=find(data(a,b,c,slow),'possible regression')['metrics']
    assert m['median_us']==1_000_000 and m['delta_us']==2_000_000 and m['calls_us']==0
    assert find(data(a,slow),'increase')
    assert find(data(slow,a),'decrease')
    hist=data(a,b,c,'-',stdin=report(kw()*4))
    m=find(hist,'possible regression')['metrics']
    assert m['calls_us']==3_000_000 and m['average_us']==0
    for change in [dict(name='Other'),dict(generator='Rebot 7.5'),dict(msg='Failure')]:
        r=data(a,b,c,'-',stdin=report(kw(cost=9),**change))
        assert r['warnings'] and find(r,'increase')
    partial=data(a,b,c,'-',stdin=report(kw(cost=5)+'<kw/>'))
    assert find(partial,'increase') and partial['omitted']==1
    changed=data(a,'-',stdin=report(kw('Other')))
    assert find(changed,'newly measured') and find(changed,'no longer measured')
    assert not data(a)['findings']
    mixed=root/'mixed'
    mixed.write_bytes(report(kw('Other')))
    assert find(data(a,b,mixed,slower),'intermittent')
    src=root/'src'
    src.mkdir()
    script=src/'shared.resource'
    script.write_text('*** Keywords ***\nShared work\n    Sleep    1s\n',encoding='utf8')
    nested=report(kw('shared.Shared_work',3,kw('BuiltIn.Sleep')*3))
    r=data('--source',src,'-',stdin=nested)
    wait=find(r,'fixed wait')
    assert wait['metrics']==dict(calls=3,self_us=3000000,tests=1,examples=['Case'])
    assert wait['evidence'].endswith('1 test containing calls')
    assert wait['source']=='shared.resource:3'
    assert b'shared.resource:3' in run('analyze','--source',src,'-',stdin=nested)
    assert b'shared.resource:3' in run('analyze','--source',src,'--html','-',stdin=nested)
    other=src/'copy.robot'
    other.write_bytes(script.read_bytes())
    assert find(data('--source',src,'-',stdin=nested),'fixed wait')['source'] is None
    other.unlink()
    if sys.platform!='win32':
        other.symlink_to(script)
        assert find(data('--source',src,'-',stdin=nested),'fixed wait')['source']=='shared.resource:3'
        run('advise','--source',other,a,code=2)
    assert not data('-',stdin=report(kw('BuiltIn.Sleep',.1)))['findings']
    deep=kw('x.Close',1,kw('x.Close',1,kw('x.Close',1,status='FAIL'),'FAIL'),'FAIL')
    xml=report('',extra=deep.replace('<kw ','<kw type="TEARDOWN" ',1)).replace(
        b'<status status="PASS"/></suite>',b'<status status="FAIL"/></suite>')
    r=data('--fail-on-failure','-',stdin=xml,code=1)
    assert find(r,'recursion') and find(r,'Suite teardown')['metrics']['direct_pass']==1
    for msg,kind in [('SessionNotCreatedException','browser session'),('no module named missing','dependency'),
                     ('Connection refused','connection'),('No such element','locator'),
                     ('Execution terminated by signal','interrupted')]:
        assert find(data('-',stdin=report(kw(status='FAIL'),msg=msg)),kind)
    dup=root/'dup'
    dup.write_bytes(report(kw(),extra='<test name="Case" id="s1-t2"><status status="PASS"/></test>'))
    assert data(dup,dup)['warnings']
    assert b'Ambiguous test names' in run('analyze','--html',dup,dup)
    run('analyze','--json',dup,dup,code=2)
    out=root/'advice'
    run('advise','-o',out,'--max-output-bytes','8',a,code=2)
    assert not out.exists()
    run('advise','-o',out,a)
    run('advise','-o',out,a,code=2)
    for flags in [('--source',),('--source',src,'--source',src,a),('--source',a,b),('--html','--json',a),
                  ('--jobs','2',a),tuple([a]*32)]:
        run('advise',*flags,code=2)
    run('analyze','--source',src,'--json',a,code=2)
    raw=report('',msg='Broken').replace(b'</robot>',b'<errors><msg level="ERROR">Missing module</msg><msg level="FATAL">Stopped</msg></errors></robot>')
    for cmd in ['summary','analyze','advise','profile']:
        run(cmd,'-',stdin=raw,code=2)
    diag=json.loads(run('diagnose','--json','-',stdin=raw,code=1))
    assert not diag['authoritative'] and diag['completed_records']==diag['direct_failures']==1
    assert diag['errors']==['Missing module','Stopped']
    assert b'UNVERIFIED' in run('diagnose','-',stdin=raw,code=1)
    truncated=raw.split(b'</suite>')[0]
    diag=json.loads(run('diagnose','--json','-',stdin=truncated,code=1))
    assert diag['completed_records']==1 and diag['stop']
    run('diagnose','--max-bytes','2','-',stdin=raw,code=2)
    run('diagnose',root/'absent',code=2)
    run('diagnose','--fail-on-failure',a,code=2)
    run('diagnose',a,b,code=2)
    run('diagnose','examples/output.xml',code=1)
    xml=report(kw('BuiltIn.Sleep'),name='&lt;/script&gt;&lt;img src=x&gt;')
    html=run('advise','--html','-',stdin=xml)
    assert b'<img src=x>' not in html and b'\\u003c/script>' in html
print('Advisor findings, caller lookup, history, duplicate fallback, diagnostics and output safety passed')

dry=report('',extra='<kw name="cleanup" type="TEARDOWN"><status status="NOT RUN"/></kw>')
run('summary','-',stdin=dry,code=2)
diag=json.loads(run('diagnose','--json','-',stdin=dry,code=1))
assert diag['unexecuted_teardowns']==1 and diag['completed_records']==1
assert b'unexecuted' in run('diagnose','-',stdin=dry,code=1)
for flag in ['--max-bytes','--max-depth','--max-event-bytes','--max-field-bytes']:
    run('diagnose',flag,'2','-',stdin=dry,code=2)
for bad in [b'<robot>',b'<robot schemaversion="0"/>',b'<!DOCTYPE x><x/>',b'\xff']:
    assert json.loads(run('diagnose','--json','-',stdin=bad,code=1))['stop']
for marker in [b'</suite>',b'</test>']:
    run('advise','-',stdin=report('').replace(marker,b'<status status="PASS"/>'+marker),code=2)
startup=data('-',stdin=report(kw('SeleniumLibrary.Open Browser',2)*3))
assert find(startup,'session startup')['metrics']['self_us']==6000000
assert not data('-',stdin=report(kw('SeleniumLibrary.Open Browser',6)))['findings']
