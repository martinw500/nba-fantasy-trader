"""One rule instead of many: a team has 240 minutes. What the model hands a team's available players tonight, against 240,
and whether scaling toward 240 beats the separate minutes rules.  .venv/bin/python bt_factors_budget.py   (~1 min)"""
import numpy as np
import pandas as pd

import bt_factors_lib as L
from bt_factors import Fit, W
from bt_factors_lib import C, R, TEST, TRAIN
from bt_factors_rules import POOLS, S6, fitw, pool, score


def budget(d):
    rows = []
    for s in S6:
        x = pd.read_pickle(f"tab_{s}.pkl")
        x["whymiss"] = L.reasons(x, L.b.logs(s))
        fresh = (x.missed == 0) | (x.done > 0)
        p = np.select([x.st.isin(["Out", "Doubtful"]), x.st.eq("Questionable"), fresh & x.w_MIN.ge(15), fresh, x.whymiss.eq("coach") | x.missed.ge(1000)],
                      [0.0, 0.5, 0.98, 0.84, 0.3], 0.6)
        m = np.clip((x.w_MIN + x.lk_MIN) * x.ramp, 0, None)
        rows.append(pd.DataFrame({"season": s, "D": x.D, "team": x.team, "m": m * p}).groupby(["season", "D", "team"]).m.sum().rename("S"))
    return d.merge(pd.concat(rows).reset_index(), on=["season", "D", "team"], how="left", validate="m:1")


d = pd.read_pickle("factors_all.pkl")
d = budget(d.drop(columns=["S"], errors="ignore"))
d["slack"] = 240 - d.S
print("minutes the model hands a team's available players a night: mean", d.S.mean().round(1), "sd", d.S.std().round(1),
      "| by season", d.groupby("season").S.mean().round(1).to_dict())
print("by team games played:", d[d.season != TEST].groupby(pd.cut(d.tgame, [-1, 5, 10, 15, 25, 40, 60, 83])).S.mean().round(1).to_dict())
d.to_pickle("factors_all.pkl")
for g, lab in POOLS:
    x = pool(d, g).reset_index(drop=True)
    y, s, ok = (x.a_MIN - x.P_MIN).to_numpy(float), x.season.to_numpy(), np.ones(len(x), bool)
    q = pd.cut(x.slack, [-200, -40, -20, 0, 20, 40, 200])
    print(f"\n== {lab}: real - line minutes by the team's spare minutes ==")
    print(x[x.season != TEST].assign(y=y[s != TEST]).groupby(q[x.season != TEST], observed=True).y.agg(["size", "mean"]).round(2).T.to_string())
    print(TEST, x[x.season == TEST].assign(y=y[s == TEST]).groupby(q[x.season == TEST], observed=True).y.agg(["size", "mean"]).round(2).T.to_string())
    share = (x.slack * x.P_MIN / x.S).to_numpy(float)
    room = (x.slack / 10).to_numpy(float)
    l3 = x.dm_l3.to_numpy(float)
    w = 0.4 * np.clip((34 - x.w_MIN.to_numpy(float)) / 10, 0, 1)
    for nm, X in (("budget, by minutes", share[:, None]), ("budget, even shares", room[:, None]), ("last 3", l3[:, None]), ("last 3 + budget", np.column_stack([l3, share])),
                  ("last 3 + even budget", np.column_stack([l3, room])), ("last 3 + backups", np.column_stack([l3, x.minor_MIN])), ("last 3 + backups + budget", np.column_stack([l3, x.minor_MIN, share])),
                  ("last 1 + last 3 + budget", np.column_stack([x.dm_l1, l3, share]))):
        hat, ws = fitw(X, y, s, ok)
        score(x, hat, nm)
        print("      weights:", [float(round(v, 2)) for v in np.mean([ws[k] for k in TRAIN], 0)])
    score(x, w * l3, "fixed: w = 0.4 at 24 min or less, falling to 0 at 34, x last 3")
    score(x, w * l3 + 0.3 * share, "same + 0.3 x budget")
    score(x, (0.4 if g == "fri" else 0.15) * l3, "fixed: 0.4 fringe / 0.15 top 156, x last 3")
