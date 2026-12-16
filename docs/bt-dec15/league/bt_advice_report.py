"""Scores bt_advice.py's rows. .venv/bin/python bt_advice_report.py"""
import pickle, numpy as np, pandas as pd, model
rng = np.random.default_rng(0)
with open(model.ROOT / "out" / "advice.pkl", "rb") as h:
    R, D = pickle.load(h)
R["td"] = R.file + R.team; R["tw"] = R.team + R.week.astype(str)
def boot(v, cl, B=4000):
    x = pd.DataFrame({"n": np.asarray(v, float), "d": 1.0, "c": list(cl)}).dropna().groupby("c").sum().to_numpy()
    s = x[rng.integers(len(x), size=(B, len(x)))].sum(1); r = s[:, 0] / s[:, 1]
    return x[:, 0].sum() / x[:, 1].sum(), *np.percentile(r, [2.5, 97.5]), len(x)
fmt = lambda b, k=1, n=2: f"{k*b[0]:+.{n}f} [{k*b[1]:+.{n}f}, {k*b[2]:+.{n}f}]"
top = R[R["rank"] == 1].sort_values(["team", "from"])
# one row a pick: the first snapshot of a run with the same add for the same team in the same week
ep = top[~((top["add"] == top.groupby("tw")["add"].shift()))]
ep = ep.drop_duplicates(["tw", "add"])
print(f"{R.td.nunique()} team-days, {top.tw.nunique()} team-weeks; top picks {len(top)}, distinct picks (team, week, add) {len(ep)}; Martin's {ep.me.sum()}")
key = set(zip(ep.td)); E = R[R.td.isin(ep.td)]
print("\nTop pick's week, predicted against real (win points; expected categories):")
for n, x in (("all teams", ep), ("Martin", ep[ep.me]), ("others", ep[~ep.me]), ("Martin, adds left", ep[ep.me & (ep.left > 0)])):
    print(f"  {n:18} n {len(x):3}: predicted {x.pw.mean():+.1f} win points, real {fmt(boot(x.rw, x.tw), 1, 1)}; categories predicted {x.pc.mean():+.3f} real {fmt(boot(x.rc, x.tw), 1, 3)}; categories really won with it - without {fmt(boot(x.yc, x.tw), 1, 3)}; games expected {x.g_exp.mean():.2f} got {x.g_got.mean():.2f}; helped {100*(x.rw > 0).mean():.0f}%, hurt {100*(x.rw < 0).mean():.0f}%")
print("\nBy rank on the same team-days (distinct picks' days):")
E = E.assign(grp=pd.cut(E["rank"], [0, 1, 2, 3, 5, 10, 20, 40, 400], labels=["1", "2", "3", "4-5", "6-10", "11-20", "21-40", "41+"]))
for g, x in E.groupby("grp", observed=True):
    print(f"  rank {g:6} predicted {x.pc.mean():+.3f} real {fmt(boot(x.rc, x.tw), 1, 3)} categories; win points {x.pw.mean():+.1f} -> {x.rw.mean():+.1f}; games {x.g_exp.mean():.2f} -> {x.g_got.mean():.2f}; 14-day total {x.tot14.mean():.1f}")
w = E.pivot_table(index="td", columns="grp", values="rc", observed=True); tw = E.drop_duplicates("td").set_index("td").tw.reindex(w.index)
for g in ("2", "3", "4-5", "6-10", "11-20"):
    print(f"  top pick minus rank {g}: {fmt(boot(w['1'] - w[g], tw), 1, 3)} categories")
ic = E.groupby("td").apply(lambda x: x[["pc", "rc"]].corr(method="spearman").iloc[0, 1])
print("  rank correlation of predicted and real gain over every healthy free agent, per team-day:", fmt(boot(ic, tw.reindex(ic.index)), 1, 3))
x10 = E[E["rank"] <= 10]; ic10 = x10.groupby("td").apply(lambda x: x[["pc", "rc"]].corr(method="spearman").iloc[0, 1])
print("  the same within the top 10:", fmt(boot(ic10, tw.reindex(ic10.index)), 1, 3))
best = E.groupby("td").rc.max(); print(f"  the best add with hindsight was worth {best.mean():+.3f} categories; the top pick was the best of the top 10 in {100*(x10.loc[x10.groupby('td').rc.idxmax(), 'rank'] == 1).mean():.0f}% of days (10% by chance)")
print("  slope of real on predicted (through the origin), all adds:", round((E.pc * E.rc).sum() / (E.pc ** 2).sum(), 2), " top 10:", round((x10.pc * x10.rc).sum() / (x10.pc ** 2).sum(), 2), " top 1:", round((ep.pc * ep.rc).sum() / (ep.pc ** 2).sum(), 2))
print("\nBy days of the matchup left:")
ep = ep.assign(dl=(pd.to_datetime(ep.end) - pd.to_datetime(ep["from"])).dt.days + 1)
for g, x in ep.groupby(pd.cut(ep.dl, [0, 2, 4, 7, 14])):
    print(f"  {g}: n {len(x)} predicted {x.pc.mean():+.3f} real {fmt(boot(x.rc, x.tw), 1, 3)}")
print("by week:", {w_: (len(x), round(x.pc.mean(), 3), round(x.rc.mean(), 3)) for w_, x in ep.groupby("week")})
print("\nMartin's distinct top picks:")
print(ep[ep.me][["from", "add", "drop", "day", "pw", "rw", "pc", "rc", "yc", "g_exp", "g_got", "v", "v_got", "gp14", "tot14"]].round(2).to_string(index=False))
# who to drop
D["td"] = D.file + D.team; D["tw"] = D.team + D.week.astype(str)
P = D[D.pick].sort_values(["team", "from"]); P = P.drop_duplicates(["team", "key", "week"])
X = D[D.td.isin(P.td)]
oth = X[~X.pick].groupby("td")
P = P.set_index("td"); Xs = X[~X.pick]
print(f"\nWho to drop: {len(P)} distinct picks ({int(P.me.sum())} Martin's), then up to 14 days:")
for n, i in (("all teams", P.index), ("Martin", P.index[P.me])):
    p = P.loc[i]; o = oth.agg({"tot14": ["mean", "min"], "rc": ["mean", "max"], "gp14": "mean"}).loc[i]
    print(f"  {n}: dropped {p.tot14.mean():.1f} total value over {p.days14.mean():.0f} days against {o[('tot14','mean')].mean():.1f} for the others on the roster; pick minus the others {fmt(boot(p.tot14 - o[('tot14','mean')], p.tw), 1, 1)}; this week's categories lost {p.rc.mean():+.3f} against {o[('rc','mean')].mean():+.3f}; ")
    rk = X[X.td.isin(i)].groupby("td").apply(lambda x: (x.tot14 < x.tot14[x.pick].iloc[0]).sum() + 1)
    print(f"     he ended the worst of the roster in {100*(rk == 1).mean():.0f}% of cases, among the worst 3 in {100*(rk <= 3).mean():.0f}% (by chance {100/13:.0f}% and {300/13:.0f}%), median place {rk.median():.0f} of {X[X.td.isin(i)].groupby('td').size().median():.0f}")
best_fa = R.sort_values("eff", ascending=False).drop_duplicates("td").set_index("td").tot14
j = P.index.intersection(best_fa.index)
print(f"  the best free agent by season value that morning made {best_fa.loc[j].mean():.1f} over the same days against {P.loc[j].tot14.mean():.1f} for the man to drop: {fmt(boot(best_fa.loc[j] - P.loc[j].tot14, P.loc[j].tw), 1, 1)}")
print(P[P.me][["from", "key", "v", "gp14", "pg14", "tot14", "rc", "days14"]].round(2).to_string(index=False))
