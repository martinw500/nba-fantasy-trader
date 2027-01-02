import sys; sys.path.insert(0,'.')
import numpy as np, pandas as pd, backtest as b, model
from concurrent.futures import ProcessPoolExecutor
from itertools import product
SE=["2021-22","2022-23","2023-24","2024-25","2025-26","2026-27"]
if __name__=='__main__':
    with ProcessPoolExecutor(6) as ex: d=pd.DataFrame([r for rs in ex.map(b.ahead_rows,SE) for r in rs],columns=["season","week","dow","ahead","game","miss","played","b2b","late","b1","pairs","one"])
    d.to_pickle(__import__('os').environ['S']+'/ahead.pkl'); d['base']=1-model.fresh_plays(1-d.miss,d.game,d.b2b,d.late)
    print(len(d)); d['r']=pd.cut((d.one+1e-9)/d.pairs.clip(lower=1),[-1,.25,.5,1.1],right=False); d.loc[d.pairs<3,'r']=None
    for nm,x in (('2nd night, next game',d[d.b2b&(d.game==1)]),('2nd night, later',d[d.b2b&(d.game>1)]),('1st night',d[d.b1&~d.b2b]),('neither',d[~d.b1&~d.b2b])):
        print(nm); print(x.groupby('r',observed=True).apply(lambda y:pd.Series({'n':len(y),'sat':1-y.played.mean(),'model':y.base.mean()})).round(3).to_string())
    lo=lambda p:np.log(p/(1-p)); sg=lambda z:1/(1+np.exp(-z))
    def ll(x,sh): p=np.clip(sg(lo(np.clip(x.base,1e-4,1-1e-4))+sh),1e-4,1-1e-4); return -np.where(x.played,np.log(1-p),np.log(p)).mean(),1000*((p-~x.played)**2).mean()
    for nm,x in (('2nd',d[d.b2b]),('1st',d[d.b1&~d.b2b])):
        mu=round(x.one.sum()/x.pairs.sum(),3); print(nm,'mu',mu,len(x))
        f=lambda x,m,w:w*(lo((x.one+m*mu)/(x.pairs+m))-lo(mu)); G=list(product([2,4,6,8,12,16,24],[.5,.75,1,1.25,1.5,2]))
        for s in SE+['all']:
            tr=x[x.season!=s]; te=x if s=='all' else x[x.season==s]
            m,w=min(G,key=lambda g:ll(tr,f(tr,*g))[0]); a,c=ll(te,0),ll(te,f(te,m,w)); print(s,'m',m,'w',w,'logloss %.4f -> %.4f Brier %.2f -> %.2f'%(a[0],c[0],a[1],c[1]),len(te))
