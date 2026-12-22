"""Assemble an offline pip directory from a complete, verified wheel set."""
import argparse
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory

from build import HERE, ROOT, NAME, VERSION
from verify import verify


def assemble(wheels, out):
    # Publish only a complete directory. Keep unrelated files out of the kit.
    if out.exists() or out.is_symlink():
        raise FileExistsError(out)
    with TemporaryDirectory(dir=out.parent) as tmp:
        stage = Path(tmp) / 'bundle'
        stage.mkdir()
        for wheel in wheels.glob('*.whl'):
            if wheel.is_symlink() or not wheel.is_file() or wheel.stat().st_size > 10_000_000:
                raise ValueError('Unexpected wheel type or size')
            (stage / wheel.name).write_bytes(wheel.read_bytes())
        verify(stage)
        for name in ('demo.robot', 'acceptance.py', 'redirected.py', 'concurrency.py'):
            (stage / name).write_bytes((HERE / name).read_bytes())
        (stage / 'README.md').write_bytes((HERE / 'INSTALL.md').read_bytes())
        (stage / 'LICENSE').write_bytes((ROOT / 'LICENSE').read_bytes())

        def digest(path):
            return sha256(path.read_bytes()).hexdigest()

        hashes = ''.join(' --hash=sha256:' + digest(w) for w in sorted(stage.glob('*.whl')))
        (stage / 'requirements.txt').write_bytes(f'{NAME}=={VERSION}{hashes}\n'.encode())
        manifest = ''.join(f'{digest(p)}  {p.name}\n' for p in sorted(stage.iterdir()))
        (stage / 'SHA256SUMS.txt').write_bytes(manifest.encode())
        stage.rename(out)
        print(digest(out / 'SHA256SUMS.txt'), 'SHA256SUMS.txt')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('wheels', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    assemble(args.wheels, args.output)
