"""The candidate rule (fix_week_minutes.diff, applied to this folder's model.py) inside the real app: every snapshot of
2026-27 replayed, This week's line for tonight's games with WEEK_MIN off and on, against the box scores.
.venv/bin/python bt_factors_app.py   (~2 min)"""
import warnings

import numpy as np
import pandas as pd

import bt_factors_lib as L
import model
from bt_factors_lib import C, R

warnings.filterwarnings("ignore")
W = L.weights().to_numpy()
box = model.gamelogs(model.CUR).set_index(["GAME_DATE", "key"])
box = box[~box.index.duplicated()]
rows, done = [], set()
for f in sorted(model.SNAPS.glob("yahoo-2026-*.json")) + sorted(model.SNAPS.glob("mchc-*2026-1*.txt")):
    out = {}
    for w in (None, 0.4):
        model.WEEK_MIN = w
        try:
            lg = model.replay(f)
        except Exception as e:
            print(f.name, "failed:", repr(e)[:80])
            break
        d = pd.Timestamp(lg.today)
        if d in done or d not in box.index.levels[0]:
            break
        wk, bo = lg.p_week[C].astype(float), lg._boost(lg.week_end)
        line = wk.copy()
        line.loc[bo.index] -= bo[C]
        if len(lg.lift):
            fr, un = (lg.lift.index.get_level_values(x) for x in ("from", "until"))
            day = lg.lift[(fr <= lg.today) & (lg.today < un)].groupby(level="key").sum()
            line.loc[day.index] += day[C]
        out[w] = line, lg
    if len(out) < 2:
        continue
    done.add(d)
    lg = out[0.4][1]
    rank = lg.z.sum(axis=1).rank(ascending=False)
    b = box.loc[d]
    fa = set(lg.fa)
    for k in b.index.intersection(out[None][0].index):
        if rank[k] > 400:
            continue
        g = lg._gm.get((k, lg.today), 1.0) * np.ones(len(R))
        r = lg._ramp.get((k, lg.today), 1.0)
        a = b.loc[k]
        rows.append((d, k, rank[k], k in fa, a.MIN, a[R].to_numpy(float) @ W, *(q for w in (None, 0.4) for q in (out[w][0].at[k, "MIN"] * r, out[w][0].loc[k, R].to_numpy(float) * g @ W))))
d = pd.DataFrame(rows, columns=["D", "key", "rank", "fa", "a_min", "a_v", "m0", "v0", "m1", "v1"])
d.to_pickle("app_rows.pkl")
for lab, x in (("top 156", d[d["rank"] <= 156]), ("157-400", d[d["rank"] > 156]), ("157-400, free agents in the league", d[(d["rank"] > 156) & d.fa]), ("157-400, rostered", d[(d["rank"] > 156) & ~d.fa])):
    o = []
    for q, a, p0, p1 in (("minutes", x.a_min, x.m0, x.m1), ("value", x.a_v, x.v0, x.v1)):
        e0, e1 = (a - p0) ** 2, (a - p1) ** 2
        c = L.ci(100 * (e0 - e1) / e0.mean(), x.D, x.key)
        o.append(f"{q} error {e0.mean():.2f} -> {e1.mean():.2f} ({c[0]:+.2f}% saved [{c[1]:+.2f},{c[2]:+.2f}])")
    print(f"{lab}: {len(x)} player-games on {x.D.nunique()} days: " + "; ".join(o))
