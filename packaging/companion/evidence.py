"""Private run review. Never copy message text into a report."""

from collections import Counter, defaultdict
from statistics import median
import json
import subprocess
import re

from . import _ENGINE
from .swarm_read import Invalid


def advisor(raw, tests):
    proc = subprocess.run(
        [str(_ENGINE), "advise", "--strict", "--memory-only", "--json", "-"],
        input=raw,
        capture_output=True,
        timeout=90,
    )
    if proc.returncode:
        return dict(available=False, findings=[])
    a = json.loads(proc.stdout)
    if a["tests"] != len(tests) or a["failed"] != sum(
        t["status"] == "FAIL" for t in tests
    ):
        raise Invalid("Advisor outcome disagreement")
    # Only the public summary fields, no examples, paths, message snippets or source.
    return dict(
        available=True,
        omitted=a["omitted"],
        suite_setup=max(
            (
                dict(affected=f["metrics"]["affected"], subject=f["subject"])
                for f in a["findings"]
                if f["kind"] == "Suite setup"
            ),
            key=lambda f: f["affected"],
            default=None,
        ),
        findings=[
            {key: f[key] for key in ("kind", "subject", "action", "evidence")}
            for f in a["findings"]
        ],
    )


def classify(text, codes):
    # Fixed labels only. An integer pair is opt-in and its direction is unknown.
    if codes:
        m = re.fullmatch(r"([1-5][0-9]{2}) != ([1-5][0-9]{2})", text.strip())
        if m and m[1] != m[2]:
            return f"Comparison {m[1]} vs {m[2]}"
    text = text.casefold()
    for label, hints in (
        (
            "No active session",
            ("no application is open", "no browser is open", "invalid session id"),
        ),
        (
            "Connection error",
            (
                "connectionerror",
                "maxretryerror",
                "connection refused",
                "failed to establish a new connection",
                "econnrefused",
            ),
        ),
        (
            "Authentication response",
            (
                "401 client error",
                "403 client error",
                "unauthorized",
                "authentication failed",
            ),
        ),
        ("Ambiguous locator", ("strict mode violation",)),
        (
            "Element lookup",
            ("nosuchelement", "elementnotinteractable", "element not found"),
        ),
        ("Timeout", ("timeouterror", "timeout exceeded", "timed out")),
        ("Variable resolution", ("resolving variable", "variableerror")),
        ("HTTP error", ("httperror", "client error:", "server error:")),
    ):
        if any(h in text for h in hints):
            return label
    return None


def clusters(doc):
    buckets = defaultdict(list)
    secondary = Counter()
    for t in doc["iterations"][0]["tests"]:
        if t.get("direct_status", t["status"]) != "FAIL" or t["status"] != "FAIL":
            continue
        steps = t["steps"]
        candidates = []
        suppressed = []
        for index in t["failed_leaves"]:
            k = steps[index]
            chain = [k]
            while k["parent"] is not None:
                k = steps[k["parent"]]
                chain.append(k)
            if any(a["status"] != "FAIL" for a in chain):
                continue
            leaf = chain[0]
            diagnostic = leaf["name"].replace(" ", "").replace("_", "").lower() in {
                "capturepagescreenshot",
                "captureelementscreenshot",
                "takescreenshot",
                "screenshot",
                "logsource",
                "logtoconsole",
            }
            if (
                diagnostic
                and len(chain) > 1
                and leaf.get("signal") == "No active session"
                and chain[1].get("signal") not in (None, leaf["signal"])
            ):
                suppressed.append(leaf)
                chain = chain[1:]
                diagnostic = False
            leaf = chain[0]
            phase = chain[-1]["kind"]
            candidates.append(
                (
                    phase == "TEARDOWN",
                    diagnostic,
                    bool(leaf.get("control_flow")),
                    leaf["index"],
                    chain,
                )
            )
        if not candidates:
            continue
        cleanup, diagnostic, uncertain, index, chain = min(
            candidates, key=lambda a: a[:4]
        )
        leaf = chain[0]
        phase = {"SETUP": "Setup", "TEARDOWN": "Teardown"}.get(
            chain[-1]["kind"], "Test body"
        )
        # Preserve the full path for grouping, shorten only for the displayed label.
        signature = tuple((k["owner"], k["name"], k["kind"]) for k in reversed(chain))
        key = (
            tuple(t["suite"]),
            phase,
            signature,
            leaf.get("signal"),
            uncertain,
            diagnostic,
        )
        buckets[key].append((t["ref"], index, t.get("change") == "regressed"))
        if suppressed or any(a[1] and a[3] != index for a in candidates):
            secondary["diagnostics"] += 1
        if not cleanup and any(a[0] for a in candidates):
            secondary["teardown"] += 1
    groups = []
    for (suite, phase, path, signal, uncertain, diag), items in buckets.items():
        sample = next((x for x in items if x[2]), items[0])
        groups.append(
            dict(
                suite=suite,
                phase=phase,
                keyword=path[-1][1],
                caller=path[-2][1] if len(path) > 1 else None,
                signal=signal,
                uncertain=uncertain,
                diagnostic=diag,
                tests=len(items),
                regressed=sum(x[2] for x in items),
                example=sample[:2],
            )
        )
    groups.sort(
        key=lambda g: (
            -g["regressed"],
            -g["tests"],
            g["diagnostic"],
            g["uncertain"],
            g["phase"] != "Setup",
        )
    )
    doc["failure_groups"] = groups
    doc["secondary"] = dict(secondary)
    signals = Counter()
    for g in groups:
        if g["signal"] and not g["uncertain"]:
            signals[g["signal"]] += g["tests"]
    doc["signals"] = dict(signals.most_common())
    # A suite fixture is outside individual tests. Do not point to an unrelated step.
    setup = doc["advisor"].get("suite_setup")
    if doc["coverage"]["overrides"]:
        return
    if setup and setup["affected"] > max((g["tests"] for g in groups), default=0):
        count = setup["affected"]
        doc["lead"] = dict(
            kind="suite_setup",
            title=f"Suite setup affected {count} of {doc['failed']} failing tests",
            action=f"Check {setup['subject']} in the original Robot log first. See Advisor for shared setup evidence.",
            example=None,
        )
        return
    if not groups:
        return
    g = groups[0]
    changes = doc.get("changes", {}).get("regressed", 0)
    if changes and not g["regressed"]:
        return
    label = g["keyword"]
    if g["signal"]:
        label += " · " + g["signal"]
    if changes:
        title = (
            "One previously passing test now fails"
            if changes == 1
            else f"{changes} previously passing tests now fail"
        )
        title += (
            " at " if g["regressed"] == changes else f" · {g['regressed']} at "
        ) + label
    else:
        title = f"{label} in {g['tests']} of {doc['failed']} failing tests"
    action = {
        "Setup": "Check shared setup before rerunning test bodies.",
        "Teardown": "Inspect cleanup separately from test assertions.",
        "Test body": "Check the highlighted call in the original Robot log.",
    }[g["phase"]]
    if g["signal"] == "Connection error":
        action += " Check service availability and connectivity first."
    if g["signal"] and g["signal"].startswith("Comparison"):
        action += " Check the assertion and contract. Value order does not establish which was expected."
    if secondary["diagnostics"]:
        action += " Screenshot or logging errors may be secondary."
    if (
        g["signal"]
        and signals[g["signal"]] > g["tests"]
        and not g["uncertain"]
        and not changes
    ):
        title = f"{g['signal']} in {signals[g['signal']]} of {doc['failed']} failing tests across multiple paths"
        action += (
            f" Start with {g['keyword']}. Check whether the symptoms share a cause."
        )
    if g["uncertain"]:
        title = "Possible pattern · " + title
        action = "Inside control flow. Verify whether the error was handled. " + action
    if g["diagnostic"]:
        action += " Check for an earlier error before investigating diagnostics."
    doc["lead"] = dict(
        kind="regression" if changes else "failure",
        title=title,
        action=action,
        example=g["example"],
    )


def waits(t):
    """Sum repeated calls under the same named ancestry within a passing test."""
    if t["status"] != "PASS":
        return {}
    result = {}
    attempts = Counter(
        a["parent"] for a in t["steps"] if a["status"] in ("PASS", "FAIL")
    )
    targets = defaultdict(set)
    for a in t["steps"]:
        if (
            a["parent"] is not None
            and t["steps"][a["parent"]]["category"] == "retry"
            and a["status"] in ("PASS", "FAIL")
        ):
            targets[a["parent"]].add((a["owner"], a["name"]))
    blocked = []
    for k in t["steps"]:
        parent = k["parent"]
        nested = parent is not None and blocked[parent]
        retry = k["category"] == "retry" and k["owner"] == "BuiltIn"
        blocked.append(nested or retry or k["status"] != "PASS")
        if (
            nested
            or k["status"] != "PASS"
            or k["owner"] != "BuiltIn"
            or k["category"] not in ("retry", "sleep")
        ):
            continue
        if retry and len(targets[k["index"]]) != 1:
            continue
        target = next(iter(targets[k["index"]])) if retry else None
        path = [(k["kind"], k["owner"], k["name"], target)]
        while parent is not None:
            a = t["steps"][parent]
            path.append((a["kind"], a["owner"], a["name"]))
            parent = a["parent"]
        row = result.setdefault(tuple(reversed(path)), [0, 0.0, k["index"]])
        row[0] += attempts[k["index"]] if retry else 1
        row[1] = (
            None if k["seconds"] is None or row[1] is None else row[1] + k["seconds"]
        )
    return result


def observe(series, identities):
    for key, tests in identities.items():
        if len(tests) != 1:
            continue
        for path, row in waits(tests[0]).items():
            if (key, path) in series:
                series[key, path][1].append(row)


def history(doc, series, sources):
    comparisons = []
    for ((suite, name), path), ((i, (count, seconds, step)), samples) in series.items():
        if not samples:
            continue
        retry = (
            path[-1][2].lower().replace(" ", "").replace("_", "")
            == "waituntilkeywordsucceeds"
        )
        attempts = median(s[0] for s in samples)
        durations = [s[1] for s in samples if s[1] is not None]
        typical = median(durations) if durations else None
        more = count >= max(attempts + 2, 2 * attempts)
        longer = (
            seconds is not None
            and typical is not None
            and seconds >= max(typical + 1, 2 * typical)
        )
        flag = more or longer
        comparisons.append(
            dict(
                test=name,
                target=path[-1][3][1] if retry else None,
                caller=path[-2][2] if len(path) > 1 else "(test body)",
                kind="retry" if retry else "sleep",
                count=count,
                previous=attempts,
                seconds=seconds,
                typical=typical,
                runs=len(samples),
                timed=len(durations),
                flag=flag,
                established=(more and len(samples) >= 3)
                or (longer and len(durations) >= 3),
                example=[i, step],
            )
        )
    comparisons.sort(
        key=lambda x: (
            x["established"],
            x["flag"],
            (x["seconds"] or 0) - (x["typical"] or 0),
        ),
        reverse=True,
    )
    doc["wait_history"] = dict(
        sources=sources,
        observations=comparisons,
        unmatched=len(series) - len(comparisons),
    )
    if doc["failed"] or doc["lead"]["kind"] in ("slower", "override"):
        return
    if comparisons and comparisons[0]["flag"]:
        x = comparisons[0]
        unit = "retry attempts" if x["kind"] == "retry" else "fixed waits"
        heading = "Above recent median" if x["established"] else "Limited history"
        text = f"{heading} · {x['test']} · {x['previous']:g} → {x['count']} {unit}"
        if x["typical"] is not None and x["seconds"] is not None:
            text += f" · {x['typical']:.2f} → {x['seconds']:.2f} s"
        doc["lead"] = dict(
            kind="wait_change",
            title=text,
            action=f"Check {x['caller']} against {x['runs']} comparable prior runs. Verify workload, polling and readiness conditions.",
            example=x["example"],
        )
    elif doc["lead"]["kind"] in ("sleep", "retry") and comparisons:
        matched = {
            tuple(x["example"])
            for x in comparisons
            if x["timed"] and x["seconds"] is not None
        }
        if tuple(doc["lead"]["example"]) in matched:
            doc["lead"] = dict(
                kind="observed",
                title="No marked increase in matched waits",
                action=f"{len(comparisons)} matched groups and {len(series) - len(comparisons)} unmatched. Check Retries & waits for coverage and deliberate polling.",
                example=None,
            )
