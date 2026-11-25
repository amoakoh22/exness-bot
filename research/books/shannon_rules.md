# Brian Shannon — *Technical Analysis Using Multiple Timeframes* (Drive: FxAIContext/shannon, 198 pp)

The PDF is image-only; it was OCR'd with rapidocr (/workspace/books/fxaicontext/shannon/multiple_timeframes.txt; occasional typos). Page numbers = PDF pages. Code: /workspace/books_rules.py (`s_*`); backtest research/books/backtest_books.py.

## Book rules
1. Trade only with the larger-timeframe trend; timeframes are a hierarchy (primary / intermediate / trigger) and a trade is "aligned" when all agree (ch10-12, p100-128).
2. Trend definition: moving averages stacked (10>20>50) and all rising, price above them; MA crossovers = indecision, stand aside (p102). Four stages (accumulation / participation / distribution / decline); only participate in Stage 2 (p124).
3. Entry on the short timeframe: wait for a **higher low**, then buy the **first higher high** ("first higher high after a higher low"); stop just below the most recent higher low (p120, p124).
4. Reward:risk target 1:3 (p163). He then scales out and trails the stop (not usable in our fixed-SL/TP system, so skipped).

## Rules as coded
- `s_align_hh`: 4H EMA10>20>50 all rising & price>EMA10; 1H higher low (2-bar fractal); trigger = 1H close breaks last swing high; stop = last swing low; R 1.5. Mirror SELL.
- `s_align_hh3`: same with Shannon's 1:3 R.

## Backtest (cost-inclusive)
| pattern | n | PF | IS PF | OOS n | OOS PF |
|---|---|---|---|---|---|
| s_align_hh | 1923 | 0.892 | 0.913 | 1069 | 0.875 |
| s_align_hh3 | 1923 | 0.961 | 0.964 | 1069 | 0.959 (BUY OOS 1.04; win rate only 27%) |
Neither clears PF 1.0 overall -> **disabled** (coded). The best-looking variants (4H-trend gate etc.) are post-hoc and were not integrated.
