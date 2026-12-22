# Where RobotLens helped and where it could mislead

[Quickstart](../README.md#try-it) · [Reading the evidence](ADVISOR.md)

## One change we could measure

In [DatabaseLibrary’s SQLite tests](https://github.com/MarketSquare/Robotframework-Database-Library/blob/2c75ffb3ad523603c2bf1c8571e8012b9e5a2808/test/resources/common.resource#L122), a normal summary showed **114 passes and 51 skips**. The advisor traced 110 calls to a one-second sleep in a single cleanup keyword. In a private copy we removed just that delay. Median suite duration fell from **122.42 s to 11.30 s** across five runs per condition. All 165 outcomes matched across all ten saved reports when rechecked with RC4.

These were sequential local runs on SQLite. Other databases may need synchronization. Check the original intent before changing cleanup or timeout tests. The experiment measured execution time. We did not measure developer time saved.

## Twelve investigations you can reproduce

These are selected historical snapshots from a replay of 195 distinct public XML files across 173 repositories. RC4 accepted 175 and rejected 20 as expected. The sample includes educational and deliberately failing suites. Each link pins the input used. Treat XML as untrusted data and review it in isolation before use. Never run third-party project code to reproduce these observations.

Robot’s log contains the underlying evidence. The extra value here is grouping across tests, distinguishing direct from final outcomes and summing repeated calls by caller. Times below refer to measured keyword self time. The proposed checks remain untested on these twelve projects. None establishes a current defect in an upstream project.

For a reviewed local copy run `robotlens advise --strict output.xml` and `robotlens profile --strict output.xml`. Check the result against the original log. Counts from different findings can overlap.

### A shared browser problem

[rlongcop-agsx/bah.ai-automation](https://github.com/rlongcop-agsx/bah.ai-automation/blob/eaae6c461eec3e4a182050c184f2f01952e2697c/logs/safari/output.xml) · 63 failures

55 in one test setup, 54 with browser-session symptoms. These sets overlap.

**Next check** — Try opening one session on the same worker before rerunning 63 tests. Count remaining startup failures.

### Cleanup changed the picture

[DAU0526/NgoAnhTu_WebBanGiay_Automation](https://github.com/DAU0526/NgoAnhTu_WebBanGiay_Automation/blob/e171219a3b17a7b60281860fd3fbc3c94fa442c9/results/output.xml) · 20 failures

A suite teardown affected all 20. Ten direct passes and ten failures preceded the suite override. A repeating keyword path suggests recursion.

**Next check** — Inspect the teardown call chain, then check how many direct failures remain after isolating cleanup.

### Start with the selector

[GaneshArjun2004/Wipro-2026](https://github.com/GaneshArjun2004/Wipro-2026/blob/5fcec3f0d216d413f8c2d633e54ca644857fb5bc/Capstone Project/Robot Framework/output.xml) · 5 failures

Four show locator symptoms. A separate group of 17 waits took 22.01 s.

**Next check** — Check page state and the locator on those four tests before changing timeouts. Rerun the fifth separately.

### Two different questions

[nishchayav/selenium-python](https://github.com/nishchayav/selenium-python/blob/41c730ea51a0c32f869d0712bc963eec15d3780c/CAPSTONE-PROJECT/capstone-project-group/robot-framework/reports/firefox/output.xml) · 2 failures in 15 tests

Both show locator symptoms. Nine calls in one wait group cost 27.19 s.

**Next check** — Check selectors first. Measure time again after the failures clear to avoid optimizing a failure path.

### An incomplete run

[icb557/ProPruebas](https://github.com/icb557/ProPruebas/blob/85a43191b4c27ea6199003c8ddb10e7dcc6d04f6/Testing/RobotFramework/output.xml) · 2 failures in 7 tests

Two interruption findings point to individual tests.

**Next check** — Check worker cancellation timestamps against the Robot log. Repeat without cancellation and compare outcomes.

### A green browser suite

[techinnovas/PilotProject_DemoWebShop_Jayasuriyarepo](https://github.com/techinnovas/PilotProject_DemoWebShop_Jayasuriyarepo/blob/687851f3b3aa8f4265cd34ed95b5ddf325e63d1d/output/robot/output.xml) · 59 tests, zero failures

59 launches account for 444.99 s of 846.1 s of measured keyword time.

**Next check** — Compare startup time on another worker before trying session reuse. Check isolation with shuffled test order.

### Mobile startup

[Winterdw/Robot-Framework---Appium--Android-iOS](https://github.com/Winterdw/Robot-Framework---Appium--Android-iOS/blob/7fd9b4bb3745fd62e537cfc7e9cb7d898cc6084a/projects/markx-robot/logs/output.xml) · 3 tests, zero failures

Three launches took 20.57 s of 43.7 s measured.

**Next check** — Repeat on the same device and separate cold from warm launches. Three observations are too few to set a budget.

### Repeated fixed waits

[Sapatchanon-Kh/SE-ui-test](https://github.com/Sapatchanon-Kh/SE-ui-test/blob/293e66d39b583a9e04194e96f691c37e0869b73f/output.xml) · 18 tests, zero failures

One group alone spent 180.13 s in 18 calls.

**Next check** — Inspect the enclosing keyword for a readiness condition. Compare repeated runs and timeout failures.

### A passing TV suite

[Subhendu4321/android_tv](https://github.com/Subhendu4321/android_tv/blob/95585f335d34fa27792e0bd082d59e68f5c5d24f/output.xml) · 6 tests, zero failures

One group spent 105.11 s in 15 calls, another 60.11 s in 18.

**Next check** — Check device transitions for each caller. Measure on slow hardware before reducing a delay.

### A high-frequency wait

[sonu-satyam1/Definity_UI_Regression](https://github.com/sonu-satyam1/Definity_UI_Regression/blob/dffc9ff5c71b24ce90200906fe9ac95de67e0188/COMPLAINCE/output.xml) · 1 failure in 48 tests

162 calls cost 553.20 s in one group, 87% of measured time.

**Next check** — Inspect the shared caller and test a condition-based wait. Compare both duration and failure count.

### One enormous delay

[vicloh/programa-de-bolsa-CompassUol](https://github.com/vicloh/programa-de-bolsa-CompassUol/blob/1c79e057fc7ceb163f0c7f3585daa22076c3754f/Sprint06/robot-serverest-challenge/output.xml) · 6 failures in 19 tests

A single 660 s sleep accounts for 99.1% of measured time.

**Next check** — Verify whether this is a deliberate expiry test. If so, retain the wait or isolate that test in a separate job.

### A useful caution

[RsvsNeeraj0306/book_bot](https://github.com/RsvsNeeraj0306/book_bot/blob/5657dc68ad1dc73ca86ca388c531c6b0cab1fbbd/results/output.xml) · 1 failed test

93 waits took 9.65 s and the report shows interruption symptoms.

**Next check** — Check for intentional polling before removing a single wait. Repeat to completion and compare the total number of polls.
