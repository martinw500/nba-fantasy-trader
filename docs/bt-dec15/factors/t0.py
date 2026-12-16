import time, model, backtest as b, pandas as pd, numpy as np
b.use("2024-25"); t=time.time()
g,base=b.logs(b.SEASON), model.baseline(model.fetch(b.PREV),model.fetch(b.PREV2))
ex=b.experts(g,base); pre=model.prior(base,ex); print("setup",time.time()-t)
D=pd.Timestamp("2025-02-03"); T="TEAM_ABBREVIATION"
past=g[g.GAME_DATE<D]
def tm(n,f):
    t=time.time(); r=f(); print(n,round(time.time()-t,3)); return r
cur=tm("recent",lambda:model.recent(past,D)); line=tm("ros",lambda:model.ros(pre,cur))
team=past.sort_values("GAME_DATE").groupby("key")[T].last()
regs=line.index[line.MIN>=25]; regs=regs[regs.isin(cur.index)]
pool=line[line.index.isin(cur.index)|line.index.isin(regs)]
adj=tm("onoff",lambda:model.onoff(past,team,pool,regs,D))
h=tm("had",lambda:model.had(past,team,pool,regs,D,adj))
tm("gl",lambda:b.game_lifts(past,past[past.GAME_DATE>=D-pd.Timedelta(days=14)],team,regs,pool,adj))
print(len(regs),len(cur),len(past), g.columns.tolist())
print(len(base),base.index.is_unique)
