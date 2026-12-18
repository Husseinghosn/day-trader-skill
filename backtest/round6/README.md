# Round 6: scale out on the way up, buy more on the way down (SPUS and SPY), research only

`grid.py` tests 5,184 settings: sell step 3-20%, share sold per step 10/25/50%, buy step 3-10%, share of cash used per buy 10/25/50%, cash kept for dips 0-50%, sell-everything at +25%/+50%/never, steps measured from the average cost or from the last trade. Daily closes, trades at the next open, fractional shares, cost max($0.01, 0.05%) per share per side, no interest on cash, price only. Picked on SPUS Jan 2020-Dec 2024 and SPY 2012-2024; judged on Jan 2 2025-Dec 16 2026, $10,000.

| Setting | Before 2025 | 2025-26 | Worst drop 2025-26 | Trades | Cash idle |
|---|---|---|---|---|---|
| Hold SPUS | +110% | +20.2% | 23.0% | 1 | 0% |
| Best on SPUS: sell 10% at every +20% above cost, buy with 25% of cash at 3% under cost, keep 30% cash, sell all at +50% | +137% | +24.0% | 20.8% | 31 | 11% |
| Same, without the sell-all at +50% | +93% | +24.0% | 20.8% | 31 | |
| Same settings on SPY 2012-2024 | +211% (hold +359%) | +20.2% | | | |
| Hold SPY | +359% | +18.1% | 19.0% | 1 | 0% |
| Best on SPY: sell 10% at every +15% from the last trade, buy with 50% of cash at -3%, no reserve, sell all at +50% | +412% | +18.8% | 19.0% | 7 | 5% |

Only 94 of 5,184 settings beat holding SPUS before 2025, and 1 of 5,184 beat holding SPY over 2012-2024. The SPUS edge before 2025 came from one sell-everything in 2021 and the rebuy in 2022; the 2025-26 edge came mostly from buying the April 2025 dip with the cash reserve.

Tax: the best SPUS setting realized about $200 of short-term and $344 of long-term gains on $10,000 in 2025-26; holding realized none. Inside a 401(k) or IRA that doesn't matter.
