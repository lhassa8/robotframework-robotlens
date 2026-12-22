"""Check an installed companion from its own venv. Use Python 3.9+ without -O."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import os
import subprocess
import sys
import sysconfig

if not __debug__:
    raise SystemExit('Assertions must be enabled')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--listener', action='store_true', help='Also require Robot Framework')
parser.add_argument('--listener-only', action='store_true')
parser.add_argument('--wine', action='store_true',
                    help='Run in Wine without the native NTFS junction test')
args = parser.parse_args()
cli = Path(sysconfig.get_path('scripts')) / ('robotlens.exe' if os.name == 'nt' else 'robotlens')


def run(*args, expected=0):
    p = subprocess.run(args, capture_output=True, timeout=45)
    assert p.returncode == expected, (args, p.returncode, p.stderr[-400:])
    return p


def check_cli():
    package = b'robotframework-robotlens 1.0.0rc6.post3'
    assert run(cli, '--companion-version').stdout.strip() == package
    assert run(sys.executable, '-I', '-m', 'RobotLens', '--companion-version').stdout.strip() == package
    assert run(cli, '--version').stdout.strip() == b'robotlens 1.0.0-rc.6'
    assert b'robotlens demo' in run(cli, '--help').stdout
    assert b'No output.xml' in run(cli).stdout
    run(cli, 'demo')
    first = Path('robotlens-demo.html')
    assert b'BuiltIn.Fail' in first.read_bytes()
    if os.name == 'posix':
        assert first.stat().st_mode & 0o077 == 0
    saved = first.read_bytes()
    run(cli, 'demo')
    assert first.read_bytes() == saved and Path('robotlens-demo-2.html').exists()
    from RobotLens import _HERE
    data = (_HERE / 'demo.xml').read_bytes()
    xml = Path('output.xml')
    xml.write_bytes(data)
    run(cli)
    assert b'BuiltIn.Fail' in Path('robotlens.html').read_bytes()
    Path('results').mkdir()
    alt = Path('results/output.xml')
    alt.write_bytes(data)
    assert b'Multiple reports' in run(cli, expected=2).stderr
    xml.unlink()
    run(cli)
    assert (alt.parent / 'robotlens.html').exists()
    alt.unlink()
    if os.name != 'nt':
        xml.symlink_to(_HERE / 'demo.xml')
        run(cli, expected=2)
        xml.unlink()
    import RobotLens as lens
    from types import SimpleNamespace
    from unittest.mock import patch
    import stat
    info = SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT)
    with patch.object(lens.os, 'lstat', return_value=info):
        assert lens._linked(Path('results'))
    if os.name == 'nt' and args.wine:
        print('BLOCKED in Wine: native NTFS junction test')
    elif os.name == 'nt':
        # A junction is a directory reparse point, even without symlink privileges.
        target = Path('private')
        target.mkdir()
        (target / 'output.xml').write_bytes(data)
        link = Path('reports')
        # Use fixed relative arguments, never interpolate a user-controlled path into cmd.
        run('cmd.exe', '/d', '/c', 'mklink', '/J', 'reports', 'private')
        assert link.samefile(target)
        try:
            assert b'reparse points' in run(cli, expected=2).stderr
            assert not (target / 'robotlens.html').exists()
        finally:
            link.rmdir()
    else:
        Path('reports').symlink_to('results', target_is_directory=True)
        assert b'symlinks' in run(cli, expected=2).stderr
        Path('reports').unlink()
    xml.write_bytes(b'<robot>CANARY')
    proc = run(cli, expected=2)
    assert b'CANARY' not in proc.stderr and not Path('robotlens-2.html').exists()
    xml.write_bytes(data)
    run(cli, 'analyze', '--strict', xml, '--html', '-o', first, expected=2)
    assert first.read_bytes() == saved
    xml.unlink()
    print('CLI and discovery passed')


def check_listener():
    import robot
    for label, keyword, expected, settings in [
        ('pass', 'No Operation', 0, []),
        ('fail', 'Fail    deliberate', 1, []),
        ('collision', 'No Operation', 0,
         ['--log', 'robotlens.html', '--report', 'robotlens-2.html', '--output', 'custom.xml']),
        ('disabled', 'No Operation', 0, ['--log', 'NONE', '--output', 'NONE']),
        ('blocked', 'Fail    deliberate', 1, []),
    ]:
        case = Path('suite.robot')
        case.write_text('*** Test Cases ***\nCheck\n    ' + keyword + '\n', encoding='utf8')
        out = Path(label + ' [one]')
        out.mkdir()
        if label == 'blocked':
            for i in range(1, 101):
                (out / ('robotlens' + (f'-{i}' if i > 1 else '') + '.html')).write_text('preserved')
        proc = run(sys.executable, '-m', 'robot', '--listener', 'RobotLens', '--outputdir',
                   out, *settings, case, expected=expected)
        assert b'[ ERROR ]' not in proc.stderr, proc.stderr
        dashboard = out / ('robotlens-3.html' if label == 'collision' else 'robotlens.html')
        if label == 'disabled':
            assert not dashboard.exists() and b'RobotLens dashboard' not in proc.stderr
        elif label == 'blocked':
            assert b'skipped dashboard' in proc.stderr
            assert all(f.read_text() == 'preserved' for f in out.glob('robotlens*.html'))
        else:
            assert b'Investigation queue' in dashboard.read_bytes(), (label, proc.stderr)
            if label == 'collision':
                assert all(b'Investigation queue' not in (out / f).read_bytes()
                           for f in ['robotlens.html', 'robotlens-2.html'])
            else:
                assert (out / 'report.html').exists() and (out / 'log.html').exists()
    print('Robot', robot.__version__, 'listener passed')


start = Path.cwd()
with TemporaryDirectory(prefix='RobotLens [a] ü ') as td:
    try:
        os.chdir(td)
        if not args.listener_only:
            check_cli()
        if args.listener or args.listener_only:
            check_listener()
    finally:
        os.chdir(start)
