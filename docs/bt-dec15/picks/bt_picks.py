"""bt_picks.py: is This week's first pick really the best add?  Builds the REAL model.League on past days.

For random days D of past seasons (and 2026-27) it makes a 12-team league, hands model.League exactly what the app would
have had that morning (box scores before D, ESPN-like return dates, the NBA schedule, the matchup's totals so far) and
times every free agent with League's own _timed(), as this_week() does for its streams. Then the real box scores say what
each add really gave.

python bt_picks.py build [season ...]   -> rows_<season>.pkl (a row per team-week-day and free agent)
python bt_picks.py check                -> the mirror check (our list against this_week()'s streams) and planted errors
"""
import functools
import itertools
import json
import pickle
import sys
import time
import zlib
from pathlib import Path

import numpy as np
import pandas as pd

ARGV, sys.argv = sys.argv, sys.argv[:1]
import backtest as bt
import model

# nothing leaves this machine: caches are read as they are, never refreshed
model._cached = lambda cache, hours, get, force=False: json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
model._json = lambda *a, **k: (_ for _ in ()).throw(RuntimeError("no network"))

T, RAW, CATS = "TEAM_ABBREVIATION", model.RAW, model.CATS
PAST = ("2021-22", "2022-23", "2023-24", "2024-25", "2025-26")
NOW = "2026-27"
SET = json.loads((model.DATA / "league.json").read_text())["settings"]
iso = lambda d: pd.Timestamp(d).date().isoformat()
day = lambda d, n: pd.Timestamp(d) + pd.Timedelta(days=n)


class Season:
    def __init__(self, season):
        bt.use(season)
        self.name = season
        self.g = g = bt.logs(season)
        self.base = model.baseline(model.fetch(bt.PREV), model.fetch(bt.PREV2))
        self.espn = model.espn(season)
        ex = model.experts({}, self.espn, self.base, self.base.index.union(g.key.unique()))
        self.pre = model.prior(self.base, ex)
        self.keys = sorted(set(self.base.index) | set(g.key))
        self.first_team = g.sort_values("GAME_DATE").groupby("key")[T].first()
        self.week1 = bt.monday(g, 0)
        if season == NOW:
            self.sched, self.opps = model.schedule(), model.opponents()
        else:
            x = g.drop_duplicates([T, "GAME_ID"])
            self.sched = {t: sorted(iso(d) for d in y.GAME_DATE.unique()) for t, y in x.groupby(T)}
            self.opps = {t: {iso(d): m[-3:] for d, m in zip(y.GAME_DATE, y.MATCHUP)} for t, y in x.groupby(T)}
        self.pos = dict(zip(self.keys, bt.positions(self.keys, g)))
        self.last_day = g.GAME_DATE.max()


def pos_text(m):
    return ",".join(p for i, p in enumerate(model.POS) if m >> i & 1)


FEED = "report"  # past seasons' injuries: "report" = the NBA's official report on the decision day; "guess" = backtest.py's
SIM_LATE = 0.88  # how late a past season's made-up return dates run: at 0.88 players Out until a date play their 1st / 2nd /
# 3rd game from it 32-36 / 45-48 / 50-51% of the time, this season's real ESPN dates 30 / 44 / 51% (t3.py; League's own rule is
# RETURN_LATE 0.62, which says about 30 / 48 / 60%)
EARLY = {"11", "12", "01", "02", "03", "04"}  # tip-off hours before the 5 to 5:30 PM report (it has no AM / PM)


@functools.lru_cache(8)
def reports(season):
    """{report day: {game day: {key: status}}}, {report day: {game day: teams that had filed}}. An early game's row is the
    day before's: the same day's report came out after tip-off. G League rows are left out, as ESPN's feed has them."""
    d = pd.read_csv(model.DATA / "nba_injury_reports.csv", dtype=str, usecols=["report_date", "game_date", "tip_et", "matchup", "team", "player", "status", "reason", "season"])
    d = d[d.season == season]
    rows, filed = {}, {}
    for r in d.itertuples(index=False):
        if r.report_date == r.game_date and (r.tip_et[:2] in EARLY or r.tip_et == "05:00"):
            continue
        if r.status == "NOT YET SUBMITTED":
            filed.setdefault((r.report_date, r.game_date), {})[r.team] = False
            continue
        for t in r.matchup.split("@"):
            filed.setdefault((r.report_date, r.game_date), {}).setdefault(t, True)
        if isinstance(r.player, str) and not str(r.reason).startswith("G League"):
            rows.setdefault((r.report_date, r.game_date), {})[model.norm(r.player)] = r.status
    return rows, filed


def report_feed(S, D, past, team, rng):
    """ESPN-style entries from the official report at about 5 PM on D (the day before's for a game already under way by
    then): Out tonight or tomorrow = O, Questionable / Probable / Doubtful = listed for that game; a player whose team
    isn't on it keeps the Out he had for the team's last game while he hasn't played since. Return dates aren't in the
    report: an Out player's is his real one made as late as ESPN's run (SIM_LATE), never before the first game he
    isn't ruled out of."""
    rows, filed = reports(S.name)
    d0, d1, dy = iso(D), iso(day(D, 1)), iso(day(D, -1))
    now = [(d0, rows.get((d0, d0), {}), filed.get((d0, d0), {})), (d0, rows.get((dy, d0), {}), filed.get((dy, d0), {})),
           (d1, rows.get((d0, d1), {}), filed.get((d0, d1), {}))]
    say, known = {}, {}  # {key: [(game day, status)]}, {(team, game day)} the report covers
    for gd, r, f in now:
        for k, s in r.items():
            if (k, gd) not in known:
                known[k, gd] = s
                say.setdefault(k, []).append((gd, s))
        for t, ok in f.items():
            if ok:
                known[t, gd] = True
    last, seen = past.groupby(T).GAME_DATE.max(), set(zip(past.key, past.GAME_DATE))
    covered = lambda t: any((t, gd) in known for gd in (d0, d1))
    for t, ld in last.items():  # not on tonight's or tomorrow's report: the last one he was Out on, his team's last game
        if not covered(t):
            for k, s in rows.get((iso(ld), iso(ld)), rows.get((iso(day(ld, -1)), iso(ld)), {})).items():
                if s == "Out" and team.get(k) == t and (k, ld) not in seen and k not in say:
                    say[k] = [(iso(ld), "Out")]
    back = S.g[S.g.GAME_DATE >= D].groupby("key").GAME_DATE.min()
    out = {}
    for k, xs in say.items():
        if k not in S.name_of or k not in team.index:
            continue
        t, off = team[k], [gd for gd, s in xs if s == "Out"]
        e = {"date": d0 + "T12:00Z", "team": t}
        if off:
            r = back.get(k)
            if r is None or pd.isna(r):
                ret = f"{int(S.name[:4]) + 1}-10-01"
            else:
                ds = [d for d in S.sched.get(t, ()) if max(d0, model.shift(max(off))) <= d <= iso(r)] or [iso(r)]
                ret = ds[max(len(ds) - int(rng.geometric(1 - SIM_LATE)), 0)]
            out[S.name_of[k]] = {**e, "status": "O", "return": ret, "note": "out"}
        else:
            hit = next(((gd, s) for gd, s in xs if s in ("Questionable", "Doubtful", "Probable")), None)
            if hit:
                wd = pd.Timestamp(hit[0]).day_name()
                out[S.name_of[k]] = {**e, "status": "DTD", "return": hit[0], "note": f"is listed as {hit[1].lower()} for {wd}'s game"}
    return out


def feed(S, D, past, line, team, rng):
    """The injury feed that morning. 2026-27: ESPN's own archived one (notes dated before D's first tips, else the day
    before's). Past seasons: everyone with a 10+ minute line who sat his team's last game is Out, with a date that runs
    late the way ESPN's do: he's really back L of his team's games after it, P(L >= j) = RETURN_LATE^j."""
    g = S.g
    if S.name == NOW:
        f = lambda d: model.DATA / f"injuries_{iso(d)}.json"
        a, b = ({} if not p.exists() else json.loads(p.read_text()) for p in (f(D), f(day(D, -1))))
        cut = iso(D) + "T22:00"
        return {n: (i if (i.get("date") or "") < cut else b[n]) for n, i in a.items() if (i.get("date") or "") < cut or n in b} if a else b
    if FEED != "guess":  # "fake": box scores drawn from the model's own beliefs, on the same report
        return report_feed(S, D, past, team, rng)
    last, seen = past.groupby(T).GAME_DATE.max(), set(zip(past.key, past.GAME_DATE))
    back = g[g.GAME_DATE >= D].groupby("key").GAME_DATE.min()
    out = {}
    for k in line.index[line.MIN >= 10]:
        t = team.get(k)
        if t not in last or (k, last[t]) in seen or k not in S.first_team.index:
            continue
        r = back.get(k)
        if r is None or pd.isna(r):
            ret = f"{int(S.name[:4]) + 1}-10-01"
        else:
            ds = [d for d in S.sched.get(t, ()) if iso(D) <= d <= iso(r)] or [iso(r)]
            late = int(rng.geometric(1 - SIM_LATE)) - 1
            ret = ds[max(len(ds) - 1 - late, 0)]
        out[S.name_of[k]] = {"status": "O", "return": ret, "date": iso(day(D, -1)) + "T12:00Z", "team": t, "note": "out"}
    return out


def league(S, D, build, seed):
    """-> (model.League as of the morning of D, {team: its totals so far this matchup week})."""
    g = S.g
    past = g[g.GAME_DATE < D]
    S.name_of = {**S.base.PLAYER_NAME.to_dict(), **g.drop_duplicates("key").set_index("key").PLAYER_NAME.to_dict()}
    last_row = past.sort_values("GAME_DATE").groupby("key")
    cur = bt.per_game(past)
    cur[T] = last_row[T].last()
    if "AGE" in S.base:
        cur["AGE"] = np.nan
    team = last_row[T].last().combine_first(S.first_team)
    line = model.ros(S.pre, model.recent(past, D))
    rng = np.random.default_rng(zlib.crc32(f"{S.name}{iso(D)}{build}{seed}".encode()))
    inj = feed(S, D, past, line, team, rng)
    hurt = {model.norm(n) for n, i in inj.items() if i.get("status") in ("O", "SUSP")}
    been = set(past.key)
    here = [k for k in line.index if k in team.index and k in been and line.MIN[k] >= 10]
    L = line.loc[here]
    val = model.zscores(L, bt.TEAMS * bt.ROSTER).sum(axis=1)
    ok = [k for k in here if k not in hurt]
    if build == "now":  # drafted on today's line: rosters as managers would hold them now
        R = bt.draft(L.loc[ok], seed)
    else:  # "pre": stream mode's preseason draft; anyone out today (or gone) replaced by the best left
        l0 = model.ros(S.pre, model.recent(g[g.week < 0], S.week1)).reindex(S.keys)
        R = [[k for k in t if k in set(ok)] for t in bt.draft(l0, seed)]
        left = [k for k in val[ok].sort_values(ascending=False).index if k not in {x for t in R for x in t}]
        for i in np.argsort([len(t) for t in R]):
            while len(R[i]) < bt.ROSTER:
                R[i].append(left.pop(0))
    owned = {k for t in R for k in t}
    top = set(val.nlargest(bt.TEAMS * bt.ROSTER).index) if build == "pre" else set()  # stream mode's rule
    fa = [k for k in here if k not in owned and k not in top]
    P = lambda k: {"name": S.name_of[k], "nba": team[k], "pos": pos_text(S.pos[k]), "status": "", "slot": "", "il": False}
    names = [f"T{i}" for i in range(bt.TEAMS)]
    mon = day(D, -D.weekday())
    w = (mon - S.week1).days // 7
    weeks = [{"week": i + 1, "start": iso(day(S.week1, 7 * i)), "end": iso(day(S.week1, 7 * i + 6)),
              "matchups": [[names[a], names[b]] for a, b in bt.round_robin()[i % (bt.TEAMS - 1)]]} for i in range(23)]
    pairs = [[names[a], names[b]] for a, b in bt.round_robin()[w % (bt.TEAMS - 1)]]
    snap = {"name": "sim", "me": names[0], "settings": {**SET, "il": 3}, "source": "sim",
            "teams": {n: [P(k) for k in t] for n, t in zip(names, R)}, "free_agents": [P(k) for k in fa],
            "schedule": weeks, "transactions": [], "adds": {n: 0 for n in names},
            "matchup": {"opponent": pairs[0][1], "week_start": iso(mon), "week_end": iso(day(mon, 6)), "from": iso(D)}}
    fp = None
    if S.name == NOW:
        fs = sorted(p for p in model.DATA.glob("fp_ros_2026-*.json") if p.stem[-10:] < iso(D))
        fp = json.loads(fs[-1].read_text()).get("players") if fs else None
    lg = model.League(snap, base=S.base, cur=cur, sched=S.sched, opps=S.opps, inj=inj, today=D.date(), logs=past,
                      proj=S.espn, fpros=fp)
    return lg, pairs, names


def actual(S, lg, D):
    """Real box scores of D's matchup week, rows as lg._ix: Y (7, n, RAW), MIN (7, n), played (7, n)."""
    mon = day(D, -D.weekday())
    wk = S.g[(S.g.GAME_DATE >= mon) & (S.g.GAME_DATE < day(mon, 7)) & S.g.key.isin(lg._ix)]
    n = len(lg._ix)
    Y, M, on = np.zeros((7, n, len(RAW))), np.zeros((7, n)), np.zeros((7, n), bool)
    e, i = (wk.GAME_DATE - mon).dt.days.to_numpy(), wk.key.map(lg._ix).to_numpy()
    Y[e, i], M[e, i], on[e, i] = wk[RAW].to_numpy(float), wk.MIN.to_numpy(float), True
    return Y, M, on


def moves_of(lg, mine, st0, ends, fas, drops):
    """Every (add, drop, day) _timed() weighs for each free agent: his games left, and the day after the drop's last."""
    out, end = [], lg.week_end
    for a in fas:
        own = set(lg.game_days(a, end))
        for d in drops:
            g = lg.game_days(d, min(end, ends.get(d, "9999")), st0.get(d))
            x = model.shift(g[-1]) if g else None
            days = sorted(own | ({x} if x and lg.today <= x <= end else set())) or [lg.today]
            out += [(a, d, s) for s in days]
    return out


def week_vecs(lg, mine, mv):
    """week_vec() of the roster after each move, each distinct day's lineup worked out once: the days before the move are
    the roster's as it is, the days from it have the add in for the drop. The same numbers (check() compares them), ~6x
    faster. No IL returns, claims or games under way here, so every player's days are game_days()."""
    end, val, days = lg.week_end, lg._value, model.span(lg.today, lg.week_end)
    gd = {k: set(lg.game_days(k, end)) for k in {*mine, *(a for a, _, _ in mv)}}
    order, memo, part, gm, pw, ix = sorted(mine, key=val.get, reverse=True), {}, {}, lg._gm, lg._pw, lg._ix

    def day_vec(e, ks):
        if (v := memo.get((e, ks))) is None:
            w = lg._subs(list(ks), [lg._plays(k, e) for k in ks])
            v = memo[e, ks] = sum((x * gm.get((k, e), 1.0) * pw[ix[k]] for k, x in zip(ks, w) if x), np.zeros(len(RAW)))
        return v
    base = {e: day_vec(e, tuple(k for k in order if e in gd[k])) for e in days}

    def after(a, d, e):
        if (a, d, e) not in part:
            ks = [k for k in order if k != d and e in gd[k]]
            if e in gd[a]:
                ks = sorted([*ks, a], key=val.get, reverse=True)
            part[a, d, e] = day_vec(e, tuple(ks))
        return part[a, d, e]
    return np.array([sum((base[e] if e < s else after(a, d, e) for e in days), np.zeros(len(RAW))) for a, d, s in mv])


def scored(lg, mine, st0, ends, mv, odds, p0):
    """Each move's category odds, gain in share of categories (points, the app's `gain`) and in matchup win %."""
    assert not st0 and not ends
    V = week_vecs(lg, mine, mv)
    P = odds(V)
    return V, P, 100 * (P.mean(-1) - p0.mean()), 100 * (model.match_prob(P, CATS, model.WEEK_LOAD)
                                                        - float(model.match_prob(p0, CATS, model.WEEK_LOAD)))


class Truth:
    """What really happened: the real box scores through the lineup rule (best by per-game value among who really
    played, each in a slot that fits him), for any swap. rb: the same category-odds maths with the pickup's and the
    drop's REAL lines banked and everyone else still at their expected lines (so one pick isn't scored on other
    players' luck); cats / won: the plain result."""

    def __init__(self, S, lg, D, me, opp, Y, on, pos, zv):
        self.lg, self.Y, self.on, self.pos, self.zv, self.o0 = lg, Y, on, pos, zv, D.weekday()
        self.memo = {}
        ix = lg._ix
        tot = lambda t, a, b: sum((Y[e][self.starters([ix[k] for k in lg.rosters[t]], e)].sum(0) for e in range(a, b)), np.zeros(len(RAW)))
        self.A0, self.B0 = tot(me, 0, self.o0), tot(opp, 0, self.o0)
        self.A, self.B = self.A0 + tot(me, self.o0, 7), self.B0 + tot(opp, self.o0, 7)
        self.ros = [ix[k] for k in lg.rosters[me]]
        self.c0 = model.outcome(self.A, self.B)
        self.m0 = self.win(self.c0)

    win = staticmethod(lambda o: (o.sum(-1) > 4.5) + 0.5 * (o.sum(-1) == 4.5))

    def starters(self, R, e):
        G = sorted((k for k in R if self.on[e, k]), key=lambda k: -self.zv[k])
        return list(bt.lineup_of(G, self.pos, self.memo).values())

    def swap(self, y, X, s, zv=None):
        """(each x's change in real team totals from swapping y for him from day s on, starts gained, x's own started
        games, y's removal alone)."""
        zv = self.zv if zv is None else zv
        X = np.asarray(X, int)
        dE, dg, rem, st = np.zeros((len(X), len(RAW))), np.zeros(len(X)), np.zeros(len(RAW)), np.zeros(len(X))
        for e in range(s, 7):
            G = sorted((k for k in self.ros if self.on[e, k]), key=lambda k: -zv[k])
            a, b = bt.stream_delta(G, y, X, self.on[e, X], zv, self.Y[e], self.on[e].astype(float), self.pos, self.memo if zv is self.zv else None)
            r, rb = bt.stream_delta(G, y, X[:1], np.array([False]), zv, self.Y[e], self.on[e].astype(float), self.pos, self.memo if zv is self.zv else None)
            dE, dg, rem = dE + a, dg + b, rem + r[0]
            st += np.any(a != r[0], 1) | (self.on[e, X] & (b > rb[0]))
        return dE, dg, st, rem


def play_out(S, lg, D, tr, mine, st0, ends, restB, rows, W, zv=None):
    """rows: [(add key, drop key, ISO day)] -> dict of arrays: what each really gave."""
    ix, out = lg._ix, {}
    n = len(rows)
    R = {c: np.full(n, np.nan) for c in ("rb", "rbm", "cats", "won", "prod", "net", "starts", "drop_prod")}
    df = {}
    for i, (a, d, s) in enumerate(rows):
        df.setdefault((d, s), []).append(i)
    for (d, s), I in df.items():
        o = (pd.Timestamp(s) - D).days + D.weekday()
        X = [ix[rows[i][0]] for i in I]
        dE, dg, st, rem = tr.swap(ix[d], X, o, zv)
        E = lg.week_vec(mine, st0, {**ends, d: min(model.shift(s, -1), ends.get(d, "9999"))})
        p1 = model.cat_probs(E[None], restB[None], CATS, tr.A0 + dE - rem, tr.B0)
        p0 = model.cat_probs(E, restB, CATS, tr.A0 - rem, tr.B0)
        o1 = model.outcome(tr.A + dE, tr.B)
        R["rb"][I] = 100 * (p1.mean(-1) - p0.mean())
        R["rbm"][I] = 100 * (model.match_prob(p1, CATS, model.WEEK_LOAD) - float(model.match_prob(p0, CATS, model.WEEK_LOAD)))
        R["cats"][I], R["won"][I] = o1.sum(-1) - tr.c0.sum(), tr.win(o1) - tr.m0
        R["prod"][I], R["net"][I], R["starts"][I], R["drop_prod"][I] = (dE - rem) @ W, dE @ W, st, -(rem @ W)
    return R


def features(S, lg, D, W, fas, M_next):
    """What a manager picking by eye would look at, known before D; values are W . line (z a game over an empty slot)."""
    g, d0 = lg.logs, D
    v = pd.Series(g[RAW].to_numpy(float) @ W, index=g.index)
    g = g.assign(v=v)[["key", "GAME_DATE", "GAME_ID", T, "MIN", "v"]].sort_values("GAME_DATE")
    g = g[g.key.isin(fas)]
    f = pd.DataFrame(index=fas)
    l3 = g[g.GAME_DATE >= day(d0, -14)].groupby("key").tail(3)
    for nm, x in (("l3", l3), ("d7", g[g.GAME_DATE >= day(d0, -7)]), ("d14", g[g.GAME_DATE >= day(d0, -14)]), ("sea", g)):
        a = x.groupby("key")[["v", "MIN"]].agg(["mean", "size"])
        f[nm], f[nm + "_min"], f[nm + "_gp"] = a[("v", "mean")], a[("MIN", "mean")], a[("v", "size")]
    t14 = lg.logs[lg.logs.GAME_DATE >= day(d0, -14)].drop_duplicates([T, "GAME_DATE"]).groupby(T).GAME_DATE.apply(list).to_dict()
    seen = set(zip(g.key, g.GAME_DATE))
    f["missed14"] = [sum((k, x) not in seen for x in t14.get(lg.nba.get(k), ())) for k in fas]
    f["missed_prev2"] = [sum((k, x) not in seen for x in sorted(t14.get(lg.nba.get(k), ()))[-3:-1]) for k in fas]
    f["fresh"] = [k in lg.fresh for k in fas]
    f["last_min"] = g.groupby("key").MIN.last()
    f["wk_v"], f["wk_min"] = lg.p_week.loc[fas, RAW].to_numpy(float) @ W, lg.p_week.loc[fas, "MIN"].to_numpy(float)
    f["ros_v"], f["ros_min"] = lg.p.loc[fas, RAW].to_numpy(float) @ W, lg.p.loc[fas, "MIN"].to_numpy(float)
    f["eff"] = lg.effective().reindex(fas)
    b = lg._boost(lg.week_end)
    f["lift_min"] = b.MIN.reindex(fas).fillna(0) if len(b) else 0.0
    f["rate"] = lg.rate_week.reindex(fas)
    f["g_left"] = [len(lg.game_days(k, lg.week_end)) for k in fas]
    # what he really did in the next 7 days, day by day (value and minutes; NaN: no game played)
    nx = S.g[(S.g.GAME_DATE >= D) & (S.g.GAME_DATE < day(D, 7)) & S.g.key.isin(fas)]
    o, val = (nx.GAME_DATE - D).dt.days, nx[RAW].to_numpy(float) @ W
    for j in range(7):
        q = (o == j).to_numpy()
        f[f"v{j}"] = pd.Series(val[q], index=nx.key[q])
        f[f"g{j}"] = [model.shift(lg.today, j) in lg.sched.get(lg.nba.get(k), ()) for k in fas]
    later = S.g[(S.g.GAME_DATE > pd.Timestamp(lg.week_end)) & (S.g.GAME_DATE <= day(pd.Timestamp(lg.week_end), 60)) & S.g.key.isin(fas)]
    q = later.groupby("key").size()
    f["true_gp"] = q
    f["true_v"] = pd.Series(later[RAW].to_numpy(float) @ W, index=later.key).groupby(level=0).mean()
    f["true_min"] = later.groupby("key").MIN.mean()
    return f, later.groupby("key")[["MIN"] + RAW].mean().loc[lambda x: q.reindex(x.index) >= 10]


def oracle(lg, lines, zlin, Y=None, M=None, on=None, D=None, games=False, mins=False):
    """A copy of lg that knows each of `lines`' true per-game line (his games after this week), and also which games he
    plays (games) and for how long (mins)."""
    c = lg._copy({}, lg.fa)
    c.matchup = lg.matchup
    pw, val = lg._pw.copy(), dict(lg._value)
    pw[[lg._ix[k] for k in lines.index]] = lines[RAW].to_numpy(float)
    up = (lines[RAW].to_numpy(float) - lg.p.loc[lines.index, RAW].to_numpy(float)) @ zlin
    val.update({k: val[k] + float(u) for k, u in zip(lines.index, up)})
    c.__dict__["_pw"], c.__dict__["_value"] = pw, val
    if games or mins:
        wp, gm = dict(lg._week_p), dict(lg._gm)
        c.gameday = {k: x for k, x in lg.gameday.items() if k not in lines.index}
        for k in lines.index:
            for d in lg.sched.get(lg.nba.get(k), ()):
                if lg.today <= d <= lg.week_end:
                    e = (pd.Timestamp(d) - D).days + D.weekday()
                    wp[k, d] = float(on[e, lg._ix[k]])
                    if mins:
                        gm[k, d] = gm.get((k, d), 1.0) * M[e, lg._ix[k]] / max(lines.MIN[k], 1)
        c.__dict__["_week_p"], c.__dict__["_gm"] = wp, gm
    return c


def case(S, lg0, D, pairs, names, me, opp, Y, M, on, pos, zlin, W, with_oracle, boxes=None):
    """One team-week-day -> (case dict, a row per free agent)."""
    lg = lg0._copy({}, lg0.fa)
    lg.me = me
    lg.__dict__["_value"] = {k: float(x) for k, x in lg0.value().items()}  # a dict: Series.get() was a quarter of the time
    zv = np.array([lg._value[k] for k in lg._ix])
    tr = Truth(S, lg, D, me, opp, Y, on, pos, zv)
    lg.matchup = {**lg0.matchup, "opponent": opp, "totals": {me: dict(zip(RAW, tr.A0)), opp: dict(zip(RAW, tr.B0))}}
    so, left, odds = lg._matchup(opp)
    mine, st0, ends = lg._week_side(me)
    p0 = odds(left[me])
    healthy = lambda ks: [k for k in ks if lg.meta.get(k, {}).get("status", "") not in model.OUT]
    cost = lg._contrib(me, healthy(lg._playing(lg.rosters[me])))
    pen = lg._surplus(list(cost))
    drops = sorted(cost, key=lambda k: (round(pen[k], 1), cost[k]))[:3]
    fas = [k for k in healthy(lg.fa) if lg.game_days(k, lg.week_end)]
    if not fas or not drops:
        return None
    mv = moves_of(lg, mine, st0, ends, fas, drops)
    V, P, gc, gm = scored(lg, mine, st0, ends, mv, odds, p0)
    pn = np.array([pen.get(d, 0) for _, d, _ in mv])
    f, lines = features(S, lg, D, W, fas, None)

    def best(g, only=None):  # each free agent's best (add, drop, day), the earliest day on a tie as _timed()
        b = {}
        for i, (a, d, s) in enumerate(mv):
            if only is None or only[i]:
                if a not in b or g[i] - pn[i] > g[b[a]] - pn[b[a]] + 1e-9:
                    b[a] = i
        return b
    today = np.array([s == lg.today for *_, s in mv])
    out = []
    base = lg.week_vec(mine, st0, ends)
    for tag, b in (("", best(gc)), ("m_", best(gm))):
        I = [b[a] for a in fas]
        r = play_out(S, lg, D, tr, mine, st0, ends, left[opp], [mv[i] for i in I], W)
        x = pd.DataFrame({**r, "gain": gc[I], "gainm": gm[I], "pen": pn[I], "drop": [drops.index(mv[i][1]) for i in I],
                          "wait": [(pd.Timestamp(mv[i][2]) - D).days for i in I], "pz": (V[I] - base) @ W}, index=fas).add_prefix(tag)
        if not tag:
            x = x.join(pd.DataFrame(P[I], index=fas, columns=[f"p_{c}" for c in CATS]))
        out.append(x)
    rows = pd.concat([*out, f], axis=1)
    l2 = stream_twin(S, lg, D)
    _, left2, odds2 = l2._matchup(opp)
    g2 = scored(l2, mine, st0, ends, mv, odds2, odds2(left2[me]))[2]
    b2 = best(g2)
    rows["s_gain"] = [g2[b2[a]] - pn[b2[a]] for a in fas]
    sat = sat_row(lg)  # the candidate fix, on its own drop and day
    l3 = fixed(S, lg, sat)
    _, left3, odds3 = l3._matchup(opp)
    g3 = scored(l3, mine, st0, ends, mv, odds3, odds3(left3[me]))[2]
    I = [best(g3)[a] for a in fas]
    r = play_out(S, lg, D, tr, mine, st0, ends, left[opp], [mv[i] for i in I], W)
    rows = rows.assign(x_gain=g3[I], x_sc=g3[I] - pn[I], x_rb=r["rb"], x_rbm=r["rbm"], x_cats=r["cats"], x_net=r["net"], sat=[sat.get(a, 0) for a in fas])
    c = {"season": S.name, "day": D, "me": me, "opp": opp, "dow": D.weekday(), "win": float(model.match_prob(p0, CATS, model.WEEK_LOAD)),
         "exp": float(p0.sum()), "n_fa": len(fas), **{f"q_{c}": float(x) for c, x in zip(CATS, p0)},
         "real_cats": float(tr.c0.sum()), "real_won": float(tr.m0), **{f"r_{c}": float(x) for c, x in zip(CATS, tr.c0)}}
    # what a manager sees, as a change to This week's line (free agents only), each variant's own first pick:
    # min3_w / min1_w: his minutes moved w of the way to his last 3 games' / last game's, rates kept; back_f: a player who
    # missed one of the two games before his last one counts f of his line
    m3, m1 = f.l3_min.where(f.l3_gp >= 3) / f.wk_min.clip(lower=1) - 1, f.last_min / f.wk_min.clip(lower=1) - 1
    jb = (f.missed_prev2 >= 1) & f.fresh.astype(bool)
    var = {**{f"min3_{w}": 1 + w * m3.fillna(0) for w in (0.15, 0.3, 0.5)}, **{f"min1_{w}": 1 + w * m1.fillna(0) for w in (0.1, 0.2, 0.35)},
           **{f"back_{w}": 1 - (1 - w) * jb for w in (0.95, 0.9, 0.8)}}
    for tag, mult in var.items():
        l4 = lg._copy({}, lg.fa)
        pw = lg._pw.copy()
        pw[[lg._ix[a] for a in fas]] *= mult.reindex(fas).to_numpy(float)[:, None]
        l4.matchup, l4.__dict__["_value"], l4.__dict__["_pw"], l4.__dict__["_gm"], l4.__dict__["_week_p"] = lg.matchup, lg._value, pw, lg._gm, lg._week_p
        g4 = scored(l4, mine, st0, ends, mv, odds, p0)[2]
        i = int(np.argmax(g4 - pn))
        r = play_out(S, lg, D, tr, mine, st0, ends, left[opp], [mv[i]], W)
        c.update({f"v_{tag}_key": mv[i][0], **{f"v_{tag}_{k}": float(r[k][0]) for k in ("rb", "rbm", "cats", "net")}})
    if with_oracle and len(lines):
        # the same search knowing more about the free agents whose later games we can average (10+): the pool is those only
        pool = [a for a in fas if a in lines.index]
        mp = moves_of(lg, mine, st0, ends, pool, drops)
        pp = np.array([pen.get(d, 0) for _, d, _ in mp])
        wk = lg.p_week.loc[pool, ["MIN"] + RAW].astype(float)  # the model's own line, and it halfway to the true average
        own, mix = wk, (wk + lines.loc[pool]) / 2
        for tag, kw, ln in (("o_model", None, None), ("o_avg", {}, lines), ("o_mix", {}, mix), ("o_games", {"games": True}, lines), ("o_mgames", {"games": True}, own),
                            ("o_mixgames", {"games": True}, mix), ("o_min", {"games": True, "mins": True}, lines), ("o_mmin", {"games": True, "mins": True}, own), ("o_mixmin", {"games": True, "mins": True}, mix)):
            l2 = lg if kw is None else oracle(lg, ln.loc[pool], zlin, Y, M, on, D, **kw)
            g = scored(l2, mine, st0, ends, mp, odds, p0)[2]
            i = int(np.argmax(g - pp))
            zz = np.array([float(l2._value[k]) for k in lg._ix]) if kw is not None else None
            r = play_out(S, lg, D, tr, mine, st0, ends, left[opp], [mp[i]], W, zz)
            c.update({f"{tag}_{k}": float(r[k][0]) for k in ("rb", "rbm", "cats", "won", "prod", "net")}, **{f"{tag}_gain": float(g[i])})
        r = play_out(S, lg, D, tr, mine, st0, ends, left[opp], mp, W)
        i = int(np.argmax(r["rb"] - pp))
        c.update({f"o_best_{k}": float(r[k][i]) for k in ("rb", "rbm", "cats", "won", "prod", "net")})
        c["o_avg_all_rb"] = float(np.mean([r["rb"][i] for i in range(len(mp))]))
    return c, rows.rename_axis("key").reset_index()


def stream_twin(S, lg, D):
    """The same league with stream_season()'s model: the fast line un-netted of had() and without lifts (projections()),
    no NBA opponents or short first games back (_gm), a starter's chance to play but nobody filling in for him (_subs)."""
    c = lg._copy({}, lg.fa)
    c.matchup = lg.matchup
    line = model.ros(S.pre, model.recent(lg.logs, D)).reindex(list(lg._ix))
    c.__dict__["_pw"], c.__dict__["_gm"] = line[RAW].fillna(0).to_numpy(float), {}
    c._subs = lambda ks, p: [x if k in on else 0 for on in [set(c._lineup(ks))] for k, x in zip(ks, p)]
    return c


@functools.lru_cache(8)
def sat_factor(season):
    """bt_scratch.py's fix, fitted on the other past seasons only: {games sat in a row (1, 2, 3-4, 5-8, 9+): played / said}
    for an unlisted player with a line under 20 minutes."""
    d = pd.read_pickle("scratch.pkl")
    d = d[(d.season != season) & (d.season != NOW) & (d["min"] < 20)]
    g = d.groupby(pd.cut(d.miss, [0, 1, 2, 4, 8, 999], labels=False))
    return (g.y.sum() / g.rate.sum()).to_dict()


def sat_row(lg):
    """{player: his team's games in a row he's missed up to today} for everyone who didn't play its last one."""
    tg = lg.logs.drop_duplicates([T, "GAME_DATE"]).sort_values("GAME_DATE").groupby(T).GAME_DATE.apply(list).to_dict()
    last = lg.logs.groupby("key").GAME_DATE.max()
    return {k: n for k in lg._ix if k in last.index and (n := sum(x > last[k] for x in tg.get(lg.nba.get(k), ())))}


def fixed(S, lg, sat):
    """The candidate fix: lg with an unlisted player's chance to play cut by how many games in a row he's sat."""
    c, f = lg._copy({}, lg.fa), sat_factor(S.name)
    c.matchup, c.__dict__["_value"] = lg.matchup, lg._value
    c.__dict__["_rw"] = {k: x * (f[int(np.searchsorted([1, 2, 4, 8], sat[k]))] if k in sat and k not in lg.inj and lg.p.at[k, "MIN"] < 20 else 1)
                         for k, x in lg._rw.items()}
    return c


def synth(lg, D, Y, M, on, rng):
    """Box scores drawn from the model's own beliefs (a known answer: every gain must then come true on average): each
    player plays each game at League._plays(), his line x _gm x gamma-Poisson-ish noise with the league's dispersion."""
    Y, M, on = Y.copy(), M.copy(), on.copy()
    disp = np.array([1.2, 1.0, 1.2, 1.0] + [model.DISPERSION[c] for c in model.COUNTING])
    for k, i in lg._ix.items():
        for e in range(D.weekday(), 7):
            d = iso(day(D, e - D.weekday()))
            on[e, i] = d in lg.game_days(k, lg.week_end) and rng.random() < lg._plays(k, d)
            mu = np.maximum(lg._pw[i] * lg._gm.get((k, d), 1.0), 1e-9) * on[e, i]
            y = rng.gamma(np.maximum(mu / disp, 1e-9), disp)
            fa, ta = y[1], y[3]
            y[0] = rng.binomial(int(round(fa * 10)), min(mu[0] / max(mu[1], 1e-9), 1)) / 10 if fa > 0 else 0
            y[2] = rng.binomial(int(round(ta * 10)), min(mu[2] / max(mu[3], 1e-9), 1)) / 10 if ta > 0 else 0
            Y[e, i], M[e, i] = y * on[e, i], on[e, i] * lg.p_week.at[k, "MIN"]
    return Y, M, on


def build(season, days=60, teams=6, oracle_every=3, seed=0, part=0, parts=1, fake=False, dates=None):
    S = Season(season)
    lo, hi = bt.monday(S.g, 3 if season != NOW else 1), S.last_day - pd.Timedelta(days=0 if season == NOW else 21)
    allD = pd.date_range(lo, hi)
    allD = [d for d in allD if (S.g.GAME_DATE == d).any() and day(d, 6 - d.weekday()) <= S.last_day]
    rng = np.random.default_rng((int(season[:4]), seed))
    picked = sorted(rng.choice(len(allD), min(days, len(allD)), replace=False)) if dates is None else range(len(dates))
    allD = allD if dates is None else dates
    C, Rws = [], []
    for n, i in enumerate(picked):
        if n % parts != part:
            continue
        D, t0 = allD[i], time.time()
        for b, bld in enumerate(("now", "pre")):
            sd = int(1000 * seed + i)
            lg, pairs, names = league(S, D, bld, sd)
            Y, M, on = actual(S, lg, D)
            r2 = np.random.default_rng((int(season[:4]), sd, b))
            if fake:
                Y, M, on = synth(lg, D, Y, M, on, r2)
            pos = np.array([S.pos.get(k, 0) for k in lg._ix])
            W = bt.lin_w(lg.p.drop(columns="GP_CUR"), bt.TEAMS * bt.ROSTER).to_numpy()
            for pi in r2.choice(len(pairs), teams // 2, replace=False):
                me, opp = pairs[pi] if r2.random() < 0.5 else pairs[pi][::-1]
                x = case(S, lg, D, pairs, names, me, opp, Y, M, on, pos, W, W, n % oracle_every == 0)
                if x:
                    cid = len(C)
                    C.append({"case": cid, "build": bld, "league": sd, **x[0]})
                    Rws.append(x[1].assign(case=cid))
        print(f"{season} {iso(D)} {time.time() - t0:.1f}s", flush=True)
    R = pd.concat(Rws, ignore_index=True)
    fl = R.select_dtypes("float64").columns
    R[fl] = R[fl].astype("float32")
    return pd.DataFrame(C), R


def check(season="2024-25", n=4):
    """1. our list of adds is this_week()'s: same names, order, drop, day and gain. 2. box scores drawn from the model's
    own beliefs: the gains must come true (slope 1), and 3. with the truths shuffled between players they must not."""
    S = Season(season)
    for D in pd.date_range("2024-12-10", periods=n, freq="9D"):
        lg0, pairs, names = league(S, D, "now", 7)
        Y, M, on = actual(S, lg0, D)
        pos, W = np.array([S.pos.get(k, 0) for k in lg0._ix]), bt.lin_w(lg0.p, 156).to_numpy()
        me, opp = pairs[2]
        c, r = case(S, lg0, D, pairs, names, me, opp, Y, M, on, pos, W, W, False)
        lg = lg0._copy({}, lg0.fa)
        lg.me = me
        tr = Truth(S, lg, D, me, opp, Y, on, pos, np.array([float(lg._value[k]) for k in lg._ix]))
        lg.matchup = {**lg0.matchup, "opponent": opp, "totals": {me: dict(zip(RAW, tr.A0)), opp: dict(zip(RAW, tr.B0))}}
        w = lg.this_week(limit=5)
        o = r.assign(net_=r.gain - r.pen).sort_values("net_", ascending=False, kind="stable").head(5)
        mine = [(lg.p.at[k, "PLAYER_NAME"], round(float(g), 1), w["drops"][int(d)], model.shift(lg.today, int(x))) for k, g, d, x in zip(o.key, o.gain, o["drop"], o.wait)]
        app = [(x["name"], x["gain"], x["drop"], x["day"]) for x in w["streams"]]
        act, st0, ends = lg._week_side(me)
        mv = moves_of(lg, act, st0, ends, [k for k in lg.fa if lg.game_days(k, lg.week_end)][::7], act[:3])
        for l2 in (lg, stream_twin(S, lg, D)):
            slow = np.array([l2.week_vec(act + [a], {a: s}, l2._handoff({}, {}, [d], a, s)) for a, d, s in mv])
            assert np.allclose(slow, week_vecs(l2, act, mv), atol=1e-9), "week_vecs() differs from week_vec()"
        print(iso(D), "win", round(100 * c["win"], 1), w["win"], "list", "SAME" if mine[:len(app)] == app else ("DIFFERENT", mine, app))
        assert abs(100 * c["win"] - w["win"]) < 0.06 and mine[:len(app)] == app
    C, R = build(season, days=20, teams=6, fake=True)
    top = R[R.gain > 0.1]
    rng = np.random.default_rng(0)
    slope = lambda x, y: float((x * y).sum() / (x * x).sum())
    R1 = R.loc[(R.gain - R.pen).groupby(R.case).idxmax()]
    print(f"planted truth: {len(C)} cases; slope of what came true on predicted gain {slope(top.gain, top.rb):.3f} (want 1), matchup "
          f"{slope(top.gainm, top.rbm):.3f}, production {slope(top.pz, top.net):.3f}; #1 said {R1.gain.mean():.2f} got {R1.rb.mean():.2f}; "
          f"shuffled {slope(top.gain - top.gain.mean(), pd.Series(rng.permutation(top.rb - top.rb.mean()), index=top.index)):.3f} (want 0)")
    b = pd.cut(top.gain, [0.1, 0.5, 1, 2, 3, 10])
    print(top.groupby(b, observed=True)[["gain", "rb", "gainm", "rbm", "pz", "net"]].mean().round(2).to_string())


if __name__ == "__main__":
    if ARGV[1] == "check":
        check()
    if ARGV[1] == "build":  # build <season> <seed> <days> <teams> <part>/<parts>
        season, sd, nd, nt = ARGV[2], int(ARGV[3]), int(ARGV[4]), int(ARGV[5])
        FEED = ARGV[6] if len(ARGV) > 6 else FEED
        part, parts = map(int, (ARGV[7] if len(ARGV) > 7 else "0/1").split("/"))
        C, R = build(season, nd, nt, seed=sd, part=part, parts=parts, fake=FEED == "fake", oracle_every=1 if FEED == "fake" else 3)
        out = Path(f"rows_{season}_{sd}_{FEED}.pkl")
        out.with_suffix(".part").write_bytes(pickle.dumps((C, R)))  # whole or not at all
        out.with_suffix(".part").replace(out)
        print("saved", len(C), len(R))
