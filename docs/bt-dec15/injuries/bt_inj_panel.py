"""This season's ESPN feed against the box scores, with the model's own chance for each player-game.
For each day T the League is built as of that morning: box scores before T, the feed's last copy of T-1, the latest
snapshot pulled before T (so tonight's Yahoo tags never leak). Writes panel.pkl: one row per (T, player, game j)."""
import json, sys
from datetime import date, timedelta
import pandas as pd
import model

shift = lambda d, n: (date.fromisoformat(d) + timedelta(n)).isoformat()
SNAPS = sorted(((s.get("pulled") or "")[:10], str(f)) for f in model.snapshots() + model.pulls() if (s := model.read_snap(f)).get("pulled"))
LOGS, BASE, SCHED, OPPS = model._replay_data(model.mtime(model.DATA / f"gamelogs_{model.CUR}.csv"))
DONE = LOGS.GAME_DATE.max().date().isoformat()


def asof(T, end=None, inj=None):
    """The League on the morning of T, the week stretched to `end`."""
    import contextlib, yahoo
    f = max(x for x in SNAPS if x[0] < T)[1]
    s = model.read_snap(f)
    if f.endswith(".json"):
        snap = {k: v for k, v in s.items() if k not in ("week", "results", "from")}
    else:
        with contextlib.redirect_stdout(sys.stderr):
            snap = yahoo.build(s, text=f, write=False)
    snap["matchup"] = {"week_start": T, "week_end": end or shift(T, 9)}
    past = LOGS[LOGS.GAME_DATE < pd.Timestamp(T)]
    cur = past.groupby("key").agg(PLAYER_NAME=("PLAYER_NAME", "last"), TEAM_ABBREVIATION=("TEAM_ABBREVIATION", "last"),
                                  GP=("GAME_ID", "count"), **{c: (c, "mean") for c in ["MIN"] + model.RAW})
    p = model.DATA / f"injuries_{shift(T, -1)}.json"
    inj = inj if inj is not None else json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    ps = sorted(x for x in model.DATA.glob("projections_20??-??-??.json") if x.name[-15:-5] < T)
    return model.League(snap, BASE, cur, SCHED, inj, today=date.fromisoformat(T), logs=past,
                        proj=json.loads(ps[-1].read_text(encoding="utf-8")) if ps else {}, opps=OPPS)


def main():
    played = set(zip(LOGS.key, LOGS.GAME_DATE.dt.date.astype(str)))
    rows, T = [], "2026-10-28"
    while T <= DONE:
        lg = asof(T)
        for k, i in lg.inj.items():
            if k not in lg.p.index or lg.p_week.at[k, "MIN"] < 15:
                continue
            ds = [d for d in lg.sched.get(lg.nba.get(k), ()) if T <= d <= DONE][:8]
            back = set(lg.game_days(k, lg.week_end))
            for n, d in enumerate(ds, 1):
                if d > lg.week_end:
                    break
                rows.append(dict(T=T, key=k, team=lg.nba.get(k), status=i.get("status"), ret=i.get("return") or "", note=i.get("note", ""),
                                 listed=(lg.gameday.get(k) or (None,) * 3)[2], listed_day=(lg.gameday.get(k) or (None,))[0],
                                 n=n, d=d, model=float(lg._plays(k, d)) if d in back else 0.0, rate=float(lg.rate[k]),
                                 rw=float(lg.rate_week[k]), fresh=k in lg.fresh, late=lg._late(k), played=(k, d) in played,
                                 MIN=float(lg.p_week.at[k, "MIN"])))
        print(T, len(rows), flush=True)
        T = shift(T, 1)
    pd.DataFrame(rows).to_pickle("panel.pkl")


if __name__ == "__main__":
    main()
