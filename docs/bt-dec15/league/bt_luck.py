"""Question 2: how likely the 61 / 64 / 70 run is under a fair model, and what it takes to see a 5-point bias. .venv/bin/python bt_luck.py"""
import numpy as np, model
rng = np.random.default_rng(0)
c = np.array([.61, .64, .70])
print(f"lose all three of 61 / 64 / 70 if they're right: {np.prod(1-c):.3f} (1 in {1/np.prod(1-c):.0f}); if each is 5 points too high: {np.prod(1-c+.05):.3f}; 10 too high: {np.prod(1-c+.10):.3f}")
six = np.array([.344, .724, .862, .605, .638, .70])  # every call Martin has had (data/history.jsonl, as said then)
X = rng.random((400000, 6)) < six
run = lambda X, k: np.array([np.lib.stride_tricks.sliding_window_view(~X, k, 1).all(2).any(1).mean()])[0]
print(f"six calls so far expect {six.sum():.1f} wins, got 2: P(2 or fewer) = {(X.sum(1) <= 2).mean():.3f}; P(a run of 3 losses somewhere in the six) = {run(X, 3):.3f}")
for p in (.60, .65):
    Y = rng.random((200000, 20)) < p
    print(f"a 20-week season at {p:.0%} a week: P(at least one 3-loss run) = {run(Y, 3):.2f}")
# a league of 12: somebody has such a run
print("any of 12 teams, each at 50%, with a 3-loss run in 6 weeks:", round(1 - (1 - run(rng.random((400000, 6)) < .5, 3)) ** 12, 2), "(teams taken as independent)")
for q in (.65,):
    sd = np.sqrt(q * (1 - q))
    for pw, z in ((.5, 0), (.8, .8416), (.9, 1.2816)):
        n = ((1.96 + z) * sd / .05) ** 2
        print(f"matchups to see a 5-point bias at 95% with {pw:.0%} power (calls near {q:.0%}): {n:.0f} = {n/20:.0f} seasons of Martin's matchups; 10 points: {n/4:.0f}")
