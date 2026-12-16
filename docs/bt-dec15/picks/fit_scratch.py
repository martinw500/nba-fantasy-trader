"""fit_scratch.py (after bt_scratch.py): his next games' chance to play for an unlisted player who sat, p = rate x f, f by games
sat in a row and whether his line is 25+ minutes: fitted on four seasons, scored on the fifth (Brier), then on 2026-27."""
import numpy as np, pandas as pd
d = pd.read_pickle("scratch.pkl")
d["b"] = pd.cut(d.miss, [0, 1, 2, 4, 8, 999], labels=["1", "2", "3-4", "5-8", "9+"]).astype(str) + np.where(d["min"] >= 25, " reg", np.where(d["min"] >= 20, " 20-25", ""))
br = lambda p, y: float(((p - y) ** 2).mean())
F = lambda x: x.groupby("b").y.sum() / x.groupby("b").rate.sum()
past = d[d.season != "2026-27"]
print("factor by season:\n", pd.DataFrame({s: F(x) for s, x in d.groupby("season")}).round(2).to_string())
for s in sorted(d.season.unique()):
    f, t = F(past[past.season != s]), d[d.season == s]
    p = (t.rate * t.b.map(f)).clip(0, 0.98)
    t2 = t.assign(p=p)
    print(s, f"n {len(t)} ({t.day.nunique()} days) played {t.y.mean():.3f}; app says {t.rate.mean():.3f} Brier {br(t.rate, t.y):.4f}; with the factor {p.mean():.3f} Brier {br(p, t.y):.4f}; 20+ min line: played {t.y[t['min'] >= 20].mean():.3f} app {t.rate[t['min'] >= 20].mean():.3f}")
print("pooled factor:", F(past).round(2).to_dict())
