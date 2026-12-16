"""Reads decide_*.pkl: which picks changed between the rules and which did better, paired on the same team and day."""
import glob
import numpy as np, pandas as pd
from bt_inj_panel import LOGS, SCHED, DONE
rng = np.random.default_rng(9)
d = pd.concat([pd.read_pickle(f) for f in sorted(glob.glob("decide_[0-9].pkl"))], ignore_index=True)
print("errors", (d.rule == "error").sum(), "; days", d["T"].nunique(), "; team-days", d[d.rule == "now"].shape[0])
d = d[d.rule != "error"]
d["wk"] = d.team + d.end
w = d.set_index(["T", "team", "rule"])
played = set(zip(LOGS.key, LOGS.GAME_DATE.astype(str).str[:10]))
def boot(x, k, B=4000):
    g = pd.DataFrame({"d": x, "k": k}).groupby("k").d.agg(["sum", "count"]).to_numpy(float); i = rng.integers(0, len(g), (B, len(g)))
    return np.percentile(g[i, 0].sum(1) / g[i, 1].sum(1), [2.5, 97.5])
for a, b in (("date", "now"), ("now", "fix")):
    A, B = (w.xs(r, level="rule") for r in (a, b))
    B = B.reindex(A.index)
    ch = (A["add"].fillna("") != B["add"].fillna("")) | (A["drop"].fillna("") != B["drop"].fillna("")) | (A["day"].fillna("") != B["day"].fillna(""))
    ad = (A["add"].fillna("") != B["add"].fillna("")); dr = A["drop"].fillna("") != B["drop"].fillna("")
    x = (B.real - A.real)[ch].astype(float)
    print(f"\n{a} -> {b}: {len(A)} team-days; top pick changed on {ch.sum()} ({100 * ch.mean():.0f}%): the add {ad.sum()}, the drop {dr.sum()}; on {A[ch].reset_index()['T'].nunique()} days, {A[ch].wk.nunique()} team-weeks")
    if len(x) > 3:
        lo, hi = boot(x.to_numpy(), A.wk[ch].to_numpy()); l2, h2 = boot(x.to_numpy(), x.reset_index()["T"].to_numpy())
        print(f"  realized win % of the week, new pick minus old: {x.mean():+.2f} points a changed pick ({lo:+.2f} to {hi:+.2f} by team-week; {l2:+.2f} to {h2:+.2f} by day); better {int((x > 0).sum())}, worse {int((x < 0).sum())}, same {int((x == 0).sum())}; per team-day {(B.real - A.real).astype(float).mean():+.3f}")
    mv = (B.win - A.win).astype(float); print(f"  headline win %: moved by 0.5+ on {(mv.abs() >= .5).sum()} team-days, 2+ on {(mv.abs() >= 2).sum()}, most {mv.abs().max():.1f}")
    n = [(T, t, q, A.at[(T, t), 'back'][q], B.at[(T, t), 'back'].get(q), A.at[(T, t), 'listed'].get(q)) for (T, t) in A.index for q in A.at[(T, t), "back"] if A.at[(T, t), "back"][q] != B.at[(T, t), "back"].get(q)]
    n = [x for x in n if x[3] or x[4]]
    ok = [(x[2], x[3]) in played for x in n if x[3] and x[3] <= DONE]
    ok2 = [(x[2], x[4]) in played for x in n if x[4] and x[4] <= DONE]
    print(f"  IL activation day changed {len(n)} times ({len(set(x[2] for x in n))} players): he played on the {a} rule's day {sum(ok)} of {len(ok)}, on the {b} rule's day {sum(ok2)} of {len(ok2)}")
    for x in n[:12] if b == "fix" else []:
        print("   ", *x[:5], "listed", x[5], "| played on old day:", (x[2], x[3]) in played)
print("\nall picks: realized win % points over standing pat, mean per team-day:", d.groupby("rule").real.mean().astype(float).round(2).to_dict())
