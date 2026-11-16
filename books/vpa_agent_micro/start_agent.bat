@echo off
title VPA Agent Launcher
cd /d "%~dp0"

echo ====================================================
echo           Starting SAXON VPA Agent...
echo ====================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_agent.ps1"

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Agent failed to start or exited with error code %ERRORLEVEL%.
    pause
)
