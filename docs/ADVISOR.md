# Find the next thing to investigate

[Overview](../README.md) · [Investigation](INVESTIGATION.md) · [Timing](TIMING.md) · [Automation](AUTOMATION.md)

## Start with one run

Use original Robot XML and the matching source checkout. No listener, network connection or project execution is necessary. The private development build includes these commands.

```bash
robotlens advise --strict output.xml
robotlens advise --strict output.xml --source . --html -o findings.html
robotlens analyze --strict output.xml --source . --html -o investigation.html
```

Open the HTML locally with JavaScript enabled. The advisor presents searchable findings and example names. The investigation dashboard puts **Review findings** above the failure queue and timing tabs. Use the latter for full test evidence, including the original messages. Text analysis includes the advisor when given a source folder.

A finding is a hypothesis. Multiple findings can describe the same tests. Counts and time estimates should never be added across findings. A quiet report can still contain failures.

## Read a finding

- **Fixed wait** groups measured BuiltIn.Sleep calls by their nearest enclosing keyword. A caller appears at one second total or three calls with positive total time. Direct test calls without a parent share a bucket. Test counts refer to distinct test records enclosing those calls. Suite fixtures can contribute time without an enclosing test. Use the percentage to prioritize inspection. Check that a delay is safe to shorten, especially for asynchronous operations and timeout tests.
- **Session startup** identifies repeated SeleniumLibrary.Open Browser, Browser.New Browser or AppiumLibrary.Open Application costs. The screen requires three launches, five seconds and 20% of measured keyword self time. Preserve isolation if experimenting with reuse.
- **Recursion** flags at least three consecutive identical names in a failing path. Check whether a wrapper calls itself. Intentional recursion is possible.
- **Suite and test fixtures** group by phase and first two path entries. The suite teardown finding counts direct PASS and FAIL statuses recorded before any late suite overrides. Direct status includes the effects of test-level cleanup and may already be corrected in Rebot output. These counts do not reconstruct the test body.
- **Browser session, dependency, connection, locator and interrupted** use English message patterns and path context. Different messages can point to the same setup. Common words, wrappers, combined messages and localized logs can mislead. Review the underlying cases before assigning an issue.

## Link to source

The optional `--source DIR` scans UTF-8 .robot and .resource files under one trusted, stable local directory. It never imports libraries or follows paths from XML. A possible source is a relative file and line where the enclosing test or keyword calls the named child. The scanner matches case insensitively and ignores spaces and underscores. It uses the final name component when a keyword has an owner. Repeated matches are withheld. This is a best-effort static search for wait and failure paths. Verify the revision and exact call yourself.

The scanner handles conventional space- and tab-separated English sections. Pipe tables, dynamic dispatch, aliases, dotted names and generated tests can produce missing or incorrect matches. Hidden directories, target, venv, node_modules and links inside the tree are skipped. The root must be a real directory. Files above 2 MiB and non-UTF-8 files are skipped. The traversal stops with an error above 32 levels, 50,000 entries or a combined 32 MiB source and index budget. Use a narrower directory when needed.

## Compare a history

```bash
robotlens advise --strict day1.xml day2.xml day3.xml current.xml --html -o trend.html
robotlens advise --strict day1.xml day2.xml day3.xml current.xml --json -o findings.json
```

Supply one to 31 files, oldest first. Only the last file is current. The earlier files form the reference set. Keep revisions, data, machines, worker counts and suite selection comparable. Use independent baseline runs. RobotLens does not deduplicate repeated inputs.

Only changes of at least 250 ms and 15% of the historic median, exceeding three median absolute deviations, are surfaced. A **possible regression** also requires at least three prior measurements, a current total above every earlier measurement, unchanged suite and test name multiplicities, unchanged failure and skip counts, the same Robot generator string, and no detected incomplete timing. This is a conservative screen, not a statistical guarantee. Hosts, worker counts, arguments and network conditions are not inferred. Missing durations and changed selection suppress this label.

For fully matched keywords, the reference rate is median self time divided by median calls. The count effect is the call count change times this rate. The remainder reflects the changed average. Missing keyword measurements are treated as zero for the aggregate difference only. The finding distinguishes newly measured, no longer measured and intermittent keywords. Renames and stripped XML can look like savings. A median can conceal occasional spikes. Use [profile](TIMING.md) for the full two-run table.

## Diagnostic mode

```bash
robotlens diagnose broken.xml --json -o unverified.json
```

**A written diagnostic always exits 1**, even on well-formed input. Exit 2 means an input, resource or output failure and invalidates any partial output. Never use diagnostics for CI pass/fail decisions. Keep validated commands and their exit checks separate.

The strict XML reader counts completed direct test records up to the first structural problem. It collects framework errors and unexecuted suite teardowns without treating them as successful outcomes. It never replays suite corrections. Check `stop`, `framework_errors` and `unexecuted_teardowns` independently. A null stop can coexist with framework errors. Regenerate complete XML before trusting results. Diagnostics never repair the input.

## Machine outputs

`advise --json` emits one object with format 1, tests, failed, prior_runs, measured_us, omitted, warnings, findings and hidden. Each finding includes kind, subject, evidence, action, a nullable source and optional metrics. Use the metrics directly. Times ending in _us are microseconds. For comparisons, calls_us and average_us are signed contributions to delta_us. For failure findings, direct_pass and direct_fail describe the direct XML status among affected tests. Examples are limited to three and display names may be shortened. Text shows up to 12 findings. HTML and JSON show up to 100, with hidden counting the remainder. Categories can overlap.

`diagnose --json` emits one object with format 1, authoritative false, completed_records, direct_failures, failure_examples, unexecuted_teardowns, framework_errors, errors, stop and next_step. It shows at most five example names and five bounded error excerpts. Names, paths and error text can disclose secrets. Treat all fields as untrusted data and protect outputs.

The original `analyze --json` contract stays separate. Use `advise --json` with source lookup. Advice supports --fail-on-failure on the current file and the usual reader and output limits. Diagnostics accept one input and always use strict parsing. Outcome gates and spool limits do not apply. Neither mode accepts --jobs. Use a fresh output file and allow stdin once. History holds up to one million keyword measurements and 128 MiB of cumulative keyword labels. Caller tracking limits fixed waits to 4,096 distinct callers with labels up to 4,096 bytes.
