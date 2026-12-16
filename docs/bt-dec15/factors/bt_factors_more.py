"""Everything together, a tree model as a ceiling, the noise floor, who plays at all, checks of the method itself.
.venv/bin/python bt_factors_more.py [together|trees|floor|play|checks|all]"""
import json
import sys

import numpy as np
import pandas as pd

import bt_factors as B
import bt_factors_lib as L
import model
from bt_factors import F, W, Fit
from bt_factors_lib import C, R, TEST, TRAIN
from bt_factors_run import POOLS, pool, row, show


def greedy(f, names, what="V", stop=0.02):
    """Add the factor that helps most held out, until the next one adds under `stop` %."""
    chosen, hat = [], f.base
    while True:
        best = max(((f.gain(h, what, hat)[0], n, h) for n in names if n not in chosen
                    for h in [f.run(sum((F[c] for c in chosen + [n]), []))]), key=lambda x: x[0], default=None)
        if best is None or best[0] < stop:
            return chosen, hat
        chosen, hat = chosen + [best[1]], best[2]
        show("  + " + best[1], row(f, hat))


def together(d, hz=""):
    out = {}
    for g, lab in POOLS:
        x = pool(d, g)
        f = Fit(x[x[f"{hz}a_MIN"].notna()] if hz else x, hz)
        print(f"\n== {lab}, {hz or 'next game'}: all {len(F)} factors together, over the recalibrated model ==")
        hat = f.run(sum(F.values(), []))
        r = row(f, hat)
        show("every factor (ridge)", r)
        print("   value by season:", {s: round(v, 2) for s, v in r["V"]["by"].items()}, "test", [round(v, 2) for v in r["V"]["test"]])
        zero = np.zeros_like(f.Y)
        show("every factor + recalibration, over the model as it is", row(f, hat, ref=zero))
        print("-- one at a time, best first:")
        ch, h2 = greedy(f, list(F))
        r2 = row(f, h2)
        print("   value by season:", {s: round(v, 2) for s, v in r2["V"]["by"].items()}, "test", [round(v, 2) for v in r2["V"]["test"]])
        out[g] = dict(all=r, chosen=ch, greedy=r2, over_model=row(f, h2, ref=zero))
    return out


class Trees:
    """Least-squares boosting on 32-bin features, plain numpy: depth 4, half the rows a tree."""

    def __init__(self, trees=150, depth=4, rate=0.05, leaf=300, seed=0):
        self.__dict__.update(trees=trees, depth=depth, rate=rate, leaf=leaf, rng=np.random.default_rng(seed))

    def fit(self, X, y):
        n, p = X.shape
        K = 32
        self.cuts = [np.unique(np.quantile(X[:, j], np.linspace(0, 1, K)[1:-1])) for j in range(p)]
        Q = self.bins(X)
        self.f0, self.model = y.mean(), []
        r = y - self.f0
        off = np.arange(p) * K
        for _ in range(self.trees):
            ix = self.rng.choice(n, n // 2, replace=False)
            q, rr, node, tree = Q[ix], r[ix], np.zeros(len(ix), int), []
            for lev in range(self.depth):
                m = 2 ** lev
                flat = (node[:, None] * (p * K) + off + q).ravel()
                G = np.bincount(flat, np.repeat(rr, p), m * p * K).reshape(m, p, K).cumsum(2)
                N = np.bincount(flat, minlength=m * p * K).reshape(m, p, K).cumsum(2)
                gt, nt = G[:, :1, -1:], N[:, :1, -1:]
                with np.errstate(all="ignore"):
                    s = np.where((N >= self.leaf) & (nt - N >= self.leaf), G ** 2 / N + (gt - G) ** 2 / (nt - N), -np.inf)
                b = s.reshape(m, -1).argmax(1)
                ok = np.isfinite(s.reshape(m, -1).max(1))
                feat, cut = np.where(ok, b // K, 0), np.where(ok, b % K, K)
                tree.append((feat, cut))
                node = node * 2 + (q[np.arange(len(q)), feat[node]] > cut[node])
            m = 2 ** self.depth
            val = np.bincount(node, rr, m) / (np.bincount(node, minlength=m) + 50)
            self.model.append((tree, val))
            r = r - self.rate * self.one(Q, tree, val)
        return self

    def bins(self, X):
        return np.stack([np.searchsorted(c, X[:, j], "left") for j, c in enumerate(self.cuts)], 1)

    def one(self, Q, tree, val):
        node, i = np.zeros(len(Q), int), np.arange(len(Q))
        for feat, cut in tree:
            node = node * 2 + (Q[i, feat[node]] > cut[node])
        return val[node]

    def predict(self, X):
        Q = self.bins(X)
        return self.f0 + self.rate * sum(self.one(Q, t, v) for t, v in self.model)


def trees(d):
    cols = sorted({c for v in F.values() for c, k in v if k in ("min", "mult")}) + [f"{w}_{l}" for w in ("fval", "top5", "dmraw") for l in ("l1", "l3", "l5", "d14")] + [
        "w_MIN", "P_MIN", "P_V", "rank", "gp", "tgame", "age", "missed", "done", "lk_MIN", "rest", "g7", "left", "wins", "exp_margin", "mr3_MIN", "mr10_MIN", "prior_min",
        "base_min", "avail", "ramp", "lk_l3_PTS", "sh_l3_FGA", "lk_d14_PTS", "sh_d14_FGA"] + [f"w_{c}" for c in R] + [f"f_{c}" for c in R]
    cols = list(dict.fromkeys(cols))
    out = {}
    for g, lab in POOLS:
        f = Fit(pool(d, g))
        X = np.nan_to_num(f.d[cols].to_numpy("float32"), nan=-1)
        X = np.clip(X, -1e6, 1e6)
        for what, y in (("MIN", f.Y[:, 0]), ("V", f.Y[:, 1:] @ W)):
            base = f.base[:, 0] if what == "MIN" else f.base[:, 1:] @ W
            e1 = np.zeros(len(y))
            for s, ix in f.S.items():
                tr = np.flatnonzero(np.isin(f.seas, [q for q in TRAIN if q != s]))
                e1[ix] = Trees().fit(X[tr], (y - base)[tr]).predict(X[ix])
            l0, l1 = (y - base) ** 2, (y - base - e1) ** 2
            t = np.isin(f.seas, TRAIN)
            c = L.ci(100 * (l0 - l1)[t] / l0[t].mean(), f.d.D[t], f.d.PL[t])
            by = {s: round(100 * (1 - l1[ix].mean() / l0[ix].mean()), 2) for s, ix in f.S.items()}
            print(f"{lab}, boosted trees on {len(cols)} inputs, {what}: {c[0]:+.2f}% [{c[1]:+.2f},{c[2]:+.2f}] of squared error removed held out, by season {by}", flush=True)
            out[f"{g}|{what}"] = dict(gain=c, by=by)
    return out


def floor(d):
    """How good can a single-game forecast be? Error of the model, of the model with everything found here, of one who
    knew each player's true level, and of one who knew his minutes too."""
    out = {}
    for g, lab in POOLS:
        f = Fit(pool(d, g))
        x, t = f.d, np.isin(f.seas, TRAIN)
        hat = f.run(sum(F.values(), []))
        cat = lambda Z: np.column_stack([Z[:, 0], Z[:, 1:] @ W, L.cats(Z[:, 1:])])
        names = ["MIN", "value"] + L.CAT9
        A, P, w = cat(f.A), cat(f.P), cat(x[[f"w_{c}" for c in C]].to_numpy(float))
        res, best = A - P, cat(f.Y - hat)
        ctx = P - w                                   # lift, opponent, ramp: known to everyone
        o = x.assign(i=np.arange(len(x))).sort_values(["PL", "D"])
        i, pl = o.i.to_numpy(), o.PL.to_numpy()
        z = (A - ctx)[i]
        rr = res[i]
        a, b_ = np.flatnonzero(pl[:-1] == pl[1:]), None
        a = a[t[i[a]]]
        sd = 0.5 * ((z[a] - z[a + 1]) ** 2).mean(0)   # successive games: a level that moves slowly cancels
        two = np.flatnonzero(pl[:-5] == pl[5:])
        two = two[t[i[two]]]
        sd5 = 0.5 * ((z[two] - z[two + 5]) ** 2).mean(0)
        mins = np.clip(f.A[:, :1], 0, None)
        Pm = f.P.copy()
        Pm = Pm / Pm[:, :1] * mins                    # his real minutes at the model's rates
        known = cat(f.A - Pm)
        tab = pd.DataFrame({"variance of the games": A[t].var(0), "model": (res[t] ** 2).mean(0), "model + every factor": (best[t] ** 2).mean(0),
                            "floor: true level known (games 1 apart)": sd, "same, 5 apart": sd5, "real minutes known": (known[t] ** 2).mean(0)}, index=names)
        tab["model over floor %"] = 100 * (tab["model"] / sd - 1)
        tab["with factors %"] = 100 * (tab["model + every factor"] / sd - 1)
        tab["level skill: r of line and game"] = [np.corrcoef(A[t][:, j], P[t][:, j])[0, 1] for j in range(len(names))]
        print(f"\n== {lab}: single-game squared error ({t.sum()} player-games) ==\n{tab.round(3).to_string()}")
        ac = {}
        for k in (1, 2, 3, 5, 10, 20):
            q = np.flatnonzero(pl[:-k] == pl[k:])
            q = q[t[i[q]]]
            ac[k] = (rr[q] * rr[q + k]).mean(0)[:2] / (rr[q] ** 2).mean(0)[:2]
        print("the model's misses, how far one repeats in his k-th next game (correlation): minutes", {k: round(v[0], 3) for k, v in ac.items()},
              "value", {k: round(v[1], 3) for k, v in ac.items()})
        out[g] = tab.to_dict()
        # two players of one day: how often the one the line prefers really has the better game
        rng = np.random.default_rng(0)
        q = x.assign(p=P[:, 1], a=A[:, 1], c=P[:, 1] + (f.Y - f.P * 0 - (f.Y - hat))[:, 1:] @ W)[t]
        pr = []
        for _, y in q.groupby("D"):
            m = len(y)
            if m >= 10:
                u, v = rng.integers(0, m, 200), rng.integers(0, m, 200)
                k = u != v
                yy = y[["p", "a", "c"]].to_numpy()
                pr.append(np.column_stack([yy[u[k]], yy[v[k]]]))
        pr = np.vstack(pr)
        for nm, j in (("model", 0), ("model + every factor", 2)):
            gap = pr[:, j] - pr[:, j + 3]
            win = np.where(gap > 0, pr[:, 1] > pr[:, 4], pr[:, 1] < pr[:, 4])
            bins = [(0, .5), (.5, 1), (1, 2), (2, 3), (3, 5), (5, 99)]
            print(f"  right about which of two has the better single game, {nm}: all {win.mean():.3f}; by predicted gap in value: " +
                  ", ".join(f"{lo}-{hi}: {win[(abs(gap) >= lo) & (abs(gap) < hi)].mean():.3f}" for lo, hi in bins))
    return out


def play(d):
    """Does he play at all tonight: the model's chance (fresh_plays) for players who played their team's last game."""
    for g, lab in POOLS:
        x = pool(d, g, False)
        x = x[x.fresh & x.filed_pm]
        tr = x.season.ne(TEST)
        print(f"\n== {lab}: played tonight, after playing his team's last game: {tr.sum()} player-games ({(~tr).sum()} in {TEST}) ==")
        G = {"all": np.ones(len(x), bool), "not on the 5 PM report": x.st.eq(""), "listed available": x.st.eq("Available"), "listed probable": x.st.eq("Probable"),
             "listed questionable": x.st.eq("Questionable"), "listed doubtful": x.st.eq("Doubtful"), "listed out": x.st.eq("Out")}
        free = x.st.eq("")
        G.update({"unlisted, second night of a back-to-back": free & x.b2b2.eq(1), "unlisted, other nights": free & x.b2b2.eq(0),
                  "unlisted, line under 15 min": free & x.w_MIN.lt(15), "unlisted, line 15-20": free & x.w_MIN.between(15, 20), "unlisted, line 20+": free & x.w_MIN.ge(20),
                  "unlisted, last game 10+ min under his line": free & x.dm_l1.le(-10), "unlisted, last game under 10 min": free & (x.dm_l1 + x.w_MIN).lt(10),
                  "unlisted, last game 20+ min": free & (x.dm_l1 + x.w_MIN).ge(20),
                  "unlisted, last 3 weeks": free & x.late.eq(1), "unlisted, last 3 weeks, losing team": free & x.late_bad.eq(1),
                  "unlisted, 33 and older": free & x.old.eq(1)})
        for n, m in G.items():
            m = np.asarray(m, bool)
            y = x[m & tr]
            z = x[m & ~tr]
            if len(y) < 50:
                print(f"{n:48s} {len(y):6d}  too few")
                continue
            c = L.ci(y.played, y.D, y.PL)
            by = [round(float(y[y.season == s].played.mean()), 3) for s in TRAIN]
            print(f"{n:48s} {len(y):6d}  played {c[0]:.3f} [{c[1]:.3f},{c[2]:.3f}]  model {y.p_play.mean():.3f}  by season {by}  {TEST}: {z.played.mean() if len(z) else float('nan'):.3f} of {len(z)}")


def checks(d):
    """The code against known answers."""
    x = pool(d, "fri")
    rng = np.random.default_rng(1)
    # 1. a planted effect: +6% of every stat at home, and 25% of the last 3 games' minutes change, on synthetic games
    f = Fit(x)
    noise = f.Y[rng.permutation(len(f.Y))]
    y = x.reset_index(drop=True).copy()
    s3 = (y.up_l3 + y.dn_l3).to_numpy(float)
    for i, c in enumerate(C):
        k = y[f"P_{c}"] / y.P_MIN if c != "MIN" else 1.0
        y[f"a_{c}"] = y[f"P_{c}"] * (1 + 0.06 * (y.home1)) + 0.25 * s3 * k + noise[:, i]
    q = Fit(y)
    hat, co = q.run(F["home / away"], coef=True)
    print("planted home effect 0.060, found", {c: round(co[c]["all"]["home1"], 3) for c in ("MIN", "PTS", "REB")})
    _, co = q.run(F["minutes, last 3 games"], coef=True)
    print("planted minutes carry 0.25, found", {k: round(v, 3) for k, v in co["MIN"]["all"].items()})
    show("planted: minutes, last 3 games", row(q, q.run(F["minutes, last 3 games"])))
    show("planted world, a factor with nothing in it (travel)", row(q, q.run(F["travel, time zones, altitude"])))
    # 2. shuffled factors gain nothing
    z = x.reset_index(drop=True).copy()
    cols = ["up_l3", "dn_l3", "home1", "lk_a1", "lk_a3", "lk_a10", "lk_a11"]
    z[cols] = z[cols].to_numpy()[rng.permutation(len(z))]
    q = Fit(z)
    for n in ("minutes, last 3 games", "home / away", "lift, by how long the sitter has been out"):
        show("shuffled: " + n, row(q, q.run(F[n])))
    # 3. the interval's coverage under no effect: a random per-day and per-player flag
    hits = 0
    f = Fit(x)
    r = f.Y[:, 0] - f.Y[:, 0].mean()
    days, pls = f.d.D.unique(), f.d.PL.unique()
    for i in range(200):
        m = (f.d.D.map(dict(zip(days, rng.random(len(days)) < .3))) if i % 2 else f.d.PL.map(dict(zip(pls, rng.random(len(pls)) < .3)))).to_numpy(bool)
        c = L.ci(r[m], f.d.D[m], f.d.PL[m])
        hits += c[1] <= 0 <= c[2]
    print(f"95% intervals that hold zero for 200 random day / player flags: {hits / 2:.0f}%")


if __name__ == "__main__":
    d = pd.read_pickle("factors_all.pkl")
    what = sys.argv[1:] or ["all"]
    on = lambda k: k in what or "all" in what
    save = lambda o, f: json.dump(o, open(f, "w"), default=lambda v: float(v) if np.isscalar(v) else list(v))
    if on("checks"):
        checks(d)
    if on("together"):
        save(together(d), "res_together.json")
    if on("together14"):
        save(together(d, "h14"), "res_together14.json")
    if on("together3"):
        save(together(d, "h3"), "res_together3.json")
    if on("floor"):
        save(floor(d), "res_floor.json")
    if on("trees"):
        save(trees(d), "res_trees.json")
    if on("play"):
        play(d)
