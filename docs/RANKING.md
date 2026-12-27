# Testing the first recommendation

The Beta 2 evaluation uses the field examples as regression tests. The examples influenced the design. They are not a blind evaluation of diagnostic accuracy.

## Portable checks

In an isolated environment with the installed preview, run the following from the checkout. Use a new path for the two synthetic reports. Robot Framework 7.5.1 is needed for check.py and for the historical replay. The optional browser check uses Playwright and an existing Chromium executable.

```sh
python -I tests/review/priority.py synthetic
python -I tests/review/priority_browser.py synthetic /path/to/chromium
python -I tests/review/check.py
python -I tests/review/pairs.py
```

The portable cases cover secondary versus standalone screenshot errors, legacy failure messages, uncertain control flow, opt-in comparison values, a different retry target, missing history, outliers, stable waits and growing retry counts. They contain no third-party logs.

## Pinned field replay

Keep XML in a disposable restricted environment. The [manifest](../tests/review/reports.csv) identifies each public GitHub snapshot or Actions run, XML hash and expected outcomes. Provide the verified files under the row ID with an .xml extension. For CI use the top-level merged report, excluding component reports. GitHub may expire artifacts. Do not substitute newer files. A missing input blocks a complete replay. Never run project code or open untrusted HTML.

```sh
python -I tests/review/benchmark.py /private/xml-cache
python -I tests/review/perturb.py /private/xml-cache
```

The benchmark compares final identities and statuses against Robot Framework and checks 26 historical pairs. The 89 rows represent 88 distinct reports across 58 repositories. One earlier file duplicates another project's snapshot. Of these 88, 79 matched across 7,462 outcomes. Two malformed reports and seven with framework execution errors were refused. Strict refusals can leave users without a review when execution breaks. A separate earlier replay matched 2,008 outcomes from 175 reports and refused 20.

| Case | Expected first check or evidence |
|---|---|
| p105 | Open Application and connectivity in 16 failing tests. Six newly failing tests when paired. Preserve secondary screenshot and teardown evidence. |
| p85 | Show the login wait in 12 of 15 failing tests and label the control flow uncertain. |
| p77 | Group eight assertions. Expose 200 vs 400 only with explicit numeric evidence. |
| p69 and p70 | Show connection errors across GET and PUT in all 45 failing tests per file. |
| p51 | Separate HTTP errors in 25 tests from the other failures. |
| bp104 | Investigate suite teardown before two direct passes that became failures. |
| eCAL and Rspamd | Three baselines each. No marked increase across 19 and 437 matched wait groups respectively. |

The perturbation check adds synthetic elapsed time to a copy of an eCAL wait and adjusts enclosing durations without executing the project. Zero and one extra second caused no alert. Adding 45 seconds moved one matched group from about 36 to 81 seconds and highlighted that group. This tests arithmetic and ranking. It does not demonstrate an upstream slowdown. Rspamd builds span different branches. No historical pair produced a leading wait change.

## Costs and limits

One Linux x86-64 observation on the same 61.6 MB Rspamd report measured 3.22 seconds for HTML review versus 2.87 previously. One baseline took 5.25 seconds versus 4.61. With three baselines the new review took 9.24 seconds and about 220 MiB peak parent RSS. Baselines are read in sequence. These are single observations, not system-wide memory or performance guarantees.

Before promotion, test both native platforms on the exact new wheels. Measure whether the first check saves people time against existing advice and Robot logs. Custom retry wrappers, application-specific language, changing data and missing identities still require manual inspection.
