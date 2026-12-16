"""The changed picks one by one (decide_*.pkl), then Dec 15's adds for Martin's team under both rules."""
import glob
import pandas as pd
import model
d = pd.concat([pd.read_pickle(f) for f in sorted(glob.glob("decide_[0-9].pkl"))]).fillna({"add": "-", "drop": "-", "day": "-"}).set_index(["T", "team", "rule"])
A, B = d.xs("now", level="rule"), d.xs("fix", level="rule")
for i in A.index:
    a, b = A.loc[i], B.loc[i]
    if (a["add"], a["drop"], a["day"]) != (b["add"], b["drop"], b["day"]):
        print(*i, f"| now {a['add']} for {a['drop']} {a['day']} (said {a['gain']}, did {a['real']:+.1f}) | fix {b['add']} for {b['drop']} {b['day']} (said {b['gain']}, did {b['real']:+.1f}) | doubtful", [k for k, v in a["listed"].items() if v[2] == "doubtful"])
F = dict(model.LISTED_LATE)
for lab, l in (("now", {}), ("fix", F)):
    model.LISTED_LATE = l
    lg = model.replay("snapshots/yahoo-2026-12-15.json"); w = lg.this_week()
    print(lab, w["win"], [(x["name"], x["drop"], x["day"], x["win"], x["gain"]) for x in w["streams"][:5]], "| plan", [(m["day"], m["add"], m["drop"]) for m in (w["plan"] or {}).get("moves", [])])
