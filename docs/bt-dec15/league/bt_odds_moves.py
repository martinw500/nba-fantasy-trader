"""Question 6, day to day: season %, playoff and title odds from one snapshot to the next for all 12 teams, and how much of it is
the simulation's own dice. .venv/bin/python bt_odds_moves.py"""
import numpy as np, pandas as pd, model, json
from bt_league import files
rows = [r for r in model.history_rows() if "final" not in r]
h = pd.DataFrame([{k: r[k] for k in ("day", "week", "season", "playoffs", "title")} for r in rows]).drop_duplicates("day", keep="last").set_index("day").astype(float)
d = h.diff().dropna(); roll = h.week.diff().reindex(d.index) != 0
print("Martin, as said each day (history.jsonl), |change| from one day to the next: mean / largest")
for c in ("season", "playoffs", "title"):
    print(f"  {c}: {d[c].abs().mean():.2f} / {d[c].abs().max():.1f}; title on week turns {d.title[roll].abs().mean():.2f}")
f = files()[-1][0]
lg = model.replay(f)
S = []
for seed in range(12):
    t = lg.season(seed=seed)["teams"]
    S.append({k: (100 * v["playoffs"], 100 * v["title"]) for k, v in t.items()})
A = np.array([[s[k] for k in s] for s in S])
print(f"same snapshot, 12 seeds, {model.SIMS} sims: sd of playoff odds {A[:, :, 0].std(0, ddof=1).mean():.2f} points (worst {A[:, :, 0].std(0, ddof=1).max():.2f}), title {A[:, :, 1].std(0, ddof=1).mean():.2f} (worst {A[:, :, 1].std(0, ddof=1).max():.2f})")
