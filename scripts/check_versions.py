"""Run the complete Robot compatibility matrix against one locked native build."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import tempfile

VERSIONS = (
    "4.0.3", "4.1.3", "5.0", "5.0.1", "6.0.2", "6.1", "6.1.1",
    "7.0.1", "7.1.1", "7.2.2", "7.3.2", "7.4.2", "7.5", "7.5.1",
)
TEST = Path(__file__).resolve().parents[1] / "tests" / "compatibility.py"


def check(binary, version, wheelhouse):
    with tempfile.TemporaryDirectory(prefix="robotlens-rf-") as directory:
        install = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
                   "--no-input", "--no-deps", "--only-binary=:all:", "--target", directory]
        if wheelhouse:
            install.extend(["--no-index", "--find-links", str(wheelhouse)])
        subprocess.run([*install, f"robotframework=={version}"], check=True, timeout=150)
        # Ignore user and system site-packages even when Robot is already installed.
        env = dict(os.environ, PYTHONPATH=directory, PYTHONDONTWRITEBYTECODE="1")
        subprocess.run([sys.executable, "-S", str(TEST), str(binary), version],
                       env=env, check=True, timeout=240)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path)
    parser.add_argument("--wheelhouse", type=Path, help="Use only local Robot wheels")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Enable Python assertions")
    binary = args.binary.resolve(strict=True)
    errors = []
    for version in VERSIONS:
        print(f"Checking Robot Framework {version}", flush=True)
        try:
            check(binary, version, args.wheelhouse)
        except (subprocess.SubprocessError, OSError) as exc:
            print(f"{version} failed – {exc}", file=sys.stderr)
            errors.append(version)
    if errors:
        raise SystemExit("Failed Robot versions " + ", ".join(errors))
    print(f"All {len(VERSIONS)} Robot versions passed")


if __name__ == "__main__":
    main()
