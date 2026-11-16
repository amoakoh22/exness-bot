# strategy_v2 research — Nov 9 2026 — RESULT: NOTHING PASSES

Data: Dukascopy 1H BID bars, 2015-01-01 .. 2026-11-09, 11 FX symbols (EURUSD GBPUSD USDJPY AUDUSD NZDUSD USDCAD USDCHF EURJPY GBPJPY EURGBP AUDJPY) + XAUUSD.
Walk-forward: parameters chosen on IS 2015-01..2022-01 (~60%), reported OOS 2022-02..2026-11. Entry = next 1H bar open; costs = spread per symbol
(EURUSD 1.0, GBPUSD 1.3, USDJPY 1.2, AUDUSD 1.2, others 1.5-2.0 pips); 0.01 lot; trade skipped if spread-inclusive risk > $2.

## Binding constraint
At 0.01 lot the $2 cap allows a stop of only ~18 pips on xxxUSD pairs, ~14 pips on EURGBP/USDCHF, ~26-29 on JPY/CAD.
Gold: $2 cap -> $1.60 stop vs median 1H range $14.2 (price ~$4,120) -> untradeable under the rules.
So every "daily" idea has to use an intraday-sized stop; that is what kills them.

## Configs tested (all pooled over 11 FX symbols)
## Table 1 — grid families (IS-selected config, pessimistic SL-first intrabar rule)
| family | configs | best-IS config | IS PF | OOS trades | OOS PF | OOS exp $/trade | OOS max DD $ | OOS PF w/ 2-slot cap | syms + OOS | P(hit $14 in 100 trades) |
|---|---|---|---|---|---|---|---|---|---|---|
| lorb | 360 | `{"last_h": 11, "slmode": "range", "R": 1.5, "exit_h": 20, "trend": ["tsmom", 20]}` | 0.954 | 737 | 0.839 | -0.128 | 116.41 | 0.828 | 4/11 | 0.925 |
| dtrend | 576 | `{"kind": "sma", "N": 20, "entry_h": 7, "slp": 18, "R": null, "hold": 2}` | 0.975 | 11247 | 0.929 | -0.086 | 1226.57 | 0.759 | 3/11 | 0.97 |
| dbreak | 96 | `{"first_h": 7, "last_h": 12, "slp": 18, "R": 2.5, "trend": ["sma", 200]}` | 0.927 | 3721 | 0.946 | -0.05 | 265.67 | 0.936 | 4/11 | 0.867 |
| dmr | 108 | `{"lo": 5, "regime": 0, "slp": 18, "R": null, "hold": 3, "hi": 95}` | 1.0 | 1585 | 0.9 | -0.125 | 223.63 | 0.87 | 2/11 | 0.946 |
| asiafade | 54 | `{"bbk": 2.0, "slp": 8, "tpmode": "mid", "R": 1.0, "hours": [22, 23]}` | 1.154 | 599 | 0.946 | -0.028 | 70.27 | 0.827 | 4/11 | 0.891 |

Across all 1,302 grid configs (incl. 108 symmetric-RSI dmr reruns): zero had IS PF > 1.2; zero had OOS PF > 1.2 with n >= 60; none had both IS and OOS PF > 1.0 except one asiafade cfg (bbk2.5 SL18 R1.5: IS 1.09 / OOS 1.09, n=160 OOS).
Optimistic bound (TP-first intrabar, BT_ORDER=tp): lorb/dtrend/dbreak/dmr still 0 configs with IS PF > 1.2. Only asiafade @22-23 UTC (rollover hour) cleared 1.2 (best OOS 1.22-1.26, n 160-599).

## Table 2 — asiafade survivor re-run on Dukascopy M1 BID+ASK (real spreads + 0.5 pip Exness markup, minute-resolved exits), 9 of 11 symbols
symbols: ['AUDUSD', 'EURGBP', 'EURJPY', 'EURUSD', 'GBPJPY', 'GBPUSD', 'USDCAD', 'USDCHF', 'USDJPY'] | median entry spread (pips incl markup): {'AUDUSD': 1.7, 'EURGBP': 1.7, 'EURJPY': 1.6, 'EURUSD': 1.0, 'GBPJPY': 3.1, 'GBPUSD': 1.8, 'USDCAD': 2.1, 'USDCHF': 2.0, 'USDJPY': 1.1}
 bbk  slp   R  is_n  is_pf  oos_n  oos_pf  oos_exp  oos_dd
 2.0    8 1.0   641  0.922    417   0.618   -0.162   79.38
 2.0    8 1.5   641  0.924    417   0.676   -0.152   71.67
 2.0   12 1.0   624  0.872    405   0.800   -0.110   58.91
 2.0   12 1.5   624  0.920    405   0.834   -0.101   61.64
 2.0   18 1.0   502  0.923    312   0.822   -0.122   52.74
 2.0   18 1.5   502  0.923    312   0.801   -0.150   56.18
 2.5    8 1.0   193  0.902    124   0.518   -0.221   27.41
 2.5    8 1.5   193  0.950    124   0.584   -0.208   25.75
 2.5   12 1.0   188  0.978    122   0.695   -0.181   27.22
 2.5   12 1.5   188  1.172    122   0.654   -0.232   30.15
 2.5   18 1.0   152  1.041     80   0.622   -0.289   26.23
 2.5   18 1.5   152  1.156     80   0.736   -0.205   19.94

-> collapses to OOS PF 0.52-0.83. Rejected. (AUDJPY/NZDUSD M1 fetch still running at report time; cannot rescue a 0.5-0.8 PF.)

## Table 3 — extra tests (extra_results.csv)
| test                                                    |   is_n |   is_pf |   oos_n |   oos_pf |   oos_exp |   oos_dd |   avg_risk |
|:--------------------------------------------------------|-------:|--------:|--------:|---------:|----------:|---------:|-----------:|
| cap-stop trend sma50 hold2d R=None                      |  19717 |   0.892 |   13659 |    0.901 |    -0.142 |  2067.48 |       2    |
| cap-stop trend sma50 hold2d R=3                         |  19717 |   0.917 |   13659 |    0.899 |    -0.136 |  1925.29 |       2    |
| cap-stop trend sma50 hold5d R=None                      |  19737 |   0.886 |   13659 |    0.903 |    -0.153 |  2433.34 |       2    |
| cap-stop trend sma50 hold5d R=3                         |  19737 |   0.925 |   13659 |    0.911 |    -0.126 |  1800.36 |       2    |
| cap-stop trend sma50 hold10d R=None                     |  19737 |   0.851 |   13659 |    0.851 |    -0.249 |  4126.97 |       2    |
| cap-stop trend sma50 hold10d R=3                        |  19737 |   0.924 |   13659 |    0.907 |    -0.133 |  1903.5  |       2    |
| cap-stop trend sma200 hold2d R=None                     |  18342 |   0.948 |   13660 |    0.873 |    -0.181 |  2652.52 |       2    |
| cap-stop trend sma200 hold2d R=3                        |  18342 |   0.945 |   13660 |    0.896 |    -0.14  |  2011.59 |       2    |
| cap-stop trend sma200 hold5d R=None                     |  18362 |   0.949 |   13660 |    0.88  |    -0.19  |  3483.8  |       2    |
| cap-stop trend sma200 hold5d R=3                        |  18362 |   0.948 |   13660 |    0.908 |    -0.131 |  1942.82 |       2    |
| cap-stop trend sma200 hold10d R=None                    |  18362 |   0.906 |   13660 |    0.851 |    -0.248 |  4937.58 |       2    |
| cap-stop trend sma200 hold10d R=3                       |  18362 |   0.948 |   13660 |    0.906 |    -0.135 |  1997.2  |       2    |
| cap-stop trend tsmom60 hold2d R=None                    |  19613 |   0.895 |   13659 |    0.872 |    -0.183 |  2691.76 |       2    |
| cap-stop trend tsmom60 hold2d R=3                       |  19613 |   0.902 |   13659 |    0.876 |    -0.169 |  2362.56 |       2    |
| cap-stop trend tsmom60 hold5d R=None                    |  19633 |   0.907 |   13659 |    0.865 |    -0.214 |  3437.02 |       2    |
| cap-stop trend tsmom60 hold5d R=3                       |  19633 |   0.908 |   13659 |    0.883 |    -0.168 |  2351.66 |       2    |
| cap-stop trend tsmom60 hold10d R=None                   |  19633 |   0.87  |   13659 |    0.838 |    -0.271 |  4726.82 |       2    |
| cap-stop trend tsmom60 hold10d R=3                      |  19633 |   0.907 |   13659 |    0.88  |    -0.174 |  2436.58 |       2    |
| cap-stop trend donch20 hold2d R=None                    |  14535 |   0.897 |   10401 |    0.906 |    -0.135 |  1547.88 |       2    |
| cap-stop trend donch20 hold2d R=3                       |  14535 |   0.914 |   10401 |    0.887 |    -0.153 |  1745.81 |       2    |
| cap-stop trend donch20 hold5d R=None                    |  14550 |   0.902 |   10401 |    0.89  |    -0.174 |  2272.16 |       2    |
| cap-stop trend donch20 hold5d R=3                       |  14550 |   0.925 |   10401 |    0.897 |    -0.147 |  1724.25 |       2    |
| cap-stop trend donch20 hold10d R=None                   |  14550 |   0.876 |   10401 |    0.843 |    -0.262 |  3608.18 |       2    |
| cap-stop trend donch20 hold10d R=3                      |  14550 |   0.924 |   10401 |    0.89  |    -0.159 |  1855.77 |       2    |
| cap-stop trend donch55 hold2d R=None                    |  13613 |   0.876 |   10071 |    0.857 |    -0.205 |  2102.57 |       2    |
| cap-stop trend donch55 hold2d R=3                       |  13613 |   0.886 |   10071 |    0.887 |    -0.152 |  1603.03 |       2    |
| cap-stop trend donch55 hold5d R=None                    |  13627 |   0.899 |   10071 |    0.844 |    -0.248 |  2779.02 |       2    |
| cap-stop trend donch55 hold5d R=3                       |  13627 |   0.904 |   10071 |    0.896 |    -0.149 |  1575.05 |       2    |
| cap-stop trend donch55 hold10d R=None                   |  13627 |   0.866 |   10071 |    0.816 |    -0.309 |  3875.5  |       2    |
| cap-stop trend donch55 hold10d R=3                      |  13627 |   0.905 |   10071 |    0.892 |    -0.156 |  1645.05 |       2    |
| UNCAPPED trend sma50 1.0xATR R2 hold5                   |  19737 |   0.898 |   13659 |    0.911 |    -0.318 |  4987.6  |       7.62 |
| UNCAPPED trend sma50 2.0xATR RNone hold10               |  19737 |   0.846 |   13659 |    0.887 |    -0.62  | 10131    |      15.11 |
| UNCAPPED trend sma50 1.5xATR R3 hold10                  |  19737 |   0.866 |   13659 |    0.888 |    -0.582 |  9294.39 |      11.36 |
| UNCAPPED trend sma200 1.0xATR R2 hold5                  |  18362 |   0.941 |   13660 |    0.904 |    -0.34  |  6477.51 |       7.53 |
| UNCAPPED trend sma200 2.0xATR RNone hold10              |  18362 |   0.903 |   13660 |    0.856 |    -0.8   | 15658.2  |      14.93 |
| UNCAPPED trend sma200 1.5xATR R3 hold10                 |  18362 |   0.924 |   13660 |    0.879 |    -0.63  | 13706    |      11.23 |
| UNCAPPED trend tsmom60 1.0xATR R2 hold5                 |  19633 |   0.922 |   13659 |    0.9   |    -0.355 |  6192.6  |       7.61 |
| UNCAPPED trend tsmom60 2.0xATR RNone hold10             |  19633 |   0.884 |   13659 |    0.871 |    -0.711 | 12462.2  |      15.09 |
| UNCAPPED trend tsmom60 1.5xATR R3 hold10                |  19633 |   0.9   |   13659 |    0.886 |    -0.593 | 11280    |      11.35 |
| UNCAPPED trend donch55 1.0xATR R2 hold5                 |  13627 |   0.923 |   10071 |    0.85  |    -0.551 |  6085.8  |       7.7  |
| UNCAPPED trend donch55 2.0xATR RNone hold10             |  13627 |   0.903 |   10071 |    0.818 |    -1.032 | 12142.7  |      15.27 |
| UNCAPPED trend donch55 1.5xATR R3 hold10                |  13627 |   0.909 |   10071 |    0.823 |    -0.949 | 10864.7  |      11.48 |
| USD-basket TSMOM20 filter + sma50 cap-stop hold2 RNone  |   9168 |   0.898 |    6867 |    0.895 |    -0.15  |  1072.69 |       2    |
| USD-basket TSMOM20 filter + sma50 cap-stop hold5 RNone  |   9179 |   0.864 |    6867 |    0.887 |    -0.176 |  1636.34 |       2    |
| USD-basket TSMOM20 filter + sma50 cap-stop hold5 R3     |   9179 |   0.951 |    6867 |    0.926 |    -0.105 |   754.52 |       2    |
| USD-basket TSMOM60 filter + sma50 cap-stop hold2 RNone  |   8899 |   0.877 |    6333 |    0.83  |    -0.249 |  1762.65 |       2    |
| USD-basket TSMOM60 filter + sma50 cap-stop hold5 RNone  |   8907 |   0.859 |    6333 |    0.836 |    -0.262 |  2167.77 |       2    |
| USD-basket TSMOM60 filter + sma50 cap-stop hold5 R3     |   8907 |   0.926 |    6333 |    0.848 |    -0.22  |  1446.18 |       2    |
| USD-basket TSMOM120 filter + sma50 cap-stop hold2 RNone |   7701 |   0.893 |    5435 |    0.804 |    -0.286 |  1753.85 |       2    |
| USD-basket TSMOM120 filter + sma50 cap-stop hold5 RNone |   7709 |   0.883 |    5435 |    0.801 |    -0.318 |  2278.55 |       2    |
| USD-basket TSMOM120 filter + sma50 cap-stop hold5 R3    |   7709 |   0.938 |    5435 |    0.858 |    -0.205 |  1232.69 |       2    |

UNCAPPED rows use 1-2x daily ATR stops ($7-15 risk/trade, not allowed by the $2 rule) — diagnostic only: simple daily trend-following on FX majors was also negative 2015-2026 (OOS PF 0.82-0.91).

## Baselines (baseline_results.csv)
Random direction, 08 UTC, SL15/TP15: with costs OOS PF 0.76 (pessimistic) / 0.89 (optimistic); zero-cost 0.96/1.11.
The best-IS config of each family at ZERO cost: OOS PF 0.97-1.05 (asiafade 1.19 but fails M1) => no gross edge; strategies ≈ random minus spread.
Previously (bt_slmult.py, yfinance 2y): the 4 live playbooks PF 0.80-0.92.

## Monte Carlo
mc.py bootstraps OOS trade $ P&L from $18, ruin = balance <= $14. For every IS-selected family config (2-slot capped OOS trades): P(ruin within 100 trades) = 0.87-0.97.

## Conclusion
No strategy meets OOS PF >= 1.2 with positive expectancy after costs. strategy_v2.py NOT written. Keep ENTRY_GATE disabled.
