# Interactive one-time setup for the Exness Bot (Boom) Windows DPAPI encrypted vault.
# Secrets are encrypted per-Windows-user via DPAPI and stored OUTSIDE the git repo at:
#   $env:USERPROFILE\.agents-secrets\exness_vault.clixml
$ErrorActionPreference = "Stop"

$vaultDir = Join-Path $env:USERPROFILE ".agents-secrets"
$vaultPath = Join-Path $vaultDir "exness_vault.clixml"
New-Item -ItemType Directory -Force -Path $vaultDir | Out-Null

Write-Host "=== Exness Bot (Boom) Encrypted Vault Setup ===" -ForegroundColor Cyan
Write-Host "Vault location: $vaultPath (Windows DPAPI encrypted; never stored in git)"

$login = Read-Host "EXNESS_MT5_LOGIN [default: 223914937]"
if (-not $login) { $login = "223914937" }

$passwordSec = Read-Host "EXNESS_MT5_PASSWORD (hidden)" -AsSecureString

$server = Read-Host "EXNESS_MT5_SERVER [default: Exness-MT5Real30]"
if (-not $server) { $server = "Exness-MT5Real30" }

$termPath = Read-Host "EXNESS_MT5_TERMINAL_PATH [default: C:\Program Files\MetaTrader 5\terminal64.exe]"
if (-not $termPath) { $termPath = "C:\Program Files\MetaTrader 5\terminal64.exe" }

$portable = Read-Host "EXNESS_MT5_PORTABLE (0 or 1) [default: 0]"
if (-not $portable) { $portable = "0" }

$ntfy = Read-Host "NTFY_TOPIC (optional, press Enter to skip)"
$hc = Read-Host "HC_PING_URL (optional healthchecks.io URL, press Enter to skip)"

$vaultObj = [PSCustomObject]@{
    EXNESS_MT5_LOGIN         = $login
    EXNESS_MT5_PASSWORD_SEC  = $passwordSec
    EXNESS_MT5_SERVER        = $server
    EXNESS_MT5_TERMINAL_PATH = $termPath
    EXNESS_MT5_PORTABLE      = $portable
    NTFY_TOPIC               = $ntfy
    HC_PING_URL              = $hc
}

$vaultObj | Export-Clixml -Path $vaultPath
Write-Host "Saved encrypted vault to $vaultPath" -ForegroundColor Green
