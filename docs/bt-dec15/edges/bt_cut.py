"""How far is _return()'s who-gets-cut rule from the best cut, on every team of every stored snapshot?
rule ev = what ships (lowest effective value); grad = lowest marginal win % to that team (candidate fix); exact = every
way to bring the parked players back (each into an open spot, for any active player, or left parked)."""
import itertools, sys
from edge_lib import *


def grad(lg, team):
    """d(win %) / d(raw stat) for `team` at its own week, central differences."""
    v = lg.vecs[team]; _, O = lg._others(team)
    h = np.maximum(np.abs(v) * 0.01, 0.05)
    X = np.concatenate([v + np.diag(h), v - np.diag(h)])
    w = lg._score(model.cat_probs(X[:, None], O[None], lg.cats)).mean(-1)
    n = len(v)
    return 100 * (w[:n] - w[n:]) / (2 * h)


def setup(lg, team, keys=None, il=None):
    keys = lg.rosters[team] if keys is None else keys
    il = lg.il[team] if il is None else il
    on = [k for k in keys if k not in il]; off = [k for k in keys if k in il and lg.back.get(k, 0) > 0]
    S = np.r_[lg._ids(on), lg._open(team, lg.roster_n - len(on))].astype(int)
    return on, off, S, lg._ids(off)


def score(lg, team, V):
    _, O = lg._others(team)
    return 100 * lg._score(model.cat_probs(np.atleast_2d(V)[:, None], O[None], lg.cats)).mean(-1)


def pairs_rule(S, Q, ev, hv, n_open_first=True):
    S = S[np.argsort(ev[S], kind="stable")]; Q = Q[np.argsort(-hv[Q], kind="stable")]
    out = []
    for q, s in zip(Q, S):
        if not hv[q] > ev[s]: break
        out.append((q, s))
    return out


def total(lg, team, S, pairs):
    W, B, C = lg._arrs(team)
    return W[S].sum(0) + sum((C[q] - B[q] * W[s] for q, s in pairs), np.zeros(len(model.RAW)))


def exact(lg, team, S, Q):
    W, B, C = lg._arrs(team); base = W[S].sum(0); P, V = [], []
    U = list(dict.fromkeys(S.tolist()))  # open spots share an id: at most as many as there are
    cnt = {s: int((S == s).sum()) for s in U}
    for r in range(len(Q) + 1):
        for qs in itertools.combinations(Q.tolist(), r):
            for ss in itertools.product(U, repeat=r):
                if all(ss.count(s) <= cnt[s] for s in set(ss)):
                    P.append(list(zip(qs, ss))); V.append(base + sum((C[q] - B[q] * W[s] for q, s in P[-1]), np.zeros(len(base))))
    w = score(lg, team, np.array(V)); i = int(w.argmax())
    return float(w[i]), P[i]


if __name__ == "__main__":
    rows = []
    for p in snaps()[int(sys.argv[1]) if len(sys.argv) > 1 else 0::int(sys.argv[2]) if len(sys.argv) > 2 else 1]:
        lg = rep(p)
        for t in lg.rosters:
            on, off, S, Q = setup(lg, t)
            if not off or len(off) > 4: continue
            g = grad(lg, t)
            W, B, C = lg._arrs(t)
            gw = W @ g; hw = np.where(B > 0, C @ g / np.where(B > 0, B, 1), -np.inf)
            n = len(lg._ix); gw[n] = np.inf
            gw[n + 1] = gw[n + 2] = -np.inf; hw[n:] = -np.inf
            a = float(score(lg, t, total(lg, t, S, pairs_rule(S, Q, *(lg._cutv(t) if hasattr(lg, "_cutv") else (lg._ev, lg._hv)))))[0])
            b = float(score(lg, t, total(lg, t, S, pairs_rule(S, Q, gw, hw)))[0])
            e, pe = exact(lg, t, S, Q)
            rows.append((p.stem[-10:], t, len(off), round(e - a, 3), round(e - b, 3)))
    d = pd.DataFrame(rows, columns=["day", "team", "back", "ev_gap", "grad_gap"])
    d.to_csv(f"cut_{sys.argv[1] if len(sys.argv)>1 else 0}.csv", index=False)
    print(len(d), d[["ev_gap", "grad_gap"]].describe(percentiles=[.5, .75, .9, .95]).round(3).to_string())
    print("ev worse than grad", (d.ev_gap > d.grad_gap + 1e-9).mean().round(3), "grad worse", (d.grad_gap > d.ev_gap + 1e-9).mean().round(3))
    print(d[d.team == lg.me][["ev_gap", "grad_gap"]].describe(percentiles=[.5, .9]).round(3).to_string())
    print(d.sort_values("ev_gap").tail(12).to_string())
