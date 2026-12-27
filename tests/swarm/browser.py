"""Offline Playwright smoke test of a local Odoo scenario report with baseline."""

import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=sys.argv[2] if len(sys.argv) > 2 else None)
    for width in (390, 1280):
        page = b.new_page(viewport={"width": width, "height": 850}, offline=True)
        page.set_default_timeout(5000)
        errs = []
        requests = []
        page.on("pageerror", lambda e: errs.append(e))
        page.on("request", lambda r: requests.append(r.url))
        page.set_content(Path(sys.argv[1]).read_text("utf8"))
        assert "22" in page.locator("#stats").inner_text()
        page.fill("#search", "Wait Until Page Contains #2")
        first = (
            page.locator("summary")
            .filter(has_text="Open Inventory")
            .filter(has_text="Deliveries")
            .first
        )
        first.press("Enter")
        page.locator("article").wait_for()
        assert "95.9 s" in page.locator("article").inner_text()
        page.locator("article button").first.click()
        assert page.locator("tr.mark").count() == 1
        for tab in [
            "All paths",
            "Time & load",
            "Executions",
            "Coverage",
            "Comparison",
            "Findings",
        ]:
            page.get_by_role("button", name=tab, exact=True).click()
            assert page.locator("#view").inner_text()
            assert page.evaluate(
                "document.documentElement.scrollWidth <= window.innerWidth"
            )
        with page.expect_download() as download:
            page.click("#save")
        assert "95.9 s" in download.value.path().read_text("utf8")
        assert not requests and not errs, (requests, errs)
        page.close()
        print(width, "passed")
    b.close()
