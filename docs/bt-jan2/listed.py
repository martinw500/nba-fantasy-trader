"""The NBA's 5 PM report, 2021-22 to 2025-26: how often players so listed for that day's (or the next day's) game played, by minutes."""
import sys, os, json
sys.path.insert(0, os.getcwd())
import model, pandas as pd, numpy as np
R = []
for s in ("2021-22", "2022-23", "2023-24", "2024-25", "2025-26"):
    y = int(s[:4]); g = model.gamelogs(s); g["d"] = g.GAME_DATE.dt.strftime("%Y-%m-%d"); box = set(zip(g.key, g.d)); games = set(zip(g.TEAM_ABBREVIATION, g.d))
    b = model.baseline(model.fetch(f"{y-1}-{y%100:02d}"), model.fetch(f"{y-2}-{(y-1)%100:02d}")).MIN; m = g.groupby("key").MIN.mean(); rep = json.load(open(f"data/nbainj_{s}.json"))
    for d, rows in rep.items():
        for day, k, st, why, tm in rows:
            if st in ("Questionable", "Doubtful", "Probable") and (tm, day) in games and k in m.index:
                R.append((s, st, "same day" if day == d else "day before", max(m[k], b.get(k, 0)), (k, day) in box))
x = pd.DataFrame(R, columns="season st when mins played".split()); x["min"] = pd.cut(x.mins, [0, 15, 24, 30, 48])
print(x.groupby(["st", "when", "min"], observed=True).played.agg(["size", "mean"]).round(3).unstack("min").to_string())
z = x[(x.mins >= 15)]
print(z.groupby(["st", "when", "season"]).played.mean().unstack("season").round(3).to_string())
