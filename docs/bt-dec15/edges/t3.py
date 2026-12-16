"""How much of a stream's gain is just getting rid of the drop (which sitting him would give for free)?"""
from bt_edges import *
from bt_edges import FAILS
rows=[]
for p in snaps()[::2]:
    lg=rep(p); W=lg.this_week(limit=8)
    if not W.get("opponent"): continue
    L=lg._claimed._leaning()
    opp=W["opponent"]; _,left,odds=L._matchup(opp); ks,st,un=L._week_side(L.me)
    s0=float(L._wscore(odds(left[L.me]))); plan0=L._week_plan(opp)
    best0=plan0["now"] if plan0 else np.nan
    for i,s in enumerate(W["streams"]):
        if not s["drop"]: continue
        a,d=L.find(s["name"]),L.find(s["drop"])
        sit=100*(float(L._wscore(odds(L.week_vec(ks,st,{**un,d:model.shift(s["day"],-1)}))))-s0)
        side=(ks+[a],{**st,a:s["day"]},L._handoff(un,un,[d],a,s["day"]))
        pl=L._week_plan(opp,side=side)
        rows.append((L.today,i,s["name"],s["drop"],s["games"],s["gain"],round(sit,2),round(100*(pl["now"]-best0),2),round(100*(best0-s0),2)))
d=pd.DataFrame(rows,columns="day rank add drop games gain sit_drop opt_gain lineup_gain".split())
d.to_csv("streams.csv",index=False)
t=d[d["rank"]==0]
print(len(d),"streams",len(t),"top"); print(d[["gain","sit_drop","opt_gain","lineup_gain"]].describe().round(2).to_string())
print("share of the gain that sitting the drop gives, top streams", (t.sit_drop.clip(lower=0)/t.gain).describe().round(2).to_dict())
print(t.to_string())
# does the order change when lineups are optimised?
flip=d.groupby("day").apply(lambda g: g.opt_gain.idxmax()!=g.gain.idxmax() and g.opt_gain.max()-g.opt_gain[g.gain.idxmax()])
print("top stream differs on optimised lineups", (flip>0).mean().round(2), "by", flip[flip>0].describe().round(2).to_dict())
