#!/usr/bin/env python3
"""Swing candidates (hold up to 3 trading days) on Robinhood daily bars, same 47 CANDIDATES.

MR  mean reversion: close above its N-day average (uptrend) and RSI(2) under a threshold.
    Buy at that day's close; sell at the first close above the 5-day average, or at the
    3rd day's close. Optional stop k x ATR(14) under the entry.
BO  breakout: close above the highest high of the prior N days and above its 50-day average.
    Buy at the close; stop k x ATR(14) under the entry; optional target 2 x ATR; else sell
    at the 3rd day's close.
Signals use only data up to that day's close; the buy is at that close (a 3:50 PM run sees
nearly the closing price; the gap between 3:50 and 4:00 is not modelled). Costs per side
max($0.01, 0.05 %). Stops fill at the stop, or at the open on a gap, minus costs.
Only stocks priced $1 to $28 with 20-day average dollar volume over $20M.
"""
import collections, itertools, json, math, pickle, statistics, sys

IS_END = "2024-12-31"
START = "2021-11-01"


def slip(p, m=1.0):
    return m * max(0.01, 0.0005 * p)


def indicators(bars):
    days = sorted(bars)
    o = [bars[d][0] for d in days]; h = [bars[d][1] for d in days]; l = [bars[d][2] for d in days]
    c = [bars[d][3] for d in days]; v = [bars[d][4] for d in days]
    n = len(days)
    ind = {"days": days, "o": o, "h": h, "l": l, "c": c}

    def sma(k):
        out = [None] * n; s = 0.0
        for i in range(n):
            s += c[i]
            if i >= k:
                s -= c[i - k]
            if i >= k - 1:
                out[i] = s / k
        return out
    for k in (5, 50, 100, 200):
        ind["sma%d" % k] = sma(k)
    # RSI(2), Wilder
    rsi = [None] * n; ag = al = None
    for i in range(1, n):
        ch = c[i] - c[i - 1]; g = max(ch, 0); lo = max(-ch, 0)
        if i == 2:
            ag = (g + max(c[1] - c[0], 0)) / 2; al = (lo + max(c[0] - c[1], 0)) / 2
        elif i > 2:
            ag = (ag * 1 + g) / 2; al = (al * 1 + lo) / 2
        if i >= 2:
            rsi[i] = 100.0 if al == 0 else 100 - 100 / (1 + ag / al)
    ind["rsi2"] = rsi
    # ATR(14) Wilder
    atr = [None] * n; a = None
    for i in range(1, n):
        tr = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
        if i < 14:
            a = (a or 0) + tr / 14
            if i == 13:
                atr[i] = a
        else:
            a = (a * 13 + tr) / 14
            atr[i] = a
    ind["atr"] = atr
    dv = [None] * n; s = 0.0
    for i in range(n):
        s += c[i] * v[i]
        if i >= 20:
            s -= c[i - 20] * v[i - 20]
        if i >= 19:
            dv[i] = s / 20
    ind["dv20"] = dv
    hh = {}
    for k in (10, 20):
        arr = [None] * n
        for i in range(k, n):
            arr[i] = max(h[i - k:i])
        hh[k] = arr
    ind["hh"] = hh
    return ind


def signals(ind, strat, p):
    """-> {i: (strength, stop, target)} for signal days i."""
    out = {}
    c = ind["c"]
    for i in range(200, len(c) - 1):
        if not (1 <= c[i] <= 28) or ind["dv20"][i] is None or ind["dv20"][i] < 20e6 or ind["atr"][i] is None:
            continue
        atr = ind["atr"][i]
        if strat == "MR":
            tr = ind["sma%d" % p["trend"]][i]
            if tr and c[i] > tr and ind["rsi2"][i] is not None and ind["rsi2"][i] < p["rsi"]:
                stop = c[i] - p["stop"] * atr if p["stop"] else None
                out[i] = (-ind["rsi2"][i], stop, None)
        else:
            lvl = ind["hh"][p["n"]][i]
            if lvl and c[i] > lvl and ind["sma50"][i] and c[i] > ind["sma50"][i]:
                stop = c[i] - p["stop"] * atr
                tgt = c[i] + 2 * atr if p["target"] else None
                out[i] = (c[i] / lvl - 1, stop, tgt)
    return out


def trade_out(ind, i, entry_fill, stop, tgt, strat, cost):
    """Walk days i+1..i+3. -> (exit index, exit price, why)."""
    o, h, l, c = ind["o"], ind["h"], ind["l"], ind["c"]
    for j in range(i + 1, min(i + 4, len(c))):
        if stop is not None:
            if o[j] <= stop:
                return j, o[j] - slip(o[j], cost), "gap-stop"
            if l[j] <= stop:
                return j, stop - slip(stop, cost), "stop"
        if tgt is not None and h[j] >= tgt + 0.01:
            return j, tgt, "target"
        if strat == "MR" and ind["sma5"][j] and c[j] > ind["sma5"][j]:
            return j, c[j] - slip(c[j], cost), "bounce"
        if j == i + 3:
            return j, c[j] - slip(c[j], cost), "day3"
    j = len(c) - 1
    return j, c[j] - slip(c[j], cost), "open-at-end"


def raw_trades(inds, strat, p, cost=1.0):
    trades = []
    for sym, ind in inds.items():
        if sym == "SPY":
            continue
        for i, (st, stop, tgt) in signals(ind, strat, p).items():
            d = ind["days"][i]
            if d < START:
                continue
            fill = ind["c"][i] + slip(ind["c"][i], cost)
            j, xp, why = trade_out(ind, i, fill, stop, tgt, strat, cost)
            if why == "open-at-end":
                continue
            trades.append({"sym": sym, "day": d, "exit_day": ind["days"][j], "fill": fill, "exit": xp,
                           "pct": xp / fill - 1, "why": why, "strength": st, "i": i, "j": j})
    trades.sort(key=lambda t: t["day"])
    return trades


def summarize(tr, notional=1000.0):
    if not tr:
        return {"n": 0}
    xs = [t["pct"] * notional for t in tr]
    cum = peak = mdd = 0.0
    for x in xs:
        cum += x; peak = max(peak, cum); mdd = max(mdd, peak - cum)
    w = [x for x in xs if x > 0]; ls = [x for x in xs if x <= 0]
    sd = statistics.pstdev(xs)
    return {"n": len(xs), "win": len(w) / len(xs), "avg_win": statistics.mean(w) if w else 0,
            "avg_loss": statistics.mean(ls) if ls else 0, "per": statistics.mean(xs), "total": sum(xs),
            "mdd": mdd, "t": statistics.mean(xs) / (sd / math.sqrt(len(xs))) if sd else 0}


def portfolio(inds, strat, p, start, end, cash0=32.0, cost=1.0):
    """$32 account, whole shares, settled cash only (T+1), one position per stock."""
    sig = {}
    for sym, ind in inds.items():
        if sym == "SPY":
            continue
        for i, v in signals(ind, strat, p).items():
            sig.setdefault(ind["days"][i], []).append((sym, i, v))
    all_days = sorted(d for d in inds["SPY"]["days"] if start <= d <= end)
    settled, pending = cash0, 0.0
    pos = []                      # dicts: sym, i, shares, fill, stop, tgt, xj, xp
    trades, curve = [], []
    for d in all_days:
        settled += pending; pending = 0.0
        still = []
        for q in pos:
            ind = inds[q["sym"]]
            if ind["days"][q["xj"]] == d:
                pending += q["shares"] * q["xp"]
                trades.append(dict(q, pnl=q["shares"] * (q["xp"] - q["fill"]), exit_day=d))
            else:
                still.append(q)
        pos = still
        held = {q["sym"] for q in pos}
        cands = sorted(sig.get(d, []), key=lambda x: -x[2][0])
        for sym, i, (st, stop, tgt) in cands:
            if sym in held:
                continue
            ind = inds[sym]
            fill = round(ind["c"][i] + slip(ind["c"][i], cost), 2)
            shares = int(math.floor(settled * 0.95 / fill))
            if shares <= 0:
                continue
            j, xp, why = trade_out(ind, i, fill, stop, tgt, strat, cost)
            if why == "open-at-end":
                continue
            settled -= shares * fill
            pos.append({"sym": sym, "i": i, "day": d, "shares": shares, "fill": fill, "xj": j,
                        "xp": round(xp, 2), "why": why})
            held.add(sym)
        mtm = settled + pending + sum(q["shares"] * inds[q["sym"]]["c"][inds[q["sym"]]["days"].index(d)]
                                      if d in inds[q["sym"]]["days"] else q["shares"] * q["fill"] for q in pos)
        curve.append((d, mtm))
    eq = [v for _, v in curve]
    peak = eq[0]; mdd = mddp = 0
    for v in eq:
        peak = max(peak, v); mdd = max(mdd, peak - v); mddp = max(mddp, (peak - v) / peak)
    return {"trades": len(trades), "win": (sum(1 for t in trades if t["pnl"] > 0) / len(trades)) if trades else 0,
            "per": statistics.mean([t["pnl"] for t in trades]) if trades else 0,
            "start": cash0, "end": eq[-1], "mdd": mdd, "mdd_pct": mddp}


GRID = {
    "MR": [dict(rsi=r, trend=t, stop=s) for r in (5, 10) for t in (50, 200) for s in (0, 2.0)],
    "BO": [dict(n=n, stop=s, target=tg) for n in (10, 20) for s in (1.5, 2.5) for tg in (0, 1)],
}


def main():
    db = pickle.load(open("bars.pkl", "rb"))
    inds = {s: indicators(b) for s, b in db["daily"].items()}
    out = {}
    for strat, grid in GRID.items():
        rows = []
        for p in grid:
            tr = raw_trades(inds, strat, p)
            ins = [t for t in tr if t["day"] <= IS_END]
            oos = [t for t in tr if t["day"] > IS_END]
            rows.append({"p": p, "is": summarize(ins), "oos": summarize(oos),
                         "oos_nocost": summarize([t for t in raw_trades(inds, strat, p, cost=0.0) if t["day"] > IS_END])})
        ok = [r for r in rows if r["is"]["n"] >= 100]
        best = max(ok, key=lambda r: r["is"]["per"])
        best["pf_oos"] = portfolio(inds, strat, best["p"], "2025-01-01", "2026-12-17")
        best["pf_is"] = portfolio(inds, strat, best["p"], START, IS_END)
        out[strat] = {"grid": rows, "chosen": best}
    spy = inds["SPY"]; d = spy["days"]
    i0 = next(i for i, x in enumerate(d) if x > IS_END)
    out["spy_oos_pct"] = spy["c"][-1] / spy["c"][i0 - 1] - 1
    json.dump(out, open("swing_results.json", "w"), indent=1, default=str)
    for strat in GRID:
        print("==", strat)
        for r in out[strat]["grid"]:
            print(r["p"], "IS n=%d per=%.2f" % (r["is"]["n"], r["is"].get("per", 0)),
                  "| OOS n=%d per=%.2f win=%.2f t=%.2f nocost=%.2f" % (r["oos"]["n"], r["oos"].get("per", 0),
                                                                       r["oos"].get("win", 0), r["oos"].get("t", 0),
                                                                       r["oos_nocost"].get("per", 0)))
        c = out[strat]["chosen"]
        print("chosen", c["p"], "OOS", c["oos"], "\n  $32 OOS", c["pf_oos"], "\n  $32 IS", c["pf_is"])
    print("SPY OOS", out["spy_oos_pct"])


if __name__ == "__main__":
    main()
