#!/usr/bin/env python3
"""Compare Robinhood and Yahoo Finance prices. Standard library only.

Claude saves the raw Robinhood get_equity_quotes response to a file (only Claude
can call the Robinhood connector); this tool fetches Yahoo's chart for the same
symbols, compares the regular-session last prices and writes:

  trader/prices.json            Robinhood's price per symbol (the broker fills there),
                                read by trader-risk as the fresh price
  trader/state/pricecheck.json  both prices, the gap and a verdict per symbol

A symbol is OK when both sources have a price and they differ by at most
--max-diff-pct (default 0.5 %). Anything else is FLAGGED and must not be traded
this run. Exit 0 when every symbol is OK, 1 otherwise.

    python3 pricecheck.py --rh trader/rh_quotes.json
    python3 pricecheck.py --rh trader/rh_quotes.json --max-diff-pct 0.3 --json
    python3 pricecheck.py --rh FILE --yahoo-offline yahoo.json   # tests: {SYM: chart json}
"""

import argparse
import datetime
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = "Mozilla/5.0 (day-trader-skill trader-pricecheck)"
HOSTS = ("https://query2.finance.yahoo.com", "https://query1.finance.yahoo.com")


class CheckError(Exception):
    pass


def _f(x):
    try:
        v = float(x)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def utc_iso(dt):
    return dt.replace(microsecond=0).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_ts(text):
    """RFC3339 with up to nanoseconds -> naive UTC datetime, or None."""
    if not text:
        return None
    t = str(text).strip().replace("Z", "+00:00")
    if "." in t:
        head, rest = t.split(".", 1)
        frac, tz = rest, ""
        for sep in ("+", "-"):
            if sep in rest:
                frac, tz = rest.split(sep, 1)
                tz = sep + tz
                break
        t = head + "." + frac[:6] + tz
    try:
        dt = datetime.datetime.fromisoformat(t)
    except ValueError:
        return None
    if dt.tzinfo is not None:
        dt = (dt - dt.utcoffset()).replace(tzinfo=None)
    return dt


# ---------------------------------------------------------------- Robinhood

def rh_prices(doc):
    """Raw get_equity_quotes response (or its data/results) -> {SYM: (price, time)}.
    Uses the regular-session last trade so it lines up with Yahoo's regularMarketPrice."""
    if isinstance(doc, dict) and "data" in doc:
        doc = doc["data"]
    results = doc.get("results", []) if isinstance(doc, dict) else doc
    out = {}
    for r in results or []:
        q = r.get("quote", r) if isinstance(r, dict) else {}
        sym = str(q.get("symbol") or r.get("symbol") or "").upper()
        if not sym:
            continue
        if q.get("state", "active") != "active" or q.get("has_traded") is False:
            out[sym] = (None, None)
            continue
        out[sym] = (_f(q.get("last_trade_price")), parse_ts(q.get("venue_last_trade_time")))
    return out


# ---------------------------------------------------------------- Yahoo

def yahoo_meta(chart):
    try:
        meta = chart["chart"]["result"][0]["meta"]
    except (KeyError, IndexError, TypeError):
        return None, None
    t = meta.get("regularMarketTime")
    when = datetime.datetime.fromtimestamp(t, datetime.timezone.utc).replace(tzinfo=None) if isinstance(t, (int, float)) else None
    return _f(meta.get("regularMarketPrice")), when


def fetch_yahoo(sym, timeout=20):
    path = "/v8/finance/chart/%s?range=1d&interval=5m" % urllib.parse.quote(sym.replace(".", "-"))
    last = None
    for attempt, host in enumerate(HOSTS * 2):
        req = urllib.request.Request(host + path, headers={"User-Agent": UA, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            last = "HTTP %s" % e.code
            if e.code == 429 or e.code >= 500:
                time.sleep(2 if attempt else 0.5)
                continue
            break
        except (urllib.error.URLError, OSError, ValueError) as e:
            last = str(getattr(e, "reason", e))
    raise CheckError("Yahoo %s: %s" % (sym, last))


# ---------------------------------------------------------------- compare

def compare(rh, yahoo, max_diff_pct, max_skew_min=15, yahoo_optional=False):
    """rh/yahoo: {SYM: (price, time)} -> list of rows."""
    rows = []
    for sym in sorted(set(rh) | set(yahoo)):
        rp, rt = rh.get(sym, (None, None))
        yp, yt = yahoo.get(sym, (None, None))
        row = {"symbol": sym, "robinhood": rp, "yahoo": yp,
               "robinhood_time": utc_iso(rt) if rt else None, "yahoo_time": utc_iso(yt) if yt else None,
               "diff_pct": None, "verdict": "OK", "reason": ""}
        if rp is None:
            row.update(verdict="FLAGGED", reason="no Robinhood price (not traded, halted or missing)")
        elif yp is None:
            if yahoo_optional:
                row.update(reason="Robinhood only: Yahoo unavailable, not cross-checked")
            else:
                row.update(verdict="FLAGGED", reason="no Yahoo price")
        else:
            d = abs(rp - yp) / rp * 100.0
            row["diff_pct"] = round(d, 3)
            if d > max_diff_pct:
                row.update(verdict="FLAGGED", reason="prices differ %.2f%% (limit %.2f%%)" % (d, max_diff_pct))
            elif rt and yt and abs((rt - yt).total_seconds()) > max_skew_min * 60:
                row.update(verdict="FLAGGED", reason="quote times %d min apart; one source is stale"
                           % int(abs((rt - yt).total_seconds()) // 60))
        rows.append(row)
    return rows


def write_json(path, data):
    d = os.path.dirname(path)
    if d:
        os.makedirs(d, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def main(argv=None):
    ap = argparse.ArgumentParser(description="Robinhood vs Yahoo price check.")
    ap.add_argument("--rh", required=True, help="saved Robinhood get_equity_quotes response")
    ap.add_argument("--max-diff-pct", type=float, default=0.5)
    ap.add_argument("--max-skew-min", type=float, default=15, help="max minutes between the two quote times")
    ap.add_argument("--yahoo-optional", action="store_true",
                    help="if Yahoo cannot be reached (e.g. HTTP 429), pass on Robinhood alone; a real gap still flags")
    ap.add_argument("--yahoo-offline", help="JSON {SYM: chart response} instead of fetching")
    ap.add_argument("--prices-out", default="trader/prices.json")
    ap.add_argument("--state-out", default="trader/state/pricecheck.json")
    ap.add_argument("--no-write", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    try:
        with open(a.rh, encoding="utf-8") as fh:
            rh = rh_prices(json.load(fh))
        if not rh:
            raise CheckError("no symbols in %s" % a.rh)
        offline = None
        if a.yahoo_offline:
            with open(a.yahoo_offline, encoding="utf-8") as fh:
                offline = json.load(fh)
        yahoo, errors = {}, []
        for sym in sorted(rh):
            try:
                chart = offline.get(sym) if offline is not None else fetch_yahoo(sym)
                yahoo[sym] = yahoo_meta(chart) if chart else (None, None)
            except CheckError as e:
                yahoo[sym] = (None, None)
                errors.append(str(e))
    except (CheckError, OSError, ValueError) as e:
        print("pricecheck.py: %s" % e, file=sys.stderr)
        return 1
    rows = compare(rh, yahoo, a.max_diff_pct, a.max_skew_min, a.yahoo_optional)
    now = utc_iso(datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None))
    if not a.no_write:
        ok = [r for r in rows if r["verdict"] == "OK"]
        write_json(a.prices_out, {
            "as_of": now, "source": "robinhood (checked against yahoo)",
            "prices": {r["symbol"]: r["robinhood"] for r in ok},
            "detail": {r["symbol"]: {"time": r["robinhood_time"], "fetched": now, "yahoo": r["yahoo"],
                                     "diff_pct": r["diff_pct"]} for r in ok}})
        write_json(a.state_out, {"as_of": now, "max_diff_pct": a.max_diff_pct, "rows": rows,
                                 "flagged": [r["symbol"] for r in rows if r["verdict"] != "OK"]})
    if a.json:
        print(json.dumps({"as_of": now, "rows": rows, "errors": errors}, indent=2))
    else:
        print("Price check %s: Robinhood vs Yahoo, limit %.2f%%" % (now, a.max_diff_pct))
        print("  %-6s %11s %11s %8s  %s" % ("SYM", "Robinhood", "Yahoo", "diff", "verdict"))
        for r in rows:
            print("  %-6s %11s %11s %8s  %s%s" % (
                r["symbol"], "%.4f" % r["robinhood"] if r["robinhood"] else "-",
                "%.4f" % r["yahoo"] if r["yahoo"] else "-",
                "%.2f%%" % r["diff_pct"] if r["diff_pct"] is not None else "-",
                r["verdict"], (": " + r["reason"]) if r["reason"] else ""))
        for e in errors:
            print("  note: " + e)
        flagged = [r["symbol"] for r in rows if r["verdict"] != "OK"]
        print("%d OK, %d flagged%s." % (len(rows) - len(flagged), len(flagged),
                                         (" (do not trade: %s)" % ", ".join(flagged)) if flagged else ""))
        if not a.no_write:
            print("Wrote Robinhood prices for the OK symbols to %s (trader-risk reads it)." % a.prices_out)
    return 0 if all(r["verdict"] == "OK" for r in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
