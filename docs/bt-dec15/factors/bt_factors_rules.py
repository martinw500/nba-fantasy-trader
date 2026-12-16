"""From factors to rules: where the minutes carry lives, the simplest rule, and whether it picks better streamers.
.venv/bin/python bt_factors_rules.py [bins|rules|picks|bias|cases|home|all]"""
import sys

import numpy as np
import pandas as pd

import bt_factors_lib as L  # first: it hides this script's arguments from backtest
import backtest as b
import model
from bt_factors import W, Fit
from bt_factors_lib import C, R, T, TEST, TRAIN
from bt_factors_run import POOLS, pool

S6 = TRAIN + [TEST]


def zeros(d):
    """Minutes over the last n TEAM games he could have played: a game he missed unlisted (coach's decision) counts 0,
    one he missed injured or away is skipped. Only games before tonight's."""
    out = {n: np.full(len(d), np.nan) for n in (3, 5, 10)}
    cd = np.zeros(len(d))
    why = L.listed()
    for s in S6:
        g = b.logs(s)
        lt = pd.read_pickle(f"tab_{s}.pkl")
        lt = lt[lt.played == 1].set_index(["key", "D"]).lt_MIN.to_dict()
        td = {t: list(np.sort(v.unique())) for t, v in g.groupby(T).GAME_DATE}
        mins = {(k, D): m for k, D, m in zip(g.key, g.GAME_DATE, g.MIN)}
        first = g.groupby(["key", T]).GAME_DATE.min().to_dict()
        ix = np.flatnonzero(d.season.to_numpy() == s)
        for i, k, t, D in zip(ix, d.key.to_numpy()[ix], d.team.to_numpy()[ix], d.D.to_numpy()[ix]):
            ds, lo, v = td[t], first.get((k, t)), []
            j = np.searchsorted(ds, D) - 1
            while j >= 0 and len(v) < 10 and lo is not None and ds[j] >= np.datetime64(lo):
                q = pd.Timestamp(ds[j])
                if (k, q) in mins:
                    v.append(mins[k, q] - lt.get((k, q), 0.0))
                elif (k, str(q.date())) not in why:
                    v.append(0.0)
                    if len(v) == 1:
                        cd[i] = 1
                j -= 1
            for n in out:
                if v:
                    out[n][i] = np.mean(v[:n])
    return out, cd


def fitw(x, y, s, ok, cols=None):
    """Leave-one-season-out least squares of y on the columns x (no intercept): held-out predictions, weights a fold."""
    hat, ws = np.zeros(len(y)), {}
    for q in pd.unique(s):
        tr = (s != q) & (s != TEST) & ok
        w = np.linalg.lstsq(x[tr], y[tr], rcond=None)[0]
        hat[s == q] = x[s == q] @ w
        ws[q] = np.round(w, 2)
    return hat, ws


def score(d, dm, lab, base=None, hz=""):
    """Corrected minutes at his own rates: % of squared error saved on minutes, value and the nine categories (hz: over a
    window's games, h3 or h14, the same share of his minutes moved)."""
    P, A = d[[f"{hz}p_{c}" if hz else f"P_{c}" for c in C]].to_numpy(float), d[[f"{hz}a_{c}" for c in C]].to_numpy(float)
    P[:, 0] = np.clip(P[:, 0], 3, None)
    k = np.clip(1 + dm / P[:, 0], 0.1, 3)[:, None]
    Q = P * k
    k0 = np.clip(1 + base / P[:, 0], 0.1, 3)[:, None] if base is not None else 1.0
    l0 = {"min": (A[:, 0] - P[:, 0] * np.ravel(k0)) ** 2, "value": ((A - P * k0)[:, 1:] @ W) ** 2}
    l1 = {"min": (A[:, 0] - Q[:, 0]) ** 2, "value": ((A - Q)[:, 1:] @ W) ** 2}
    c0, c1 = L.cats((A - P * k0)[:, 1:]) ** 2, L.cats((A - Q)[:, 1:]) ** 2
    l0["9 cats"], l1["9 cats"] = (c0 / c0.mean(0)).mean(1), (c1 / c0.mean(0)).mean(1)
    tr, s = d.season.ne(TEST).to_numpy(), d.season.to_numpy()
    out = [f"{lab:62s}"]
    for w in l0:
        g = 100 * (l0[w] - l1[w]) / l0[w][tr].mean()
        c = L.ci(g[tr], d.D[tr], d.PL[tr])
        by = [100 * (1 - l1[w][s == q].mean() / l0[w][s == q].mean()) for q in TRAIN]
        t = 100 * (1 - l1[w][~tr].mean() / l0[w][~tr].mean()) if (~tr).any() else np.nan
        out.append(f"{w} {c[0]:+.2f} [{c[1]:+.2f},{c[2]:+.2f}] {sum(v > 0 for v in by)}/5 t{t:+.2f}")
    print(" | ".join(out), flush=True)
    return Q


def bins(d):
    x = d[d.played == 1]
    x = x[x.n_l3 == 3]
    y = (x.a_MIN - x.P_MIN).to_numpy(float)
    print("\n== share of the last 3 games' minutes change (lifts aside) that shows up tonight, by who he is ==")
    for lab, by in (("season rank", pd.cut(x["rank"], [0, 50, 100, 156, 200, 250, 300, 400])), ("line minutes", pd.cut(x.w_MIN, [0, 12, 15, 18, 21, 24, 28, 32, 48])),
                    ("games this season", pd.cut(x.gp, [2, 5, 10, 20, 40, 82]))):
        for grp in ("reg", "fri") if lab != "season rank" else ("all",):
            for b_, ix in x.groupby(by, observed=True).indices.items():
                ix = ix if grp == "all" else ix[x.grp.to_numpy()[ix] == grp]
                if len(ix) < 800:
                    continue
                z, q = x.dm_l3.to_numpy(float)[ix], x.season.to_numpy()[ix]
                f = lambda m: (z[m] @ (y[ix][m] - y[ix][m].mean())) / (z[m] @ z[m])
                print(f"  {lab} {grp} {str(b_):12s} n {len(ix):6d}  {f(q != TEST):+.2f} | " + " ".join(f"{f(q == s):+.2f}" if (q == s).sum() > 50 else "  -  " for s in S6))


def rules(d):
    """Minutes rules, each fitted on four seasons and scored on the fifth."""
    for g, lab in POOLS:
        x = pool(d, g).reset_index(drop=True)
        y, s = (x.a_MIN - x.P_MIN).to_numpy(float), x.season.to_numpy()
        ok = np.ones(len(x), bool)
        print(f"\n== {lab}: minutes rules, his own per-minute rates kept ({(s != TEST).sum()} player-games) ==")
        col = lambda *c: np.nan_to_num(x[list(c)].to_numpy(float))
        n3 = np.minimum(x.n_l3.to_numpy(float), 3) / 3
        for nm, X in (("(a) last 3 games, lifts taken off", col("dm_l3")), ("(b) last 3 games as they were", col("dmraw_l3")), ("(c) last 5 games", col("dm_l5")),
                      ("(d) last game + last 3", col("dm_l1", "dm_l3")), ("(d2) last game + 3 + 14 days", col("dm_l1", "dm_l3", "dm_d14")),
                      ("(e) last 3 team games, unlisted DNPs as 0", (x.z3 - x.w_MIN).fillna(0).to_numpy(float)[:, None]),
                      ("(e2) last 5 team games, unlisted DNPs as 0", (x.z5 - x.w_MIN).fillna(0).to_numpy(float)[:, None]),
                      ("(f) 10-25 minute teammates out, as lifts", col("minor_MIN")), ("(g) (a) + (f)", col("dm_l3", "minor_MIN")), ("(g2) (d) + (f)", col("dm_l1", "dm_l3", "minor_MIN")),
                      ("(g3) (e) + (f)", np.column_stack([(x.z3 - x.w_MIN).fillna(0), x.minor_MIN])),
                      ("(h) (g) + traded away / arrived", col("dm_l3", "minor_MIN", "gone_MIN", "arr_MIN")),
                      ("(i) (g2) + (e) + traded + teammate back", np.column_stack([col("dm_l1", "dm_l3", "minor_MIN", "gone_MIN", "arr_MIN", "bk1_MIN"), (x.z3 - x.w_MIN).fillna(0)]))):
            hat, ws = fitw(X, y, s, ok)
            score(x, hat, nm)
            print("      weights by fold:", {k: list(map(float, v)) for k, v in ws.items()})
        for w in (0.2, 0.3, 0.4, 0.5):
            score(x, w * col("dm_l3")[:, 0], f"fixed: {w} x last 3 games")
        if g == "fri":
            score(x, 0.4 * col("dm_l3")[:, 0] + 0.75 * x.minor_MIN.to_numpy(float), "fixed: 0.4 x last 3 + 0.75 x backups' lifts")
        pk = (x.gone_MIN.ge(1) | x.arr_MIN.ge(1)).to_numpy()
        z = x[pk].reset_index(drop=True)
        print(f"rows a trade touches ({len(z)}):")
        score(z, (0.9 * z.gone_MIN - 0.85 * z.arr_MIN).to_numpy(float), "fixed: 0.9 x his share of who left, -0.85 x of who came")


def picks(d):
    """The manager's question: each day's best fringe players on tonight's slate (not listed out or doubtful), by the line
    and by the line with the rule; what they really did (W . box score: 0 = an empty slot, so a DNP is 0), tonight and over
    the next 7 days. Paired by day. Weights fitted on the other four seasons."""
    x = pool(d, "fri", False)
    x = x[~x.st.isin(["Out", "Doubtful"])].reset_index(drop=True)
    s = x.season.to_numpy()
    on = x.played.eq(1).to_numpy()
    y = (x.a_MIN - x.P_MIN).fillna(0).to_numpy(float)
    P = x[[f"P_{c}" for c in R]].to_numpy(float)
    act = np.where(on, x.a_V.fillna(0), 0.0)
    wk = np.zeros(len(x))
    for q in S6:  # his real value over the next 7 days
        g = b.logs(q)
        g = g.assign(v=g[R].to_numpy(float) @ W).sort_values(["key", "GAME_DATE"])
        by = {k: (z.GAME_DATE.to_numpy(), np.r_[0, z.v.cumsum().to_numpy()]) for k, z in g.groupby("key")}
        ix = np.flatnonzero(s == q)
        for i, k, D in zip(ix, x.key.to_numpy()[ix], x.D.to_numpy()[ix]):
            t, c = by.get(k, (None, None))
            if t is not None:
                wk[i] = c[np.searchsorted(t, D + np.timedelta64(7, "D"))] - c[np.searchsorted(t, D)]
    base = P @ W
    pp = np.where(x.st.eq("Questionable"), 0.48, np.where(x.fresh, x.p_play, x.avail))  # the model's own chance
    cell = np.select([x.fresh & x.w_MIN.ge(20), x.fresh & x.w_MIN.ge(15), x.fresh, x.whymiss.ne("coach"), x.missed.eq(1), x.missed.between(2, 3)], [0.99, 0.955, 0.842, pp, 0.64, 0.47], 0.17)
    pq = np.where(x.st.eq("Questionable"), 0.48, cell)  # bt_factors_play.py's rule
    zz = (x.z3 - x.w_MIN).fillna(0).to_numpy(float)
    arms = {"the line as it is": np.zeros(len(x))}
    arms["last 3 games"], _ = fitw(x[["dm_l3"]].to_numpy(float), y, s, on)
    arms["last 3 + backups out"], w = fitw(x[["dm_l3", "minor_MIN"]].to_numpy(float), y, s, on)
    arms["last 3 team games (unlisted DNP = 0) + backups out"], _ = fitw(np.column_stack([zz, x.minor_MIN]), y, s, on)
    k = lambda dm: np.clip(1 + dm / x.P_MIN.to_numpy(float), 0.1, 3)
    ww = 0.4 * np.clip((34 - x.w_MIN.to_numpy(float)) / 10, 0, 1) * x.dm_l3.to_numpy(float)
    arms["fixed: 0.4 to 24 min, 0 at 34, x last 3"] = ww
    if "slack" in x:
        arms["same + 3% of the team's spare minutes"] = ww + 0.03 * x.slack.to_numpy(float)
    vals = {n: base * k(v) * pp for n, v in arms.items()}
    vals["the line, new chance to play"] = base * pq
    vals["fixed rule, new chance to play"] = base * k(ww) * pq
    form = np.where(x.n_l3.ge(3), x.fval_l3 + x[[f"w_{c}" for c in R]].to_numpy(float) @ W, -99)
    vals["by eye: last 3 games' average"] = form
    rng = np.random.default_rng(0)
    vals["random"] = rng.random(len(x))
    vals["hindsight: best tonight"] = act
    print(f"\n== picks: the best fringe players on each night's slate, {x.D.nunique()} nights ==")
    for top in (1, 3, 5):
        ref = None
        for n, v in vals.items():
            rk = pd.Series(v).groupby(x.D).rank(ascending=False, method="first").to_numpy() <= top
            q = pd.DataFrame({"D": x.D[rk], "s": s[rk], "a": act[rk], "w": wk[rk], "m": x.a_MIN[rk].fillna(0), "p": on[rk]}).groupby("D").agg(s=("s", "first"), a=("a", "mean"), w=("w", "mean"), m=("m", "mean"), p=("p", "mean"))
            ref = q if ref is None else ref
            tr = q.s.ne(TEST)
            df, dw = q.a - ref.a, q.w - ref.w
            blk = q.index.to_period("2W").astype(str)
            c, cw = L.ci(df[tr], blk[tr]), L.ci(dw[tr], blk[tr])
            by = [df[q.s == z].mean() for z in TRAIN]
            byw = [dw[q.s == z].mean() for z in TRAIN]
            print(f"top {top} {n:52s} tonight {q.a[tr].mean():5.2f} ({q.m[tr].mean():.1f} min, played {q.p[tr].mean():.3f})  vs line {c[0]:+.2f} [{c[1]:+.2f},{c[2]:+.2f}] {sum(v > 0 for v in by)}/5 t{df[~tr].mean():+.2f}"
                  f" | next 7 days {q.w[tr].mean():5.2f}  {cw[0]:+.2f} [{cw[1]:+.2f},{cw[2]:+.2f}] {sum(v > 0 for v in byw)}/5 t{dw[~tr].mean():+.2f}")


def horizon(d):
    """How long the minutes carry lasts, and the fixed rule over the next 3 games and 14 days."""
    for g, lab in POOLS:
        x = pool(d, g).reset_index(drop=True)
        s = x.season.to_numpy()
        w = 0.4 * np.clip((34 - x.w_MIN.to_numpy(float)) / 10, 0, 1)
        l3 = x.dm_l3.to_numpy(float)
        print(f"\n== {lab}: over a window's games, as of its first morning ==")
        for hz in ("", "h3", "h14"):
            y = (x[f"{hz}a_MIN"] - (x[f"{hz}p_MIN"] if hz else x.P_MIN)).to_numpy(float)
            f = lambda m: ((l3[m] - l3[m].mean()) @ (y[m] - y[m].mean())) / ((l3[m] - l3[m].mean()) @ l3[m])
            print(f"  {hz or 'next game'}: share of the last 3 games' minutes change that carries {f(s != TEST):+.2f} | " + " ".join(f"{f(s == q):+.2f}" for q in S6))
            score(x, w * l3, f"  {hz or 'next game'}: w 0.4 to 24 min, 0 at 34", hz=hz)
            if "slack" in x:
                score(x, w * l3 + (0.03 * x.slack.to_numpy(float) if g == "fri" else 0), f"  {hz or 'next game'}: same + 3% of the team's spare minutes (fringe)", hz=hz)


def bias(d):
    """Level bias by part of the season: who the model over- and underrates."""
    x = d[d.played == 1]
    tr = x.season.ne(TEST)
    print("\n== real - line by team games played: minutes / value, pooled [95% on value] | seasons | " + TEST + " ==")
    for g, lab in POOLS:
        for nm, m in (("everyone", x.PL.notna()), ("rookies", x.rook.eq(1)), ("new team since summer", x.summer.eq(1) & x.rook.eq(0)), ("same team, not rookies", x.summer.eq(0) & x.rook.eq(0))):
            for lo, hi in ((0, 5), (5, 10), (10, 15), (15, 25), (25, 40), (40, 60), (60, 83)):
                q = x[m & x.grp.eq(g) & x.tgame.ge(lo) & x.tgame.lt(hi)]
                a, t = q[q.season.ne(TEST)], q[q.season.eq(TEST)]
                if len(a) < 200:
                    continue
                v = a.a_V - a.P_V
                c = L.ci(v, a.D, a.PL)
                print(f"  {lab:20s} {nm:24s} games {lo:2d}-{hi:2d} n {len(a):6d}: {(a.a_MIN - a.P_MIN).mean():+.2f} / {c[0]:+.2f} [{c[1]:+.2f},{c[2]:+.2f}] | " +
                      " ".join(f"{v[a.season == s].mean():+.2f}" for s in TRAIN) + (f" | {len(t)}: {(t.a_MIN - t.P_MIN).mean():+.2f} / {(t.a_V - t.P_V).mean():+.2f}" if len(t) > 50 else ""))


def cases(d):
    """Narrow questions: illness against injury with the same games missed; the first game back by stat; the opponent's missing regulars by stat; late losing teams."""
    x = d[d.played == 1].copy()
    x["dm"], x["dv"] = x.a_MIN - x.P_MIN, x.a_V - x.P_V
    x["shoot"] = (x.a_FGM - x.a_FGA * x.P_FGM / x.P_FGA.clip(lower=.1)) / 1.0
    for c in ("dm", "dv"):
        x[c] -= x[x.season.ne(TEST)].groupby("grp")[c].mean().reindex(x.grp).to_numpy()
    tr = x.season.ne(TEST)
    print("\n== back after 1-5 missed games, first game and games 2-3, both pools together ==")
    for r in ("illness", "protocol", "injury", "rest", "coach"):
        for lab, m in (("1st", x.done.eq(0)), ("2nd-3rd", x.done.between(1, 2))):
            q = x[tr & x.missed.between(1, 5) & x.whymiss.eq(r) & m]
            v, mi, sh = L.ci(q.dv, q.D, q.PL), L.ci(q.dm, q.D, q.PL), L.ci(q.shoot, q.D, q.PL)
            print(f"  {r:9s} {lab:8s} n {len(q):5d} minutes {mi[0]:+.2f} [{mi[1]:+.2f},{mi[2]:+.2f}] value {v[0]:+.2f} [{v[1]:+.2f},{v[2]:+.2f}] field goals over expected {sh[0]:+.2f} [{sh[1]:+.2f},{sh[2]:+.2f}]"
                  f" seasons {[round(float(q[q.season == s].dv.mean()), 2) for s in TRAIN]}")
    print("\n== real / line by stat ==")
    G = {"home": x.home.eq(1), "away": x.home.eq(0), "opponent missing 30%+ in regulars": x.oo_MIN.ge(.3), "opponent on a back-to-back": x.oppb2b.eq(1), "second night": x.b2b2.eq(1),
         "fringe, last 3 weeks, losing team": x.late_bad.eq(1) & x.grp.eq("fri"), "fringe, 33 and older": x.old.eq(1) & x.grp.eq("fri")}
    tot = {c: x[tr][f"a_{c}"].sum() / x[tr][f"P_{c}"].sum() for c in C}
    for n, m in G.items():
        q = x[tr & m]
        r = {c: q[f"a_{c}"].sum() / q[f"P_{c}"].sum() / tot[c] for c in C}
        fg = (q.a_FGM.sum() / q.a_FGA.sum()) / (q.P_FGM.sum() / q.P_FGA.sum()) / (tot["FGM"] / tot["FGA"])
        print(f"  {n:36s} n {len(q):6d} " + " ".join(f"{c} {v:.3f}" for c, v in r.items() if c not in ("FGM", "FTM", "FTA")) + f" FG% {fg:.3f}")
    print("\n== chance to play tonight by what is known that morning (evening report filed) ==")
    y = d[d.filed_am & d.season.ne(TEST)]
    for g, lab in POOLS:
        for n, m in (("unlisted the evening before, played last game", y.st_am.eq("") & y.fresh), ("same, second night of a back-to-back", y.st_am.eq("") & y.fresh & y.b2b2.eq(1)),
                     ("listed questionable the evening before", y.st_am.eq("Questionable")), ("listed probable the evening before", y.st_am.eq("Probable")),
                     ("unlisted, sat his team's last game unlisted (coach)", y.st_am.eq("") & ~y.fresh & y.whymiss.eq("coach")),
                     ("unlisted, sat his team's last game hurt or ill", y.st_am.eq("") & ~y.fresh & y.whymiss.isin(["injury", "illness"]))):
            q = y[m & y.grp.eq(g)]
            if len(q) > 80:
                c = L.ci(q.played, q.D, q.PL)
                print(f"  {lab:20s} {n:52s} n {len(q):6d} played {c[0]:.3f} [{c[1]:.3f},{c[2]:.3f}], model {q.p_play.mean():.3f}; seasons {[round(float(q[q.season == s].played.mean()), 3) for s in TRAIN]}")


def old(_=None):
    """Context factors on the older seasons, no preseason needed: each 15+ minute player's games 11 on against his own
    season average so far (model.recent) x the opponent's factor. Real / expected, less the season's own ratio."""
    print("\n== older seasons: value-weighted output against his own average so far x the opponent (players with 10+ games, 15+ min) ==")
    rows = []
    for s in ("2014-15", "2015-16", "2016-17", "2017-18", "2019-20", "2020-21") + tuple(TRAIN):
        g = model.gamelogs(s).sort_values(["key", "GAME_DATE"]).reset_index(drop=True)
        cs = g.groupby("key")[C].cumsum() - g[C]
        n = g.groupby("key").cumcount()
        E = (cs.div(n.clip(lower=1), axis=0)).to_numpy(float)
        t = L.team_games(g)
        tg = g.groupby(["GAME_ID", g.MATCHUP.str[-3:]])[R].sum().rename_axis(["GAME_ID", "opp"]).reset_index().merge(t[["GAME_ID", "D"]].drop_duplicates("GAME_ID"), on="GAME_ID").sort_values("D")
        k = tg.groupby("opp").cumcount()
        al = (tg.groupby("opp")[R].cumsum() - tg[R]).to_numpy(float)
        lg = ((tg[R].cumsum() - tg[R]).to_numpy(float) / np.maximum(np.arange(len(tg)), 1)[:, None])
        fac = np.where(lg > 0, (al / np.where(lg > 0, lg, 1) + 10) / (k.to_numpy()[:, None] + 10), 1.0)
        fac[:, R.index("FTM")] = fac[:, R.index("FTA")]
        F = pd.DataFrame(fac, columns=[f"f_{c}" for c in R]).assign(GAME_ID=tg.GAME_ID.to_numpy(), opp=tg.opp.to_numpy())
        x = g.assign(opp=g.MATCHUP.str[-3:], i=np.arange(len(g))).merge(F, on=["GAME_ID", "opp"]).merge(t[["GAME_ID", T, "home", "rest", "opp_rest", "next", "travel", "g4"]], on=["GAME_ID", T]).sort_values("i")
        E[:, 1:] *= x[[f"f_{c}" for c in R]].to_numpy()
        ok = (n >= 10).to_numpy() & (E[:, 0] >= 15)
        v, p = x[R].to_numpy(float) @ W, E[:, 1:] @ W
        z = pd.DataFrame({"season": s, "D": x.GAME_DATE, "PL": s + x.key, "r": v - p, "m": x.MIN - E[:, 0], "pts": x.PTS - E[:, 1 + R.index("PTS")], "home": x.home, "b2b2": x.rest.eq(1), "oppb2b": x.opp_rest.eq(1), "b2b1": x.next.eq(1),
                          "rest 3+ days": x.rest.ge(3), "flew 1,500+": x.travel.ge(1500), "3rd in 4": x.g4.ge(2)})[ok]
        rows.append(z)
    z = pd.concat(rows, ignore_index=True)
    z["away"] = ~z.home.astype(bool)
    for c in ("r", "m", "pts"):
        z[c] -= z.groupby("season")[c].transform("mean")
    for k, lab in (("home", "home"), ("away", "away"), ("b2b2", "second night"), ("b2b1", "first night"), ("oppb2b", "opponent's second night"), ("rest 3+ days",) * 2, ("3rd in 4",) * 2, ("flew 1,500+",) * 2):
        q = z[z[k].astype(bool)]
        a = q[~q.season.isin(["2019-20", "2020-21"])]
        c, m = L.ci(a.r, a.D, a.PL), L.ci(a.m, a.D, a.PL)
        print(f"  {lab:24s} n {len(a):6d} value {c[0]:+.2f} [{c[1]:+.2f},{c[2]:+.2f}] minutes {m[0]:+.2f} pts {a.pts.mean():+.2f} | by season " + " ".join(f"{s[2:]} {v:+.2f}" for s, v in q.groupby("season").r.mean().items()))


if __name__ == "__main__":
    what = sys.argv[1:] or ["all"]
    on = lambda k: k in what or "all" in what
    d = pd.read_pickle("factors_all.pkl")
    if "z3" not in d:
        z, cd = zeros(d)
        d = d.assign(z3=z[3], z5=z[5], z10=z[10], coachdnp=cd)
        d.to_pickle("factors_all.pkl")
    for f in (bins, rules, picks, horizon, bias, cases, old):
        if on(f.__name__):
            f(d)
