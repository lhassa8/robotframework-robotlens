"""Exercise failure paths and corrected outcomes in all eight commands."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

exe = Path(sys.argv[1]).resolve()
def run(*args, code=0, data=None):
    p = subprocess.run([exe, *args],input=data,capture_output=True,timeout=10)
    assert p.returncode == code, (args, p.returncode, p.stdout[:120], p.stderr[:200])
    if code == 2:
        assert p.stderr and b'panicked' not in p.stderr
    return p

test = '<test name="Check" id="s1-t1"><status status="PASS" elapsed="1.5"/></test>'
suite = '<suite id="s1" name="Demo">'+test+'<status status="PASS"/></suite>'
stats = '<statistics><total><stat pass="1" fail="0" skip="0"/></total><suite><stat id="s1" pass="1" fail="0" skip="0"/></suite></statistics>'
def wrap(body):
    return '<robot generator="Robot 7.5" schemaversion="5">'+body+'</robot>'
good = wrap(suite+stats)
td = '<kw name="Fail" type="TEARDOWN"><status status="FAIL">late</status></kw>'
late = wrap(suite.replace('</test>', '</test>'+td).replace('status="PASS"/></suite>', 'status="FAIL"/></suite>')+stats.replace('pass="1" fail="0"','pass="0" fail="1"'))
diag = '<errors><msg level="ERROR">Library &lt;missing&gt;</msg></errors>'
broken = wrap(suite.replace('status="PASS"/></suite>', 'status="FAIL"/></suite>'))
bad = [
    broken, good.replace('PASS','FAIL',1), good.replace('elapsed="1.5"', 'elapsed="NaN"'),
    good.replace('1.5','-0.1'),good.replace('1.5','inf'),good.replace('PASS','UNKNOWN'),
    good.replace('PASS','PASS" status="FAIL',1),good.replace('5">','9">'),
    good.replace('skip="0"','skip="1"',1),good.replace('id="s1" pass','id="s9" pass'),
    good.replace('id="s1" pass="1"','id="s1" pass="0"'),good.replace('</test>',''),
    good.replace('</suite>','<status status="PASS"/></suite>'),
    good.replace('</test>','<status status="FAIL"/></test>'),
    wrap('<suite name="X"/>'),wrap(suite+suite),wrap(suite+'<statistics/>'),
    good+good, good+'oops', '<!DOCTYPE robot>'+good, '<?xml version="1.0" encoding="UTF-16"?>'+good,
    wrap(suite+diag),wrap(suite+diag.replace('ERROR','FATAL')),wrap(suite+'<errors>invalid</errors>'),
    late.replace('Robot 7.5','Unidentified'),late.replace('<status status="FAIL">late</status>',''),
    good.replace('Check','&unknown;'),good.replace('</test>','<kw/></test>'),
    wrap(suite+'<errors><msg>missing level</msg></errors>'),'<robot schemaversion="5">'+'<suite name="a">'*513,
]
for n,xml in enumerate(bad):
    for command in ['summary','export','analyze']:
        p=run(command,'-',data=xml.encode(),code=2)
        assert not p.stdout, (n,p.stdout)
for i in range(len(good)):
    run('summary','-',data=good[:i].encode(),code=2)
warn=wrap(suite+diag.replace('ERROR','WARN'))
assert json.loads(run('summary','--json','-',data=warn.encode()).stdout)['pass']==1
with tempfile.TemporaryDirectory() as temp:
    folder = Path(temp)
    a,b,out = [folder/name for name in ('a.xml','b.xml','out.txt')]
    a.write_text(good)
    commands=[['summary'],['export'],['failures'],['html'],['history','--html'],['flaky'],['compare'],['analyze','--html']]
    for xml in (broken,wrap(suite+diag)):
        b.write_text(xml)
        for command in commands:
            opts=[] if command[0] in ('compare','analyze') else ['--jobs','2']
            p=run(*command,*opts,a,b,'-o',out,code=2)
            assert not out.exists() and not p.stdout
            if diag in xml:
                assert b'Library <missing>' in p.stderr
    b.write_text(late)
    for command in commands:
        run(*command,a,b,'--fail-on-failure',code=1)
    assert json.loads(run('compare',a,b).stdout)['after']=='FAIL'
    assert b'Parent suite teardown failed' in run('html',b).stdout
    row=json.loads(run('history',a,b,'--json').stdout.splitlines()[-1])
    assert (row['timeline'], row['category'])==('PF','regressed')
    assert json.loads(run('flaky','--json',a,b,a).stdout)['timeline']=='PFP'
print(f'Passed {len(bad)} invalid input cases in summary, export and analyze, {len(good)} truncated prefixes and all-command checks')
