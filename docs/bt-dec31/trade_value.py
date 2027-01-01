"""Dec 31 (Martin: "double check as much as possible for trade value like run simulations"): do the model's trade numbers
come true? 2022-23 to 2025-26. On Mondays through the season, 12-team leagues drafted off that Monday's lines; random
1-1, 2-1, 1-2, 2-2, 3-2 and 2-3 trades scored the app's way (both rosters updated, drops and pickups, missed games half
covered at the waiver line, win % = share of categories vs the other 11) on what was known that Monday, then scored again
on what every player really did the rest of the season. Each variant picks nothing: same trades, same rosters.
Run from the repo root (~1 min): python docs/bt-dec31/trade_value.py"""
import os, sys; sys.path.insert(0, ".")
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
import backtest, model
model.HEAL_MISS = 10 ** 9  # the rule before Dec 31: the variants below add it back themselves

SEASONS = ("2022-23", "2023-24", "2024-25", "2025-26")
T, G, CATS = "TEAM_ABBREVIATION", model.GAMES_WEEK, model.CATS
SHAPES, PER, LEAGUES = ((1, 1), (2, 1), (1, 2), (2, 2), (3, 2), (2, 3)), 60, 3

def runs(past, keys, team):
    """(longest run of his team's games missed, games played since it ended) for each player."""
    days, mine, out = {t: sorted(v) for t, v in past.groupby(T).GAME_DATE.unique().items()}, past.groupby("key").GAME_DATE.agg(set), []
    for k in keys:
        seq = [d in mine.get(k, ()) for d in days.get(team[k], [])]
        L = end = n = 0
        for j, p in enumerate(seq):
            if p:
                if n > L: L, end = n, j
                n = 0
            else: n += 1
        out.append((L, sum(seq[end:])))
    return np.array(out, float).T

def season(s):
    backtest.use(s)
    g, base, pre, keys, weeks, actual, _, first = backtest.season_setup()
    info, res, rng = [], [], np.random.default_rng(int(s[:4]))
    for _ in backtest.team_weeks(leagues=1, info=info, season=True): pass
    zs = lambda line: model.zscores(line.dropna(subset=["MIN"]), 156).sum(axis=1).reindex(keys)
    for i in info:
        w = i["w"]
        if w < 4 or w > max(weeks) - 5 or w % 2: continue
        past, rest, team = g[g.week < w], g[g.week >= w], dict(zip(keys, i["team"]))
        fast, av = backtest.projections(g, base, pre, keys, w)
        line = pd.DataFrame(i["M"] / av[:, None], keys, model.RAW)
        monday = i["week1"] + pd.Timedelta(weeks=w)
        share = np.ones(len(keys))
        for k, back in i["back"].items():
            left = i["days"][team[k]]; left = left[left >= monday]
            share[i["idx"][k]] = (left >= back).mean() if len(left) else 0
        cur = past.groupby("key").GAME_ID.nunique().reindex(keys).fillna(0).to_numpy()
        games = pd.Series(i["team"]).map(past.groupby(T).GAME_DATE.nunique()).fillna(0).to_numpy()
        best = base.GP.reindex(keys)
        long, back = runs(past, keys, team)
        ok = (long >= 10) & (back >= 10)                                                # one long absence, healed: counted at weight x
        heal = lambda x: np.where(ok, model.availability(best, pd.Series(cur, keys), pd.Series(games - long * (1 - x), keys)).to_numpy(), av)
        std = past.groupby("key")[model.RAW].mean().reindex(keys).fillna(0)          # plain season averages
        left_n = pd.Series(i["team"]).map(rest.groupby(T).GAME_DATE.nunique()).fillna(1).to_numpy()
        real = rest.groupby("key")[model.RAW].sum().reindex(keys).fillna(0).to_numpy() / left_n[:, None] * G
        rate = (rest.groupby("key").GAME_ID.nunique().reindex(keys).fillna(0).to_numpy() / left_n).clip(max=1)
        v = zs(fast.assign(**line)) ; v = v.where((share > 0.25) & (cur > 0))          # his value that Monday; out for the year or not yet seen: nobody's
        pool = fast[v.notna() & fast.MIN.notna()]
        flat = np.full(len(keys), np.nanmean(av[v.rank(ascending=False).to_numpy() <= 156]))
        for lg in range(LEAGUES):
            teams = backtest.draft(pool.assign(**line.loc[pool.index]), 1000 * w + lg)
            on = {k for t in teams for k in t}
            fa = [k for k in v.sort_values(ascending=False).index if k not in on and v.notna()[k]][:5]
            fi = [i["idx"][k] for k in fa]; lv = line.to_numpy()[fi].mean(0)          # the waiver line, a game
            W = lambda L, a: G * ((a * share)[:, None] * L + model.FILL * (1 - a * share)[:, None] * lv)
            P = {"shipped": W(line.to_numpy(), av), "healed": W(line.to_numpy(), heal(0.5)), "healed, not counted": W(line.to_numpy(), heal(0)), "past misses ignored": W(line.to_numpy(), flat),
                 "season averages": W(std.to_numpy(), flat), "real": real + model.FILL * G * (1 - rate)[:, None] * lv}
            I = [[i["idx"][k] for k in t] for t in teams]; val = v.to_numpy()
            trades = []
            for a, b in SHAPES:
                for _ in range(PER):
                    x, y = rng.choice(12, 2, replace=False)
                    gi, ge = list(rng.choice(I[x], a, replace=False)), list(rng.choice(I[y], b, replace=False))
                    def after(own, out, inn, used):
                        r = [k for k in own if k not in out]; n = len(r) + len(inn) - len(own)
                        for _ in range(max(n, 0)): r.remove(min(r, key=lambda k: val[k]))
                        return r + inn + [f for f in fi if f not in used][:max(-n, 0)]
                    mx = after(I[x], gi, ge, ()); my = after(I[y], ge, gi, mx)
                    trades.append((x, y, mx, my, a, b, any(share[k] < 1 for k in ge), any(long[k] >= 10 and back[k] >= 10 for k in gi + ge)))
            row = pd.DataFrame([(s, w, lg, f"{a}-{b}", o, h) for *_, a, b, o, h in trades], columns=["season", "week", "lg", "shape", "out", "healed"])
            for name, M in P.items():
                V = np.stack([M[t].sum(0) for t in I]); O0, O1, A1 = [], [], []
                for x, y, mx, my, *_ in trades:
                    oth = [t for t in range(12) if t != x]
                    O0.append(V[oth]); z = V.copy(); z[y] = M[my].sum(0); O1.append(z[oth]); A1.append(M[mx].sum(0))
                win = lambda A, O: 100 * model.cat_probs(A[:, None], np.stack(O), CATS).mean((1, 2))
                row["d " + name] = win(np.stack(A1), O1) - win(np.stack([V[t[0]] for t in trades]), O0)
            res.append(row)
    return pd.concat(res)

if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex:
        d = pd.concat(ex.map(season, SEASONS), ignore_index=True)
    if os.environ.get("OUT"): d.to_pickle(os.environ["OUT"])
    y, names = d["d real"], [c[2:] for c in d.columns if c.startswith("d ") and c != "d real"]
    cl = d.season + d.week.astype(str) + "-" + d.lg.astype(str)
    print(f"{len(d)} trades, {cl.nunique()} leagues; real change: sd {y.std():.2f} win-% points")
    subs = {"all": d.week > 0, "close calls (shipped within 2)": d["d shipped"].abs() < 2, "getting a player who's out": d.out, "a healed 10+ absence in it": d.healed,
            "3-2": d["shape"] == "3-2", **{s: d.season == s for s in SEASONS}}
    for label, m in subs.items():
        print(f"\n{label} ({m.sum()})")
        for n in names:
            p, r = d["d " + n][m], y[m]; big = p.abs() >= 1
            print(f"  {n:21s} corr {np.corrcoef(p, r)[0, 1]:.3f}  slope {np.polyfit(p, r, 1)[0]:.2f}  error {np.sqrt(((p - r) ** 2).mean()):.3f}  right way {100 * ((p > 0) == (r > 0)).mean():.1f}%, when it says 1+ {100 * ((p > 0) == (r > 0))[big].mean():.1f}%")
    print("\nshipped, by what it said: n, said, really happened (sd), came out a gain")
    b = pd.cut(d["d shipped"], [-99, -4, -2, -1, -.5, 0, .5, 1, 2, 4, 99])
    print(pd.DataFrame({"n": y.groupby(b, observed=True).size(), "said": d["d shipped"].groupby(b, observed=True).mean(), "really": y.groupby(b, observed=True).mean(),
                        "sd": y.groupby(b, observed=True).std(), "gain %": 100 * (y > 0).groupby(b, observed=True).mean()}).round(2).to_string())
    u = [x.to_numpy() for _, x in d.assign(a=(d["d shipped"] - y) ** 2, h=(d["d healed"] - y) ** 2, h0=(d["d healed, not counted"] - y) ** 2, f=(d["d past misses ignored"] - y) ** 2, v=(d["d season averages"] - y) ** 2).groupby(d.season + d.week.astype(str))[["a", "h", "h0", "f", "v"]]]
    r = np.random.default_rng(0); B = np.array([np.concatenate([u[i] for i in r.integers(0, len(u), len(u))]).mean(0) for _ in range(500)])
    for j, n in enumerate(names[1:], 1): print(f"squared error vs shipped, {n}: {100 * (B[:, j] / B[:, 0] - 1).mean():+.2f}% (95% {np.percentile(100 * (B[:, j] / B[:, 0] - 1), 2.5):+.2f} to {np.percentile(100 * (B[:, j] / B[:, 0] - 1), 97.5):+.2f})")
