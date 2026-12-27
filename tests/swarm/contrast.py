"""Check completed two-agent contrast.rfs with the Manager raw transaction export."""

import csv
import sys
import json
import subprocess
from pathlib import Path

if not __debug__:
    raise SystemExit("Enable assertions")
db = Path(sys.argv[1]).resolve()
data = json.loads(
    subprocess.check_output(
        [
            sys.executable,
            "-I",
            "-m",
            "RobotLens",
            "swarm",
            str(db.parent),
            "--database",
            str(db),
        ]
    )
)
with next(db.parent.glob("*_raw_result_data.csv")).open(
    encoding="utf-8-sig", newline=""
) as file:
    rows = [r for r in csv.DictReader(file) if r["Result Name"] == "Submit"]
expected = {(r["Script Index"], r["Robot"], r["Iteration"]): r for r in rows}
assert len(rows) == len(expected) == data["tests"]
agents = {}
for entry in data["iterations"]:
    key = tuple(entry["key"])
    row = expected[key]
    agent = row["Agent"]
    assert agents.setdefault(agent, entry["agent"]) == entry["agent"]
    status = "FAIL" if agent == "delayed" and int(key[2]) % 2 == 0 else "PASS"
    assert entry["tests"][0]["status"] == row["Result"] == status
assert set(agents) == {"fast", "delayed"} and len(set(agents.values())) == 2
rates = {a["agent"]: a for a in data["agent_rates"]}
slow, fast = rates[agents["delayed"]], rates[agents["fast"]]
assert slow["failed"] and not fast["failed"] and slow["median"] > fast["median"] + 0.5
for group in data["contrasts"]:
    assert (
        group["agents"][agents["delayed"]]["failure_rate"]
        > group["agents"][agents["fast"]]["failure_rate"]
    )
print("Passed", rates, "comparable windows", len(data["contrasts"]))
