"""Question 6: backtest.py playoffs on five seasons with the shipped constants, its odds and truths kept and clustered by
season (the leagues of one season share its real games). .venv/bin/python bt_season.py [leagues]   (~3 min, 2 workers)"""
import contextlib, io, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd, model
_a, sys.argv = sys.argv, sys.argv[:1]
import backtest as bt
sys.argv = _a
from bt_sim import SEASONS
SD = (model.SEASON_SD, model.WEEK_SD)


def one(a):
    season, leagues = a
    bt.use(season); got = []
    score = bt.score
    bt.score = lambda p, y: got.append((p, y)) or score(p, y)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            bt.playoffs(grid=(SD,), leagues=leagues, sims=1000, games="schedule")
    finally:
        bt.score = score
    (pm, ym), _, (pt, yt) = [g for g in got if len(g[0]) != 0][0], None, [g for g in got][1]
    n = len(pm); mon = np.repeat(np.tile(np.arange(bt.REGULAR_WEEKS - 1), leagues), bt.TEAMS)
    return pd.DataFrame({"season": season, "league": np.repeat(np.arange(leagues), n // leagues), "monday": mon, "team": np.tile(np.arange(bt.TEAMS), n // bt.TEAMS), "pm": pm, "ym": ym, "pt": pt, "yt": yt})


if __name__ == "__main__":
    L = int(sys.argv[1]) if len(sys.argv) > 1 else 40
    with ProcessPoolExecutor(2) as ex:
        d = pd.concat(ex.map(one, [(s, L) for s in SEASONS]))
    d.to_pickle(model.ROOT / "out" / "season.pkl")
    print(f"{L} leagues a season, {len(d)} team-Mondays; truth: made the playoffs {d.ym.mean():.3f}, title {d.yt.mean():.3f}")
    def line(x, p, y):
        by = x.groupby("season").apply(lambda z: pd.Series({"p": z[p].mean(), "y": z[y].mean()}))
        return f"n {len(x):6} said {100*x[p].mean():5.1f} happened {100*x[y].mean():5.1f}  by season (happened - said) " + " ".join(f"{100*v:+.0f}" for v in (by.y - by.p))
    for nm, p, y, bins in (("playoffs", "pm", "ym", (0, .05, .2, .4, .6, .8, .95, 1.01)), ("title", "pt", "yt", (0, .02, .05, .1, .2, .3, .5, 1.01))):
        print(nm)
        for lo, hi in zip(bins, bins[1:]):
            x = d[(d[p] >= lo) & (d[p] < hi)]
            if len(x) > 50: print(f"  {lo:.0%}-{hi:.0%}: {line(x, p, y)}")
    e = d[d.monday.between(5, 9)]
    print("Mondays 6-10 (where the real league is now), title 20-30%:", line(e[e.pt.between(.2, .3)], "pt", "yt"))
    print("   playoffs 95%+:", line(e[e.pm >= .95], "pm", "ym"))
    top = d[d.monday == 7].sort_values("pt").groupby(["season", "league"]).tail(1)
    print("the league's title favourite on Monday 8:", line(top, "pt", "yt"))
    d = d.sort_values(["season", "league", "team", "monday"])
    st = d.groupby(["season", "league", "team"])[["pm", "pt"]].diff().abs()
    print(f"week to week |change| in these seasons: playoffs {100*st.pm.mean():.1f}, title {100*st.pt.mean():.1f} points")
