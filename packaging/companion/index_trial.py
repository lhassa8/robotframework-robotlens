"""Rehearse pip selection against a local PEP 503 index. No publication or HTTP server."""
import argparse
from hashlib import sha256
import os
from pathlib import Path
import subprocess
import tempfile
import venv

from build import NAME, PINS, VERSION
from verify import verify

if not __debug__:
    raise SystemExit('Assertions must be enabled')
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('kit', type=Path)
kit = parser.parse_args().kit.resolve()
verify(kit)

with tempfile.TemporaryDirectory(prefix='robotlens-index-') as tmp:
    root = Path(tmp)
    project = root / 'simple' / NAME
    project.mkdir(parents=True)
    links = []
    for wheel in sorted(kit.glob('*.whl')):
        content = wheel.read_bytes()
        (project / wheel.name).write_bytes(content)
        links.append(f'<a href="{wheel.name}#sha256={sha256(content).hexdigest()}" '
                     f'data-requires-python="&gt;=3.9">{wheel.name}</a>')
    (project / 'index.html').write_text('\n'.join(links))
    venv.create(root / 'venv', with_pip=True)
    exe = root / 'venv' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith('PIP_')}
    env['PIP_CONFIG_FILE'] = os.devnull

    def pip(action, *args, fails=False):
        result = subprocess.run([exe, '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check',
                                 '--no-cache-dir', action, '--index-url', project.parent.as_uri() + '/',
                                 '--only-binary=:all:', '--no-deps', *args, f'{NAME}=={VERSION}'],
                                env=env, cwd=root, capture_output=True, timeout=90)
        if fails:
            assert result.returncode and b'No matching distribution' in result.stderr, result.stderr
        else:
            result.check_returncode()

    for target in [*PINS, 'win32', 'macosx_11_0_x86_64', 'manylinux_2_34_aarch64']:
        out = root / target
        pip('download', '--dest', out, '--platform', target, fails=target not in PINS)
        if target in PINS:
            downloaded, = out.glob('*.whl')
            assert downloaded.name.endswith(target + '.whl')
            assert downloaded.read_bytes() == (kit / downloaded.name).read_bytes()
    pip('download', '--dest', root / 'old', '--python-version', '3.8', fails=True)
    pip('install')
    subprocess.run([exe, '-I', '-m', 'RobotLens', 'demo'], cwd=root, check=True, timeout=45)
    assert b'BuiltIn.Fail' in (root / 'robotlens-demo.html').read_bytes()
    print('Local simple index passed platform selection, unsupported targets, Python floor and demo')
