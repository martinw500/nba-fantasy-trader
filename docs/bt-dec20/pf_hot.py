# B24 quick check: FG%-only H2H weeks from real box scores.
# Policies: start everyone (up to 10) vs Play-for-FG% greedy sits (model-style odds) at gain thresholds.
import sys, numpy as np, pandas as pd
from math import erf, sqrt
from collections import defaultdict
PHI=lambda z: 0.5*(1+erf(z/sqrt(2)))
FROM=int(sys.argv[1]); NOISE=1.5; SLOTS=10; ROSTER=13; TEAMS=12
TH=[0,1,"h0","h1"]  # points of FG% odds a sit must gain
rng=np.random.default_rng(7)
out=[]
for season in ["2022-23","2023-24","2024-25","2025-26"]:
    g=pd.read_csv(f"/Users/martin/Code/nba-fantasy-trader/data/gamelogs_{season}.csv",usecols=["PLAYER_ID","GAME_DATE","MIN","FGM","FGA"])
    g["d"]=pd.to_datetime(g.GAME_DATE); g=g[g.MIN>0]
    top=g.groupby("PLAYER_ID").MIN.sum().nlargest(TEAMS*ROSTER+20).index.values
    g=g[g.PLAYER_ID.isin(top)].sort_values("d")
    lg=g.FGM.sum()/g.FGA.sum()
    start=g.d.min()+pd.Timedelta(days=28); start-= pd.Timedelta(days=start.weekday())
    mondays=pd.date_range(start, g.d.max()-pd.Timedelta(days=6), freq="7D")
    for mon in mondays:
        prior=g[g.d<mon]; pr=prior.groupby("PLAYER_ID")[["FGM","FGA"]].sum(); gp=prior.groupby("PLAYER_ID").size()
        wk=g[(g.d>=mon)&(g.d<mon+pd.Timedelta(days=7))]
        games={pid:dict(zip((x.d-mon).dt.days,zip(x.FGM,x.FGA))) for pid,x in wk.groupby("PLAYER_ID")}
        def proj(pid):
            m,a=(pr.loc[pid] if pid in pr.index else (0,0)); n=gp.get(pid,0)
            fga=a/n if n else 8.0; p=(m+100*lg)/(a+100)
            return fga,p
        P={pid:proj(pid) for pid in top}
        last=g[g.d<mon+pd.Timedelta(days=7)].groupby("PLAYER_ID")
        hist={pid:list(zip((x.d-mon).dt.days,x.FGM,x.FGA)) for pid,x in last}
        def hot(p,d):
            h=[r for r in hist.get(p,[]) if r[0]<d]
            if not h: return False
            _,m,a=h[-1]; return a>=8 and m/a>=P[p][1]+0.20
        for rep in range(4):
            ids=rng.permutation(top)[:TEAMS*ROSTER].reshape(TEAMS,ROSTER)
            for t in range(0,TEAMS,2):
                A,B=ids[t],ids[t+1]
                def lineup(team,day):  # everyone with a game, best FGA first, up to SLOTS
                    pl=[p for p in team if day in games.get(p,{})]
                    return sorted(pl,key=lambda p:-P[p][0])[:SLOTS]
                def rest(team,day0):   # expected makes, attempts, var from day0 on, starting everyone
                    E=Fa=V=0.0
                    for d in range(day0,7):
                        for p in lineup(team,d):
                            fga,pp=P[p]; E+=fga*pp; Fa+=fga; V+=NOISE*fga*pp*(1-pp)
                    return E,Fa,V
                def odds(sm,sa,E,Fa,V,om,oa,oE,oF,oV):
                    ta,to=sa+Fa,oa+oF
                    if ta<=0 or to<=0: return 0.5
                    mu=(sm+E)/ta-(om+oE)/to; sd=sqrt(V/ta**2+oV/to**2)+1e-9
                    return PHI(mu/sd)
                res={}
                for th in TH+["all"]:
                    sm=sa=om=oa=0; sits=0
                    for d in range(7):
                        lu=lineup(A,d)
                        if th!="all" and d>=FROM:
                            oE,oF,oV=rest(B,d)
                            def o(lu_):
                                E=Fa=V=0.0
                                for p in lu_:
                                    fga,pp=P[p]; E+=fga*pp; Fa+=fga; V+=NOISE*fga*pp*(1-pp)
                                E2,F2,V2=rest(A,d+1)
                                return odds(sm,sa,E+E2,Fa+F2,V+V2,om,oa,oE,oF,oV)
                            cur=o(lu)
                            while lu:
                                cand=[p for p in lu if not (isinstance(th,str) and hot(p,d))]
                                if not cand: break
                                best=max(((o([q for q in lu if q!=p]),p) for p in cand))
                                if (best[0]-cur)*100>(float(th[1:]) if isinstance(th,str) else th) and best[0]>cur: lu=[q for q in lu if q!=best[1]]; cur=best[0]; sits+=1
                                else: break
                        for p in lu: m,a=games[p][d]; sm+=m; sa+=a
                        for p in lineup(B,d): m,a=games[p][d]; om+=m; oa+=a
                    # pre-week odds for "close" tag
                    res[th]=(1.0 if sm/max(sa,1)>om/max(oa,1) else 0.0, sits)
                E,Fa,V=rest(A,0); oE,oF,oV=rest(B,0)
                out.append(dict(season=season,pre=odds(0,0,E,Fa,V,0,0,oE,oF,oV),**{f"w{k}":v[0] for k,v in res.items()},**{f"s{k}":v[1] for k,v in res.items()}))
    print(season,len(out),file=sys.stderr)
df=pd.DataFrame(out); df.to_csv("/private/tmp/claude-501/s/222289185114/scratchpad/pf_late.csv",index=False)
def rep(d,label):
    print(f"\n{label}: {len(d)} weeks")
    for th in TH:
        diff=d[f"w{th}"]-d["wall"]; se=diff.std()/sqrt(len(d))
        bys=" ".join(f"{s[2:4]}:{(x[f'w{th}']-x['wall']).mean()*100:+.2f}" for s,x in d.groupby("season"))
        print(f"  sit if gain >{th} pts: FG% won {d[f'w{th}'].mean()*100:.2f}% vs start-all {d['wall'].mean()*100:.2f}%  diff {diff.mean()*100:+.2f} ±{1.96*se*100:.2f}  sits/wk {d[f's{th}'].mean():.2f}  [{bys}]")
rep(df,"All weeks")
rep(df[(df.pre>0.3)&(df.pre<0.7)],"Close weeks (30-70% before Monday)")
