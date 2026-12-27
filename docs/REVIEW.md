# Where should I look first?

**Beta 2** · [Install the Python package](../INSTALL.md#install-with-pip). No listener, RFSwarm installation or test changes are needed. The standalone engine does not include this command.

## One run

From your activated environment, choose a fresh output name in a private directory.

```sh
robotlens review output.xml --html -o review.html
```

Open the saved page locally. Start with **Inspect** to see the relevant call and its parent. **Findings** shows how many tests reached that path and whether a passing example exists. Look in the original Robot log for arguments and messages. A shared failure symptom can have several causes.

If a suite teardown changes test outcomes, check that first. Failures inside passing wrappers or control structures remain available in **All paths**. **Retries & waits** helps even on green builds. For example, if a common cleanup keyword spends a minute in fixed sleeps, check whether a readiness condition would work. Delays can be necessary, and summed call time can overlap.

## What changed?

```sh
robotlens review after.xml --baseline before.xml --html -o changes.html
```

Open **Changes**. Only unique, identical suite paths and test names match. A regression means PASS → FAIL. Skips, new tests and duplicate names never count as regressions. Check workload, environment and suite names before drawing conclusions. One report can be reprocessed by Rebot, so choose inputs with compatible histories. Merged results cannot restore original attempts.

Timing comparisons use pairs of passing tests and the same keyword ancestry, owner, type and name within the suite. Repeated siblings, retry trees and calls inside control flow are excluded. Estimated self time subtracts direct child durations, floors at zero and is unavailable when timings are missing. A flag requires at least five matched pairs. Both the median and at least 80% of pairs must double and increase by 0.5 seconds or more. A wide spread within one run is only a reason to compare inputs.

**Try the example** in an empty folder. Run `python /path/to/tests/review/demo.py` from this checkout, then use the comparison command above. Three orders that used to pass now fail at Wait for payment. Six of the seven still passing orders also got slower at that step. Check the payment service and test data before changing the timeout. The example is synthetic.

## Automation and limits

- Without a filename, exactly one of `output.xml`, `results/output.xml` and `reports/output.xml` must exist. To choose explicitly, pass its path. Use a separate [swarm investigation](SWARM.md) for multiple iterations of one load test.
- Default output is one JSON object with preview schema `robotlens.review.v1`. Read `lead`, `coverage`, optional `changes`, and `steps`. A lead example is a zero-based test index and nullable zero-based step index into `iterations[0].tests` and its `steps`. The page shows one-based step numbers. An example may be absent. Keep Robot Framework authoritative for CI.
- Successful review exits 0 even for failing tests. Input or output errors exit 2. Prefer `-o` on Windows. Existing files are never replaced.
- Use trusted, completed local files. Per input, allow up to 128 MiB, 40,000 tests and 250,000 calls. There are additional depth, name, path and validation time limits. Both runs can be held in memory. Use the native summary command for much larger files. Avoid links and reparse points.
- Reports omit argument elements and log messages. Names, paths, timings and notes can still reveal sensitive data. Keep them private. A forced stop can leave a staging directory. The HTML works offline.

## Where to look when many tests fail

Open **Findings**. Each failing test with usable evidence contributes one candidate. A suite override takes precedence. Within a test, prioritize the failing setup or body over later teardown errors. A screenshot that reports no active session can point back to its failing parent when that parent has a distinct recognized symptom. A screenshot failure on its own stays visible.

A failed child of a successful wrapper does not count as a primary failure. A group inside control flow is marked as a possible pattern because a later step may have handled the exception. Compare it with **All paths** and the original log. A symptom shared across paths can suggest one service to check. It cannot establish a single cause.

**Advisor** runs the existing native analysis on the same bytes. Its groups can overlap. Check this view for startup failures, shared setup and cleanup costs. If the advisor is unavailable, the page says so. Ordinary review remains separate from the multi-iteration swarm command.

### Message privacy

The preview examines at most the first 512 characters of keyword failure text and uses fixed labels such as connection error or timeout. English wording and library versions affect detection. Raw messages and argument elements are omitted. A name or file path may still contain secrets.

To show isolated comparisons like `200 != 400`, add `--status-codes`. This only recognizes a whole comparison of unequal integers in the 100–599 range. These may be unrelated to HTTP. The order does not tell us which value was expected. Numeric evidence is off by default. Check the input and protect the generated report and any saved notes.

## Are waits getting worse?

```sh
robotlens review today.xml --baseline yesterday.xml --baseline earlier.xml --baseline oldest.xml --html -o trend.html
```

The first baseline drives **Changes**. Up to seven baselines contribute to **Retries & waits**. Choose distinct, comparable runs. No local history is stored automatically. Duplicate file contents are rejected within a multi-run history.

For each unique passing test, group successful BuiltIn.Sleep or BuiltIn.Wait Until Keyword Succeeds calls by named ancestry, type and owner. Retry groups also match the attempted keyword. Combine repeated calls. Count direct attempts including the final success, and omit nested waits under retries. Arguments are ignored, so different data can still change costs. Missing tests, failed tests and absent paths are not zeroes.

Compare each current total with the median of its available prior totals. A flag needs at least twice the median and either two additional attempts or sleep calls, or one extra second for duration. A qualifying change based on fewer than three observations is labeled limited history. A stable matched wait is less urgent than a new failure. Check unmatched groups separately. These are descriptive thresholds, not statistical or performance guarantees.

For automated checks, the experimental JSON includes `failure_groups`, `secondary`, `signals`, `advisor` and, for distinct baselines, `wait_history`. The first candidate and wait observations point to examples by zero-based test and step indexes. The native JSON contract is unchanged.
