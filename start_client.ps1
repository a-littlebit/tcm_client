<#
.SYNOPSIS
    Start the tongue-image client (py310, single process: local inference + reverse proxy + static frontend).

.DESCRIPTION
    - Requires the py310 interpreter that already has torch/torchvision (the tongue model lives there).
    - Sets PYTHONPATH so tcm_tongue is importable without being installed as a package.
    - Serves the frontend build when a dist directory is found, otherwise API only.

.PARAMETER Remote
    Inference backend base URL, default http://127.0.0.1:8000.

.PARAMETER Port
    Local port, default 8765.

.PARAMETER WebDir
    Frontend dist directory. Auto-detects tcm/tcm_frontend/dist relative to this script.

.PARAMETER Python
    py310 interpreter path.

.EXAMPLE
    .\start_client.ps1 -Remote http://172.197.200.153:8000

.EXAMPLE
    .\start_client.ps1 -Port 8766 -NoWeb
#>
[CmdletBinding()]
param(
    [string]$Remote = 'http://127.0.0.1:8000',
    [int]$Port = 8765,
    [string]$WebDir = '',
    [string]$Python = 'D:/workspace/env/miniconda3/envs/py310/python.exe',
    [switch]$NoWeb,
    [switch]$Reload
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot
Set-Location $root

function Say  { param([string]$Message) Write-Host "[client] $Message" -ForegroundColor Cyan }
function Halt { param([string]$Message) Write-Host "[client] $Message" -ForegroundColor Red; exit 1 }

if (-not (Test-Path $Python)) {
    Halt "py310 interpreter not found: $Python (use -Python to override)"
}

$env:PYTHONPATH = "$root/src;$root/../tongue/src"
$env:TCM_CLIENT_REMOTE = $Remote
if (-not $env:TCM_TONGUE_DIR) { $env:TCM_TONGUE_DIR = "$root/../tongue/models" }

& $Python -c "import fastapi, httpx, PIL, tcm_tongue; print('deps ok')"
if ($LASTEXITCODE -ne 0) { Halt 'missing dependency: fastapi / httpx / Pillow / tcm_tongue' }

$tongueModels = Join-Path $env:TCM_TONGUE_DIR 'dual_caps.json'
if (-not (Test-Path $tongueModels)) {
    Write-Host "[client] model weights missing under $env:TCM_TONGUE_DIR; /api/v1/capabilities will report unavailable" -ForegroundColor Yellow
}

if (-not $NoWeb) {
    if (-not $WebDir) {
        # 前端与客户端同级：tcm/tcm_backend/client → tcm/tcm_frontend
        $candidate = [System.IO.Path]::GetFullPath((Join-Path $root '../../tcm_frontend/dist'))
        if (Test-Path (Join-Path $candidate 'index.html')) { $WebDir = $candidate }
    }
    if ($WebDir -and (Test-Path (Join-Path $WebDir 'index.html'))) {
        $env:TCM_CLIENT_WEB_DIR = $WebDir
        Say "serving frontend from $WebDir"
    } else {
        Say 'no frontend build found; API only (run: cd tcm_frontend && npm run build)'
    }
}

$busy = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($busy) { Halt "port $Port already in use (PID $($busy[0].OwningProcess))" }

Say "inference backend: $Remote"
$arguments = @('-m', 'tcm_client', '--remote', $Remote, '--port', "$Port")
if ($Reload) { $arguments += '--reload' }
if ($NoWeb) { $arguments += '--no-web' }
& $Python @arguments
