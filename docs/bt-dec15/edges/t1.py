from edge_lib import *
W={"Damian Lillard":{"health":"out","until":"2026-12-21"}}
lg=live(W)
me=lg.me
act=lg._playing(lg.rosters[me])
ev=lg.effective()
c=lg._contrib(me,lg.rosters[me]+[lg.find(x) for x in ("Scoot Henderson","Alex Caruso","Meleek Thomas")])
sur=lg._surplus([k for k in act])
for k in sorted(c,key=lambda k:ev[k]):
    print(f"{lg.p.at[k,'PLAYER_NAME']:24s} ev {ev[k]:6.2f} hv {lg._hv[lg._ix[k]]:6.2f} contrib {100*c[k]:5.2f} sur {sur.get(k,float('nan')):5.1f} back {lg.back[k]:.2f} avail {lg.avail[k]:.2f} IL {k in lg.il[me]} fa {k in lg.fa}")
print("il_cut", lg._il_cut())
def returns(keys, il):
    on=[k for k in keys if k not in il]; off=[k for k in keys if k in il]
    S=sorted(on,key=lambda k:lg._ev[lg._ix[k]]); Q=sorted(off,key=lambda k:-lg._hv[lg._ix[k]])
    out=[]
    for q,s in zip(Q,S):
        if not lg._hv[lg._ix[q]]>lg._ev[lg._ix[s]]: break
        out.append((q,s))
    return out
def win(keys, il, pairs=None):
    W_,B,C=lg._arrs(me)
    ix=lg._ix
    v=sum(W_[ix[k]] for k in keys if k not in il)
    for q,s in (pairs or []): v=v+C[ix[q]]-B[ix[q]]*W_[ix[s]]
    return 100*lg.outlook(me,{me:v})["win"]
il=lg.il[me]
import itertools
for a in (None,"Scoot Henderson","Alex Caruso","Meleek Thomas"):
    ks=[k for k in lg.rosters[me] if a is None or k!=lg.find("Bilal Coulibaly")]+([lg.find(a)] if a else [])
    p=returns(ks,il)
    on=[k for k in ks if k not in il]; off=[k for k in ks if k in il]
    print(a, p, round(win(ks,il,p),2), "| best cut:", end=" ")
    best=max(((win(ks,il,list(zip(off,s))),s) for s in itertools.permutations(on,2)),key=lambda x:x[0])
    print(round(best[0],2),best[1], "| no return", round(win(ks,il),2))
