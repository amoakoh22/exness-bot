$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

function Protect-LogLine {
    param([string]$Message)
    $out = $Message
    foreach ($sec in @($env:NTFY_TOPIC, $env:HC_PING_URL, $env:EXNESS_MT5_PASSWORD)) {
        if ($sec -and $sec.Trim().Length -ge 4) {
            $out = $out.Replace($sec.Trim(), "[REDACTED]")
            $esc = [Uri]::EscapeDataString($sec.Trim())
            if ($esc -ne $sec.Trim()) { $out = $out.Replace($esc, "[REDACTED]") }
        }
    }
    $out = [regex]::Replace($out, "https?://(?:ntfy\.sh|hc-ping\.com)/\S+", "[REDACTED_URL]", "IgnoreCase")
    $out = [regex]::Replace($out, "[A-Za-z]:\\Users\\[^\\\s`"']+", "<USER_HOME>")
    return $out
}

try {
    # 1. Load DPAPI vault (without decrypting MT5 password) + optional .env fallback
    $vaultLoad = Join-Path $root "vault_load.ps1"
    if (Test-Path $vaultLoad) {
        . $vaultLoad -SkipPassword
    }

    $envFile = Join-Path $root ".env"
    if (Test-Path $envFile) {
        Get-Content $envFile | ForEach-Object {
            $line = $_.Trim()
            if ($line -and -not $line.StartsWith("#") -and $line.Contains("=")) {
                $parts = $line.Split("=", 2)
                $k = $parts[0].Trim()
                $v = $parts[1].Trim().Trim('"').Trim("'")
                if ($k -and $v -and -not [Environment]::GetEnvironmentVariable($k)) {
                    [Environment]::SetEnvironmentVariable($k, $v, "Process")
                }
            }
        }
    }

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

    # 2. Path-isolated check: only monitor/restart the specific Exness terminal64.exe binary
    #    so we NEVER interfere with Blue Guardian or other MT5 instances.
    $exnessRunning = Get-CimInstance Win32_Process -Filter "Name='terminal64.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.ExecutablePath -and ($_.ExecutablePath.ToLower() -eq $mt5Exe.ToLower()) }

    if (-not $exnessRunning -and (Test-Path $mt5Exe)) {
        $argList = if ($env:EXNESS_MT5_PORTABLE -eq "1") { @("/portable") } else { @() }
        if ($argList.Count -gt 0) {
            Start-Process -FilePath $mt5Exe -ArgumentList $argList
        } else {
            Start-Process -FilePath $mt5Exe
        }
        Add-Content -Path $logFile -Value (Protect-LogLine "[$ts] WATCHDOG: Exness MT5 ($mt5Exe) was not running; restarted.")
        if ($env:NTFY_TOPIC) {
            $safeTopic = [Uri]::EscapeDataString($env:NTFY_TOPIC.Trim())
            try {
                Invoke-RestMethod -Method Post -Uri "https://ntfy.sh/$safeTopic" -Headers @{Title="Exness Bot Watchdog"} -Body "Exness MT5 was down and has been restarted." -TimeoutSec 10 | Out-Null
            } catch {
                Add-Content -Path $logFile -Value (Protect-LogLine "[$ts] WATCHDOG_WARN: NTFY failed: $($_.Exception.Message)")
            }
        }
    }

    # 3. Optional external dead-man switch (healthchecks.io)
    if ($env:HC_PING_URL -and $env:HC_PING_URL -match "^https://") {
        try {
            Invoke-WebRequest -Uri $env:HC_PING_URL -UseBasicParsing -TimeoutSec 10 | Out-Null
        } catch {
            Add-Content -Path $logFile -Value (Protect-LogLine "[$ts] WATCHDOG_WARN: HC_PING_URL failed: $($_.Exception.Message)")
        }
    }
} finally {
    foreach ($secVar in @("EXNESS_MT5_PASSWORD", "EXNESS_MT5_LOGIN", "NTFY_TOPIC", "HC_PING_URL")) {
        [Environment]::SetEnvironmentVariable($secVar, $null, "Process")
    }
}
