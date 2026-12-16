"""bt_scratch.py: a player who sat his team's last game and is on no injury list: how often does he play the next ones, against
what League._plays() says (his availability, no cut)? Every game day, 10+ minute lines, five seasons (the NBA's report on the day) and 2026-27
(ESPN's archived feed, what the app reads)."""
from bt_picks import *

rows = []
for season in (*PAST, NOW):
    S = Season(season)
    S.name_of = {**S.base.PLAYER_NAME.to_dict(), **S.g.drop_duplicates("key").set_index("key").PLAYER_NAME.to_dict()}
    played = set(zip(S.g.key, S.g.GAME_DATE))
    for D in sorted(S.g.GAME_DATE.unique()):
        D = pd.Timestamp(D)
        if D < bt.monday(S.g, 2):
            continue
        past = S.g[S.g.GAME_DATE < D]
        by = past.sort_values("GAME_DATE").groupby("key")
        team, cur = by[T].last(), bt.per_game(past)
        line = model.ros(S.pre, model.recent(past, D))
        inj = {model.norm(n) for n in feed(S, D, past, line, team, np.random.default_rng(0))}
        tg = past.drop_duplicates([T, "GAME_DATE"]).sort_values("GAME_DATE").groupby(T).GAME_DATE.apply(list)
        ks = [k for k in cur.index if line.MIN[k] >= 10 and k not in inj]
        av = model.availability(S.base.GP.reindex(ks), cur.GP.reindex(ks), team[ks].map(tg.map(len)).astype(float))
        lastd = by.GAME_DATE.max()
        for k in ks:
            miss = sum(d > lastd[k] for d in tg[team[k]])
            if not miss:
                continue
            nx = [d for d in S.sched.get(team[k], ()) if iso(D) <= d <= min(iso(S.last_day), iso(day(D, 6)))][:3]
            for j, d in enumerate(nx, 1):
                rows.append((season, D, k, miss, float(line.MIN[k]), float(av[k]), j, (k, pd.Timestamp(d)) in played, d == iso(D)))
d = pd.DataFrame(rows, columns=["season", "day", "key", "miss", "min", "rate", "j", "y", "today"])
d.to_pickle("scratch.pkl")
print(d[d.j == 1].groupby("season")[["rate", "y"]].mean().assign(n=d[d.j == 1].groupby("season").size()).round(3).to_string())
d["mb"], d["lb"] = pd.cut(d.miss, [0, 1, 2, 4, 8, 99]), pd.cut(d["min"], [9, 15, 20, 25, 48])
for lab, x in (("past", d[d.season != NOW]), (NOW, d[d.season == NOW])):
    print(lab, "played / said by games sat in a row (rows) and minutes line (columns), his next game")
    x = x[x.j == 1]
    print((x.groupby(["mb", "lb"], observed=True).y.mean().unstack().round(2).astype(str) + " / " + x.groupby(["mb", "lb"], observed=True).rate.mean().unstack().round(2).astype(str) + " n" + x.groupby(["mb", "lb"], observed=True).size().unstack().astype(str)).to_string())
print(d.groupby([d.season == NOW, "j"])[["rate", "y"]].mean().round(3).to_string())
