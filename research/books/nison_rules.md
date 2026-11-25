# Steve Nison — Drive: FxAIContext/nison
Book: *Japanese Candlestick Charting Techniques: A Contemporary Guide to the Ancient Investment Techniques of the Far East*, 2nd ed. (two files: candlestick_2001.pdf scanned/no text layer; candlestick_contemporary.pdf scanned + .epub). OCR was not run on the scanned Nison PDFs; the **epub text** of the contemporary guide was used, so citations are chapter/section, not page. Code: /workspace/books_rules.py (`n_*`).

## Book rules (Contemporary Guide, ch4-6)
- Every reversal pattern needs a definable prior trend (ch4 "three criteria"); location at support/resistance strengthens it; volume/confirmation matter. Candlesticks are an entry/exit-timing tool, to be combined with Western technicals (convergence chapters).
- Hammer / hanging man: lower shadow >=2x real body, small body at top of range, little/no upper shadow; hammer after a decline, hanging man after a rally and **must be confirmed** by the next bar closing below the real body (ch4).
- Engulfing (ch4, "The Engulfing Pattern"): second real body engulfs the first, opposite colour, after a trend; stop beyond the pattern extreme (Exh 4.15-4.17).
- Piercing / dark-cloud cover: close beyond 50% of the prior real body (ch4).
- Morning / evening star: long candle, small-body star, third candle closing beyond the midpoint of the first (ch5). Shooting star: small body at the low, upper shadow >=2x body after a rally (ch5).
- Harami, tweezers, three white soldiers / three black crows (ch6).

## Rules as coded
`n_engulf(_loc)`, `n_hammer(_loc)`, `n_hangman` (confirmed), `n_star(_loc)`, `n_mstar`, `n_pierce`, `n_harami`, `n_soldiers`, `n_tweezer`; `_loc` = additionally at a 20-bar extreme. Prior trend = 5-bar slope + >=0.8 ATR move; R 1.5; stop beyond the pattern extreme. FX has no opening gaps on 24h hourly bars, so gap criteria are dropped.

## Backtest (cost-inclusive, hourly; all n in the thousands)
| pattern | n | PF | OOS PF |
|---|---|---|---|
| n_engulf / _loc | 8299 / 3277 | 0.773 / 0.767 | 0.792 / 0.783 |
| n_hammer / _loc | 4023 / 2589 | 0.773 / 0.783 | 0.817 / 0.818 |
| n_hangman | 1866 | 0.782 | 0.784 |
| n_star / _loc | 4086 / 2727 | 0.772 / 0.792 | 0.833 / 0.861 |
| n_mstar | 2635 | 0.821 | 0.849 |
| n_pierce | 5933 | 0.794 | 0.881 |
| n_harami | 2725 | 0.794 | 0.779 |
| n_soldiers | 5969 | 0.836 | 0.800 |
| n_tweezer | 13576 | 0.795 | 0.842 |
All sit at or below the random-entry control (PF 0.816): hourly candlestick patterns carry no cost-beating edge here -> all **disabled** (coded).
