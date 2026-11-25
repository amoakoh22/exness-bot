# Loads the Windows DPAPI encrypted vault into Process-level environment variables (never echoed).
$vaultPath = Join-Path $env:USERPROFILE ".agents-secrets\exness_vault.clixml"
if (Test-Path $vaultPath) {
    $v = Import-Clixml -Path $vaultPath
    if ($v.EXNESS_MT5_LOGIN)         { $env:EXNESS_MT5_LOGIN = $v.EXNESS_MT5_LOGIN }
    if ($v.EXNESS_MT5_SERVER)        { $env:EXNESS_MT5_SERVER = $v.EXNESS_MT5_SERVER }
    if ($v.EXNESS_MT5_TERMINAL_PATH) { $env:EXNESS_MT5_TERMINAL_PATH = $v.EXNESS_MT5_TERMINAL_PATH }
    if ($v.EXNESS_MT5_PORTABLE)      { $env:EXNESS_MT5_PORTABLE = $v.EXNESS_MT5_PORTABLE }
    if ($v.NTFY_TOPIC)               { $env:NTFY_TOPIC = $v.NTFY_TOPIC }
    if ($v.HC_PING_URL)              { $env:HC_PING_URL = $v.HC_PING_URL }
    if ($v.EXNESS_MT5_PASSWORD_SEC) {
        $bstr = [System.Runtime.InteropServices.Marshal]::SecureStringToBSTR($v.EXNESS_MT5_PASSWORD_SEC)
        try {
            $env:EXNESS_MT5_PASSWORD = [System.Runtime.InteropServices.Marshal]::PtrToStringAuto($bstr)
        } finally {
            [System.Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
        }
    }
}
