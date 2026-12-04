param([switch]$SkipPassword)

# Loads the Windows DPAPI encrypted vault into Process-level environment variables (never echoed).
function Unprotect-VaultSecureString {
    param([System.Security.SecureString]$SecureValue)
    if ($null -eq $SecureValue -or $SecureValue.Length -eq 0) {
        return ""
    }
    $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($SecureValue)
    try {
        return [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
    } finally {
        [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
    }
}

$vaultPath = Join-Path $env:USERPROFILE ".agents-secrets\exness_vault.clixml"
if (Test-Path $vaultPath) {
    $v = Import-Clixml -Path $vaultPath

    if ($v.EXNESS_MT5_LOGIN_SEC) {
        $val = Unprotect-VaultSecureString $v.EXNESS_MT5_LOGIN_SEC
        if ($val) { $env:EXNESS_MT5_LOGIN = $val }
    } elseif ($v.EXNESS_MT5_LOGIN) {
        $env:EXNESS_MT5_LOGIN = $v.EXNESS_MT5_LOGIN
    }

    if ($v.EXNESS_MT5_SERVER_SEC) {
        $val = Unprotect-VaultSecureString $v.EXNESS_MT5_SERVER_SEC
        if ($val) { $env:EXNESS_MT5_SERVER = $val }
    } elseif ($v.EXNESS_MT5_SERVER) {
        $env:EXNESS_MT5_SERVER = $v.EXNESS_MT5_SERVER
    }

    if ($v.EXNESS_MT5_TERMINAL_PATH) { $env:EXNESS_MT5_TERMINAL_PATH = $v.EXNESS_MT5_TERMINAL_PATH }
    if ($v.EXNESS_MT5_PORTABLE)      { $env:EXNESS_MT5_PORTABLE = $v.EXNESS_MT5_PORTABLE }

    if ($v.NTFY_TOPIC_SEC) {
        $val = Unprotect-VaultSecureString $v.NTFY_TOPIC_SEC
        if ($val) { $env:NTFY_TOPIC = $val }
    } elseif ($v.NTFY_TOPIC) {
        $env:NTFY_TOPIC = $v.NTFY_TOPIC
    }

    if ($v.HC_PING_URL_SEC) {
        $val = Unprotect-VaultSecureString $v.HC_PING_URL_SEC
        if ($val) { $env:HC_PING_URL = $val }
    } elseif ($v.HC_PING_URL) {
        $env:HC_PING_URL = $v.HC_PING_URL
    }

    if (-not $SkipPassword -and $v.EXNESS_MT5_PASSWORD_SEC) {
        $val = Unprotect-VaultSecureString $v.EXNESS_MT5_PASSWORD_SEC
        if ($val) { $env:EXNESS_MT5_PASSWORD = $val }
    }
}
