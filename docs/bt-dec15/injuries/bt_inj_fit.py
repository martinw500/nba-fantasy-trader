"""Q5: fit the later-games-after-a-listing rule on 2021-26, each season held out, score 2026-27 untouched.
rule: his m-th game after the listed one is played at rate x (1 - q^m), q by listing; now: rate (or fresh_plays() when
he played his team's last game). Log loss a player-game; intervals resample players."""
import sys
import numpy as np, pandas as pd
import model
from bt_inj_after import load

rng = np.random.default_rng(2)
KINDS = ["gleague", "susp", "personal", "rest", "covid", "none"]


def long(h, col="status", M=4):
    x = h[h[col].isin(["Doubtful", "Questionable"]) & ~h.kind.isin(KINDS)]
    out = []
    for m in range(1, M + 1):
        y = x[x[f"y{m}"].notna()]
        fresh = model.fresh_plays(y.rate, m + 1)
        out.append(pd.DataFrame(dict(season=y.season, pid=y.pid, ab=y.ab, as_=y[col], n=y.n, m=m, rate=y.rate, y=y[f"y{m}"],
                                     now=np.where(y.n == 0, fresh, y.rate))))
    return pd.concat(out, ignore_index=True)


ll = lambda p, y: -(y * np.log(np.clip(p, .001, .999)) + (1 - y) * np.log(1 - np.clip(p, .001, .999)))
QS = np.linspace(0, .95, 96)
def fitq(x):
    return QS[int(np.argmin([ll(x.rate * (1 - q ** x.m), x.y).sum() for q in QS]))]


def ci(d, by, B=1000):
    g = pd.DataFrame({"d": d, "k": by}).groupby("k").d.agg(["sum", "count"]).to_numpy(float)
    i = rng.integers(0, len(g), (B, len(g)))
    return np.percentile(g[i, 0].sum(1) / g[i, 1].sum(1), [2.5, 97.5])


if __name__ == "__main__":
    h = load()
    if "--plant" in sys.argv:  # known answer: make later games after Doubtful come true at rate x (1 - 0.7^m)
        r = np.random.default_rng(0)
        for m in range(1, 5):
            k = h.status.eq("Doubtful") & h[f"y{m}"].notna()
            h.loc[k, f"y{m}"] = (r.random(k.sum()) < h.rate[k] * (1 - .7 ** m)).astype(float)
    tests = 0
    for col in ("status", "sday"):
        L = long(h, col)
        for a, x in L.groupby("as_"):
            H, N = x[x.season != "2026-27"], x[x.season == "2026-27"]
            print(f"\n== {a} on the {'last report before tip' if col == 'status' else 'day-before report'}: {len(H) // 4}+ listings, {H.pid.nunique()} players; q on all five {fitq(H):.2f}")
            rows = []
            for s in sorted(H.season.unique()):
                q, t = fitq(H[H.season != s]), H[H.season == s]
                rows.append((s, q, t))
            rows.append(("2026-27", fitq(H), N))
            for s, q, t in rows:
                new = t.rate * (1 - q ** t.m); g = ll(t.now, t.y) - ll(new, t.y); lo, hi = ci(g, t.pid); tests += 1
                m1 = t[t.m == 1]
                print(f"  {s} held out: q {q:.2f}, {len(t):5} games; log loss {ll(t.now, t.y).mean():.4f} -> {ll(new, t.y).mean():.4f}, "
                      f"gain {g.mean():+.4f} ({lo:+.4f} to {hi:+.4f}); next game played {m1.y.mean():.2f}, now {m1.now.mean():.2f}, rule {(m1.rate * (1 - q)).mean():.2f}")
    print("tests", tests)
