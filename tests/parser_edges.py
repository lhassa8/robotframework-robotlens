"""Result structure and message normalization regressions for schemas 2 through 5."""
from pathlib import Path
import json
import subprocess
import sys

exe = Path(sys.argv[1]).resolve()
root = '<robot generator="Robot 7.5" schemaversion="5">'
case = '<test id="t1" name="A"><status status="PASS"/></test>'
suite = '<suite name="X" id="s1">'+case+'<status status="PASS"/></suite>'
stats = '<statistics><total><stat pass="1" fail="0" skip="0"/></total><suite><stat id="s1" pass="1" fail="0" skip="0"/></suite></statistics>'
good = root+suite+stats+'<errors/></robot>'
teardown = '<kw type="TEARDOWN"><status status="PASS"/></kw>'
decl = '<?xml version="1.0"?>'

def read(data, code, *flags):
    p = subprocess.run([exe, 'export', *flags, '-'], input=data.encode(), timeout=10,
                       capture_output=True)
    assert p.returncode == code and b'panicked' not in p.stderr, (data[:120],p.stderr[:200])
    if code:
        assert not p.stdout and p.stderr
    else:
        return json.loads(p.stdout)

for bad in [
    decl+decl+good, good+decl, '<![CDATA[bad]]>'+good,
    good.replace(case,'<![CDATA[bad]]>'+case),
    good.replace(case,'<suite id="s1" name="Y"/>'),
    good.replace(case,'<suite src="other.xml"/>'),
    good.replace(case,'<test id="t" name="X"/>'),
    good.replace(case,case+teardown+teardown),
    good.replace('<errors/>','<errors><msg level="WARN"><msg level="ERROR">failed</msg></msg></errors>'),
    good.replace('<errors/>','<errors><msg level="OTHER"/></errors>'),
    good.replace(stats+'<errors/>','<errors/>'+stats),
    good.replace('schemaversion="5"', 'schemaversion="6"'),
    good.replace('name="A"', 'name="A&#1;"'),
    good.replace('name="A"', 'name="A&#65535;"'),
    good.replace('<errors/>','<errors><msg level="FATAL"><![CDATA[bad]]></msg></errors>'),
]:
    read(bad, 2, '--strict')

row = read(good.replace('name="A"','name="a\tB\r\nC&#13;"').replace(
    '<status status="PASS"/>','<status status="PASS">a\r\nb<![CDATA[c\rd]]>&#13;</status>',1),0,'--strict')
assert row['name']=='a B C\r' and row['message']=='a\nbc\nd\r'
for version, expected in [('4.0.3','FAIL'),('4.1.3','SKIP')]:
    xml = root.replace('7.5',version).replace('"5"','"2"')
    xml += '<suite name="Parent"><suite name="Child">'+case.replace('PASS','SKIP')
    xml += '<status status="SKIP"/></suite>'+teardown.replace('PASS','FAIL')
    xml += f'<status status="{expected}"/></suite></robot>'
    assert read(xml,0)['status']==expected
print('Parser structure, Unicode normalization and legacy teardown checks passed')
read(good.replace('<errors/>','<errors><msg level="WARN">Note &amp; <![CDATA[info]]></msg></errors>'),0,'--strict')
