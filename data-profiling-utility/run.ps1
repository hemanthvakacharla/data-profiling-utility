# Windows launcher (PowerShell): builds the UI and serves the whole Data Profiling
# Utility (API + built React app) as a SINGLE process on http://localhost:8000.
# No separate dev server, no proxy, no second terminal.
#
# Run from a PowerShell prompt:
#     powershell -ExecutionPolicy Bypass -File .\run.ps1
# (or, if your policy already allows local scripts:  .\run.ps1)

$ErrorActionPreference = "Stop"
$Root   = Split-Path -Parent $MyInvocation.MyCommand.Path
$Api    = Join-Path $Root "api"
$Web    = Join-Path $Root "web"
$Engine = Join-Path $Root "..\standalone-phi-pii-profiler"
$Port   = if ($env:PORT) { $env:PORT } else { "8000" }
$Py     = Join-Path $Api ".venv\Scripts\python.exe"

Write-Host "==> [1/3] Backend deps"
if (-not (Test-Path (Join-Path $Api ".venv"))) { python -m venv (Join-Path $Api ".venv") }
& $Py -m pip install --upgrade pip
& $Py -m pip install -r (Join-Path $Api "requirements-dev.txt")
& $Py -m pip install -e $Engine

Write-Host "==> [2/3] Building the frontend (this can take a minute the first time)"
Push-Location $Web
if (-not (Test-Path "node_modules")) { npm install }
npm run build
Pop-Location
if (-not (Test-Path (Join-Path $Web "dist\index.html"))) {
    throw "frontend build did not produce web\dist\index.html"
}

Write-Host "==> [3/3] Starting the Data Profiling Utility"
if (-not $env:DPU_ENVIRONMENT)      { $env:DPU_ENVIRONMENT = "dev" }
if (-not $env:DPU_DEV_AUTH_ENABLED) { $env:DPU_DEV_AUTH_ENABLED = "true" }
Write-Host ""
Write-Host "    Open  ->  http://localhost:$Port"
Write-Host "    Sign in with the 'Developer sign-in' button (no Entra tenant needed in dev)."
Write-Host "    Press Ctrl+C to stop."
Write-Host ""
Push-Location $Api
& $Py -m uvicorn dpu.app:create_app --factory --host 0.0.0.0 --port $Port
Pop-Location
