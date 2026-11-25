# start_all.ps1
# This script starts the SAXON AI Web Dashboard (backend + frontend) and VPA Agent (daemon + watchdog) cleanly.

$PSScriptRoot = Split-Path -Parent -Path $MyInvocation.MyCommand.Definition

Write-Host "[SYSTEM] Ensuring a clean slate before launching..." -ForegroundColor Yellow

# 1. Stop any conflicting/existing components
if (Test-Path "$PSScriptRoot\stop_all.ps1") {
    & "$PSScriptRoot\stop_all.ps1"
}

# Wait a brief moment for processes to release ports
Start-Sleep -Seconds 2

# 2. Launch VPA Agent & Watchdog
if (Test-Path "$PSScriptRoot\start_agent.ps1") {
    Write-Host "[SYSTEM] Launching VPA Agent and Watchdog..." -ForegroundColor Yellow
    & "$PSScriptRoot\start_agent.ps1" -Background
}

# 3. Launch Backend & Dashboard Server (Port 8008)
Write-Host "[SYSTEM] Launching Dashboard & API Server on Port 8008..." -ForegroundColor Yellow
$VENV_PYTHON = "$PSScriptRoot\venv\Scripts\python.exe"
if (-not (Test-Path $VENV_PYTHON)) {
    $VENV_PYTHON = "C:\Program Files\Python311\python.exe"
    if (-not (Test-Path $VENV_PYTHON)) {
        $VENV_PYTHON = "python"
    }
}

$backend_proc = Start-Process -FilePath $VENV_PYTHON -ArgumentList "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8008" -WorkingDirectory "$PSScriptRoot\Web Dashboard" -WindowStyle Hidden -PassThru

Write-Host "----------------------------------------------------"
Write-Host "[SUCCESS] SAXON VPA Agent & Web Dashboard Online!" -ForegroundColor Green
Write-Host "Dashboard URL: http://localhost:8008" -ForegroundColor Yellow
Write-Host "Backend API:   http://localhost:8008/status" -ForegroundColor Cyan
Write-Host "----------------------------------------------------"
Write-Host "Opening your default browser to the dashboard..." -ForegroundColor Yellow

Start-Sleep -Seconds 3
Start-Process "http://localhost:8008"
