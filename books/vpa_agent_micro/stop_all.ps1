# stop_all.ps1
# This script stops the agent, watchdog, FastAPI backend, and Vite frontend.

$PSScriptRoot = Split-Path -Parent -Path $MyInvocation.MyCommand.Definition

# 1. Stop VPA Agent and Watchdog
if (Test-Path "$PSScriptRoot\stop_agent.ps1") {
    Write-Host "[SYSTEM] Stopping Agent and Watchdog..." -ForegroundColor Yellow
    & "$PSScriptRoot\stop_agent.ps1"
}

# 2. Stop FastAPI backend (port 8008)
Write-Host "[SYSTEM] Checking for FastAPI backend on port 8008..." -ForegroundColor Yellow
$port_8008 = Get-NetTCPConnection -LocalPort 8008 -ErrorAction SilentlyContinue | Where-Object { $_.OwningProcess -gt 4 }
if ($port_8008) {
    foreach ($conn in $port_8008) {
        Write-Host "[STOP] Stopping backend process (PID: $($conn.OwningProcess))..." -ForegroundColor Yellow
        Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}
# Fallback command line search for uvicorn
$uvicorns = Get-CimInstance Win32_Process -Filter "Name='python.exe' and CommandLine like '%uvicorn%'"
foreach ($u in $uvicorns) {
    Write-Host "[STOP] Stopping uvicorn process (PID: $($u.ProcessId))..." -ForegroundColor Yellow
    Stop-Process -Id $u.ProcessId -Force -ErrorAction SilentlyContinue
}

# 3. Stop Vite frontend (port 5173)
Write-Host "[SYSTEM] Checking for Vite frontend on port 5173..." -ForegroundColor Yellow
$port_5173 = Get-NetTCPConnection -LocalPort 5173 -ErrorAction SilentlyContinue
if ($port_5173) {
    foreach ($conn in $port_5173) {
        Write-Host "[STOP] Stopping frontend process (PID: $($conn.OwningProcess))..." -ForegroundColor Yellow
        Stop-Process -Id $conn.OwningProcess -Force -ErrorAction SilentlyContinue
    }
}
# Fallback command line search for node/vite
$nodes = Get-CimInstance Win32_Process -Filter "Name='node.exe' and CommandLine like '%vite%'"
foreach ($n in $nodes) {
    Write-Host "[STOP] Stopping node/vite process (PID: $($n.ProcessId))..." -ForegroundColor Yellow
    Stop-Process -Id $n.ProcessId -Force -ErrorAction SilentlyContinue
}

Write-Host "[SUCCESS] All SAXON AI components stopped." -ForegroundColor Green
