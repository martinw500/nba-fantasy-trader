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
last = x.sort_values("feed").groupby(["player", "ret", "j"]).last().reset_index()
O = lambda d, a, q: (d.rate * (1 - a * q ** (d.j - 1))).clip(.02, .98)
for lab, d in (("every day's feed (what the app reads)", x), ("last feed before each date", last)):
    print("\n==", lab)
    for s, z in [("DTD", d[d.status == "DTD"]), ("O", d[(d.status == "O") & ~d.reeval]), ("O re-evaluated", d[(d.status == "O") & d.reeval])]:
        best = min(((ll(O(z, a, q), z.played), a, q) for a in np.arange(.2, 1, .04) for q in np.arange(.5, 1, .04)))
        ids = z.player.unique(); by = {k: v for k, v in z.groupby("player")}; r = np.random.default_rng(0)
        b = [(lambda w: ll(w.old, w.played) - ll(w.new, w.played))(pd.concat([by[i] for i in r.choice(ids, len(ids))])) for _ in range(80)]
        print(f"{s}: {len(z)} rows, {len(ids)} players; old {ll(z.old, z.played):.4f} new {ll(z.new, z.played):.4f} (gain 90%: {np.quantile(b,.05):+.4f} to {np.quantile(b,.95):+.4f}); best here {best[0]:.4f} a {best[1]:.2f} q {best[2]:.2f}")
        print(z.groupby("j")[["played", "old", "new"]].mean().round(2).T.to_string())
