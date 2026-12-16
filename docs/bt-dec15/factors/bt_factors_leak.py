"""No look-ahead: a day's rows are the same when every box score from that day on is scrambled (who plays tonight kept).
.venv/bin/python bt_factors_leak.py   (~20 s)"""
import numpy as np
import pandas as pd

import bt_factors_build as B
from bt_factors_lib import C

s = "2023-24"
g, base, ex, pre = B.setup(s)
tr, rep = B.moves(g), B.reports()
for (gd, t), m in rep["pm"][0].items():
    B.REPDAY.setdefault(gd, {})[gd, t] = m
for D in map(pd.Timestamp, ("2023-12-06", "2024-02-28", "2024-04-07")):
    x, _ = B.day_rows(g, base, ex, pre, tr, D, np.random.default_rng(0), rep, horizon=False)
    h = g.copy()
    fut = h.GAME_DATE >= D
    num = ["MIN", "FGM", "FGA", "FTM", "FTA", "FG3M", "FG3A", "PTS", "REB", "OREB", "AST", "STL", "BLK", "TOV"]
    h[num] = h[num].astype(float)
    h.loc[fut, num] = h.loc[fut, num].to_numpy()[np.random.default_rng(1).permutation(int(fut.sum()))] * 3 + 5
    y, _ = B.day_rows(h, base, ex, pre, tr, D, np.random.default_rng(0), rep, horizon=False)
    inp = [c for c in x.columns if not c.startswith("a_") and c not in ("key", "D")]
    bad = [c for c in inp if not x[c].equals(y[c])]
    print(D.date(), len(x), "rows; inputs that changed:", bad or "none", "; outcomes changed:", not x.a_PTS.equals(y.a_PTS))
    z, _ = B.day_rows(h.assign(MIN=np.where(h.GAME_DATE == D - pd.Timedelta(days=1), 48.0, h.MIN)), base, ex, pre, tr, D, np.random.default_rng(0), rep, horizon=False)
    print("   planted: yesterday's minutes changed ->", sum(not x[c].equals(z[c]) for c in inp), "inputs changed (must be > 0)")
