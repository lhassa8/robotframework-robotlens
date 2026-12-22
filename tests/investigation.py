"""End-to-end grouping, trace, comparison and publication invariants."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from xml.sax.saxutils import escape

exe=Path(sys.argv[1]).resolve()
root=Path(__file__).resolve().parents[1]
def run(*args,code=0,data=None):
    p=subprocess.run([exe,'analyze',*args],input=data,capture_output=True,timeout=30)
    assert p.returncode==code,(args,p.returncode,p.stderr[:300])
    if code==2:assert p.stderr
    return p.stdout

def records(*args,**kw):
    header,*rows=map(json.loads,run('--json',*args,**kw).splitlines())
    groups=[r for r in rows if r['type']=='group']
    cases=[r['case'] for r in rows if r['type']=='case']
    assert header['groups']==len(groups)
    assert sum(g['size'] for g in groups)==header['fail']
    assert sum(1 for r in rows if r.get('group'))==header['fail']
    return header,groups,{c['name']:c for c in cases}

def kw(name,body='',state='FAIL',kind='KEYWORD'):
    return f'<kw name="{name}" type="{kind}">{body}<status status="{state}"/></kw>'

def test(name,message='',status='FAIL',body=''):
    return f'<test name="{name}" id="{name}">{body}<status status="{status}">{escape(message)}</status></test>'

def xml(body,state='FAIL'):
    return f'<robot schemaversion="5" generator="Robot 7.5.1"><suite name="S">{body}<status status="{state}"/></suite></robot>'.encode()

with tempfile.TemporaryDirectory() as d:
    d=Path(d)
    before=d/'before.xml'
    after=d/'after.xml'
    before.write_bytes(xml(test('Payment','Card declined')+test('Keyword','Timeout',body=kw('Wait'))+
        test('Skip','','PASS')+test('Recovery','error')+test('Gone','','PASS')+
        test('Again','','SKIP')+test('Busy','','SKIP')+test('Known','HTTP 403 request_id=12')+
        test('New failure','','PASS')))
    after.write_bytes(xml(test('Payment','HTTP 503')+test('Keyword','Timeout',body=kw('Read'))+
        test('Skip','maintenance','SKIP')+test('Recovery','','PASS')+test('Added','','PASS')+
        test('Again','','PASS')+test('Busy','error')+test('Known','HTTP 403 request_id=34')+
        test('New failure','HTTP 503')))
    h,g,c=records(before,after,'--fail-on-failure',code=1)
    assert h['changes']==dict(regression=1,changed_failure=2,unchanged=1,now_skipped=1,recovered=1,
                              now_passing=1,now_failing=1,added=1,removed=1)
    assert c['Payment']['before']['message']=='Card declined' and c['Keyword']['change']=='changed_failure'
    assert c['Gone']['after'] is None and c['Added']['before'] is None
    assert g[0]['attention']==g[0]['size']==2 and g[0]['pattern']=='HTTP 503'
    assert records(before,after,'--exact')[2]['Known']['change']=='changed_failure'
    text=run(before,after)
    assert b'Card declined' in text and b'HTTP 503' in text and b'Wait' in text and b'Other changes' in text
    assert run(before,'-','--json',data=after.read_bytes())==run(before,'-','--json','--memory-only',data=after.read_bytes())
    assert records(before,'-',data=xml(test('Recovery','','PASS'),'PASS'))[0]['fail']==0
    assert run('--html',before,after).startswith(b'<!doctype html>')
    for args in [[],[before]*3,['--jobs','2',before],['--html','--json',before],
                 ['--max-tests','1',after],['--max-bytes','20',after],['--max-spool-bytes','1',after]]:
        run(*args,code=2)
    for bad in [b'<robot>',xml(test('x')*2),after.read_bytes()[:-10],after.read_bytes().replace(
            b'</robot>',b'<errors><msg level="ERROR">bad</msg></errors></robot>')]:
        assert run(before,'-','--json',code=2,data=bad)==b''
    dest=d/'file.html'
    run('--html',after,'-o',dest,'--max-output-bytes','200',code=2)
    assert not dest.exists() and not list(d.glob('.robotlens-*'))
    run('--html',after,'-o',dest)
    saved=dest.read_bytes()
    run(before,'-o',dest,code=2)
    assert saved==dest.read_bytes()
    handled=kw('Handled',kw('Ignore'),'PASS')
    chain=kw('Outer',handled+kw('Inner'))
    fixture=kw('Cleanup',kw('Close'),kind='TEARDOWN')
    body=test('a','failure',body=chain)+test('b','',status='PASS',body=handled)+fixture
    _,_,c=records('-',data=xml(body))
    assert c['a']['after']['trace']==[dict(phase='Test body',keywords=['Outer','Inner']),
                                    dict(phase='Suite teardown',keywords=['Cleanup','Close'])]
    assert len(c['b']['after']['trace'])==1
    _,_,c=records('-',data=xml(test('setup','oops',body=kw('init',kind='SETUP')+fixture)))
    assert [t['phase'] for t in c['setup']['after']['trace']]==['Test setup','Test teardown']
    assert records('-',data=xml(test('No evidence')+test('Other')))[0]['groups']==2
    messages=['HTTP 503 request_id=123','HTTP 503 request_id=999','HTTP 503 request_id=<id>',
              'HTTP 404 request_id=123','HTTP 503 request_id=xyz','Expected 10','Expected 11']
    body=''.join(test(str(i),s) for i,s in enumerate(messages))
    assert records('-',data=xml(body))[0]['groups']==6
    assert records('--exact','-',data=xml(body))[0]['groups']==7
    assert records('-',data=xml(test('a','bad',body=kw('A'))+test('b','bad',body=kw('B'))))[0]['groups']==2
    many=xml(''.join(test(str(i),str(i)) for i in range(22)))
    assert b'12 more groups' in run('-',data=many)
    assert b'more changes' in run('-',after,data=many)
    # Cross the spill threshold. No trace may drift to a neighboring test.
    big=xml(''.join(test(str(i),'x'*2048,body=kw(str(i))) for i in range(600)))
    h,_,c=records('-',data=big)
    assert h['groups']==600 and all(x['after']['trace'][0]['keywords']==[k] for k,x in c.items())
    assert run('--json','-',data=big)==run('--memory-only','--json','-',data=big)
    # A real Robot run with nested keywords, a handled failure and a separate failure.
    suite=d/'caught.robot'
    suite.write_text('''*** Test Cases ***
Caught
    TRY
        Fail    expected
    EXCEPT
        No Operation
    END
    Verify
*** Keywords ***
Verify
    Fail    unexpected
''',encoding='utf8')
    assert subprocess.run([sys.executable,'-m','robot','--console','none','--report','NONE','--log','NONE',
                           '--output',str(after),str(suite)],timeout=30).returncode==1
    assert records(after)[2]['Caught']['after']['trace']==[dict(phase='Test body',keywords=['Verify','BuiltIn.Fail'])]
    folder=d/'demo'
    subprocess.run([sys.executable,root/'scripts/investigation_demo.py',folder],check=True,timeout=120)
    args=[folder/'before.xml',folder/'current.xml']
    h,g,c=records('--strict',*args)
    assert h['total']==300 and h['fail']==187 and h['changes']==dict(regression=150,changed_failure=21,recovered=9,unchanged=120)
    assert [a['size'] for a in g]==[143,21,7,14,2]
    assert g[0]['trace'][0]['keywords']==['Create session','Verify response','BuiltIn.Fail']
    assert len(c)==196 and records(*args,'--exact')[0]['groups']==187
    assert b'140 more tests' in run(*args)
print('Investigation contracts, typed changes, grouping, staged outputs, spill, keyword paths and 187-failure demo passed')
