#!/usr/bin/env python3
"""Round 5: longer holds, bigger accounts, wider universe, vs buy-and-hold SPY / SPUS.

Data: Robinhood daily bars, split-adjusted (price only; dividends are left out for every
strategy and for SPY alike), Jan 2011 to Dec 16 2026.
Universe: 89 stocks that were in the S&P 100 around 2014 and still trade (chosen by an old
membership list, not by how they did since; companies that were bought out or delisted
since are missing, so some survivorship remains), and 28 ETFs.
Rules are chosen on 2012-2024 only (in-sample) and judged on Jan 2 2025 - Dec 16 2026.
Trades: signal at a close, orders at the next open, whole shares, cost max($0.01, 0.05%)
per share per side, settled cash only (sale proceeds usable the next trading day).
"""
import math, pickle, statistics, json, sys, itertools, collections

D = pickle.load(open("daily.pkl", "rb"))
ETF = ["SPY", "QQQ", "IWM", "DIA", "EFA", "EEM", "AGG", "TLT", "IEF", "SHY", "GLD", "SLV", "DBC", "VNQ",
       "XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLB", "XLU", "XLRE", "XLC", "SPUS", "HLAL", "BND"]
STOCKS = sorted(s for s in D if s not in ETF)
SECTORS = ["XLK", "XLF", "XLE", "XLV", "XLY", "XLP", "XLI", "XLB", "XLU"]
ASSETS = ["SPY", "QQQ", "IWM", "EFA", "EEM", "TLT", "IEF", "GLD", "DBC", "VNQ"]
CAL = [b[0] for b in D["SPY"]]
N = len(CAL)
IDX = {d: i for i, d in enumerate(CAL)}
IS = ("2012-01-03", "2024-12-31")
OOS = ("2025-01-02", "2026-12-16")
STRETCH = [("2025-01-02", "2025-08-29"), ("2025-09-02", "2026-04-30"), ("2026-05-01", "2026-12-16")]

# aligned arrays: O,H,L,C[sym][i] (None when missing)
O, Hh, Lw, C = {}, {}, {}, {}
for s, bars in D.items():
    o = [None] * N; h = [None] * N; l = [None] * N; c = [None] * N
    for d, oo, hh, ll, cc, v in bars:
        if d in IDX:
            i = IDX[d]; o[i], h[i], l[i], c[i] = oo, hh, ll, cc
    # carry last close through gaps for valuation only
    O[s], Hh[s], Lw[s], C[s] = o, h, l, c


def last_close(s, i):
    c = C[s]
    while i >= 0 and c[i] is None:
        i -= 1
    return c[i] if i >= 0 else None


def ret(s, i, k):
    a, b = C[s][i - k] if i - k >= 0 else None, C[s][i]
    return (b / a - 1) if a and b else None


def sma(s, i, k):
    w = C[s][i - k + 1:i + 1]
    return sum(w) / k if i >= k - 1 and None not in w else None


def vol(s, i, k):
    w = C[s][i - k:i + 1]
    if i < k or None in w:
        return None
    r = [w[j] / w[j - 1] - 1 for j in range(1, len(w))]
    return statistics.pstdev(r)


def slip(p):
    return max(0.01, 0.0005 * p)


# ---------------------------------------------------------------- target functions
def tgt_momentum(i, p):
    """Jegadeesh-Titman 12-1: top K stocks by return from t-252 to t-21."""
    if p.get("filter") and not (C["SPY"][i] > (sma("SPY", i, 200) or 1e9)):
        return []
    sc = []
    for s in STOCKS:
        if C[s][i] is None or C[s][i - p["lb"]] is None or C[s][i - 21] is None:
            continue
        sc.append((C[s][i - 21] / C[s][i - p["lb"]] - 1, s))
    return [s for _, s in sorted(sc, reverse=True)[:p["k"]]]


def tgt_trend(i, p):
    """Faber/Zakamulin: hold SPY when it closes above its N-day SMA, else cash."""
    m = sma("SPY", i, p["n"])
    return ["SPY"] if m and C["SPY"][i] > m else []


def tgt_dual(i, p):
    """Antonacci Global Equities Momentum: SPY vs EFA vs AGG, 12-month return."""
    a, e, t = ret("SPY", i, p["lb"]), ret("EFA", i, p["lb"]), ret("SHY", i, p["lb"])
    if a is None or e is None or t is None:
        return []
    if a > t:
        return ["SPY"] if a >= e else ["EFA"]
    return ["AGG"]


def tgt_rotation(i, p, pool):
    sc = []
    for s in pool:
        r = ret(s, i, p["lb"]); m = sma(s, i, 200)
        if r is None:
            continue
        if p.get("filter") and not (m and C[s][i] > m):
            continue
        sc.append((r, s))
    return [s for _, s in sorted(sc, reverse=True)[:p["k"]]]


def tgt_lowvol(i, p):
    """Low-volatility anomaly (Baker, Bradley, Wurgler; Blitz & van Vliet): K stocks with the lowest 126-day volatility."""
    sc = [(v, s) for s in STOCKS if (v := vol(s, i, 126)) is not None]
    return [s for _, s in sorted(sc)[:p["k"]]]


def tgt_reversal(i, p):
    """Short-term reversal (Jegadeesh 1990; Lehmann 1990): K worst stocks over lb days, only in an uptrend market."""
    if p.get("filter") and not (C["SPY"][i] > (sma("SPY", i, 200) or 1e9)):
        return []
    sc = [(r, s) for s in STOCKS if (r := ret(s, i, p["lb"])) is not None]
    return [s for _, s in sorted(sc)[:p["k"]]]


def tgt_buyhold(i, p):
    return [p["sym"]]


TARGETS = {
    "momentum": (tgt_momentum, [dict(lb=lb, k=k, filter=f) for lb in (126, 252) for k in (3, 5, 10) for f in (0, 1)]),
    "trend_spy": (tgt_trend, [dict(n=n) for n in (100, 200)]),
    "dual_momentum": (tgt_dual, [dict(lb=lb) for lb in (126, 252)]),
    "sector_rotation": (lambda i, p: tgt_rotation(i, p, SECTORS), [dict(lb=lb, k=k, filter=f) for lb in (63, 126, 252) for k in (1, 3) for f in (0, 1)]),
    "asset_rotation": (lambda i, p: tgt_rotation(i, p, ASSETS), [dict(lb=lb, k=k, filter=f) for lb in (63, 126, 252) for k in (1, 3) for f in (0, 1)]),
    "low_volatility": (tgt_lowvol, [dict(k=k) for k in (5, 10)]),
    "reversal": (tgt_reversal, [dict(lb=lb, k=k, filter=f) for lb in (5, 21) for k in (3, 5, 10) for f in (0, 1)]),
}
HOLDS = [3, 5, 10, 21, 63]
AMOUNTS = [32, 500, 1000, 5000, 10000]


def simulate(fn, p, hold, start, end, cash0):
    """Rebalance every `hold` trading days. Equal weight across targets."""
    i0, i1 = IDX[start], IDX[end]
    settled, pending = float(cash0), 0.0
    pos = {}                      # sym -> shares
    want = []; want_val = 0.0
    curve = []; trades = 0; costs = 0.0
    for i in range(i0, i1 + 1):
        settled += pending; pending = 0.0
        k = i - i0
        if k > 0 and (k - 1) % hold == 0:          # rebalance: signal at yesterday's close
            want = fn(i - 1, p)
            eq = settled + sum(sh * last_close(s, i - 1) for s, sh in pos.items())
            want_val = eq / len(want) if want else 0.0
            for s in list(pos):                    # sell what is no longer wanted, at today's open
                if s not in want and O[s][i] is not None:
                    px = O[s][i] - slip(O[s][i])
                    pending += pos[s] * px; costs += pos[s] * slip(O[s][i]); trades += 1; del pos[s]
        for s in want:                             # buy (retry daily with newly settled cash)
            if s in pos or O[s][i] is None:
                continue
            px = O[s][i] + slip(O[s][i])
            n = int(min(want_val, settled) // px)
            if n > 0:
                pos[s] = n; settled -= n * px; costs += n * slip(O[s][i]); trades += 1
        curve.append(settled + pending + sum(sh * last_close(s, i) for s, sh in pos.items()))
    return result(curve, cash0, trades, costs)


def result(curve, cash0, trades, costs):
    peak = curve[0]; mdd = 0.0
    for v in curve:
        peak = max(peak, v); mdd = max(mdd, (peak - v) / peak if peak else 0)
    yrs = len(curve) / 252
    end = curve[-1]
    return {"end": end, "ret": end / cash0 - 1, "cagr": (end / cash0) ** (1 / yrs) - 1 if end > 0 else -1,
            "mdd": mdd, "trades": trades, "costs": costs, "curve": curve}


def bench(sym, start, end, cash0):
    return simulate(tgt_buyhold, {"sym": sym}, 10 ** 6, start, end, cash0)


def sharpe(curve):
    r = [curve[j] / curve[j - 1] - 1 for j in range(1, len(curve)) if curve[j - 1]]
    sd = statistics.pstdev(r)
    return statistics.mean(r) / sd * math.sqrt(252) if sd else 0


def bench_once(sym, start, end, cash0):
    """Buy as many whole shares as the cash allows on the first day, hold to the end."""
    i0, i1 = IDX[start], IDX[end]
    px = O[sym][i0] + slip(O[sym][i0]); n = int(cash0 // px); cash = cash0 - n * px
    curve = [cash + n * last_close(sym, i) for i in range(i0, i1 + 1)]
    return result(curve, cash0, 1 if n else 0, n * slip(O[sym][i0]))


# ---------------------------------------------------------------- swing strategies (stops, max hold)
def _ind(s):
    c, h, l = C[s], Hh[s], Lw[s]
    n = N; I = {}
    tr = [None] * n
    for i in range(1, n):
        if None in (h[i], l[i], c[i - 1]):
            continue
        tr[i] = max(h[i] - l[i], abs(h[i] - c[i - 1]), abs(l[i] - c[i - 1]))
    def wilder(xs, k):
        out = [None] * n; v = None; buf = []
        for i, x in enumerate(xs):
            if x is None:
                v = None; buf = []; continue
            if v is None:
                buf.append(x)
                if len(buf) == k:
                    v = sum(buf) / k
            else:
                v = (v * (k - 1) + x) / k
            out[i] = v
        return out
    I["atr"], I["atr20"] = wilder(tr, 14), wilder(tr, 20)
    up = [None] + [max(c[i] - c[i - 1], 0) if c[i] is not None and c[i - 1] is not None else None for i in range(1, n)]
    dn = [None] + [max(c[i - 1] - c[i], 0) if c[i] is not None and c[i - 1] is not None else None for i in range(1, n)]
    au, ad = wilder(up, 2), wilder(dn, 2)
    I["rsi2"] = [None if a is None or b is None else (100.0 if b == 0 else 100 - 100 / (1 + a / b)) for a, b in zip(au, ad)]
    def roll(f, src, k, lag=0):
        out = [None] * n
        for i in range(k + lag - 1, n):
            w = src[i - lag - k + 1:i - lag + 1]
            if None not in w:
                out[i] = f(w)
        return out
    I["sma5"] = roll(lambda w: sum(w) / 5, c, 5)
    I["sma200"] = roll(lambda w: sum(w) / 200, c, 200)
    I["hh20"] = roll(max, h, 20, 1)
    I["ll10"] = roll(min, l, 10, 1)
    I["lc7"] = roll(min, c, 7)
    I["hc7"] = roll(max, c, 7)
    ema = [None] * n; a = 2 / 21
    for i in range(n):
        if c[i] is None:
            continue
        ema[i] = c[i] if ema[i - 1] is None or i == 0 else a * c[i] + (1 - a) * ema[i - 1]
    I["ema20"] = ema
    pdm = [None] * n; mdm = [None] * n
    for i in range(1, n):
        if None in (h[i], h[i - 1], l[i], l[i - 1]):
            continue
        u, d = h[i] - h[i - 1], l[i - 1] - l[i]
        pdm[i] = u if u > d and u > 0 else 0.0; mdm[i] = d if d > u and d > 0 else 0.0
    st, sp, sm = wilder(tr, 14), wilder(pdm, 14), wilder(mdm, 14)
    pdi = [None if x is None or y is None or not y else 100 * x / y for x, y in zip(sp, st)]
    mdi = [None if x is None or y is None or not y else 100 * x / y for x, y in zip(sm, st)]
    dx = [None if p is None or m is None or p + m == 0 else 100 * abs(p - m) / (p + m) for p, m in zip(pdi, mdi)]
    I["adx"], I["pdi"], I["mdi"] = wilder(dx, 14), pdi, mdi
    return I


IND = None


def ind():
    global IND
    if IND is None:
        IND = {s: _ind(s) for s in STOCKS}
    return IND


def swing_signal(name, s, i):
    I = ind()[s]; c = C[s][i]
    if c is None or I["atr"][i] is None:
        return None
    atr = I["atr"][i]
    if name == "connors_rsi2":
        if I["sma200"][i] and c > I["sma200"][i] and I["rsi2"][i] is not None and I["rsi2"][i] < 10:
            return dict(rank=-I["rsi2"][i], entry="close", stop=c - 2 * atr, exit="sma5")
    elif name == "double_seven":
        if I["sma200"][i] and c > I["sma200"][i] and I["lc7"][i] is not None and c <= I["lc7"][i]:
            return dict(rank=c / I["sma200"][i], entry="close", stop=c - 2 * atr, exit="hc7")
    elif name == "turtle_s1":
        if I["hh20"][i] and c > I["hh20"][i] and I["atr20"][i]:
            return dict(rank=c / I["hh20"][i], entry="close", stop=c - 2 * I["atr20"][i], exit="ll10")
    elif name == "holy_grail":
        if I["adx"][i] and I["adx"][i] > 30 and I["pdi"][i] > I["mdi"][i] and Lw[s][i] <= I["ema20"][i] <= Hh[s][i]:
            return dict(rank=I["adx"][i], entry="stop", price=Hh[s][i] + 0.01, stop=Lw[s][i] - 0.01, exit="none")
    return None


SWINGS = ["connors_rsi2", "double_seven", "turtle_s1", "holy_grail"]
SIG_CACHE = {}


def signals_on(name, i):
    key = (name, i)
    if key not in SIG_CACHE:
        out = []
        for s in STOCKS:
            g = swing_signal(name, s, i)
            if g:
                out.append((g["rank"], s, g))
        SIG_CACHE[key] = sorted(out, reverse=True, key=lambda x: x[0])
    return SIG_CACHE[key]


def swing_sim(name, hold, start, end, cash0, risk_pct=0.0625, order_pct=0.9375, cap_pct=0.10):
    """Live rules scaled to the account: loss per trade <= risk_pct of day-start settled cash,
    order <= order_pct of it, open risk + the day's realized losses <= cap_pct of it."""
    i0, i1 = IDX[start], IDX[end]
    settled, pending = float(cash0), 0.0
    pos = []; curve = []; trades = 0; costs = 0.0; pend_entries = []
    for i in range(i0, i1 + 1):
        settled += pending; pending = 0.0
        day_cash = settled; limit = cap_pct * day_cash; realized = 0.0
        still = []
        for q in pos:                                  # exits
            s = q["s"]; o, h, l, c = O[s][i], Hh[s][i], Lw[s][i], C[s][i]
            if o is None:
                still.append(q); continue
            q["age"] += 1; xp = None
            if o <= q["stop"]:
                xp = o
            elif l <= q["stop"]:
                xp = q["stop"]
            else:
                I = ind()[s]; ex = q["exit"]
                if (ex == "sma5" and I["sma5"][i] and c > I["sma5"][i]) or (ex == "hc7" and I["hc7"][i] and c >= I["hc7"][i]) or \
                        (ex == "ll10" and I["ll10"][i] and c < I["ll10"][i]) or q["age"] >= hold:
                    xp = c
            if xp is None:
                still.append(q); continue
            xp -= slip(xp); pnl = q["n"] * (xp - q["fill"])
            pending += q["n"] * xp; costs += q["n"] * slip(xp); trades += 1; realized += max(0, -pnl)
        pos = still
        held = {q["s"] for q in pos}
        used = realized + sum(q["n"] * (q["fill"] - q["stop"]) for q in pos)
        cands = []
        for g in pend_entries:                         # yesterday's buy-stop orders (Holy Grail)
            s = g[1]
            if Hh[s][i] is not None and Hh[s][i] >= g[2]["price"]:
                cands.append((g[0], s, g[2], max(O[s][i], g[2]["price"])))
        pend_entries = []
        for r, s, g in signals_on(name, i):
            if g["entry"] == "close":
                cands.append((r, s, g, C[s][i]))
            elif i < i1:
                pend_entries.append((r, s, g))
        cash = settled
        for r, s, g, px in cands:
            if s in held:
                continue
            fill = px + slip(px); stop = math.floor(g["stop"] * 100) / 100
            risk = fill - stop
            if stop <= 0 or risk <= 0:
                continue
            n = int(min(risk_pct * day_cash / risk, order_pct * day_cash / fill, cash / fill))
            if n <= 0 or used + n * risk > limit:
                continue
            cash -= n * fill; costs += n * slip(px); used += n * risk; held.add(s)
            q = {"s": s, "n": n, "fill": fill, "stop": stop, "exit": g["exit"], "age": 0}
            if g["entry"] == "stop" and Lw[s][i] <= stop:          # stopped the same day
                xp = stop - slip(stop); pending += n * xp; trades += 1; continue
            pos.append(q)
        settled = cash
        curve.append(settled + pending + sum(q["n"] * last_close(q["s"], i) for q in pos))
    return result(curve, cash0, trades, costs)
