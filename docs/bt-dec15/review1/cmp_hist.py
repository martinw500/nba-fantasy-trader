import pandas as pd, numpy as np
h = pd.read_pickle("../injuries/hist.pkl")
print(h.shape, h.columns.tolist()[:30])
d = h[(h.status == "Doubtful")]
print("all doubtful rows", len(d), "m10>=15", (d.m10 >= 15).sum(), "unfiled", d.unfiled.sum() if "unfiled" in d else None)
print(d.kind.value_counts().head(12))
x = d[(d.m10 >= 15) & (d.season != "2026-27")]
print("2021-26 m10>=15:", len(x), " by n:", x.n.describe()[["mean", "50%"]].tolist())
print("y1 mean", x.y1.astype(float).mean())
print("m10 NaN among doubtful:", d.m10.isna().sum())
inj = h[~h.kind.isin(["gleague", "susp", "personal", "rest", "covid", "none"]) & (h.m10 >= 15) & (h.season != "2026-27")]
for st in ("Doubtful", "Questionable"):
    for lab, x in (("filed only (agent)", inj[(inj.status == st) & ~inj.unfiled]), ("unfiled only", inj[(inj.status == st) & inj.unfiled]), ("all", inj[inj.status == st])):
        print(st, lab, len(x), "y0 %.3f y1 %.3f y2 %.3f y3 %.3f" % tuple(x[f"y{j}"].astype(float).mean() for j in range(4)), " day-before status Doubtful share %.2f" % (x.sday == "Doubtful").mean())
# day-before listing doubtful (what the app has in the morning)
for lab, x in (("sday Doubtful, all", inj[inj.sday == "Doubtful"]), ("sday Doubtful, filed", inj[(inj.sday == "Doubtful") & ~inj.unfiled])):
    print(lab, len(x), "y0 %.3f y1 %.3f y2 %.3f y3 %.3f" % tuple(x[f"y{j}"].astype(float).mean() for j in range(4)))
# which teams are 'unfiled'
u = h[h.status == "Doubtful"].groupby("team").unfiled.mean().sort_values()
print("unfiled share by team (doubtful rows):", u.round(2).to_dict())
