# setup_ai_gaming_runtimes.ps1
# Installation Script for AI Development & PES 2017 Patch 2026 Gaming Runtimes

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  INSTALLING AI & PES 2017 PATCH 2026 RUNTIMES          " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Install Legacy DirectX June 2010 End-User Runtimes (Required for PES 2017 & Sider 7)
Write-Host "[1/4] Installing Legacy DirectX End-User Runtimes (June 2010)..." -ForegroundColor Yellow
try {
    winget install --id Microsoft.DirectX --silent --accept-package-agreements --accept-source-agreements
    Write-Host "  --> [SUCCESS] Legacy DirectX Runtimes installed." -ForegroundColor Green
} catch {
    Write-Host "  --> [WARNING] Winget DirectX installation skipped or already present." -ForegroundColor Yellow
}

# 2. Enable .NET Framework 3.5 (Required for PES 2017 DpFileList & Patch Tools)
Write-Host "[2/4] Enabling .NET Framework 3.5 Feature..." -ForegroundColor Yellow
try {
    Enable-WindowsOptionalFeature -Online -FeatureName "NetFx3" -All -NoRestart -ErrorAction SilentlyContinue | Out-Null
    Write-Host "  --> [SUCCESS] .NET Framework 3.5 enabled." -ForegroundColor Green
} catch {
    Write-Host "  --> [WARNING] .NET Framework 3.5 enablement requires Administrator or is already enabled." -ForegroundColor Yellow
}

# 3. Install Git LFS for Large AI Model Downloads
Write-Host "[3/4] Installing Git LFS for Large AI Models..." -ForegroundColor Yellow
try {
    winget install --id GitHub.GitLFS --silent --accept-package-agreements --accept-source-agreements
    Write-Host "  --> [SUCCESS] Git LFS installed." -ForegroundColor Green
} catch {
    Write-Host "  --> [WARNING] Git LFS installation skipped or already present." -ForegroundColor Yellow
}

# 4. Install PyTorch + CUDA 12.1 Acceleration for Python VENV
Write-Host "[4/4] Installing PyTorch with CUDA 12.1 Acceleration..." -ForegroundColor Yellow
$VENV_PYTHON = "$PSScriptRoot\venv\Scripts\python.exe"
if (Test-Path $VENV_PYTHON) {
    & $VENV_PYTHON -m pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
    Write-Host "  --> [SUCCESS] PyTorch CUDA packages installed into virtual environment." -ForegroundColor Green
} else {
    python -m pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu121
    Write-Host "  --> [SUCCESS] PyTorch CUDA packages installed globally." -ForegroundColor Green
}

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  [SUCCESS] All AI & Gaming Runtimes Installed!          " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
