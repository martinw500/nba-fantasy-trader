"""Real league: expected games against games really played, by health at the call. .venv/bin/python bt_hurt.py"""
import numpy as np, pandas as pd, model
from bt_league import get
from bt_real import boot, fmt
T, M, P = get()
P["cl"] = P.key + P.week.astype(str)
day = pd.to_datetime(P["from"])
P["kind"] = np.select([P.out & P.il, P.out & ~P.il, P.il, ~P.fresh & ~P.out, P.fresh], ["dated out, in IL slot", "dated out, active", "in IL slot, no later date", "sat last game, no date", "played last game"], "other")
first = P.sort_values("from").drop_duplicates(["cl", "team"])
def tab(x, by):
    for k, y in x.groupby(by, observed=True):
        b = boot(y.got - y.exp, y.cl); e, g = y.exp.sum(), y.got.sum()
        print(f"  {str(k):28} rows {len(y):5} player-weeks {y.cl.nunique():4}  scheduled {y.sched.sum():5.0f} expected {e:6.1f} got {g:5.0f}  got/expected {g/max(e,1e-9):.2f}  per player {fmt(b,1)}")
print("== first call of each week"); tab(first, "kind")
print("== every snapshot"); tab(P, "kind")
o = first[first.out].copy()
hor = pd.Series(pd.to_datetime(o["end"]))
o["sees"] = np.where(o.exp > 0, "some games expected", "none expected")
print("== dated out at the first call"); tab(o, "sees")
print("== dated out with games expected, Martin / others, first call"); tab(o[o.exp > 0], "me")
x = P[P.out & (P.exp > 0)]
print("== the same, every snapshot"); tab(x, "me"); 
x = x.assign(status2=x.status.fillna("?")); print("by ESPN status"); tab(x, "status2"); tab(x, "week")
x["ahead"] = (pd.to_datetime(x.ret) - pd.to_datetime(x["from"])).dt.days
print("by days to ESPN's date at the snapshot"); tab(x, pd.cut(x.ahead, [0, 1, 2, 3, 5, 7, 14]))
print("== Martin's hurt players with games expected, first call")
for r in o[(o.exp > 0) & o.me].itertuples(): print(f"   w{r.week} {r.key:22} ESPN back {r.ret} expected {r.exp:.2f} of {r.sched}, played {r.got}")
print("== everyone else's, first call: the ten largest misses")
z = o[(o.exp > 0) & ~o.me].assign(miss=lambda v: v.exp - v.got).sort_values("miss", ascending=False).head(10)
for r in z.itertuples(): print(f"   w{r.week} {r.team:18} {r.key:22} ESPN back {r.ret} expected {r.exp:.2f} of {r.sched}, played {r.got}")
