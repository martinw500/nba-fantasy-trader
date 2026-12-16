import time, numpy as np, pandas as pd, bt_factors_build as B
s="2024-25"; g,base,ex,pre=B.setup(s); tr=B.moves(g)
t=time.time(); rep=B.reports(); print("rep",time.time()-t)
for (gd,tt),m in rep["pm"][0].items(): B.REPDAY.setdefault(gd,{})[gd,tt]=m
print({w:(len(o),len(n),len(d)) for w,(o,n,d) in rep.items()})
for D in ("2024-10-27","2025-02-12","2025-03-20"):
    t=time.time(); x,W=B.day_rows(g,base,ex,pre,tr,pd.Timestamp(D),np.random.default_rng(0),rep); print(D,x.shape,round(time.time()-t,2), x.filed_pm.mean(),x.filed_am.mean())
    print(x[["lk_MIN","lm_MIN","lb_MIN","lt_MIN"]].corr().round(2).to_string()); print(pd.crosstab(x.st,x.played))
