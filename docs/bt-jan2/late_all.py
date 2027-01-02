"""This season's own daily feeds (not in the fit): the old rule against the new one, each date's last feed before it."""
import glob, json, os, re, sys
sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd, model
lg = model.load(); played = set(zip(lg.logs.key, lg.logs.GAME_DATE.dt.date.astype(str))); done = lg.logs.GAME_DATE.max().date().isoformat(); x = []
for f in sorted(glob.glob("data/injuries_20*-*.json")):
    day = f[-15:-5]
    for n, i in json.load(open(f)).items():
        k, r = lg.find(n, strict=False), i.get("return") or ""; note = i.get("note", "")
        if k not in lg.p.index or r <= day or i.get("status") not in ("O", "DTD") or model.REST.search(note) or model.LISTED.search(note) or lg.p_week.at[k, "MIN"] < 15: continue
        for j, d in enumerate([d for d in lg.sched.get(lg.nba.get(k), ()) if r <= d <= done][:4], 1):
            x.append((n, day, i["status"], j, (k, d) in played, float(lg.rate[k]), r, bool(model.REEVAL.search(note))))
x = pd.DataFrame(x, columns="player feed status j played rate ret reeval".split())
old = {"O": .62, "DTD": .4}
x["old"] = [r * (1 - old[s] ** j) for r, s, j in zip(x.rate, x.status, x.j)]
x["new"] = [r * (1 - model.still_out(model.RETURN_LATE["re-evaluated" if v and s == "O" else s], j)) for r, s, j, v in zip(x.rate, x.status, x.j, x.reeval)]
x["two"] = [r * (1 - model.still_out(model.RETURN_LATE[s], j)) for r, s, j in zip(x.rate, x.status, x.j)]
for c in ("old", "new", "two"): x[c] = x[c].clip(.02, .98)
x["rate"] = x.rate.clip(.02, .98)
ll = lambda p, y: -np.log(np.where(y, p, 1 - p)).mean()
import contextlib, io
now = x[["status", "j", "played", "rate", "reeval"]].assign(season=2026, w=1.0)
B = io.StringIO()
with contextlib.redirect_stdout(B):
    exec(open(".worktrees/bt/late_fit.py").read().split("ll = lambda p, m")[0])
old_ = pd.DataFrame([(r.st, j, bool(v), r.rate, r.reev, r.season) for r in u.itertuples() for j, v in enumerate(r.g, 1)], columns=["status", "j", "played", "rate", "reeval", "season"])
d = pd.concat([now.drop(columns="w"), old_]); d["rate"] = d.rate.clip(.02, .98)
d["kind"] = np.where((d.status == "O") & d.reeval, "re-evaluated", d.status)
L = lambda z, a, q: -np.log(np.where(z.played, p := (z.rate * (1 - a * q ** (z.j - 1))).clip(.02, .98), 1 - p)).mean()
for kind, o in (("DTD", .4), ("O", .62), ("re-evaluated", .62)):
    Z = {s: v for s, v in d[d.kind == kind].groupby("season")}
    grid = [(a, q) for a in np.round(np.arange(.2, .9, .02), 2) for q in np.round(np.arange(.5, .99, .02), 2)]
    T = {s: np.array([L(v, a, q) for a, q in grid]) for s, v in Z.items()}
    was = {s: L(v, o, o) for s, v in Z.items()}
    al = int(np.argmin(sum(T.values())))
    print(kind, "all four seasons:", grid[al], {s: (len(v), round(was[s], 4), round(T[s][al], 4)) for s, v in Z.items()})
    for s in Z:
        b = int(np.argmin(sum(T[t] for t in T if t != s))); print("   held out", s, grid[b], "old", round(was[s], 4), "new", round(T[s][b], 4), "better" if T[s][b] < was[s] else "WORSE")
