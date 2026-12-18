# Round 5: longer holds, bigger accounts, vs buy-and-hold (research only, nothing live)

Data: Robinhood daily bars, split-adjusted price only (no dividends for anything, SPY included), 2011 to Dec 16 2026. Universe: 88 stocks from the ~2014 S&P 100 list that still trade, plus 28 ETFs. Rules and hold time for each strategy were picked on 2012-2024 at $10,000 by risk-adjusted return (Sharpe); everything below is Jan 2 2025 to Dec 16 2026, which was not used to pick anything. Whole shares, cost max($0.01, 0.05%) per share per side, settled cash only, orders at the next open. Swing strategies use the live rules scaled to the account (loss per trade 6.25% of day-start cash, order up to 93.75%, 10% daily cap).

Benchmarks over the same period, bought once on Jan 2 2025: SPY +17.0% at $5,000-$10,000 (worst drop 18%), +10.6% at $1,000, nothing at $500 or less (one share costs more). SPUS +20.1% at $1,000-$10,000 (worst drop 23%), +19.2% at $500, nothing at $32.

| Strategy (source) | Picked hold | 2025-26 at $10k | Worst drop | 3 stretches up | 2012-24 Sharpe (SPY 0.80) |
|---|---|---|---|---|---|
| Asset rotation, top 3 of 10 ETFs by 6-month return (Faber) | 2 weeks | +17.9% | 11.7% | 2/3 | 0.68 |
| Connors RSI(2), stocks | 1 week | +11.7% | 20.2% | 2/3 | 0.30 |
| Low volatility, 10 calmest stocks (Baker, Blitz) | 3 days | +8.1% | 8.9% | 2/3 | 0.73 |
| SPY above its 200-day average, else cash (Faber) | 1 week | +5.1% | 12.5% | 2/3 | 0.85 |
| Dual momentum (Antonacci) | 3 days | +4.3% | 9.9% | 1/3 | 0.83 |
| Momentum 12-1, top 10 stocks (Jegadeesh-Titman) | 3 days | +0.6% | 27.9% | 2/3 | 0.83 |
| Turtle System 1 | 2 weeks | +0.2% | 47.3% | 1/3 | 0.32 |
| Double Seven | 1 month | -0.4% | 28.1% | 0/3 | 0.44 |
| Short-term reversal, 10 worst stocks of the week | 3 months | -5.3% | 24.8% | 3/3 | 0.71 |
| Sector rotation, top 3 of 9 sectors | 3 months | -13.8% | 18.4% | 1/3 | 0.81 |
| Holy Grail | 1 month | -33.9% | 35.1% | 0/3 | 0.27 |

No strategy beat buying and holding SPUS (+20.1%) after costs, and none beat SPY on risk-adjusted return in 2012-2024 by a margin that matters. Strategies that trade every 3-5 days did worst after costs on average; results swing a lot with the account size and the rebalance day, which is a sign of noise.

Survivorship check: from Nov 2021 to Dec 2026 the 47-stock list the live bot scans fell 22% on an equal-weight basis while SPY rose 51%, and the 88-stock list rose 43%. So the live list is not flattered by hindsight; it is a weak list.

Not tested: post-earnings drift (Robinhood only gives the last 8 quarters of earnings, so there's no 2012-2024 period to pick rules on).
