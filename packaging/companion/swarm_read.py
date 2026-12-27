"""Bounded evidence extraction. Read only trusted, finished runs."""

import bisect
import datetime as dt
import json
import math
import os
import re
import sqlite3
import stat
import subprocess
from pathlib import Path
from xml.parsers import expat

from . import _ENGINE, _io_path, _linked

MAX_FILES = 10000
MAX_CALLS = 250000
MAX_BYTES = 128 * 1024**2
MAX_TESTS = 40000
FIELDS = ("RFS_INDEX", "RFS_ROBOT", "RFS_ITERATION")
FOLDER = re.compile(r".+_(\d+)_(\d+)_\d+_(\d+)_\d+$")
META = (*FIELDS, "RFS_AGENTNAME")


class Invalid(Exception):
    """Safe diagnostics only. Never echo XML, SQL or OS exception text."""


def local(path):
    p = Path(path).absolute()
    if any(_linked(q) for q in p.parents):
        raise Invalid("Linked ancestor")
    p = _io_path(Path(os.path.abspath(p)))
    if any(_linked(q) for q in (*p.parents, p)):
        raise Invalid("Linked paths and reparse points are unsupported")
    return p


def discover(root):
    if not root.is_dir():
        raise Invalid("Expected a scenario directory")
    files, stack, entries, roots = [], [root], 0, set()
    while stack:
        folder = stack.pop()
        if folder.name.lower() == "logs":
            roots.add(folder.parent)
        for path in folder.iterdir():
            entries += 1
            if entries > 200000 or len(path.relative_to(root).parts) > 40:
                raise Invalid("Discovery limit exceeded")
            if _linked(path):
                raise Invalid("Scenario contains a linked entry")
            if path.is_dir():
                stack.append(path)
            elif path.name.lower() == "output.xml" or path.name.lower().endswith(
                "_output.xml"
            ):
                if not stat.S_ISREG(path.stat().st_mode):
                    raise Invalid("Expected regular files")
                files.append(path)
                if len(files) > MAX_FILES:
                    raise Invalid("File count limit exceeded")
    if not files:
        raise Invalid("No output.xml or *_output.xml files found")
    if len(roots) > 1 or (roots and root not in roots and root.name.lower() != "logs"):
        raise Invalid("Select a single scenario root")
    return sorted(files)


def db_rows(path, root):
    path = local(path)
    if (
        path.parent != root
        or not path.is_file()
        or any(Path(str(path) + s).exists() for s in ("-wal", "-journal", "-shm"))
    ):
        raise Invalid("Select a closed scenario database in the scenario root")
    uri_path = path
    if os.name == "nt" and str(path)[2:4].startswith("?"):
        # SQLite accepts local drive file URIs, not the extended Windows prefix.
        if not re.match(r"^[a-zA-Z]:", str(path)[4:]):
            raise Invalid("Local database required")
        uri_path = Path(str(path)[4:])
    con = sqlite3.connect(uri_path.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        con.execute("PRAGMA trusted_schema=OFF")
        con.execute("PRAGMA query_only=ON")
        if hasattr(con, "setlimit"):
            con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4 * 1024 * 1024)
        if con.execute(
            "SELECT type FROM sqlite_master WHERE lower(name)='results'"
        ).fetchall() != [("table",)]:
            raise Invalid("Expected a Results table")
        records = {}
        for n, (group, robot, iteration, agent, result, start, end) in enumerate(
            con.execute(
                "SELECT script_index,robot,iteration,agent,result,start_time,end_time FROM Results"
            )
        ):
            key = tuple(str(x) for x in (group, robot, iteration))
            if (
                n >= 2000000
                or not all(re.fullmatch("[0-9]{1,16}", x) for x in key[:2])
                or not re.fullmatch("[0-9]{1,16}(_[0-9]{1,16})?", key[2])
            ):
                raise Invalid("Invalid or oversized Results table")
            row = records.setdefault(
                key, dict(rows=0, fail=0, agents=set(), start=None, end=None)
            )
            if (
                len(records) > MAX_FILES
                or not isinstance(agent, str)
                or len(agent) > 256
            ):
                raise Invalid("Unsupported database identity")
            row["agents"].add(agent)
            row["rows"] += 1
            row["fail"] += result == "FAIL"
            if (
                result in ("PASS", "FAIL")
                and all(
                    isinstance(x, (int, float)) and math.isfinite(x)
                    for x in (start, end)
                )
                and 0 < start <= end < 253402300800
            ):
                row["start"] = min(row["start"] or start, start)
                row["end"] = max(row["end"] or end, end)

        # Only prior samples within 15 seconds of the first reported transaction.
        tables = {
            x[0].lower()
            for x in con.execute("SELECT name FROM sqlite_master WHERE type='table'")
        }
        if {"metrics", "metric"} <= tables:
            samples = {}
            for i, (time, value) in enumerate(
                con.execute("""SELECT m.Time,m.Value FROM Metrics m
                JOIN Metric p ON p.ID=m.ParentID WHERE p.Type='Scenario' AND m.Key='total_robots'""")
            ):
                if i >= 500000:
                    raise Invalid("Metric limit exceeded")
                if (
                    isinstance(time, (int, float))
                    and math.isfinite(time)
                    and re.fullmatch("[0-9]{1,9}", str(value))
                ):
                    samples[time] = (
                        int(value)
                        if samples.get(time, int(value)) == int(value)
                        else None
                    )
            keys = sorted(samples)
            for row in records.values():
                if row["start"] is None:
                    continue
                j = bisect.bisect_right(keys, row["start"]) - 1
                if (
                    j >= 0
                    and row["start"] - keys[j] <= 15
                    and samples[keys[j]] is not None
                ):
                    row.update(
                        robots=samples[keys[j]],
                        sample_age=round(row["start"] - keys[j], 3),
                    )
        return records
    finally:
        con.close()


def timestamp(s):
    if not s:
        return None
    if " " in s and "-" not in s:
        return dt.datetime.strptime(s, "%Y%m%d %H:%M:%S.%f")
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def timing(attrs):
    start = timestamp(attrs.get("start") or attrs.get("starttime"))
    end = timestamp(attrs.get("endtime"))
    value = attrs.get("elapsed")
    secs = (
        float(value)
        if value
        else (end - start).total_seconds()
        if start and end
        else None
    )
    if secs is not None and (not math.isfinite(secs) or secs < 0 or secs > 31536000):
        raise Invalid("Invalid duration")
    return start.isoformat() if start else None, secs


def category(name):
    k = name.lower().replace(" ", "").replace("_", "")
    if k == "sleep":
        return "sleep"
    if k == "waituntilkeywordsucceeds":
        return "retry"
    if k.startswith(("waituntil", "waitfor")):
        return "wait"
    return "other"


def parse(stream, remaining, *, swarm=True, codes=False):
    """Keep only names, status and timing. Stream past log bodies and arguments."""
    stack = []
    suites = []
    calls = []
    tests = []
    meta = {}
    capture = None
    current = None
    count = 0

    def begin(tag, a):
        nonlocal current, capture, count
        if len(stack) > 256:
            raise Invalid("XML depth limit")
        node = {"tag": tag}
        if swarm and tag == "robot" and "rebot" in a.get("generator", "").lower():
            raise Invalid("Merged or reprocessed input")
        if tag == "suite":
            suites.append(a.get("name", ""))

        elif swarm and tag in ("meta", "metadata") and a.get("name") in META:
            capture = [a["name"], ""]
        elif tag == "test":
            if current is not None:
                raise Invalid("Nested test")
            current = dict(
                suite=list(suites), test=a.get("name", ""), id=a.get("id", ""), steps=[]
            )
            if sum(map(len, suites)) + len(current["test"]) + len(current["id"]) > 2048:
                raise Invalid("Name limit")
        elif tag == "kw" and current is not None:
            count += 1
            if count > remaining:
                raise Invalid("Keyword limit")
            name = a.get("name", "")
            owner = a.get("owner", a.get("library", ""))
            kind = a.get("type", "KEYWORD")
            label = (kind, owner, name)
            parent = calls[-1] if calls else current
            seen = parent.setdefault("_seen", {})
            seen[label] = seen.get(label, 0) + 1
            item = dict(
                name=name,
                owner=owner,
                kind=kind,
                occurrence=seen[label],
                parent=parent.get("index"),
                index=len(current["steps"]),
                category=category(name),
                children=0.0,
                unknown=False,
            )
            if len(name) + len(owner) + len(kind) > 512 or len(calls) > 64:
                raise Invalid("Keyword path limit")
            if any(
                n["tag"] in ("try", "if", "for", "while", "iter", "branch")
                for n in stack
            ):
                item["control_flow"] = True
            calls.append(item)
            current["steps"].append(item)
        elif (
            tag == "status"
            and current is not None
            and stack
            and stack[-1]["tag"] in ("test", "kw")
        ):
            target = calls[-1] if stack[-1]["tag"] == "kw" else current
            if not swarm and stack[-1]["tag"] == "kw" and a.get("status") == "FAIL":
                node["message"] = ""
            target["status"] = a.get("status")
            target["start"], target["seconds"] = timing(a)
        if (
            not swarm
            and tag == "msg"
            and a.get("level") == "FAIL"
            and calls
            and stack
            and stack[-1]["tag"] == "kw"
        ):
            node["message"] = ""
        stack.append(node)

    def chars(s):
        if stack and "message" in stack[-1]:
            stack[-1]["message"] = (stack[-1]["message"] + s[:513])[:513]
        if capture is not None:
            if len(capture[1]) + len(s) > 256:
                raise Invalid("Metadata limit")
            capture[1] += s

    def finish(tag):
        nonlocal current, capture
        node = stack.pop()
        if "message" in node:
            from .evidence import classify

            signal = classify(node["message"], codes and len(node["message"]) <= 512)
            if signal:
                calls[-1]["signal"] = signal
        if tag == "suite":
            suites.pop()
        if tag in ("meta", "metadata") and capture is not None:
            name, value = capture
            if meta.setdefault(name, value) != value:
                raise Invalid("Conflicting metadata")
            capture = None
        if tag == "kw" and current is not None:
            item = calls.pop()
            item.pop("_seen", None)
            if item.get("status") != "FAIL":
                item.pop("signal", None)
            if item.get("status") not in ("PASS", "FAIL", "SKIP", "NOT RUN"):
                raise Invalid("Missing keyword status")
            t = item["seconds"]
            child = item.pop("children")
            unknown = item.pop("unknown")
            item["self_seconds"] = (
                None if unknown or t is None else round(max(0, t - child), 6)
            )
            if calls and item["status"] != "NOT RUN":
                if t is None:
                    calls[-1]["unknown"] = True
                else:
                    calls[-1]["children"] += t
        if tag == "test":
            current.pop("_seen", None)
            if len(tests) >= MAX_TESTS:
                raise Invalid("Test limit")
            tests.append(current)
            current = None

    def reject(*_):
        raise Invalid("DTD unsupported")

    parser = expat.ParserCreate()
    parser.StartDoctypeDeclHandler = reject
    parser.StartElementHandler = begin
    parser.EndElementHandler = finish
    parser.CharacterDataHandler = chars
    parser.ParseFile(stream)
    return meta, tests, count


def identity(path, meta):
    match = FOLDER.fullmatch(path.parent.name)
    key = tuple(meta.get(k, "") for k in FIELDS)
    if any(key):
        if not all(re.fullmatch("[0-9]{1,16}", s) for s in key) or (
            match and match.groups() != key
        ):
            raise Invalid("Ambiguous iteration identity")
        return key
    if match:
        return match.groups()
    raise Invalid("Missing RFSwarm identity")


def read(path, remaining):
    before = path.stat()
    if before.st_size > MAX_BYTES:
        raise Invalid("XML size limit")
    result = subprocess.run(
        [
            str(_ENGINE),
            "summary",
            "--strict",
            "--json",
            "--max-depth",
            "256",
            "--max-tests",
            str(MAX_TESTS),
            str(path),
        ],
        capture_output=True,
        timeout=90,
    )
    if result.returncode:
        if b"execution error" in result.stderr:
            raise Invalid("Robot execution error")
        if b"incomplete Robot XML" in result.stderr:
            raise Invalid("Incomplete XML")
        raise Invalid("Strict validation failed")
    totals = json.loads(result.stdout)
    with path.open("rb") as stream:
        meta, tests, n = parse(stream, remaining)
    after = path.stat()
    if (before.st_mtime_ns, before.st_size, before.st_ino) != (
        after.st_mtime_ns,
        after.st_size,
        after.st_ino,
    ):
        raise Invalid("Changed during analysis")
    if (
        not tests
        or any(t.get("status") not in ("PASS", "FAIL", "SKIP") for t in tests)
        or len(tests) != totals["total"]
        or any(
            sum(t["status"] == s for t in tests) != totals[s.lower()]
            for s in ("PASS", "FAIL", "SKIP")
        )
    ):
        raise Invalid("Independent outcome check failed")
    return identity(path, meta), meta.get("RFS_AGENTNAME"), tests, n
