"""RETURN_LATE on archived ESPN pages with the engine's own availability per player; each season held out of its fit."""
import os, sys, itertools
sys.path.insert(0, os.getcwd()); sys.argv = ["x"]
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    exec(open(".worktrees/bt/espn_dates.py").read())
import backtest as bt
u = u.reset_index(drop=True)
rate = np.zeros(len(u))
for (s, pg), z in u.groupby(["season", "page"]):
    sn = f"{s}-{(s+1)%100:02d}"; g = model.gamelogs(sn); past = g[g.GAME_DATE < pd.Timestamp(pg)]
    base = model.baseline(model.fetch(f"{s-1}-{s%100:02d}"), model.fetch(f"{s-2}-{(s-1)%100:02d}"))
    ks = pd.Index(z.k); cur = past.groupby("key").size().reindex(ks).fillna(0)
    team = past.sort_values("GAME_DATE").groupby("key").TEAM_ABBREVIATION.last()
    gm = (team.map(past.groupby("TEAM_ABBREVIATION").GAME_DATE.nunique()).reindex(ks).astype(float).fillna(0)) - model.healed(past).reindex(ks).fillna(0)
    gm = np.maximum(gm, cur)
    rate[z.index] = np.asarray(model.availability(base.GP.reindex(ks), cur, gm), float)
u["rate"] = np.where(np.isfinite(rate), rate, 0.75)
J = np.arange(1, 5); Y = np.array(u.g.tolist(), float); R = u.rate.to_numpy()[:, None]; S = u.season.to_numpy()
ll = lambda p, m: -np.mean(np.where(Y[m] > 0, np.log(p), np.log(1 - p)))
P = lambda a, q, m: np.clip(R[m] * (1 - a * q ** (J - 1)), 1e-4, 1 - 1e-4)
qs = np.round(np.arange(.3, .99, .02), 2)
def best(m, two): return min(((ll(P(a, q, m), m), a, q) for q in qs for a in (qs if two else [q])))[1:]
print("rows", u.groupby(["season", "st"]).size().to_dict(), "mean rate", u.rate.mean().round(3))
rv = u.reev.to_numpy()
for st, now in (("O", .62), ("DTD", .4)):
    M = (u.st == st).to_numpy()
    print(f"\n{st}: played", (100 * Y[M].mean(0)).round(), "model now", (100 * P(now, now, M).mean(0)).round(), "| all seasons: one q", best(M, False), "two", best(M, True))
    for s in sorted(set(S)):
        t, h = M & (S != s), M & (S == s)
        if h.sum() < 20: continue
        b1, b2 = best(t, False), best(t, True); row = [ll(P(now, now, h), h), ll(P(*b1, h), h), ll(P(*b2, h), h)]
        if st == "O":
            br, bn = best(t & rv, True), best(t & ~rv, True); p = np.where(rv[h][:, None], P(*br, h), P(*bn, h)); row.append(ll(p, h)); b2 = (b2, "reeval", br, "other", bn)
        print(s, h.sum(), "log loss now / one q / two / + re-evaluated split", np.round(row, 4), b1, b2)
