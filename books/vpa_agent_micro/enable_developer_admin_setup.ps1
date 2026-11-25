Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "  SAXON AI / Antigravity Developer Admin Setup      " -ForegroundColor Cyan
Write-Host "====================================================" -ForegroundColor Cyan

# 1. Machine-wide Execution Policy (Permanently allows script execution across all terminals)
try {
    Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope LocalMachine -Force
    Write-Host "[1/4] PowerShell execution policy set to RemoteSigned (Machine-wide)." -ForegroundColor Green
} catch {
    Write-Host "[WARNING] Script execution policy requires Administrator elevation." -ForegroundColor Red
}

# 2. NPM Global Prefix (Ensures npm -g works cleanly in user AppData)
try {
    npm config set prefix "$env:APPDATA\npm"
    Write-Host "[2/4] NPM global installation prefix configured." -ForegroundColor Green
} catch {
    Write-Host "[WARNING] Could not configure npm prefix." -ForegroundColor Red
}

# 3. Add AppData npm binaries to Machine PATH (Makes all global CLI packages available everywhere)
try {
    $sysPath = [Environment]::GetEnvironmentVariable('Path', 'Machine')
    $npmBin = "$env:APPDATA\npm"
    if (-not $sysPath.Contains($npmBin)) {
        $newSysPath = $sysPath + ';' + $npmBin
        [Environment]::SetEnvironmentVariable('Path', $newSysPath, 'Machine')
        Write-Host "[3/4] Added NPM global binaries to System PATH." -ForegroundColor Green
    } else {
        Write-Host "[3/4] System PATH already includes NPM global binaries." -ForegroundColor Green
    }
} catch {
    Write-Host "[WARNING] System PATH update requires Administrator elevation." -ForegroundColor Red
}

# 4. Enable Developer Mode (Allows symlinks & dev tool execution without UAC prompts)
try {
    $reg = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\AppModelUnlock"
    if (-not (Test-Path $reg)) {
        New-Item -Path $reg -Force | Out-Null
    }
    Set-ItemProperty -Path $reg -Name "AllowDevelopmentWithoutDevLicense" -Value 1 -Force
    Write-Host "[4/4] Windows Developer Mode enabled." -ForegroundColor Green
} catch {
    Write-Host "[WARNING] Developer Mode registry update requires Administrator elevation." -ForegroundColor Red
}

Write-Host "====================================================" -ForegroundColor Cyan
Write-Host "[SUCCESS] Developer environment configured permanently!" -ForegroundColor Green
Write-Host "====================================================" -ForegroundColor Cyan
