"""Candidate: each category's odds sharpened or softened by its own factor (z = phinv(p) x f), fitted on four seasons and
scored on the fifth, then on 2026-27 and on the real league. And planted errors: does the report catch them?
.venv/bin/python bt_fix.py"""
import numpy as np, pandas as pd, model
from bt_sim_report import frame, boot, f3, ll, fav, SEASONS, CUR, CATS
from bt_league import get
M, p, y, tot = frame("week")
Z = model.phinv(np.clip(p, 1e-6, 1 - 1e-6))
grid = np.round(np.arange(.7, 1.41, .05), 2)
def fit(i):
    return np.array([grid[int(np.argmin([ll(model.phi(Z[i, j] * f), y[i, j]).mean() for f in grid]))] for j in range(9)])
win = lambda q: model.match_prob(q, CATS, model.WEEK_LOAD)
print("factor by category fitted on the other seasons, change in log loss on the one left out (x1000; minus = better)")
F = {}
for s in (*SEASONS, CUR):
    i, o = (M.season.isin([t for t in SEASONS if t != s]) & (M.o % 2 == 0)).to_numpy(), (M.season == s).to_numpy()
    F[s] = f = fit(np.flatnonzero(i)[::5]); q = model.phi(Z[o] * f)
    dc, dm = (ll(q, y[o]) - ll(p[o], y[o])).mean(1), ll(win(q), M.won[o].to_numpy()) - ll(M.win[o].to_numpy(), M.won[o].to_numpy())
    b, c = boot(dc, M.cl[o]), boot(dm, M.cl[o])
    print(f"  {s}: " + " ".join(f"{c_} {x:.2f}" for c_, x in zip(CATS, f)) + f"   categories {1000*b[0]:+.2f} [{1000*b[1]:+.2f}, {1000*b[2]:+.2f}] matchups {1000*c[0]:+.2f} [{1000*c[1]:+.2f}, {1000*c[2]:+.2f}]")
_, R, _ = get(); rp, ry = np.stack(R.p).astype(float), np.stack(R.y).astype(float)
q = model.phi(model.phinv(np.clip(rp, 1e-6, 1 - 1e-6)) * F[CUR]); cl = R.week.astype(str) + R.a
b, c = boot((ll(q, ry) - ll(rp, ry)).mean(1), cl), boot(ll(win(q), R.won.to_numpy()) - ll(R.win.to_numpy(), R.won.to_numpy()), cl)
print(f"  real league (36 matchups): categories {1000*b[0]:+.1f} [{1000*b[1]:+.1f}, {1000*b[2]:+.1f}] matchups {1000*c[0]:+.1f} [{1000*c[1]:+.1f}, {1000*c[2]:+.1f}]")
# planted errors, Monday calls of the five seasons: team 0 of each league overrated
print("\nplanted: one side's expected totals raised (shots too), its wins - called, on as many matchups as below")
m = ((M.o == 0) & M.season.isin(SEASONS)).to_numpy(); e, g = tot["ea"][m], tot["eb"][m]; won, cl = M.won[m].to_numpy(), M.cl[m].to_numpy()
for k in (0, .02, .05, .10):
    w = win(model.cat_probs(e * (1 + k), g, CATS))
    print(f"  +{k:.0%}: called {100*w.mean():.1f} (true {100*won.mean():.1f}) {f3(boot(won - w, cl))}")
w = win(model.phi(Z[m] * 1.3)); a, b = fav(w, won); print(f"  odds 30% too sure: favourites' wins - called {f3(boot(b - a, cl))} (as shipped {f3(boot(*(lambda a, b: (b - a, cl))(*fav(M.win[m].to_numpy(), won))))})")
x = np.random.default_rng(5).permutation(len(won))[:714]
print(f"  a 5-point bias on 714 random matchups: {f3(boot((won - M.win[m].to_numpy())[x] - .05, np.arange(714)))}")
