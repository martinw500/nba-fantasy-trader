# walk-forward: on a back-to-back's 2nd night, given he played the 1st, does his OWN earlier b2b record this season predict better than the league rate?
import pandas as pd, numpy as np, sys
from concurrent.futures import ProcessPoolExecutor
SE=['2021-22','2022-23','2023-24','2024-25','2025-26','2026-27']
def season(s):
    g=pd.read_csv(f'data/gamelogs_{s}.csv',usecols=['PLAYER_NAME','PLAYER_ID','TEAM_ABBREVIATION','GAME_DATE','MIN'])
    g['d']=pd.to_datetime(g.GAME_DATE); g=g[g.MIN>0]
    days={t:sorted(x.d.unique()) for t,x in g.groupby('TEAM_ABBREVIATION')}
    out=[]
    for (pid,t),x in g.groupby(['PLAYER_ID','TEAM_ABBREVIATION']):
        x=x.sort_values('d'); played=dict(zip(x.d,x.MIN)); first,last=x.d.min(),x.d.max()
        td=[d for d in days[t] if d>=first]; one=n=0
        for i in range(1,len(td)):
            a,b=td[i-1],td[i]
            if (b-a).days!=1: continue
            pa,pb=a in played,b in played
            prev=[played[d] for d in td[:i] if d in played]
            if pa and len(prev)>=8 and np.mean(prev)>=24:
                late=any(d not in played for d in td[max(0,i-6):i])
                out.append((s,x.PLAYER_NAME.iloc[0],b,pb,n,one,late))
            if pa or pb: n+=1; one+= pa!=pb
    return out
if __name__=='__main__':
    with ProcessPoolExecutor(4) as ex: r=sum(ex.map(season,SE),[])
    d=pd.DataFrame(r,columns='season name d played n one late'.split()); d['sat']=~d.played
    print('second nights after playing the first, 24+ min players:',len(d),'sat',round(d.sat.mean()*100,1),'%')
    d['hist']=np.select([d.n<3,d.one/d.n.clip(lower=1)>=.5,d.one/d.n.clip(lower=1)>=.25],['<3 pairs','sat one in 50%+','sat one in 25-50%'],'under 25%')
    print(d.groupby('hist').sat.agg(['count','mean']).round(3)); print(d[d.n>=3].groupby(['season','hist']).sat.agg(['count','mean']).round(3).unstack(0).to_string())
    br=lambda p,y:((p-y)**2).mean()*100; ll=lambda p,y:-(np.log(np.where(y,p,1-p))).mean()
    tot=[]
    for s in SE[1:]:
        tr,te=d[d.season<s],d[d.season==s].copy()
        from itertools import product
        base=tr.groupby('late').sat.mean(); p0=te.late.map(base).values; q0=tr.late.map(base).values
        mu=(tr.one.sum()/tr.n.sum())
        def f(z,q,m,w): r=(z.one+m*mu)/(z.n+m); o=np.log(q/(1-q))+w*(np.log(r/(1-r))-np.log(mu/(1-mu))); return 1/(1+np.exp(-o))
        m,w=min(product([1,2,3,5,8,12],[0,.25,.5,.75,1,1.25]),key=lambda a:ll(f(tr,q0,*a),tr.sat))
        p1=f(te,p0,m,w); y=te.sat.values; tot.append((len(te),br(p0,y),br(p1,y),ll(p0,y),ll(p1,y)))
        print(s,'fit on earlier seasons m,w',m,w,'Brier %.2f -> %.2f  logloss %.4f -> %.4f'%tot[-1][1:], 'n',len(te))
        if s=='2026-27':
            te['p0'],te['p1']=p0,p1; t=te[te.name=='Paul George']; print(t[['d','n','one','late','played','p0','p1']].to_string())
            r=f(pd.DataFrame({'n':[7],'one':[5]}),np.array([base[False]]),m,w); print('George tomorrow: chance to play, league rate %.0f%%, with his history %.0f%%'%(100-100*base[False],100-100*r[0]))
