"""Offline replay of the public field evaluation. Pass binary, results.json and cached XML directory."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from collections import Counter
from xml.etree import ElementTree

if not __debug__:
    sys.exit("Assertions must be enabled")
exe, manifest, cache = (Path(s).resolve() for s in sys.argv[1:])
sample = json.loads(manifest.read_text(encoding="utf-8"))
kinds = Counter()
errors = accepted = ambiguous = 0

def run(*args, code=0):
    process = subprocess.run([exe, *args], capture_output=True, timeout=60)
    assert process.returncode == code, (args, process.returncode)
    if code == 2:
        assert not process.stdout and process.stderr
    return process.stdout

for row in sample:
    assert row["sample"] in ("small", "large") and isinstance(row["i"], int)
    path = cache / f'{row["sample"]}-{row["i"]}.xml'
    raw = path.read_bytes()
    assert hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest() == row["blob"]
    diagnostic = json.loads(run("diagnose", "--json", path, code=1))
    assert diagnostic["authoritative"] is False
    errors += diagnostic["framework_errors"]
    if "reject" in row:
        run("advise", "--strict", path, code=2)
        run("analyze", "--strict", path, code=2)
        if row["reject"] == "execution error":
            messages = ElementTree.fromstring(raw).findall("./errors/msg")
            assert diagnostic["framework_errors"] == sum(m.get("level") in ("ERROR", "FATAL") for m in messages)
        elif row["reject"] == "unsupported NOT RUN":
            assert diagnostic["unexecuted_teardowns"] == 6
        else:
            assert diagnostic["stop"]
        continue
    accepted += 1
    assert diagnostic["completed_records"] == row["tests"] and not diagnostic["stop"]
    data = json.loads(run("advise", "--strict", "--json", path))
    assert data["tests"] == row["tests"] and data["failed"] == row["fail"]
    assert data["measured_us"] == round(row["seconds"]*1e6)
    labels = {k["kind"] for k in data["findings"]}
    kinds.update(labels)
    if row["high_wait"]:
        assert "fixed wait" in labels
    html = run("analyze", "--strict", "--html", path, path)
    timing = json.loads(html.split(b'id="timing-data">')[1].split(b'</script>')[0])
    assert timing["before_us"] == timing["total_us"] == data["measured_us"]
    fallback = any("Ambiguous" in w for w in timing["advice"]["warnings"])
    assert fallback == (not row["paired"])
    ambiguous += fallback
    assert not any(k["kind"] == "possible regression" for k in timing["advice"]["findings"])
assert (len(sample), accepted, errors, ambiguous) == (195, 175, 79, 5)
print("Verified 195 public reports, 175 accepted, 79 framework errors and 5 ambiguous comparisons")
print("Reports by category", dict(kinds))
