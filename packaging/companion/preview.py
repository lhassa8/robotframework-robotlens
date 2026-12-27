"""Repackage the verified beta engine locally, without executing or publishing it."""

import argparse
import hashlib
from pathlib import Path
import tempfile
import zipfile
from build import build, PINS, ROOT


def preview(wheel, folder):
    pins = (ROOT / "beta-requirements.txt").read_text("ascii").split()
    version = pins[0].split("==")[1]
    targets = [
        p
        for p in PINS
        if wheel.name == f"robotframework_robotlens-{version}-py3-none-{p}.whl"
    ]
    if (
        len(targets) != 1
        or wheel.is_symlink()
        or not wheel.is_file()
        or wheel.stat().st_size > 10_000_000
    ):
        raise ValueError("Expected a supported regular beta wheel")
    data = wheel.read_bytes()
    if "--hash=sha256:" + hashlib.sha256(data).hexdigest() not in pins:
        raise ValueError("Beta wheel hash mismatch")
    target = targets[0]
    from io import BytesIO

    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(BytesIO(data)) as z:
        binary = Path(tmp) / "input"
        binary.write_bytes(
            z.read("RobotLens/engine" + (".exe" if target == "win_amd64" else ""))
        )
        path = build(target, binary, folder)
    print(hashlib.sha256(path.read_bytes()).hexdigest(), path.name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    preview(args.wheel, args.folder)
