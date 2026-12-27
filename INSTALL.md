# Install RobotLens

## Install with pip

Follow the [quickstart](README.md#try-it) to install from [PyPI](https://pypi.org/project/robotframework-robotlens/1.0.0rc7/) with no source checkout. For the listener, install RobotLens into the same Python environment as Robot Framework.

To verify the exact beta wheel before installation, use a fresh virtual environment and the reviewed [beta2-requirements.txt](beta2-requirements.txt) from this release. From the directory containing that file, run the following with your environment’s Python.

```sh
python -m pip install --only-binary=:all: --no-deps --require-hashes -r beta2-requirements.txt
python -m pip check
```

If pip reports no matching distribution, check publication status, Python architecture, platform and pip version. Intel Macs, Windows ARM64, Alpine Linux and 32-bit Python lack wheels for this beta. The [source build](DEVELOPMENT.md) provides the native CLI only.

## Windows without activation

For a first demo, use PowerShell and a fresh folder outside your project. The Windows engine and launcher are unsigned. Keep security protections enabled and stop on any warning or failed command. You can leave your execution policy unchanged.

### Choose Python

Open PowerShell in your home folder. Try `py -3 -V`. If you have a supported 64-bit Python 3.9 or newer, continue.

If you need Python, use [Python's official Windows downloads](https://www.python.org/downloads/windows/). Choose a supported stable 64-bit CPython installation for x64. Use the official installer or Python install manager. Choose a per-user install, include pip and the Python launcher if offered, and note the location of the installed python.exe. Avoid the embeddable ZIP. Close the installer and **open a new PowerShell window** outside the installer folder. Retry `py -3 -V`.

If the launcher works, select the interpreter in PowerShell.

```powershell
$Python = py -3 -I -c "import sys; print(sys.executable)"
```

If the launcher is missing, use the full path to your installed interpreter instead. Replace the example with your actual path. Do not point at the downloaded installer.

```powershell
$Python = 'C:\Users\Example\AppData\Local\Programs\Python\Python312\python.exe'
```

Keep that window open. Check that the result shows your Python version, AMD64 and 64 bits.

```powershell
& $Python -I -c "import platform, struct, sys; print(sys.version.split()[0], platform.machine(), struct.calcsize('P')*8)"
```

### Check the working folder

Create a short, private, writable folder in Explorer. Replace the example below with its full path. Keep reports and investigation notes outside shared or synced folders.

```powershell
Set-Location -LiteralPath 'C:\Users\Example\RL [trial]' -ErrorAction Stop
Get-Location
```

**Windows PowerShell 5.1** can start in its own installation directory when the inherited path contains `[` or `]`. Use the two commands above in the same window and check the printed folder before continuing. If a demo unexpectedly fails to write, check the location before retrying. Avoid running as administrator.

### Install from PyPI and open the demo

Start with an empty folder. Run each line separately in the same window. The first command creates a private Python environment in `.venv`. The remaining commands use its interpreter directly, even if the shell cannot find `robotlens`.

```powershell
& $Python -I -m venv .venv
.\.venv\Scripts\python.exe -I -m pip install robotframework-robotlens==1.0.0rc7
.\.venv\Scripts\python.exe -I -m pip check
.\.venv\Scripts\python.exe -I -m RobotLens demo
```

Open `robotlens-demo.html` in that folder and expand the deliberate failure. Look for `BuiltIn.Fail`. Running the demo again creates a numbered file and preserves the first one.

To investigate your own completed run, replace the input path below. The dashboard goes into the current folder. Choose a new output name each time.

```powershell
.\.venv\Scripts\python.exe -I -m RobotLens review "C:\path to results\output.xml" --html -o review.html
```

## Offline kit

The following steps require the separate complete kit. A repository source ZIP alone does not contain the wheels.

Use a trusted copy of the complete wheel kit and obtain the **SHA-256 of SHA256SUMS.txt** separately from your release instructions. If you lack that digest, stop. Keep operating system protections on. Stop on a security warning, a failed command or a checksum mismatch. Use a fresh, short, private directory outside cloud sync.

## Windows 11 x64

The Windows engine is unsigned. The following steps need no compiler, script execution policy change or administrator rights for RobotLens.

### 1. Select Python

Use [Choose Python](#choose-python) to set and verify `$Python`. Return here before the PyPI steps and keep the same window open.

### 2. Verify the kit

Use Explorer's **Extract All**. Move the folder containing requirements.txt and SHA256SUMS.txt to a fresh, short location such as `RL` under your user folder. The commands below assume that location. Adjust it if necessary. Confirm the printed folder before continuing.

```powershell
Set-Location -LiteralPath "$HOME\RL" -ErrorAction Stop
Get-Location
Get-FileHash -Algorithm SHA256 -LiteralPath .\SHA256SUMS.txt -ErrorAction Stop
```

Compare all 64 characters of the hash with the separate trusted digest. Letter case does not matter. **Only after a match**, check the ten listed files. Continue only if you see Verified.

```powershell
& $Python -I -c "from pathlib import Path; from hashlib import sha256; rows=Path('SHA256SUMS.txt').read_text().splitlines(); ok=len(rows)==10 and all(sha256(Path(n).read_bytes()).hexdigest()==d for d,n in (s.split('  ',1) for s in rows)); print('Verified' if ok else 'STOP'); raise SystemExit(int(not ok))"
```

### 3. Install and try it

Run each line separately. Use a folder with no existing .venv. The same commands work with either interpreter choice. No activation or global PATH change is needed.

```powershell
& $Python -I -m venv .venv
.\.venv\Scripts\python.exe -I -m pip install --no-index --find-links . --require-hashes -r requirements.txt
.\.venv\Scripts\python.exe -I -m pip check
.\.venv\Scripts\robotlens.exe demo
```

If PowerShell says `py` is unavailable, use the full python.exe path in [Choose Python](#choose-python). If the new environment reports `No module named pip`, run `.\.venv\Scripts\python.exe -I -m ensurepip --upgrade` and retry the offline install. If ensurepip is unavailable, repair the official Python installation with pip enabled and start in a fresh folder.

For an offline installation check, run `.\.venv\Scripts\python.exe -I .\acceptance.py` from the verified kit folder.

## Apple Silicon and Linux x86-64

Use native arm64 Python on Mac. The embedded Mac CLI is signed and notarized. Linux needs glibc 2.34 or later and libgcc. From the extracted kit, run `shasum -a 256 SHA256SUMS.txt` on Mac or `sha256sum SHA256SUMS.txt` on Linux and compare the result with your separately supplied digest. Only after a match, run `shasum -a 256 -c SHA256SUMS.txt` on Mac or `sha256sum -c SHA256SUMS.txt` on Linux. Require ten OK results.

```sh
python3 -I -m venv .venv
.venv/bin/python -I -m pip install --no-index --find-links . --require-hashes -r requirements.txt
.venv/bin/python -I -m pip check
.venv/bin/robotlens demo
```

## Check the result

Open robotlens-demo.html and expand the failed test. Look for BuiltIn.Fail. Use `--companion-version` and `--version` in place of demo to check for 1.0.0rc7 and 1.0.0-rc.6.

Replace `demo` with `review output.xml --html -o review.html` to investigate a completed run. Use a new destination. Robot Framework remains authoritative. Keep reports private. A forced stop can leave confidential staging files. Check the folder only after all writers have exited.

For the optional Robot listener, use a short writable output directory on every platform. On macOS, Unicode paths can take more bytes than their character count suggests. A folder that fits `output.xml` can still be too deep for the temporary dashboard file. The post3 warning mentions Windows, but the same advice applies on Mac.

From a short private project directory, use `python -m robot --outputdir results --listener RobotLens tests/` with your project interpreter. If a valid XML report already exists, you can recover without rerunning tests. From a short private folder run `robotlens analyze --strict "/path/to/output.xml" --html -o review.html` using a fresh destination and your environment’s CLI.

On Windows, Robot itself can fail to write XML, log or report files in deep folders. Check each expected file and stderr even after exit 0. If XML exists but the dashboard was skipped, try explicit analysis in a short private folder. Keep Windows path policy unchanged.

Run `acceptance.py` with the new environment's Python for an offline check. Use that Python with `-m pip uninstall robotframework-robotlens` to remove the companion. Generated reports remain.
