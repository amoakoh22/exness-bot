$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

# 1. Verify GitHub CLI auth (needs repo + project scopes)
gh auth status

# 2. Configure remote and push main
$repo = "Catalpa-Automations/exness-bot"
if (-not (git remote | Select-String -Quiet "^origin$")) {
    git remote add origin "https://github.com/$repo.git"
}
git fetch origin main 2>$null
if ($LASTEXITCODE -eq 0) {
    git push -u origin main
} else {
    git push -u origin main
}

# 3. Create or list GitHub Project board for issues
Write-Host "Checking GitHub Projects for Catalpa-Automations..."
gh project list --owner Catalpa-Automations
Write-Host "If no project exists yet for exness-bot, create one with:"
Write-Host "  gh project create --owner Catalpa-Automations --title `"Exness Bot (Boom)`""
Write-Host "Then link existing issues with: gh issue list -R $repo"
