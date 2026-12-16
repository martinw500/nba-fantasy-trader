"""Who leaves, and what the title reads, for every way to cut: Dec 15, Turner into the open IL slot."""
from rv import *
SIMS = 60000
lg = cur({"Damian Lillard": {"health": "out", "until": "2026-12-21"}}); me = lg.me
print(M.__file__, "fixed" if hasattr(lg, "_cutv") else "shipped")
k = lg.find("Myles Turner"); print("slots il", lg.il_n, "parked", [nm(lg, x) for x in lg.il[me]], "stash?", lg._stash(k, lg.il[me]))
for x in sorted(lg.il[me] | {k}): print("  ", nm(lg, x), "return", lg.inj.get(x, {}).get("return"), "share of games left after it %.2f rate %.2f" % (lg.back[x], lg.rate[x]))
L = lg._leaning(); print("leaning same", L is lg, [nm(lg, x) for x in L.il[me]])
def run(lg, keys, il, force=None, seeds=(0,), sims=SIMS):
    """title, playoffs, season with the cut order forced (force: players cut first, in order)"""
    c = lg._copy({me: keys}, [x for x in lg.fa if x not in keys], {me: set(il)})
    if force is not None:
        ev0, hv0 = (c._cutv(me) if hasattr(c, "_cutv") else (c._ev, c._hv))
        ev = ev0.copy()
        for i, f in enumerate(force): ev[c._ix[f]] = -1e6 + i
        if hasattr(c, "_cutv"): c._cuts = {**c._cuts, me: (ev, hv0)}
        else: c._ev = ev  # also moves the other teams' players: none of them are these
    o = [c.season(seed=s, sims=sims)["teams"][me] for s in seeds]
    return 100 * np.mean([x["title"] for x in o]), 100 * np.mean([x["playoffs"] for x in o]), 100 * c.outlook(me)["win"]
def order(lg, keys, il):
    ev, hv = (lg._cutv(me) if hasattr(lg, "_cutv") else (lg._ev, lg._hv))
    act = sorted((x for x in keys if x not in il), key=lambda x: ev[lg._ix[x]])
    back = sorted((x for x in il if lg.back.get(x, 0) > 0), key=lambda x: -hv[lg._ix[x]])
    return [(nm(lg, a), round(float(ev[lg._ix[a]]), 3)) for a in act[:6]], [(nm(lg, b), round(float(hv[lg._ix[b]]), 3)) for b in back], act, back
R, IL = list(lg.rosters[me]), set(lg.il[me])
for lab, keys, il in (("before", R, IL), ("Turner", R + [k], IL | {k})):
    a, b, act, back = order(lg, keys, il); print(lab, len(act), "active; weakest", a, "back", b)
    print("   engine's own cut, title by seed", [round(run(lg, keys, il, seeds=(s,), sims=4000)[0], 1) for s in range(8)], "60k x2: %.2f, playoffs %.2f, season %.2f" % run(lg, keys, il, seeds=(1, 2)))
    n = len(back); pool = act[:7]; rows = []
    for c in itertools.combinations(pool, n): rows.append((*run(lg, keys, il, c), " + ".join(nm(lg, x) for x in c)))
    rows.sort(key=lambda r: -r[2]); print("   by season %:"); [print("      title %.2f po %.2f season %.2f  %s" % r) for r in rows[:6]]
    rows.sort(key=lambda r: -r[0]); print("   by title %:"); [print("      title %.2f po %.2f season %.2f  %s" % r) for r in rows[:6]]
