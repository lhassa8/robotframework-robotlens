"""Offline UI checks for the two synthetic priority.py reports."""

from pathlib import Path
import sys
from playwright.sync_api import sync_playwright

if not __debug__:
    raise SystemExit("Enable assertions")
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=sys.argv[2] if len(sys.argv) > 2 else None)
    for name in ("sessions", "polling"):
        for width in (390, 1280):
            p = b.new_page(viewport={"width": width, "height": 850}, offline=True)
            p.set_default_timeout(4500)
            errors = []
            p.on("request", lambda r: errors.append(r.url))
            p.on("pageerror", lambda e: errors.append(str(e)))
            p.set_content((Path(sys.argv[1]) / (name + ".html")).read_text("utf8"))
            p.locator("#lead button").press("Enter")
            if name == "sessions":
                assert "Open Application" in p.locator("#lead .mark").inner_text()
                assert (
                    "3 tests also had diagnostic errors"
                    in p.locator("#view").inner_text()
                )
                p.locator("summary").first.press("Enter")
                p.locator("article .mark").wait_for()
                assert "Open Application" in p.locator("article .mark").inner_text()
                p.get_by_role("button", name="Advisor", exact=True).click()
                p.fill("#search", "Test setup")
                p.locator("summary").first.press("Enter")
                p.locator("article").wait_for()
                assert "shared setup" in p.locator("article").inner_text()
            else:
                assert "2 → 9 retry attempts" in p.locator("#lead").inner_text()
                p.get_by_role("button", name="Retries & waits").click()
                p.fill("#search", "Ready")
                assert "Above median" in p.locator("#view").inner_text()
            assert p.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
            assert not errors, errors
            p.close()
            print(name, width, "passed")
    b.close()
