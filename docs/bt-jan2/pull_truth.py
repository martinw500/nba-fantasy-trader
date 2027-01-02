"""Every pull's week-to-date totals, all 12 teams, against Yahoo's daily lineups x box scores to that day."""
import json, glob, sys, os
sys.path.insert(0, os.getcwd())
import pandas as pd, model
L = json.load(open("data/yahoo_lineups.json"))["days"]; g = model.gamelogs(model.CUR, 1e9); g["d"] = g.GAME_DATE.dt.strftime("%Y-%m-%d")
box = {(k, d): r for k, d, *r in g[["key", "d"] + model.RAW].itertuples(index=False)}; n = exact = 0; off = {}
for f in sorted(glob.glob("snapshots/yahoo-2*.json")):
    s = json.load(open(f)); m = s.get("matchup") or {}; day = m.get("from")
    if not day or not m.get("week_start") or any(x and x > 0 for x in (m.get("held") or {}).get("left", {}).values()): continue
    days = [str(x.date()) for x in pd.date_range(m["week_start"], day)]
    if (m.get("held") or {}).get("day") != day: days = days[:-1]
    if not days or any(d not in L for d in days): continue
    tipped = set((m.get("held") or {}).get("teams", ()))
    for pr in s["matchups"]:
        for t, y in pr.get("totals", {}).items():
            T = [0.0] * len(model.RAW)
            for d in days:
                for nm, nba, pos, slot in L[d].get(t, ()):
                    b = None if slot in ("BN", "IL", "IL+", "NA") or d == day and model.TRICODE.get(nba, nba) not in tipped else box.get((model.norm(nm), d))
                    if b is not None: T = [a + x for a, x in zip(T, b)]
            n += 1; e = {c: y[c] - a for c, a in zip(model.RAW, T) if y[c] != a}; exact += not e
            if abs(e.get("PTS", 0)) > 4: off.setdefault((day, s.get("pulled", "")[11:16]), {})[t] = e["PTS"]
print(n, "team totals over the pulls,", exact, "exact in every stat; Yahoo minus box scores, off by 5+ points:")
for k, v in off.items(): print("  ", *k, v)
