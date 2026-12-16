"""Simulated leagues on five real seasons (2021-22 to 2025-26, 2026-27 as the untouched test), from any day of a week.
What each morning knew: model.ros() on the box scores before it, opponents' factors, and for a player who sat his team's
last game the NBA's own injury report of the evening before (status) with the share of such players who played their
j-th game ahead, fitted on the OTHER seasons (arrive()). Stands in for ESPN's dates, which are not archived.
  .venv/bin/python bt_sim.py prep     the per-day model of each season -> out/sim_<season>.pkl (2 workers)
  .venv/bin/python bt_sim.py run [leagues] -> out/sim_matchups.pkl"""
import pickle, sys
from concurrent.futures import ProcessPoolExecutor
import numpy as np, pandas as pd, model
_argv, sys.argv = sys.argv, sys.argv[:1]  # backtest reads the command line for a season as it loads
import backtest as bt
sys.argv = _argv
RAW, CATS = model.RAW, model.CATS
SEASONS = ("2021-22", "2022-23", "2023-24", "2024-25", "2025-26")
ALL = SEASONS + (model.CUR,)
O, T = model.ROOT / "out", "TEAM_ABBREVIATION"
H, SIZE, START = 14, 14, 10  # days ahead, roster, daily starters
MISS = [0, 2, 5, 10, 20, 10 ** 9]  # buckets of straight team games missed
ST = {"Out": 0, "Doubtful": 1, "Questionable": 2, "Probable": 3, "Available": 3}


def reports(season, g):
    r = pd.read_csv(model.DATA / "nba_injury_reports.csv", parse_dates=["report_date", "game_date"])
    r = r[(r.season == season) & r.status.isin(ST) & ~r.reason.fillna("").str.contains("G League") & r.PLAYER_ID.notna()]
    key = g.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID").key
    r = r.assign(key=r.PLAYER_ID.astype(int).map(key)).dropna(subset=["key"])
    return r.sort_values(["report_date", "game_date"])[["report_date", "key", "status"]]


def prep(season):
    bt.use(season)
    g, base, pre, keys, *_ , first_team = bt.season_setup()
    idx = {k: i for i, k in enumerate(keys)}
    rep = reports(season, g)
    days = {t: np.sort(d) for t, d in g.groupby(T).GAME_DATE.unique().items()}
    vs = {(t, d): m[-3:] for t, d, m in g.drop_duplicates([T, "GAME_ID"])[[T, "GAME_DATE", "MATCHUP"]].itertuples(index=False)}
    week1 = bt.monday(g, 0)
    last_day = g.GAME_DATE.max()
    out = {"keys": keys, "week1": week1, "D": {}}
    for D in pd.date_range(week1 + pd.Timedelta(days=14), last_day):
        past = g[g.GAME_DATE < D]
        cur = model.recent(past, D)
        line = model.ros(pre, cur).reindex(keys)
        L = line[RAW].fillna(0).to_numpy(float)
        team = past.sort_values("GAME_DATE").groupby("key")[T].last().reindex(keys)
        tg = past.groupby(T).GAME_DATE.nunique()
        gp = cur.GP.reindex(keys).fillna(0)
        games = team.map(tg).astype(float).fillna(cur.GP.max())
        avail = model.availability(base.GP.reindex(keys), gp, games).to_numpy(float)
        seen = past.groupby("key").GAME_DATE.max().reindex(keys)
        missed = np.array([np.searchsorted(days[t], np.datetime64(D)) - np.searchsorted(days[t], np.datetime64(s), "right") if isinstance(t, str) else 999
                           for t, s in zip(team, seen.fillna(pd.Timestamp("1990-01-01")))])
        r = rep[(rep.report_date < D) & (rep.report_date >= D - pd.Timedelta(days=4))].drop_duplicates("key", keep="last").set_index("key").status.map(ST)
        status = r.reindex(keys).fillna(4).to_numpy(int)  # 4: not on it
        fac, one = model.opp_factors(past), np.ones(len(RAW))
        n = len(keys)
        plays, F, b2b = np.zeros((H, n), bool), np.ones((H, n, len(RAW)), np.float32), np.zeros((H, n), bool)
        tm = team.to_numpy(object)
        for t in {x for x in tm if isinstance(x, str)}:
            who = np.flatnonzero(tm == t)
            for e in range(H):
                d = D + pd.Timedelta(days=e)
                if (t, d) in vs:
                    plays[e, who] = True
                    F[e, who] = fac.get(vs[t, d], one)
                    b2b[e, who] = (t, d - pd.Timedelta(days=1)) in vs
        z = model.zscores(line.dropna(subset=["MIN"]), bt.TEAMS * bt.ROSTER).sum(axis=1).reindex(keys).fillna(-99).to_numpy()
        wk = g[(g.GAME_DATE >= D) & (g.GAME_DATE < D + pd.Timedelta(days=1))]
        Y = np.zeros((n, len(RAW)), np.float32); on = np.zeros(n, bool)
        i = wk.key.map(idx).to_numpy(int); Y[i] = wk[RAW].to_numpy(); on[i] = True
        # what other managers see: this season's plain averages weighing more (HYPE), no minutes model
        seenline = model.ros(pre, past.groupby("key").agg(PLAYER_NAME=("PLAYER_NAME", "last"), GP=("GAME_ID", "count"), **{c: (c, "mean") for c in ["MIN"] + RAW}), model.HYPE).reindex(keys)
        zs = model.zscores(seenline.dropna(subset=["MIN"]), bt.TEAMS * bt.ROSTER).sum(axis=1).reindex(keys).fillna(-99).to_numpy()
        out["D"][(D - week1).days] = dict(L=L.astype(np.float32), min=line.MIN.fillna(0).to_numpy(), avail=avail, missed=missed, status=status, plays=plays,
                                          F=F, b2b=b2b, z=z, zs=zs, Y=Y, on=on, gp=gp.to_numpy())
    with open(O / f"sim_{season}.pkl", "wb") as h:
        pickle.dump(out, h)
    return season, len(out["D"])


def load(season):
    with open(O / f"sim_{season}.pkl", "rb") as h:
        return pickle.load(h)


def bucket(m):
    return np.searchsorted(MISS[:-1], m, "left")  # 0: played the last game, 1: 1-2, 2: 3-5, 3: 6-10, 4: 11-20, 5: 21+


def panel(season):
    """(status, missed bucket, j) -> [played, listed]: every 12+ minute player each morning, his next 10 team games"""
    S = load(season)
    N = np.zeros((5, 6, 11, 2))
    ds = sorted(S["D"])
    for D in ds:
        m = S["D"][D]
        ok = (m["min"] >= 12) & (m["gp"] > 0)
        b = bucket(np.minimum(m["missed"], 998))
        j = np.cumsum(m["plays"], 0)
        for e in range(H):
            if D + e not in S["D"]:
                break
            on = S["D"][D + e]["on"]
            w = ok & m["plays"][e] & (j[e] <= 10)
            np.add.at(N, (m["status"][w], b[w], j[e][w], 1), 1)
            np.add.at(N, (m["status"][w], b[w], j[e][w], 0), on[w])
    return season, N


def chance(m, A):
    """(H, n): his chance to play each day as known that morning. Played his team's last game and not listed out or
    doubtful: the model's own fresh_plays(); else the other seasons' share by status, games missed and game ahead."""
    j = np.cumsum(m["plays"], 0)
    fresh = model.fresh_plays(m["avail"], np.maximum(j, 1), m["b2b"])
    b = bucket(np.minimum(m["missed"], 998))
    tab = A[m["status"], b][:, np.minimum(np.arange(11), 10)]  # (n, 11)
    hurt = tab[np.arange(len(b))[None], np.minimum(j, 10)]
    use = (b == 0) & (m["status"] >= 2)
    return m["plays"] * np.where(use, fresh, hurt)


def starts(p):
    """p: (teams, SIZE, days) chances in value order -> expected starts with START a day: he plays and fewer than START above him do"""
    t, s, d = p.shape
    dist = np.zeros((t, d, START)); dist[..., 0] = 1
    out = np.empty_like(p)
    for i in range(s):
        out[:, i] = p[:, i] * dist.sum(-1)
        q = p[:, i][..., None]
        dist = dist * (1 - q) + np.concatenate([np.zeros((t, d, 1)), dist[..., :-1] * q], -1)
    return out


def draft(z, taken_noise, L, rng, you=None, zs=None):
    """(L, 12, SIZE) rosters, snake, each manager on z + his own N(0, noise) a player (one draw a player and manager);
    you: team 0 drafts on z exactly, the others on zs"""
    n, R = len(z), np.zeros((L, 12, SIZE), int)
    top = np.argsort(-np.maximum(z, -99 if zs is None else zs))[:320]
    for l in range(L):
        val = np.tile((z if zs is None else zs)[top], (12, 1)) + rng.normal(0, taken_noise, (12, len(top)))
        if you is not None:
            val[0] = z[top]
        seat = rng.permutation(12)
        for r in range(SIZE):
            for t in (seat if r % 2 == 0 else seat[::-1]):
                i = int(np.argmax(val[t])); R[l, t, r] = top[i]; val[:, i] = -1e9
    return R


def season_rows(season, leagues, A, span=1, you=False, seed=0, info="report"):
    """Every matchup of every week (a random pairing a league), called from each morning of it."""
    S = load(season)
    rng = np.random.default_rng((int(season[:4]), span, int(you), seed))
    ds = S["D"]; last = max(ds); out = []
    for w in range(2, (last + 1) // 7 - span + 1, span):
        M = 7 * w
        if M not in ds or M + 7 * span - 1 > last:
            continue
        m0 = ds[M]
        R = draft(np.where(m0["gp"] > 0, m0["z"], -99), 1.2, leagues, rng, True if you else None, np.where(m0["gp"] > 0, m0["zs"], -99) if you else None).reshape(-1, SIZE)
        perm = np.stack([np.r_[0, 1 + rng.permutation(11)] for _ in range(leagues)]) + 12 * np.arange(leagues)[:, None]
        I, J = perm[:, :6].ravel(), perm[:, 6:].ravel()
        N = 7 * span
        bank = np.zeros((N + 1, len(R), len(RAW)))
        exp = np.zeros((N, len(R), len(RAW)))
        gl = np.zeros((N, len(R)))
        for o in range(N):
            m = ds[M + o]
            r = np.take_along_axis(R, np.argsort(-m["z"][R], 1, kind="stable"), 1)  # value order that morning
            p = chance(m, A)[: N - o]                     # (days, n)
            st = starts(p[:, r].transpose(1, 2, 0))       # (teams, SIZE, days)
            F = m["F"][: N - o][:, r]                     # (days, teams, SIZE, RAW)
            g = np.einsum("tsd,dtsr->tsr", st, F)
            exp[o] = (g * m["L"][r]).sum(1)
            gl[o] = st.sum((1, 2))
            on = m["on"][r]
            s = on & (np.cumsum(on, 1) <= START)
            bank[o + 1] = bank[o] + (m["Y"][r] * s[..., None]).sum(1)
        fin = bank[N]
        hurt = ((m0["status"][R] <= 1) | (m0["missed"][R] > 0)).sum(1)
        y = model.outcome(fin[I], fin[J])
        sched = m0["plays"][:7].any(1).sum()
        tg = (m0["plays"][:N][:, R].sum((0, 2)))  # player-games on the schedule
        for o in range(N):
            P = model.cat_probs(exp[o][I], exp[o][J], CATS, bank[o][I], bank[o][J])
            out.append(dict(season=season, week=w, o=o, span=span, seed=np.repeat(np.arange(leagues), 6), a=np.tile(np.arange(6), leagues), p=P.astype(np.float32), y=y.astype(np.float32),
                            win=model.match_prob(P, CATS, model.WEEK_LOAD), ha=hurt[I], hb=hurt[J], days=sched, tg=(tg[I] + tg[J]) / 2,
                            ea=exp[o][I].astype(np.float32), eb=exp[o][J].astype(np.float32), ra=(fin - bank[o])[I].astype(np.float32), rb=(fin - bank[o])[J].astype(np.float32), ga=gl[o][I]))
    return out


def arrive(hold=None):
    """The table of other seasons' shares (status, missed bucket, j), small cells pulled to the status-free ones"""
    with open(O / "sim_panel.pkl", "rb") as h:
        N = pickle.load(h)
    X = sum(N[s] for s in SEASONS if s != hold)
    pool = X.sum(0); r0 = pool[..., 0] / np.maximum(pool[..., 1], 1)
    return (X[..., 0] + 50 * r0) / (X[..., 1] + 50)


def task(a):
    s, leagues, kw = a
    return season_rows(s, leagues, arrive(s), **kw)


if __name__ == "__main__":
    if sys.argv[1] == "prep":
        with ProcessPoolExecutor(2) as ex:
            for r in ex.map(prep, ALL):
                print(r, flush=True)
            N = dict(ex.map(panel, ALL))
        with open(O / "sim_panel.pkl", "wb") as h:
            pickle.dump(N, h)
    else:
        n = int(sys.argv[2]) if len(sys.argv) > 2 else 40
        for name, kw in (("week", {}), ("two", {"span": 2}), ("you", {"you": True})):
            with ProcessPoolExecutor(2) as ex:
                rows = [r for rs in ex.map(task, [(s, n, kw) for s in ALL]) for r in rs]
            with open(O / f"sim_{name}_rows.pkl", "wb") as h:
                pickle.dump(rows, h)
            print(name, len(rows), flush=True)
