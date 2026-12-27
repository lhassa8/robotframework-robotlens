"""Replay the historical public study from a verified local cache."""

import json
import sys
import subprocess
import hashlib
from collections import Counter
from pathlib import Path
from robot.api import ExecutionResult


def rows(suite, parent=()):
    names = parent + (suite.name,)
    for t in suite.tests:
        yield names, t.name, t.id, t.status
    for child in suite.suites:
        yield from rows(child, names)


if not __debug__:
    raise SystemExit("Enable assertions")
totals = Counter()
for r in json.loads(Path(sys.argv[1]).read_text()):
    name = r["sample"] + "-" + str(r["i"])
    p = Path(sys.argv[2], name + ".xml")
    raw = p.read_bytes()
    assert hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest() == r["blob"]
    result = subprocess.run(
        [sys.executable, "-I", "-m", "RobotLens", "review", p],
        capture_output=True,
        timeout=60,
    )
    if result.returncode:
        assert result.returncode == 2 and not result.stdout
        if "reject" not in r:
            print("extra refusal", name, result.stderr[:120])
        totals["expected" if "reject" in r else "extra"] += 1
        continue
    assert "reject" not in r
    doc = json.loads(result.stdout)
    tests = doc["iterations"][0]["tests"]
    assert Counter(
        (tuple(t["suite"]), t["test"], t["id"], t["status"]) for t in tests
    ) == Counter(rows(ExecutionResult(str(p)).suite)), name
    totals["verified"] += 1
    totals["tests"] += len(tests)
    totals["lead " + doc["lead"]["kind"]] += 1
    if name in ["large-46", "large-52", "large-32", "large-85"]:
        print(name, doc["lead"]["kind"], doc["coverage"]["overrides"], doc["failed"])
print(totals)
assert (totals["verified"], totals["expected"], totals["extra"], totals["tests"]) == (
    175,
    20,
    0,
    2008,
)
