#!/usr/bin/env python3
"""Round 3: four well-known swing strategies with their textbook settings, adapted only to the
3-trading-day maximum hold and a stop on every position, plus the live Opening Range Breakout.

1 Connors RSI(2)      Connors & Alvarez, "Short Term Trading Strategies That Work" (2008):
                      close > 200-day SMA and RSI(2) < 10 -> buy at the close; sell at the first
                      close above the 5-day SMA.
2 Bollinger reversion John Bollinger, "Bollinger on Bollinger Bands" (2001), bands 20 / 2:
                      close below the lower band -> buy at the close; sell at the first close
                      above the middle band (20-day SMA).
3 Turtle System 1     Curtis Faith, "Way of the Turtle" (2007): close above the prior 20-day
                      high -> buy; stop 2N (N = 20-day ATR); exit on a close under the 10-day low.
4 Holy Grail          Linda Raschke, "Street Smarts" (1996): ADX(14) > 30 with +DI > -DI and the
                      day's low touches the 20-day EMA -> next day buy 1 cent above that day's
                      high if it trades there; stop 1 cent under that day's low.
Adaptations, the same for all: sell by the close of the 3rd trading day after the buy at the
latest; 1-3 get a 2 ATR(14) stop (the books use none for 1-2); stocks $1-$28 with 20-day average
dollar volume over $20M. Costs as before: max($0.01, 0.05 %) per side; stops fill at the stop
or the open on a gap, minus costs. No settings are tuned; in-sample (Nov 2021 - Dec 2024) is shown
only for comparison with out-of-sample (Jan 2025 - Dec 17 2026).
"""
import collections, json, math, pickle, statistics
import importlib.util
spec = importlib.util.spec_from_file_location("sw", "swing.py"); sw = importlib.util.module_from_spec(spec); spec.loader.exec_module(sw)
START, IS_END = sw.START, sw.IS_END


def extra(ind):
    c, h, l = ind["c"], ind["h"], ind["l"]; n = len(c)
    sd20 = [None] * n; sma20 = [None] * n
    for i in range(19, n):
        w = c[i - 19:i + 1]; m = sum(w) / 20
        sma20[i] = m; sd20[i] = math.sqrt(sum((x - m) ** 2 for x in w) / 20)
    ind["sma20"], ind["sd20"] = sma20, sd20
    ema = [None] * n; a = 2 / 21
    for i in range(n):
        ema[i] = c[i] if i == 0 else a * c[i] + (1 - a) * ema[i - 1]
    ind["ema20"] = ema
    # ATR(20) and ADX(14), Wilder
    tr = [0.0] + [max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1])) for i in range(1, n)]
    atr20 = [None] * n; s = None
    for i in range(1, n):
        s = (sum(tr[1:21]) / 20) if i == 20 else ((s * 19 + tr[i]) / 20 if s is not None else None)
        atr20[i] = s
    ind["atr20"] = atr20
    pdm = [0.0] * n; mdm = [0.0] * n
    for i in range(1, n):
        up, dn = h[i] - h[i - 1], l[i - 1] - l[i]
        pdm[i] = up if up > dn and up > 0 else 0.0
        mdm[i] = dn if dn > up and dn > 0 else 0.0
    adx = [None] * n; pdi = [None] * n; mdi = [None] * n
    str_ = sp = sm = None; dxs = []; ad = None
    for i in range(1, n):
        if i < 14:
            continue
        if i == 14:
            str_, sp, sm = sum(tr[1:15]), sum(pdm[1:15]), sum(mdm[1:15])
        else:
            str_ = str_ - str_ / 14 + tr[i]; sp = sp - sp / 14 + pdm[i]; sm = sm - sm / 14 + mdm[i]
        if str_ <= 0:
            continue
        p, m = 100 * sp / str_, 100 * sm / str_
        pdi[i], mdi[i] = p, m
        dx = 100 * abs(p - m) / (p + m) if p + m else 0
        if ad is None:
            dxs.append(dx)
            if len(dxs) == 14:
                ad = sum(dxs) / 14
        else:
            ad = (ad * 13 + dx) / 14
        adx[i] = ad
    ind["adx"], ind["pdi"], ind["mdi"] = adx, pdi, mdi
    ind["ll10"] = [min(l[i - 10:i]) if i >= 10 else None for i in range(n)]


def ok(ind, i):
    c = ind["c"][i]
    return 1 <= c <= 28 and ind["dv20"][i] and ind["dv20"][i] >= 20e6 and ind["atr"][i]


def signals(ind, name):
    """-> {i: dict(strength, entry ('close' at day i, or 'stop' on day i+1 at price), stop, exit)}"""
    out = {}; c, h, l = ind["c"], ind["h"], ind["l"]
    for i in range(200, len(c) - 1):
        if not ok(ind, i):
            continue
        atr = ind["atr"][i]
        if name == "connors_rsi2":
            if ind["sma200"][i] and c[i] > ind["sma200"][i] and ind["rsi2"][i] is not None and ind["rsi2"][i] < 10:
                out[i] = dict(strength=-ind["rsi2"][i], entry="close", stop=c[i] - 2 * atr, exit="sma5")
        elif name == "bollinger":
            if ind["sd20"][i] and c[i] < ind["sma20"][i] - 2 * ind["sd20"][i]:
                out[i] = dict(strength=(ind["sma20"][i] - c[i]) / ind["sd20"][i], entry="close", stop=c[i] - 2 * atr,
                              exit="sma20")
        elif name == "turtle_s1":
            lvl = ind["hh"][20][i]
            if lvl and c[i] > lvl and ind["atr20"][i]:
                out[i] = dict(strength=c[i] / lvl - 1, entry="close", stop=c[i] - 2 * ind["atr20"][i], exit="low10")
        elif name == "holy_grail":
            if ind["adx"][i] and ind["adx"][i] > 30 and ind["pdi"][i] > ind["mdi"][i] and l[i] <= ind["ema20"][i] <= h[i]:
                out[i] = dict(strength=ind["adx"][i], entry="stop", price=h[i] + 0.01, stop=l[i] - 0.01, exit="none")
    return out


def trade(ind, i, s, cost):
    """-> (buy index, fill, stop, exit index, exit price, why) or None."""
    o, h, l, c = ind["o"], ind["h"], ind["l"], ind["c"]
    if s["entry"] == "close":
        b, fill = i, c[i] + sw.slip(c[i], cost)
    else:
        b = i + 1
        if b >= len(c) or h[b] < s["price"]:
            return None
        px = max(o[b], s["price"]); fill = px + sw.slip(px, cost)
    stop = math.floor(s["stop"] * 100) / 100
    if stop <= 0 or stop >= fill:
        return None
    if s["entry"] == "stop" and l[b] <= stop:
        return b, fill, stop, b, stop - sw.slip(stop, cost), "stop"
    for j in range(b + 1, min(b + 4, len(c))):
        if o[j] <= stop:
            return b, fill, stop, j, o[j] - sw.slip(o[j], cost), "gap-stop"
        if l[j] <= stop:
            return b, fill, stop, j, stop - sw.slip(stop, cost), "stop"
        ex = s["exit"]
        if (ex == "sma5" and c[j] > ind["sma5"][j]) or (ex == "sma20" and c[j] > ind["sma20"][j]) or \
                (ex == "low10" and ind["ll10"][j] and c[j] < ind["ll10"][j]):
            return b, fill, stop, j, c[j] - sw.slip(c[j], cost), "rule"
        if j == b + 3:
            return b, fill, stop, j, c[j] - sw.slip(c[j], cost), "day3"
    return None


def raw(inds, name, cost=1.0):
    tr = []
    for s, ind in inds.items():
        if s == "SPY":
            continue
        for i, sig in signals(ind, name).items():
            if ind["days"][i] < START:
                continue
            t = trade(ind, i, sig, cost)
            if t:
                tr.append({"day": ind["days"][t[0]], "pct": t[4] / t[1] - 1, "why": t[5]})
    return tr


def live32(inds, name, start, end, cost=1.0, cash0=32.0):
    by_day = collections.defaultdict(list)
    for s, ind in inds.items():
        if s == "SPY":
            continue
        for i, sig in signals(ind, name).items():
            t = trade(ind, i, sig, cost)
            if t:
                by_day[ind["days"][t[0]]].append((sig["strength"], s, t))
    idx = {s: {d: k for k, d in enumerate(ind["days"])} for s, ind in inds.items()}
    days = sorted(d for d in inds["SPY"]["days"] if start <= d <= end)
    settled, pending = cash0, 0.0
    pos, trades, curve = [], [], []
    for d in days:
        settled += pending; pending = 0.0
        limit = math.floor(0.10 * settled * 100) / 100
        realized = 0.0; still = []
        for q in pos:
            if q["xd"] == d:
                pnl = q["shares"] * (q["xp"] - q["fill"]); pending += q["shares"] * q["xp"]
                realized += max(0.0, -pnl); trades.append(pnl)
            else:
                still.append(q)
        pos = still
        held = {q["sym"] for q in pos}
        used = realized + sum(q["shares"] * (q["fill"] - q["stop"]) for q in pos)
        cash = settled
        for st, s, (b, fill, stop, j, xp, why) in sorted(by_day.get(d, []), key=lambda x: -x[0]):
            if s in held:
                continue
            fill = round(fill, 2); risk = fill - stop
            avail = cash - round(cash * 0.05, 2)
            shares = int(min(math.floor(2.0 / risk + 1e-9), math.floor(30.0 / fill + 1e-9),
                             math.floor(avail / fill + 1e-9) if avail > 0 else 0))
            if shares <= 0 or used + shares * risk > limit + 1e-9:
                continue
            xd = inds[s]["days"][j]
            if xd == d:                       # stopped out the day it was bought
                pnl = shares * (xp - fill); pending += shares * xp; trades.append(pnl)
                cash -= shares * fill; used += max(0.0, -pnl); held.add(s); continue
            cash -= shares * fill; used += shares * risk
            pos.append({"sym": s, "shares": shares, "fill": fill, "stop": stop, "xd": xd, "xp": round(xp, 2)})
            held.add(s)
        settled = cash
        mtm = settled + pending + sum(q["shares"] * inds[q["sym"]]["c"][idx[q["sym"]][d]] if d in idx[q["sym"]]
                                      else q["shares"] * q["fill"] for q in pos)
        curve.append(mtm)
    peak = curve[0]; mdd = 0.0
    for v in curve:
        peak = max(peak, v); mdd = max(mdd, peak - v)
    return {"n": len(trades), "win": (sum(x > 0 for x in trades) / len(trades)) if trades else 0,
            "per": statistics.mean(trades) if trades else 0, "end": curve[-1], "mdd": mdd, "total": curve[-1] - cash0}


NAMES = ["connors_rsi2", "bollinger", "turtle_s1", "holy_grail"]


def main():
    db = pickle.load(open("bars.pkl", "rb"))
    inds = {s: sw.indicators(b) for s, b in db["daily"].items()}
    for ind in inds.values():
        extra(ind)
    out = {}
    for name in NAMES:
        tr = raw(inds, name)
        ins = [t for t in tr if t["day"] <= IS_END]; oos = [t for t in tr if t["day"] > IS_END]
        by_year = collections.defaultdict(list)
        for t in tr:
            by_year[t["day"][:4]].append(t["pct"] * 1000)
        r = {"is_raw": sw.summarize(ins), "oos_raw": sw.summarize(oos),
             "oos_raw_nocost": sw.summarize([t for t in raw(inds, name, 0.0) if t["day"] > IS_END]),
             "by_year_per": {y: (len(v), round(statistics.mean(v), 2)) for y, v in sorted(by_year.items())},
             "why": dict(collections.Counter(t["why"] for t in oos)),
             "live32_oos": live32(inds, name, "2025-01-01", "2026-12-17"),
             "live32_2025": live32(inds, name, "2025-01-01", "2025-12-31"),
             "live32_2026": live32(inds, name, "2026-01-01", "2026-12-17"),
             "live32_aug_dec": live32(inds, name, "2026-08-03", "2026-12-17"),
             "live32_is": live32(inds, name, START, IS_END)}
        out[name] = r
        o = r["oos_raw"]
        print("== %s  IS per %.2f (n %d) | OOS n %d win %.2f per %.2f tot %.0f mdd %.0f t %.2f nocost %.2f" % (
            name, r["is_raw"]["per"], r["is_raw"]["n"], o["n"], o["win"], o["per"], o["total"], o["mdd"], o["t"],
            r["oos_raw_nocost"]["per"]))
        print("   years", r["by_year_per"], r["why"])
        for k in ("live32_oos", "live32_2025", "live32_2026", "live32_aug_dec", "live32_is"):
            print("   ", k, {a: round(b, 2) for a, b in r[k].items()})
    json.dump(out, open("famous_results.json", "w"), indent=1)


if __name__ == "__main__":
    main()
