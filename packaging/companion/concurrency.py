"""Run with the installed companion in a fresh venv. Add --listener for Robot runs."""
import argparse
import concurrent.futures
import os
from pathlib import Path
import subprocess
import sys
import sysconfig
import tempfile
import threading
from unittest.mock import patch

import RobotLens as lens

cli = Path(sysconfig.get_path('scripts')) / ('robotlens.exe' if os.name == 'nt' else 'robotlens')
demo = lens._HERE / 'demo.xml'


def failures(folder):
    # Force a late competitor independently of the scheduler.
    dest = folder / 'robotlens.html'
    code = 183 if os.name == 'nt' else 17
    for reason, retry in [('destination exists', True), (f'collision (os error {code})', True),
                          ('permission denied (os error 13)', False), ('disk full', False)]:
        def compete(cmd, **kw):
            Path(cmd[-1]).write_bytes(b'winner')
            if Path(cmd[-1]) == dest:
                msg = f'robotlens: cannot create "file" {reason}. Discard any partial output.'
                return subprocess.CompletedProcess(cmd, 2, stderr=msg.encode())
            return subprocess.CompletedProcess(cmd, 0)

        with patch.object(lens.subprocess, 'run', side_effect=compete) as run:
            try:
                assert lens.dashboard(demo, folder).name == 'robotlens-2.html'
                assert retry
            except ValueError:
                assert not retry
            assert run.call_count == 1 + int(retry)
            assert dest.read_bytes() == b'winner'
        for f in folder.iterdir():
            f.unlink()

    with patch.object(lens.subprocess, 'run', side_effect=compete) as run:
        reason = 'destination exists'
        with patch.object(lens.time, 'monotonic', side_effect=[0, 1, 121]):
            try:
                lens.dashboard(demo, folder)
                raise AssertionError('deadline exceeded')
            except ValueError as exc:
                assert 'time limit' in str(exc)
        assert run.call_count == 1 and run.call_args.kwargs['timeout'] == 119
    dest.unlink()
    # Malformed XML with no genuine native collision must fail immediately.
    invalid = folder / 'broken.xml'
    invalid.write_bytes(b'<robot>')
    with patch.object(lens.subprocess, 'run', wraps=subprocess.run) as run:
        try:
            lens.dashboard(invalid, folder)
            raise AssertionError('invalid XML published')
        except ValueError:
            assert run.call_count == 1
    assert list(folder.iterdir()) == [invalid]


def batch(folder, count, mode):
    folder.mkdir()
    stem = 'robotlens-demo' if mode == 'demo' else 'robotlens'
    protected = folder / (stem + '.html')
    protected.write_bytes(b'preserve')
    if mode == 'discover':
        (folder / 'output.xml').write_bytes(demo.read_bytes())
    gate = threading.Barrier(count)

    def work(i):
        if mode == 'listener':
            case = folder / f'case{i}.robot'
            case.write_text(f'*** Test Cases ***\nWorker{i:03d}\n    Fail    Marker{i:03d}\n')
            cmd = [sys.executable, '-m', 'robot', '--listener', 'RobotLens', '--output',
                   f'worker{i}.xml', '--log', 'NONE', '--report', 'NONE', case]
        else:
            cmd = [cli, 'demo'] if mode == 'demo' else [cli]
        gate.wait(timeout=30)
        result = subprocess.run(cmd, cwd=folder, capture_output=True, timeout=150)
        assert result.returncode == int(mode == 'listener'), (i, result.stderr)
        if mode == 'listener':
            assert b'RobotLens dashboard:' in result.stderr, result.stderr

    with concurrent.futures.ThreadPoolExecutor(max_workers=count) as pool:
        list(pool.map(work, range(count)))
    assert protected.read_bytes() == b'preserve'
    reports = [f for f in folder.glob('*.html') if f != protected]
    assert len(reports) == count
    assert not list(folder.glob('.robotlens-*'))
    if mode == 'listener':
        for i in range(count):
            assert sum(f'Marker{i:03d}'.encode() in p.read_bytes() for p in reports) == 1
    else:
        path = demo if mode == 'demo' else folder / 'output.xml'
        expected = subprocess.check_output([cli, 'analyze', '--strict', path, '--html'], cwd=folder)
        assert all(p.read_bytes() == expected for p in reports)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--listener', action='store_true')
    parser.add_argument('--rounds', type=int, default=3)
    args = parser.parse_args()
    if not __debug__ or not 1 <= args.rounds <= 100:
        parser.error('Enable assertions and choose 1 to 100 rounds')
    with tempfile.TemporaryDirectory(prefix='RobotLens race [test] ') as td:
        base = Path(td).resolve()
        failures(base)
        for mode in ['demo', 'discover'] + (['listener'] if args.listener else []):
            count = 8 if mode == 'listener' else 12
            for n in range(args.rounds):
                batch(base / f'{mode}-{n}', count, mode)
            print(mode, count * args.rounds, 'concurrent invocations passed')
