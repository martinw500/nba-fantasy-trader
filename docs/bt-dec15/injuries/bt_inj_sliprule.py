"""Q1/Q5: does any richer return rule beat RETURN_LATE on ESPN's dates this season? Every morning a date stood (O and DTD,
no game listing, not rest), games j = 1-4 from it; p = rate x (1 - q^j). Players held out in 10 folds (repeated with 5
splits); gain = log loss now - rule, intervals resample players. --plant: outcomes drawn with q + 0.1 per slip."""
import sys
import numpy as np, pandas as pd
import model

rng = np.random.default_rng(4)
x = pd.read_pickle("states.pkl")
x = x[x.st.isin(["O date ahead/today", "DTD date ahead/today"]) & (x.j <= 4)].copy()
from bt_inj_panel import SCHED
from bt_inj_hist import kind
x["gap"] = [sum(a <= q < b for q in SCHED.get(t, ())) for a, b, t in zip(x["T"], x.ret, x.team)]
x["kind"] = x.note.map(kind)
x["grp"] = x.kind.map(lambda k: "ill" if k in ("illness", "concussion", "covid") else "muscle" if k in ("calf", "hamstring", "groin/hip/quad", "achilles") else "joint" if k in ("knee", "ankle", "foot", "back") else "other")
x["sl"] = x.slips.clip(upper=3)
x["nb"] = pd.cut(x.missed, [-1, 0, 1, 4, 12, 999], labels=False)
x["gb"] = x.gap.clip(upper=3)
x["y"] = x.played.astype(float)
if "--plant" in sys.argv:
    q = np.clip(np.where(x.status == "O", .5, .3) + .1 * x.sl, 0, .95)
    x["y"] = (np.random.default_rng(0).random(len(x)) < x.rw * (1 - q ** x.j)).astype(float)
QS = np.linspace(.02, .97, 96)
P = np.clip(x.rw.to_numpy()[:, None] * (1 - QS[None] ** x.j.to_numpy()[:, None]), .001, .999)
LL = -(x.y.to_numpy()[:, None] * np.log(P) + (1 - x.y.to_numpy()[:, None]) * np.log(1 - P))
i0 = [int(np.argmin(abs(QS - q))) for q in x.status.map({"O": .62, "DTD": .4})]
now = LL[np.arange(len(x)), i0]
RULES = {"q by status, refit": ["status"], "+ games missed": ["status", "nb"], "+ slips so far (0/1/2/3+)": ["status", "sl"], "+ injury type": ["status", "grp"],
         "+ games until the date": ["status", "gb"]}
print(len(x), "player-games,", x.key.nunique(), "players; now", round(now.mean(), 4))
pl = x.key.unique()


def ci(d):
    g = pd.DataFrame({"d": d, "k": x.key.to_numpy()}).groupby("k").d.agg(["sum", "count"]).to_numpy(float)
    i = rng.integers(0, len(g), (1000, len(g)))
    return np.percentile(g[i, 0].sum(1) / g[i, 1].sum(1), [2.5, 97.5])


for lab, by in RULES.items():
    tot = np.zeros(len(x))
    gid = x.groupby(by).ngroup().to_numpy()
    sid = x.groupby("status").ngroup().to_numpy()
    for rep in range(5):
        fold = pd.Series(rng.integers(0, 10, len(pl)), pl).loc[x.key].to_numpy()
        for f in range(10):
            tr, te = fold != f, fold == f
            s_q = {s: int(np.argmin(LL[tr & (sid == s)].sum(0))) for s in set(sid)}
            for g in set(gid[te]):
                m = tr & (gid == g)
                s = sid[gid == g][0]
                # pulled toward the status fit as if by 60 more rows of it
                c = LL[m].sum(0) + 60 * LL[tr & (sid == s)].mean(0)
                k = te & (gid == g)
                tot[k] += LL[k][:, int(np.argmin(c))] / 5
    d = now - tot
    lo, hi = ci(d)
    full = {g: round(float(QS[np.argmin(LL[x.groupby(by).ngroup().to_numpy() == i].sum(0))]), 2) for i, g in enumerate(x.groupby(by).groups)}
    print(f"{lab:28} held-out gain {d.mean():+.4f} ({lo:+.4f} to {hi:+.4f}); q {full}")
# the plain question: next slip by slips so far. Each date once, on the morning it was first given
u = x[(x.j == 1)].sort_values("T").groupby(["key", "spell", "ret"]).first().reset_index()
for s, y in u.groupby("status"):
    for v, z in y.groupby("sl"):
        g = z.groupby("key").y.agg(["sum", "count"]).to_numpy(float); i = rng.integers(0, len(g), (2000, len(g))); b = g[i, 0].sum(1) / g[i, 1].sum(1)
        lo, hi = np.percentile(b, [2.5, 97.5])
        print(f"{s} date slipped {v}{'+' if v == 3 else ''} times: {len(z)} dates, {z.key.nunique()} players, played on the date {z.y.mean():.2f} ({lo:.2f}-{hi:.2f}), model {z.model.mean():.2f}")
