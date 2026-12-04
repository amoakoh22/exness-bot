param([switch]$DryRun)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:BOOM_ROOT = $root

try {
    # 1. Load Windows DPAPI encrypted vault into Process env (never echoed)
    $vaultLoad = Join-Path $root "vault_load.ps1"
    if (Test-Path $vaultLoad) {
        . $vaultLoad
    }

    # 2. Load optional gitignored .env fallback into Process env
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

    $py = Join-Path $root ".venv\Scripts\python.exe"
    $runner = Join-Path $root "boom_runner.py"

    if ($DryRun) {
        & $py $runner --dry-run
    } else {
        & $py $runner
    }
    $rc = $LASTEXITCODE
} finally {
    foreach ($secVar in @("EXNESS_MT5_PASSWORD", "EXNESS_MT5_LOGIN", "NTFY_TOPIC", "HC_PING_URL")) {
        [Environment]::SetEnvironmentVariable($secVar, $null, "Process")
    }
}
exit $rc
