# Backtest of the live routine

Not used by any scheduled run. Nothing here places orders or changes the live config.

`backtest.py` replays ROUTINE.md on Robinhood 5-minute bars (regular hours, split-adjusted)
for all 47 CANDIDATES, 203 trading days from 2026-03-02 to 2026-12-17. Robinhood has no
5-minute history before about March 2026.

## How to rerun

1. Pull `get_equity_historicals` (interval `5minute`) for the CANDIDATES in two-week chunks
   (a bigger request is too large for the connector) and save each response to `raw/`.
2. `python3 consolidate.py raw` writes `bars.pkl`.
3. `python3 backtest.py` writes `results.json` (and `trades_base.json`).

## Assumptions

- Each run sees only completed bars. It acts on the open of the next bar (about 5 minutes
  after the run starts); `delay 0` acts at the run's own minute.
- Costs per side: max($0.01, 0.05 % of the price) on market buys, stop fills and the 3:50
  sell. A take-profit fills at the target only if a bar trades a cent through it. A bar that
  touches both stop and target counts as the stop. Every result is also run at 0x and 2x costs.
- The earnings-date skip and the Yahoo price check are not replayed (no history for them).
- "live": starts with $32 settled cash, T+1 settlement, whole shares, $2 max loss, $30 max
  order, 5 % cash buffer, daily loss cap 10 % of the day's starting settled cash.
- "raw": the same signals at $1,000 a trade with no cash or loss limits, to judge the edge.

## Result (base costs, 5-minute delay)

| view | trades | win rate | avg per trade | total |
| --- | --- | --- | --- | --- |
| live from $32 | 407 | 35 % | -$0.036 | $32.00 -> $17.30 |
| raw, all runs | 7,343 | 36 % | -0.34 R | -$24,370 at $1,000/trade |
| raw, 9:50 run only | 859 | 41 % | -0.25 R | |
| raw, 10:20-2:20 runs | 6,484 | 35 % | -0.35 R | |

With zero trading costs the raw signal is still -0.12 R a trade (9:50 only: -0.09 R).
Every month from March to December is negative after costs. A 2R or 3R target, or no
target at all, does not change the picture at the 9:50 run.

## Round 2: tweaks and swing candidates (Dec 18)

Settings picked on the early part, judged only on the later part. Raw view at $1,000 a trade.

Day-trade tweaks (`daytweaks.py`), picked on Mar-Jul 2026, judged on Aug 3 - Dec 17 2026:

| variant | trades | win | per trade | total | $32 account |
| --- | --- | --- | --- | --- | --- |
| as live | 3,196 | 33 % | -$4.07 | -$13,009 | $24.40 |
| 9:50 only | 392 | 38 % | -$3.90 | -$1,527 | $28.64 |
| 0.5 ATR stop, >$10, >$100M/day | 1,112 | 39 % | -$2.38 | -$2,649 | $27.82 |
| limit entries | 2,987 | 32 % | -$3.23 | -$9,635 | $24.97 |
| SPY above its open | 2,047 | 35 % | -$3.76 | -$7,688 | $27.86 |
| all four | 121 | 39 % | -$1.17 | -$141 | $33.60 |

Swing, max 3 days (`swing.py`, daily bars), picked on Nov 2021 - Dec 2024, judged on
Jan 2025 - Dec 17 2026:

| candidate | trades | win | per trade | total | max drawdown | $32 account |
| --- | --- | --- | --- | --- | --- | --- |
| pullback: RSI(2) < 5, above 50-day avg, sell on bounce or day 3 | 189 | 59 % | +$2.74 | +$517 | $743 | $47.47 (worst drop 20 %) |
| breakout: 20-day high, 2.5 ATR stop, sell day 3 | 1,061 | 46 % | +$1.05 | +$1,110 | $2,837 | $33.02 (worst drop 34 %) |

Both swing results are within noise (t = 0.7 and 0.4). Every swing variant made money in
2023 and 2025 and lost in 2022, 2024 and 2026. The candidate list was chosen in Dec 2026
(survivorship bias). The S&P 500 (SPY) rose 23 % over the same out-of-sample period.

## Round 3: five well-known strategies, live limits, $32 start

Same data (daily bars 2021-11 to 2026-12-17, the 47 stocks the live scanner uses), every trade held at most 3 trading days, $1 to $28 stocks, live caps applied ($30 per order, $2 max loss per trade, 10% daily loss cap, 5% cash buffer, settled cash only). Costs: max($0.01, 0.05%) per side. Code: `famous.py`, numbers: `famous_results.json`.

| Strategy (source) | In-sample 2021-11..2024 | Out-of-sample 2025..Dec 17 2026 | 2026 alone | Whole period |
|---|---|---|---|---|
| Opening range breakout (Crabel), the live routine | see round 1 | Aug to Dec 2026: $32 to $24.40 | | $32 to $17.30 (Mar to Dec 2026) |
| Connors RSI(2) | $32 to $16.33 | $32 to $39.45 | $32 to $23.24 | $32 to $22.67 |
| Bollinger band reversion (20, 2) | $32 to $26.74 | $32 to $21.00 | $32 to $24.21 | $32 to $15.09 |
| Turtle System 1 (20-day breakout, 2N stop, 10-day low exit) | $32 to $35.28 | $32 to $44.69 | $32 to $26.91 | $32 to $65.21 |
| Raschke Holy Grail (ADX 30, EMA20 pullback) | $32 to $14.60 | $32 to $46.94 | $32 to $44.99 | $32 to $13.98 |

Each year is run from a fresh $32. Turtle by year: 2022 $26.63, 2023 $23.69, 2024 $34.59, 2025 $48.35, 2026 $26.91. Holy Grail by year: 2022 $31.73, 2023 $27.93, 2024 $15.57, 2025 $34.71, 2026 $44.99.

Reading: Holy Grail has the best out-of-sample number but loses money over the whole period, so its out-of-sample result looks like luck. Turtle is the only one that makes money over the whole period, but it lost in 3 of 5 years, including 2026. The 47-stock list was chosen in Dec 2026, so every result is somewhat flattered (survivorship).

## Round 4: ten well-known strategies, ranked (nothing live changed)

`famous10.py` adds Double Seven (Connors), Turtle System 2, MACD crossover (Appel), NR7 breakout (Crabel) and the volatility breakout (Larry Williams) to the round 3 list, and runs the live opening range breakout on its own held-back months. Same limits, costs and 3-day hold. Held back: Jan 2025 to Dec 17 2026 (the live routine: Aug 3 to Dec 17 2026), split into three stretches, each from a fresh $32.

| Rank | Strategy | Held-back trades | Win | Avg/trade | $32 ends at | Worst drop | Stretches up | Before 2025 ($32 ends at) |
|---|---|---|---|---|---|---|---|---|
| 1 | Double Seven | 269 | 49% | +$0.11 | $62.28 | $11.03 | 2/3 | $9.45 |
| 2 | Holy Grail | 68 | 51% | +$0.22 | $46.94 | $10.16 | 3/3 | $14.60 |
| 3 | Turtle System 1 | 216 | 44% | +$0.06 | $44.69 | $10.40 | 1/3 | $35.28 |
| 4 | Connors RSI(2) | 167 | 56% | +$0.05 | $39.45 | $10.10 | 2/3 | $16.33 |
| 5 | Turtle System 2 | 142 | 41% | +$0.02 | $34.79 | $15.83 | 2/3 | $39.57 |
| 6 | MACD crossover | 153 | 46% | -$0.01 | $29.87 | $13.09 | 1/3 | $23.63 |
| 7 | Opening range breakout (live) | 218 | 31% | -$0.03 | $24.40 | $8.33 | 0/3 | n/a |
| 8 | Bollinger reversion | 139 | 42% | -$0.08 | $21.00 | $17.75 | 0/3 | $26.74 |
| 9 | Williams volatility breakout | 397 | 59% | -$0.04 | $17.77 | $32.32 | 1/3 | $6.10 |
| 10 | NR7 breakout | 233 | 27% | -$0.11 | $5.78 | $25.42 | 0/3 | $2.61 |

Only Turtle System 1 and 2 make money both before 2025 and in the held-back period. Only Holy Grail made money in the last stretch (May to Dec 2026).
