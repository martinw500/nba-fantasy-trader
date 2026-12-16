"""ESPN's near dates this season, every 20+ minute NBA player: games the model expected in the next 7 days against games
played, by how long he'd been out. .venv/bin/python bt_dates.py   (~1 min)"""
import numpy as np, pandas as pd, model
from bt_league import files, BOX, G
from bt_real import boot
fmt = lambda b, k=1, n=2: f"{k*b[0]:+.{n}f} [{k*b[1]:+.{n}f}, {k*b[2]:+.{n}f}]"
last, rows, seen = G.GAME_DATE.max().date().isoformat(), [], set()
tg = {t: np.sort(x.unique()) for t, x in G.groupby("TEAM_ABBREVIATION").GAME_DATE}
gl = {k: np.sort(x.to_numpy()) for k, x in G.groupby("key").GAME_DATE}
for f, s in files():
    d = s["from"]
    if d in seen: continue
    seen.add(d)
    lg = model.replay(f)
    for k, i in lg.inj.items():
        r = i.get("return") or ""
        if not d < r <= model.shift(d, 7) or k not in lg.p_week.index or lg.p_week.at[k, "MIN"] < 20 or lg._late(k) is None: continue
        ds = [x for x in lg.sched.get(lg.nba.get(k), ()) if r <= x <= min(model.shift(r, 7), last)]
        if not ds: continue
        q = lg._late(k); rate = float(lg._rw[k])
        before = gl.get(k, np.array([], "datetime64[ns]")); before = before[before < np.datetime64(d)]
        T = tg.get(lg.nba.get(k), np.array([], "datetime64[ns]")); T = T[T < np.datetime64(d)]
        missed = int((T > before[-1]).sum()) if len(before) else 99
        for j, x in enumerate(ds[:3], 1):
            rows.append((k, d, i.get("status"), r, j, missed, rate * (1 - q ** j), x in BOX and k in BOX[x].index))
R = pd.DataFrame(rows, columns=["key", "day", "status", "ret", "j", "missed", "exp", "got"])
U = R.sort_values("day").groupby(["key", "ret", "j"]).tail(1)  # each date once: the last feed before it
print(f"{R.key.nunique()} players, {U.drop_duplicates(['key','ret']).shape[0]} ESPN dates, feeds {R.day.min()} to {R.day.max()}")
for nm, x0 in (("all", U), ("status O", U[U.status == "O"]), ("status DTD", U[U.status == "DTD"])):
    print(nm)
    for lab, lo, hi in (("missed 0-2", 0, 2), ("3-5", 3, 5), ("6-10", 6, 10), ("11+", 11, 98), ("none yet this season", 99, 99)):
        x = x0[x0.missed.between(lo, hi)]
        if len(x): print(f"  {lab:20} {x.key.nunique():3} players {len(x):4} games: expected {x.exp.mean():.2f} played {x.got.mean():.2f}; difference {fmt(boot(x.got - x.exp, x.key), 1, 2)}; game 1 {x[x.j==1].exp.mean():.2f} -> {x[x.j==1].got.mean():.2f}")
for k in ("lamelo ball", "damian lillard", "brandon ingram"):
    x = R[(R.key == k) & (R.j == 1)]
    print(k, [(a[5:], b[5:], m) for a, b, m in zip(x.day, x.ret, x.missed)][::3])
