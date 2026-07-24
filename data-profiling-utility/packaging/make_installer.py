#!/usr/bin/env python3
"""Build a single self-extracting installer (`dpu_installer.py`) for the Data
Profiling Utility.

It bundles ONLY the files needed to run — the detection engine source, the API
source, and the PREBUILT frontend (web/dist) — as a base64 tar.gz embedded in one
Python file. On the target machine that file:
  * extracts everything into one local folder,
  * creates a LOCAL virtualenv inside that folder (no --user, no system/admin),
  * pip-installs the engine (editable) + API deps into that venv,
  * serves the whole app (API + prebuilt UI) on http://localhost:8000.
Node is NOT required on the target (the UI is prebuilt). Only Python 3.11+ is.

Usage (on this dev machine):
    python data-profiling-utility/packaging/make_installer.py
Output:
    data-profiling-utility/packaging/dist/dpu_installer.py
"""

from __future__ import annotations

import base64
import io
import subprocess
import sys
import tarfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
WEB = REPO_ROOT / "data-profiling-utility" / "web"
# NOTE: not "dist"/"build" — those names are gitignored (frontend build output).
OUT_DIR = Path(__file__).resolve().parent / "out"
OUT_FILE = OUT_DIR / "dpu_installer.py"

# (source path relative to repo root) — arcname is the same, preserving the
# sibling layout the app expects (api resolves ../web/dist and imports the engine).
REQUIRED = [
    "standalone-phi-pii-profiler/src/phi_pii_profiler",
    "standalone-phi-pii-profiler/config",
    "standalone-phi-pii-profiler/pyproject.toml",
    "data-profiling-utility/api/dpu",
    "data-profiling-utility/api/requirements.txt",
    "data-profiling-utility/api/.env.example",
    "data-profiling-utility/web/dist",
]

_EXCLUDE = ("__pycache__", ".pyc", ".egg-info", ".DS_Store", ".pytest_cache")


def _filter(info: tarfile.TarInfo):
    if any(tok in info.name for tok in _EXCLUDE):
        return None
    return info


def ensure_frontend_built() -> None:
    if (WEB / "dist" / "index.html").is_file():
        print("[make] frontend already built (web/dist present)")
        return
    print("[make] building frontend (npm ci && npm run build)...")
    subprocess.check_call(["npm", "ci"], cwd=WEB)
    subprocess.check_call(["npm", "run", "build"], cwd=WEB)


def build_payload() -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tar:
        for rel in REQUIRED:
            src = REPO_ROOT / rel
            if not src.exists():
                raise SystemExit(f"[make] required path missing: {rel}")
            tar.add(src, arcname=rel, filter=_filter)
    return buf.getvalue()


BOOTSTRAP = '''#!/usr/bin/env python3
"""Self-extracting installer for the Data Profiling Utility.

Extracts the bundled app, creates a LOCAL virtualenv (no system/admin changes,
no --user site pollution), installs the Python dependencies into it, and starts
the app on http://localhost:8000. The UI is prebuilt, so Node is NOT required.
Prerequisite on this machine: Python 3.11+ (and internet the first time, to fetch
the Python wheels — or use --offline with a bundled wheels/ folder).

Usage:
    python dpu_installer.py                 # extract, install locally, run
    python dpu_installer.py --no-run        # extract + install only
    python dpu_installer.py --dir myfolder  # choose the target folder
    python dpu_installer.py --port 8080
    python dpu_installer.py --offline       # install from a sibling wheels/ dir
"""
from __future__ import annotations

import argparse
import base64
import io
import os
import subprocess
import sys
import tarfile
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(description="Data Profiling Utility — local self-installer")
    ap.add_argument("--dir", default="data-profiling-utility-app", help="target folder")
    ap.add_argument("--port", default="8000")
    ap.add_argument("--no-run", action="store_true", help="install only, do not start")
    ap.add_argument("--offline", action="store_true",
                    help="install from ./wheels next to this file (no internet)")
    args = ap.parse_args()

    if sys.version_info < (3, 11):
        sys.exit(f"Python 3.11+ required; this is {sys.version.split()[0]}")

    target = Path(args.dir).resolve()
    target.mkdir(parents=True, exist_ok=True)
    print(f"[installer] extracting bundled files -> {target}")
    raw = base64.b64decode(PAYLOAD)
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:gz") as tar:
        tar.extractall(target)

    app = target / "data-profiling-utility"
    engine = target / "standalone-phi-pii-profiler"
    venv = app / ".venv"
    py = venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python")

    if not py.exists():
        print("[installer] creating LOCAL virtualenv (isolated, no system changes)")
        subprocess.check_call([sys.executable, "-m", "venv", str(venv)])

    pip = [str(py), "-m", "pip"]
    offline = []
    if args.offline:
        wheels = Path(__file__).resolve().parent / "wheels"
        if not wheels.is_dir():
            sys.exit(f"--offline requires a wheels/ folder next to this file: {wheels}")
        offline = ["--no-index", "--find-links", str(wheels)]
    else:
        subprocess.check_call(pip + ["install", "--upgrade", "pip"])

    print("[installer] installing engine + API dependencies into the local venv")
    subprocess.check_call(pip + ["install", "-e", str(engine)] + offline)
    subprocess.check_call(pip + ["install", "-r", str(app / "api" / "requirements.txt")] + offline)

    print(f"[installer] done. Everything is local under: {target}")
    api_dir = app / "api"
    start = [str(py), "-m", "uvicorn", "dpu.app:create_app", "--factory",
             "--host", "0.0.0.0", "--port", str(args.port)]
    if args.no_run:
        print("[installer] to start later:")
        print(f"    cd {api_dir}")
        print(f"    {py} -m uvicorn dpu.app:create_app --factory --port {args.port}")
        return

    env = dict(os.environ, DPU_ENVIRONMENT="dev", DPU_DEV_AUTH_ENABLED="true")
    print("")
    print(f"    Open -> http://localhost:{args.port}")
    print("    Sign in with 'Developer sign-in' -> 'Load demo environment'. Ctrl+C to stop.")
    print("")
    subprocess.check_call(start, cwd=str(api_dir), env=env)


PAYLOAD = "%%PAYLOAD%%"

if __name__ == "__main__":
    main()
'''


def main() -> None:
    ensure_frontend_built()
    print("[make] bundling required files...")
    payload = base64.b64encode(build_payload()).decode("ascii")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    OUT_FILE.write_text(BOOTSTRAP.replace("%%PAYLOAD%%", payload), encoding="utf-8")
    size_mb = OUT_FILE.stat().st_size / 1_048_576
    print(f"[make] wrote {OUT_FILE}  ({size_mb:.1f} MB)")
    print("[make] test it:  python", OUT_FILE, "--dir /tmp/dputest --no-run")


if __name__ == "__main__":
    sys.exit(main())
