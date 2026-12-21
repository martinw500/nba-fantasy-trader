"""B24: the app's real Start / sit code (_week_plan) replayed day by day, on the model.League the app would have had each
past morning (docs/bt-dec15/picks' harness), scored on the real box scores. 12 drafted teams a week, rosters fixed for
the week, the opponent starts his best lineup every day, no streams. Each policy banks its own totals and replans daily.
PYTHONPATH=.:docs/bt-dec15/picks .venv/bin/python docs/bt-dec21/playfor.py OUT.pkl season week [week ...]
(needs data/nba_injury_reports.csv, unzipped from docs/bt-dec15)"""
import inspect, sys, textwrap, time
ARGV = sys.argv[:]; sys.argv = sys.argv[:1]
import numpy as np, pandas as pd
import bt_picks as P
import backtest as bt, model
RAW, CATS = model.RAW, model.CATS
src = textwrap.dedent(inspect.getsource(model.League._week_plan))
assert src.count("now + 1e-6") == 1
exec(src.replace("now + 1e-6", "now + TH[0]"), model.__dict__)  # the shipped function with the least gain a change needs
model.TH = [1e-6]; model.League._week_plan = model.__dict__.pop("_week_plan")
# policy -> (categories played for, least gain of a change in points of the goal, from which day (0 Mon, 4 Fri); before it: all)
POL = {"default": ((), 0, 0), "default>.3": ((), .3, 0)}
POL.update({f"{c}{'' if f == 0 else ' Fri'}>{t}": ((c,), t, f) for c, f, ts in (
    ("FG%", 0, (0, 1, 2, 3)), ("FG%", 4, (0, 1, 2, 3, 5)), ("FT%", 4, (0, 2)), ("TOV", 4, (0, 2))) for t in ts})
assert "TOV" in CATS and "FG%" in CATS
draft0 = bt.draft

def week(S, w, seed):
    mon = P.day(S.week1, 7 * w); fixed = []; rows = []; st = {}
    def draft(L, s):
        if not fixed: fixed.append(draft0(L, s))
        return fixed[0]
    bt.draft = draft
    B0 = {}
    for e in range(7):
        D = P.day(mon, e)
        lg0, pairs, names = P.league(S, D, "now", seed)
        Y, M, on = P.actual(S, lg0, D); ix = lg0._ix
        val = {k: float(x) for k, x in lg0.value().items()}
        bank = {}
        for me, opp in pairs + [(b, a) for a, b in pairs]:
            for pol, (cats, th, frm) in {"all": ((), 0, 0), **POL}.items():
                s = st.setdefault((me, pol), [np.zeros(len(RAW)), 0, 0])
                lg = lg0._copy({}, lg0.fa); lg.me = me; lg.__dict__["_value"] = val
                lg.matchup = {**lg0.matchup, "opponent": opp, "totals": {me: dict(zip(RAW, s[0])), opp: dict(zip(RAW, B0.get(opp, np.zeros(len(RAW)))))}}
                if pol == "all" or e < frm:  # one round of nothing: a gain no change can reach leaves the base lineups
                    model.TH[0] = 9.0
                else:
                    model.TH[0] = max(th / 100, 1e-6)
                if e < frm and e:  # the same lineups and totals as "all" so far
                    st[me, pol] = [st[me, "all"][0].copy(), 0, st[me, "all"][2]]; continue
                r = lg._week_plan(opp, cats=cats); d = lg.today
                if pol == "all" and e == 0: st[me, "p0"] = r["odds"](r["v0"])
                if pol == "all" and e == 4: st[me, "p4"] = r["odds"](r["v0"])
                if r and d in r["day"]:
                    fits, sel = r["fits"], []
                    lu = r["plan"][d]
                    for k in lu + [k for k in r["day"][d] if k not in lu and not fits(lu + [k])]:
                        if on[e, ix[k]] and fits(sel + [k]): sel.append(k)
                    s[1] += len([k for k in r["base"][d] if k not in lu]); s[2] += len(sel)
                    v = sum((Y[e, ix[k]] for k in sel), np.zeros(len(RAW)))
                    s[0] = s[0] + v
                    if pol == "all": bank[me] = v
        for t, v in bank.items(): B0[t] = B0.get(t, np.zeros(len(RAW))) + v
    for a, b in pairs + [(b, a) for a, b in pairs]:
        for pol in ("all", *POL):
            A = st[a, pol]
            o = model.outcome(A[0], B0[b])
            rows.append({"season": S.name, "week": w, "seed": seed, "me": a, "pol": pol, "sits": A[1], "games": A[2],
                         **dict(zip(CATS, o)), **{f"p0_{c}": x for c, x in zip(CATS, st[a, "p0"])}, **{f"p4_{c}": x for c, x in zip(CATS, st.get((a, "p4"), st[a, "p0"]))}})
    bt.draft = draft0
    return rows

if __name__ == "__main__":
    out, season, *weeks = ARGV[1:]
    S, rows = P.Season(season), []
    for w in map(int, weeks):
        t = time.time(); rows += week(S, w, w); print(season, w, f"{time.time()-t:.0f}s", flush=True)
        pd.DataFrame(rows).to_pickle(out)
