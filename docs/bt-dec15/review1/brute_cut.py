"""Reviewer's brute force of the best cut, every team with a player back from an IL slot, on stored snapshots.
For team t: every m <= (players back), every m of them, every ordered m of its actives + open spots: its vec = actives'
weeks + sum (C[q] - B[q] W[s]) (vec()'s own algebra, _arrs(t)), scored as outlook(t)['win'] against the engine's own
vecs for the others. Gap = best - the engine's own vec. RV=. shipped, RV=t fixed. Args: out.csv [every-nth-snapshot]"""
import sys, csv
from rv import *
out, step = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 1
files = sorted(M.SNAPS.glob("mchc*.txt")) + sorted(M.SNAPS.glob("yahoo-2026-*.json"))
rows = []
for f in files[::step]:
    try:
        lg = M.replay(f)
    except Exception as e:
        print("skip", f.name, e); continue
    V = lg.vecs
    for t, ks in lg.rosters.items():
        il = lg.il[t]
        Q = [q for q in ks if q in il and lg.back.get(q, 0) > 0]
        if not Q:
            continue
        on = [k for k in ks if k not in il]
        S = list(lg._ids(on)) + lg._open(t, lg.roster_n - len(on))
        W, B, C = lg._arrs(t)
        base = W[np.array(S, int)].sum(0) if S else np.zeros(len(M.RAW))
        qi = lg._ids(Q)
        opts, labs = [base], [()]
        for m in range(1, len(Q) + 1):
            for qs in itertools.permutations(qi, m):
                if list(qs) != sorted(qs, key=lambda q: -B[q]):  # earliest back takes the first cut: one order per set
                    continue
                for ss in itertools.permutations(S, m):
                    opts.append(base + sum(C[q] - B[q] * W[s] for q, s in zip(qs, ss)))
                    labs.append(tuple(zip(qs, ss)))
        O = np.stack([V[u] for u in lg.rosters if u != t])
        win = lg._score(M.cat_probs(np.stack(opts)[:, None], O[None], lg.cats)).mean(-1)
        own = float(lg._score(M.cat_probs(V[t][None], O, lg.cats)).mean())
        b = int(win.argmax())
        name = lambda i: "open" if i >= len(lg._ix) else nm(lg, lg.p.index[i])
        rows.append({"snap": f.name, "team": t, "me": t == lg.me, "back": len(Q), "own": 100 * own, "best": 100 * float(win[b]),
                     "gap": 100 * (float(win[b]) - own), "best_cut": " + ".join(f"{name(q)}>{name(s)}" for q, s in labs[b])})
    print(f.name, len(rows), flush=True)
with open(out, "w", newline="") as fh:
    w = csv.DictWriter(fh, rows[0].keys()); w.writeheader(); w.writerows(rows)
g = np.array([r["gap"] for r in rows]); gm = np.array([r["gap"] for r in rows if r["me"]])
print("team-days", len(g), "gap mean %.3f p90 %.3f max %.3f min %.4f | mine n=%d mean %.3f max %.3f" % (g.mean(), np.percentile(g, 90), g.max(), g.min(), len(gm), gm.mean(), gm.max()))
