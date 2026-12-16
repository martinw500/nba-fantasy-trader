"""Games under way: does the number jump at tip-off when nothing has happened yet, and at each quarter with an average game so far?"""
from bt_edges import *
from edge_lib import _parts
P=_parts(); lv=P["live"]
g=[ (i,x) for i,x in lv["games"].items() if x["date"]=="2026-12-15"]
print([(x["teams"],x["tip"],x["status"]) for _,x in g])
import copy
L0=live(); print("before tip", nums(L0).round(2), "left", sum(L0.starts(*L0._week_side(L0.me)).values()))
for frac,status,per,clock in ((1.0,2,1,"PT12M00.00S"),(0.5,2,3,"PT12M00.00S"),(0.0,3,4,"PT00M00.00S")):
    lv2=copy.deepcopy(lv)
    names={k:L0.p.at[k,"PLAYER_NAME"] for ks in L0.rosters.values() for k in ks}
    for i,x in lv2["games"].items():
        if x["date"]!="2026-12-15": continue
        x.update(status=status,period=per,clock=clock,at="2026-12-16T01:00:00Z")
        x["players"]={}
        for k,nme in names.items():
            if L0.nba.get(k) in x["teams"] and (L0.inj.get(k,{}).get("return") or "")<=L0.today:
                pl=L0._plays(k,L0.today); gm=L0._gm.get((k,L0.today),1.0)
                v=(1-frac)*pl*gm*L0.p_week.loc[k,model.RAW].to_numpy(float)
                x["players"][nme]={"team":L0.nba[k],"played":True,"sat":False,**dict(zip(model.RAW,v.tolist()))}
    L=live(live=lv2, now=datetime(2026,12,16,5,30,tzinfo=timezone.utc))
    print("share left",frac,"left",{t:round(v,2) for t,v in list(L.left.items())[:2]}, nums(L).round(2))
