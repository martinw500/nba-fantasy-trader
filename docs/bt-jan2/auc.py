"""Does the listed date give away a long absence? AUC of the listed days for absences over 21 days, on day 0/4/10 out: the sim against the archived ESPN pages."""
import sys, os
sys.path.insert(0, os.getcwd()); sys.argv = ["x"]
import numpy as np, pandas as pd, fullseason as fs
D = lambda a, b: (fs.date.fromisoformat(b) - fs.date.fromisoformat(a)).days
def auc(r, s):
    a, b = s[r > 21], s[r <= 21]
    return round(float(((a[:, None] > b).mean() + .5 * (a[:, None] == b).mean())), 3), len(a), len(b), round(float((a <= 7).mean()), 2)
for season in ("2023-24", "2024-25"):
    w = fs.World(season); day = {}; rows = []
    for d, feed in w.feed.items():
        for nm, r in feed.items():
            k = fs.model.norm(nm)
            if r["status"] != "O" or "(rest)" in r["note"] or w.base.MIN.get(k, 0) < 20: continue
            last = max((x for x in w.played.get(k, ()) if x < d), default=w.weeks[0][0]); nx = next((x for x in w.played.get(k, ()) if x > d), None)
            rows.append((D(last, d), D(d, nx) if nx else 99, D(d, r["return"])))
    x = np.array(rows); print(season, {f"out {a}-{b} days": auc(x[m, 1], x[m, 2]) for a, b in ((0, 3), (4, 8), (9, 15)) if (m := (x[:, 0] >= a) & (x[:, 0] <= b)).any()})
x = pd.read_csv("docs/bt-jan2/espn_dates.csv", parse_dates=["page", "e", "nxt"]); x = x[(x.st == "O") & (x.e > x.page) & ~x.rest & ~x.listed & (x.mins >= 20)]
print("real ESPN pages, any day out:", auc((x.nxt - x.page).dt.days.fillna(99).to_numpy(), (x.e - x.page).dt.days.to_numpy()))
