"""Bug 2 on every stored snapshot: Martin's active count on _leaning(), and season / title there. RV=. or t"""
from rv import *
files = sorted(M.SNAPS.glob("mchc*.txt")) + sorted(M.SNAPS.glob("yahoo-2026-*.json"))
for f in files:
    lg = M.replay(f); me = lg.me
    L = lg._leaning(); n = len(L._playing(L.rosters[me]))
    st = lg._stuck()
    if st or n != 13:
        pk = lg._drop_pick()
        print(f.name, "stuck", [nm(lg, k) for k in st], "active", n, "pick", pk and pk[1], "season %.1f title %.1f" % (100 * L.outlook(me)["win"], 100 * L.playoffs["teams"][me]["title"]), flush=True)
