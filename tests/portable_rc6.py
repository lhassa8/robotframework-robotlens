"""Local acceptance check. Supply absolute or relative candidate binary and optional --seconds."""
import unicodedata
import argparse, concurrent.futures, hashlib, json, os, subprocess, tempfile, time
from pathlib import Path
p=argparse.ArgumentParser()
p.add_argument("binary",type=Path)
p.add_argument("--seconds",type=int,default=120)
args=p.parse_args()
if not __debug__ or not 1<=args.seconds<=1800:raise SystemExit("Enable assertions and choose 1 to 1800 seconds")
exe=args.binary.resolve(strict=True)
def sha(data):return hashlib.sha256(data).hexdigest()
binary=sha(exe.read_bytes())
with tempfile.TemporaryDirectory(prefix='RL café Ω ') as tmp:
 root=Path(tmp)
 scratch=root/'scratch'
 scratch.mkdir()
 env=dict(os.environ,TEMP=str(scratch),TMP=str(scratch),TMPDIR=str(scratch))
 def invoke(*args,data=None,exitcode=0):
  r=subprocess.run([exe,*args],cwd=root,input=data,env=env,capture_output=True,timeout=120)
  if exitcode is not None:assert r.returncode==exitcode,(r.returncode,r.stderr[:180])
  return r
 assert invoke('--version').stdout.strip()==b'robotlens 1.0.0-rc.6'
 def xml(n,cost):
  return ('<robot generator="Robot 7" schemaversion="5"><suite id="s1" name="Suite">'+
          ''.join(f'<test id="s1-t{i}" name="Case {i} ☕"><kw name="Pause"><kw name="Sleep" owner="BuiltIn"><status status="PASS" elapsed="{cost}"/></kw><status status="PASS" elapsed="{cost}"/></kw><status status="PASS"/></test>' for i in range(n))+
          '<status status="PASS"/></suite></robot>').encode()
 (root/'src').mkdir()
 (root/'src'/'tést.resource').write_bytes(b'*** Keywords ***\r\nPause\r\n    Sleep    1s\r\n')
 for i in range(3):(root/f'{i}.xml').write_bytes(xml(10,1))
 sample=xml(10,2)
 def output(mode,*options):
  return invoke(mode,*options,'--json','-',data=sample).stdout
 a=json.loads(output('advise','0.xml','1.xml','2.xml','--source','src'))
 waits=next(f for f in a['findings'] if f['kind']=='fixed wait')
 assert unicodedata.normalize('NFC',waits['source'])=='tést.resource:3' and waits['metrics']['calls']==10
 assert next(f for f in a['findings'] if f['kind']=='possible regression')['metrics']['delta_us']==10000000
 digest=hashlib.sha256()
 for cmd in ['summary','profile','analyze','advise','export']:
  digest.update(output(cmd).replace(b'\r\n',b'\n'))
 print('PORTABLE_DIGEST',digest.hexdigest(),flush=True)
 target='résumé 結果.json'
 def compete(_):return invoke('advise','--json','-','-o',target,data=sample,exitcode=None)
 with concurrent.futures.ThreadPoolExecutor(4) as pool:codes=sorted(r.returncode for r in pool.map(compete,range(8)))
 assert codes==[0]+[2]*7,codes
 assert (root/target).read_bytes()==output('advise')
 invoke('advise','--json','-','-o','bad.json',data=sample[:-8],exitcode=2)
 assert not (root/'bad.json').exists()
 diag=invoke('diagnose','--json','-','-o','diagnostic.json',data=sample[:-8],exitcode=1)
 d=json.loads((root/'diagnostic.json').read_bytes())
 assert not d['authoritative'] and d['stop'] and not diag.stdout
 large=xml(12000,'.005')
 (root/'load.xml').write_bytes(large)
 initial=set(root.iterdir())
 def check(j):
  code=['advise','profile','export','analyze'][j%4]
  disk=invoke(code,'--json','load.xml').stdout
  if code=='export':
   assert len(disk.splitlines())==12000 and json.loads(disk.splitlines()[-1])['name']=='Case 11999 ☕'
  elif code=='profile':assert json.loads(disk)['total_us']==60000000
  elif code=='analyze':assert json.loads(disk.splitlines()[0])['pass']==12000
  else:assert json.loads(disk)['tests']==12000
  return sha(disk)
 expected=[check(i) for i in range(4)]
 start=time.monotonic()
 rounds=0
 while time.monotonic()-start<args.seconds or rounds<1:
  for i in range(4):assert check(i)==expected[i]
  assert set(root.iterdir())==initial and not list(scratch.iterdir())
  rounds+=1
 assert sha(exe.read_bytes())==binary
 print('PASS',rounds,'rounds',round(time.monotonic()-start,1),'seconds',rounds*48000,'test records read','binary SHA256',binary)
