"""Dec 31 (AI GM note: Ingram 0.67 after one healed 15-game absence): does availability() underrate a player back from
one long absence? mondays_played() plus each player's runs of missed games. Run from the repo root (~1 min):
python docs/bt-dec31/absence.py"""
import sys; sys.path.insert(0, ".")
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd
import backtest, model
model.HEAL_MISS = 10 ** 9  # the rule before Dec 31: the variants below add it back themselves

SEASONS = ("2022-23", "2023-24", "2024-25", "2025-26")
T = "TEAM_ABBREVIATION"

def season(s):
    d, g = backtest.mondays_played(s), backtest.logs(s)
    d = d[(d.out == 0) & d.best.notna()].rename_axis("key").reset_index()
    first, rows = g.sort_values("GAME_DATE").groupby("key")[T].first(), []
    for w, x in d.groupby("week"):
        past = g[g.week < w]
        team = past.sort_values("GAME_DATE").groupby("key")[T].last().combine_first(first)
        days, mine = {t: sorted(v) for t, v in past.groupby(T).GAME_DATE.unique().items()}, past.groupby("key").GAME_DATE.agg(set)
        for k in x.key:
            runs, n, since = [], 0, 0
            for day in days[team[k]]:
                if day in mine.get(k, ()):
                    if n: runs.append(n)
                    n, since = 0, since + 1
                else:
                    if n == 0: last = since
                    n += 1
            # games he's missed since the longest absence ended, and played since
            i, seq = 0, [day in mine.get(k, ()) for day in days[team[k]]]
            L = max(runs, default=0); end = 0; n = 0
            for j, p in enumerate(seq):
                n = 0 if p else n + 1
                if L and n == L: end = j + 1
            rows.append((L, sum(runs) - L, sum(seq[end:]) if L else sum(seq), len(seq) - end if L else len(seq)))
    d[["long", "other", "back", "since"]] = rows
    return d

if __name__ == "__main__":
    with ProcessPoolExecutor(4) as ex:
        d = pd.concat(ex.map(season, SEASONS), ignore_index=True)
    A = lambda played, games: model.availability(d.best, played, games)
    d["p"] = A(d.played, d.games)
    def boot(x, n=1000):  # by player-season: his Mondays aren't independent
        u = x.assign(e=x.left * (x.p - x.y)).groupby(["season", "key"])[["e", "left"]].sum().to_numpy()
        r = np.random.default_rng(0); b = [(lambda z: z[:, 0].sum() / z[:, 1].sum())(u[r.integers(0, len(u), len(u))]) for _ in range(n)]
        return np.percentile(b, [2.5, 97.5])
    G = {"everyone": d.week > 0, "no game missed": d.long == 0,
         "longest 5-9, few others (<=3)": d.long.between(5, 9) & (d.other <= 3), "longest 10+, few others (<=3)": (d.long >= 10) & (d.other <= 3),
         "longest 10+, back 10+ games (Ingram)": (d.long >= 10) & (d.other <= 3) & (d.back >= 10),
         "  same, weeks 8-14": (d.long >= 10) & (d.other <= 3) & (d.back >= 10) & d.week.between(8, 14),
         "longest 10+, back 1-9": (d.long >= 10) & (d.other <= 3) & (d.back < 10), "5+ missed, no run of 5": (d.long < 5) & (d.other + d.long >= 5)}
    print(f"{'group':40s}{'n':>6}{'plyrs':>6}{'guess':>7}{'played':>7}{'gap':>7}  95%               by season")
    for name, m in G.items():
        x = d[m]; f = lambda x, c: (x[c] * x.left).sum() / x.left.sum(); lo, hi = boot(x)
        print(f"{name:40s}{len(x):6d}{x.groupby(['season', 'key']).ngroups:6d}{f(x,'p'):7.3f}{f(x,'y'):7.3f}{f(x,'p')-f(x,'y'):+7.3f}  ({lo:+.3f}, {hi:+.3f})  "
              + " ".join(f"{f(z,'p')-f(z,'y'):+.3f}" for _, z in x.groupby("season")))
    print("\none long absence (min games) counted at weight w: squared error x1000, each season, then the 10+ group's gap")
    err = lambda p, m: 1000 * (d.left * (p - d.y) ** 2)[m].sum() / d.left[m].sum()
    V = {("shipped", 1): d.p}
    for cut in (5, 10):
        for w in (0.75, 0.5, 0.25, 0):
            c = d.long.where(d.long >= cut, 0) * (1 - w); V[cut, w] = A(d.played, d.games - c)
    ing = G["longest 10+, back 10+ games (Ingram)"]
    for k, p in V.items():
        print(f"{str(k):16s} all {err(p, d.week > 0):.2f} | " + " ".join(f"{err(p, d.season == s):.2f}" for s in SEASONS)
              + f" | Ingram group {err(p, ing):.2f}, gap {((p - d.y) * d.left)[ing].sum() / d.left[ing].sum():+.3f}")
    for s in SEASONS:
        b = min(V, key=lambda k: err(V[k], d.season != s)); print(f"held out {s}: best on the others {b}: {err(V[b], d.season == s):.2f} vs shipped {err(V['shipped', 1], d.season == s):.2f}")
    print("\nthe long absence (10+) counted at weight w only once he's been back 10+ games (healed): squared error x1000")
    H = {("shipped", 1): d.p, **{("healed", w): A(d.played, d.games - d.long.where((d.long >= 10) & (d.back >= 10), 0) * (1 - w)) for w in (0.75, 0.5, 0.25, 0)}}
    for k, p in H.items():
        print(f"{str(k):16s} all {err(p, d.week > 0):.2f} | " + " ".join(f"{err(p, d.season == s):.2f}" for s in SEASONS)
              + " | healed 10+ only: " + " ".join(f"{err(p, (d.season == s) & (d.long >= 10) & (d.back >= 10)):.2f}" for s in SEASONS))
    for s in SEASONS:
        b = min(H, key=lambda k: err(H[k], d.season != s)); print(f"held out {s}: best on the others {b}: {err(H[b], d.season == s):.2f} vs shipped {err(H['shipped', 1], d.season == s):.2f}")
    # what is Ingram's number under it: best past season 78, 16 of 33, a 15-game absence
    for w in (1, 0.75, 0.5, 0.25, 0):
        print("Ingram at weight", w, round(float(model.availability(pd.Series([78.]), pd.Series([16.]), 33 - 15 * (1 - w)).iloc[0]), 3))
