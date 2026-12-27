"""Test the suite setup link in an offline browser, without bypassing browser policy."""

from pathlib import Path
import argparse
from playwright.sync_api import sync_playwright

if not __debug__:
    raise SystemExit("Enable assertions")
ap = argparse.ArgumentParser()
ap.add_argument("file", type=Path)
ap.add_argument("browser")
ap.add_argument("--direct", action="store_true")
args = ap.parse_args()
with sync_playwright() as pw:
    b = pw.chromium.launch(executable_path=args.browser)
    for width in (390, 1280):
        p = b.new_page(viewport={"width": width, "height": 850}, offline=True)
        p.set_default_timeout(5000)
        errors = []
        p.on(
            "request",
            lambda r: errors.append(r.url) if not r.url.startswith("file:") else None,
        )
        p.on("pageerror", lambda e: errors.append(str(e)))
        if args.direct:
            p.goto(args.file.resolve().as_uri())
        else:
            p.set_content(args.file.read_text("utf8"))
        assert "16 of 18" in p.locator("#lead").inner_text()
        p.fill("#search", "Nothing here")
        p.locator("#lead button").press("Enter")
        p.locator("details[open] article").wait_for()
        assert "16 affected" in p.locator("details[open] article").inner_text()
        assert p.evaluate("document.activeElement.tagName==='SUMMARY'")
        assert p.evaluate("document.documentElement.scrollWidth<=window.innerWidth")
        assert not errors, errors
        print(width, "direct" if args.direct else "set_content", "passed")
        p.close()
    b.close()
