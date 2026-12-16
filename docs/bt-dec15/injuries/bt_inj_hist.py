"""Five seasons of the NBA's injury reports against the box scores: one row per (rotation player, team game) he was
listed for or was missing from, with what was known before it. Writes hist.pkl.
  status: the last report that names the game and came out before it tipped (same day for tips at 5:30 PM ET or later,
  else the day before); sday: the day-before report's (what the app has in the morning)
  n: his team's games missed in a row before it; y0..y5: played it and the next five (the outcome)"""
import re
import numpy as np, pandas as pd

SEASONS = ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
T = "TEAM_ABBREVIATION"


def kind(r):
    r = str(r)
    for pat, lab in (("G League|Two-Way", "gleague"), ("Health and Safety|COVID|Protocol", "covid"), ("Suspension", "susp"),
                     ("Not With Team|Personal|Trade|Coach", "personal"), (r"\bRest\b|Load Man", "rest"), ("Management|Maintenance", "manage"),
                     ("Illness;|Non-Covid|; Illness|Flu|Illness -? ?$", "illness"), ("Concussion", "concussion"),
                     ("Surgery|Fracture|Repair|Tear|Recovery|ACL|Rupture", "surgery"), ("Achilles", "achilles"), ("Calf", "calf"), ("Hamstring", "hamstring"),
                     ("Groin|Adductor|Hip|Quad|Thigh", "groin/hip/quad"), ("Knee|Patell", "knee"), ("Ankle", "ankle"),
                     ("Foot|Toe|Heel|Plantar", "foot"), ("Back|Lumbar|Spine", "back"), ("Hand|Finger|Thumb|Wrist|Elbow|Shoulder|Arm|Neck|Cervical|Rib|Oblique|Abdom|Chest|Eye|Nose|Face", "upper")):
        if re.search(pat, r, re.I):
            return lab
    return "other"


def tip24(t):  # "07:30" ET with no AM/PM: 12 and 1-11 are PM but the few morning tips (11:00) don't matter
    h, m = map(int, t.split(":"))
    return (h % 12 + 12) * 60 + m if h != 11 else 11 * 60 + m


def stamped(s):
    t = pd.to_datetime(s, format="%m/%d/%y %I:%M %p")
    return t


def build():
    g = pd.concat([pd.read_csv(f"data/gamelogs_{s}.csv").assign(season=s) for s in ["2020-21", *SEASONS]])
    g["GAME_DATE"] = g.GAME_DATE.astype(str).str[:10]
    g = g.sort_values("GAME_DATE").reset_index(drop=True)
    g["pr"] = g.PTS + g.REB + g.AST
    r = pd.read_csv("data/nba_injury_reports.csv")
    sub = r[r.status == "NOT YET SUBMITTED"][["report_date", "game_date", "team"]].drop_duplicates()
    r = r[r.status.ne("NOT YET SUBMITTED") & r.PLAYER_ID.notna()].copy()
    r["PLAYER_ID"] = r.PLAYER_ID.astype(int)
    r["stamp"] = stamped(r.stamp)
    tip = pd.to_datetime(r.game_date) + pd.to_timedelta(r.tip_et.map(tip24), unit="m")
    r["pre"] = r.stamp <= tip
    r = r[r.pre].sort_values("stamp")
    key = ["PLAYER_ID", "game_date"]
    last = r.groupby(key).last()[["status", "reason", "team", "report_date"]]
    prev = r[r.report_date < r.game_date].groupby(key).last().status.rename("sday")
    L = last.join(prev)
    rows = []
    for s in SEASONS:
        x = g[g.season == s]
        tg = {t: sorted(y.GAME_DATE.unique()) for t, y in x.groupby(T)}
        pdays = {p: dict(zip(y.GAME_DATE, zip(y[T], y.MIN, y.pr))) for p, y in x.groupby("PLAYER_ID")}
        listed = {}
        for (p, d), z in L[(L.index.get_level_values(1) >= x.GAME_DATE.min()) & (L.index.get_level_values(1) <= x.GAME_DATE.max())].iterrows():
            listed.setdefault(p, {})[d] = z
        before = g[g.season < s].groupby("PLAYER_ID").MIN.apply(lambda v: list(v.tail(10)))
        bprod = g[g.season < s].groupby("PLAYER_ID").pr.apply(lambda v: list(v.tail(10)))
        for p, li in listed.items():
            pd_ = pdays.get(p, {})
            # his team on each of its game days: from the report row or the box score, carried forward
            ev = {**{d: z.team for d, z in li.items()}, **{d: v[0] for d, v in pd_.items()}}
            seq, t = [], None
            evd = sorted(ev)
            for i, d in enumerate(evd):
                if ev[d] != t:
                    t = ev[d]
                nx = evd[i + 1] if i + 1 < len(evd) else "9999"
                seq += [(t, dd) for dd in tg.get(t, ()) if d <= dd < nx and (dd == d or ev.get(dd) is None)]
            mins, prod = list(before.get(p, [])), list(bprod.get(p, []))
            n, ab, ql, dl, first, lastd, hist = 0, 0, 0, 0, None, None, []
            Y = [dd in pd_ for _, dd in seq]
            for i, (t, d) in enumerate(seq):
                z = li.get(d)
                m10 = float(np.mean(mins[-10:])) if len(mins) >= 5 else np.nan
                ref = float(np.mean(prod[-10:])) if len(prod) >= 5 else np.nan
                if z is not None or n:
                    if n == 0:
                        ab += 1
                        first, hist = None, []
                    rows.append((s, p, t, d, f"{p}#{s}#{ab}", z.status if z is not None else "none", (z.sday if z is not None else None),
                                 kind(z.reason) if z is not None else "none", z.reason if z is not None else "", n,
                                 sum(h in ("Doubtful",) for h in hist), sum(h == "Questionable" for h in hist), hist[-1] if hist else "", m10, ref,
                                 pd_[d][1] if d in pd_ else np.nan, pd_[d][2] if d in pd_ else np.nan,
                                 *[(Y[i + a] if i + a < len(Y) else None) for a in range(6)],
                                 [x[1] for x in seq[i:i + 6]]))
                if d in pd_:
                    mins.append(pd_[d][1]); prod.append(pd_[d][2])
                    n, hist = 0, []
                else:
                    n += 1
                    hist.append(z.status if z is not None else "none")
        print(s, len(rows), flush=True)
    h = pd.DataFrame(rows, columns=["season", "pid", "team", "d", "ab", "status", "sday", "kind", "reason", "n", "dbt", "qst", "prev", "m10", "ref", "min", "prod",
                                    "y0", "y1", "y2", "y3", "y4", "y5", "days"])
    nys = set(zip(sub.team, sub.game_date))
    h["unfiled"] = [x in nys for x in zip(h.team, h.d)]
    h.to_pickle("hist.pkl")
    return h


if __name__ == "__main__":
    h = build()
    q = h[h.m10 >= 15]
    print(len(h), len(q), q.pid.nunique(), q.ab.nunique())
    print(q.groupby(["status", "season"]).y0.agg(["size", lambda v: np.mean(v.astype(float))]).unstack().round(3).to_string())
    print("day-before listing"); print(q.groupby(["sday", "season"]).y0.agg(["size", lambda v: np.mean(v.astype(float))]).unstack().round(3).to_string())
    print(q.groupby("kind").size().to_string())
