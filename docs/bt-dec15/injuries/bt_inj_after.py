"""Q2/Q5 on the long history: after a listing for tonight, what share of his NEXT games he plays, and what the model says."""
import numpy as np, pandas as pd
import model
from bt_inj_hist import SEASONS

rng = np.random.default_rng(1)


def load():
    h = pd.read_pickle("hist.pkl")
    g = pd.concat([pd.read_csv(f"data/gamelogs_{s}.csv", usecols=["PLAYER_ID", "GAME_DATE", "TEAM_ABBREVIATION"]).assign(season=s)
                   for s in ["2019-20", "2020-21", *SEASONS]])
    g["GAME_DATE"] = g.GAME_DATE.astype(str).str[:10]
    gp = g.groupby(["PLAYER_ID", "season"]).size()
    order = ["2019-20", "2020-21", *SEASONS]
    full = {"2019-20": 72, "2020-21": 72}
    best = {}
    for s in SEASONS:
        i = order.index(s)
        a = pd.concat([gp.xs(q, level="season") * 82 / full.get(q, 82) for q in order[i - 2:i]], axis=1).max(axis=1)
        best.update({(p, s): v for p, v in a.items()})
    h["best"] = [best.get(x, np.nan) for x in zip(h.pid, h.season)]
    G = {k: np.sort(v.GAME_DATE.unique()) for k, v in g.groupby(["season", "TEAM_ABBREVIATION"])}
    M = {k: np.sort(v.GAME_DATE.to_numpy()) for k, v in g.groupby(["season", "PLAYER_ID"])}
    h["tgp"] = [np.searchsorted(G[s, t], d) for s, t, d in zip(h.season, h.team, h.d)]
    h["gp"] = [np.searchsorted(M.get((s, p), np.array([], dtype=str)), d) for s, p, d in zip(h.season, h.pid, h.d)]
    h["rate"] = model.availability(h.best, h.gp, h.tgp)
    for j in range(6):
        h[f"y{j}"] = pd.to_numeric(h[f"y{j}"].map({True: 1.0, False: 0.0}))
    return h[(h.m10 >= 15) & ~h.unfiled].reset_index(drop=True)


def boot(x, cols, B=400):
    """95% interval of means, resampling players."""
    g = x.groupby("pid")[cols].agg(["sum", "count"])
    s, c = (g.xs(k, level=1, axis=1).to_numpy(float) for k in ("sum", "count"))
    i = rng.integers(0, len(g), (B, len(g)))
    return np.nanpercentile(s[i].sum(1) / c[i].sum(1), [2.5, 97.5], axis=0)


def tab(x, by, js=(0, 1, 2, 3, 4), mod=None):
    out = []
    for i, y in x.groupby(by, observed=True):
        lo, hi = boot(y, [f"y{j}" for j in js])
        out.append({"": i, "n": len(y), "players": y.pid.nunique(), **{f"g+{j}": f"{y[f'y{j}'].mean():.2f} ({a:.2f}-{b:.2f})" for j, a, b in zip(js, lo, hi)},
                    "rate": round(y.rate.mean(), 2)})
    return pd.DataFrame(out).to_string(index=False)


if __name__ == "__main__":
    h = load()
    H = h[h.season != "2026-27"]
    nb = [-1, 0, 1, 2, 4, 8, 15, 200]
    inj = H[~H.kind.isin(["gleague", "susp", "personal", "rest", "covid", "none"])]
    print("2021-26, injuries only, 15+ min players. Status before tonight (g+0) -> his next games; 'rate' = what the model gives each later game after a listing")
    print(tab(inj, "status"))
    for s in ("Doubtful", "Questionable", "Out"):
        x = inj[inj.status == s]
        print(f"\n{s}, by games already missed"); print(tab(x, pd.cut(x.n, nb)))
        print(f"{s}, by season"); print(tab(x, "season"))
    print("\nthis season (test)"); x = h[(h.season == "2026-27") & ~h.kind.isin(["gleague", "susp", "personal", "rest", "covid", "none"])]
    print(tab(x, "status")); print(tab(x[x.status == "Doubtful"], pd.cut(x[x.status == "Doubtful"].n, [-1, 0, 2, 200])))
    print("\nOut, by injury, games missed 0-4"); x = inj[(inj.status == "Out") & (inj.n <= 4)]; print(tab(x, "kind"))
