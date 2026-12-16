"""Prints the study's tables:  .venv/bin/python bt_factors_run.py [alone|effects|together|floor|horizons|play|all]"""
import json
import sys

import numpy as np
import pandas as pd

import bt_factors as B
import bt_factors_lib as L
from bt_factors import F, LEAK, W, Fit
from bt_factors_lib import C, R, TEST, TRAIN

pd.set_option("display.width", 250)
POOLS = (("reg", "regulars (top 156)"), ("fri", "fringe (157-400)"))


def pool(d, g, played=True):
    return d[d.grp.eq(g) & (d.played.eq(1) if played else True)]


def row(f, hat, whats=("MIN", "V", "9"), ref=None):
    out = {}
    for w in whats:
        m, lo, hi, by, t = f.gain(hat, w, ref)
        out[w] = dict(gain=m, lo=lo, hi=hi, held=sum(by[s] > 0 for s in TRAIN), by=by, test=t)
    return out


def show(name, r):
    s = f"{name:58s}"
    for w, x in r.items():
        s += f" | {w:3s} {x['gain']:+.2f} [{x['lo']:+.2f},{x['hi']:+.2f}] {x['held']}/5 t{x['test'][0]:+.2f}"
    print(s, flush=True)


def alone(d, hz=""):
    """Every factor by itself over the recalibrated model: % of squared error removed held out."""
    res = {}
    for g, lab in POOLS:
        f = Fit(pool(d, g)[lambda x: x[f"{hz}a_MIN"].notna()] if hz else pool(d, g), hz)
        n = np.isin(f.seas, TRAIN)
        print(f"\n== {lab}, {'next game' if not hz else hz}: {n.sum()} player-games, {(~n).sum()} in {TEST} ==")
        zero = np.zeros_like(f.Y)
        l0 = {w: f.loss(zero, w)[n].mean() for w in ("MIN", "V")}
        print(f"squared error a game: minutes {l0['MIN']:.2f} (rmse {l0['MIN'] ** .5:.2f}), value {l0['V']:.3f} (rmse {l0['V'] ** .5:.2f})")
        res[g] = {"recalibration (intercept + slope)": row(f, f.base, ref=zero)}
        show("recalibration (intercept + slope), over the model", res[g]["recalibration (intercept + slope)"])
        for name, cols in {**F, **(LEAK if not hz else {})}.items():
            res[g][name] = row(f, f.run(cols))
            show(name, res[g][name])
    return res


# what each group's games did against the model's line: (name, mask)
def groups(d):
    play = d.missed.gt(0) & d.missed.lt(10 ** 6)
    G = {}
    for lab, a, z in (("1-2", 1, 2), ("3-5", 3, 5), ("6-10", 6, 10), ("11-20", 11, 20), ("21+", 21, 10 ** 5)):
        for j, (p, q) in {"1st": (0, 0), "2nd": (1, 1), "3rd": (2, 2), "4-5th": (3, 4)}.items():
            G[f"{j} game back, missed {lab}"] = d.missed.between(a, z) & d.done.between(p, q)
    for r in ("illness", "protocol", "injury", "rest", "coach", "other", "gleague"):
        G[f"1st game back, missed for: {r}"] = play & d.whymiss.eq(r) & d.done.eq(0)
        G[f"2nd-3rd game back, missed for: {r}"] = play & d.whymiss.eq(r) & d.done.between(1, 2)
    for s in ("Questionable", "Probable", "Available"):
        G[f"played, listed {s.lower()}"] = d.st.eq(s)
    G["played, not on the report"] = d.st.eq("") & d.filed_pm
    for lab, a, z in (("out 1 game so far", "lk_a1", 2), ("out 2-3", "lk_a3", 2), ("out 4-10", "lk_a10", 2), ("out 11+", "lk_a11", 2)):
        G[f"lifted 2+ min, teammate {lab}"] = d[a].ge(z)
    for lab, a in (("0-1 games without him", "lk_n0"), ("2-3", "lk_n3"), ("4-10", "lk_n10"), ("11+", "lk_n11")):
        G[f"lifted 2+ min, {lab}"] = d[a].ge(2)
    G["lifted 5+ min"] = d.lk_MIN.ge(5)
    for lab, a in (("1st", "bk1_MIN"), ("2nd", "bk2_MIN"), ("3rd-5th", "bk5_MIN")):
        G[f"teammate's {lab} game back (would give him 2+ min)"] = d[a].ge(2)
    G["backups out worth 2+ min to him"] = d.minor_MIN.ge(2)
    G["regular traded away, worth 2+ min"] = d.gone_MIN.ge(2)
    G["regular arrived, costs 2+ min"] = d.arr_MIN.ge(2)
    G["home"], G["away"] = d.home.eq(1), d.home.eq(0)
    G["second night of a back-to-back"], G["second night, 32 and older"] = d.b2b2.eq(1), d.old_b2b.eq(1)
    G["first night of a back-to-back"], G["opponent on a back-to-back"] = d.b2b1.eq(1), d.oppb2b.eq(1)
    G["2 days' rest (one day off)"], G["3-4 days' rest"], G["5+ days' rest"] = d.rest.eq(2), d.rest3.eq(1), d.rest5.eq(1)
    G["4+ games in the last 7 days"], G["3rd game in 4 nights"] = d.g7.ge(4), d.g4b.eq(1)
    G["flew 1,500+ miles"], G["2+ time zones east"], G["away at Denver / Utah"] = d.travel.ge(1500), d.tzeast.ge(2), d.alt.eq(1)
    G["big favourite (expected margin 8+)"], G["big underdog (8+)"] = d.exp_margin.ge(8), d.exp_margin.le(-8)
    G["opponent missing 30%+ of its minutes in regulars"] = d.oo_MIN.ge(0.3)
    G["first 12 team games"], G["last 3 weeks"] = d.early.eq(1), d.late.eq(1)
    G["last 3 weeks, losing team"], G["last 3 weeks, winning team"] = d.late_bad.eq(1), d.late_good.eq(1)
    G["losing team (under 35%)"], G["22 and younger"], G["33 and older"] = d.bad.eq(1), d.young.eq(1), d.old.eq(1)
    G["rookie"], G["rookie, team games 1-25"], G["rookie, team games 56+"] = d.rook.eq(1), d.rook_early.eq(1), d.rook_late.eq(1)
    G["traded: first 5 games"], G["traded: games 6-15"] = d.tr5.eq(1), d.tr15.eq(1)
    G["new team since summer, first 20"] = d.summer_early.eq(1)
    for w, lab in (("l1", "last game"), ("l3", "last 3"), ("d14", "last 14 days")):
        G[f"minutes up 6+, {lab}"], G[f"minutes down 6+, {lab}"] = d[f"dm_{w}"].ge(6), d[f"dm_{w}"].le(-6)
    G["hot: value 4+ over his line, last 3"], G["cold: 4+ under, last 3"] = d.fval_l3.ge(4) & d.n_l3.eq(3), d.fval_l3.le(-4) & d.n_l3.eq(3)
    G["hot, minutes flat (within 3)"] = d.fval_l3.ge(4) & d.n_l3.eq(3) & d.dm_l3.abs().lt(3)
    G["top 5 in team minutes last 3 games, line under 24"] = d.promoted2.eq(1)
    G["minutes sd 8+ (last 10)"] = d.sdm.ge(8)
    return G


def effects(d):
    """Mean of real less the model's line in each group, less the pool's own mean (so it is the group, not a level bias)."""
    out = {}
    for g, lab in POOLS:
        x = pool(d, g)
        tr = x.season.ne(TEST).to_numpy()
        Y = {"MIN": x.a_MIN - x.P_MIN, "PTS": x.a_PTS - x.P_PTS, "V": x.a_V - x.P_V}
        mu = {k: y[tr].mean() for k, y in Y.items()}
        print(f"\n== {lab}: real - line; the pool's own mean: " + ", ".join(f"{k} {v:+.2f}" for k, v in mu.items()) + " (taken off below) ==")
        print(f"{'group':58s}{'n':>7s}{'':3s}minutes [95%] (seasons same sign)   | PTS | value [95%] (seasons) | {TEST}: n, minutes, value")
        for name, m in groups(x).items():
            m = m.to_numpy(bool)
            a, t = m & tr, m & ~tr
            if a.sum() < 60:
                print(f"{name:58s}{a.sum():7d}   too few")
                continue
            r = {}
            for k, y in Y.items():
                z = y.to_numpy(float) - mu[k]
                c = L.ci(z[a], x.D[a], x.PL[a])
                by = [z[a & x.season.eq(s).to_numpy()].mean() for s in TRAIN]
                r[k] = (*c, sum(np.sign(b) == np.sign(c[0]) for b in by), float(z[t].mean()) if t.sum() else np.nan)
            out[g, name] = dict(n=int(a.sum()), nt=int(t.sum()), **{k: [float(q) for q in v] for k, v in r.items()})
            q, v = r["MIN"], r["V"]
            print(f"{name:58s}{a.sum():7d}   {q[0]:+.2f} [{q[1]:+.2f},{q[2]:+.2f}] {q[3]}/5 | {r['PTS'][0]:+.2f} | {v[0]:+.2f} [{v[1]:+.2f},{v[2]:+.2f}] {v[3]}/5 | {t.sum()}, {q[4]:+.2f}, {v[4]:+.2f}")
    return out


def slopes(d):
    """How much of each minutes-type ingredient really shows up, over the model's line (1 = all of it on top; -1 on a lift = none of it came)."""
    for g, lab in POOLS:
        f = Fit(pool(d, g))
        print(f"\n== {lab}: slopes on minutes (pooled | by season, {TEST} last) ==")
        for name in ("minutes, last game (up / down apart)", "minutes, last 3 games", "minutes, last 5 games", "minutes, last 14 days", "whole line, last 3 games",
                     "lift, more or less of it", "lift, by how long the sitter has been out", "lift, by his games without the sitter", "key teammate just back (games 1, 2, 3-5)",
                     "backups out (10-25 minute teammates)", "regular traded away / arrived", "role vs last season", "CEILING: who really sat (late news)"):
            _, co = f.run({**F, **LEAK}[name], coef=True)
            m = co["MIN"]
            for c in m["all"]:
                print(f"  {name:45s} {c:9s} {m['all'][c]:+.2f} | " + " ".join(f"{m[s].get(c, np.nan):+.2f}" for s in f.S))
        _, co = f.run(F["opponent factor, more or less of it"], coef=True)
        print("  opponent factor: share missing (+) or too much (-) by stat:", {s: round(co[s]["all"].get("of", np.nan), 2) for s in R})


def news(d):
    """What the list of who is out is worth: the same line with no lifts, box scores only, the evening's report, 5 PM's, and the truth."""
    print("\n== who is out, by source: squared error a game against the line with no lifts at all (%, + = better) ==")
    for g, lab in POOLS:
        x = pool(d, g)
        for sub, m in (("everyone", np.ones(len(x), bool)), ("lift of 2+ min by any source", (x[["lk_MIN", "lb_MIN", "lm_MIN", "lt_MIN"]].max(axis=1) >= 2).to_numpy())):
            y = x[m & x.season.ne(TEST).to_numpy()]
            e = {p: ((y.a_MIN - y[f"{p}_MIN"]) ** 2, (y.a_V - y[f"{p}_V"]) ** 2) for p in ("P0", "Pb", "Pm", "P", "Pt")}
            print(f"{lab}, {sub} (n {len(y)}): " + "; ".join(
                f"{n} min {100 * (1 - e[p][0].mean() / e['P0'][0].mean()):+.2f} value {100 * (1 - e[p][1].mean() / e['P0'][1].mean()):+.2f}"
                for n, p in (("box scores", "Pb"), ("evening report", "Pm"), ("5 PM report", "P"), ("who really sat", "Pt"))))
        y = x[x.season.ne(TEST)]
        print(f"{lab}: value error with the ramp off {100 * (((y.a_V - y.Pr_V) ** 2).mean() / ((y.a_V - y.P_V) ** 2).mean() - 1):+.3f}%, "
              f"opponent factor off {100 * (((y.a_V - y.Po_V) ** 2).mean() / ((y.a_V - y.P_V) ** 2).mean() - 1):+.3f}%")


if __name__ == "__main__":
    d = pd.read_pickle("factors_all.pkl")
    what = sys.argv[1:] or ["all"]
    on = lambda k: k in what or "all" in what
    save = lambda o, f: json.dump(o, open(f, "w"), default=float)
    if on("alone"):
        save(alone(d), "res_alone.json")
    if on("effects"):
        save({"|".join(k): v for k, v in effects(d).items()}, "res_effects.json")
    if on("slopes"):
        slopes(d)
    if on("news"):
        news(d)
    if on("horizons"):
        for hz in ("h3", "h14"):
            save(alone(d, hz), f"res_{hz}.json")
