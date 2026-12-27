"""Exercise the preview on real Robot output from each local pinned wheel."""

import sys
import subprocess
import os
import json
import tempfile
from pathlib import Path

if not __debug__:
    raise SystemExit("Enable assertions")
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from check_versions import VERSIONS

for version in VERSIONS:
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        lib = root / "lib"
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "pip",
                "install",
                "--no-index",
                "--disable-pip-version-check",
                "--no-deps",
                "--only-binary=:all:",
                "--find-links",
                sys.argv[1],
                "--target",
                str(lib),
                "robotframework==" + version,
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
        f = root / "trial.robot"
        f.write_text(
            "*** Test Cases ***\nCheckout\n    Fail    Deliberate failure\n",
            encoding="utf8",
        )
        d = root / "scenario"
        p = subprocess.run(
            [
                sys.executable,
                "-S",
                "-m",
                "robot",
                "--metadata",
                "RFS_INDEX:1",
                "--metadata",
                "RFS_ROBOT:1",
                "--metadata",
                "RFS_ITERATION:1",
                "--outputdir",
                str(d),
                "--report",
                "NONE",
                "--log",
                "NONE",
                str(f),
            ],
            env=dict(os.environ, PYTHONPATH=str(lib)),
            capture_output=True,
            cwd=root,
        )
        assert p.returncode == 1 and (d / "output.xml").exists(), p.stderr
        result = subprocess.run(
            [sys.executable, "-I", "-m", "RobotLens", "swarm", str(d)],
            capture_output=True,
        )
        j = json.loads(result.stdout)
        assert (
            result.returncode == 0
            and j["tests"] == j["failed"] == 1
            and j["symptoms"][0]["name"] == "Fail"
        ), j["coverage"]
        review = subprocess.run(
            [sys.executable, "-I", "-m", "RobotLens", "review", str(d / "output.xml")],
            capture_output=True,
            check=True,
        )
        doc = json.loads(review.stdout)
        assert doc["tests"] == doc["failed"] == 1
        assert doc["lead"]["kind"] == "failure", doc["lead"]
        print(version, "passed")
