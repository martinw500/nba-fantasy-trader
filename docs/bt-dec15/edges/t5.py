"""Reproduce the 14-player bug on the Dec 15 data with one what-if."""
from bt_edges import *
for W in ({"Cameron Boozer":{"health":"healthy"}},{"Damian Lillard":{"health":"healthy"}},{"Damian Lillard":{"health":"healthy"},"Cameron Boozer":{"health":"healthy"}},
          {"Cameron Boozer":{"health":"healthy","pct":-50}}):
    lg=live(W); L=lg._leaning(); pk=lg._drop_pick()
    n=len(L._playing(L.rosters[L.me]))
    print(W,"stuck",lg._stuck(),"pick",lg.drops()["picks"],"drop_pick",pk and pk[1],"active in This week / Try a move",n,"title",100*lg.playoffs["teams"][lg.me]["title"],"->",100*L.playoffs["teams"][L.me]["title"], "season",round(100*lg.outlook(lg.me)["win"],1),round(100*L.outlook(L.me)["win"],1))
    r=lg.add_drop("Meleek Thomas","Bilal Coulibaly"); print("   move Thomas/Coulibaly: net",r["net"],r["win"],r["win_after"],"title",r["title"],r["verdict"],"activate",r.get("activate"),[ (d["name"],d["auto"]) for d in r["drop"]], "week",r["week"]["win"])
