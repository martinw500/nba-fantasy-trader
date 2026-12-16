"""Builds the player-game table for the factor study:  .venv/bin/python bt_factors_build.py [season ...]   (~10 min a season)
One row per (game day D, player of a team that plays on D, season rank <= 450): the model's This week line for that game
as of that morning, what he did, and the raw ingredients of every factor. Everything left of `a_` columns uses box
scores before D only, plus (stated in REPORT.md) who sits D's game. Mirrors League.__init__ / _ramp / _opp_f / _boost per game."""
import json
import sys
from concurrent.futures import ProcessPoolExecutor

import numpy as np
import pandas as pd

_argv, sys.argv = sys.argv, sys.argv[:1]  # backtest reads a season off the command line as it loads
import backtest as b
import model

sys.argv = _argv


def _offline(*a, **k):
    raise RuntimeError("offline")


model._json = _offline  # nothing goes out: espn(CUR) falls back on its saved copy
T, C, R = "TEAM_ABBREVIATION", ["MIN"] + model.RAW, model.RAW
H = 14
REPDAY = {}  # {game day: {(day, team): listing}}, the 5 PM reports (season_table())


def setup(season):
    b.use(season)
    g, base = b.logs(season), model.baseline(model.fetch(b.PREV), model.fetch(b.PREV2))
    if season == model.CUR:  # the first archived copy: preseason, never later than the day being predicted
        proj = json.loads((model.DATA / "projections_2026-10-27.json").read_text(encoding="utf-8"))
    else:
        proj = model.espn(season)
    ex = model.experts({}, proj, base, base.index.union(g.key.unique()))
    return g.sort_values(["GAME_DATE", "GAME_ID"]).reset_index(drop=True), base, ex, model.prior(base, ex)


def moves(g):
    """Every in-season team change: (key, old team, new team, old team's last game of his, his first for the new one)."""
    out = []
    for k, x in g.groupby("key"):
        t = x[T].to_numpy()
        for i in np.flatnonzero(t[1:] != t[:-1]):
            out.append((k, t[i], t[i + 1], x.GAME_DATE.iloc[i], x.GAME_DATE.iloc[i + 1]))
    return out


def reports():
    """The NBA's injury report as known on each game day: {"pm": ..., "am": ...}, each {(game day, team): {key: (status,
    reason)}}. pm: the 5 PM report of the day itself (for games tipping before it, the day before's); am: the day before's,
    which is also what is known that morning. A team that hadn't filed has no entry. min_played is never read."""
    d = pd.read_csv("data/nba_injury_reports.csv", dtype=str, usecols=["report_date", "game_date", "tip_et", "team", "player", "status", "reason", "season", "PLAYER_ID"])
    early = d.tip_et.str[:2].astype(int).isin([11, 12, 1, 2, 3, 4, 5])
    same = d.report_date == d.game_date
    names = pd.concat([model.gamelogs(s).drop_duplicates("PLAYER_ID")[["PLAYER_ID", "key"]] for s in sorted(d.season.unique())]).drop_duplicates("PLAYER_ID")
    ids = dict(zip(names.PLAYER_ID.astype(int), names.key))
    d["key"] = [ids.get(int(float(i)), model.norm(n)) if isinstance(i, str) else (model.norm(n) if isinstance(n, str) else "") for i, n in zip(d.PLAYER_ID, d.player)]
    out = {}
    for lab, ok in (("pm", (same & ~early) | (~same & early)), ("am", ~same)):
        x, o = d[ok], {}
        none = set(map(tuple, x[x.status == "NOT YET SUBMITTED"][["game_date", "team"]].to_numpy()))
        for gd, t, k, st, why in x[["game_date", "team", "key", "status", "reason"]].itertuples(index=False):
            if (gd, t) not in none:
                o.setdefault((gd, t), {})[k] = (st, why if isinstance(why, str) else "")
        # a team with nobody listed has no row at all: filed, empty, when another team of that day's report did file
        out[lab] = (o, none, set(x.game_date))
    return out


def listing(rep, when, day, t):
    """{key: (status, reason)} for team t's game on `day`, or None: it had not filed (or no report that day)."""
    o, none, days = rep[when]
    return None if (day, t) in none or day not in days else o.get((day, t), {})


SITS = {"Questionable": 1 - model.GAMEDAY["questionable"], "Doubtful": 1 - model.GAMEDAY["doubtful"], "Probable": 1 - model.GAMEDAY["probable"]}


def sum_lift(lift):
    return lift.groupby(level=["key", "set"]).sum()


def day_rows(g, base, ex, pre, trades, D, rng, rep, horizon=True):
    past, rest = g[g.GAME_DATE < D], g[g.GAME_DATE >= D]
    today = rest[rest.GAME_DATE == D]
    cur = model.recent(past, D)
    fast = model.ros(pre, cur)
    first = g.drop_duplicates("key").set_index("key")[T]
    team = past.drop_duplicates("key", keep="last").set_index("key")[T].combine_first(first)
    ds = str(D.date())
    playing = sorted(set(today[T]))
    L = {w: {t: listing(rep, w, ds, t) for t in playing} for w in ("pm", "am")}
    # who is in the league now (League.here): a game this season, or on a report for one of his team's last games or this one
    recent_days = [str((D - pd.Timedelta(days=i)).date()) for i in range(0, 8)]
    lst = {}
    for x in reversed(recent_days):  # newest last, so it wins
        for (gd, t), m in REPDAY.get(x, {}).items() if x != ds else ():
            lst.update({k: (t, *v) for k, v in m.items()})
    for t in playing:
        lst.update({k: (t, *v) for k, v in (L["pm"][t] or {}).items()})
    for k, (t, st, why) in lst.items():
        if k not in cur.index and k in fast.index:
            team[k] = t
    team.update(today.set_index("key")[T])  # a trade is known by the day he plays for the new team
    here = fast.index[fast.index.isin(cur.index) | fast.index.isin(list(lst))]
    regs = here[fast.loc[here, "MIN"] >= model.REGULAR]
    pool = fast[fast.index.isin(cur.index) | fast.index.isin(regs)]
    adj = model.onoff(past, team, pool, regs, D)
    h = model.had(past, team, pool, regs, D, adj).reindex(cur.index).dropna()
    week = model.ros(pre, model.net(cur, h))
    sea = model.ros(pre, model.net(cur, h, model.NET_SEASON), k_min=model.MIN_SHRINK_SEASON).reindex(here).dropna(subset=["MIN"])
    v = model.zscores(sea, 156).sum(axis=1)
    rank = v.rank(ascending=False, method="first")
    W = b.lin_w(sea, 156)

    tdates = {t: list(x) for t, x in g.drop_duplicates([T, "GAME_DATE"]).groupby(T).GAME_DATE}
    before = {t: [d for d in ds if d < D] for t, ds in tdates.items()}
    seen = {k: set(x) for k, x in past.groupby("key").GAME_DATE}
    on = set(today.key)
    plays_today = set(today[T])

    def spell(k):
        """(team games missed before his current spell, games since his return): (m > 0, 0) = his next game is his first back."""
        ds, s = before.get(team.get(k), []), seen.get(k, set())
        if not s:
            return (10 ** 6, 0) if len(ds) else (0, 0)
        last = max(s)
        m = sum(d > last for d in ds)
        if m:
            return m, 0
        done = next((i for i, d in enumerate(reversed(ds)) if d not in s), len(ds))
        n = len(ds) - done
        return n - max((i for i, d in enumerate(ds[:n]) if d in s), default=-1) - 1, done

    # out that night among 10+ minute players of teams playing today: sat today; known = he sat his team's last game too
    mins = fast.MIN
    rot = [k for k in here if mins[k] >= 10 and team.get(k) in plays_today]
    sp = {k: spell(k) for k in rot}
    active = past.drop_duplicates("key", keep="last").set_index("key").GAME_DATE
    sit = [k for k in rot if k not in on]
    box = [k for k in sit if sp[k][1] == 0 and sp[k][0] > 0]  # the box-score guess: sat his team's last game, sits again
    stat = lambda w, k: ((L[w].get(team[k]) or {}).get(k) or ("", ""))[0]
    filed = {w: {t for t in playing if L[w][t] is not None} for w in L}
    known = [k for k in rot if (stat("pm", k) == "Out" if team[k] in filed["pm"] else k in set(box))]
    maybe = {k: SITS[stat("pm", k)] for k in rot if stat("pm", k) in SITS}
    known_am = [k for k in rot if (stat("am", k) == "Out" if team[k] in filed["am"] else k in set(box))]
    maybe_am = {k: SITS[stat("am", k)] for k in rot if stat("am", k) in SITS}
    regset, rset = set(regs), lambda ks: [k for k in ks if k in regset]

    def per_team(ks):
        d = {}
        for k in ks:
            d.setdefault(team[k], []).append(k)
        return d

    expert, rookies = ex.index, ex.index.difference(base.index)
    price = lambda l: model.priced_in(l, cur.index, cur.GP, expert, rookies)

    def lift_for(ks, may=None):
        """Each teammate's lift with exactly ks out, rows (key, by); may: {who may sit: his chance to}, as League does
        for one listed for the game (his lift with ks out too, times the chance)."""
        sets = [frozenset(x) for x in per_team(ks).values()]
        l = [price(model.lifts(pool, team, sets, adj)).droplevel("set")] if sets else []
        if may:
            js = list(may)
            x = price(model.lifts(pool, team, [frozenset([j] + [k for k in ks if team[k] == team[j]]) for j in js], adj))
            x = x[x.index.get_level_values("by") == np.array(js, dtype=object)[x.index.get_level_values("set").to_numpy(int)]] if len(x) else x
            l.append(x.mul(x.index.get_level_values("by").map(may).to_numpy(float), axis=0).droplevel("set") if len(x) else x.droplevel("set"))
        l = [x for x in l if len(x)]
        return pd.concat(l) if l else None

    ids = [k for k in here if team.get(k) in plays_today and rank.get(k, 999) <= 450]
    X = pd.DataFrame(index=pd.Index(ids, name="key"))
    tm = X.index.map(team)
    ginfo = today.drop_duplicates(T).set_index(T)
    X["team"], X["opp"] = tm, tm.map(ginfo.MATCHUP.str[-3:])
    X["home"], X["gid"] = tm.map(ginfo.MATCHUP.str.contains("vs.", regex=False)).astype(int), tm.map(ginfo.GAME_ID)
    X["rank"], X["v"] = rank[ids], v[ids]
    X["gp"], X["tgp"] = cur.GP.reindex(ids).fillna(0), tm.map(lambda t: len(before.get(t, ())))
    X["age"], X["gp_best"], X["rookie"], X["exp"] = base.AGE.reindex(ids), base.GP.reindex(ids), X.index.isin(rookies) | ~X.index.isin(base.index), X.index.isin(expert)
    X["base_min"], X["prior_min"] = base.MIN.reindex(ids), pre.MIN.reindex(ids)
    X["newteam"] = (base[T].reindex(ids).notna() & (base[T].reindex(ids).to_numpy() != np.array(tm))).astype(int)
    mine = past[past.key.isin(ids)]
    X["gp_team"] = (mine.assign(s=mine[T] == mine.key.map(team)).groupby("key").s.sum()).reindex(ids).fillna(0)
    s2 = [sp[k] if k in sp else spell(k) for k in ids]
    X["missed"], X["done"] = [x[0] for x in s2], [x[1] for x in s2]
    X["last_gap"] = (D - active.reindex(ids)).dt.days
    av = model.availability(base.GP.reindex(ids), X.gp, X.tgp.astype(float))
    X["avail"] = av
    X["played"] = X.index.isin(on).astype(int)

    wk = week.reindex(ids)
    X[[f"w_{c}" for c in C]] = wk[C].to_numpy()

    def ramp(k, j):
        m, done = s2d[k]
        if mins.get(k, 0) < 15 and wk.MIN.get(k, 0) < 15 or not m:
            return 1.0
        if wk.MIN[k] < 15:
            return 1.0
        f = next(f for mx, f in model.RAMP if m <= mx)
        return f[done + j] if done + j < len(f) else 1.0
    s2d = dict(zip(ids, s2))
    X["ramp"] = [ramp(k, 0) for k in ids]
    fac, one = model.opp_factors(past), np.ones(len(R))
    X[[f"f_{c}" for c in R]] = np.stack([fac.get(o, one) for o in X.opp])

    own = [((L["pm"].get(t) or {}).get(k) or ("", "")) for k, t in zip(ids, tm)]
    X["st"], X["why"] = [x[0] for x in own], [x[1] for x in own]
    X["st_am"] = [((L["am"].get(t) or {}).get(k) or ("", ""))[0] for k, t in zip(ids, tm)]
    X["filed_pm"], X["filed_am"] = tm.isin(list(filed["pm"])), tm.isin(list(filed["am"]))

    def put(name, ks, full=False, may=None):
        l = lift_for(ks, may)
        if l is None or not len(l):
            X[[f"{name}_{c}" for c in (C if full else ["MIN"])]] = 0.0
            return None
        s = l.groupby(level="key").sum().reindex(ids).fillna(0)
        X[[f"{name}_{c}" for c in (C if full else ["MIN"])]] = s[C if full else ["MIN"]].to_numpy()
        return l
    rmay = lambda m: {k: p for k, p in m.items() if k in regset}
    lk = put("lk", rset(known), True, rmay(maybe))  # THE line: the 5 PM report's Out, and its maybes at their chance
    put("lm", rset(known_am), True, rmay(maybe_am))  # the report of the evening before
    put("lb", rset(box), True)             # box scores only: who sat the last game and sits again (no report)
    put("lt", rset(sit), True)             # with everyone who really sat (known at tip-off)
    # the known lift by how long each sitter has been out and how many games the player has had without him
    for lab in ("a1", "a3", "a10", "a11", "n0", "n3", "n10", "n11"):
        X["lk_" + lab] = 0.0
    if lk is not None and len(lk):
        x = lk.MIN.reset_index()
        x = x[x.key.isin(X.index)]
        m = x.by.map(lambda j: min(sp[j][0], 999))
        wo = []
        for k, j in zip(x.key, x.by):  # his games for this team while j was in the league and sat them
            s = seen.get(k, set())
            js = seen.get(j, set())
            tds = before.get(team[j], [])
            lo = min(js) if js else pd.Timestamp.min
            wo.append(sum(d in s and d not in js and d >= lo for d in tds))
        wo = np.array(wo)
        for lab, ok in (("a1", m == 1), ("a3", (m > 1) & (m <= 3)), ("a10", (m > 3) & (m <= 10)), ("a11", m > 10),
                        ("n0", wo <= 1), ("n3", (wo > 1) & (wo <= 3)), ("n10", (wo > 3) & (wo <= 10)), ("n11", wo > 10)):
            X["lk_" + lab] = x[np.asarray(ok)].groupby("key").MIN.sum().reindex(ids).fillna(0).to_numpy()
    # regulars back from 3+ missed team games, in their 1st / 2nd / 3rd-5th game: what k would get if he still sat
    sure = lambda k: stat("pm", k) not in ("Out", "Doubtful", "Questionable") if team[k] in filed["pm"] else k in on
    backs = {k: sp[k] for k in rset(rot) if sure(k) and sp[k][0] >= 3 and sp[k][1] <= 4}
    for lab, ok in (("bk1", lambda d: d == 0), ("bk2", lambda d: d == 1), ("bk5", lambda d: 2 <= d <= 4)):
        put(lab, [k for k, x in backs.items() if ok(x[1])])
    # 10-25 minute teammates out (known): lifts() with the regular bar at 10
    minor = [k for k in known if k not in regset and k in active.index and (D - active[k]).days <= 45]
    old = b.knobs(REGULAR=10, FULL=10)
    ms = per_team(known)
    sets = [frozenset(x) for t, x in ms.items() if any(k in minor for k in x)]
    l = price(model.lifts(pool, team, sets, None)).droplevel("set") if sets else None
    b.knobs(**old)
    X["minor_MIN"] = 0.0 if l is None or not len(l) else l[l.index.get_level_values("by").isin(minor)].MIN.groupby(level="key").sum().reindex(ids).fillna(0).to_numpy()
    # a regular who left for another team (ghost lift on the old team) or arrived (what he'd hand back) in the last 15 team games
    for lab, side in (("gone", 1), ("arr", 2)):
        X[lab + "_MIN"], X[lab + "_n"] = 0.0, 99
        for k, a, n_, last, deb in trades:
            t = a if side == 1 else n_
            if (deb > D if side == 2 else last >= D) or t not in plays_today or k not in fast.index or not mins.get(k, 0) >= model.REGULAR:
                continue
            n = sum((last < d) if side == 1 else (d >= deb) for d in before[t])
            if n > 15 or (side == 1 and n < 1):  # known once he has missed a game for them
                continue
            tt = {**{i: team[i] for i in X.index[X.team == t]}, k: t}
            l = model.lifts(pool[pool.index.isin(list(tt))], pd.Series(tt), [frozenset([k])], None)
            if len(l):
                s = l.droplevel(["by", "set"]).MIN.reindex(ids).fillna(0).to_numpy()
                X[lab + "_MIN"] += s
                X.loc[s > 0, lab + "_n"] = np.minimum(X.loc[s > 0, lab + "_n"], n)
    # the opponent's own injured regulars (known): their share of its lines
    tot = fast.loc[rot].groupby(fast.loc[rot].index.map(team))[C].sum()
    kr = rset(known)
    o = fast.loc[kr].groupby(fast.loc[kr].index.map(team))[C].sum().reindex(tot.index).fillna(0) / tot if kr else tot * 0
    for c in ("MIN", "REB", "BLK", "STL", "PTS"):
        X["oo_" + c] = X.opp.map(o[c]).fillna(0)
    kt = rset(sit)
    o = fast.loc[kt].groupby(fast.loc[kt].index.map(team))[C].sum().reindex(tot.index).fillna(0) / tot if kt else tot * 0
    X["oot_MIN"] = X.opp.map(o.MIN).fillna(0)
    # what he did
    a = today.set_index("key")
    cols = C + ["FG3A", "OREB", "PLUS_MINUS", "PF"]
    X[[f"a_{c}" for c in cols]] = a[cols].reindex(ids).to_numpy(float)
    # the next 3 games he plays and those of the next 14 days: the model's lines as of this morning, against his real ones
    if horizon:
        nxt = {k: d for k, d in rest[rest.GAME_DATE > D].drop_duplicates("key").set_index("key").GAME_DATE.items()}
        out = b.guess({k: nxt.get(k, pd.Timestamp.max) for k in rset(known)}, D, rng)
        out = {k: max(r, D + pd.Timedelta(days=1)) for k, r in out.items()}
        out = {k: r for k, r in out.items() if r > D}
        spans = model.stretches(out, team, D)
        lift = sum_lift(price(model.lifts(pool, team, [s for _, _, s in spans], adj))) if spans else None
        by_team = {}
        for i, (x, y, s) in enumerate(spans):
            by_team.setdefault(team[next(iter(s))], []).append((x, y, i))
        fut = rest[(rest.GAME_DATE < D + pd.Timedelta(days=H)) & rest.key.isin(X.index[X.played == 1])]
        fut = fut.assign(j=fut.groupby("key").cumcount())
        sid = [next((i for x, y, i in by_team.get(team[k], ()) if x <= d < y), -1) for k, d in zip(fut.key, fut.GAME_DATE)]
        P = wk.loc[fut.key, C].to_numpy(float)
        if lift is not None and len(lift):
            P = P + lift.reindex(pd.MultiIndex.from_arrays([fut.key, sid]))[C].fillna(0).to_numpy()
        P = P * np.array([ramp(k, j) for k, j in zip(fut.key, fut.j)])[:, None]
        P[:, 1:] *= np.stack([fac.get(m[-3:], one) for m in fut.MATCHUP])
        A = fut[C].to_numpy(float)
        dt = pd.DataFrame(np.hstack([P, A]), index=fut.key, columns=[f"p_{c}" for c in C] + [f"a_{c}" for c in C])
        for lab, sel in (("h3", (fut.j < 3).to_numpy()), ("h14", np.ones(len(fut), bool))):
            q = dt[sel].groupby(level=0)
            X[[f"{lab}{c}" for c in dt.columns]] = q.mean().reindex(ids).to_numpy()
            X[lab + "n"] = q.size().reindex(ids).fillna(0).to_numpy()
    f32 = X.select_dtypes("float64").columns
    X = X.astype({c: "float32" for c in f32})
    return X.reset_index().assign(D=D), W


def season_table(args):
    season, part, parts = args
    g, base, ex, pre = setup(season)
    rep = reports()
    for (gd, t), m in rep["pm"][0].items():
        REPDAY.setdefault(gd, {})[gd, t] = m
    days = np.sort(g.GAME_DATE.unique())
    days = [pd.Timestamp(d) for d in days if d >= g.GAME_DATE.min() + pd.Timedelta(days=4)]
    tr, rows, Ws = moves(g), [], {}
    for i, D in enumerate(days):
        if i % parts == part:
            x, W = day_rows(g, base, ex, pre, tr, D, np.random.default_rng((int(season[:4]), i)), rep)
            rows.append(x)
            Ws[D] = W
            if i % 20 == part:
                print(season, i, len(days), flush=True)
    return pd.concat(rows, ignore_index=True).assign(season=season), pd.DataFrame(Ws).T.assign(season=season)


if __name__ == "__main__":
    seasons = sys.argv[1:] or ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
    for s in seasons:
        with ProcessPoolExecutor(2) as ex_:
            r = list(ex_.map(season_table, [(s, 0, 2), (s, 1, 2)]))
        d = pd.concat([x for x, _ in r], ignore_index=True).sort_values(["D", "key"], ignore_index=True)
        d.to_pickle(f"tab_{s}.pkl")
        pd.concat([w for _, w in r]).to_pickle(f"W_{s}.pkl")
        print(s, d.shape, flush=True)
