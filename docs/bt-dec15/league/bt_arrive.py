"""Five seasons of injury reports: of the games expected from players who were out, how many arrive.
.venv/bin/python bt_arrive.py"""
import numpy as np, pandas as pd, model
from bt_sim import SEASONS, load, arrive, chance, bucket, H
CUR = model.CUR
A = arrive(None)
print("share of 12+ minute players who play their team's j-th game from this morning (2021-22 to 2025-26), by last evening's report and team games missed so far")
lab = ["played last", "1-2", "3-5", "6-10", "11-20", "21+"]
for s, n in ((0, "Out"), (1, "Doubtful"), (2, "Questionable"), (3, "Probable / available"), (4, "not listed")):
    print(f"  {n}"); [print(f"    missed {lab[b]:12} " + " ".join(f"{A[s, b, j]:.2f}" for j in range(1, 6))) for b in range(6)]
print("\nproduction's rule for an ESPN date of the next game: rate x (1 - 0.62^j) = " + " ".join(f"{0.85*(1-.62**j):.2f}" for j in range(1, 6)) + " (Out), DTD " + " ".join(f"{0.85*(1-.4**j):.2f}" for j in range(1, 6)) + " at rate 0.85")
rows = []
for s in (*SEASONS, CUR):
    S, T = load(s), arrive(s)
    for D, m in S["D"].items():
        if D % 7 or D + 6 not in S["D"]:
            continue
        p = chance(m, T)[:7]; got = np.stack([S["D"][D + e]["on"] for e in range(7)]) & m["plays"][:7]
        ok = (m["min"] >= 20) & (m["gp"] > 0)
        b = bucket(np.minimum(m["missed"], 998))
        g = np.where(~ok, "", np.where((b == 0) & (m["status"] >= 2), "healthy", np.where(m["status"] <= 1, "listed out / doubtful", "sat, not listed out")))
        rows.append(pd.DataFrame({"season": s, "week": D // 7, "g": g, "exp": p.sum(0), "got": got.sum(0), "sched": m["plays"][:7].sum(0), "b": b})[ok])
R = pd.concat(rows)
R["cl"] = R.season + R.week.astype(str)
rng = np.random.default_rng(0)
def ratio(x):
    v = x.groupby("cl")[["got", "exp"]].sum().to_numpy(); s = v[rng.integers(len(v), size=(2000, len(v)))].sum(1)
    return f"{v[:, 0].sum()/v[:, 1].sum():.3f} [{np.percentile(s[:, 0]/s[:, 1], 2.5):.3f}, {np.percentile(s[:, 0]/s[:, 1], 97.5):.3f}]"
print("\nMondays, 20+ minute players, each season scored on the other seasons' table: games played / expected over the next 7 days")
for s in (*SEASONS, CUR):
    print(f"  {s}: " + "; ".join(f"{g} {ratio(x)} ({x.exp.sum():.0f} expected)" for g, x in R[R.season == s].groupby("g")))
x = R[(R.g != "healthy") & R.season.isin(SEASONS)]
sd = np.sqrt(((x.got - x.exp) ** 2).mean())
print(f"one hurt player's week: sd of (games played - expected) {sd:.2f} games on {x.exp.mean():.2f} expected; nobody expected 1.5+ games played none: {100*((x.exp >= 1.5) & (x.got == 0)).sum()/(x.exp >= 1.5).sum():.0f}% of those expected 1.5 or more (n {(x.exp >= 1.5).sum()})")
