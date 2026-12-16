"""Every add a team really made (weeks 2-7) against the model's list for that team on the snapshot before it.
.venv/bin/python bt_adds.py"""
import pickle, numpy as np, pandas as pd, model
from bt_advice_report import R, boot, fmt
from bt_league import LIN, SPAN
from datetime import datetime
from zoneinfo import ZoneInfo
ET = ZoneInfo("America/New_York")
name = {}
rows = []
R["effrank"] = R.groupby("td").eff.rank(ascending=False)
R["rcrank"] = R.groupby("td").rc.rank(ascending=False, method="first")
top = R[R["rank"] == 1].set_index("td"); bye = R[R.effrank == 1].set_index("td"); t3 = R[R["rank"] <= 3].groupby("td")[["rc", "rw", "tot14"]].mean(); e3 = R[R.effrank <= 3].groupby("td")[["rc", "tot14"]].mean()
med = R[R["min"] >= 15].groupby("td")[["rc", "tot14"]].median()
for m in LIN["moves"]:
    if not m["add"]: continue
    d, k = datetime.fromtimestamp(m["ts"], ET).date().isoformat(), model.norm(m["add"])
    x = R[(R.team == m["team"]) & (R["add"] == k) & (R["from"] <= d) & (R["from"] >= model.shift(d, -3))]
    wk = next((w for w, (a, b) in SPAN.items() if a <= d <= b), 0)
    x = x[x.week == wk]
    rows.append({"team": m["team"], "day": d, "add": k, "drop": m["drop"] and model.norm(m["drop"]), "week": wk, "seen": len(x) > 0,
                 **(x.sort_values("from").iloc[-1][["td", "tw", "rank", "effrank", "pc", "rc", "rw", "pw", "tot14", "gp14", "n_fa", "me", "v", "v_got"]].to_dict() if len(x) else {})})
A = pd.DataFrame(rows); A = A[A.week.between(2, 7)]
S = A[A.seen].copy()
print(f"\n===== real adds, weeks 2-7: {len(A)}; on a snapshot of the 3 days before, healthy and on waivers: {len(S)} (the rest: added between stored snapshots, hurt, or already gone)")
S["me"] = S.me.astype(bool)
print(f"where the model had them: this week's list median place {S['rank'].median():.0f} of {S.n_fa.median():.0f}; top 10 {100*(S['rank'] <= 10).mean():.0f}%; by season value median {S.effrank.median():.0f}, top 10 {100*(S.effrank <= 10).mean():.0f}%")
j = lambda t, c: t.reindex(S.td)[c].to_numpy()
for n, i in (("all", np.ones(len(S), bool)), ("Martin", S.me.to_numpy()), ("others", ~S.me.to_numpy())):
    s = S[i]
    print(f"  {n} ({len(s)}): this week real {fmt(boot(s.rc, s.tw), 1, 3)} categories (model said {s.pc.mean():+.3f}); the model's top pick that day {fmt(boot(j(top, 'rc')[i], s.tw), 1, 3)}; top pick minus the real add {fmt(boot(j(top, 'rc')[i] - s.rc.to_numpy(), s.tw), 1, 3)}; top 3 minus it {fmt(boot(j(t3, 'rc')[i] - s.rc.to_numpy(), s.tw), 1, 3)}")
    print(f"       14 days: the add's total value {s.tot14.mean():.1f}; best free agent by season value {j(bye, 'tot14')[i].mean():.1f}, top 3 {j(e3, 'tot14')[i].mean():.1f}, the median 15+ minute free agent {j(med, 'tot14')[i].mean():.1f}; top 3 minus the add {fmt(boot(j(e3, 'tot14')[i] - s.tot14.to_numpy(), s.tw), 1, 1)}")
for lo, hi in ((1, 5), (6, 20), (21, 60), (61, 400)):
    s = S[S["rank"].between(lo, hi)]
    if len(s): print(f"  adds the model ranked {lo}-{hi} for this week ({len(s)}): predicted {s.pc.mean():+.3f} real {fmt(boot(s.rc, s.tw), 1, 3)}; 14-day total {s.tot14.mean():.1f}")
print("\nTop pick, predicted minus real categories:")
t = R[R["rank"] == 1].sort_values(["team", "from"]).drop_duplicates(["tw", "add"])
print("  all", fmt(boot(t.pc - t.rc, t.tw), 1, 3), " others", fmt(boot((t.pc - t.rc)[~t.me], t.tw[~t.me]), 1, 3), " ranks 2-10", fmt(boot(*(lambda x: (x.pc - x.rc, x.tw))(R[R["rank"].between(2, 10) & R.td.isin(t.td)])), 1, 3))
# planted check: the same scoring with the predictions shuffled among the day's free agents must find nothing
rng = np.random.default_rng(1); E = R[R.td.isin(t.td)].copy()
E["sh"] = E.groupby("td").pc.transform(lambda x: rng.permutation(x.to_numpy()))
ic = E.groupby("td").apply(lambda x: x[["sh", "rc"]].corr(method="spearman").iloc[0, 1])
sh = E.loc[E.groupby("td").sh.idxmax()]
print(f"check, predictions shuffled within the day: rank correlation {ic.mean():+.3f}, top pick's real gain {sh.rc.mean():+.3f} (the real ranking: +0.433, {t.rc.mean():+.3f})")
