"""Nov 30, Martin's team: what the engine's own season number pairs up, against the exact best."""
from bt_cut import *
p = [x for x in snaps() if "2026-11-30" in x.name][0]
lg = rep(p); me = lg.me; on, off, S, Q = setup(lg, me)
name = {i: k for k, i in lg._ix.items()}; nm = lambda x: name.get(int(x), f"open{int(x) - len(lg._ix)}")
ev, hv = lg._cutv(me) if hasattr(lg, "_cutv") else (lg._ev, lg._hv)
pr = pairs_rule(S, Q, ev, hv); e, pe = exact(lg, me, S, Q)
print("active", len(on), "returning", off, "S", [nm(x) for x in S][-4:])
print("rule", [(nm(a), nm(b)) for a, b in pr], round(float(score(lg, me, total(lg, me, S, pr))[0]), 3)); print("exact", pe, round(float(e), 3))
o = lg.outlook(); r = next(x for x in o if x.get("team") == me) if isinstance(o, list) else o[me]
print("engine season", r if not isinstance(r, dict) else {k: r[k] for k in list(r)[:6]})
print("hv of returning", [(nm(q), round(float(hv[q]), 4)) for q in Q], "ev lowest", [(nm(s), round(float(ev[s]), 4)) for s in sorted(S, key=lambda s: ev[s])[:5]])
c = lg._il_cut(); print("_il_cut", c)
