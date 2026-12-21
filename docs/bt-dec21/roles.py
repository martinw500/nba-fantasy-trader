"""Dec 21: (1) does FG% fall when a teammate's absence gives a player a bigger role? (2) once the teammate is back, is
the player's line still too high? Next-week lines as backtest.lifted() makes them, against real box scores.
PYTHONPATH=. .venv/bin/python docs/bt-dec21/roles.py  -> tables + rows in the csv given as argv[1]"""
import sys
import numpy as np, pandas as pd
out = sys.argv[1]; sys.argv = sys.argv[:1]
import backtest as bt, model
R = model.RAW
rows = []
for s in ("2022-23", "2023-24", "2024-25", "2025-26"):
    bt.use(s)
    for w, m in enumerate(bt.mondays(), 1):
        act = m["nxt"].groupby("key")[["MIN"] + R].sum(); gp = m["nxt"].groupby("key").size()
        line, boost = bt.lifted(m)
        raw = m["line"]
        pool = raw[raw.index.isin(m["cur"].index) | raw.index.isin(m["regs"])]
        adj = model.onoff(m["past"], m["team"], pool, m["regs"], m["monday"])
        h = model.had(m["past"], m["team"], pool, m["regs"], m["monday"], adj)
        k = act.index.intersection(line.index).intersection(m["cur"].index)
        b = boost.reindex(k).fillna(0); C = ["MIN"] + R; p = line.loc[k, C].astype(float) + b.reindex(columns=C).fillna(0)
        teamg = m["team"].reindex(k).map(m["nxt"].groupby("TEAM_ABBREVIATION").GAME_ID.nunique())
        d = pd.DataFrame({"season": s, "week": w, "gp": gp[k], "full": gp[k] >= teamg, "pMIN": p.MIN, "aMIN": act.MIN[k] / gp[k],
                          "rawMIN": raw.MIN[k], "bMIN": b.MIN, "had": h.MIN.reindex(k).fillna(0),
                          "team": m["team"].reindex(k)}, index=k)
        for c in ("FGM", "FGA", "FTM", "FTA", "PTS", "TOV"):
            d["p" + c], d["a" + c] = p[c], act[c][k]
        d["cMIN"] = m["cur"].MIN.reindex(k)
        rows.append(d)
    print(s, "done", file=sys.stderr)
d = pd.concat(rows); d.index.name = "key"; d.to_csv(out)
def fg(x, m="FG"):
    n = x["p" + m + "A"] * x.gp  # expected attempts, so a hot week's extra shots don't weight it
    p = x["p" + m + "M"] / x["p" + m + "A"]
    a = x["a" + m + "A"].clip(lower=0); r = (x["a" + m + "M"] - p * a)
    est = r.sum() / a.sum(); se = np.sqrt((r ** 2).sum()) / a.sum()
    return f"{100*est:+.2f} ±{196*se:.2f}"
print("(1) actual FG% minus the line's, points, by lift minutes this week")
for lo, hi in ((0, .01), (.01, 1), (1, 2), (2, 4), (4, 99)):
    x = d[(d.bMIN >= lo) & (d.bMIN < hi) & (d.pMIN >= 12)]
    print(f"  lift {lo}-{hi}: n {len(x):6} FG {fg(x)}  FT {fg(x,'FT')}  MIN {(x.aMIN-x.pMIN)[x.full].mean():+.2f}  " + " ".join(f"{s[2:4]} {fg(y)}" for s, y in x.groupby("season")))
print("(2) nobody lifting him now, by minutes a game he had from absences: actual MIN minus the line (full weeks); raw = without netting")
for lo, hi in ((0, .01), (.01, .5), (.5, 1), (1, 2), (2, 4), (4, 99)):
    x = d[(d.had >= lo) & (d.had < hi) & (d.bMIN < .1) & (d.pMIN >= 8) & d.full]
    e = x.aMIN - x.pMIN
    print(f"  had {lo}-{hi}: n {len(x):6} net {e.mean():+.2f} ±{1.96*e.std()/max(len(x),1)**.5:.2f}  raw {(x.aMIN-x.rawMIN).mean():+.2f}  abs {e.abs().mean():.2f} vs {(x.aMIN-x.rawMIN).abs().mean():.2f}  " + " ".join(f"{s[2:4]} {(y.aMIN-y.pMIN).mean():+.2f}" for s, y in x.groupby("season")))
