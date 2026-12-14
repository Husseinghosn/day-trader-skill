---
name: trader-pricecheck
description: >-
  Price Check. Compares each stock's price from Robinhood (the broker, via the
  Robinhood connector's get_equity_quotes) with Yahoo Finance, flags any stock
  where they differ by more than 0.5 % or where one quote is stale, and writes
  Robinhood's price to trader/prices.json for trader-risk. Use before
  trader-risk on every trade, or when the user says "compare prices", "check
  the price", "is the data right", "Robinhood vs Yahoo".
argument-hint: "[TICKER,TICKER,...]"
---

# trader-pricecheck

The scanner, entry timer and exit planner read free Yahoo data. Orders fill at
Robinhood. This skill checks that the two agree before money moves, and makes
Robinhood's price the one trader-risk measures risk from.

`${CLAUDE_SKILL_DIR}` below is this skill's folder (where this SKILL.md lives).

## Steps

1. Call the Robinhood connector's `get_equity_quotes` with the symbols (at most
   20 a call) and save the whole JSON response, unchanged, to
   `trader/rh_quotes.json`.
2. Run:
   ```bash
   python3 "${CLAUDE_SKILL_DIR}/pricecheck.py" --rh trader/rh_quotes.json
   ```
3. Tell the user the table: both prices, the gap, OK or FLAGGED.
4. A FLAGGED symbol is not traded this run. Say why (gap, stale quote, no price).
5. Then run trader-risk: it reads `trader/prices.json`, which now holds
   Robinhood's price for the OK symbols.

| file | what |
| --- | --- |
| `trader/rh_quotes.json` | the saved Robinhood response (input) |
| `trader/prices.json` | Robinhood price per OK symbol, with its quote time (for trader-risk) |
| `trader/state/pricecheck.json` | every symbol: both prices, gap, verdict |

Flags: `--yahoo-optional` (if Yahoo can't be reached, e.g. HTTP 429, pass on
Robinhood alone and say "not cross-checked"; a real gap still flags), `--max-diff-pct 0.5`, `--max-skew-min 15` (minutes between the two
quote times), `--json`, `--no-write`. Exit code 0 when every symbol is OK.

## Rules

- Compares regular-session last prices: Robinhood `last_trade_price`, Yahoo
  `regularMarketPrice`. After hours both are the last regular-session trade.
- If Yahoo refuses the request (429), do not retry it with a browser user-agent or other
  disguise: use `--yahoo-optional`.
- Never trade a FLAGGED symbol, and never raise the limit to make one pass.
- Robinhood is the price that fills; Yahoo is the cross-check.

## Example

Robinhood quotes for F, PINS and KEY after the close on Friday 2026-12-11 (live data):

```
Price check 2026-12-14T02:06:50Z: Robinhood vs Yahoo, limit 0.50%
  SYM      Robinhood       Yahoo     diff  verdict
  F          11.6700     11.6700    0.00%  OK
  KEY        17.9200     17.9100    0.06%  OK
  PINS       20.5000     20.5000    0.00%  OK
3 OK, 0 flagged.
Wrote Robinhood prices for the OK symbols to trader/prices.json (trader-risk reads it).
```

KEY's one-cent gap is Robinhood's last trade against Yahoo's official close.

## Safety

- Education and tooling, not financial advice. An OK is a data check, not a recommendation.
- It never places, sizes or checks an order; it only reads quotes and writes prices.
