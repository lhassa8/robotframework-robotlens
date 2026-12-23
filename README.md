<p align="center">
  <img src="docs/robotlens.png" alt="RobotLens robot inspecting a check mark through a magnifying glass" width="148">
</p>
<h1 align="center">RobotLens</h1>
<p align="center"><strong>Find the first keyword worth investigating in a Robot Framework run.</strong></p>

<p align="center"><a href="https://pypi.org/project/robotframework-robotlens/">Install the beta from PyPI</a> · <a href="docs/walkthrough.mp4">Watch the 30-second demo</a> · <a href="LICENSE">MIT license</a></p>

**187 tests failed. Where do you start?** In our [synthetic checkout suite](examples/investigation.html), 143 failures show the same HTTP 503 from the authentication service. Start with the shared `Create session` keyword. Another 21 tests failed in both builds, but the error changed from a declined card to an incorrect price. Those failures deserve a fresh look even though their status stayed red.

**RobotLens reads the `output.xml` files Robot Framework already produces.** It groups failures by message and keyword path, compares runs and shows where your suite spends time. Use it to decide which test, keyword or shared fixture to inspect first in Robot’s `log.html`. You can work locally on a finished run without rerunning tests, adding a listener or setting up a server.

<p align="center"><a href="#try-it">Quickstart</a> · <a href="docs/GUIDE.md">User guide</a> · <a href="docs/AUTOMATION.md">CI and agents</a> · <a href="CONTRACT.md">JSON contract</a> · <a href="DEVELOPMENT.md">Development</a></p>

[Download the silent walkthrough (MP4)](https://raw.githubusercontent.com/lhassa8/robotframework-robotlens/main/docs/walkthrough.mp4) · [Explore the offline dashboard](examples/investigation.html) · [Read the field cases](docs/FIELD.md)

The video follows the checkout example from 187 failures to five groups. The smaller `robotlens demo` below lets you practice on one deliberate failure. Download the HTML example to explore all five groups locally.

## Try it

**Beta · Python 3.9+ · Linux x86-64 with glibc 2.34+ and libgcc, Apple Silicon and Windows x64.** Start in a fresh, writable folder with recent pip. The wheel includes the engine. The demo needs no compiler or Robot Framework installation. The Mac engine is signed and notarized. The Windows executable is unsigned. Respect OS warnings.

[RobotLens on PyPI](https://pypi.org/project/robotframework-robotlens/1.0.0rc6.post3/) · [Hash-verified installation](INSTALL.md#install-with-pip) · [Offline kit](INSTALL.md#offline-kit)

If you already have a Robot Framework virtual environment, activate it and run:

```sh
python -m pip install --pre robotframework-robotlens
robotlens demo
```

To try this exact beta in a separate environment, follow the steps for your platform.

**Linux x86-64 and Apple Silicon**

```sh
python3 -m venv .venv
.venv/bin/python -m pip install robotframework-robotlens==1.0.0rc6.post3
.venv/bin/robotlens --companion-version
.venv/bin/robotlens --version
.venv/bin/robotlens demo
```

**Windows PowerShell**

New to Python or missing the launcher? Follow the [Windows guide](INSTALL.md#install-with-pip) first. It includes the absolute interpreter path alternative. Use the shortcut below after confirming that `py -3 -V` works.

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install robotframework-robotlens==1.0.0rc6.post3
.\.venv\Scripts\robotlens.exe --companion-version
.\.venv\Scripts\robotlens.exe --version
.\.venv\Scripts\robotlens.exe demo
```

Expect **robotframework-robotlens 1.0.0rc6.post3** and **robotlens 1.0.0-rc.6**. The Python package adds the demo, discovery and listener to the RC6 engine. The explicit paths avoid an older system command. [Installation and troubleshooting](INSTALL.md#install-with-pip)

Open **robotlens-demo.html** locally. Expand the failed test and look for **BuiltIn.Fail**. For your own results, replace `demo` with `analyze --strict "path/to/output.xml" --html -o review.html`. Choose a new destination each time.

For automatic discovery, run the environment’s executable by absolute path without arguments from your results folder. It checks the current directory, results/ and reports/ for output.xml and writes **robotlens.html** beside it. RobotLens keeps the report local.

**Already using Robot Framework?** Install the companion into your project environment and use its Python to run `python -m robot --listener RobotLens tests/`. Robot still determines the test outcomes. Use explicit analysis if CI requires a dashboard.

On Apple Silicon use native arm64 Python. The embedded CLI is Developer ID signed and notarized. Keep OS protections enabled.

## When is RobotLens useful?

| What happened in your suite? | What RobotLens shows | What to check next |
|---|---|---|
| A whole suite went red after cleanup | Tests affected by a shared suite teardown and their recorded outcomes before the suite override | Inspect the teardown before debugging each test body. |
| CI is green but getting slower | Keyword call counts, time per call and repeated waits | Check whether a keyword slowed down or a loop started calling it more often. |
| A rerun passed | A pass, fail and skip timeline across saved runs | Look for repeated changes before closing the issue. |
| Your team needs a failure summary in CI | Structured JSON Lines with affected tests and keyword paths | Attach the evidence to a ticket or give it to a [review agent](docs/AUTOMATION.md). |

For a single failure with an obvious error, open Robot’s log directly. RobotLens earns its place when you’re scanning many failures, comparing builds or looking for time you could save on every run. **Robot Framework remains the authority on test outcomes.** A shared symptom is a lead to verify.

## Try it on your last build

**Try it on a familiar failure.** Time how long it takes to find the first useful lead. Check that lead against the original log and [tell us where it helped or misled you](CONTRIBUTING.md).

With the intended virtual environment activated or the native CLI on your PATH, run this in the directory containing a trusted `output.xml` and choose a fresh output filename.

```bash
robotlens analyze --strict output.xml --html -o investigation.html
```

Open `investigation.html` locally. Start with **Review findings**, expand a failure group and follow its keyword path in Robot’s log. If the suite passed, check the timing tab for expensive keywords. To see what changed, add the earlier XML first.

```bash
robotlens analyze --strict before.xml current.xml --html -o comparison.html
```

**Explore without installing anything.** Open [examples/investigation.html](examples/investigation.html) from a downloaded copy with JavaScript enabled. GitHub displays the HTML source. In this synthetic example, select group 2 and expand a coupon test to compare both messages and keyword paths.

[![Investigation queue showing 187 failures in five groups and their keyword paths](docs/investigation.png)](docs/INVESTIGATION.md)

Expand **Prepare an investigation note** to draft a ticket with affected tests and the keyword path. Original messages are opt-in. Review the note for sensitive data before sharing. [Check the pasted text](docs/INVESTIGATION.md#copy-an-investigation-note) before sending it.

[Investigation guide](docs/INVESTIGATION.md) · [Agent record schema](analysis-v1.schema.json)

## How much time can one shared keyword cost?

[Read twelve real-world investigations and one measured change](docs/FIELD.md) · [GitHub Actions, GitLab and Jenkins recipes](docs/AUTOMATION.md#add-to-a-linux-ci-job)

One shared cleanup keyword called a one-second sleep **110 times** in a passing SQLite test run. The [advisor](docs/ADVISOR.md) shows the caller, time, examples and a possible source line. In a local experiment on [DatabaseLibrary](https://github.com/MarketSquare/Robotframework-Database-Library/blob/2c75ffb3ad523603c2bf1c8571e8012b9e5a2808/test/resources/common.resource#L121-L126), removing that delay brought the median of five runs from 122.42 to 11.30 seconds. Each run had 114 passes and 51 skips. Verify synchronization on each backend before making a similar change.

```bash
robotlens advise output.xml --source . --html -o findings.html
robotlens advise monday.xml tuesday.xml wednesday.xml current.xml
```

Treat findings as hypotheses. Use the matching source folder for line hints. Open the [offline advisor example](examples/advisor.html) from a downloaded copy. For an incomplete or rejected run, use [diagnostic mode](docs/ADVISOR.md#diagnostic-mode). It always returns a nonzero exit code.

## All tests passed. Why was this run slower?

Open the downloaded [timing demo](examples/timing.html) locally. In these simulated runs, **Get Catalog** went from 20 to 123 ms per call. **Verify Inventory** stayed near 25 ms, but ran 24 times instead of four. One clue points to the service, the other to the loop calling it.

[![Passing run showing keyword totals, call counts and time per call](docs/timing.png)](docs/TIMING.md)

```bash
robotlens profile before.xml current.xml
robotlens analyze before.xml current.xml --html -o timing.html
```

The [timing guide](docs/TIMING.md) explains how RobotLens subtracts nested calls, flags partial data and reports measurements for agents. Parallel workers can overlap, so measured keyword totals can differ from build duration.

## Would you close the issue after one pass?

Compare the last two builds in the [seven-run demo](examples/history/). The only change is a recovery. The **Refresh access token** test in the Checkout suite went from **FAIL to PASS**.

Look back five more runs and you can see why the team might keep the issue open.

```text
Run       1   2   3   4   5   6   7
Result    P   F   P   P   S   F   P
```

Ignoring the skip, the test switched between pass and fail **four times**. RobotLens flags it as a **flaky candidate**. On a real project, you’d check the Robot logs for runs 2 and 6 to see whether both failures have the same cause. The pattern alone can’t tell you whether the test, the application or the environment was responsible.

[![RobotLens history dashboard showing 12 tests across seven runs, one flaky candidate, one regression and one recovery](docs/history.png)](docs/GUIDE.md#read-a-timeline)

**Try the dashboard without installing anything.** Open [examples/history.html](examples/history.html) from a downloaded source tree or extracted native bundle in a browser with JavaScript enabled. Select **Flaky candidates**, then select a run to see its counts. GitHub shows HTML as source.

## How it fits with your existing tools

- **Robot Framework** runs your tests and produces detailed reports. Use Rebot to merge reruns and Robot’s log to inspect the failing keyword. Keep the original XML files if you want to see what changed on retry.
- **RobotLens** keeps runs separate so you can see changes over time. It matches tests by suite path and name. Renaming a test can look like removing one and adding another. The native executable runs locally without Python, a database or a server.
- **Custom scripts and dashboards** make sense when you need your own matching rules, shared storage or long-term reporting. RobotLens gives you a quick comparison or a self-contained HTML timeline from files you already have.


## Examples from source

To explore a report without installing anything, open the [synthetic checkout investigation](examples/investigation.html) locally. The commands below assume a source checkout with the examples.

**Source checkout** — With [Rust 1.88.0 installed through rustup](DEVELOPMENT.md), run from the repository root in Bash or Zsh

```bash
cargo +1.88.0 build --release --locked
./target/release/robotlens analyze --strict examples/output.xml --html -o demo.html
./target/release/robotlens summary examples/output.xml
./target/release/robotlens flaky examples/history/*.xml
./target/release/robotlens history --html examples/history/*.xml --output trends.html
```

In the source checkout, open `demo.html` and look for `BuiltIn.Fail` in the single failure group. The demo summary should read

```text
"examples/output.xml"  3 tests   1 passed   1 failed   1 skipped
```

Open `trends.html` locally. Expect 12 distinct tests and one flaky candidate. Pick a fresh filename on each run. RobotLens refuses to replace an existing file.

## Choose a command

These examples assume `robotlens` is on your PATH. Substitute your executable path if needed.

| I want to… | Command |
|---|---|
| Prioritize findings and see possible source lines | `robotlens advise output.xml --source .` |
| Inspect incomplete results | `robotlens diagnose broken.xml` |
| Find expensive keywords | `robotlens profile before.xml current.xml` |
| Group failures and trace keywords | `robotlens analyze output.xml` |
| Count outcomes | `robotlens summary output.xml` |
| See only failures and their messages | `robotlens failures output.xml` |
| See new, removed or changed tests | `robotlens compare before.xml after.xml` |
| Review multiple runs, oldest first | `robotlens history first.xml next.xml latest.xml` |
| Find repeated pass/fail changes | `robotlens flaky first.xml next.xml latest.xml` |
| Search and sort results offline | `robotlens html output.xml -o report.html` |
| Stream one JSON object per test | `robotlens export output.xml` |

Use `robotlens --help` for the full flag list. For rerun merging and keyword-level details, use Robot Framework's Rebot and logs.

## Automate safely

Use a private per-job directory. Interrupting an export can leave a staging file containing report data, even when no final file appears. Wait for all writers to exit before cleaning up that job’s files.

```bash
robotlens summary --strict --json --min-executed 1 --fail-on-failure output.xml
```

| Exit | Meaning | What to do |
|---|---|---|
| `0` | Valid report, no requested condition fired | Read the results. Failed tests can still be present by default. |
| `1` | Valid report, a requested condition fired | Keep the report and apply your CI policy. |
| `2` | Invalid input, arguments, limit or processing error | Discard all output, even valid-looking earlier lines. |

Provide complete, trusted UTF-8 Robot or Rebot XML in schemas 2–5. Test names, paths and messages can contain secrets. Keep generated HTML, JSON, temporary files and diagnostics private. [Limits and data handling](docs/GUIDE.md#control-resource-use)

## Go deeper

- **Using RobotLens** · [Installation and rollback](INSTALL.md) · [Examples and troubleshooting](docs/GUIDE.md)
- **Automating results** · [CI and agent recipes](docs/AUTOMATION.md) · [v1 contract](CONTRACT.md) · [JSON Schema](robotlens-v1.schema.json)
- **Working on the code** · [Developer setup](DEVELOPMENT.md) · [Agent instructions](AGENTS.md) · [Changes](CHANGELOG.md)
- **Reporting concerns** · [Private security reports](SECURITY.md) · [Beta feedback](CONTRIBUTING.md)
- **Licensing** · [Third-party notices](THIRD-PARTY.txt)

## License

RobotLens is available under the [MIT License](LICENSE). Include the copyright and permission notice with copies or substantial portions. Dependencies have their own [notices](THIRD-PARTY.txt).
