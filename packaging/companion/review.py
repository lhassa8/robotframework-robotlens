"""One ordinary Robot run, optionally paired with a completed baseline."""

import argparse
import hashlib
from . import evidence
from collections import defaultdict
import io
import json
from statistics import median
import subprocess
import sys
from xml.parsers.expat import ExpatError

from . import _ENGINE, discover
from .swarm_read import Invalid, MAX_BYTES, MAX_CALLS, MAX_TESTS, local, parse


def load_report(name, *, current=False, codes=False):
    path = local(name)
    if not path.is_file() or path.stat().st_size > MAX_BYTES:
        raise Invalid("Expected a regular Robot XML file up to 128 MiB")
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise Invalid("Input size limit")
    _, tests, _ = parse(io.BytesIO(raw), MAX_CALLS, swarm=False, codes=codes)
    # Strict final outcomes and keyword evidence must refer to identical bytes.
    result = subprocess.run(
        [
            str(_ENGINE),
            "export",
            "--strict",
            "--memory-only",
            "--json",
            "--max-depth",
            "256",
            "--max-tests",
            str(MAX_TESTS),
            "-",
        ],
        input=raw,
        capture_output=True,
        timeout=90,
    )
    if result.returncode:
        raise Invalid(
            "Strict validation failed. Check the original with robotlens summary --strict."
        )
    rows = result.stdout.splitlines()
    if len(rows) != len(tests) or not tests:
        raise Invalid("No comparable test records")
    overrides = 0
    for t, row in zip(tests, rows):
        final = json.loads(row)
        if any(
            t[key] != final[field]
            for key, field in [("id", "id"), ("test", "name"), ("suite", "suite")]
        ):
            raise Invalid("Test identity mismatch")
        if t.get("status") not in ("PASS", "FAIL", "SKIP"):
            raise Invalid("Missing test status")
        if t["status"] != final["status"]:
            t["direct_status"] = t["status"]
            t["status"] = final["status"]
            overrides += 1
        t.update(robots=None, sample_age=None, first_result=None)
    return dict(
        digest=hashlib.sha256(raw).digest(),
        advisor=evidence.advisor(raw, tests) if current else None,
        mode="review",
        schema="robotlens.review.v1",
        partial=False,
        coverage=dict(
            files=1,
            accepted=1,
            rejected=[],
            missing=[],
            unmatched=[],
            failed_rows=None,
            database_iterations=None,
            status="Strict Robot validation passed",
            overrides=overrides,
        ),
        iterations=[dict(source=path.name, key=["1"], agent="unknown", tests=tests)],
    )


def identities(doc):
    by_name = defaultdict(list)
    for t in doc["iterations"][0]["tests"]:
        by_name[tuple(t["suite"]), t["test"]].append(t)
    return by_name


def pair(current, previous):
    """Only unique same-suite tests. Unmatched and skipped are never regressions."""
    new, old = identities(current), identities(previous)
    changes = dict(matched=0, new=0, removed=0, ambiguous=0, regressed=0, recovered=0)
    for key in new.keys() | old.keys():
        if len(new[key]) > 1 or len(old[key]) > 1:
            changes["ambiguous"] += 1
            for t in new[key]:
                t["change"] = "ambiguous"
        elif not new[key]:
            changes["removed"] += 1
        elif not old[key]:
            changes["new"] += 1
            new[key][0]["change"] = "new"
        else:
            changes["matched"] += 1
            t, b = new[key][0], old[key][0]
            t["previous_status"] = b["status"]
            change = {("PASS", "FAIL"): "regressed", ("FAIL", "PASS"): "recovered"}.get(
                (b["status"], t["status"])
            )
            if change:
                changes[change] += 1
            t["change"] = change or (
                "unchanged" if b["status"] == t["status"] else "skip transition"
            )
    current["changes"] = changes
    current["baseline_coverage"] = previous["coverage"]
    current["baseline_source"] = previous["iterations"][0]["source"]
    return {id(t[0]): old[k][0] for k, t in new.items() if len(t) == len(old[k]) == 1}


def exact_calls(test):
    """Index executed calls by exact ancestry, excluding repeated siblings and control flow."""

    def key(k):
        return (k["parent"], k["kind"], k["owner"], k["name"])

    repeated = {key(k) for k in test["steps"] if k["occurrence"] > 1}
    paths = []
    result = {}
    for k in test["steps"]:
        p = k["parent"]
        prefix = paths[p] if p is not None else ()
        if (
            prefix is None
            or k["status"] != "PASS"
            or k.get("control_flow")
            or k["category"] == "retry"
            or key(k) in repeated
        ):
            paths.append(None)
            continue
        path = prefix + ((k["kind"], k["owner"], k["name"], k["occurrence"]),)
        paths.append(path)
        if k["self_seconds"] is not None:
            result[path] = k
    return result


def paired_times(doc, pairs):
    groups = defaultdict(list)
    for t in doc["iterations"][0]["tests"]:
        b = pairs.get(id(t))
        if not b or b["status"] != "PASS" or t["status"] != "PASS":
            continue
        earlier = exact_calls(b)
        for path, k in exact_calls(t).items():
            if path not in earlier:
                continue
            old = earlier[path]
            groups[t["series"], path].append(
                (
                    old["self_seconds"],
                    k["self_seconds"],
                    t["ref"],
                    k["index"],
                    b["id"],
                    old["index"],
                )
            )
    for s in doc["steps"]:
        values = groups.get((s["series"], s["path"]), [])
        if not values:
            continue
        old = median(v[0] for v in values)
        now = median(v[1] for v in values)
        count = sum(b >= max(2 * a, a + 0.5) for a, b, *_ in values)
        slower = (
            len(values) >= 5
            and count * 5 >= 4 * len(values)
            and now >= max(2 * old, old + 0.5)
        )
        s["paired"] = dict(
            samples=len(values), before=old, after=now, slower=count, flag=slower
        )
        if slower:
            a, b, i, k, test_id, step = max(values, key=lambda v: v[1] - v[0])
            s["paired"]["example"] = dict(test_id=test_id, step=step, before=a, after=b)
            s["examples"]["slower_pair"] = (i, k)


def enrich(doc):
    """Rank actionable observations without counting handled exceptions as direct failures."""
    tests = [t for i in doc["iterations"] for t in i["tests"]]
    steps = doc["steps"]

    def priority(s):
        return (
            s["direct_regressions"],
            s["direct_failures"],
            bool(s.get("paired", {}).get("flag")),
            s["spread"],
            len(s["path"]),
        )

    ranked = sorted(range(len(steps)), key=lambda i: priority(steps[i]), reverse=True)
    doc["focus"] = [
        i
        for i in ranked
        if steps[i]["direct_failures"]
        or steps[i].get("paired", {}).get("flag")
        or steps[i]["spread"]
        or steps[i]["shifts"]
    ]
    doc["handled_retries"] = [
        [t["ref"], n]
        for t in tests
        for n in t["retries"]
        if t["steps"][n]["status"] == "PASS"
        and t["steps"][n]["owner"] == "BuiltIn"
        and any(t["steps"][a]["status"] == "FAIL" for a in t["steps"][n]["attempts"])
    ]
    overrides = doc["coverage"].get("overrides", 0)
    regressed = doc.get("changes", {}).get("regressed", 0)
    hotspot = next((steps[i] for i in ranked if steps[i]["direct_failures"]), None)
    slower = next(
        (steps[i] for i in ranked if steps[i].get("paired", {}).get("flag")), None
    )
    costs = defaultdict(list)
    for t in tests:
        for k in t["steps"]:
            if (
                k["owner"] == "BuiltIn"
                and k["category"] == "sleep"
                and k["self_seconds"]
                and k["status"] == "PASS"
            ):
                parent = k["parent"]
                caller = t["steps"][parent] if parent is not None else None
                key = (
                    tuple(t["suite"]),
                    caller["owner"] if caller else "",
                    caller["name"] if caller else "(test body)",
                )
                costs[key].append((t["ref"], k["index"], k["self_seconds"]))
    shared = defaultdict(list)
    for (suite, owner, name), values in costs.items():
        if owner:
            shared[owner, name].extend(values)
    doc["shared_sleeps"] = sorted(
        [
            dict(
                owner=owner,
                caller=name,
                calls=len(v),
                suites=len({tuple(tests[x[0]]["suite"]) for x in v}),
                seconds=round(sum(x[2] for x in v), 6),
                example=v[0][:2],
            )
            for (owner, name), v in shared.items()
        ],
        key=lambda x: -x["seconds"],
    )
    doc["sleeps"] = sorted(
        [
            dict(
                suite=suite,
                owner=owner,
                caller=name,
                calls=len(v),
                tests=len({x[0] for x in v}),
                seconds=round(sum(x[2] for x in v), 6),
                example=v[0][:2],
            )
            for (suite, owner, name), v in costs.items()
        ],
        key=lambda x: -x["seconds"],
    )
    top_wait = max(
        doc["shared_sleeps"] + doc["sleeps"], key=lambda x: x["seconds"], default=None
    )

    def lead(kind, title, action, example=None):
        doc["lead"] = dict(kind=kind, title=title, action=action, example=example)

    if doc["partial"]:
        lead(
            "coverage",
            "Evidence is incomplete",
            "Check Coverage before comparing failures or timing.",
        )
    elif overrides:
        lead(
            "override",
            f"{overrides} test outcomes changed at suite level",
            "Check suite teardown and the original Robot log before investigating individual tests.",
            [next(t["ref"] for t in tests if "direct_status" in t), None],
        )
    elif regressed:
        title = (
            "One previously passing test now fails"
            if regressed == 1
            else f"{regressed} previously passing tests now fail"
        )
        if hotspot and hotspot["direct_regressions"]:
            n = hotspot["direct_regressions"]
            step = hotspot["path"][-1][2]
            lead(
                "regression",
                title + (f" at {step}" if n == regressed else ""),
                (
                    "Inspect the highlighted call and confirm the workloads match."
                    if n == regressed
                    else f"{n} of {regressed} show a failed call to {step}. Inspect the highlighted step and confirm the workloads match."
                ),
                hotspot["examples"]["failure"],
            )
        else:
            lead(
                "regression",
                title,
                "Inspect the first pass-to-fail transition. Check that the two workloads match.",
                [next(t["ref"] for t in tests if t.get("change") == "regressed"), None],
            )
    elif doc["contrasts"]:
        group = doc["contrasts"][0]
        low, high = sorted(
            group["agents"], key=lambda a: group["agents"][a]["failure_rate"]
        )
        rates = group["agents"]
        lead(
            "agent",
            f"{high} failed {rates[high]['failed']}/{rates[high]['attempted']} times versus {low} at {rates[low]['failed']}/{rates[low]['attempted']}",
            f"Compare these agents under Time & load. Same test, database minute and sampled count of {group['robots']} robots. Check clocks, data and worker differences before attributing cause.",
        )
    elif hotspot:
        k = hotspot["path"][-1]
        n = hotspot["direct_failures"]
        lead(
            "failure",
            f"{k[2]} failed in {n} of {doc['failed']} failing tests",
            "Inspect the highlighted step and compare a passing example if available. Similar paths can have different causes.",
            hotspot["examples"]["failure"],
        )
    elif doc["failed"]:
        lead(
            "unresolved",
            f"{doc['failed']} failed tests need a log check",
            "No clear failed leaf outside control flow. Inspect setup, teardown and handled failures.",
            [next(t["ref"] for t in tests if t["status"] == "FAIL"), None],
        )
    elif "changes" in doc and not doc["changes"]["matched"]:
        lead(
            "unmatched",
            "No unique tests matched the baseline",
            "Check suite and test names in Changes before comparing runs.",
        )
    elif slower:
        p = slower["paired"]
        lead(
            "slower",
            f"{slower['path'][-1][2]} slowed in {p['slower']} of {p['samples']} paired tests",
            "Check the paired self times and rerun with comparable data and infrastructure.",
            slower["examples"]["slower_pair"],
        )
    elif doc["handled_retries"]:
        lead(
            "retry",
            f"{len(doc['handled_retries'])} retry loops passed after failed attempts",
            "Check whether the retry is intentional and how much time it costs.",
            doc["handled_retries"][0],
        )
    elif top_wait and top_wait["seconds"] >= 5:
        s = top_wait
        lead(
            "sleep",
            f"{s['seconds']:.1f} s in {s['calls']} fixed waits under {s['caller']}",
            "Check whether readiness can be observed. Keep deliberate delays. Summed time may overlap.",
            s["example"],
        )
    elif doc["focus"]:
        s = steps[doc["focus"][0]]
        lead(
            "variation",
            f"Successful durations vary in {s['path'][-1][2]}",
            "Compare inputs and environments. A slow example alone cannot establish a regression.",
            s["examples"].get("slow"),
        )
    else:
        lead(
            "quiet",
            "No priority finding",
            "Verify the expected tests ran and check skipped tests.",
        )


def main(args):
    from .swarm import describe, write_report

    ap = argparse.ArgumentParser(
        prog="robotlens review",
        description="Review an ordinary Robot run locally. Defaults to JSON.",
    )
    ap.add_argument("file", nargs="?")
    ap.add_argument(
        "--baseline",
        action="append",
        help="First file for direct comparison. Repeat up to seven times for wait history.",
    )
    ap.add_argument(
        "--status-codes",
        action="store_true",
        help="Include isolated three-digit comparison values (100–599).",
    )
    fmt = ap.add_mutually_exclusive_group()
    fmt.add_argument("--html", action="store_true")
    fmt.add_argument("--json", action="store_true")
    ap.add_argument("-o", "--output")
    opt = ap.parse_args(args)
    try:
        source = opt.file or discover()
        if not source:
            raise Invalid("Choose an output.xml file")
        if len(opt.baseline or []) > 7:
            raise Invalid("At most seven baseline files")
        doc = load_report(source, current=True, codes=opt.status_codes)
        digest = doc.pop("digest")
        sources = []
        if not opt.baseline:
            describe(doc, False)
        else:
            for i, t in enumerate(doc["iterations"][0]["tests"]):
                t["ref"] = i
            series = {
                (key, path): ((ts[0]["ref"], row), [])
                for key, ts in identities(doc).items()
                if len(ts) == 1
                for path, row in evidence.waits(ts[0]).items()
            }
            seen = set()
            for n, filename in enumerate(opt.baseline):
                old = load_report(filename)
                h = old.pop("digest")
                if h in seen or (h == digest and len(opt.baseline) > 1):
                    raise Invalid("Duplicate history input")
                seen.add(h)
                if n == 0:
                    pairs = pair(doc, old)
                    describe(doc, False)
                    paired_times(doc, pairs)
                    del pairs
                if h != digest:
                    sources.append(old["iterations"][0]["source"])
                    evidence.observe(series, identities(old))
                del old
        enrich(doc)
        evidence.clusters(doc)
        if sources:
            evidence.history(doc, series, sources)
        return write_report(doc, opt)
    except Invalid as exc:
        print("RobotLens:", exc, file=sys.stderr)
    except (ValueError, OverflowError, OSError, ExpatError, subprocess.TimeoutExpired):
        print("RobotLens: check input and output paths or XML format.", file=sys.stderr)
    return 2
