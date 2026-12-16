"""Factor study, shared parts: loads the table (bt_factors_build.py), derives every factor, and scores a factor held out.
Units: minutes and box-score stats a game; value = linear 9-cat z-sum (backtest.lin_w, one fixed set of weights)."""
import functools
import warnings

import numpy as np
import pandas as pd

import sys

_argv, sys.argv = sys.argv, sys.argv[:1]  # backtest reads a season off the command line as it loads
import backtest as b
import model

sys.argv = _argv

warnings.filterwarnings("ignore")
T, R = "TEAM_ABBREVIATION", model.RAW
C = ["MIN"] + R
TRAIN = ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26"]
TEST = "2026-27"
CAT9 = ["FG", "FT", "FG3M", "PTS", "REB", "AST", "STL", "BLK", "TOV"]
XY = {"ATL": (33.76, -84.4, 0), "BOS": (42.37, -71.06, 0), "BKN": (40.68, -73.98, 0), "CHA": (35.23, -80.84, 0), "CHI": (41.88, -87.67, 1),
      "CLE": (41.5, -81.69, 0), "DAL": (32.79, -96.81, 1), "DEN": (39.75, -105.0, 2), "DET": (42.34, -83.06, 0), "GSW": (37.77, -122.39, 3),
      "HOU": (29.75, -95.36, 1), "IND": (39.76, -86.16, 0), "LAC": (33.94, -118.34, 3), "LAL": (34.04, -118.27, 3), "MEM": (35.14, -90.05, 1),
      "MIA": (25.78, -80.19, 0), "MIL": (43.05, -87.92, 1), "MIN": (44.98, -93.28, 1), "NOP": (29.95, -90.08, 1), "NYK": (40.75, -73.99, 0),
      "OKC": (35.46, -97.52, 1), "ORL": (28.54, -81.38, 0), "PHI": (39.9, -75.17, 0), "PHX": (33.45, -112.07, 2), "POR": (45.53, -122.67, 3),
      "SAC": (38.58, -121.5, 3), "SAS": (29.43, -98.44, 1), "TOR": (43.64, -79.38, 0), "UTA": (40.77, -111.9, 2), "WAS": (38.9, -77.02, 0)}


def miles(a, c):
    (la, lo, _), (lb, lp, _) = XY[a], XY[c]
    la, lo, lb, lp = map(np.radians, (la, lo, lb, lp))
    h = np.sin((lb - la) / 2) ** 2 + np.cos(la) * np.cos(lb) * np.sin((lp - lo) / 2) ** 2
    return 7918 * np.arcsin(np.sqrt(h))


def team_games(g):
    """One row per team-game: schedule, travel, strength so far, pace so far. Strength and pace use earlier games only."""
    g = g.assign(POSS=g.FGA + 0.44 * g.FTA - g.OREB + g.TOV)
    t = g.groupby(["GAME_ID", T]).agg(D=("GAME_DATE", "first"), MATCHUP=("MATCHUP", "first"), PTS=("PTS", "sum"), POSS=("POSS", "sum"),
                                      WL=("WL", "first")).reset_index()
    t["opp"], t["home"] = t.MATCHUP.str[-3:], t.MATCHUP.str.contains("vs.", regex=False)
    t["margin"] = 2 * t.PTS - t.groupby("GAME_ID").PTS.transform("sum")
    t["arena"] = np.where(t.home, t[T], t.opp)
    t = t.sort_values(["D", "GAME_ID"]).reset_index(drop=True)
    by = t.groupby(T)
    t["rest"] = by.D.diff().dt.days
    t["next"] = -by.D.diff(-1).dt.days
    prev = by.arena.shift()
    t["travel"] = [miles(p, a) if isinstance(p, str) else 0.0 for p, a in zip(prev, t.arena)]
    t["tz"] = [XY[a][2] - XY[p][2] if isinstance(p, str) else 0 for p, a in zip(prev, t.arena)]
    days = {k: np.array(x, "datetime64[D]") for k, x in by.D}
    cnt = lambda n: [int(((days[k] < np.datetime64(d, "D")) & (days[k] >= np.datetime64(d, "D") - n)).sum()) for k, d in zip(t[T], t.D)]
    t["g7"], t["g4"] = cnt(7), cnt(3)
    n = by.cumcount()
    t["net"] = (by.margin.cumsum() - t.margin) / (n + 8)  # margin a game so far, 8 games of 0
    t["wins"] = (by.WL.transform(lambda x: (x == "W").cumsum().shift(fill_value=0))) / n.clip(lower=1)
    pace = (by.POSS.cumsum() - t.POSS + 8 * t.POSS.mean()) / (n + 8)
    t["pace"] = pace / t.POSS.mean()
    o = t.set_index(["GAME_ID", T])[["net", "pace", "rest", "wins"]].rename(columns=lambda c: "opp_" + c)
    t = t.join(o, on=["GAME_ID", "opp"])
    t["exp_margin"] = t.net - t.opp_net + np.where(t.home, 2.3, -2.3)
    end = t.D.max() if t.D.max().month in (3, 4, 5) else pd.Timestamp(f"{t.D.min().year + 1}-04-11")  # this season isn't over
    t["left"] = (end - t.D).dt.days
    t["tgame"] = n
    return t


def windows(g, q, lt):
    """Sums over each player's games before q's D: last 1 / 3 / 5 / 10 games, 7 / 14 days. q: rows (key, D)."""
    g = g.sort_values(["key", "GAME_DATE"]).reset_index(drop=True)
    g["lt"] = lt.reindex(pd.MultiIndex.from_arrays([g.key, g.GAME_DATE])).fillna(0).to_numpy()
    g["MIN2"] = g.MIN.astype(float) ** 2
    g["top5"] = (g.groupby(["GAME_ID", T]).MIN.rank(ascending=False, method="first") <= 5).astype(float)
    cols = C + ["FG3A", "lt", "MIN2", "top5"]
    cs = np.vstack([np.zeros(len(cols)), np.cumsum(g[cols].to_numpy(float), 0)])
    code = {k: i for i, k in enumerate(pd.unique(g.key))}
    day = lambda d: (pd.to_datetime(d) - pd.Timestamp("2000-01-01")).dt.days.to_numpy()
    at = g.key.map(code).to_numpy() * 100000 + day(g.GAME_DATE)
    qk = q.key.map(code).fillna(-1).to_numpy().astype(np.int64)
    qc = qk * 100000 + day(q.D)
    hi = np.searchsorted(at, qc)
    lo0 = np.searchsorted(at, qk * 100000)
    out = {}
    for lab, lo in (("l1", np.maximum(hi - 1, lo0)), ("l3", np.maximum(hi - 3, lo0)), ("l5", np.maximum(hi - 5, lo0)), ("l10", np.maximum(hi - 10, lo0)),
                    ("d7", np.maximum(np.searchsorted(at, qc - 7), lo0)), ("d14", np.maximum(np.searchsorted(at, qc - 14), lo0))):
        n = (hi - lo).astype(float)
        S = cs[hi] - cs[lo]
        out[lab] = (n, dict(zip(cols, S.T)))
    return out


def why(r):
    """One class for a report's reason."""
    r = r.lower()
    return ("protocol" if "protocol" in r and "concussion" not in r else "illness" if "illness;" in r or r.endswith("illness") or "flu" in r.split() else
            "rest" if r.startswith("rest") else "injury" if r.startswith("injury") or "concussion" in r or "reconditioning" in r or "return to comp" in r else
            "gleague" if "g league" in r else "other" if r.strip(" -") else "unsaid")


@functools.lru_cache(None)
def listed():
    """{(key, game day): reason class} for every player the pre-game report had Out or Doubtful."""
    from bt_factors_build import reports
    return {(k, gd): why(v[1]) for (gd, t), m in reports()["pm"][0].items() for k, v in m.items() if v[0] in ("Out", "Doubtful")}


def reasons(x, g):
    """Why he missed the games before his current spell (rows with missed > 0 and under 10 games since): the commonest
    reason the report gave in them; 'coach' when he was on no report (healthy, not used)."""
    L = listed()
    td = {t: np.sort(v.unique()) for t, v in g.groupby(T).GAME_DATE}
    out = np.full(len(x), "", dtype=object)
    sel = np.flatnonzero((x.missed > 0) & (x.missed < 1000) & (x.done < 10))
    for i, k, t, D, m, dn in zip(sel, x.key.to_numpy()[sel], x.team.to_numpy()[sel], x.D.to_numpy()[sel], x.missed.to_numpy()[sel], x.done.to_numpy()[sel]):
        ds = td[t]
        j = np.searchsorted(ds, D) - dn
        w = [L.get((k, str(d)[:10]), "coach") for d in ds[max(j - m, 0):j]]
        out[i] = max(set(w), key=lambda c: (w.count(c), c)) if w else ""
    return out


@functools.lru_cache(None)
def weights():
    """One set of linear 9-cat weights (and the league FG% / FT% inside them): the mean over the training seasons' days."""
    return pd.concat([pd.read_pickle(f"W_{s}.pkl") for s in TRAIN])[R].mean()


def load(seasons=TRAIN + [TEST], top=400):
    """The table with every derived factor. P_*: the model's line for that game, A_*: the real one, M: played rows."""
    out = []
    for s in seasons:
        x = pd.read_pickle(f"tab_{s}.pkl")
        x = x[x["rank"] <= top].reset_index(drop=True)
        g = b.logs(s)
        full = pd.read_pickle(f"tab_{s}.pkl")
        lt = full[full.played == 1].set_index(["key", "D"]).lt_MIN
        tg = team_games(g).rename(columns={T: "team", "GAME_ID": "gid"}).drop(columns=["home", "opp", "D", "MATCHUP", "PTS", "POSS", "arena"])
        x = x.merge(tg, on=["gid", "team"], how="left", validate="m:1")
        w = x[[f"w_{c}" for c in C]].to_numpy(float)
        f = np.hstack([np.ones((len(x), 1)), x[[f"f_{c}" for c in R]].to_numpy(float)])
        ramp = x.ramp.to_numpy(float)[:, None]
        P = np.clip((w + x[[f"lk_{c}" for c in C]].to_numpy(float)) * ramp * f, 0, None)
        x[[f"P_{c}" for c in C]] = P
        # the same line with other news: box scores only, the evening before's report, who really sat, no lift; no ramp; no opponent
        alt = {"Pb": ("lb", ramp, f), "Pm": ("lm", ramp, f), "Pt": ("lt", ramp, f), "P0": (None, ramp, f), "Pr": ("lk", 1.0, f), "Po": ("lk", ramp, 1.0)}
        for lab, (l, r_, f_) in alt.items():
            z = w + (x[[f"{l}_{c}" for c in C]].to_numpy(float) if l else 0)
            x[[f"{lab}_{c}" for c in C]] = np.clip(z * r_ * f_, 0, None)
        x["P_MIN"] = x.P_MIN.clip(lower=3)
        win = windows(g, x, lt)
        x["whymiss"] = reasons(x, g)
        rate = w[:, 1:] / np.clip(w[:, :1], 1, None)
        W = weights().to_numpy()
        new = {}
        for lab, (n, S) in win.items():
            nn = np.maximum(n, 1)
            m = S["MIN"] / nn
            have = n > 0
            new[f"n_{lab}"] = n
            new[f"dm_{lab}"] = np.where(have, (S["MIN"] - S["lt"]) / nn - w[:, 0], 0)      # minutes over his line, lifts aside
            new[f"dmraw_{lab}"] = np.where(have, m - P[:, 0], 0)                         # plain: last games' minutes less tonight's line
            new[f"top5_{lab}"] = S["top5"] / nn
            mm = np.maximum(S["MIN"], 1)
            X = np.stack([S[c] for c in R], 1)
            k = np.minimum(mm / 48, 1)[:, None]  # a window of a few minutes says little about a rate
            new.update({f"rt_{lab}_{c}": v for c, v in zip(R, (np.where(have[:, None], X / mm[:, None] - rate, 0) * k * P[:, :1]).T)})
            new.update({f"fv_{lab}_{c}": v for c, v in zip(R, np.where(have[:, None], X / nn[:, None] - w[:, 1:], 0).T)})
            new[f"fval_{lab}"] = np.where(have, (X / nn[:, None] - w[:, 1:]) @ W, 0)
            ix = {c: i for i, c in enumerate(R)}
            pfg, pft = w[:, 1 + ix["FGM"]] / np.maximum(w[:, 1 + ix["FGA"]], .1), w[:, 1 + ix["FTM"]] / np.maximum(w[:, 1 + ix["FTA"]], .1)
            p3 = 0.36
            lfg, lft, l3 = (S["FGM"] - pfg * S["FGA"]) / nn, (S["FTM"] - pft * S["FTA"]) / nn, (S["FG3M"] - p3 * S["FG3A"]) / nn
            new.update({f"lk_{lab}_{c}": 0.0 * n for c in R})                             # shooting luck: makes over expected a game
            new.update({f"lk_{lab}_FGM": lfg, f"lk_{lab}_FTM": lft, f"lk_{lab}_FG3M": l3, f"lk_{lab}_PTS": 2 * lfg + lft + l3})
            at = (S["FGA"] / mm - rate[:, ix["FGA"]]) * k[:, 0] * P[:, 0] * have                  # shot attempts over his line at tonight's minutes
            af = (S["FTA"] / mm - rate[:, ix["FTA"]]) * k[:, 0] * P[:, 0] * have
            new.update({f"sh_{lab}_{c}": 0.0 * n for c in R})
            p3r = w[:, 1 + ix["FG3M"]] / np.maximum(w[:, 1 + ix["FGA"]], .1)
            new.update({f"sh_{lab}_FGA": at, f"sh_{lab}_FGM": at * pfg, f"sh_{lab}_FTA": af, f"sh_{lab}_FTM": af * pft,
                        f"sh_{lab}_FG3M": at * p3r, f"sh_{lab}_PTS": 2 * at * pfg + at * p3r + af * pft})
        n, S = win["l10"]
        new["sdmin"] = np.sqrt(np.maximum(S["MIN2"] / np.maximum(n, 1) - (S["MIN"] / np.maximum(n, 1)) ** 2, 0)) * (n >= 5)
        x = pd.concat([x, pd.DataFrame({k: np.asarray(v, "float32") for k, v in new.items()}, index=x.index)], axis=1)
        out.append(x.astype({c: "float32" for c in x.select_dtypes("float64").columns}))
    d = pd.concat(out, ignore_index=True)
    d["grp"] = np.where(d["rank"] <= 156, "reg", "fri")
    W = weights().to_numpy()
    for lab in ("P", "Pb", "Pm", "Pt", "P0", "Pr", "Po"):
        d[lab + "_V"] = d[[f"{lab}_{c}" for c in R]].to_numpy() @ W
    d["a_V"] = d[[f"a_{c}" for c in R]].to_numpy() @ W
    for h in ("h3", "h14"):
        for q in "pa":
            d[f"{h}{q}_V"] = d[[f"{h}{q}_{c}" for c in R]].to_numpy() @ W
    d["fresh"] = (d.missed == 0) | (d.done > 0)
    d["b2b"] = (d.rest == 1).astype(float)
    d["p_play"] = model.fresh_plays(d.avail.to_numpy(), 1, d.b2b.to_numpy() == 1)
    return d


def cats(A):
    """The 9 categories' parts of a RAW array: FG% and FT% as makes over the league rate inside weights()."""
    W, ix = weights(), {c: i for i, c in enumerate(R)}
    fg, ft = -W.FGA / W.FGM, -W.FTA / W.FTM
    return np.stack([A[:, ix["FGM"]] - fg * A[:, ix["FGA"]], A[:, ix["FTM"]] - ft * A[:, ix["FTA"]]] + [A[:, ix[c]] for c in model.COUNTING], 1)


def se2(x, *clusters):
    """Two-way clustered standard error of a mean (Cameron-Gelbach-Miller); one cluster: one-way."""
    x = np.asarray(x, float)
    n, e = len(x), x - x.mean()
    one = lambda c: (np.bincount(pd.factorize(c)[0], e) ** 2).sum() / n ** 2
    if len(clusters) == 1:
        return np.sqrt(one(clusters[0]))
    v1, v2 = one(clusters[0]), one(clusters[1])
    return np.sqrt(max(v1 + v2 - (e ** 2).sum() / n ** 2, v1, v2))


def ci(x, *cl):
    m, s = float(np.mean(x)), se2(x, *cl)
    return m, m - 1.96 * s, m + 1.96 * s
