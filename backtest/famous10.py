#!/usr/bin/env python3
"""Round 4: ten well-known strategies, ranked for Hussein to choose from.

The four from famous.py (Connors RSI(2), Bollinger reversion, Turtle System 1, Holy Grail) plus:
 6 Double Seven        Connors & Alvarez, "Short Term Trading Strategies That Work" (2008): close
                       > 200-day SMA and a 7-day closing low -> buy at the close; sell at a 7-day
                       closing high.
 7 Turtle System 2     Curtis Faith, "Way of the Turtle" (2007): close above the prior 55-day high
                       -> buy; stop 2N; exit on a close under the 20-day low.
 8 MACD crossover      Gerald Appel (1979), MACD 12/26/9: MACD crosses above its signal line ->
                       buy at the close; sell when it crosses back below.
 9 NR7 breakout        Toby Crabel, "Day Trading with Short Term Price Patterns" (1990): the day's
                       range is the narrowest of the last 7 -> next day buy 1 cent above its high
                       if it trades there; stop 1 cent under its low.
10 Volatility breakout Larry Williams, "Long-Term Secrets to Short-Term Trading" (1999): buy when
                       price rises 50% of yesterday's range above today's open; exit at the first
                       profitable open (his bailout exit).
11 Opening range breakout (Crabel, 1990), the routine the bot runs now (5-minute data, Aug 3 to
                       Dec 17 2026 held back; see daytweaks.py "as live").
Same adaptations as famous.py: out by the close of the 3rd trading day, a stop on every trade
(2 ATR(14) where the source has none), $1-$28 stocks with 20-day dollar volume over $20M, the live
caps ($30 order, $2 loss per trade, 10% daily loss cap, 5% buffer, settled cash only), costs
max($0.01, 0.05%) per side. Held back = Jan 2025 to Dec 17 2026, split into three stretches,
each run from a fresh $32.
"""
import json, math, pickle
import importlib.util
def load(n, f):
    s = importlib.util.spec_from_file_location(n, f); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
fm = load("fm", "famous.py"); sw = fm.sw

STRETCH = [("2025-01-01", "2025-08-31"), ("2025-09-01", "2026-04-30"), ("2026-05-01", "2026-12-17")]
OOS = ("2025-01-01", "2026-12-17")


def extra2(ind):
    c, h, l = ind["c"], ind["h"], ind["l"]; n = len(c)
    def ema(xs, k):
        a = 2 / (k + 1); out = []
        for i, x in enumerate(xs):
            out.append(x if i == 0 else a * x + (1 - a) * out[-1])
        return out
    e12, e26 = ema(c, 12), ema(c, 26)
    macd = [a - b for a, b in zip(e12, e26)]
    ind["macd"], ind["macds"] = macd, ema(macd, 9)
    ind["lc7"] = [min(c[i - 6:i + 1]) if i >= 6 else None for i in range(n)]
    ind["hc7"] = [max(c[i - 6:i + 1]) if i >= 6 else None for i in range(n)]
    ind["hh55"] = [max(h[i - 55:i]) if i >= 55 else None for i in range(n)]
    ind["ll20"] = [min(l[i - 20:i]) if i >= 20 else None for i in range(n)]
    rng = [h[i] - l[i] for i in range(n)]
    ind["nr7"] = [i >= 6 and rng[i] > 0 and rng[i] == min(rng[i - 6:i + 1]) for i in range(n)]


orig_signals, orig_trade = fm.signals, fm.trade


def signals(ind, name):
    if name in fm.NAMES:
        return orig_signals(ind, name)
    out = {}; c, h, l = ind["c"], ind["h"], ind["l"]
    for i in range(200, len(c) - 1):
        if not fm.ok(ind, i):
            continue
        atr = ind["atr"][i]
        if name == "double_seven":
            if ind["sma200"][i] and c[i] > ind["sma200"][i] and c[i] <= ind["lc7"][i]:
                out[i] = dict(strength=ind["sma200"][i] and c[i] / ind["sma200"][i], entry="close", stop=c[i] - 2 * atr, exit="hc7")
        elif name == "turtle_s2":
            lvl = ind["hh55"][i]
            if lvl and c[i] > lvl and ind["atr20"][i]:
                out[i] = dict(strength=c[i] / lvl - 1, entry="close", stop=c[i] - 2 * ind["atr20"][i], exit="low20")
        elif name == "macd":
            if ind["macd"][i] > ind["macds"][i] and ind["macd"][i - 1] <= ind["macds"][i - 1]:
                out[i] = dict(strength=(ind["macd"][i] - ind["macds"][i]) / c[i], entry="close", stop=c[i] - 2 * atr, exit="macd")
        elif name == "nr7":
            if ind["nr7"][i]:
                out[i] = dict(strength=-(h[i] - l[i]) / c[i], entry="stop", price=h[i] + 0.01, stop=l[i] - 0.01, exit="none")
        elif name == "williams_vbo":
            out[i] = dict(strength=(h[i] - l[i]) / c[i], entry="vbo", rng=h[i] - l[i], atr=atr, exit="profit_open")
    return out


def trade(ind, i, s, cost):
    if s["entry"] != "vbo" and s["exit"] in ("sma5", "sma20", "low10", "none"):
        return orig_trade(ind, i, s, cost)
    o, h, l, c = ind["o"], ind["h"], ind["l"], ind["c"]
    if s["entry"] == "close":
        b, fill = i, c[i] + sw.slip(c[i], cost)
        stop = math.floor(s["stop"] * 100) / 100
    else:                                   # Williams: buy stop at open + 0.5 x yesterday's range
        b = i + 1
        if b >= len(c):
            return None
        price = round(o[b] + 0.5 * s["rng"], 2)
        if price <= o[b] or h[b] < price:
            return None
        fill = price + sw.slip(price, cost)
        stop = math.floor((price - 2 * s["atr"]) * 100) / 100
        if stop <= 0 or stop >= fill:
            return None
        if l[b] <= stop and c[b] <= stop:   # can't tell order within the day; only count a close through it
            return b, fill, stop, b, stop - sw.slip(stop, cost), "stop"
    if stop <= 0 or stop >= fill:
        return None
    for j in range(b + 1, min(b + 4, len(c))):
        if o[j] <= stop:
            return b, fill, stop, j, o[j] - sw.slip(o[j], cost), "gap-stop"
        if s["exit"] == "profit_open" and o[j] > fill:
            return b, fill, stop, j, o[j] - sw.slip(o[j], cost), "rule"
        if l[j] <= stop:
            return b, fill, stop, j, stop - sw.slip(stop, cost), "stop"
        ex = s["exit"]
        if (ex == "hc7" and c[j] >= ind["hc7"][j]) or (ex == "low20" and c[j] < ind["ll20"][j]) or \
                (ex == "macd" and ind["macd"][j] < ind["macds"][j]):
            return b, fill, stop, j, c[j] - sw.slip(c[j], cost), "rule"
        if j == b + 3:
            return b, fill, stop, j, c[j] - sw.slip(c[j], cost), "day3"
    return None


fm.signals, fm.trade = signals, trade
NAMES = fm.NAMES + ["double_seven", "turtle_s2", "macd", "nr7", "williams_vbo"]


def orb():
    dt = load("dt", "daytweaks.py")
    db = pickle.load(open("bars.pkl", "rb"))
    days = sorted(db["data"])
    def view(a, b):
        ds = [d for d in days if a <= d <= b]
        tr, curve = dt.run(db["data"], db["spy"], {}, ds, {}, mode="live")
        eq = [v for _, v in curve]; pk = eq[0]; mdd = 0
        for v in eq:
            pk = max(pk, v); mdd = max(mdd, pk - v)
        n = len(tr)
        return {"n": n, "win": sum(t["pnl"] > 0 for t in tr) / n if n else 0,
                "per": sum(t["pnl"] for t in tr) / n if n else 0, "end": eq[-1], "mdd": mdd, "total": eq[-1] - 32}
    st = [("2026-08-03", "2026-09-15"), ("2026-09-16", "2026-10-31"), ("2026-11-01", "2026-12-17")]
    return {"oos": view("2026-08-03", "2026-12-17"), "stretches": [view(*x) for x in st],
            "full": view(days[0], days[-1])}


def main():
    db = pickle.load(open("bars.pkl", "rb"))
    inds = {s: sw.indicators(b) for s, b in db["daily"].items()}
    for ind in inds.values():
        fm.extra(ind); extra2(ind)
    out = {}
    for n in NAMES:
        r = {"oos": fm.live32(inds, n, *OOS), "stretches": [fm.live32(inds, n, *x) for x in STRETCH],
             "in_sample": fm.live32(inds, n, fm.START, fm.IS_END), "full": fm.live32(inds, n, fm.START, OOS[1])}
        out[n] = r
    out["orb_live"] = orb()
    for n, r in out.items():
        r["stretches_positive"] = sum(s["total"] > 0 for s in r["stretches"])
        o = r["oos"]
        print("%-13s oos n %4d win %.2f per %+.3f end %6.2f tot %+6.2f mdd %5.2f | stretches %s %d/3 | IS %s full %s" % (
            n, o["n"], o["win"], o["per"], o["end"], o["total"], o["mdd"],
            [round(s["total"], 2) for s in r["stretches"]], r["stretches_positive"],
            round(r.get("in_sample", {}).get("end", float("nan")), 2), round(r["full"]["end"], 2)))
    json.dump(out, open("famous10_results.json", "w"), indent=1, default=float)


if __name__ == "__main__":
    main()
