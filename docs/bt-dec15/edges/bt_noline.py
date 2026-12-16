"""Players with no ESPN / Yahoo projection (Meleek Thomas): does the line run high or low against what they did over the next
14 days? Stored snapshots, predictions from box scores before each day. Interval: resampling players (their windows overlap)."""
from edge_lib import *
from edge_lib import _logs
rows=[]
logs=_logs()
for p in snaps()[6:-10:4]:
    lg=rep(p); t=pd.Timestamp(lg.today); f=logs[(logs.GAME_DATE>=t)&(logs.GAME_DATE<t+pd.Timedelta(days=14))]
    act=f.groupby("key")[["MIN"]+model.RAW].mean(); n=f.groupby("key").size()
    seen=lg.cur.GP
    own=set(lg._adds(())) ; ros={k for ks in lg.rosters.values() for k in ks}
    for k in act.index:
        if k not in lg.p.index or n[k]<3 or seen.get(k,0)<3 or lg.p_week.at[k,"MIN"]<8: continue
        w=lg.p_week.loc[k]; a=act.loc[k]
        val=lambda r: float(r.PTS+1.2*r.REB+1.5*r.AST+3*r.STL+3*r.BLK-r.TOV)  # one number in box-score units
        rows.append((lg.today,k,k in lg.proj.index,k in own,k in ros,a.MIN-w.MIN,a.PTS-w.PTS,a.FG3M-w.FG3M,val(a)-val(w),float(w.MIN)))
d=pd.DataFrame(rows,columns="day key expert top40fa rostered dMIN dPTS d3PM dFP MIN".split())
rng=np.random.default_rng(0)
def ci(x,c):  # resample players, every window of each with him
    g=x.groupby("key")[c].agg(["sum","size"]).to_numpy(float); i=rng.integers(0,len(g),(2000,len(g))); b=g[i,0].sum(1)/g[i,1].sum(1)
    return f"{x[c].mean():+.2f} [{np.percentile(b,2.5):+.2f}, {np.percentile(b,97.5):+.2f}]"
for nm_,x in (("no projection",d[~d.expert]),("projected",d[d.expert]),("no projection, 15+ min line",d[~d.expert&(d.MIN>=15)]),("projected, 15+ min line",d[d.expert&(d.MIN>=15)]),
              ("no projection, top-40 free agent",d[~d.expert&d.top40fa]),("projected, top-40 free agent",d[d.expert&d.top40fa])):
    print(f"{nm_:36s} rows {len(x):5d} players {x.key.nunique():4d}  MIN {ci(x,'dMIN')}  PTS {ci(x,'dPTS')}  3PM {ci(x,'d3PM')}  fantasy pts {ci(x,'dFP')}")
lg=live(js("whatif.json")); P=lg
for n in ("Meleek Thomas","Scoot Henderson","Ryan Rollins","Luguentz Dort"):
    k=lg.find(n); print(n,"projected" if k in lg.proj.index else "NO projection","season line",lg.p.loc[k,["MIN","PTS","FG3M"]].astype(float).round(1).to_dict(),"week",lg.p_week.loc[k,["MIN","PTS","FG3M"]].astype(float).round(1).to_dict(),"this season",lg.cur.loc[k,["GP","MIN","PTS","FG3M"]].astype(float).round(1).to_dict())
