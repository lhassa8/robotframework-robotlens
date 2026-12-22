"""Property tests with repeatable generation and minimized counterexamples."""
import json
from pathlib import Path
import subprocess,sys
from xml.etree import ElementTree as ET
from hypothesis import given, settings, strategies as st

exe=Path(sys.argv[1]).resolve()
settings.register_profile('reports',database=None,derandomize=True,deadline=None,max_examples=125)
settings.load_profile('reports')
text=st.text(alphabet=list('aB0_ "<>&/\\\r\n\téßΩ例🚦'),max_size=32)
cases=st.lists(st.tuples(st.sampled_from(['PASS','SKIP','FAIL']),text,text),min_size=1,max_size=10)

def fixture(items):
    root=ET.Element('robot',schemaversion='5')
    suite=ET.SubElement(root,'suite',name='Checkout')
    outcomes=[]
    for i,(state,name,msg) in enumerate(items):
        t=ET.SubElement(suite,'test',id=str(i),name=name)
        ET.SubElement(t,'status',status=state).text=msg
        outcomes.append(state)
    status='FAIL' if 'FAIL' in outcomes else 'PASS' if 'PASS' in outcomes else 'SKIP'
    ET.SubElement(suite,'status',status=status)
    return ET.tostring(root,encoding='utf-8')

def run(data,command='export'):
    return subprocess.run([exe,command,'-'],input=data,capture_output=True,timeout=5)

@given(cases)
def roundtrip(items):
    data=fixture(items)
    r=run(data)
    assert r.returncode==0,r.stderr
    rows=[json.loads(line) for line in r.stdout.splitlines()]
    expected=[(t.attrib['name'],t.find('status').attrib['status'],t.find('status').text or '')
              for t in ET.fromstring(data).findall('./suite/test')]
    assert [(row['name'],row['status'],row['message']) for row in rows]==expected

@given(cases,st.integers(1,10000))
def truncation(items,seed):
    data=fixture(items)
    r=run(data[:seed%len(data)])
    assert r.returncode==2 and not r.stdout and b'panicked' not in r.stderr

@given(cases,st.binary(max_size=64),st.integers(0,10000))
def mutation(items,chunk,seed):
    data=fixture(items)
    i=seed%len(data)
    damaged=data[:i]+chunk+data[i+1:]
    for command in ('summary','export'):
        p=run(damaged,command)
        assert p.returncode in (0,2) and b'panicked' not in p.stderr
        if p.returncode==2:
            assert not p.stdout

roundtrip()
truncation()
mutation()
print('375 property examples passed across XML round-trip, truncation and mutation')
