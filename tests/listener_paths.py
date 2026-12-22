"""Exercise an installed companion with existing XML, independent of Robot's writer."""
from contextlib import redirect_stderr
import errno
import io
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from unittest.mock import patch

import RobotLens as lens

if not __debug__:
    raise SystemExit('Enable assertions')


def units(name):
    return len(str(name).encode('utf-16-le')) // 2


def extended(path):
    if os.name == 'nt':
        return Path('\\\\?\\' + str(path))
    return path


def callback(path):
    capture = io.StringIO()
    listener = lens.RobotLens()
    listener.output_file(str(path))
    with redirect_stderr(capture):
        listener.close()
    return capture.getvalue()


def posix_boundaries(root, sample, limit):
    # PATH_MAX includes the terminating NUL. The staging basename is seven
    # bytes longer than output.xml. Use multi-byte components without aliases.
    size = lambda path: len(os.fsencode(path))
    for target in range(limit - 8, limit + 1):
        folder = root / f'private-{target}' / '東京 🧪'
        goal = target - size('/output.xml')
        while goal - size(folder) > 100:
            folder /= 'x' * 64
        folder /= 'a' * (goal - size(folder) - 1)
        folder.mkdir(parents=True)
        xml = folder / 'output.xml'
        assert size(xml) == target
        if target == limit:
            try:
                xml.write_bytes(sample)
            except OSError as exc:
                assert exc.errno == errno.ENAMETOOLONG, exc
            else:
                raise AssertionError('Recheck the platform path limit')
            assert not list(folder.iterdir())
            print('XML creation refused before callback at', target, 'bytes')
            continue

        xml.write_bytes(sample)
        def analyze(dest):
            return subprocess.run([lens._ENGINE, 'analyze', '--strict', xml, '--html',
                                   '-o', dest], capture_output=True, timeout=30)

        # A short output directory must still work with the same deep input.
        recovery = root / f'recovery-{target}.html'
        assert analyze(recovery).returncode == 0
        baseline = recovery.read_bytes()
        assert b'BuiltIn.Fail' in baseline
        if target == limit - 8:
            for name in (xml, xml.relative_to(root)):
                for leaf in ('robotlens.html', 'robotlens-2.html'):
                    message = callback(name)
                    assert 'RobotLens dashboard:' in message and leaf in message
                    assert (folder / leaf).read_bytes() == baseline
                assert (folder / 'robotlens.html').read_bytes() == baseline
                for leaf in ('robotlens.html', 'robotlens-2.html'):
                    (folder / leaf).unlink()
            # Staging fits but the requested final name exceeds the limit.
            dest = folder / ('b' * 18)
            assert size(dest) == limit
            result = analyze(dest)
            assert result.returncode == 2 and b'cannot create' in result.stderr, result
            print('First and numbered reports passed at', target, 'bytes. Oversize final name refused.')
        else:
            for name in (xml, xml.relative_to(root)):
                message = callback(name)
                assert 'skipped dashboard' in message and '--outputdir' in message
                assert 'private-' not in message and 'BuiltIn.Fail' not in message
            # Even a one-character destination cannot shorten the staging name.
            result = analyze(folder / 'x')
            assert result.returncode == 2 and b'cannot stage' in result.stderr, result
            print('Safe staging refusal and short-directory recovery at', target, 'bytes')
        assert xml.read_bytes() == sample and list(folder.iterdir()) == [xml]


sample = (lens._HERE / 'demo.xml').read_bytes()
cwd = Path.cwd()
root = Path(tempfile.mkdtemp()).absolute()
passed = 0
try:
    os.chdir(root)
    missing = callback('SENSITIVE-MARKER.xml')
    assert 'SENSITIVE-MARKER' not in missing and 'skipped dashboard' in missing
    # Darwin limits the encoded pathname, not the number of UTF-16 units.
    targets = (258, 259, 260, 261, 264, 310, 512)
    if sys.platform != 'darwin':
        targets += (1024,)
    for target in targets:
        folder = root / str(target) / 'test [東京] 🧪'
        goal = target - units('/output.xml')
        assert units(folder) < goal - 2, 'Use a short local temporary directory'
        while goal - units(folder) > 90:
            folder /= 'x' * 64
        folder /= 'a' * (goal - units(folder) - 1)
        xml = folder / 'output.xml'
        assert units(xml) == target
        safe = extended(folder)
        safe.mkdir(parents=True)
        (safe / 'output.xml').write_bytes(sample)
        forms = [xml, xml.relative_to(root)]
        if os.name == 'nt':
            forms.append(extended(xml))
        for name in forms:
            marker = safe / 'robotlens.html'
            first = callback(name)
            assert marker.is_file() and 'RobotLens dashboard:' in first, (target, first)
            original = marker.read_bytes()
            assert b'BuiltIn.Fail' in original
            passed += 1
            second = callback(name)
            other = safe / 'robotlens-2.html'
            assert other.read_bytes() == marker.read_bytes() == original
            assert 'robotlens-2.html' in second
            passed += 1
            marker.unlink()
            other.unlink()
        assert list(safe.iterdir()) == [safe / 'output.xml']
    if sys.platform in ('darwin', 'linux'):
        posix_boundaries(root, sample, 1024 if sys.platform == 'darwin' else 4096)
finally:
    os.chdir(cwd)
    shutil.rmtree(extended(root))
print('Existing XML listener and no-overwrite checks passed:', passed)

for prefix, expanded in [('C:\\', '\\\\?\\C:\\'), ('\\\\server\\share\\', '\\\\?\\UNC\\server\\share\\')]:
    for length in (259, 260, 261):
        tail = '🧪' + 'a' * (length - units(prefix) - 2)
        expected = (expanded if length >= 260 else prefix) + tail
        assert lens._windows_name(prefix + tail) == expected
        assert lens._windows_name(expanded + tail) == expanded + tail
assert '--outputdir' in missing
with patch.object(lens.os, 'lstat', return_value=type('Entry', (), dict(st_mode=0, st_file_attributes=1024))()):
    assert lens._linked(Path('reparse'))
print('Drive, UNC, extended prefix, reparse and safe message checks passed')
