"""A healthy player (not on that day's NBA report, nor the one for the game he missed) who sat his team's last game: how often he plays the next, by games sat in a row and his minutes so far that season."""
import sys, os, json, bisect
sys.path.insert(0, os.getcwd())
import model, pandas as pd
R = []
for s in ("2021-22", "2022-23", "2023-24", "2024-25", "2025-26"):
    g = model.gamelogs(s); g["d"] = g.GAME_DATE.dt.strftime("%Y-%m-%d"); rep = json.load(open(f"data/nbainj_{s}.json")); on = {}
    for d, rows in rep.items():
        for day, k, st, why, tm in rows: on.setdefault((k, day), set()).add(st)
    days = {t: sorted(x.d.unique()) for t, x in g.groupby("TEAM_ABBREVIATION")}; covered = {day for rows in rep.values() for day, *_ in rows}
    for (k, t), x in g.groupby(["key", "TEAM_ABBREVIATION"]):
        D, pl, mins = days[t], set(x.d), dict(zip(x.d, x.MIN)); tot = n = run = 0
        other = set(g.d[(g.key == k) & (g.TEAM_ABBREVIATION != t)])
        for i, d in enumerate(D):
            if n >= 5 and run and d in covered and not any(o <= d for o in other if o > D[i - run]):
                if not on.get((k, d)) and not on.get((k, D[i - 1])):
                    R.append((s, k, run, tot / n, n / i, d in pl))
            if d in pl: tot += mins[d]; n += 1; run = 0
            elif n: run += 1
x = pd.DataFrame(R, columns="season key run mins share played".split()); x["m"] = pd.cut(x.mins, [0, 15, 20, 25, 48]); x["r"] = pd.cut(x.run, [0, 1, 2, 4, 9, 99])
print(x.groupby(["m", "r"], observed=True).played.agg(["size", "mean"]).round(2).unstack().to_string())
z = x[(x.mins > 20)]; print(z.groupby("season").played.agg(["size", "mean"]).round(3)); print("players", z.key.nunique(), z.key.value_counts().head(12).to_dict())
