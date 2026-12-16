"""Fixed engine: does the cut ranking depend on _cut_values()'s 1% finite-difference step? Dec 15, every team."""
from rv import *
lg = M.load(what=M.whatif(), made=M.moves())
src = M.League._cut_values
def cv(self, frac):
    V, out, i = {t: self.vec(ks, team=t) for t, ks in self.rosters.items()}, {}, len(self._ix)
    for t, v in V.items():
        h, O = np.maximum(frac * np.abs(v), 0.05), np.stack([x for u, x in V.items() if u != t])
        w = self._score(M.cat_probs(np.concatenate([v + np.diag(h), v - np.diag(h)])[:, None], O[None], self.cats)).mean(-1)
        g, (W, B, C) = (w[:len(v)] - w[len(v):]) / (2 * h), self._arrs(t)
        out[t] = W @ g
    return out
saved = lg._cuts; lg._cuts = {}
A = {f: cv(lg, f) for f in (0.003, 0.01, 0.03)}
lg._cuts = saved
flips = 0
for t, ks in lg.rosters.items():
    act = lg._playing(ks)
    orders = {f: [k for k in sorted(act, key=lambda k: A[f][t][lg._ix[k]])][:4] for f in A}
    if len({tuple(o) for o in orders.values()}) > 1:
        flips += 1; print(t, {f: [nm(lg, k) for k in o] for f, o in orders.items()})
print("teams whose 4 weakest change with the step:", flips, "of", len(lg.rosters))
print("same as engine's _cuts at 1%:", all(np.allclose(A[0.01][t][:len(lg._ix)], lg._cuts[t][0][:len(lg._ix)]) for t in lg.rosters))
