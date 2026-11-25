# Run this script once in an ELEVATED (Run as Administrator) PowerShell window
# to apply Windows-level always-on hardening that requires Administrator rights.
$ErrorActionPreference = "Stop"

Write-Host "1. Disabling hibernation and ensuring AC never sleeps..."
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0
powercfg /change monitor-timeout-ac 10
powercfg /h off

Write-Host "2. Configuring Windows Update: no auto-restart while user is logged on..."
$auPath = "HKLM:\SOFTWARE\Policies\Microsoft\Windows\WindowsUpdate\AU"
New-Item -Path $auPath -Force | Out-Null
Set-ItemProperty -Path $auPath -Name "NoAutoRebootWithLoggedOnUsers" -Type DWord -Value 1
Set-ItemProperty -Path $auPath -Name "AUOptions" -Type DWord -Value 3

Write-Host "3. Checking Antigravity CLI Remote Control..."
if (Get-Command agy -ErrorAction SilentlyContinue) {
    Write-Host "   agy CLI found. Registering Remote Control daemon at boot..."
    agy remote-control start --name samuel-pc
    agy remote-control status
} else {
    Write-Host "   agy CLI not found in PATH; install from https://antigravity.google/cli/install.ps1 if you want phone Remote Control."
}

Write-Host "Done! Remaining manual checks: BIOS 'Restore on AC Power Loss = Power On' and optional Sysinternals Autologon."
