"""Check navigation, embedded assets and demo values in the source tree or an extracted bundle."""
import json
from pathlib import Path
import re
import subprocess
import sys

if not __debug__:
    raise SystemExit("Documentation checks need Python assertions")
exe = Path(sys.argv[1]).resolve()
readme = Path('README.md').read_text(encoding='utf-8')
for doc in [*Path('.').glob('*.md'), *Path('docs').glob('*.md')]:
    source = doc.read_text(encoding='utf-8')
    for match in re.findall(r'\]\(([^) ]+)\)|(?:src|href)="([^"]+)"', source):
        url = match[0] or match[1]
        if url.startswith(('https://','http://')):
            continue
        name, _, anchor = url.partition('#')
        target = doc.parent/name if name else doc
        assert target.exists(), (doc, url)
        if anchor:
            headings = re.findall(r'^#+ (.+)$', target.read_text(encoding='utf-8'), re.M)
            assert anchor in [s.lower().replace(' ','-') for s in headings], (doc,url)


def run(*args):
    return subprocess.check_output([exe,*args], timeout=30).decode('utf-8').strip()


demo = 'examples/output.xml'
assert run('summary',demo) in readme
for image in ('history','robotlens','investigation','timing'):
    assert Path(f'docs/{image}.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n')
for doc, args in [
    ('GUIDE',['compare','examples/history/run-06.xml','examples/history/run-07.xml']),
    ('AUTOMATION',['summary','--strict','--json',demo]),
]:
    source = Path('docs',doc+'.md').read_text(encoding='utf-8')
    example = re.search(r'```json\n(.*?)\n```',source,re.S).group(1)
    assert json.loads(run(*args)) == json.loads(example)
runs = sorted(Path('examples/history').glob('*.xml'))
record = json.loads(run('flaky','--json',*runs))
assert record['name'] in readme and record['changes']==4
assert '   '.join(record['timeline']) in readme
assert len(run('history','--json',*runs).splitlines())==len(runs)+12
print('Documentation links, images, summary, JSON examples and history verified')

html=Path('examples/investigation.html').read_text(encoding='utf-8')
records=html.split('<script type="application/json" id="records">')[1].split('</script>')[0]
header,*data=map(json.loads,records.strip().splitlines())
assert (header['groups'],header['fail'],header['total'])==(5,187,300)
assert [g['size'] for g in data if g['type']=='group']==[143,21,7,14,2]
assert sum(c.get('case',{}).get('change')=='changed_failure' for c in data)==21
print('Packaged investigation demo verified')

html=Path('examples/timing.html').read_text(encoding='utf-8')
timing=json.loads(html.split('id="timing-data">')[1].split('</script>')[0])
assert timing['omitted']==timing['before_omitted']==0
metrics={k['name']:k for k in timing['keywords']}
assert metrics['Shop.Verify Inventory']['before']['calls']==4
assert metrics['Shop.Verify Inventory']['current']['calls']==24
assert metrics['Shop.Get Catalog']['delta_us']>0
print('Packaged timing demo verified')

demo_html=Path('examples/advisor.html').read_text(encoding='utf-8')
advisor=json.loads(demo_html.split('id="data">')[1].split('</script>')[0])
assert advisor['prior_runs']==1 and advisor['tests']==3
assert {f['kind'] for f in advisor['findings']} >= {'fixed wait','increase'}
print('Packaged advisor example verified')
