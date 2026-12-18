#!/usr/bin/env python3
"""Backtest of the live Day Trader routine (ROUTINE.md) on Robinhood 5-minute bars.

Rules replayed (from ROUTINE.md and the trader-* scripts):
- Trade runs at 9:50, 10:20, 11:20, 12:20, 13:20, 14:20 ET (early close: up to 12:20).
- Scan: 15-minute opening range (9:30, 9:35, 9:40 bars). A hit = first completed bar after
  the range that CLOSES above the range high (any time from 9:45 to the run). A chart is
  usable only if every 5-minute bar from 9:30 to the run is there. Last close >= $1.
- Hits in order of breakout time, then symbol. Buy each one priced <= $28 not already held.
- Live price L (the bar after the run starts) must be above the plan stop (range midpoint,
  rounded down to the cent). Stop = midpoint, capped at 2 % under L. Target = 1R from L,
  raised so target - stop >= $0.10. Risk under 0.05 % of L: skipped (exit.py refuses it).
- Size (size.py): whole shares = floor(min(2 / risk, 30 / L, (cash - 5 % buffer) / L)).
- Daily loss cap (check.py): realized losses today (gains don't offset) + open risk at the
  stops + this trade's max loss <= 10 % of the day's starting settled cash.
- Settled cash only; sale proceeds settle the next trading day (T+1).
- Exits: OCO stop (stop-market: fills at the stop, or at the open on a gap, minus slippage)
  and take-profit limit (fills at the target only if the bar trades a cent through it).
  A bar that touches both counts as the stop. Anything left is sold at 3:50 PM.
Not replayed: the earnings-date skip and the Yahoo price check (no history for them).
"""
import argparse, bisect, collections, json, math, pickle, random, statistics

RUNS = [20, 50, 110, 170, 230, 290]          # minutes after 9:30: 9:50, 10:20 ... 2:20
EXIT_SLOT = 76                                # the 3:50 PM bar
N_OR = 3


def floor_c(x):
    return math.floor(x * 100 + 1e-9) / 100.0


def round_c(x):
    return math.floor(x * 100 + 0.5 + 1e-9) / 100.0


def ceil_c(x):
    return math.ceil(x * 100 - 1e-9) / 100.0


def slip(price, mult):
    return mult * max(0.01, 0.0005 * price)


def scan(day_bars, n):
    """Hits at a run that sees n completed bars: [(hit_slot, sym, hit_price, or_hi, or_lo)]."""
    hits = []
    for sym, bars in day_bars.items():
        if any(k not in bars for k in range(n)):
            continue                          # a missing bar: the scanner skips the chart
        if bars[n - 1][3] < 1.0:
            continue
        oh = max(bars[k][1] for k in range(N_OR))
        ol = min(bars[k][2] for k in range(N_OR))
        for k in range(N_OR, n):
            if bars[k][3] > oh:
                hits.append((k, sym, round_c(bars[k][3]), oh, ol))
                break
    hits.sort(key=lambda h: (h[0], h[1]))
    return hits


def plan(L, oh, ol):
    """-> (stop, target) or None (skip)."""
    mid_stop = floor_c((round_c(oh) + round_c(ol)) / 2)
    if L <= mid_stop:
        return None                           # already below its stop
    stop = mid_stop
    if (L - stop) / L > 0.02:
        stop = floor_c(L * 0.98)
    if stop >= L or L - stop < L * 0.0005:
        return None
    target = round_c(L + (L - stop))
    if target - stop < 0.10 - 1e-9:
        target = round_c(stop + 0.10)
    return stop, target


def walk_exit(bars, e, stop, target, fill, cost, last_slot):
    """Follow the position from the entry bar e. -> (exit_slot, exit_price, why)."""
    for j in range(e, last_slot + 1):
        b = bars.get(j)
        if b is None:
            continue
        o, h, l, c, v = b
        if j == last_slot and j != e:
            return j, round_c(o - slip(o, cost)), "time"
        if j > e and o <= stop:
            return j, round_c(o - slip(o, cost)), "gap-stop"
        if l <= stop:
            return j, round_c(stop - slip(stop, cost)), "stop"
        if h >= target + 0.01:
            return j, target, "target"
    # no exit bar found (missing bars at the end): last close available
    js = [j for j in bars if e <= j <= last_slot]
    j = max(js)
    return j, round_c(bars[j][3] - slip(bars[j][3], cost)), "time"


def run(data, days, cost=1.0, delay=1, mode="live", start_cash=32.0, runs=RUNS, notional=1000.0,
        early=("2026-11-27",)):
    trades = []
    settled = start_cash
    pending = 0.0                              # sale proceeds settling next trading day
    equity_curve = []
    for d in days:
        settled += pending
        pending = 0.0
        day_bars = data[d]
        is_early = d in early
        last_slot = 41 if is_early else EXIT_SLOT          # 12:55 bar on a 1 PM close
        day_runs = [r for r in runs if not is_early or r <= 170]
        day_start = settled
        limit = floor_c(0.10 * day_start)
        cash = settled
        open_pos = []                                    # dicts with exit info
        for T in day_runs:
            n = T // 5
            e = n + delay                                # bar starting at T + 5*delay
            if e > last_slot - 1:
                continue
            held = {p["sym"] for p in open_pos if p["exit_slot"] * 5 >= T}
            realized = sum(max(0.0, -p["pnl"]) for p in open_pos if p["exit_slot"] * 5 < T)
            open_risk = sum(p["shares"] * max(0.0, p["fill"] - p["stop"]) for p in open_pos
                            if p["exit_slot"] * 5 >= T)
            used = realized + open_risk
            for k, sym, hp, oh, ol in scan(day_bars, n):
                if hp > 28 or sym in held:
                    continue
                bars = day_bars[sym]
                if e not in bars:
                    continue
                L = round_c(bars[e][0])
                p = plan(L, oh, ol)
                if p is None:
                    continue
                stop, target = p
                fill = ceil_c(L + slip(L, cost))
                if mode == "live":
                    risk = L - stop
                    budget = cash
                    avail = budget - round(budget * 0.05, 2)
                    shares = int(min(math.floor(2.0 / risk + 1e-9), math.floor(30.0 / L + 1e-9),
                                     math.floor(avail / L + 1e-9) if avail > 0 else 0))
                    if shares <= 0:
                        continue
                    if shares * fill > cash + 1e-9:
                        shares = int(math.floor(cash / fill))
                        if shares <= 0:
                            continue
                    max_loss = shares * risk
                    if used + max_loss > limit + 1e-9:
                        continue
                else:
                    shares = notional / fill
                xs, xp, why = walk_exit(bars, e, stop, target, fill, cost, last_slot)
                pnl = shares * (xp - fill)
                t = dict(day=d, run=T, sym=sym, hit_slot=k, entry_slot=e, L=L, fill=fill, stop=stop,
                         target=target, shares=shares, exit_slot=xs, exit=xp, why=why, pnl=pnl,
                         R=(xp - fill) / (fill - stop), pct=(xp - fill) / fill,
                         reentry=any(q["sym"] == sym for q in open_pos))
                open_pos.append(t)
                trades.append(t)
                held.add(sym)
                if mode == "live":
                    cash -= shares * fill
                    used += shares * (fill - stop)
        if mode == "live":
            proceeds = sum(p["shares"] * p["exit"] for p in open_pos)
            settled = cash
            pending = proceeds
        equity_curve.append((d, settled + pending))
    return trades, equity_curve


def stats(trades, key="pnl"):
    if not trades:
        return {"n": 0}
    xs = [t[key] for t in trades]
    wins = [x for x in xs if x > 0]
    losses = [x for x in xs if x <= 0]
    cum, peak, mdd = 0.0, 0.0, 0.0
    for x in xs:
        cum += x
        peak = max(peak, cum)
        mdd = max(mdd, peak - cum)
    sd = statistics.pstdev(xs) if len(xs) > 1 else 0
    return {"n": len(xs), "win_rate": len(wins) / len(xs), "avg_win": statistics.mean(wins) if wins else 0,
            "avg_loss": statistics.mean(losses) if losses else 0, "total": sum(xs), "per_trade": sum(xs) / len(xs),
            "max_dd": mdd, "t": (statistics.mean(xs) / (sd / math.sqrt(len(xs)))) if sd else 0}


def boot_ci(trades, key, n=2000, seed=19):
    """Day-block bootstrap 90 % interval of the mean per trade."""
    by_day = collections.defaultdict(list)
    for t in trades:
        by_day[t["day"]].append(t[key])
    days = list(by_day)
    rng = random.Random(seed)
    means = []
    for _ in range(n):
        xs = []
        for _ in days:
            xs.extend(by_day[rng.choice(days)])
        if xs:
            means.append(sum(xs) / len(xs))
    means.sort()
    return means[int(0.05 * len(means))], means[int(0.95 * len(means))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bars", default="bars.pkl")
    ap.add_argument("--out", default="results.json")
    a = ap.parse_args()
    db = pickle.load(open(a.bars, "rb"))
    data = db["data"]
    days = sorted(data)
    out = {"days": len(days), "first": days[0], "last": days[-1]}

    def summarize(trades, key):
        s = stats(trades, key)
        if trades:
            s["ci90"] = boot_ci(trades, key)
            s["why"] = dict(collections.Counter(t["why"] for t in trades))
            s["reentries"] = sum(1 for t in trades if t["reentry"])
        return s

    for cost in (0.0, 1.0, 2.0):
        for delay in (0, 1):
            tag = "cost%.0f_delay%d" % (cost, delay)
            live, curve = run(data, days, cost=cost, delay=delay, mode="live")
            raw, _ = run(data, days, cost=cost, delay=delay, mode="raw")
            first = [t for t in raw if t["run"] == 20]
            later = [t for t in raw if t["run"] != 20]
            eq = [v for _, v in curve]
            peak, mdd, mdd_pct = eq[0], 0, 0
            for v in eq:
                peak = max(peak, v)
                mdd = max(mdd, peak - v)
                mdd_pct = max(mdd_pct, (peak - v) / peak)
            res = {"live": summarize(live, "pnl"), "live_end": eq[-1], "live_mdd_eod": mdd,
                   "live_mdd_eod_pct": mdd_pct,
                   "live_days_traded": len({t["day"] for t in live}),
                   "raw_pnl1000": summarize(raw, "pnl"), "raw_R": summarize(raw, "R"),
                   "first_pnl1000": summarize(first, "pnl"), "first_R": summarize(first, "R"),
                   "later_pnl1000": summarize(later, "pnl"), "later_R": summarize(later, "R"),
                   "by_run": {str(r): summarize([t for t in raw if t["run"] == r], "pnl")
                              for r in RUNS},
                   "live_by_run": {str(r): summarize([t for t in live if t["run"] == r], "pnl")
                                   for r in RUNS},
                   "raw_by_month": {m: summarize([t for t in raw if t["day"][:7] == m], "pnl")
                                    for m in sorted({t["day"][:7] for t in raw})},
                   "first_fresh": summarize([t for t in first if t["hit_slot"] == 3], "pnl")}
            out[tag] = res
            if cost == 1.0 and delay == 1:
                json.dump({"live": live, "raw": raw, "curve": curve}, open("trades_base.json", "w"), default=str)
    json.dump(out, open(a.out, "w"), indent=1, default=str)
    print("wrote", a.out)


if __name__ == "__main__":
    main()
