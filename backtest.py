"""Backtest the 9-cat matchup model on a real NBA season, no Yahoo needed:  python backtest.py [2025-26]
python backtest.py replay [2025-26]: rest-of-season error by expert-projection weight instead (fits PROJ_W).
python backtest.py teammates [2025-26]: next week's error with and without teammates' injuries (fits SHARE, USAGE).
python backtest.py onoff [2025-26]: the same by how far each team's own split counts (fits ONOFF_K).
python backtest.py rates [2025-26]: next week's and rest of season's stats error with a per-minute on/off split by stat
group (M22, measured Nov 3, not shipped: no better).
python backtest.py minor [2025-26]: the same with 15-25 minute sitters handing out minutes and a cap on what one sitter
hands out (M25, measured Nov 4, not shipped: stats worse, the cap no change).
python backtest.py bench: rest-of-season error by BENCH_MIN, the minutes players no expert projects are pulled toward,
2022-23 to 2025-26 (fits BENCH_MIN, M26).
python backtest.py rookies: rest-of-season error by a rookie's expert weight and rate shrink, 2022-23 to 2025-26 (fits
ROOKIE_W, ROOKIE_K: audit #3).
python backtest.py yahoo: this season's snapshots, each one's Yahoo lines vs each player's first-seen one, against the
games after it (audit #2: the live line stays, measured Nov 4).
python backtest.py trend: a 14-day form window's gap from rest of season by games in it (fits TREND, TREND_GP: M8).
python backtest.py gameday: how often players listed probable / questionable / doubtful for a game played it (fits
GAMEDAY), from the archived ESPN feeds and this season's box scores.
python backtest.py ahead: from every day of the week, how often a player who played his team's last game plays each of
his games left that week (checks fresh_plays(): This week's chance for his next game and later ones, M27).
python backtest.py news: how often a player who's playing is newly ruled out mid-week, and for how many of the week's
games (fits HAZARD, ONE_GAME: the add kept for late news, M17).
python backtest.py availability: each Monday's games-played guess vs the real share, 2024-25 and 2025-26 (fits AVAIL_*).
python backtest.py playoffs [2025-26]: each Monday's playoff and title odds vs what happened, with every later week an
average one and then from the real schedule (M2, scheduled()) (fits SEASON_SD, WEEK_SD).
python backtest.py corr: how a week's category misses move together, and matchup log loss and calibration by the
shared factor's load (M9: fits WEEK_LOAD), 2022-23 to 2025-26, both modes.
python backtest.py volatility: each player's own game-to-game variance / mean, whether it repeats and whether This
week's odds get better with it, 2022-23 to 2025-26 (M32, Nov 26: they don't; DISPERSION stays league-wide).
python backtest.py jumps: every API pull, each player's expected minutes in each game this week from one pull to the next;
a big change with no news, or a ramp that skips, is a bug (Dec 14; ~5 s). G2 (Dec 14): then each player's season value and
market price and each team's standings, playoff and title odds the same way (season_jumps(), SEASON_CUT / SEASON_CEIL).
python backtest.py guard: rosters + jumps, exit 1 on any problem (hooks/pre-commit runs it with test_model.py).
python backtest.py rosters: every API snapshot, as pulled and with what-ifs, This week's plan and the roster check held
to Yahoo's roster rules (Dec 14; ~45 s).
python backtest.py lineups: whose games count on a night the snapshot was pulled before tip-off: the guess vs the
snapshot's lineup, against the next snapshot's totals (B8), and This week's expected starts for that night.
python backtest.py league: the real league's weeks end to end: each pre-tip snapshot's rest-of-week totals and category
odds against what the teams banked by the week's last snapshot (Nov 9; rerun as snapshots pile up).
python backtest.py stream: streaming policies (most games, generic value, this week's categories, waiting till
later in the week, timed) on the same simulated team-weeks with real box scores, 2022-23 to 2025-26 (Nov 22; checked
Nov 23). Add pos (the real slots), opp (the opponent streams), held (mid-week news, the last add kept for it), beam
(the whole week's plan searched), adds (adds a week), two (14-day matchups, Dec 13): STREAM_RUNS.
python backtest.py habits: each team's lineup and streaming habits from Yahoo's daily lineups (yahoo.lineups()), then
the opponent's rest of This week with and without them on this league's finished weeks (fits HABIT_K: Y5, Nov 24).
python backtest.py fill: the real league's missed games on Yahoo's daily lineups, and how many were covered by an IL
move or a full lineup (checks FILL, league-wide and by team; fits COVER_K held out: M31, Nov 26; rerun as lineups pile up).
python backtest.py fp: FantasyPros' rest-of-season projections (every Internet Archive copy, 2014-15 to 2024-25)
against the model's season line, alone and blended, by group: few games, back from an absence, rookies, ... (P1).
python backtest.py recency: replay's error by minutes shrink and recent games' weight, 2022-23 to 2025-26 (fits
MIN_SHRINK, RECENT).
python backtest.py season: the season line's rest-of-season error by its minutes shrink and share of had() netted,
known lifts on, 2022-23 to 2025-26 (fits MIN_SHRINK_SEASON, NET_SEASON: A6/A7).
python backtest.py pickups: does Best adds' ranking pick the free agent who really does best? Random days 2022-23 to
2025-26, the model against picking by last 3 games, 7 / 14 days, season average and minutes, blends held out; hot runs
and what made them (teammates out, blowouts, opponents, hot shooting, role); the real league's adds (W1, Dec 6).

Drafts 20 simulated 12-team leagues from preseason projections. Each week the model predicts every matchup from what
it would have known that Monday (last season blended with games so far, availability from games played, regulars who
sat their team's last game out until a rough guess at their return, as the app does with ESPN's dates), then the
prediction is scored against the real box scores that week. Lines blend in ESPN's preseason projection (prior()). All games count (no daily lineup cap), rosters never change,
so predictions leave out League.week's FILL term (missed games covered at waiver level): nobody fills in here.
Prints calibration (predicted vs actual win rates), log loss and Brier score for categories and for whole matchups
(categories independent, and with M9's shared factor, model.WEEK_LOAD, which This week uses on the real schedule).
"""
import itertools
import json
import random
import re
import sys
import time
import urllib.error
import urllib.request

import numpy as np
import pandas as pd

import model

ARGS = [a for a in sys.argv[1:]
        if a not in ("replay", "teammates", "onoff", "minor", "backups", "usage", "bench", "rookies", "yahoo", "experts", "trend", "rates", "availability", "late", "playoffs", "recency", "gameday", "news", "ahead", "lineups", "corr", "returns", "season", "league", "fill", "stream", "habits", "opponent", "offers", "replacement", "surplus", "fp", "volatility", "pickups", "rosters", "jumps", "guard",
                     "base", "pos", "opp", "held", "beam", "adds", "two")]
SEASON = ARGS[0] if ARGS else "2025-26"
PREV, PREV2 = (f"{int(SEASON[:4]) - n}-{int(SEASON[2:4]) - n + 1:02d}" for n in (1, 2))
LEAGUES, TEAMS, ROSTER = 20, 12, 13
RETURN_NOISE = 1.0  # return dates here vs the real ones: days out from Monday x e^N(0, this), either way; 0 to 1.5 fit
                    # SCHED_CV 0.11-0.12. ESPN's real ones run late (B11: model.RETURN_LATE, `returns`), which This week
                    # counts; here they don't, so the replay leaves RETURN_LATE out


def logs(season):
    """Every player's box score for the regular season (model.gamelogs), with its week number."""
    g = model.gamelogs(season)
    start = g.GAME_DATE.min() - pd.Timedelta(days=g.GAME_DATE.min().weekday())  # Monday of week 1
    g["week"] = (g.GAME_DATE - start).dt.days // 7
    return g


def monday(g, w):
    """The Monday week w starts (logs()' weeks)."""
    return g.GAME_DATE.min() - pd.Timedelta(days=g.GAME_DATE.min().weekday() - 7 * w)


def per_game(games):
    """Each player's per-game line over these box scores, GP = games."""
    return games.groupby("key").agg(PLAYER_NAME=("PLAYER_NAME", "first"), GP=("GAME_ID", "count"),
                                    **{c: (c, "mean") for c in ["MIN"] + model.RAW})


def experts(g, base):
    """ESPN's preseason projection for the season, as model.experts() lines."""
    return model.experts({}, model.espn(SEASON), base, base.index.union(g.key.unique()))


def season_setup():
    g, base = logs(SEASON), model.baseline(model.fetch(PREV), model.fetch(PREV2))
    pre = model.prior(base, experts(g, base))
    weeks = range(int(g.week.max()) + 1)
    keys = sorted(set(base.index) | set(g.key))
    actual = {w: g[g.week == w].groupby("key")[model.RAW].sum().reindex(keys).fillna(0).to_numpy() for w in weeks}
    # team games per week, and each player's latest team before each week
    team_games = g.groupby(["TEAM_ABBREVIATION", "week"]).GAME_ID.nunique()
    first_team = g.sort_values("GAME_DATE").groupby("key").TEAM_ABBREVIATION.first()
    return g, base, pre, keys, weeks, actual, team_games, first_team


def projections(g, base, pre, keys, w):
    """What the model knew on the Monday of week w: per-game ROS line (from the prior) and availability (from the
    baseline's games and this season's, of his team's games so far, as League does)."""
    past = g[g.week < w]
    cur = model.recent(past, monday(g, w))
    line = model.ros(pre, cur).reindex(keys)
    line[model.RAW] = line[model.RAW].fillna(0)
    team = past.sort_values("GAME_DATE").groupby("key").TEAM_ABBREVIATION.last()
    games = (team.map(past.groupby("TEAM_ABBREVIATION").GAME_DATE.nunique()).reindex(keys).astype(float)
             .fillna(cur.GP.max() if len(cur) else 0)) - model.healed(past).reindex(keys).fillna(0)
    avail = model.availability(base.GP.reindex(keys), cur.GP.reindex(keys).fillna(0), games)
    return line, avail.to_numpy()


def draft(line, seed):
    """Snake draft by preseason value with some randomness, like yahoo.demo()."""
    val = model.zscores(line.dropna(subset=["MIN"]), TEAMS * ROSTER).sum(axis=1)
    rng = random.Random(seed)
    order = sorted(val.index, key=lambda k: -(val[k] + rng.gauss(0, 1.2)))[:TEAMS * ROSTER]
    teams = [[] for _ in range(TEAMS)]
    for i, k in enumerate(order):
        rnd, pick = divmod(i, TEAMS)
        teams[pick if rnd % 2 == 0 else TEAMS - 1 - pick].append(k)
    return teams


outcome = model.outcome  # real result per category: 1 win, 0.5 tie, 0 loss (Q33 moved it to model.py for recap())


def sat(g, line, team, w, low=None):
    """Regulars (or players with `low`+ minutes) who sat their team's last game before week w, as ESPN would list
    them: {key: the day he played again} (Timestamp.max: never)."""
    past, T = g[g.week < w], "TEAM_ABBREVIATION"
    last, played = past.groupby(T).GAME_DATE.max(), set(zip(past.key, past.GAME_DATE))
    back = g[g.week >= w].groupby("key").GAME_DATE.min()
    return {k: back.get(k, pd.Timestamp.max) for k in line.index[line.MIN >= (low or model.REGULAR)]
            if team.get(k) in last and (k, last[team[k]]) not in played}


def guess(out, monday, rng):
    """ESPN's return dates for these real ones (sat()): days out from Monday off by a factor e^N(0, RETURN_NOISE)."""
    return {k: r if r == pd.Timestamp.max else
            monday + pd.Timedelta(days=round((r - monday).days * np.exp(RETURN_NOISE * rng.standard_normal())))
            for k, r in out.items()}


def team_weeks(games="fixed", leagues=LEAGUES, info=None, season=False, disp=None):
    """Each week w: (w, every simulated team's expected totals, the model's view that Monday, and its real totals).
    Teams are league-major (league l's are l * TEAMS + 0..11). Regulars out that Monday (sat()) sit until a noisy
    return (guess()), as League does with ESPN's dates: this week's games from then on (schedule, like This week), or
    the share of his team's remaining games after it (fixed, like League.avail). info: a list that gets each Monday's
    {w, M: availability x per-game line per player, team, back: {player: return}, R: rosters, days: each NBA team's
    game dates, week1} (playoffs()' schedule mode, M2). season: each Monday's line is the season one (League.p,
    season_line(): A6/A7, its known lifts from those returns), not This week's fast un-netted one (playoffs()).
    disp(w, keys, line): a list of per-player variance / mean arrays (keys x RAW); each week then also yields, for
    each, every team's sum of them x its players' expected totals (M32, volatility())."""
    g, base, pre, keys, weeks, actual, team_games, first_team = season_setup()
    ex = experts(g, base) if season else None
    idx = {k: i for i, k in enumerate(keys)}
    line0, _ = projections(g, base, pre, keys, 0)
    rosters = [[idx[k] for k in t] for s in range(leagues) for t in draft(line0, s)]
    R = np.zeros((len(rosters), len(keys)))
    for i, t in enumerate(rosters):
        R[i, t] = 1
    week1 = g.GAME_DATE.min() - pd.Timedelta(days=g.GAME_DATE.min().weekday())
    days, rng = g.groupby("TEAM_ABBREVIATION").GAME_DATE.unique().map(np.sort), np.random.default_rng(0)
    vs = {(t, d): m[-3:] for t, d, m in g.drop_duplicates(["TEAM_ABBREVIATION", "GAME_ID"])[["TEAM_ABBREVIATION", "GAME_DATE", "MATCHUP"]].itertuples(index=False)}
    for w in weeks:
        line, avail = projections(g, base, pre, keys, w)
        last = g[g.week < w].sort_values("GAME_DATE").groupby("key").TEAM_ABBREVIATION.last()
        team = pd.Series(keys, index=keys).map(last).fillna(pd.Series(keys, index=keys).map(first_team))
        if games == "fixed":
            n = np.full(len(keys), model.GAMES_WEEK)
        else:  # the real schedule: games the player's team played that week
            n = np.array([team_games.get((t, w), 0) for t in team], float)
        monday = week1 + pd.Timedelta(weeks=w)
        backs = guess(sat(g, line, team, w), monday, rng)
        if season and w:
            parts = season_parts(pre, g[g.week < w], monday, line, team, backs, ex.index, ex.index.difference(base.index),
                                 {t: d[d >= monday] for t, d in days.items()})
            line = season_line(pre, *parts).reindex(keys)
            line[model.RAW] = line[model.RAW].fillna(0)
        if info is not None:
            info.append({"w": w, "M": avail[:, None] * line[model.RAW].to_numpy(), "team": team.to_numpy(), "back": backs,
                         "R": R, "days": days, "week1": week1, "idx": idx, "fac": model.opp_factors(g[g.week < w]), "vs": vs})
        seen = g[g.week < w].groupby("key").GAME_DATE.max()
        for k, back in backs.items():
            left = days[team[k]][days[team[k]] >= monday]
            if games != "fixed":
                left = left[left < monday + pd.Timedelta(weeks=1)]
            n[idx[k]] *= (left >= back).mean() if len(left) else 0
            if games != "fixed" and len(on := left[left >= back]):  # his first games back run short (B11, League._ramp)
                missed = ((days[team[k]] > seen[k]) & (days[team[k]] < on[0])).sum() if k in seen.index else 10 ** 9
                f = next(f for m, f in model.RAMP if missed <= m)
                n[idx[k]] = sum(f[j] if j < len(f) else 1 for j in range(len(on)))
        played_n = n * avail
        if games != "fixed":  # this week, players who played their team's last game (week 0: everyone) play their
            past = g[g.week < w]  # j-th game at fresh_plays() (League._week_p, M27): more of it than all season
            last, played = past.groupby("TEAM_ABBREVIATION").GAME_DATE.max(), set(zip(past.key, past.GAME_DATE))
            fresh = np.array([(k, last.get(team[k])) in played for k in keys]) if len(past) else np.ones(len(keys), bool)
            # the night after another of his team's games he sits more (M28): each team's j-th game this week
            b2 = {t: [i > 0 and (d[i] - d[i - 1]).days == 1 for i in range(len(d)) if monday <= d[i] < monday + pd.Timedelta(weeks=1)]
                  for t, d in ((t, pd.DatetimeIndex(d)) for t, d in days.items())}
            flag = lambda j: np.array([j <= len(f := b2.get(t, ())) and f[j - 1] for t in team])
            chain = sum(model.fresh_plays(avail, j, flag(j)) * np.clip(n - j + 1, 0, 1) for j in range(1, int(n.max()) + 1))
            played_n = np.where(fresh, chain, played_n)
        F = 1.0
        if games != "fixed" and (fac := model.opp_factors(g[g.week < w])):  # D1: his games at their NBA opponents'
            one, wk = np.ones(len(model.RAW)), g[g.week == w].drop_duplicates(["TEAM_ABBREVIATION", "GAME_ID"])  # factors
            f = {(t, d): fac.get(m[-3:], one) for t, d, m in zip(wk.TEAM_ABBREVIATION, wk.GAME_DATE, wk.MATCHUP)}
            mean = lambda t, ds: np.mean([f[t, d] for d in ds if (t, d) in f] or [one], 0)
            by = {t: mean(t, [d for u, d in f if u == t]) for t in set(wk.TEAM_ABBREVIATION)}
            F = np.array([by.get(t, one) for t in team])
            for k, back in backs.items():  # one out at Monday: the games from his return (League._gm: the games he's in)
                F[idx[k]] = mean(team[k], [d for (u, d) in f if u == team[k] and d >= back])
            # ponytail: his games weighed alike, not by his chance to play each (fresh_plays, RAMP) as League._gm is
        X = played_n[:, None] * line[model.RAW].to_numpy() * F
        yield (w, R @ X, R @ actual[w]) + ((([R @ (X * D) for D in disp(w, keys, line)]),) if disp else ())


def build(games="fixed"):
    """Every matchup of every week (all pairs in each league): expected totals for both sides and the real result."""
    pairs = [(l * TEAMS + a, l * TEAMS + b) for l in range(LEAGUES)
             for a, b in itertools.combinations(range(TEAMS), 2)]
    I, J = np.array(pairs).T
    E, Y = [], []
    for _, exp, act in team_weeks(games):
        if act.sum() == 0:
            continue
        E.append((exp[I], exp[J]))
        Y.append(outcome(act[I], act[J]))
    A = np.concatenate([e[0] for e in E]); B = np.concatenate([e[1] for e in E])
    return A, B, np.concatenate(Y)


def score(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return {"logloss": float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean()), "brier": float(((p - y) ** 2).mean())}


def calibration(p, y, bins=10):
    b = np.minimum((p * bins).astype(int), bins - 1)
    return [(f"{i * 100 // bins}-{(i + 1) * 100 // bins}%", int((b == i).sum()), round(float(y[b == i].mean()) * 100, 1))
            for i in range(bins) if (b == i).any()]


def report(A, B, Y, label):
    """Category and matchup scores. Matchups twice: categories independent (the app's average week: One Win's season
    numbers) and with M9's shared factor (model.WEEK_LOAD: This week, the real schedule)."""
    P = model.cat_probs(A, B, model.CATS)
    won = (Y.sum(-1) > len(model.CATS) / 2) + 0.5 * (Y.sum(-1) == len(model.CATS) / 2)
    print(f"\n== {label}: {len(A)} matchups ==")
    print("categories:", {k: round(v, 4) for k, v in score(P.ravel(), Y.ravel()).items()}, "(coin flip: logloss 0.6931, brier 0.25)")
    for c, i in zip(model.CATS, range(len(model.CATS))):
        print(f"  {c:5}", {k: round(v, 4) for k, v in score(P[:, i], Y[:, i]).items()})
    print("category calibration (predicted bin, n, actual win %):", calibration(P.ravel(), Y.ravel()))
    for name, load in (("independent", 0.0), (f"shared factor {model.WEEK_LOAD}", model.WEEK_LOAD)):
        match = model.match_prob(P, model.CATS, load)
        print(f"matchups, {name}:", {k: round(v, 4) for k, v in score(match, won).items()})
        print(f"matchup calibration, {name}:", calibration(match, won))


def use(season):
    """Point the module at another season (SEASON, PREV, PREV2: season_setup() and experts() read them)."""
    global SEASON, PREV, PREV2
    SEASON = season
    PREV, PREV2 = (f"{int(season[:4]) - n}-{int(season[2:4]) - n + 1:02d}" for n in (1, 2))


def corr(seasons=("2022-23", "2023-24", "2024-25", "2025-26"), grid=(0, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65)):
    """M9: do a week's categories move together, and does match_prob() with one shared factor (model.WEEK_LOAD) call
    matchups better? Each season's matchups (build(), both modes): the correlation of the categories' misses (each
    margin's actual minus expected over the model's sd, from A's side: TO's sign flipped, so a team with more games is
    + in counting stats and - in TO), and matchup log loss and calibration at each load (category odds don't move:
    the factor averages out of each one). Nov 5: with the real schedule every season gains at 0.35-0.65 (also with the
    load fitted on the other three); on an average week only 2024-25 does, so the app uses it for This week only."""
    rows = {}
    for season in seasons:
        use(season)
        for games in ("fixed", "schedule"):
            pairs = [(l * TEAMS + a, l * TEAMS + b) for l in range(LEAGUES) for a, b in itertools.combinations(range(TEAMS), 2)]
            I, J = np.array(pairs).T
            A, B, RA, RB = [], [], [], []
            for _, exp, act in team_weeks(games):
                if act.sum():
                    A.append(exp[I]); B.append(exp[J]); RA.append(act[I]); RB.append(act[J])
            A, B, RA, RB = map(np.concatenate, (A, B, RA, RB))
            P, Y = model.cat_probs(A, B, model.CATS), outcome(RA, RB)
            won = (Y.sum(-1) > len(model.CATS) / 2) + 0.5 * (Y.sum(-1) == len(model.CATS) / 2)
            Z = []  # each category's miss over the model's sd (as cat_probs() computes it)
            for c in model.CATS:
                if c in ("FG%", "FT%"):
                    m, a = model.RAW.index(c[:2] + "M"), model.RAW.index(c[:2] + "A")
                    na, nb = np.maximum(A[:, a], 1e-9), np.maximum(B[:, a], 1e-9)
                    pa, pb = A[:, m] / na, B[:, m] / nb
                    sd = np.sqrt(model.PCT_NOISE * (pa * (1 - pa) / na + pb * (1 - pb) / nb))
                    real = RA[:, m] / np.maximum(RA[:, a], 1e-9) - RB[:, m] / np.maximum(RB[:, a], 1e-9)
                    Z.append((real - (pa - pb)) / sd)
                else:
                    i, sg = model.RAW.index(c), -1 if c == "TOV" else 1
                    ta, tb = A[:, i], B[:, i]
                    sd = np.sqrt(model.DISPERSION.get(c, 1.0) * (ta + tb) + (model.SCHED_CV * ta) ** 2 + (model.SCHED_CV * tb) ** 2)
                    Z.append(sg * ((RA[:, i] - RB[:, i]) - (ta - tb)) / sd)
            Z = np.stack(Z, 1)
            C = np.corrcoef(Z[np.isfinite(Z).all(1)].T)
            k = [model.CATS.index(c) for c in model.COUNTING if c != "TOV"]
            ll = [score(model.match_prob(P, model.CATS, x), won)["logloss"] for x in grid]
            rows[season, games] = ll
            ev = np.linalg.eigvalsh(C)
            print(f"\n== {season}, games per week: {games} ({len(A)} matchups) ==")
            print(f"  misses' correlation: counting stats with each other {C[np.ix_(k, k)][np.triu_indices(len(k), 1)].mean():.2f} "
                  f"(PTS-REB {C[3, 4]:.2f}, PTS-AST {C[3, 5]:.2f}, PTS-3PM {C[3, 2]:.2f}, REB-BLK {C[4, 7]:.2f}), TO with them "
                  f"{C[8, k].mean():.2f}, FG% with PTS {C[0, 3]:.2f}, FT% with PTS {C[1, 3]:.2f}; one factor carries "
                  f"{ev[-1] / ev.sum():.0%} (the next {ev[-2] / ev.sum():.0%})")
            print(f"  categories logloss {score(P.ravel(), Y.ravel())['logloss']:.4f} (any load)")
            print("  matchup logloss by load: " + ", ".join(f"{x} {v:.4f}" for x, v in zip(grid, ll)))
            for x in (0.0, model.WEEK_LOAD):
                print(f"  matchup calibration, load {x}:", calibration(model.match_prob(P, model.CATS, x), won))
    for games in ("fixed", "schedule"):
        T = np.array([rows[s, games] for s in seasons])
        print(f"\n{games}: pooled logloss by load " + ", ".join(f"{x} {v:.4f}" for x, v in zip(grid, T.mean(0))))
        for i, s in enumerate(seasons):  # the load fitted on the other seasons, scored on this one
            b = int(np.delete(T, i, 0).mean(0).argmin())
            print(f"  {s}: fitted on the others {grid[b]} -> {T[i, b]:.4f}, at {model.WEEK_LOAD} "
                  f"{T[i, grid.index(model.WEEK_LOAD)]:.4f}, independent {T[i, 0]:.4f}")


VOL = model.COUNTING  # M32: the counting stats (FG% / FT%'s makes given attempts don't repeat: step 1)


def spreads(g):
    """Each player's game-to-game spread per counting stat over these box scores (the games he played, M32): games n,
    totals, the sum of squares about his own mean (res) and his total x (n - 1) / n (den), so res / den is his
    variance / mean; two seasons' add up (pooled(): each about its own season's mean)."""
    gp = g[g.MIN > 0].groupby("key")
    n, tot = gp.size(), gp[VOL].sum()
    return {"n": n, "tot": tot, "res": gp[VOL].var(ddof=1).mul(n - 1, axis=0).fillna(0), "den": tot.mul((n - 1) / n, axis=0)}


def pooled(a, b):
    return {k: a[k].add(b[k], fill_value=0) for k in a}


def own_spread(s, keys, x, K=None, curve=False):
    """(each player's variance / mean per counting stat, keys x VOL; the pool's, per stat): his own (s: spreads())
    shrunk by K games toward the pool's (K None: the pool's alone), or with curve toward the pool's line on a player's
    per-game average x (keys x VOL), a + b x, fitted on players with 10+ games weighted by volume, kept in 0.5-2x the pool's."""
    n, res, den = (s[k].reindex(keys).fillna(0).to_numpy() for k in ("n", "res", "den"))
    pool = s["res"].sum().to_numpy() / s["den"].sum().to_numpy()
    prior = np.broadcast_to(pool, den.shape)
    if curve:
        ok = (s["n"] >= 10).to_numpy()
        r, d, m = (s["res"] / s["den"]).to_numpy()[ok], s["den"].to_numpy()[ok], s["tot"].div(s["n"], axis=0).to_numpy()[ok]
        ab = np.array([np.linalg.lstsq(np.c_[np.ones(f.sum()), m[f, i]] * np.sqrt(d[f, i])[:, None],
                                       r[f, i] * np.sqrt(d[f, i]), rcond=None)[0] for i in range(len(VOL)) if (f := d[:, i] > 0).any()])
        prior = np.clip(ab[:, 0] + ab[:, 1] * x, 0.5 * pool, 2 * pool)
    if K is None:
        return prior, pool
    n = np.where(den > 0, n[:, None], 0)
    return (n * np.where(den > 0, res / np.where(den > 0, den, 1), 0) + K * prior) / (n + K), pool


def odds_v(A, B, VA, VB):
    """cat_probs() with each side's counting-stat variance from its own players (VA, VB: each player's variance / mean
    x his expected total, summed; DISPERSION x the total is today's) plus SCHED_CV's as now (M32)."""
    P = model.cat_probs(A, B, model.CATS)
    for j, c in enumerate(model.CATS):
        if c in VOL:
            i = model.RAW.index(c)
            var = VA[:, i] + VB[:, i] + (model.SCHED_CV * A[:, i]) ** 2 + (model.SCHED_CV * B[:, i]) ** 2
            P[:, j] = model.phi((B[:, i] - A[:, i] if c == "TOV" else A[:, i] - B[:, i]) / np.sqrt(var + 1e-12))
    return P


VOL_KS = (20, 80, 320)
VOL_RUNS = ([("today", None, False, "x")] + [(f"curve {f}", None, True, f) for f in "x+"]
            + [(f"{'curve' if c else 'pool'} K{k} {f}", k, c, f) for c in (False, True) for k in VOL_KS for f in "x+"])


def volatility(seasons=("2022-23", "2023-24", "2024-25", "2025-26")):
    """M32: does each player's own game-to-game variance / mean (by counting stat) repeat, and do This week's odds get
    better with it? Step 1, each season: a player's ratio from weeks 0-7 against weeks 8-15, and from last season's games
    against this season's: correlation (15+ games both), and the squared error (weighted by volume, his share of a
    team's variance) of the pool's ratio, a line on his average (curve), and his own shrunk by K games toward either.
    Step 2, the weekly matchups on the real schedule (build("schedule")): each side's variance = sum over its players of
    his ratio (last season's games and this one's before Monday, shrunk) x his expected total, either scaling
    DISPERSION (x: DISPERSION x his / the pool's) or adding to it (+: DISPERSION + his - the pool's); `today` is
    DISPERSION x the total, exactly; each also with the week's variance over all teams kept at today's ("="), so only
    which team has more moves (rostered players run steadier than the pool, so the plain runs shrink every team's).
    Each run's category and matchup log loss by season, then each season scored with the run (and with each category's
    run) that fits the other three best (held out). Nov 26: no run gains 0.0002 anywhere; not shipped (docs/MODEL.md 1)."""
    st1 = {}
    for season in seasons:
        use(season)
        g, prev = logs(season), model.gamelogs(PREV)
        for src, (a, b) in {"within": (g[g.week <= 7], g[(g.week >= 8) & (g.week <= 15)]), "across": (prev, g)}.items():
            s1, s2 = spreads(a), spreads(b)
            keys = s2["n"].index[s2["n"] >= 5]
            y, w = (s2["res"] / s2["den"]).reindex(keys).to_numpy(), s2["den"].reindex(keys).to_numpy()
            x = s1["tot"].div(s1["n"], axis=0).reindex(keys).fillna(0).to_numpy()
            n1 = s1["n"].reindex(keys).fillna(0).to_numpy()
            both = (n1 >= 15) & (s2["n"].reindex(keys).to_numpy() >= 15)
            r1 = (s1["res"] / s1["den"]).reindex(keys).to_numpy()
            for i, c in enumerate(VOL):
                ok = np.isfinite(y[:, i]) & (w[:, i] > 0)
                f = both & np.isfinite(r1[:, i]) & np.isfinite(y[:, i])
                err = lambda p: (w[ok, i] * (p[ok, i] - y[ok, i]) ** 2).sum() / w[ok, i].sum()
                e = {"pool": err(own_spread(s1, keys, x)[0]), "curve": err(own_spread(s1, keys, x, curve=True)[0])}
                e.update({f"{'C' if cv else 'P'}{k}": err(own_spread(s1, keys, x, k, cv)[0]) for cv in (False, True) for k in VOL_KS})
                st1.setdefault((src, c), []).append((np.corrcoef(r1[f, i], y[f, i])[0, 1], e))
    print("\n== M32 step 1: does a player's variance / mean repeat? (squared error vs the pool's, %, mean of 4 seasons) ==")
    for (src, c), rows in st1.items():
        e = {k: np.mean([r[1][k] for r in rows]) for k in rows[0][1]}
        best = min(e, key=e.get)
        print(f"  {src:6} {c:4} corr {np.mean([r[0] for r in rows]):+.2f} ({' '.join(f'{r[0]:+.2f}' for r in rows)}); "
              + " ".join(f"{k} {100 * (v / e['pool'] - 1):+.1f}" for k, v in e.items() if k != "pool") + f"; best {best}")

    T, names = {}, [r[0] for r in VOL_RUNS] + [r[0] + " =" for r in VOL_RUNS[1:]]
    for season in seasons:
        use(season)
        g, prev = logs(season), spreads(model.gamelogs(PREV))

        def disp(w, keys, line):
            s, x = pooled(prev, spreads(g[g.week < w])), line[VOL].to_numpy()
            out, base, at = [], np.array([model.DISPERSION.get(c, 1.0) for c in VOL]), [model.RAW.index(c) for c in VOL]
            for _, k, cv, form in VOL_RUNS:
                own, pool = own_spread(s, keys, x, k, cv)
                D = np.zeros((len(keys), len(model.RAW)))
                D[:, at] = base * own / pool if form == "x" else base + own - pool
                out.append(D)
            out[0][:, at] = base  # today, exactly
            return out

        pairs = [(l * TEAMS + a, l * TEAMS + b) for l in range(LEAGUES) for a, b in itertools.combinations(range(TEAMS), 2)]
        I, J = np.array(pairs).T
        A, B, Y, VA, VB, share = [], [], [], [], [], []
        for _, exp, act, V in team_weeks("schedule", disp=disp):
            if act.sum():  # "=": the same, with each stat's variance summed over the week's teams kept at today's
                V = V + [v * (V[0].sum(0) / np.maximum(v.sum(0), 1e-12)) for v in V[1:]]
                A.append(exp[I]); B.append(exp[J]); Y.append(outcome(act[I], act[J]))
                VA.append(np.stack([v[I] for v in V])); VB.append(np.stack([v[J] for v in V]))
                share.append(np.stack([v / np.maximum(V[0], 1e-12) for v in V]))
        A, B, Y, VA, VB = np.concatenate(A), np.concatenate(B), np.concatenate(Y), np.concatenate(VA, 1), np.concatenate(VB, 1)
        share = np.concatenate(share, 1)[..., [model.RAW.index(c) for c in VOL]]
        won = (Y.sum(-1) > len(model.CATS) / 2) + 0.5 * (Y.sum(-1) == len(model.CATS) / 2)
        assert np.abs(odds_v(A, B, VA[0], VB[0]) - model.cat_probs(A, B, model.CATS)).max() < 1e-9  # today is today
        print(f"\n== {season}, real schedule: {len(A)} matchups; log loss categories / matchups (shared factor) vs today ==")
        for r, name in enumerate(names):
            P = odds_v(A, B, VA[r], VB[r])
            T[season, name] = (score(P.ravel(), Y.ravel())["logloss"], score(model.match_prob(P, model.CATS, model.WEEK_LOAD), won)["logloss"],
                               [score(P[:, j], Y[:, j])["logloss"] for j in range(len(model.CATS))])
            c0, m0, _ = T[season, "today"]
            print(f"  {name:16} {T[season, name][0]:.4f} ({T[season, name][0] - c0:+.5f}) / {T[season, name][1]:.4f} ({T[season, name][1] - m0:+.5f})"
                  + ("" if r else f"   [teams' game-level variance vs today's, {names[5]}: mean / sd "
                     + " ".join(f"{c} {share[5, :, i].mean():.2f}/{share[5, :, i].std():.2f}" for i, c in enumerate(VOL)) + "]"))
        T[season, "data"] = (A, B, Y, VA, VB, won)
    print("\n== pooled over seasons: log loss gap vs today, categories / matchups (seasons better of 4); by category ==")
    for n in names[1:]:
        dc, dm = ([T[s, n][i] - T[s, "today"][i] for s in seasons] for i in (0, 1))
        print(f"  {n:16} {np.mean(dc):+.5f} / {np.mean(dm):+.5f} ({sum(x < 0 for x in dc)} / {sum(x < 0 for x in dm)});  "
              + " ".join(f"{c} {np.mean([T[s, n][2][j] - T[s, 'today'][2][j] for s in seasons]):+.5f}"
                         for j, c in enumerate(model.CATS) if c in VOL))
    print("\n== held out: each season scored with what fits the other three best ==")
    for s in seasons:
        others, (A, B, Y, VA, VB, won) = [o for o in seasons if o != s], T[s, "data"]
        c0, m0, _ = T[s, "today"]
        pick = min(names, key=lambda n: np.mean([T[o, n][1] for o in others]))  # one run, on matchup log loss
        c1, m1, _ = T[s, pick]
        P = odds_v(A, B, VA[names.index(pick)], VB[names.index(pick)])
        print(f"  {s}: one run ({pick}): categories {c0:.4f} -> {c1:.4f} ({c1 - c0:+.5f}), matchups {m0:.4f} -> {m1:.4f} ({m1 - m0:+.5f})")
        print("    category calibration:", calibration(P.ravel(), Y.ravel()))
        print("    matchup calibration:", calibration(model.match_prob(P, model.CATS, model.WEEK_LOAD), won))
        P, picks = odds_v(A, B, VA[0], VB[0]), []  # each category its own run, on that category's log loss
        for j, c in enumerate(model.CATS):
            if c in VOL:
                n = min(names, key=lambda n: np.mean([T[o, n][2][j] for o in others]))
                P[:, j] = odds_v(A, B, VA[names.index(n)], VB[names.index(n)])[:, j]
                picks.append(f"{c} {n}")
        c2, m2 = score(P.ravel(), Y.ravel())["logloss"], score(model.match_prob(P, model.CATS, model.WEEK_LOAD), won)["logloss"]
        print(f"    by category ({', '.join(picks)}): categories {c2:.4f} ({c2 - c0:+.5f}), matchups {m2:.4f} ({m2 - m0:+.5f})")

def replay(weights=(0, 0.25, 0.5, 0.6, 0.75, 1)):
    """Each Monday's rest-of-season line (ros() on prior() at each expert weight; 0 = the baseline alone) vs what
    players did after: mean absolute miss per stat over that stat's average, so stats count equally, for players with
    10+ games left. Fitted PROJ_W on 2025-26."""
    g, base = logs(SEASON), model.baseline(model.fetch(PREV), model.fetch(PREV2))
    proj = experts(g, base)
    print(f"\n== {SEASON}: rest-of-season error by expert weight ==")
    for x in weights:
        pre, err = model.prior(base, proj, x), []
        for w in range(int(g.week.max()) - 3):
            left = per_game(g[g.week >= w]).query("GP >= 10")
            line = model.ros(pre, model.recent(g[g.week < w], monday(g, w))).reindex(left.index)[model.RAW].fillna(0)
            err.append(float(((line[model.RAW] - left[model.RAW]).abs() / left[model.RAW].mean()).mean(axis=1).mean()))
        print(f"  weight {x:<5} week 0 {err[0]:.4f}   weeks 1-6 {np.mean(err[1:7]):.4f}   season {np.mean(err):.4f}")


def recency(seasons=("2022-23", "2023-24", "2024-25", "2025-26"),
            grid=((6, None), (3, None), (6, 45), (2, 45), (3, 30), (3, 45), (3, 60), (4, 45), (5, 45))):
    """replay() from week 1 at each minutes shrink (k_min) and recency half-life (days; None: every game alike), each
    season on its own ESPN preseason projection: error vs the old line (k_min 6, every game alike), weeks 1-6 and
    season. Fitted MIN_SHRINK 3 and RECENT 45 on all four (Oct 30). Rerun Nov 4 (after M26, A2): 4-6 now edge 3 here
    (season -0.04 to -0.32% at 4), but the weekly matchup backtest (python backtest.py [season]) is worse at 4 and 6 in
    three of four seasons, so both stay."""
    for season in seasons:
        prev, prev2 = (f"{int(season[:4]) - n}-{int(season[2:4]) - n + 1:02d}" for n in (1, 2))
        g, base = logs(season), model.baseline(model.fetch(prev), model.fetch(prev2))
        pre, err = model.prior(base, model.experts({}, model.espn(season), base, base.index.union(g.key.unique()))), {x: [] for x in grid}
        for w in range(1, int(g.week.max()) - 3):
            past, left = g[g.week < w], per_game(g[g.week >= w]).query("GP >= 10")
            for km, hl in grid:
                line = model.ros(pre, model.recent(past, monday(g, w), hl), k_min=km).reindex(left.index)[model.RAW].fillna(0)
                err[km, hl].append(float(((line - left[model.RAW]).abs() / left[model.RAW].mean()).mean(axis=1).mean()))
        e0 = np.array(err[grid[0]])
        print(f"\n== {season}: rest-of-season error by minutes shrink and half-life, vs k_min 6 with every game alike ==")
        for (km, hl), e in err.items():
            e = np.array(e)
            print(f"  k_min {km}, half-life {hl or '-':<3} weeks 1-6 {e[:6].mean():.4f} ({100 * (e[:6].mean() / e0[:6].mean() - 1):+.1f}%)"
                  f"   season {e.mean():.4f} ({100 * (e.mean() / e0.mean() - 1):+.1f}%)")


def bench(seasons=("2022-23", "2023-24", "2024-25", "2025-26"), grid=(None, 6, 8, 10, 12, 15, 18)):
    """M26: replay()'s rest-of-season error by model.BENCH_MIN (None: the fringe line's ~26 minutes, as shipped) for
    players no expert projects (each season's ESPN preseason projection), from week 0 to 4 weeks from the end: everyone
    with 10+ games left, and those players (their minutes bias too), week 0, weeks 1-6 and the season. Also how many
    minutes a game they projected and played, by their minutes this season so far."""
    old = model.BENCH_MIN
    for season in seasons:
        prev, prev2 = (f"{int(season[:4]) - n}-{int(season[2:4]) - n + 1:02d}" for n in (1, 2))
        g, base = logs(season), model.baseline(model.fetch(prev), model.fetch(prev2))
        ex = model.experts({}, model.espn(season), base, base.index.union(g.key.unique()))
        err = {x: {"all": [], "none": [], "bias": [], "n": []} for x in grid}
        for x in grid:
            model.BENCH_MIN = x
            pre = model.prior(base, ex)
            for w in range(int(g.week.max()) - 3):
                left = per_game(g[g.week >= w]).query("GP >= 10")
                line = model.ros(pre, model.recent(g[g.week < w], monday(g, w))).reindex(left.index)
                line[["MIN"] + model.RAW] = line[["MIN"] + model.RAW].fillna(0)
                e = ((line[model.RAW] - left[model.RAW]).abs() / left[model.RAW].mean()).mean(axis=1)
                no = ~left.index.isin(ex.index)
                err[x]["all"].append(float(e.mean())); err[x]["none"].append(float(e[no].mean()))
                err[x]["bias"].append(float((line.MIN - left.MIN)[no].mean())); err[x]["n"].append(int(no.sum()))
        print(f"\n== {season}: rest-of-season error by bench minutes for players no expert projects (M26) ==")
        e0 = {k: np.array(v) for k, v in err[grid[0]].items()}
        for x in grid:
            e = {k: np.array(v) for k, v in err[x].items()}
            print(f"  BENCH_MIN {str(x):5} everyone wk0 {e['all'][0]:.4f} wks1-6 {e['all'][1:7].mean():.4f} season "
                  f"{e['all'].mean():.4f} ({100 * (e['all'].mean() / e0['all'].mean() - 1):+.2f}%)   unprojected "
                  f"(n {e['n'].mean():.0f}) wk0 {e['none'][0]:.4f} wks1-6 {e['none'][1:7].mean():.4f} season "
                  f"{e['none'].mean():.4f} ({100 * (e['none'].mean() / e0['none'].mean() - 1):+.2f}%), minutes bias "
                  f"wks1-6 {e['bias'][1:7].mean():+.2f} season {e['bias'].mean():+.2f}")
    model.BENCH_MIN = old



def rookies(seasons=("2022-23", "2023-24", "2024-25", "2025-26"),
            grid=((None, None), (0.75, 10), (0.7, 10), (0.8, 10), (0.75, 8), (0.75, 12), (0.75, 15), (0.75, None),
                  (None, 10), (1.0, None))):
    """Audit #3: replay()'s rest-of-season error by model.ROOKIE_W (a rookie's expert weight in prior(); None: PROJ_W)
    and model.ROOKIE_K (games of his minutes his production per minute leans on in ros(); None: SHRINK), each season
    on its own ESPN preseason projection, players with 10+ games left from week 0 to 4 weeks from the end: everyone,
    rookies an expert projects (no baseline) and rookies none does, week 0, weeks 1-6 and the season, against both off.
    Fitted ROOKIE_W 0.75, ROOKIE_K 10 (Nov 4)."""
    old = model.ROOKIE_W, model.ROOKIE_K
    for season in seasons:
        prev, prev2 = (f"{int(season[:4]) - n}-{int(season[2:4]) - n + 1:02d}" for n in (1, 2))
        g, base = logs(season), model.baseline(model.fetch(prev), model.fetch(prev2))
        ex = model.experts({}, model.espn(season), base, base.index.union(g.key.unique()))
        err = {x: {"all": [], "pro": [], "none": [], "n": []} for x in grid}
        for x in grid:
            model.ROOKIE_W, model.ROOKIE_K = x
            pre = model.prior(base, ex)
            for w in range(int(g.week.max()) - 3):
                left = per_game(g[g.week >= w]).query("GP >= 10")
                line = model.ros(pre, model.recent(g[g.week < w], monday(g, w))).reindex(left.index)[model.RAW].fillna(0)
                e = ((line - left[model.RAW]).abs() / left[model.RAW].mean()).mean(axis=1)
                new = ~left.index.isin(base.index)
                err[x]["all"].append(float(e.mean())); err[x]["n"].append(int((new & left.index.isin(ex.index)).sum()))
                err[x]["pro"].append(float(e[new & left.index.isin(ex.index)].mean()))
                err[x]["none"].append(float(e[new & ~left.index.isin(ex.index)].mean()))
        e0 = {k: np.array(v) for k, v in err[grid[0]].items()}
        pct = lambda a, b: f"{100 * (a / b - 1):+.1f}%"
        print(f"\n== {season}: rest-of-season error by a rookie's expert weight and rate shrink (projected rookies: "
              f"n {e0['n'].mean():.0f} a Monday) ==")
        for x in grid:
            e = {k: np.array(v) for k, v in err[x].items()}
            print(f"  ROOKIE_W {str(x[0]):4} ROOKIE_K {str(x[1]):4} everyone wk0 {e['all'][0]:.4f} wks1-6 {e['all'][1:7].mean():.4f}"
                  f" season {e['all'].mean():.4f} ({100 * (e['all'].mean() / e0['all'].mean() - 1):+.2f}%) | projected rookies"
                  f" wk0 {pct(e['pro'][0], e0['pro'][0])} wks1-6 {pct(e['pro'][1:7].mean(), e0['pro'][1:7].mean())}"
                  f" season {pct(e['pro'].mean(), e0['pro'].mean())} | unprojected rookies wks1-6 "
                  f"{pct(np.nanmean(e['none'][1:7]), np.nanmean(e0['none'][1:7]))} season {pct(np.nanmean(e['none']), np.nanmean(e0['none']))}")
    model.ROOKIE_W, model.ROOKIE_K = old


def yahoo_lines(top=1.0):
    """Audit #2: the snapshots' Yahoo lines move in-season (Acuff 17.3 -> 23.3 points, Oct 27 -> Nov 3) and PROJ_W was
    fitted on frozen preseason lines, so is the live line counting this season twice? No past season's in-season Yahoo
    lines exist, so this season's own: from each snapshot in the folder (games before it, ESPN's copy of that day),
    each player's rest-of-season line with that snapshot's Yahoo line vs the one from the first snapshot that lists him,
    against his games after it (2+), for everyone and for players whose Yahoo line moved `top`+ points. Nov 4: the live
    line was better (moved players 0.530 vs 0.551, 39 of 54 player-weeks), so it stays. Rerun as snapshots pile up."""
    import glob, json, yahoo
    g, base = model.gamelogs(model.CUR), model.baseline(model.fetch(model.LAST), model.fetch(model.OLDER))
    keys, first, out = base.index.union(g.key.unique()), {}, {"day": [], "first": []}
    for f in map(str, model.snapshots()):
        s = yahoo.parse_text(open(f, encoding="utf-8").read())
        if not s.get("pulled"):
            continue
        for n, x in s["projections"].items():
            first.setdefault(n, x)
        d = pd.Timestamp(s["pulled"][:10]) + pd.Timedelta(days=1 if s["pulled"][11:13] >= "17" else 0)  # evening: games in
        past, left = g[g.GAME_DATE < d], per_game(g[g.GAME_DATE >= d]).query("GP >= 2")
        if not len(left):
            continue
        ep = sorted(p for p in glob.glob(str(model.DATA / "projections_20??-??-??.json")) if p[-15:-5] <= str(d.date()))
        esp = json.load(open(ep[-1] if ep else model.DATA / f"projections_{model.CUR}.json", encoding="utf-8"))
        cur, err, ex = per_game(past), {}, {}
        for kind, yl in (("day", s["projections"]), ("first", {n: first[n] for n in s["projections"]})):
            ex[kind] = model.experts(yl, esp, base, keys, cur)
            line = model.ros(model.prior(base, ex[kind]), model.recent(past, d)).reindex(left.index)[model.RAW].fillna(0)
            err[kind] = ((line - left[model.RAW]).abs() / left[model.RAW].mean()).mean(axis=1)
        yd, yf = (ex[k][ex[k].src == "Yahoo"].PTS for k in ("day", "first"))
        both = yd.index.intersection(yf.index).intersection(left.index)
        moved = both[(yd[both] - yf[both]).abs() >= top]
        for k in out:
            out[k].append(err[k].reindex(moved))
        print(f"  {s['pulled'][:10]}: everyone {err['day'].mean():.4f} with its Yahoo lines, {err['first'].mean():.4f} with the "
              f"first; Yahoo line moved {top}+ pts (n {len(moved)}): {err['day'].reindex(moved).mean():.4f} vs "
              f"{err['first'].reindex(moved).mean():.4f}")
    day, fst = pd.concat(out["day"]), pd.concat(out["first"])
    print(f"moved, pooled ({len(day)} player-weeks): live {day.mean():.4f}, first {fst.mean():.4f}; first better in {int((fst < day).sum())}")

def expert_ab(ages=(0, 7, 14)):
    """B22 (Nov 25): Yahoo's line or ESPN's as the expert, head to head (never measured before: experts() took Yahoo
    wherever it had a player). From each text snapshot (games before it, ESPN's copy of that day), each player's
    rest-of-season line with experts() on that snapshot's Yahoo lines, on Yahoo's lines from the snapshot `age` days
    older (the API has no projections, so the app's Yahoo line ages from the last text snapshot), or on ESPN's alone,
    against his games after it (2+): the same error as yahoo_lines(). Pooled per player-week, for players both
    project, and for those out (O / IL slot) on that snapshot."""
    import glob, json, yahoo
    g, base = model.gamelogs(model.CUR), model.baseline(model.fetch(model.LAST), model.fetch(model.OLDER))
    keys, snaps, rows = base.index.union(g.key.unique()), [], []
    for f in map(str, model.snapshots()):
        if f.endswith(".txt") and (s := yahoo.parse_text(open(f, encoding="utf-8").read())).get("pulled"):
            snaps.append((pd.Timestamp(s["pulled"][:10]) + pd.Timedelta(days=1 if s["pulled"][11:13] >= "17" else 0), s))
    for d, s in snaps:
        past, left = g[g.GAME_DATE < d], per_game(g[g.GAME_DATE >= d]).query("GP >= 2")
        if not len(left):
            continue
        ep = sorted(p for p in glob.glob(str(model.DATA / "projections_20??-??-??.json")) if p[-15:-5] <= str(d.date()))
        esp = json.load(open(ep[-1] if ep else model.DATA / f"projections_{model.CUR}.json", encoding="utf-8"))
        cur, err = per_game(past), {}
        out = {model.match(p["name"], keys) or model.norm(p["name"]) for ps in s["teams"].values() for p in ps
               if p.get("slot") in ("IL", "IL+") or p.get("status") == "O"}
        lines = {"espn": {}, **{f"yahoo {a}d": next((x["projections"] for t, x in reversed(snaps) if t <= d - pd.Timedelta(days=a)), None)
                                for a in ages}}
        has = {model.match(n, keys) or model.norm(n) for n in esp}  # ESPN first, Yahoo only where ESPN has none
        lines |= {f"espn+{k}": {n: x for n, x in v.items() if (model.match(n, keys) or model.norm(n)) not in has}
                  for k, v in list(lines.items()) if k != "espn" and v is not None}
        for kind, yl in lines.items():
            if yl is None:
                continue
            ex = model.experts(yl, esp, base, keys, cur)
            line = model.ros(model.prior(base, ex), model.recent(past, d)).reindex(left.index)[model.RAW].fillna(0)
            err[kind] = ((line - left[model.RAW]).abs() / left[model.RAW].mean()).mean(axis=1)
        both = left.index.intersection(model.experts(s["projections"], {}, base, keys, cur).index).intersection(
            model.experts({}, esp, base, keys, cur).index)
        rows.append(pd.DataFrame({**err, "both": left.index.isin(both), "out": left.index.isin(out), "day": d}, index=left.index))
        print(f"  {d.date()}: " + ", ".join(f"{k} {v.mean():.4f}" for k, v in err.items()), flush=True)
    r = pd.concat(rows, ignore_index=True)
    cols = [c for c in r if c.startswith(("espn", "yahoo"))]
    print("error minus ESPN's on the same player-weeks (below 0: better than ESPN), +- 2 standard errors by snapshot day:")
    for name, m in (("everyone", r.index == r.index), ("both project him", r.both), ("out on the snapshot", r.out & r.both)):
        x = r[m]
        for c in cols[1:]:
            dd = (x[c] - x.espn).dropna()
            by = dd.groupby(x.loc[dd.index, "day"]).mean()  # a day's players share its games: one point per day
            print(f"  {name}, {c}: {dd.mean():+.4f} +- {2 * by.std() / max(len(by), 1) ** 0.5:.4f} (n {len(dd)}, {len(by)} days, "
                  f"better than ESPN in {int((dd < 0).sum())})")


def trend(seasons=("2022-23", "2023-24", "2024-25", "2025-26")):
    """M8: how far a FORM_DAYS window's value runs from rest of season by the games it holds. Each Monday from week 3 to
    4 weeks from the end, the TEAMS x ROSTER best on that Monday's rest-of-season line (ros() on prior(), as League)
    with FORM_GP+ games in the last FORM_DAYS: gap = form value - rest-of-season value (zscores() against the same pool,
    as League.zform), and the next FORM_DAYS' gap. By games in the window: the gap's spread (sd, and its fit
    sd^2 = a + b / games), the share past TREND, and how much of the gap the next window keeps (slope)."""
    rows = []
    for season in seasons:
        prev, prev2 = (f"{int(season[:4]) - n}-{int(season[2:4]) - n + 1:02d}" for n in (1, 2))
        g, base = logs(season), model.baseline(model.fetch(prev), model.fetch(prev2))
        pre = model.prior(base, model.experts({}, model.espn(season), base, base.index.union(g.key.unique())))
        cols, n = ["MIN"] + model.RAW, TEAMS * ROSTER
        for w in range(3, int(g.week.max()) - 3):
            mon = monday(g, w)
            line = model.ros(pre, model.recent(g[g.GAME_DATE < mon], mon)).dropna(subset=["MIN"])
            zr = model.zscores(line, n).sum(axis=1)
            top = zr.nlargest(n).index
            win = lambda a, b: g[(g.GAME_DATE >= a) & (g.GAME_DATE < b)]
            now = win(mon - pd.Timedelta(days=model.FORM_DAYS), mon)
            nxt = win(mon, mon + pd.Timedelta(days=model.FORM_DAYS))
            f, f2 = (x.groupby("key")[cols].mean().assign(GP=x.groupby("key").size()) for x in (now, nxt))
            f, f2 = f[f.GP >= model.FORM_GP], f2[f2.GP >= model.FORM_GP]
            gap = (model.zscores(f, n, line).sum(axis=1) - zr).reindex(top).dropna()
            gap2 = (model.zscores(f2, n, line).sum(axis=1) - zr).reindex(gap.index)
            rows.append(pd.DataFrame({"season": season, "week": w, "gp": f.GP.reindex(gap.index), "gap": gap, "next": gap2}))
    d = pd.concat(rows)
    d["gp"] = d.gp.clip(upper=8)
    def tab(x):
        nx = x.dropna(subset=["next"])
        return pd.Series({"n": len(x), "sd": x.gap.std(), "past TREND": (x.gap.abs() >= model.TREND).mean(),
                          "keeps": np.polyfit(nx.gap, nx.next, 1)[0] if len(nx) > 2 else np.nan})
    t = d.groupby("gp").apply(tab)
    a, b = np.linalg.lstsq(np.c_[np.ones(len(t)), 1 / t.index.to_numpy(float)], t.sd.to_numpy() ** 2, rcond=None)[0]
    t["fit sd"] = np.sqrt(a + b / t.index.to_numpy(float))
    print(f"\n== form gap by games in the last {model.FORM_DAYS} days, {', '.join(seasons)} (8 = 8+) ==")
    print(t.round(3).to_string())
    print(f"sd^2 = {a:.2f} + {b:.2f} / games; by season (sd at 3 / 5 / 7 games):")
    for s_, x in d.groupby("season"):
        print(" ", s_, [round(float(x[x.gp == k].gap.std()), 2) for k in (3, 5, 7)])
    return d


def mondays():
    """What the model knew each Monday from week 1 on: this season so far (past, cur), the rest-of-season line, each
    player's team, the regulars, who was out (sat his team's last game, until his next one: exact return dates, which
    ESPN's feed only estimates) and next week's box scores."""
    g, base = logs(SEASON), model.baseline(model.fetch(PREV), model.fetch(PREV2))
    ex, T = experts(g, base), "TEAM_ABBREVIATION"
    pre = model.prior(base, ex)
    first = g.sort_values("GAME_DATE").groupby("key")[T].first()
    for w in range(1, int(g.week.max()) + 1):
        past, nxt = g[g.week < w], g[g.week == w]
        cur = model.recent(past, monday(g, w))
        line = model.ros(pre, cur)
        team = past.sort_values("GAME_DATE").groupby("key")[T].last().combine_first(first)
        regs, out = line.index[line.MIN >= model.REGULAR], sat(g, line, team, w, 10)
        yield {"pre": pre, "past": past, "cur": cur, "line": line, "team": team, "regs": regs, "out": out, "nxt": nxt,
               "rest": g[g.week >= w], "expert": ex.index, "rookies": ex.index.difference(base.index), "monday": monday(g, w)}


def lifted(m, deboost=True):
    """Week m's per-game lines with teammates' injuries (League does the same): this season net of the lifts players
    had (model.had()), plus each team's out regulars' lifts (model.lifts(), everyone out at once sitting together, in
    stretches between their returns: model.stretches(); less what the preseason projection counts: model.priced_in())
    over a player's games in each stretch."""
    regs = m["line"].index[m["line"].MIN >= model.REGULAR]  # model.REGULAR as it is now (minor() moves it)
    m = {**m, "regs": regs, "out": {k: r for k, r in m["out"].items() if k in regs}}
    pool = m["line"][m["line"].index.isin(m["cur"].index) | m["line"].index.isin(m["regs"])]
    line = m["line"]
    adj = model.onoff(m["past"], m["team"], pool, m["regs"], m["monday"]) if model.ONOFF_K else None
    if deboost:
        h = model.had(m["past"], m["team"], pool, m["regs"], m["monday"], adj).reindex(m["cur"].index).dropna()
        line = model.ros(m["pre"], model.net(m["cur"], h))
    spans = model.stretches(m["out"], m["team"], m["nxt"].GAME_DATE.min())
    lift = model.priced_in(model.lifts(pool, m["team"], [s for _, _, s in spans], adj), m["cur"].index, m["cur"].GP,
                           m["expert"], m["rookies"])
    games = m["nxt"][["key", "GAME_DATE"]].merge(lift.index.to_frame(index=False), on="key")
    games["on"] = [spans[s][0] <= d < spans[s][1] for s, d in zip(games["set"], games.GAME_DATE)]
    share = games.groupby(["key", "by", "set"]).on.mean()
    boost = lift.loc[share.index].mul(share, axis=0).groupby(level="key").sum()
    return line, boost[boost.MIN > 0]


def season_parts(pre, past, monday_, line, team, out, expert, rookies, dates):
    """What the season line (League.p) needs that Monday besides the knobs: this season so far (recent()), the lift
    each player had (had(), as lifted()), and the known lifts over the rest of the season (ahead: each out regular's
    lifts in stretches between returns, times the share of his team's games left in each, as League._boost("9999")).
    line: the fast un-netted line (regulars, takers); out: {player: the day he plays again}; dates: {team: its game
    dates from Monday}. -> (cur, had, ahead)"""
    cur = model.recent(past, monday_)
    regs = line.index[line.MIN >= model.REGULAR]
    pool = line[line.index.isin(cur.index) | line.index.isin(regs)]
    adj = model.onoff(past, team, pool, regs, monday_) if model.ONOFF_K else None
    h = model.had(past, team, pool, regs, monday_, adj).reindex(cur.index).dropna()
    spans = model.stretches({k: r for k, r in out.items() if k in regs}, team, monday_)
    lift = model.priced_in(model.lifts(pool, team, [s for _, _, s in spans], adj), cur.index, cur.GP, expert, rookies)
    none = np.array([], "datetime64[ns]")
    share = [float(((d >= np.datetime64(spans[s][0])) & (d < np.datetime64(spans[s][1]))).mean()) if len(d := dates.get(team.get(k), none)) else 0.0
             for k, _, s in lift.index]
    return cur, h, lift.mul(share, axis=0).groupby(level="key").sum()


def season_line(pre, cur, h, ahead):
    """League.p (A6/A7): ros() at MIN_SHRINK_SEASON on this season less NET_SEASON of had(), plus ahead."""
    line = model.ros(pre, model.net(cur, h, model.NET_SEASON), k_min=model.MIN_SHRINK_SEASON)
    line.loc[ahead.index, ahead.columns] += ahead
    return line


def season(seasons=("2022-23", "2023-24", "2024-25", "2025-26"),
           grid=((3, 1.0), (3, 0.0), (6, 1.0), (6, 0.0), (4, 0.5), (5, 0.35), (5, 0.5), (6, 0.35), (6, 0.5), (8, 0.5))):
    """A6/A7: the season line's rest-of-season error (replay()'s, players with 10+ games left, Mondays from week 1) by
    minutes shrink (MIN_SHRINK_SEASON) and share of had() netted out (NET_SEASON), known lifts on (exact returns, as
    lifted()), against the old season line (MIN_SHRINK 3, all of had(): the grid's first). Nov 7: 0.35-0.5 netted
    with 5-7 games of minutes wins all four seasons; none lost 2023-24 (+0.68% at 6)."""
    T = "TEAM_ABBREVIATION"
    for s in seasons:
        use(s)
        last, err = int(logs(s).week.max()) - 4, {x: [] for x in grid}
        for w, m in enumerate(mondays(), 1):
            if w > last:
                break
            left = per_game(m["rest"]).query("GP >= 10")
            dates = m["rest"].drop_duplicates([T, "GAME_DATE"]).groupby(T).GAME_DATE.apply(lambda d: np.sort(d.to_numpy())).to_dict()
            parts = season_parts(m["pre"], m["past"], m["monday"], m["line"], m["team"], m["out"], m["expert"],
                                 m["rookies"], dates)
            for km, sh in grid:
                old = knobs(MIN_SHRINK_SEASON=km, NET_SEASON=sh)
                line = season_line(m["pre"], *parts).reindex(left.index)[model.RAW].fillna(0)
                knobs(**old)
                err[km, sh].append(float(((line - left[model.RAW]).abs() / left[model.RAW].mean()).mean(axis=1).mean()))
        e0 = np.array(err[grid[0]])
        print(f"\n== {s}: the season line's rest-of-season error by minutes shrink and share of had() netted, vs "
              f"{grid[0]} ==")
        for (km, sh), e in err.items():
            e = np.array(e)
            print(f"  MIN_SHRINK_SEASON {km}, NET_SEASON {sh:<4} weeks 1-6 {e[:6].mean():.4f} "
                  f"({100 * (e[:6].mean() / e0[:6].mean() - 1):+.2f}%)   season {e.mean():.4f} ({100 * (e.mean() / e0.mean() - 1):+.2f}%)")


def teammates(grid=((model.SHARE, model.USAGE),), ks=(model.ONOFF_K,)):
    """Next week's per-game lines without teammates' injuries (off), with them (on: model.lifts net of model.had) and
    with lifts but no had() correction (fwd), vs what players did that week, as in replay(), plus the minutes bias
    (actual - line). Scored on players who played every one of their team's games that week: one who missed some (hurt
    mid-game, back on a minutes limit, in and out of the rotation) averaged 3.6 minutes under his line in the games he
    did play, which availability covers, not the line (2025-26: -1.1 min over everyone, +0.5 over full weeks). 20+:
    projected 20+ minutes, where playing every game is about health rather than teammates. All weeks: the partial ones
    too. Fitted SHARE and USAGE on 2025-26; ks: each ONOFF_K (0: the rule alone, no team's own split; fitted on
    2025-26 and 2024-25, M13)."""
    print(f"\n== {SEASON}: next week's lines with teammates' injuries ==")
    scored(list(mondays()), [{"SHARE": s, "USAGE": u, "ONOFF_K": k} for s, u in grid for k in ks])


def knobs(**kv):
    """Set model's knobs; returns their old values."""
    old = {k: getattr(model, k) for k in kv}
    for k, v in kv.items():
        setattr(model, k, v)
    return old


def scored(weeks, configs, wide=None, focus=None):
    """teammates()' table for each config (model knobs to set): next week's error per player group. wide: knobs for
    a second "injured teammate" group, the players a wider rule lifts (M25: sitters at 15+ minutes) that the shipped
    rule doesn't."""
    cols = ["MIN"] + model.RAW
    old = knobs(ONOFF_K=0)  # injured teammate: the players the rule lifts, the same group whatever ONOFF_K
    hits = [lifted(m)[1].index for m in weeks]
    knobs(**old)
    extra = None
    if wide:
        old = knobs(ONOFF_K=0, **wide)
        extra = [lifted(m)[1].index.difference(h) for m, h in zip(weeks, hits)]
        knobs(**old)
    near = None
    if focus:  # (knobs, minutes): players that rule lifts by at least that much a game and the shipped rule doesn't
        old = knobs(ONOFF_K=0, **focus[0])
        near = [(b := lifted(m)[1]).index[b.MIN >= focus[1]].difference(h) for m, h in zip(weeks, hits)]
        knobs(**old)
    for cfg in configs:
        old = knobs(**cfg)
        rows = {k: [] for k in ("act", "off", "on", "fwd", "hit", "new", "near", "full")}
        for m, lift_rule, new_rule, near_rule in zip(weeks, hits, extra or [None] * len(weeks), near or [None] * len(weeks)):
            act = per_game(m["nxt"])
            act = act[act.index.isin(m["line"].index)]
            on, boost = lifted(m)
            fwd, _ = lifted(m, deboost=False)
            add = boost.reindex(act.index).fillna(0)
            games = m["team"].reindex(act.index).map(m["nxt"].groupby("TEAM_ABBREVIATION").GAME_ID.nunique())
            rows["act"].append(act[cols]); rows["off"].append(m["line"].loc[act.index, cols])
            rows["on"].append(on.loc[act.index, cols] + add); rows["fwd"].append(fwd.loc[act.index, cols] + add)
            rows["hit"].append(pd.Series(act.index.isin(lift_rule), index=act.index))
            rows["new"].append(pd.Series(act.index.isin(new_rule) if new_rule is not None else False, index=act.index))
            rows["near"].append(pd.Series(act.index.isin(near_rule) if near_rule is not None else False, index=act.index))
            rows["full"].append(act.GP >= games.fillna(np.inf))
        knobs(**old)
        act, hit, full = pd.concat(rows["act"]), pd.concat(rows["hit"]).to_numpy(), pd.concat(rows["full"]).to_numpy()
        new, big = pd.concat(rows["new"]).to_numpy(bool), (pd.concat(rows["off"]).MIN >= 20).to_numpy()
        close = pd.concat(rows["near"]).to_numpy(bool)
        print("  " + " ".join(f"{k} {v}" for k, v in cfg.items()))
        groups = (("injured teammate", hit & full), ("  20+ min", hit & full & big), ("everyone", full),
                  ("  20+ min", full & big), ("injured, all weeks", hit))
        for name, sub in groups + ((("lifted by 15+ only", new & full),) if extra else ()) + (
                (("  backup, big lift", close & full), ("  backup, all weeks", close)) if near else ()):
            a = act[sub]
            err = lambda p: ((p[sub] - a).abs() / a.mean()).mean()
            out = {v: (err(pd.concat(rows[v])), (a - pd.concat(rows[v])[sub]).MIN.mean()) for v in ("off", "on", "fwd")}
            print(f"    {name:18} n {sub.sum():5}  " + "   ".join(
                f"{v} MIN {e.MIN:.4f} stats {e[model.RAW].mean():.4f} bias {b:+.2f}" for v, (e, b) in out.items()))


def minor(seasons=None):
    """M25: teammates()' table with sitters of 15-25 minutes handing out SHARE_LOW of theirs (REGULAR 15), and with
    what one sitter hands out capped at his own minutes (CAP_GIVE), against the shipped rule (REGULAR 25)."""
    base = {"REGULAR": model.REGULAR, "SHARE_LOW": model.SHARE_LOW, "CAP_GIVE": model.CAP_GIVE}
    configs = [base, {**base, "CAP_GIVE": True}] + [{"REGULAR": 15, "SHARE_LOW": x, "CAP_GIVE": c}
                                                   for x in (0.1, 0.2, 0.35, 0.5) for c in (False, True)]
    print(f"\n== {SEASON}: next week's lines, sitters under 25 minutes and the cap (M25) ==")
    scored(list(mondays()), configs, wide={"REGULAR": 15, "SHARE_LOW": 0.5})
    knobs(**base)


def backups():
    """Can a 15-25 minute sitter's absence (Jaxson Hayes, 21 min, Nov 17) lift his backup (Mo Bamba)? M25 spread
    their minutes like a starter's and lost. Here: A, only each team's own split (SHARE_LOW 0: the rule hands out
    nothing, onoff() moves what the games show); B, a share sent mostly to the most similar player (ROLE_LOW). Scored on
    everyone, on the players any 15+ rule lifts, and on the backups B lifts 1.5+ minutes a game."""
    base = {"REGULAR": model.REGULAR, "SHARE_LOW": model.SHARE_LOW, "ROLE_LOW": model.ROLE_LOW, "USAGE_LOW": model.USAGE_LOW}
    configs = [base] + [{"REGULAR": 15, "SHARE_LOW": x, "ROLE_LOW": r, "USAGE_LOW": u}
                        for u in ((None, 0) if "usage" not in sys.argv else (0,))
                        for x, r in ((0, None),) + tuple((x, r) for x in (0.2, 0.35) for r in (2, 4))]
    print(f"\n== {SEASON}: next week's lines, backups of 15-25 minute sitters ==")
    scored(list(mondays()), configs, wide={"REGULAR": 15, "SHARE_LOW": 0.5},
           focus=({"REGULAR": 15, "SHARE_LOW": 0.35, "ROLE_LOW": 4}, 1.5))
    knobs(**base)


LIFTS = model.lifts


def rates(m, pool, k):
    """M22 (measured Nov 3, not shipped): each receiver's production per minute in the games each regular sat vs his
    games with him, beyond the per-minute change lifts() already makes (USAGE), as {(receiver, sitter): per-minute
    change to RAW}. Per receiver in the rotation, a ridge like model.onoff()'s on per-minute stats, each game weighted
    by recent()'s weight x its minutes, each sitter's effect pulled toward lifts()' as if that were k more games at his
    minutes. pool: lifted()'s."""
    T, RAW, logs, team = "TEAM_ABBREVIATION", model.RAW, m["past"], m["team"]
    s = model.sat(logs, team, m["regs"])
    if not len(s):
        return None
    rot = pool.loc[pool.MIN >= 10, ["MIN"] + RAW].astype(float)
    one = LIFTS(pool, team, [frozenset([j]) for j in s.by.unique()]).droplevel("set")  # each sitter alone
    r = rot.loc[one.index.get_level_values("key")]
    rule = pd.DataFrame((one[RAW].to_numpy() - one[["MIN"]].to_numpy() * r[RAW].div(r.MIN, axis=0).to_numpy())
                        / (r.MIN.to_numpy() + one.MIN.to_numpy())[:, None], index=one.index, columns=RAW)
    out = {}
    for t, st in s.groupby(T):
        by = list(st.by.unique())
        g = logs[(logs[T] == t) & logs.key.isin(rot.index) & (logs.key.map(team) == t)]
        x = pd.crosstab(st.GAME_ID, st.by).reindex(index=g.GAME_ID, columns=by, fill_value=0).clip(upper=1).to_numpy(float)
        age, mins = model.age_wt(g.GAME_DATE, m["monday"]).to_numpy(), g.MIN.to_numpy(float)
        y = g[RAW].to_numpy(float) / np.maximum(mins, 1)[:, None]
        for i, rows in g.groupby("key").indices.items():
            cols, w = [c for c, j in enumerate(by) if j != i and x[rows, c].any()], age[rows] * mins[rows]
            if not cols or w.sum() <= 0:
                continue
            X = np.column_stack([np.ones(len(rows)), x[rows][:, cols]])
            p = np.vstack([np.zeros(len(RAW)), rule.reindex(pd.MultiIndex.from_tuples([(i, by[c]) for c in cols])).fillna(0)])
            pen = np.diag([0.0] + [k * w.sum() / age[rows].sum()] * len(cols))
            beta = np.linalg.solve(X.T @ (w[:, None] * X) + pen, X.T @ (w[:, None] * y[rows]) + pen @ p)
            out.update({(i, by[c]): d for c, d in zip(cols, beta[1:] - p[1:])})
    return pd.DataFrame(list(out.values()), index=pd.MultiIndex.from_tuples(list(out)), columns=RAW) if out else None


def rated(radj):
    """model.lifts plus rates()' per-minute change on a receiver's minutes while that sitter sits (his line's and the
    lift's), so had() and the lifts both carry it."""
    def lifts(line, team, sets, adj=None):
        out = LIFTS(line, team, sets, adj)
        if radj is None or not len(out):
            return out
        kb = out.index.droplevel("set")
        out = out.copy()
        out[model.RAW] += radj.reindex(kb).fillna(0).to_numpy() * (
            line.MIN.reindex(kb.get_level_values("key")).to_numpy() + out.MIN.to_numpy())[:, None]
        return out
    return lifts


def ratesplit(ks=(None, 10, 20, 40, 80)):
    """M22 (Nov 3, not shipped): stats error as in teammates() by stat group with rates()' per-minute split at each k
    (None: off, the shipped model), over everything lifted() does: next week (full weeks; lifted: players the shipped
    model lifts) and rest of season (10+ games left, the boost over all of them, as replay() scores)."""
    groups = {"shooting": model.RAW[:5] + ["PTS"], "REB": ["REB"], "AST/TOV": ["AST", "TOV"], "STL/BLK": ["STL", "BLK"]}
    act, pred, lift = {"wk": [], "ros": []}, {(k, s): [] for k in ks for s in ("wk", "ros")}, []
    for m in mondays():
        wk = per_game(m["nxt"])
        wk = wk[wk.index.isin(m["line"].index)]
        games = m["team"].reindex(wk.index).map(m["nxt"].groupby("TEAM_ABBREVIATION").GAME_ID.nunique())
        wk = wk[wk.GP >= games.fillna(np.inf)]
        ros = per_game(m["rest"]).query("GP >= 10")
        ros = ros[ros.index.isin(m["line"].index)]
        act["wk"].append(wk); act["ros"].append(ros)
        pool = m["line"][m["line"].index.isin(m["cur"].index) | m["line"].index.isin(m["regs"])]
        for k in ks:
            model.lifts = rated(rates(m, pool, k) if k else None)
            try:
                for s, a, nxt in (("wk", wk, m["nxt"]), ("ros", ros, m["rest"])):
                    line, boost = lifted({**m, "nxt": nxt})
                    pred[k, s].append(line.loc[a.index, model.RAW] + boost.reindex(a.index).fillna(0)[model.RAW])
                    if k is None and s == "wk":
                        lift.append(pd.Series(a.index.isin(boost.index), index=a.index))
            finally:
                model.lifts = LIFTS
    lift = pd.concat(lift).to_numpy()
    print(f"\n== {SEASON}: stats error by per-minute split shrink (games), M22 ==")
    for name, s, sub in (("next week", "wk", None), ("  lifted", "wk", lift), ("rest of season", "ros", None)):
        a = pd.concat(act[s])[model.RAW]
        sub = np.ones(len(a), bool) if sub is None else sub
        print(f"  {name} (n {sub.sum()})")
        for k in ks:
            e = ((pd.concat(pred[k, s])[sub] - a[sub]).abs() / a[sub].mean()).mean()
            print(f"    k {k or 'off':<4} all {e.mean():.5f}  " + "  ".join(f"{g} {e[c].mean():.5f}" for g, c in groups.items()))


def mondays_played(season):
    """Each Monday from week 1 to 4 weeks from the end, the 200 best players on that Monday's line: games in his better
    past season (best, of 82) and each of the last three, games so far (played, of `games`: his team's less a healed
    absence, as League does), how many of his team's games in a row he's sat (out: 0 if he played the last one) and the share of
    his team's games left (y) and this week's (wk) he played; the share of its games in the season's last three weeks
    (late, of late_n), in each of its last 4 (late1 = the last, of late1_n) and his team's record rank that Monday
    (rec, 1 = best win %) for late() (A9d #9)."""
    prev, prev2, prev3 = (f"{int(season[:4]) - n}-{int(season[2:4]) - n + 1:02d}" for n in (1, 2, 3))
    g, last, older, T = logs(season), model.fetch(prev), model.fetch(prev2), "TEAM_ABBREVIATION"
    base, first, rows = model.baseline(last, older), g.sort_values("GAME_DATE").groupby("key")[T].first(), []
    third = model.fetch(prev3).GP
    late, res = g[g.week >= g.week.max() - 2], g.drop_duplicates([T, "GAME_ID"])
    for w in range(1, int(g.week.max()) - 3):
        past, fut, nxt = g[g.week < w], g[g.week >= w], g[g.week == w]
        cur = per_game(past)
        team = past.sort_values("GAME_DATE").groupby("key")[T].last().combine_first(first)
        pool = model.zscores(model.ros(base, cur).dropna(subset=["MIN"]), TEAMS * ROSTER).sum(axis=1).nlargest(200)
        days, seen = past.groupby(T).GAME_DATE.unique(), past.groupby("key").GAME_DATE.max()
        on = [k for k in pool.index if team.get(k) in days]
        share = lambda games: (games.groupby("key").GAME_ID.count().reindex(on).fillna(0)
                               / team[on].map(games.groupby(T).GAME_ID.nunique())).clip(upper=1)
        rows.append(pd.DataFrame({"season": season, "week": w, "best": base.GP.reindex(on), "last": last.GP.reindex(on),
                                  "older": older.GP.reindex(on), "third": third.reindex(on),
                                  "played": cur.GP.reindex(on).fillna(0),
                                  "games": team[on].map(past.groupby(T).GAME_DATE.nunique()) - model.healed(past).reindex(on).fillna(0),
                                  "out": [(days[team[k]] > seen.get(k, pd.Timestamp.min)).sum() for k in on],
                                  "left": team[on].map(fut.groupby(T).GAME_ID.nunique()), "y": share(fut),
                                  "wk": share(nxt).fillna(0), "wk_n": team[on].map(nxt.groupby(T).GAME_ID.nunique()),
                                  "late": share(late), "late_n": team[on].map(late.groupby(T).GAME_ID.nunique()),
                                  **{f"late{i}{c}": v.fillna(0) for i in range(1, 5) for x in [g[g.week == g.week.max() + 1 - i]]
                                     for c, v in (("", share(x)), ("_n", team[on].map(x.groupby(T).GAME_ID.nunique())))},
                                  "rec": team[on].map((res[res.week < w].WL == "W").groupby(res[T]).mean()
                                                      .rank(ascending=False, method="first"))}))
    return pd.concat(rows)


def availability(seasons=("2022-23", "2023-24", "2024-25", "2025-26")):
    """Each Monday's availability guess (model.availability() over a grid of its knobs, and the rule before N9) vs the
    share of games left that players who played their team's last game suited up for (mondays_played()): squared error
    weighted by games left, and bias (guess - actual), pooled, per season, on the first 6 weeks and for players who lost
    one of the two past seasons (under 30 games, 60+ in the other), repeat absentees (under 60 in both), sophomores
    (no games before last season) and rookies. Fitted AVAIL_PAST, AVAIL_K and AVAIL_T on 2024-25 and 2025-26 (Oct 28);
    refitting on all four seasons gains 1% and holds out worse on those two (M5). Then, for players who sat their
    team's last game (no return date known: STATUS_AVAIL's case), games played over the guess by how many they'd sat."""
    d = pd.concat(map(mondays_played, seasons), ignore_index=True)
    sat, d = d[d.out > 0].copy(), d[d.out == 0]
    lo, hi = d[["last", "older"]].fillna(0).min(axis=1), d[["last", "older"]].fillna(0).max(axis=1)
    subs = {"all": d.week > 0, **{s: d.season == s for s in seasons}, "weeks 1-6": d.week <= 6,
            "lost one": (lo < 30) & (hi >= 60) & d.older.notna(), "repeat": (hi < 60) & d.older.notna(),
            "sophomore": d.older.isna() & d["last"].notna() & d.third.isna(), "rookie": d.best.isna()}
    old = (d["last"].fillna(0) + 0.5 * d.older.fillna(0) + d.played + 0.85 * (123 + d.games) / 2) / (1.5 * (123 + d.games))
    old = old.where(d.best.notna(), 0.85)  # before N9: both seasons (the older at half) and this one, 1/3 toward 85%

    def err(p, sub):
        e, w = (p - d.y)[sub], d.left[sub]
        return float((w * e ** 2).sum() / w.sum()), float((w * e).sum() / w.sum())

    def guess(knobs):
        model.AVAIL_PAST, model.AVAIL_K, model.AVAIL_T = knobs
        return model.availability(d.best, d.played, d.games)

    chosen = model.AVAIL_PAST, model.AVAIL_K, model.AVAIL_T
    grid = list(itertools.product((0, 0.1, 0.2, 0.33, 0.5, 1), (20, 30, 50, 70), (0.6, 0.65, 0.7, 0.75, 0.8, 0.85)))
    p = {x: guess(x) for x in grid}
    print(f"\n== availability: {len(d)} player-Mondays, actual {d.y.mean():.3f} ==")
    print(" " * 26 + "".join(f"{s} ({sub.sum()})".rjust(19) for s, sub in subs.items()))
    for name, x in [("before N9", old), (f"chosen {chosen}", guess(chosen))] + [
            (f"{k}", p[k]) for k in sorted(grid, key=lambda k: err(p[k], subs["all"]))[:5]]:
        print(f"{name:26}" + "".join(f"{e:.4f} {b:+.3f}".rjust(19) for e, b in (err(x, s) for s in subs.values())))
    for s in seasons:
        k = min(grid, key=lambda k: err(p[k], d.season != s)[0])
        print(f"best without {s} {k}: {s} {err(p[k], subs[s])[0]:.4f} (chosen {err(guess(chosen), subs[s])[0]:.4f})")
    guess(chosen)
    sat["p"] = model.availability(sat.best, sat.played, sat.games)
    ratio = lambda x: pd.Series({"n": len(x), "rest of season": (x.y * x.left).sum() / (x.p * x.left).sum(),
                                 "this week": (x.wk * x.wk_n).sum() / (x.p * x.wk_n).sum()})
    print(f"\n== sat his team's last game: games played / availability(), by games in a row sat ==")
    print(pd.concat([sat.groupby(pd.cut(sat.out, [0, 1, 2, 5, 10, 999], labels=["1", "2", "3-5", "6-10", "11+"]),
                                 observed=True).apply(ratio).T, ratio(sat).rename("all")], axis=1).round(3).to_string())


def late(seasons=("2021-22", "2022-23", "2023-24", "2024-25", "2025-26")):
    """A9d #9: late-season rest. Players who played their team's last game (mondays_played()) play what share of the
    season's last three weeks (the fantasy playoffs) against availability()'s guess, and of the games before them:
    the factor by season (fits model.LATE), each season held out on the others (squared error by player weighted by
    his team's games then: none, one factor, one by value tier, one by the team's record that Monday: bottom 8 / middle
    / top 8 of 30), from Mondays 1-19 (the trade deadline's side, LATE's fit) and from March (19-20: the record split
    ROADMAP leaves for March). Then each of the last 4 weeks its own factor (LATE, Dec 29), held out against none and
    the flat 0.89 on the last three it replaced."""
    d = pd.concat(map(mondays_played, seasons), ignore_index=True)
    d = d[(d.out == 0) & (d.late_n > 0)].copy()
    d["p"] = model.availability(d.best, d.played, d.games)
    d["tier"] = pd.cut(d.groupby(["season", "week"]).cumcount(), [-1, 49, 119, 199], labels=["top 50", "51-120", "121-200"])
    d["record"] = np.where(d.rec > 22, "bottom 8", np.where(d.rec <= 8, "top 8", "middle"))
    fit = lambda x: (x.late * x.late_n).sum() / (x.p * x.late_n).sum()
    err = lambda x, f: float((x.late_n * (x.p * f - x.late) ** 2).sum() / x.late_n.sum())
    for label, x in (("Mondays 1-19", d[d.week <= 19]), ("March, Mondays 19-20", d[d.week >= 19])):
        before = lambda z: (z.y * z.left - z.late * z.late_n).sum() / (z.p * (z.left - z.late_n)).sum()
        print(f"\n== late-season rest, {label}: {len(x)} player-Mondays; games played / availability() ==")
        print(pd.DataFrame({s: {"last 3 weeks": fit(z), "before them": before(z), **z.groupby("record").apply(fit),
                                **z.groupby("tier", observed=True).apply(fit)}
                            for s, z in x.groupby("season")}).round(3).to_string())
        rows = {}
        for s in seasons:
            tr, te = x[x.season != s], x[x.season == s]
            L = fit(tr)
            rows[s] = {"factor": L, "none": err(te, 1.0), "one": err(te, L),
                       **{by: err(te, te[by].map(tr.groupby(by, observed=True).apply(fit)).astype(float).fillna(L))
                          for by in ("tier", "record")}}
        t = pd.DataFrame(rows).T
        t.loc["sum"] = t.sum().where(t.columns != "factor")
        print(f"each season held out (fit on the others), squared error x1000:\n"
              f"{t.assign(**{c: t[c] * 1000 for c in t.columns if c != 'factor'}).round(3).to_string()}")
    x, wks = d[d.week <= 19], range(1, 5)
    fac = lambda z, i: (z[f"late{i}"] * z[f"late{i}_n"]).sum() / (z.p * z[f"late{i}_n"]).sum()
    miss = lambda z, i, f: float((z[f"late{i}_n"] * (z.p * f - z[f"late{i}"]) ** 2).sum() / z[f"late{i}_n"].sum()) * 1000
    print("\n== each week from the season's end, Mondays 1-19: games played / availability() ==")
    print(pd.DataFrame({**{s: {i: fac(z, i) for i in wks} for s, z in x.groupby("season")},
                        "all": {i: fac(x, i) for i in wks}, "model": dict(zip(wks, model.LATE))}).round(3).to_string())
    held = {(i, s): {"none": miss(z, i, 1.0), "flat 0.89": miss(z, i, 0.89 if i < 4 else 1.0),
                     "by week": miss(z, i, fac(x[x.season != s], i))} for i in wks for s, z in x.groupby("season")}
    print(f"each season held out, squared error x1000:\n{pd.DataFrame(held).T.round(2).to_string()}")


def news(seasons=("2022-23", "2023-24", "2024-25", "2025-26")):
    """Late news (M17): how often a player who's playing is newly ruled out mid-week. Each Monday from week 1 to 4 weeks
    from the end, the 156 best players on that Monday's line who played their team's last game; then each of his
    team's games that week after one he played: did he sit it (a new absence), and if so how many of the week's games
    left he missed. Fits model.HAZARD (new absences per game / (1 - availability()), as mondays_played() guesses it)
    and model.ONE_GAME (each absence either that one game or the rest of the week: the share of one-game ones that
    matches the games missed, least squares over absences with 2+ games left)."""
    rows = []
    for season in seasons:
        prev, prev2 = (f"{int(season[:4]) - n}-{int(season[2:4]) - n + 1:02d}" for n in (1, 2))
        g, T = logs(season), "TEAM_ABBREVIATION"
        base, first = model.baseline(model.fetch(prev), model.fetch(prev2)), g.sort_values("GAME_DATE").groupby("key")[T].first()
        days, played = g.groupby(T).GAME_DATE.unique().map(sorted), set(zip(g.key, g.GAME_DATE))
        for w in range(1, int(g.week.max()) - 3):
            past, mon = g[g.week < w], monday(g, w)
            cur, games = per_game(past), past.groupby(T).GAME_DATE.nunique()
            team = past.sort_values("GAME_DATE").groupby("key")[T].last().combine_first(first)
            pool = model.zscores(model.ros(base, cur).dropna(subset=["MIN"]), TEAMS * ROSTER).sum(axis=1).nlargest(TEAMS * ROSTER)
            on = [k for k in pool.index if team.get(k) in days.index]
            av = model.availability(base.GP.reindex(on), cur.GP.reindex(on).fillna(0), team[on].map(games).fillna(0) - model.healed(past).reindex(on).fillna(0))
            for k in on:
                before = [d for d in days[team[k]] if d < mon]
                wk = [(k, d) in played for d in days[team[k]] if mon <= d < mon + pd.Timedelta(days=7)]
                if not before or (k, before[-1]) not in played:
                    continue
                for j, p in enumerate(wk):
                    if j == 0 or wk[j - 1]:
                        rows.append((season, 1 - av[k], not p, len(wk) - j, 0 if p else len(wk) - j - sum(wk[j:])))
    d = pd.DataFrame(rows, columns=["season", "miss", "new", "left", "missed"])
    fifth = pd.qcut(d.miss, 5, labels=False)
    n = d[d.new & (d.left > 1)]
    print(f"\n== new absences: {len(d)} player-games after a game played, {int(d.new.sum())} sat ==")
    for s, x in [*d.groupby("season"), ("all", d)]:
        m = n if s == "all" else n[n.season == s]
        z, f = (m.left - 1) / m.left, m.missed / m.left
        print(f"{s:8} {len(x):6} games, sat {x.new.mean():.3f}, HAZARD {x.new.sum() / x.miss.sum():.3f}, ONE_GAME "
              f"{((1 - f) * z).sum() / (z ** 2).sum():.3f} (missed one {(m.missed == 1).mean():.3f}, the rest of the "
              f"week {(m.missed == m.left).mean():.3f}, of {len(m)} with 2+ games left)")
    print("by availability fifth (1 - availability, sat, sat / (1 - availability)):")
    print(d.groupby(fifth).apply(lambda x: pd.Series({"1-avail": x.miss.mean(), "sat": x.new.mean(),
                                                     "HAZARD": x.new.sum() / x.miss.sum()})).round(3).to_string())
    print("model.HAZARD, ONE_GAME:", model.HAZARD, model.ONE_GAME)


def ahead_rows(season):
    """ahead()'s player-games of one season."""
    rows = []
    prev, prev2 = (f"{int(season[:4]) - n}-{int(season[2:4]) - n + 1:02d}" for n in (1, 2))
    g, T = logs(season), "TEAM_ABBREVIATION"
    base, first = model.baseline(model.fetch(prev), model.fetch(prev2)), g.sort_values("GAME_DATE").groupby("key")[T].first()
    days, played = g.groupby(T).GAME_DATE.unique().map(sorted), set(zip(g.key, g.GAME_DATE))
    back, debut = days.map(set), g.groupby(["key", T]).GAME_DATE.min().to_dict()
    for w in range(1, int(g.week.max()) - 3):
        mon = monday(g, w)
        cur = per_game(g[g.week < w])
        team = g[g.week < w].sort_values("GAME_DATE").groupby("key")[T].last().combine_first(first)
        pool = model.zscores(model.ros(base, cur).dropna(subset=["MIN"]), TEAMS * ROSTER).sum(axis=1).nlargest(TEAMS * ROSTER)
        on = [k for k in pool.index if team.get(k) in days.index]
        for t in (mon + pd.Timedelta(days=i) for i in range(7)):
            past = g[g.GAME_DATE < t]
            pairs = model.b2b_pairs(past) if len(past) else {}
            n = past.groupby("key").GAME_ID.count().reindex(on).fillna(0)
            av = model.availability(base.GP.reindex(on), n,
                                    team[on].map(past.groupby(T).GAME_DATE.nunique()).fillna(0) - model.healed(past).reindex(on).fillna(0))
            for k in on:
                before = [d for d in days[team[k]] if d < t]
                if not before or (k, before[-1]) not in played:
                    continue
                left = [d for d in days[team[k]] if t <= d < mon + pd.Timedelta(days=7)]
                # Dec 30: missed one of his team's last BACK_N games (since his first for them), League._recent
                late = any((k, d) not in played for d in before[-model.BACK_N:] if d > debut.get((k, team[k]), t))
                for j, d in enumerate(left):  # b2b: his team played the night before (M28)
                    rows.append((season, w, t.weekday(), (d - t).days, j + 1, 1 - av[k], (k, d) in played,
                                 d - pd.Timedelta(days=1) in back[team[k]], late,
                                 d + pd.Timedelta(days=1) in back[team[k]], *pairs.get((k, team[k]), (0, 0))))
    return rows


def ahead(seasons=("2022-23", "2023-24", "2024-25", "2025-26")):
    """Tomorrow's game at tomorrow's odds (M27): from every day of the week (today, as the app sees it before tip-off),
    the 156 best players on that Monday's line who played their team's last game, each of his team's games left that
    week (to Sunday): did he play it, by days ahead (0 = today), by game (1 = his team's next) and by week of the
    season, against this week's chance (model.fresh_plays() for the game's place, availability() as League has it that
    day) and the flat rule before it (1 - 0.45 x (1 - availability()), WEEK_K); the rest of the week's games played
    against each one's sum, by weekday. K = (1 - played) / (1 - availability()). Nov 4: the chain within 2% of every
    game's share and 1% of every weekday's (the flat rule +3.2% low on the next game, 4.9% high on the 4th); weeks 1-2
    run healthier still (next game K 0.23, not 0.33: 2.7% more played than the chain says), not shipped (Brier 83.59 ->
    83.51 with a hazard by part of the season)."""
    import os
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(min(len(seasons), os.cpu_count() or 4)) as ex:
        rows = [r for rs in ex.map(ahead_rows, seasons) for r in rs]
    d = pd.DataFrame(rows, columns=["season", "week", "dow", "ahead", "game", "miss", "played", "b2b", "late", "b1", "pairs", "one"])
    d["flat"], d["chain"] = 1 - 0.45 * d.miss, model.fresh_plays(1 - d.miss, d.game, d.b2b, d.late, model.b2b_habit(d.pairs, d.one))
    d["usual"] = model.fresh_plays(1 - d.miss, d.game, d.b2b, d.late)  # before Jan 1's own back-to-backs
    d["pooled"] = model.fresh_plays(1 - d.miss, d.game, d.b2b)  # before Dec 30's split by a recent absence
    d["plain"] = (1 - model.HAZARD * d.miss) * (1 - model.HAZARD * d.miss * (1 - model.ONE_GAME)) ** (d.game - 1)  # before M28
    tab = lambda x: pd.Series({"n": len(x), "played": x.played.mean(), "chain": x.chain.mean(), "flat": x.flat.mean(),
                               "K": (1 - x.played).sum() / x.miss.sum()})
    brier = lambda c: 1000 * ((d[c] - d.played) ** 2).mean()
    print(f"\n== {len(d)} player-games from each day of the week, after he played his team's last game ==")
    print("the night after another of his team's games (M28: fits model.B2B = his next game's K over model.HAZARD), by game:")
    print(d.groupby(["b2b", "game"]).apply(lambda x: pd.Series({**tab(x), "plain": x.plain.mean()})).round(3).to_string())
    nx = d[d.game == 1]
    print("next game's K by season, a back-to-back's second night / any other: " + ", ".join(
        f"{s} {tab(x[x.b2b]).K:.2f} / {tab(x[~x.b2b]).K:.2f}" for s, x in [*nx.groupby("season"), ("all", nx)])
          + f"; model.B2B {model.B2B} x HAZARD {model.HAZARD}; Brier before M28 {brier('plain'):.2f}")
    print("by a game missed in his team's last BACK_N (Dec 30: fits model.B2B_LATE, B2B_STEADY = K over HAZARD):")
    print(d.groupby(["late", "b2b", d.game.clip(upper=3)]).apply(
        lambda x: pd.Series({**tab(x), "pooled": x.pooled.mean(), "K/HAZARD": (1 - x.played).sum() / x.miss.sum() / model.HAZARD})).round(3).to_string())
    print("Brier (per 1000 games) by season, split / pooled: " + ", ".join(
        f"{s} {1000 * ((x.chain - x.played) ** 2).mean():.2f} / {1000 * ((x.pooled - x.played) ** 2).mean():.2f}" for s, x in d.groupby("season")))
    x = d[d.b2b & (d.pairs >= 3)]
    print("second nights by the share of his 3+ back-to-backs so far he sat one game of (Jan 1: b2b_habit()):")
    print(x.groupby(pd.cut(x.one / x.pairs, [-1, 0.2499, 0.4999, 1])).apply(
        lambda x: pd.Series({**tab(x), "usual": x.usual.mean()})).round(3).to_string())
    print("Brier of second nights by season, with his own / without: " + ", ".join(
        f"{s} {1000 * ((x.chain - x.played) ** 2).mean():.2f} / {1000 * ((x.usual - x.played) ** 2).mean():.2f}"
        for s, x in d[d.b2b].groupby("season")))
    print("K/HAZARD of the next game by season: " + "; ".join(f"{s} " + " ".join(
        f"{'late' if l else 'steady'}{'-b2b' if b else ''} {(1 - y.played).sum() / y.miss.sum() / model.HAZARD:.2f}"
        for (l, b), y in x[x.game == 1].groupby(["late", "b2b"])) for s, x in d.groupby("season")))
    print("by days ahead (0 = today):")
    print(d.groupby("ahead").apply(tab).round(3).to_string())
    print("by game (1 = his team's next):")
    print(d.groupby("game").apply(tab).round(3).to_string())
    print("by season, today's game / next game (K):")
    print(pd.DataFrame({"today": d[d.ahead == 0].groupby("season").apply(tab).K,
                        "next": d[d.game == 1].groupby("season").apply(tab).K,
                        "later": d[d.game > 1].groupby("season").apply(tab).K}).round(3).to_string())
    print("next game's K by availability fifth:")
    print(d[d.game == 1].groupby(pd.qcut(d.miss, 5)).apply(tab).round(3).to_string())
    print("next game / later games by week of the season:")
    wk = pd.cut(d.week, [0, 2, 5, 10, 15, 40])
    print(pd.concat([d[d.game == 1].groupby(wk, observed=True).apply(tab).add_prefix("next "),
                     d[d.game > 1].groupby(wk, observed=True).apply(tab).add_prefix("later ")], axis=1).round(3).to_string())
    print("rest of the week from each weekday (0 = Monday): games played / each rule's sum")
    print(d.groupby("dow").apply(lambda x: pd.Series({"games": len(x), "played": x.played.sum(),
                                                      "chain": x.played.sum() / x.chain.sum(),
                                                      "flat": x.played.sum() / x.flat.sum()})).round(3).to_string())
    print(f"Brier (per 1000 games): chain {brier('chain'):.2f}, flat {brier('flat'):.2f}; model.HAZARD, ONE_GAME:",
          model.HAZARD, model.ONE_GAME)
    return d


def opponent(seasons=("2022-23", "2023-24", "2024-25", "2025-26")):
    """D1: the NBA opponent. Every game next week of a 15+ minute line on each Monday's ros() (mondays()), against the
    other team's factor (model.opp_factors() on the box scores so far): actual / line by fifth of the factor, with and
    without it, the squared error a game it saves by season, then the weekly matchups (build("schedule")) with OPP_K
    off and on. Nov 24: BLK 0.864 / 1.123 of the line in the bottom / top fifth, 0.97-1.01 with it; every stat gains in
    every season, and so do the weekly matchups (docs/MODEL.md §3)."""
    C, rows = model.RAW, []
    for s in seasons:
        use(s)
        for m in mondays():
            fac, nx = model.opp_factors(m["past"]), m["nxt"]
            L = m["line"].reindex(nx.key)
            ok = (L.MIN >= 15).to_numpy() & nx.MATCHUP.str[-3:].isin(list(fac)).to_numpy()
            nx, L = nx[ok], L[ok]
            F = np.array([fac[o[-3:]] for o in nx.MATCHUP]) if len(nx) else np.zeros((0, len(C)))
            rows.append(pd.DataFrame({"season": s, **{f"a_{c}": nx[c].to_numpy() for c in C},
                                      **{f"l_{c}": L[c].to_numpy() for c in C}, **{f"f_{c}": F[:, i] for i, c in enumerate(C)}}))
    d = pd.concat(rows, ignore_index=True).dropna()
    print(f"\n== D1: {len(d)} player-games, OPP_K {model.OPP_K} ==\nactual / line by fifth of the opponent's factor "
          "(factor: without -> with it):")
    for c in C:
        q = pd.qcut(d[f"f_{c}"], 5, labels=False)
        print(f"  {c:5}", " | ".join(f"{x[f'f_{c}'].mean():.3f}: {x[f'a_{c}'].sum() / x[f'l_{c}'].sum():.3f} -> "
                                     f"{x[f'a_{c}'].sum() / (x[f'l_{c}'] * x[f'f_{c}']).sum():.3f}" for _, x in d.groupby(q)))
    print("squared error a game saved (%), by season:")
    print(pd.DataFrame({s: {c: 100 * (1 - ((x[f"a_{c}"] - x[f"l_{c}"] * x[f"f_{c}"]) ** 2).mean()
                                     / ((x[f"a_{c}"] - x[f"l_{c}"]) ** 2).mean()) for c in C}
                        for s, x in d.groupby("season")}).round(2).to_string())
    for s in seasons:
        use(s)
        for k in (None, model.OPP_K):
            old = knobs(OPP_K=k)
            try:
                report(*build("schedule"), f"{s}, real schedule, OPP_K {k}")
            finally:
                knobs(**old)
    return d


def gameday():
    """How often players ESPN listed for a game (probable / questionable / doubtful, and out) played it: every note in
    the daily feeds (data/injuries_<date>.json from Oct 28: the first day's notes can name earlier games) and the note
    log (data/injury_notes.jsonl, from Nov 3, with ESPN's note time), resolved to the game it names as League does,
    against this season's box scores. Fits model.GAMEDAY (Nov 3: 104 player-games). A note's game is his team's first
    on that weekday from the day before it was written (or first seen), within a week; each player-game counts once."""
    import glob
    import json
    from datetime import date, timedelta
    lg = model.load()
    done, played = lg.logs.GAME_DATE.max().date(), set(zip(lg.logs.key, lg.logs.GAME_DATE.dt.date))
    pat = model.listed(["probable", "questionable", "doubtful", "game-time decision", "out", "ruled out", "won't play",
                        "will not play"])
    seen = {}  # (name, note) -> the day it was written (ESPN's time) or first seen
    for f in sorted(glob.glob(str(model.DATA / "injuries_2026-*.json"))):
        day = date.fromisoformat(f[-15:-5])
        for name, i in json.loads(open(f, encoding="utf-8").read()).items():
            seen.setdefault((name, i.get("note", "")), (i.get("date") or "")[:10] or (None if day == date(2026, 10, 27) else str(day)))
    log = model.DATA / "injury_notes.jsonl"
    for r in (map(json.loads, log.read_text(encoding="utf-8").splitlines()) if log.exists() else ()):
        seen[r["name"], r["note"]] = (r.get("date") or r["seen"])[:10]
    rows = {}
    for (name, note), when in seen.items():
        if not when or not (m := pat.search(note)) or not (k := lg.find(name, strict=False)):
            continue
        lo, want = date.fromisoformat(when) - timedelta(1), model.DAYS.index(m[2].lower())
        g = next((date.fromisoformat(d) for d in lg.sched.get(lg.nba.get(k), ()) if lo <= date.fromisoformat(d) <= lo + timedelta(7)
                  and date.fromisoformat(d).weekday() == want), None)
        if g and g <= done:
            a = m[1].lower()
            rows.setdefault((k, g), "questionable" if a == "game-time decision" else "out" if a not in model.GAMEDAY else a)
    d = pd.DataFrame([{"as": a, "played": (k, g) in played} for (k, g), a in rows.items()])
    t = d.groupby("as").played.agg(["count", "sum"])
    t["rate"], t["jeffreys"] = (t["sum"] / t["count"]).round(3), ((t["sum"] + 0.5) / (t["count"] + 1)).round(2)
    print(f"\n== game-day listings vs box scores through {done}: {len(d)} player-games ==")
    print(t.to_string())
    print("model.GAMEDAY:", model.GAMEDAY)


def returns(seasons=("2022-23", "2023-24", "2024-25", "2025-26")):
    """B11: coming back from missing games, This week's two knobs.
    model.RAMP: each 15+ minute player's PTS+REB+AST in his 1st..10th game back after missing team games, over his
    last 10 before it, by games missed, against the same ratio after no absence (regression to the mean), every season's
    box scores. model.RETURN_LATE: each daily feed (data/injuries_<date>.json) of this season, every 15+ minute player
    ESPN lists out until a later date (not a rest day, nor listed for a game: League._late), whether he played his team's
    1st..4th game from that date (box scores through the last one), against his availability (what This week counted
    before); then q fitted by likelihood on played ~ rate x (1 - q^j), with a 90% range over players (bootstrap)."""
    import glob
    import json
    rows = []
    for season in seasons:
        g = logs(season).sort_values("GAME_DATE")
        tg = g.drop_duplicates(["TEAM_ABBREVIATION", "GAME_ID"])
        tidx = {t: dict(zip(x.GAME_ID, range(len(x)))) for t, x in tg.groupby("TEAM_ABBREVIATION")}
        for (_, t), x in g.groupby(["key", "TEAM_ABBREVIATION"]):
            ti, m = np.array([tidx[t][i] for i in x.GAME_ID]), x.MIN.to_numpy(float)
            prod, gap = (x.PTS + x.REB + x.AST).to_numpy(float), np.diff(ti) - 1
            for i in range(10, len(x)):
                if m[i - 10:i].mean() < 15:
                    continue
                for j in range(10):  # games i.. are his 1st.. back while he misses none in between
                    if i + j >= len(x) or (j and gap[i + j - 1]):
                        break
                    rows.append((season, gap[i - 1], j + 1, prod[i + j], prod[i - 10:i].mean()))
    d = pd.DataFrame(rows, columns=["season", "miss", "j", "prod", "ref"])
    c = d[(d.miss == 0) & (d.j == 1)]
    base = c["prod"].sum() / c.ref.sum()
    d["bucket"] = pd.cut(d.miss, [0, 2, 5, 10, 20, 10 ** 9], labels=["1-2", "3-5", "6-10", "11-20", "21+"])
    r = d[d.miss > 0].groupby(["bucket", "j"], observed=True).apply(lambda y: pd.Series(
        {"n": len(y), "ratio": y["prod"].sum() / y.ref.sum() / base})).unstack("j")
    print(f"\n== first games back, PTS+REB+AST vs the 10 before, {', '.join(seasons)} (no absence: {base:.3f}) ==")
    print(r["ratio"].round(2).to_string(), "\n", r["n"].astype(int).to_string())
    by = d[(d.miss >= 6) & (d.j <= 3)].groupby("season").apply(lambda y: y["prod"].sum() / y.ref.sum() / base)
    print("6+ missed, games 1-3 back, by season:", by.round(3).to_dict(), "\nmodel.RAMP:", model.RAMP)

    lg = model.load()
    played, x, first = set(zip(lg.logs.key, lg.logs.GAME_DATE.dt.date.astype(str))), [], {}
    done = lg.logs.GAME_DATE.max().date().isoformat()
    for f in sorted(glob.glob(str(model.DATA / "injuries_2026-*.json"))):
        day = f[-15:-5]
        for name, i in json.loads(open(f, encoding="utf-8").read()).items():
            k, r = lg.find(name, strict=False), i.get("return") or ""
            first.setdefault((name, r), day)  # Dec 14: the day ESPN first gave this date (how long it has stood)
            if (k not in lg.p.index or r <= day or i.get("status") not in model.RETURN_LATE or model.REST.search(i.get("note", ""))
                    or model.LISTED.search(i.get("note", "")) or lg.p_week.at[k, "MIN"] < 15):
                continue
            for j, gd in enumerate([gd for gd in lg.sched.get(lg.nba.get(k), ()) if r <= gd <= done][:4], 1):
                x.append((name, day, i["status"], j, (k, gd) in played, float(lg.rate[k]),
                          (pd.Timestamp(day) - pd.Timestamp(first[(name, r)])).days, r, bool(re.search("re-?evaluat", i.get("note", ""), re.I))))
    x = pd.DataFrame(x, columns=["player", "feed", "status", "j", "played", "rate", "age", "ret", "reeval"])

    def fit(y):
        qs = np.linspace(0.05, 0.95, 91)
        p = lambda q: np.clip(y.rate * (1 - q ** y.j), 1e-9, 1 - 1e-9)
        return qs[int(np.argmax([np.where(y.played, np.log(p(q)), np.log(1 - p(q))).sum() for q in qs]))]
    rng = np.random.default_rng(0)
    for s, y in x.groupby("status"):  # ESPN's Out and Day-To-Day apart (B15): a day-to-day player is back sooner
        t = y.groupby("j").agg(n=("played", "size"), played=("played", "mean"), rate=("rate", "mean"))
        t["model"] = t.rate * (1 - model.still_out(model.RETURN_LATE[s], t.index.to_numpy()))
        print(f"\n== ESPN's return dates, status {s}, feeds {y.feed.min()} to {y.feed.max()} vs box scores through {done}: "
              f"{y.player.nunique()} players ==\n{t.round(3).to_string()}")
        ps = y.player.unique()
        boot = [fit(pd.concat([y[y.player == p] for p in rng.choice(ps, len(ps))])) for _ in range(100)]
        print(f"RETURN_LATE[{s}] fit {fit(y):.2f} (90% over players {np.quantile(boot, 0.05):.2f}-{np.quantile(boot, 0.95):.2f}), "
              f"model {model.RETURN_LATE[s]}")
    # Dec 14 (Martin on Edwards' 7-week-old Dec 21): does a date that has stood a while run later? Each date's last
    # feed before it, by how long it had stood then (14 players with 14+ days on Dec 14: too few to ship a split)
    y = x[x.status == "O"].sort_values("feed").groupby(["player", "ret", "j"]).last().reset_index()
    for lab, z in (("stood < 14 days", y[y.age < 14]), ("stood 14+ days", y[y.age >= 14])):
        if len(z):
            ps = z.player.unique()
            boot = [fit(pd.concat([z[z.player == p] for p in rng.choice(ps, len(ps))])) for _ in range(200)]
            print(f"O dates {lab}: {len(ps)} players, played by game {z.groupby('j').played.mean().round(2).to_dict()}, "
                  f"q {fit(z):.2f} (90% {np.quantile(boot, 0.05):.2f}-{np.quantile(boot, 0.95):.2f})")
    # Dec 21 (Martin on Boozer's date): a note saying he'll be re-evaluated, not that he's back
    for lab, z in (("no re-evaluation in the note", y[~y.reeval]), ("to be re-evaluated", y[y.reeval])):
        if len(z):
            ps = z.player.unique()
            boot = [fit(pd.concat([z[z.player == p] for p in rng.choice(ps, len(ps))])) for _ in range(200)]
            print(f"O dates, {lab}: {len(ps)} players, played by game {z.groupby('j').played.mean().round(2).to_dict()}, "
                  f"q {fit(z):.2f} (90% {np.quantile(boot, 0.05):.2f}-{np.quantile(boot, 0.95):.2f})")


def lineups():
    """B8: whose games count on a night, replayed on this season's snapshots. Each night with a snapshot pulled before
    its first tip-off (its `from` is its own day, the "Pulled" line says no game had started) and a later one that
    holds that night and no other (`from` the next day, the same week): the next one's totals minus the first's, per
    team and stat, against what each rule banks from the night's box scores (data/gamelogs_<season>.csv):
      guess:   the best per-game values that fit the slots (before B8, and still any later day: _lineup)
      starters: the snapshot's starters who played (Yahoo has no auto-subs)
      fill-in: those, then bench players who played filling any slot a starter left (_lineup)
      shipped: the starters, and a starting slot empty at the pull taken by the best bench player who played and fits
               it (League._counted(), the app's rule on the snapshot's own day)
    The app's own _so_far() is checked against `shipped` from the next morning (box scores) and at the end of the night
    (today's live scores, _tipoff): the same numbers, so the score doesn't jump at midnight. A night whose first
    snapshot was pulled after a game tipped is shown, not counted (Nov 2). What's left: roster moves after the pull (the
    next snapshot's transactions that day, league time Central) and lineup changes after it; a night whose later
    snapshot was pulled that same night shows its own lineups (the real ones: the floor, stat corrections).
    Then This week's expected starts for the night's games (pulled before tip-off): the model's (value order, each
    game at his chance to play, bench fill-ins: starts()) against the snapshot's lineup at the same chances, vs the
    banked night (Nov 5: the snapshot's lineup ran lower and worse, so starts() keeps the value order).
    Rerun as snapshots pile up."""
    import glob
    import json
    from datetime import date, datetime, timedelta
    from zoneinfo import ZoneInfo
    import yahoo
    logs_all, base = model.gamelogs(model.CUR), model.baseline(model.fetch(model.LAST), model.fetch(model.OLDER))
    sched = json.loads((model.DATA / f"schedule_{model.CUR}.json").read_text(encoding="utf-8"))
    snaps = []
    for f in map(str, model.snapshots()):
        txt = open(f, encoding="utf-8").read()
        s = yahoo.parse_text(txt)
        if s.get("pulled"):
            line = next(x for x in txt.splitlines() if x.startswith("Pulled"))
            s["tipped"] = bool(re.search(r"\b(started|in progress|under ?way)\b", line, re.I)) and not re.search(
                r"\bno\b[^.;]*\b(started|in progress|under ?way)", line, re.I)
            snaps.append((f, s))
    rules, rows, starts = ("guess", "starters", "fill-in", "shipped"), [], []
    P, CT = model.RAW.index("PTS"), ZoneInfo("America/Chicago")
    for (f0, s0), (f1, s1) in zip(snaps, snaps[1:]):
        d = s0.get("from")
        nxt = d and (date.fromisoformat(d) + timedelta(1)).isoformat()
        day = logs_all[logs_all.GAME_DATE == pd.Timestamp(d)] if d else logs_all.iloc[:0]
        if s0["pulled"][:10] != d or s1.get("from") != nxt or s0.get("week") != s1.get("week") or not len(day):
            continue
        snap, past = yahoo.from_text(f0, write=False), logs_all[logs_all.GAME_DATE < pd.Timestamp(d)]
        cur = past.groupby("key").agg(PLAYER_NAME=("PLAYER_NAME", "last"), TEAM_ABBREVIATION=("TEAM_ABBREVIATION", "last"),
                                      GP=("GAME_ID", "count"), **{c: (c, "mean") for c in ["MIN"] + model.RAW})
        inj = model.DATA / f"injuries_{d}.json"
        inj = json.loads(inj.read_text(encoding="utf-8")) if inj.exists() else {}
        ps = sorted(x for x in glob.glob(str(model.DATA / "projections_20??-??-??.json")) if x[-15:-5] <= d)
        proj = json.loads(open(ps[-1], encoding="utf-8").read()) if ps else {}
        build = lambda today, lg_logs, live=None, now=None: model.League(
            snap, base, cur, sched, inj, today=date.fromisoformat(today), logs=lg_logs, proj=proj, live=live, now=now)
        lg = build(nxt, logs_all[logs_all.GAME_DATE <= pd.Timestamp(d)])  # the next morning: the night from box scores
        # the end of the night: every game final in today's live scores (_tipoff), a rostered player with none sat it
        teams_on = set(day.TEAM_ABBREVIATION)
        live = {"games": {f"{int(i):010d}": {"date": d, "tip": f"{d}T23:00:00+00:00", "status": 3,
                                             "teams": sorted(set(x.TEAM_ABBREVIATION)), "players": {
            r["PLAYER_NAME"]: {"team": r["TEAM_ABBREVIATION"], "played": True, "sat": False, **{c: r[c] for c in model.RAW}}
            for _, r in x.iterrows()}} for i, x in day.groupby("GAME_ID")}}
        for k in {k for ks in lg.rosters.values() for k in ks} - set(day.key):
            if lg.nba.get(k) in teams_on:
                gid = next(i for i, g in live["games"].items() if lg.nba[k] in g["teams"])
                live["games"][gid]["players"][lg.p.at[k, "PLAYER_NAME"]] = {"team": lg.nba[k], "played": False, "sat": True,
                                                                           **{c: 0 for c in model.RAW}}
        night = build(d, past, live, datetime.fromisoformat(f"{nxt}T06:00:00+00:00"))
        before = build(d, past)  # pulled before tip-off: This week's expected starts for the night
        tot0 = {t: x for pr in s0["matchups"] for t, x in pr["totals"].items()}
        tot1 = {t: x for pr in s1["matchups"] for t, x in pr["totals"].items()}
        names = lambda ps: {p["name"] for p in ps}
        same = {t: max(s1["teams"], key=lambda u: len(names(ps) & names(s1["teams"][u]))) for t, ps in s0["teams"].items()}
        sofar, at_night = lg._so_far(), night._so_far()
        pulled, dd = datetime.fromisoformat(s0["pulled"]), day.set_index("key")
        vec = lambda ks: dd.loc[list(ks), model.RAW].sum().to_numpy(float) if len(ks) else np.zeros(len(model.RAW))
        for t, ks in lg.rosters.items():
            if t not in tot0 or same[t] not in tot1:
                continue
            played = [k for k in lg._playing(ks) if k in dd.index]
            slot = lg.slotted.get(t, {})
            byv = lambda xs: sorted(xs, key=lg._value.get, reverse=True)
            st = [k for k in played if slot.get(k, "BN") not in model.BENCH]
            bench = byv([k for k in played if slot.get(k) == "BN"])
            truth = np.array([tot1[same[t]][c] - tot0[t][c] for c in model.RAW])
            moved = [x for x in s1["transactions"] if x["team"] == same[t] and (w := datetime.strptime(
                f"{x['when']} {pulled.year}", "%b %d %I:%M%p %Y").replace(tzinfo=CT)) > pulled and w.date().isoformat() == d]
            own = [k for k in dd.index if k in {model.norm(p["name"]) for p in s1["teams"][same[t]]
                                                if p.get("slot", "BN") not in model.BENCH}] if s1["pulled"][:10] == d else None
            got = {"guess": vec(lg._lineup(byv(played))), "starters": vec(st), "fill-in": vec(lg._lineup(st + bench)),
                   "shipped": vec(lg._counted(t, played, d))}
            app = np.array([sofar[t][c] - tot0[t][c] for c in model.RAW])
            live_app = np.array([at_night[t][c] - tot0[t][c] for c in model.RAW])
            assert np.allclose(app, got["shipped"]) and np.allclose(live_app, got["shipped"]), (d, t)
            rows.append({"night": d, "tipped": s0["tipped"], "team": t, "moved": len(moved),
                         **{r: float(np.abs(v - truth).sum()) for r, v in got.items()},
                         **({"real": float(np.abs(vec(own) - truth).sum())} if own is not None else {})})
            if s0["tipped"]:
                continue
            # This week's expected starts for the night, before tip-off: the model's, vs the snapshot's lineup
            keys, start, until = before._week_side(t)
            n = before.starts([k for k in keys if k in before._ix], start, {k: min(until.get(k, d), d) for k in keys}, plays=True)
            pw = lambda k: before._pw[before._ix[k]] if k in before._ix else np.zeros(len(model.RAW))
            act = before._playing(ks)
            on = byv([k for k in act if slot.get(k, "BN") not in model.BENCH and before.game_days(k, d)])
            bn = byv([k for k in act if slot.get(k) == "BN" and before.game_days(k, d)])
            chance = [before._plays(k, d) for k in on + bn]
            filled = before._subs(on + bn, chance)
            exp = {"model": sum((x * pw(k) for k, x in n.items()), np.zeros(len(model.RAW))),
                   "lineup": sum((c * pw(k) for k, c in zip(on, chance)), np.zeros(len(model.RAW))),
                   "lineup + fill-ins": sum((x * pw(k) for k, x in zip(on + bn, filled)), np.zeros(len(model.RAW)))}
            starts.append({"night": d, **{r: float(np.abs(v - truth).sum()) for r, v in exp.items()},
                           **{r + " PTS": float(v[P] - truth[P]) for r, v in exp.items()},
                           **{r + " sq": float(((v - truth) ** 2).sum()) for r, v in exp.items()},
                           "games model": sum(n.values()), "games lineup": sum(chance[:len(on)]), "PTS": truth[P]})
    df = pd.DataFrame(rows)
    print("\n== whose games count on a pulled night: |error| over teams and stats (exact teams of 12) ==")
    for (n, tip), x in df.groupby(["night", "tipped"]):
        print(f"  {n}{' (a game had tipped at the pull: not counted)' if tip else ''}: " + ", ".join(
            f"{r} {x[r].sum():.0f} ({(x[r] == 0).sum()})" for r in rules)
              + (f"; the next snapshot's own lineups {x.real.sum():.0f} ({(x.real == 0).sum()})" if "real" in x and x.real.notna().all() else ""))
    x = df[~df.tipped]
    by = x.groupby("night")[list(rules)].sum()
    print(f"  total ({len(by)} nights): " + ", ".join(f"{r} {x[r].sum():.0f} ({(x[r] == 0).sum()} of {len(x)} exact)" for r in rules))
    print("  nights each beats the guess: " + ", ".join(f"{r} {(by[r] < by.guess).sum()} (worse {(by[r] > by.guess).sum()})"
                                                      for r in rules[1:]))
    m = x.moved > 0
    print(f"  team-nights with a roster move after the pull: {m.sum()}, their |error| " + ", ".join(
        f"{r} {x[r][m].sum():.0f}" for r in rules) + f"; the rest after shipped: {x.shipped[~m].sum():.0f} (lineups changed after the pull)")
    s = pd.DataFrame(starts)
    print("\n== This week's expected starts for a pulled night's games, before tip-off, vs the night banked ==")
    for n, x in s.groupby("night"):
        print(f"  {n}: games model {x['games model'].sum():.1f} lineup {x['games lineup'].sum():.1f}; " + ", ".join(
            f"{r} |err| {x[r].sum():.0f} PTS {x[r + ' PTS'].sum():+.0f}" for r in ("model", "lineup", "lineup + fill-ins"))
              + f" (of {x.PTS.sum():.0f})")
    print("  total: " + ", ".join(f"{r} |err| {s[r].sum():.0f}, squared {s[r + ' sq'].sum():.0f}, PTS {s[r + ' PTS'].sum():+.0f}"
                                  for r in ("model", "lineup", "lineup + fill-ins")))


def fill():
    """FILL and each team's own cover rate (M31) on the real league: every game a rostered player missed on Yahoo's
    daily lineups (model.missed(): his NBA team played, he didn't, he'd played before; covered when parked in an IL slot
    with the active spots full, or active on a day the team's active players who played fill the starting slots).
    Prints the covered share overall, by his n-th straight missed game and by team, with model.covers()' shrunk rate,
    then the held-out check behind COVER_K: split at every day from Nov 1 to a week before the last, each team's rate
    through the split, shrunk toward FILL by K games, predicts its rate after it (squared error weighted by its games),
    against one rate (FILL) for every team.
    Nov 16 (19 snapshot days, 245 missed games): 0.47 covered, by team 0.11 to 0.93. Nov 26 (daily lineups Oct 23 -
    Nov 25, 432 missed games): 0.47 (0.41 an IL move, 0.06 a full lineup); 0.27 of first missed games, 0.76 from the 6th
    on; held out over 18 splits, K 15-25 best, K 20 0.0443 vs one rate 0.0610 (27% under; Nov 25's one split, to Nov 8,
    now through Nov 25: 0.0487 vs 0.0619).
    ponytail: positions aren't checked for the full lineup; a player dropped when hurt drops out of the count"""
    import json
    days, g = model.lineup_days(), model.gamelogs(model.CUR)
    st = json.loads((model.DATA / "league.json").read_text(encoding="utf-8"))["settings"]
    m = model.missed(days, g, st)
    print(f"\n== FILL on the real league: {len(m)} missed games, {m.day.min()} to {m.day.max()} (Yahoo's daily lineups) ==")
    print(f"covered {m.covered.mean():.3f} (IL move {m.il.mean():.3f}, lineup full anyway {m.full.mean():.3f}); model.FILL = {model.FILL}")
    by = pd.cut(m.run, [0, 1, 2, 3, 5, 999], labels=["1st", "2nd", "3rd", "4-5th", "6th+"])
    print("by his n-th straight missed game (games, covered):", {k: (int(x.size), round(float(x.mean()), 2)) for k, x in m.groupby(by, observed=True).covered})
    c = model.covers(days, g, st)
    print(f"by team (games, covered, rate shrunk by COVER_K {model.COVER_K}):",
          {t: (x["games"], round(x["covered"] / x["games"], 2), round(x["f"], 2)) for t, x in sorted(c.items(), key=lambda x: x[1]["f"])})
    Ks, err = (0, 5, 10, 15, 20, 25, 30, 40, 60, 80), {}
    for s in pd.date_range("2026-11-01", pd.Timestamp(m.day.max()) - pd.Timedelta(days=7)).strftime("%Y-%m-%d"):
        a, b = m[m.day <= s].groupby("team").covered.agg(["sum", "size"]), m[m.day > s].groupby("team").covered.agg(["mean", "size"])
        a = a.reindex(b.index).fillna(0)
        for K in (*Ks, None):
            pred = model.FILL if K is None else (a["sum"] + K * model.FILL) / (a["size"] + K)
            e = err.setdefault(K, [0.0, 0.0])
            e[0], e[1] = e[0] + float(((pred - b["mean"]) ** 2 * b["size"]).sum()), e[1] + float(b["size"].sum())
    one = err[None][0] / err[None][1]
    print(f"held out (each split predicts the days after it), squared error: one rate {one:.4f};",
          {K: f"{e / n:.4f} ({100 * (1 - e / n / one):+.0f}%)" for K, (e, n) in err.items() if K is not None})

def league():
    """The real league's weeks, end to end (Nov 9): every snapshot pulled before its day's first tip-off, as the app
    stood then (box scores before that day, the day before's last injury feed, that day's ESPN projections): each
    team's rest of the week (week_vec on _week_side, This week's numbers) against what it really banked by the week's
    last snapshot (through the day before that one's `from`), and the category odds against the real results. The
    simulated leagues (python backtest.py) never stream, set lineups or use IL slots; these teams do.
    Prints actual / predicted per stat, the misses over the model's own sd (mean 0 and sd 1 when DISPERSION and
    SCHED_CV fit real teams), and the odds' log loss against what calibrated odds would score. Nov 9, weeks 2-3 (132
    team-days, 11 snapshots): totals within 2% but FTM +5%, BLK -5% and TO +6%, Yahoo's games played +6% (streams);
    sd 0.8-1.3 (John Ball's two unset nights in it); log loss 0.377 against 0.415 expected, so no sign the odds are
    too sure on real teams. Two weeks: rerun as snapshots pile up.
    Each league is model.replay()'s, the one data/history.jsonl's rows come from (Q33). Then each finished week's call
    (its first snapshot, model.finished()'s rule) on all six matchups against how the week ended (Yahoo's final score
    where a snapshot lists it, else the box-score finals of model.history()), as League's Season so far counts them,
    and that count from data/history.jsonl beside it: they must agree."""
    from datetime import date, timedelta
    import yahoo
    snaps = [(f, s) for f in map(str, model.snapshots())
             if (s := yahoo.parse_text(open(f, encoding="utf-8").read())).get("pulled") and s.get("week") and s.get("from")]
    # Dec 14: the API pulls too (each day's latest, since Nov 23; a day the text snapshots cover keeps the text one):
    # every one for the week finals (week 6's is filed on a pull: it raised StopIteration), the rest of week only from
    # those pulled before any game tipped (no `matchup.held`: Nov 26, Dec 9, Dec 14 so far), since a day's latest pull is mostly after tip-off
    seen = {s["pulled"][:10] for _, s in snaps}
    pulls = [(f, s) for f in map(str, model.pulls()) if (s := model.read_snap(f)).get("pulled") and s.get("week")
             and s.get("from") and s["pulled"][:10] not in seen]
    every = snaps + pulls
    snaps += [(f, s) for f, s in pulls if not ((s.get("matchup") or {}).get("held") or {}).get("teams")]
    day = lambda d, n: (date.fromisoformat(d) + timedelta(n)).isoformat()
    vec = lambda tot: np.array([float(tot.get(c, 0)) for c in model.RAW])
    names = lambda ps: {p["name"] for p in ps}
    rows, cats = [], []
    for f0, s0 in snaps:
        d = s0["from"]
        _, s1 = max((x for x in snaps if x[1]["week"] == s0["week"]), key=lambda x: x[1]["from"])
        end = min(day(s1["from"], -1), s0["week"]["end"])
        if s0["pulled"][:10] != d or end < d:
            continue
        lg = model.replay(f0, end)
        same = {t: max(s1["teams"], key=lambda u: len(names(p) & names(s1["teams"][u]))) for t, p in s0["teams"].items()}
        tot1, sf = {t: x for pr in s1["matchups"] for t, x in pr["totals"].items()}, lg._so_far()
        ok = [t for t in lg.rosters if t in sf and same[t] in tot1]
        left = {t: lg._rest(t) for t in ok}  # their lineup habit in (Y5)
        g0, g1 = ({t: g["played"] for pr in s["matchups"] for t, g in pr.get("games", {}).items()} for s in (s0, s1))
        for t in ok:
            var = np.array([model.DISPERSION.get(c, np.nan) for c in model.RAW]) * left[t] + (model.SCHED_CV * left[t]) ** 2
            rows.append({"day": d, "team": t, "pred": left[t], "act": vec(tot1[same[t]]) - vec(sf[t]), "sd": np.sqrt(var),
                         "games": (sum(lg.starts(*lg._week_side(t), plays=True).values()), g1.get(same[t], np.nan) - g0.get(t, np.nan))})
        for a, b in (pr["teams"] for pr in s0["matchups"] if all(t in ok for t in pr["teams"])):
            p = model.cat_probs(left[a], left[b], model.CATS, vec(sf[a]), vec(sf[b]))
            cats += zip(p, outcome(vec(tot1[same[a]]), vec(tot1[same[b]])))
    P, A, SD, G = (np.array([r[k] for r in rows]) for k in ("pred", "act", "sd", "games"))
    with np.errstate(invalid="ignore", divide="ignore"):
        Z = np.where(SD > 0, (A - P) / np.where(SD > 0, SD, 1), np.nan)  # a team-day with nothing left to play has no sd
    print(f"\n== the real league: {len(rows)} team-days from {len({r['day'] for r in rows})} pre-tip snapshots ==")
    print(f"rest of week, actual / predicted: games {np.nansum(G[:, 1]) / G[:, 0].sum():.3f}  "
          + "  ".join(f"{c} {a / p:.3f}" for c, a, p in zip(model.RAW, A.sum(0), P.sum(0))))
    print("misses over the model's sd, mean / sd: " + "  ".join(
        f"{c} {np.nanmean(Z[:, i]):+.2f} / {np.nanstd(Z[:, i]):.2f}" for c in model.COUNTING for i in [model.RAW.index(c)]))
    # by team (Nov 17, Martin: "most managers in my league only do adds for long term"): the model streams another team
    # only into an open spot, so a team that streams by swapping should bank more than predicted
    print("by team, actual / predicted (team-days): games, PTS, REB")
    for t in sorted({r["team"] for r in rows}):
        i = [j for j, r in enumerate(rows) if r["team"] == t]
        print(f"  {t:24} ({len(i):2})  {np.nansum(G[i, 1]) / G[i, 0].sum():.3f}  " + "  ".join(
            f"{A[i, model.RAW.index(c)].sum() / P[i, model.RAW.index(c)].sum():.3f}" for c in ("PTS", "REB")))
    p, y = np.clip(np.array([c[0] for c in cats]), 1e-6, 1 - 1e-6), np.array([c[1] for c in cats])
    print(f"category odds ({len(p)}):", {k: round(v, 4) for k, v in score(p, y).items()},
          f"calibrated odds would score {float(-(p * np.log(p) + (1 - p) * np.log(1 - p)).mean()):.4f};", calibration(p, y, 5))
    # Q33: each finished week's call, replayed here, on all six matchups (League's Season so far, from the history file)
    weeks = {}
    for f, s in snaps:
        weeks.setdefault(s["week"]["week"], []).append((f, s))
    later = max(weeks)
    finals = {r["final"]: r for r in model.history_rows() if "final" in r}
    names = lambda ps: {p["name"] for p in ps}
    results = [x for _, s in snaps for x in s.get("results", ())]
    ms, cs = [], []
    for w, fs in sorted(weeks.items()):
        if w == later and w not in finals:
            continue  # still on
        first = min(s["from"] for _, s in fs)
        f0, s0 = max(((f, s) for f, s in fs if s["from"] == first), key=lambda x: x[1]["pulled"])
        if w not in finals:
            print(f"  week {w}: no final in data/history.jsonl (python model.py recap writes it)")
            continue
        fin = finals[w]
        s1 = next(s for f, s in every if f.endswith(fin["file"]))
        same = {t: max(s1["teams"], key=lambda u: len(names(ps) & names(s1["teams"][u]))) for t, ps in s0["teams"].items()}
        tot = {t: np.array([x[c] for c in model.RAW]) for t, x in fin["totals"].items()}
        for pr in model.replay(f0).record()["pairs"]:
            a, b = pr["teams"]
            res = outcome(tot[same[a]], tot[same[b]])
            # Yahoo's final score, under the name either snapshot gave each team (renames: John Basketball, Big Tuo)
            al = lambda t: {t.lower(), same[t].lower()}
            y = next((x["score"] if x["teams"][0].lower() in al(a) else x["score"][::-1] for x in results if x["week"] == w
                      and {n.lower() for n in x["teams"]} & al(a) and {n.lower() for n in x["teams"]} & al(b)), None)
            won = model._won(res) if y is None else 1.0 if y[0] > y[1] else 0.0 if y[0] < y[1] else 0.5
            ms.append((pr["win"] / 100, won))
            cs += [(pr["odds"][c] / 100, float(r)) for c, r in zip(model.CATS, res)]
    rec, hist = {"matchups": model.calls(ms), "cats": model.calls(cs)}, model.season_record(model.history_rows())
    for k in ("matchups", "cats"):
        print(f"each week's call, {k}: favourites won {rec[k]['won']:g} of {rec[k]['n']} (expected {rec[k]['expected']}): "
              + ", ".join(f"{b['bin']} {b['won']:g} of {b['n']}" for b in rec[k]["bins"])
              + ("; data/history.jsonl the same" if rec[k] == hist[k] else f"; data/history.jsonl DIFFERS: {hist[k]}"))


OFFER_RUNS = {"shipped": {}, "no A9c": {"ROS_BACK": False}, "ROS_WEIGHT 0.25": {"ROS_WEIGHT": 0.25},
              "ROS_WEIGHT 0": {"ROS_WEIGHT": 0}, "CHASE 5": {"CHASE": 5}, "CHASE 5, ROS_WEIGHT 0": {"CHASE": 5, "ROS_WEIGHT": 0}}


def offers():
    """A9c / M6: the trade market (League.market) against the league's real answers. Each one priced on the snapshot of
    its day (model.replay(), today's draft put on text snapshots): an offer to Martin is a yes from the team that sent
    it, one Martin sent that was turned down a no from the team he sent it to (pending ones are left out), and a trade
    made or vetoed in the league a yes from both sides. A yes reads right when the market gap from the side saying it
    is no worse than fair's -15%, a no when it is; a trade when |gap| <= 15. Plain packages (package()), no drops or
    open spots, and no fit (accept()'s their_net), so it checks the market alone. ~10 s."""
    import contextlib, io, json
    from datetime import datetime
    from pathlib import Path
    snaps, league = Path("snapshots"), json.loads((model.DATA / "league.json").read_text(encoding="utf-8"))
    ev = [(o["sent"][:10], o["team"], o["give"], o["get"], "yes" if o.get("by") == "them" else "no")
          for o in json.loads((model.DATA / "offers.json").read_text(encoding="utf-8"))
          if (o["outcome"] == "yes") == (o.get("by") == "them") and o["outcome"]]
    ev += [(datetime.fromtimestamp(t["ts"]).date().isoformat(), t["to"], t["give"], t["get"], "both")
           for t in league["trades"] if t["status"] in ("successful", "vetoed")]
    files = sorted([*snaps.glob("mchc-fantasy-snapshot-*.txt"), *snaps.glob("yahoo-*.json")],
                   key=lambda p: (p.stem[-10:], p.suffix == ".json"))
    at = lambda day: ([p for p in files if p.stem[-10:] <= day] or files[:1])[-1]
    lgs = {}
    for p in {at(e[0]) for e in ev}:
        with contextlib.redirect_stdout(io.StringIO()):
            lgs[p] = model.replay(p)
        lgs[p].snap["draft"] = league["draft"]  # the draft never changes; text snapshots don't carry it
    def gaps(**kw):
        old = {k: getattr(model, k) for k in kw}
        vars(model).update(kw)
        out = []
        for day, _, gets, gives, _ in ev:
            lg = lgs[at(day)]
            lg.__dict__.pop("market", None)
            a, b = (model.package([lg.market.value[lg.find(n)] for n in ns]) for ns in (gets, gives))
            out.append(100 * (a - b) / max(a, b, 1))
        vars(model).update(old)
        for lg in lgs.values():
            lg.__dict__.pop("market", None)
        return out
    G = {name: gaps(**kw) for name, kw in OFFER_RUNS.items()}
    ok = lambda e, g: abs(g) <= -model.TIERS["fair"][2] if e[4] == "both" else (g >= -model.TIERS["fair"][3]) == (e[4] == "yes")
    for name, gs in G.items():
        r = [ok(e, g) for e, g in zip(ev, gs)]
        part = lambda s: f"{sum(x for e, x in zip(ev, r) if e[4] == s)}/{sum(e[4] == s for e in ev)}"
        both = sorted(abs(g) for e, g in zip(ev, gs) if e[4] == "both")
        print(f"{name:22s} right {sum(r)}/{len(r)}: offers to Martin (yes) {part('yes')}, Martin's turned down (no) "
              f"{part('no')}, league trades {part('both')}, their median |gap| {both[len(both) // 2]:.0f}%")
    print("\nMarket gap (%) from the side answering:\n" + "day        said team           gets / gives".ljust(92)
          + "".join(n[:11].rjust(12) for n in G))
    for i, e in enumerate(ev):
        print(f"{e[0]} {e[4]:4s} {e[1][:14]:14s} {', '.join(e[2])[:34]} / {', '.join(e[3])[:30]}".ljust(92)
              + "".join(f"{G[n][i]:+12.0f}" for n in G))


def habits():
    """Y5 (Nov 24; folds in M31): each team's habits on Yahoo's daily lineups (yahoo.lineups(): every team's slots on
    every past day, and the season's add / drop log) against the box scores, then This week's opponent side with and
    without them, scored on this league's finished weeks.
    The table, per team over every day with games: starting slot-days left empty, holding a player with no game, or
    one whose team played and he sat; starts lost a day (the best lineup of its active players who played, lineup(),
    minus the starters who played: what _subs() assumes, against what it banked); banked / best (model.habits()'s
    rate, unset days left out; `unset` counts them); how often its starters who played equal the per-game guess
    (_lineup() on the active players who played, each day's values from the latest replay; _counted()'s rule on a day
    after the pull); adds a week and the share dropped within 7 days (streams), weeks 1-5.
    Then every pre-tip snapshot of a finished week from week 2 (model.replay()), each team's rest of the week against
    what it really banked (its starters who played each day to the week's end): shipped (week_vec on _week_side, no
    habit), `habit` (x habits()' factor fitted with the week left out, keyed by the snapshot day's rosters), `habit as
    replayed` (lg._rest(): the day before the snapshot, what the app would have said), `stream` (+ (its share of
    starts from players added that week - the league's) x the rest of the week's starts x the waiver level's line, while
    it has adds left; fitted with the week left out). Your team is never changed (This week plans it). Scores: z^2 over
    the counting stats (the model's sd), |PTS| a team-day, category and matchup log loss on every matchup, each with the
    change from shipped and its se (by team-week / matchup-week). Nov 24 (weeks 2-5, 25 snapshots): Y5's numbers.
    ponytail: 4 finished weeks; rerun as they pile up"""
    import json
    from datetime import datetime
    from zoneinfo import ZoneInfo
    c = json.loads(model.LINEUPS.read_text(encoding="utf-8"))
    days, lg_json = c["days"], json.loads((model.DATA / "league.json").read_text(encoding="utf-8"))
    slots, sched = lg_json["settings"]["slots"], lg_json["schedule"]
    week = lambda d: next((w["week"] for w in sched if w["start"] <= d <= w["end"]), 0)
    span = {w["week"]: (w["start"], w["end"]) for w in sched}
    g = model.gamelogs(model.CUR)
    g = g.assign(d=g.GAME_DATE.dt.strftime("%Y-%m-%d"))
    box = {d: x.set_index("key") for d, x in g.groupby("d")}
    plays = {t: set(x) for t, x in json.loads((model.DATA / f"schedule_{model.CUR}.json").read_text(encoding="utf-8")).items()}
    team_on = g.sort_values("d").groupby("key")[["d", "TEAM_ABBREVIATION"]].apply(lambda x: list(zip(x.d, x.TEAM_ABBREVIATION))).to_dict()
    ET, added = ZoneInfo("America/New_York"), {}
    for m in c["moves"]:
        if m["add"]:
            added.setdefault((m["team"], model.norm(m["add"])), []).append(datetime.fromtimestamp(m["ts"], ET).date().isoformat())
    # every pre-tip snapshot of a finished week (its end on file), as the app stood then
    last, snaps = max(days), []
    for f in model.snapshots():
        s = model.read_snap(f)
        if s.get("week") and s.get("pulled", "")[:10] == s.get("from") and 2 <= s["week"]["week"] and s["week"]["end"] <= last:
            snaps.append((f, s, model.replay(f)))
    vals = [(s["from"], lg._value) for _, s, lg in snaps]
    # each team-day: what it banked, the best it could have, and why not
    T = []
    for d, teams in days.items():
        if (bx := box.get(d)) is None:
            continue
        v = next((x for dd, x in reversed(vals) if dd <= d), vals[0][1])
        for t, ps in teams.items():
            act = [(model.norm(n), {x for x in pos.split(",") if x}, slot, nba) for n, nba, pos, slot in ps if slot not in model.IL_SLOTS]
            st, pl = [p for p in act if p[2] != "BN"], [p for p in act if p[0] in bx.index]
            has = lambda p: p[0] in bx.index or d in plays.get(next((x for dd, x in reversed(team_on.get(p[0], ())) if dd <= d), p[3]), ())
            by = sorted(pl, key=lambda p: v.get(p[0], -9e9), reverse=True)
            guess = {by[j][0] for j in model.lineup(slots, [p[1] for p in by]).values()}
            banked = [p[0] for p in st if p[0] in bx.index]
            T.append({"team": t, "day": d, "week": week(d), "empty": len(slots) - len(st), "nogame": sum(not has(p) for p in st),
                      "sat": sum(has(p) and p[0] not in bx.index for p in st), "banked": len(banked), "unset": not st,
                      "best": len(model.lineup(slots, [p[1] for p in pl])), "match": guess == set(banked),
                      "stream": sum(any(span[week(d)][0] <= a <= d for a in added.get((t, k), ())) for k in banked),
                      "line": bx.loc[banked, model.RAW].sum().to_numpy(float) if banked else np.zeros(len(model.RAW))})
    T = pd.DataFrame(T)
    A = pd.DataFrame([{**m, "week": week(datetime.fromtimestamp(m["ts"], ET).date().isoformat())} for m in c["moves"] if m["add"]])
    A["stream"] = [any(x["team"] == m.team and x["drop"] == m.add and 0 < x["ts"] - m.ts <= 7 * 86400 for x in c["moves"])
                   for m in A.itertuples()]
    done = sorted(w for w in set(T.week) if span[w][1] <= last)
    A = A[A.week.isin(done)]
    print(f"\n== each team's habits: Yahoo's daily lineups {min(days)} to {last}, {len(T)} team-days with games ==")
    print("% of starting slot-days empty / no game / sat; starts lost a day; banked of the best lineup's starts (unset days out);"
          " lineup = the per-game guess; adds a week (weeks " + f"{done[0]}-{done[-1]}" + "), most in a week, share streamed")
    for t, x in [*T.groupby("team"), ("league", T)]:
        a, n, k = (A if t == "league" else A[A.team == t]), len(x) * len(slots), x[~x.unset]
        print(f"  {t:20} {len(x):3}  {100 * x["empty"].sum() / n:4.1f} / {100 * x.nogame.sum() / n:4.1f} / {100 * x.sat.sum() / n:4.1f}"
              f"  lost {(x.best - x.banked).mean():.2f}  banked {100 * k.banked.sum() / k.best.sum():5.1f}% (unset {int(x.unset.sum())})"
              f"  guess {100 * x.match.mean():3.0f}%  adds {len(a) / len(done) / (12 if t == 'league' else 1):.1f}"
              f" (max {a.groupby(['team', 'week']).size().max() if len(a) else 0})  streamed {100 * a.stream.mean() if len(a) else 0:3.0f}%")
    # the replay: each team's rest of the week against what it banked
    line = {(r.team, r.day): r.line for r in T.itertuples()}
    names = lambda ps: {model.norm(p[0] if isinstance(p, list) else p["name"]) for p in ps}
    R = []
    for f, s, lg in snaps:
        d, end, day = s["from"], s["week"]["end"], days[s["from"]]
        same = {t: max(day, key=lambda u: len(names(ps) & names(day[u]))) for t, ps in s["teams"].items()}
        sf, cap = lg._so_far(), lambda t: lg.adds(t)
        lvl = lg.p_week.reindex([k for k in lg.level_keys if k in lg.p_week.index])[model.RAW].mean().to_numpy(float)
        for t in (t for t in lg.rosters if t in sf):
            side = lg._week_side(t)
            R.append({"file": f.name, "week": s["week"]["week"], "team": same[t], "me": t == lg.me, "P": lg.week_vec(*side),
                      "live": lg._rest(t), "S": sum(lg.starts(*side, plays=True).values()), "level": lvl,
                      "left": (cap(t) or {}).get("left", 1), "sofar": np.array([float(sf[t].get(x, 0)) for x in model.RAW]),
                      "act": sum((line.get((same[t], x), 0) for x in model.span(d, end)), np.zeros(len(model.RAW))),
                      "opp": next((same[u] for pr in s["matchups"] for u in pr["teams"] if t in pr["teams"] and u != t), None)})
    print(f"\n== the opponent's rest of This week, {len(R)} team-days from {len(snaps)} pre-tip snapshots, weeks "
          f"{min(r['week'] for r in R)}-{max(r['week'] for r in R)}; each week left out of the fit ==")
    CNT, PTS = [model.RAW.index(x) for x in model.COUNTING], model.RAW.index("PTS")
    sd = lambda P: np.sqrt(np.array([model.DISPERSION.get(x, np.nan) for x in model.RAW]) * P + (model.SCHED_CV * P) ** 2)
    rules = ("shipped", "habit", "habit as replayed", "stream")
    got = {n: {"z2": [], "pts": [], "cat": [], "match": [], "t": [], "m": []} for n in rules}
    for w in sorted({r["week"] for r in R}):
        lo, hi = span[w]
        fit = model.habits({d: x for d, x in days.items() if not lo <= d <= hi}, g, slots)
        x = T[(T.week != w) & ~T.unset]
        sig = (x.groupby("team").stream.sum() / (x.banked - x.stream).groupby(x.team).sum()).to_dict()
        s_bar = x.stream.sum() / (x.banked - x.stream).sum()
        rs = [r for r in R if r["week"] == w]
        for n in rules:
            Q = {(r["file"], r["team"]): r["P"] if r["me"] or n == "shipped" else r["live"] if n == "habit as replayed" else
                 r["P"] * fit.get(r["team"], {}).get("f", 1.0) if n == "habit" else
                 r["P"] + (sig.get(r["team"], s_bar) - s_bar) * r["S"] * r["level"] * (r["left"] > 0) for r in rs}
            for r in rs:
                q, a = Q[r["file"], r["team"]], r["act"]
                if not r["me"]:
                    with np.errstate(invalid="ignore", divide="ignore"):
                        got[n]["z2"].append(float(np.nanmean(((a - q) / sd(q))[CNT] ** 2)))
                    got[n]["pts"].append(float(abs(a - q)[PTS]))
                    got[n]["t"].append(f"{r['team']} {w}")
                o = next((y for y in rs if y["file"] == r["file"] and y["team"] == r["opp"]), None)
                if o is None or r["team"] > o["team"]:
                    continue
                p = model.cat_probs(q, Q[o["file"], o["team"]], model.CATS, r["sofar"], o["sofar"])
                y = model.outcome(r["sofar"] + r["act"], o["sofar"] + o["act"])
                pc, m = np.clip(p, 1e-6, 1 - 1e-6), float(np.clip(model.match_prob(p, model.CATS, model.WEEK_LOAD), 1e-6, 1 - 1e-6))
                got[n]["cat"].append(float(-(y * np.log(pc) + (1 - y) * np.log(1 - pc)).mean()))
                got[n]["match"].append(-(model._won(y) * np.log(m) + (1 - model._won(y)) * np.log(1 - m)))
                got[n]["m"].append(f"{sorted((r['team'], o['team']))} {w}")
    base = got["shipped"]
    print(f"  {'':18} {'z^2':>22} {'|PTS| a team-day':>22} {'category log loss':>24} {'matchup log loss':>24}")
    for n in rules:
        out = f"  {n:18}"
        for k, cl in (("z2", "t"), ("pts", "t"), ("cat", "m"), ("match", "m")):
            v, b = np.array(got[n][k]), np.array(base[k])
            dd = pd.Series(v - b).groupby(got[n][cl]).sum()
            out += f" {v.mean():7.4f} {(v - b).mean():+.4f} ({dd.std(ddof=1) * np.sqrt(len(dd)) / len(v):.4f})"
        print(out)
    by = pd.DataFrame({"week": [int(x.rsplit(" ", 1)[1]) for x in base["t"]], "d": np.array(got["habit"]["pts"]) - np.array(base["pts"])})
    print("  habit's |PTS| change by week left out: " + ", ".join(f"{w} {x:+.2f}" for w, x in by.groupby("week").d.mean().items()))


def replacement(H=7, NS=(1, 3, 5, 10, 20)):
    """A9d #3 (Nov 25): the waiver level (_waiver_level(): the 5 best healthy free agents by value, behind replacement(),
    League.level and FILL's line) on the real league. Each day's last snapshot (model.replay()) with H days of box scores
    after it: the best N healthy free agents' value (per-game z-sum on that day's pool) and week (League.week, avail and
    GAMES_WEEK in) against what they really did over the next H days. Then every add in the league (yahoo_lineups.json's
    moves) on the day before's last snapshot: his rank among those free agents, his value and his next H days (from the
    day after the add) against the level then. Nov 25 (22 days, 53 adds): numbers in ROADMAP A9.
    ponytail: overlapping H-day windows, a 7-day per-game z-sum is noisy; rerun as adds pile up"""
    import contextlib, io, json
    from datetime import date, datetime, timedelta
    from zoneinfo import ZoneInfo
    day = lambda d, n: (date.fromisoformat(d) + timedelta(n)).isoformat()
    g = model.gamelogs(model.CUR)
    g = g.assign(d=g.GAME_DATE.dt.strftime("%Y-%m-%d"))
    last, snaps = g.d.max(), {}
    for f in sorted([*model.snapshots(), *model.pulls()], key=lambda p: (p.stem[-10:], p.suffix == ".json")):
        if (s := model.read_snap(f)).get("from"):
            snaps[s["from"]] = f  # the day's last
    ET = ZoneInfo("America/New_York")
    adds = [(datetime.fromtimestamp(m["ts"], ET).date().isoformat(), m["team"], model.norm(m["add"]))
            for m in json.loads(model.LINEUPS.read_text(encoding="utf-8"))["moves"] if m["add"]]
    R, A = [], []
    for d, f in sorted(snaps.items()):
        if day(d, H - 1) > last:
            continue
        with contextlib.redirect_stdout(io.StringIO()):
            lg = model.replay(f)
        v = lg.value()
        order = v.reindex([k for k in lg.fa if lg.meta.get(k, {}).get("status", "") not in model.OUT and k in v.index]).sort_values(ascending=False).index.tolist()
        z = lambda pg: model.zscores(pg, lg.teams_n * lg.roster_n, ref=lg.p)[lg.cats].sum(axis=1)
        real = lambda ks, d0: g[(g.d >= d0) & (g.d <= day(d0, H - 1)) & g.key.isin(ks)]
        lvl = v[order[:5]].mean(), lg.week.reindex(order[:5])[model.RAW].mean().to_numpy(float)
        for n in NS:
            x = real(order[:n], d)
            R.append({"d": d, "N": n, "pv": float(v[order[:n]].mean()), "rv": float(z(x.groupby("key")[["MIN"] + model.RAW].mean()).mean()),
                      "pw": lg.week.reindex(order[:n])[model.RAW].mean().to_numpy(float), "games": len(x) / n,
                      "rw": x.groupby("key")[model.RAW].sum().reindex(order[:n]).fillna(0).mean().to_numpy(float)})
        for a, t, k in adds:
            if d == max((x for x in snaps if x < a), default=None) and day(a, H) <= last and k in order:
                x = real([k], day(a, 1))
                A.append({"team": t, "rank": order.index(k) + 1, "pv": float(v[k]), "lv": float(lvl[0]), "lw": lvl[1], "games": len(x),
                          "rv": float(z(x.groupby("key")[["MIN"] + model.RAW].mean()).iloc[0]) if len(x) else np.nan,
                          "rw": x[model.RAW].sum().to_numpy(float)})
    R, A = pd.DataFrame(R), pd.DataFrame(A)
    C = [model.RAW.index(c) for c in ("PTS", "REB", "AST", "FG3M", "STL", "BLK", "TOV")]
    ratio = lambda Q, P: " ".join(f"{model.RAW[i]} {Q[:, i].sum() / P[:, i].sum():.2f}" for i in C)
    print(f"\n== the waiver level on the real league: {R.d.nunique()} days {R.d.min()} to {R.d.max()}, the next {H} days ==")
    print("best N healthy free agents: value predicted / real (se by day), games, real / predicted week")
    for n, x in R.groupby("N"):
        e = (x.rv - x.pv).dropna()
        print(f"  top {n:2}: {x.pv.mean():+.2f} / {x.rv.mean():+.2f} ({e.std() / np.sqrt(len(e)):.2f})  games {x.games.mean():.2f}  "
              + ratio(np.vstack(x.rw), np.vstack(x.pw)))
    r = A["rank"]
    print(f"{len(A)} adds: rank among healthy free agents median {r.median():g} (quartiles {r.quantile(.25):g}-{r.quantile(.75):g}),"
          f" top 5 {(r <= 5).mean():.0%}, top 20 {(r <= 20).mean():.0%}; value predicted {A.pv.mean():+.2f}, real {A.rv.mean():+.2f}"
          f" (level then {A.lv.mean():+.2f}); games {A.games.mean():.2f}; real week / level's: " + ratio(np.vstack(A.rw), np.vstack(A.lw)))
    for b, x in A.groupby(pd.cut(r, [0, 5, 20, 999], labels=["1-5", "6-20", "21+"]), observed=True):
        print(f"  ranked {b:5} {len(x):3} adds: value predicted {x.pv.mean():+.2f}, real {x.rv.mean():+.2f}")
    print("by team (adds, median rank): " + ", ".join(f"{t} {len(x)} / {x['rank'].median():g}" for t, x in A.groupby("team")))


def surplus(seasons=("2022-23", "2023-24", "2024-25", "2025-26"), leagues=5):
    """A9d #4 (Nov 25): does a rostered player's edge over the best free agent last, as _surplus() charges it (every
    week left at full weight, playoffs too)? Each season's drafted leagues (draft()); each Monday every team swaps its
    weakest for the best free agent when he projects better (so the pool thins as a real one does), then every
    rostered player's projected week over the best free agent's (projections(), GAMES_WEEK x avail x line, scored
    linearly: each stat over its pool sd per game, FG% / FT% as makes over the pool rate) against the real gap in each
    later week, the best free agent re-picked each Monday. Real / projected by weeks ahead, by season, regular vs the
    last 3 (playoff) weeks, and for each team's 3 cheapest. Nov 25: numbers in ROADMAP A9. ~3 s.
    ponytail: one greedy swap a team a week, no streams, no IL slots; one best free agent per league carries the noise"""
    rows = []
    for s in seasons:
        use(s)
        g, base, pre, keys, weeks, actual, *_ = season_setup()
        L = {w: projections(g, base, pre, keys, w) for w in weeks}
        pool, W = L[0][0].dropna(subset=["MIN"]).nlargest(TEAMS * ROSTER, "MIN"), np.zeros(len(model.RAW))
        for m, a in (("FGM", "FGA"), ("FTM", "FTA")):
            r = pool[m].sum() / pool[a].sum()
            sd = (pool[m] - r * pool[a]).std()
            W[model.RAW.index(m)] += 1 / sd
            W[model.RAW.index(a)] -= r / sd
        for c in model.COUNTING:
            W[model.RAW.index(c)] += (-1 if c == "TOV" else 1) / pool[c].std()
        sp = {w: model.GAMES_WEEK * a * (l[model.RAW].to_numpy() @ W) for w, (l, a) in L.items()}
        sa, last, idx = {w: actual[w] @ W for w in weeks}, max(weeks), {k: i for i, k in enumerate(keys)}
        for seed in range(leagues):
            R = [[idx[k] for k in t] for t in draft(L[0][0], seed)]
            fa, best, here = set(range(len(keys))) - {i for t in R for i in t}, {}, []
            for w in weeks:
                for t in R:
                    lo, hi = min(t, key=lambda i: sp[w][i]), max(fa, key=lambda i: sp[w][i])
                    if sp[w][hi] > sp[w][lo]:
                        t[t.index(lo)] = hi
                        fa = (fa - {hi}) | {lo}
                best[w] = max(fa, key=lambda i: sp[w][i])
                if 2 <= w < last - 2:
                    here += [(w, x, r, sp[w][x] - sp[w][best[w]]) for t in R for r, x in enumerate(sorted(t, key=lambda i: sp[w][i]))]
            rows += [{"season": s, "rank": r, "s0": s0, "j": v - m, "po": v >= last - 2, "real": sa[v][x] - sa[v][best[v]]}
                     for m, x, r, s0 in here for v in range(m + 1, last + 1)]
    E = pd.DataFrame(rows)
    E = E[E.s0 > 0]
    f = lambda x: f"{x.real.mean() / x.s0.mean():.2f}"
    b = pd.cut(E.j, [0, 2, 6, 12, 30], labels=["1-2", "3-6", "7-12", "13+"])
    print(f"\n== a rostered player's edge over the best free agent, projected vs real: {len(E)} player-weeks, {leagues} leagues a season ==")
    print("real / projected by weeks ahead: " + "  ".join(f"{k} {f(x)}" for k, x in E.groupby(b, observed=True))
          + f";  regular weeks {f(E[~E.po])}, last 3 {f(E[E.po])}")
    for s, x in E.groupby("season"):
        print(f"  {s}: " + "  ".join(f"{k} {f(y)}" for k, y in x.groupby(b[x.index], observed=True))
              + f";  regular {f(x[~x.po])}, last 3 {f(x[x.po])}")
    sl, ic = np.polyfit(E.s0, E.real, 1)
    print(f"real = {sl:.2f} x projected {ic:+.2f} (a week, linear units); each team's 3 cheapest: projected {E[E['rank'] < 3].s0.mean():.2f},"
          f" real {E[E['rank'] < 3].real.mean():.2f}; by season " + ", ".join(f"{s} {f(x)}" for s, x in E[E['rank'] < 3].groupby("season")))


# 2026-27's season on 2025-26's NBA weeks: 20 matchups (weeks 7 and 17 run two NBA weeks, 6-7 and 16-17), then three
# one-week playoff rounds (NBA weeks 22-24, Mar 23 - Apr 12)
SPANS = [[w] for w in range(6)] + [[6, 7]] + [[w] for w in range(8, 16)] + [[16, 17]] + [[w] for w in range(18, 25)]
REGULAR_WEEKS, SEATS = 20, 8


STREAMS = ("none", "games", "value", "target", "blind", "hold-wed", "hold-thu", "hold-fri", "mix", "weak", "planner")
# how each policy streams (stream_season()): metric (games, value, cats, weak; mix = games Mon-Wed then cats), from (no
# adds before that day), timed (each swap on its best day from today, its drop and add held for it), blind (Monday's
# projection of the days gone instead of the real totals), adds (its own cap), keep (the last add kept until that day
# unless a player of yours is newly out: M17, stream held), spent (drops only players with no games left), search
# ((openings, width): the whole week's plan of up to the adds left, replanned each morning: stream beam), pool (its free
# agents: the best League.TIMED by a single timed move, None: all)
POLICY = {"none": {"adds": 0}, "games": {"metric": "games"}, "value": {"metric": "value"}, "target": {},
          "blind": {"blind": True}, "hold-wed": {"from": 2}, "hold-thu": {"from": 3}, "hold-fri": {"from": 4},
          "mix": {"metric": "mix"}, "weak": {"metric": "weak"}, "planner": {"timed": True},
          "planner-1": {"timed": True, "adds": 1}, "planner-2": {"timed": True, "adds": 2},
          "planner-3": {"timed": True, "adds": 3}, "planner-6": {"timed": True, "adds": 6},
          "spent": {"timed": True, "spent": True}, "keep-fri": {"timed": True, "keep": 4},
          "keep-sun": {"timed": True, "keep": 6}, "keep": {"timed": True, "keep": 7},
          "seq": {"search": (1, 1)}, "seq-all": {"search": (1, 1), "pool": None}, "seq8": {"search": (8, 1)},
          "beam": {"search": (8, 8)},
          # Dec 13 (Martin: "you made me waste all my adds so early on"): a 14-day matchup on 4 adds (span 2), adds kept
          # back for the second week (day 7 on) or its Thursday (day 10): strict, or released when one of yours is newly out
          "keep1-wk2": {"timed": True, "keep": 7, "strict": True}, "keep1-wk2-news": {"timed": True, "keep": 7},
          "keep2-wk2": {"timed": True, "keep": 7, "hold": 2, "strict": True},
          "keep2-wk2-news": {"timed": True, "keep": 7, "hold": 2},
          "keep2-thu2-news": {"timed": True, "keep": 10, "hold": 2}, "keep1-sun2-news": {"timed": True, "keep": 13}}
SLOTS = ["PG", "SG", "G", "SF", "PF", "F", "C", "C", "Util", "Util"]  # the real league's starters (league.json)
SLOT_MASK = [sum(1 << model.POS.index(x) for x in model.SLOT_POS.get(s, {s})) for s in SLOTS]  # positions as bits
POS_OF = [{x for i, x in enumerate(model.POS) if m >> i & 1} for m in range(32)]


def positions(keys, g):
    """Each player's positions (bits of model.POS) for SLOTS (stream pos): his Yahoo ones from the snapshots (this
    season's rosters and free agents) where listed, else the commonest set among his 5 nearest listed players that
    season by per-36 AST, REB, BLK and 3PM (box scores carry none). Left out and guessed this way, listed players' G / F / C
    eligibility comes out exactly right 53-64% of the time, shares one of them 90-95%, the exact set 39-51% (Nov 23,
    2022-23 to 2025-26). ponytail: 2026-27's Yahoo positions stand in for each past season's."""
    import yahoo
    known = {}
    for f in model.snapshots():
        s = yahoo.parse_text(open(f, encoding="utf-8").read())
        for p in [q for ps in s.get("teams", {}).values() for q in ps] + s.get("free_agents", []):
            if p.get("pos"):
                known[model.norm(p["name"])] = sum(1 << model.POS.index(x) for x in p["pos"].split(",") if x in model.POS)
    t = g.groupby("key")[["MIN", "AST", "REB", "BLK", "FG3M"]].sum()
    z = t[["AST", "REB", "BLK", "FG3M"]].div(t.MIN.clip(lower=1), axis=0)
    z = ((z - z.mean()) / z.std()).to_numpy()
    lab = np.array([i for i, k in enumerate(t.index) if k in known and t.MIN.iloc[i] >= 100])
    out = {}
    for i, k in enumerate(t.index):
        near = [known[t.index[j]] for j in lab[np.argsort(((z[lab] - z[i]) ** 2).sum(1))[:5]]]
        out[k] = known.get(k, max(near, key=lambda m: (near.count(m), -near.index(m))))
    return np.array([out.get(k, 0) for k in keys])  # 0: no games, fits anywhere (lineup()'s empty set)


def lineup_of(G, pos, memo=None):
    """{slot: player} for the day's starters from G (players with a game, best first): the 10 best, or lineup() on
    SLOTS with positions."""
    if pos is None:
        return dict(enumerate(G[:10]))
    k = tuple(G)
    if memo is None or k not in memo:
        held = model.lineup(SLOTS, [POS_OF[pos[x]] for x in G])
        v = {i: G[j] for i, j in held.items()}
        if memo is None:
            return v
        memo[k] = v
    return memo[k]


def reach(m, who, pos, zv):
    """One more player with positions m beside the starters who ({slot: player}): (an open slot he can reach along an
    alternating path, the worst starter such a path reaches or None)."""
    seen, todo, low = set(), [i for i, s in enumerate(SLOT_MASK) if not m or m & s], None
    while todo:
        i = todo.pop()
        if i in seen:
            continue
        seen.add(i)
        if i not in who:
            return True, None
        c = who[i]
        low = c if low is None or zv[c] < zv[low] else low
        todo += [j for j, s in enumerate(SLOT_MASK) if j not in seen and (not pos[c] or pos[c] & s)]
    return False, low


def stream_delta(G, y, X, has, zv, E, p, pos=None, memo=None):
    """One day's change from swapping y for each free agent in X (G: the day's players with a game, best first; has:
    which of X play that day) -> (the starters' expected line (len(X), RAW), their expected starts (len(X))). No
    positions: the 10 best start, so x starts if he beats the 10th once y is gone. Positions: the starters are lineup()'s,
    a matroid's greedy basis, so x starts if an open slot is reachable from his slots along an alternating path (nobody
    sits), else if he beats the worst starter such a path reaches (who sits). stream_check() tests both."""
    S0 = list(lineup_of(G, pos, memo).values())
    Gy = [k for k in G if k != y]
    who = lineup_of(Gy, pos, memo)
    S = list(who.values())
    if pos is None:
        room = np.full(len(X), len(S) < 10)
        low = np.full(len(X), -1 if len(S) < 10 else S[-1])
    else:
        u, inv = np.unique(pos[X], return_inverse=True)
        r = [reach(m, who, pos, zv) for m in u]
        room, low = np.array([a for a, _ in r])[inv], np.array([-1 if b is None else b for _, b in r])[inv]
    on = has & (room | (low >= 0) & (zv[X] > zv[np.maximum(low, 0)]))
    out = (on & ~room)[:, None]
    dE = E[S].sum(0) - E[S0].sum(0) + on[:, None] * E[X] - out * E[np.maximum(low, 0)]
    dg = p[S].sum() - p[S0].sum() + on * p[X] - out[:, 0] * p[np.maximum(low, 0)]
    return dE, dg


def stream_check(trials=400):
    """stream_delta() against the starters recomputed with the swap made, without and with positions, on random days
    (y with or without a game that day, fewer or more than 10 playing)."""
    rng, R = np.random.default_rng(1), len(model.RAW)
    masks = [1, 3, 6, 12, 24, 16, 2, 4, 8, 7, 28]  # PG, PG/SG, SG/SF, SF/PF, PF/C, C, SG, SF, PF, PG/SG/SF, SF/PF/C
    for _ in range(trials):
        zv, E, p = rng.normal(size=40), rng.random((40, R)), rng.random(40)
        pos = np.array([masks[i] for i in rng.integers(len(masks), size=40)])
        G = sorted(rng.choice(25, int(rng.integers(0, 16)), replace=False).tolist(), key=lambda k: -zv[k])
        y = G[int(rng.integers(len(G)))] if G and rng.random() < 0.8 else int(rng.integers(25))
        X, has = np.arange(25, 40), rng.random(15) < 0.7
        for ps in (None, pos):
            dE, dg = stream_delta(G, y, X, has, zv, E, p, ps)
            S0 = list(lineup_of(G, ps).values())
            for i, x in enumerate(X):
                S = list(lineup_of(sorted([k for k in G if k != y] + [x] * int(has[i]), key=lambda k: -zv[k]), ps).values())
                assert np.allclose(dE[i], E[S].sum(0) - E[S0].sum(0)) and np.isclose(dg[i], p[S].sum() - p[S0].sum()), (G, y, x)


def stream_season(season, leagues=range(3), policies=STREAMS, adds=4, pos=False, opp="none", news=False, span=1):
    """One season of streaming (Nov 22, Martin: "for streamers i wanna target my weakness ... wouldnt it be better to
    get the most possible games but also target later on in the week?"; checked Nov 23). Each week from 2, each matchup
    of the drafted `leagues` (round_robin()), each side in turn streams with up to `adds` adds while the other plays
    policy `opp` (default: never streams), from what that Monday knew (projections(): line x availability, fresh_plays() and
    B2B for a player who played his team's last game, sat() / guess() returns), day by day: before the day's games the opponent, then you, swap free agents for one of your 3 cheapest
    (per-game z) or a streamer added on an earlier day, then the day's best healthy players with a game start (the 10
    best, or SLOTS with each player's positions: pos) and bank their real box scores. Free agents: outside the 156 best
    on that Monday's line, 10+ minutes, on none of the league's rosters, each added once (either side). news: a player
    who sat a game his team played is out from the next day until a guess() at his real return, and one who played is
    in (everyone's lineups and plans see it); without it, only Monday's news. Policies (POLICY), every swap the best on
    its metric over the rest of the week, made while it gains:
      games: most expected starts (generic value breaks ties); value: generic value (each stat over its per-game sd,
      as zscores()) of the expected starts; target: expected categories won (cat_probs(): real totals so far plus
      the projected rest, both sides: what This week does each morning); blind: target on Monday's projection of the
      days gone instead of the real totals (no mid-week information); hold-X: target, no adds before Wed / Thu / Fri;
      planner: target with timing (each swap's best start day from today, like _timed(): one best later waits, its
      drop and add held for it, other drops can still go today); mix: games Monday to Wednesday, then target; weak:
      target on the categories you're behind in only (odds under 50%), leads left alone; planner-N: planner with N
      adds; spent: planner dropping only players with no games left; keep-X: planner keeping the last add until day X
      unless one of your players is newly out (news; M17's late-news add); seq / seq8 / beam: each morning the week's
      best plan of moves (add, drop, day) on Monday's projections and the real totals so far, each move on top of the
      ones before (_plan(): seq), from the 8 best first moves (this_week()'s paths: seq8) or a beam of 8 at every
      depth (beam), free agents the 20 best by a single timed move (League.TIMED); that day's moves are made.
    -> rows (season, week, league, team, policy, Monday's expected categories with no streams, cats won (ties half),
    matchup won, adds used, streamers' starts played, adds by weekday (7), each category's result, the plan's expected
    gain on Monday (search policies), the opponent's adds, the week as played on Monday's model: cats expected from
    both sides' starters' expected lines)."""
    use(season)
    g, base, pre, keys, weeks, actual, team_games, first_team = season_setup()
    idx, n, RAW, CATS = {k: i for i, k in enumerate(keys)}, len(keys), model.RAW, model.CATS
    line0, _ = projections(g, base, pre, keys, 0)
    drafts = {l: [[idx[k] for k in t] for t in draft(line0, l)] for l in leagues}
    ps = positions(keys, g) if pos else None
    week1, T = monday(g, 0), "TEAM_ABBREVIATION"
    days = g.groupby(T).GAME_DATE.unique().map(lambda d: set(pd.DatetimeIndex(d)))
    g = g.assign(i=g.key.map(idx), d=(g.GAME_DATE - week1).dt.days)
    gdays = g.groupby("i").GAME_DATE.apply(lambda d: np.sort(d.to_numpy()))
    rng, rows = np.random.default_rng(0), []
    N = 7 * span  # days in a matchup: span NBA weeks (Dec 13: 2 for the real league's 14-day weeks 7 and 17)
    for w in range(2, int(g.week.max()) - span + 1, span):
        line, avail = projections(g, base, pre, keys, w)
        mon = week1 + pd.Timedelta(weeks=w)
        last = g[g.week < w].sort_values("GAME_DATE").groupby("key")[T].last()
        team = pd.Series(keys, index=keys).map(last).fillna(pd.Series(keys, index=keys).map(first_team))
        back = guess(sat(g, line, team, w), mon, rng)
        dates = [mon + pd.Timedelta(days=d) for d in range(N)]
        out = np.array([[k in back and dt < back[k] for k in keys] for dt in dates])
        plays = np.array([[dt in days.get(t, ()) for t in team] for dt in dates])  # (N, n): his team plays
        P = plays & ~out  # plays, as far as Monday knows
        L = line[RAW].to_numpy()
        # his chance to play each day, as This week (M27, M28; team_weeks' schedule mode): a player who played his team's
        # last game plays its j-th game this week at fresh_plays(), less on a back-to-back's second night; others at avail
        past = g[g.week < w]
        lastg, was = past.groupby(T).GAME_DATE.max(), set(zip(past.key, past.GAME_DATE))
        fresh = np.array([(k, lastg.get(team[k])) in was for k in keys])
        b2b = plays & np.array([[dt - pd.Timedelta(days=1) in days.get(t, ()) for t in team] for dt in dates])
        p = plays * np.where(fresh, model.fresh_plays(avail, np.cumsum(plays, 0), b2b), avail)  # (N, n)
        E = p[..., None] * L  # (N, n, RAW): expected line each day
        Y, played = np.zeros((N, n, len(RAW))), np.zeros((N, n), bool)
        wk = g[(g.week >= w) & (g.week < w + span)]
        Y[wk.d.to_numpy() - 7 * w, wk.i.to_numpy()] = wk[RAW].to_numpy()
        played[wk.d.to_numpy() - 7 * w, wk.i.to_numpy()] = True
        # K[d][e]: on morning d, does he play day e as far as known; newly[d]: players newly out by then (news)
        K, newly = np.repeat(P[None], N, 0), [set() for _ in range(N)]
        if news:
            nrng = np.random.default_rng(w)
            for d in range(1, N):
                K[d], newly[d] = K[d - 1], set(newly[d - 1])
                t = plays[d - 1]
                K[d][d:, t & played[d - 1]] = plays[d:, t & played[d - 1]]
                for k in np.where(t & ~played[d - 1] & K[d - 1][d - 1])[0]:
                    later = gdays.get(k, np.array([], "datetime64[ns]"))
                    later = later[later > np.datetime64(dates[d - 1])]
                    r = guess({k: pd.Timestamp(later[0]) if len(later) else pd.Timestamp.max}, dates[d], nrng)[k]
                    K[d][d:, k] = plays[d:, k] & np.array([dt >= r for dt in dates[d:]])
                    newly[d].add(k)
        pool = line.dropna(subset=["MIN"]).nlargest(TEAMS * ROSTER, "MIN")
        W = np.zeros(len(RAW))  # generic value per unit of each stat (zscores() without its means)
        for m, a in (("FGM", "FGA"), ("FTM", "FTA")):
            rate = pool[m].sum() / pool[a].sum()
            s = (pool[m] - rate * pool[a]).std()
            W[RAW.index(m)], W[RAW.index(a)] = 1 / s, -rate / s
        for c in model.COUNTING:
            W[RAW.index(c)] = (-1 if c == "TOV" else 1) / pool[c].std()
        zv = L @ W
        taken = set(np.argsort(-zv)[:TEAMS * ROSTER])
        fa = [k for k in range(n) if k not in taken and line.MIN.iloc[k] >= 10 and P[:, k].any()]
        memo = {}
        day = lambda R, e, Kd: sorted((k for k in R if Kd[e, k]), key=lambda k: -zv[k])
        starts = lambda G: list(lineup_of(G, ps, memo).values())
        delta = lambda G, y, X, Kd, e: stream_delta(G, y, X, Kd[e, X], zv, E[e], p[e], ps, memo)

        def side(R, pol):
            spec = POLICY[pol]
            return {"R": list(R), "spec": spec, "cheap": set(sorted(R, key=lambda k: zv[k])[:3]), "added": {},
                    "left": spec.get("adds", adds), "A": np.zeros(len(RAW)), "Ae": np.zeros(len(RAW)), "mine": set(),
                    "played": 0, "on": np.zeros(N), "plan": np.nan}

        def add(me, x, y, d, X):
            me["R"].remove(y), me["R"].append(x), me["cheap"].discard(y), me["cheap"].add(x), X.remove(x), me["mine"].add(x)
            me["added"][x], me["left"], me["on"][d] = d, me["left"] - 1, me["on"][d] + 1

        def search(me, d, X, restB, A0, B0, Kd, opens, width, pool):
            """The week's best plan from today (seq / seq8 / beam), its moves dated today made."""
            score = lambda rest: model.cat_probs(rest, restB, CATS, A0, B0).sum(-1)

            def state(G, alive, added, moves):
                rest = sum(E[e][starts(G[e])].sum(0) for e in range(d, N))
                return {"G": G, "alive": alive, "added": added, "moves": moves, "rest": rest, "score": float(score(rest))}

            def expand(st, Xa):  # [(scores (start days, len(Xa)), drop, first start day)]
                out = []
                for y in sorted(st["alive"] & (me["cheap"] | set(st["added"]))):
                    s0 = max(d, st["added"].get(y, -1) + 1)  # a streamer goes from the day after his add
                    if s0 < N:
                        cE = np.cumsum([delta(st["G"][e], y, Xa, Kd, e)[0] for e in range(N - 1, s0 - 1, -1)], 0)[::-1]
                        out.append((score(st["rest"] + cE), y, s0))
                return out

            def child(st, x, y, s):
                G = {e: (st["G"][e] if e < s else sorted([k for k in st["G"][e] if k != y] + [x] * bool(Kd[e, x]),
                                                         key=lambda k: -zv[k])) for e in st["G"]}
                return state(G, st["alive"] - {y} | {x}, {**st["added"], x: s}, st["moves"] + ((x, y, s),))

            root = state({e: day(me["R"], e, Kd) for e in range(d, N)}, set(me["R"]), dict(me["added"]), ())
            Xa = np.array(X, int)
            if not len(Xa):
                return
            top = np.full(len(Xa), -np.inf)
            for sc, _, _ in expand(root, Xa) if pool is not None else ():
                top = np.maximum(top, sc.max(0))
            pool_ = Xa if pool is None else Xa[np.argsort(-top)[:pool]]
            best, level = root, [root]
            for depth in range(me["left"]):
                cand = []  # (score, parent, x, drop, day)
                for pi, st in enumerate(level):
                    used = {m[0] for m in st["moves"]}
                    Xs = np.array([k for k in pool_ if k not in used], int)
                    for sc, y, s0 in expand(st, Xs) if len(Xs) else ():
                        for j, i in zip(*np.unravel_index(np.argsort(-sc, axis=None, kind="stable")[:max(opens, width)], sc.shape)):
                            if sc[j, i] > st["score"] + 1e-9:
                                cand.append((float(sc[j, i]), pi, int(Xs[i]), y, s0 + int(j)))
                cand.sort(key=lambda c: -c[0])
                branch = depth and width == 1  # greedy per opening: each keeps its own best
                cap, nxt, seen, took = opens if not depth else len(level) if branch else width, [], set(), set()
                for sc, pi, x, y, s in cand:
                    k = frozenset(level[pi]["moves"] + ((x, y, s),))
                    if k in seen or branch and pi in took:
                        continue
                    seen.add(k), took.add(pi)
                    nxt.append(child(level[pi], x, y, s))
                    if len(nxt) == cap:
                        break
                if not nxt:
                    break
                level = nxt
                best = max([best, *level], key=lambda s: s["score"])
            if not d:
                me["plan"] = best["score"] - root["score"]
            for x, y, s in sorted(best["moves"], key=lambda m: m[2]):
                if s == d:
                    add(me, x, y, d, X)

        def stream(me, op, d, X):
            spec, Kd = me["spec"], K[d]
            metric = spec.get("metric", "cats")
            metric = "games" if metric == "mix" and d < 3 else "cats" if metric == "mix" else metric
            restB = sum(E[e][starts(day(op["R"], e, Kd))].sum(0) for e in range(d, N))
            A0, B0 = (me["Ae"], op["Ae"]) if spec.get("blind") else (me["A"], op["A"])
            if "search" in spec:
                return search(me, d, X, restB, A0, B0, Kd, *spec["search"], spec.get("pool", model.League.TIMED))
            held_y, held_x = set(), set()
            while True:
                # the last add (hold: that many) waits until day keep, or (not strict) till one of yours is newly out
                kept = spec.get("hold", 1) * (d < spec.get("keep", 0) and (spec.get("strict", False) or not newly[d] & set(me["R"])))
                Xa = np.array([k for k in X if k not in held_x], int)
                if me["left"] - kept - len(held_y) <= 0 or not len(Xa):
                    break
                G = {e: day(me["R"], e, Kd) for e in range(d, N)}
                restA = sum(E[e][starts(G[e])].sum(0) for e in range(d, N))
                if metric in ("cats", "weak"):
                    p0 = model.cat_probs(restA, restB, CATS, A0, B0)
                    base_, behind = p0.sum(), p0 < 0.5
                best = (0.0, None)
                for y in sorted(me["cheap"] - held_y):
                    s0 = max(d, me["added"].get(y, -1) + 1)  # a streamer goes from the day after his add
                    if s0 > (N - 1 if spec.get("timed") else d):
                        continue
                    parts = [delta(G[e], y, Xa, Kd, e) for e in range(s0, N)]
                    cE, cg = np.cumsum([q[0] for q in parts[::-1]], 0)[::-1], np.cumsum([q[1] for q in parts[::-1]], 0)[::-1]
                    for j in range(len(parts) if spec.get("timed") else 1):  # j: start day s0 + j
                        if spec.get("spent") and Kd[s0 + j:, y].any():
                            continue
                        if metric == "games":
                            gain = cg[j] + 1e-3 * (cE[j] @ W)
                        elif metric == "value":
                            gain = cE[j] @ W
                        else:
                            p1 = model.cat_probs(restA + cE[j], restB, CATS, A0, B0)
                            gain = ((p1 - p0) * behind).sum(-1) if metric == "weak" else p1.sum(-1) - base_
                        i = int(np.argmax(gain))
                        if gain[i] > best[0] + 1e-9:
                            best = (float(gain[i]), (int(Xa[i]), y, s0 + j))
                if best[1] is None:
                    break
                x, y, s = best[1]
                if s > d:  # timed: the best swap starts later; keep its drop and add for it
                    held_y.add(y), held_x.add(x)
                    continue
                add(me, x, y, d, X)

        def run(R, O, pol, X):
            sides = [side(R, pol), side(O, opp)]
            for d in range(N):
                for i in (1, 0):  # the opponent's moves first, then yours
                    if sides[i]["left"] and d >= sides[i]["spec"].get("from", 0):
                        stream(sides[i], sides[1 - i], d, X)
                for s in sides:
                    S = starts(day(s["R"], d, K[d]))
                    s["A"], s["Ae"] = s["A"] + Y[d, S].sum(0), s["Ae"] + E[d][S].sum(0)
                    s["played"] += sum(1 for k in S if k in s["mine"] and played[d, k])
            me, o = sides[0], outcome(sides[0]["A"], sides[1]["A"])
            return (o.sum(), float(o.sum() > 4.5) + 0.5 * (o.sum() == 4.5), me["spec"].get("adds", adds) - me["left"],
                    me["played"], *me["on"], *o, me["plan"], len(sides[1]["mine"]),
                    float(model.cat_probs(me["Ae"], sides[1]["Ae"], CATS).sum()))

        for l in leagues:
            rostered = {k for t in drafts[l] for k in t}
            fa0 = [k for k in fa if k not in rostered]
            for a, b in round_robin()[w % (TEAMS - 1)]:
                for me, them in ((a, b), (b, a)):
                    S = [[starts(day(drafts[l][t], e, K[0])) for e in range(N)] for t in (me, them)]
                    proj = float(model.cat_probs(*(sum(E[e][x].sum(0) for e, x in enumerate(s)) for s in S), CATS).sum())
                    for pol in policies:
                        rows.append((season, w, l, me, pol, proj, *run(drafts[l][me], drafts[l][them], pol, list(fa0))))
    return rows


DOW = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
STREAM_RUNS = {  # python backtest.py stream [base] [pos] [opp] [held] [beam] [adds]: each flag's runs (stream()'s kw)
    "base": [{}],
    "pos": [{"policies": ("none", "games", "value", "target", "hold-wed", "hold-thu", "weak", "planner"), "pos": True,
             "ref": "planner", "title": "positions (SLOTS, positions())"}],
    "opp": [{"policies": ("none", "games", "target", "hold-thu", "weak", "planner"), "opp": o, "ref": "planner",
             "title": f"the opponent streams ({o})"} for o in ("games", "planner")],
    "held": [{"policies": ("none", "target", "hold-thu", "planner", "keep-fri", "keep-sun", "keep"), "news": True,
              "ref": "planner", "title": "news: a player who sat a game is out from the next day"}],
    "beam": [{"policies": ("none", "target", "planner", "seq", "seq-all", "seq8", "beam"), "ref": "planner",
              "title": "the whole week planned each morning"}],
    "adds": [{"policies": ("none", "planner-1", "planner-2", "planner-3", "planner", "planner-6", "spent"),
              "ref": "planner", "title": "adds a week, and drops only once their games are done"}],
    "two": [{"policies": ("none", "target", "planner", "keep1-wk2", "keep1-wk2-news", "keep2-wk2", "keep2-wk2-news",
                          "keep2-thu2-news", "keep1-sun2-news"), "span": 2, "news": True, "ref": "planner",
             "title": "14-day matchups (2 NBA weeks) on 4 adds, with news"}]}
COLS = lambda span=1: ["season", "week", "league", "team", "policy", "proj", "cats", "won", "adds", "played",
                        *(DOW[i % 7] + ("" if i < 7 else str(i // 7 + 1)) for i in range(7 * span)), *model.CATS, "plan",
                        "opp adds", "exp"]


def stream(seasons=("2022-23", "2023-24", "2024-25", "2025-26"), leagues=5, ref="target", title="the opponent never streams", **kw):
    """Streaming policies compared on the same team-weeks (stream_season(); kw: its policies, pos, opp, news, adds),
    seasons and leagues in parallel: categories and matchups won per week, each policy against none and against
    `ref`, paired (same team, opponent, week)."""
    import functools
    import os
    from concurrent.futures import ProcessPoolExecutor
    parts = max(1, min(leagues, (os.cpu_count() or 4) // len(seasons)))
    tasks = [(s, range(leagues)[i::parts]) for s in seasons for i in range(parts)]
    with ProcessPoolExecutor(min(len(tasks), os.cpu_count() or 4)) as ex:
        rows = [r for rs in ex.map(functools.partial(stream_season, **kw), *zip(*tasks)) for r in rs]
    return report_stream(pd.DataFrame(rows, columns=COLS(kw.get("span", 1))), ref, title)


def report_stream(d, ref="target", title="the opponent never streams"):
    k = ["season", "week", "league", "team"]
    wide = lambda c: d.pivot_table(index=k, columns="policy", values=c)
    C, M = wide("cats"), wide("won")
    # the leagues share each week's real box scores, so a policy's gaps are clustered by week: se from the 88 week means
    se = lambda x: x.groupby(level=["season", "week"]).mean().std() / np.sqrt(x.groupby(level=["season", "week"]).ngroups)
    print(f"\n== streaming: {len(C)} team-weeks, {d.season.nunique()} seasons; {title} ==")
    tab = pd.DataFrame({p: {"cats": C[p].mean(), "vs none": (C[p] - C["none"]).mean(), "± (1 se)": se(C[p] - C["none"]),
                            f"vs {ref}": (C[p] - C[ref]).mean(), "± ": se(C[p] - C[ref]),
                            "won %": 100 * M[p].mean(), f"won vs {ref}": 100 * (M[p] - M[ref]).mean(),
                            "±": 100 * se(M[p] - M[ref]), "adds": d[d.policy == p].adds.mean(),
                            "streamer games": d[d.policy == p].played.mean(), "plan (Mon)": d[d.policy == p].plan.mean(),
                            "expected": d[d.policy == p].exp.mean(),
                            "opp adds": d[d.policy == p]["opp adds"].mean()} for p in C.columns}).T
    print(tab.dropna(axis=1, how="all").round(3).to_string())
    print("\nadds by weekday, per team-week:")
    print(d.groupby("policy")[[c for c in d.columns if c[:3] in DOW]].mean().round(2).to_string())
    print("\ncategory won % by policy:")
    print((100 * d.groupby("policy")[model.CATS].mean()).round(1).to_string())
    pr = d[d.policy == "none"].set_index(k).proj.reindex(C.index)
    bands = pd.cut(pr, [0, 2.5, 3.5, 4.5, 5.5, 6.5, 9])
    print("\nvs none (cats) by Monday's expected categories with no streams (close: 3.5 to 5.5):")
    print(pd.DataFrame({p: (C[p] - C["none"]).groupby(bands).mean() for p in C.columns}).assign(n=pr.groupby(bands).size()).round(3).to_string())
    print(f"\nvs {ref} by season (cats):")
    print(pd.DataFrame({p: (C[p] - C[ref]).groupby(level="season").mean() for p in C.columns}).round(3).to_string())
    return d


def round_robin(n=TEAMS):
    """Every team plays every other once in n - 1 weeks (the circle method), as Yahoo's schedule does."""
    t, out = list(range(n)), []
    for _ in range(n - 1):
        out.append([(t[i], t[n - 1 - i]) for i in range(n // 2)])
        t = [t[0], t[-1]] + t[1:-1]
    return out


def scheduled(v, spans):
    """M2: each span's expected totals per simulated team from Monday v's view (team_weeks' info): each player's NBA
    games in the span's weeks (from his return date, if he's out) x availability x per-game line, as League.playoffs
    does with the real schedule, times his NBA team's opponents' mean factor in the span (opp_factors() on the box
    scores before Monday v: League._opp_week(), A9d #5). A late span's games count at model.LATE (League._late_season(),
    A9d #9: by weeks from the season's end). -> [(teams, RAW)] per span."""
    week = lambda w: (v["week1"] + pd.Timedelta(weeks=w), v["week1"] + pd.Timedelta(weeks=w + 1))
    cnt = {}
    for t, d in v["days"].items():
        for w in {w for ws in spans for w in ws}:
            a, b = week(w)
            cnt[t, w] = int(((d >= a) & (d < b)).sum())
    out = []
    for ws in spans:
        n = np.array([sum(cnt.get((t, w), 0) for w in ws) for t in v["team"]], float)
        for k, back in v["back"].items():
            d = v["days"].get(v["team"][v["idx"][k]], np.array([], "datetime64[ns]"))
            n[v["idx"][k]] = sum(int(((d >= max(week(w)[0], back)) & (d < week(w)[1])).sum()) for w in ws)
        one, span = np.ones(len(model.RAW)), (week(ws[0])[0], week(ws[-1])[1])
        by = {t: np.mean([v["fac"].get(v["vs"].get((t, d)), one) for d in ds[(ds >= span[0]) & (ds < span[1])]] or [one], 0)
              for t, ds in v["days"].items()}
        F = np.array([by.get(t, one) for t in v["team"]])
        n = n * dict(enumerate(model.LATE)).get(SPANS[-1][-1] - ws[0], 1.0)
        out.append(v["R"] @ (n[:, None] * v["M"] * F))
    return out


def playoffs(grid=((0, 0), (0.35, 0), (0, 0.6), (0.25, 0.6), (0.35, 0.6), (0.45, 0.6)), leagues=60, sims=1000,
             games="fixed"):
    """Each Monday's playoff and title odds (model.season_sim on the model's view that Monday, with each grid's
    (SEASON_SD, WEEK_SD)) vs what happened: the real box scores played out over a round-robin schedule, top SEATS in, a
    reseeded bracket with ties to the higher seed. Log loss and calibration, pooled over Mondays 0-18 and early (0-5).
    Fitted SEASON_SD and WEEK_SD on 2025-26 (Oct 28). Title odds are hard to judge: each league has one real champion.
    games: "fixed" (every later week an average one, GAMES_WEEK games a player x weeks in the span) or "schedule" (each
    span's real NBA games per player, from his return date: scheduled(), as League.playoffs since M2). Each Monday's
    view is the season line (team_weeks(season=True), League.p since A6/A7), this week included."""
    E, A, info = {}, {}, []
    for w, exp, act in team_weeks("fixed", leagues, info, season=True):
        E[w], A[w] = exp, act
    view = {v["w"]: v for v in info}
    rr, cats = round_robin(), len(model.CATS)
    real = [sum(A[w] for w in ws) for ws in SPANS]
    out = {x: {"made": [], "title": []} for x in grid}
    truth = {"made": [], "title": [], "monday": []}
    for l in range(leagues):
        T = slice(l * TEAMS, (l + 1) * TEAMS)
        sched = [np.array(rr[s % (TEAMS - 1)]).T for s in range(REGULAR_WEEKS)]
        res = [outcome(real[s][T][I], real[s][T][J]) for s, (I, J) in enumerate(sched)]
        wins = np.zeros((REGULAR_WEEKS + 1, TEAMS))
        for s, ((I, J), y) in enumerate(zip(sched, res)):
            wins[s + 1] = wins[s]
            np.add.at(wins[s + 1], I, y.sum(-1)); np.add.at(wins[s + 1], J, cats - y.sum(-1))
        post = [outcome(real[s][T][:, None], real[s][T][None]) for s in range(REGULAR_WEEKS, len(SPANS))]
        made, champ, _ = model.season_sim(wins[-1], [], [(y, (y == 0.5) * 1.0) for y in post], SEATS, 1, l, (0, 0))
        for s0 in range(REGULAR_WEEKS - 1):
            e = E[SPANS[s0][0]][T]
            if games == "schedule":
                ev = [x[T] for x in scheduled(view[SPANS[s0][0]], SPANS[s0:])]
                weeks = [(I, J, *model.cat_probs(ev[s - s0][I], ev[s - s0][J], model.CATS, ties=True))
                         for s, (I, J) in list(enumerate(sched))[s0:]]
                bracket = [model.cat_probs(x[:, None], x[None], model.CATS, ties=True) for x in ev[REGULAR_WEEKS - s0:]]
            else:
                weeks = [(I, J, *model.cat_probs(len(SPANS[s]) * e[I], len(SPANS[s]) * e[J], model.CATS, ties=True))
                         for s, (I, J) in list(enumerate(sched))[s0:]]
                bracket = [model.cat_probs(e[:, None], e[None], model.CATS, ties=True)]
            for x in grid:
                m, c, _ = model.season_sim(wins[s0], weeks, bracket, SEATS, sims, s0, x)
                out[x]["made"].append(m); out[x]["title"].append(c)
            truth["made"].append(made); truth["title"].append(champ); truth["monday"].append(np.full(TEAMS, s0))
    y = {k: np.concatenate(v) for k, v in truth.items()}
    early = y["monday"] <= 5
    print(f"\n== {SEASON}: playoff odds, {leagues} leagues x {REGULAR_WEEKS - 1} Mondays, top {SEATS} of {TEAMS}, "
          f"games: {games} ==")
    for x in grid:
        p = {k: np.concatenate(v) for k, v in out[x].items()}
        made, title = score(p["made"], y["made"]), score(p["title"], y["title"])
        print(f"  SEASON_SD {x[0]} WEEK_SD {x[1]}: playoffs logloss {made['logloss']:.4f} (weeks 0-5 "
              f"{score(p['made'][early], y['made'][early])['logloss']:.4f}), title logloss {title['logloss']:.4f}")
        print("    playoff calibration:", calibration(p["made"], y["made"]))
        print("    title calibration:", calibration(p["title"], y["title"], 5))


# P1: the page's parser, the per-game line and the blend are model.py's (fp_table(), fp_line(), fp_w(), fp_blend()),
# so what ships is what's measured here
FP_PAGE, fp_table, fp_line = model.FP_PAGE, model.fp_table, model.fp_line


def fp_captures(season):
    """{day: fp_table()} of every Internet Archive copy of FantasyPros' rest-of-season page from October to May of
    `season`, fetched once into data/fp_ros_<season>.json (one copy a day)."""
    cache = model.DATA / f"fp_ros_{season}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    y, out = int(season[:4]), {}
    rows = model._json(f"https://web.archive.org/cdx/search/cdx?url={FP_PAGE.split('//')[1]}&output=json"
                       f"&filter=statuscode:200&from={y}10&to={y + 1}05")[1:]
    for ts in [r[1] for r in rows]:
        day = f"{ts[:4]}-{ts[4:6]}-{ts[6:8]}"
        if day in out:
            continue
        req = urllib.request.Request(f"https://web.archive.org/web/{ts}id_/{FP_PAGE}", headers={"User-Agent": "Mozilla/5.0"})
        for wait in (30, 60, 120, 0):  # the archive answers 429 to a quick run of fetches
            try:
                with urllib.request.urlopen(req, timeout=90) as r:
                    html = r.read().decode("utf-8", "replace")
                break
            except urllib.error.HTTPError as e:
                if e.code != 429 or not wait:
                    raise
                time.sleep(wait)
        if tab := fp_table(html):
            out[day] = tab
        time.sleep(4)
    model._write(cache, json.dumps(out, ensure_ascii=False))
    return out


# every season the Internet Archive has FantasyPros' rest-of-season page in (weekly: 2015-16, 2021-22, 2022-23)
FP_SEASONS = ("2014-15", "2015-16", "2016-17", "2017-18", "2019-20", "2020-21", "2021-22", "2022-23", "2024-25")
NO_ESPN = ("2014-15", "2015-16", "2016-17")  # ESPN serves no preseason file before 2017-18: the model runs on
                                             # baseline() alone there, weaker than the app's


def fp_rows(s, stale=9):
    """Each player-Monday of season s (week 1 to 4 before the end, an archived copy at most `stale` days old) that
    FantasyPros projects with 10+ games left: the season line (M_), FantasyPros' (F_), what he did after (A_), each
    stat's average over everyone with 10+ games left (S_), and what marks him out that Monday: this season's games
    (gp), his team's games he missed (missed), no NBA history (rookie), another team than last season's (moved),
    minutes this season less his prior's (dmin)."""
    use(s)
    caps, last, T = fp_captures(s), int(logs(s).week.max()) - 4, "TEAM_ABBREVIATION"
    days, prev, rows = sorted(caps), model.keyed(model.fetch(PREV))[T], []
    for w, m in enumerate(mondays(), 1):
        if w > last:
            break
        day = max((d for d in days if d <= str(m["monday"].date())), default=None)
        if day is None or (m["monday"] - pd.Timestamp(day)).days > stale:
            continue
        left = per_game(m["rest"]).query("GP >= 10")
        dates = m["rest"].drop_duplicates([T, "GAME_DATE"]).groupby(T).GAME_DATE.apply(lambda d: np.sort(d.to_numpy())).to_dict()
        line = season_line(m["pre"], *season_parts(m["pre"], m["past"], m["monday"], m["line"], m["team"], m["out"],
                                                    m["expert"], m["rookies"], dates))
        f = fp_line(caps[day], line)
        k = f.index.intersection(left.index)
        gp = m["cur"].GP.reindex(k).fillna(0)
        team = m["team"].reindex(k)
        played = m["past"].groupby(T).GAME_DATE.nunique()
        d = pd.DataFrame({"season": s, "week": w, "gp": gp, "missed": team.map(played).fillna(0) - gp,
                          "rookie": m["pre"].GP.reindex(k).fillna(0) == 0,
                          "moved": prev.reindex(k).notna() & (prev.reindex(k) != team),
                          "dmin": m["cur"].MIN.reindex(k).fillna(0).where(gp > 0) - m["pre"].MIN.reindex(k)}, index=k)
        for c in model.RAW:
            d["M_" + c], d["F_" + c], d["A_" + c], d["S_" + c] = line[c].reindex(k).fillna(0), f.loc[k, c], left.loc[k, c], left[c].mean()
        rows.append(d)
        print(f"  {s} week {w} ({m['monday'].date()}, FantasyPros of {day}): {len(k)} of {len(left)} players", flush=True)
    return pd.concat(rows) if rows else pd.DataFrame()


def fp_err(d, w):
    """Each row's rest-of-season error at FantasyPros weight w (a number or one per row) on the shipped blend
    (model.fp_blend()): replay()'s, each stat's miss over its average, averaged over the stats."""
    M, F, A, S = (d[[x + c for c in model.RAW]].to_numpy() for x in ("M_", "F_", "A_", "S_"))
    return (np.abs(model.fp_blend(M, F, w) - A) / S).mean(axis=1)


FP_GROUPS = {"everyone": lambda d: d.gp >= 0, "0-5 games this season": lambda d: d.gp <= 5,
             "6-15 games": lambda d: d.gp.between(6, 15), "16+ games": lambda d: d.gp >= 16,
             "missed 10+ of his team's games (Ingram)": lambda d: d.missed >= 10,
             "missed 10+, 1-5 games back": lambda d: (d.missed >= 10) & d.gp.between(1, 5),
             "rookies": lambda d: d.rookie, "changed teams": lambda d: d.moved & ~d.rookie,
             "minutes up 6+ on his prior": lambda d: d.dmin >= 6, "minutes down 6+": lambda d: d.dmin <= -6}


def fp(seasons=FP_SEASONS, grid=np.round(np.arange(0, 1.01, 0.1), 1)):
    """P1: FantasyPros' rest-of-season line against the model's season line (season_line()), blended
    w x FantasyPros + (1 - w) x the model's, on every player-Monday fp_rows() finds, by group (FP_GROUPS: few games,
    back from an absence, rookies, ...). The verdict uses the seasons with ESPN's preseason file (2017-18 on, as the app
    runs): each season's w fit on the others (held out). Then w shrinking with this season's games, W x K / (K + gp)."""
    r = pd.concat([fp_rows(s) for s in seasons])
    E = pd.DataFrame({x: fp_err(r, x) for x in grid}, index=r.index).assign(season=r.season.values)
    live = ~r.season.isin(NO_ESPN).to_numpy()
    print(f"\n== FantasyPros vs the model's season line, rest-of-season error, {len(r)} player-Mondays "
          f"({', '.join(f'{s} {n}' for s, n in r.season.value_counts().sort_index().items())}) ==")
    print("  w: FantasyPros' weight (0 = the model alone). Held out: each season at the w fit on the other seasons with"
          " ESPN's file; 'wins' = seasons where that beats w 0.")
    for g, f in FP_GROUPS.items():
        on = f(r).to_numpy()
        e = E[on & live].groupby("season")[list(grid)].agg(["sum", "count"])
        tot, n = e.xs("sum", axis=1, level=1), e.xs("count", axis=1, level=1)[0]
        held, base, wins = 0.0, 0.0, 0
        for s in tot.index:
            other = tot.drop(s).sum() / n.drop(s).sum() if len(tot) > 1 else tot.sum() / n.sum()
            x = other.idxmin()
            held, base, wins = held + tot.loc[s, x], base + tot.loc[s, 0], wins + (tot.loc[s, x] < tot.loc[s, 0])
        pooled = tot.sum() / n.sum()
        old = E[on & ~live][list(grid)].mean()
        print(f"  {g:<40} n {int(n.sum()):>6}: model {pooled[0]:.4f}, FantasyPros alone {100 * (pooled[1.0] / pooled[0] - 1):+5.1f}%,"
              f" best w {pooled.idxmin()} {100 * (pooled.min() / pooled[0] - 1):+.2f}%, held out {100 * (held / base - 1):+.2f}%"
              f" ({wins} of {len(tot)} seasons win)"
              + (f" | no ESPN (2014-17, n {int((on & ~live).sum())}): alone {100 * (old[1.0] / old[0] - 1):+.1f}%,"
                 f" best w {old.idxmin()} {100 * (old.min() / old[0] - 1):+.2f}%" if (on & ~live).any() else ""))
    L, gp = r[live], r.gp[live].to_numpy()
    decay = {(W, K): fp_err(L, model.fp_w(gp, W, K)) for W in grid[1:] for K in (1, 3, 5, 10, 20, 40)}
    base_ = pd.Series(fp_err(L, 0), index=L.index).groupby(L.season.values).agg(["sum", "count"])
    tot = pd.DataFrame({k: pd.Series(v, index=L.index).groupby(L.season.values).sum() for k, v in decay.items()})
    held, wins = 0.0, 0
    for s in tot.index:
        x = (tot.drop(s).sum() / base_["count"].drop(s).sum()).idxmin()
        held, wins = held + tot.loc[s, x], wins + (tot.loc[s, x] < base_.loc[s, "sum"])
    best = (tot.sum() / base_["count"].sum()).idxmin()
    print(f"\n  w = W x K / (K + games this season): best W {best[0]}, K {best[1]} "
          f"{100 * (tot[best].sum() / base_['sum'].sum() - 1):+.2f}%, held out {100 * (held / base_['sum'].sum() - 1):+.2f}% "
          f"({wins} of {len(tot)} seasons win)")
    ship = fp_err(L, model.fp_w(gp))
    print(f"  shipped (model.FP_W {model.FP_W}, FP_K {model.FP_K}): {100 * (np.nansum(ship) / np.nansum(fp_err(L, 0)) - 1):+.2f}%")
    for g, f in FP_GROUPS.items():
        on = f(L).to_numpy()
        print(f"    {g:<40} at the best W, K: {100 * (np.nansum(decay[best][on]) / np.nansum(fp_err(L[on], 0)) - 1):+.2f}%, "
              f"shipped {100 * (np.nansum(ship[on]) / np.nansum(fp_err(L[on], 0)) - 1):+.2f}%")
    return r


# W1 (Dec 6): pickups backtested. Does the model's waiver ranking pick the free agent who really does best, against
# the ways a manager picks by eye, and is a hot run real? `python backtest.py pickups`.
PICK_DAYS, PICK_H, PICK_K = 50, (7, 14, 28), (1, 3, 10)  # random days a season; truth windows (days); picks taken
PICK_W = (0, 0.1, 0.2, 0.3, 0.5, 0.75, 1.0)  # a blend's weight on the form window's gap over the model's line
BLOWOUT, P3_K = 20, 100  # a game decided by 20+; a 3P% leans on 100 attempts of the league's
CAUSES = ("lift", "blowout", "opponent", "luck", "role", "rate")
CAUSE_NAMES = {"lift": "teammates out", "blowout": "blowouts", "opponent": "soft opponents", "luck": "hot shooting",
               "role": "role (minutes, nobody out)", "rate": "per-minute output"}


def lin_w(line, n):
    """zscores()' linear weights over RAW against the top n of `line` by minutes: a line's z-sum is W . line plus a
    constant, so value gaps split into additive parts (W1 4b)."""
    P, W = line.nlargest(n, "MIN"), pd.Series(0.0, index=model.RAW)
    for m, a in (("FGM", "FGA"), ("FTM", "FTA")):
        r = P[m].sum() / P[a].sum()
        sd = (P[m] - r * P[a]).std()
        W[m] += 1 / sd
        W[a] -= r / sd
    for c in model.COUNTING:
        W[c] += (-1 if c == "TOV" else 1) / P[c].std()
    return W


def game_lifts(logs, rows, team, regs, pool, adj=None):
    """W1 4b (i): the lift (model.lifts(), each team's own split adj) each box-score row had from his team's regulars
    `regs` who sat that game (model.sat() on `logs`, which runs through the rows' last day): had()'s maths game by
    game, without its averaging. MIN + RAW, aligned to rows."""
    T, C = "TEAM_ABBREVIATION", ["MIN"] + model.RAW
    s = model.sat(logs, team, regs)
    sit = s[s.GAME_ID.isin(rows.GAME_ID.unique())].groupby([T, "GAME_ID"]).by.agg(frozenset)
    zero = pd.DataFrame(0.0, index=rows.index, columns=C)
    if not len(sit):
        return zero
    sets = list(sit.unique())
    lift = model.lifts(pool, team, sets, adj).groupby(level=["key", "set"]).sum()
    sid = sit.map({x: i for i, x in enumerate(sets)}).reindex(pd.MultiIndex.from_arrays([rows[T], rows.GAME_ID]))
    at = pd.MultiIndex.from_arrays([rows.key, sid.fillna(-1).astype(int).to_numpy()])
    return lift.reindex(at)[C].fillna(0).set_axis(rows.index) if len(lift) else zero


def run_parts(rows, line, v, W, p3, line0):
    """W1 4b: each player's per-game line over these box-score rows (one window each) against `line` (the model's
    rest-of-season line that day, value v), the gap in value units split into causes that add up to it: lift
    (teammates out, game_lifts()), blowout (his minutes past his line and lift in games decided by BLOWOUT+, at his
    line's rates), opponent (the opponents' opp_factors() at his line), luck (makes past his line's FG% / FT% and his
    own 3P%, p3, on the attempts he took), role (the rest of his minutes change, at his line's rates) and rate (the
    rest: production per minute). The lift is net of what his line already holds (line0: the same line fully netted of
    had() and without lifts ahead, nobody out), and role's minutes are counted from line0's. Also pg (value per game),
    gp, dmin (minutes over his line), lift_min (minutes from teammates out, gross)."""
    R, C = model.RAW, ["MIN"] + model.RAW
    if not len(rows):
        return pd.DataFrame(columns=["gp", "pg", "gap", "dmin", "lift_min", *CAUSES])
    rows = rows.assign(bx=rows.blow * (rows.MIN - line.MIN.reindex(rows.key).to_numpy() - rows["l_MIN"]))
    grp = rows.groupby("key")
    X, L, L0 = grp[C + ["FG3A"]].mean(), line.loc[grp.size().index], line0.loc[grp.size().index]
    Lf = grp[[f"l_{c}" for c in C]].mean().set_axis(C, axis=1)
    F = grp[[f"f_{c}" for c in R]].mean().set_axis(R, axis=1)
    bx, rw = grp.bx.mean(), (L[R].div(L.MIN.clip(lower=1), axis=0) @ W)
    gap = (X[R] - L[R]) @ W
    fg, ft = (L.FGM / L.FGA.clip(lower=1e-9)), (L.FTM / L.FTA.clip(lower=1e-9))
    dfg, dft = X.FGM - X.FGA * fg, X.FTM - X.FTA * ft
    d3 = X.FG3M - X.FG3A * p3.reindex(X.index).fillna(0.36)
    out = pd.DataFrame({"gp": grp.size(), "gap": gap, "dmin": X.MIN - L.MIN, "lift_min": Lf.MIN,
                        "lift": (Lf[R] - L[R] + L0[R]) @ W, "blowout": bx * rw, "opponent": ((F - 1) * L[R]) @ W,
                        "luck": dfg * W.FGM + dft * W.FTM + d3 * W.FG3M + (2 * dfg + d3 + dft) * W.PTS,
                        "role": (X.MIN - L0.MIN - Lf.MIN - bx) * rw})
    out["rate"] = out.gap - out[list(CAUSES[:-1])].sum(axis=1)
    out["pg"] = v.reindex(out.index) + out.gap
    return out


def boxes(g):
    """W1: box scores with each game's team margin (blowouts) and opponent."""
    T = "TEAM_ABBREVIATION"
    tp = g.groupby(["GAME_ID", T]).PTS.sum()
    g = g.join((2 * tp - tp.groupby(level="GAME_ID").transform("sum")).rename("margin"), on=["GAME_ID", T])
    return g.assign(opp=g.MATCHUP.str[-3:])


def p3_of(past, prev):
    """Each player's 3P% from last season's and this season's box scores so far, leaning on P3_K league attempts."""
    a3 = pd.concat([prev, past[["key", "FG3M", "FG3A"]]]).groupby("key").sum()
    return (a3.FG3M + P3_K * past.FG3M.sum() / past.FG3A.sum()) / (a3.FG3A + P3_K)


def form_rows(rows, D):
    """W1: the windows before D: last 3 games (all in the last 14 days), last 7 and 14 days."""
    before = rows[rows.GAME_DATE < D].sort_values("GAME_DATE")
    in14 = before[before.GAME_DATE >= D - pd.Timedelta(days=14)]
    l3 = in14.groupby("key").tail(3)
    return {"l3": l3[l3.key.map(l3.key.value_counts()) == 3], "d7": before[before.GAME_DATE >= D - pd.Timedelta(days=7)],
            "d14": in14}


def pickup_day(g, pre, base, ex, prev3, D, rng):
    """W1: one day D of a past season as the app would have seen it that morning. The model's season line (League.p:
    season_line() on season_parts(), regulars who sat their team's last game out until a noisy return, guess()),
    availability as League's (cut to the share of games left after a known return), value (zscores() against the top
    TEAMS x ROSTER by minutes) and effective() over the half-covered waiver line; the TEAMS x ROSTER best by it are
    rostered, the rest who played in the last 14 days are on waivers. For each of them: the form windows (last 3 games,
    7 and 14 days, season), each window's gap split into causes (run_parts()), and what he really did in the next 7 /
    14 / 28 days (gp, value per game, total = gp x (value per game - the floor): a game missed or lost counts as an
    empty slot, effective()'s zero)."""
    T, n, C = "TEAM_ABBREVIATION", TEAMS * ROSTER, ["MIN"] + model.RAW
    day = lambda k: D + pd.Timedelta(days=k)
    past, rest = g[g.GAME_DATE < D], g[g.GAME_DATE >= D]
    cur = model.recent(past, D)
    fast0 = model.ros(pre, cur)  # projections()' line: This week's fast un-netted one (regulars, takers)
    team = past.sort_values("GAME_DATE").groupby("key")[T].last().combine_first(
        g.sort_values("GAME_DATE").groupby("key")[T].first())
    last, played = past.groupby(T).GAME_DATE.max(), set(zip(past.key, past.GAME_DATE))
    back = rest.groupby("key").GAME_DATE.min()
    out = guess({k: back.get(k, pd.Timestamp.max) for k in fast0.index[fast0.MIN >= 10]
                 if team.get(k) in last and (k, last[team[k]]) not in played}, D, rng)
    dates = rest.drop_duplicates([T, "GAME_DATE"]).groupby(T).GAME_DATE.apply(lambda d: np.sort(d.to_numpy())).to_dict()
    parts = season_parts(pre, past, D, fast0, team, out, ex.index, ex.index.difference(base.index), dates)
    line = season_line(pre, *parts)
    line = line[line.index.isin(set(g.key))].dropna(subset=["MIN"])  # League.here: players of this season
    line0 = model.ros(pre, model.net(parts[0], parts[1]), k_min=model.MIN_SHRINK_SEASON).reindex(line.index)
    fast = fast0.reindex(line.index)
    tgp = past.drop_duplicates([T, "GAME_ID"]).groupby(T).size()
    avail = model.availability(base.GP.reindex(line.index), cur.GP.reindex(line.index).fillna(0),
                               team.reindex(line.index).map(tgp).astype(float).fillna(float(tgp.max()))
                               - model.healed(past).reindex(line.index).fillna(0))
    for k, r in out.items():  # a known return: the share of his team's games left from it (League._availability)
        if k in avail.index and len(d := dates.get(team.get(k), ())):
            avail[k] *= float((pd.DatetimeIndex(d) >= r).mean())
    v = model.zscores(line, n).sum(axis=1)
    fill = line.loc[v.nlargest(n + 10).index[n:], model.RAW].mean()  # League._waiver_level() with no free-agent list
    f = pd.DataFrame([model.FILL * fill], index=["_fill"]).assign(MIN=0.0)
    floor = float(model.zscores(pd.concat([line, f]), n).loc["_fill"].sum())
    eff = floor + avail * (v - floor)
    top = eff.nlargest(n).index
    r14 = set(past.key[past.GAME_DATE >= day(-14)])
    fa = line.index[~line.index.isin(top) & line.index.isin(r14)]
    cand = top.union(fa)
    # every candidate's games from 3 weeks before D to 4 weeks after, with the lift each had, his opponent's factor
    # (opp_factors() on what was known at D) and blowouts
    rows = g[(g.GAME_DATE >= day(-21)) & (g.GAME_DATE < day(max(PICK_H))) & g.key.isin(cand)].copy()
    regs = fast0.index[fast0.MIN >= model.REGULAR]
    lpool = fast0[fast0.index.isin(cur.index) | fast0.index.isin(regs)]
    adj = model.onoff(past, team, lpool, regs, D) if model.ONOFF_K else None
    rows[[f"l_{c}" for c in C]] = game_lifts(g[g.GAME_DATE < day(max(PICK_H))], rows, team, regs, lpool, adj).to_numpy()
    fac, one = model.opp_factors(past), np.ones(len(model.RAW))
    rows[[f"f_{c}" for c in model.RAW]] = np.stack([fac.get(o, one) for o in rows.opp]) if len(rows) else np.zeros((0, len(model.RAW)))
    rows["blow"] = rows.margin.abs() >= BLOWOUT
    W, p3, win = lin_w(line, n), p3_of(past, prev3), form_rows(rows, D)
    l3 = win["l3"]
    win.update({f"n{h}": rows[(rows.GAME_DATE >= D) & (rows.GAME_DATE < day(h))] for h in PICK_H})
    P = {w: run_parts(x, line, v, W, p3, line0) for w, x in win.items()}
    d = pd.DataFrame({"top": cand.isin(top), "avail": avail[cand], "v": v[cand], "eff": eff[cand],
                      "efff": floor + avail[cand] * (model.zscores(fast, n, line).sum(axis=1)[cand] - floor),
                      "rw": (line[model.RAW].div(line.MIN.clip(lower=1), axis=0) @ W)[cand], "line_min": line.MIN[cand]},
                     index=cand)
    d["floor"], d["out"] = floor, d.index.isin(list(out))
    d["fresh"] = [(k, last.get(team.get(k))) in played for k in cand]  # played his team's last game
    sea = past[past.key.isin(cand)]
    d["season"] = model.zscores(per_game(sea), n, line).sum(axis=1).reindex(cand)
    d["mintrend"] = (P["l3"].dmin + d.line_min - per_game(sea).MIN.reindex(cand)).reindex(cand)
    lastgame = l3.groupby("key").l_MIN.last()
    d["still"] = (lastgame >= 0.5 * P["l3"].lift_min.reindex(lastgame.index)).reindex(cand)  # his last game still lifted
    for w, p in P.items():
        keep = ["gp", "pg", "gap", "dmin"] + (["lift_min", *CAUSES] if w in ("l3", "n7", "n14") else [])
        d[[f"{w}_{c}" for c in keep]] = p[keep].reindex(cand).to_numpy(float)
    for h in PICK_H:
        d[f"n{h}_gp"] = d[f"n{h}_gp"].fillna(0)
        d[f"n{h}_tot"] = d[f"n{h}_gp"] * (d[f"n{h}_pg"] - floor).fillna(0)
    return d.rename_axis("key").reset_index().assign(day=D)


def pickup_season(season, part=0, parts=1, days=PICK_DAYS):
    """W1: pickup_day() on `days` seeded random game days of a season (week 3 to 28 days before its last game), every
    parts-th from part (seasons and parts run in parallel)."""
    use(season)
    g, base = logs(season), model.baseline(model.fetch(PREV), model.fetch(PREV2))
    ex = experts(g, base)
    pre = model.prior(base, ex)
    g = boxes(g)
    prev3 = model.gamelogs(PREV)
    prev3 = prev3.assign(key=prev3.PLAYER_NAME.map(model.norm))[["key", "FG3M", "FG3A"]]
    ok = np.sort(g.GAME_DATE[(g.GAME_DATE >= monday(g, 3)) & (g.GAME_DATE <= g.GAME_DATE.max() - pd.Timedelta(days=max(PICK_H)))].unique())
    picked = np.sort(np.random.default_rng(int(season[:4])).choice(ok, days, replace=False))
    return pd.concat([pickup_day(g, pre, base, ex, prev3, pd.Timestamp(D), np.random.default_rng((int(season[:4]), i)))
                      for i, D in enumerate(picked) if i % parts == part]).assign(season=season)


def boot(num, season, den=None, B=2000):
    """(mean, 2.5%, 97.5%) of per-day numbers (a ratio of sums with den), days resampled within each season."""
    rng, num = np.random.default_rng(0), pd.Series(num).dropna()
    den = pd.Series(1.0, index=num.index) if den is None else pd.Series(den).reindex(num.index)
    s = pd.Series(season).reindex(num.index)
    N, M = np.zeros(B), np.zeros(B)
    for x in s.unique():
        a, b = num[s == x].to_numpy(float), den[s == x].to_numpy(float)
        i = rng.integers(0, len(a), (B, len(a)))
        N, M = N + a[i].sum(1), M + b[i].sum(1)
    lo, hi = np.quantile(N / M, [0.025, 0.975])
    return num.sum() / den.sum(), lo, hi


def pick_scores(d):
    """W1 step 2: each picker's score for every row (NaN: he can't be picked by it). Blends move the model's value by
    w x a form window's gap over the line (or the last 3 games' minutes at the line's rates), availability kept."""
    blend = lambda gap, w: d.floor + d.avail * (d.v + w * gap.fillna(0) - d.floor)
    S = {"(a) model (Best adds)": d.eff, "(a') model, fast line": d.efff, "(b) last 3 games": d.l3_pg,
         "(c) last 7 days": d.d7_pg.where(d.d7_gp >= 2), "(d) last 14 days": d.d14_pg.where(d.d14_gp >= model.FORM_GP),
         "(e) season average": d.season, "(f) minutes trend": d.mintrend}
    fams = {"last 3": d.l3_gap, "7 days": d.d7_gap.where(d.d7_gp >= 2), "14 days": d.d14_gap.where(d.d14_gp >= model.FORM_GP),
            "minutes (last 3)": d.l3_dmin * d.rw, "minutes (7 days)": (d.d7_dmin * d.rw).where(d.d7_gp >= 2),
            "minutes (14 days)": (d.d14_dmin * d.rw).where(d.d14_gp >= model.FORM_GP)}
    for f, gap in fams.items():
        for w in PICK_W[1:]:
            S[f"(g) {f} {w}"] = blend(gap, w)
    return S, fams


def top_k(fa, score, k):
    """The top k of each day's pool by score: a boolean mask over fa."""
    x = fa.assign(s=score.to_numpy()).dropna(subset=["s"]).sort_values(["day", "s"], ascending=[True, False], kind="stable")
    return fa.index.isin(x.index[x.groupby("day").cumcount() < k])


def pickup_rows(seasons=("2022-23", "2023-24", "2024-25", "2025-26"), days=PICK_DAYS):
    """pickup_season() for every season, split over the machine's cores."""
    import functools
    import os
    from concurrent.futures import ProcessPoolExecutor
    parts = max(1, (os.cpu_count() or 4) // len(seasons))
    tasks = [(s, i) for s in seasons for i in range(parts)]
    with ProcessPoolExecutor(min(len(tasks), os.cpu_count() or 4)) as ex:
        return pd.concat(ex.map(functools.partial(pickup_season, parts=parts, days=days), *zip(*tasks)), ignore_index=True)


def pickups(seasons=("2022-23", "2023-24", "2024-25", "2025-26"), days=PICK_DAYS, d=None):
    """W1 (Dec 6): does the model's waiver ranking (Best adds: effective() on the season line) pick the free agent who
    really does best, against the ways a manager picks by eye, and is a hot run real? pickup_day() on `days` seeded
    random days a season (pickup_rows(), or d already built), the pickers on its waiver pool (pick_report()), again on
    the healthy part of it, then hot_streaks() and pickup_league() on this season's real league."""
    t0 = time.time()
    d = pickup_rows(seasons, days) if d is None else d
    fa = d[~d.top].reset_index(drop=True)
    print(f"\n== W1: pickups, {d.day.nunique()} random days ({days} a season, {', '.join(seasons)}), built in "
          f"{time.time() - t0:.0f} s ==\nwaiver pool: everyone outside the {TEAMS * ROSTER} best by the model's effective() "
          f"value who played in the last 14 days, {len(fa) / fa.day.nunique():.0f} a day. Truth: total = games x (value per "
          f"game - the empty slot's, {fa.floor.mean():.2f}) over the next 7 / 14 / 28 days (a game not played adds 0); "
          "value per game = zscores() against the model's pool; 95% intervals resample days within seasons.")
    pick_report(fa, seasons)
    h = fa[fa.fresh].reset_index(drop=True)
    print(f"\n== the same on the healthy pool only (played his team's last game: what a manager picking by eye sees), "
          f"{len(h) / h.day.nunique():.0f} a day ==")
    pick_report(h, seasons, full=False)
    minutes_carry(d)
    minutes_season(seasons)
    hot_streaks(d)
    pickup_league()
    print(f"\n(pickups: {time.time() - t0:.0f} s in all)")
    return d


def pick_report(fa, seasons, full=True):
    """W1 steps 2-3: every picker's top 1 / 3 / 10 each day against what they did next (total per pick), minus the
    model's paired by day, and each blend family's weight held out (fit on three seasons, scored on the fourth)."""
    sea = fa.groupby("day").season.first()
    S, fams = pick_scores(fa)
    M = {(name, k): {h: fa[top_k(fa, s, k)].groupby("day")[f"n{h}_tot"].mean() for h in PICK_H}
         for name, s in S.items() for k in PICK_K}
    ref = "(a) model (Best adds)"
    show = [x for x in S if not x.startswith("(g)")] + [f"(g) {f} {w}" for f in fams for w in ((0.3,) if "minutes" in f else (0.2,))]
    for k in PICK_K if full else (3,):
        print(f"\n-- top {k}: total per pick over the next 7 / 14 / 28 days, and minus the model's (paired by day) --")
        for name in show:
            cells = []
            for h in PICK_H:
                m, lo, hi = boot(M[name, k][h], sea)
                if name == ref:
                    cells.append(f"{m:6.1f} [{lo:5.1f}, {hi:5.1f}]")
                else:
                    dm, dlo, dhi = boot(M[name, k][h] - M[ref, k][h], sea)
                    cells.append(f"{m:6.1f} ({dm:+5.1f} [{dlo:+5.1f}, {dhi:+5.1f}])")
            print(f"  {name:<30}" + "  ".join(cells))
    if full:
        print("\n-- by season: top 3, next 14 days, total per pick (model, then each picker minus the model) --")
        print(pd.DataFrame({name: (M[name, 3][14] - (0 if name == ref else M[ref, 3][14])).groupby(sea).mean()
                            for name in show}).T.round(1).to_string())
        print("\n-- what the picks did, top 3, next 14 days: games, value per game played, minutes over his line, share "
              "with no game --")
        for name in show:
            x = fa[top_k(fa, S[name], 3)]
            print(f"  {name:<30} games {x.n14_gp.mean():4.2f}  value/game {x.n14_pg.mean():+5.2f}  minutes {x.n14_dmin.mean():+5.2f}"
                  f"  no game {(x.n14_gp == 0).mean():5.1%}  his line said {x.v.mean():+5.2f} at {x.avail.mean():.2f} avail")
    print("\n-- blends held out: w fit on three seasons (best mean total), scored on the fourth; minus the model, "
          "pooled over the four test seasons [95%], w per test season --")
    for f in fams if full else [f for f in fams if "minutes" in f]:
        names = {0: ref, **{w: f"(g) {f} {w}" for w in PICK_W[1:]}}
        cells = []
        for k in PICK_K:
            for h in PICK_H:
                per = pd.DataFrame({w: M[nm, k][h] for w, nm in names.items()})
                diff, ws = [], []
                for s in seasons:
                    on = (sea == s).reindex(per.index).to_numpy()
                    w = per[~on].mean().idxmax()
                    ws.append(w)
                    diff.append(per.loc[on, w] - per.loc[on, 0])
                dm, lo, hi = boot(pd.concat(diff), sea)
                cells.append(f"top {k:2} {h:2}d {dm:+5.1f} [{lo:+5.1f}, {hi:+5.1f}] w {'/'.join(f'{x:g}' for x in ws)}")
        print(f"  {f}:\n    " + "\n    ".join("   ".join(cells[i:i + 3]) for i in range(0, len(cells), 3)))


def minutes_carry(d):
    """W1: the minutes blend's why. How much of a minutes change over the model's line (last 3 games, 7 days, 14 days)
    is still there in the next 14 / 28 days (slope over players who played), free agents against the top TEAMS x
    ROSTER; which side of the term picks better (minutes up only, down only); and the next 14 / 28 days' value per game
    error with the line's minutes moved w of the way to the last 3 games', by group (games-weighted)."""
    print("\n-- the minutes term: the share of a minutes change over the line still there in the next 14 / 28 days "
          "(slope), by window --")
    for grp, y in (("free agents", d[~d.top]), (f"top {TEAMS * ROSTER}", d[d.top])):
        cells = []
        for w in ("l3", "d7", "d14"):
            z = y.dropna(subset=[f"{w}_dmin"])
            a, b = z[z.n14_gp > 0], z[z.n28_gp > 0]
            per = {s: np.polyfit(x[f"{w}_dmin"], x.n14_dmin, 1)[0] for s, x in a.groupby("season")}
            cells.append(f"{w} {np.polyfit(a[f'{w}_dmin'], a.n14_dmin, 1)[0]:.2f} / {np.polyfit(b[f'{w}_dmin'], b.n28_dmin, 1)[0]:.2f}"
                         f" (14d by season {' '.join(f'{v:.2f}' for v in per.values())})")
        print(f"  {grp:<12} " + "   ".join(cells))
    fa = d[~d.top].reset_index(drop=True)
    sea, S = fa.groupby("day").season.first(), pick_scores(fa)[0]
    ref = fa[top_k(fa, S["(a) model (Best adds)"], 3)].groupby("day").n14_tot.mean()
    for lab, f in (("minutes up only", lambda z: z.clip(lower=0)), ("minutes down only", lambda z: z.clip(upper=0))):
        sc = fa.floor + fa.avail * (fa.v + 0.3 * f(fa.l3_dmin * fa.rw).fillna(0) - fa.floor)
        m, lo, hi = boot(fa[top_k(fa, sc, 3)].groupby("day").n14_tot.mean() - ref, sea)
        print(f"  the last-3 minutes term at 0.3, {lab}: top 3, 14 days, minus the model {m:+.1f} [{lo:+.1f}, {hi:+.1f}]")
    a, b = top_k(fa, S["(a) model (Best adds)"], 3), top_k(fa, S["(g) minutes (last 3) 0.3"], 3)
    for lab, m in (("the model's top 3 the blend drops", a & ~b), ("the blend's top 3 the model lacks", b & ~a)):
        x = fa[m]
        print(f"  {lab}: last 3 games {x.l3_dmin.mean():+.1f} min over the line, played his team's last game "
              f"{x.fresh.mean():.0%}; next 14 days {x.n14_gp.mean():.2f} games, {x.n14_dmin.mean():+.1f} min, value/game "
              f"{x.n14_pg.mean():+.2f}, total {x.n14_tot.mean():.1f}")
    print("  value per game in the next 14 / 28 days, squared error (games-weighted) with the line's minutes moved w of"
          " the way to the last 3 games', against w 0:")
    for grp, y in (("free agents", d[~d.top]), (f"top {TEAMS * ROSTER}", d[d.top])):
        cells = []
        for h in (14, 28):
            z = y[y[f"n{h}_gp"] > 0].dropna(subset=["l3_dmin"])
            e = {w: ((z[f"n{h}_pg"] - z.v - w * z.l3_dmin * z.rw) ** 2 * z[f"n{h}_gp"]).sum() for w in (0, 0.1, 0.2, 0.3, 0.5)}
            cells.append(f"{h}d " + " ".join(f"{w}: {100 * (x / e[0] - 1):+.2f}%" for w, x in e.items() if w))
        print(f"    {grp:<12} " + "   ".join(cells))


def minutes_season(seasons=("2022-23", "2023-24", "2024-25", "2025-26"), grid=(0.1, 0.2, 0.3)):
    """W1: the same minutes term in the season line for everyone, scored as season() scores it: each Monday (weeks 1
    to 4 from the end, mondays()), rest-of-season error of season_line() with its minutes moved w of the way to the
    last 3 games' (form_rows(), per-minute rates kept) against w 0, players with 10+ games left; the top TEAMS x ROSTER
    by that Monday's value apart from the rest."""
    T, rows = "TEAM_ABBREVIATION", []
    for s in seasons:
        use(s)
        last = int(logs(s).week.max()) - 4
        for w_, m in enumerate(mondays(), 1):
            if w_ > last:
                break
            left = per_game(m["rest"]).query("GP >= 10")
            dates = m["rest"].drop_duplicates([T, "GAME_DATE"]).groupby(T).GAME_DATE.apply(lambda x: np.sort(x.to_numpy())).to_dict()
            line = season_line(m["pre"], *season_parts(m["pre"], m["past"], m["monday"], m["line"], m["team"], m["out"],
                                                       m["expert"], m["rookies"], dates))
            dm = (form_rows(m["past"], m["monday"])["l3"].groupby("key").MIN.mean() - line.MIN).reindex(line.index).fillna(0)
            top = model.zscores(line.dropna(subset=["MIN"]), TEAMS * ROSTER).sum(axis=1).nlargest(TEAMS * ROSTER).index
            for w in (0, *grid):
                L = line[model.RAW].mul((line.MIN + w * dm).clip(lower=0) / line.MIN.clip(lower=0.1), axis=0)
                e = ((L.reindex(left.index).fillna(0) - left[model.RAW]).abs() / left[model.RAW].mean()).mean(axis=1)
                rows.append((s, w, e.mean(), e[e.index.isin(top)].mean(), e[~e.index.isin(top)].mean()))
    r = pd.DataFrame(rows, columns=["season", "w", "everyone", "top", "the rest"]).groupby(["season", "w"]).mean()
    print(f"\n-- the minutes term in the season line for everyone: rest-of-season error against w 0 (season()'s measure),"
          f" by season --")
    for c in r.columns:
        x = r[c].unstack("w")
        print(f"  {c:<9} " + "   ".join(f"w {w}: " + " ".join(f"{v:+.2f}%" for v in 100 * (x[w] / x[0] - 1)) for w in grid))


def hot_streaks(d):
    """W1 steps 4 and 4b: hot runs (the last 3 games' value over the line by 1 / 2 / 3 x trend_cut(3)) and how much of
    the gap the next 7 / 14 days keep (the next window's value per game played over the same line, summed, over the
    run's), free agents against the top TEAMS x ROSTER (M8's), by minutes and by the run's main cause."""
    cut, x = float(model.trend_cut(3)), d.dropna(subset=["l3_gap"]).copy()
    x["sd"], sea = x.l3_gap / cut, d.groupby("day").season.first()
    x["main"] = x[[f"l3_{c}" for c in CAUSES]].idxmax(axis=1).str[3:]
    def keeps(y, h):  # per day: next gap summed over players who played in it, over their run's gap
        y = y[y[f"n{h}_gp"] > 0]
        g = y.groupby("day")
        return boot(g[f"n{h}_gap"].sum(), sea, g.l3_gap.sum())
    def row(y, label):
        k7, k14 = keeps(y, 7), keeps(y, 14)
        return (f"  {label:<44} n {len(y):5}  gap {y.l3_gap.mean():+5.2f}  keeps 7d {k7[0]:+.2f} [{k7[1]:+.2f}, {k7[2]:+.2f}]"
                f"  14d {k14[0]:+.2f} [{k14[1]:+.2f}, {k14[2]:+.2f}]  games 14d {y.n14_gp.mean():.1f} (none {(y.n14_gp == 0).mean():.0%})")
    print(f"\n-- step 4: hot runs, last 3 games past trend_cut(3) = {cut:.2f} over the line on that day: how much of the "
          "gap the next 7 / 14 days keep --")
    for grp, y in (("free agents", x[~x.top]), (f"top {TEAMS * ROSTER}", x[x.top])):
        for s in (1, 2, 3):
            print(row(y[y.sd >= s], f"{grp}, {s}+ sd"))
        nx = y[y.n14_gp > 0]
        print(f"  {grp}: every run, next 14 days' gap on the run's (slope) {np.polyfit(nx.l3_gap, nx.n14_gap, 1)[0]:+.3f}")
    h = x[~x.top & (x.sd >= 1)]
    print("free agents 1+ sd, by minutes in the run (over his line):")
    for lab, m in (("minutes up 3+ (role)", h.l3_dmin >= 3), ("minutes flat (-3 to +3)", h.l3_dmin.abs() < 3),
                   ("minutes down 3+", h.l3_dmin <= -3)):
        print(row(h[m], lab))
    for lab, m in (("minutes up 3+ with no teammate lift", (h.l3_dmin >= 3) & (h.l3_lift_min < 1)),
                   ("flat minutes and shooting luck > half the gap", (h.l3_dmin.abs() < 3) & (h.l3_luck > 0.5 * h.l3_gap))):
        print(row(h[m], lab))
    print(f"\n-- step 4b: why he popped off. Free agents' hot runs (1+ sd, {len(h)}): each cause's share of the gap "
          "(they add up to 1) --")
    print("  " + "  ".join(f"{CAUSE_NAMES[c]} {h[f'l3_{c}'].sum() / h.l3_gap.sum():+.2f}" for c in CAUSES))
    print("by the run's main cause (its largest part): runs, keeps 7d / 14d, and that cause's own part now -> next 7 / 14 days")
    for c in CAUSES:
        y = h[h.main == c]
        if len(y) < 10:
            continue
        own = f"{y[f'l3_{c}'].mean():+.2f} -> {y[f'n7_{c}'].mean():+.2f} / {y[f'n14_{c}'].mean():+.2f}"
        print(row(y, f"{CAUSE_NAMES[c]} ({len(y) / len(h):.0%})") + f"  own part {own}")
    t = h[h.main == "lift"]
    for lab, m in (("still lifted in his last game", t.still == True), ("not lifted in his last game", t.still != True)):  # noqa: E712
        y = t[m]
        if len(y) >= 10:
            print(row(y, f"teammates out, {lab}") + f"  lift min {y.l3_lift_min.mean():.1f} -> {y.n7_lift_min.mean():.1f}"
                  f" / {y.n14_lift_min.mean():.1f}")
    print("every run on the waiver pool (not just hot), each cause's part now against the next 14 days' (slope):")
    a = x[~x.top & (x.n14_gp > 0)]
    print("  " + "  ".join(f"{CAUSE_NAMES[c]} {np.polyfit(a[f'l3_{c}'], a[f'n14_{c}'], 1)[0]:+.2f}" for c in CAUSES)
          + f"  | minutes {np.polyfit(a.l3_dmin, a.n14_dmin, 1)[0]:+.2f}, gap {np.polyfit(a.l3_gap, a.n14_gap, 1)[0]:+.2f}")


def league_runs(lg, keys, g, prev3):
    """W1 step 5: run_parts() of these players' last 3 games on a replayed league (model.replay()): its season line,
    its value, its teams and its own split (lg.adj); line0 = the season line less its lifts ahead (League keeps no
    fully netted copy, so half of had() stays in: a hair of lift counted as role). Plus the regulars out in those games."""
    T, n, C = "TEAM_ABBREVIATION", lg.teams_n * lg.roster_n, ["MIN"] + model.RAW
    D, past = pd.Timestamp(lg.today), g[g.GAME_DATE < pd.Timestamp(lg.today)]
    team = pd.Series(lg.nba)
    l3 = form_rows(past[past.key.isin(keys)], D)["l3"].copy()
    line, wk = lg.p, lg.p_week
    regs = wk.index[(wk.MIN >= model.REGULAR) & wk.index.isin(lg.here)]
    pool = wk[wk.index.isin(past.key) | wk.index.isin(regs)]
    l3[[f"l_{c}" for c in C]] = game_lifts(past, l3, team, regs, pool, lg.adj).to_numpy()
    fac, one = model.opp_factors(past), np.ones(len(model.RAW))
    l3[[f"f_{c}" for c in model.RAW]] = np.stack([fac.get(o, one) for o in l3.opp]) if len(l3) else np.zeros((0, len(model.RAW)))
    l3["blow"] = l3.margin.abs() >= BLOWOUT
    line0 = line.copy()
    line0.loc[lg.ahead.index, lg.ahead.columns] -= lg.ahead
    s = model.sat(past, team, regs)
    sat = s.groupby([T, "GAME_ID"]).by.agg(lambda b: sorted(lg.p.at[k, "PLAYER_NAME"] for k in b))
    return run_parts(l3, line, lg.value(), lin_w(line, n), p3_of(past, prev3), line0), l3.assign(
        out=sat.reindex(pd.MultiIndex.from_arrays([l3[T], l3.GAME_ID])).to_numpy())


def pickup_league(H=14):
    """W1 step 5: the real league since the API pulls (snapshots/yahoo-<day>.json, Nov 23 on). Every add in
    yahoo_lineups.json's log, on its day's pull replayed (model.replay(): box scores before that day, the injury feed
    of the day before): his rank by effective() among that day's healthy free agents and the day's adds, his value,
    his last 3 games' gap and main cause, and what he did from that day for up to H days (total as pickups()), against
    the model's top 1 / 3 healthy free agents and the minutes blend's (pick_scores()' minutes (last 3) at 0.3) over the
    same days. Then Martin's Nov 30 / Dec 1 adds, Coulibaly and Cissoko: where Best adds ranked them that morning."""
    import contextlib, io, json
    from datetime import date, datetime, timedelta
    from zoneinfo import ZoneInfo
    day = lambda x, k: (date.fromisoformat(x) + timedelta(k)).isoformat()
    g = boxes(model.gamelogs(model.CUR))
    g = g.assign(d=g.GAME_DATE.dt.strftime("%Y-%m-%d"))
    prev3 = model.gamelogs(model.LAST)
    prev3 = prev3.assign(key=prev3.PLAYER_NAME.map(model.norm))[["key", "FG3M", "FG3A"]]
    last, pulls = g.d.max(), {model.read_snap(f)["from"]: f for f in model.pulls()}
    ET = ZoneInfo("America/New_York")
    adds = sorted({(datetime.fromtimestamp(m["ts"], ET).date().isoformat(), m["team"], model.norm(m["add"]))
                   for m in json.loads(model.LINEUPS.read_text(encoding="utf-8"))["moves"] if m["add"]})
    adds = [a for a in adds if a[0] in pulls and a[0] <= last]
    leagues = {}

    def at(x):  # the day's pull replayed, and its pieces
        if x not in leagues:
            with contextlib.redirect_stdout(io.StringIO()):
                lg = model.replay(pulls[x])
            n = lg.teams_n * lg.roster_n
            floor, v = float(lg.zfill["ros"][lg.cats].sum()), lg.value()
            l3 = form_rows(g[(g.GAME_DATE < pd.Timestamp(x)) & g.key.isin(lg.p.index)], pd.Timestamp(x))["l3"]
            dmin = l3.groupby("key").MIN.mean() - lg.p.MIN
            rw = lg.p[model.RAW].div(lg.p.MIN.clip(lower=1), axis=0) @ lin_w(lg.p, n)
            blend = floor + lg.avail * (v + 0.3 * (dmin * rw).reindex(v.index).fillna(0) - floor)
            leagues[x] = lg, n, floor, lg.effective(), blend
        return leagues[x]

    def real(lg, n, floor, ks, x):  # games from day x for up to H days: games, value per game, total
        y = g[(g.d >= x) & (g.d <= min(day(x, H - 1), last)) & g.key.isin(ks)]
        pg = model.zscores(y.groupby("key")[["MIN"] + model.RAW].mean(), n, lg.p).sum(axis=1)
        gp = y.groupby("key").size().reindex(ks).fillna(0)
        return gp, pg.reindex(ks), gp * (pg.reindex(ks) - floor).fillna(0)

    rows = []
    for x in sorted({a[0] for a in adds}):
        lg, n, floor, eff, blend = at(x)
        healthy = [k for k in lg.fa if lg.meta.get(k, {}).get("status", "") not in model.OUT and k in eff.index]
        mine = [a for a in adds if a[0] == x and a[2] in eff.index]
        pool = list(dict.fromkeys(healthy + [a[2] for a in mine]))
        order = eff[pool].sort_values(ascending=False).index.tolist()
        bord = blend[pool].sort_values(ascending=False).index.tolist()
        parts, _ = league_runs(lg, [a[2] for a in mine], g, prev3)
        ks = list(dict.fromkeys([a[2] for a in mine] + order[:3] + bord[:3]))
        gp, pg, tot = real(lg, n, floor, ks, x)
        for _, t, k in mine:
            p = parts.loc[k] if k in parts.index else None
            rows.append({"day": x, "team": t, "player": lg.p.at[k, "PLAYER_NAME"], "rank": order.index(k) + 1,
                         "eff": eff[k], "gap": p.gap if p is not None else np.nan,
                         "main": CAUSE_NAMES[p[list(CAUSES)].astype(float).idxmax()] if p is not None else "under 3 games in 14 days",
                         "games": gp[k], "pg": pg[k], "tot": tot[k], "m1": tot[order[0]], "m3": tot[order[:3]].mean(),
                         "b1": tot[bord[0]], "b3": tot[bord[:3]].mean(), "days": len(g[(g.d >= x) & (g.d <= min(day(x, H - 1), last))].d.unique())})
    A = pd.DataFrame(rows)
    print(f"\n-- step 5: the real league, {len(A)} adds on {A.day.nunique()} days {A.day.min()} to {A.day.max()} (box scores "
          f"through {last}; each add's next {H} days or fewer) --")
    print(f"  rank by effective() among healthy free agents: median {A['rank'].median():g} (quartiles "
          f"{A['rank'].quantile(.25):g}-{A['rank'].quantile(.75):g}); top 3 {(A['rank'] <= 3).mean():.0%}, top 10 {(A['rank'] <= 10).mean():.0%}")
    print(f"  total per add {A.tot.mean():.1f}, the model's top 1 / 3 over the same days {A.m1.mean():.1f} / {A.m3.mean():.1f}, "
          f"the minutes blend's {A.b1.mean():.1f} / {A.b3.mean():.1f}; by day (each day once): model top 3 minus the day's adds "
          f"{(A.groupby('day').m3.first() - A.groupby('day').tot.mean()).mean():+.1f}, blend top 3 minus model top 3 "
          f"{(A.groupby('day').b3.first() - A.groupby('day').m3.first()).mean():+.1f} ({A.day.nunique()} days)")
    for b, x in A.groupby(pd.cut(A["rank"], [0, 3, 10, 30, 999], labels=["1-3", "4-10", "11-30", "31+"]), observed=True):
        print(f"  ranked {b:5} {len(x):3} adds: total {x.tot.mean():5.1f}, value/game {x.pg.mean():+.2f}, games {x.games.mean():.1f}"
              f" over {x.days.mean():.1f} days; their last 3 games ran {x.gap.mean():+.1f} over the line")
    print("  adds by their last 3 games' main cause: " + ", ".join(f"{c} {len(x)} (total {x.tot.mean():.1f})" for c, x in A.groupby("main")))
    pd.set_option("display.width", 250)
    print("  fatty zhou's adds:\n" + A[A.team == "fatty zhou"].drop(columns="team").round(1).to_string(index=False))
    for name, x in (("Bilal Coulibaly", "2026-11-30"), ("Sidy Cissoko", "2026-12-01")):
        lg, n, floor, eff, blend = at(x)
        k = lg.find(name)
        healthy = [j for j in lg.fa if lg.meta.get(j, {}).get("status", "") not in model.OUT and j in eff.index]
        pool = list(dict.fromkeys(healthy + [k]))
        order, bord = eff[pool].sort_values(ascending=False).index.tolist(), blend[pool].sort_values(ascending=False).index.tolist()
        per = lg.value(list(dict.fromkeys(lg.fa + [k]))).sort_values(ascending=False).index.tolist()
        mine = [j for j in lg.rosters[lg.me] if j != k]  # back on waivers, as he was that morning
        w = lg._copy({lg.me: mine}, list(dict.fromkeys(lg.fa + [k])), {lg.me: set(lg.il[lg.me]) - {k}}).waivers(limit=40)
        fit = [f["name"] for f in w["free_agents"]]
        parts, l3 = league_runs(lg, [k], g, prev3)
        p, mine3 = parts.loc[k], l3[l3.key == k]
        top = order[:10]
        gp, pg, tot = real(lg, n, floor, list(dict.fromkeys(top + [k])), x)
        print(f"\n  {name}, added {x} (box scores through {day(x, -1)}): value {lg.value([k]).iloc[0]:+.2f} per game, "
              f"availability {lg.avail[k]:.2f}, effective {eff[k]:+.2f}; rank among healthy free agents by effective() "
              f"{order.index(k) + 1} of {len(order)}, by value per game {per.index(k) + 1} of {len(per)} (Best adds weighs "
              f"the top 40 by it), "
              + (f"Best adds (Waivers, your team) #{fit.index(lg.p.at[k, 'PLAYER_NAME']) + 1} of {len(fit)} at {w['free_agents'][fit.index(lg.p.at[k, 'PLAYER_NAME'])]['fit']:+.1f} win %"
                 if lg.p.at[k, "PLAYER_NAME"] in fit else f"not in Best adds' {len(fit)}")
              + f"; the minutes blend: {bord.index(k) + 1}")
        print(f"    last 3 games {', '.join(f'{r.GAME_DATE:%b %d} {r.PTS:.0f} pts {r.MIN:.0f} min {r.FGM:.0f}/{r.FGA:.0f} FG {r.FG3M:.0f}/{r.FG3A:.0f} 3P margin {r.margin:+.0f} vs {r.opp}' for r in mine3.itertuples())}")
        print(f"    regulars out in them: {'; '.join(f'{r.GAME_DATE:%b %d}: ' + (', '.join(r.out) if isinstance(r.out, list) else 'none') for r in mine3.itertuples())}")
        print(f"    his line {lg.p.at[k, 'MIN']:.1f} min {lg.p.at[k, 'PTS']:.1f} pts; the run {p.gap:+.2f} a game over it ({p.gap / float(model.trend_cut(3)):.1f} sd): "
              + ", ".join(f"{CAUSE_NAMES[c]} {p[c]:+.2f}" for c in CAUSES) + f"; minutes {p.dmin:+.1f}, from teammates out {p.lift_min:.1f}")
        print(f"    since: {gp[k]:.0f} games, value/game {pg[k]:+.2f}, total {tot[k]:.1f}; the model's top 10 that morning "
              f"{tot[top].mean():.1f} a player, its top 3 {tot[top[:3]].mean():.1f}. Ranked above him by effective():")
        for j in top:
            print(f"      {lg.p.at[j, 'PLAYER_NAME']:<24} effective {eff[j]:+5.2f} (value {lg.value([j]).iloc[0]:+5.2f}, avail {lg.avail[j]:.2f})"
                  f"  since: {gp[j]:.0f} games, value/game {pg[j]:+5.2f}, total {tot[j]:5.1f}")


def _roster_build(p, what=None):
    """rosters(): model.replay() of snapshot p with what-ifs (replay() builds League without them)."""
    import contextlib, functools, io
    orig = model.League
    model.League = functools.partial(orig, what=what) if what else orig
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return model.replay(p)
    finally:
        model.League = orig


def _roster_audit(L, label):
    """rosters(): what's wrong with This week's plan and the roster check on league L, as lines."""
    import contextlib, io
    from datetime import date, timedelta
    bad, me = [], L.me
    with contextlib.redirect_stdout(io.StringIO()):
        wk, rc, cks = L.this_week(), L.roster_check(), {c["check"]: c for c in L.checks()}
    for c in ("roster", "owners", "adds"):
        if c in cks and not cks[c]["ok"] and not (c == "adds" and "John Ball" in cks[c]["text"]):  # Dec 11: the
            bad.append(f"check {c}: {cks[c]['text'][:150]}")  # commissioner put Giddey back (Martin: not a bug)
    lg, plan = L._claimed._leaning(), wk.get("plan") or {}
    keys, start, until = lg._plan_side(plan) or lg._week_side(me)
    on = lambda d: [k for k in keys if (start.get(k) or today) <= d and (until.get(k) is None or until[k] >= d)]
    if len(keys) != len(set(keys)):
        bad.append(f"twice on the plan's roster: {L.names([k for k in set(keys) if keys.count(k) > 1])}")
    if x := [k for k in keys if any(k in ks for t, ks in L.rosters.items() if t != me)]:
        bad.append(f"the plan plays other teams' players: {L.names(x)}")
    adds = [m for m in plan.get("moves", ()) if m.get("add")]
    for m in adds:
        if (k := L.find(m["add"])) not in L.fa and k not in L._claims:
            bad.append(f"the plan adds {m['add']}, not a free agent")
        if m.get("drop") and L.find(m["drop"]) not in set(L.rosters[me]) | {L.find(a["add"]) for a in adds}:
            bad.append(f"the plan drops {m['drop']}, not on the roster")
    if len(adds) > wk["adds"]["left"]:
        bad.append(f"the plan makes {len(adds)} adds, {wk['adds']['left']} left")
    today = max(L.today, wk.get("today", L.today))
    days = [(date.fromisoformat(today) + timedelta(i)).isoformat()
            for i in range((date.fromisoformat(L.week_end) - date.fromisoformat(today)).days + 1)]
    if over := [f"{d}: {len(on(d))} for {L.roster_n} ({', '.join(L.names(on(d)))})" for d in days if len(on(d)) > L.roster_n]:
        bad.append("too many active: " + " | ".join(over[:2]))
    if len(lg.il[me]) > L.il_n:
        bad.append(f"{len(lg.il[me])} parked for {L.il_n} IL slots")
    kinds, stuck = {p["kind"] for p in rc["problems"]}, L._stuck()
    full = len(L._playing(L.rosters[me])) + len(stuck) >= L.roster_n  # Dec 27: with two open spots one is still open after him
    if "open" in kinds and (stuck and full and not L._parkable(len(stuck)) or "drop" in kinds):
        bad.append(f"an open spot with {L.names(stuck)} stuck in an IL slot or a drop needed")
    return [f"{label}: {b}" for b in bad]


def _roster_run(p):
    """rosters(): snapshot p as pulled, each of your IL players set healthy, your first healthy active player and
    the first two set out for the week. -> (problem lines, scenarios run)."""
    try:
        L = _roster_build(p)
    except Exception as e:
        return [f"{p.name}: replay failed: {type(e).__name__}: {e}"], 0
    me, out, n = L.me, [], 0
    act = L.names([k for k in L._playing(L.rosters[me]) if L.meta.get(k, {}).get("status", "") not in model.OUT])
    scen = [("as pulled", None)] + [(f"{x} healthy", {x: {"health": "healthy"}}) for x in L.names(sorted(L.il[me]))]
    scen += [(f"{', '.join(xs)} out", {x: {"health": "out", "until": L.week_end} for x in xs}) for xs in (act[:1], act[:2]) if xs]
    for label, what in scen:
        try:
            out += _roster_audit(L if what is None else _roster_build(p, what), f"{p.name} [{label}]")
            n += 1
        except Exception as e:
            out.append(f"{p.name} [{label}]: crashed: {type(e).__name__}: {e}")
    return out, n


def rosters():
    """Dec 14 (Martin: "thers always so many issues with rostering and whos on the team ... make sure it always works
    properly"): every API snapshot replayed as pulled and with what-ifs (each of your IL players healthy, one and two
    of your starters out for the week), and on each, This week's plan and the roster check held to Yahoo's rules: no
    day with more active than spots, nobody twice or another team's, adds only free agents and no more than are left,
    drops only yours, parked within the IL slots, no open spot while a player stuck in an IL slot fills it, every
    load check on rosters, owners and adds passing. Prints each break. ~45 s on 12 cores."""
    import os
    from concurrent.futures import ProcessPoolExecutor
    from pathlib import Path
    files = sorted(Path("snapshots").glob("yahoo-*.json"))
    with ProcessPoolExecutor(min(len(files), os.cpu_count() or 4)) as ex:
        res = list(ex.map(_roster_run, files))
    bad = [b for bs, _ in res for b in bs]
    print(f"{len(files)} snapshots, {sum(n for _, n in res)} scenarios, {len(bad)} problems")
    for b in bad:
        print(" ", b)
    return len(bad)

def _jump_day(p):
    """jumps(): one pull's view of every player with a 10+ minute line: {player: (next game, expected minutes in it,
    its parts, his news, his team, his teammates' news, games played)}."""
    import contextlib, io
    from datetime import date, timedelta
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        L = model.replay(p)
    news = lambda k: (L.meta.get(k, {}).get("status", ""), (L.inj.get(k) or {}).get("status"), (L.inj.get(k) or {}).get("return"),
                      L.gameday.get(k, (None,))[:2])  # Yahoo's tag, ESPN's status and date (O -> DTD moves q), a listing
    team = {}
    for k in L.p_week.index:
        team.setdefault(L.nba.get(k), []).append(k)
    gp = L.logs.groupby("key").size() if L.logs is not None else pd.Series(dtype=int)
    tg = (L.logs.drop_duplicates(["TEAM_ABBREVIATION", "GAME_DATE"]).groupby("TEAM_ABBREVIATION").size()  # his team's games
          if L.logs is not None else pd.Series(dtype=int))
    out = {}
    for k in L.p_week.index[L.p_week.MIN >= 10]:
        base = float(L.p_week.at[k, "MIN"])
        mates = tuple(sorted((j, news(j)) for j in team.get(L.nba.get(k), ()) if j != k and float(L.p_week.at[j, "MIN"]) >= 20))
        # Dec 27 (LeBron, Shamet: due back Dec 25, pulled at 11 PM with that game tipped and both still out): games since
        # his return date that are gone. Missing one drops his chance for the next (1 - RETURN_LATE^j starts over), rightly
        due, days = (L.inj.get(k) or {}).get("return"), L.game_days(k, L.week_end)
        late = sum(due <= d <= L.today and d not in days for d in L.sched.get(L.nba.get(k), ())) if due else 0
        for d in days:  # each game this week, so the same game is compared from pull to pull
            ramp, plays = L._ramp.get((k, d), 1.0), L._plays(k, d)
            out[k, d] = (d, base * ramp * plays, (round(base, 1), round(ramp, 2), round(plays, 2)), news(k), L.nba.get(k),
                         mates, int(gp.get(k, 0)), L.today, L.week_end, int(tg.get(L.nba.get(k), 0)), late)
    # G2 (Dec 14): the season's numbers on the same pull. Each player in the market's top 300 or on a roster: his season
    # value (value(), the cards' and trades' per-game z), his market price (League.market) and what can move them: his
    # news, team, teammates' news, games, owner (on waivers the pickup line counts), the pickup line's window, his ESPN
    # and FantasyPros rows, Yahoo's ranks. FantasyPros' copy as replay() picks it (L doesn't keep it)
    v, mk, owner = L.value(), L.market, {k: t for t, ks in L.rosters.items() for k in ks}
    fs = [x for x in model.DATA.glob("fp_ros_20??-??-??.json")
          if (date.fromisoformat(L.today) - timedelta(model.FP_STALE)).isoformat() <= x.name[-15:-5] <= L.today]
    fp = model.fp_line(json.loads(max(fs).read_text(encoding="utf-8")).get("players") or {}, L.p) if fs else pd.DataFrame()
    row = lambda df, k: tuple(df.loc[k, model.RAW].round(2)) if k in df.index else None
    pl = {k: (float(v[k]), float(mk.at[k, "value"]), int(mk.at[k, "rank"]), news(k), L.nba.get(k),
              tuple(sorted((j, news(j)) for j in team.get(L.nba.get(k), ()) if j != k and float(L.p_week.at[j, "MIN"]) >= 20)),
              int(gp.get(k, 0)), owner.get(k), L.pick_min.get(k), str(L.espn.get(L.p.at[k, "PLAYER_NAME"])), row(fp, k),
              tuple((L.meta.get(k, {}).get("rank") or {}).values()))
          for k in set(mk.index[mk["rank"] <= 300]) | set(owner) if k in v.index}
    st, po = L.standings(), L.playoffs or {"teams": {}}
    live = L._so_far()
    tm = {t: (st[t]["win"], po["teams"].get(t, {}).get("playoffs"), po["teams"].get(t, {}).get("title"), frozenset(ks),
              tuple(L.snap.get("records", {}).get(t, {}).values()), str(live.get(t))) for t, ks in L.rosters.items()}
    return out, {"pl": pl, "tm": tm, "today": L.today, "week_end": L.week_end, "po": L.playoff_weeks()}


def jumps(cut=4.0):
    """Dec 14 (Martin: "theres so many errors that youre finding?? why cant you check and make sure we stop getting
    these errors"): every bug that day sat on a player's day-to-day change (a claim not cleared, a return date passing,
    his 2nd game back), where no test walks a real player. So: every API pull replayed (model.replay()), each 10+ minute
    player's expected minutes in each game left this week (this week's line x his ramp x his chance to play), and each
    change of `cut`+ minutes in the same game from one pull to the next, tagged by what changed: his news, a teammate's news (20+ min regulars),
    his team, a new matchup week, a game he played. A big change with none of those is printed as UNEXPLAINED (a bug
    to look at), and so is a ramp that moves more than RAMP's biggest step (0.12) in one pull, whatever the cause (RAMP
    SKIP: Harris's 0.72 -> 1.0 after his first game back would have passed as "played"); the rest are counted by cause,
    the biggest of each listed. ~30 s on 12 cores. Ends with the count of the two that need looking at."""
    import os
    from concurrent.futures import ProcessPoolExecutor
    from pathlib import Path
    files = sorted(Path("snapshots").glob("yahoo-*.json"))
    with ProcessPoolExecutor(min(len(files), os.cpu_count() or 4)) as ex:
        days, seas = zip(*ex.map(_jump_day, files))
    rows = []
    for f0, a, f1, b in zip(files, days, files[1:], days[1:]):
        for k in a.keys() & b.keys():
            x, y = a[k], b[k]
            if abs(y[1] - x[1]) < cut and not (abs(y[2][1] - x[2][1]) > 0.15 and x[3] == y[3] and x[6]):
                continue
            # Dec 23: not one who sat since: back from a long absence, he's on a new short one and the ramp restarts
            # (measured, AUDIT.md: carrying the long one on isn't better); such a change is tagged "sat" below
            sat = y[9] - x[9] > y[6] - x[6]
            if abs(y[2][1] - x[2][1]) > 0.15 and x[3] == y[3] and x[6] and not sat:  # (his first game this season starts one)  # RAMP's steps are 0.12 at most: a bigger one with no news
                # of his skipped part of it (Harris); news (hurt, a new date) moves him to another row, rightly
                why = ["RAMP SKIP"]
                rows.append((f1.stem[-10:], f"{k[0]} ({k[1][5:]})", round(x[1], 1), round(y[1], 1), x[2], y[2], why))
                continue
            why = [w for w, c in (("his news", x[3] != y[3]), ("team", x[4] != y[4]), ("teammates' news", x[5] != y[5]),
                                  ("new week", x[8] != y[8]), ("played", y[6] > x[6]),
                                  # Dec 15: his team played and he sat (no news: a coach's DNP): no longer fresh (M27)
                                  ("sat", y[9] - x[9] > y[6] - x[6]), ("missed his return game", y[10] > x[10])) if c]
            rows.append((f1.stem[-10:], f"{k[0]} ({k[1][5:]})", round(x[1], 1), round(y[1], 1), x[2], y[2], why))
    print(f"{len(files)} pulls, {len(rows)} changes of {cut}+ min in the same game")
    by = {}
    for r in rows:
        by.setdefault(" + ".join(r[6]) or "UNEXPLAINED", []).append(r)
    for cause, rs in sorted(by.items(), key=lambda x: (x[0] not in ("UNEXPLAINED", "RAMP SKIP"), -len(x[1]))):
        print(f"\n{cause}: {len(rs)}")
        for r in sorted(rs, key=lambda r: -abs(r[3] - r[2]))[:None if cause in ("UNEXPLAINED", "RAMP SKIP", "played") else 5]:
            print(f"  {r[0]} {r[1]:32s} {r[2]:5} -> {r[3]:5} min   (line, ramp, plays) {r[4]} -> {r[5]}")
    bad = len(by.get("UNEXPLAINED", ())) + len(by.get("RAMP SKIP", ()))
    print(f"\n{bad} to look at (UNEXPLAINED + RAMP SKIP)")
    return bad + season_jumps(files, seas)


# G2 (Dec 14): season jumps' cutoffs, from the 22 pulls Nov 23-Dec 14. A change of CUT+ needs a cause; past CEIL it
# needs a strong one (a player's own news, team or owner; a team's own roster or a new week), whatever else moved.
# Seen: with every cause counted the biggest value change left was 0.14 (the z pool drifting), the biggest market one
# 4.9 (rank 9 -> 7, others re-ranked around him); weak causes alone (games, teammates, projections, Yahoo's ranks)
# moved value 1.85 at most (a free agent's game on the pickup line) and the market 16.7 (McDaniels on Yahoo's Cur rank);
# with no roster move or new week, standings 1.5, playoffs 7.0, title 2.6 points (a day's games in the live week)
SEASON_CUT = {"value": 0.5, "market": 6.0, "standings": 1.0, "playoffs": 4.0, "title": 2.0}
SEASON_CEIL = {"value": 2.5, "market": 25.0, "standings": 2.5, "playoffs": 10.0, "title": 5.0}


def season_jumps(files, seas):
    """G2 (Dec 14): jumps() for the season's numbers, on the same replays (_jump_day()'s second half): each player's
    season value (value(), z a game) and market price (League.market, 100 for #1), each team's standings win %, playoff
    and title odds, from one pull to the next. A change of SEASON_CUT+ is tagged by cause: for a player his news, team,
    teammates' news, a game, owner (on waivers his line has the pickup term), the pickup line's 14-day window, his ESPN or
    FantasyPros row, Yahoo's ranks (market only); for a team its roster (adds, drops, trades), a new week (its record),
    other teams' rosters, its players' news or games, the live week's totals, the league's playoff weeks moved (playoffs
    and title only). None: UNEXPLAINED. Past SEASON_CEIL with
    no strong cause (a player's news, team or owner; a team's roster, a new week or moved playoff weeks): TOO BIG, like RAMP SKIP (games,
    teammates and projections move a line a little a day, never that much). -> the count of both."""
    rows = []
    for f1, a, b in zip(files[1:], seas, seas[1:]):
        for k in a["pl"].keys() & b["pl"].keys():
            x, y = a["pl"][k], b["pl"][k]
            why = {w for w, c in (("his news", x[3] != y[3]), ("team", x[4] != y[4]), ("teammates' news", x[5] != y[5]),
                                  ("played", y[6] > x[6]), ("owner", x[7] != y[7]), ("pickup window", x[8] != y[8]),
                                  ("ESPN", x[9] != y[9]), ("FantasyPros", x[10] != y[10]), ("Yahoo rank", x[11] != y[11])) if c}
            for i, what, ok in ((0, "value", why - {"Yahoo rank"}), (1, "market", why & {"his news", "team", "played", "ESPN", "Yahoo rank"})):
                rows.append((f1.stem[-10:], f"{k} {what}", x[i], y[i], ok, ok & {"his news", "team", "owner"}, what))
        moved = {t for t in a["tm"] if t in b["tm"] and a["tm"][t][3] != b["tm"][t][3]}
        for t in a["tm"].keys() & b["tm"].keys():
            x, y = a["tm"][t], b["tm"][t]
            ks = [k for k in x[3] & y[3] if k in a["pl"] and k in b["pl"]]
            why = {w for w, c in (("roster", t in moved), ("new week", x[4] != y[4] or a["week_end"] != b["week_end"]),
                                  ("other rosters", bool(moved - {t})), ("its players' news", any(a["pl"][k][3] != b["pl"][k][3] for k in ks)),
                                  ("its players' games", any(b["pl"][k][6] > a["pl"][k][6] for k in ks)),
                                  ("live week", any(a["tm"][u][5] != b["tm"][u][5] for u in a["tm"].keys() & b["tm"].keys()))) if c}
            # Dec 30: the league moved its playoffs (weeks 21-23 to 20-22 on Dec 29: John Ball's title 27.4 -> 20.9)
            po = {"playoff weeks"} if a["po"] != b["po"] else set()
            for i, what in ((0, "standings"), (1, "playoffs"), (2, "title")):
                if x[i] is not None and y[i] is not None:
                    rows.append((f1.stem[-10:], f"{t} {what}", 100 * x[i], 100 * y[i], why - {"live week"} if i == 0 else why | po,
                                 why & {"roster", "new week"} | (po if i else set()), what))
    rows = [r for r in rows if abs(r[3] - r[2]) >= SEASON_CUT[r[6]]]
    by = {}
    for r in rows:
        cause = ("UNEXPLAINED" if not r[4] else "TOO BIG" if not r[5] and abs(r[3] - r[2]) >= SEASON_CEIL[r[6]] else r[6])
        by.setdefault(cause, []).append(r)
    print(f"\nSeason: {len(rows)} changes past {', '.join(f'{w} {c:g}' for w, c in SEASON_CUT.items())} (points; value in z a game)")
    for cause, rs in sorted(by.items(), key=lambda x: (x[0] not in ("UNEXPLAINED", "TOO BIG"), x[0])):
        print(f"\n{cause}: {len(rs)}")
        for r in sorted(rs, key=lambda r: -abs(r[3] - r[2]))[:None if cause in ("UNEXPLAINED", "TOO BIG") else 5]:
            print(f"  {r[0]} {r[1]:40s} {r[2]:7.2f} -> {r[3]:7.2f}   {', '.join(sorted(r[4])) or 'no news'}")
    bad = len(by.get("UNEXPLAINED", ())) + len(by.get("TOO BIG", ()))
    print(f"\n{bad} to look at (season: UNEXPLAINED + TOO BIG)")
    return bad



if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if "guard" in sys.argv:  # Dec 14: the pre-commit hook (hooks/pre-commit): roster rules and day-to-day jumps, 0 or fail
        sys.exit(1 if rosters() + jumps() else 0)
    elif "rosters" in sys.argv:
        rosters()
    elif "jumps" in sys.argv:
        jumps()
    elif "replay" in sys.argv:
        replay()
    elif "recency" in sys.argv:
        recency()
    elif "season" in sys.argv:
        season()
    elif "availability" in sys.argv:
        availability()
    elif "late" in sys.argv:
        late()
    elif "playoffs" in sys.argv:
        for games in ("fixed", "schedule"):
            playoffs(games=games, grid=((0.25, 0.6), (0.35, 0.6), (0.45, 0.6), (0.35, 0.5), (0.35, 0.7)))
    elif "gameday" in sys.argv:
        gameday()
    elif "opponent" in sys.argv:
        opponent()
    elif "lineups" in sys.argv:
        lineups()
    elif "league" in sys.argv:
        league()
    elif "offers" in sys.argv:
        offers()
    elif "habits" in sys.argv:
        habits()
    elif "replacement" in sys.argv:
        replacement()
    elif "surplus" in sys.argv:
        surplus()
    elif "fill" in sys.argv:
        fill()
    elif "stream" in sys.argv:
        stream_check()
        for run in [r for f in [a for a in sys.argv if a in STREAM_RUNS] or ["base"] for r in STREAM_RUNS[f]]:
            stream(**run)
    elif "returns" in sys.argv:
        returns()
    elif "corr" in sys.argv:
        corr()
    elif "volatility" in sys.argv:
        volatility()
    elif "news" in sys.argv:
        news()
    elif "ahead" in sys.argv:
        ahead()
    elif "rates" in sys.argv:
        ratesplit()
    elif "trend" in sys.argv:
        trend()
    elif "bench" in sys.argv:
        bench()
    elif "rookies" in sys.argv:
        rookies()
    elif "experts" in sys.argv:
        expert_ab()
    elif "yahoo" in sys.argv:
        yahoo_lines()
    elif "pickups" in sys.argv:
        pickups()
    elif "fp" in sys.argv:
        fp()
    elif "minor" in sys.argv:
        minor()
    elif "backups" in sys.argv:
        backups()
    elif "onoff" in sys.argv:
        teammates(ks=(0, 1, 2, 4, 8, 16))
    elif "teammates" in sys.argv:
        teammates([(s, u) for s in (0.25, 0.37, 0.5) for u in (0, 0.25, 0.5)])
    else:
        for games in ("fixed", "schedule"):
            report(*build(games), f"{SEASON}, games per week: {games}")
