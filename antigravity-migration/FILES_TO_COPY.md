# FILES_TO_COPY.md

All paths are on the box, under `/workspace`, unless noted. Copy these into the Windows Antigravity project (or extract `exness-bot-files.tar.gz`). Do **not** move or delete the live originals.

At package time the tarball has **219 files**, **45.4 MiB** uncompressed listed size (compressed size is measured after the archive is written).

## Ready tar command

This package already ran an equivalent of the command below to produce `exness-bot-files.tar.gz` in this folder. Re-run it only if you need to refresh the archive from the live box (read-only copy). It excludes secrets, book binaries, `node_modules`, `__pycache__`, and the large optional CSVs listed later.

```bash
# Run from any cwd. Refresh the file list if the live tree has grown.
# The manifest used to build this package is exness-bot-files.manifest (paths relative to /workspace).
tar -czf /workspace/antigravity-migration/exness-bot/exness-bot-files.tar.gz \
  -C /workspace -T /workspace/antigravity-migration/exness-bot/exness-bot-files.manifest
```

## Recreate manually (names only — do not copy values)

These exist on the box or in related projects but are **excluded** from the tarball. Recreate empty/local files on the PC and type values yourself. Never commit them.

| Item | Names only | Why excluded |
| --- | --- | --- |
| Live Boom scripts | (none — they read no env vars) | — |
| Windows MT5 login (create on the PC) | `EXNESS_MT5_LOGIN`, `EXNESS_MT5_PASSWORD`, `EXNESS_MT5_SERVER`, `EXNESS_MT5_TERMINAL_PATH`, `BOOM_ROOT` | Values must not live in git or this package |
| Optional alerts | `NTFY_TOPIC` | Box file `/workspace/ntfy_topic.txt` is not used by Boom scripts; do not copy it |
| `books/vpa_agent_micro/accounts_config.json` | fields `mt5_login`, `mt5_password`, `mt5_server`, risk caps, `symbol_map` | Contains credentials. Also exclude `accounts_config.json.example` (login IDs look real) |
| `books/vpa_agent_micro/.env` (none present on the box) | `GOOGLE_API_KEY`, `OPENROUTER_API_KEY`, `AWS_BEDROCK_REGION`, `DASHBOARD_TOKEN`, `DASHBOARD_ALLOWED_ORIGINS`, `MAX_SL_ATR_MULTIPLE`, `MAX_SL_PRICE_FRACTION`, `TRADE_SYMBOL`, `TRADE_LOT`, `TRADE_STOP_PIPS`, `TRADE_TP_PIPS`, `TRADE_MAGIC`; also in code: `GROQ_API_KEY`, `CEREBRAS_API_KEY`, `SAMBANOVA_API_KEY`, `MISTRAL_API_KEY`, `WORLD_MONITOR_API_KEY`, `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN` | `.env.example` is included as names/placeholders only |
| `/workspace/secret/`, `/workspace/secrets/` | other bots’ tokens; not Boom | Leave on the box |
| `/workspace/mt5/check.py` | may contain a login/password line | Do not copy |

## Files in the tarball

| Box path | Size (bytes) | Purpose |
| --- | ---: | --- |
| `/workspace/decide.py` | 11,544 | Live F+T+S decision stack: news, sentiment, playbooks, streak guard, learn weights; prints TAKE/SKIP |
| `/workspace/scan_multi.py` | 10,552 | Technical playbooks (trend pullback, breakout, mean reversion, impulse) and fill-referenced risk math |
| `/workspace/place_levels.py` | 4,070 | Pre-trade PLACE/ABORT and post-fill SL/TP correction from live bid/ask |
| `/workspace/learn.py` | 1,364 | Rebuilds research/learn_weights.json from the trade journal |
| `/workspace/journal_append.py` | 604 | Appends one closed trade to trade_journal.jsonl and runs learn.py |
| `/workspace/vpa.py` | 21,591 | Coulling-style VPA scanner (Dukascopy tick-volume) used by decide.py |
| `/workspace/books_rules.py` | 18,666 | Book-derived pattern detectors (Coulling, Shannon, Minervini, Nison) |
| `/workspace/scan.py` | 2,031 | Legacy single-setup scanner (not used by the hourly routine) |
| `/workspace/sig.py` | 1,054 | Legacy signal helper (not used by the hourly routine) |
| `/workspace/decide.py.bak` | 6,150 | Historical backup of a live script (reference only) |
| `/workspace/decide.py.bak_stopfix` | 9,088 | Historical backup of a live script (reference only) |
| `/workspace/decide.py.bak_streak` | 6,363 | Historical backup of a live script (reference only) |
| `/workspace/decide.py.bak_vpa` | 10,575 | Historical backup of a live script (reference only) |
| `/workspace/learn.py.bak_samvpa` | 1,364 | Historical backup of a live script (reference only) |
| `/workspace/learn.py.bak_stopfix` | 1,224 | Historical backup of a live script (reference only) |
| `/workspace/learn.py.bak_vpa` | 1,224 | Historical backup of a live script (reference only) |
| `/workspace/scan_multi.py.bak` | 5,579 | Historical backup of a live script (reference only) |
| `/workspace/scan_multi.py.bak_stopfix` | 7,473 | Historical backup of a live script (reference only) |
| `/workspace/vpa.py.bak_books` | 19,055 | Historical backup of a live script (reference only) |
| `/workspace/vpa.py.bak_samvpa` | 11,350 | Historical backup of a live script (reference only) |
| `/workspace/mt5linux-reference.sh` | 4,905 | Linux/Wine MT5 install notes; not needed on the Windows PC |
| `/workspace/research/ENTRY_GATE.json` | 280 | Live entry gate; enabled=true by Samuel’s 10 Nov 2026 order |
| `/workspace/research/trade_journal.jsonl` | 17,892 | Closed-trade journal (68 trades, net +$9.03 at package time) |
| `/workspace/research/open_reasons.json` | 17,534 | Open/closed ticket metadata: playbook, fill, original SL/TP |
| `/workspace/research/decide_takes.json` | 1,397 | Last decide.py TAKE geometries for place_levels.py |
| `/workspace/research/decide_last.txt` | 3,244 | Last decide.py stdout |
| `/workspace/research/decide_streak_test.txt` | 1,421 | Streak-guard test output |
| `/workspace/research/learn_weights.json` | 1,351 | Live playbook and symbol score adjustments |
| `/workspace/research/learn_last.txt` | 129 | Older learn.py stdout snapshot |
| `/workspace/research/last_boom_state.txt` | 327 | Daily-summary balance snapshots for reconciliation |
| `/workspace/research/test_live_risk.py` | 3,798 | Unit checks for the $2 risk conversion |
| `/workspace/research/test_live_risk.py.bak_stopfix` | 2,256 | Historical backup of a live script (reference only) |
| `/workspace/research/verify_live_risk.py` | 3,973 | Live risk-conversion verification helper |
| `/workspace/research/live_risk_decide_verify.txt` | 5,493 | Risk-engine verification output |
| `/workspace/research/live_risk_scan_verify.txt` | 3,854 | Risk-engine verification output |
| `/workspace/research/live_risk_tests_after.txt` | 1,229 | Risk-engine verification output |
| `/workspace/research/live_risk_tests_before.txt` | 7,351 | Risk-engine verification output |
| `/workspace/research/live_risk_verification.json` | 8,588 | Risk-engine verification output |
| `/workspace/research/live_risk_verification.md` | 1,768 | Risk-engine verification output |
| `/workspace/research/backtest_trailing.md` | 17,742 | Old trailing-stop research (strategy not used live; fixed SL/TP only) |
| `/workspace/research/backtest_trailing.py` | 31,232 | Old trailing-stop backtest script |
| `/workspace/research/trailing_summary.json` | 21,678 | Summary of the old trailing research |
| `/workspace/research/trader-stack.md` | 1,546 | Research notes on a trader stack |
| `/workspace/research/polymarket.md` | 4,147 | Unrelated-to-execution research notes; included only because it sat in research/ |
| `/workspace/books/extract_books.sh` | 830 | Helper used to unpack author files on the box |
| `/workspace/books/ocr_pdf.py` | 768 | Helper used when deriving book rules |
| `/workspace/books/pg.py` | 298 | Small helper used with the book extract |
| `/workspace/research/stopfix/STOPFIX.md` | 2,155 | Why SL/TP must be measured from the fill, and how to use place_levels.py |
| `/workspace/research/stopfix/bt_out_sp1.0.txt` | 2,363 | STOPFIX evidence or helper (loss analysis / stop-width backtest). Large trade dumps excluded from the tarball |
| `/workspace/research/stopfix/bt_out_sp1.5.txt` | 2,363 | STOPFIX evidence or helper (loss analysis / stop-width backtest). Large trade dumps excluded from the tarball |
| `/workspace/research/stopfix/bt_slmult.py` | 4,583 | STOPFIX evidence or helper (loss analysis / stop-width backtest). Large trade dumps excluded from the tarball |
| `/workspace/research/stopfix/decide_test_run.txt` | 2,092 | STOPFIX evidence or helper (loss analysis / stop-width backtest). Large trade dumps excluded from the tarball |
| `/workspace/research/stopfix/loss_analysis.py` | 3,916 | STOPFIX evidence or helper (loss analysis / stop-width backtest). Large trade dumps excluded from the tarball |
| `/workspace/research/stopfix/loss_table.csv` | 1,663 | STOPFIX evidence or helper (loss analysis / stop-width backtest). Large trade dumps excluded from the tarball |
| `/workspace/research/stopfix/mfe_stale.csv` | 938 | STOPFIX evidence or helper (loss analysis / stop-width backtest). Large trade dumps excluded from the tarball |
| `/workspace/research/stopfix/mfe_stale.py` | 2,021 | STOPFIX evidence or helper (loss analysis / stop-width backtest). Large trade dumps excluded from the tarball |
| `/workspace/research/books/backtest_books.py` | 2,902 | Book-rules backtest script or output |
| `/workspace/research/books/backtest_books_out.txt` | 8,334 | Book-rules backtest script or output |
| `/workspace/research/books/backtest_books_variants.txt` | 4,810 | Book-rules backtest script or output |
| `/workspace/research/books/confirm_test.py` | 2,302 | Book-rules backtest script or output |
| `/workspace/research/books/confirm_test_out.txt` | 3,174 | Book-rules backtest script or output |
| `/workspace/research/books/coulling_vpa_rules.md` | 8,190 | Derived Coulling VPA rules (citations; not the book PDF) |
| `/workspace/research/books/coulling_vpa_rules.md.bak_canon` | 4,352 | Book-rules backtest script or output |
| `/workspace/research/books/integration_ab.txt` | 2,312 | Book-rules backtest script or output |
| `/workspace/research/books/minervini_rules.md` | 1,836 | Derived Minervini rules |
| `/workspace/research/books/nison_rules.md` | 2,532 | Derived Nison rules |
| `/workspace/research/books/robustness_out.txt` | 4,512 | Book-rules backtest script or output |
| `/workspace/research/books/shannon_rules.md` | 1,714 | Derived Shannon rules |
| `/workspace/research/books/trades_books.csv` | 9,292,843 | Book-rules backtest script or output |
| `/workspace/research/vpa/SAM_PORT_NOTES.md` | 702 | Notes on porting VPA Agent Micro patterns into vpa.py |
| `/workspace/research/vpa/backtest.py` | 2,953 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/backtest_out.txt` | 2,801 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/backtest_sam.py` | 3,136 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/backtest_sam_final.txt` | 2,983 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/backtest_sam_out.txt` | 6,305 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/backtest_sam_variants.txt` | 3,209 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/AUDUSD_1h_vol.csv` | 3,616,821 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/EURJPY_1h_vol.csv` | 3,641,716 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/EURUSD_1h_vol.csv` | 3,632,606 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/GBPJPY_1h_vol.csv` | 3,632,058 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/GBPUSD_1h_vol.csv` | 3,621,418 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/NZDUSD_1h_vol.csv` | 3,610,870 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/USDCAD_1h_vol.csv` | 3,616,403 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/USDJPY_1h_vol.csv` | 3,632,947 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/data/XAUUSD_1h_vol.csv` | 3,661,978 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/dl_vol.log` | 171 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/dl_vol.py` | 860 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/trades_all.csv` | 1,257,642 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/vpa/trades_all_sam.csv` | 2,271,097 | VPA backtest, notes, or Dukascopy volume cache |
| `/workspace/research/v2/REPORT.md` | 11,840 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/baseline.py` | 1,334 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/baseline_results.csv` | 764 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/dl.log` | 792 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/dl.py` | 807 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/engine.py` | 4,562 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/extra.py` | 3,277 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/extra_results.csv` | 4,261 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid.py` | 2,047 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_asiafade.csv` | 7,708 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_asiafade_tpfirst.csv` | 7,647 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_dbreak.csv` | 13,990 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_dbreak_tpfirst.csv` | 13,951 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_dmr.csv` | 13,546 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_dmr_sym.csv` | 14,837 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_dmr_tpfirst.csv` | 13,486 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_dtrend.csv` | 87,765 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_dtrend_tpfirst.csv` | 87,163 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_lorb.csv` | 53,745 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/grid_lorb_tpfirst.csv` | 53,612 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/m1_results.txt` | 1,045 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/m1analyze.py` | 672 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/m1verify.py` | 2,705 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/mc.py` | 545 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/out_asiafade.txt` | 1,438 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/out_dbreak.txt` | 1,445 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/out_dmr.txt` | 1,290 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/out_dmr_sym.txt` | 1,380 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/out_dtrend.txt` | 1,446 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/out_extra.txt` | 11,756 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/out_lorb.txt` | 1,507 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/outtp_asiafade.txt` | 1,420 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/outtp_dbreak.txt` | 1,445 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/outtp_dmr.txt` | 1,290 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/outtp_dtrend.txt` | 1,446 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/outtp_lorb.txt` | 1,507 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/strategies.py` | 5,414 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/summary.py` | 1,275 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/research/v2/summary_table.csv` | 1,200 | v2 strategy-grid research (scripts/results; large tick data left on the box) |
| `/workspace/books/vpa_agent_micro/.env.example` | 1,762 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/AWS_VPS_Hosting_and_Bot_Bypass_Guide.md` | 6,949 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/AlphaSyndicateSkills.md` | 7,727 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/DASHBOARD_QUICKSTART.md` | 1,993 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/DOCUMENTATION.md` | 5,734 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/MIGRATION.md` | 3,484 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/README.md` | 5,696 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/VPASkills.md` | 73,978 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/README.md` | 1,157 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/dist/assets/index-BHFCo0kX.css` | 45,612 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/dist/assets/index-DOWiuxMR.js` | 440,004 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/dist/index.html` | 455 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/eslint.config.js` | 758 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/index.html` | 357 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/package-lock.json` | 138,966 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/package.json` | 845 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/postcss.config.js` | 97 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/src/App.css` | 606 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/src/index.css` | 2,781 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/tailwind.config.js` | 470 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/frontend/vite.config.js` | 161 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/Web Dashboard/server.py` | 28,238 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/agent_health.py` | 13,599 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/agent_parameters.json` | 508 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/ai_client.py` | 45,883 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/alternative_fundamental_data_guide.md` | 22,054 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/aws_vps_setup.ps1` | 3,625 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/brain_test_output.json` | 50 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/cerebras_bridge.py` | 6,151 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/context.md` | 7,679 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/data_loader.py` | 6,112 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/dspy_gepa_optimizer.py` | 8,915 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/dynamic_rules.json` | 1,013 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/enable_developer_admin_setup.ps1` | 2,496 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/fundamental_data_discussion.md` | 6,932 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/groq_bridge.py` | 4,596 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/handover.md` | 3,215 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/hermes_agent.py` | 15,213 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/investment.md` | 3,179 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/investor_note.md` | 2,783 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/learning_methodology_enhancement.md` | 8,176 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/main_agent.py` | 27,073 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/master_developer_elevation.ps1` | 4,380 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/mistral_bridge.py` | 4,725 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/multi_account_executor.py` | 11,888 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/multi_asset_architecture_plan.md` | 8,512 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/news_agent.py` | 10,288 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/news_audio_bridge.py` | 14,971 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/news_stream_bridge.py` | 5,025 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_bridge/ci_test_runner.py` | 4,057 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_bridge/hermes_orchestrator.py` | 7,387 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_bridge/poe_memory_subagent.py` | 13,718 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_bridge/skills/vpa_chart_analyst/SKILL.md` | 882 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_bridge/skills/vpa_counterfactual_auditor/SKILL.md` | 905 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_bridge/skills/vpa_market_sentinel/SKILL.md` | 830 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_bridge/skills/vpa_order_executor/SKILL.md` | 764 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_bridge/skills/vpa_prompt_evolver/SKILL.md` | 1,095 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/nous_hermes_integration_analysis.md` | 6,963 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/order_monitor.py` | 14,492 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/performance_logger.py` | 33,701 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/portless.json` | 264 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/preflight.py` | 5,233 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/pretrade_guardrails.py` | 10,029 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/project_dashboard.md` | 2,744 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/quota_state.json` | 808 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/requirements.txt` | 1,274 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/run_hermes_ci.ps1` | 484 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/runbook.md` | 3,031 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/sambanova_bridge.py` | 4,754 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/save_youtube_session.py` | 2,034 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/setup_ai_gaming_runtimes.ps1` | 2,863 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/setup_portless.ps1` | 1,515 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/sota_architecture_breakdown.md` | 12,112 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/start_agent.bat` | 417 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/start_agent.ps1` | 4,023 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/start_all.bat` | 435 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/start_all.ps1` | 1,837 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/start_dashboard.ps1` | 1,154 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/start_services.py` | 1,279 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/stop_agent.bat` | 397 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/stop_agent.ps1` | 2,475 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/stop_all.ps1` | 2,147 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/test_gepa_evolution.py` | 1,568 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/trade_evaluator.py` | 13,525 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/trade_executor.py` | 24,997 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/trading_memory_analysis.md` | 5,406 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/trailing_manager.py` | 6,777 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/vpa_brain.py` | 35,816 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/watchdog.py` | 7,103 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/web_data.json` | 4,455 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |
| `/workspace/books/vpa_agent_micro/world_monitor_bridge.py` | 7,354 | Samuel’s VPA Agent Micro reference project (not called by the live Boom routine). Secrets excluded |

## Optional / left on the box (not in the tarball)

| Box path | Size (approx) | Why left out |
| --- | --- | --- |
| `/workspace/research/stopfix/bt_slmult_trades_sp1.0.csv` | 30.1 MiB | Stop-width backtest trade dump; evidence only, not needed to run live |
| `/workspace/research/stopfix/bt_slmult_trades_sp1.5.csv` | 29.9 MiB | Same, second spread assumption |
| `/workspace/research/trailing_*.csv` and `/workspace/research/trailing_data/` | ~5–6 MiB | Old trailing-stop research; live rule is fixed SL/TP only |
| `/workspace/research/v2/data/` and `/workspace/research/v2/m1/` | ~90 MiB | v2 grid research tick/pkl data |
| `/workspace/research/quantjourney-bt/` | ~26 MiB | Third-party backtester cloned for study; not called by the live routine |
| `/workspace/books/fxaicontext/` | ~124 MiB | Full author PDFs/EPUBs/MOBI (copyrighted). Derived rules under `research/books/*.md` are in the tarball |
| `/workspace/books/VPA_Agent_Micro.zip` | 11.5 MiB | Zip contains `accounts_config.json` with credentials; use the extracted folder in the tarball instead (secrets stripped) |
| `/workspace/books/vpa_agent_micro/accounts_config.json` and `.example` | small | Credentials / real-looking logins |
| `/workspace/books/vpa_agent_micro/**/node_modules/` | large | Re-install on the PC if you run the dashboard |
| `/workspace/mt5/`, `/workspace/mt5-windows-tools/` | installers, wheels, UI helpers | Mixed/uncertain (some Exness path notes, some Blue Guardian login helpers that must not be copied) |
| `/workspace/bg-*`, Blue Guardian docs and code | various | Different bot / prop-firm work that shares this box |
| WhatsApp / Catalpa / other bot folders (`de*`, `cb`, `hb3`, …) | various | Other bots share this box |

## Uncertain (mention only)

- `/workspace/research/polymarket.md` and `/workspace/research/trader-stack.md` are in `research/` and were included; they are notes, not part of the hourly routine.
- `/workspace/orb/` and other strategy folders were not clearly Boom-live and were left out.
- `/workspace/ntfy_topic.txt` is not a Boom script input (it was used for another bot’s alerts).

