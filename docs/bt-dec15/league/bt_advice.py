"""The advice, replayed (question 4): on every stored snapshot, for every team in turn (model.switched), This week's
streams (League._timed over every healthy free agent, as this_week() ranks them) and Who to drop's pick, scored on the
box scores that followed.  .venv/bin/python bt_advice.py collect (~15 min, 2 workers) | check | report
pred: the model's gain in expected categories (9 x _wscore) and win %; real: the same, with the moved players' expected
lines replaced by what they really did on the days they'd have started (best lineup of those who played, both with and
without the move); cats: categories really won with the move minus without, against the opponent's real final."""
import contextlib, io, pickle, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd, model
from bt_league import files, truth, same_team, BOX, SPAN, DAYS, RAW, CATS, G
OUT = model.ROOT / "out" / "advice.pkl"
REAL_LEAGUE = model.League
REAL_LEAGUE.playoffs = property(lambda self: None)  # drops() only shows it (the pick reads season and week); 12x the time
LAST = G.GAME_DATE.max().date().isoformat()


def replay_as(f, team):
    def make(snap, *a, **k):
        if team != snap["me"]:
            snap = {**snap, "me": team, "matchup": model.switched(snap, team)}
        return REAL_LEAGUE(snap, *a, **k)
    model.League = make
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return model.replay(f)
    finally:
        model.League = REAL_LEAGUE


def timed_all(lg):
    """this_week()'s `timed` and fills: [(gain in points of the week's category share, day, start, until, add, drop)], odds, v0, p"""
    opp = lg._opponent()
    so, left, odds = lg._matchup(opp)
    mine, st0, ends = lg._week_side(lg.me)
    block = lg._week_mine()["block"]
    healthy = lambda ks: [k for k in ks if lg.meta.get(k, {}).get("status", "") not in model.OUT]
    cost = lg._contrib(lg.me, healthy(lg._playing(lg.rosters[lg.me])))
    gone, pen = lg._dropped(), lg._surplus(list(cost))
    drops = sorted(cost, key=lambda k: (round(pen[k], 1), cost[k]))[:3]
    s0 = float(lg._wscore(odds(left[lg.me])))
    fas = [k for k in healthy(lg.fa) if k not in gone]
    out = {}
    for a in fas:
        for d in drops:
            g, s, st, un = lg._timed(mine, a, [d], odds, s0, st0, ends, ends, block)
            net = g - max(pen.get(d, 0), 0)
            if np.isfinite(g) and (a not in out or net > out[a][0]):
                out[a] = (net, g, s, st, un, d)
    for f in lg._fills(odds):
        a = f["a"]
        if a not in out or f["gain"] > out[a][0]:
            out[a] = (f["gain"], f["gain"], f["day"], {**st0, a: f["day"]}, ends, None)
    return out, odds, left[lg.me], (mine, st0, ends), opp, so


def lineup_lines(lg, keys, st, un, end, memo):
    """What the best lineup of those who really played banks, from today to end"""
    tot = np.zeros(len(RAW))
    for d in model.span(lg.today, end):
        b = BOX.get(d)
        if b is None:
            continue
        ks = [k for k in keys if k in b.index and st.get(k, "") <= d <= un.get(k, "9999") and not (d == lg.today and lg._locked(k))]
        ks = tuple(sorted(ks, key=lg._value.get, reverse=True))
        if (d, ks) not in memo:
            memo[d, ks] = b.loc[lg._lineup(list(ks)), RAW].sum().to_numpy(float) if ks else np.zeros(len(RAW))
        tot = tot + memo[d, ks]
    return tot


def one(task):
    f, s, team = task
    w, d, end = s["week"]["week"], s["from"], SPAN[s["week"]["week"]][1]
    lg = replay_as(f, team)
    if lg.rolled or not lg._opponent():
        return [], []
    T, odds, v0, (mine, st0, ends), opp, so = timed_all(lg)
    first = min(d, max(DAYS))
    nm = {t: same_team({model.norm(p["name"]) for p in ps}, first) for t, ps in s["teams"].items()}
    u = lambda v: (float(odds(v).sum()), float(model.match_prob(odds(v), CATS, model.WEEK_LOAD)))
    memo = {}
    V0 = lineup_lines(lg, mine, st0, ends, end, memo)
    of = truth(nm[opp], w)
    y0 = model.outcome(so[lg.me] + V0, of)
    c0, w0 = u(v0)
    cap = lg.adds()
    n = lg.teams_n * lg.roster_n
    floor, val = float(lg.zfill["ros"][lg.cats].sum()), lg.value()
    hi = min(model.shift(d, 13), LAST)
    def fut(ks, a=d, b=hi):  # (games, total over the waiver floor, z a game) from a to b
        y = G[(G.GAME_DATE >= a) & (G.GAME_DATE <= b) & G.key.isin(ks)]
        pg = model.zscores(y.groupby("key")[["MIN"] + RAW].mean(), n, lg.p).sum(axis=1).reindex(ks)
        gp = y.groupby("key").size().reindex(ks).fillna(0)
        return gp, (gp * (pg - floor)).fillna(0), pg
    ks = list(T)
    gp, tot, pg = fut(ks)
    eff = lg.effective()
    rows = []
    for r, a in enumerate(sorted(T, key=lambda a: -T[a][0])):
        net, g, day, st, un, dr = T[a]
        keys = list(mine) + [a]
        v1 = lg.week_vec(keys, st, un)
        c1, w1 = u(v1)
        V1 = lineup_lines(lg, keys, st, un, end, memo)
        cr, wr = u(v0 + V1 - V0)
        y1 = model.outcome(so[lg.me] + V1, of)
        days = lg.game_days(a, end, day)
        rows.append({"file": f.name, "week": w, "from": d, "end": end, "team": nm[team], "me": team == s["me"], "left": cap and cap["left"],
                     "rank": r + 1, "add": a, "drop": dr, "day": day, "net": net, "gain": g, "pc": c1 - c0, "pw": 100 * (w1 - w0),
                     "rc": cr - c0, "rw": 100 * (wr - w0), "yc": float((y1 - y0).sum()), "ywin": model._won(y1) - model._won(y0), "win0": w0,
                     "g_exp": sum(lg._plays(a, x) for x in days), "g_got": sum(x in BOX and a in BOX[x].index for x in days),
                     "min": float(lg.p_week.at[a, "MIN"]), "v": float(val.get(a, np.nan)), "eff": float(eff.get(a, np.nan)),
                     "v_got": float(pg.get(a, np.nan)), "gp14": float(gp.get(a, 0)), "tot14": float(tot.get(a, 0)), "n_fa": len(T)})
    D = lg.drops()
    dr, rk = [], [lg.find(x["name"]) for x in D["rows"]]
    gp, tot, pg = fut(rk)
    for x, k in zip(D["rows"], rk):
        V1 = lineup_lines(lg, [q for q in mine if q != k], st0, ends, end, memo)
        cr, wr = u(v0 + V1 - V0)
        dr.append({"file": f.name, "week": w, "from": d, "team": nm[team], "me": team == s["me"], "key": k, "pick": x["name"] == D["picks"].get("overall"),
                   "pick_week": x["name"] == D["picks"].get("week"), "season": x["season"], "week_odds": x["week"], "status": x["status"], "need": D["need"],
                   "v": float(val.get(k, np.nan)), "eff": float(eff.get(k, np.nan)), "gp14": float(gp[k]), "tot14": float(tot[k]), "pg14": float(pg[k]) if k in pg else np.nan,
                   "rc": cr - c0, "rw": 100 * (wr - w0), "days14": (pd.Timestamp(hi) - pd.Timestamp(d)).days + 1})
    return rows, dr


def tasks():
    out = []
    for i, (f, s) in enumerate(files()):
        if SPAN[s["week"]["week"]][1] <= LAST and s["from"] <= SPAN[s["week"]["week"]][1]:
            out += [(f, s, t) for t in s["teams"] if t == s["me"] or i % 2]  # the others every second snapshot: days next to each other repeat
    return out


def collect():
    ts = tasks()
    print(len(ts), "team-days", flush=True)
    R, D = [], []
    with ProcessPoolExecutor(2) as ex:
        for i, (r, d) in enumerate(ex.map(one, ts, chunksize=12)):
            R += r; D += d
            if i % 48 == 0:
                print(i, "of", len(ts), flush=True)
    with open(OUT, "wb") as h:
        pickle.dump((pd.DataFrame(R), pd.DataFrame(D)), h)


def check():
    """The light ranking here gives this_week()'s own streams for Martin, snapshot by snapshot."""
    same = tot = 0
    for f, s in files()[::6]:
        lg = replay_as(f, s["me"])
        if lg.rolled or not (lg.adds() or {}).get("left"):
            continue
        a = [lg.find(x["name"]) for x in lg.this_week(limit=3)["streams"]]
        T = timed_all(lg)[0]
        b = [k for k in sorted(T, key=lambda a: -T[a][0]) if T[k][0] >= 0.1][:3]
        tot, same = tot + 1, same + (a == b)
        print(f.name, a == b, a, b)
    print(same, "of", tot)


if __name__ == "__main__":
    {"collect": collect, "check": check}[sys.argv[1]]()
