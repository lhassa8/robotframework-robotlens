"""Build a small synthetic before/after pair with no system paths or user data."""

from pathlib import Path
from xml.etree.ElementTree import Element, SubElement, tostring


def fixture(count=10, fail=(), duration=None, names=None, repeat=False, flow=False):
    robot = Element("robot", schemaversion="5")
    suite = SubElement(robot, "suite", name="Checkout", id="s1")
    for i in range(count):
        t = SubElement(
            suite,
            "test",
            name=names[i] if names else f"Order {i + 1:02}",
            id=f"s1-t{i + 1}",
        )
        phase = SubElement(t, "kw", name="Place order", owner="Store")
        parent = phase
        if flow:
            cond = SubElement(phase, "if")
            parent = SubElement(cond, "branch", type="IF", condition="True")
        s = "FAIL" if i in fail else "PASS"
        seconds = duration[i] if duration else 0.15
        for _ in range(2 if repeat else 1):
            k = SubElement(parent, "kw", name="Wait for payment", owner="Store")
            SubElement(k, "arg").text = "PRIVATE_ARG"
            SubElement(
                k, "status", status=s, elapsed=str(seconds)
            ).text = "PRIVATE_MESSAGE"
        if flow:
            for n in (parent, cond):
                SubElement(n, "status", status=s, elapsed=str(seconds))
        SubElement(phase, "status", status=s, elapsed=str(seconds + 0.1))
        receipt = SubElement(t, "kw", name="Send receipt", owner="Store")
        SubElement(
            receipt, "status", status="NOT RUN" if i in fail else "PASS", elapsed="0.01"
        )
        SubElement(t, "status", status=s, elapsed=str(seconds + 0.2))
    SubElement(suite, "status", status="FAIL" if fail else "PASS")
    stats = SubElement(robot, "statistics")
    attrs = {"pass": str(count - len(fail)), "fail": str(len(fail)), "skip": "0"}
    SubElement(SubElement(stats, "total"), "stat", **attrs).text = "All Tests"
    SubElement(stats, "tag")
    SubElement(
        SubElement(stats, "suite"), "stat", name="Checkout", id="s1", **attrs
    ).text = "Checkout"
    SubElement(robot, "errors")
    return tostring(robot, encoding="utf-8")


if __name__ == "__main__":
    for name, data in [
        ("before", fixture()),
        (
            "after",
            fixture(
                fail=(7, 8, 9), duration=[0.18, 1.3, 1.4, 1.5, 1.6, 1.7, 8, 10, 10, 10]
            ),
        ),
    ]:
        with Path(name + ".xml").open("xb") as out:
            out.write(data)
