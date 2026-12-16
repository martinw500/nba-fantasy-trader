"""How unlucky Martin's hurt players were: 9 random player-weeks (or 6 random players with all their weeks) of everybody's
dated-out ones, share that arrived as poorly. .venv/bin/python bt_hurt_luck.py (3 s)"""
import numpy as np
from bt_league import get
T, M, P = get()
P["cl"] = P.key + P.week.astype(str)
o = P.sort_values("from").drop_duplicates(["cl", "team"]); o = o[o.out & (o.exp > 0)]
me = o[o.me]; rng = np.random.default_rng(0); n = len(me); r = me.got.sum() / me.exp.sum(); d = (me.got - me.exp).sum()
e, g = o.exp.to_numpy(), o.got.to_numpy()
i = np.array([rng.choice(len(o), n, replace=False) for _ in range(100000)])
print(f"his {n} player-weeks, {me.key.nunique()} players: ratio {r:.2f}, {d:+.1f} games; random {n} player-weeks as low: ratio {np.mean(g[i].sum(1)/e[i].sum(1) <= r):.3f}, games short {np.mean((g-e)[i].sum(1) <= d):.3f}")
t = o.groupby("key")[["exp", "got"]].sum().to_numpy(); k = me.key.nunique(); i = np.array([rng.choice(len(t), k, replace=False) for _ in range(100000)]); s = t[i].sum(1)
print(f"random {k} players with all their weeks, games short as many: {np.mean(s[:,1]-s[:,0] <= d):.3f}")
by = o.groupby("team").apply(lambda x: (x.exp.sum().round(1), int(x.got.sum())), include_groups=False); print(by.to_string())
