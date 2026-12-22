"""Check installed companion URL identity. UNC cases never access the network."""
import io
import os
from contextlib import redirect_stderr
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from urllib.parse import unquote, urlsplit

import RobotLens as lens

if not __debug__:
    raise SystemExit('Enable assertions')


def check(url, expected):
    parts = urlsplit(url)
    assert url.isascii() and parts.scheme == 'file' and not parts.query and not parts.fragment
    assert '%3F' not in parts.netloc and ' ' not in url
    decoded = ('//' + parts.netloc + parts.path if parts.netloc else parts.path[1:])
    assert str(PureWindowsPath(unquote(decoded))) == str(expected), url


for codec in ('cp1252', 'ascii'):
    stream = io.TextIOWrapper(io.BytesIO(), encoding=codec, errors='strict')
    for prefix, normal in [('\\\\?\\C:\\', 'C:\\'), ('\\\\?\\UNC\\server\\share\\', '\\\\server\\share\\'),
                           ('\\\\?\\unc\\server\\share\\', '\\\\server\\share\\')]:
        for label in ('résumé', '東京 #100% [試験]', 'a' * 120 + '\\é'):
            end = label + '\\robotlens-2.html'
            path = PureWindowsPath(prefix + end)
            url = lens._display_path(path, stream)
            check(url, PureWindowsPath(normal + end))
            assert lens._display_path(path, io.TextIOWrapper(io.BytesIO(), encoding='utf8')) == str(path)
    for prefix in ('C:\\name.\\', 'C:\\aux\\', 'C:\\..\\', 'Volume{abc}\\', 'UNC\\localhost\\share\\'):
        path = PureWindowsPath('\\\\?\\' + prefix + '東京.html')
        text = lens._display_path(path, stream)
        assert text.isascii() and text.startswith('Escaped path '), text
print('18 URL round trips, UTF-8 controls and 10 unsafe conversions passed')

if os.name == 'nt':
    with TemporaryDirectory() as tmp:
        for label in ('résumé', '東京 #100% [試験]'):
            folder = Path(tmp).resolve() / label
            folder.mkdir()
            source = folder / 'output.xml'
            source.write_bytes((lens._HERE / 'demo.xml').read_bytes())
            for codec, suffix in [('cp1252', ''), ('ascii', '-2')]:
                listener = lens.RobotLens()
                listener.output_file('\\\\?\\' + str(source))
                capture = io.BytesIO()
                with io.TextIOWrapper(capture, encoding=codec, errors='strict') as stream:
                    with redirect_stderr(stream):
                        listener.close()
                    stream.flush()
                    message = capture.getvalue().decode('ascii').strip()
                url = message.removeprefix('RobotLens dashboard: ')
                dest = folder / ('robotlens' + suffix + '.html')
                check(url, dest)
                assert Path(unquote(urlsplit(url).path[1:])).samefile(dest)
                assert b'BuiltIn.Fail' in dest.read_bytes()
    print('Four native Windows listener file identities passed')
else:
    print('SKIP native Windows listener identity')
