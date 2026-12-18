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
