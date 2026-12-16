"""The lineup habit (Y5) on weeks 6-7, after it was fitted (Nov 24), and by snapshot. .venv/bin/python bt_habit67.py"""
import numpy as np, pandas as pd, model
from bt_league import get, RAW, CATS
from bt_real import boot, fmt
T, M, P = get()
I = RAW.index("PTS"); T["cl"] = T.team + T.week.astype(str)
key = {(r.file, r.team): r for r in T.itertuples()}
ll = lambda p, y: -(y * np.log(np.clip(p, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1)))
print("\n===== habit on weeks after its fit =====")
for n, x in (("weeks 2-5 (its own data)", T[T.week < 6]), ("weeks 6-7 (after it)", T[T.week > 5])):
    x = x[~x.me]
    a, p = np.stack(x.act)[:, I], np.stack(x.pred)[:, I]; q = p / x.habit.to_numpy()
    d = np.abs(a - p) - np.abs(a - q)
    mm = M[M.week < 6] if "2-5" in n else M[M.week > 5]
    dl, dc = [], []
    for m in mm.itertuples():
        r, s = key[m.file, m.a], key[m.file, m.b]
        p0 = model.cat_probs(r.pred / r.habit, s.pred / s.habit, CATS, r.so, s.so)
        dl.append(ll(m.win, m.won) - ll(model.match_prob(p0, CATS, model.WEEK_LOAD), m.won)); dc.append((ll(m.p, m.y) - ll(p0, m.y)).mean())
    mk = [f"{m.week}{min(m.a, m.b)}" for m in mm.itertuples()]
    print(f"  {n}: |PTS error| change {fmt(boot(d, x.cl), 1)}; category log loss {1000*boot(dc, mk)[0]:+.1f}e-3 [{1000*boot(dc, mk)[1]:+.1f}, {1000*boot(dc, mk)[2]:+.1f}], matchup {1000*boot(dl, mk)[0]:+.1f}e-3 [{1000*boot(dl, mk)[1]:+.1f}, {1000*boot(dl, mk)[2]:+.1f}]")
