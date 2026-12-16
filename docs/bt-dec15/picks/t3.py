from bt_picks import *
import bt_picks
# O players' real chance of playing the j-th game from the simulated date, by the lateness q used to make the date; real ESPN on 2026-27
for season,qs,rng_ in (("2023-24",(0.88,),pd.date_range("2023-11-20","2024-03-20",freq="5D")),("2022-23",(0.88,),pd.date_range("2022-11-20","2023-03-20",freq="5D")),("2026-27",(0,),pd.date_range("2026-11-01","2026-12-08",freq="2D"))):
    S=Season(season); played=set(zip(S.g.key,S.g.GAME_DATE.dt.strftime("%Y-%m-%d")))
    for q in qs:
        bt_picks.SIM_LATE=q
        rows=[]
        for D in rng_:
            if not (S.g.GAME_DATE==D).any(): continue
            past=S.g[S.g.GAME_DATE<D]; S.name_of={**S.base.PLAYER_NAME.to_dict(), **S.g.drop_duplicates("key").set_index("key").PLAYER_NAME.to_dict()}
            team=past.sort_values("GAME_DATE").groupby("key")[T].last().combine_first(S.first_team)
            line=model.ros(S.pre, model.recent(past, D)); cur=bt.per_game(past)
            inj=feed(S,D,past,line,team,np.random.default_rng(D.day))
            for n,i in inj.items():
                k=model.match(n,line.index) or model.norm(n)
                if i["status"] not in("O","DTD") or k not in line.index or line.MIN[k]<15 or model.LISTED.search(i.get("note","")) or k not in team.index: continue
                ds=[d for d in S.sched.get(team[k],()) if max(i["return"],iso(D))<=d<=min(iso(day(D,6)), iso(S.last_day))]
                for j,d in enumerate(ds,1): rows.append((i["status"],j,(k,d) in played, i["return"]<=iso(day(D,1))))
        x=pd.DataFrame(rows,columns=["st","j","y","soon"])
        print(season,q,x.groupby(["st","j"]).y.agg(["mean","size"]).round(2).T.to_string()); 
