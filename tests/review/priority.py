"""Portable ranking contracts, independent of the optional historical XML cache."""

from pathlib import Path
import json
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

if not __debug__:
    raise SystemExit("Enable assertions")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo import fixture


def problem(kind="primary", code="200 != 400", flow=False):
    r = ET.fromstring(fixture(count=3, fail=(0, 1, 2), flow=flow))
    for t in r.iter("test"):
        outer = t.find("kw")
        leaf = outer.find(".//kw")
        if kind == "primary":
            outer.set("type", "SETUP")
            outer.set("name", "Start session")
            leaf.set("name", "Open Application")
            leaf.set("owner", "AppiumLibrary")
            leaf.find("status").text = "Connection refused PRIVATE_ENDPOINT"
            k = ET.Element("kw", name="Capture Page Screenshot", owner="AppiumLibrary")
            ET.SubElement(
                k, "status", status="FAIL", elapsed="0.02"
            ).text = "No application is open"
            leaf.insert(0, k)
        elif kind == "screenshot":
            leaf.set("name", "Capture Page Screenshot")
            leaf.find("status").text = "No application is open"
        elif kind == "legacy":
            leaf.find("status").text = None
            msg = ET.Element("msg", level="FAIL")
            msg.text = "ConnectionError: PRIVATE_ENDPOINT"
            leaf.insert(1, msg)
        else:
            leaf.find("status").text = code
    return ET.tostring(r)


def delay(n, seconds, tag, target="Ready", sleep=False):
    r = ET.fromstring(fixture(count=1))
    r.set("generator", tag)
    w = r.find(".//kw/kw")
    w.set("owner", "BuiltIn")
    w.set("name", "Sleep" if sleep else "Wait Until Keyword Succeeds")
    r.find(".//test/status").set("elapsed", str(seconds + 0.2))
    r.find(".//test/kw/status").set("elapsed", str(seconds + 0.1))
    w.find("status").set("elapsed", str(seconds))
    if not sleep:
        for i in range(n):
            a = ET.Element("kw", name=target, owner="Service")
            ET.SubElement(
                a, "status", status="FAIL" if i < n - 1 else "PASS", elapsed="0.01"
            )
            w.insert(i + 1, a)
    return ET.tostring(r)


def check(data, prior=(), codes=False, rc=0, html=False):
    cmd = [sys.executable, "-I", "-m", "RobotLens", "review", "current.xml"]
    (root / "current.xml").write_bytes(data)
    for i, prev in enumerate(prior):
        p = root / f"prior{i}.xml"
        p.write_bytes(prev)
        cmd.extend(["--baseline", p.name])
    if codes:
        cmd.append("--status-codes")
    if html:
        cmd.append("--html")
    proc = subprocess.run(cmd, cwd=root, timeout=40, capture_output=True)
    assert (
        proc.returncode == rc
        and b"PRIVATE_" not in proc.stdout + proc.stderr
        and b"Traceback" not in proc.stderr
    ), proc.stderr[:80]
    if rc:
        assert not proc.stdout
        return
    return proc.stdout if html else json.loads(proc.stdout)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp).resolve()
        a = check(problem())
        assert (
            a["lead"]["example"] == [0, 1] and "Open Application" in a["lead"]["title"]
        )
        assert a["secondary"]["diagnostics"] == 3 and a["advisor"]["available"]
        assert "Screenshot" in check(problem("screenshot"))["lead"]["title"]
        assert check(problem("legacy"))["signals"] == {"Connection error": 3}
        assert check(problem("number", flow=True))["failure_groups"][0]["uncertain"]
        assert not check(problem("number"))["signals"]
        assert check(problem("number"), codes=True)["signals"] == {
            "Comparison 200 vs 400": 3
        }
        for value in (
            "100 != 600",
            "200 != 400 PRIVATE_VALUE",
            "200 != 200",
            "PRIVATE_VALUE 200 != 400",
        ):
            assert not check(problem("number", value), codes=True)["signals"]
        before = [delay(2, 1, str(i)) for i in range(7)]
        now = delay(9, 8, "now")
        enhanced = check(now, before)
        row = enhanced["wait_history"]["observations"][0]
        assert (
            enhanced["lead"]["kind"] == "wait_change"
            and row["previous"] == 2
            and row["count"] == 9
            and row["established"]
        )
        assert not check(now, before[:1])["wait_history"]["observations"][0][
            "established"
        ]
        assert check(delay(3, 1.9, "new"), before)["lead"]["kind"] == "observed"
        assert check(delay(2, 2, "new"), before)["lead"]["kind"] == "wait_change"
        assert check(delay(4, 1, "new"), before)["lead"]["kind"] == "wait_change"
        assert (
            check(delay(9, 8, "new", "Different"), before)["wait_history"]["unmatched"]
            == 1
        )
        assert (
            check(now, before[:2] + [delay(18, 18, "spike")])["lead"]["kind"]
            == "wait_change"
        )
        assert (
            check(
                delay(0, 6, "new", sleep=True),
                [delay(0, 6, t, sleep=True) for t in "abc"],
            )["lead"]["kind"]
            == "observed"
        )
        check(now, [before[0]] * 2, rc=2)
        check(now, before + [delay(1, 1, "extra")], rc=2)
        check(now, [now, before[0]], rc=2)
        check(now, [before[0], b"<bad>PRIVATE_"], rc=2)
        print(
            "Cascade and standalone diagnostics, uncertain evidence, redaction, retry and sleep history, missing pairs and limits passed"
        )
        if len(sys.argv) > 1:
            out = Path(sys.argv[1])
            out.mkdir()
            for name, data, history in [
                ("sessions", problem(), []),
                ("polling", now, before[:3]),
            ]:
                (out / (name + ".html")).write_bytes(check(data, history, html=True))
