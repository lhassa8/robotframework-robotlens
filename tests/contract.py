"""Verify the v1 machine interface against its published JSON Schema."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from jsonschema import Draft202012Validator

exe = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[1]
schema = json.loads((root/'robotlens-v1.schema.json').read_text())
Draft202012Validator.check_schema(schema)
validator = Draft202012Validator(schema)
demo = root/'examples/output.xml'
runs = sorted((root/'examples/history').glob('*.xml'))


def call(*args, code=0, **kwargs):
    p = subprocess.run([exe, *args], capture_output=True, timeout=20, **kwargs)
    assert p.returncode == code, (args, p.returncode, p.stderr[:200])
    if code == 2:
        assert p.stderr and not p.stdout
    return p.stdout


assert call('summary','--jobs','2','--jobs','1',demo) == call('summary','--jobs','1',demo)
call('summary','--jobs','0','--jobs','1',demo,code=2)


def records(kind, *args, **opts):
    data = call(*args, **opts)
    assert data.endswith(b'\n')
    rows = [json.loads(line) for line in data.decode('utf-8').split('\n')[:-1]]
    for row in rows:
        validator.validate(row)
        fields = schema['$defs'][kind or row['type']]['required']
        assert set(fields) == set(row)
        assert not validator.is_valid({**row, 'surprise': True})
        for name in fields:
            assert not validator.is_valid({k:v for k,v in row.items() if k!=name})
    return rows


assert call('--version').strip() == b'robotlens 1.0.0-rc.6'
assert b'--strict' in call('--help')
assert records('summary','summary','--json','--strict','--fail-on-failure',demo,code=1)[0]['total']==3
rows = records('result','export','-',input=demo.read_bytes())
assert [r['status'] for r in rows]==['PASS','FAIL','SKIP']
assert records('result','failures','--json','-',input=demo.read_bytes())==[rows[1]]
history = records(None,'history','--json','--jobs','3',*runs)
assert [r['run'] for r in history[:len(runs)]]==list(range(1,len(runs)+1))
assert records('test','flaky','--json','--fail-on-flaky',*runs,code=1)==[
    r for r in history[len(runs):] if r['flaky']]
assert not call('flaky','--json',demo,demo)
assert not call('compare',demo,demo)
changes = records('change','compare',runs[0],runs[-1])
assert any(r['before'] is None for r in changes)
assert any(r['after'] is None for r in records('change','compare',runs[-1],runs[0]))
with tempfile.TemporaryDirectory() as tmp:
    for flag in ('--fail-on-failure','--strict','-o','--'):
        call('summary',demo,'-o',flag,cwd=tmp,code=2)
    assert not list(Path(tmp).iterdir())
    call('summary',demo,'--output','./-report','--fail-on-failure',cwd=tmp,code=1)
    assert (Path(tmp)/'-report').read_bytes()==call('summary',demo)
if sys.platform.startswith('linux'):
    with open('/dev/full','wb') as full:
        for args in [['summary','missing.xml'],['--help'],['--version']]:
            p=subprocess.run([exe,*args],stdout=full,stderr=full,timeout=5)
            assert p.returncode==2
print('v1 schema, all record families, ordering, exit codes and output errors passed')

analysis_schema=json.loads((root/'analysis-v1.schema.json').read_text())
Draft202012Validator.check_schema(analysis_schema)
analysis=Draft202012Validator(analysis_schema)
for files in [[demo],runs[-2:]]:
    for line in call('analyze','--json',*files).splitlines():
        analysis.validate(json.loads(line))
html=(root/'examples/investigation.html').read_text(encoding='utf8')
data=html.split('<script type="application/json" id="records">')[1].split('</script>')[0]
for line in data.strip().splitlines():
    analysis.validate(json.loads(line))
print('Analysis schema verified on single, paired and demo runs')
