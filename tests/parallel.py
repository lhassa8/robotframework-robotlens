"""Run with python3 tests/parallel.py PATH_TO_ROBOTLENS."""
import pathlib, subprocess, sys, tempfile, json

binary = pathlib.Path(sys.argv[1]).resolve()
def run(*args, code=0, data=None):
    p = subprocess.run([binary,*args], input=data, capture_output=True, timeout=15)
    assert p.returncode==code,(args,p.stderr)
    return p.stdout

with tempfile.TemporaryDirectory() as temp:
    base = pathlib.Path(temp)
    paths = []
    for i in range(5):
        p = base / f'{i} résultats.xml'
        paths.append(p)
        test = '<test id="t" name="demo"><status status="FAIL">&lt;/script&gt;&lt;img&gt;'+'X'*1024+'</status></test>'
        p.write_text('<robot schemaversion="5"><suite name="A">'+test*400+'<status status="FAIL"/></suite></robot>')
    for cmd in ['html','summary','export','failures']:
        serial = run(cmd,*paths)
        assert run(cmd,'--jobs','3',*paths,'--fail-on-failure',code=1)==serial
        assert run(cmd,'--jobs','2','-',paths[0],data=paths[1].read_bytes())==run(cmd,'-',paths[0],data=paths[1].read_bytes())
        if cmd=='html':
            assert serial.count(b'</script>')==2 and b'<img>' not in serial
            row=serial.split(b'application/jsonl">\n')[1].splitlines()[0]
            assert json.loads(row)[5].startswith('</script><img>')
    for n in ['0','65','many']:
        run('html','--jobs',n,paths[0],code=2)
    run('compare','--jobs','2',*paths[:2],code=2)
    run('export','--jobs','3',base/'missing',*paths,code=2)
    run('html','--jobs','3',paths[0],base/'missing',paths[1],code=2)
    print('Parallel, escaping and error checks passed')
