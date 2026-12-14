#!/usr/bin/env python3
"""Robinhood bars -> the chart files the Day Trader scripts read offline. Standard library only.

Claude saves one or more raw get_equity_historicals responses (interval 5minute,
bounds regular) to files; this writes trader/bars/<TICKER>.json in the Yahoo v8
chart layout that scan.py, entry.py, exit.py and timemachine.py accept with
--offline. Interpolated (gap-fill) bars are dropped. Nothing is fetched.

    python3 rhbars.py trader/rh_bars.json
    python3 rhbars.py trader/rh_bars_1.json trader/rh_bars_2.json --out trader/bars
    python3 rhbars.py trader/rh_bars.json --quotes trader/rh_quotes.json   # adds previous closes
"""

import argparse
import datetime
import json
import os
import sys

INTERVALS = {"5minute": ("5m", 300), "minute": ("1m", 60), "15minute": ("15m", 900),
             "10minute": ("10m", 600), "30minute": ("30m", 1800), "hour": ("1h", 3600),
             "day": ("1d", 86400)}


class BarsError(Exception):
    pass


def _ts(text):
    t = str(text).replace("Z", "+00:00")
    dt = datetime.datetime.fromisoformat(t)
    return int(dt.timestamp())


def _results(doc):
    if isinstance(doc, dict) and "data" in doc:
        doc = doc["data"]
    return doc.get("results", []) if isinstance(doc, dict) else (doc or [])


def prev_closes(doc):
    out = {}
    for r in _results(doc):
        q = r.get("quote") or {}
        c = (r.get("close") or {}).get("price") or q.get("adjusted_previous_close") or q.get("previous_close")
        sym = str(q.get("symbol") or r.get("symbol") or "").upper()
        if sym and c:
            out[sym] = float(c)
    return out


def to_chart(result, prev_close=None):
    sym = str(result.get("symbol") or "").upper()
    if not sym:
        raise BarsError("a result without a symbol")
    interval = result.get("interval") or "5minute"
    if interval not in INTERVALS:
        raise BarsError("%s: interval %s is not supported" % (sym, interval))
    gran, step = INTERVALS[interval]
    rows = []
    for b in result.get("bars") or []:
        if b.get("interpolated"):
            continue
        try:
            rows.append((_ts(b["begins_at"]), float(b["open_price"]), float(b["high_price"]),
                         float(b["low_price"]), float(b["close_price"]), int(b.get("volume") or 0)))
        except (KeyError, TypeError, ValueError):
            continue
    rows.sort()
    if not rows:
        raise BarsError("%s: no bars" % sym)
    meta = {"symbol": sym.replace(".", "-"), "dataGranularity": gran, "source": "robinhood",
            "regularMarketPrice": rows[-1][4], "regularMarketTime": rows[-1][0] + step,
            "regularMarketVolume": sum(r[5] for r in rows), "exchangeTimezoneName": "America/New_York"}
    if prev_close:
        meta["previousClose"] = meta["chartPreviousClose"] = prev_close
    return {"chart": {"result": [{"meta": meta, "timestamp": [r[0] for r in rows],
                                  "indicators": {"quote": [{"open": [r[1] for r in rows],
                                                            "high": [r[2] for r in rows],
                                                            "low": [r[3] for r in rows],
                                                            "close": [r[4] for r in rows],
                                                            "volume": [r[5] for r in rows]}]}}],
                      "error": None}}


def main(argv=None):
    ap = argparse.ArgumentParser(description="Robinhood get_equity_historicals -> offline chart files.")
    ap.add_argument("files", nargs="+", help="saved get_equity_historicals responses")
    ap.add_argument("--out", default="trader/bars", help="folder for <TICKER>.json")
    ap.add_argument("--quotes", help="saved get_equity_quotes response, for previous closes")
    a = ap.parse_args(argv)
    try:
        pcs = {}
        if a.quotes:
            with open(a.quotes, encoding="utf-8") as fh:
                pcs = prev_closes(json.load(fh))
        os.makedirs(a.out, exist_ok=True)
        wrote, skipped = [], []
        for f in a.files:
            with open(f, encoding="utf-8") as fh:
                doc = json.load(fh)
            for r in _results(doc):
                try:
                    chart = to_chart(r, pcs.get(str(r.get("symbol", "")).upper()))
                except BarsError as e:
                    skipped.append(str(e))
                    continue
                sym = chart["chart"]["result"][0]["meta"]["symbol"]
                with open(os.path.join(a.out, sym + ".json"), "w", encoding="utf-8") as fh:
                    json.dump(chart, fh)
                wrote.append("%s(%d)" % (sym, len(chart["chart"]["result"][0]["timestamp"])))
    except (OSError, ValueError, BarsError) as e:
        print("rhbars.py: %s" % e, file=sys.stderr)
        return 1
    print("Wrote %d Robinhood charts to %s: %s" % (len(wrote), a.out, ", ".join(wrote) or "none"))
    for s in skipped:
        print("  skipped: " + s)
    return 0 if wrote else 1


if __name__ == "__main__":
    sys.exit(main())
