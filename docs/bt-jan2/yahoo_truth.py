"""Every finished week, all 12 teams: Yahoo's final category totals and score against ours (Yahoo's daily lineups x our box scores)."""
import json, glob, sys, os
sys.path.insert(0, os.getcwd())
import pandas as pd, model
L = json.load(open("data/yahoo_lineups.json"))
g = model.gamelogs(model.CUR)
g["d"] = g.GAME_DATE.dt.strftime("%Y-%m-%d")
box = {(k, d): r for k, d, *r in g[["key", "d"] + model.RAW].itertuples(index=False)}
names = {}
fin = {}
for f in sorted(glob.glob("snapshots/yahoo-*.json")) + ["data/league.json"]:
    s = json.load(open(f))
    for r in s.get("results") or []:
        fin[r["week"], frozenset(r["teams"])] = r
    sched = s.get("schedule") or []
weeks = {w["week"]: w for w in sched}
keys = set(g.key)
miss, rows, off = {}, 0, []
catbad = 0
for (w, _), r in sorted(fin.items(), key=lambda x: x[0][0]):
    days = [str(d.date()) for d in pd.date_range(weeks[w]["start"], weeks[w]["end"])]
    tot = {}
    for t in r["teams"]:
        T = [0.0] * len(model.RAW)
        ok = True
        for d in days:
            lu = L["days"].get(d, {}).get(t)
            if lu is None:
                ok = False
                continue
            for n, nba, pos, slot in lu:
                if slot in ("BN", "IL", "IL+", "NA"):
                    continue
                k = model.norm(n)
                if k not in keys:
                    miss[n] = miss.get(n, 0) + 1
                b = box.get((k, d))
                if b is not None:
                    T = [a + x for a, x in zip(T, b)]
        tot[t] = T
        if not ok:
            off.append((w, t, "no lineups for a day")); continue
        rows += 1
        y = [r["totals"][t].get(c, 0) for c in model.RAW]
        df = {c: round(a - b, 1) for c, a, b in zip(model.RAW, T, y) if abs(a - b) > 0.01}
        if df:
            off.append((w, t, df))
    import numpy as np
    a, b = (np.array(tot[t]) for t in r["teams"])
    o = model.outcome(a, b, model.CATS)
    mine = [int((o == 1).sum()), int((o == 0).sum())]
    if mine != list(r["score"]):
        catbad += 1
        print("score differs", w, r["teams"], "Yahoo", r["score"], "ours", mine)
print("weeks", sorted({w for w, _ in fin}), "matchups", len(fin), "team-weeks", rows, "scores off", catbad)
print("unmatched names", miss)
for o in off:
    print(o)
