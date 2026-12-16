from bt_cut import *
for day,team in (("2026-11-16","langangsters"),("2026-11-18","Langangsters"),("2026-11-20","kobe colorado"),("2026-10-26","Birds that I hate"),("2026-12-07","Kerala blasters"),("2026-11-03","Mumbai Meteors")):
    p=[x for x in snaps() if day in x.name][0]; lg=rep(p)
    t=[x for x in lg.rosters if x.lower()==team.lower()][0]
    on,off,S,Q=setup(lg,t); nm=lambda i: lg.p.index[i] if i<len(lg._ix) else "open"
    r=pairs_rule(S,Q,lg._ev,lg._hv); e,pe=exact(lg,t,S,Q)
    print(day,t,"active",len(on),"of",lg.roster_n,"off",[(k,round(lg.back[k],2),round(lg._hv[lg._ix[k]],2),lg.inj.get(k,{}).get("return")) for k in off])
    print("   rule",[(nm(a),nm(b)) for a,b in r], round(float(score(lg,t,total(lg,t,S,r))[0]),2)," exact",[(nm(a),nm(b)) for a,b in pe],round(e,2), "none", round(float(score(lg,t,total(lg,t,S,[]))[0]),2))
    for q in Q:
        W,B,C=lg._arrs(t); print("     ",nm(q),"C",C[q].round(1)[3:],"B",round(B[q],2))
    print("      level",W[len(lg._ix)+1].round(1)[3:])
