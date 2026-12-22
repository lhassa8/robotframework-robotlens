*** Test Cases ***
Passing case
    Run Keyword And Expect Error    expected    Fail    expected

Example failure & unicode ✓
    Fail    Expected <green> & got "red"\nSecond line

Skipped case
    Skip    Offline
