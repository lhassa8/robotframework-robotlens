"""Regression tests for reporting an already published dashboard on legacy streams."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import io
import os
import subprocess
import sys
import sysconfig

import RobotLens as lens


def expected(path, codec):
    if codec != 'utf-8' and not str(path).isascii():
        return path.as_uri().encode('ascii')
    return str(path).encode(codec)


def check(base, command, codec, redirect, name):
    source = lens._HERE / 'demo.xml'
    if name == 'discover':
        (base / 'output.xml').write_bytes(source.read_bytes())
        source = base / 'output.xml'
    dest = base / ('robotlens-demo.html' if name == 'demo' else 'robotlens.html')
    args = command + (['demo'] if name == 'demo' else [])
    env = dict(os.environ, PYTHONUTF8='0', PYTHONIOENCODING=codec + ':strict')
    capture = base / 'stdout.txt'
    with capture.open('xb') as output:
        p = subprocess.run(args, cwd=base, env=env, timeout=60, stderr=subprocess.PIPE,
                           stdout=output if redirect else subprocess.PIPE)
    raw = capture.read_bytes() if redirect else p.stdout
    assert p.returncode == 0 and not p.stderr, (name, codec, p.returncode, p.stderr)
    assert raw.rstrip(b'\r\n') == b'Open locally: ' + expected(dest, codec), (codec, raw)
    assert list(base.glob('*.html')) == [dest]
    native = subprocess.check_output([lens._ENGINE, 'analyze', '--strict', source, '--html'],
                                     cwd=base, timeout=60)
    assert dest.read_bytes() == native
    assert not list(base.glob('.robotlens-*'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--embedded', action='store_true',
                        help='Exercise strict codecs explicitly on embedded Python that ignores PYTHONIOENCODING')
    args = parser.parse_args()
    if not __debug__:
        parser.error('Assertions must be enabled')
    count = 0
    with TemporaryDirectory() as tmp:
        for codec in ('cp1252', 'ascii', 'utf-8'):
            command = [str(Path(sysconfig.get_path('scripts')) /
                           ('robotlens.exe' if os.name == 'nt' else 'robotlens'))]
            if args.embedded:
                command = [sys.executable, '-c',
                           f'import sys,RobotLens;sys.stdout.reconfigure(encoding={codec!r},errors="strict");'
                           'sys.exit(RobotLens.main())']
            for label in ('plain', 'café', 'café #50% [résumé]', '日本語 #100% [試験]'):
                for name in ('demo', 'discover'):
                    for redirect in (True, False):
                        folder = Path(tmp).resolve() / f'{label} {count}'
                        folder.mkdir()
                        check(folder, command, codec, redirect, name)
                        count += 1
        path = Path(tmp).resolve() / '日本語' / 'robotlens.html'
        for errors in ('strict', 'replace', 'backslashreplace'):
            stream = io.TextIOWrapper(io.BytesIO(), encoding='cp1252', errors=errors)
            assert lens._display_path(path, stream) == path.as_uri()
    print(count, 'redirected file and pipe cases passed')
