"""Use real Robot output to check competing suite and test failures."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

if not __debug__:
    raise SystemExit("Enable assertions")
ap = argparse.ArgumentParser()
ap.add_argument("--sample", type=Path)
args = ap.parse_args()

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()

    def run(*argv, rc=0):
        p = subprocess.run(
            [sys.executable, "-I", "-m", *argv],
            cwd=root,
            capture_output=True,
            timeout=30,
        )
        assert p.returncode == rc, p.stderr[:120]
        return p.stdout

    for n, m in [(1, 0), (1, 3), (16, 2)]:
        (root / "authentication.robot").write_text(
            """*** Settings ***
Suite Setup    Connect to identity service
*** Keywords ***
Connect to identity service
    Fail    PRIVATE_DETAIL
*** Test Cases ***
"""
            + "".join(f"Account {i}\n    No Operation\n" for i in range(n)),
            encoding="utf8",
        )
        files = ["authentication.robot"]
        if m:
            (root / "checkout.robot").write_text(
                "*** Test Cases ***\n"
                + "".join(
                    f"Order {i}\n    Should Be Equal    green    red\n"
                    for i in range(m)
                ),
                encoding="utf8",
            )
            files.append("checkout.robot")
        run(
            "robot",
            "--name",
            "Store",
            "--log",
            "NONE",
            "--report",
            "NONE",
            *files,
            rc=n + m,
        )
        raw = run("RobotLens", "review")
        assert b"PRIVATE_DETAIL" not in raw
        d = json.loads(raw)
        assert d["failed"] == n + m and d["advisor"]["suite_setup"]["affected"] == n
        if n > m:
            assert d["lead"]["kind"] == "suite_setup" and d["lead"]["example"] is None
            assert f"{n} of {n + m}" in d["lead"]["title"]
        else:
            assert d["lead"]["kind"] == "failure"
    html = run("RobotLens", "review", "--html")
    assert b"PRIVATE_DETAIL" not in html
    if args.sample:
        with args.sample.open("xb") as f:
            f.write(html)
print("Suite setup only, minority and dominant group passed")
