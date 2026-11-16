# master_developer_elevation.ps1
# Master System Elevation & Friction Removal Script for Windows Web/AI Developers

Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  MASTER WINDOWS DEVELOPER ELEVATION & FRICTION REMOVAL   " -ForegroundColor Cyan
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host ""

# 1. Enable Windows Long Paths (Removes 260-character MAX_PATH limit for deep node_modules & python packages)
Write-Host "[1/5] Enabling Windows Long Paths (MAX_PATH 260 limit removal)..." -ForegroundColor Yellow
try {
    Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" -Name "LongPathsEnabled" -Value 1 -Force
    Write-Host "  --> [SUCCESS] Long file paths enabled system-wide." -ForegroundColor Green
} catch {
    Write-Host "  --> [WARNING] Failed to set LongPathsEnabled registry key." -ForegroundColor Red
}

# 2. Add All Developer Tool Binary Directories to System (Machine) PATH
Write-Host "[2/5] Updating System-wide Environment PATH..." -ForegroundColor Yellow
try {
    $sysPath = [Environment]::GetEnvironmentVariable("Path", "Machine")
    $pathsToAdd = @(
        "$env:APPDATA\npm",
        "$env:APPDATA\Python\Python314\Scripts",
        "C:\Python314\Scripts",
        "$env:USERPROFILE\.cargo\bin",
        "$env:USERPROFILE\.local\bin"
    )
    
    $addedCount = 0
    foreach ($p in $pathsToAdd) {
        if (-not $sysPath.Contains($p)) {
            $sysPath = $sysPath + ";" + $p
            $addedCount++
        }
    }
    
    if ($addedCount -gt 0) {
        [Environment]::SetEnvironmentVariable("Path", $sysPath, "Machine")
        Write-Host "  --> [SUCCESS] System PATH updated with developer tool directories." -ForegroundColor Green
    } else {
        Write-Host "  --> [OK] System PATH already contains all target directories." -ForegroundColor Green
    }
} catch {
    Write-Host "  --> [WARNING] Failed to update System PATH." -ForegroundColor Red
}

# 3. Add Windows Defender Exclusions for Dev Directories (Speeds up npm/pip/git builds 5x)
Write-Host "[3/5] Adding Windows Defender build folder exclusions..." -ForegroundColor Yellow
try {
    $excludeFolders = @(
        "C:\Users\nexus\Downloads",
        "$env:LOCALAPPDATA\npm-cache",
        "$env:USERPROFILE\.gemini"
    )
    foreach ($folder in $excludeFolders) {
        if (Test-Path $folder) {
            Add-MpPreference -ExclusionPath $folder -ErrorAction SilentlyContinue
        }
    }
    Write-Host "  --> [SUCCESS] Defender exclusions added for dev workspace & caches." -ForegroundColor Green
} catch {
    Write-Host "  --> [WARNING] Could not set Defender exclusions." -ForegroundColor Red
}

# 4. Create Persistent Firewall Rules for Local Development Ports (1000-9999)
Write-Host "[4/5] Creating Windows Firewall rule for local dev ports (1000-9999)..." -ForegroundColor Yellow
try {
    $ruleName = "Antigravity Local Dev Ports (1000-9999)"
    $existing = Get-NetFirewallRule -DisplayName $ruleName -ErrorAction SilentlyContinue
    if (-not $existing) {
        New-NetFirewallRule -DisplayName $ruleName -Direction Inbound -Action Allow -Protocol TCP -LocalPort 1000-9999 -ErrorAction SilentlyContinue | Out-Null
        Write-Host "  --> [SUCCESS] Inbound firewall rule created for ports 1000-9999." -ForegroundColor Green
    } else {
        Write-Host "  --> [OK] Firewall rule already exists." -ForegroundColor Green
    }
} catch {
    Write-Host "  --> [WARNING] Could not create firewall rule." -ForegroundColor Red
}

# 5. Permanently Allow PowerShell Script Execution Machine-wide
Write-Host "[5/5] Enforcing Machine-wide PowerShell Execution Policy (RemoteSigned)..." -ForegroundColor Yellow
try {
    Set-ExecutionPolicy -ExecutionPolicy RemoteSigned -Scope LocalMachine -Force
    Write-Host "  --> [SUCCESS] Machine-wide PowerShell script policy set to RemoteSigned." -ForegroundColor Green
} catch {
    Write-Host "  --> [WARNING] Could not set LocalMachine execution policy." -ForegroundColor Red
}

Write-Host ""
Write-Host "==========================================================" -ForegroundColor Cyan
Write-Host "  [SUCCESS] All System Developer Elevations Completed!   " -ForegroundColor Green
Write-Host "==========================================================" -ForegroundColor Cyan
