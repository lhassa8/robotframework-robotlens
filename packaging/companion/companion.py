"""Offline pip companion. Robot Framework imports this module as RobotLens."""
import codecs
import os
from pathlib import Path, PureWindowsPath
import stat
import subprocess
import sys
import time

_HERE = Path(__file__).resolve().parent
_ENGINE = _HERE / ('engine.exe' if os.name == 'nt' else 'engine')
_HINT = """RobotLens companion
  robotlens           Analyze output.xml here or in results/ or reports/
  robotlens demo      Generate a dashboard from a synthetic example
  robotlens review [output.xml] --html -o review.html   Investigate tests and slow steps
  robotlens swarm DIR  Investigate an RFSwarm scenario (beta)
  robotlens --companion-version   Show the pip package version
  robotlens --help    Show all native commands
  robot --listener RobotLens tests/    Analyze a finished Robot run

Use trusted reports in private folders. Existing files are preserved.
"""


def _windows_name(absolute):
    # Use the Win32 extended namespace only for long, normalized absolute
    # paths. Resolving a symlink here would hide it from the lstat checks.
    if absolute.startswith(('\\\\?\\', '\\\\.\\')) or len(absolute.encode('utf-16-le', 'surrogatepass')) < 520:
        return absolute
    if absolute.startswith('\\\\'):
        return '\\\\?\\UNC\\' + absolute[2:]
    if absolute[1:3] == ':\\':
        return '\\\\?\\' + absolute
    raise ValueError('Use a fully qualified Windows path.')


def _io_path(path):
    if os.name != 'nt':
        return path
    if str(path).startswith(('\\\\?\\', '\\\\.\\')):
        return path
    return Path(_windows_name(os.path.abspath(path)))


def _linked(path):
    # Windows junctions can redirect discovery even when is_symlink() is false.
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def discover():
    matches = []
    for name in ('output.xml', 'results/output.xml', 'reports/output.xml'):
        path = _io_path(Path(name))
        if _linked(path.parent) or _linked(path):
            raise ValueError('Automatic discovery refuses symlinks and reparse points. Use an explicit trusted file.')
        if path.exists():
            if not stat.S_ISREG(path.stat().st_mode):
                raise ValueError('Expected a regular output.xml file.')
            matches.append(Path(name))
    if len(matches) > 1:
        raise ValueError('Multiple reports found. Choose one with robotlens analyze --strict FILE --html -o review.html')
    return matches[0] if matches else None


def _collision(result, dest):
    # RC4 distinguishes a pre-existing entry from a lost persist_noclobber
    # race. Match only its create errors, never XML, staging or access errors.
    if result.returncode != 2 or not result.stderr.startswith(b'robotlens: cannot create "'):
        return False
    # EEXIST on Linux/macOS, ERROR_FILE_EXISTS or ERROR_ALREADY_EXISTS on Windows.
    codes = (80, 183) if os.name == 'nt' else (17,)
    reasons = (b'" destination exists',) + tuple(
        f'(os error {code})'.encode() for code in codes
    )
    suffix = b'. Discard any partial output.'
    return (result.stderr.rstrip().endswith(tuple(reason + suffix for reason in reasons))
            and os.path.lexists(dest))


def dashboard(source, folder, stem='robotlens'):
    source = _io_path(source)
    if _linked(source.parent) or _linked(source) or not source.is_file():
        raise ValueError('A regular XML report is required.')
    deadline = time.monotonic() + 120
    for n in range(1, 101):
        dest = folder / (stem + ('' if n == 1 else f'-{n}') + '.html')
        output = _io_path(dest)
        if os.path.lexists(output):
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ValueError('Dashboard time limit reached.')
        result = subprocess.run(
            [str(_ENGINE), 'analyze', '--strict', str(source.absolute()), '--html', '-o', str(output.absolute())],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
            timeout=remaining,
        )
        if result.returncode == 0:
            return dest.absolute()
        if not _collision(result, output):
            raise ValueError('Analysis failed. Check the XML and folder permissions or run analyze explicitly.')
    raise ValueError('No free dashboard name. Choose a fresh output with -o.')


def _display_uri(path):
    # Only change the display name. Never reinterpret an extended filesystem
    # path for I/O or hand a device namespace to a URL parser as a hostname.
    if not isinstance(path, PureWindowsPath):
        return path.as_uri()
    name = str(path)
    if name.startswith('\\\\?\\'):
        tail = name[4:]
        if tail[:4].upper() == 'UNC\\':
            tail = '\\\\' + tail[4:]
        elif not (tail[:1].isascii() and tail[:1].isalpha() and tail[1:3] == ':\\'):
            return 'Escaped path ' + ascii(name)
        plain = PureWindowsPath(tail)
        parts = tail[2:].split('\\') if tail.startswith('\\\\') else tail[3:].split('\\')
        # Ordinary Win32 names can alias other files after normalization.
        if (not plain.is_absolute() or str(plain) != tail
                or any(not p or p.endswith((' ', '.')) or ':' in p
                       or (os.path.isreserved(p) if hasattr(os.path, 'isreserved') else PureWindowsPath(p).is_reserved()) for p in parts)):
            return 'Escaped path ' + ascii(name)
        path = plain
    if path.drive.startswith('\\\\'):
        host = path.drive[2:].split('\\')[0]
        if (not host or host.lower() == 'localhost' or host.startswith('.')
                or not host.isascii() or not all(c.isalnum() or c in '.-_' for c in host)):
            return 'Escaped path ' + ascii(name)
    return path.as_uri()


def _display_path(path, stream):
    # Choose a representation before writing any prefix. Windows redirected
    # streams may use a legacy code page even when the console supports Unicode.
    text = str(path)
    encoding = getattr(stream, 'encoding', None) or 'ascii'
    # A legacy pipe can silently transcode even representable accents.
    if (not text.isascii() and not getattr(stream, 'isatty', lambda: False)()
            and codecs.lookup(encoding).name != 'utf-8'):
        return _display_uri(path)
    if text.isprintable():
        try:
            text.encode(encoding)
            return text
        except UnicodeEncodeError:
            pass
    return _display_uri(path)


def main():
    args = sys.argv[1:]
    try:
        if args[:1] == ['review']:
            from .review import main as review_main
            return review_main(args[1:])
        if args[:1] == ['swarm']:
            from .swarm import main as swarm_main
            return swarm_main(args[1:])
        if args == ['--companion-version']:
            from importlib.metadata import version
            print('robotframework-robotlens', version('robotframework-robotlens'))
            return 0
        if not args or args == ['demo']:
            source = _HERE / 'demo.xml' if args else discover()
            if source is None:
                print('No output.xml found. Try robotlens demo.\n' + _HINT)
                return 0
            dest = dashboard(source, Path.cwd() if args else source.parent,
                             'robotlens-demo' if args else 'robotlens')
            print(f'Open locally: {_display_path(dest, sys.stdout)}')
            return 0
        if args in (['--help'], ['-h']):
            print(_HINT, flush=True)
        command = [str(_ENGINE), *args]
        if os.name == 'nt':
            return subprocess.call(command)
        os.execv(command[0], command)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print('RobotLens:', str(exc) if isinstance(exc, ValueError) else 'Unable to run the private engine.', file=sys.stderr)
        return 2


class RobotLens:
    """Wait for Robot's own log and report writers before selecting a free name."""

    ROBOT_LISTENER_API_VERSION = 2

    def __init__(self):
        self._output = None

    def output_file(self, path):
        # Some Robot releases stringify the disabled output setting.
        self._output = None if not path or str(path).upper() == 'NONE' else path

    def close(self):
        if self._output is None:
            return
        try:
            source = Path(self._output)
            self._output = None
            dest = dashboard(source, source.parent)
            message = f'RobotLens dashboard: {_display_path(dest, sys.stderr)}'
        except Exception:
            # Never turn a reporting failure into a Robot error or disclose XML.
            message = ('RobotLens skipped dashboard. Check that Robot finished writing a regular XML '
                       'file in a writable folder. On Windows, try a shorter --outputdir. '
                       'Run robotlens analyze --strict separately to investigate.')
        try:
            print(message, file=sys.stderr)
        except Exception:
            pass
