"""Investigation of a single completed RFSwarm scenario."""

import argparse
import bisect
import datetime as dt
import json
import math
import os
import sqlite3
import subprocess
import sys
import tempfile
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
from xml.parsers.expat import ExpatError

from .swarm_read import MAX_CALLS, MAX_TESTS, Invalid, db_rows, discover, local, read


def scenario(folder, database=None):
    from . import _ENGINE

    if not _ENGINE.is_file() or not os.access(_ENGINE, os.X_OK):
        raise Invalid("Engine unavailable")
    root = local(folder)
    files = discover(root)
    db = db_rows(database, root) if database else {}
    accepted = {}
    rejected = []
    duplicates = set()
    agents = {}
    remaining = MAX_CALLS
    total = 0
    for path in files:
        source = path.relative_to(root).as_posix()
        try:
            key, agent, tests, n = read(path, remaining)
            remaining -= n
            total += len(tests)
            if total > MAX_TESTS:
                raise Invalid("Test limit exceeded")
            if key in accepted or key in duplicates:
                duplicates.add(key)
                if key in accepted:
                    rejected.append([accepted.pop(key)["source"], "Duplicate identity"])
                raise Invalid("Duplicate identity")
            # RFSTestRepeater writes "Test 1_1" within iteration 1.
            # Join only exact suffixes backed by an earlier unsuffixed test.
            originals = set()
            for t in tests:
                prefix, _, suffix = t["test"].rpartition(" ")
                if (
                    (tuple(t["suite"]), prefix) in originals
                    and suffix.startswith(key[2] + "_")
                    and suffix[len(key[2]) + 1 :].isdigit()
                ):
                    t["repeat_of"] = prefix
                    t["db_iteration"] = suffix
                else:
                    originals.add((tuple(t["suite"]), t["test"]))
                    t["db_iteration"] = key[2]
            keys = {(*key[:2], t["db_iteration"]) for t in tests}
            record = db.get(key)
            if record:
                if len(record["agents"]) != 1 or (
                    agent and agent not in record["agents"]
                ):
                    raise Invalid("Conflicting agent")
                agent = next(iter(record["agents"]))
            if any(db[k]["agents"] != {agent} for k in keys if k in db):
                raise Invalid("Conflicting agent")
            alias = (
                agents.setdefault(agent, "A" + str(len(agents) + 1))
                if agent
                else "unknown"
            )
            for t in tests:
                rec = db.get((*key[:2], t["db_iteration"]), {})
                t.update(
                    robots=rec.get("robots"),
                    sample_age=rec.get("sample_age"),
                    first_result=rec.get("start"),
                )
            accepted[key] = dict(
                key=list(key),
                source=source,
                agent=alias,
                tests=tests,
                robots=record.get("robots") if record else None,
                sample_age=record.get("sample_age") if record else None,
                first_result=record["start"] if record else None,
                result_rows=record["rows"] if record else None,
                failed_rows=record["fail"] if record else None,
            )
        except Invalid as e:
            if "limit" in str(e).lower() and "size" not in str(e):
                raise
            rejected.append([source, str(e)])
        except (
            OSError,
            ValueError,
            OverflowError,
            TypeError,
            ExpatError,
            subprocess.TimeoutExpired,
        ):
            rejected.append([source, "Unreadable or unsupported XML"])
    matched = {
        (*k[:2], t["db_iteration"]) for k, v in accepted.items() for t in v["tests"]
    }
    missing = sorted(db.keys() - matched)
    unmatched = sorted(matched - db.keys()) if database else []
    partial = bool(rejected or missing or unmatched)
    records = sorted(accepted.values(), key=lambda r: tuple(map(int, r["key"])))
    return dict(
        coverage=dict(
            files=len(files),
            accepted=len(records),
            rejected=rejected,
            database_iterations=len(db) if database else None,
            missing=missing,
            unmatched=unmatched,
            failed_rows=sum(x["fail"] for x in db.values()) if database else None,
            status="partial"
            if partial
            else "reconciled keys"
            if database
            else "XML only, completeness unknown",
        ),
        iterations=records,
        partial=partial,
    )


def rate(rows):
    good = sum(s == "PASS" for s in rows)
    bad = sum(s == "FAIL" for s in rows)
    return dict(
        passed=good,
        failed=bad,
        attempted=good + bad,
        failure_rate=round(bad / (good + bad), 5) if good + bad else None,
    )


def latency(values):
    values = sorted(values)
    return dict(
        samples=len(values),
        median=median(values) if values else None,
        p95=values[math.ceil(0.95 * len(values)) - 1] if len(values) >= 20 else None,
    )


def clock(start):
    if not start:
        return None
    date = dt.datetime.fromisoformat(start)
    return (
        (date - dt.datetime(1970, 1, 1)).total_seconds()
        if not date.tzinfo
        else date.timestamp()
    )


def timeline(executions, aligned):
    """Half-open observed test intervals. No implied server load or timezone."""
    pools = defaultdict(list)
    for test in executions:
        if test["start"] and test["seconds"] and test["status"] in ("PASS", "FAIL"):
            when = dt.datetime.fromisoformat(test["start"])
            axis = "offset" if when.tzinfo else "wall"
            pools[(axis, "all" if aligned else test["agent"])].append(test)
    output = []
    for (axis, scope), pool in sorted(pools.items()):
        if scope == "unknown":
            continue
        starts = sorted(clock(t["start"]) for t in pool)
        ends = sorted(clock(t["start"]) + t["seconds"] for t in pool)
        origin = starts[0]
        origin_text = min(pool, key=lambda x: clock(x["start"]))["start"]
        buckets = defaultdict(list)
        for t in pool:
            start = clock(t["start"])
            overlap = bisect.bisect_right(starts, start) - bisect.bisect_right(
                ends, start
            )
            t["overlap"] = overlap
            t["offset"] = round(start - origin, 6)
            buckets[(t["series"], int((start - origin) // 60))].append(t)
        for (series, minute), group in sorted(buckets.items()):
            output.append(
                dict(
                    scope=scope,
                    clock=axis,
                    series=series,
                    minute=minute,
                    origin=origin_text,
                    peak_at_start=max(t["overlap"] for t in group),
                    **rate([t["status"] for t in group]),
                    **latency([t["seconds"] for t in group if t["status"] == "PASS"]),
                )
            )
    last = {}
    for bucket in output:
        key = bucket["scope"], bucket["clock"], bucket["series"]
        prev = last.get(key)
        bucket["change"] = None
        if (
            prev
            and bucket["minute"] == prev["minute"] + 1
            and min(bucket["samples"], prev["samples"]) >= 5
        ):
            if bucket["median"] >= max(prev["median"] * 2, prev["median"] + 0.5):
                bucket["change"] = "slower"
            if prev["median"] >= max(bucket["median"] * 2, bucket["median"] + 0.5):
                bucket["change"] = "faster"
        last[key] = bucket
    return output


def describe(scenario, aligned):
    ordinary = scenario.get("mode") == "review"
    path_budget = 16000000
    executions = []
    groups = defaultdict(list)
    by_agent = defaultdict(list)
    outcomes = defaultdict(list)
    loads = defaultdict(list)
    series = {}
    costs = Counter()
    symptoms = defaultdict(set)
    for entry in scenario["iterations"]:
        for t in entry["tests"]:
            idx = len(executions)
            executions.append(t)
            ident = (
                entry["key"][0],
                tuple(t["suite"]),
                "" if ordinary else t.get("repeat_of", t["test"]),
            )
            sid = series.setdefault(ident, len(series))
            t.update(ref=idx, agent=entry["agent"], series=sid)
            by_agent[sid, t["agent"]].append(t)
            outcomes[sid].append(t["status"])
            if t["robots"] is not None:
                loads[sid, t["robots"]].append(t)
            paths = []
            failed_parents = set()
            eligible = []
            for k in t["steps"]:
                parent = k["parent"]
                prefix = paths[parent] if parent is not None else ()
                path = prefix + ((k["kind"], k["owner"], k["name"], k["occurrence"]),)
                paths.append(path)
                if (sid, path) not in groups:
                    path_budget -= sum(
                        len(a) + len(b) + len(c) + 24 for a, b, c, _ in path
                    )
                    if path_budget < 0:
                        raise Invalid("Distinct path limit")
                groups[sid, path].append((idx, k))
                if k["status"] == "FAIL":
                    failed_parents.add(parent)
                eligible.append(
                    k["status"] == "FAIL" and (parent is None or eligible[parent])
                )
                if k["status"] == "FAIL" and (
                    not eligible[-1] or k.get("control_flow") or t["status"] != "FAIL"
                ):
                    k["uncertain_failure"] = True
                if k["status"] in ("PASS", "FAIL") and k["self_seconds"] is not None:
                    costs[k["category"]] += k["self_seconds"]
            t["retries"] = []
            for k in t["steps"]:
                if (
                    k["parent"] is not None
                    and t["steps"][k["parent"]]["category"] == "retry"
                    and k["status"] in ("PASS", "FAIL")
                ):
                    t["steps"][k["parent"]].setdefault("attempts", []).append(
                        k["index"]
                    )
            t["retries"] = [
                k["index"] for k in t["steps"] if len(k.get("attempts", [])) > 1
            ]
            t["failed_leaves"] = []
            for k in t["steps"]:
                if k["status"] == "FAIL" and k["index"] not in failed_parents:
                    t["failed_leaves"].append(k["index"])
                    if not k.get("uncertain_failure"):
                        symptoms[k["owner"], k["name"]].add(idx)
    windows = timeline(executions, aligned)
    leaf_sets = [set(t["failed_leaves"]) for t in executions]
    summaries = []
    for (sid, path), items in groups.items():
        timed = sorted(
            (k["seconds"], i, k["index"])
            for i, k in items
            if k["status"] == "PASS" and k["seconds"] is not None
        )
        counts = Counter(k["status"] for i, k in items)
        times = latency([x[0] for x in timed])
        # Use a descriptive large-spread rule, never a statistical significance claim.
        slow = len(timed) >= 5 and timed[-1][0] >= max(1, times["median"] * 3)
        failed = [(i, k["index"]) for i, k in items if k["status"] == "FAIL"]
        primary = [
            (i, k["index"])
            for i, k in items
            if k["status"] == "FAIL"
            and not k.get("uncertain_failure")
            and k["index"] in leaf_sets[i]
        ]
        samples = {}
        if timed:
            samples.update(fast=timed[0][1:], slow=timed[-1][1:])
        if failed:
            samples["failure"] = next(
                (item for item in failed if executions[item[0]]["status"] == "FAIL"),
                failed[0],
            )
        regressions = [
            item for item in primary if executions[item[0]].get("change") == "regressed"
        ]
        if primary:
            samples["failure"] = (regressions or primary)[0]
        # A passed keyword in a failed test is not a successful control.
        controls = [x for x in timed if executions[x[1]]["status"] == "PASS"]
        if controls:
            candidates = controls
            if failed:
                case = executions[samples["failure"][0]]
                # Prefer the same agent, then matching sampled load, if known.
                local_controls = [
                    x
                    for x in controls
                    if case["agent"] != "unknown"
                    and executions[x[1]]["agent"] == case["agent"]
                ]
                candidates = local_controls or controls
                matched = [
                    x
                    for x in candidates
                    if case["robots"] is not None
                    and executions[x[1]]["robots"] == case["robots"]
                ]
                candidates = matched or candidates
            samples["passing_test"] = candidates[len(candidates) // 2][1:]
        failed_time = sum(k["seconds"] or 0 for _, k in items if k["status"] == "FAIL")
        # Compare like-for-like successful calls in consecutive test-start windows.
        buckets = defaultdict(list)
        for elapsed, i, k in timed:
            t = executions[i]
            if "offset" not in t:
                continue
            scope = "all" if aligned else t["agent"]
            axis = "offset" if dt.datetime.fromisoformat(t["start"]).tzinfo else "wall"
            buckets[scope, axis, int(t["offset"] // 60)].append(elapsed)
        shifts = []
        for (scope, axis, minute), values in sorted(buckets.items()):
            prior = buckets.get((scope, axis, minute - 1), [])
            if min(len(prior), len(values)) < 5:
                continue
            a, b = median(prior), median(values)
            faster, slower = (prior, values) if a < b else (values, prior)
            threshold = max(2 * min(a, b), min(a, b) + 0.5)
            if (
                max(a, b) >= threshold
                and 5 * sum(v >= threshold for v in slower) >= 4 * len(slower)
                and 5 * sum(max(2 * v, v + 0.5) <= max(a, b) for v in faster)
                >= 4 * len(faster)
            ):
                shifts.append(
                    dict(
                        scope=scope,
                        clock=axis,
                        minute=minute,
                        before=a,
                        after=b,
                        samples_before=len(prior),
                        samples_after=len(values),
                    )
                )
        summaries.append(
            dict(
                series=sid,
                path=path,
                shifts=shifts,
                **rate([k["status"] for i, k in items]),
                not_run=counts["NOT RUN"],
                skipped=counts["SKIP"],
                **times,
                spread=slow,
                direct_failures=len(primary),
                direct_regressions=len(regressions),
                failed_tests=len(
                    {i for i, _ in failed if executions[i]["status"] == "FAIL"}
                ),
                passes_in_failed_tests=sum(
                    k["status"] == "PASS" and executions[i]["status"] == "FAIL"
                    for i, k in items
                ),
                failures_in_passed_tests=sum(
                    executions[i]["status"] == "PASS" for i, _ in failed
                ),
                failure_seconds=round(failed_time, 6),
                examples=samples,
            )
        )
    agents = []
    for (sid, agent), tests in sorted(by_agent.items()):
        agents.append(
            dict(
                series=sid,
                agent=agent,
                **rate([t["status"] for t in tests]),
                **latency(
                    [
                        t["seconds"]
                        for t in tests
                        if t["status"] == "PASS" and t["seconds"] is not None
                    ]
                ),
            )
        )
    load = [
        dict(
            series=sid,
            robots=robots,
            **rate([t["status"] for t in ts]),
            **latency(
                [
                    t["seconds"]
                    for t in ts
                    if t["status"] == "PASS" and t["seconds"] is not None
                ]
            ),
        )
        for (sid, robots), ts in sorted(loads.items())
    ]
    # Only compare agents at equal sampled load, group and minute, with adequate support.
    strata = defaultdict(lambda: defaultdict(list))
    for entry in scenario["iterations"]:
        if entry["agent"] == "unknown":
            continue
        for t in entry["tests"]:
            if t["robots"] is None:
                continue
            strata[t["series"], t["robots"], int(t["first_result"] // 60)][
                entry["agent"]
            ].append(t["status"])
    contrasts = []
    for (sid, robots, minute), cohorts in sorted(strata.items()):
        values = {k: rate(v) for k, v in cohorts.items()}
        supported = [k for k, v in values.items() if v["attempted"] >= 5]
        if len(supported) < 2:
            continue
        low = min(supported, key=lambda k: values[k]["failure_rate"])
        high = max(supported, key=lambda k: values[k]["failure_rate"])
        h, lower = values[high], values[low]
        if (
            4 * (h["failed"] * lower["attempted"] - lower["failed"] * h["attempted"])
            >= h["attempted"] * lower["attempted"]
        ):
            contrasts.append(
                dict(
                    series=sid,
                    robots=robots,
                    minute_utc=minute * 60,
                    agents={k: values[k] for k in (low, high)},
                )
            )
    scenario.update(
        load=load,
        contrasts=contrasts,
        tests=len(executions),
        **rate([t["status"] for t in executions]),
        skipped=sum(t["status"] == "SKIP" for t in executions),
        series=list(series),
        test_rates=[
            dict(series=s, skipped=rows.count("SKIP"), **rate(rows))
            for s, rows in outcomes.items()
        ],
        steps=summaries,
        agent_rates=agents,
        symptoms=[
            dict(owner=o, name=n, tests=sorted(ids))
            for (o, n), ids in sorted(symptoms.items(), key=lambda i: -len(i[1]))
        ],
        self_seconds={k: round(v, 5) for k, v in costs.items()},
        timeline=windows,
        aligned=aligned,
    )
    return scenario


def compare(current, previous):
    def index(doc):
        return {
            (json.dumps(doc["series"][s["series"]]), s["path"]): s for s in doc["steps"]
        }

    a = index(current)
    b = index(previous)
    fields = ("attempted", "failed", "failure_rate", "median", "p95")

    def brief(x):
        return {k: x[k] for k in fields} if x else None

    return [
        dict(
            test=json.loads(name),
            path=path,
            before=brief(b.get((name, path))),
            after=brief(a.get((name, path))),
        )
        for name, path in sorted(a.keys() | b.keys())
    ]


def publish(dest, content):
    if dest is None:
        sys.stdout.buffer.write(content)
        return
    dest = local(dest)
    with tempfile.TemporaryDirectory(dir=dest.parent, prefix=".rl-") as temp:
        path = Path(temp) / "report"
        with os.fdopen(
            os.open(
                path,
                os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0),
                0o600,
            ),
            "wb",
        ) as stream:
            stream.write(content)
        os.link(path, dest)


def main(args):
    ap = argparse.ArgumentParser(
        prog="robotlens swarm",
        description="Investigate one finished RFSwarm scenario locally.",
    )
    ap.add_argument("root")
    ap.add_argument("--database", help="closed RFSwarm database inside ROOT")
    ap.add_argument("--baseline", help="earlier scenario root")
    ap.add_argument("--baseline-database")
    ap.add_argument(
        "--aligned-clocks",
        action="store_true",
        help="assert synchronized agents with consistent time zones",
    )
    group = ap.add_mutually_exclusive_group()
    group.add_argument("--json", action="store_true")
    group.add_argument("--html", action="store_true")
    ap.add_argument("-o", "--output")
    opt = ap.parse_args(args)
    if opt.baseline_database and not opt.baseline:
        ap.error("provide --baseline")
    try:
        report = describe(scenario(opt.root, opt.database), opt.aligned_clocks)
        report["schema"] = "robotlens.swarm.v1"
        if opt.baseline:
            if local(opt.root) != local(opt.baseline) and (
                local(opt.root) in local(opt.baseline).parents
                or local(opt.baseline) in local(opt.root).parents
            ):
                raise Invalid("Do not mix nested scenarios")
            before = describe(
                scenario(opt.baseline, opt.baseline_database), opt.aligned_clocks
            )
            report["baseline_coverage"] = before["coverage"]
            report["partial"] |= before["partial"]
            report["comparison"] = compare(report, before)
        from .review import enrich

        enrich(report)
        return write_report(report, opt)
    except Invalid as e:
        print("RobotLens:", e, file=sys.stderr)
    except (OSError, ValueError, OverflowError, sqlite3.Error, UnicodeError):
        print(
            "RobotLens: check input, database schema and output location.",
            file=sys.stderr,
        )
    return 2


def write_report(report, opt):
    try:
        encoded = json.dumps(report, allow_nan=False, separators=(",", ":"))
        if opt.html:
            template = Path(__file__).with_name("swarm.html").read_text("utf8")
            encoded = template.replace(
                "DATA_HERE",
                encoded.replace("<", "\\u003c")
                .replace(">", "\\u003e")
                .replace("&", "\\u0026"),
            )
        publish(opt.output, (encoded + "\n").encode())
        if report["partial"]:
            print(
                "Partial investigation. Check coverage before interpreting findings.",
                file=sys.stderr,
            )
            return 1
        return 0
    except Invalid as e:
        print("RobotLens:", e, file=sys.stderr)
    except FileExistsError:
        print("RobotLens: output already exists.", file=sys.stderr)
    except (OSError, ValueError, OverflowError, sqlite3.Error, UnicodeError):
        print(
            "RobotLens: check input, database schema and output location.",
            file=sys.stderr,
        )
    return 2
