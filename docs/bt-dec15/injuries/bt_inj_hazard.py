"""Q5: the five-season return hazard against ESPN's dates. Player ruled out of tonight's game (n missed before it), date =
the next game: chance he plays it and the three after. hist = the share of 2021-26 Out listings with that n (and injury
group) who did; the model = rate x (1 - q^j). Both scored on 2026-27, where neither hist nor the blend weight is fitted
(w: 0.5 fixed, and fitted on the other players). Then the games-missed rule on a split by date."""
import numpy as np, pandas as pd
import model
from bt_inj_after import load
from bt_inj_hist import kind
from bt_inj_panel import SCHED
rng = np.random.default_rng(6)
grp = lambda k: "ill" if k in ("illness", "concussion") else "muscle" if k in ("calf", "hamstring", "groin/hip/quad", "achilles") else "joint" if k in ("knee", "ankle", "foot", "back") else "surgery" if k == "surgery" else "other"
NB = [-1, 0, 1, 2, 4, 8, 15, 999]
ll = lambda p, y: -(y * np.log(np.clip(p, .001, .999)) + (1 - y) * np.log(1 - np.clip(p, .001, .999)))
h = load(); H = h[(h.season != "2026-27") & (h.status == "Out") & ~h.kind.isin(["gleague", "susp", "personal", "rest", "covid", "none"])].copy()
H["nb"] = pd.cut(H.n, NB, labels=False); H["grp"] = H.kind.map(grp)
by_n = H.groupby("nb")[[f"y{j}" for j in range(1, 5)]].mean()
cnt = H.groupby(["nb", "grp"]).size()
s_ = H.groupby(["nb", "grp"])[[f"y{j}" for j in range(1, 5)]].sum()
by_g = s_.add(40 * by_n.reindex(s_.index.get_level_values(0)).to_numpy()).div(cnt + 40, axis=0)  # leaning on n alone by 40
print("history: plays the j-th game after one he's ruled out of, by games missed before it"); print(by_n.round(2).to_string())
x = pd.read_pickle("states.pkl")
x = x[x.st.isin(["O date ahead/today", "DTD date ahead/today"]) & (x.j <= 4) & (x.MIN >= 15)].copy()
x["gap"] = [sum(a <= q < b for q in SCHED.get(t, ())) for a, b, t in zip(x["T"], x.ret, x.team)]
x["y"] = x.played.astype(float); x["nb"] = pd.cut(x.missed, NB, labels=False); x["grp"] = x.note.map(kind).map(grp)
z = x[x.gap == 1].copy()
z["hn"] = [by_n.at[n, f"y{j}"] for n, j in zip(z.nb, z.j)]
z["hg"] = [by_g.loc[(n, g), f"y{j}"] if (n, g) in by_g.index else by_n.at[n, f"y{j}"] for n, g, j in zip(z.nb, z.grp, z.j)]
print(f"\nthis season, ruled out tonight, date = next game: {len(z)} player-games, {z.key.nunique()} players")
print(z.groupby(["nb", "j"]).agg(n=("y", "size"), players=("key", "nunique"), played=("y", "mean"), model=("model", "mean"), hist=("hn", "mean")).round(2).to_string())
def ci(d, k, B=1000):
    g = pd.DataFrame({"d": np.asarray(d), "k": np.asarray(k)}).groupby("k").d.agg(["sum", "count"]).to_numpy(float); i = rng.integers(0, len(g), (B, len(g)))
    return np.percentile(g[i, 0].sum(1) / g[i, 1].sum(1), [2.5, 97.5])
base = ll(z.model, z.y)
for lab, p in (("history by games missed alone", z.hn), ("history by games missed + injury", z.hg), ("half model, half history", .5 * z.model + .5 * z.hn), ("half, with injury", .5 * z.model + .5 * z.hg)):
    d = base - ll(p, z.y); lo, hi = ci(d, z.key); print(f"{lab:34} log loss {base.mean():.4f} -> {ll(p, z.y).mean():.4f}, gain {d.mean():+.4f} ({lo:+.4f} to {hi:+.4f})")
# the games-missed rule (bt_inj_sliprule.py's one gain), fitted before a date, scored after it
QS = np.linspace(.02, .97, 96)
x["nb5"] = pd.cut(x.missed, [-1, 0, 1, 4, 12, 999], labels=False)
for cut in ("2026-11-15", "2026-11-25"):
    a, b = x[x.d < cut], x[x["T"] >= cut]
    q = {g: QS[np.argmin([ll(y.rw * (1 - v ** y.j), y.y).sum() for v in QS])] for g, y in a.groupby(["status", "nb5"])}
    p = [r.rw * (1 - q.get((r.status, r.nb5), model.RETURN_LATE[r.status]) ** r.j) for r in b.itertuples()]
    d = ll(b.model, b.y) - ll(np.array(p), b.y); lo, hi = ci(d, b.key)
    print(f"games-missed rule fitted before {cut}, scored after: {len(b)} player-games, gain {d.mean():+.4f} ({lo:+.4f} to {hi:+.4f})")
