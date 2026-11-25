$ErrorActionPreference = "SilentlyContinue"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$mt5Exe = if ($env:EXNESS_MT5_TERMINAL_PATH -and (Test-Path $env:EXNESS_MT5_TERMINAL_PATH)) {
    $env:EXNESS_MT5_TERMINAL_PATH
} elseif (Test-Path "C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe") {
    "C:\Program Files\MetaTrader 5 EXNESS\terminal64.exe"
} else {
    "C:\Program Files\MetaTrader 5\terminal64.exe"
}

$logFile = Join-Path $root "logs\watchdog.log"
New-Item -ItemType Directory -Force -Path (Split-Path $logFile) | Out-Null
$ts = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")

# 1. Ensure MetaTrader 5 desktop is running
$mt5Proc = Get-Process -Name "terminal64" -ErrorAction SilentlyContinue
if (-not $mt5Proc -and (Test-Path $mt5Exe)) {
    Start-Process -FilePath $mt5Exe
    Add-Content -Path $logFile -Value "[$ts] WATCHDOG: terminal64.exe was not running; started $mt5Exe"
    if ($env:NTFY_TOPIC) {
        Invoke-RestMethod -Method Post -Uri "https://ntfy.sh/$($env:NTFY_TOPIC)" -Headers @{Title="Exness Bot Watchdog"} -Body "MT5 terminal64 was down and has been restarted." | Out-Null
    }
}

# 2. Optional external dead-man switch (healthchecks.io)
if ($env:HC_PING_URL) {
    try {
        Invoke-WebRequest -Uri $env:HC_PING_URL -UseBasicParsing -TimeoutSec 10 | Out-Null
    } catch {
        Add-Content -Path $logFile -Value "[$ts] WATCHDOG_WARN: HC_PING_URL failed: $($_.Exception.Message)"
    }
}
