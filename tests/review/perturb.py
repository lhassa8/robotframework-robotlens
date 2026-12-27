"""Controlled positive and negative checks. Never modify or execute upstream material."""

from pathlib import Path
import csv
import hashlib
import subprocess
import sys
import xml.etree.ElementTree as ET
import tempfile
import json

if not __debug__:
    raise SystemExit("Enable assertions")
with Path(__file__).with_name("reports.csv").open(encoding="utf8") as f:
    pins = [
        r
        for r in csv.DictReader(f)
        if r["group"] == "CI" and "eclipse-ecal/" in r["url"]
    ][-4:]
paths = [Path(sys.argv[1]).resolve() / (r["id"] + ".xml") for r in pins]


def validate():
    assert len(paths) == 4
    for p, r in zip(paths, pins):
        assert (
            not p.is_symlink()
            and hashlib.sha256(p.read_bytes()).hexdigest() == r["sha256"]
        )


validate()
with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp).resolve() / "synthetic.xml"

    def observe():
        cmd = [sys.executable, "-I", "-m", "RobotLens", "review", p]
        for prior in paths[:-1][::-1]:
            cmd.extend(["--baseline", prior])
        return json.loads(subprocess.check_output(cmd, timeout=60))

    for delta, expected in [(0, False), (1, False), (45, True)]:
        root = ET.parse(paths[-1])
        parents = {child: node for node in root.iter() for child in node}
        step = next(
            k
            for k in root.iter("kw")
            if k.get("name") == "Sleep"
            and parents[k].get("name") == "Run Network Communication Test"
            and float(k.find("status").get("elapsed")) > 34
        )
        while step.tag != "robot":
            status = step.find("status")
            if status is not None and status.get("elapsed"):
                status.set("elapsed", str(float(status.get("elapsed")) + delta))
            step = parents[step]
        root.write(p, encoding="utf-8")
        d = observe()
        assert d["failed"] == 0 and d["tests"] == 25
        changed = [x for x in d["wait_history"]["observations"] if x["flag"]]
        assert len(changed) == int(expected)
        if expected:
            assert (
                changed[0]["caller"] == "Run Network Communication Test"
                and changed[0]["established"]
            )
            assert (
                d["lead"]["kind"] == "wait_change"
                and d["lead"]["example"] == changed[0]["example"]
            )
            print(
                "Controlled change",
                round(changed[0]["typical"], 2),
                round(changed[0]["seconds"], 2),
            )
        else:
            assert d["lead"]["kind"] == "observed"
        print("Synthetic seconds added", delta, "flagged groups", len(changed))
validate()
