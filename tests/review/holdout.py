"""Replay local copies of public XML. Never download or run project code."""

from collections import Counter
import csv
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from robot.api import ExecutionResult


def cases(suite, path=()):
    path += (suite.name,)
    for test in suite.tests:
        yield path, test.name, test.id, test.status
    for child in suite.suites:
        yield from cases(child, path)


def run(*args):
    return subprocess.run(
        [sys.executable, "-I", "-m", "RobotLens", *args],
        timeout=60,
        capture_output=True,
    )


def replay(root, row):
    path = root / row["cohort"] / (row["sample"] + ".xml")
    assert hashlib.sha256(path.read_bytes()).hexdigest() == row["sha256"], path.name
    result = run("review", path)
    if row["result"] == "refused":
        assert (
            result.returncode == 2
            and not result.stdout
            and b"Traceback" not in result.stderr
        )
        return 0
    assert result.returncode == 0 and row["result"] == "matched"
    doc = json.loads(result.stdout)
    tests = doc["iterations"][0]["tests"]
    assert Counter(
        (tuple(t["suite"]), t["test"], t["id"], t["status"]) for t in tests
    ) == Counter(cases(ExecutionResult(str(path)).suite))
    assert (len(tests), doc["failed"]) == (int(row["tests"]), int(row["failed"]))
    assert doc["lead"]["kind"] == row["lead"]
    advisor = run("advise", "--strict", "--json", path)
    assert advisor.returncode == 0
    assert doc["advisor"]["findings"] == [
        {k: item[k] for k in ("subject", "kind", "action", "evidence")}
        for item in json.loads(advisor.stdout)["findings"]
    ]
    return len(tests)


if __name__ == "__main__":
    if not __debug__ or len(sys.argv) != 2:
        raise SystemExit("Run with assertions enabled and a local fixture root")
    counts = Counter()
    with Path(__file__).with_suffix(".csv").open(encoding="utf8") as data:
        for record in csv.DictReader(data):
            counts[record["result"]] += 1
            if record["result"] != "unavailable":
                counts["tests"] += replay(Path(sys.argv[1]), record)
    assert counts == Counter(matched=91, refused=17, unavailable=2, tests=585)
    print(counts)
