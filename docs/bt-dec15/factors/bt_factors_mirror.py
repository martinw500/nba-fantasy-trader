"""Does the factor table's line equal the real app's? .venv/bin/python bt_factors_mirror.py   (~2 min, after the 2026-27 table is built)
Every snapshot of this season is replayed (model.replay: the League as it stood that morning, real ESPN injuries); each
player's line for a game that very day (Start / sit's way: p_week less the averaged lift, plus that day's lift, x _gm)
against the table's, with FantasyPros' blend off and on, and both against what he did."""
import sys
import warnings

import numpy as np
import pandas as pd

import bt_factors_build as B
import model

warnings.filterwarnings("ignore")
R, C = model.RAW, ["MIN"] + model.RAW
tab = pd.read_pickle("tab_2026-27.pkl")
tab = tab[tab.played == 1].set_index(["D", "key"])
W = pd.read_pickle("W_2026-27.pkl")[R].mean()
fp_on = model.fp_on
rows = []
for f in sorted(model.SNAPS.glob("yahoo-2026-*.json")) + sorted(model.SNAPS.glob("mchc-*2026-11-*.txt")):
    for fp in (False, True):
        model.fp_on = fp_on if fp else (lambda line, tab: line)
        try:
            lg = model.replay(f)
        except Exception as e:
            print(f.name, "replay failed:", repr(e)[:100])
            break
        d = lg.today
        if (pd.Timestamp(d),) not in {(x,) for x in tab.index.levels[0]}:
            break
        wk, bo = lg.p_week[C].astype(float), lg._boost(lg.week_end)
        line = wk.copy()
        line.loc[bo.index] -= bo[C]
        if len(lg.lift):
            fr, un = (lg.lift.index.get_level_values(x) for x in ("from", "until"))
            day = lg.lift[(fr <= d) & (d < un)].groupby(level="key").sum()
            line.loc[day.index] += day[C]
        t = tab.loc[pd.Timestamp(d)]
        for k in t.index.intersection(line.index):
            m = np.ones(12)
            x = lg._gm.get((k, d), 1.0)
            m[1:] = x
            m[0] = lg._ramp.get((k, d), 1.0)
            rows.append((f.name, d, k, fp, t.at[k, "rank"], *(line.loc[k].to_numpy() * m)))
d = pd.DataFrame(rows, columns=["file", "D", "key", "fp", "rank"] + C).drop_duplicates(["D", "key", "fp"])
ix = pd.MultiIndex.from_arrays([pd.to_datetime(d.D), d.key])
t = tab.reindex(ix)
P = (t[[f"w_{c}" for c in C]].to_numpy() + t[[f"lk_{c}" for c in C]].to_numpy()) * t.ramp.to_numpy()[:, None]
P[:, 1:] *= t[[f"f_{c}" for c in R]].to_numpy()
A = t[[f"a_{c}" for c in C]].to_numpy()
L = d[C].to_numpy()
for lab, sel in (("top 156", (d["rank"] <= 156).to_numpy()), ("157-400", d["rank"].between(157, 400).to_numpy())):
    for fp in (False, True):
        s = sel & (d.fp == fp).to_numpy()
        v = lambda X: X[s][:, 1:] @ W.to_numpy()
        print(f"\n{lab}, FantasyPros {'on' if fp else 'off'}: {s.sum()} player-games on {d[s].D.nunique()} days")
        print("  correlation with the table's line:", {c: round(float(np.corrcoef(L[s][:, i], P[s][:, i])[0, 1]), 3) for i, c in enumerate(C)})
        print("  mean gap (app - table) minutes", round(float((L - P)[s][:, 0].mean()), 2), "| mean |gap|", round(float(np.abs(L - P)[s][:, 0].mean()), 2))
        print("  value: corr", round(float(np.corrcoef(v(L), v(P))[0, 1]), 4), "| sq. error a game: app",
              round(float(((v(A) - v(L)) ** 2).mean()), 3), "table", round(float(((v(A) - v(P)) ** 2).mean()), 3),
              "| minutes: app", round(float(((A - L)[s][:, 0] ** 2).mean()), 2), "table", round(float(((A - P)[s][:, 0] ** 2).mean()), 2))
