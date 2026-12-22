"""Deterministic check of nested outcomes with independent reference calculation."""
import json
import random
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree.ElementTree import Element, SubElement, ElementTree
from robot.api import ExecutionResult

rng=random.Random(504)
exe=Path(sys.argv[1]).resolve()

def status(counts):
    return 'FAIL' if 'FAIL' in counts else 'PASS' if 'PASS' in counts else 'SKIP'

def branch(parent,key,depth):
    suite=SubElement(parent,'suite',name='Example <'+key+'>',id=key)
    outcomes=[]
    if depth:
        for i in range(1,rng.randint(2,4)):
            outcomes.extend(branch(suite,f'{key}-s{i}',depth-1))
    else:
        for i in range(1,rng.randint(3,8)):
            row=SubElement(suite,'test',name=f'Ünicode test {i}',id=f'{key}-t{i}')
            outcome=rng.choice(['PASS','FAIL','SKIP'])
            SubElement(row,'status',status=outcome,elapsed='0.002').text=rng.choice(['','first\nsecond','<&>','⚙'])
            outcomes.append(outcome)
    action=rng.choice([None,'PASS','FAIL','SKIP'])
    if action:
        td=SubElement(suite,'kw',name='Cleanup',type='TEARDOWN')
        SubElement(td,'status',status=action,elapsed='0.001').text='cleanup '+key
        if action=='SKIP':
            outcomes=['SKIP']*len(outcomes)
        if action=='FAIL':
            outcomes=['FAIL' if o!='SKIP' else o for o in outcomes]
    SubElement(suite,'status',status=status(outcomes),elapsed='0.005')
    return outcomes

def flatten(suite,path=()):
    path=(*path,suite.name)
    for child in suite.suites:
        yield from flatten(child,path)
    for t in suite.tests:
        yield list(path),t.name,t.id,t.status,t.message

with TemporaryDirectory() as temp:
    paths=[]
    expected=[]
    for i in range(100):
        root=Element('robot',schemaversion='5',generator='Robot 7.5.1')
        outcomes=branch(root,'s1',i%5)
        total=SubElement(SubElement(root,'statistics'),'total')
        SubElement(total,'stat',{s.lower():str(outcomes.count(s)) for s in ['PASS','FAIL','SKIP']}).text='All Tests'
        path=Path(temp)/f'r{i}.xml'
        ElementTree(root).write(path,encoding='utf-8',xml_declaration=True)
        rows=list(flatten(ExecutionResult(str(path)).suite))
        assert [row[3] for row in rows]==outcomes
        expected.extend(rows)
        paths.append(path)
    for n in [1,4,16]:
        output=subprocess.check_output([exe,'export','--jobs',str(n),*paths],timeout=60)
        result=[json.loads(line) for line in output.splitlines()]
        actual=[(t['suite'],t['name'],t['id'],t['status'],t['message']) for t in result]
        assert actual==expected, n
    print('100 generated reports,',len(expected),'tests, identical at 1, 4 and 16 workers')
