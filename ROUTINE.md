# Day Trader scheduled routine

Followed by weekday scheduled runs, New York time: trade runs at 9:50 AM (right after the
first breakouts) and every hour from 10:20 AM to 2:20 PM (9:50, 10:20, 11:20, 12:20, 1:20, 2:20),
each buying every signal that settled cash can pay for, the 3:50 PM
afternoon run, and the 3:57 PM backup flatten. Each run starts in a fresh container: clone this repo, follow this file, report a short summary. Nothing is
carried between runs; the broker (Robinhood) is the record of what was traded.

## Mode

`live_orders` in `trader-budget/config.robinhood.example.json`:

- `false` (**dry run**, the default): run every step on real data, but never call
  `place_equity_order`, `place_advanced_order`, `cancel_advanced_order` or any other order
  tool. Report the trade that would have been placed and, in the afternoon, how it would have
  ended.
- `true` (**live**): place real orders on the Robinhood account the connector lets Claude
  trade (omit `account_number`; the connector picks it and rejects any other). The user turns
  this on themselves; never change it.

## Leverage: always ×1

- Buy only with your own settled cash: shares x price must be at most settled cash. No margin,
  no borrowing, no options, no short selling (the account is a cash account; keep it that way).
- Only plain common stocks from the CANDIDATES list. Never a leveraged or inverse fund (2x, 3x,
  "Ultra", "Bull/Bear", -1x, daily-reset ETFs or ETNs), even if it shows up in a scan; the
  config's `blocked` list names the common ones and trader-risk blocks them.
- If anything about an order would add leverage, do not place it; report it.

## Regular market hours only

- Place, cancel or change orders only during regular hours: 9:30 AM to 4:00 PM New York, on
  market days (no weekends or NYSE holidays; 1:00 PM on early-close days).
- Every order uses `market_hours: "regular_hours"`. Never `extended_hours` or `all_day_hours`,
  never pre-market, after-hours or overnight trading.
- New buys only inside the entry window in `trader/config.json` (9:45 AM to 3:30 PM); the
  risk check blocks anything outside it.
- Right before any `place_*` or `cancel_*` call, check the New York time. Outside regular hours:
  place nothing (a market order would queue for the next open), report it, and stop.
- The stop-loss / take-profit OCO is good-till-cancelled, so if a run is missed it still
  protects the position at the next regular-hours open; the 3:50 PM run cancels it before
  selling.

## Never hold overnight

- Every position is closed the same day it is opened. Be flat by 3:55 PM New York (1:00 PM
  early close: by 12:55 PM). No new buys after 3:30 PM, so there is always time to get out.
- The 3:50 PM run sells anything still held; a backup run at 3:57 PM sells whatever the 3:50
  run did not (it does nothing when already flat).
- If a run finds shares held from a previous day (both afternoon runs missed), selling them is
  the first thing it does once regular hours are open, at market, and no new buy is made that
  day.
- The good-till-cancelled stop-loss / take-profit is only a safety net for a missed exit, never
  a reason to hold.

## Setup (every run)

1. `git clone --depth 1 https://github.com/Husseinghosn/day-trader-skill` and work in it.
   `mkdir -p trader/state` and `cp trader-budget/config.robinhood.example.json trader/config.json`.
2. Account state from Robinhood, never from memory: `get_accounts` (the tradable account's
   `unsettled_funds`), `get_portfolio` (`cash`, `buying_power`), `get_equity_positions`,
   `get_equity_orders` for today.
   **Settled cash only:** settled cash = the smaller of `buying_power` and
   (`cash` - `unsettled_funds`), never below 0.
   **Daily loss limit, 10% of the day's settled cash:** `max_daily_loss_pct` (10) is a percent
   of the settled cash at the start of the trading day, fixed for the whole day (buys during
   the day do not shrink it). Each run starts fresh, so work it out from Robinhood every run:
   day-start settled cash = settled cash now + for every buy order today with filled quantity
   over 0, in any state (filled, partly filled, cancelled): filled quantity x average fill
   price, from today's `get_equity_orders`. Nothing else is added: not still-open buys (that
   can only make the limit smaller, the safe side), not sells (their proceeds are unsettled).
   At 9:50 AM, before any buy, it is just settled cash now. Limit = 10% of it, rounded down to
   the cent (the risk check does the math).
   **Budget = the day's total settled cash** (`"budget_from_settled_cash": true`): sizing uses
   the day-start settled cash from `trader/portfolio.json` as the budget, not the config's
   fixed `budget` (kept only as a fallback number). If settled cash can't be read, write no
   portfolio and make no buy that day (size.py and the risk check both refuse).
   **Loss used today** (`day_loss_used_usd`, a number, 0 or more; write `0` when there is
   nothing, never leave it out: the risk check blocks every buy without it) = the sum of:
   - realized losses: for each symbol traded today, per round trip (a buy and the sale that
     closed it), buy cost minus net sale proceeds when that is a loss. Gains do not offset
     losses.
   - for every position held now: shares x (average cost - the stop of its open OCO), at
     least 0. A position with no open OCO counts at its full cost (shares x average cost).
   - for every buy order still open from an earlier run: its full cost (quantity x price).
   Write `trader/portfolio.json` as
   `{"cash": <settled cash>, "day_start_settled_cash": <day-start settled cash>,
   "day_loss_used_usd": <loss used today>, "positions": [{"ticker": "F", "shares": 2}]}`, so
   sizing and the risk check can only spend settled money and the risk check enforces the
   daily loss limit. Report settled cash, unsettled funds, day-start settled cash, the daily
   loss limit and the loss used today every run.
3. "Now" below is the current New York time as `YYYY-MM-DD HH:MM`. Today's 9:30 AM New York
   in UTC is 14:30Z in winter (EST) and 13:30Z in summer (EDT).

Market data comes from **Robinhood** (`get_equity_historicals`, `get_equity_quotes`,
`get_earnings_calendar`). Yahoo is only the optional cross-check in the price check. If Yahoo
answers 429 or refuses, never retry it with a browser user-agent or any disguise.

## The pick (same steps in both runs)

Given a cutoff time T (now in a trade run; the afternoon dry run replays it with T = 10:20):

1. Bars: `get_equity_historicals` for all CANDIDATES (one call), `interval: "5minute"`,
   `start_time` today 9:30 AM New York in UTC, `end_time` T in UTC. Save the whole response to
   `trader/rh_bars.json`, then `python3 trader-rhdata/rhbars.py trader/rh_bars.json`.
   No bars (weekend, holiday): report "market closed", stop.
2. Scan: `python3 trader-scanner/scan.py orb --offline trader/bars --now "<today> T" --min-price 1`.
3. Go down the hits in the order listed. A hit is a buy if it is priced at most $28, is not
   already held, and passes 4-7. Trade runs buy every such hit, one at a time, while settled
   cash covers at least one share (see the trade runs). None passes: report "no trade" with
   each reason (the next trade run looks again), stop.
4. Earnings: `get_earnings_calendar` for the symbol; skip it if it reports today or before
   tomorrow's open.
5. `python3 trader-entry/entry.py check SYM --offline trader/bars --now "<today> T" --write`
   must say TRIGGERED, then `python3 trader-exit/exit.py plan --stop or-mid --target 1R --write`.
6. Trade runs only: `get_equity_quotes [SYM]`, save to `trader/rh_quotes.json`, run
   `python3 trader-pricecheck/pricecheck.py --rh trader/rh_quotes.json --yahoo-optional`
   (FLAGGED: skip it).
7. Trade runs only, **live price vs. stop**: take Robinhood's live price L for SYM (the price
   pricecheck wrote to `trader/prices.json`). If L is at or below the plan's stop, skip it
   ("already below its stop") and go to the next hit. Otherwise re-plan from the live price:
   `python3 trader-exit/exit.py plan --stop or-mid --target 1R --entry L --write` (same stop,
   target = L + (L - stop)).
   **Stop at most 2% below the entry:** keep the analysis's stop (the opening-range midpoint)
   when it is within 2% of L. If it is more than 2% below L, cap it at 2%:
   `python3 trader-exit/exit.py plan --stop pct:2 --target 1R --entry L --write`
   (stop = L x 0.98, target 1R from that stop). A tighter analysis stop is kept as is; the stop
   is never moved further than 2% below the entry. From here on "stop" is this final stop.
   **Robinhood OCO minimum spread:** Robinhood rejects a stop-loss / take-profit pair whose
   prices are less than $0.10 apart (OCO_SUB_ORDER_CONSTRAINT_ERROR). If target - stop is under
   $0.10, raise the target to stop + $0.10 and re-plan:
   `python3 trader-exit/exit.py plan --stop price:<stop> --target price:<stop + 0.10> --entry L --write`.
   Never move the stop to make room (that would raise the max loss); reward:risk only goes up.
   Then `python3 trader-budget/size.py --write` and
   `python3 trader-risk/check.py` (anything but PASS, or zero shares: skip it, go to the next
   hit). Never place a ticket whose entry is a stale breakout price.

## Trade runs, every hour, 10:20 AM to 2:20 PM ET

The 9:50 AM run is a trade run too and follows this section exactly (T = now; only completed
5-minute bars count, so at 9:50 the 9:45-9:50 bar may not be in yet: if Robinhood's latest
completed bar ends at 9:45, wait one minute and fetch the bars again, once).

0. Overnight check: if Robinhood shows any equity position (shares held from a previous day),
   live: cancel its open OCO (`get_advanced_orders`, `cancel_advanced_order`), then sell all
   of it at market (`review_equity_order`, `place_equity_order`); report it and make no new
   buy today. Dry run: report it as an error (a dry run should never hold anything).
1. **No daily trade count. Settled cash is the only limit on how many trades (a must).** Every
   trade run buys every signal that passes the pick, as many as settled cash pays for, and
   positions from earlier runs today stay open alongside new ones (each with its own OCO).
   - If a buy order from an earlier run is still open/pending, wait for it (a pending buy
     already holds cash) and do not buy that symbol again; a symbol already held is skipped.
   - If settled cash is less than the price of one share of the cheapest hit, report
     "waiting for cash to settle" (with settled cash and unsettled funds) and stop. Never use
     unsettled sale proceeds, even if buying power shows them: in a cash account that is a
     good-faith violation.
   - Daily loss stays capped at 10% of the day-start settled cash (`max_daily_loss_pct`, see
     Setup step 2): today's realized losses + the max loss at the stop of every open position
     (`day_loss_used_usd`) + this trade's max loss must not go over it. The risk check blocks
     a buy that would ("daily loss:"). Over it: skip the buy, report it, stop.
2. The pick with T = now.
3. For each buy, one at a time: `python3 trader-broker/ticket.py show`.
   - Dry run: report the ticket (symbol, shares, entry, stop, target, max loss). Place nothing.
   - Live: read `get_trade_approval_setting` and report it. `python3 trader-broker/ticket.py
     standing --index 1` (records the account owner's standing approval, `live_orders: true`;
     never write a "yes" in the user's name with `approve`), then
     exactly the printed calls. **First**, before buying, `review_advanced_order` for the OCO
     (the printed stop and target, the planned quantity): if it fails or alerts, nothing has
     been bought, so skip this symbol, report why, and go back to the pick for the next hit.
     Then `review_equity_order`; any order_checks alert: stop and report;
     else `place_equity_order` with the printed ref_id. Right before placing, re-read
     `get_accounts` / `get_portfolio`: if the order's cost (shares x price) is more than
     settled cash, do not place it; report it. Wait for the fill (`get_equity_orders`,
     every minute, up to 10 minutes; not filled: cancel it, report, stop). Then
     `review_advanced_order` and `place_advanced_order` for the OCO with the filled quantity.
     If the OCO fails, sell the position at market (review then place) and report it.
4. After each buy (a must, before the next risk check): re-read `get_accounts` /
   `get_portfolio` / `get_equity_orders`, recompute settled cash, day-start settled cash and
   the loss used today (the new position counts at its OCO stop), rewrite
   `trader/portfolio.json`. Never run `check.py` on a `trader/portfolio.json` written before
   your last fill. Then continue with the next hit from step 3 of the pick (its own price check, live-price re-plan, sizing and risk check). Stop
   when there are no more hits or settled cash no longer covers one share, or at 3:30 PM.
5. Report every buy (symbol, shares, fill, stop, target) and the settled cash left.

## Afternoon run, 3:50 PM ET

- Live: for EVERY position Robinhood shows held (there can be several): find its open OCO
  (`get_advanced_orders`), `cancel_advanced_order`, check `shares_available_for_sells`, then
  `review_equity_order` and `place_equity_order` (market sell, all shares). Report each fill
  and the day's total P&L from Robinhood's orders. Nothing held: report how today's trades
  ended.
- Dry run: replay the pick with T = 10:20 (the first trade run) (same data, same pick). No pick: report "no trade
  today". Otherwise size it like `size.py` would (shares = floor(max_loss_per_trade_usd /
  (entry - stop)), capped by max_order_usd / entry). Get 5-minute bars from 10:20 to now; the
  first bar whose low is at or under the stop, or whose high is at or over the target, decides
  the exit (both in one bar: count the stop). Neither: exit at the latest close. Report entry,
  exit, why, and would-be P&L = shares x (exit - entry). Place nothing.

## Backup flatten, 3:57 PM ET

- Live: if Robinhood shows any equity position, do exactly the live afternoon steps for every
  position held (cancel its OCO, sell all at market) and report "backup flatten: the 3:50 run did not close it". Nothing
  held: report "flat" and stop. Never buy anything in this run.
- Dry run: report "flat (dry run)" and stop.

## Report (every run)

End with 3 lines: what happened, the trade or would-be trade and P&L, anything that needs the
user. Don't commit or push anything.

## Never

- Hold a position overnight. Flat by 3:55 PM New York every trading day.
- Trade outside regular market hours (9:30 AM to 4:00 PM New York on market days), or
  send any order marked extended_hours or all_day_hours.
- Use leverage of any kind: margin, borrowed buying power, options, short sales, or
  leveraged/inverse funds. Every position is ×1, paid in full with settled cash.
- Buy with unsettled money (sale proceeds that have not settled yet), even if buying power
  allows it.
- Trade any account other than the connector's tradable one, options, margin or short sales.
- Buy more than settled cash covers. There is no daily trade count; settled cash is the limit.
- Change `live_orders` or any limit, or skip the price check or risk check.
- Place anything when a review returns an alert.

## Candidates

F,SOFI,NIO,RIVN,LCID,AAL,CCL,NCLH,SNAP,PINS,T,PFE,KEY,RF,HBAN,PLUG,RKLB,ACHR,JOBY,MARA,RIOT,CLSK,NOK,GRAB,KMI,SIRI,OPEN,SOUN,BB,TLRY,KGC,AG,HL,PBR,ET,SNDL,LUMN,XPEV,LI,JBLU,BBD,ITUB,VALE,ERIC,INTC,CSX,CMCSA
