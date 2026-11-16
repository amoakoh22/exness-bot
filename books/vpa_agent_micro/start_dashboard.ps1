# start_dashboard.ps1
# This script starts the SAXON AI Web Dashboard

Write-Host "[SAXON AI] Starting Web Dashboard..." -ForegroundColor Yellow

$BASE_PATH = $PSScriptRoot

# 1. Start Backend (FastAPI)
Write-Host "[BACKEND] Starting Server (Port 8008)..." -ForegroundColor Cyan
Start-Process -FilePath "$BASE_PATH\venv\Scripts\python.exe" -ArgumentList "-m", "uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8008", "--reload" -WorkingDirectory "$BASE_PATH\Web Dashboard"

# 2. Start Frontend (Vite)
Write-Host "[FRONTEND] Starting Dashboard (Port 5173)..." -ForegroundColor Magenta
Start-Process -FilePath "npm.cmd" -ArgumentList "run", "dev" -WorkingDirectory "$BASE_PATH\Web Dashboard\frontend"

Write-Host "----------------------------------------------------"
Write-Host "[OK] Interface is initializing..." -ForegroundColor Green
Write-Host "Dashboard URL: http://localhost:5173" -ForegroundColor Yellow
Write-Host "Backend API: http://localhost:8008/status" -ForegroundColor Cyan
Write-Host "----------------------------------------------------"
Write-Host "Press Ctrl+C in this terminal to stop the agent eventually."
