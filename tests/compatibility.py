"""Generate fresh Robot and Rebot files and compare with the installed reference API."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import robot
from robot.api import ExecutionResult

exe = Path(sys.argv[1]).resolve()
if not __debug__:
    raise SystemExit("Enable Python assertions")
if len(sys.argv) > 2 and robot.__version__ != sys.argv[2]:
    raise SystemExit(f"Expected Robot {sys.argv[2]}, imported {robot.__version__}")
major = int(robot.__version__.split('.')[0])
verified = rejected = errors = 0
failures = []

def rows(suite, parent=()):
    path = (*parent, suite.name)
    for test in suite.tests:
        yield list(path), test.id, test.name, test.status, test.message
    for child in suite.suites:
        yield from rows(child, path)

def invoke(*args):
    return subprocess.run([exe, *args],capture_output=True,timeout=20)

def check(path, label):
    global verified, rejected, errors
    result = ExecutionResult(str(path))
    expected = list(rows(result.suite))
    xml = ET.parse(path).getroot()
    export = invoke('export',path)
    checked = invoke('summary','--fail-on-failure','--json',path)
    if xml.get('schemaversion') not in ('2','3','4','5'):
        assert export.returncode==checked.returncode==2 and b'unsupported Robot schema' in export.stderr
        rejected += 1
        return
    if any(m.level=='ERROR' for m in result.errors.messages):
        assert export.returncode==checked.returncode==2 and b'execution error' in export.stderr
        assert not export.stdout and not checked.stdout
        errors += 1
        return
    assert export.returncode==0,export.stderr[:300]
    strict = invoke("export","--strict",path)
    assert strict.returncode==0 and strict.stdout==export.stdout,strict.stderr[:300]
    got = [json.loads(line) for line in export.stdout.splitlines()]
    actual=[tuple(r[k] for k in ('suite','id','name','status','message')) for r in got]
    assert actual==expected, (actual,expected)
    raw=xml.findall('.//test/status')
    assert len(raw)==len(got)
    for status,row in zip(raw,got):
        seconds=status.get('elapsed')
        assert row['elapsed_seconds']==(float(seconds) if seconds is not None else None)
    counts = {k:sum(t[3]==k.upper() for t in expected) for k in ['pass','fail','skip']}
    assert checked.returncode==int(counts['fail']>0), checked.stderr
    assert json.loads(checked.stdout)==dict(file=str(path),total=len(expected),**counts)
    failed=invoke('failures','--json',path)
    assert failed.returncode==0
    assert [json.loads(r) for r in failed.stdout.splitlines()]==[r for r in got if r['status']=='FAIL']
    profile=invoke('profile','--strict','--json',path)
    assert profile.returncode==0,profile.stderr
    timing=json.loads(profile.stdout)
    assert timing['total_us']==sum(k['current']['self_us'] for k in timing['keywords'])
    if label[0]=='pass':
        assert timing['keywords'][0]['current']['calls']==1 and not timing['omitted'],timing
    investigation=invoke('analyze','--strict','--json',path)
    if len({(tuple(r['suite']),r['name']) for r in got}) != len(got):
        both=invoke('analyze','--json',path,path)
        assert both.returncode==2 and b'ambiguous' in both.stderr
    assert investigation.returncode==0, investigation.stderr
    header,*records=map(json.loads,investigation.stdout.splitlines())
    assert all(header[k]==v for k,v in counts.items())
    cases=[r['case'] for r in records if r['type']=='case']
    assert sorted((c['suite'],c['name'],c['after']['message']) for c in cases)==sorted(
        (a,b,m) for a,_,b,s,m in expected if s=='FAIL')
    for c in cases:
        chain=c['after']['trace']
        if label[0]=='setup':
            assert chain and chain[0]['phase']=='Suite setup',chain
        if label[0]=='teardown':
            assert chain and chain[-1]['phase']=='Suite teardown',chain
    verified += 1

base = '*** Test Cases ***\nNormal & café\n    No Operation\n'
mix = base+'Broken\n    Fail    broken <tag> & text\\nline 2\nSkipped\n    Skip    not today\n'
cases = {
    'pass': ('',base),
    'mix': ('',mix),
    'all_skip': ('','*** Test Cases ***\nOnly\n    Skip    skipped\n'),
    'setup': ('Suite Setup    Fail    bad setup',mix),
    'setup_skip': ('Suite Setup    Skip    skip setup',mix),
    'test_teardown': ('Test Teardown    Fail    late',mix),
    'test_setup': ('Test Setup    Fail    early',mix),
    'library': ('Library    NonExistentRobotLensExampleLibrary',base),
    'warn': ('',base+'    Log    careful    WARN\n'),
    'logerror': ('',base+'    Log    ouch    ERROR\n'),
    'handled': ('',base+'    TRY\n        Fail    expected\n    EXCEPT\n        No Operation\n    END\n'),
    'duplicate': ('',base+base.split('\n',1)[1]),
    'teardown': ('Suite Teardown    Fail    late',base),
    'skipped_teardown': ('Suite Teardown    Skip    stop',base),
    'teardown_mixed': ('Suite Teardown    Fail    late',mix),
    'teardown_skip_mixed': ('Suite Teardown    Skip    late',mix),
    'teardown_after_skip': ('Suite Teardown    Fail    late','*** Test Cases ***\nOnly\n    Skip    skipped\n'),
    'teardown_after_setup': ('Suite Setup    Fail    early\nSuite Teardown    Fail    late',mix),
}
if major == 4:
    cases['handled']=('',base+'    Run Keyword And Expect Error    expected    Fail    expected\n')
def settings(value):
    return '*** Settings ***\n'+value+'\n' if value else ''

with tempfile.TemporaryDirectory() as temp:
    root=Path(temp)
    suite=root/'suite'
    suite.mkdir()
    src=suite/'cases.robot'
    init=suite/'__init__.robot'
    sibling=suite/'other.robot'
    for legacy in ([False,True] if major>=7 else [False]):
        opts={'legacyoutput':True} if legacy else {}
        for name, (setting,body) in cases.items():
            src.write_text(settings(setting)+body,encoding='utf8')
            for parent in (['Fail','Skip','No Operation'] if name in ('teardown_mixed','teardown_skip_mixed','mix') else ['']):
                target=src
                if parent:
                    init.write_text(settings('Suite Teardown    '+parent+('    outer' if parent!='No Operation' else '')))
                    sibling.write_text(base,encoding='utf8')
                    target=suite
                label=(name,parent,legacy)
                a=root/'robot.xml'
                b=root/'rebot.xml'
                a.unlink(missing_ok=True)
                b.unlink(missing_ok=True)
                with contextlib.redirect_stderr(io.StringIO()),contextlib.redirect_stdout(io.StringIO()):
                    robot.run(str(target),log=None,report=None,output=str(a),console='none',**opts)
                    robot.rebot(str(a),stdout=io.StringIO(),stderr=io.StringIO(),log=None,report=None,output=str(b),**opts)
                for path in (a,b):
                    try:
                        check(path,label)
                    except Exception as exc:
                        failures.append((label,path.name,repr(exc)[:400]))
print(robot.__version__, 'matched',verified,'framework errors rejected',errors,'unsupported schemas rejected',rejected,'unexpected',len(failures))
for mismatch in failures[:10]: print(mismatch)
assert not failures
assert verified+errors+rejected == (96 if major>=7 else 48)
