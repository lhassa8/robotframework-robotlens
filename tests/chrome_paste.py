"""Exercise real paste in a fresh headless Linux Chrome with synthetic notes only."""
from pathlib import Path
import subprocess
import sys
import tempfile
from playwright.sync_api import sync_playwright, expect

if sys.platform != 'linux':
    raise SystemExit('Use isolated Linux headless Chrome only')
engine, chrome = map(lambda s: Path(s).resolve(strict=True), sys.argv[1:])
with tempfile.TemporaryDirectory() as tmp, sync_playwright() as playwright:
    root = Path(tmp)
    report = root / 'dashboard.html'
    fixture = Path(__file__).resolve().parents[1] / 'examples/output.xml'
    subprocess.run([engine, 'analyze', '--html', fixture, '-o', report], check=True)
    draft = root / 'draft.html'
    draft.write_text('<textarea></textarea>', encoding='utf-8')
    browser = playwright.chromium.launch(executable_path=str(chrome), chromium_sandbox=True,
                                         headless=True, args=['--ozone-platform=headless'])
    print('Chrome', browser.version)
    for run in range(5):
        context = browser.new_context(offline=True)
        errors = []
        page = context.new_page()
        page.on('pageerror', lambda _: errors.append('page error'))
        page.on('request', lambda r: errors.append('external request') if r.url.startswith('http') else None)
        page.goto(report.as_uri())
        note = page.locator('#evidence .note').first
        note.locator('summary').click(timeout=5000)
        target = context.new_page()
        target.goto(draft.as_uri())
        field = target.locator('textarea')
        for n in range(4):
            field.fill('synthetic control')
            field.press('Control+a')
            field.press('Control+c')
            field.fill('')
            field.press('Control+v')
            if field.input_value() != 'synthetic control':
                raise RuntimeError('Neutral control paste failed')
            page.bring_to_front()
            marker = f'RobotLens {run}-{n} café 東京\n#123 %'
            note.locator('textarea').fill(marker)
            note.get_by_text('Copy note', exact=True).click()
            expect(note.locator('[role=status]')).to_contain_text('Verify the paste')
            target.bring_to_front()
            field.fill('')
            field.press('Control+v')
            if field.input_value() != marker:
                raise RuntimeError(f'Paste mismatch at {run}-{n}')
        context.close()
        if errors:
            raise RuntimeError(errors)
    browser.close()
    print('Passed 5 first and 15 repeat pastes with 20 keyboard controls')
