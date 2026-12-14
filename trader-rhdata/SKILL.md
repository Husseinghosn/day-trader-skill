---
name: trader-rhdata
description: >-
  Robinhood Data. Turns Robinhood's 5-minute bars (the Robinhood connector's
  get_equity_historicals) into the chart files the scanner, entry timer, exit
  planner and time machine read with --offline, so a trading day can run on
  Robinhood data instead of Yahoo. Use when Yahoo is unavailable or rate-limits
  (HTTP 429), in scheduled runs, or when the user says "use Robinhood data".
argument-hint: "[TICKER,TICKER,...]"
---

# trader-rhdata

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

## Steps

1. Call `get_equity_historicals` with up to 75 symbols, `interval: "5minute"`,
   `start_time` today's 9:30 AM New York time in UTC (14:30Z in winter, 13:30Z in
   summer) and no `end_time` (it returns completed bars up to now). Save the whole
   response, unchanged, to `trader/rh_bars.json` (more calls: `rh_bars_2.json`, ...).
2. Optionally save `get_equity_quotes` to `trader/rh_quotes.json` for previous closes.
3. Run:
   ```bash
   python3 "${CLAUDE_SKILL_DIR}/rhbars.py" trader/rh_bars*.json --quotes trader/rh_quotes.json
   ```
   It writes `trader/bars/<TICKER>.json`.
4. Point the other tools at that folder with the current New York time:
   ```bash
   python3 trader-scanner/scan.py orb --offline trader/bars --now "YYYY-MM-DD HH:MM" --min-price 1
   python3 trader-entry/entry.py check SYM --offline trader/bars --now "YYYY-MM-DD HH:MM" --write
   ```
   Refresh the bars (steps 1-3) before each re-check: an offline file does not update itself.

Interpolated (gap-fill) bars are dropped. Nothing is fetched by the script.

## Example

Robinhood's 5-minute bars for AAL, RIVN, F and HBAN from 9:30 to 10:20 AM on Friday
2026-12-11, replayed through the scanner:

```
Wrote 4 Robinhood charts to trader/bars: AAL(10), RIVN(10), F(10), HBAN(10)
2 of 4 charts closed above their opening-range high by 10:20 AM:
  10:00 AM  AAL        $12.66  range 12.26 to 12.65  +0.12% over
  10:05 AM  RIVN       $11.54  range 11.03 to 11.43  +1.01% over
```

## Rules

- Only completed bars come back from Robinhood; the bar still forming is never in the file.
- Bars are labeled by their start (UTC). A gap in the bars makes the scanner skip that chart.
- If the connector is unavailable, say so; do not invent bars.
- No bars at all for today means the market is closed (weekend or holiday): say so and stop.
- One call takes up to 75 symbols with an interval; split a longer list into several files
  and pass them all to rhbars.py.

## Safety

- Education and tooling, not financial advice.
- It never places, sizes or checks an order; it only converts data.
