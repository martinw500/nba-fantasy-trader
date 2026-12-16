"""Who plays tonight, against the model's own chance for that game.  .venv/bin/python bt_factors_play.py   (~1 min)
The model: fresh_plays() for one who played his team's last game, availability() for an untagged one who didn't."""
import json

import numpy as np
import pandas as pd

import bt_factors_lib as L
import backtest as b
import model
from bt_factors_lib import T, TEST, TRAIN
from bt_factors_run import POOLS

d = pd.read_pickle("factors_all.pkl")
d["pm_"] = np.where(d.fresh, d.p_play, d.avail)
tr = d.season.ne(TEST)


def line(lab, q):
    a, t = q[q.season != TEST], q[q.season == TEST]
    if len(a) < 80:
        return
    c = L.ci(a.played, a.D, a.PL)
    print(f"  {lab:66s} n {len(a):6d} played {c[0]:.3f} [{c[1]:.3f},{c[2]:.3f}] model {a.pm_.mean():.3f} | " + " ".join(f"{a[a.season == s].played.mean():.2f}" for s in TRAIN) +
          (f" | {TEST} {t.played.mean():.3f} model {t.pm_.mean():.3f} of {len(t)}" if len(t) > 20 else ""))


for g, lab in POOLS:
    x = d[d.grp.eq(g)]
    for when, st, f in (("5 PM report", x.st, x.filed_pm), ("evening before", x.st_am, x.filed_am)):
        u = x[f & st.eq("")]
        print(f"\n== {lab}, not on the {when}'s list ==")
        line("played his team's last game", u[u.fresh])
        line("   second night of a back-to-back", u[u.fresh & u.b2b2.eq(1)])
        line("   line 20+ min", u[u.fresh & u.w_MIN.ge(20)])
        line("   line 15-20", u[u.fresh & u.w_MIN.between(15, 20)])
        line("   line under 15", u[u.fresh & u.w_MIN.lt(15)])
        line("   last game under 10 min", u[u.fresh & (u.dm_l1 + u.w_MIN).lt(10)])
        n = u[~u.fresh & u.whymiss.eq("coach")]
        line("sat his team's last game healthy (no listing)", n)
        line("   one game only", n[n.missed.eq(1)])
        line("   2-3 in a row", n[n.missed.between(2, 3)])
        line("   4+ in a row", n[n.missed.ge(4)])
        line("   line 18+ min", n[n.w_MIN.ge(18)])

# the one-line rule: tonight's game, nobody listed -> a chance by his line's minutes, not the marginal one
print("\n== squared error of the chance to play tonight (x1000), players not listed at 5 PM: model -> rule fitted on the other seasons ==")
u = d[d.filed_pm & d.st.eq("")].reset_index(drop=True)
cell = np.select([u.fresh & u.w_MIN.ge(20), u.fresh & u.w_MIN.ge(15), u.fresh, u.missed.eq(1), u.missed.between(2, 3)], [0, 1, 2, 3, 4], 5)
hat = np.zeros(len(u))
for s in TRAIN + [TEST]:
    o = (u.season != s) & (u.season != TEST)
    hat[(u.season == s).to_numpy()] = u[o].groupby(cell[o]).played.mean().reindex(cell[u.season == s]).to_numpy()
for g, lab in POOLS:
    m = u.grp.eq(g)
    e0, e1 = 1000 * (u.played - u.pm_) ** 2, 1000 * (u.played - hat) ** 2
    t = m & u.season.ne(TEST)
    c = L.ci((e0 - e1)[t], u.D[t], u.PL[t])
    print(f"{lab}: {e0[t].mean():.1f} -> {e1[t].mean():.1f}, saved {c[0]:.1f} [{c[1]:.1f},{c[2]:.1f}], by season {[round(float((e0 - e1)[m & u.season.eq(s)].mean()), 1) for s in TRAIN + [TEST]]}")
print("rule (all five seasons): played last game, line 20+ / 15-20 / under 15; sat healthy 1 / 2-3 / 4+ games:",
      u[u.season.ne(TEST)].groupby(cell[u.season.ne(TEST)]).played.mean().round(3).tolist())

# this season with what the app really has: ESPN's feed archived the day before
g = b.logs(TEST)
x = d[d.season.eq(TEST)].copy()
feed = {}
for D in x.D.unique():
    f = model.DATA / f"injuries_{(pd.Timestamp(D) - pd.Timedelta(days=1)).date()}.json"
    if f.exists():
        feed[D] = {model.norm(n): i for n, i in json.loads(f.read_text(encoding="utf-8")).items()}
x = x[x.D.isin(list(feed))]
x["espn"] = [k in feed[D] for k, D in zip(x.key, x.D)]
print(f"\n== {TEST}, ESPN's feed as archived the day before ({len(feed)} days) ==")
for gr, lab in POOLS:
    q = x[x.grp.eq(gr)]
    for n, m in (("not in ESPN's feed, played last game", ~q.espn & q.fresh), ("  second night of a back-to-back", ~q.espn & q.fresh & q.b2b2.eq(1)),
                 ("not in ESPN's feed, sat the last game", ~q.espn & ~q.fresh), ("in ESPN's feed", q.espn)):
        z = q[m]
        print(f"  {lab:20s} {n:42s} n {len(z):5d} played {z.played.mean():.3f}, model without the feed {z.pm_.mean():.3f}")
