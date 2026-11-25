@echo off
title VPA Agent and Dashboard Launcher
cd /d "%~dp0"

echo ====================================================
echo     Starting VPA Agent, Watchdog and Web Dashboard...
echo ====================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_all.ps1"

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Startup script exited with error code %ERRORLEVEL%.
    pause
)
