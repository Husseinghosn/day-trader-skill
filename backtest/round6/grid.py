#!/usr/bin/env python3
"""Round 6: scale out as the price rises, buy more as it falls (Hussein's idea), on SPUS and SPY.

Each day's close is checked; any trade happens at the next day's open. Fractional shares,
cost max($0.01, 0.05%) per share per side, no interest on idle cash, price only (no dividends).
Settings:
  s      sell step: sell when the price is s, 2s, 3s ... above the anchor
  f      fraction of the position sold at each sell step
  b      buy step: buy when the price is b, 2b, 3b ... below the anchor
  u      fraction of the cash on hand used at each buy step
  res    share of the starting money kept as cash for dips
  x      sell everything when the price is x above the average cost (None = never)
  anchor "avg": steps are measured from the average cost; "last": from the last trade's price
After a full exit, buy back (with u of the cash) once the price is b below the exit price.
Picked on data before 2025 only; judged on Jan 2 2025 - Dec 16 2026.
"""
import itertools, json, math, statistics, sys
import research as R

S = [0.03, 0.05, 0.075, 0.10, 0.15, 0.20]
F = [0.10, 0.25, 0.50]
B = [0.03, 0.05, 0.075, 0.10]
U = [0.10, 0.25, 0.50]
RES = [0.0, 0.2, 0.3, 0.5]
X = [None, 0.25, 0.50]
ANCH = ["avg", "last"]
GRID = list(itertools.product(S, F, B, U, RES, X, ANCH))


def slip(p):
    return max(0.01, 0.0005 * p)


def run(sym, start, end, cash0=10000.0, p=None, whole=False, tax=False):
    s, f, b, u, res, x, anch = p
    O, C = R.O[sym], R.C[sym]
    i0, i1 = R.IDX[start], R.IDX[end]
    cash = cash0; sh = 0.0; cost = 0.0           # cost = total cost basis of shares held
    anchor = None; up = dn = 0; order = None
    curve = []; trades = 0; idle = 0.0; lots = []; st_gain = lt_gain = 0.0

    def buy(i, amt):
        nonlocal cash, sh, cost, trades
        px = O[i] + slip(O[i]); n = amt / px
        if whole:
            n = math.floor(n)
        if n <= 0 or n * px > cash + 1e-9:
            return False
        cash -= n * px; sh += n; cost += n * px; trades += 1; lots.append([i, n, px]); return True

    def sell(i, n):
        nonlocal cash, sh, cost, trades, st_gain, lt_gain
        if whole:
            n = math.floor(n + 1e-9)
        n = min(n, sh)
        if n <= 0:
            return False
        px = O[i] - slip(O[i]); cash += n * px; cost -= cost * n / sh; sh -= n; trades += 1
        left = n
        while left > 1e-12 and lots:              # FIFO lots for the tax view
            d, q, lp = lots[0]; t = min(q, left)
            g = t * (px - lp)
            if i - d >= 252:
                lt_gain += g
            else:
                st_gain += g
            left -= t; lots[0][1] -= t
            if lots[0][1] <= 1e-12:
                lots.pop(0)
        if sh < 1e-9:
            sh = 0.0; cost = 0.0
        return True

    for i in range(i0, i1 + 1):
        if O[i] is None:
            curve.append(cash + sh * (R.last_close(sym, i) or 0)); continue
        if i == i0:
            buy(i, cash0 * (1 - res)); anchor = O[i]
        elif order:
            kind, amt = order; px = O[i]
            if kind == "buy" and buy(i, amt):
                if anch == "last" or sh == 0:
                    anchor = px
                else:
                    anchor = cost / sh
                up = dn = 0
                if anch == "avg":
                    dn = 0
            elif kind == "sell" and sell(i, amt):
                if sh == 0:
                    anchor = px; up = dn = 0
                elif anch == "last":
                    anchor = px; up = dn = 0
                else:
                    up += 1; dn = 0
            elif kind == "sellall" and sell(i, sh):
                anchor = px; up = dn = 0
        order = None
        c = C[i]
        if c is not None:
            avg = cost / sh if sh else None
            ref = anchor if anch == "last" or sh == 0 else avg
            if sh and x is not None and c >= avg * (1 + x):
                order = ("sellall", sh)
            elif sh and c >= ref * (1 + s * (up + 1 if anch == "avg" else 1)):
                order = ("sell", sh * f)
            elif cash > 1 and c <= ref * (1 - b * (1 if anch == "last" or sh == 0 else 1)):
                order = ("buy", cash * u)
        v = cash + sh * (c if c is not None else R.last_close(sym, i))
        curve.append(v); idle += cash / v if v else 0
    r = R.result(curve, cash0, trades, 0.0)
    r["idle"] = idle / len(curve); r["sharpe"] = R.sharpe(curve)
    r["st_gain"], r["lt_gain"] = st_gain, lt_gain
    r["unrealized"] = sh * (C[i1] or 0) - cost
    return r


def hold(sym, start, end, cash0=10000.0, whole=False):
    return run(sym, start, end, cash0, (9, 1, 9, 0, 0.0, None, "last"), whole)   # buys once, never trades again


def main():
    out = {}
    for sym, is_ in (("SPUS", ("2020-01-02", "2024-12-31")), ("SPY", ("2012-01-03", "2024-12-31"))):
        grid = []
        for p in GRID:
            r = run(sym, *is_, p=p)
            grid.append((r["end"], r["sharpe"], p, r["mdd"], r["trades"], r["idle"]))
        h_is = hold(sym, *is_)
        best_ret = max(grid, key=lambda g: g[0]); best_sh = max(grid, key=lambda g: g[1])
        beat = sum(g[0] > h_is["end"] for g in grid)
        res = {"is_hold": {k: h_is[k] for k in ("ret", "mdd", "sharpe")}, "is_beat_hold": beat, "n_grid": len(grid)}
        for tag, g in (("best_return", best_ret), ("best_sharpe", best_sh)):
            o = run(sym, *R.OOS, p=g[2]); st = [run(sym, *x, p=g[2])["ret"] for x in R.STRETCH]
            res[tag] = {"params": g[2], "is_ret": g[0] / 10000 - 1, "is_sharpe": g[1], "is_mdd": g[3], "is_trades": g[4],
                        "is_idle": g[5], "oos": {k: o[k] for k in ("ret", "mdd", "trades", "idle", "sharpe", "st_gain", "lt_gain", "unrealized")},
                        "oos_stretches": st}
        # how the whole grid did out of sample, and the top 20 in-sample
        oos_all = [(run(sym, *R.OOS, p=g[2])["ret"], g[2]) for g in sorted(grid, key=lambda g: -g[0])[:50]]
        h = hold(sym, *R.OOS)
        res["oos_hold"] = {k: h[k] for k in ("ret", "mdd", "sharpe")}
        res["oos_hold_stretches"] = [hold(sym, *x)["ret"] for x in R.STRETCH]
        res["top50_is_oos"] = {"median": statistics.median(r for r, _ in oos_all), "beat_hold": sum(r > h["ret"] for r, _ in oos_all)}
        res["top10_is"] = [(round(g[0] / 10000 - 1, 3), round(g[1], 2), g[2], round(g[3], 3), g[4], round(g[5], 2)) for g in sorted(grid, key=lambda g: -g[0])[:10]]
        out[sym] = res
        print(sym, json.dumps(res, default=str)[:3000], flush=True)
    json.dump(out, open("grid_results.json", "w"), indent=1, default=str)


if __name__ == "__main__":
    main()
