"""Near ties: how often does This week's top pick change under a change too small to mean anything, and how far apart were
the first two? On stored snapshots (replay) and the Dec 15 data. Perturbations, one at a time:
  game    the top pick's / runner-up's latest box score not in yet (one game fewer for him)
  line    the top pick 1% worse, or the runner-up 1% better, on every stat (what-if pct)
  return  one injured player with a date in the next 10 days back a day later (each one whose team has a candidate or is
          on either roster, up to 4)
  minutes the top pick's minutes 1 lower
Usage: bt_flip.py START EVERY"""
import random, sys, time
from edge_lib import *


def args_of(path):
    """replay()'s League arguments for a snapshot, to rebuild with one thing changed."""
    got, L = {}, model.League
    def grab(snap, base=None, cur=None, sched=None, inj=None, **k):
        if base is None: return L(snap)  # yahoo.build()'s name matching
        got.update(snap=snap, base=base, cur=cur, sched=sched, inj=inj, **k); return None
    model.League = grab
    try:
        rep(path)
    finally:
        model.League = L
    return got


def build(g, **over):
    import copy
    x = {**g, **over}
    return model.League(copy.deepcopy(x.pop("snap")), x.pop("base"), x.pop("cur"), x.pop("sched"), x.pop("inj"), **x)


def ranked(lg):
    """Every healthy free agent's best stream: [(gain net of the drop's season cost, name, drop, day, win %)], best first."""
    L = lg._claimed._leaning(); me = L.me
    opp = L._opponent()
    if not opp or (c := L.adds()) and not c["left"]: return []
    _, left, odds = L._matchup(opp)
    mine, st, ends = L._week_side(me); block = L._week_mine()["block"]
    h = lambda ks: [k for k in ks if L.meta.get(k, {}).get("status", "") not in model.OUT]
    cost = L._contrib(me, h(L._playing(L.rosters[me]))); pen = L._surplus(list(cost))
    drops = sorted(cost, key=lambda k: (round(pen[k], 1), cost[k]))[:3]
    s0 = float(L._wscore(odds(left[me]))); gone = L._dropped(); best = {}
    for a in h(L.fa):
        if a in gone: continue
        for d in drops:
            g, s, stx, un = L._timed(mine, a, [d], odds, s0, st, ends, ends, block)
            if a not in best or g - pen[d] > best[a][0]: best[a] = (g - pen[d], a, d, s, stx, un)
    out = sorted(best.values(), key=lambda x: -x[0])
    win = lambda x: 100 * float(model.match_prob(odds(L.week_vec(mine + [x[1]], x[4], x[5])), L.cats, model.WEEK_LOAD))
    return [(x[0], x[1], x[2], x[3], win(x) if i < 5 else None) for i, x in enumerate(out)]


def less_one(g, k):
    """The same inputs as if his team's latest game weren't in the box scores yet (for everyone on the team)."""
    logs = g["logs"]; own = logs[logs.key == k]
    if len(own) < 2: return None
    t = own.sort_values("GAME_DATE").TEAM_ABBREVIATION.iloc[-1]; tm = logs[logs.TEAM_ABBREVIATION == t]
    gone = tm[tm.GAME_DATE == tm.GAME_DATE.max()]
    logs, cur = logs.drop(gone.index), g["cur"].copy()
    for x in set(gone.key) & set(cur.index):
        o = logs[logs.key == x]
        if not len(o): continue
        for c in ["MIN"] + model.RAW: cur.loc[x, c] = float(o[c].mean())
        cur.loc[x, "GP"] = len(o)
    return {"logs": logs, "cur": cur}


if __name__ == "__main__":
    t0, rows = time.time(), []
    for p in ["live"] + snaps()[int(sys.argv[1])::int(sys.argv[2])]:
        if p == "live":
            from edge_lib import _parts
            P = _parts(); g = dict(snap=P["raw"], base=P["base"], cur=P["cur"], sched=P["sched"], inj=P["inj"], today=TODAY, logs=P["logs"], proj=P["proj"],
                                   live=P["live"], now=NOW, inj_at=datetime(2026, 12, 15, 19, 40, tzinfo=timezone.utc).timestamp(), what=js("whatif.json"), habit=P["habit"], opps=P["opps"], cover=P["cover"], fpros=P["fpros"])
        else:
            g = args_of(p)
        lg = build(g); R = ranked(lg)
        if len(R) < 2 or R[0][0] < 0.1: continue
        gap, top = R[0][0] - R[1][0], R[0][1]
        n = lambda k: lg.p.at[k, "PLAYER_NAME"]
        W = g.get("what") or {}
        P_ = [("game", "top's team's last game not in", less_one(g, top)), ("game", "runner-up's team's last game not in", less_one(g, R[1][1])),
              ("line", "top 1% worse", {"what": {**W, n(top): {**W.get(n(top), {}), "pct": -1}}}), ("line", "runner-up 1% better", {"what": {**W, n(R[1][1]): {**W.get(n(R[1][1]), {}), "pct": 1}}}),
              ("minutes", "top 1 minute fewer", {"what": {**W, n(top): {"min": max(float(lg.p_week.at[top, "MIN"]) - 1, 4)}}})]
        near = {lg.nba.get(x[1]) for x in R[:6]} | {lg.nba.get(k) for t in (lg.me, lg._opponent()) for k in lg.rosters[t]}
        soon = sorted((k for k, i in lg.inj.items() if lg.today < (i.get("return") or "") <= model.shift(lg.today, 10) and lg.nba.get(k) in near and lg.p.at[k, "MIN"] > 18
                       and not i.get("note", "").startswith("What")), key=lambda k: (lg.nba.get(k) not in {lg.nba.get(x[1]) for x in R[:6]}, -lg.p.at[k, "MIN"]))[:4]
        for k in soon:
            nme = next(x for x in g["inj"] if lg.find(x, strict=False) == k)
            P_.append(("return", f"{n(k)} back a day later", {"inj": {**g["inj"], nme: {**g["inj"][nme], "return": model.shift(g["inj"][nme]["return"])}}}))
        for kind, what, over in P_:
            if over is None: continue
            R2 = ranked(build(g, **over))
            now = {x[1]: x[0] for x in R2}
            rows.append((lg.today if p != "live" else "live", kind, what, top, R[1][1], round(gap, 3), R2[0][1], R2[0][1] != top, round(now.get(R2[0][1], 0) - now.get(top, 0), 3),
                         round(R[0][4] - R[1][4], 2), round(R[0][0], 2), sum(R[0][0] - x[0] < 0.25 for x in R)))
        print(lg.today, f"{top} {R[0][0]:.2f} (win {R[0][4]:.1f}) / {R[1][1]} {R[1][0]:.2f} (win {R[1][4]:.1f}); within 0.25: {rows[-1][-1]}", [r[2] + ' -> ' + r[6] for r in rows if r[0] == rows[-1][0] and r[7]], flush=True)
    d = pd.DataFrame(rows, columns="day kind what top second gap new_top flipped new_gap win_gap top_gain within25".split()); d.to_csv(f"flip_{sys.argv[1]}.csv", index=False)
    print(f"{time.time() - t0:.0f} s")
