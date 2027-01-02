"""Held out: one rate per listing, today's vs fitted on the other four seasons; and by minutes."""
import sys, os, json
sys.path.insert(0, os.getcwd())
import model, pandas as pd, numpy as np
src = open("docs/bt-jan2/listed.py").read().split("x[\"min\"]")[0].split("import model, pandas as pd, numpy as np")[1]
exec(src)
x = x[x.mins >= 20]; old = {"Probable": .92, "Questionable": .48, "Doubtful": .10}
nll = lambda p, y: -(np.log(np.clip(np.where(y, p, 1 - p), 1e-3, 1))).mean()
cell = pd.cut(x.mins, [0, 24, 30, 48]).astype(str)
for st, z in x.groupby("st"):
    for s, t in z.groupby("season"):
        r = z[z.season != s]; m = r.played.groupby(cell[r.index]).mean()
        print(st, s, len(t), "played", round(t.played.mean(), 3), "| loss today", round(nll(old[st], t.played), 4), "refit", round(nll(r.played.mean(), t.played), 4), "by minutes", round(nll(cell[t.index].map(m).to_numpy(), t.played), 4))
print(x.groupby(["st", cell]).played.agg(["size", "mean"]).round(3).to_string())
