"""Reviewer's check of fix_week_minutes: fringe players' (rank 157-400) next-game minutes. My own last-3-games minutes from
the box scores, strictly before the game day (and a planted leak that includes the game day), against the agent's table
line (w_MIN + lk_MIN) and its h3p_MIN / h3a_MIN columns. Held out: the shrink fitted on the other seasons."""
import sys
from rv import *
seasons = sys.argv[1:] or ["2022-23", "2023-24", "2024-25", "2025-26"]
rows = []
for s in seasons:
    t = pd.read_pickle(f"../factors/tab_{s}.pkl")
    t = t[(t.played == 1) & (t["rank"] > 156) & (t["rank"] <= 400)].copy()
    t["D"] = pd.to_datetime(t.D)
    g = pd.read_csv(f"data/gamelogs_{s}.csv", usecols=["PLAYER_NAME", "GAME_DATE", "MIN", "SEASON_ID"])
    g = g[g.SEASON_ID.astype(str).str.startswith("2")]
    g["key"], g["GAME_DATE"] = g.PLAYER_NAME.map(M.norm), pd.to_datetime(g.GAME_DATE)
    g = g.sort_values("GAME_DATE")
    by = {k: (x.GAME_DATE.to_numpy(), x.MIN.to_numpy(float)) for k, x in g.groupby("key")}
    def last3(k, d, incl):
        if k not in by: return np.nan
        ds, ms = by[k]; i = np.searchsorted(ds, np.datetime64(d), "right" if incl else "left")
        return ms[max(0, i - 3):i].mean() if i >= 3 else np.nan
    t["my3"] = [last3(k, d, False) for k, d in zip(t.key, t.D)]
    t["leak3"] = [last3(k, d, True) for k, d in zip(t.key, t.D)]
    rows.append(t[["season", "key", "D", "rank", "w_MIN", "lk_MIN", "a_MIN", "h3p_MIN", "h3a_MIN", "my3", "leak3"]])
T = pd.concat(rows).dropna(subset=["my3"])
print("rows", len(T), {s: int((T.season == s).sum()) for s in seasons})
x = T.dropna(subset=["h3p_MIN"])
print("agent h3p_MIN == my last 3 before the day: %.4f of rows; == last 3 incl. the day: %.4f" % (np.isclose(x.h3p_MIN, x.my3, atol=0.05).mean(), np.isclose(x.h3p_MIN, x.leak3, atol=0.05).mean()))
T["base"] = T.w_MIN + T.lk_MIN
def gain(d, w, col):
    e0 = ((d.base - d.a_MIN) ** 2).mean(); e1 = ((d.base + w * (d[col] - d.w_MIN) - d.a_MIN) ** 2).mean()
    return 100 * (e0 - e1) / e0
ws = np.round(np.arange(0, 1.01, 0.05), 2)
rng = np.random.default_rng(0)
for col in ("my3", "h3a_MIN", "leak3"):
    if T[col].isna().all(): continue
    out = []
    for s in seasons:
        tr, te = T[(T.season != s) & T[col].notna()], T[(T.season == s) & T[col].notna()]
        w = ws[np.argmax([gain(tr, w, col) for w in ws])]
        days = te.D.unique(); bs = [gain(te[te.D.isin(rng.choice(days, len(days)))], 0.4, col) for _ in range(200)]
        out.append(f"{s}: fit w={w:.2f} held-out {gain(te, w, col):+.2f}%, at 0.4 {gain(te, 0.4, col):+.2f}% [{np.percentile(bs, 2.5):+.2f},{np.percentile(bs, 97.5):+.2f}] n={len(te)}")
    print(f"\n{col}:"); [print("  ", o) for o in out]
