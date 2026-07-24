# Self-contained installer

A single-file self-extractor that installs and runs the Data Profiling Utility on
a target machine **locally** — no admin rights, no system-wide changes, and (for
the demo) no SQL Server or Node. Only **Python 3.11+** is required on the target.

## What it does

`out/dpu_installer.py` embeds (as a base64 tar.gz) only the files needed to run:
the detection engine source, the API source, and the **prebuilt** frontend. When
executed it:
1. extracts everything into one local folder,
2. creates a **local virtualenv** inside that folder (isolated — not `--user`, not system),
3. pip-installs the engine + API dependencies into that venv,
4. serves the whole app (API + UI) on `http://localhost:8000`.

## Use it on the target machine

Copy `out/dpu_installer.py` to the machine, then:

```bash
# macOS / Linux
python3 dpu_installer.py

# Windows (PowerShell or cmd)
python dpu_installer.py
```

Open `http://localhost:8000` → **Developer sign-in** → **Load demo environment**.

Options:
```
python dpu_installer.py --no-run        # extract + install only (start later)
python dpu_installer.py --dir myfolder  # choose the target folder
python dpu_installer.py --port 8080
python dpu_installer.py --offline       # install from a ./wheels folder (no internet)
```

Everything lives under the target folder (default `data-profiling-utility-app/`);
delete that folder to fully uninstall. The first online run downloads Python wheels
from PyPI — for a fully offline install, populate a `wheels/` folder next to the
installer (see below) and pass `--offline`.

## Rebuild the installer (on a dev machine)

```bash
cd data-profiling-utility
python packaging/make_installer.py      # -> packaging/out/dpu_installer.py
```
It rebuilds the frontend if needed, then bundles the required files. Re-run it
whenever the app changes.

## Offline wheels (optional)

To install with no internet on the target, pre-download wheels for the target
platform on a machine with internet, ship them next to the installer, and use
`--offline`:
```bash
# example: Windows x64, Python 3.12
pip download -d wheels -r data-profiling-utility/api/requirements.txt \
    --platform win_amd64 --python-version 312 --only-binary=:all:
pip download -d wheels ./standalone-phi-pii-profiler \
    --platform win_amd64 --python-version 312 --only-binary=:all:
```
Then copy `wheels/` next to `dpu_installer.py` and run `python dpu_installer.py --offline`.
