"""Q3: minutes and PTS+REB+AST in the 1st-5th game back, over his last 10 before it, by team games missed, against RAMP.
Ratio to the same ratio for players who missed none (regression to the mean), as backtest.py returns. Five seasons, then this one."""
import numpy as np, pandas as pd
import model
from bt_inj_hist import SEASONS
rng = np.random.default_rng(5)
rows = []
for s in SEASONS:
    g = pd.read_csv(f"data/gamelogs_{s}.csv").sort_values("GAME_DATE")
    tg = g.drop_duplicates(["TEAM_ABBREVIATION", "GAME_ID"])
    ix = {t: dict(zip(x.GAME_ID, range(len(x)))) for t, x in tg.groupby("TEAM_ABBREVIATION")}
    for (p, t), x in g.groupby(["PLAYER_ID", "TEAM_ABBREVIATION"]):
        ti, m, pr = np.array([ix[t][i] for i in x.GAME_ID]), x.MIN.to_numpy(float), (x.PTS + x.REB + x.AST).to_numpy(float)
        gap = np.diff(ti) - 1
        for i in range(10, len(x)):
            r = m[i - 10:i].mean()
            if r < 15:
                continue
            for j in range(5):
                if i + j >= len(x) or (j and gap[i + j - 1]):
                    break
                rows.append((s, p, gap[i - 1], j + 1, m[i + j], r, pr[i + j], pr[i - 10:i].mean(), r >= 25))
d = pd.DataFrame(rows, columns="season pid miss j min rmin prod rprod reg".split())
d["b"] = pd.cut(d.miss, [-1, 0, 2, 5, 10, 20, 999], labels=["0", "1-2", "3-5", "6-10", "11-20", "21+"])
ramp = dict(zip(["1-2", "3-5", "6-10", "11-20", "21+"], [f for _, f in model.RAMP]))


def ratio(x, a, b, z):
    g = x.groupby("pid")[[a, b]].sum().to_numpy(); i = rng.integers(0, len(g), (500, len(g)))
    v = g[i].sum(1); lo, hi = np.percentile(v[:, 0] / v[:, 1] / z, [2.5, 97.5]); return x[a].sum() / x[b].sum() / z, lo, hi


for lab, e in (("2021-22 to 2025-26", d[d.season != "2026-27"]), ("2026-27 (test)", d[d.season == "2026-27"])):
    c = e[(e.b == "0") & (e.j == 1)]
    zm, zp = c["min"].sum() / c.rmin.sum(), c["prod"].sum() / c.rprod.sum()
    print("\n==", lab)
    for b in ramp:
        for j in range(1, 6):
            y = e[(e.b == b) & (e.j == j)]
            if len(y) < 15:
                continue
            m, p = ratio(y, "min", "rmin", zm), ratio(y, "prod", "rprod", zp)
            f = ramp[b][j - 1] if j <= len(ramp[b]) else 1.0
            sea = [round(v["prod"].sum() / v.rprod.sum() / zp, 2) for _, v in y.groupby("season")]
            print(f"missed {b:5} game {j} back n {len(y):5}: minutes {m[0]:.2f} ({m[1]:.2f}-{m[2]:.2f})  PRA {p[0]:.2f} ({p[1]:.2f}-{p[2]:.2f})  RAMP {f:.2f}  seasons {sea}")
