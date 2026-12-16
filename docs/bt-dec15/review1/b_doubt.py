"""Reviewer's own count (no agent code): after a DOUBTFUL listing for team game G, did the player play the team's next
game (G+1) and the one after (G+2)? NBA 5 PM reports 2021-22..2026-27 + box scores. Listing in effect before tip:
same-day report, or the day before's row for games tipping before 5:30 PM ET (12:00-5:00, PM). Injuries only (reason
'Injury/Illness'), G League and NOT YET SUBMITTED left out. Regulars: 15+ min over their last 10 games before G.
Model proxy: availability() from model.py (his better of the 2 past seasons' GP and this season's share before G) =
the rate the shipped model gives every game after the listed one."""
import sys
import numpy as np, pandas as pd
from datetime import timedelta
AVAIL_PAST, AVAIL_K, AVAIL_T = 0.2, 50, 0.7
R = pd.read_csv("data/nba_injury_reports.csv")
R = R[R.PLAYER_ID.notna() & R.status.isin(["Out", "Questionable", "Doubtful", "Probable", "Available"])]
R = R[~R.reason.fillna("").str.contains("G League", case=False)]
R["inj"] = R.reason.fillna("").str.startswith("Injury/Illness")
R["pid"] = R.PLAYER_ID.astype(int)
hr = R.tip_et.str.slice(0, 2).astype(int)
early = hr.isin([12, 1, 2, 3, 4, 5])
gd, rd = pd.to_datetime(R.game_date), pd.to_datetime(R.report_date)
R["same"], R["prev"] = rd.eq(gd), rd.eq(gd - timedelta(1))
R["early"] = early
seasons = ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]
L = pd.concat([pd.read_csv(f"data/gamelogs_{s}.csv", usecols=["PLAYER_ID", "TEAM_ABBREVIATION", "GAME_DATE", "MIN", "SEASON_ID"]).assign(season=s)
               for s in ["2019-20", "2020-21"] + seasons])
L = L[L.SEASON_ID.astype(str).str.startswith("2")]  # regular season
L["GAME_DATE"] = pd.to_datetime(L.GAME_DATE)
gp = L.groupby(["season", "PLAYER_ID"]).size()
sched = {(s, t): np.array(sorted(g.GAME_DATE.unique())) for (s, t), g in L.groupby(["season", "TEAM_ABBREVIATION"])}
played = set(zip(L.PLAYER_ID, L.GAME_DATE))
mins = {p: g.sort_values("GAME_DATE")[["GAME_DATE", "MIN"]].to_numpy() for p, g in L.groupby("PLAYER_ID")}
team_ab = set(L.TEAM_ABBREVIATION)
print("report teams not in box scores:", sorted(set(R.team) - team_ab))

def rows(sel, label):
    out = []
    for r in sel.itertuples():
        s, t, G, p = r.season, r.team, pd.Timestamp(r.game_date), r.pid
        sc = sched.get((s, t))
        if sc is None or G not in set(sc):
            continue  # play-in / playoffs / not a regular-season game
        i = int(np.searchsorted(sc, G))
        m = mins.get(p)
        if m is None:
            continue
        before = m[m[:, 0] < G]
        if len(before) < 1:
            continue
        reg = float(np.mean(before[-10:, 1])) >= 15
        k = 0  # team games missed in a row right before G
        while i - 1 - k >= 0 and (p, sc[i - 1 - k]) not in played:
            k += 1
        ps = seasons.index(s) if s in seasons else 0
        prior = ["2019-20", "2020-21", *seasons][ps:ps + 2]
        best = max([gp.get((x, p), np.nan) for x in prior] + [np.nan])
        pl_cur = int(((before[:, 0] >= sc[0]) if len(sc) else False).sum())
        a = (AVAIL_PAST * best + pl_cur + AVAIL_K * AVAIL_T) / (AVAIL_PAST * 82 + i + AVAIL_K) if best == best else (pl_cur + AVAIL_K * .85) / (i + AVAIL_K)
        nxt = [(p, sc[i + j]) in played if i + j < len(sc) else np.nan for j in (0, 1, 2, 3)]
        out.append({"season": s, "pid": p, "G": G, "reg": reg, "missed": k, "early": r.early, "avail": a,
                    "G0": nxt[0], "G1": nxt[1], "G2": nxt[2], "G3": nxt[3]})
    d = pd.DataFrame(out)
    return d

def boot(d, col, n=1000, rng=np.random.default_rng(0)):
    x = d.dropna(subset=[col]); g = x.groupby("pid")[col].agg(["sum", "count"])
    bs = [g.iloc[i].sum() for i in [rng.integers(0, len(g), len(g)) for _ in range(n)]]
    v = [b["sum"] / b["count"] for b in bs]
    return x[col].mean(), *np.percentile(v, [2.5, 97.5]), len(x), x.pid.nunique()

for status in ("Doubtful", "Questionable"):
    sel = R[(R.status == status) & R.inj & ((R.same & ~R.early) | (R.prev & R.early))]
    d = rows(sel, status)
    d = d[d.reg]
    print(f"\n=== {status}, last listing before tip, regulars, injuries: {len(d)} listings, {d.pid.nunique()} players")
    for col in ("G0", "G1", "G2", "G3"):
        m, lo, hi, n, npl = boot(d, col)
        print(f"  {col} played {m:.3f} ({lo:.3f}-{hi:.3f}) n={n}   model proxy (availability) {d.dropna(subset=[col]).avail.mean():.3f}")
    print("  by season, G1:", {s: (round(x.G1.mean(), 3), len(x)) for s, x in d.groupby("season")})
    print("  by season, G2:", {s: (round(x.G2.mean(), 3), len(x)) for s, x in d.groupby("season")})
    bins = pd.cut(d.missed, [-1, 0, 2, 9, 1000], labels=["0", "1-2", "3-9", "10+"])
    print("  by games missed before G, G1:", {str(b): (round(x.G1.mean(), 3), len(x)) for b, x in d.groupby(bins, observed=True)})
    print("  early tips (day-before row), G1:", (round(d[d.early].G1.mean(), 3), int(d.early.sum())), "rest", round(d[~d.early].G1.mean(), 3))
    # listed on the DAY BEFORE's report (tomorrow's game), whatever happened on the day
    sel2 = R[(R.status == status) & R.inj & R.prev]
    d2 = rows(sel2, status); d2 = d2[d2.reg]
    print(f"  listed on the day before's report for G (n={len(d2)}): G0 {d2.G0.mean():.3f} G1 {d2.G1.mean():.3f} G2 {d2.G2.mean():.3f}")
    # planted check: G1 for players listed OUT (should be low) and PROBABLE (high)
for status in ("Out", "Probable"):
    sel = R[(R.status == status) & R.inj & ((R.same & ~R.early) | (R.prev & R.early))]
    d = rows(sel.sample(min(len(sel), 4000), random_state=0), status); d = d[d.reg]
    print(f"check {status}: G0 {d.G0.mean():.3f} G1 {d.G1.mean():.3f} n={len(d)}")
