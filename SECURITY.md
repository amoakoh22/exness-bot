# Security Policy

## Scope

This security policy covers the following repositories maintained by Catalpa Automations:

- `Catalpa-Automations/exness-bot` (private trading bot, risk engine, research, and dashboard builder)
- `Catalpa-Automations/boom-terminal` (public read-only GitHub Pages telemetry dashboard)

## Reporting a Vulnerability

**Do not open a public GitHub issue** for security vulnerabilities, exposed credentials, live account details, or DOM/XSS issues.

Instead, please report privately via:

1. **GitHub Security Advisories** (preferred): open a private vulnerability report in the repository's **Security** tab (`Advisories -> New draft security advisory`).
2. **Direct private contact**: contact the repository owner (`Catalpa-Automations`) out-of-band.

Please include:
- Affected file path(s) or endpoint(s)
- Reproduction steps or proof of concept (with any sensitive values redacted)
- Potential impact

## Credential & Secret Handling Rules

- Trading credentials and notification endpoints (`EXNESS_MT5_PASSWORD`, `NTFY_TOPIC`, `HC_PING_URL`) must **never** be committed to git, hardcoded in scripts, or logged to stdout/log files.
- On Windows hosts, store credentials in the DPAPI-encrypted vault outside the repository (`%USERPROFILE%\.agents-secrets\exness_vault.clixml` via `vault_set.ps1`) with NTFS inheritance disabled and access restricted to the owning user and required system/admin principals.
- If a `.env` file is ever used locally, it must remain gitignored and restricted via NTFS ACLs to the owning user.
- All data written to `dashboard/data/` is assumed **public** once published to `boom-terminal` and must pass through `dashboard_build.scrub()` with `show_balance: false` by default.

## Automated Security Controls

- **Secret scanning**: Gitleaks runs on every push and pull request in CI; GitHub Secret Scanning & Push Protection are enabled on the public `boom-terminal` repository.
- **Static analysis**: Bandit SAST runs on Python code on every push and pull request.
- **Dependency updates**: Dependabot monitors `pip` and `github-actions` dependencies weekly.
- **Dashboard hardening**: `dashboard/index.html` enforces a strict Content Security Policy (`default-src 'self'`) and `dashboard/app.js` renders untrusted JSON values via DOM `textContent` APIs without `innerHTML`.
