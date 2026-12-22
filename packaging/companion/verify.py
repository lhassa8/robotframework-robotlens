"""Offline check of a complete wheel set against reviewed repository inputs."""
import argparse
import csv
import io
import tempfile
import sys
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from build import INFO, PINS, STEM, build


def verify(folder):
    expected = {f'{STEM}-py3-none-{platform}.whl' for platform in PINS}
    if {p.name for p in folder.glob('*.whl')} != expected:
        raise ValueError('Expected exactly one wheel for every approved platform')
    for platform in PINS:
        wheel = folder / f'{STEM}-py3-none-{platform}.whl'
        if wheel.is_symlink() or not wheel.is_file() or wheel.stat().st_size > 10_000_000:
            raise ValueError('Unexpected wheel type or size')
        data = wheel.read_bytes()
        with ZipFile(io.BytesIO(data)) as archive, tempfile.TemporaryDirectory() as temp:
            files = archive.infolist()
            if len(files) != 12 or sum(f.file_size for f in files) > 10_000_000:
                raise ValueError('Unexpected member count or uncompressed size')
            names = archive.namelist()
            if len(set(names)) != len(names) or archive.testzip():
                raise ValueError('Duplicate or damaged member')
            record = INFO + '/RECORD'
            rows = list(csv.reader(io.StringIO(archive.read(record).decode())))
            if len(rows) != len(names) or set(row[0] for row in rows) != set(names):
                raise ValueError('Bad RECORD inventory')
            for name, token, length in rows:
                payload = archive.read(name)
                digest = urlsafe_b64encode(sha256(payload).digest()).decode().rstrip('=')
                target = ('', '') if name == record else ('sha256=' + digest, str(len(payload)))
                if (token, length) != target:
                    raise ValueError('Incorrect RECORD hash or size')
            binary = Path(temp) / 'input'
            key = 'RobotLens/engine' + ('.exe' if platform == 'win_amd64' else '')
            binary.write_bytes(archive.read(key))
            if build(platform, binary, Path(temp)).read_bytes() != data:
                raise ValueError('Wheel differs from the approved build recipe')
        print(sha256(data).hexdigest(), wheel.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    verify(parser.parse_args().folder)
