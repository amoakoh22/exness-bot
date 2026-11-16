@echo off
title Stop VPA Agent
cd /d "%~dp0"

echo ====================================================
echo             Stopping VPA Agent...
echo ====================================================
echo.

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_agent.ps1"

if %ERRORLEVEL% NEQ 0 (
    echo.
    echo [ERROR] Stop script exited with error code %ERRORLEVEL%.
)
echo.
pause
