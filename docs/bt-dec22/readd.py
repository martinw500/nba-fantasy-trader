"""Dec 22: drop one of yours, stream his spot, claim him back when he clears (Kalkbrenner), against the deep search. Run: .venv/bin/python docs/bt-dec22/readd.py (dates are that week s)."""
import sys; sys.path.insert(0, str(__import__('pathlib').Path(__file__).parents[2]))
import model, numpy as np
lg=model.load(what=model.whatif(),made=model.moves())
K=lg.find("Ryan Kalkbrenner"); me=lg.me; END=lg.week_end
print("today",lg.today,"K games",lg.game_days(K,END),"owned",lg.meta.get(K,{}).get("owned"),lg.meta.get(K))
opp=lg._opponent(None); so,left,odds=lg._matchup(opp,()); keys,st,un=lg._week_side(me,())
print(len(keys),st,un,[lg.p.at[k,"PLAYER_NAME"] for k in keys])
print("clears",{n:lg._clears(lg.find(n)) for n in ("Bennett Stirtz","Goga Bitadze","Paul Reed")})
import itertools
nm=lambda k: lg.p.at[k,"PLAYER_NAME"]
W=lambda v:(float(lg._wscore(odds(v))),float(model.match_prob(odds(v),lg.cats,model.WEEK_LOAD)))
base=left[me]; s0,w0=W(base); print("no move",round(100*w0,2))
BACK="2026-12-25"
def total(first,second):
    # stints: first = [(key,start,until)] ... evaluate day by day so one player can have two stints
    return sum((lg.week_vec(ks,{k:d for k in ks},{k:d for k in ks}) for d,ks in first.items()),0*base)
days=[f"2026-12-{x}" for x in range(22,28)]
def vec(stints):
    t=0*base
    for d in days:
        ks=[k for k,a,b in stints if a<=d<=b]; t=t+lg.week_vec(ks,{k:d for k in ks},{k:d for k in ks})
    return t
full=[(k,days[0],days[-1]) for k in keys]
assert np.allclose(vec(full),base,atol=1e-6),(vec(full)-base)
fas=[a for a in lg.fa if a in lg._ix and (lg.meta.get(a,{}).get("status","") not in ("O","INJ","IL","IL+","NA","SUSP","OFS")) and lg.game_days(a,END)]
clr={a:lg._clears(a).get(a,"") for a in fas}
print(len(fas),"free agents")
def show(t,v,n,mv): s,w=W(v); return (round(100*(s-s0),2),round(100*w,2),n,mv)
rest=[(k,days[0],days[-1]) for k in keys if k!=K]
one=[]
B=lg.find("Anthony Black"); I=lg.find("Brandon Ingram")
# 2 adds: X for K, then K back for X
for a in fas:
    for d in ("2026-12-22","2026-12-23","2026-12-24"):
        if d<clr[a] or not any(d<=g<BACK for g in lg.game_days(a,END)): continue
        v=vec(rest+[(K,days[0],model.shift(d,-1))]*(d>days[0])+[(a,d,"2026-12-24"),(K,BACK if d=="2026-12-22" else model.shift(d,3),days[-1])])
        one.append((*show("",v,2,f"{d[5:]} {nm(a)} for Kalk; Kalk back"),a,d))
one.sort(key=lambda x:-x[0]); print("DROP K, ADD X, K BACK FOR X"); [print(x[:4]) for x in one[:6]]
# X kept, K back for Black / Ingram
two=[]
for *_ ,a,d in one[:60]+[]:
    kb=BACK if d=="2026-12-22" else model.shift(d,3)
    for o in (B,I):
        r=[(k,s,u) for k,s,u in rest if k!=o]
        two.append((*show("",vec(r+[(o,days[0],model.shift(kb,-1))]+[(K,days[0],model.shift(d,-1))]*(d>days[0])+[(a,d,days[-1]),(K,kb,days[-1])]),2,f"{d[5:]} {nm(a)} for Kalk; Kalk back for {nm(o)}"),a,d))
two.sort(key=lambda x:-x[0]); print("SAME, K BACK FOR SOMEONE ELSE"); [print(x[:4]) for x in two[:4]]
# 3 adds: + any other add b (day s) for Black, or b replacing X while K is out
three=[]
for *_,a,d in one[:12]:
    if d!="2026-12-22": continue
    core=[(K,BACK,days[-1]),(a,d,"2026-12-24")]
    for b in fas:
        if b==a: continue
        for s in days:
            if s<clr[b] or not any(g>=s for g in lg.game_days(b,END)): continue
            r=[x for x in rest if x[0]!=B]
            three.append((*show("",vec(r+[(B,days[0],model.shift(s,-1))]*(s>days[0])+core+[(b,s,days[-1])]),3,f"{nm(a)} for Kalk today; {s[5:]} {nm(b)} for Black; Kalk back for {nm(a)}"),))
            if s in ("2026-12-23","2026-12-24"):
                three.append(show("",vec(rest+[(K,BACK,days[-1]),(a,d,model.shift(s,-1)),(b,s,"2026-12-24")]),3,f"{nm(a)} today, {s[5:]} {nm(b)}, Kalk back"))
three.sort(key=lambda x:-x[0]); print("3 ADDS WITH K BACK"); [print(x[:4]) for x in three[:5]]
w=lg.this_week(deep=True); print("APP'S PLANS (deep)"); [print(round(p["gain"],2),p["win"],p["adds"],[(m["day"][5:],m["add"],m["drop"]) for m in p["moves"]]) for p in w["paths"][:8]]
print("drop costs",w["drop_cost"],"news",w["plan"].get("news"))
