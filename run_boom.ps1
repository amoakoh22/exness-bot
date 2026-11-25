param([switch]$DryRun)
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$env:BOOM_ROOT = $root
$py = Join-Path $root ".venv\Scripts\python.exe"
$runner = Join-Path $root "boom_runner.py"

if ($DryRun) {
    & $py $runner --dry-run
} else {
    & $py $runner
}
exit $LASTEXITCODE
