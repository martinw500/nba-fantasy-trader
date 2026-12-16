"""Question 5, written from scratch (nothing from backtest.stream_season): when to spend the adds, in 7- and 14-day matchups.
Differences from `backtest.py stream two`: the forecast is remade every morning (lines, availability, last evening's injury
report), not Monday's kept for two weeks; five seasons; other leagues; hurt players carry their real chances.
  .venv/bin/python bt_timing.py check | run 7 <leagues> | run 14 <leagues> | report"""
import pickle, sys, time
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd, model
import bt_sim as S
from bt_sim import SEASONS, O, START
RAW, CATS = model.RAW, model.CATS
THR = 0.009  # categories: the app's 0.1 point floor on a week's share (0.1% x 9)
# from: first day an add may go; keep (n, day): the last n adds wait for that day; news: ...or until one of yours is newly out; timed: each swap waits for its best day
P7 = {"none": {"adds": 0}, "planner": {}, "asap": {"timed": False}, "from Wed": {"from": 2}, "from Thu": {"from": 3}, "from Fri": {"from": 4},
      "keep 1 to Fri": {"keep": (1, 4)}, "keep 1 to Sat": {"keep": (1, 5)}, "keep 1 for news": {"keep": (1, 6), "news": True}, "2 adds": {"adds": 2}}
P14 = {"none": {"adds": 0}, "planner": {}, "asap": {"timed": False}, "keep 1 for wk 2": {"keep": (1, 7)}, "keep 2 for wk 2": {"keep": (2, 7)}, "keep 3 for wk 2": {"keep": (3, 7)},
       "all in wk 2": {"keep": (4, 7)}, "keep 2 for news": {"keep": (2, 7), "news": True}, "1 a half-week": {"pace": True}}


def lines(m, A, n):
    """Each day's expected line and chance as of this morning: (days, players, RAW), (days, players)"""
    p = S.chance(m, A)[:n]
    return p[..., None] * m["L"] * m["F"][:n], p


def day_teams(R, z, p):
    """Each day's (starters, the next man up) from roster R: the 10 best of those likelier than 1 in 4 to play"""
    r = sorted(R, key=lambda k: -z[k])
    return [[k for k in r if q[k] > 0.25] for q in p]


def swap(G, y, X, z, E, p):
    """(days, len(X), RAW): each day's change in the starters' expected line if each of X had y's place that day"""
    out = np.zeros((len(G), len(X), E.shape[2]))
    for d, g in enumerate(G):
        gy = [k for k in g if k != y]
        base = E[d][g[:START]].sum(0)
        s = gy[:START]
        rest = E[d][s].sum(0)
        on = p[d][X] > 0.25
        if len(s) < START:
            add = on
            out[d] = rest - base + on[:, None] * E[d][X]
        else:
            add = on & (z[X] > z[s[-1]])
            out[d] = rest - base + add[:, None] * (E[d][X] - E[d][s[-1]])
    return out


def play(R, B, fa, ds, M, N, A, spec, cache):
    """One side streams by `spec`, the other stands still -> categories won, adds by day, streamers' games"""
    R, left, A0, B0 = list(R), spec.get("adds", 4), np.zeros(len(RAW)), np.zeros(len(RAW))
    m = ds[M]
    cheap = set(sorted(R, key=lambda k: m["z"][k])[:3]); added, when, fresh0, used = {}, [], None, set()
    for o in range(N):
        m, z = ds[M + o], ds[M + o]["z"]
        if o not in cache:
            cache[o] = lines(m, A, N - o)
        E, p = cache[o]
        sat = {k for k in R if m["missed"][k] > 0 or m["status"][k] <= 1}
        newly = set() if fresh0 is None else sat - fresh0
        fresh0 = sat
        if ("B", o) not in cache:
            cache["B", o] = sum(E[d][g[:START]].sum(0) for d, g in enumerate(day_teams(B, z, p)))
        restB, held_y, held_x = cache["B", o], set(), set()
        while left and o >= spec.get("from", 0):
            n, until = spec.get("keep", (0, 0))
            hold = n if o < until and not (spec.get("news") and newly) else 0
            if spec.get("pace"):  # one add for each 3.5 days gone
                hold = 4 - min(4, 1 + int(o // 3.5))
            if left - hold - len(held_y) <= 0:
                break
            G = day_teams(R, z, p)
            restA = sum(E[d][g[:START]].sum(0) for d, g in enumerate(G))
            s0 = model.cat_probs(restA, restB, CATS, A0, B0).sum()
            tot = (p[:, fa] > .25).sum(0) * np.maximum(z[fa] + 9, 0)
            X = np.array([k for k in fa[np.argsort(-tot)[:45]] if k not in held_x and k not in used], int)
            best = (THR, None)
            for y in sorted(cheap - held_y):
                a = 1 if added.get(y) == o else 0  # a streamer goes from the day after his add
                if a >= N - o: continue
                c = np.cumsum(swap(G, y, X, z, E, p)[::-1], 0)[::-1]  # c[d]: the swap made on day d
                if not spec.get("timed", True): c = c[:1] if not a else c[:0]
                if not len(c): continue
                g = model.cat_probs(restA + c, restB, CATS, A0, B0).sum(-1) - s0
                if a: g[0] = -9
                d, i = np.unravel_index(int(np.argmax(g > g.max() - 1e-9)), g.shape)
                if g[d, i] > best[0] + 1e-9: best = (float(g[d, i]), (int(X[i]), y, int(d)))
            if best[1] is None: break
            x, y, d = best[1]
            if d > 0:
                held_y.add(y); held_x.add(x); continue
            R.remove(y); R.append(x); cheap.discard(y); cheap.add(x); added[x] = o; used |= {x}; left -= 1; when.append(o)
        for T, tot_ in ((R, A0), (B, B0)):
            on = [k for k in sorted(T, key=lambda k: -z[k]) if m["on"][k]][:START]
            tot_ += m["Y"][on].sum(0) if on else 0
    y = model.outcome(A0, B0)
    return float(y.sum()), model._won(y), when


def season_task(a):
    season, N, leagues, first = a
    D = S.load(season); ds, A = D["D"], S.arrive(season); last = max(ds); out = []
    pol = P7 if N == 7 else P14
    rng = np.random.default_rng((int(season[:4]), N, 77))
    for w in range(2, (last + 1) // 7 - N // 7 + 1, N // 7):
        M = 7 * w
        m = ds[M]
        zz = np.where(m["gp"] > 0, m["z"], -99)
        R = S.draft(zz, 1.2, leagues, rng)[:, :, :13]
        shared = {o: lines(ds[M + o], A, N - o) for o in range(N)}
        for l in range(leagues):
            t = rng.permutation(12)
            owned = set(R[l].ravel().tolist())
            fa = np.array([k for k in np.flatnonzero((m["min"] >= 10) & (m["gp"] > 0)) if k not in owned])
            for i, j in zip(t[:6], t[6:]):
                c = dict(shared)
                for n, spec in pol.items():
                    cats, won, when = play(R[l, i], list(R[l, j]), fa, ds, M, N, A, spec, c)
                    out.append((season, w, l, int(i), n, cats, won, len(when), sum(x < 7 for x in when), *[when.count(x) for x in range(N)]))
    return out


def run(N, leagues):
    t = time.time()
    with ProcessPoolExecutor(2) as ex:
        rows = [r for rs in ex.map(season_task, [(s, N, leagues, 0) for s in SEASONS]) for r in rs]
    d = pd.DataFrame(rows, columns=["season", "week", "league", "team", "policy", "cats", "won", "adds", "wk1", *[f"d{i}" for i in range(N)]])
    d.to_pickle(O / f"timing_{N}.pkl"); print(len(d), round(time.time() - t), "s")


def report(N, ref="planner"):
    d = pd.read_pickle(O / f"timing_{N}.pkl")
    rng = np.random.default_rng(0)
    k = ["season", "week", "league", "team"]
    C, W = d.pivot_table(index=k, columns="policy", values="cats"), d.pivot_table(index=k, columns="policy", values="won")
    cl = C.index.get_level_values(0) + C.index.get_level_values(1).astype(str)
    def ci(v):
        x = pd.DataFrame({"n": v.to_numpy(), "d": 1.0, "c": cl}).groupby("c").sum().to_numpy(); s = x[rng.integers(len(x), size=(4000, len(x)))].sum(1); r = s[:, 0] / s[:, 1]
        return f"{v.mean():+.3f} [{np.percentile(r, 2.5):+.3f}, {np.percentile(r, 97.5):+.3f}]"
    print(f"\n== {N}-day matchups, {len(C)} team-matchups, {len(set(cl))} season-weeks, five seasons; against {ref}")
    for p in (P7 if N == 7 else P14):
        x = d[d.policy == p]; g = C[p] - C[ref]
        print(f"  {p:16} cats {C[p].mean():.3f}  vs none {(C[p]-C['none']).mean():+.3f}  vs {ref} {ci(g)}  won {100*W[p].mean():.1f}% ({100*(W[p]-W[ref]).mean():+.1f})  adds {x.adds.mean():.2f} (first 7 days {x.wk1.mean():.2f})  by season " + " ".join(f"{v:+.3f}" for v in g.groupby(level=0).mean()))


def check():
    """swap() against the lineup rebuilt by hand, random days"""
    rng = np.random.default_rng(0)
    for _ in range(300):
        z, E, p = rng.normal(size=40), rng.random((3, 40, 11)), rng.random((3, 40)) * (rng.random((3, 40)) < .7)
        R = rng.choice(25, 13, replace=False).tolist(); X = np.arange(25, 40); y = R[0]
        c = swap(day_teams(R, z, p), y, X, z, E, p)
        for i, x in enumerate(X):
            a, b = day_teams(R, z, p), day_teams([k for k in R if k != y] + [int(x)], z, p)
            for d in range(3):
                assert np.allclose(c[d, i], E[d][b[d][:START]].sum(0) - E[d][a[d][:START]].sum(0))
    print("swap() equals the lineup recomputed, 300 random cases")


if __name__ == "__main__":
    {"check": check, "run": lambda: run(int(sys.argv[2]), int(sys.argv[3])), "report": lambda: [report(n) for n in (7, 14) if (O / f"timing_{n}.pkl").exists()]}[sys.argv[1]]()
