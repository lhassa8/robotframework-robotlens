# Investigate one completed RFSwarm run

**Beta 2** · Requires the [Python package](../INSTALL.md#install-with-pip). The standalone engine does not include this command.

A checkout timed out under load. How often did the test actually reach checkout? Which nested call took the time? Did it sometimes take almost as long and still pass? Start in RFSwarm Reporter for workload, transaction and error details. Use this report to compare individual Robot executions behind those numbers.

## Try it

To inspect existing results you only need the installed RobotLens wheel. Keep RFSwarm Reporter for workload and transaction totals.

Select **one finished scenario** in a private, trusted local directory. Keep the report outside the input tree. Never point this at a live Manager database, an untrusted submission, a synchronized folder or a collection of runs. For example, with two sibling scenario directories named current and previous, each with its own closed database named run.db, use any of these commands.

```sh
robotlens swarm current --html -o investigation.html
robotlens swarm current --database current/run.db --json -o evidence.json
robotlens swarm current --database current/run.db --baseline previous --baseline-database previous/run.db --html -o comparison.html
```

**Check the sample before interpreting agent differences.** The dashboard’s “comparable load” label means equal sampled counts in the same minute. Short tests may run between samples. In a local four-robot trial the most recent sample was zero for 54 of 94 iterations. Treat zero as unknown for load comparisons. Even a positive sample cannot establish equal work or concurrency. Check transaction timing in Reporter before attributing a slowdown to load.

Start with **Coverage**. Verify the group, script and workload before comparing two scenarios. Open **Findings**, search a keyword, expand the path and choose **Inspect steps** under each example. The highlighted call is the selected step. Parent numbers refer to that execution's step numbers. Use the relative XML location, test ID, group, robot and iteration to find the original Robot log. **Save investigation note** downloads up to ten ranked findings with example references. It covers the run regardless of search filters.

### How to interpret the report

- A database result row, test, XML file and keyword are different units. One failed test can yield several failed result rows. No transaction is assigned to a specific XML leaf. Nested failures can be handled or retried. Check teardown and setup before interpreting a symptom.
- **All paths** groups by script index, suite, test, keyword ancestry, type, owner, name and sibling occurrence. Only explicit PASS and FAIL count toward the attempted denominator. NOT RUN, SKIP and absent calls differ. Branches and loops can shift ordinals. Arguments and control-flow conditions are deliberately omitted. Confirm the steps are comparable.
- Examples include fastest and slowest timed keyword passes, a failure preferentially in a failed test and a control from a passing test when available. The control favors the same agent, then equal sampled robot count, then the middle duration of those candidates. Check both step and test status.
- Elapsed times are seconds. Pass medians use available durations. Nearest-rank p95 requires 20 observations. A wide spread requires five timed passes, maximum ≥ 1 second and ≥ 3× median. Self time subtracts direct child durations and floors at zero. Sleep, wait and retry labels are name heuristics. Retry counts use visible direct children of Wait Until Keyword Succeeds. Missing or pruned calls cannot be recovered. Summed robot-seconds can overlap.
- **Time & load** uses 60-second test-start windows from the earliest positive-duration test per agent and clock type. Timezone-aware and naive timestamps stay separate. Unknown agents are omitted by default. Only use `--aligned-clocks` when all clocks and zones are consistent. Overlap counts active test intervals at test starts, including the current test. A timing change requires five timed passes in each adjacent minute, at least a twofold difference and ≥ 0.5 seconds. At least 80% of observations on each side must clear both thresholds against the opposite median. Calls inherit their test's start window.
- Database load uses the latest unambiguous Scenario total_robots sample at or before the first timed result for the iteration, at most 15 seconds old. Agent comparisons require the same test, sampled count and epoch minute, five attempts per agent and a failure gap ≥ 25 percentage points between extremes. Verify Manager and agent clocks. These are descriptive leads, sensitive to sample size, test mix and clock skew. They cannot establish service saturation or causality.
- **Comparison** pairs exact group, suite, test and call paths, with absent sides left empty. An earlier run with a different workload, data or group order can mislead. Agents are aliased separately within each report.

### Automation and limits

The default UTF-8 JSON uses experimental schema `robotlens.swarm.v1`. Check `partial`, `coverage` and optional `baseline_coverage` first. `iterations[].tests[].ref` is a zero-based execution index in iteration order. `steps[].examples` contains pairs of execution and local step indexes. `series` maps numeric series IDs to group, suite path and test. Missing metrics are null or omitted. Robot Framework remains authoritative.

- Exit 0 means analysis completed, even when tests failed. XML-only completeness remains unknown. Exit 1 writes a partial report. Exit 2 indicates a usage, input, limit or publication error. Use -o, especially on legacy PowerShell. Choose a fresh filename on a local hard-link-capable filesystem.
- If you see `Missing RFSwarm identity`, check whether the XML includes `RFS_INDEX`, `RFS_ROBOT` and `RFS_ITERATION`. If those values are missing, restore the original RFSwarm folder structure from the export. Generic folders such as `run1` and `run2` cannot supply the missing identity.
- Discovery accepts output.xml and *_output.xml recursively. RFS_INDEX, RFS_ROBOT and RFS_ITERATION identify iterations, with a structured agent folder as fallback. Repeater suffixes require a preceding base test. Conflicts, duplicate identities, invalid XML and Robot execution errors reduce coverage. Database keys without an accepted test may reflect rejected files or missing evidence. Database matching cannot prove all logs were collected.
- Only select a database in the scenario root. The optional SQLite reader uses read-only immutable mode and rejects journal sidecars. There is no live snapshot guarantee. Links and reparse points are refused. Use real, resolved local directories.
- Per scenario, discovery allows 10,000 candidate files, 200,000 entries, 40 levels, 128 MiB per XML, 40,000 tests and 250,000 retained keyword calls, with extra depth, name, path and database limits. It starts a strict native validator for each XML and retains evidence in memory. Large runs can be slow or memory intensive. This is not a streaming service.
- Raw messages, arguments and agent metadata are omitted. File paths, test and keyword names, timestamps and downloaded notes may still identify people or systems. Keep everything private. Forced interruption can leave a temporary report. No embedded requests or external assets are required.

## Reproduce the evaluation

Run `python -I tests/swarm/check.py --stress 5000` on the installed preview. For generated Robot outputs run `python -I tests/swarm/versions.py WHEELHOUSE` with the 14 local Robot wheels listed by scripts/check_versions.py.

Use [the pinned upstream Reporter fixtures](https://github.com/damies13/rfswarm/tree/9147304ab3e8abf4471ae83e1f8e25bf0088fda1/Tests/Regression/Reporter/testdata). Stage only XML and DB files under issues 36_37_38, 138, 140, 144 and 250 plus the XML and DB members of the archives under 97, 105, 121 and 148. Preserve their hierarchy in separate directories. The field test validates a combined content fingerprint before parsing. With Robot Framework 7.5.1 and rfswarm-reporter 1.6.0, run `python -I tests/swarm/field.py DATA UNPACKED`. It checks Robot outcomes, executes Reporter's Error Details SQL for Odoo, and verifies inputs again.

For a controlled local test run tests/swarm/trial.rfs with its sibling Robot file under Manager and Agent 1.6.0. Every third iteration should fail. Supply the closed trial DB to field.py with --trial. The contrast scenario uses two agent names, fast and delayed. Only delayed fails on even iterations. Run these in an isolated lab on loopback. For browser checks generate the Odoo HTML with the same scenario as a no-change baseline and run `python tests/swarm/browser.py REPORT CHROMIUM` with Playwright installed. This checks offline document content and excludes direct-file browser policies.
