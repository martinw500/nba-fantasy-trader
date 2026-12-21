"""Dec 21: ESPN return dates on "will be re-evaluated in N weeks" notes against ordinary dates: when did he really play?
Every distinct (player, return date) an O listing carried, dates already reached; team games from the date until he played.
PYTHONPATH=. .venv/bin/python docs/bt-dec21/reeval.py"""
import glob, json, re
import numpy as np, pandas as pd
import model
NUM = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten".split())}
def window(note):
    """(lo, hi) days to the re-evaluation, None without a stated length"""
    m = re.search(r"re-?evaluat\w*\b.{0,30}?\b(?:in|roughly|approximately|next)\s+(?:the next |approximately |roughly |about |at least )*([a-z]+|\d+)(?:[- ]*(?:to|-)[- ]*([a-z]+|\d+))?[- ]+(day|week|month)", note, re.I)
    if not m: return None
    v = [NUM.get(x.lower(), int(x) if x.isdigit() else None) for x in m.group(1, 2) if x]
    if None in v: return None
    u = {"day": 1, "week": 7, "month": 30}[m[3].lower()]
    return v[0] * u, v[-1] * u
lg = model.load(); done = lg.logs.GAME_DATE.max().date().isoformat()
played = set(zip(lg.logs.key, lg.logs.GAME_DATE.dt.date.astype(str)))
rows = {}
for f in sorted(glob.glob(str(model.DATA / "injuries_2026-*.json"))):
    day = f[-15:-5]
    for name, i in json.load(open(f)).items():
        r, note = i.get("return") or "", i.get("note", "")
        k = lg.find(name, strict=False)
        if i["status"] != "O" or r <= day or r > done or k not in lg.p.index or lg.p_week.at[k, "MIN"] < 10: continue
        w = window(note); re_ = bool(re.search(r"re-?evaluat", note, re.I))
        nd = pd.Timestamp((i.get("date") or day)[:10])
        gap = (pd.Timestamp(r) - nd).days
        rows[name, r] = dict(name=name, k=k, r=r, day=day, reeval=re_, w=w, gap=gap, past=gap - w[1] if w else None, note=note)
d = pd.DataFrame(rows.values())
def back(x):
    gs = [g for g in lg.sched.get(lg.nba.get(x.k), ()) if x.r <= g <= done]
    j = next((n for n, g in enumerate(gs, 1) if (x.k, g) in played), None)
    return pd.Series({"games": len(gs), "back": j})
d = d.join(d.apply(back, axis=1))
d = d[d.games > 0]
def table(x, lab):
    s = [f"by {j}: {np.mean([b <= j if b == b and b is not None else False for b in y.back]):.2f} (n {len(y)})" for j in (1, 2, 3, 4) if len(y := x[x.games >= j])]
    print(f"{lab:46} dates {len(x):3} players {x.k.nunique():3}  played " + "  ".join(s))
last = d.sort_values("day")
table(last[~last.reeval], "no re-evaluation in the note")
table(last[last.reeval], "re-evaluated note, any")
z = last[last.reeval & last.past.notna()]
table(z[z.past <= 3], "  date = the re-evaluation (within 3 days)")
table(z[z.past > 3], "  date 4+ days after it")
print(z[["name", "day", "r", "w", "gap", "past", "games", "back"]].to_string())
cur = json.load(open(model.DATA / "injuries.json"))
print("\nnow:")
for n, i in cur.items():
    if not i.get("date"): continue
    if (w := window(i.get("note", ""))) and i["return"]: print(f"  {n}: note {i['date'][:10]} +{w} -> {i['return']} ({(pd.Timestamp(i['return'])-pd.Timestamp(i['date'][:10])).days} d)")
