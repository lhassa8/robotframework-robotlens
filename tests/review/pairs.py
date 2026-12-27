"""Check randomized membership, order and missing/duplicate identity against a separate oracle."""

import json
import random
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

if not __debug__:
    raise SystemExit("Enable assertions")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from demo import fixture

rng = random.Random(3501)
with tempfile.TemporaryDirectory() as tmp:
    paths = [Path(tmp).resolve() / f"{n}.xml" for n in (0, 1)]
    for trial in range(64):
        sets = []
        for p in paths:
            names = [str(rng.randrange(32)) for i in range(30)]
            fail = [i for i in range(len(names)) if rng.random() < 0.35]
            p.write_bytes(fixture(len(names), fail, names=names))
            sets.append((Counter(names), {names[i] for i in fail}))
        (a, failed_a), (b, failed_b) = sets
        dup = {n for n in a.keys() | b.keys() if max(a[n], b[n]) > 1}
        match = (a.keys() & b.keys()) - dup
        result = subprocess.check_output(
            [
                sys.executable,
                "-I",
                "-m",
                "RobotLens",
                "review",
                paths[1],
                "--baseline",
                paths[0],
            ],
            timeout=20,
        )
        assert json.loads(result)["changes"] == dict(
            new=len(b.keys() - a.keys() - dup),
            removed=len(a.keys() - b.keys() - dup),
            matched=len(match),
            ambiguous=len(dup),
            regressed=len((failed_b - failed_a) & match),
            recovered=len((failed_a - failed_b) & match),
        ), trial
    print("64 reordered and ambiguous comparisons passed")
