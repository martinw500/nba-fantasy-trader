"""Model's own chance vs what happened, this season, every morning T, by the state the feed put him in."""
from bt_inj_slips import *
d=load(); d=d[d.back & ~d.rest]
def state(r):
    if pd.notna(r.listed) and r.listed_day is not None:
        if r.d==r.listed_day: return f'listed {r.listed}: that game'
        if r.d>r.listed_day: return f'listed {r.listed}: later, '+('fresh' if r.fresh else 'missed')
    if r.ret<r['T']: return 'date passed, still listed'
    return f'{r.status} date ahead/today'
d['st']=d.apply(state,axis=1)
d['m']=d[d.st.str.contains('later')].groupby(['T','key']).d.rank()
d['jj']=np.where(d.st.str.contains('later'),d.m,np.where(d.st.str.contains('that game'),0,d.j)).astype(int)
t=d[d.jj<=3].groupby(['st','jj']).agg(n=("played","size"),pl=("key","nunique"),played=("played","mean"),model=("model","mean"))
for i,z in d[d.jj<=3].groupby(['st','jj']): t.loc[i,['lo','hi']]=boot(z,lambda q:q.played.mean(),B=400)
print(t.round(2).to_string())
d.to_pickle('states.pkl')
# the O dates: is the date simply the next game? (day-weighted: every morning it stood)
x=d[(d.st=='O date ahead/today')&(d.j<=4)].copy()
x['gap']=[sum(a<=q<b for q in SCHED.get(t,())) for a,b,t in zip(x['T'],x.ret,x.team)]  # team games before the date
x['sl']=x.slips.clip(upper=4)
print('\nO, every morning: team games before the date x j'); 
t=x.groupby([x.gap.clip(upper=4),'j']).agg(n=("played","size"),pl=("key","nunique"),played=("played","mean"),model=("model","mean")); print(t.round(2).unstack().to_string())
print('\nO, date within 1 game, by slips'); y=x[x.gap<=1]
t=y.groupby(['sl','j']).agg(n=("played","size"),pl=("key","nunique"),played=("played","mean"),model=("model","mean"))
for i,z in y.groupby(['sl','j']): t.loc[i,['lo','hi']]=boot(z,lambda q:q.played.mean(),B=400)
print(t.round(2).to_string())
print('\nO, date within 1 game, by games missed'); 
t=y[y.j<=2].groupby([pd.cut(y.missed,[-1,0,1,2,4,8,16,99]),'j'],observed=True).agg(n=("played","size"),pl=("key","nunique"),played=("played","mean"),model=("model","mean")); print(t.round(2).to_string())
x.to_pickle('odates.pkl')
