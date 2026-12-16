"""Fit LISTED_LATE['doubtful'] (p_m = rate * (1 - q^m), m = 1..3 games after the listed one) on my own rows, leave one
season out, both populations; log loss per player-game vs the shipped rule (p = rate) and the fix's q = 0.55."""
import numpy as np, pandas as pd
import importlib.util, sys, io, contextlib
spec = importlib.util.spec_from_file_location("bd", "b_doubt.py")
src = open("b_doubt.py").read().split("for status in (\"Doubtful\"")[0]
ns = {}
with contextlib.redirect_stdout(io.StringIO()):
    exec(src, ns)
R, rows = ns["R"], ns["rows"]
def data(sel):
    d = rows(sel, ""); d = d[d.reg]
    long = [(r.season, r.pid, m, r.avail, float(getattr(r, f"G{m}"))) for r in d.itertuples() for m in (1, 2, 3) if getattr(r, f"G{m}") == getattr(r, f"G{m}")]
    return pd.DataFrame(long, columns=["season", "pid", "m", "rate", "y"])
def ll(p, y):
    p = np.clip(p, 1e-4, 1 - 1e-4); return -(y * np.log(p) + (1 - y) * np.log(1 - p))
qs = np.round(np.arange(0.0, 0.96, 0.01), 2)
for lab, sel in (("last listing", R[(R.status == "Doubtful") & R.inj & ((R.same & ~R.early) | (R.prev & R.early))]),
                 ("day-before listing", R[(R.status == "Doubtful") & R.inj & R.prev])):
    D = data(sel)
    print(f"\n{lab}: {len(D)} player-games")
    for s in sorted(D.season.unique()):
        tr, te = D[D.season != s], D[D.season == s]
        if s == "2026-27": tr = D[D.season != s]
        q = qs[np.argmin([ll(tr.rate * (1 - q ** tr.m), tr.y).mean() for q in qs])]
        a = ll(te.rate, te.y).mean(); b = ll(te.rate * (1 - 0.55 ** te.m), te.y).mean(); c = ll(te.rate * (1 - q ** te.m), te.y).mean()
        print(f"  {s} n={len(te):4d} fitted q={q:.2f} | gain over shipped: q=0.55 {a - b:+.3f}, fitted {a - c:+.3f} | fitted vs 0.55 {b - c:+.4f}")
    q = qs[np.argmin([ll(D.rate * (1 - q ** D.m), D.y).mean() for q in qs])]
    print(f"  all seasons q={q:.2f}; by m: real", D.groupby("m").y.mean().round(3).tolist(), "rate", D.groupby("m").rate.mean().round(3).tolist())
print("\nq = 0.50, gain over shipped by season")
for lab, sel in (("last listing", R[(R.status == "Doubtful") & R.inj & ((R.same & ~R.early) | (R.prev & R.early))]),
                 ("day-before listing", R[(R.status == "Doubtful") & R.inj & R.prev])):
    D = data(sel)
    print(" ", lab, {s: round(float(ll(x.rate, x.y).mean() - ll(x.rate * (1 - 0.5 ** x.m), x.y).mean()), 3) for s, x in D.groupby("season")},
          "vs 0.55:", {s: round(float(ll(x.rate * (1 - 0.55 ** x.m), x.y).mean() - ll(x.rate * (1 - 0.5 ** x.m), x.y).mean()), 4) for s, x in D.groupby("season")})
