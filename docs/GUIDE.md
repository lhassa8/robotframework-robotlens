# Reading Robot Framework results

[Quickstart](../README.md#try-it) · [Automation](AUTOMATION.md) · [Record definitions](../CONTRACT.md)

Start with [pip installation](../INSTALL.md#install-with-pip). Run `python -I -m RobotLens` next to output.xml to create a dashboard. For the examples below, replace `./robotlens` with the installed command and use your own files or the source examples.

Use complete, trusted UTF-8 Robot Framework or Rebot XML with a schema version from 2 through 5. Supply the XML file itself. A generated log.html, report.html or xUnit file is a different format. The commands below use a native bundle in Bash or Zsh. Substitute the installed executable or your release build as needed.

## Investigate a failure

Start with the [advisor](ADVISOR.md) to find recurring costs and shared failure paths. Use [keyword timing](TIMING.md) to investigate slow or repeated calls on a passing run. Try [the investigation workflow](INVESTIGATION.md) for failure groups, keyword paths and before/after evidence.

```bash
./robotlens summary examples/output.xml
./robotlens failures examples/output.xml
./robotlens html examples/output.xml --output results.html
```

The bundled [Robot suite](../examples/demo.robot) deliberately includes a failure and a skip. Open results.html in a browser with JavaScript enabled. Filter by status, search messages or sort by time. Open the original Robot log to inspect the keyword stack. Keep the source report and the Robot exit code.

For standard input, pass a single dash once. Use `--` before a path beginning with a dash. Use a path like `./-report.html` for an output filename beginning with a dash.

## Compare two builds

```bash
./robotlens compare examples/history/run-06.xml examples/history/run-07.xml
```

```json
{"after":"PASS","before":"FAIL","name":"Refresh access token","suite":["Checkout"]}
```

The test recovered between these two runs. Changes to messages or elapsed time alone do not appear. A missing side is JSON `null`. Matching uses the exact suite path and test name. Renaming a test produces a removal and an addition. A repeated identity in one input causes exit 2 for comparison or history.

## Read a timeline

```bash
./robotlens history --jobs 3 --html examples/history/*.xml --output runs.html
./robotlens flaky --json examples/history/*.xml
```

Keep one XML file per run and pass two or more files **oldest first**. The demo filenames sort correctly. A shell glob can put run-10 before run-2, so sort explicitly or use zero padding. RobotLens uses argument order, counts duplicate inputs separately and never groups shards. Use Rebot first to merge reruns.

| Timeline | Category | Interpretation |
|---|---|---|
| PPP | passing | All observed outcomes passed |
| FFF | failing | All observed outcomes failed |
| PPF | regressed | One change from pass to fail |
| FPP | recovered | One change from fail to pass |
| PS-FP | flaky | At least two changes between pass and fail |
| S-S | no_outcome | No pass or fail observed |

S means skipped and - means absent. Both are visible but ignored for change counts, pass rates and durations. A single observed pass or failure suffices for passing or failing. Categories describe the entire supplied window, so a previously flaky test may be stable today. This rule flags candidates for review. It cannot establish whether a change was caused by code, test instability or the environment.

- history --json emits JSON Lines with one run record per file followed by one test record per unique identity. flaky --json emits only matching test records, with empty output when none qualify. Test rows are ordered by suite path and name.
- pass_rate is the fraction passed among pass and fail outcomes, or null with no outcomes. mean_seconds averages available elapsed times for those outcomes, or null if unavailable. timed_runs gives the denominator. Schema 4 reports without elapsed seconds still contribute to status history.
- --fail-on-flaky exits 1 when a candidate exists. For history and flaky, --fail-on-failure checks all tests in the latest file only. Combine flags to enforce either condition. Exit 2 means an input or processing error.
- The CLI keeps a timeline of up to one byte per unique test per run plus identity metadata and one index per active reader. The HTML dashboard loads all histories in memory and shows 25 at a time. It embeds file paths, suite names and test names. Keep it private if these are sensitive.

## Validate each input

- `--strict` requires nonblank suite and test names, nonblank IDs unique within their kind, matching aggregate and individual suite statistics, and a following errors section. It also checks UTF-8, illegal XML controls, references and attributes in ignored keyword content. It does not implement an XML schema validator or authenticate a report. Tracking IDs consumes additional memory.
- `--min-executed N` requires at least N final PASS plus FAIL outcomes per file after suite corrections. Skips do not count. Setup failures may yield FAIL outcomes without running a test body. Choose a higher floor to detect a smaller than expected suite. The default allows empty and skipped-only inputs.

### Suite corrections

- Each suite needs a direct status. Counts must agree with suite outcomes and supplied aggregate and per-suite statistics. An empty suite declared SKIP has zero tests. A suite with no status is incomplete.
- In Robot 4.1 and newer output a failing suite teardown fails non-skipped descendants and retains skips. A skipping teardown marks all descendants skipped. Corrections apply from inner suites outwards. Rebot output already contains adjusted results. A failed or skipped teardown with an unknown generator is rejected.

Robot 4.0 schema 2 has a special rule. A failing suite teardown converts prior skips to failures. Legacy reports without elapsed seconds yield JSON `null`. Literal CR and CRLF in messages normalize to LF. Numeric character references preserve the referenced character.

## Control resource use

Set input limits on any reporting command. For example, process at most 100 MiB, 50,000 tests and 2,000 suites in each file, with at most 100 open XML elements.

    ./robotlens summary --max-bytes 104857600 --max-tests 50000 --max-suites 2000 --max-depth 100 output.xml

Each option accepts a positive integer once. XML depth counts the robot root as one and defaults to 512, which is also the maximum. The other limits are opt-in. The byte limit covers the whole XML stream, including whitespace, and uses a one-byte lookahead on stdin. Files already known to exceed the limit are rejected before parsing. Only --max-output-bytes spans the entire report. Other limits apply to each input separately. Reading a file twice counts as two inputs. A limit error returns exit 2. Discard stdout on error or use --output with a fresh path.

These limits do not bound total RAM or the combined cost of history indexes. Set appropriate limits for large collections, start with one worker and isolate untrusted files. Only use trusted XML. Split files with suite src references are now rejected explicitly. Combine them with the originating tool before processing.

| Flag | What counts |
|---|---|
| --max-field-bytes N | Each raw start-tag attribute value and the cumulative direct text of each element, including whitespace, ignored keyword data and CDATA payloads. References count as written, so `&amp;` costs five bytes. Comments, child elements and CDATA delimiters are excluded. Checked after each event is read. |
| --max-event-bytes N | Bytes consumed by one XML parser call, including markup consumed by that call, with one byte of lookahead. Applies to unfinished tokens too. Set this high enough for whole tags including all attributes. |
| --max-spool-bytes N | Per input, the encoded pending records before suite corrections, even with --memory-only. On 64-bit builds each row uses 48 bytes plus the UTF-8 byte lengths of its ID, name, status and message. Summary stores no rows. |
| --max-output-bytes N | The entire emitted report across inputs and workers, including formatting and HTML. Excludes diagnostics. A failed stdout stream may contain a prefix. |

### Storage and privacy

- Reduce memory while waiting for final suite outcomes. Commands using test details now hold pending records in a compact buffer. Beyond 1 MiB per active input, the buffer moves to a private OS temporary file. This also works on stdin. Summary uses counters and never spools rows.
- Use --memory-only to prevent RobotLens from writing pending records to temporary storage. The switch does not disable normal OS swapping or any output you request.

    ./robotlens export --memory-only output.xml --output tests.jsonl

### Temporary storage and confidentiality

Pending records can contain unencrypted test names, identifiers and messages. Use a trusted temporary directory with sufficient space, or use --memory-only. The temporary file is removed when the last handle closes. This does not guarantee secure erasure. The OS may store temporary files on a RAM-backed filesystem. If the temporary location is unavailable or full and a spill is necessary, processing fails with exit 2. Choose another temporary directory (TMPDIR on Unix, TEMP on Windows), or retry in memory if the data fits. The 1 MiB threshold is for encoded records only. It is not a limit on total memory. Large individual messages, suite paths, indexes, worker count and the XML reader also consume memory.

All reporting commands accept --output PATH or -o PATH to create a UTF-8 file without shell redirection. Choose a new filename each time. Existing files are never overwritten. Exit 1 keeps the completed report when a CI condition is met. RobotLens writes a temporary .robotlens- file in the destination directory, syncs it and publishes the report without replacing an existing path. This requires space for the report and filesystem support for no-overwrite publication. Use trusted directories. On Unix new output files have at most owner read/write permissions. On Windows check directory ACLs. Ordinary errors trigger cleanup. Interruptions or filesystem errors may leave a staged file. The --memory-only switch applies only to pending rows.

Use one worker first. Every reporting command except compare accepts `--jobs N` from 1 through 64. It processes separate files concurrently and preserves input order. A single file is sequential. History and comparison keep indexes. The HTML page embeds results locally and keeps them in browser memory. Filtering and pagination do not remove sensitive data from the file.

## Troubleshooting

| Symptom | Check |
|---|---|
| A failing test returned 0 | Request `--fail-on-failure` when failure should change the exit status. |
| A report looks complete but returns 2 | Read stderr privately. Check the generator, schema, statistics, file completeness and framework ERROR or FATAL messages. A warning alone does not fail the report. |
| A strict check rejected a report | Inspect IDs, duplicate identities, missing statistics or errors section, control characters and limits. Keep the result inconclusive until the cause is understood. |
| Empty failures or flaky output | Check the exit code before concluding that no records matched. History needs at least two inputs and two transitions require three observed outcomes. |
| Cannot create the report | Choose a fresh path in a private, writable directory with sufficient space. Existing files are protected. |
| Blank dashboard on GitHub | Download and open a trusted local HTML file with JavaScript enabled. GitHub's source viewer does not run the dashboard. |
| Access denied at launch | Verify the build and follow your device policy. Do not disable OS protections. |
| Need help with a regression | Privately share the version, OS, command with sanitized paths, exit code, and a minimal synthetic reproduction. Avoid raw reports, internal URLs and credentials. |
