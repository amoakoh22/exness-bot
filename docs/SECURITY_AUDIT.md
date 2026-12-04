# Exness Bot (Boom) — Security Audit & Hardening Report

**Date:** 2026-12-04  
**Scope:** `c:\Users\KOJO\Downloads\Grok Bots\exness-bot` (`Catalpa-Automations/exness-bot`), `%LOCALAPPDATA%\boom-terminal-pages` (`Catalpa-Automations/boom-terminal`), and local credential ACLs (`%USERPROFILE%\.agents-secrets\exness_vault.clixml`).  
**Non-Disruptive Guardrails:** No live trading processes, `C:\BG\bot`, or Blue Guardian MT5 instances were touched or interrupted; no secret values were printed or committed.

---

## 1. Methodology

1. **GitHub Repository & Supply-Chain Audit:** Inspected remotes, visibility, `security_and_analysis` settings, Dependabot vulnerability alerts, and automated security updates via `gh api` on both `Catalpa-Automations/exness-bot` (private) and `Catalpa-Automations/boom-terminal` (public).
2. **Secret & PII Scan:** Scanned all 264 tracked files in `exness-bot` and published files in `boom-terminal` (`app.js`, `index.html`, `style.css`, `data/data.json`, `data/runs.json`) for provider keys, private keys, tokens, URL credentials, account numbers, and email addresses.
3. **Static Application Security Testing (SAST) & Manual Code Review:**
   - Ran `bandit` (`-ll`, Medium/High) across all repository Python files (10,756 lines).
   - Audited `dashboard/app.js`, `dashboard/index.html`, `dashboard/style.css`, and `dashboard_build.py` for DOM XSS sinks, missing CSP/referrer headers, and PII/balance/credential leakage.
   - Audited root Python and PowerShell operational scripts (`boom_runner.py`, `decide.py`, `place_levels.py`, `scan_multi.py`, `vpa.py`, `learn.py`, `journal_append.py`, `mt5_check.py`, `run_boom.ps1`, `watchdog.ps1`, `dashboard_publish.ps1`, `vault_load.ps1`, `vault_set.ps1`, `harden_pc_admin.ps1`) as well as legacy reference scripts under `books/vpa_agent_micro/` and `research/`.
4. **Windows Host Secret ACL Hardening:** Audited and tightened NTFS ACLs (`icacls` / `Get-Acl`) on `%USERPROFILE%\.agents-secrets\exness_vault.clixml` and checked for any `.env` files in the repository.

---

## 2. GitHub Repository Security Settings

| Repository | Visibility | Vulnerability Alerts | Automated Security Fixes | Secret Scanning | Push Protection | Notes / API Responses |
|---|---|---|---|---|---|---|
| `Catalpa-Automations/exness-bot` | `private` | **Enabled** (was `404` disabled) | **Enabled** (`204 No Content`) | Not available (`422`) | Not available (`422`) | `PATCH /repos/Catalpa-Automations/exness-bot` returned `HTTP 422`: `"Secret scanning is not available for this repository."` (GitHub Advanced Security / Secret Protection is required for private repositories). Mitigated via Gitleaks CLI in CI. |
| `Catalpa-Automations/boom-terminal` | `public` | **Enabled** (`204 No Content`) | **Enabled** (`204 No Content`) | **Enabled** (`200 OK`) | **Enabled** (`200 OK`) | `PUT /automated-security-fixes` returned `204`; `PATCH` returned `200 OK` with `secret_scanning: enabled`, `secret_scanning_push_protection: enabled`, `dependabot_security_updates: enabled`. `secret_scanning_non_provider_patterns` and `secret_scanning_validity_checks` remain `disabled`. |

---

## 3. Severity-Ranked Findings

### Critical
- None observed. No API keys, passwords, private keys, or DPAPI vault files were found in git or `boom-terminal`.

### High
1. **DOM XSS via unescaped `innerHTML` in Telemetry Dashboard**
   - **Location:** `dashboard/app.js` (original lines 14, 27–31, 37, 40, 75–77, 80, 86–88, 131–133) — also mirrored to `Catalpa-Automations/boom-terminal`.
   - **Evidence:** Table cells (`fillTable`), `sentiment-pills`, `actions-list`, `positions-box`, and `runs-list` interpolated fields from `data/data.json` (`r.reason`, `r.sym`, `d.next_actions`, `r.events`, `r.log`, `sent`) directly into `innerHTML` without HTML escaping.
   - **Status:** **Fixed** — refactored all DOM rendering in `dashboard/app.js` to use `document.createElement` / `document.createElementNS` + `textContent` + `replaceChildren` with zero `innerHTML` sinks.

2. **`subprocess.Popen(..., shell=True)` in Legacy Service Launcher**
   - **Location:** `books/vpa_agent_micro/start_services.py:27-32` (Bandit `B602`, High/High).
   - **Evidence:** Invoked `[npm_path, "run", "dev"]` with `shell=True`.
   - **Status:** **Fixed** — removed `shell=True`.

### Medium
3. **Missing Content Security Policy (CSP) & Referrer Policy on Public GitHub Pages Dashboard**
   - **Location:** `dashboard/index.html:3-8` (and `boom-terminal/index.html`).
   - **Evidence:** No CSP or `referrer` meta headers were set, leaving no defense-in-depth boundary against inline script execution or external network exfiltration.
   - **Status:** **Fixed** — added strict `<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; form-action 'none';" />` and `<meta name="referrer" content="no-referrer" />`.

4. **Potential Secret Topic / Ping URL Exposure in Error Logs**
   - **Location:** `boom_runner.py:51-64` (`notify()`) and `watchdog.ps1:45-57` (`NTFY_TOPIC` and `HC_PING_URL`).
   - **Evidence:** Exception messages from `urllib.request.urlopen` (`boom_runner.py:64`) and `Invoke-WebRequest` (`watchdog.ps1:55`) can embed the full request URL (containing the secret `NTFY_TOPIC` or `HC_PING_URL` UUID) and write it to `logs/boom_runner.log` or `logs/watchdog.log`. Additionally, `boom_runner.py` and `watchdog.ps1` did not URL-encode `NTFY_TOPIC` or validate `https://` scheme before calling `urlopen`/`Invoke-WebRequest`.
   - **Status:** **Fixed** — validated `https://` scheme, URL-encoded `NTFY_TOPIC`, wrapped `watchdog.ps1` ntfy call in `try/catch`, and scrubbed `NTFY_TOPIC` / `HC_PING_URL` values from logged exception text.

5. **Dynamic `exec()` Loading of `scan_multi.py` & Hardcoded `/workspace` Paths**
   - **Location:** `decide.py:10`, `place_levels.py:16`, `vpa.py:318`, `research/test_live_risk.py:10,46,53`, `research/backtest_trailing.py:229` (Bandit `B102`).
   - **Evidence:** Modules used `exec(Path(...).read_text().split('all_sigs = []')[0])` because `scan_multi.py` lacked an `if __name__ == '__main__':` guard; `research/test_live_risk.py` also hardcoded `/workspace/...`, causing unit tests to fail off-box.
   - **Status:** **Fixed** — added `if __name__ == '__main__':` guard to `scan_multi.py` and converted `decide.py`, `place_levels.py`, `vpa.py`, `research/test_live_risk.py`, and `research/backtest_trailing.py` to standard Python imports. (`research/verify_live_risk.py:8` retains `# nosec B102` for one-off reading of historical `.bak` file.)

6. **Dashboard Scrubbing Gaps & Hardcoded Account Login in `.env.example` / `dashboard_build.py`**
   - **Location:** `.env.example:4`, `dashboard_build.py:28,77-88,291-344`.
   - **Evidence:** `.env.example` contained the real MT5 login ID instead of a placeholder; `dashboard_build.py` hardcoded the 9-digit login string in `scrub()`, did not scrub `ntfy.sh`/`hc-ping.com` URLs, local Windows user paths, or `password=/token=` patterns, and only scrubbed `record_run()` inputs rather than `decision.thought`, `decision.candidates[].reason`, `next_actions`, and `runs` during `build()`.
   - **Status:** **Fixed** — replaced `.env.example` login with `your_mt5_login_id`; updated `dashboard_build.scrub()` to redact `#\d{5,}`, `login=\d{5,}`, `EXNESS_MT5_LOGIN`, `ntfy.sh`/`hc-ping.com` URLs, Windows user paths, and credential assignments, and enforced scrubbing across all text fields in `build()`.

7. **Binding All Interfaces (`0.0.0.0`) & Gemini API Key in URL Query String (Legacy `books/vpa_agent_micro/`)**
   - **Location:** `books/vpa_agent_micro/start_services.py:16`, `books/vpa_agent_micro/Web Dashboard/server.py:712` (Bandit `B104`), and `books/vpa_agent_micro/ai_client.py:484`.
   - **Evidence:** `server.py` and `start_services.py` bound uvicorn to `0.0.0.0:8008` despite `server.py` comments advising loopback (`127.0.0.1`); `ai_client.py` passed `gemini_api_key` in `?key=` URL query string.
   - **Status:** **Fixed** — defaulted uvicorn host to `os.getenv("DASHBOARD_HOST", "127.0.0.1")` and moved Gemini REST API key to the `x-goog-api-key` HTTP header.

8. **Unsafe `pickle.load` Cache Deserialization in Research Script**
   - **Location:** `research/v2/m1verify.py:9,46` (Bandit `B301`).
   - **Evidence:** Loaded local cache via `pickle.load`.
   - **Status:** **Fixed** — replaced `pickle` cache serialization with JSON (`m1/{s}.json`).

9. **Missing `https://` Scheme Validation on `urllib.request.urlopen` Calls**
   - **Location:** `boom_runner.py:62`, `decide.py:20`, `books/vpa_agent_micro/ai_client.py:502`, `cerebras_bridge.py:107`, `groq_bridge.py:82`, `mistral_bridge.py:81`, `sambanova_bridge.py:82` (Bandit `B310`).
   - **Status:** **Fixed** — added explicit `https` scheme validation before `urlopen` with `# nosec B310` annotation.

10. **Inherited NTFS ACLs on DPAPI Vault File**
    - **Location:** `%USERPROFILE%\.agents-secrets\exness_vault.clixml`.
    - **Evidence:** `Get-Acl` showed `AreAccessRulesProtected : False` (permissions inherited from parent profile folder).
    - **Status:** **Fixed** — disabled NTFS inheritance (`/inheritance:r`) and applied explicit ACEs (`SAMUEL-AMOAKOH\KOJO:(F)`, `NT AUTHORITY\SYSTEM:(F)`, `BUILTIN\Administrators:(F)`).

### Low / Informational
11. **Missing `SECURITY.md`, Dependabot Config, and Automated Security CI** — **Fixed** (`SECURITY.md`, `.github/dependabot.yml`, `.github/workflows/ci.yml`).
12. **`.gitignore` Secret Pattern Coverage** — **Fixed** (added `.env.*` with `!.env.example`, `*.clixml`, `*.pem`, `*.key`, `*.pfx`, `*.p12`, `youtube_cookies.json`, `trades.db`).
13. **Unclosed `open()` File Handles Without Explicit UTF-8 Encoding** — **Fixed** in `decide.py`, `place_levels.py`, `learn.py`.
14. **Legacy Unused Admin/VPS Setup Scripts (`books/vpa_agent_micro/`)** — `master_developer_elevation.ps1`, `aws_vps_setup.ps1`, `enable_developer_admin_setup.ps1`, `setup_portless.ps1` contain broad firewall rules (ports `1000-9999` / `8008`), Defender exclusions, and `hosts` edits. Not used by Boom; documented for owner review/removal.
15. **Historical Account Login ID (`223914937`) in Docs & Fallback Defaults** — Present in `README.md`, `AGENTS.md`, `GEMINI.md`, `ISSUES.md`, `docs/*.md`, `boom_runner.py`, `mt5_check.py`, `vault_set.ps1`. Retained in operational runtime defaults so live MT5 attachment is unaffected when `.env`/vault is absent.
16. **Local Git Config Email in `dashboard_publish.ps1:12`** — `samuel@catalpa-automations.local` (internal `.local` address used only for `boom-terminal` commits).

---

## 4. NTFS ACL Verification (`exness_vault.clixml`)

- **`.env` in `c:\Users\KOJO\Downloads\Grok Bots\exness-bot`:** Not present (`.env.example` only).
- **`%USERPROFILE%\.agents-secrets\exness_vault.clixml`:**
  - **Before:** `AreAccessRulesProtected : False` (`IsInherited : True` for `NT AUTHORITY\SYSTEM:(F)`, `BUILTIN\Administrators:(F)`, `SAMUEL-AMOAKOH\KOJO:(F)`).
  - **Command:** `icacls "$env:USERPROFILE\.agents-secrets\exness_vault.clixml" /inheritance:r /grant:r "$($env:USERDOMAIN)\$($env:USERNAME):(F)" "NT AUTHORITY\SYSTEM:(F)" "BUILTIN\Administrators:(F)"`
  - **After:** `AreAccessRulesProtected : True` (`IsInherited : False` explicit ACEs for `NT AUTHORITY\SYSTEM:(F)`, `BUILTIN\Administrators:(F)`, `SAMUEL-AMOAKOH\KOJO:(F)`; zero broad principals such as `Users`, `Authenticated Users`, or `Everyone`).

---

## 5. Verification Results (Post-Edit)

- `python -m py_compile ...`: Exit `0`.
- `node --check dashboard/app.js`: Exit `0`.
- `python -m unittest research/test_live_risk.py tests/test_security.py -v`: **22 passed, 0 failed**.
- `bandit -r . -x "./.venv,./.git,./books/vpa_agent_micro/Web Dashboard/frontend" -ll -f txt`: **0 Medium, 0 High** issues across 10,756 lines.

---

## 6. Remaining Owner Decisions / Manual Follow-Ups

1. **GitHub Secret Scanning on Private `exness-bot` Repo:** `Catalpa-Automations/exness-bot` is a private org repository without GitHub Advanced Security / Secret Protection enabled (`HTTP 422`). Decide whether to enable GitHub Secret Protection on the organization billing plan; in the meantime, CI runs Gitleaks CLI (`v8.30.1`) on every push/PR.
2. **Sync Hardened Dashboard to `Catalpa-Automations/boom-terminal`:** `dashboard/app.js` and `dashboard/index.html` in `exness-bot` are now XSS- and CSP-hardened. They will sync to `boom-terminal` automatically on the next `dashboard_publish.ps1` run (note: `%LOCALAPPDATA%\boom-terminal-pages` currently has unpushed local commits from 2026-11-30 to 2026-12-02 ahead of `origin/main` and was intentionally left untouched).
3. **Legacy `books/vpa_agent_micro/` Subtree:** Consider archiving or removing unused reference scripts (`master_developer_elevation.ps1`, `aws_vps_setup.ps1`, `setup_portless.ps1`, `Web Dashboard/`) from `exness-bot` to reduce attack surface and repository size.
4. **Non-Provider Patterns & Validity Checks on `boom-terminal`:** Optionally enable `secret_scanning_non_provider_patterns` / `secret_scanning_validity_checks` in `Catalpa-Automations/boom-terminal` settings if desired.
