"""The interval on "counting the average opponent's later adds", resampling team-weeks and matchups. Reads out/cost.pkl
(bt_cost.py). .venv/bin/python bt_cost_ci.py (5 s)"""
import numpy as np, pandas as pd, model
CATS = model.CATS; rng = np.random.default_rng(0)
R = pd.read_pickle(model.ROOT / "out" / "cost.pkl"); S = lambda c: np.stack(R[c])
win = lambda p: model.match_prob(p, CATS, model.WEEK_LOAD)
la, lb, ba, bb = S("la"), S("lb"), S("ba"), S("bb"); na, nb = S("na") - S("xa"), S("nb") - S("xb")
isme = np.r_[(R.me & R.me_a).to_numpy(), (R.me & ~R.me_a).to_numpy()]
net = np.r_[na, nb]; teams = np.r_[R.a, R.b]; o = np.flatnonzero(~isme)
def move(E, i):
    p0, pb, pa = (model.cat_probs(x, y, CATS, ba[i], bb[i]) for x, y in ((la[i], lb[i]), (la[i], lb[i] + E), (la[i] + E, lb[i])))
    return np.r_[(pb - p0).sum(1), (p0 - pa).sum(1)].mean(), 100 * np.r_[win(pb) - win(p0), win(p0) - win(pa)].mean()
al = np.arange(len(R)); print("all others' average:", "%+.2f categories %+.1f points" % move(net[o].mean(0), al))
for lab, by in (("team-weeks", None), ("whole teams", teams)):
    b = []
    for _ in range(2000):
        if by is None: j = rng.choice(o, len(o))
        else:
            u = np.unique(by[o]); j = np.concatenate([o[by[o] == t] for t in rng.choice(u, len(u))])
        b.append(move(net[j].mean(0), rng.choice(al, len(al))))
    print(f"95% resampling {lab} and matchups:", np.round(np.percentile(b, [2.5, 97.5], 0).T, 2).tolist())
for lo, hi, n in ((0, 9, "each week's own average"),):
    wk = np.r_[R.week, R.week]
    print("by week:", {int(w): round(move(net[o][wk[o] == w].mean(0), al)[1], 1) for w in sorted(set(wk))})
tm = {t: net[(teams == t) & ~isme] for t in np.unique(teams)}
print("by opponent, win points if his own average adds were counted:", {t: round(move(x.mean(0), al)[1], 1) for t, x in tm.items() if len(x)})
