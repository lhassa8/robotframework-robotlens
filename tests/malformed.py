"""Replayable, bounded mutations of the bundled Robot report."""
import argparse
import json
from pathlib import Path
import random
import subprocess
import sys

parser = argparse.ArgumentParser()
parser.add_argument('binary', type=Path)
parser.add_argument('--seed', type=int, default=909)
parser.add_argument('--cases', type=int, default=400)
args = parser.parse_args()
if not __debug__ or args.cases < 1:
    sys.exit('Enable assertions and select a positive case count')
rng = random.Random(args.seed)
original = (Path(__file__).resolve().parents[1]/'examples/output.xml').read_bytes()
# A cut after the final closing tag may remove only trailing whitespace.
root_end = len(original.rstrip())
assert original[:root_end].endswith(b'</robot>')
exe = args.binary.resolve()


def mutate(n):
    start = rng.randrange(len(original))
    end = start + rng.randrange(1, 65)
    chunk = rng.randbytes(rng.randrange(1, 65))
    mode = n % 6
    if mode == 0:
        return original[:start], start < root_end
    if mode == 1:
        return original + b'\0' + chunk, True
    if mode == 2:
        return original[:start] + b'\x00' + original[start:], True
    if mode == 3:
        chunk = original[start:end] * rng.randrange(2, 12)
    if mode == 4:
        chunk = b''
    return original[:start] + chunk + original[end:], False


def run(command, data):
    p = subprocess.run([exe, command, '--strict', '--json', '--max-bytes', '65536',
                        '--max-depth', '64', '--max-output-bytes', '1048576', '-'],
                       input=data, capture_output=True, timeout=5)
    assert p.returncode in (0, 2) and b'panicked' not in p.stderr, p.stderr[:200]
    if p.returncode == 2:
        assert p.stderr and not p.stdout
    return p


def verify(data, invalid):
    summary = run('summary', data)
    export = run('export', data)
    review = run('analyze',data)
    assert summary.returncode == export.returncode == review.returncode
    if invalid:
        assert summary.returncode == 2
    if summary.returncode == 0:
        counts = json.loads(summary.stdout)
        analysis=json.loads(review.stdout.splitlines()[0])
        assert all(analysis[k]==counts[k] for k in ('pass','fail','skip','total'))
        statuses = [json.loads(line)['status'] for line in export.stdout.splitlines()]
        assert len(statuses) == counts['total']
        for key in ('pass', 'fail', 'skip'):
            assert statuses.count(key.upper()) == counts[key]
    return summary.returncode == 2


print('Mutation seed', args.seed, 'cases', args.cases, flush=True)
assert not verify(original, False)
assert not verify(original[:root_end], False)
assert verify(original[:root_end-1], True)
rejected = 0
for index in range(args.cases):
    try:
        rejected += verify(*mutate(index))
    except Exception:
        print('Reproduce with --seed', args.seed, '--cases', index+1, file=sys.stderr)
        raise
print('Rejected', rejected, 'consistent accepted reports', args.cases-rejected)
