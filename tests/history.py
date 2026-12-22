"""History contract tests. Usage: python3 tests/history.py PATH_TO_BINARY"""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

def run(*args,code=0,data=None):
    p=subprocess.run([sys.argv[1],*args],input=data,capture_output=True,timeout=10)
    assert p.returncode==code,(args,p.stderr,p.returncode)
    return p.stdout

def rows(raw):
    return [json.loads(line) for line in raw.splitlines()]

files=sorted((Path(__file__).resolve().parents[1]/'examples/history').glob('*.xml'))
for args in [('history',),('history','--html'),('flaky','--json'),('history','--json')]:
    assert run(*args,*files)==run(*args,'--jobs','3',*files)
history=rows(run('history','--json',*files))
assert [r['run'] for r in history[:7]]==list(range(1,8))
assert history[0]['pass_rate']==.9
tests={r['name']:r for r in history[7:]}
assert len(tests)==12
assert tests['Apply discount']['category']=='regressed'
assert tests['Payment confirmation']['category']=='recovered'
assert tests['Email receipt']['missing']==1
assert tests['Saved addresses']['timeline']=='--PPPPP'
assert tests['Local pickup']['pass_rate'] is None
assert tests['Local pickup']['category']=='no_outcome'
assert tests['Refresh access token']['changes']==4
assert rows(run('flaky','--json',*files,'--fail-on-flaky',code=1))==[tests['Refresh access token']]
assert not run('flaky','--json','--fail-on-flaky',*files[:2])
run('history','--fail-on-failure',*files,code=1)
run('history','--fail-on-failure',*files[:3])
run('history','--fail-on-flaky',*files[:3],code=1)
run('history',files[0],code=2)
run('history','--html','--json',*files,code=2)
run('history',files[0],'-',data=b'<robot>',code=2)

with tempfile.TemporaryDirectory() as temp:
    paths=[]
    for i,status in enumerate(['PASS','SKIP',None,'FAIL','PASS']):
        p=Path(temp)/f'{i}.xml'
        test='' if not status else f'<test id="t{i}" name="&lt;/script&gt;"><status status="{status}" elapsed="{i}"/></test>'
        p.write_text('<robot schemaversion="5"><suite name="Suite">'+test+f'<status status="{status or "SKIP"}"/></suite></robot>')
        paths.append(p)
    data=rows(run('history','--json',*paths))
    assert data[1]['pass_rate'] is None and data[2]['total']==0
    r=data[-1]
    assert r['timeline']=='PS-FP' and r['changes']==2 and r['flaky']
    assert r['timed_runs']==3 and abs(r['mean_seconds']-7/3)<1e-9
    assert run('history','--html',*paths).count(b'</script>')==2
    assert rows(run('history','--json','--jobs','2',paths[0],'-',data=paths[3].read_bytes()))[-1]['category']=='regressed'
    p.write_text(p.read_text().replace(test,test*2))
    assert not run('history','--jobs','3',*paths,code=2)
print('History checks passed')
