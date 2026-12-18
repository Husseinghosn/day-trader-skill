# Settled-cash-only trading (ACTIVE since 2026-12-17)

**This rule is now part of ROUTINE.md, which is the only routine to follow. This file is
background: why the rule waited a day and what to watch.**

These are notes on a rule the account owner turned on 2026-12-17: no daily trade count, with
settled cash as the only limit on how many trades a day. It was built and pushed on
2026-12-16 (commit 7ff22ed), then reverted the same day, before any run used it, so it could
wait until the simple one-trade cycle had been proven with real money.

## The rule

- No limit on trades per day. Every trade run (hourly, 10:20 AM to 2:20 PM New York) buys
  every signal that passes the pick, one at a time, while **settled cash** covers at least
  one share.
- **Settled cash only, a must:** settled cash = the smaller of `buying_power` and
  (`cash` - `unsettled_funds`), never below 0. Unsettled sale proceeds are never used, even
  when buying power shows them; in a cash account that is a good-faith violation, and
  repeated ones get the account restricted.
- Positions from earlier runs stay open alongside new ones, each with its own OCO
  (stop-loss + take-profit).
- Skip a symbol already held, or one with a buy still open/pending (a pending buy already
  holds cash).
- Not enough settled cash for one share of the cheapest hit: report "waiting for cash to
  settle" with settled cash and unsettled funds, and stop.
- Daily loss cap stays (`max_daily_loss_pct`, 10% of the settled cash at the start of the
  day since 2026-12-18; it was a fixed $4 before): today's realized losses (from today's
  filled Robinhood orders) + the max loss at the stop of every open position + the new
  trade's max loss must not go over it. The risk check cannot see earlier runs (each run is a
  fresh container), so the routine computes the day-start settled cash and the loss used
  from Robinhood and writes them to `trader/portfolio.json`, where the risk check enforces it.
- Everything else is unchanged: x1 leverage, regular hours only, no buys after 3:30 PM, flat
  by 3:55 PM, the live-price-vs-stop rule, the $28 price cap, the price and risk checks.

## Why it waited

1. The live order path (buy, fill, OCO, 3:50 sell) had never run with real money; several
   positions with several OCOs is the harder case and should come after the simple one works.
2. At $32 it changes almost nothing: one trade uses up to $30, and the proceeds of a sale
   settle the next business day, so most days still allow one trade.
3. "Every signal" can stack one bet: signals arrive together (e.g. on 2026-12-15 several of
   the 10 breakouts were silver miners: AG, HL, KGC).
4. The strategy was unproven (one replay, +$0.10); more trades magnify the result either way.

## When to turn it on

- After 5-10 trading days where the whole live cycle worked cleanly: buy, fill, OCO placed,
  sold by 3:50, P&L reported, nothing held overnight.
- When the account is big enough (roughly $100+) for settled cash to cover a second trade.
- Suggested middle step first: 2 trades a day, at most one stock per sector/industry.
- Worth adding then: a cap on open positions or on the total at risk across them, and the
  one-per-sector rule, so the same bet is not bought several times.

## How to turn it on

1. Config `trader-budget/config.robinhood.example.json`: `"max_trades_per_day": 0` and
   `"max_orders_per_day": 0` (0 means unlimited to trader-risk).
2. ROUTINE.md: re-apply commit 7ff22ed (`git revert` the revert, or apply the changes below).
3. Update the hourly trade-run scheduled task's prompt (text below).
4. Watch the first days' 3:50 PM reports: every position held must be sold.

### ROUTINE.md changes (from 7ff22ed)

- Intro: trade runs "each buying every signal that settled cash can pay for".
- The pick, step 3: "Go down the hits in the order listed. A hit is a buy if it is priced at
  most $28, is not already held, and passes 4-7. Trade runs buy every such hit, one at a time,
  while settled cash covers at least one share."
- Trade runs, step 1 replaced: the "No daily trade count. Settled cash is the only limit"
  rules above (pending buys, skip held symbols, waiting for cash to settle, daily loss cap).
- Trade runs, step 3: "For each buy, one at a time: ticket.py show ..." (same live steps).
- Trade runs, new step 4: after each buy re-read `get_accounts` / `get_portfolio`, recompute
  settled cash, rewrite `trader/portfolio.json` (cash and held positions), continue with the
  next hit from step 3 of the pick (its own price check, live-price re-plan, sizing and risk
  check). Stop when no hits remain, settled cash no longer covers one share, or at 3:30 PM.
- Trade runs, new step 5: report every buy (symbol, shares, fill, stop, target) and the
  settled cash left.
- Afternoon run (live): for EVERY position held, cancel its OCO, check
  `shares_available_for_sells`, market sell all shares; report each fill and the day's
  total P&L.
- Backup flatten (live): the same for every position held.
- Never list: drop "more than one entry a day"; add "Buy more than settled cash covers.
  There is no daily trade count; settled cash is the limit."

### Trade-run scheduled task prompt (to use then)

> Run a TRADE RUN of the Day Trader routine (these runs repeat every hour, 10:20 AM to 2:20
> PM New York time).
> 1. Clone the public repo (no token needed): git clone --depth 1
>    https://github.com/Husseinghosn/day-trader-skill and work inside it.
> 2. Read ROUTINE.md in it and follow its "Setup", "The pick" and "Trade runs, every hour,
>    10:20 AM to 2:20 PM ET" sections exactly, then "Report".
> 3. There is NO limit on the number of trades per day. Buy every signal that passes the
>    pick, one at a time, as long as SETTLED cash covers at least one share. Settled cash only
>    is a must: settled cash = the smaller of buying_power and (cash - unsettled_funds). Never
>    use unsettled sale proceeds. Skip symbols already held or with a buy still pending. Keep
>    the daily loss cap from the config.
> 4. Obey "live_orders" ... (unchanged from the current prompt; also the account, Robinhood
>    data, Yahoo, live-price and failure-report lines).
> Finish with a 3-line summary: what happened, every buy made (or would-be buy) and the
> settled cash left, anything that needs my attention.
