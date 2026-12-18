import json, time, research as R
out = {"bench": {}, "families": {}}
for a in R.AMOUNTS:
    out["bench"][a] = {s: {k: v for k, v in R.bench_once(s, *R.OOS, a).items() if k != "curve"} for s in ("SPY", "SPUS")}
    out["bench"][a]["SPY_stretches"] = [R.bench_once("SPY", *st, a)["ret"] for st in R.STRETCH]
def clean(r): return {k: v for k, v in r.items() if k != "curve"}
fams = {name: (fn, ps) for name, (fn, ps) in R.TARGETS.items()}
for name in R.SWINGS:
    fams[name] = (None, [{}])
for name, (fn, ps) in fams.items():
    t = time.time(); best = None; grid = []
    for p in ps:
        for h in R.HOLDS:
            r = R.swing_sim(name, h, *R.IS, 10000) if fn is None else R.simulate(fn, p, h, *R.IS, 10000)
            sh = R.sharpe(r["curve"]); grid.append((sh, p, h, r["cagr"], r["mdd"]))
            if best is None or sh > best[0]:
                best = (sh, p, h, r)
    sh, p, h, r = best
    fam = {"pick": {"params": p, "hold": h, "is_sharpe": sh, "is_cagr": r["cagr"], "is_mdd": r["mdd"]}, "oos": {}, "oos_holds": {}}
    for a in R.AMOUNTS:
        run = (lambda st, en, hh: R.swing_sim(name, hh, st, en, a)) if fn is None else (lambda st, en, hh: R.simulate(fn, p, hh, st, en, a))
        o = run(*R.OOS, h); o2 = clean(o); o2["sharpe"] = R.sharpe(o["curve"])
        o2["stretches"] = [run(*st, h)["ret"] for st in R.STRETCH]
        fam["oos"][a] = o2
    for hh in R.HOLDS:
        o = (R.swing_sim(name, hh, *R.OOS, 10000) if fn is None else R.simulate(fn, p, hh, *R.OOS, 10000))
        fam["oos_holds"][hh] = {"ret": o["ret"], "mdd": o["mdd"], "is_sharpe": next(g[0] for g in grid if g[1] == p and g[2] == hh)}
    fam["is_grid_top"] = [(round(g[0], 2), g[1], g[2], round(g[3], 3), round(g[4], 3)) for g in sorted(grid, key=lambda x: -x[0])[:5]]
    out["families"][name] = fam
    o = fam["oos"][10000]
    print("%-16s pick %s hold %d IS sharpe %.2f cagr %.1f%% | OOS $10k %+.1f%% mdd %.1f%% stretches %s | $1k %+.1f%% $500 %+.1f%% $32 %+.1f%%  (%.0fs)" % (
        name, p, h, sh, r["cagr"] * 100, o["ret"] * 100, o["mdd"] * 100, [round(x * 100, 1) for x in o["stretches"]],
        fam["oos"][1000]["ret"] * 100, fam["oos"][500]["ret"] * 100, fam["oos"][32]["ret"] * 100, time.time() - t), flush=True)
json.dump(out, open("round5_results.json", "w"), indent=1, default=str)
