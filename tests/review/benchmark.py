"""Recheck pinned public snapshots against Robot and assert the first recommendation.
Usage: python -I tests/review/benchmark.py PRIVATE_XML_CACHE
No network, test execution, log output or report collection.
"""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from robot.api import ExecutionResult

if not __debug__:
    raise SystemExit("Enable assertions")
root = Path(sys.argv[1]).resolve()
with Path(__file__).with_name("reports.csv").open(encoding="utf8") as f:
    rows = list(csv.DictReader(f))


def records(suite, prefix=()):
    path = prefix + (suite.name,)
    for t in suite.tests:
        yield path, t.name, t.id, t.status
    for child in suite.suites:
        yield from records(child, path)


def check(name, *args, accepted=True):
    p = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "RobotLens",
            "review",
            root / (name + ".xml"),
            *args,
        ],
        capture_output=True,
        timeout=180,
    )
    if not accepted:
        assert p.returncode == 2 and not p.stdout and b"Traceback" not in p.stderr, name
        return
    assert p.returncode == 0 and not p.stderr, name
    d = json.loads(p.stdout)
    assert d["advisor"]["available"], name
    return d


def baselines(names):
    return [arg for n in names for arg in ("--baseline", root / (n + ".xml"))]


seen = set()
total = Counter()
ci = []
for r in rows:
    p = root / (r["id"] + ".xml")
    assert (
        not p.is_symlink() and hashlib.sha256(p.read_bytes()).hexdigest() == r["sha256"]
    ), r["id"]
for r in rows:
    n = r["id"]
    d = check(n, accepted=r["status"] == "accepted")
    if not d:
        total["refused"] += 1
        continue
    assert (d["tests"], d["failed"]) == (int(r["tests"]), int(r["failed"])), n
    tests = d["iterations"][0]["tests"]
    assert Counter(
        (tuple(t["suite"]), t["test"], t["id"], t["status"]) for t in tests
    ) == Counter(records(ExecutionResult(str(root / (n + ".xml"))).suite)), n
    if r["sha256"] not in seen:
        seen.add(r["sha256"])
        total["outcomes"] += len(tests)
    lead = d["lead"]
    if n == "p105":
        assert "Open Application" in lead["title"] and d["secondary"] == {
            "diagnostics": 16,
            "teardown": 16,
        }
        assert (
            d["failure_groups"][0]["phase"] == "Setup"
            and d["signals"]["Connection error"] == 16
        )
    if n == "p85":
        g = d["failure_groups"][0]
        assert (
            g["tests"] == 12
            and g["caller"] == "Se Connecter"
            and g["uncertain"]
            and "12 of 15" in lead["title"]
        )
    if n == "p77":
        assert "Comparison 200 vs 400" not in json.dumps(d)
        assert (
            "Comparison 200 vs 400 in 8 of 9"
            in check(n, "--status-codes")["lead"]["title"]
        )
    if n in ("p69", "p70"):
        assert "Connection error in 45 of 45" in lead["title"]
    if n == "p51":
        assert "HTTP error in 25 of 36" in lead["title"]
    if n == "bp104":
        assert lead["kind"] == "override" and d["coverage"]["overrides"] == 2
    if r["group"] == "CI":
        ci.append(n)
    print(n, lead["kind"], flush=True)
    del tests, d
    if r["baseline"]:
        j = check(n, *baselines([r["baseline"]]))
        assert j["changes"]["matched"] == int(r["matched"]) and j["changes"][
            "regressed"
        ] == int(r["regressed"]), n
        if n == "p105":
            assert (
                "6 previously passing tests now fail at Open Application"
                in j["lead"]["title"]
            )
        total["pairs"] += 1
        total["wait change"] += j["lead"]["kind"] == "wait_change"
        del j
for family in (ci[:10], ci[10:]):
    assert len(family) >= 4
    doc = check(family[-1], *baselines(family[-4:-1][::-1]))
    print(
        family[-1],
        doc["lead"]["kind"],
        len(doc["wait_history"]["observations"]),
        doc["wait_history"]["unmatched"],
    )
    assert doc["lead"]["kind"] == "observed"
    del doc
assert (
    len(seen) == 79
    and total["outcomes"] == 7462
    and total["pairs"] == 26
    and total["refused"] == 9
)
print(total)
