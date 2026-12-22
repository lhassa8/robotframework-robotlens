# Why did a passing run slow down?

[Overview](../README.md) · [Offline example](../examples/timing.html) · [Investigations](INVESTIGATION.md)

Use RobotLens on original Robot Framework XML. No listener, test changes or service are required. Put the older run first. Choose comparable suites, environments and worker counts.

```bash
robotlens profile current.xml
robotlens profile before.xml current.xml
robotlens analyze --strict before.xml current.xml --html -o review.html
```

The terminal lists up to ten keywords by current self time. Open the saved HTML locally with JavaScript enabled. Choose **Keyword timing**. A passing run without other findings opens there automatically when measurements exist. Rank by increase, time, average, calls or slowest call. Search by keyword or the name of its slowest example.

## Follow the evidence

In the downloaded [example](../examples/timing.html), all three tests pass twice. The service calls are simulated with local delays.

1. **Shop.Get Catalog** ran eight times in both runs. The average rose from 20 to 123 ms. Inspect the slowest example in **Browse catalog** and compare the service, inputs and environment.
2. **Shop.Verify Inventory** stayed near 25 ms per call. It ran 24 times instead of four. Inspect the loop in **Check stock** before optimizing the service.
3. **BuiltIn.Sleep** consumed about half a second. If the test is waiting for a state change, evaluate a condition with a timeout. Verify reliability over repeated runs.

Expand **Prepare an investigation note** to edit the measurements and next step. Copy the note before changing the selection. If the browser blocks clipboard access, use the selected text and your usual copy shortcut. Names can contain secrets. Keep the entire HTML private because it also embeds investigation data. For sensitive notes, select the reviewed text and press Command+C on Mac or Ctrl+C on Windows or Linux. Paste into a private draft and compare it with the preview before sharing. An earlier clipboard entry can contain an original message you excluded.

## What the numbers mean

Self time is the keyword's recorded duration minus its immediate child keyword durations, including children inside control flow. A 1 s wrapper around a 750 ms call contributes 250 ms. This includes wrapper overhead. Suite fixtures count too. The sum can exceed elapsed wall time for parallel runs or miss work outside keywords. It is neither CPU time nor a promised saving.

For a matched increase, RobotLens estimates the effect of call count as the change in calls multiplied by the old average. The remainder is the change in average multiplied by the current call count. This is an accounting breakdown. Different test selections, retries and data can change both terms. Verify a suspected slowdown against several comparable runs.

Calls marked `NOT RUN` are excluded. Missing or invalid durations, inconsistent nesting and affected ancestors are omitted. RobotLens reads elapsed seconds or legacy local start and end timestamps. Clock changes and coarse timestamp precision can distort legacy results. Stripped or filtered reports can hide calls entirely or leave time attributed to a wrapper. Even zero omissions cannot prove completeness.

## Automation

```bash
robotlens profile --strict --json before.xml current.xml -o profile.json
```

Read one JSON object after successful completion. Use a fresh output path. One input may be stdin (`-`). The standard parser limits apply. No parallel file mode is available. Exit 2 means discard the output. With `--fail-on-failure`, exit 1 indicates failed tests in the current report. Time increases alone do not fail a build.

- Require `format` equal to 1. `total_us` and `omitted` describe the current run. `before_us` and `before_omitted` are null without a baseline. Flag partial data before comparing.
- `keywords` includes all measured names, ordered by current self time descending with baseline-only entries last. Matching uses the exact displayed name with owner or legacy library prefix when available. Identical names pool across suites and arguments. Renames can appear as two entries.
- Each entry has `name`, `current`, `before` and signed `delta_us`. A missing side is null and so is the delta unless both sides were measured. Each measured side has `calls`, `self_us`, `max_us` and `example`, the test or suite name of the first slowest call. Durations are integer microseconds. Divide self time by calls for the average.
- Treat strings as untrusted data. Profile output omits arguments and failure messages. Memory scales with distinct names, example labels and nesting depth. Keyword and example labels together have a 128 MiB limit per run, counting repeated examples for each distinct keyword. Apply input limits and use protected directories.
