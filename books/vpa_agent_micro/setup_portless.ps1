# setup_portless.ps1
# Automates Windows Hosts file setup and Portless proxy initialization

$hostsPath = "$env:SystemRoot\System32\drivers\etc\hosts"
try {
    $content = Get-Content $hostsPath -Raw
    if ($content -notmatch "vpa-frontend.localhost") {
        Add-Content -Path $hostsPath -Value "`n127.0.0.1 vpa-frontend.localhost" -ErrorAction Stop
        Add-Content -Path $hostsPath -Value "127.0.0.1 vpa-backend.localhost" -ErrorAction Stop
        Write-Host "[SUCCESS] Added vpa-frontend.localhost and vpa-backend.localhost to Windows hosts file!" -ForegroundColor Green
    } else {
        Write-Host "[OK] Windows hosts file already configured for portless domains." -ForegroundColor Cyan
    }
} catch {
    Write-Host "[WARNING] Could not update hosts file directly. Please run PowerShell as Administrator." -ForegroundColor Red
}

# Check portless path
$portlessCmd = "$env:APPDATA\npm\portless.cmd"
if (Test-Path $portlessCmd) {
    Write-Host "[SYSTEM] Starting Portless proxy on port 1355..." -ForegroundColor Yellow
    Start-Process -FilePath $portlessCmd -ArgumentList "proxy", "start", "-p", "1355", "--no-tls" -WindowStyle Hidden
    Write-Host "[SUCCESS] Portless proxy is active!" -ForegroundColor Green
    Write-Host "Frontend URL: http://vpa-frontend.localhost:1355" -ForegroundColor Yellow
    Write-Host "Backend URL:  http://vpa-backend.localhost:1355/status" -ForegroundColor Cyan
} else {
    Write-Host "[ERROR] Portless command not found at $portlessCmd" -ForegroundColor Red
}
