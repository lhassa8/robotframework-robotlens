"""Check local, pinned RFSwarm fixtures and optionally an independent completed trial."""

import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from robot.api import ExecutionResult
from rfswarm_reporter.ReporterBase import ReporterBase

if not __debug__:
    raise SystemExit("Enable assertions")
ap = argparse.ArgumentParser()
ap.add_argument("roots", type=Path, nargs="+")
ap.add_argument("--trial", type=Path, help="Database of a finished trial.rfs scenario")
args = ap.parse_args()
files = [
    f.resolve() for d in args.roots for f in d.rglob("*") if f.suffix in (".db", ".xml")
]


def inventory():
    return sha256(
        b"".join(sorted(sha256(p.read_bytes()).digest() for p in files))
    ).hexdigest()


pin = "7ce5981959b872f9482877a3d832d845dabdb21b2baf0ca161ed2ba7269e894b"
assert len(files) == 520 and inventory() == pin


class Settings:
    """Run the real Reporter's Error Details query without a UI or time filters."""

    def debugmsg(self, *args):
        pass

    def rt_setting_get_starttime(self, id):
        return 0

    rt_setting_get_endtime = rt_setting_get_starttime

    def rt_errors_set_sql(self, *args):
        pass


def check(db):
    p = subprocess.run(
        [
            sys.executable,
            "-I",
            "-m",
            "RobotLens",
            "swarm",
            str(db.parent),
            "--database",
            str(db),
        ],
        capture_output=True,
        timeout=240,
    )
    assert p.returncode in (0, 1), p.stderr
    r = json.loads(p.stdout)
    assert r["partial"] == bool(p.returncode)
    for entry in r["iterations"]:
        suite = ExecutionResult(str(db.parent / entry["source"])).suite
        assert [(t.name, t.status) for t in suite.all_tests] == [
            (t["test"], t["status"]) for t in entry["tests"]
        ]
    return r


def reporter(db):
    con = sqlite3.connect(db.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        return con.execute(
            ReporterBase.rt_errors_generate_sql(Settings(), 0)
        ).fetchall()
    finally:
        con.close()


totals = Counter()
for db in sorted(f for f in files if f.suffix == ".db"):
    r = check(db)
    c = r["coverage"]
    totals.update(
        dict(
            databases=1,
            files=c["files"],
            accepted=c["accepted"],
            tests=r["tests"],
            failed=r["failed"],
        )
    )
    totals.update(msg for _, msg in c["rejected"])
    if db.stem == "20230728_154253_Odoo-demo":
        rows = reporter(db)
        assert (
            len(rows) == c["failed_rows"] == 27
            and r["failed"] == 22
            and r["passed"] == 8
        )
        assert len({tuple(row[2:5]) for row in rows}) == 22
        assert len(r["symptoms"][0]["tests"]) == 20
        steps = [
            x
            for x in r["steps"]
            if r["series"][x["series"]][-1] == "Odoo Deliveries"
            and x["path"][0][2] == "Odoo Open Inventory"
            and x["path"][-1][2:] == ["Wait Until Page Contains", 2]
        ]
        assert len(steps) == 1
        x = steps[0]
        assert x["attempted"] == 10 and x["failed"] == 4 and x["spread"]
        t, k = x["examples"]["slow"]
        assert [test for i in r["iterations"] for test in i["tests"]][t]["steps"][k][
            "seconds"
        ] == 95.9
        print("Odoo Reporter query, nested wait and success controls passed")
print(totals)
assert totals == Counter(
    {
        "databases": 20,
        "files": 500,
        "accepted": 266,
        "tests": 268,
        "failed": 167,
        "Incomplete XML": 170,
        "Robot execution error": 60,
        "Conflicting agent": 4,
    }
)
assert inventory() == pin
if args.trial:
    db = args.trial.resolve()
    r = check(db)
    assert (
        not r["partial"]
        and r["passed"]
        and r["failed"]
        and r["failed"] == len(reporter(db))
    )
    for entry in r["iterations"]:
        assert (entry["tests"][0]["status"] == "FAIL") == (
            int(entry["key"][2]) % 3 == 0
        )
    print("Live trial replay", r["tests"], r["failed"])
