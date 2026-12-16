"""Bug 2 by hand on test_model's fixture: one / two healthy players stuck in IL slots, roster full. Active count on
_leaning(), This week's keys, and what this_week()['assumes'] says. RV=. or t"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.environ.get("RV", ".")))
import numpy as np, pandas as pd, model
import test_model as T
lg, base, cur = T.league()
pl = lambda n, **k: {"name": n, "pos": "", "status": "", "slot": "BN", **k}
ds = [f"2026-10-{d}" for d in range(26, 32)]
for back in ([("Back A", 60)], [("Back A", 197)], [("Back A", 197), ("Back B", 196)], [("Back A", 60), ("Back B", 196)], [("Back A", 60), ("Back B", 61)]):
    ex = model.keyed(pd.DataFrame([T.line(n, i) for n, i in back]))
    x = model.League({**lg.snap, "matchup": {"opponent": "Them", "week_start": ds[0], "week_end": "2026-11-01"}, "teams": {
        **lg.snap["teams"], "Me": lg.snap["teams"]["Me"] + [pl(n, slot="IL", il=False) for n, _ in back]}}, pd.concat([base, ex]),
        pd.concat([cur, ex.assign(GP=5)]), sched={"XXX": ds}, today=model.date(2026, 10, 26))
    L = x._leaning(); pk = x._drop_pick()
    keys, start, until = L._week_side("Me")
    tw = x.this_week() if hasattr(x, "this_week") else {}
    print(back, "| picks", pk and [x.p.at[c, "PLAYER_NAME"] for c in ([pk[1]] if isinstance(pk[1], str) else pk[1])], "| active on _leaning", len(L._playing(L.rosters["Me"])),
          "| this week keys live", sum(until.get(k, "9") >= ds[0] for k in keys), "| assumes", tw.get("assumes"),
          "| season %.2f" % (100 * L.outlook("Me")["win"]))
