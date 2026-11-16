param (
    [switch]$Background
)

# VPA Agent Runner Script
# This script ensures the correct environment is loaded and the agent starts with all required config.

$VENV_PATH = "$PSScriptRoot\venv\Scripts\python.exe"
$DOTENV_PATH = "$PSScriptRoot\.env"
$PID_FILE = "$PSScriptRoot\agent.pid"

# 1. Check for Virtual Environment & Auto-Create if missing
if (-not (Test-Path $VENV_PATH)) {
    Write-Host "[INFO] Virtual Environment not found. Auto-healing environment..." -ForegroundColor Yellow
    $SYS_PY = "C:\Program Files\Python311\python.exe"
    if (-not (Test-Path $SYS_PY)) {
        $SYS_PY = "python"
    }
    
    Write-Host "[START] Creating venv using $SYS_PY..." -ForegroundColor Yellow
    & $SYS_PY -m venv "$PSScriptRoot\venv"
    if (Test-Path $VENV_PATH) {
        Write-Host "[START] Installing dependencies into venv..." -ForegroundColor Yellow
        & "$PSScriptRoot\venv\Scripts\pip.exe" install -r "$PSScriptRoot\requirements.txt"
    } else {
        $VENV_PATH = $SYS_PY
    }
}

# 2. Check for .env file
if (-not (Test-Path $DOTENV_PATH)) {
    Write-Host "[WARNING] .env file not found. Copying from .env.example..." -ForegroundColor Yellow
    Copy-Item ".env.example" ".env"
    Write-Host "[SUCCESS] Created .env. Please open it and paste your GOOGLE_API_KEY." -ForegroundColor Green
    notepad .env
    Write-Host "Press any key AFTER you have saved your API key in the .env file..."
    $null = $Host.UI.RawUI.ReadKey("NoEcho,IncludeKeyDown")
}

# 3. Check if GOOGLE_API_KEY is actually set in .env
$env_content = Get-Content $DOTENV_PATH
if ($env_content -match "your_gemini_api_key_here") {
    Write-Host "[ERROR] You haven't updated your GOOGLE_API_KEY in the .env file." -ForegroundColor Red
    notepad .env
    exit
}

# 4. Launch the Watchdog & Agent
# The watchdog (watchdog.py) is the self-healing supervisor. It must run in the background
# to monitor and restart the agent if it hangs, crashes, or goes stale.
$WATCHDOG_PID_FILE = "$PSScriptRoot\watchdog.pid"

# Check if watchdog is already running
$existing_watchdogs = Get-CimInstance Win32_Process -Filter "Name='python.exe' and CommandLine like '%watchdog.py%'"
if ($existing_watchdogs) {
    Write-Host "[INFO] Self-healing watchdog is already running (PID: $($existing_watchdogs[0].ProcessId))" -ForegroundColor Cyan
} else {
    Write-Host "[START] Starting self-healing watchdog in background..." -ForegroundColor Yellow
    $watchdog_proc = Start-Process -FilePath ${VENV_PATH} -ArgumentList "watchdog.py" -WorkingDirectory $PSScriptRoot -RedirectStandardOutput "$PSScriptRoot\watchdog_out.log" -RedirectStandardError "$PSScriptRoot\watchdog_err.log" -WindowStyle Hidden -PassThru
    $watchdog_proc.Id | Out-File ${WATCHDOG_PID_FILE} -Encoding ascii
    Write-Host "[SUCCESS] Watchdog started. PID: $($watchdog_proc.Id)" -ForegroundColor Green
}

$existing_agents = Get-CimInstance Win32_Process -Filter "Name='python.exe' and (CommandLine like '%main_agent.py%' or CommandLine like '%hermes_orchestrator%')"

if ($Background -and $existing_agents) {
    Write-Host "[INFO] The AI Management Committee Orchestrator is already running (PID: $($existing_agents[0].ProcessId))" -ForegroundColor Cyan
}

if ($Background -and -not $existing_agents) {
    Write-Host "[START] Starting The AI Management Committee Orchestrator in Background..." -ForegroundColor Yellow
    $proc = Start-Process -FilePath ${VENV_PATH} -ArgumentList "-m nous_hermes_bridge.hermes_orchestrator" -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru
    $proc.Id | Out-File ${PID_FILE} -Encoding ascii
    Write-Host "[SUCCESS] Orchestrator started in background. PID: $($proc.Id)" -ForegroundColor Green
    Write-Host "Logs are being written to agent.log"
}

if (-not $Background) {
    Write-Host "[START] Starting The AI Management Committee Orchestrator..." -ForegroundColor Yellow
    & ${VENV_PATH} -m nous_hermes_bridge.hermes_orchestrator
}
