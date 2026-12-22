"""Observe pending-record file lifetime and Unix modes while input remains open."""
from pathlib import Path
import os
import stat
import subprocess
import sys
import tempfile

binary = Path(sys.argv[1]).resolve()
assert sys.platform.startswith('linux')
with tempfile.TemporaryDirectory() as tmp:
    base = Path(tmp)
    for args,expected in [(['export'],1),(['export','--memory-only'],0),(['summary'],0)]:
        with subprocess.Popen([binary,*args,'-'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,env=dict(os.environ,TMPDIR=tmp),umask=0) as p:
            try:
                p.stdin.write(b'<robot schemaversion="5"><suite name="Suite">')
                p.stdin.write((b'<test name="Case" id="test"><status status="PASS">'+b'x'*1024+
                               b'</status></test>')*2048)
                p.stdin.flush()
                # Draining this second chunk forces parsing past the rollover point.
                p.stdin.write(b' '*131072)
                p.stdin.flush()
                files = []
                for fd in (Path('/proc')/str(p.pid)/'fd').iterdir():
                    if stat.S_ISREG(fd.stat().st_mode):
                        files.append(fd)
                assert len(files)==expected,(args,files)
                for fd in files:
                    info = fd.stat()
                    assert info.st_nlink==0 and info.st_size>1048576
                    assert info.st_mode & 0o077 == 0
                    assert os.readlink(fd).startswith(tmp+'/')
                assert not list(base.iterdir())
                p.stdin.write(b'<status status="PASS"/></suite></robot>')
                out,err = p.communicate(timeout=15)
                assert p.returncode==0 and not err
                assert len(out.splitlines())==(2048 if args[0]=='export' else 1)
                assert not list(base.iterdir())
            finally:
                if p.poll() is None:
                    p.kill()
print('Linux pending records verified under umask 000, no group or other access, zero links during use, no file for summary or memory-only')
