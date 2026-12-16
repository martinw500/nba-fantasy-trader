"""bt_picks_report.py [feed]: every table of REPORT.md from rows_*.pkl (bt_picks.py build). Intervals: 95%, resampling whole
NBA weeks within each season (a week's team-weeks share box scores, so they aren't separate evidence)."""
import glob
import warnings
import pickle
import sys

import numpy as np
import pandas as pd

ARGV, sys.argv = sys.argv, sys.argv[:1]
import backtest as bt
import model

warnings.filterwarnings("ignore")

CATS = model.CATS
NOW = "2026-27"
UNIT = {"rb": "win-share pts", "rbm": "matchup win pts", "cats": "real cats", "won": "real matchups %", "net": "z added (net)", "prod": "z from him"}


def load(feed="report", seeds=None):
    C, R = [], []
    for f in sorted(glob.glob(f"rows_*_{feed}.pkl")):
        sd = int(f.split("_")[2])
        if seeds is not None and sd not in seeds:
            continue
        c, r = pickle.load(open(f, "rb"))
        c["seed"] = sd
        for x in (c, r):
            x["case"] = c.season.iloc[0] + f"/{sd}/" + x.case.astype(str)
        C.append(c), R.append(r)
    C, R = pd.concat(C, ignore_index=True), pd.concat(R, ignore_index=True)
    C["wk"] = C.season + "/" + (C.day - pd.to_timedelta(C.day.dt.weekday, unit="D")).dt.strftime("%m-%d")
    C = C.set_index("case", drop=False)
    R["won"] *= 100
    R["m_won"] *= 100
    R["sc"] = R.gain - R.pen
    R["w3"], R["w7"], R["w14"] = R.l3, R.d7, R.d14
    return C, R


def ci(x, C, B=2000):
    """x: a number per case (index: case) -> (mean, lo, hi, n, effective n)."""
    x = x.dropna()
    k, s = C.wk.reindex(x.index), C.season.reindex(x.index)
    num, den = x.groupby(k).sum(), x.groupby(k).size()
    ss = s.groupby(k).first()
    m, lo, hi = bt.boot(num, ss, den, B)
    se = (hi - lo) / 3.92
    return m, lo, hi, len(x), min(float(x.var() / se ** 2), len(x)) if se > 0 else np.nan


def fmt(t, d=2):
    return f"{t[0]:+.{d}f} [{t[1]:+.{d}f}, {t[2]:+.{d}f}]"


PICK = {  # every picker's score; the drop and the day are always the model's best for that player, so only the player differs
    "model #1": lambda r: r.sc,
    "last 3 games avg": lambda r: r.l3.where(r.l3_gp >= 3),
    "last 7 days avg": lambda r: r.d7.where(r.d7_gp >= 2),
    "last 14 days avg": lambda r: r.d14.where(r.d14_gp >= 3),
    "last 14 days x games left": lambda r: r.d14.where(r.d14_gp >= 3) * r.g_left,
    "minutes (last 3)": lambda r: r.l3_min.where(r.l3_gp >= 3),
    "minutes up most (last 3 vs season)": lambda r: (r.l3_min - r.sea_min).where(r.l3_gp >= 3),
    "season average": lambda r: r.sea.where(r.sea_gp >= 5),
    "season average x games left": lambda r: r.sea.where(r.sea_gp >= 5) * r.g_left,
    "most games (then season avg)": lambda r: r.g_left + 1e-3 * r.sea,
    "Waivers' season value": lambda r: r.eff,
    "model's line x games (no categories)": lambda r: r.wk_v * r.rate * r.g_left,
    "stream mode's simpler model": lambda r: r.s_gain,
}


def top(R, score, rank=1, only=None):
    """Each case's rank-th free agent by score -> his rows, indexed by case."""
    s = score if only is None else score.where(only)
    s = s.dropna()
    r = R.loc[s.index].assign(_s=s).sort_values(["case", "_s"], ascending=[True, False], kind="stable")
    return r[r.groupby("case").cumcount() == rank - 1].set_index("case", drop=False)


def pickers(C, R, only=None, names=None, cols=("rb", "rbm", "cats", "won", "net"), show=True):
    m = top(R, PICK["model #1"](R), only=only)
    out = {}
    for nm in names or PICK:
        t = top(R, PICK[nm](R), only=only)
        out[nm] = t
    for k in (2, 3, 4, 5):
        out[f"model #{k}"] = top(R, R.sc, k, only)
    s = R.sc if only is None else R.sc.where(only)
    r10 = R.loc[s.dropna().index].assign(_s=s.dropna()).sort_values(["case", "_s"], ascending=[True, False], kind="stable")
    r10 = r10[r10.groupby("case").cumcount() < 10]
    out["random of top 10"] = r10.groupby("case")[list(cols)].mean()
    print(f"{'picker':<40}" + "".join(f"{UNIT[c]:>26}" for c in cols) + "   same pick")
    print(f"{'model #1 over no move':<40}" + "".join(f"{fmt(ci(m[c], C)):>26}" for c in cols) + f"   n {len(m)}")
    for nm, t in out.items():
        if nm == "model #1":
            continue
        j = m.index.intersection(t.index)
        same = (m.key.reindex(j) == t.key.reindex(j)).mean() if "key" in t else np.nan
        print(f"#1 minus {nm:<31}" + "".join(f"{fmt(ci(m.loc[j, c] - t.loc[j, c], C)):>26}" for c in cols) + f"   {100 * same:.0f}%  n {len(j)}")
    return m, out


def by_season(C, d, name):
    """A paired gap per case, by season and seed."""
    x = pd.DataFrame({"d": d, "season": C.season.reindex(d.index), "seed": C.seed.reindex(d.index)}).dropna()
    print(f"  {name:<36}" + "  ".join(f"{s[2:]} {fmt(ci(y.d, C, 1000))}" for s, y in x.groupby("season")))
    print(f"  {'':<36}" + "  ".join(f"{s[2:]}/{k} {y.d.mean():+.2f}" for (s, k), y in x.groupby(["season", "seed"])))


def slope(C, x, y, case):
    """y on x through the origin, weeks resampled."""
    k = C.wk.reindex(case).to_numpy()
    a, b = pd.Series((x * y).to_numpy(), index=k).groupby(level=0).sum(), pd.Series((x * x).to_numpy(), index=k).groupby(level=0).sum()
    ss = C.groupby("wk").season.first().reindex(a.index)
    return bt.boot(a, ss, b)


def q1(C, R, past):
    C, R = (C[C.season != NOW], R[R.season != NOW]) if past else (C[C.season == NOW], R[R.season == NOW])
    print(f"\n{'=' * 30} 1. THE PICK, {'past five seasons' if past else NOW}: {len(C)} team-weeks, {C.day.nunique()} days, {C.wk.nunique()} NBA weeks, {len(R) / len(C):.0f} free agents each")
    m, out = pickers(C, R)
    print(f"real cats: effective n for #1 minus last 14 days {ci(m.cats - out['last 14 days avg'].cats, C)[4]:.0f} of {len(m)}, for win-share pts {ci(m.rb - out['last 14 days avg'].rb, C)[4]:.0f}")
    print("\nby season (win-share pts, #1 minus picker), then by season/seed")
    for nm in ("model #2", "model #5", "random of top 10", "last 3 games avg", "last 14 days avg", "last 14 days x games left", "season average x games left", "minutes (last 3)",
               "most games (then season avg)", "model's line x games (no categories)", "stream mode's simpler model"):
        by_season(C, (m.rb - out[nm].rb), nm)
    by_season(C, m.rb, "over no move")
    for nm, on in (("1 game left", R.g_left == 1), ("2 games left", R.g_left == 2), ("3-4 games left", R.g_left >= 3)):
        print(f"\n-- only free agents with {nm} --")
        pickers(C, R, on, ["model #1", "last 3 games avg", "last 14 days avg", "minutes (last 3)", "season average", "model's line x games (no categories)", "stream mode's simpler model"], ("rb", "rbm", "cats", "net"))
    return m, out


def q1b(C, R):
    """Against the real league's own replay (league/REPORT.md: 238 picks, 312 team-days, 7 weeks): each rank's promise and what it gave, in
    categories a week, and how small a gap either sample can see."""
    print(f"\n{'=' * 30} 1b. BY RANK, IN CATEGORIES (win-share pts x 0.09), AND POWER")
    R = R.assign(rk=R.sc.groupby(R.case).rank(ascending=False, method="first"), said=R.gain * .09, got=R.rb * .09)
    bands = ((1, 1), (2, 2), (3, 3), (4, 5), (6, 10), (11, 20), (21, 40))
    for lab, w in (("past", R.season != NOW), (NOW, R.season == NOW)):
        x = R[w]
        if not len(x):
            continue
        g = {b: x[(x.rk >= b[0]) & (x.rk <= b[1])].groupby("case")[["said", "got", "rbm", "gainm", "cats"]].mean() for b in bands}
        one = g[(1, 1)]
        for b in bands:
            d = (one - g[b]).dropna()
            t = ci(d.got, C)
            se = (t[2] - t[1]) / 3.92
            print(f"  {lab} rank {b[0]}-{b[1]}: said {g[b].said.mean():+.3f} got {fmt(ci(g[b].got, C), 3)} win pts {g[b].gainm.mean():+.1f} -> {g[b].rbm.mean():+.1f}  said minus got {fmt(ci(g[b].said - g[b].got, C), 3)}"
                  + (f"   #1 ahead by {fmt(t, 3)} (said {d.said.mean():+.3f}), win pts {fmt(ci(d.rbm, C))}, real cats {fmt(ci(d.cats, C), 3)}; smallest gap seen 4 times in 5: {2.8 * se:.3f}" if b[0] > 1 else ""))
        print(f"  {lab} #1 helped {100 * (top(x, x.sc).rb > 0).mean():.0f}% / hurt {100 * (top(x, x.sc).rb < 0).mean():.0f}% of the time; rank correlation of gain and what came true, all free agents "
              f"{x.groupby('case').apply(lambda y: y.sc.rank().corr(y.rb.rank())).mean():.2f}, inside the top 10 {x[x.rk <= 10].groupby('case').apply(lambda y: y.sc.rank().corr(y.rb.rank())).mean():.2f}")
    # the same test at the real league's size: 7 weeks of one season, 34 picks each, many times
    x = R[R.season != NOW]
    d = pd.concat([x[x.rk == 1].set_index("case").got - x[(x.rk >= a) & (x.rk <= b)].groupby("case").got.mean() for a, b in bands[1:5]], axis=1, keys=["#2", "#3", "#4-5", "#6-10"]).dropna()
    over = (x[x.rk == 1].set_index("case").said - x[x.rk == 1].set_index("case").got).reindex(d.index)
    wk, rng, res, ov = C.wk.reindex(d.index).to_numpy(), np.random.default_rng(0), [], []
    by = {w: np.where(wk == w)[0] for w in np.unique(wk)}
    ss = {s: [w for w in by if w.startswith(s)] for s in C.season.unique() if s != NOW}
    for _ in range(400):
        s = rng.choice(list(ss))
        ws = rng.choice(ss[s], min(7, len(ss[s])), replace=False)
        I = [rng.choice(by[w], 34) for w in ws]
        m = np.array([d.to_numpy()[i].mean(0) for i in I])
        res.append(np.r_[m.mean(0), np.abs(m.mean(0)) > 1.96 * m.std(0, ddof=1) / np.sqrt(len(ws))])
        ov.append(over.to_numpy()[np.concatenate(I)].mean())
    res = np.array(res)
    for j, c in enumerate(d):
        print(f"  a 238-pick, 7-week sample of one past season: #1 minus {c} averages {res[:, j].mean():+.3f}, 95% of samples {np.quantile(res[:, j], .025):+.3f} to {np.quantile(res[:, j], .975):+.3f}; its interval clears 0 in {100 * res[:, 4 + j].mean():.0f}% of them")
    print(f"  ...and #1's promise minus what it gave: 95% of samples {np.quantile(ov, .025):+.3f} to {np.quantile(ov, .975):+.3f}; +0.040 or more in {100 * np.mean(np.array(ov) >= .04):.0f}% of them")


def q2(C, R):
    past = R.season != NOW
    print(f"\n{'=' * 30} 2. CALIBRATION OF THE GAIN")
    R = R.assign(rk=R.sc.groupby(R.case).rank(ascending=False, method="first"))
    for nm, on in (("all adds worth 0.1+", R.gain > 0.1), ("top 20", (R.rk <= 20) & (R.gain > 0.1)), ("top 5", (R.rk <= 5) & (R.gain > 0.1)), ("#1", R.rk == 1)):
        for lab, w in (("five seasons", past), (NOW, ~past)):
            x = R[on & w]
            print(f"{nm:<22}{lab:<13} said {x.gain.mean():5.2f} got {x.rb.mean():5.2f}   slope {fmt(slope(C, x.gain, x.rb, x.case))}   matchup {fmt(slope(C, x.gainm, x.rbm, x.case))}"
                  f"   production {fmt(slope(C, x.pz, x.net, x.case))}   real cats: said {x.gain.mean() * .09:.3f} got {x.cats.mean():.3f}   n {len(x)}")
    x = R[(R.rk == 1)]
    print("\n#1 by season, said / got:", "; ".join(f"{s} {y.gain.mean():.2f} / {y.rb.mean():.2f}" for s, y in x.groupby("season")))
    x = R[(R.rk <= 20) & past]
    b = pd.cut(x.gain, [-9, 0, .25, .5, 1, 1.5, 2, 3, 4, 20])
    print(x.groupby(b, observed=True).agg(n=("gain", "size"), said=("gain", "mean"), got=("rb", "mean"), cats=("cats", "mean"), said_win=("gainm", "mean"), got_win=("rbm", "mean"), real_won=("won", "mean")).assign(
        said_cats=lambda t: t.said * .09).round(3).to_string())

    print("\n-- the gap between #1 and #2..#10: is it real, and how often does #1 really win? --")
    for lab, w in (("five seasons", past), (NOW, ~past)):
        a = R[(R.rk == 1) & w].set_index("case")
        rows = []
        for k in range(2, 11):
            b = R[(R.rk == k) & w].set_index("case").reindex(a.index)
            rows.append(pd.DataFrame({"case": a.index, "k": k, "gap": a.sc - b.sc, "rb": a.rb - b.rb, "rbm": a.rbm - b.rbm, "cats": a.cats - b.cats, "net": a.net - b.net}).reset_index(drop=True))
        P = pd.concat(rows, ignore_index=True).dropna()
        print(f"{lab}: slope of the real gap on the predicted one {fmt(slope(C, P.gap, P.rb, P.case))} (all of #2-#10), #2 only {fmt(slope(C, P[P.k == 2].gap, P[P.k == 2].rb, P[P.k == 2].case))}")
        print(f"  {'predicted gap':<16}{'n':>6}{'said':>7}{'got (win-share pts)':>28}{'matchup win pts':>26}{'real cats':>26}{'#1 better %':>13}{'real cats better/worse/same %':>32}")
        for lo, hi in ((0, .1), (.1, .2), (.2, .3), (.3, .5), (.5, .75), (.75, 1), (1, 1.5), (1.5, 2), (2, 3), (3, 20)):
            x = P[(P.gap >= lo) & (P.gap < hi)]
            if len(x) < 30:
                continue
            pc = lambda c: ci(x.groupby("case")[c].mean(), C, 1000)
            print(f"  {f'{lo}-{hi}':<16}{len(x):>6}{x.gap.mean():>7.2f}{fmt(pc('rb')):>28}{fmt(pc('rbm')):>26}{fmt(pc('cats'), 3):>26}{100 * ((x.rb > 0).mean() + (x.rb == 0).mean() / 2):>13.1f}"
                  f"{f'{100 * (x.cats > 0).mean():.0f} / {100 * (x.cats < 0).mean():.0f} / {100 * (x.cats == 0).mean():.0f}':>32}")


TIE = {"model (as now)": lambda r: r.sc, "last 3 games": lambda r: r.l3, "last 7 days": lambda r: r.d7, "last 14 days": lambda r: r.d14,
       "form over his line (14 days)": lambda r: r.d14 - r.wk_v, "minutes (last 3)": lambda r: r.l3_min, "minutes up (last 3 vs season)": lambda r: r.l3_min - r.sea_min,
       "more games left": lambda r: r.g_left + 1e-3 * r.sc, "fewer games left": lambda r: -r.g_left + 1e-3 * r.sc, "later value (season line)": lambda r: r.eff,
       "season average": lambda r: r.sea, "matchup win gain": lambda r: r.gainm, "played his team's last game": lambda r: r.fresh.astype(float) * 10 + r.sc, "no teammate lift": lambda r: -r.lift_min,
       "hot with minutes up first": lambda r: 10.0 * ((r.d14 - r.wk_v >= 1.5) & (r.l3_min - r.sea_min >= 1.5) & (r.l3_gp >= 3)) + r.sc,
       "cold or just back last": lambda r: -10.0 * ((r.d14 - r.wk_v <= -1.5) | (r.missed_prev2 >= 1)) + r.sc,
       "just back last": lambda r: -10.0 * (r.missed_prev2 >= 1) + r.sc, "line with last 3 games' minutes": lambda r: r.sc + 0.3 * r.gain * (r.l3_min / r.wk_min - 1).fillna(0),
       "simpler model": lambda r: r.s_gain, "adds now, not later": lambda r: -r.wait + 1e-3 * r.sc}


def q2tie(C, R):
    print("\n-- tie-breakers: among the adds within `width` of #1, pick by ...; minus keeping the model's #1 (win-share pts), weeks resampled --")
    past = R.season != NOW
    best = R.sc.groupby(R.case).transform("max")
    for width in (0.2, 0.3, 0.5, 1.0):
        on = (R.sc >= best - width) & (best > 0.1)
        n = on.groupby(R.case).sum()
        multi = n.index[n >= 2]
        on &= R.case.isin(multi)
        base = {w: top(R, R.sc, only=on & s) for w, s in (("p", past), ("n", ~past))}
        print(f"width {width}: {len(base['p'])} past cases with a tie, {n[n >= 2].mean():.1f} adds in it")
        rnd = {w: R[on & s].groupby("case")[["rb", "rbm"]].mean() - base[w][["rb", "rbm"]] for w, s in (("p", past), ("n", ~past))}
        print(f"  {'any of them, at random':<32} past {fmt(ci(rnd['p'].rb, C))}  matchup {fmt(ci(rnd['p'].rbm, C))}   {NOW} {fmt(ci(rnd['n'].rb, C))}")
        per = {}
        for nm, f in TIE.items():
            t = {w: top(R, f(R).fillna(-99), only=on & s) for w, s in (("p", past), ("n", ~past))}
            d = {w: t[w].rb - base[w].rb for w in t}
            per[nm] = d["p"]
            if nm != "model (as now)":
                e = t["p"].ros_v * 0 + t["p"].eff - base["p"].eff
                print(f"  {nm:<32} past {fmt(ci(d['p'], C))}  matchup {fmt(ci(t['p'].rbm - base['p'].rbm, C))}  by season {' '.join(f'{v:+.2f}' for v in d['p'].groupby(C.season.reindex(d['p'].index)).mean())}"
                      f"   {NOW} {fmt(ci(d['n'], C))}   later value {e.mean():+.2f}")
        per = pd.DataFrame(per)
        s = C.season.reindex(per.index)
        held, ch = [], []
        for x in s.unique():
            nm = per[s != x].mean().idxmax()
            ch.append(nm), held.append(per.loc[s == x, nm])
        print(f"  held out (best on four seasons, scored on the fifth): {fmt(ci(pd.concat(held), C))}, chosen {ch}")


def q2resid(C, R):
    """Does anything a manager sees predict what the model misses? Ridge-free least squares of (real - said) on each feature and on all."""
    print("\n-- what the model misses: (what he really added - what it said) per add among the top 20, on what a manager sees. Coefficients are win-share pts per 1 sd --")
    R = R.assign(rk=R.sc.groupby(R.case).rank(ascending=False, method="first"))
    x = R[(R.rk <= 20) & (R.gain > 0.1) & (R.l3_gp >= 3) & (R.d14_gp >= 3)].copy()
    F = pd.DataFrame({"last 3 over line": x.l3 - x.wk_v, "7 days over line": (x.d7 - x.wk_v).fillna(0), "14 days over line": x.d14 - x.wk_v, "season over line": x.sea - x.wk_v,
                      "minutes last 3 over line": x.l3_min - x.wk_min, "last game's minutes over line": x.last_min - x.wk_min, "lift minutes": x.lift_min, "missed in 14 days": x.missed14.astype(float),
                      "didn't play last game": (~x.fresh.astype(bool)).astype(float), "just back": ((x.missed_prev2 >= 1) & x.fresh.astype(bool)).astype(float), "games left": x.g_left.astype(float), "season line value": x.ros_v, "the gain itself": x.gain, "waits": x.wait.astype(float)})
    Z = (F - F.mean()) / F.std()
    Z = Z - Z.groupby(x.case).transform("mean")  # within the case: what matters for choosing between adds
    y = (x.rb - x.gain)
    y = y - y.groupby(x.case).transform("mean")
    past = x.season != NOW
    for c in Z:
        a = [slope(C, Z.loc[w, c], y[w], x.case[w]) for w in (past, ~past)]
        bs = [float((Z.loc[m, c] * y[m]).sum() / (Z.loc[m, c] ** 2).sum()) for s in sorted(x.season[past].unique()) for m in [x.season == s]]
        print(f"  {c:<32} {fmt(a[0], 3)}   by season {' '.join(f'{b:+.2f}' for b in bs)}   {NOW} {fmt(a[1], 3)}")
    cols = [c for c in Z]
    d = []
    for s in sorted(x.season.unique()):
        tr = (x.season != s) & (x.season != NOW)
        te = x.season == s
        A = Z.loc[tr, cols].to_numpy()
        w = np.linalg.solve(A.T @ A + 100 * np.eye(len(cols)), A.T @ y[tr].to_numpy())
        new = x.sc[te] + Z.loc[te, cols].to_numpy() @ w
        a, b = top(x[te], x.sc[te]), top(x[te], new)
        d.append((s, a, b))
    P = pd.concat([b.rb - a.rb for s, a, b in d if s != NOW])
    M = pd.concat([b.rbm - a.rbm for s, a, b in d if s != NOW])
    print(f"  all of them fitted on four seasons, re-ranking the fifth's top 20: #1 changes {100 * np.mean(pd.concat([(a.key != b.key) for s, a, b in d if s != NOW])):.0f}% of the time, "
          f"{fmt(ci(P, C))} win-share pts, matchup {fmt(ci(M, C))}; " + "; ".join(f"{s} {(b.rb - a.rb).mean():+.2f}" for s, a, b in d))


def q3(C, R):
    print(f"\n{'=' * 30} 3. TWO NEAR-TIED ADDS, ONE HOT WITH MINUTES UP, THE OTHER COLD OR JUST BACK")
    R = R.assign(rk=R.sc.groupby(R.case).rank(ascending=False, method="first"))
    x = R[(R.rk <= 12) & (R.gain > 0.1) & (R.l3_gp >= 2)].copy()
    x["fgap"], x["mgap"] = x.d14 - x.wk_v, x.l3_min - x.sea_min
    hot = x[(x.fgap >= 1.5) & (x.mgap >= 1.5) & (x.l3_gp >= 3)]
    kinds = {"cold (14 days 1.5+ z a game under his line)": x[x.fgap <= -1.5], "cold, minutes down": x[(x.fgap <= -1.5) & (x.mgap <= -1.5)],
             "just back (missed 1+ of his team's last games, played the last)": x[(x.missed_prev2 >= 1) & x.fresh.astype(bool)], "neither (within 1 z of his line, missed none)": x[(x.fgap.abs() <= 1) & (x.missed_prev2 == 0) & x.fresh.astype(bool)], "cold or just back, and cold form": x[((x.missed_prev2 >= 1) & x.fresh.astype(bool)) & (x.fgap <= -0.5)]}
    print("hot minus the other: 9-cat production (z a game over an empty slot) really put up in the next 1 / 2 / 3 / 7 days, his games or not; then this week's real gain")
    for wid in (0.5, 1.0):
        for kn, o in kinds.items():
            p = hot.merge(o, on="case", suffixes=("", "_o"))
            p = p[(p.key != p.key_o) & ((p.sc - p.sc_o).abs() <= wid)].reset_index(drop=True)
            if len(p) < 30:
                continue
            for lab, w in (("past", p.season != NOW), (NOW, p.season == NOW)):
                q = p[w]
                if len(q) < 20:
                    continue
                cells = []
                for H in (1, 2, 3, 7):
                    d = q[[f"v{j}" for j in range(H)]].fillna(0).sum(axis=1) - q[[f"v{j}_o" for j in range(H)]].fillna(0).sum(axis=1)
                    n1, n2 = q[[f"v{j}" for j in range(H)]].notna().sum(axis=1), q[[f"v{j}_o" for j in range(H)]].notna().sum(axis=1)
                    z = d[(n1 + n2) > 0]
                    cells.append(f"{H}d {fmt(ci(d.groupby(q.case).mean(), C, 1000), 1)} wins {100 * ((z > 0).mean() + (z == 0).mean() / 2):.0f}%")
                pg = (q[[f"v{j}" for j in range(7)]].mean(axis=1) - q[[f"v{j}_o" for j in range(7)]].mean(axis=1))
                print(f" within {wid}, {kn} [{lab}] pairs {len(q)} in {q.case.nunique()} cases: {'; '.join(cells)}; per game played {fmt(ci(pg.groupby(q.case).mean(), C, 1000), 1)}; "
                      f"this week {fmt(ci((q.rb - q.rb_o).groupby(q.case).mean(), C, 1000))} win-share pts (model said {(q.gain - q.gain_o).mean():+.2f}); games left {q.g_left.mean():.1f} v {q.g_left_o.mean():.1f}")
            if wid == 0.5:
                q = p[p.season != NOW]
                d = q[[f"v{j}" for j in range(7)]].fillna(0).sum(axis=1) - q[[f"v{j}_o" for j in range(7)]].fillna(0).sum(axis=1)
                print("    7-day gap by season:", " ".join(f"{s} {v:+.1f}" for s, v in d.groupby(q.season).mean().items()))


def q4(C, R):
    print(f"\n{'=' * 30} 4. PICKING FOR THE MATCHUP OR FOR EXPECTED CATEGORIES (drop costs left out of both)")
    a, b = top(R, R.gain), top(R, R.m_gainm)
    b2 = b[["key", "m_rb", "m_rbm", "m_cats", "m_won"]].set_axis(["key", "rb", "rbm", "cats", "won"], axis=1)
    w = C.win.reindex(a.index)
    for lab, on in ((f"all", w > -1), ("90%+ favourite", w >= .9), ("75-90%", (w >= .75) & (w < .9)), ("60-75%", (w >= .6) & (w < .75)), ("40-60%", (w >= .4) & (w < .6)), ("25-40%", (w >= .25) & (w < .4)), ("10-25%", (w >= .1) & (w < .25)), ("under 10%", w < .1)):
        for s, o in (("past", C.season.reindex(a.index) != NOW), (NOW, C.season.reindex(a.index) == NOW)):
            i = a.index[on & o]
            if len(i) < 30:
                continue
            d = b2.loc[i, ["rb", "rbm", "cats", "won"]] - a.loc[i, ["rb", "rbm", "cats", "won"]]
            print(f"  {lab:<16}{s:<8} n {len(i):5d}  differs {100 * (a.key[i] != b2.key[i]).mean():3.0f}%   #1's gain {a.rbm[i].mean():+.1f} win pts, {a.rb[i].mean():+.2f} share;  matchup pick minus category pick: "
                  f"win {fmt(ci(d.rbm, C))}  share {fmt(ci(d.rb, C))}  real cats {fmt(ci(d.cats, C), 3)}  real matchups % {fmt(ci(d.won, C), 1)}")
    c = C[C.season != NOW]
    b = pd.cut(c.win, np.linspace(0, 1, 11))
    print("\nmatchup odds before any move, past:", c.groupby(b, observed=True).agg(n=("win", "size"), said=("win", "mean"), won=("real_won", "mean")).round(3).T.to_string(), sep="\n")


def q5(C):
    print(f"\n{'=' * 30} 5. HOW MUCH IS KNOWABLE (cases with the oracle run; pool: free agents with 10+ games after this week)")
    for lab, c in (("past", C[C.season != NOW]), (NOW, C[C.season == NOW])):
        c = c[c.get("o_best_rb").notna()] if "o_best_rb" in c else c.iloc[:0]
        if len(c) < 30:
            continue
        print(f"{lab}: {len(c)} cases, {c.wk.nunique()} weeks")
        for t, nm in (("o_model", "the model"), ("o_avg", "his true average alone"), ("o_mix", "model + true average, half each"), ("o_mgames", "model + which games he plays"), ("o_mixgames", "half and half + his games"),
                      ("o_mmin", "model + his games and minutes"), ("o_mixmin", "half and half + games, minutes"), ("o_min", "true average + games, minutes"), ("o_best", "perfect hindsight")):
            if f"{t}_rb" not in c or c[f"{t}_rb"].notna().sum() < 30:
                continue
            print(f"  {nm:<28}" + "  ".join(f"{UNIT[k]} {fmt(ci(c[f'{t}_{k}'], C))}" for k in ("rb", "rbm", "cats", "net")) + (f"   minus model {fmt(ci(c[f'{t}_rb'] - c.o_model_rb, C))}" if t != "o_model" else ""))
        print("  minus model by season:", "; ".join(f"{s} avg {(x.o_avg_rb - x.o_model_rb).mean():+.2f} games {(x.o_games_rb - x.o_model_rb).mean():+.2f} min {(x.o_min_rb - x.o_model_rb).mean():+.2f} best {(x.o_best_rb - x.o_model_rb).mean():+.2f}" for s, x in c.groupby("season")))


def q5b(C, R):
    """What a manager sees, put into This week's line (bt_picks.case()'s variants), each variant's own first pick against the model's."""
    tags = [c[2:-3] for c in C if c.startswith("v_") and c.endswith("_rb")]
    if not tags:
        return
    print(f"\n{'=' * 30} 5b. MINUTES AND 'JUST BACK' PUT INTO THIS WEEK'S LINE: the variant's #1 minus the model's #1 (runs that carry them)")
    c = C[C[f"v_{tags[0]}_rb"].notna()]
    m = top(R[R.case.isin(c.index)], R.sc[R.case.isin(c.index)]).reindex(c.index)
    D = pd.DataFrame({t: c[f"v_{t}_rb"] - m.rb for t in tags})
    s = c.season
    for t in tags:
        p, n = s != NOW, s == NOW
        ch = c[f"v_{t}_key"] != m.key
        print(f"  {t:<10} changes #1 {100 * ch[p].mean():4.1f}%  past {fmt(ci(D[t][p], C), 3)}  matchup {fmt(ci((c[f'v_{t}_rbm'] - m.rbm)[p], C))}  real cats {fmt(ci((c[f'v_{t}_cats'] - m.cats)[p], C), 3)}"
              f"  by season {' '.join(f'{v:+.2f}' for v in D[t][p].groupby(s[p]).mean())}" + (f"   {NOW} {fmt(ci(D[t][n], C))}" if n.sum() > 30 else ""))
    for fam in ("min3", "min1", "back"):
        ts, held, ch = [t for t in tags if t.startswith(fam)], [], []
        past = D[s != NOW]
        for x in sorted(s[s != NOW].unique()):
            o = past[s[past.index] != x][ts].mean()
            b = o.idxmax() if o.max() > 0 else None
            ch.append(b), held.append(past.loc[s[past.index] == x, b] if b else past.loc[s[past.index] == x, ts[0]] * 0)
        if len(held) > 1:
            print(f"  {fam} held out: {fmt(ci(pd.concat(held), C), 3)}  chosen {ch}")


def q6(C, R):
    print(f"\n{'=' * 30} 6. FREE AGENTS WHO DIDN'T PLAY THEIR TEAM'S LAST GAME AND AREN'T ON THE INJURY REPORT")
    R = R.assign(rk=R.sc.groupby(R.case).rank(ascending=False, method="first"), first=R[[f"g{j}" for j in range(7)]].to_numpy().argmax(1))
    v = R[[f"v{j}" for j in range(7)]].notna().to_numpy()
    R["hit"] = v[np.arange(len(R)), R["first"]].astype(float)  # he played his team's next game
    R["has"] = R[[f"g{j}" for j in range(7)]].any(axis=1)
    x = R[R.has].drop_duplicates(["season", "key", "g_left", "case"])
    for lab, w in (("past", x.season != NOW), (NOW, x.season == NOW)):
        for nm, o in (("all", x.rk > 0), ("top 5", x.rk <= 5), ("#1", x.rk == 1)):
            t = x[w & o].groupby("fresh").agg(n=("hit", "size"), said=("rate", "mean"), played=("hit", "mean"), gain=("gain", "mean"), got=("rb", "mean"))
            print(f"{lab} {nm}:", t.round(3).to_string().replace("\n", "\n   "))

    if "x_sc" in R:
        x = R[R.x_sc.notna()]
        a, b = top(x, x.sc), top(x, x.x_sc)
        print("\nthe fix (bt_scratch.py's factor, held out by season; runs that carry it):")
        for lab, o in (("past", a.season != NOW), (NOW, a.season == NOW)):
            i = a.index[o]
            if len(i) < 30:
                continue
            ch = a.key[i] != b.key[i]
            d = {k: b.loc[i, "x_" + k] - a.loc[i, k] for k in ("rb", "rbm", "cats", "net")}
            print(f"  {lab}: #1 sat his team's last game unlisted in {100 * ((a.sat[i] > 0) & (a.ros_min[i] < 20)).mean():.1f}% of cases; the fix changes #1 in {100 * ch.mean():.1f}%: "
                  + "  ".join(f"{UNIT[k]} {fmt(ci(v, C), 3)}" for k, v in d.items()) + f"; when it changes {fmt(ci(d['rb'][ch], C))} (n {ch.sum()}); by season {d['rb'].groupby(C.season.reindex(i)).mean().round(3).to_dict()}")


def q7():
    """The same team-weeks with the NBA's injury report as listed that afternoon, and with backtest.py's guess instead: the edge in each."""
    print(f"\n{'=' * 30} 7. DOES THE REAL INJURY REPORT CHANGE THE EDGE? same team-weeks, both ways")
    G, K = {}, None
    for f in ("report", "guess"):
        C, R = load(f)
        C["id"] = C.season + "/" + C.seed.astype(str) + "/" + C.build + C.league.astype(str) + C.me + C.opp
        R["case"] = C.id.reindex(R.case).to_numpy()
        G[f] = C.set_index("id", drop=False).rename_axis("case"), R
        K = C.id if K is None else K[K.isin(C.id)]
    C = G["report"][0].loc[K.to_numpy()]
    print(f"{len(C)} team-weeks, {C.day.nunique()} days: {C.groupby('season').size().to_dict()}")
    T = {}
    for f, (c, r) in G.items():
        r = r[r.case.isin(C.index)]
        m = top(r, r.sc)
        T[f] = {"no move": m.rb, **{nm: m.rb - top(r, g(r)).rb for nm, g in PICK.items() if nm != "model #1"}, "model #2": m.rb - top(r, r.sc, 2).rb, "model #5": m.rb - top(r, r.sc, 5).rb}
        T[f]["(said)"], T[f]["(key)"] = m.gain, m.key
    for nm in T["report"]:
        if nm[0] != "(":
            a, b = T["report"][nm], T["guess"][nm]
            print(f"  #1 minus {nm:<40} report {fmt(ci(a, C))}   guess {fmt(ci(b, C))}   report minus guess {fmt(ci((a - b).dropna(), C))}")
    print(f"  #1 said: report {T['report']['(said)'].mean():+.2f}, guess {T['guess']['(said)'].mean():+.2f}; same #1 {100 * (T['report']['(key)'] == T['guess']['(key)'].reindex(T['report']['(key)'].index)).mean():.0f}%")


if __name__ == "__main__":
    if "feeds" in ARGV:
        sys.exit(q7())
    feed = next((x for x in ("guess", "fake") if x in ARGV), "report")
    C, R = load(feed)
    R["season"] = C.season.reindex(R.case).to_numpy()
    print(C.groupby(["season", "seed"]).agg(cases=("case", "size"), days=("day", "nunique"), weeks=("wk", "nunique")).T.to_string())
    if "noq1" not in ARGV:
        q1(C, R, True)
        if (C.season == NOW).any():
            q1(C, R, False)
    q1b(C, R) if feed == "report" else None
    q2(C, R), q2tie(C, R), q2resid(C, R), q3(C, R), q4(C, R), q5(C), q5b(C, R), q6(C, R)
