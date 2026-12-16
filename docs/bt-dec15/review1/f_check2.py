"""fix_week_minutes, my own netting: last 3 games he played before the day (from the table's own earlier rows of his:
actual minutes less that game's known lift lk_MIN), fringe 157-400, next game. Weight fitted on the other seasons and the
diff's 0.4; 95% interval resampling days. Leak plant: the same with the game itself counted in."""
import sys
from rv import *
seasons = sys.argv[1:] or ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
parts = []
for s in seasons:
    t = pd.read_pickle(f"../factors/tab_{s}.pkl")[["key", "D", "gid", "rank", "played", "w_MIN", "lk_MIN", "a_MIN"]].assign(season=s)
    t["D"] = pd.to_datetime(t.D)
    t = t.sort_values(["key", "D"]).reset_index(drop=True)
    p = t[t.played == 1].copy()
    p["net"] = p.a_MIN - p.lk_MIN
    # last 3 played games strictly before this row's day
    p["n3"] = p.groupby("key").net.transform(lambda v: v.shift(1).rolling(3, min_periods=3).mean())
    p["n3_leak"] = p.groupby("key").net.transform(lambda v: v.rolling(3, min_periods=3).mean())
    p["d_prev"] = p.groupby("key").D.shift(1)
    parts.append(p)
T = pd.concat(parts)
assert (T.d_prev.dropna() < T.loc[T.d_prev.notna(), "D"]).all()  # previous game strictly earlier
F = T[(T["rank"] > 156) & (T["rank"] <= 400)].dropna(subset=["n3"])
F["base"] = F.w_MIN + F.lk_MIN
def gain(d, w, col):
    e0 = ((d.base - d.a_MIN) ** 2).mean(); e1 = ((d.base + w * (d[col] - d.w_MIN) - d.a_MIN) ** 2).mean()
    return 100 * (e0 - e1) / e0
ws, rng = np.round(np.arange(0, 1.01, 0.05), 2), np.random.default_rng(0)
for col in ("n3", "n3_leak"):
    print(f"\n{col}  (fringe 157-400, next game, % of squared minutes error removed)")
    for s in seasons:
        tr, te = F[(F.season != s) & (F.season != "2026-27")], F[F.season == s]
        w = ws[np.argmax([gain(tr, w, col) for w in ws])]
        days = te.D.unique(); bs = [gain(te[te.D.isin(rng.choice(days, len(days)))], 0.4, col) for _ in range(300)]
        print(f"  {s}: fit w={w:.2f} held-out {gain(te, w, col):+.2f}% | at 0.4 {gain(te, 0.4, col):+.2f}% [{np.percentile(bs, 2.5):+.2f}, {np.percentile(bs, 97.5):+.2f}] n={len(te)}")
R = T[(T["rank"] <= 156)].dropna(subset=["n3"]).assign(base=lambda d: d.w_MIN + d.lk_MIN)
print("\nregulars (top 156) at 0.4:", {s: round(gain(R[R.season == s], 0.4, "n3"), 2) for s in seasons})
# the diff's code takes tail(3) with no minimum: rows with only 1 or 2 earlier games
parts2 = []
for p in parts:
    p = p.copy()
    p["k"] = p.groupby("key").cumcount()  # earlier games of his in the table
    p["nk"] = p.groupby("key").net.transform(lambda v: v.shift(1).rolling(3, min_periods=1).mean())
    parts2.append(p)
U = pd.concat(parts2)
U = U[(U["rank"] > 156) & (U["rank"] <= 400) & U.k.between(1, 2)].assign(base=lambda d: d.w_MIN + d.lk_MIN)
print("\nfringe rows with only 1-2 earlier games, at 0.4 on their mean:", len(U), {s: round(gain(U[U.season == s], 0.4, "nk"), 2) for s in seasons})
