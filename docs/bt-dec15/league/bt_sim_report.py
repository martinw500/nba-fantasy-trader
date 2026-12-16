"""Calibration of bt_sim.py's matchups. Intervals resample season-weeks: every league of a week plays the same real box
scores, so leagues are not independent. .venv/bin/python bt_sim_report.py [week|two|you]"""
import pickle, sys
import numpy as np, pandas as pd, model
from bt_sim import SEASONS, O
RAW, CATS, CUR = model.RAW, model.CATS, model.CUR
rng = np.random.default_rng(0)


def frame(name):
    with open(O / f"sim_{name}_rows.pkl", "rb") as h:
        rows = pickle.load(h)
    M = pd.concat([pd.DataFrame({k: r[k] for k in ("season", "week", "o", "span", "seed", "a", "win", "ha", "hb", "days", "tg", "ga")}) for r in rows], ignore_index=True)
    p, y = np.concatenate([r["p"] for r in rows]).astype(float), np.concatenate([r["y"] for r in rows]).astype(float)
    M["won"] = (y.sum(1) > 4.5) + .5 * (y.sum(1) == 4.5)
    M["cl"] = M.season + " " + M.week.astype(str)
    tot = {k: np.concatenate([r[k] for r in rows]).astype(float) for k in ("ea", "eb", "ra", "rb")}
    return M, p, y, tot


def boot(v, cl, B=2000):
    x = pd.DataFrame({"n": np.asarray(v, float), "d": 1.0, "c": np.asarray(cl)}).groupby("c").sum().to_numpy()
    s = x[rng.integers(len(x), size=(B, len(x)))].sum(1); r = s[:, 0] / s[:, 1]
    return x[:, 0].sum() / x[:, 1].sum(), *np.percentile(r, [2.5, 97.5]), r.std()
f3 = lambda b: f"{100*b[0]:+5.1f} [{100*b[1]:+5.1f}, {100*b[2]:+5.1f}]"
fav = lambda p, y: (np.maximum(p, 1 - p), np.where(p >= .5, y, 1 - y))
ll = lambda p, y: -(y * np.log(np.clip(p, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1)))


def report(name):
    M, p, y, tot = frame(name)
    five = M.season.isin(SEASONS).to_numpy()
    fw, fy = fav(M.win.to_numpy(), M.won.to_numpy()); fc, fcy = fav(p, y)
    M["dm"], M["dc"] = fy - fw, (fcy - fc).mean(1)
    M["fw"], M["fy"] = fw, fy
    mon = five & (M.o == 0).to_numpy()
    print(f"\n######## {name}: {M[M.o == 0].shape[0]} matchups ({mon.sum()} in the five seasons), {M.seed.nunique()} leagues a week, {M[five].cl.nunique()} season-weeks; called from every morning of each")
    b = boot(M.dm[mon], M.cl[mon]); q = fw[mon].mean()
    print(f"effective sample: the interval on Monday's matchup calibration is as wide as {q*(1-q)/b[3]**2:.0f} independent matchups' would be (of {mon.sum()})")
    print("by season (Monday calls): favourites' wins - called (points), categories the same, log loss, a fair model's")
    for s in [*SEASONS, "five", CUR]:
        i = (mon if s == "five" else ((M.season == s) & (M.o == 0)).to_numpy())
        if not i.any(): continue
        w = M.win.to_numpy()[i]
        print(f"  {s:8} n {i.sum():6} matchups {f3(boot(M.dm[i], M.cl[i]))}  categories {f3(boot(M.dc[i], M.cl[i]))}  matchup log loss {ll(w, M.won[i]).mean():.4f} / {(-(w*np.log(w)+(1-w)*np.log(1-w))).mean():.4f}  cats {ll(p[i], y[i]).mean():.4f}")
    k = M.seed // max(M.seed.max() // 5 + 1, 1)
    print("by block of league seeds (Monday, five seasons):", {int(g): f"{100*x.dm.mean():+.1f}" for g, x in M[mon].groupby(k[mon])})
    print("by morning (five seasons): matchups, categories")
    for o, x in M[five].groupby("o"):
        print(f"  day {o + 1:2} {f3(boot(x.dm, x.cl))}   {f3(boot(x.dc, x.cl))}   called {100*x.fw.mean():.0f}%")
    print("matchups by how sure (Monday / all mornings):")
    for lo, hi in ((.5, .55), (.55, .6), (.6, .65), (.65, .7), (.7, .8), (.8, .9), (.9, 1.01)):
        i, j = mon & (fw >= lo) & (fw < hi), five & (fw >= lo) & (fw < hi)
        if i.sum() > 30: print(f"  {lo:.0%}-{hi:.0%}: n {i.sum():5} won {100*fy[i].mean():.1f} called {100*fw[i].mean():.1f} {f3(boot(M.dm[i], M.cl[i]))}  | all {f3(boot(M.dm[j], M.cl[j]))}")
    print("by category (Monday): favourite's wins - called; close (under 65%) / safe (over 65%)")
    for j, c in enumerate(CATS):
        d = (fcy - fc)[:, j]; s = mon & (fc[:, j] >= .65); cl = mon & (fc[:, j] < .65)
        by = " ".join(f"{100*d[mon & (M.season == s_).to_numpy()].mean():+.1f}" for s_ in SEASONS)
        print(f"  {c:5} {f3(boot(d[mon], M.cl[mon]))}  close {f3(boot(d[cl], M.cl[cl]))}  safe {f3(boot(d[s], M.cl[s]))}  by season {by}")
    print("short weeks: player-games on the two rosters' schedules, fifths (Monday)")
    for g, x in M[mon].groupby(pd.qcut(M[mon].tg, 5)):
        print(f"  {str(g):18} {f3(boot(x.dm, x.cl))} categories {f3(boot(x.dc, x.cl))}")
    print("players who sat their team's last game or are listed out, on Monday: the favourite's calibration by the two sides' total")
    h = M.ha + M.hb
    for g, x in M[mon].groupby(pd.cut(h[mon], [-1, 3, 5, 7, 9, 30])):
        print(f"  {str(g):8} n {len(x):5} {f3(boot(x.dm, x.cl))} categories {f3(boot(x.dc, x.cl))}")
    print("the side carrying more of them: its wins - called, by how many more")
    sg = np.sign(M.ha - M.hb); v = sg * (M.won - M.win); vc = sg * (y - p).mean(1)
    for lo, hi in ((1, 1), (2, 2), (3, 4), (5, 14)):
        i = mon & (np.abs(M.ha - M.hb).between(lo, hi)).to_numpy()
        print(f"  {lo}-{hi} more: n {i.sum():5} matchups {f3(boot(v[i], M.cl[i]))} categories {f3(boot(vc[i], M.cl[i]))}")
    e, r = np.concatenate([tot["ea"][mon], tot["eb"][mon]]), np.concatenate([tot["ra"][mon], tot["rb"][mon]])
    print("rest-of-week totals, actual / expected (Monday):", " ".join(f"{c} {r[:, i].sum()/e[:, i].sum():.3f}" for i, c in enumerate(RAW)))
    if name == "you":
        you = (M.a == 0).to_numpy()
        print("team 0 drafts on the model's own line, the other 11 on what managers see: its wins - called")
        for s in [*SEASONS, "five", CUR]:
            i = you & (mon if s == "five" else ((M.season == s) & (M.o == 0)).to_numpy())
            print(f"  {s:8} n {i.sum():5} called {100*M.win[i].mean():.1f} matchups {f3(boot((M.won - M.win)[i], M.cl[i]))} categories {f3(boot((y - p).mean(1)[i], M.cl[i]))}")
        i = you & mon
        print("   its totals, actual / expected:", " ".join(f"{c} {tot['ra'][i][:, j].sum()/tot['ea'][i][:, j].sum():.3f}" for j, c in enumerate(RAW)))
        print("   its opponents':               ", " ".join(f"{c} {tot['rb'][i][:, j].sum()/tot['eb'][i][:, j].sum():.3f}" for j, c in enumerate(RAW)))


if __name__ == "__main__":
    for n in sys.argv[1:] or ("week", "two", "you"):
        report(n)
