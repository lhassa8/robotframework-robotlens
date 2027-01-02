"""Exercise offline dashboards from demo.py in an isolated browser."""

import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

if not __debug__:
    raise SystemExit("Enable assertions")
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=sys.argv[2] if len(sys.argv) > 2 else None)
    for width in (320, 390, 768, 1280):
        p = b.new_page(viewport={"width": width, "height": 850}, offline=True)
        p.set_default_timeout(4000)
        errors = []
        p.on("pageerror", lambda e: errors.append(str(e)))
        p.on("request", lambda r: errors.append(r.url))
        p.set_content(Path(sys.argv[1]).read_text("utf8"))
        assert (
            "3 previously passing tests now fail at Wait for payment"
            in p.locator("#lead").inner_text()
        )
        p.locator("#lead button").press("Enter")
        assert "Wait for payment" in p.locator("#lead tr.mark").inner_text()
        assert "Order 08" in p.locator("#lead").inner_text()
        p.locator("#lead button").press("Enter")
        # The bar represents final test outcomes, excluding recovered retries.
        segments = p.locator("#distribution span")
        assert segments.count() == 2
        failed = p.locator("#distribution .failed").bounding_box()["width"]
        total = p.locator("#distribution").bounding_box()["width"]
        assert abs(failed / total - 0.3) < 0.01
        assert p.locator(".compact").first.evaluate(
            "table => table.parentElement.scrollWidth <= table.parentElement.clientWidth"
        )
        p.fill("#search", "No such payment")
        p.get_by_role("button", name="Clear search").press("Enter")
        assert p.locator("#search").input_value() == ""
        assert p.evaluate("document.activeElement.id === 'search'")
        p.get_by_role("button", name="Inspect changes").press("Enter")
        assert p.evaluate("document.activeElement.textContent === 'Changes'")
        assert p.locator("nav [aria-pressed=true]").inner_text() == "Changes"
        assert p.locator("#view .status.fail").count() == 3
        for name in [
            "Changes",
            "All paths",
            "Executions",
            "Coverage",
            "Retries & waits",
            "Findings",
        ]:
            p.get_by_role("button", name=name, exact=True).click()
            assert p.locator("#view").inner_text()
            if name == "Changes":
                assert "3 newly failing" in p.locator("#view").inner_text()
                p.fill("#search", "Wait for payment")
                p.locator("summary").first.press("Enter")
                p.locator("article").first.wait_for()
                assert (
                    "6 met the slowdown rule" in p.locator("article").first.inner_text()
                )
                p.locator("article button").first.click()
                assert p.locator("tr.mark").count() == 1
            assert p.evaluate(
                "document.documentElement.scrollWidth<=window.innerWidth"
            ), name
        with p.expect_download() as download:
            p.click("#save")
        note = download.value.path().read_text("utf8")
        assert "Order 08" in note and "PRIVATE_" not in note
        assert not errors, errors
        p.close()
        print(width, "passed")
    b.close()
