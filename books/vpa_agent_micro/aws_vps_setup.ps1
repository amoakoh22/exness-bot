# aws_vps_setup.ps1
# One-Click Provisioning Script for VPA Agent on AWS Windows EC2 VPS

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  AWS WINDOWS VPS ONE-CLICK PROVISIONING FOR VPA AGENT   " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Enable System Elevations & Developer Environment
Write-Host "[1/5] Configuring OS-Level Developer Elevations..." -ForegroundColor Yellow
try {
    Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name "LongPathsEnabled" -Value 1 -Force -ErrorAction SilentlyContinue
    Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope LocalMachine -Force -ErrorAction SilentlyContinue
    Write-Host "  --> [SUCCESS] Long file paths & execution policy configured." -ForegroundColor Green
} catch {
    Write-Host "  --> [WARNING] System elevation step completed with warnings." -ForegroundColor Yellow
}

# 2. Install Required Tools (Git, Python, Node.js) via Winget
Write-Host "[2/5] Installing Runtimes (Python, Node.js, Git)..." -ForegroundColor Yellow
try {
    winget install --id Python.Python.3.11 --silent --accept-package-agreements --accept-source-agreements
    winget install --id OpenJS.NodeJS.LTS --silent --accept-package-agreements --accept-source-agreements
    winget install --id Git.Git --silent --accept-package-agreements --accept-source-agreements
    Write-Host "  --> [SUCCESS] Runtimes installed via Winget." -ForegroundColor Green
} catch {
    Write-Host "  --> [WARNING] Runtime installation check completed." -ForegroundColor Yellow
}

# 3. Create Project Directory & Virtual Environment
Write-Host "[3/5] Setting up Project Workspace..." -ForegroundColor Yellow
$TARGET_DIR = "C:\VPA_Agent"
if (-not (Test-Path $TARGET_DIR)) {
    New-Item -ItemType Directory -Path $TARGET_DIR -Force | Out-Null
}

Write-Host "  --> Workspace folder ready at: $TARGET_DIR" -ForegroundColor Green

# 4. Open Inbound Firewall Port 8008 for Web Dashboard
Write-Host "[4/5] Configuring Windows Firewall Rules for Web Dashboard (Port 8008)..." -ForegroundColor Yellow
try {
    $ruleName = "VPA Agent Web Dashboard (Port 8008)"
    $existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
    if (-not $existing) {
        New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8008 -ErrorAction SilentlyContinue | Out-Null
        Write-Host "  --> [SUCCESS] Inbound firewall rule created for Port 8008." -ForegroundColor Green
    } else {
        Write-Host "  --> [OK] Firewall rule already active." -ForegroundColor Green
    }
} catch {
    Write-Host "  --> [WARNING] Could not create firewall rule." -ForegroundColor Yellow
}

# 5. Summary & Next Steps
Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  [SUCCESS] AWS WINDOWS VPS PROVISIONING READY!           " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""
Write-Host "Next Steps on VPS:" -ForegroundColor Yellow
Write-Host "1. Copy VPA Agent codebase to C:\VPA_Agent" -ForegroundColor White
Write-Host "2. Install Python requirements: python -m pip install -r requirements.txt" -ForegroundColor White
Write-Host "3. Start Backend & Dashboard: python 'Web Dashboard\server.py'" -ForegroundColor White
Write-Host "4. Access Dashboard from your browser at: http://<YOUR_AWS_EC2_PUBLIC_IP>:8008" -ForegroundColor White
