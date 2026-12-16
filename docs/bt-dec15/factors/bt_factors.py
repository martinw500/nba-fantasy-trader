"""The factor study: every factor alone, then together, held out by season.  .venv/bin/python bt_factors.py [quick]
Needs tab_*.pkl (bt_factors_build.py). Residual = real - the model's This week line for that game. Each factor is fitted by
ridge on four seasons' residuals (on top of a plain recalibration: intercept + the line itself) and scored on the fifth,
five ways; 2026-27 is scored once by the fit on all five."""
import sys

import numpy as np
import pandas as pd

import bt_factors_lib as L
from bt_factors_lib import C, CAT9, R, TEST, TRAIN

W = L.weights().to_numpy()
LAMS = (0.0, 1e-3, 3e-3, 1e-2, 3e-2, 1e-1, 3e-1)


def derive(d):
    """Row-level inputs of the factors that need a split or a flag."""
    n = {}
    for w in ("l1", "l3", "l5", "d7", "d14"):
        n[f"up_{w}"], n[f"dn_{w}"] = d[f"dm_{w}"].clip(lower=0), d[f"dm_{w}"].clip(upper=0)
    play = d.missed.gt(0) & d.done.lt(10)
    m = d.missed
    for lab, a, z in (("1_2", 1, 2), ("3_5", 3, 5), ("6_10", 6, 10), ("11_20", 11, 20), ("21", 21, 10 ** 7)):
        for j, (p, q) in {"g1": (0, 0), "g2": (1, 1), "g3": (2, 2), "g4_5": (3, 4), "g6_10": (5, 9)}.items():
            n[f"ab{lab}_{j}"] = (m.between(a, z) & d.done.between(p, q)).astype(float)
    for r in ("illness", "injury", "rest", "protocol", "coach", "other", "gleague"):
        n[f"why_{r}_g1"] = (play & d.whymiss.eq(r) & d.done.eq(0)).astype(float)
        n[f"why_{r}_g2"] = (play & d.whymiss.eq(r) & d.done.between(1, 2)).astype(float)
    for st in ("Questionable", "Probable", "Available"):
        n["st_" + st] = d.st.eq(st).astype(float)
    n["home1"] = d.home - 0.5
    n["b2b2"], n["b2b1"] = d.b2b, d.next.eq(1).astype(float)
    n["oppb2b"] = d.opp_rest.eq(1).astype(float)
    n["rest3"] = d.rest.between(3, 4).astype(float)
    n["rest5"] = d.rest.ge(5).astype(float)
    n["g7c"], n["g4b"] = d.g7 - 3, d.g4.ge(2).astype(float)
    n["travel1"], n["tzabs"] = d.travel / 1000, d.tz.abs()
    n["tzeast"] = (-d.tz).clip(lower=0)  # zones lost flying east
    n["alt"] = (d.opp.isin(["DEN", "UTA"]) & d.home.eq(0)).astype(float)
    n["old_b2b"] = d.b2b * d.age.ge(32)
    n["load"] = d.n_d7 * 0 + (d.dm_d7 + d.w_MIN) * d.n_d7 / 100 - 1  # minutes in his last 7 days
    n["em"], n["emabs"] = d.exp_margin / 10, d.exp_margin.abs() / 10
    n["emabs_top"] = d.exp_margin.abs().gt(10).astype(float)
    n["early"], n["late"] = d.tgame.lt(12).astype(float), d.left.le(21).astype(float)
    n["late_bad"] = n["late"] * d.wins.lt(0.4)
    n["late_good"] = n["late"] * d.wins.gt(0.6)
    n["mar_bad"] = (d.left.le(45) & d.wins.lt(0.4)).astype(float)
    n["bad"], n["good"] = d.wins.lt(0.35).astype(float), d.wins.gt(0.65).astype(float)
    n["tseason"] = d.tgame / 82
    a = d.age.fillna(22)
    n["agec"], n["young"], n["old"] = (a - 27) / 10, a.le(22).astype(float), a.ge(33).astype(float)
    n["rook"] = d.rookie.astype(float)
    n["rook_early"], n["rook_late"] = n["rook"] * d.tgame.lt(25), n["rook"] * d.tgame.ge(55)
    n["rook_exp"] = n["rook"] * d.exp.astype(float)
    tr = d.gp > d.gp_team
    n["tr5"], n["tr15"] = (tr & d.gp_team.lt(5)).astype(float), (tr & d.gp_team.between(5, 14)).astype(float)
    n["summer"] = (d.newteam.eq(1) & ~tr).astype(float)
    n["summer_early"] = n["summer"] * d.tgame.lt(20)
    n["role_up"], n["role_dn"] = (d.w_MIN - d.prior_min).fillna(0).clip(lower=0), (d.w_MIN - d.prior_min).fillna(0).clip(upper=0)
    n["opace"], n["pace1"] = d.opp_pace - 1, d.pace - 1
    n["top5_l3c"] = d.top5_l3 - 0.5
    n["promoted"] = (d.top5_l1.eq(1) & d.w_MIN.lt(24)).astype(float)
    n["promoted2"] = (d.top5_l3.gt(0.9) & d.w_MIN.lt(24)).astype(float)
    n["sdm"] = d.sdmin
    n["thin"] = d.gp.lt(10).astype(float)
    n["q_gone"] = d.gone_MIN * d.gone_n.le(5)
    n["late_news"] = d.lt_MIN - d.lk_MIN
    for c in R:
        n[f"of_{c}"] = d[f"P_{c}"] * (1 - 1 / d[f"f_{c}"].clip(lower=.5))  # what the opponent's factor added to his line
    # the model's own recent misses on him (games before this one), shrunk by 3 games of none
    on = d[d.played == 1].sort_values(["season", "key", "D"])
    r = on[[f"a_{c}" for c in C]].to_numpy(float) - on[[f"P_{c}" for c in C]].to_numpy(float)
    q = pd.DataFrame(r, index=on.index, columns=C).groupby([on.season, on.key])
    past = q.shift(1)
    for w in (3, 10):
        z = past.groupby([on.season, on.key]).rolling(w, min_periods=1)
        mr = (z.sum() / (z.count() + 3)).reset_index(level=[0, 1], drop=True)
        for c in C:
            n[f"mr{w}_{c}"] = mr[c].reindex(d.index).fillna(0)
    return pd.concat([d, pd.DataFrame({k: np.asarray(v, "float32") for k, v in n.items()}, index=d.index)], axis=1)


AB = [f"ab{a}_{j}" for a in ("1_2", "3_5", "6_10", "11_20", "21") for j in ("g1", "g2", "g3", "g4_5", "g6_10")]
WHY = [f"why_{r}_{j}" for r in ("illness", "injury", "rest", "protocol", "coach", "other", "gleague") for j in ("g1", "g2")]
# name: [(column or prefix, kind)]. min: minutes, played at his own rates; mult: a share of his line; stat: its own column a stat
F = {
    "minutes, last game (up / down apart)": [("up_l1", "min"), ("dn_l1", "min")],
    "minutes, last 3 games": [("up_l3", "min"), ("dn_l3", "min")],
    "minutes, last 5 games": [("up_l5", "min"), ("dn_l5", "min")],
    "minutes, last 7 days": [("up_d7", "min"), ("dn_d7", "min")],
    "minutes, last 14 days": [("up_d14", "min"), ("dn_d14", "min")],
    "shot attempts, last 3 games": [("sh_l3", "stat")],
    "shot attempts, last 14 days": [("sh_d14", "stat")],
    "shooting luck, last 3 games": [("lk_l3", "stat")],
    "shooting luck, last 14 days": [("lk_d14", "stat")],
    "per-minute output, last 3 games": [("rt_l3", "stat")],
    "per-minute output, last 14 days": [("rt_d14", "stat")],
    "whole line, last game": [("fv_l1", "stat")],
    "whole line, last 3 games": [("fv_l3", "stat")],
    "whole line, last 5 games": [("fv_l5", "stat")],
    "whole line, last 14 days": [("fv_d14", "stat")],
    "the model's own misses, last 3 games": [("mr3", "lift")],
    "the model's own misses, last 10 games": [("mr10", "lift")],
    "starter lately (top 5 in team minutes)": [("top5_l3c", "min"), ("promoted", "min"), ("promoted2", "min")],
    "volatility (minutes sd, last 10)": [("sdm", "min")],
    "first games back, by games missed": [(c, "mult") for c in AB],
    "first games back, by reason": [(c, "mult") for c in WHY],
    "his own tag (questionable / probable / available), played": [("st_" + s, "mult") for s in ("Questionable", "Probable", "Available")],
    "lift, more or less of it": [("lk", "lift")],
    "lift, by how long the sitter has been out": [("lk_a1", "min"), ("lk_a3", "min"), ("lk_a10", "min"), ("lk_a11", "min")],
    "lift, by his games without the sitter": [("lk_n0", "min"), ("lk_n3", "min"), ("lk_n10", "min"), ("lk_n11", "min")],
    "key teammate just back (games 1, 2, 3-5)": [("bk1_MIN", "min"), ("bk2_MIN", "min"), ("bk5_MIN", "min")],
    "backups out (10-25 minute teammates)": [("minor_MIN", "min")],
    "regular traded away / arrived": [("gone_MIN", "min"), ("arr_MIN", "min")],
    "opponent factor, more or less of it": [("of", "stat")],
    "opponent's own injured": [("oo_MIN", "mult"), ("oo_REB", "mult"), ("oo_BLK", "mult"), ("oo_STL", "mult"), ("oo_PTS", "mult")],
    "pace (both teams)": [("opace", "mult"), ("pace1", "mult")],
    "home / away": [("home1", "mult")],
    "back-to-back, second night": [("b2b2", "mult"), ("old_b2b", "mult")],
    "back-to-back, first night": [("b2b1", "mult")],
    "opponent on a back-to-back": [("oppb2b", "mult")],
    "rest days (3-4, 5+)": [("rest3", "mult"), ("rest5", "mult")],
    "games in 7 days, 3 in 4 nights, minutes load": [("g7c", "mult"), ("g4b", "mult"), ("load", "mult")],
    "travel, time zones, altitude": [("travel1", "mult"), ("tzabs", "mult"), ("tzeast", "mult"), ("alt", "mult")],
    "expected margin and blowout risk": [("em", "mult"), ("emabs", "mult"), ("emabs_top", "mult")],
    "time of season": [("early", "mult"), ("late", "mult"), ("tseason", "mult")],
    "team record, late season": [("bad", "mult"), ("good", "mult"), ("late_bad", "mult"), ("late_good", "mult"), ("mar_bad", "mult")],
    "age": [("agec", "mult"), ("young", "mult"), ("old", "mult")],
    "rookie": [("rook", "mult"), ("rook_early", "mult"), ("rook_late", "mult"), ("rook_exp", "mult")],
    "traded in season (games 1-5, 6-15)": [("tr5", "mult"), ("tr15", "mult")],
    "new team since the summer": [("summer", "mult"), ("summer_early", "mult")],
    "role vs last season": [("role_up", "min"), ("role_dn", "min")],
}
LEAK = {"CEILING: who really sat (late news)": [("late_news", "min")]}


def design(d, cols, s, pre="P"):
    """The factor's columns for stat s (zero for a stat it can't move)."""
    ps, pm = d[f"P_{s}"].to_numpy(float), d["P_MIN"].to_numpy(float)
    out = []
    for c, kind in cols:
        if kind in ("stat", "lift"):
            if s == "MIN" and kind == "stat":  # a whole line's form: its minutes
                v = d["dmraw_" + c[3:]].to_numpy(float) if c.startswith("fv_") else np.zeros(len(d))
            else:
                v = d[f"{c}_{s}"].to_numpy(float)
        else:
            x = d[c].to_numpy(float)
            v = x * (1.0 if s == "MIN" else ps / pm) if kind == "min" else x * ps
        out.append(np.nan_to_num(v))
    return np.stack(out, 1) if out else np.zeros((len(d), 0))


def ridge(G, b, n, lam, base):
    """Ridge on standardized columns; the first `base` columns (the recalibration) are free."""
    sd = np.sqrt(np.maximum(np.diag(G) / n, 1e-12))
    A = G / n / np.outer(sd, sd)
    pen = np.full(len(sd), lam + 1e-6)
    pen[:base] = 1e-9
    return np.linalg.solve(A + np.diag(pen), b / n / sd) / sd


class Fit:
    """LOSO ridge residual corrections for one pool and horizon: hat[factor] (n, 12) held out."""

    def __init__(self, d, hz=""):
        self.d, self.hz = d.reset_index(drop=True), hz
        a, p = (hz + "a_", hz + "p_") if hz else ("a_", "P_")
        d = self.d
        self.P, self.A = d[[p + c for c in C]].to_numpy(float), d[[a + c for c in C]].to_numpy(float)
        self.Y = self.A - self.P
        self.seas = d.season.to_numpy()
        self.S = {s: np.flatnonzero(self.seas == s) for s in TRAIN + [TEST] if (self.seas == s).any()}
        self.base = self.run([])

    def run(self, cols, train=None, coef=False):
        """Held-out predicted residuals (n, 12): each training season from the others, TEST from all five."""
        out, B = np.zeros_like(self.Y), {}
        for i, s in enumerate(C):
            X = np.column_stack([np.ones(len(self.d)), self.P[:, i], design(self.d, cols, s)])
            keep = np.r_[[True, True], (np.abs(X[:, 2:]).max(0) > 1e-9) if X.shape[1] > 2 else np.zeros(0, bool)]
            X = X[:, keep]
            y = self.Y[:, i]
            gr = {q: (X[ix].T @ X[ix], X[ix].T @ y[ix], len(ix)) for q, ix in self.S.items()}

            def fit(qs, lam):
                G, b_, n = (sum(gr[q][j] for q in qs) for j in range(3))
                return ridge(G, b_, n, lam, 2)

            def best(qs):  # the penalty by leaving out each training season in turn
                if X.shape[1] == 2 or len(qs) < 3:
                    return 0.0
                err = []
                for lam in LAMS:
                    e = 0.0
                    for q in qs:
                        w = fit([r for r in qs if r != q], lam)
                        e += w @ gr[q][0] @ w - 2 * w @ gr[q][1]
                    err.append(e)
                return LAMS[int(np.argmin(err))]
            tr = [q for q in self.S if q != TEST]
            for q, ix in self.S.items():
                qs = [r for r in tr if r != q]
                w = fit(qs, best(qs))
                out[ix, i] = X[ix] @ w
            if coef:
                k = np.flatnonzero(keep[2:])
                B[s] = {}
                for lab, qs in [("all", tr)] + [(q, [q]) for q in self.S]:
                    w = fit(qs, best(tr) if lab == "all" else 0.0)
                    B[s][lab] = dict(zip([cols[j][0] for j in k], w[2:]))
        return (out, B) if coef else out

    def loss(self, hat, what):
        """Squared error a row: 'MIN', 'V' (value), or the nine categories' mean of error / its variance without correction."""
        E = self.Y - hat
        if what == "MIN":
            return E[:, 0] ** 2
        if what == "V":
            return (E[:, 1:] @ W) ** 2
        c = L.cats(E[:, 1:])
        c0 = L.cats(self.Y[:, 1:])
        return (c ** 2 / (c0 ** 2).mean(0)).mean(1)

    def gain(self, hat, what, ref=None, sel=None):
        """% of squared error removed against ref (default: the recalibration), with its 95% interval, and by season."""
        ref = self.base if ref is None else ref
        sel = np.isin(self.seas, TRAIN) if sel is None else sel
        l0, l1 = self.loss(ref, what), self.loss(hat, what)
        g = 100 * (l0 - l1) / l0[sel].mean()
        day = self.d.D.dt.strftime("%Y%m%d") if not self.hz else self.d.season + (self.d.D.dt.dayofyear // 14).astype(str)
        pl = self.d.season + self.d.key
        m, lo, hi = L.ci(g[sel], day[sel], pl[sel])
        by = {s: 100 * (1 - l1[ix].mean() / l0[ix].mean()) for s, ix in self.S.items()}
        t = self.S.get(TEST)
        tci = (by[TEST], *(100 * np.array(L.ci((l0 - l1)[t], day.iloc[t], pl.iloc[t])[1:]) / l0[t].mean())) if t is not None else (np.nan,) * 3
        return m, lo, hi, by, tci


def prepare():
    d = derive(L.load())
    d["PL"] = d.season + d.key
    return d


if __name__ == "__main__":
    d = prepare()
    d.to_pickle("factors_all.pkl")
    print(d.groupby(["season", "grp"]).agg(rows=("played", "size"), played=("played", "sum")).unstack().to_string())
