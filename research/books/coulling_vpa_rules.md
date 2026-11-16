# Anna Coulling — VPA rules, book-faithful (replaces the canon-based file; old one kept as coulling_vpa_rules.md.bak_canon)

Source books (Drive FxAIContext/coulling, text extracted to /workspace/books/fxaicontext/coulling/):
- *A Complete Guide to Volume Price Analysis* (PDF, 274 pp) — **primary; page numbers below are PDF pages of this book**
- *A Three Dimensional Approach to Forex Trading*, *Forex for Beginners* (mobi), *Stock Trading Using VPA* — read for confirmation of the same ideas, not separately cited.

Implementation: /workspace/books_rules.py (`c_*` patterns, hourly Dukascopy tick-volume, entry next bar, fixed SL/TP) + /workspace/vpa.py.
Backtest: research/books/backtest_books.py -> backtest_books_out.txt (cost-inclusive, IS < 2022-02 / OOS after, 9 symbols, $2 cap, 8p floor + 2p allowance, TP >= 1.2R).
**The book gives NO numeric thresholds and says VPA is "art not science" and cannot be fully automated (p59-60). Every number below is my own operationalisation.**

## 1. Principles that are mechanical enough to code
| # | Book idea | Where | Mechanical rule used |
|---|---|---|---|
| P1 | Volume validates or contradicts price (validation vs anomaly); rising price + rising volume = healthy; effort (volume) vs result (spread) | ch4 p74-77 | `c_valid3`: 3 same-direction bars, no counter-wicks, widening spread, rising volume, with 4H trend |
| P2 | Patience: don't act on the first signal; wait for confirmation | p60-61 | Confirmation bar = next bar closes in the trade direction beyond the signal bar's close and without breaking the stop ref. Now applied in vpa.py to patterns where it helped (see §4) |
| P3 | Stopping volume / topping-out sequence: heavy volume, deep wicks, closes off the extreme in a waterfall move; the sequence (not a single bar) matters | ch6 p155-158 | `c_stop_seq` (the only book rule enabled live) |
| P4 | Premier candles (shooting star / hammer) mean something only with volume, and only at support/resistance | ch6 p132-142 | `c_star_sr`, `c_star_rep` (second similar candle at same level, volume rising, p133-135) |
| P5 | Climax = repeated 2-3 bar cluster of ultra-high volume at the extreme, then the market "breaks lower/higher and fast". **Book naming is the insiders' view: a "selling climax" occurs at the TOP** | ch5 p100-104 | `c_climax_cl`: >=2 climactic wide-wick bars within 6 bars at 20-bar extreme, enter on first close beyond the cluster |
| P6 | Test of supply/demand: after accumulation/distribution, a narrow bar with deep wick on LOW volume back into the heavy-volume area | ch5 p100-108 | `c_test_bk` |
| P7 | "No demand" appears only as a test of demand after distribution (market marked up, no demand, closes back near the open on very low volume) | ch5 p105-107 | `c_nodemand_bk` (SELL, in a 4H downtrend) |
| P8 | Long-legged doji needs at-least-average (preferably high) volume; low volume = trap/anomaly, stand aside | ch6 p145-148 | `c_doji` |
| P9 | Isolated 3-bar pivots (centre bar higher high AND higher low than both neighbours = pivot high; mirror for low) define congestion, ceilings, floors, dynamic trend lines | ch11 p172-173 | `_pivots()` in books_rules.py |
| P10 | Breakout from congestion needs "clear water" beyond the level and rising volume; stop on the other side of the congestion / below the last pivot low; then a low-volume retest of the broken level is the second chance | ch7 p176-181, ch11 p246-248 | `c_brk`, `c_brk_mid` (stop in lower region of box, p184), `c_brk_retest` |

## 2. Rules as coded (thresholds mine)
- **c_brk** (BUY/SELL): congestion = >=2 pivot highs AND >=2 pivot lows in last 30 bars, box 1-4 ATR; close with >=0.2 ATR clear water beyond ceiling/floor, vr>=1.5, V>V[-1], wide spread, first close outside. Stop = opposite side of box. R 1.5.
- **c_brk_mid**: same trigger, stop in the lower/upper part of the box (p184). R 1.5.
- **c_brk_retest**: after a validated break, price pulls back to the broken level on low/falling volume and holds. R 1.5.
- **c_stop_seq**: prior 10-bar move >=1.5 ATR (waterfall); >=2 of last 3 bars with lower wick >=0.3, vr>=1.2, close in upper half; last one hammer-like (lw>=0.45, body<=0.4); confirmation bar closes above the hammer high. Stop = lowest low of sequence (mirror SELL). R 1.5.
- **c_star_sr / c_star_rep**: wick >=0.55 of range, body <=0.3, vr>=1.0, within 0.3 ATR of 20-bar extreme; _rep needs a second candle within 6 bars at the same level (0.4 ATR) with rising volume.
- **c_climax_cl**, **c_valid3**, **c_test_bk**, **c_doji**, **c_nodemand_bk**: see §1 table; exact thresholds in the code.

## 3. Backtest results (all costs in, as coded, pre-registered — 28 book patterns tested in total)
| pattern | n | PF | IS PF | OOS n | OOS PF |
|---|---|---|---|---|---|
| c_brk | 47 | 0.90 | 0.63 | 29 | 1.11 |
| c_brk_mid | 230 | 0.86 | 0.79 | 141 | 0.91 |
| c_brk_retest | 263 | 0.84 | 0.83 | 162 | 0.85 (BUY side only: n134, PF 1.09, OOS n90 PF 1.05 — below n>=100) |
| **c_stop_seq** | 218 | 0.88 | 0.63 | **126** | **1.125** (BUY OOS n65 PF 1.58; SELL OOS 0.77) |
| c_star_sr | 4505 | 0.80 | 0.76 | 2376 | 0.83 |
| c_star_rep | 527 | 0.70 | 0.73 | 264 | 0.66 |
| c_climax_cl | 49 | 0.45 | 0.61 | 18 | 0.22 |
| c_valid3 | 927 | 0.79 | 0.77 | 494 | 0.82 |
| c_test_bk | 1040 | 0.81 | 0.78 | 589 | 0.85 |
| c_doji | 915 | 0.79 | 0.81 | 518 | 0.78 |
| c_nodemand_bk | 2018 | 0.90 | 0.94 | 1064 | 0.87 |
Random-entry control with the same stop/TP geometry and costs: n=28874, PF 0.816 (IS 0.795 / OOS 0.836). So PF 0.77-0.90 is just the cost drag; a pattern must clear ~0.82 to beat chance and 1.0 to make money.
c_stop_seq robustness: bootstrap 90% CI of PF full-sample 0.70-1.11, OOS 0.83-1.53 (includes 1.0); by year 2018 0.10, 2019 0.98, 2020 0.81, 2021 0.48, 2022 1.51, 2023 0.94, 2024 0.88, 2025 1.54, 2026 1.05 (all years n<=45); it is 1 pass out of 28 tests -> treat as noise-level. It is live only because it literally meets the OOS PF>=1.0 & n>=100 bar, as weak tier (score -1, excluded on XAUUSD).

## 4. Where /workspace/vpa.py differed from the book, and what was changed
| vpa.py (canon-based) | Book | Action |
|---|---|---|
| Acts on the signal bar immediately | Principle 2 (p60-61): wait for confirmation | **Confirmation bar now applied** (vpa.CONFIRM) to shakeout, climax, exhaust, vcp, effort2, valid_break — each improved PF: shakeout .728->1.011 (OOS .718->1.127 n157), climax .738->1.073 (n 90->22), exhaust .803->.859, vcp .842->1.149, effort2 .943->1.231 (n 84->10), valid_break .886->.945. NOT applied where it hurt: no_demand 1.26->.89, no_supply, stopping, upthrust, brk_test, absorb (flat), test (mixed IS/OOS). Whole-system effect: all-signal PF 0.829->0.865 (OOS .834->.889); max-2-concurrent portfolio PF 0.809->0.853 (OOS .801->.882). Still < 1. Details: confirm_test_out.txt, integration_ab.txt |
| `climax` = one huge-volume bar + reversal bar | Climax is a repeated 2-3 bar high-volume cluster, then a fast break; and the book's "selling climax" is the insiders' perspective (at tops) — reverse of common naming | Book-faithful version coded as `c_climax_cl` (PF 0.45, disabled). Old `climax` kept (with confirmation) |
| `no_demand` / `no_supply` are Wyckoff canon | "No demand" appears only as a test of demand after distribution (p105-107); `no_supply` not a named signal | Left as is: vpa `no_demand` is the best performer (PF 1.26, OOS 1.34, n382) although not book-faithful; `c_nodemand_bk` (book version) PF 0.90 disabled |
| `upthrust` = shooting-star alias; `shakeout` | Book only mentions these in schematics; shooting star needs volume + S/R (p132-142) | Left; `c_star_sr` coded/disabled |
| `test`: low-volume dip below 10-bar low after stopping volume | Test needs prior accumulation, narrow body, deep wick, low volume, back into the heavy-volume zone (p100-108) | Book-faithful `c_test_bk` coded (PF 0.81, disabled); vpa `test` kept |
| Breakouts (`valid_break`): numeric thresholds | Needs pivot-defined congestion, clear water, rising volume; stop on the opposite side of congestion — often wider than the $2 cap allows | `c_brk*` coded (disabled) |
| All thresholds | Book has none; "art not science" | Documented; thresholds are mine |
