"""Boundary checks for each CLI reader, including non-seekable input."""
from pathlib import Path
import subprocess, sys, tempfile

exe=Path(sys.argv[1]).resolve()
xml=('<robot schemaversion="5"><suite name="Root"><suite name="Sub">'
     '<test id="t1" name="é"><status status="PASS"/></test>'
     '<test id="t2" name="β"><status status="PASS"/></test>'
     '<status status="PASS"/></suite><status status="PASS"/></suite></robot>').encode()
limits={'--max-bytes':len(xml),'--max-depth':5,'--max-suites':2,'--max-tests':2}

def run(*args, data=None, code=0):
    p=subprocess.run([exe,*args],input=data,capture_output=True,timeout=15)
    assert p.returncode==code,(args,p.returncode,p.stderr)
    return p

with tempfile.TemporaryDirectory() as tmp:
    src=Path(tmp)/'input.xml'
    src.write_bytes(xml)
    out=Path(tmp)/'results'
    for cmd in ('summary','export','html','failures','history','flaky','compare','analyze','profile','advise'):
        files=[src,'-']
        options=[] if cmd in ('compare','analyze','profile','advise') else ['--jobs','2']
        exact=[str(x) for pair in limits.items() for x in pair]
        assert run(cmd,*options,*exact,*files,data=xml).stdout==run(cmd,*files,data=xml).stdout
        for flag,n in limits.items():
            for order in [files,files[::-1]]:
                p=run(cmd,*options,flag,str(n-1),*order,'-o',out,data=xml,code=2)
                assert flag.encode() in p.stderr and not out.exists(),(flag,p.stderr)
    for flag in limits:
        for bad in ['0','-1','no','',str(2**80)]:
            run('summary',src,flag,bad,code=2)
        run('summary',src,flag,'2',flag,'3',code=2)
        run('summary',src,flag,code=2)
    run('summary',src,'--max-depth','513',code=2)
    # A valid prefix at the byte limit must never be accepted as end-of-file.
    for tail in [b' ',b' '*65536,b'<robot>',b'\x00']:
        p=run('summary','--max-bytes',str(len(xml)),'-',data=xml+tail,code=2)
        assert b'--max-bytes' in p.stderr
    run('summary','--max-bytes',str(len(xml)+65536),'-',data=xml+b' '*65536)
print('Ten reporting commands passed exact and exceeded limits on files and stdin')
