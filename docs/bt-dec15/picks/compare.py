"""compare.py: (1) the picks claims recomputed on their own maths, (2) #1 on the shipped model against #1 on the old one, same cases.
Intervals: 95%, whole NBA weeks resampled within each season, plain numpy."""
import pickle, sys, glob
import numpy as np, pandas as pd
def load(d, s, seed=0, tag="_0_report"):
    c, r = pickle.load(open(f"{d}/rows_{s}_{seed}_report.pkl", "rb"))
    c = c.set_index("case"); c["wk"] = s + "/" + c.day.dt.strftime("%G-%V"); c["season"] = s
    r["sc"] = r.gain - r.pen; r["won"] = 100 * r.won
    return c, r
def ci(x, wk, B=4000, rng=np.random.default_rng(1)):
    g = pd.DataFrame({"x": x, "w": wk}).dropna().groupby("w").x.agg(["sum", "size"])
    seas = g.index.str[:7]; idx = [np.flatnonzero(seas == s) for s in seas.unique()]
    pick = np.concatenate([i[rng.integers(0, len(i), (B, len(i)))] for i in idx], 1)
    b = g["sum"].to_numpy()[pick].sum(1) / g["size"].to_numpy()[pick].sum(1)
    return f"{g['sum'].sum()/g['size'].sum():+.3f} [{np.quantile(b,.025):+.3f}, {np.quantile(b,.975):+.3f}]"
def ranked(r, k): return r.sort_values(["case", "sc"], ascending=[True, False], kind="stable").groupby("case").nth(k - 1).set_index("case")
PAST = ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26"]
if sys.argv[1] == "claims":
    for grp in (PAST, ["2026-27"]):
        W, A = [], {k: [] for k in ("none", "2", "5", "l3", "d14xg", "seaxg", "near")}
        for s in grp:
            for seed in (0, 1):
                c, r = load("picks", s, seed); a, b, e = ranked(r, 1), ranked(r, 2), ranked(r, 5)
                by = lambda score: r.assign(q=score).dropna(subset="q").sort_values(["case", "q"], ascending=[True, False]).groupby("case").head(1).set_index("case")
                for k, d in (("none", a[["rb", "cats"]]), ("2", a[["rb", "cats"]] - b[["rb", "cats"]]), ("5", a[["rb", "cats"]] - e[["rb", "cats"]]),
                             ("l3", a[["rb", "cats"]] - by(r.l3.where(r.l3_gp >= 3))[["rb", "cats"]]),
                             ("d14xg", a[["rb", "cats"]] - by((r.d14 * r.g_left).where(r.d14_gp >= 3))[["rb", "cats"]]),
                             ("seaxg", a[["rb", "cats"]] - by((r.sea * r.g_left).where(r.sea_gp >= 5))[["rb", "cats"]]),
                             ("near", (a[["rb", "cats"]] - b[["rb", "cats"]])[(a.sc - b.sc) < 0.3])):
                    A[k].append(d.assign(wk=c.wk.reindex(d.index).to_numpy()))
        print("==", grp[0], "..", grp[-1])
        for k, l in A.items():
            d = pd.concat(l).dropna(); w = (d.rb > 0).mean()
            print(f"  #1 minus {k:6} n {len(d):6} share {ci(d.rb.to_numpy(), d.wk.to_numpy())}  cats {ci(d.cats.to_numpy(), d.wk.to_numpy())}  ahead {100*w:.1f}%")
else:
    for v in sys.argv[2:]:
        D = []
        for s in PAST + ["2026-27"]:
            try: (c0, r0), (c1, r1) = load("picks", s), load(v, s)
            except FileNotFoundError: print("missing", v, s); continue
            same = (c0[["day", "me", "opp", "build", "league"]].values == c1[["day", "me", "opp", "build", "league"]].values).all() if len(c0) == len(c1) else False
            a0, a1 = ranked(r0, 1), ranked(r1, 1)
            # what came true is scored on each version's own odds: score the new pick on the OLD rows too (same truth for both)
            m = r0.set_index(["case", "key"])
            new = m.reindex(pd.MultiIndex.from_arrays([a1.index, a1.key]))
            x = pd.DataFrame({"case": a1.index, "chg": (a0.key.reindex(a1.index) != a1.key).to_numpy()})
            for k in ("rb", "rbm", "cats", "won"): x[k] = new[k].to_numpy() - a0[k].reindex(a1.index).to_numpy()
            x["own"] = a1.rb.to_numpy() - a0.rb.reindex(a1.index).to_numpy()
            x["wk"], x["season"] = c1.wk.reindex(a1.index).to_numpy(), s
            print(f"{v} {s} cases {len(c0)}/{len(c1)} same cases {same}  #1 changes {100*x.chg.mean():.1f}%  share {x.rb.mean():+.3f}  cats {x.cats.mean():+.4f}  missing {int(x.rb.isna().sum())}")
            D.append(x)
        d = pd.concat(D)
        for nm, q in (("past five", d[d.season != "2026-27"]), ("2026-27", d[d.season == "2026-27"])):
            if len(q):
                print(f"  {v} {nm}: n {len(q)} " + "  ".join(f"{k} {ci(q[k].to_numpy(), q.wk.to_numpy())}" for k in ("rb", "rbm", "cats", "won")))
                h = q[q.chg]; print(f"     when #1 changes (n {len(h)}): rb {ci(h.rb.to_numpy(), h.wk.to_numpy())}  cats {ci(h.cats.to_numpy(), h.wk.to_numpy())}  better {100*(h.rb>0).mean():.1f}%")
