// Only run inline code from the current binary and generated fixtures.
const assert = require('node:assert/strict');
const { execFileSync } = require('node:child_process');
const { JSDOM, VirtualConsole } = require('jsdom');
const payload = '&lt;/script&gt;&lt;img src=x onerror=alert(1)&gt;';
function open(input, ...args) {
  const html = execFileSync(process.argv[2], ['analyze', '--html', ...args, '-'], {
    input,
    encoding: 'utf8',
    timeout: 10000,
  });
  const errors = [];
  const vc = new VirtualConsole().on('jsdomError', (err) => errors.push(err));
  const dom = new JSDOM(html, { runScripts: 'dangerously', virtualConsole: vc });
  assert.deepEqual(errors, []);
  const doc = dom.window.document;
  assert.equal(doc.querySelectorAll('img,iframe,svg').length, 0);
  assert.equal(doc.querySelectorAll('script').length, 3);
  return (selector) => doc.querySelector(selector);
}
function xml(n, status = 'FAIL') {
  return (
    '<robot schemaversion="5"><suite name="Suite">' +
    Array.from(
      { length: n },
      (_, i) =>
        '<test name="Test ' +
        i +
        '" id="' +
        i +
        '"><kw name="' +
        payload +
        '"><status status="' +
        status +
        '" elapsed="0.025"/></kw>' +
        '<status status="' +
        status +
        '">' +
        payload +
        ' code ' +
        (i < 8 ? 0 : i) +
        ' request_id=' +
        i +
        '</status></test>',
    ).join('') +
    '<status status="' +
    status +
    '"/></suite></robot>'
  );
}
const $ = open(xml(18));
assert.match($('#title').textContent, /18 failed tests in 11 groups/);
assert.match($('#evidence').textContent, /<\/script><img/);
assert.equal($('#evidence details:not(.note)').open, false);
$('#evidence details:not(.note) summary').click();
assert.equal($('#evidence details:not(.note)').open, true);
$('#evidence footer button:last-child').click();
assert.match($('#evidence').textContent, /Test 7/);
$('#pages button:last-child').click();
assert.match($('#pages').textContent, /8–11/);
$('#sort').value = 'name';
$('#sort').onchange();
$('#sort').value = 'size';
$('#sort').onchange();
assert.match($('#list button').textContent, /8 affected/);
$('[data-key=failed]').click();
$('#query').value = 'request_id=17';
$('#query').oninput();
assert.match($('#evidence').textContent, /Test 17/);
$('#query').value = 'does not exist';
$('#query').oninput();
assert.equal($('#list').children.length, 0);
$('[data-key=groups]').click();
assert.equal($('#list').children.length, 7);
const pass = open(xml(2, 'PASS'));
assert.match(pass('#title').textContent, /No failed/);
assert.equal(pass('#list').children.length, 0);
const compare = open(xml(2), 'examples/output.xml');
compare('[data-key=other]').click();
assert.match(compare('#evidence').textContent, /Removed/);
compare('[data-key=attention]').click();
assert.match(compare('#evidence').textContent, /Added/);
console.log('Investigation report escaping, filters, paging and details passed');
const draft = open(xml(1));
const area = draft('#evidence textarea');
assert.doesNotMatch(area.value,/request_id/);
area.value += ' edited';
draft('#evidence .note button').click();
assert.match(area.value,/edited\nOriginal message/);
assert.match(area.value,/request_id/);
assert.equal(draft('img'),null);
assert.equal(pass('#speed').hidden,false);
assert.match(pass('#numbers').textContent,/50.00 ms/);
assert.match(pass('#numbers textarea').value,/2 calls/);
pass('#lookup').value = 'missing';
pass('#lookup').oninput();
assert.match(pass('#numbers').textContent,/No matching/);
pass('#investigate').click();
assert.equal(pass('#speed').hidden,true);
console.log('Timing, note editing and opt-in message inclusion passed');
const duplicate = xml(2, 'PASS').replace('Test 1', 'Test 0');
const fallback = open(duplicate, 'examples/output.xml');
assert.match(fallback('#files').textContent, /Timing comparison only/);
assert.equal(fallback('#advisor').open, true);
assert.equal(fallback('#ordering').options[1].disabled, false);
const advice = execFileSync(process.argv[2], ['advise', '--html', '-'], {
  input: xml(3, 'PASS').replaceAll(payload, 'BuiltIn.Sleep').replaceAll('Test ', payload),
  encoding: 'utf8',
  timeout: 10000,
});
const panel = new JSDOM(advice, {runScripts: 'dangerously'}).window.document;
assert.equal(panel.querySelector('img'), null);
assert.match(panel.querySelector('article').textContent, /fixed wait/);
assert.match(panel.querySelector('article').textContent, /<img/);
panel.getElementById('find').value = 'nothing here';
panel.getElementById('find').oninput();
assert.equal(panel.querySelector('article'), null);
panel.getElementById('find').value = 'sleep';
panel.getElementById('category').value = 'fixed wait';
panel.getElementById('category').onchange();
assert.equal(panel.querySelectorAll('article').length, 1);
console.log('Duplicate identity fallback, advisor search and safe evidence rendering passed');

// Permission to write does not establish what a subsequent paste contains.
async function checkCopy() {
  const report = open(xml(1));
  const note = report('#evidence .note');
  note.open = true;
  const field = note.querySelector('textarea');
  const copy = [...note.querySelectorAll('button')].find(b => b.textContent === 'Copy note');
  const status = note.querySelector('[role=status]');
  const win = field.ownerDocument.defaultView;
  assert.match(note.textContent, /Ctrl\+C or ⌘C/);
  assert.match(note.textContent, /private draft/);
  const writes = [];
  let reads = 0;
  const clipboard = {
    readText() { reads++; throw Error('no read permission'); },
    writeText(text) { writes.push(text); return Promise.resolve(); }
  };
  Object.defineProperty(win.navigator, 'clipboard', { value: clipboard, configurable: true });
  field.value += '\nPanier 東京 10';
  await copy.onclick();
  assert.deepEqual(writes, [field.value]);
  assert.doesNotMatch(writes[0], /request_id/);
  assert.match(status.textContent, /Verify the paste/);
  assert.doesNotMatch(status.textContent, /Copied/i);
  field.dispatchEvent(new win.Event('input'));
  assert.equal(status.textContent, '');
  const pending = copy.onclick();
  assert.equal(copy.disabled, true);
  note.querySelector('button').click();
  await pending;
  assert.match(status.textContent, /changed/);
  assert.equal(copy.disabled, false);
  await copy.onclick();
  assert.equal(writes[2], field.value);
  assert.match(writes[2], /request_id/);
  let attempts = 0;
  clipboard.writeText = async () => { attempts++; throw Error('denied'); };
  for (const available of [true, false]) {
    if (!available) delete win.navigator.clipboard;
    field.setSelectionRange(0, 0);
    await copy.onclick();
    assert.equal(field.selectionStart, 0);
    assert.equal(field.selectionEnd, field.value.length);
    assert.match(status.textContent, /Text selected/);
    assert.equal(copy.disabled, false);
  }
  assert.equal(attempts, 1);
  assert.equal(reads, 0);
  console.log('Copy guidance, edited preview, opt-in and manual fallback passed');
}
checkCopy().catch(error => { console.error(error); process.exitCode = 1; });

const shared = open(xml(12)
  .replace('<suite name="Suite">', '<suite name="Suite"><kw type="SETUP" name="Connect"><status status="FAIL"/></kw>')
  .replaceAll(' code ', ' Connection refused code '));
assert.match(shared('#advisor').textContent, /Suite setup/i);
assert.match(shared('#advisor').textContent, /connection/i);
assert.match(shared('#advisor').textContent, /run total of 12 failed tests/);
console.log('Overlapping setup and connection findings show the run total');
