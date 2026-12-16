"""Q2 on this season's real mornings: a regular (25+ min) ESPN lists doubtful / questionable for a game; every teammate's
line in the games AFTER the listed one (to 9 days out), shipped model vs with LISTED_LATE, against his box score."""
import numpy as np, pandas as pd
import model
from bt_inj_panel import asof, LOGS, DONE, shift
rng = np.random.default_rng(8)
C = ["MIN", "PTS", "REB", "AST"]
BOX = {(k, str(d)[:10]): v for k, d, v in zip(LOGS.key, LOGS.GAME_DATE, LOGS[C].to_numpy(float))}
fix, rows, T = dict(model.LISTED_LATE), [], "2026-10-28"
while T <= DONE:
    L = {}
    for r, v in (("now", {}), ("fix", fix)):
        model.LISTED_LATE = v
        L[r] = asof(T)
    now = L["now"]
    regs = [j for j, g in now.gameday.items() if j in now.p_week.index and now.p_week.at[j, "MIN"] >= 25 and g[2] in fix]
    for j in regs:
        later = [d for d in now.game_days(j, now.week_end) if now.gameday[j][0] < d <= DONE][:3]
        for k in [k for k in now.p_week.index if k != j and now.nba.get(k) == now.nba.get(j) and now.p_week.at[k, "MIN"] >= 8]:
            for m, d in enumerate(later, 1):
                if (k, d) not in BOX:
                    continue
                pr = {}
                for r, g in L.items():
                    b = g._boost(g.week_end); base = g.p_week.loc[k, C].to_numpy(float) - (b.loc[k, C].to_numpy(float) if k in b.index else 0)
                    li = g.lift.xs(k, level="key") if k in g.lift.index.get_level_values("key") else None
                    on = li[(li.index.get_level_values("from") <= d) & (d < li.index.get_level_values("until"))][C].sum().to_numpy(float) if li is not None else 0
                    pr[r] = base + on
                rows.append((T, j, now.gameday[j][2], k, m, d, *pr["now"], *pr["fix"], *BOX[k, d]))
    T = shift(T, 1)
model.LISTED_LATE = fix
d = pd.DataFrame(rows, columns=["T", "reg", "as_", "k", "m", "d", *[f"now_{c}" for c in C], *[f"fix_{c}" for c in C], *[f"act_{c}" for c in C]])
d.to_pickle("matedays.pkl")
for (a, m), x in d.groupby(["as_", "m"]):
    up = x[(x.fix_MIN - x.now_MIN) >= .75]
    f = lambda y, c: f"{c} short by {(y['act_' + c] - y['now_' + c]).mean():+.2f} -> {(y['act_' + c] - y['fix_' + c]).mean():+.2f}"
    g = x.assign(dd=(x.act_MIN - x.now_MIN) ** 2 - (x.act_MIN - x.fix_MIN) ** 2).groupby("reg").dd.agg(["sum", "count"]).to_numpy(float); i = rng.integers(0, len(g), (1000, len(g))); lo, hi = np.percentile(g[i, 0].sum(1) / g[i, 1].sum(1), [2.5, 97.5])
    print(f"{a:12} +{m}: {x.reg.nunique()} regulars, {len(x)} teammate-games; MIN squared error cut {g[:, 0].sum() / g[:, 1].sum():+.2f} ({lo:+.2f} to {hi:+.2f}) | moved .75+ min: {len(up)}: " + ("; ".join(f(up, c) for c in ("MIN", "PTS")) if len(up) else "-"))
