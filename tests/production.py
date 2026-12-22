"""Exercise the opt-in CI contract and shared suite paths."""
from pathlib import Path
import subprocess
import sys
import tempfile

exe = Path(sys.argv[1]).resolve()
demo = Path('examples/output.xml')
good = demo.read_bytes()
calls = 0

def check(*args, data=None, code=0, **kwargs):
    global calls
    calls += 1
    result = subprocess.run([exe,*args],input=data,capture_output=True,timeout=30,**kwargs)
    assert result.returncode == code, (args, result.returncode, result.stderr[:300])
    assert b'panicked' not in result.stderr
    return result.stdout

for source in [
    good.replace(b'<errors>',b'').replace(b'</errors>',b''),
    good.split(b'<statistics>')[0]+b'<errors/></robot>',
    good.replace(b'id="s1-t2"',b'id="s1-t1"'),
    good.replace(b'id="s1-t3"',b'id=""'),
    good.replace(b'name="Demo"',b'name=""',1),
    good.replace(b'id="s1"',b'',1),
    good.replace(b'<doc>',b'<doc>\xff',1),
    good.replace(b'<doc>',b'<doc>\x01',1),
    good.replace(b'<doc>',b'<doc>&#1;',1),
    good.replace(b'<doc>',b'<doc>&missing;',1),
    good.replace(b'<doc>',b'<doc a="&bad;">',1),
    good.replace(b'<doc>',b'<doc a="a" a="b">',1),
    good.replace(b'<doc>',b'<doc a="<">',1),
    good.replace(b'<suite>\n<stat',b'<tag>\n<stat').replace(b'</suite>\n</statistics>',b'</tag>\n</statistics>'),
]:
    assert source != good
    for cmd in ['summary','export']:
        assert not check(cmd,'--strict','-',data=source,code=2)

skips = b'<robot schemaversion="5"><suite name="x"><test name="x" id="t"><status status="SKIP"/></test><status status="SKIP"/></suite></robot>'
check('summary','-',data=skips)
check('summary','--min-executed','1','-',data=skips,code=2)
for n in ['0','-1','bad','999999999999999999999999999']:
    check('summary','--min-executed',n,demo,code=2)
check('summary','--min-executed','1','--min-executed','2',demo,code=2)
with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp)/'out'
    for cmd in ['summary','failures','export','html','history','compare','flaky']:
        args = [cmd] + ([] if cmd=='compare' else ['--jobs','2'])
        strict = [*args,'--strict','--min-executed','2','--fail-on-failure']
        assert check(*strict,demo,'-',data=good,code=1)==check(*args,demo,'-',data=good)
        for files in [[demo,'-'],['-',demo]]:
            check(*strict,*files,'-o',dest,data=good.replace(b'<errors>',b'').replace(b'</errors>',b''),code=2)
            check(*args,'--min-executed','1',*files,'-o',dest,data=skips,code=2)
            assert not dest.exists()
    if sys.platform.startswith('linux'):
        import resource
        def memory_cap():
            resource.setrlimit(resource.RLIMIT_AS,(48<<20,48<<20))
        # Both files would require hundreds of MiB if the large ancestor
        # name were copied into every suite path or every test identity.
        prefix = b'<robot schemaversion="5"><suite name="'+b'x'*65536+b'">'
        end = b'<status status="PASS"/></suite></robot>'
        tree = prefix + b'<suite name="Y"><status status="SKIP"/></suite>'*4096
        check('summary','-',data=tree+end.replace(b'PASS',b'SKIP'),preexec_fn=memory_cap)
        rows = Path(tmp)/'rows.xml'
        rows.write_bytes(prefix+b''.join(
            f'<test name="case{i}" id="{i}"><status status="PASS"/></test>'.encode()
            for i in range(4096))+end)
        for cmd in ['compare','flaky']:
            check(cmd,'--json',rows,rows,preexec_fn=memory_cap)
print('CI contract and suite path regressions passed,',calls,'invocations')
