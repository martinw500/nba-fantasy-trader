import os,sys; sys.path.insert(0,'.')
import numpy as np, pandas as pd, model, warnings; warnings.filterwarnings('ignore')
d=pd.read_pickle(os.environ['S']+'/ahead.pkl'); d['base']=1-model.fresh_plays(1-d.miss,d.game,d.b2b,d.late)
lo=lambda p:np.log(p/(1-p)); sg=lambda z:1/(1+np.exp(-z)); mu=.124
def pr(x,m,w):
    sh=w*(lo((x.one+m*mu)/(x.pairs+m))-lo(mu)); return np.clip(1-model.fresh_plays(1-x.miss,x.game,True,x.late,sh) if x.b2b.all() else sg(lo(np.clip(x.base,1e-4,.9999))+sh),1e-4,.9999)
L=lambda p,x:-np.where(x.played,np.log(1-p),np.log(p)).mean(); B=lambda p,x:1000*((p-~x.played)**2).mean()
for nm,x in (('2nd',d[d.b2b]),('1st',d[d.b1&~d.b2b])):
    S=sorted(x.season.unique()); rows=[]
    for m in (8,12,16,24,32,48):
        for w in (.5,.75,1,1.25,1.5): 
            p=pr(x,m,w); rows.append((m,w,L(p,x),B(p,x),*[1000*(L(p[x.season==s],x[x.season==s])-L(np.clip(x.base[x.season==s],1e-4,.9999),x[x.season==s])) for s in S]))
    r=pd.DataFrame(rows,columns=['m','w','ll','brier']+S).sort_values('ll'); print(nm,'base ll %.4f brier %.2f'%(L(np.clip(x.base,1e-4,.9999),x),B(x.base,x))); print(r.head(8).round(4).to_string())
    m,w=r.iloc[0][['m','w']]; p=pr(x,m,w); x=x.assign(p=p); print(x.groupby(pd.cut(x.p,[0,.05,.1,.15,.2,.3,.4,1])).apply(lambda y:pd.Series({'n':len(y),'sat':1-y.played.mean(),'new':y.p.mean(),'old':y.base.mean()})).round(3).to_string())
