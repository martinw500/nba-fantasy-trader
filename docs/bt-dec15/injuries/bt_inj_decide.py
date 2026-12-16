"""Q4: every real morning Oct 28 - Dec 13 (week still on), all 12 teams: This week's best single add under three rules,
  date  = the listed date taken as certain (no RETURN_LATE, no LISTED_LATE; teammates' lifts stop at it)
  now   = the shipped model
  fix   = now + LISTED_LATE
and what each pick really did: win % of the week on the same base with the add's real lines in and the drop's real lines
out over the same days. Args: part parts. Writes decide_<part>.pkl"""
import contextlib, json, sys, time
from datetime import date
import numpy as np, pandas as pd
import model
from bt_inj_panel import LOGS, BASE, SCHED, OPPS, DONE, SNAPS, shift

FIX, LATE = dict(model.LISTED_LATE), dict(model.RETURN_LATE)
RULES = {"date": ({}, {"O": 1e-9, "DTD": 1e-9}), "now": ({}, LATE), "fix": (FIX, LATE)}
LINE = {(k, str(d)[:10]): v for k, d, v in zip(LOGS.key, LOGS.GAME_DATE, LOGS[model.RAW].to_numpy(float))}


def snap_for(T):
    """(snapshot dict, file) as known on the morning of T: that day's own text pull made before the first tip, else the last night's."""
    import yahoo
    own = [f for d, f in SNAPS if d == T and f.endswith(".txt")]
    f = own[-1] if own and model.read_snap(own[-1])["from"] == T else max(x for x in SNAPS if x[0] < T)[1]
    s = model.read_snap(f)
    if f.endswith(".json"):
        return {k: v for k, v in s.items() if k not in ("week", "results", "from")}, f
    with contextlib.redirect_stdout(sys.stderr):
        return yahoo.build(s, text=f, write=False), f


def league(snap, T):
    past = LOGS[LOGS.GAME_DATE < pd.Timestamp(T)]
    cur = past.groupby("key").agg(PLAYER_NAME=("PLAYER_NAME", "last"), TEAM_ABBREVIATION=("TEAM_ABBREVIATION", "last"),
                                  GP=("GAME_ID", "count"), **{c: (c, "mean") for c in ["MIN"] + model.RAW})
    inj = json.loads((model.DATA / f"injuries_{shift(T, -1)}.json").read_text(encoding="utf-8"))
    ps = sorted(x for x in model.DATA.glob("projections_20??-??-??.json") if x.name[-15:-5] < T)
    return model.League(snap, BASE, cur, SCHED, inj, today=date.fromisoformat(T), logs=past,
                        proj=json.loads(ps[-1].read_text(encoding="utf-8")) if ps else {}, opps=OPPS)


def real(k, team, lo, hi):
    return sum((LINE[k, d] for d in SCHED.get(team, ()) if lo <= d <= hi and (k, d) in LINE), np.zeros(len(model.RAW)))


def main(part, parts):
    out, T, t0 = [], "2026-10-28", time.time()
    i = 0
    while T < DONE:
        i += 1
        if i % parts == part:
            snap, f = snap_for(T)
            for team in list(snap["teams"]):
                try:
                    s = snap if team == snap["me"] else {**snap, "me": team, "matchup": model.switched(snap, team)}
                    L = {}
                    for r, (ll, rl) in RULES.items():
                        model.LISTED_LATE, model.RETURN_LATE = ll, rl
                        lg = league(s, T)
                        w = lg.this_week()
                        L[r] = (lg, w, {q: lg._back_day(q) for q in lg.il.get(lg.me, ())})  # read now: lazily it would use a later rule
                    lg, w, _ = L["now"]
                    opp = lg._opponent(None)
                    if not opp or lg.week_end > DONE:
                        continue
                    model.LISTED_LATE, model.RETURN_LATE = RULES["now"]
                    _, left, odds = lg._matchup(opp, ())
                    base = np.asarray(left[lg.me], float)
                    win = lambda x: 100 * float(model.match_prob(odds(x), lg.cats, model.WEEK_LOAD))
                    for r, (g, w, back) in L.items():
                        x = next(iter(w["streams"]), None)
                        a, d = (g.find(x["name"]), g.find(x["drop"]) if x.get("drop") else None) if x else (None, None)
                        dl = real(a, lg.nba.get(a), x["day"], lg.week_end) if a else 0
                        dd = real(d, lg.nba.get(d), x["day"], lg.week_end) if d else 0
                        out.append(dict(T=T, team=team, rule=r, add=a, drop=d, day=x and x["day"], gain=x and x["gain"], end=lg.week_end,
                                        real=win(np.maximum(base + dl - dd, 0)) - win(base), win=w["win"], back=back,
                                        listed={k: v for k, v in g.gameday.items() if v[2] in ("doubtful", "questionable")}))
                except Exception as e:
                    out.append(dict(T=T, team=team, rule="error", add=repr(e)[:200]))
            print(T, f.split("/")[-1], len(out), round(time.time() - t0), flush=True)
            pd.DataFrame(out).to_pickle(f"decide_{part}.pkl")
        T = shift(T, 1)


if __name__ == "__main__":
    main(int(sys.argv[1]), int(sys.argv[2]))
