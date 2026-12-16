"""Reviewer's brute force, Dec 15 (app state: whatif + saved moves). Before = roster as is; after = Myles Turner added
into the open IL slot, no drop. For each engine (RV=. shipped, RV=t fixed): its own cut and title over seeds, then every
set of cuts from the 7 weakest actives, each forced (cut order = weakest-first by the engine's own ranking), title/playoffs
averaged over seeds, season win % from outlook(). Usage: RV=t python brute.py"""
import sys
from rv import *
FIXED = hasattr(M.League, "_cutv")
SEEDS, SIMS = (1, 2, 3, 4), 50000
lg = M.load(what=M.whatif(), made=M.moves()); me = lg.me
k = lg.find("Myles Turner")
print("engine", "fixed" if FIXED else "shipped", "| today", lg.today)

def cutv(c):
    return c._cutv(me) if FIXED else (c._ev, c._hv)

def copy_of(keys, il):
    return lg._copy({me: keys}, [x for x in lg.fa if x not in keys], {me: set(il)})

def force(c, order):
    ev0, hv0 = cutv(c)
    ev = ev0.copy()
    for i, f in enumerate(order):
        ev[c._ix[f]] = -1e6 + i
    if FIXED:
        c._cuts = {**c._cuts, me: (ev, hv0)}
    else:
        c._ev = ev
    return c

def score(c, seeds=SEEDS, sims=SIMS):
    o = [c.season(seed=s, sims=sims)["teams"][me] for s in seeds]
    t = [100 * x["title"] for x in o]
    return np.mean(t), np.std(t), 100 * np.mean([x["playoffs"] for x in o]), 100 * c.outlook(me)["win"]

def who_cut(c, keys, il):
    """the engine's own cut on the average week: ranking, then _return()'s greedy match"""
    ev, hv = cutv(c)
    act = sorted((x for x in keys if x not in il), key=lambda x: ev[c._ix[x]])
    back = sorted((x for x in il if c.back.get(x, 0) > 0), key=lambda x: -hv[c._ix[x]])
    cut = []
    for i, q in enumerate(back):
        if i < len(act) and hv[c._ix[q]] > ev[c._ix[act[i]]]:
            cut.append(act[i])
        else:
            break
    return act, back, cut

R, IL = list(lg.rosters[me]), set(lg.il[me])
res = {}
for lab, keys, il in (("before", R, IL), ("Turner", R + [k], IL | {k})):
    c = copy_of(keys, il)
    act, back, cut = who_cut(c, keys, il)
    ev, hv = cutv(c)
    print(f"\n== {lab}: back (healthy value, return):", [(nm(c, q), round(float(hv[c._ix[q]]), 3), c.inj.get(q, {}).get("return")) for q in back])
    print("   weakest actives:", [(nm(c, a), round(float(ev[c._ix[a]]), 3)) for a in act[:7]])
    print("   engine cuts:", [nm(c, x) for x in cut])
    own = score(copy_of(keys, il), seeds=tuple(range(10)), sims=20000)
    print("   engine's own: title %.2f (sd over 10 seeds %.2f) playoffs %.2f season %.2f" % own)
    rows = []
    for cs in itertools.combinations(act[:7], len(back)):
        order = sorted(cs, key=lambda x: ev[c._ix[x]])
        t, sd, po, s = score(force(copy_of(keys, il), order))
        rows.append((t, sd, po, s, " + ".join(nm(c, x) for x in order)))
    rows.sort(key=lambda r: -r[3])
    print("   best by season:"); [print("      title %.2f (sd %.2f) po %.2f season %.2f  %s" % r) for r in rows[:5]]
    rows.sort(key=lambda r: -r[0])
    print("   best by title:"); [print("      title %.2f (sd %.2f) po %.2f season %.2f  %s" % r) for r in rows[:5]]
    res[lab] = rows
bs = lambda rows: max(rows, key=lambda r: r[3]); bt = lambda rows: max(rows, key=lambda r: r[0])
print("\nTurner gain, best-by-season cut each side: title %+.2f season %+.2f" % (bs(res["Turner"])[0] - bs(res["before"])[0], bs(res["Turner"])[3] - bs(res["before"])[3]))
print("Turner gain, best-by-title cut each side:  title %+.2f season %+.2f" % (bt(res["Turner"])[0] - bt(res["before"])[0], bt(res["Turner"])[3] - bt(res["before"])[3]))
