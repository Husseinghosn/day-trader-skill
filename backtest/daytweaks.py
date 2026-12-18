#!/usr/bin/env python3
"""The four day-trade tweaks, alone and combined, on the same 5-minute data and cost model as
backtest.py. Settings are picked on Mar 2 - Jul 31 2026 and judged on Aug 3 - Dec 17 2026.
  950    only the 9:50 run buys
  atr    only stocks over $10 with 20-day average dollar volume over $100M; stop k x ATR(14)
         (yesterday's daily ATR) under the live price instead of the range midpoint; 1R target
  limit  buy with a limit at the live price; fills only if a later bar within 15 minutes trades
         a cent under it (no slippage on the fill); otherwise no trade
  spy    only buy when SPY's latest completed 5-minute close is above its 9:30 open
"""
import json, math, pickle, statistics, sys
import importlib.util
spec = importlib.util.spec_from_file_location("bt", "backtest.py"); bt = importlib.util.module_from_spec(spec); spec.loader.exec_module(bt)
spec2 = importlib.util.spec_from_file_location("sw", "swing.py"); sw = importlib.util.module_from_spec(spec2); spec2.loader.exec_module(sw)

IS_END = "2026-07-31"


def prev_daily(inds):
    """(sym, day) -> (prev-day ATR14, prev-day 20d avg dollar volume)."""
    m = {}
    for s, ind in inds.items():
        for i in range(1, len(ind["days"])):
            m[(s, ind["days"][i])] = (ind["atr"][i - 1], ind["dv20"][i - 1])
    return m


def run(data, spy, pd, days, opt, mode="raw", cost=1.0, start_cash=32.0, notional=1000.0):
    runs = [20] if opt.get("950") else bt.RUNS
    trades, curve = [], []
    settled, pending = start_cash, 0.0
    for d in days:
        settled += pending; pending = 0.0
        day_bars = data[d]
        early = d == "2026-11-27"
        last = 41 if early else bt.EXIT_SLOT
        cash = settled; limit_loss = bt.floor_c(0.10 * settled)
        open_pos = []
        for T in [r for r in runs if not early or r <= 170]:
            n = T // 5; e = n + 1
            if e > last - 1:
                continue
            if opt.get("spy"):
                sb = spy.get(d, {})
                if (n - 1) not in sb or 0 not in sb or not sb[n - 1][3] > sb[0][0]:
                    continue
            held = {p["sym"] for p in open_pos if p["exit_slot"] * 5 >= T}
            used = sum(max(0.0, -p["pnl"]) for p in open_pos if p["exit_slot"] * 5 < T) + \
                sum(p["shares"] * max(0.0, p["fill"] - p["stop"]) for p in open_pos if p["exit_slot"] * 5 >= T)
            for k, sym, hp, oh, ol in bt.scan(day_bars, n):
                if hp > 28 or sym in held:
                    continue
                bars = day_bars[sym]
                if e not in bars:
                    continue
                L = bt.round_c(bars[e][0])
                p = bt.plan(L, oh, ol)
                if p is None:
                    continue
                stop, target = p
                if opt.get("atr"):
                    atr, dv = pd.get((sym, d), (None, None))
                    if atr is None or dv is None or L < 10 or dv < 100e6:
                        continue
                    stop = bt.floor_c(L - opt["atr"] * atr)
                    if stop <= 0 or stop >= L:
                        continue
                    target = bt.round_c(L + (L - stop))
                    if target - stop < 0.10:
                        target = bt.round_c(stop + 0.10)
                ent = e
                if opt.get("limit"):
                    ent = None
                    for j in range(e, min(e + 3, last)):
                        if j in bars and bars[j][2] <= L - 0.01:
                            ent = j; break
                    if ent is None:
                        continue
                    fill = L
                else:
                    fill = bt.ceil_c(L + bt.slip(L, cost))
                if mode == "live":
                    risk = L - stop
                    avail = cash - round(cash * 0.05, 2)
                    shares = int(min(math.floor(2.0 / risk + 1e-9), math.floor(30.0 / L + 1e-9),
                                     math.floor(avail / fill + 1e-9) if avail > 0 else 0))
                    if shares <= 0 or used + shares * risk > limit_loss + 1e-9:
                        continue
                else:
                    shares = notional / fill
                xs, xp, why = bt.walk_exit(bars, ent, stop, target, fill, cost, last)
                t = dict(day=d, run=T, sym=sym, shares=shares, fill=fill, stop=stop, exit_slot=xs, exit=xp,
                         why=why, pnl=shares * (xp - fill), R=(xp - fill) / (fill - stop), pct=xp / fill - 1)
                open_pos.append(t); trades.append(t); held.add(sym)
                if mode == "live":
                    cash -= shares * fill; used += shares * (fill - stop)
        if mode == "live":
            pending = sum(p["shares"] * p["exit"] for p in open_pos); settled = cash
        curve.append((d, settled + pending))
    return trades, curve


def summ(tr, key="pnl"):
    if not tr:
        return {"n": 0}
    xs = [t[key] for t in tr]
    cum = peak = mdd = 0.0
    for x in xs:
        cum += x; peak = max(peak, cum); mdd = max(mdd, peak - cum)
    w = [x for x in xs if x > 0]; sd = statistics.pstdev(xs)
    return {"n": len(xs), "win": len(w) / len(xs), "per": statistics.mean(xs), "total": sum(xs), "mdd": mdd,
            "avgR": statistics.mean(t["R"] for t in tr), "t": statistics.mean(xs) / (sd / math.sqrt(len(xs))) if sd else 0}


def main():
    db = pickle.load(open("bars.pkl", "rb"))
    data, spy = db["data"], db["spy"]
    inds = {s: sw.indicators(b) for s, b in db["daily"].items()}
    pd = prev_daily(inds)
    days = sorted(data)
    isd = [d for d in days if d <= IS_END]; oos = [d for d in days if d > IS_END]
    # pick the ATR multiple on the in-sample part only
    pick = {}
    for k in (0.5, 1.0):
        tr, _ = run(data, spy, pd, isd, {"atr": k})
        pick[k] = summ(tr)["per"] if tr else -1e9
    kbest = max(pick, key=pick.get)
    variants = {"as live": {}, "950": {"950": 1}, "atr": {"atr": kbest}, "limit": {"limit": 1}, "spy": {"spy": 1},
                "all four": {"950": 1, "atr": kbest, "limit": 1, "spy": 1},
                "950+limit+spy": {"950": 1, "limit": 1, "spy": 1}}
    out = {"atr_pick_is": pick, "atr_k": kbest}
    for name, opt in variants.items():
        tr_is, _ = run(data, spy, pd, isd, opt)
        tr_oos, _ = run(data, spy, pd, oos, opt)
        tr_nc, _ = run(data, spy, pd, oos, opt, cost=0.0)
        live, curve = run(data, spy, pd, oos, opt, mode="live")
        eq = [v for _, v in curve]; peak = eq[0]; mdd = 0
        for v in eq:
            peak = max(peak, v); mdd = max(mdd, peak - v)
        out[name] = {"is": summ(tr_is), "oos": summ(tr_oos), "oos_nocost": summ(tr_nc),
                     "live_oos": {"n": len(live), "win": (sum(t["pnl"] > 0 for t in live) / len(live)) if live else 0,
                                  "end": eq[-1], "mdd": mdd}}
        o = out[name]
        print("%-14s IS n=%4d per=%6.2f | OOS n=%4d win=%.2f per=%6.2f avgR=%6.3f tot=%8.1f mdd=%7.1f t=%5.2f nocost=%6.2f | $32: n=%d end=%.2f mdd=%.2f" % (
            name, o["is"].get("n", 0), o["is"].get("per", 0), o["oos"].get("n", 0), o["oos"].get("win", 0),
            o["oos"].get("per", 0), o["oos"].get("avgR", 0), o["oos"].get("total", 0), o["oos"].get("mdd", 0),
            o["oos"].get("t", 0), o["oos_nocost"].get("per", 0), o["live_oos"]["n"], o["live_oos"]["end"], o["live_oos"]["mdd"]))
    json.dump(out, open("daytweaks_results.json", "w"), indent=1)
    print("ATR pick (IS $/trade):", pick, "->", kbest)


if __name__ == "__main__":
    main()
