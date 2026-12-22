"""Verify attribution, missing measurements, matching and atomic publication."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

exe = Path(sys.argv[1]).resolve()

def run(*args, data=None, code=0):
    p = subprocess.run([exe, 'profile', *args], input=data, capture_output=True, timeout=20)
    assert p.returncode == code, (args, p.returncode, p.stderr)
    if code == 2:
        assert p.stderr and not p.stdout
    return p.stdout

def doc(body, state='PASS', setup=''):
    return (f'<robot schemaversion="5"><suite name="Root" id="s1">{setup}'
            f'<test id="t" name="First">{body}<status status="{state}"/></test>'
            f'<status status="{state}"/></suite></robot>').encode()

def call(name, duration, children='', state='PASS'):
    return (f'<kw name="{name}" owner="BuiltIn">{children}'
            f'<status status="{state}" elapsed="{duration}"/></kw>')

def read(data):
    return json.loads(run('--json','-',data=data))

nested = '<for><iter>'+call('Sleep','.25')+'<status status="PASS" elapsed="8"/></iter></for>'
setup = ('<kw name="Start" library="A" type="SETUP"><status status="PASS" '
         'starttime="20240229 23:59:59.950" endtime="20240301 00:00:00.100"/></kw>')
current = doc(call('Loop',1,nested+call('X',1,state='NOT RUN'))+call('Sleep','.5'),setup=setup)
current = current.replace(
    b'</test>', b'</test><test name="Last" id="u">'+call('Sleep','.6').encode()+b'<status status="PASS"/></test>')
r = read(current)
assert r['total_us']==2250000 and r['omitted']==0 and r['before_us'] is None,r
sleep,loop,start = r['keywords']
assert sleep['current']==dict(calls=3,self_us=1350000,max_us=600000,example='Last')
assert loop['current']['self_us']==750000
assert start['name']=='A.Start' and start['current']['example']=='Root'
assert start['current']['self_us']==150000
bad = call('Outer',5,call('Inner',1,call('Large',2)))+call('Bad',-1)+call('NaN','NaN')
bad += '<kw/><kw><status status="PASS" starttime="20230229 00:00:00" endtime="20230301 00:00:00"/></kw>'
r = read(doc(bad))
assert r['omitted']==6 and r['total_us']==2000000,r
assert read(doc(call('zero',0)))['keywords'][0]['current']['calls']==1
run('-',data=doc('<kw><status/><status/></kw>'),code=2)
run('-',data=doc(call('a',9e9)+call('b',9e9)),code=2)
run('-',data=current+b'<',code=2)
run('-','-',data=current,code=2)
run('--html','-',data=current,code=2)
run('--jobs','2','-',data=current,code=2)
with tempfile.TemporaryDirectory() as tmp:
    before = Path(tmp)/'before.xml'
    before.write_bytes(doc(call('Sleep',2)+call('Old',1),'FAIL'))
    args = ('--fail-on-failure',before,'-')
    text = run(*args,data=current)
    assert b'-0.650s vs baseline' in text and b'condition-based' in text
    r = json.loads(run('--json',*args,data=current))
    assert r['before_us']==3000000 and r['before_omitted']==0
    assert [k['delta_us'] for k in r['keywords']]==[-650000,None,None,None]
    assert r['keywords'][-1]['current'] is None and r['keywords'][1]['before'] is None
    out = Path(tmp)/'report'
    run('-o',out,*args,data=current+b'<',code=2)
    assert not out.exists()
    run('-o',out,'--fail-on-failure',before,code=1)
    saved = out.read_bytes()
    assert b'Old' in saved
    run('-o',out,'-',data=current,code=2)
    assert out.read_bytes()==saved
    run(before,before,before,code=2)
print('Keyword timing, legacy dates, partial data, comparison and publication passed')
