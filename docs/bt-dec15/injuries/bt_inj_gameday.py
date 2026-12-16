"""GAMEDAY: how often a listed player plays that game, on the day-before report (the app's morning view) and the last one
before the tip, 15+ minute players, each season held out; then this season's ESPN listings. Gain = log loss, players resampled."""
import numpy as np, pandas as pd
import model
from bt_inj_after import load
rng = np.random.default_rng(7)
ll = lambda p, y: -(y * np.log(p) + (1 - y) * np.log(1 - p))
def ci(d, k, B=1000):
    g = pd.DataFrame({"d": np.asarray(d), "k": np.asarray(k)}).groupby("k").d.agg(["sum", "count"]).to_numpy(float); i = rng.integers(0, len(g), (B, len(g)))
    return np.percentile(g[i, 0].sum(1) / g[i, 1].sum(1), [2.5, 97.5])
h = load(); e = pd.read_pickle("states.pkl"); e = e[e.st.str.endswith("that game")]
for a in ("doubtful", "questionable", "probable"):
    old = model.GAMEDAY[a]
    for col in ("sday", "status"):
        x = h[h[col] == a.title()]
        H = x[x.season != "2026-27"]
        out = []
        for s, t in x.groupby("season"):
            p = (H[H.season != s].y0.sum() + .5) / ((H.season != s).sum() + 1)
            d = ll(old, t.y0) - ll(p, t.y0); out.append(f"{s} {t.y0.mean():.2f} ({len(t)}) {d.mean():+.4f}")
        lo, hi = ci(H.y0, H.pid); print(f"{a:12} {'day before' if col == 'sday' else 'last report'}: five seasons {H.y0.mean():.3f} ({lo:.3f}-{hi:.3f}), n {len(H)}, {H.pid.nunique()} players; model {old}; played (n) gain held out: " + "; ".join(out))
    y = e[e.listed == a].played.astype(float); k = e[e.listed == a].key; H = h[(h.sday == a.title()) & (h.season != "2026-27")].y0
    p = (H.sum() + .5) / (len(H) + 1); d = ll(old, y) - ll(p, y); lo, hi = ci(d, k); l2, h2 = ci(y, k)
    print(f"{a:12} ESPN notes this season: {y.mean():.2f} ({l2:.2f}-{h2:.2f}), n {len(y)}; at the five seasons' {p:.2f} instead of {old}: gain {d.mean():+.4f} ({lo:+.4f} to {hi:+.4f})")
