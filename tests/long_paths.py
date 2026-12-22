"""Exercise both sides of Windows MAX_PATH without changing machine policy."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import os
import subprocess
import sys
import tempfile

exe = Path(sys.argv[1]).resolve()
sample = Path("examples/output.xml").resolve()
expected = subprocess.check_output([exe, "summary", "--strict", "--json", sample])


def units(path):
    return len(str(path).encode("utf-16-le")) // 2


def publish(dest):
    return subprocess.run([exe, "summary", "--strict", "--json", sample, "-o", dest],
                          cwd=root, capture_output=True, timeout=30)


with tempfile.TemporaryDirectory() as work:
    root = Path(work).absolute()
    # tempfile 3.27 uses six random characters after the explicit prefix.
    sibling = 1 + len(".robotlens-") + 6
    for boundary in (259, 260, 261, 310):
        for stage in (True, False):
            length = boundary - sibling if stage else 215
            parent = root / ("stage" if stage else "final") / str(boundary) / "é"
            assert units(parent) < length-2, "Use a short private TEMP directory"
            while length - units(parent) > 100:
                parent /= "p"*75
            parent /= "a"*(length-units(parent)-1)
            # Keep Python's verification independent of long-path policy.
            physical = (Path('\\\\?\\' + str(parent))
                        if os.name == "nt" and parent.drive.endswith(":") else parent)
            physical.mkdir(parents=True)
            dest = parent / ("x" if stage else "z"*(boundary-length-1))
            assert units(parent) + sibling == (boundary if stage else 215+sibling)
            assert units(dest) == (length+2 if stage else boundary)
            actual = physical / dest.name
            result = publish(dest)
            assert result.returncode == 0, (boundary, stage, result.stderr)
            assert actual.read_bytes() == expected
            assert publish(dest).returncode == 2 and actual.read_bytes() == expected
            actual.unlink()
            relative = dest.relative_to(root)
            with ThreadPoolExecutor(8) as pool:
                writers = list(pool.map(publish, [relative]*8))
            assert sorted(p.returncode for p in writers) == [0]+[2]*7
            assert list(physical.iterdir()) == [actual] and actual.read_bytes() == expected
            actual.unlink()
            if os.name == "nt" and dest.drive.endswith(":"):
                assert publish("\\\\?\\"+str(dest)).returncode == 0
                assert actual.read_bytes() == expected
                actual.unlink()
            bad = subprocess.run([exe, "summary", "--strict", "-", "-o", dest],
                                 input=b"<broken>", capture_output=True, timeout=30)
            assert bad.returncode == 2 and not list(physical.iterdir())
            physical.rmdir()
print("Staging and final boundaries, relative races, integrity and cleanup passed", sys.platform)
