"""playfor.py's pickles (argv[1:]) -> each policy against starting everyone, paired by team-week, clustered by season-week."""
import sys, numpy as np, pandas as pd, model
d = pd.concat(map(pd.read_pickle, sys.argv[1:])); C = model.CATS
d["cats"] = d[C].sum(axis=1); d["won"] = (d.cats > 4.5) + .5 * (d.cats == 4.5)
K = ["season", "week", "me"]; base = d[d.pol == "all"].set_index(K)
print(f"{len(base)} team-weeks, {base.groupby(['season','week']).ngroups} weeks; games started {base.games.mean():.1f}")
def ci(x):  # paired difference, clustered by week
    g = x.groupby(level=["season", "week"]).agg(["sum", "size"]); m = g["sum"].sum() / g["size"].sum()
    return m, 1.96 * np.sqrt(((g["sum"] - m * g["size"]) ** 2).sum()) / g["size"].sum()
f = lambda x: "{:+6.2f} ±{:.2f}".format(*(100 * v for v in ci(x)))
def table(keep, lab):
    print(f"\n{lab}: {len(keep)} team-weeks")
    for p, x in d.groupby("pol", sort=False):
        if p == "all": continue
        x = x.set_index(K).loc[keep]; b = base.loc[keep]; c = p.split(">")[0].split()[0]
        s = f"  {p:10} sits {x.sits.mean():5.2f} games {x.games.mean():5.1f}"
        if c in C:
            z = x[c] - b[c]
            s += f"  {c} won {100*x[c].mean():.1f} vs {100*b[c].mean():.1f}: {f(z)}  [" + " ".join(f"{k[2:4]} {100*v:+.1f}" for k, v in z.groupby(level='season').mean().items()) + "]"
        s += f"  all cats {f(x.cats - b.cats)} (x.01)  matchup {f(x.won - b.won)}"
        if c not in C: s += "  [" + " ".join(f"{k[2:4]} {100*v:+.1f}" for k, v in (x.cats - b.cats).groupby(level='season').mean().items()) + "]"
        print(s)
table(base.index, "every week")
for c in ("FG%", "FT%", "TOV"):
    q = base[f"p4_{c}"]; table(base.index[(q > .3) & (q < .7)], f"{c} close on Friday (30-70%)")
