"""Build one pinned RobotLens companion wheel per verified input. Never executes input."""
import argparse
from base64 import urlsafe_b64encode
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from stat import S_IFREG
from zipfile import ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
VERSION = '1.0.0rc7'
NAME = 'robotframework-robotlens'
STEM = NAME.replace('-', '_') + '-' + VERSION
INFO = STEM + '.dist-info'
PINS = {
    'macosx_11_0_arm64': '2c0397dd14887858af9c7035d561800dfcf9d11eb52ca24309e39666b55d40cf',
    'manylinux_2_34_x86_64': 'fdaeacc54509cfcebe563a6b294c8a0bd4866de12bdb0a07fc9fe9a89c0bbba3',
    'win_amd64': '7475aaec892d30c25e3e894bb70abeddb71d41487dc754dd8c3feacd9313dc7d',
}
NOTICES = ('LICENSE', 'THIRD-PARTY.txt', 'RUST-NOTICES.html', 'MINGW-NOTICES.txt')


def build(platform, binary, folder):
    if binary.is_symlink() or not binary.is_file():
        raise ValueError('Expected a regular executable')
    payload = binary.read_bytes()
    if sha256(payload).hexdigest() != PINS[platform]:
        raise ValueError('Unapproved engine for this platform')
    tag = 'py3-none-' + platform
    engine = 'RobotLens/engine' + ('.exe' if platform == 'win_amd64' else '')
    files = {
        **{'RobotLens/' + name: (HERE / name).read_bytes() for name in ('swarm.py','swarm_read.py','swarm.html','review.py','evidence.py')},
        engine: payload,
        'RobotLens/__init__.py': (HERE / 'companion.py').read_bytes(),
        'RobotLens/__main__.py': b'from . import main\nraise SystemExit(main())\n',
        'RobotLens/demo.xml': (ROOT / 'examples/output.xml').read_bytes(),
        INFO + '/entry_points.txt': b'[console_scripts]\nrobotlens = RobotLens:main\n',
        INFO + '/WHEEL': f'Wheel-Version: 1.0\nGenerator: RobotLens\nRoot-Is-Purelib: false\nTag: {tag}\n'.encode(),
    }
    for name in NOTICES:
        files[INFO + '/licenses/' + name] = (ROOT / name).read_bytes()
    licenses = ''.join(f'License-File: {name}\n' for name in NOTICES)
    files[INFO + '/METADATA'] = f"""Metadata-Version: 2.4
Name: {NAME}
Version: {VERSION}
Summary: Find shared failures and slow keywords in Robot Framework output.xml
Requires-Python: >=3.9
License-Expression: MIT
{licenses}Keywords: robotframework,robot,testing,triage
Classifier: Development Status :: 4 - Beta
Classifier: Programming Language :: Rust
Classifier: Programming Language :: Python :: 3
Classifier: Framework :: Robot Framework
Project-URL: Source, https://github.com/lhassa8/robotframework-robotlens
Description-Content-Type: text/markdown

# RobotLens

When many Robot Framework tests fail at once, start with the keyword they have in common. RobotLens reads an existing output.xml, groups related failures, compares runs and highlights repeated waits. Check the evidence in Robot Framework’s log before deciding what to fix.

Run `robotlens demo` to generate a synthetic example locally. For your own results, run the installed command from a trusted directory.

```sh
robotlens review output.xml --html -o review.html
```

Open review.html in a browser. Choose a fresh output name on the next run. To compare two complete runs, use `robotlens review after.xml --baseline before.xml --html -o changes.html`. Repeat --baseline to compare wait history. For one completed RFSwarm scenario use `robotlens swarm DIR --html -o swarm.html`.

Analysis works offline. No Robot installation is required to read an existing report. For automatic reporting, install in the same environment as Robot Framework and run `python -m robot --listener RobotLens tests/` in a trusted project.

**Beta limitations.** This package bundles the RC6 engine. Use native Apple Silicon Python, x86-64 Linux with glibc 2.34+ and libgcc, or x64 Windows. The embedded Mac CLI is signed and notarized. The Windows executable is unsigned. Keep system protections enabled and respect warnings. Keep reports private. A forced stop may leave sensitive temporary files.
""".encode()
    record = INFO + '/RECORD'
    rows = []
    for key, data in files.items():
        token = urlsafe_b64encode(sha256(data).digest()).decode().rstrip('=')
        rows.append(f'{key},sha256={token},{len(data)}\n')
    files[record] = (''.join(rows) + record + ',,\n').encode()
    buffer = BytesIO()
    with ZipFile(buffer, 'w') as archive:
        for key, data in files.items():
            entry = ZipInfo(key, (1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = (S_IFREG | (0o755 if key == engine else 0o644)) << 16
            archive.writestr(entry, data)
    folder.mkdir(exist_ok=True, parents=True)
    dest = folder / f'{STEM}-{tag}.whl'
    with dest.open('xb') as out:
        out.write(buffer.getvalue())
    return dest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', choices=PINS)
    parser.add_argument('binary', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    path = build(args.target, args.binary, args.output)
    print(sha256(path.read_bytes()).hexdigest(), path.name)
