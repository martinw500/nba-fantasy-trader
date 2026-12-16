from bt_edges import *
for W in ({"Cameron Boozer":{"health":"healthy","pct":-50}},{"Damian Lillard":{"health":"healthy"},"Cameron Boozer":{"health":"healthy"}},{"Damian Lillard":{"health":"healthy"}}):
    lg=live(W); L=lg._claimed._leaning(); pk=lg._drop_pick()
    side=L._week_side(L.me); n={d:len(k) for d,k in spots(L,*side).items()}
    w=lg.this_week()
    r=lg.add_drop("Meleek Thomas","John Collins")
    print(list(W),"stuck",lg._stuck(),"picks",pk and pk[1],"active by day",sorted(set(n.values())),"week win",w["win"],"assumes",w["assumes"],"drops",w["drops"],"| Try a move before:",r["win"],r["title"][0],"own title",round(100*lg.playoffs["teams"][lg.me]["title"],1), "after", r["win_after"], r["title"][1])
for day in ("2026-11-14","2026-11-15"):
    p=[x for x in snaps() if day in x.name][0]; lg=rep(p); L=lg._leaning(); w=lg.this_week(); r=lg.add_drop(None,"P.J. Washington")
    print(day,"active",len(L._playing(L.rosters[L.me])),"week",w["win"],"assumes",w["assumes"],"title before/after dropping Washington",r["title"],r["win"],r["win_after"],r["verdict"])
