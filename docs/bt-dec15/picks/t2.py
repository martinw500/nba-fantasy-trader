from bt_picks import *
import bt_picks
# does the replayed feed behave like the model says? Listed players' plays, by status and j-th game from the date; today's and tomorrow's truth
S=Season("2023-24"); rows=[]; cnt=[]
for D in pd.date_range("2023-11-20","2024-03-20",freq="5D"):
    if not (S.g.GAME_DATE==D).any(): continue
    lg,pairs,names=league(S,D,"now",0)
    played=set(zip(S.g.key,S.g.GAME_DATE.dt.strftime("%Y-%m-%d")))
    cnt.append((len(lg.inj),sum(i["status"]=="O" for i in lg.inj.values()),len(lg.fa)))
    own={k for t in lg.rosters.values() for k in t}|set(lg.fa)
    for k in own:
        for j,d in enumerate(lg.game_days(k,model.shift(lg.today,6)),1):
            rows.append((lg.inj.get(k,{}).get("status","") , k in lg.gameday and lg.gameday[k][0]==d and lg.gameday[k][2] or "", k in lg.fresh, j, lg._plays(k,d) if d<=lg.week_end else np.nan, (k,d) in played, d==lg.today, k in lg.fa))
x=pd.DataFrame(rows,columns=["st","listed","fresh","j","p","y","today","fa"]).dropna()
print(np.mean(cnt,0)); print(x.groupby(["st","listed","fresh"])[["p","y"]].agg(["mean","size"]).round(3).to_string())
print(x[(x.st=="")].groupby(["fresh","fa","j"])[["p","y"]].agg(["mean","size"]).round(3).to_string())
