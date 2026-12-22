# Investigate a failed run

[Overview](../README.md) · [CI and agents](AUTOMATION.md) · [Analysis schema](../analysis-v1.schema.json)

Use `analyze` to group related failures. Start with a complete, trusted Robot Framework XML report. The command uses the final outcomes after suite overrides. Keep the Robot result authoritative.

## One run

From a native bundle, try the small example first. From a source build replace `./robotlens` with `./target/release/robotlens`. On Windows use `.\robotlens.exe` or `.\target\release\robotlens.exe`.

```bash
./robotlens analyze --strict examples/output.xml
./robotlens analyze examples/output.xml --html -o review.html
```

Open the HTML file locally with JavaScript enabled. The example has one failure. Expand a test to see its original message and recorded keyword path. For a larger example, open [the checkout investigation](../examples/investigation.html) from an extracted bundle. GitHub displays the source of HTML files.

Expand **Prepare an investigation note** to draft a handoff. It starts with a sample of selected tests and the first example’s path. Original messages require a separate click. Review names and messages for secrets. Copy edits before changing selection. RobotLens sends nothing. The HTML itself contains raw evidence.

## Copy an investigation note

For sensitive notes, select the reviewed text and press Command+C on Mac or Ctrl+C on Windows or Linux. Paste into a private draft and compare it with the preview before sharing. An earlier clipboard entry can contain an original message you excluded. In RC5, even a “Copied.” message cannot confirm the pasted contents. Automated Chrome testing on macOS reproduced a stale first paste on both the dashboard and a separate test page. The owner’s manual Mac check passed in ordinary browser sessions.

Use [Keyword timing](TIMING.md) to investigate slowdowns in the same report.

## Compare two runs

Put the baseline first. Choose runs of the same suite under comparable conditions.

```bash
./robotlens analyze examples/history/run-06.xml examples/history/run-07.xml --html -o changes.html
./robotlens analyze before.xml current.xml --json --fail-on-failure -o analysis.jsonl
```

In the first example, **Apply discount** is still failing and **Refresh access token** recovered. Select **Other changes** to see the recovery. With your own reports, select **New or changed** to prioritize failures whose status, message or keyword path changed. A test can switch from “Card declined” to “HTTP 503” while its status remains FAIL.

Choose **Failed tests** to inspect individual evidence. Search includes both runs, identifiers, messages and keyword names. Search and filters narrow the list. The top counts always describe the full input. Group numbers refer only to this report.

## Reproduce the checkout investigation

From a source checkout with Robot Framework 7.5.1 installed, choose a fresh directory name and run the following in Bash. Only the example generator needs Python. It runs a synthetic suite twice and expects the tests to fail.

```bash
python3 scripts/investigation_demo.py checkout-demo
./target/release/robotlens analyze checkout-demo/before.xml checkout-demo/current.xml --html -o checkout-demo/review.html
```

The 300-test example has 187 failures in five patterns, 150 pass-to-fail transitions, 21 changed failures, 16 ongoing failures, 9 recoveries and 104 stable passes. The first group contains 143 sign-in cases with HTTP 503 messages. Inspect group 2 for 21 coupon cases whose error changed. The example deliberately varies request IDs. Add `--exact` to see all 187 distinct messages.

## What a group means

RobotLens groups matching final messages and recorded failing paths, including phase. Groups can span suites. Blank messages without paths are kept separate. Shared symptoms are a starting point for investigation. Verify common causes using the original logs. Identical generic assertions can describe unrelated problems. Different wording can split one incident.

By default, whitespace-delimited `request_id=`, `trace_id=`, `request-id=` and `trace-id=` tokens with hexadecimal digits or hyphens and at least one decimal digit have their values replaced with `<id>` for comparison and grouping. Matching is case-sensitive. Literal `<id>` messages bypass normalization. All other text, including HTTP status codes, amounts and whitespace, remains significant. Use `--exact` to disable this. The original message is always available in case records. Normalization does **not** redact sensitive data.

Each path is an outer-to-inner chain of keyword names with owner or library when present. RobotLens retains the last failing branch in each test setup, body and teardown, plus applicable failing suite fixtures. It drops failures nested under passing handlers and retries. It cannot reconstruct removed keywords, diagnose a service from a message, distinguish all continued failures or reliably infer the first cause. A fixture failure can affect many final outcomes without the test bodies failing individually.

Two-file analysis joins by exact suite path and name. Renames can appear as removal and addition. Single-file analysis keeps duplicate cases. Two-file text and JSON analysis reject ambiguous identities with exit 2. Two-file HTML falls back to the current failure queue and aggregate timing, clearly labeled. No test identities are guessed. [Review findings](ADVISOR.md) for shared causes and possible source locations. A missing test means absent from these inputs, which may reflect filtering. Repeated instability needs more runs. Use `flaky` or `history` for that.

## Automation contract

Use `analyze [BEFORE] CURRENT --json`. Each line is an object in a separate [analysis format](../analysis-v1.schema.json). Validate the first record’s format before consuming the rest. The existing `compare` command still emits status changes only.

1. One **analysis** record gives current counts, paths, grouping mode and change counts. Without a baseline, all tests count as `observed`. With a baseline, `unchanged` includes stable passes and skips. Removed tests also count toward changes, so do not sum changes to get the current total.
2. Each **group** precedes its **case** records. Groups sort by descending count of new or changed failures (`attention`), then descending size, then signature. Each current failure appears once. Inside groups, changed cases precede ongoing failures.
3. Other comparison changes follow with a null group. Missing sides are null. Stable nonfailures are omitted. Outcome messages are retained for FAIL and SKIP. Only FAIL carries traces.

| Change | Meaning |
|---|---|
| regression | PASS to FAIL |
| changed_failure | FAIL to FAIL with different signature |
| now_failing | SKIP to FAIL |
| recovered | FAIL to PASS |
| now_skipped | PASS or FAIL to SKIP |
| now_passing | SKIP to PASS |
| added / removed | Present on one side only |
| observed / unchanged | No baseline / same outcome and failure signature |

The terminal shows up to ten groups, three examples per group and ten other changes. HTML and JSON retain all findings. Exit 0 is a completed report. With `--fail-on-failure`, exit 1 indicates failures in the current file, including existing failures. Exit 2 or abnormal termination invalidates all results. See [agent safety](AUTOMATION.md).

## Boundaries

Supply one or two inputs, at most one from stdin. Analysis runs serially. The [resource flags](GUIDE.md#control-resource-use) apply. In addition, analysis rejects more than 128 MiB of combined test IDs, names and final message bytes per run after teardown corrections. This is not a memory ceiling. Test identities, paths, traces, failure messages and comparison data remain in memory. Limit input, test count, output and job resources independently. Use `summary` for counts alone.

Use a private local directory for output and temporary files. Treat all report text as untrusted data. Use `-o` to preserve UTF-8 on Windows PowerShell 5.1. A forced termination can leave a staging file even with `--memory-only`. Check for active writers before manually removing confirmed stale files.
