"""Q2/Q3 on the long history. For every regular (25+ min) listed for a game, his teammates' minutes and PTS+REB+AST in
that game and the next ones, over their own average in games he played before it this season, against the full lift the
model gives them while he sits (model.lifts()). share = actual gain / full lift (least squares through 0): 1 = the whole
lift showed up, 0 = none. The model now gives: the listed game 1 - GAMEDAY, later games 0. Also the first games back."""
import sys
import numpy as np, pandas as pd
import model
from bt_inj_hist import SEASONS

rng = np.random.default_rng(3)
T = "TEAM_ABBREVIATION"
C = ["MIN"] + model.RAW


def rows():
    h = pd.read_pickle("hist.pkl")
    h = h[(h.m10 >= 25) & ~h.unfiled & ~h.kind.isin(["gleague", "susp"])]
    out = []
    for s in SEASONS:
        g = pd.read_csv(f"data/gamelogs_{s}.csv")
        g["d"] = g.GAME_DATE.astype(str).str[:10]
        g["pra"] = g.PTS + g.REB + g.AST
        by_t = {t: x.sort_values("d") for t, x in g.groupby(T)}
        x = h[h.season == s]
        missing = x[x.y0 == False].groupby(["team", "d"]).pid.agg(set).to_dict()  # regulars who sat that game (to net the others out)
        ev = []  # (label, player, team, listing day, target days)
        for r in x[x.status.isin(["Doubtful", "Questionable", "Out", "Probable"])].itertuples():
            for m, d in enumerate(r.days[:5]):
                ev.append((r.status, m, r.pid, r.team, r.d, d, r.n, [r.y0, r.y1, r.y2, r.y3, r.y4][m]))
        # first games back: n missed before, j-th game back with none missed between
        pl = {p: list(zip(y.d, y[T])) for p, y in g.groupby("PLAYER_ID")}
        for r in x[(x.y0 == True) & (x.n >= 1)].itertuples():
            for j, d in enumerate(r.days[:5]):
                if [r.y0, r.y1, r.y2, r.y3, r.y4][j] is not True:
                    break
                ev.append(("back " + ("1-2" if r.n <= 2 else "3-5" if r.n <= 5 else "6-10" if r.n <= 10 else "11+"), j, r.pid, r.team, r.d, d, r.n, True))
        lines = {}
        for lab, m, p, t, d0, d, n, y in ev:
            tl = by_t.get(t)
            if tl is None:
                continue
            past = tl[tl.d < d0]
            his = set(past.d[past.PLAYER_ID == p])
            if len(his) < 5:
                continue
            if (t, d0) not in lines:
                q = past.groupby("PLAYER_ID")[C].mean()
                lines[t, d0] = q[past.groupby("PLAYER_ID").size().reindex(q.index) >= 3]
            ln = lines[t, d0].copy()
            w = past[past.d.isin(his)].groupby("PLAYER_ID")[C + ["pra"]].mean()
            cnt = past[past.d.isin(his)].groupby("PLAYER_ID").size()
            w = w[cnt >= 3]
            if p not in w.index:
                continue
            ln = w[C]  # everyone's line in the games he played
            lf = model.lifts(ln, dict.fromkeys(ln.index, t), [frozenset([p])])
            if not len(lf):
                continue
            lf = lf.droplevel(["by", "set"])
            act = tl[tl.d == d].set_index("PLAYER_ID")
            for k in lf.index.intersection(act.index):
                out.append((s, lab, m, p, k, t, d0, d, n, y, lf.at[k, "MIN"], lf.loc[k, ["PTS", "REB", "AST"]].sum(), act.at[k, "MIN"] - w.at[k, "MIN"], act.at[k, "pra"] - w.at[k, "pra"],
                            act.at[k, "PTS"] - w.at[k, "PTS"]))
        print(s, len(out), flush=True)
    d = pd.DataFrame(out, columns="season lab m pid mate team d0 d n played lift liftp dmin dpra dpts".split())
    d.to_pickle("mates.pkl")
    return d


def share(x, a="lift", b="dmin", B=400):
    """Gain per minute of full lift, net of the average drift of teammates with little lift (intercept), by player."""
    f = lambda y: np.polyfit(y[a], y[b], 1)
    z = x.groupby("pid").apply(lambda y: pd.Series({"n": len(y), "x": y[a].sum(), "y": y[b].sum(), "xx": (y[a] ** 2).sum(), "xy": (y[a] * y[b]).sum()}), include_groups=False).to_numpy(float)
    def sl(v):
        n, sx, sy, sxx, sxy = v
        return (n * sxy - sx * sy) / (n * sxx - sx * sx)
    i = rng.integers(0, len(z), (B, len(z)))
    return sl(z.sum(0)), *np.percentile([sl(z[j].sum(0)) for j in i], [2.5, 97.5])


if __name__ == "__main__":
    d = rows() if "--build" in sys.argv else pd.read_pickle("mates.pkl")
    if "--plant" in sys.argv:
        d["dmin"] = .5 * d.lift + np.random.default_rng(0).normal(0, 7, len(d))
    for (lab, m), x in d.groupby(["lab", "m"]):
        a, b = x[x.season != "2026-27"], x[x.season == "2026-27"]
        s = share(a); sp = share(a, "liftp", "dpra")
        seas = [round(share(y, B=2)[0], 2) for _, y in a.groupby("season")]
        sat = 1 - a.drop_duplicates(["pid", "d"]).played.astype(float).mean()
        t = a[a.lift >= 2.5]
        print(f"{lab:13} +{m} n {len(a):6} regs {a.pid.nunique():4} sat {sat:.2f} | share of full lift: MIN {s[0]:.2f} ({s[1]:.2f}-{s[2]:.2f}) PRA {sp[0]:.2f} ({sp[1]:.2f}-{sp[2]:.2f}) | seasons {seas}"
              f" | top mates (lift {t.lift.mean():.1f} min, n {len(t)}): {t.dmin.mean():+.1f} min {t.dpts.mean():+.1f} pts | 2026-27 {share(b, B=2)[0] if len(b) > 50 else float('nan'):.2f} (n {len(b)})")
