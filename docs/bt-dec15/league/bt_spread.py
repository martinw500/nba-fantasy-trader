"""How wide the weekly misses really are, by category: (real margin - expected) over the sd cat_probs() gives it, in three
places: this folder's simulator, backtest.py's own leagues (build("schedule")) and the real league. Then DISPERSION /
SCHED_CV / PCT_NOISE refitted a category at a time, four seasons scored on the fifth. .venv/bin/python bt_spread.py (~2 min)"""
import contextlib, io, itertools, sys
import numpy as np, pandas as pd, model
_a, sys.argv = sys.argv, sys.argv[:1]
import backtest as bt
sys.argv = _a
from bt_sim_report import frame, boot, ll, SEASONS, CUR
from bt_league import get
RAW, CATS = model.RAW, model.CATS
rng = np.random.default_rng(0)


def margins(A, B, RA, RB, A0=0.0, B0=0.0):
    """expected margin, real margin, variance parts (per category): var = d x part1 + cv^2 x part2"""
    TA, TB, FA, FB = A + A0, B + B0, RA + A0, RB + B0
    e, r, v1, v2 = [], [], [], []
    for c in CATS:
        if c in ("FG%", "FT%"):
            m, a = RAW.index(c[:2] + "M"), RAW.index(c[:2] + "A")
            na, nb = np.maximum(TA[:, a], 1e-9), np.maximum(TB[:, a], 1e-9); pa, pb = np.clip(TA[:, m] / na, 0, 1), np.clip(TB[:, m] / nb, 0, 1)
            e.append(pa - pb); r.append(FA[:, m] / np.maximum(FA[:, a], 1e-9) - FB[:, m] / np.maximum(FB[:, a], 1e-9))
            v1.append(pa * (1 - pa) * A[:, a] / na ** 2 + pb * (1 - pb) * B[:, a] / nb ** 2); v2.append(np.zeros(len(A)))
        else:
            i, s = RAW.index(c), -1 if c == "TOV" else 1
            e.append(s * (TA[:, i] - TB[:, i])); r.append(s * (FA[:, i] - FB[:, i])); v1.append(A[:, i] + B[:, i]); v2.append(A[:, i] ** 2 + B[:, i] ** 2)
    return [np.stack(x, 1) for x in (e, r, v1, v2)]
D0 = np.array([model.PCT_NOISE, model.PCT_NOISE] + [model.DISPERSION[c] for c in CATS[2:]]); CV0 = np.array([0, 0] + [model.SCHED_CV] * 7)


def own(seasons):  # backtest.py's leagues, real schedule
    out = []
    for s in seasons:
        bt.use(s)
        pr = np.array([(l * 12 + a, l * 12 + b) for l in range(10) for a, b in itertools.combinations(range(12), 2)]); I, J = pr.T
        with contextlib.redirect_stdout(io.StringIO()):
            for w, e, a in bt.team_weeks("schedule", 10):
                if w >= 2 and a.sum(): out.append((s, w, e[I], e[J], a[I], a[J]))
    return (np.concatenate([np.full(len(x[2]), x[0]) for x in out]), np.concatenate([np.full(len(x[2]), x[1]) for x in out]), *[np.concatenate([x[k] for x in out]) for k in (2, 3, 4, 5)])


M, p, y, tot = frame("week"); i = (M.o == 0).to_numpy()
sets = {"simulator": (M.season[i].to_numpy(), M.week[i].to_numpy(), margins(*(tot[k][i] for k in ("ea", "eb", "ra", "rb")))),}
s, w, *q = own((*SEASONS, CUR)); sets["backtest.py"] = (s, w, margins(*q))
T, R, _ = get(); key = {(r.file, r.team): r for r in T.itertuples()}
f = lambda R: margins(*(np.stack([getattr(key[m.file, t], n) for m, t in zip(R.itertuples(), R[c])]) for n, c in (("pred", "a"), ("pred", "b"), ("act", "a"), ("act", "b"), ("so", "a"), ("so", "b"))))
R["mk"] = [f"{w}:{min(a, b)}" for w, a, b in zip(R.week, R.a, R.b)]; R1 = R.sort_values("from").drop_duplicates("mk")
print("sd of (real - expected margin) over the model's own sd; 1 = right, under 1 = the model is too unsure")
print(" " * 34 + " ".join(f"{c:>12}" for c in CATS))
for n, (s, w, (e, r, v1, v2)) in sets.items():
    z = (r - e) / np.sqrt(D0 * v1 + CV0 ** 2 * v2)
    for lab, j in [("five seasons", np.isin(s, SEASONS)), (CUR, s == CUR)]:
        print(f"  {n:13} {lab:14} n {j.sum():6}" + " ".join(f"{z[j, c].std():12.2f}" for c in range(9)))
    print("     by season: " + "; ".join(f"{CATS[c]} " + " ".join(f"{z[s == t, c].std():.2f}" for t in SEASONS) for c in (0, 3, 4, 5, 6)))
for n, x in (("first call", R1), ("every snapshot", R)):
    e, r, v1, v2 = f(x); z = (r - e) / np.sqrt(D0 * v1 + CV0 ** 2 * v2 + 1e-12)
    g = x.mk.to_numpy(); u = np.unique(g); bs = []
    for _ in range(1000):
        pick = rng.choice(u, len(u)); ii = np.concatenate([np.flatnonzero(g == k) for k in pick]); bs.append(np.sqrt((z[ii] ** 2).mean(0)))
    lo, hi = np.percentile(bs, [2.5, 97.5], 0)
    print(f"  real league   {n:14} n {len(x):6}" + " ".join(f"{a:.2f}[{b:.2f},{c:.2f}]"[:12].rjust(12) for a, b, c in zip(np.sqrt((z ** 2).mean(0)), lo, hi)))
# refit
def probs(X, d, cv): return np.stack([model.phi(X[0][:, j] / np.sqrt(d[j] * X[2][:, j] + cv[j] ** 2 * X[3][:, j] + 1e-12)) for j in range(9)], 1)
out = lambda r: np.where(r > 0, 1.0, np.where(r < 0, 0.0, .5))
win = lambda q: model.match_prob(q, CATS, model.WEEK_LOAD)
mult = (.4, .5, .6, .7, .8, .9, 1, 1.15, 1.3)
def fit(X, yy, keep_cv=True):
    d = D0.copy(); cv = CV0.copy()
    for j in range(9):
        best = None
        for m in mult:
            for c in ((CV0[j],) if keep_cv or j < 2 else (0, .04, .07, .10, .13)):
                l = ll(model.phi(X[0][:, j] / np.sqrt(D0[j] * m * X[2][:, j] + c ** 2 * X[3][:, j] + 1e-12)), yy[:, j]).mean()
                if best is None or l < best[0]: best = (l, D0[j] * m, c)
        d[j], cv[j] = best[1:]
    return d, cv
for n, (s, w, X) in sets.items():
    yy = out(X[1]); cl = np.char.add(s.astype(str), w.astype(str)); p0 = probs(X, D0, CV0); won = (yy.sum(1) > 4.5) + .5 * (yy.sum(1) == 4.5)
    for lab, k in (("DISPERSION and PCT_NOISE only", True), ("SCHED_CV a category too", False)):
        print(f"\n{n}: {lab}, refitted on the other seasons; log loss x1000 against today's (minus = better)")
        for t in (*SEASONS, CUR):
            a, b = np.isin(s, [u for u in SEASONS if u != t]), s == t
            d, cv = fit([x[a] for x in X], yy[a], k); q = probs([x[b] for x in X], d, cv)
            c1, c2 = boot((ll(q, yy[b]) - ll(p0[b], yy[b])).mean(1), cl[b]), boot(ll(win(q), won[b]) - ll(win(p0[b]), won[b]), cl[b])
            print(f"  {t}: categories {1000*c1[0]:+.2f} [{1000*c1[1]:+.2f}, {1000*c1[2]:+.2f}] matchups {1000*c2[0]:+.2f} [{1000*c2[1]:+.2f}, {1000*c2[2]:+.2f}]   " + " ".join(f"{c} {x:.2f}" + (f"/{v:.2f}" if not k else "") for c, x, v in zip(CATS, d, cv)))
        if n == "simulator":
            for rl, x in (("first calls", R1), ("every snapshot", R)):
                Xr = f(x); yr = out(Xr[1]); q, o = probs(Xr, d, cv), probs(Xr, D0, CV0); wr = (yr.sum(1) > 4.5) + .5 * (yr.sum(1) == 4.5)
                c1, c2 = boot((ll(q, yr) - ll(o, yr)).mean(1), x.mk), boot(ll(win(q), wr) - ll(win(o), wr), x.mk)
                print(f"  the real league, {rl}: categories {1000*c1[0]:+.1f} [{1000*c1[1]:+.1f}, {1000*c1[2]:+.1f}] matchups {1000*c2[0]:+.1f} [{1000*c2[1]:+.1f}, {1000*c2[2]:+.1f}]")
