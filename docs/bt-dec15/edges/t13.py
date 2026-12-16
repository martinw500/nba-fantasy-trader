"""Why the title falls when one of yours is back sooner, on the fixed engine: who is cut in each case, and the title with
the two cut rankings swapped (so only who is cut differs)."""
from edge_lib import *
me = None
for n, late, soon in (("VJ Edgecombe", "2027-02-12", "2027-01-31"), ("LaMelo Ball", "2027-02-01", "2027-01-25"), ("Peyton Watson", "2027-01-31", None)):
    out = []
    A, B = live({n: {"health": "out", "until": late}}), live({n: {"health": "out", "until": soon} if soon else {"health": "healthy"}})
    ttl = lambda l: round(100 * l.playoffs["teams"][l.me]["title"], 1)
    sea = lambda l: round(100 * l.outlook(l.me)["win"], 2)
    row = lambda l: (sea(l), ttl(l), (l._il_cut() or [0, 0, 0, None])[3])
    print(n, "late", row(A), "soon", row(B))
    if hasattr(A, "_cuts"):
        x = live({n: {"health": "out", "until": soon} if soon else {"health": "healthy"}}); x._cuts = {**x._cuts, x.me: A._cuts[A.me]}
        y = x._copy({}, x.fa); y._cuts = x._cuts
        print("   soon, your cuts ranked as in late:", row(y))
        y = x._copy({}, x.fa); y._cuts = {**A._cuts, x.me: B._cuts[B.me]}
        print("   soon, only the other teams ranked as in late:", row(y))
