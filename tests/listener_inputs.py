"""Windows only. Isolate listener preflight and native XML reading from output publication."""
from pathlib import Path
import json
import os
import shutil
import subprocess
import tempfile
from unittest.mock import patch

import RobotLens as lens

if os.name != 'nt' or not __debug__:
    raise SystemExit('Requires Windows Python with assertions')


def units(path):
    return len(str(path).encode('utf-16-le')) // 2


def extended(path):
    return Path('\\\\?\\' + str(path))


root = Path(tempfile.mkdtemp()).absolute()
cwd = Path.cwd()
original_run = subprocess.run
try:
    os.chdir(root)
    fixture = lens._HERE / 'demo.xml'
    def records(html):
        payload = html.split(b'id="records">', 1)[1].split(b'</script>', 1)[0]
        return [json.loads(row) for row in payload.strip().splitlines()[1:]]
    expected = records(subprocess.check_output([lens._ENGINE, 'analyze', '--strict', fixture, '--html']))
    assert expected
    calls = []
    for length in (258, 259, 260, 261, 264, 310, 512, 1024):
        parent = root / str(length) / '東京 🧪'
        goal = length - units('/output.xml')
        assert goal > units(parent) + 2
        while goal - units(parent) > 90:
            parent /= 'p' * 64
        parent /= 'q' * (goal - units(parent) - 1)
        source = parent / 'output.xml'
        assert units(source) == length
        extended(parent).mkdir(parents=True)
        extended(source).write_bytes(fixture.read_bytes())

        def read_only(command, **options):
            assert command[-2] == '-o'
            assert Path(command[-1]) == extended(parent / 'robotlens.html')
            assert Path(command[3]) == (extended(source) if length >= 260 or name == extended(source) else source)
            result = original_run(command[:-2], capture_output=True, timeout=30, check=True)
            assert records(result.stdout) == expected
            calls.append(length)
            return result

        for name in (source, source.relative_to(root), extended(source)):
            with patch.object(lens.subprocess, 'run', side_effect=read_only):
                lens.dashboard(name, name.parent)
    assert len(calls) == 24
    print('24 Windows input and destination argument checks passed. Publication excluded.')
finally:
    os.chdir(cwd)
    shutil.rmtree(extended(root))
