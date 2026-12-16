"""Every add x drop on Martin's roster while he has players coming back: the season win % change by the shipped cut rule
(lowest effective value), by the lowest marginal win % (candidate), and by the best cut (exact, brute force)."""
from bt_cut import *

def grads(lg, t):
    g = grad(lg, t); W, B, C = lg._arrs(t); n = len(lg._ix)
    gw = W @ g; hw = np.where(B > 0, C @ g / np.where(B > 0, B, 1), -np.inf)
    gw[n] = np.inf; gw[n + 1:] = -np.inf; hw[n:] = -np.inf
    return gw, hw

def exact_many(lg, t, rosters, Q):
    W, B, C = lg._arrs(t); V, own = [], []
    for i, S in enumerate(rosters):
        base = W[S].sum(0)
        for r in range(len(Q) + 1):
            for qs in itertools.combinations(Q, r):
                for ss in itertools.permutations(range(len(S)), r):
                    V.append(base + sum((C[q] - B[q] * W[S[j]] for q, j in zip(qs, ss)), np.zeros(len(base)))); own.append(i)
    V, own = np.array(V), np.array(own)
    w = np.concatenate([score(lg, t, V[i:i + 20000]) for i in range(0, len(V), 20000)])
    out = np.full(len(rosters), -np.inf); np.maximum.at(out, own, w)
    return out

if __name__ == "__main__":
    import sys
    rows = []
    src = [("live", None)] + [(p.stem[-10:], p) for p in snaps()[int(sys.argv[1])::int(sys.argv[2])]]
    for day, p in src:
        lg = live(js("whatif.json")) if p is None else rep(p)
        t = lg.me
        if lg._stuck() or not (c := lg._il_cut()): continue
        on, off, S, Q = setup(lg, t)
        if len(on) > lg.roster_n or len(Q) > 3: 
            print("skip", day, len(on), len(Q)); continue
        gw, hw = grads(lg, t)
        rng = np.random.default_rng(0)
        adds = [k for k in lg._adds(()) if lg.meta.get(k, {}).get("status", "") not in model.OUT]
        combos = [(a, d) for a in adds for d in on]
        combos = [combos[i] for i in sorted(rng.choice(len(combos), min(len(combos), 120), replace=False))]
        R = [S] + [np.array([lg._ix[k] for k in on if k != d] + [lg._ix[a]] + [x for x in S if x >= len(lg._ix)]) for a, d in combos]
        rule = np.array([score(lg, t, total(lg, t, r, []) + lg._return(r, Q, team=t))[0] for r in R])
        gr = np.array([score(lg, t, total(lg, t, r, pairs_rule(r, Q, gw, hw)))[0] for r in R])
        ex = exact_many(lg, t, R, Q.tolist())
        for (a, d), x, y, z in zip(combos, rule[1:] - rule[0], gr[1:] - gr[0], ex[1:] - ex[0]):
            rows.append((day, len(Q), a, d, x, y, z))
        print(day, "back", len(Q), "base gap", (ex[0] - rule[0]).round(2), (ex[0] - gr[0]).round(2), flush=True)
    d = pd.DataFrame(rows, columns="day back add drop rule grad exact".split()); d.to_csv("cutmoves.csv", index=False)
    for c in ("rule", "grad"):
        e = d[c] - d.exact
        print(c, "n", len(d), "days", d.day.nunique(), "mean abs err", e.abs().mean().round(3), "95th", e.abs().quantile(.95).round(2), "max", e.abs().max().round(2),
              "| off by 0.3+", (e.abs() >= .3).mean().round(3), "| wrong sign (both 0.2+)", ((d[c] * d.exact < 0) & (d[c].abs() >= .2) & (d.exact.abs() >= .2)).mean().round(3))
    b = d.loc[d.groupby("day").rule.idxmax()], d.loc[d.groupby("day").grad.idxmax()], d.groupby("day").exact.max()
    print("value lost by taking the rule's best move", (b[2].values - b[0].exact.values).mean().round(3), "grad's", (b[2].values - b[1].exact.values).mean().round(3))
