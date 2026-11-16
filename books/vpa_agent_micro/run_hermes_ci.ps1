# Production CI/CD Automation Runner for Nous Hermes Agent & Poe Memory Syndicate
# Runs a 5-stage non-mock verification pipeline via ci_test_runner.py.

$ErrorActionPreference = "Stop"

$PYTHON_EXE = "venv\Scripts\python.exe"
if (-not (Test-Path $PYTHON_EXE)) {
    $PYTHON_EXE = "python"
}

& $PYTHON_EXE nous_hermes_bridge/ci_test_runner.py
if ($LASTEXITCODE -ne 0) {
    Write-Error "❌ CI/CD Pipeline Failed with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}
