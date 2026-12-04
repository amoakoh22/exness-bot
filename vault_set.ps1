# Interactive setup for the Exness Bot (Boom) Windows DPAPI encrypted vault.
# All sensitive fields are encrypted per-Windows-user via DPAPI (SecureString) and stored OUTSIDE git at:
#   $env:USERPROFILE\.agents-secrets\exness_vault.clixml
$ErrorActionPreference = "Stop"

$vaultDir = Join-Path $env:USERPROFILE ".agents-secrets"
$vaultPath = Join-Path $vaultDir "exness_vault.clixml"
New-Item -ItemType Directory -Force -Path $vaultDir | Out-Null

$owner = "$($env:USERDOMAIN)\$($env:USERNAME)"
icacls $vaultDir /inheritance:r /grant:r "${owner}:(OI)(CI)(F)" "NT AUTHORITY\SYSTEM:(OI)(CI)(F)" "BUILTIN\Administrators:(OI)(CI)(F)" | Out-Null

Write-Host "=== Exness Bot (Boom) Encrypted Vault Setup ===" -ForegroundColor Cyan
Write-Host "Vault location: $vaultPath (Windows DPAPI encrypted; never stored in git)"

$loginSec = Read-Host "EXNESS_MT5_LOGIN (hidden)" -AsSecureString
$passwordSec = Read-Host "EXNESS_MT5_PASSWORD (hidden)" -AsSecureString

$server = Read-Host "EXNESS_MT5_SERVER [default: Exness-MT5Real30]"
if (-not $server) { $server = "Exness-MT5Real30" }
$serverSec = ConvertTo-SecureString $server -AsPlainText -Force

$termPath = Read-Host "EXNESS_MT5_TERMINAL_PATH [default: C:\Program Files\MetaTrader 5\terminal64.exe]"
if (-not $termPath) { $termPath = "C:\Program Files\MetaTrader 5\terminal64.exe" }

$portable = Read-Host "EXNESS_MT5_PORTABLE (0 or 1) [default: 0]"
if (-not $portable) { $portable = "0" }

$ntfySec = Read-Host "NTFY_TOPIC (hidden, optional - press Enter to skip)" -AsSecureString
$hcSec = Read-Host "HC_PING_URL (hidden, optional - press Enter to skip)" -AsSecureString

$vaultObj = [PSCustomObject]@{
    EXNESS_MT5_LOGIN_SEC     = $loginSec
    EXNESS_MT5_PASSWORD_SEC  = $passwordSec
    EXNESS_MT5_SERVER_SEC    = $serverSec
    EXNESS_MT5_TERMINAL_PATH = $termPath
    EXNESS_MT5_PORTABLE      = $portable
    NTFY_TOPIC_SEC           = $ntfySec
    HC_PING_URL_SEC          = $hcSec
}

$vaultObj | Export-Clixml -Path $vaultPath
icacls $vaultPath /inheritance:r /grant:r "${owner}:(F)" "NT AUTHORITY\SYSTEM:(F)" "BUILTIN\Administrators:(F)" | Out-Null
Write-Host "Saved DPAPI-encrypted vault with restricted NTFS ACLs to $vaultPath" -ForegroundColor Green
