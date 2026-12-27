"""Independent black-box checks against the installed companion. Requires Robot."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

if not __debug__:
    raise SystemExit("Enable assertions")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo import fixture


def invoke(*args):
    return subprocess.run(
        [sys.executable, "-I", "-m", "RobotLens", "review", *args],
        cwd=root,
        capture_output=True,
        timeout=60,
    )


def check(*args, code=0):
    r = invoke(*args)
    assert r.returncode == code and b"Traceback" not in r.stderr, (args, r.stderr[:200])
    assert b"PRIVATE_" not in r.stderr + r.stdout
    if code:
        assert not r.stdout
    return r.stdout


def compare(now, old):
    xml.write_bytes(now)
    baseline.write_bytes(old)
    return json.loads(check("--baseline", "baseline.xml"))


def flags(doc):
    return [s for s in doc["steps"] if s.get("paired", {}).get("flag")]


with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp).resolve()
    xml = root / "output.xml"
    baseline = root / "baseline.xml"
    check(code=2)
    xml.write_bytes(fixture())
    assert json.loads(check())["lead"]["kind"] == "quiet"
    (root / "results").mkdir()
    (root / "results/output.xml").write_bytes(xml.read_bytes())
    check(code=2)
    (root / "results/output.xml").unlink()
    d = compare(fixture(fail=(1, 2, 3)), fixture(fail=(0, 1)))
    assert d["changes"] == dict(
        matched=10, regressed=2, recovered=1, removed=0, new=0, ambiguous=0
    )
    assert d["lead"]["example"] == [2, 1] and "Wait for payment" in d["lead"]["title"]
    d = compare(
        fixture(names=["Duplicate"] * 10, fail=(4,)), fixture(names=["Duplicate"] * 10)
    )
    assert (
        d["changes"]["ambiguous"] == 1
        and not d["changes"]["regressed"]
        and not flags(d)
    )
    d = compare(fixture(names=["new"], count=1, fail=(0,)), fixture())
    assert (
        d["changes"]["new"] == 1
        and d["changes"]["removed"] == 10
        and not d["changes"]["matched"]
    )
    for n, slow, delay, repeat, flow, want in [
        (4, 4, 1, False, False, 0),
        (5, 3, 1, False, False, 0),
        (5, 4, 0.65, False, False, 1),
        (5, 5, 0.64, False, False, 0),
        (5, 5, 1, True, False, 0),
        (5, 5, 1, False, True, 0),
        (10, 1, 99, False, False, 0),
    ]:
        kw = dict(count=n, repeat=repeat, flow=flow)
        d = compare(
            fixture(**kw, duration=[delay] * slow + [0.15] * (n - slow)), fixture(**kw)
        )
        assert len(flags(d)) == want, (n, slow, flags(d))
        if want:
            assert d["lead"]["kind"] == "slower"
    d = compare(fixture(duration=[2] * 10), fixture(duration=[1.2] * 10))
    assert not flags(d)
    xml.write_bytes(fixture(count=1, names=["</script><img src=x onerror=alert(1)>"]))
    html = check("--html")
    assert b"<img src=x" not in html and b"\\u003c/script" in html
    with ThreadPoolExecutor(8) as pool:
        results = list(
            pool.map(lambda _: invoke("--html", "-o", "同じ [x].html"), range(8))
        )
    assert sorted(r.returncode for r in results) == [0] + [2] * 7
    assert (root / "同じ [x].html").read_bytes() == html and not list(
        root.glob(".rl-*")
    )
    for data in (
        b"<robot>PRIVATE_SECRET",
        b'<!DOCTYPE robot [<!ENTITY x "PRIVATE_">]>' + fixture(),
        b"",
        fixture()[:-20],
    ):
        xml.write_bytes(data)
        check("-o", "bad.html", code=2)
        assert not (root / "bad.html").exists()
        check("baseline.xml", "--baseline", "output.xml", code=2)
    if sys.platform != "win32":
        (root / "link.xml").symlink_to(baseline)
        check("link.xml", code=2)

    def run_robot(text, rc):
        (root / "real.robot").write_text(text, encoding="utf8")
        p = subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "robot",
                "--log",
                "NONE",
                "--report",
                "NONE",
                "real.robot",
            ],
            cwd=root,
            capture_output=True,
            timeout=30,
        )
        assert p.returncode == rc, p.stdout
        return json.loads(check())

    d = run_robot(
        """*** Test Cases ***
Handled
    Run Keyword And Ignore Error    Fail    PRIVATE_EARLY
    Should Be Equal    a    b
""",
        1,
    )
    assert (
        "Should Be Equal" in d["lead"]["title"]
        and sum(s["direct_failures"] for s in d["steps"]) == 1
    )
    d = run_robot(
        """*** Test Cases ***
Retry
    Set Test Variable    ${ready}    no
    Wait Until Keyword Succeeds    2x    1ms    Try Again
*** Keywords ***
Try Again
    ${old}=    Set Variable    ${ready}
    Set Test Variable    ${ready}    yes
    Should Be Equal    ${old}    yes
""",
        0,
    )
    assert d["lead"]["kind"] == "retry" and not d["failed"]
    baseline.write_bytes(xml.read_bytes())
    d = run_robot(
        """*** Test Cases ***
Retry
    Skip    intentionally
""",
        0,
    )
    assert not json.loads(check("--baseline", "baseline.xml"))["changes"]["regressed"]
    d = run_robot(
        """*** Settings ***
Suite Teardown    Fail    PRIVATE_TEARDOWN
*** Test Cases ***
One
    No Operation
Two
    No Operation
""",
        2,
    )
    assert (
        d["lead"]["kind"] == "override"
        and d["coverage"]["overrides"] == d["failed"] == 2
    )
print(
    "Discovery, attribution, matching, timing guards, integrity, race, safe rendering, live Robot retry, skip and teardown passed"
)
