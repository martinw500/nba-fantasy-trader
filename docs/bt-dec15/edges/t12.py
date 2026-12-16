"""vec()'s own season win % (what the page shows) below the exact best way to bring players back, every team-day."""
from bt_cut import *
rows = []
for i, p in enumerate(snaps()):
    lg = rep(p)
    for t in lg.rosters:
        on, off, S, Q = setup(lg, t)
        if not off or len(off) > 4: continue
        e, _ = exact(lg, t, S, Q); own = float(score(lg, t, total(lg, t, S, []) + lg._return(S, Q, team=t) if "team" in lg._return.__code__.co_varnames else None)[0])
        rows.append((i, p.stem[-10:], t, len(off), e - own))
d = pd.DataFrame(rows, columns="i day team back gap".split()); d.to_csv(sys.argv[1], index=False)
for n, x in (("all", d), ("me", d[d.team == "fatty zhou"])): print(n, len(x), "mean %.3f 90th %.3f max %.3f over 0.3: %d" % (x.gap.mean(), x.gap.quantile(.9), x.gap.max(), (x.gap > .3).sum()))
print(d.sort_values("gap").tail(4).to_string())
