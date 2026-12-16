"""Where each side's rest of the week came from: players held at the call vs added after it. .venv/bin/python bt_opp.py"""
import numpy as np, pandas as pd, model
from bt_league import get, RAW, CATS, CNT, LIN, SPAN, DAYS
from bt_real import boot, fmt, T, M
from datetime import datetime
from zoneinfo import ZoneInfo
I = {c: RAW.index(c) for c in RAW}
f1 = T.sort_values("from").drop_duplicates("cl")
print("\n\n===== opponents =====")
print("Martin's lost weeks, each side at the first call: expected PTS / got; starts expected / got (from players held then, added later)")
for w in (2, 3, 4, 5, 6, 7):
    m = M[(M.week == w) & M.me].sort_values("from").iloc[0]
    for t in (m.a, m.b):
        r = f1[(f1.week == w) & (f1.team == t)].iloc[0]
        print(f"  w{w} {t:18} PTS {r.pred[I['PTS']]:.0f} / {r.act[I['PTS']]:.0f} (held {r.own[I['PTS']]:.0f}, added {r.new[I['PTS']]:.0f})  REB {r.pred[I['REB']]:.0f}/{r.act[I['REB']]:.0f} AST {r.pred[I['AST']]:.0f}/{r.act[I['AST']]:.0f} STL {r.pred[I['STL']]:.0f}/{r.act[I['STL']]:.0f} BLK {r.pred[I['BLK']]:.0f}/{r.act[I['BLK']]:.0f} 3PM {r.pred[I['FG3M']]:.0f}/{r.act[I['FG3M']]:.0f} TOV {r.pred[I['TOV']]:.0f}/{r.act[I['TOV']]:.0f}  starts {r.starts:.1f} (streamed {r.starts_fa:.1f}, hurt {r.inj_g:.1f}) / {r.own_n + r.new_n} (held {r.own_n}, added {r.new_n})")
# adds: what teams do
ET = ZoneInfo("America/New_York")
wk = lambda d: next((w for w, (a, b) in SPAN.items() if a <= d <= b), 0)
A = pd.DataFrame([{**m, "day": datetime.fromtimestamp(m["ts"], ET).date().isoformat()} for m in LIN["moves"] if m["add"]])
A["week"] = A.day.map(wk); A = A[A.week.between(1, 7)]
A["late"] = [(pd.Timestamp(d) - pd.Timestamp(SPAN[w][0])).days for d, w in zip(A.day, A.week)]
print("\nadds per team-week (weeks 1-7):", A.groupby(["team", "week"]).size().unstack(fill_value=0).to_string())
n = A.groupby(["team", "week"]).size().unstack(fill_value=0).reindex(DAYS["2026-12-13"].keys(), fill_value=0).stack()
print("mean adds a team-week", round(n.mean(), 2), "share of team-weeks using 0/1/2/3/4:", n.value_counts(normalize=True).sort_index().round(2).to_dict())
print("adds by day of the matchup:", A.late.value_counts().sort_index().to_dict())
# expected v got starts, held and added, at first call; per side
for n_, x in f1.groupby("side"):
    print(f"\n{n_}: first calls, per team-week: starts expected {x.starts.mean():.1f} (of them a streamed free agent's {x.starts_fa.mean():.2f}, hurt players' {x.inj_g.mean():.2f}); got {(x.own_n+x.new_n).mean():.1f}: held {x.own_n.mean():.1f}, added later {x.new_n.mean():.1f}")
    P_, S_, N_, O_ = (np.stack(x[c]) for c in ("pred", "pred_nostream", "new", "own"))
    print("   PTS expected", P_[:, 3+3].mean().round(0) if 0 else round(P_[:, I['PTS']].mean(), 1), "no streams", round(S_[:, I['PTS']].mean(), 1), "got held", round(O_[:, I['PTS']].mean(), 1), "added", round(N_[:, I['PTS']].mean(), 1))
o = f1
b = boot(o.own_n + o.new_n - o.starts, o.cl)
print("all teams: starts got - expected", fmt(b, 1))
for n_, x in T[(T["from"] != "x")].groupby("side"):
    print(n_, "every snapshot: starts got / expected", fmt(boot((x.own_n + x.new_n - x.starts), x.cl), 1), "expected mean", round(x.starts.mean(), 1))
# what opponents' adds cost: odds at the first call with each opponent's later adds known
fm = M.sort_values("from").drop_duplicates("mk")
key = {(r.file, r.team): r for r in T.itertuples()}
rows = []
for m in M.itertuples():
    a, b = key[m.file, m.a], key[m.file, m.b]
    rows.append((m.file, m.mk))
