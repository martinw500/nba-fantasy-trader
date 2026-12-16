from bt_inj_slips import *
d=pd.read_pickle('slips.pkl') if 0 else load()
x=d[d.back & ~d.rest & (d.ret>=d['T'])].copy()
def tab(y,g,B=400):
    t=y.groupby(g,observed=True).agg(n=("played","size"),pl=("key","nunique"),played=("played","mean"),model=("model","mean"))
    for i,z in y.groupby(g,observed=True):
        t.loc[i,["lo","hi"]]=boot(z,lambda q:q.played.mean(),B=B)
    return t.round(2).to_string()
# A: after a listing: the listed game, then the games after it
L=x[x.listed.notna()].copy()
L['rel']=np.where(L.d==L.listed_day,0,0)
L=L[L.d>=L.listed_day]; L['rel']=L.groupby(['T','key']).d.rank().astype(int)-1
L=L[L.lead>=0]
print("LISTED: rel 0 = the listed game, 1.. the team's next ones"); print(tab(L[L.rel<=3],['listed','rel']))
print("split by whether already missed games"); print(tab(L[(L.rel<=2)&(L.listed!='probable')],['listed',pd.cut(L.missed,[-1,0,2,5,100]),'rel']))
# given he sat the listed game: next?
m=L[L.rel==0].set_index(['T','key']).played
L['sat0']=~L.set_index(['T','key']).index.map(m).to_numpy(bool)
print(tab(L[(L.rel.between(1,3))],['listed','sat0','rel']))
