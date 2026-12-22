"""Portable checks for extracted releases. Supply executable path from the bundle root."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

license_text = Path('LICENSE').read_text(encoding='utf-8')
assert license_text.startswith('MIT License')
assert 'Permission is hereby granted, free of charge' in license_text
assert 'THE SOFTWARE IS PROVIDED "AS IS"' in license_text

binary = Path(sys.argv[1]).resolve()
def run(*args, code=0):
    p = subprocess.run([binary, *args], capture_output=True, timeout=25)
    assert p.returncode == code, (args, p.returncode, p.stderr)
    return p.stdout

assert run('--version').strip() == b'robotlens 1.0.0-rc.6'
demo = Path('examples/output.xml')
runs = sorted(Path('examples/history').glob('*.xml'))
assert len(runs) == 7
assert json.loads(run('analyze','--json',demo).splitlines()[0])['groups']==1
assert b'Investigation queue' in run('analyze','--html',runs[-2],runs[-1])
assert json.loads(run('profile','--json',demo))['format']==1
assert json.loads(run('advise','--json',demo))['tests']==3
assert json.loads(run('diagnose','--json',demo,code=1))['authoritative'] is False
assert json.loads(run('summary', demo, '--json'))['total'] == 3
assert len(run('export',demo).splitlines()) == 3
assert run('compare',runs[0],runs[1])
assert json.loads(run('flaky',*runs,'--json','--fail-on-flaky',code=1))['changes']==4
with tempfile.TemporaryDirectory(dir='.') as tmp:
    folder = Path(tmp).relative_to(Path.cwd()) if Path(tmp).is_absolute() else Path(tmp)
    dest = folder/'résultats 例.html'
    assert not run('history','--html',*runs,'--jobs','3','--output',dest,'--fail-on-failure',code=1)
    original = dest.read_bytes()
    assert original == run('history','--html',*runs)
    assert 'Run history' in original.decode('utf-8')
    run('summary',demo,'-o',dest,code=2)
    assert dest.read_bytes()==original
    other = folder/'test.html'
    run('html',demo,folder/'missing.xml','-o',other,code=2)
    assert not other.exists()
    run('html',demo,'-o',other)
    assert '✓' in other.read_text(encoding='utf-8')
    run('failures',demo,'-o',other,'-o',dest,code=2)
print('Distribution checks passed')
