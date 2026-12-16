"""Fixed engine (RV=t): a player of yours back sooner, title falls? Who is cut each way, and the title with the
late case's cut ranking forced on the soon case (so only the return date differs). Title: mean of 6 seeds x 30k."""
from rv import *
SEEDS = range(6)
def title(l):
    return np.mean([100 * l.season(seed=s, sims=30000)["teams"][l.me]["title"] for s in SEEDS])
def cuts(l):
    me = l.me; ev, hv = l._cutv(me) if hasattr(l, "_cutv") else (l._ev, l._hv)
    act = sorted(l._playing(l.rosters[me]), key=lambda x: ev[l._ix[x]])
    back = sorted((x for x in l.il[me] if l.back.get(x, 0) > 0), key=lambda x: -hv[l._ix[x]])
    return [nm(l, a) for i, (q, a) in enumerate(zip(back, act)) if hv[l._ix[q]] > ev[l._ix[a]]]
base = M.whatif()
for n, late, soon in (("VJ Edgecombe", "2027-02-12", "2027-01-31"), ("LaMelo Ball", "2027-02-01", "2027-01-25"),
                      ("Peyton Watson", "2027-01-31", None), ("Cameron Boozer", "2027-01-20", "2026-12-21"),
                      ("Jalen Suggs", "2027-01-31", "2027-01-10"), ("Anthony Black", "2027-01-31", "2027-01-10")):
    A = cur({**base, n: {"health": "out", "until": late}})
    B = cur({**base, n: {"health": "out", "until": soon} if soon else {"health": "healthy"}})
    tA, tB = title(A), title(B)
    line = f"{n:15s} late {late}: season {100*A.outlook(A.me)['win']:.2f} title {tA:.2f} cuts {cuts(A)} | soon {soon}: season {100*B.outlook(B.me)['win']:.2f} title {tB:.2f} cuts {cuts(B)}"
    if hasattr(B, "_cuts"):
        y = B._copy({}, B.fa); y._cuts = {**B._cuts, B.me: A._cuts[A.me]}
        line += f" | soon with late's ranking: title {title(y):.2f} cuts {cuts(y)}"
    print(line, flush=True)
