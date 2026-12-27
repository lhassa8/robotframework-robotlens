"""Run with the installed preview interpreter. No external services or Robot needed."""

import argparse
import datetime
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

if not __debug__:
    raise SystemExit("Enable assertions")
ap = argparse.ArgumentParser()
ap.add_argument("--stress", type=int, default=0)
ap.add_argument("--sample", type=Path, help="Keep a synthetic report in a new file")
args = ap.parse_args()


def run(*opts, rc=0):
    p = subprocess.run(
        [sys.executable, "-I", "-m", "RobotLens", "swarm", *map(str, opts)],
        capture_output=True,
        timeout=300,
    )
    assert p.returncode == rc, (p.returncode, p.stderr[:300], p.stdout[:150])
    assert b"PRIVATE_TOKEN" not in p.stdout + p.stderr
    return p.stdout


def make(root, i, robot=1, slow=False, failed=False):
    d = root / f"robot-{robot}-{i}"
    d.mkdir(parents=True)
    f = d / "output.xml"
    start = (
        datetime.datetime(2026, 1, 1) + datetime.timedelta(seconds=(i - 1) * 6)
    ).isoformat()
    s = "FAIL" if failed else "PASS"
    dur = 5 if slow else 1
    f.write_text(
        f'''<robot schemaversion="5"><suite name="Shop" id="s1">
    <meta name="RFS_INDEX">1</meta><meta name="RFS_AGENTNAME">PRIVATE_TOKEN_{robot}</meta>
    <meta name="RFS_ROBOT">{robot}</meta><meta name="RFS_ITERATION">{i}</meta>
    <test name="Pay &lt;/script&gt;&lt;img&gt;" id="s1-t1">
    <kw name="Wait Until Keyword Succeeds" owner="BuiltIn">
    <kw name="Wait For Response"><arg>PRIVATE_TOKEN</arg><status status="FAIL" elapsed="0.2">PRIVATE_TOKEN</status></kw>
    <kw name="Wait For Response"><status status="{s}" elapsed="{dur - 0.3}"/></kw>
    <status status="{s}" elapsed="{dur}"/></kw>
    <kw name="Receipt"><status status="{"NOT RUN" if failed else "PASS"}" elapsed="0"/></kw>
    <status status="{s}" start="{start}" elapsed="{dur}"/></test>
    <status status="{s}"/></suite><statistics><total><stat pass="{int(not failed)}" fail="{int(failed)}" skip="0">All Tests</stat></total><tag/><suite><stat id="s1" name="Shop" pass="{int(not failed)}" fail="{int(failed)}" skip="0">Shop</stat></suite></statistics><errors/></robot>''',
        encoding="utf8",
    )
    return f


def populate(root):
    db = root / "run #1.db"
    with sqlite3.connect(db) as con:
        con.executescript("""
        CREATE TABLE Results(script_index,robot,iteration,agent,result,start_time,end_time);
        CREATE TABLE Metric(ID,Type);
        INSERT INTO Metric VALUES(1,'Scenario');
        CREATE TABLE Metrics(ParentID,Time,Key,Value);
        INSERT INTO Metrics VALUES(1,120,'total_robots','2'),(1,144,'total_robots','3');""")
        for agent in (1, 2):
            for i in range(1, 21):
                failed = agent == 2 and i <= 5
                make(root, i, agent, i > 10, failed)
                con.execute(
                    "INSERT INTO Results VALUES(1,?,?,?,?,?,?)",
                    (
                        agent,
                        i,
                        "PRIVATE_TOKEN_" + str(agent),
                        "FAIL" if failed else "PASS",
                        120 + i,
                        121 + i,
                    ),
                )
    con.close()
    return db


with TemporaryDirectory() as tmp:
    folder = Path(tmp).resolve()
    root = folder / "日本語 [run]"
    root.mkdir()
    db = populate(root)
    before = db.read_bytes()
    base = folder / "baseline"
    make(base, 1)
    opts = (root, "--database", db, "--baseline", base)
    data = run(*opts)
    assert data == run(*opts, "--json")
    j = json.loads(data)
    assert (j["passed"], j["failed"], j["coverage"]["failed_rows"]) == (35, 5, 5)
    assert j["comparison"] and any(
        x["before"]["attempted"] == 1 and x["after"]["attempted"] == 40
        for x in j["comparison"]
    )
    assert j["contrasts"][0]["robots"] == 2 and j["load"][0]["attempted"] == 30
    assert (
        len(j["timeline"]) == 4
        and sum(b["change"] == "slower" for b in j["timeline"]) == 2
    )
    assert (
        max(
            b["peak_at_start"]
            for b in json.loads(run(*opts, "--aligned-clocks"))["timeline"]
        )
        == 2
    )
    assert j["steps"][-1]["not_run"] == 5 and j["steps"][-1]["attempted"] == 35
    assert j["steps"][2]["path"][-1][-1] == 2 and j["steps"][2]["failed"] == 5
    assert all(
        t["retries"] == [0] and t["steps"][0]["self_seconds"] == 0.1
        for i in j["iterations"]
        for t in i["tests"]
    )
    assert (
        j["steps"][1]["failures_in_passed_tests"] == 35
        and len(j["steps"][2]["shifts"]) == 2
    )
    assert j["steps"][0]["p95"] == 5 and db.read_bytes() == before
    report = run(*opts, "--html")
    assert b"</script><img>" not in report and b"\\u003c/script" in report
    if args.sample:
        with args.sample.open("xb") as out:
            out.write(report)
    print(
        "Rates, retries, privacy, clocks, degradation, loads, contrasts, comparison and HTML passed"
    )
    dest = folder / "review.json"

    def writer(_):
        return subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "RobotLens",
                "swarm",
                str(base),
                "-o",
                str(dest),
            ],
            capture_output=True,
        ).returncode

    with ThreadPoolExecutor(max_workers=8) as pool:
        codes = list(pool.map(writer, range(8)))
    assert sorted(codes) == [0] + [2] * 7 and dest.read_bytes() == run(base)
    assert not list(folder.glob(".rl-*"))
    if os.name != "nt":
        assert dest.stat().st_mode & 0o077 == 0
    run(*opts, "-o", dest, rc=2)
    assert dest.read_bytes() == run(base)
    duplicate = make(base, 2)
    duplicate.write_bytes((base / "robot-1-1/output.xml").read_bytes())
    assert len(json.loads(run(base, rc=1))["coverage"]["rejected"]) == 2
    duplicate.write_text("<robot>PRIVATE_TOKEN")
    assert json.loads(run(base, rc=1))["tests"] == 1
    duplicate.write_bytes(b"<!DOCTYPE robot><robot/>")
    assert json.loads(run(base, rc=1))["tests"] == 1
    assert json.loads(run(*opts, rc=1))["partial"]
    if os.name != "nt":
        link = root / "link"
        link.symlink_to(base, target_is_directory=True)
        run(root, rc=2)
        link.unlink()
    (root / "robot-1-1/output.xml").unlink()
    assert json.loads(run(root, "--database", db, rc=1))["coverage"]["missing"] == [
        ["1", "1", "1"]
    ]
    Path(str(db) + "-wal").touch()
    run(root, "--database", db, rc=2)
    evil = root / "view.db"
    con = sqlite3.connect(evil)
    con.execute("CREATE VIEW Results AS SELECT 1")
    con.close()
    run(root, "--database", evil, rc=2)
    run(root, "--database", dest, rc=2)
    for n in ("a", "b"):
        (folder / n / "logs").mkdir(parents=True)
    run(folder, rc=2)
    print(
        "Partial evidence, duplicates, malformed XML, database guards and 8-way publication passed"
    )
    # Older agents without metadata need an unambiguous structured parent folder.
    fallback = folder / "legacy"
    old = make(fallback, 1)
    text = old.read_text(encoding="utf8")
    old.write_text(
        text[: text.index("<meta")] + text[text.index("<test ") :], encoding="utf8"
    )
    assert json.loads(run(fallback, rc=1))["tests"] == 0
    old.parent.rename(fallback / "Run_1_1_1726500000_1_1726500001")
    updated = next(fallback.rglob("output.xml"))
    item = json.loads(run(fallback))
    assert item["iterations"][0]["key"] == ["1", "1", "1"] and not item["timeline"]
    updated.write_text(text.replace('RFS_ROBOT">1', 'RFS_ROBOT">2'), encoding="utf8")
    assert json.loads(run(fallback, rc=1))["tests"] == 0
    updated.write_text(
        text.replace("<robot ", '<robot generator="Rebot 7" '), encoding="utf8"
    )
    assert json.loads(run(fallback, rc=1))["tests"] == 0
    updated.write_text(
        text.replace("2026-01-01T00:00:00", "not-a-time"), encoding="utf8"
    )
    assert json.loads(run(fallback, rc=1))["tests"] == 0
    print(
        "Legacy paths, untrusted grouping, conflicting metadata and invalid dates passed"
    )
    if args.stress:
        big = folder / "big"
        for i in range(1, args.stress + 1):
            make(big, i, failed=i % 3 == 0)
        output = run(big)
        assert json.loads(output)["failed"] == args.stress // 3
        assert output == run(big)
        print(
            args.stress,
            "files twice, deterministic SHA-256",
            hashlib.sha256(output).hexdigest(),
        )
