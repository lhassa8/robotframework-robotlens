"""Integration checks against Robot Framework 7.5.1."""
import json
import pathlib
import subprocess
import sys
import tempfile
from robot.api import ExecutionResult

binary = pathlib.Path(sys.argv[1]).resolve()
demo = pathlib.Path(__file__).resolve().parents[1] / 'examples/demo.robot'

def run(*args, code=0, stdin=None):
    p = subprocess.run([binary, *args], input=stdin, capture_output=True)
    assert p.returncode == code, (args, p.returncode, p.stderr)
    return [json.loads(line) for line in p.stdout.splitlines()]

def reference(suite, parent=()):
    names = (*parent, suite.name)
    for test in suite.tests:
        yield list(names), test.id, test.name, test.status, test.message
    for sub in suite.suites:
        yield from reference(sub, names)

with tempfile.TemporaryDirectory() as temp:
    root = pathlib.Path(temp)
    suites = root / 'suites'
    (suites / 'nested').mkdir(parents=True)
    for path in [suites / 'one.robot', suites / 'nested/two.robot']:
        path.write_bytes(demo.read_bytes())

    def generate(name, *opts):
        path = root / (name+'.xml')
        subprocess.run([sys.executable,'-m','robot','--nostatusrc','--log','NONE',
                        '--report','NONE','-o',path,*opts,suites], check=True, stdout=subprocess.DEVNULL)
        return path

    current = generate('current')
    legacy = generate('legacy', '--legacyoutput')
    for report in [current, legacy]:
        rows = run('export',report)
        fields = ['suite','id','name','status','message']
        assert [tuple(r[k] for k in fields) for r in rows] == list(reference(ExecutionResult(str(report)).suite))
        assert all((r['elapsed_seconds'] is None) == (report==legacy) for r in rows)
        failures = run('failures', report, '--json', '--fail-on-failure', code=1)
        assert failures == [r for r in rows if r['status']=='FAIL']
        summary = run('summary','-','--json',stdin=report.read_bytes())
        assert summary == [{'file':'-','total':6,'pass':2,'fail':2,'skip':2}]
    assert run('compare',current,legacy)==[]
    assert len(run('summary',current,legacy,'--json'))==2
    (suites / 'one.robot').write_text('*** Test Cases ***\nPassing case\n    Fail    changed\nNew\n    No Operation\n')
    changed = generate('changed')
    changes = run('compare',current,changed,'--fail-on-failure',code=1)
    assert {(r['before'],r['after']) for r in changes} == {
        ('PASS','FAIL'),('FAIL',None),('SKIP',None),(None,'PASS')}
    (suites / 'one.robot').write_text('*** Settings ***\nSuite Teardown    Fail    late\n*** Test Cases ***\nOk\n    No Operation\n')
    late = generate('teardown')
    assert [tuple(r[k] for k in fields) for r in run('export',late)] == list(reference(ExecutionResult(str(late)).suite))
    (suites / 'one.robot').write_text('*** Test Cases ***\nSame\n    No Operation\nSame\n    No Operation\n')
    assert run('compare',current,generate('duplicate'),code=2)==[]
    print('Robot Framework reference checks passed')
