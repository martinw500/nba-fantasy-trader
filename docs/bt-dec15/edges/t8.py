"""The app's opponent switch (lg.matchup replaced on the running league) and the CLI's --vs against a league built with that opponent."""
from bt_edges import *
from edge_lib import _parts
import copy
raw=_parts()["raw"]; bad=0; n=0
for W in (js("whatif.json"), {"Damian Lillard":{"health":"out","until":"2026-12-18"}}, {"Cameron Boozer":{"health":"out","until":"2026-12-17"},"Damian Lillard":{"health":"out","until":"2026-12-17"}}, {"Damian Lillard":{"health":"healthy"}}):
    lg=live(W); lg.this_week(); lg.drops()   # the page has been open: caches warm
    for o in [t for t in lg.rosters if t!=lg.me]:
        fresh=live(W, raw={**copy.deepcopy(raw),"matchup":{**raw["matchup"],"opponent":o}})
        cli=lg.this_week(o)
        app=copy.copy(lg); app.matchup={**lg.matchup,"opponent":o}; a=app.this_week()
        f=fresh.this_week(); n+=1
        hold=lambda w: [(h["name"],h["parked"],h["day"]) for h in w["held"]]+w["assumes"]
        if abs(a["win"]-f["win"])>.05 or abs(cli["win"]-f["win"])>.05 or hold(a)!=hold(f):
            bad+=1; print(list(W)[0], o,"fresh",f["win"],hold(f),"| app",a["win"],hold(a),"| cli --vs",cli["win"],hold(cli))
print(bad,"of",n)
