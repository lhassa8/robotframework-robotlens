# RobotLens v1 CLI and data contract

This is the proposed compatibility boundary for 1.0.0. RCs may change before stable release. Automation should pin a tested commit. [The JSON Schema](robotlens-v1.schema.json) validates individual records with draft 2020-12.

The new `analyze` command uses its own [investigation contract](docs/INVESTIGATION.md#automation-contract) and [record schema](analysis-v1.schema.json). The [timing format](docs/TIMING.md#automation) is a single JSON object from `profile --json`. The [advisor and diagnostic outputs](docs/ADVISOR.md#machine-outputs) have separate formats and exit semantics. The following v1 formats remain unchanged.

## Invocation and files

Use UTF-8 arguments. Supply one or more complete UTF-8 Robot or Rebot XML reports in schemas 2 through 5. Use a single dash once to read stdin. Use -- before filenames beginning with a dash. Options taking values use a separate argument. The supported automation interface follows.

| Invocation | Machine output |
|---|---|
| robotlens summary --json FILE... | One summary per input |
| robotlens export FILE... | One result per test |
| robotlens failures --json FILE... | Only final FAIL results |
| robotlens compare BEFORE AFTER | Changed, new and removed tests |
| robotlens history --json FILE FILE... | Run records followed by test histories |
| robotlens flaky --json FILE FILE... | Only test histories with two or more changes |
| robotlens html FILE... or robotlens history --html FILE FILE... | Self-contained HTML for people |

Use --version for the robotlens name and package version separated by a space. Use --help for syntax. Human text, help, diagnostics and HTML internals may change. Use JSON Lines for machine consumption. Each line is one UTF-8 object followed by LF. No rows means an empty byte stream. Key ordering and decimal formatting are not significant. All listed fields are required. The v1 schema is closed. Adding fields to existing records requires an opt-in format or a major release.

## Record meanings

- summary carries file, total, pass, fail and skip. The latter three are nonnegative integers summing to total. File is the supplied input string.
- result carries file, suite (root-to-leaf array of names), name, id, status, message and elapsed_seconds. Status is PASS, FAIL or SKIP after suite corrections. Missing elapsed time is null. Message defaults to an empty string. Results follow XML test order within each file.
- change carries suite, name, before and after. A missing side is null. Changed and added identities come first, followed by removals. Each group sorts by suite path and test name. Unchanged statuses are omitted.
- run carries type equal to run, the summary fields, one-based run and pass_rate. Inputs are ordered oldest first by the caller. Duplicate inputs count separately.
- test carries type equal to test, suite, name, timeline, category, flaky, changes, pass, fail, skip, missing, pass_rate, mean_seconds and timed_runs. Each position in timeline is P, F, S or a dash for missing. Ignore skips and absences when counting PASS/FAIL transitions. Zero outcomes gives no_outcome. Zero changes gives passing or failing. One change gives recovered or regressed. Two or more gives flaky. Durations average only available PASS/FAIL times. No durations gives null and zero timed_runs. Both rates use pass divided by pass plus fail, with null for a zero denominator.
- Comparison and history identify tests by exact suite path and name. Duplicate identities in one run cause exit 2. History test records sort by identity. Individual input commands preserve argument order even with --jobs. The default is one reader. Use 1 through 64 except on compare. Each --jobs value must be valid. If repeated, the last value applies.

## Exit and validation rules

- 0 means successful processing with no requested failing condition. Without failure flags a report containing failed tests can return 0.
- 1 means processing succeeded and a requested condition fired. --fail-on-failure evaluates every input for summary, failures, export and html. For compare, history and flaky it checks the last input. --fail-on-flaky applies to history and flaky, across the entire window. Either condition suffices.
- 2 means invalid arguments, a processing error, a framework ERROR/FATAL diagnostic or a limit violation. Discard the entire stream on any unexpected exit, signal or timeout. Diagnostics go to stderr when writable. Streaming can expose an earlier valid prefix before an error.

Use --output PATH or -o PATH with a fresh destination. Write ./-name for a destination beginning with a dash. Completed reports persist on 0 and 1. Normal processing errors discard staging files. Protect directories because outputs may contain confidential data. --memory-only controls pending rows only.

The optional --strict checks completeness and identities as described in [the user guide](docs/GUIDE.md#validate-each-input). --min-executed N requires at least N PASS or FAIL outcomes in each file. All numeric limits take a positive integer once. --max-bytes, --max-tests, --max-suites, --max-depth, --max-field-bytes, --max-event-bytes and --max-spool-bytes apply per input. --max-output-bytes applies to the entire report. Depth defaults to and cannot exceed 512. Other budgets are opt-in. See [the user guide](docs/GUIDE.md#control-resource-use) for byte accounting and implementation limits.
