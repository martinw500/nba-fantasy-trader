from bt_edges import *
for day in ("2026-11-27","2026-11-14"):
    p=[x for x in snaps() if day in x.name][0]; lg=rep(p); L=lg._leaning()
    print(day,"stuck",lg._stuck(),"parkable",lg._parkable(),"il",lg.il[lg.me],"leaning is self",L is lg,"parks",L.parks, "active", len(lg._playing(lg.rosters[lg.me])), "leaned active", len(L._playing(L.rosters[L.me])))
    print("season win self",100*lg.outlook(lg.me)["win"],"leaned",100*L.outlook(L.me)["win"])
    D=lg.drops(); D2=L.drops()
    for a in D["rows"][:15]:
        b=next((x for x in D2["rows"] if x["name"]==a["name"]),None)
        r=lg.add_drop(None,a["name"])
        print(f"{a['name']:22s} row season {a['season']} week {a['week']} title {a.get('title')} | on the leaned league {b and (b['season'],b['week'],b.get('title'))} | move {r['win_after']} {r['week'] and r['week']['win'][1]} {r.get('title')}")
    print(D["picks"], D2["picks"], D["need"], D2["need"])
