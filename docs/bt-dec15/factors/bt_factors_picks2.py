"""Do the corrections change who is picked, and does he do better?  .venv/bin/python bt_factors_picks2.py   (~1 min)
Each night's best fringe players (not listed out / doubtful) by the line, and by the line plus each correction fitted on
the other seasons (2026-27: on all five). Real value tonight, a DNP 0. Also top-156 start / sit: the best of random pairs."""
import numpy as np
import pandas as pd

import bt_factors_lib as L
from bt_factors import F, Fit, W
from bt_factors_lib import C, R, TEST, TRAIN
from bt_factors_run import pool

d = pd.read_pickle("factors_all.pkl")
SETS = {"home / away": ["home / away"], "home, opponent's injured, opponent's b2b": ["home / away", "opponent's own injured", "opponent on a back-to-back"],
        "minutes, last 3 games": ["minutes, last 3 games"], "last 3 + home + opponent's injured": ["minutes, last 3 games", "home / away", "opponent's own injured"],
        "every factor": list(F)}


class All(Fit):
    """Fit on the rows that were played, predict every row."""

    def run(self, cols, coef=False):
        on = self.d.played.to_numpy() == 1
        out = np.zeros_like(self.P)
        for i, s in enumerate(C):
            from bt_factors import design, ridge
            X = np.column_stack([np.ones(len(self.d)), self.P[:, i], design(self.d, cols, s)])
            X = X[:, np.r_[[True, True], (np.abs(X[:, 2:]).max(0) > 1e-9) if X.shape[1] > 2 else np.zeros(0, bool)]]
            y = np.nan_to_num(self.A[:, i] - self.P[:, i])
            for q in self.S:
                tr = on & np.isin(self.seas, [r for r in TRAIN if r != q])
                w = ridge(X[tr].T @ X[tr], X[tr].T @ y[tr], tr.sum(), 1e-2, 2)
                out[self.S[q], i] = X[self.S[q]] @ w
        return out


x = pool(d, "fri", False)
x = x[~x.st.isin(["Out", "Doubtful"])].reset_index(drop=True)
f = All(x)
pp = np.where(x.st.eq("Questionable"), 0.48, np.where(x.fresh, x.p_play, x.avail))
act = np.where(x.played.eq(1), x.a_V.fillna(0), 0.0)
vals = {"the line as it is": (f.P[:, 1:] @ W) * pp}
for n, fs in SETS.items():
    vals[n] = ((f.P + f.run(sum((F[k] for k in fs), [])))[:, 1:] @ W) * pp
tr = x.season.ne(TEST)
for top in (1, 3, 5, 10):
    ref = None
    for n, v in vals.items():
        rk = pd.Series(v).groupby(x.D).rank(ascending=False, method="first").to_numpy() <= top
        q = pd.DataFrame({"D": x.D[rk], "s": x.season[rk], "a": act[rk]}).groupby("D").agg(s=("s", "first"), a=("a", "mean"))
        ref = q if ref is None else ref
        df, t = q.a - ref.a, q.s.ne(TEST)
        c = L.ci(df[t], q.index.to_period("2W").astype(str)[t])
        by = [df[q.s == z].mean() for z in TRAIN]
        print(f"top {top:2d} {n:42s} tonight {q.a[t].mean():.2f}, vs the line {c[0]:+.2f} [{c[1]:+.2f},{c[2]:+.2f}] {sum(b > 0 for b in by)}/5 {TEST} {df[~t].mean():+.2f}")

# the opponent's missing regulars as one number, and home as one number, every stat alike
for g in ("reg", "fri"):
    q = pool(d, g)
    t = q.season.ne(TEST).to_numpy()
    for nm, z in (("home (+) / away (-), half the gap", (q.home - .5) * 2), ("each 10 points of the opponent's minutes missing in regulars", (q.oo_MIN - q.oo_MIN.mean()) * 10)):
        o = {}
        for c in ("PTS", "REB", "AST", "FG3M", "STL", "BLK", "TOV", "FGM", "FGA"):
            p, y = q[f"P_{c}"].to_numpy(float), (q[f"a_{c}"] - q[f"P_{c}"]).to_numpy(float)
            h = z.to_numpy(float) * p
            o[c] = round(float((h[t] @ (y[t] - y[t].mean())) / (h[t] @ h[t])), 3)
        print(g, nm, o)
