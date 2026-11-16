# Stop VPA Agent Script
# This script stops the background agent process and watchdog supervisor.

$PID_FILE = "$PSScriptRoot\agent.pid"
$WATCHDOG_PID_FILE = "$PSScriptRoot\watchdog.pid"

# 1. Stop the Watchdog first, so it doesn't try to restart the agent while we are stopping it!
if (Test-Path $WATCHDOG_PID_FILE) {
    $WatchdogPID = Get-Content $WATCHDOG_PID_FILE -Raw
    if ($null -ne $WatchdogPID) {
        $WatchdogPID = $WatchdogPID.Trim()
        if ($WatchdogPID -match '^\d+$') {
            Write-Host "[STOP] Stopping watchdog with PID ${WatchdogPID}..." -ForegroundColor Yellow
            try {
                Stop-Process -Id $WatchdogPID -Force -ErrorAction Stop
                Write-Host "[SUCCESS] Watchdog stopped." -ForegroundColor Green
            }
            catch {
                Write-Host "[WARNING] Failed to stop watchdog process ${WatchdogPID}." -ForegroundColor Yellow
            }
        }
    }
    Remove-Item $WATCHDOG_PID_FILE -Force
}

# Fallback: stop any remaining watchdog.py processes using direct CIM filtering
$remaining_watchdogs = Get-CimInstance Win32_Process -Filter "Name='python.exe' and CommandLine like '%watchdog.py%'"
foreach ($w in $remaining_watchdogs) {
    Write-Host "[STOP] Stopping orphan watchdog process (PID: $($w.ProcessId))..." -ForegroundColor Yellow
    Stop-Process -Id $w.ProcessId -Force -ErrorAction SilentlyContinue
}

# 2. Stop the Agent
if (Test-Path $PID_FILE) {
    $AgentPID = Get-Content $PID_FILE -Raw
    if ($null -ne $AgentPID) {
        $AgentPID = $AgentPID.Trim()
        if ($AgentPID -match '^\d+$') {
            Write-Host "[STOP] Stopping agent with PID ${AgentPID}..." -ForegroundColor Yellow
            try {
                Stop-Process -Id $AgentPID -Force -ErrorAction Stop
                Write-Host "[SUCCESS] Agent stopped." -ForegroundColor Green
            }
            catch {
                Write-Host "[WARNING] Failed to stop agent process ${AgentPID}." -ForegroundColor Yellow
            }
        }
    }
    Remove-Item $PID_FILE -Force
}

# Fallback: stop any remaining main_agent.py processes using direct CIM filtering
$remaining_agents = Get-CimInstance Win32_Process -Filter "Name='python.exe' and CommandLine like '%main_agent.py%'"
foreach ($a in $remaining_agents) {
    Write-Host "[STOP] Stopping orphan agent process (PID: $($a.ProcessId))..." -ForegroundColor Yellow
    Stop-Process -Id $a.ProcessId -Force -ErrorAction SilentlyContinue
}
