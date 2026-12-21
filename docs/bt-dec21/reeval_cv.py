"""Dec 21: RETURN_LATE for a re-evaluation note, held out by player: every daily feed (the rows returns() fits on).
PYTHONPATH=. .venv/bin/python docs/bt-dec21/reeval_cv.py"""
import glob, json, re
import numpy as np, pandas as pd, model
lg = model.load(); done = lg.logs.GAME_DATE.max().date().isoformat()
played = set(zip(lg.logs.key, lg.logs.GAME_DATE.dt.date.astype(str))); x = []
for f in sorted(glob.glob(str(model.DATA / "injuries_2026-*.json"))):
    day = f[-15:-5]
    for n, i in json.load(open(f)).items():
        k, r, note = lg.find(n, strict=False), i.get("return") or "", i.get("note", "")
        if k not in lg.p.index or r <= day or i.get("status") != "O" or model.REST.search(note) or model.LISTED.search(note) or lg.p_week.at[k, "MIN"] < 15: continue
        for j, g in enumerate([g for g in lg.sched.get(lg.nba.get(k), ()) if r <= g <= done][:4], 1):
            x.append((n, day, r, j, (k, g) in played, float(lg.rate[k]), bool(re.search("re-?evaluat", note, re.I))))
x = pd.DataFrame(x, columns=["player", "day", "ret", "j", "y", "rate", "re"])
Q = np.linspace(.05, .95, 91)
ll = lambda z, q: np.where(z.y, np.log(np.clip(z.rate * (1 - q ** z.j), 1e-9, 1)), np.log(np.clip(1 - z.rate * (1 - q ** z.j), 1e-9, 1)))
fit = lambda z: Q[int(np.argmax([ll(z, q).sum() for q in Q]))]
rng = np.random.default_rng(1)
for lab, z in (("every daily feed", x), ("each date's last feed", x.sort_values("day").groupby(["player", "ret", "j"]).last().reset_index())):
    a, b = z[z.re], z[~z.re]
    print(f"\n{lab}: re-evaluated {len(a)} rows, {a.player.nunique()} players: played {a.groupby('j').y.mean().round(2).to_dict()}, q {fit(a):.2f}; others {b.groupby('j').y.mean().round(2).to_dict()} q {fit(b):.2f}")
    d = []
    for p in a.player.unique():
        q = fit(a[a.player != p]); t = a[a.player == p]
        d.append((ll(t, q).sum() - ll(t, .62).sum(), len(t)))
    d = np.array(d); bs = [(s := d[rng.integers(0, len(d), len(d))])[:, 0].sum() / s[:, 1].sum() for _ in range(4000)]
    print(f"  held out by player, log likelihood a row over 0.62: {d[:,0].sum()/d[:,1].sum():+.4f} (90% {np.quantile(bs,.05):+.4f} to {np.quantile(bs,.95):+.4f}), better for {(d[:,0]>0).sum()} of {len(d)} players")
    for q in (.7, .75, .8): print(f"  fixed {q}: {(ll(a,q)-ll(a,.62)).mean():+.4f}")
