"""LISTED_LATE['questionable'] on my rows: fitted q by season left out, and gain of the fix's 0.08 over shipped (q = 0)."""
import io, contextlib, numpy as np, pandas as pd
src = open("b_doubt_fit.py").read().split("qs = np.round")[0]
ns = {}
with contextlib.redirect_stdout(io.StringIO()):
    exec(src, ns)
R, data, ll = ns["R"], ns["data"], ns["ll"]
qs = np.round(np.arange(0.0, 0.5, 0.01), 2)
for lab, sel in (("last listing", R[(R.status == "Questionable") & R.inj & ((R.same & ~R.early) | (R.prev & R.early))]),
                 ("day-before listing", R[(R.status == "Questionable") & R.inj & R.prev])):
    D = data(sel); out = {}
    for s in sorted(D.season.unique()):
        tr, te = D[D.season != s], D[D.season == s]
        q = qs[np.argmin([ll(tr.rate * (1 - q ** tr.m), tr.y).mean() for q in qs])]
        out[s] = (q, round(float(ll(te.rate, te.y).mean() - ll(te.rate * (1 - 0.08 ** te.m), te.y).mean()), 4), len(te))
    print(lab, len(D), "(fitted q, gain of 0.08 over shipped, n):", out)
