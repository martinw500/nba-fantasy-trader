"""Dec 15 backtest, topic "league": the real league's calls against what Yahoo scored.
collect(): every stored snapshot replayed with today's code (model.replay), each team's expected rest of the week and
each matchup's odds, against the truth: Yahoo's daily lineups x the box scores (it matches Yahoo's own final totals to
the unit in weeks 5-7, truth_check()).   .venv/bin/python bt_league.py collect | check | calib | bias | injured | opp"""
import json, pickle, sys
import numpy as np, pandas as pd
import model
from functools import lru_cache

RAW, CATS, CNT = model.RAW, model.CATS, model.COUNTING
PKL = model.ROOT / "out" / "league.pkl"
LIN = json.loads(model.LINEUPS.read_text(encoding="utf-8"))
DAYS = LIN["days"]
G = model.gamelogs(model.CUR)
BOX = {d: x.set_index("key") for d, x in G.groupby(G.GAME_DATE.dt.strftime("%Y-%m-%d"))}
LEAGUE = json.loads((model.DATA / "league.json").read_text(encoding="utf-8"))
SPAN = {w["week"]: (w["start"], w["end"]) for w in LEAGUE["schedule"]}
Z = np.zeros(len(RAW))


def same_team(names, d):
    """The lineup file's name for a snapshot's team (renames): most players in common that day."""
    return max(DAYS[d], key=lambda u: len({model.norm(p[0]) for p in DAYS[d][u]} & names))


def banked(t, d, keep=None):
    """(line, starts) team t really banked on day d; keep(key): only these players."""
    b = BOX.get(d)
    if b is None or d not in DAYS:
        return Z, 0
    ks = [k for n, _, _, s in DAYS[d][t] if s not in model.BENCH and (k := model.norm(n)) in b.index and (keep is None or keep(k))]
    return b.loc[ks, RAW].sum().to_numpy(float), len(ks)


def truth(t, w, upto=None):
    a, b = SPAN[w]
    return sum((banked(t, d)[0] for d in model.span(a, upto or b)), Z)


def files():
    out = []
    for f in [*model.snapshots(), *model.pulls()]:
        s = model.read_snap(f)
        if s.get("pulled") and s.get("week") and s.get("from"):
            out.append((f, s))
    return out


def collect():
    T, M, P = [], [], []
    for f, s in files():
        w, d = s["week"]["week"], s["from"]
        end = SPAN[w][1]
        if end > max(DAYS) or d > end:
            continue
        lg = model.replay(f)
        so = lg._so_far()
        held = set(lg.held) if lg.held_day == d else set()
        first = min(d, max(DAYS))
        nm = {t: same_team({model.norm(p["name"]) for p in ps}, first) for t, ps in s["teams"].items()}
        left, act = {}, {}
        v = lambda t: np.array([float(so[t].get(c, 0)) for c in RAW])
        for t in lg.rosters:
            if t not in so:
                continue
            side = lg._week_side(t)
            ros = lg._week_roster(t)
            left[t] = lg._rest(t)
            fin = truth(nm[t], w)
            act[t] = fin - v(t)
            mine = {k for k in lg.rosters[t]}
            on = lambda k, x: not (x == d and lg.nba.get(k) in held)
            own = [banked(nm[t], x, lambda k, x=x: k in mine and on(k, x)) for x in model.span(d, end)]
            new = [banked(nm[t], x, lambda k, x=x: k not in mine and on(k, x)) for x in model.span(d, end)]
            st = lg.starts(*side, plays=True)
            T.append({"file": f.name, "week": w, "from": d, "team": nm[t], "me": t == lg.me, "pred": left[t], "act": act[t],
                      "so": v(t), "pred_nostream": lg.week_vec(ros[0], lg._week_side(t)[1] if t == lg.me else {}, ros[1]) * lg._habit(t),
                      "habit": lg._habit(t), "own": sum(x[0] for x in own), "own_n": sum(x[1] for x in own),
                      "new": sum(x[0] for x in new), "new_n": sum(x[1] for x in new), "starts": sum(st.values()),
                      "starts_fa": sum(x for k, x in st.items() if k not in mine),
                      "adds_left": (lg.adds(t) or {}).get("left"), "room": lg._room(t),
                      "inj_g": sum(x for k, x in st.items() if k in mine and ((lg.inj.get(k, {}).get("return") or "") > lg.today or k in lg.il[t])),
                      "out_n": sum((lg.inj.get(k, {}).get("return") or "") > lg.today for k in mine), "il_n": len(lg.il[t])})
            for k in mine:
                days = lg.game_days(k, end)
                sched = [x for x in lg.sched.get(lg.nba.get(k), ()) if d <= x <= end and not (x == d and lg._locked(k))]
                got = [x for x in sched if x in BOX and k in BOX[x].index]
                i = lg.inj.get(k, {})
                P.append({"file": f.name, "week": w, "from": d, "end": end, "team": nm[t], "me": t == lg.me, "key": k,
                          "min": float(lg.p.at[k, "MIN"]), "exp": sum(lg._plays(k, x) for x in days), "sched": len(sched), "got": len(got),
                          "started": sum(1 for x in sched if x in DAYS and any(model.norm(n) == k and sl not in model.BENCH for n, _, _, sl in DAYS[x].get(nm[t], ())) and k in BOX.get(x, pd.DataFrame()).index),
                          "exp_start": float(st.get(k, 0)),
                          "ret": i.get("return"), "status": i.get("status"), "tag": lg.meta[k].get("status"), "il": k in lg.il[t],
                          "out": (i.get("return") or "") > d, "fresh": k in lg.fresh, "gameday": k in lg.gameday})
        for pr in s["matchups"]:
            a, b = pr["teams"]
            if a not in left or b not in left:
                continue
            p = model.cat_probs(left[a], left[b], CATS, v(a), v(b))
            y = model.outcome(v(a) + act[a], v(b) + act[b])
            M.append({"file": f.name, "week": w, "from": d, "a": nm[a], "b": nm[b], "me": lg.me in (a, b), "me_a": a == lg.me,
                      "p": p, "y": y, "win": float(model.match_prob(p, CATS, model.WEEK_LOAD)), "won": model._won(y),
                      "end": end, "days": (pd.Timestamp(end) - pd.Timestamp(d)).days + 1})
        print(f.name, w, d, len(M), flush=True)
    with open(PKL, "wb") as h:
        pickle.dump((pd.DataFrame(T), pd.DataFrame(M), pd.DataFrame(P)), h)


def get():
    with open(PKL, "rb") as h:
        return pickle.load(h)


def truth_check():
    bad = n = 0
    for x in {(x["week"], tuple(x["teams"])): x for r in model.history_rows() for x in r.get("results", ()) if x.get("totals")}.values():
        for t, y in x["totals"].items():
            diff = truth(t if t in DAYS[SPAN[x["week"]][1]] else t, x["week"]) - np.array([y[c] for c in RAW])
            n, bad = n + 1, bad + (np.abs(diff).max() > 0)
    print(f"truth against Yahoo's final totals: {n - bad} of {n} team-weeks identical in all 11 stats")


if __name__ == "__main__":
    {"collect": collect, "check": truth_check}[sys.argv[1]]()
