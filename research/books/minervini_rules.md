# Mark Minervini — Drive: FxAIContext/minervini
Books found: *Trade Like a Stock Market Wizard* (primary; page numbers = PDF pages), *Think & Trade Like a Champion* (2017 + second copy), *Momentum Masters*, *Mindset Secrets for Winning*. All text-extractable (pdftotext). Code: /workspace/books_rules.py (`m_*`).

## Book rules
1. **Trend Template** (p94), 8 criteria: price > 150- and 200-day MA; 150 > 200; 200 rising >=1 month; 50 > 150 > 200; price > 50; price >=30% above 52-week low; within 25% of 52-week high; strong relative strength. Stock-specific (30% above low is meaningless in FX).
2. **VCP / SEPA** (ch10 p213-218): a series of successive price contractions (each smaller than the last, typically 2-4), volume drying up on the right side, then buy as price breaks the pivot point on expanding volume (p218).
3. Risk: cut losses at <= 7-8% (10% max), target >= 2:1 (p293). Livermore "pivotal point" idea in the same chapters.
4. Position sizing, mindset, pyramiding, selling into strength — not mechanical for our fixed-risk system.

## Rules as coded
- `m_vcp`: DAILY Trend Template (adapted: 252-day top-quarter instead of 30%/25% criteria) + three successive 5-bar contractions (each <0.75x previous) + 5-bar volume dry-up + close above 10-bar pivot on vr>=1 with strong close; stop = tight-area extreme; R 2.0. `m_vcp_r3`: R 3.0.

## Backtest
| pattern | n | PF | IS PF | OOS n | OOS PF |
|---|---|---|---|---|---|
| m_vcp | 46 | 0.83 | 0.86 | 27 | 0.81 |
| m_vcp_r3 | 46 | 0.72 | 0.49 | 27 | 0.89 |
Sample is far too small (46 trades over 8 years x 9 symbols) to conclude anything; negative -> **disabled**. (Separately, vpa.py's own `vcp` pattern with the Coulling-style confirmation bar scores PF 1.149, n157, IS 1.20 / OOS 1.09 n70 — now live via vpa.CONFIRM; OOS n<100 so it is not strictly past the bar.)
