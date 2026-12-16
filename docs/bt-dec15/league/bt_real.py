"""Real-league splits from bt_league.py collect's file. .venv/bin/python bt_real.py"""
import numpy as np, pandas as pd, model
from bt_league import get, RAW, CATS, CNT
T, M, P = get()
rng = np.random.default_rng(0)
I = {c: RAW.index(c) for c in RAW}
def boot(v, cl, w=None, B=4000):
    """mean of v (weights w), 95% interval resampling clusters"""
    v = np.asarray(v, float); w = np.ones(len(v)) if w is None else np.asarray(w, float)
    x = pd.DataFrame({"n": v * w, "d": w, "c": list(cl)}).groupby("c").sum().to_numpy()
    i = rng.integers(len(x), size=(B, len(x))); s = x[i].sum(1); r = s[:, 0] / s[:, 1]
    return x[:, 0].sum() / x[:, 1].sum(), *np.percentile(r, [2.5, 97.5]), len(x)
fmt = lambda b, k=100: f"{k*b[0]:+6.1f} [{k*b[1]:+6.1f}, {k*b[2]:+6.1f}] ({b[3]} clusters)"
M["mk"] = [f"{w}:{min(a,b)}|{max(a,b)}" for w, a, b in zip(M.week, M.a, M.b)]
# every category from both sides: the favourite's view, and Martin's view
R = []
for m in M.itertuples():
    for j, c in enumerate(CATS):
        R.append({"week": m.week, "mk": m.mk, "from": m._4 if hasattr(m, "_4") else None, "cat": c, "p": m.p[j], "y": float(m.y[j]), "me": m.me, "me_a": m.me_a, "days": m.days, "file": m.file})
C = pd.DataFrame(R)
C["fp"], C["fy"] = np.maximum(C.p, 1 - C.p), np.where(C.p >= .5, C.y, 1 - C.y)
fav = lambda p, y: (np.maximum(p, 1 - p), np.where(p >= .5, y, 1 - y))
M["fp"], M["fy"] = fav(M.win.to_numpy(), M.won.to_numpy())
first = M.sort_values("from").drop_duplicates("mk")
ll = lambda p, y: -(y*np.log(np.clip(p,1e-6,1))+(1-y)*np.log(np.clip(1-p,1e-6,1)))
print(f"snapshots {M.file.nunique()}, matchup-days {len(M)}, distinct matchups {M.mk.nunique()}")
for n, x in (("first call of the week", first), ("every snapshot", M)):
    print(f"matchups, {n}: favourites won {x.fy.mean():.3f} vs called {x.fp.mean():.3f}; diff {fmt(boot(x.fy-x.fp, x.mk))}; log loss {ll(x.win,x.won).mean():.3f} (a fair model would score {(-(x.win*np.log(x.win.clip(1e-6))+(1-x.win)*np.log((1-x.win).clip(1e-6)))).mean():.3f})")
cf = C[C.file.isin(first.file) & C.mk.isin(first.mk)].merge(first[["mk", "file"]], on=["mk", "file"])
for n, x in (("first call", cf), ("every snapshot", C)):
    print(f"categories, {n}: {len(x)}, favourite won {x.fy.mean():.3f} vs called {x.fp.mean():.3f}; diff {fmt(boot(x.fy-x.fp, x.mk))}")
print("\nby category (every snapshot; favourite's actual - called)")
for c in CATS:
    x = C[C.cat == c]; y = cf[cf.cat == c]
    print(f"  {c:5} {fmt(boot(x.fy-x.fp, x.mk))}   first call {100*(y.fy-y.fp).mean():+.1f}")
print("by days left:")
for d, x in C.groupby(pd.cut(C.days, [0, 1, 2, 3, 4, 5, 6, 7, 14])):
    print(f"  {str(d):9} n {len(x):5} {fmt(boot(x.fy-x.fp, x.mk))}")
print("by 7- or 14-day:", {n: fmt(boot(x.fy-x.fp, x.mk)) for n, x in C.groupby(np.where(C.week == 7, "14-day", "7-day"))})
for lo, hi in ((.5, .6), (.6, .7), (.7, .8), (.8, .9), (.9, 1.01)):
    x = C[(C.fp >= lo) & (C.fp < hi)]; print(f"  called {lo:.0%}-{hi:.0%} n {len(x):5} won {x.fy.mean():.3f} called {x.fp.mean():.3f} {fmt(boot(x.fy-x.fp, x.mk))}")
# Martin's side
me = M[M.me].copy(); flip = ~me.me_a
me["mp"] = np.where(flip, 1 - me.win, me.win); me["my"] = np.where(flip, 1 - me.won, me.won)
print("\nMartin's matchups, first call:"); fm = me.sort_values("from").drop_duplicates("mk")
for m in fm.itertuples():
    s = -1 if not m.me_a else 1
    py = m.y if m.me_a else 1 - m.y; pp = m.p if m.me_a else 1 - m.p
    print(f"  week {m.week} {m.file[-15:-5]} called {100*m.mp:.0f}% cats {pp.sum():.1f}, got {py.sum():g}: " + " ".join(f"{c} {100*q:.0f}{'W' if r==1 else 'L' if r==0 else 'T'}" for c, q, r in zip(CATS, pp, py)))
cm = C[C.me].copy(); cm["pp"], cm["yy"] = np.where(cm.me_a, cm.p, 1 - cm.p), np.where(cm.me_a, cm.y, 1 - cm.y)
print(f"Martin's categories, every snapshot: {fmt(boot(cm.yy-cm.pp, cm.mk))}; first calls {100*(cm[cm.file.isin(fm.file)].yy-cm[cm.file.isin(fm.file)].pp).mean():+.1f}")
# totals
print("\nrest-of-week totals, actual / expected - 1 (%), clustered by team-week, every snapshot with a day left:")
T["cl"] = T.team + T.week.astype(str); T["side"] = np.where(T.me, "Martin", "others")
for n, x in [*T.groupby("side"), ("others without John Ball", T[~T.me & (T.team != "John Ball")])]:
    A, E = np.stack(x.act), np.stack(x.pred)
    out = []
    for c in ["FGM", "FGA", "FTM", "FTA"] + CNT:
        b = boot(A[:, I[c]] / 1 - E[:, I[c]], x.cl, None); k = E[:, I[c]].mean()
        out.append(f"{c} {100*b[0]/k:+.1f} [{100*b[1]/k:+.0f},{100*b[2]/k:+.0f}]")
    print(f"  {n} ({len(x)} team-days, {x.cl.nunique()} team-weeks): " + " ".join(out))
f1 = T.sort_values("from").drop_duplicates("cl")
for n, x in f1.groupby("side"):
    A, E = np.stack(x.act), np.stack(x.pred)
    print(f"  first calls only, {n} ({len(x)}): " + " ".join(f"{c} {100*(A[:,I[c]].sum()/E[:,I[c]].sum()-1):+.1f}" for c in ["FGM","FGA","FTM","FTA"]+CNT))
print("\nby week, Martin / others, PTS actual/expected at first call:")
for w, x in f1.groupby("week"):
    r = lambda y: np.stack(y.act)[:, I["PTS"]].sum() / np.stack(y.pred)[:, I["PTS"]].sum()
    print(f"  week {w}: {r(x[x.me]):.2f} / {r(x[~x.me]):.2f}")
