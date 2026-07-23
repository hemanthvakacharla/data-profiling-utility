# Data Profiling Utility

Enterprise web app to connect to Microsoft SQL Server / Fabric with **Microsoft Entra ID MFA**, discover databases/schemas/objects, and run **PHI/PII + data-quality profiling** — with all operations logged through **LamLog**. Includes a zero-infrastructure **demo mode**.

This repo contains two projects:

| Folder | What it is |
|---|---|
| [`data-profiling-utility/`](data-profiling-utility/) | The web app — FastAPI backend (`api/`) + React/Vite frontend (`web/`), LamLog, Entra MFA, connection/discovery, profiling run + results dashboard |
| [`standalone-phi-pii-profiler/`](standalone-phi-pii-profiler/) | The rule-based PHI/PII detection **engine** (reused by the app as a dependency) |
| [`documentation/`](documentation/) | Analysis + design docs |

The app depends on the engine as a **sibling folder**, so keep them together.

## Run it (one command, no SQL Server needed)

**macOS / Linux:**
```bash
cd data-profiling-utility
./run.sh
```

**Windows (PowerShell):**
```powershell
cd data-profiling-utility
powershell -ExecutionPolicy Bypass -File .\run.ps1
```

Open http://localhost:8000 → **Developer sign-in** → **Load demo environment** → pick a database → select a table → **Configure Profiling → Run**. You'll see live PHI/PII findings on synthetic data. Prereqs: **Python 3.11+**, **Node 18+** (on Windows, the “Add to PATH” installers for both).

The app code is cross-platform; only the launcher differs (`run.sh` vs `run.ps1`). Demo mode needs no SQL Server or ODBC driver on any OS.

## Set up on a new system (after cloning)

```bash
git clone <your-remote-url> data-profiling-utility-repo
cd data-profiling-utility-repo/data-profiling-utility
./run.sh                                              # macOS / Linux
# Windows (PowerShell):
#   powershell -ExecutionPolicy Bypass -File .\run.ps1
```

The launcher handles everything (Python venv + pip, `npm install`, frontend build) and serves the app on :8000. For real SQL Server / Entra instead of demo mode, install **Microsoft ODBC Driver 18 for SQL Server** (Windows: the MSI from Microsoft; macOS/Linux: Homebrew/apt) and set the `DPU_ENTRA_*` vars — see [`data-profiling-utility/README.md`](data-profiling-utility/README.md) and `api/.env.example`. **Demo mode needs neither**, on any OS.

## Tests

```bash
cd data-profiling-utility/api && source .venv/bin/activate && python -m pytest -q   # 48 tests
cd standalone-phi-pii-profiler && source .venv/bin/activate && python -m pytest -q  # 288 tests
cd data-profiling-utility/web && npm run build && npm run lint
```
