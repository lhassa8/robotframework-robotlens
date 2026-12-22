"""Compare complete Robot/Rebot reports locally. Only aggregate results go to logs."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
import tempfile

from robot.api import ExecutionResult
from robot.result import TestSuite, Result

parser=argparse.ArgumentParser()
parser.add_argument('--private', action='store_true', help=argparse.SUPPRESS)
parser.add_argument('binary',type=Path)
parser.add_argument('files',nargs='*',type=Path,help='Optional trusted reports in chronological order')
parser.add_argument('--runs',default=4,type=int)
parser.add_argument('--teams',default=5,type=int)
parser.add_argument('--cases',default=100,type=int)
args=parser.parse_args()
if not __debug__ or min(args.runs,args.teams,args.cases)<1:
    parser.error('Use positive counts and enable assertions')
if args.private:
    import sys
    from importlib.metadata import version
    if not sys.flags.isolated or version('robotframework') != '7.5.1' or len(args.files) < 2:
        parser.error('Invalid private comparison environment')
exe=args.binary.resolve()


def generate(directory, run):
    root=TestSuite('Checkout CI')
    for team in range(args.teams):
        area=root.suites.create(name=f'Product {team}')
        for surface in ('API','Web','Mobile','Billing'):
            suite=area.suites.create(name=surface)
            for n in range(args.cases):
                if run%2 and n%79==0:
                    continue
                state='SKIP' if n%37==0 else 'FAIL' if (n+run)%29==0 else 'PASS'
                msg='Retry later\n注文 & confirmation' if state!='PASS' else ''
                test=suite.tests.create(name=f'Check {n}',status=state,message=msg,
                                        elapsed_time=(n+run+1)/1000,tags=['ci',surface])
                keyword=test.body.create_keyword(name='Validate response',status=state)
                keyword.body.create_message(message='request → response | '+('ok '*40))
    path=directory/f'run-{run}.xml'
    Result(suite=root).save(str(path),legacy_output=bool(run%2))
    return path


def reference(suite, parent=()):
    path=parent+(suite.name,)
    for test in suite.tests:
        yield (path,test.name),(test.id,test.status,test.message)
    for child in suite.suites:
        yield from reference(child,path)


def command(*options):
    if args.files and options[0] in ('export', 'history'):
        options = (*options[:1], '--memory-only', *options[1:])
    p=subprocess.run([exe,*options],capture_output=True,timeout=180)
    if p.returncode:
        raise SystemExit(f'CLI rejected workload, exit {p.returncode}. Inspect reports locally.')
    return [json.loads(line) for line in p.stdout.splitlines()]


with tempfile.TemporaryDirectory() as tmp:
    files=args.files or [generate(Path(tmp),run) for run in range(args.runs)]
    timelines={}
    total=0
    summaries=command('summary','--strict','--json','--jobs','4',*files)
    assert len(summaries)==len(files)
    for i,path in enumerate(files):
        expected=list(reference(ExecutionResult(str(path)).suite))
        exported=command('export','--strict',path)
        actual=[((tuple(t['suite']),t['name']),(t['id'],t['status'],t['message'])) for t in exported]
        if sorted(actual)!=sorted(expected):
            raise SystemExit(f'Export mismatch in run {i+1}')
        counts=Counter(t[1][1] for t in expected)
        assert summaries[i]['total']==len(expected)
        for state in ('PASS','FAIL','SKIP'):
            assert summaries[i][state.lower()]==counts[state]
        for key,(_,status,_) in expected:
            line=timelines.setdefault(key,['-']*len(files))
            if line[i]!='-':
                raise SystemExit(f'Ambiguous duplicate history identity in run {i+1}')
            line[i]=status[0]
        total+=len(expected)
    if len(files)>1:
        history=command('history','--json','--strict','--jobs','4',*files)
        assert len(history)==len(files)+len(timelines)
        for row in history[len(files):]:
            key=tuple(row['suite']),row['name']
            assert row['timeline']==''.join(timelines.pop(key))
        assert not timelines
    print('Provided' if args.files else 'Synthetic', 'reports',len(files),'bytes',
          sum(p.stat().st_size for p in files),'rows',total,'reference checks passed')
