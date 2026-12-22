"""S5 (Dec 22): how often dropping one of yours and claiming him back beats the deep search without it. Every API pull
(snapshots/yahoo-*.json), Martin's team and three others a day (seeded), This week's deep search with WAIVE 3 against
never. best[k] = the best plan's share of categories with k adds, net of season cost, x100 (points).
.venv/bin/python docs/bt-dec22/back.py > docs/bt-dec22/back_out.txt"""
import json, random, sys, tempfile, time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import numpy as np
ROOT = Path(__file__).parents[2]
sys.path.insert(0, str(ROOT))
import model


def one(job):
    f, team = job
    try:
        snap = json.loads(Path(f).read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / Path(f).name
            p.write_text(json.dumps({**snap, "me": team, **({} if team == snap["me"] else {"matchup": model.switched(snap, team)})}), encoding="utf-8")
            lg = model.replay(str(p))
        got, real = {}, model.League._deep

        def spy(self, *a, **k):
            r = real(self, *a, **k)
            got.clear()
            got.update({n: (100 * v[0][0], [(x, self.p.at[y, "PLAYER_NAME"], self.p.at[z, "PLAYER_NAME"], y in a[0][0][0]) for x, y, z in v[0][2]]) for n, v in r.items() if v})
            return r
        model.League._deep = spy
        out = []
        for w in (99, 3):
            model.League.WAIVE, got = w, {}
            t = time.time()
            r = lg.this_week(deep=True)
            out.append((dict(got), time.time() - t, r["win"] if r.get("opponent") else None, (r.get("adds") or {}).get("left")))
        model.League._deep = real
        return Path(f).name, team, out
    except Exception as e:
        return Path(f).name, team, repr(e)


if __name__ == "__main__":
    rnd, jobs = random.Random(22), []
    for f in model.pulls():
        s = json.loads(Path(f).read_text(encoding="utf-8"))
        jobs += [(str(f), t) for t in [s["me"], *rnd.sample([t for t in s["teams"] if t != s["me"]], 3)]]
    bad, diff, tm, used, n = [], {}, [[], []], [], 0
    with ProcessPoolExecutor(6) as ex:
        for name, team, r in ex.map(one, jobs):
            if isinstance(r, str):
                bad.append((name, team, r)); continue
            (off, t0, win, left), (on, t1, _, _) = r
            if not off or max(off) == 0:
                continue
            n += 1; tm[0].append(t0); tm[1].append(t1)
            for k in on:
                diff.setdefault(k, []).append(on[k][0] - off.get(k, (on[k][0],))[0])
            k = max(on)
            if any(m[3] for m in on[k][1]):
                used.append((on[k][0] - off[k][0], name, team, win, on[k][1]))
    print(n, "team-days;", len(bad), "failed", bad[:3])
    for k, d in sorted(diff.items()):
        d = np.array(d)
        print(f"{k} adds: better on {(d > .005).mean():.0%} of {len(d)}, mean +{d.mean():.3f}, when better +{d[d > .005].mean() if (d > .005).any() else 0:.3f}, max +{d.max():.2f}, worst {d.min():.4f}")
    print("seconds", np.round(np.median(tm[0]), 1), "->", np.round(np.median(tm[1]), 1))
    for u in sorted(used, reverse=True, key=lambda x: x[0])[:12]:
        print(u)
