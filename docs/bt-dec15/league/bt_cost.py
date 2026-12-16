"""Question 3 and the injured: each week's first call re-made with (a) the real game-by-game health of everyone listed
out, both sides; (b) the average team's later adds on the opponent (net of who he drops), on both sides.
.venv/bin/python bt_cost.py"""
import numpy as np, pandas as pd, model
from bt_league import files, truth, same_team, banked, BOX, SPAN, DAYS, RAW, CATS, LIN, LEAGUE
from bt_real import boot, fmt, T, M
I = {c: RAW.index(c) for c in RAW}
first = {}
for f, s in files():
    w = s["week"]["week"]
    if SPAN[w][1] <= max(DAYS) and (w not in first or s["from"] < first[w][1]["from"]):
        first[w] = (f, s)
# w6: the text pull of Nov 22 evening and the API one differ; the earliest `from` is taken
R = []
for w, (f, s) in sorted(first.items()):
    d, end = s["from"], SPAN[w][1]
    a, b = model.replay(f), model.replay(f)
    so = a._so_far(); v = lambda t: np.array([float(so[t].get(c, 0)) for c in RAW])
    for k in {k for ks in b.rosters.values() for k in ks}:  # (a): his real first game of the week as a certain date
        i = b.inj.get(k, {})
        if (i.get("return") or "") > d or k in b._parked:
            g = [x for x in b.sched.get(b.nba.get(k), ()) if d <= x <= end and x in BOX and k in BOX[x].index]
            b.inj[k] = {**i, "return": g[0] if g else model.SEASON_OFF, "note": "What if: known", "status": i.get("status") or "O"}
            b.gameday.pop(k, None)
            b.back[k] = 1.0 if g else 0.0
    nm = {t: same_team({model.norm(p["name"]) for p in ps}, d) for t, ps in s["teams"].items()}
    la, lb, lost = {}, {}, {}
    for t in a.rosters:
        la[t], lb[t] = a._rest(t), b._rest(t)
        ks, st, un = a._week_side(t)
        gone = {}
        for k in a._playing(a.rosters[t]):  # the last day he was on this team's roster, if he left before the week's end
            on = [x for x in model.span(d, end) if x in DAYS and any(model.norm(p[0]) == k for p in DAYS[x][nm[t]])]
            if on and on[-1] < end:
                gone[k] = on[-1]
        lost[t] = la[t] - a.week_vec(ks, st, {**un, **{k: min(x, un.get(k, "9999")) for k, x in gone.items()}}) * a._habit(t)
    for x, y in (pr["teams"] for pr in s["matchups"]):
        fin = model.outcome(truth(nm[x], w), truth(nm[y], w))
        new = {t: sum((banked(nm[t], q, lambda k, t=t: k not in a.rosters[t])[0] for q in model.span(d, end)), np.zeros(len(RAW))) for t in (x, y)}
        R.append(dict(week=w, a=nm[x], b=nm[y], me=a.me in (x, y), me_a=a.me == x, la=la[x], lb=la[y], ka=lb[x], kb=lb[y], ba=v(x), bb=v(y),
                      na=new[x], nb=new[y], xa=lost[x], xb=lost[y], y=fin, won=model._won(fin)))
R = pd.DataFrame(R)
win = lambda p: model.match_prob(p, CATS, model.WEEK_LOAD)
p0 = model.cat_probs(np.stack(R.la), np.stack(R.lb), CATS, np.stack(R.ba), np.stack(R.bb))
pk = model.cat_probs(np.stack(R.ka), np.stack(R.kb), CATS, np.stack(R.ba), np.stack(R.bb))
R["w0"], R["wk"] = win(p0), win(pk)
Y, W = np.stack(R.y), R.won.to_numpy()
ll = lambda p, y: -(y * np.log(np.clip(p, 1e-6, 1)) + (1 - y) * np.log(np.clip(1 - p, 1e-6, 1)))
print("\n===== injuries known in advance =====")
print(f"first calls, 36 matchups: matchup log loss {ll(R.w0, W).mean():.3f} -> {ll(R.wk, W).mean():.3f} with every hurt player's real return known; categories {ll(p0, Y).mean():.3f} -> {ll(pk, Y).mean():.3f}")
for r in R[R.me].itertuples():
    q = lambda x: 100 * (x if r.me_a else 1 - x)
    print(f"  week {r.week}: Martin called {q(r.w0):.0f}%, with the injuries known {q(r.wk):.0f}%; result {'won' if (r.won == 1) == r.me_a else 'lost'}")
# (b) adds
A, B, X1, X2 = (np.stack(R[c]) for c in ("na", "nb", "xa", "xb"))
isme = np.r_[(R.me & R.me_a).to_numpy(), (R.me & ~R.me_a).to_numpy()]
new, lost_ = np.r_[A, B], np.r_[X1, X2]
net, pred = new - lost_, np.r_[np.stack(R.la), np.stack(R.lb)]
wk = np.r_[R.week, R.week]
print("\n===== adds after the first call =====")
for n, i in (("others", ~isme), ("Martin", isme)):
    print(f"  {n} ({i.sum()} team-weeks): banked by players added later / lost from players dropped, a team-week: " + ", ".join(f"{c} {new[i][:, I[c]].mean():.1f}/{lost_[i][:, I[c]].mean():.1f}" for c in model.COUNTING)
          + f"; PTS net {net[i][:, I['PTS']].mean():+.1f} = {100*net[i][:, I['PTS']].mean()/pred[i][:, I['PTS']].mean():+.1f}%")
avg = {w: net[~isme & (wk != w)].mean(0) for w in set(wk)}  # the week left out
E = np.stack([avg[w] for w in R.week])
la, lb, ba, bb = (np.stack(R[c]) for c in ("la", "lb", "ba", "bb"))
pb = model.cat_probs(la, lb + E, CATS, ba, bb); pa = model.cat_probs(la + E, lb, CATS, ba, bb); p2 = model.cat_probs(la + E, lb + E, CATS, ba, bb)
d1 = np.r_[(pb - p0).sum(1), ((1 - pa) - (1 - p0)).sum(1)]; d2 = np.r_[win(pb) - R.w0, (1 - win(pa)) - (1 - R.w0)]
print(f"  counting the average opponent's later adds (yours not): {d1.mean():+.2f} categories, {100*d2.mean():+.1f} win points a matchup (36 matchups, both sides)")
m = np.r_[(R.me & R.me_a), (R.me & ~R.me_a)]
print(f"  on Martin's six: {d1[m].mean():+.2f} categories, {100*d2[m].mean():+.1f} points")
print(f"  both sides' average adds counted: matchup log loss {ll(R.w0, W).mean():.4f} -> {ll(win(p2), W).mean():.4f}, categories {ll(p0, Y).mean():.4f} -> {ll(p2, Y).mean():.4f}")
for q in model.CATS: pass
print("  by category, the opponent's average adds move your odds by: " + ", ".join(f"{c} {100*np.r_[(pb-p0)[:, j], (p0-pa)[:, j]].mean():+.1f}" for j, c in enumerate(CATS)))
R.to_pickle(model.ROOT / "out" / "cost.pkl")
