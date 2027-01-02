"""Fantasy basketball engine: player values, team outlooks, trades, waivers, sell-high/buy-low.

Values are per game, rest of season (ROS): expert projections (Yahoo's, ESPN's) blended with the last two seasons,
shrunk toward this season as games pile up. 9-cat uses z-scores vs the rostered pool; points uses the league's
scoring weights.

9-cat decisions (trades, waivers, standings) use a matchup model on top of that: each team's expected weekly
totals -> odds of winning each category vs every other team -> what the week is worth in the standings: the share
of categories won (Head-to-Head Categories, each one counts) or the odds of winning the matchup, 5 of 9 (One Win).
A move is judged by how much it changes that win %, so a category you already dominate or can't win
stops mattering on its own (punting emerges), and the other teams' rosters are part of every answer.

CLI (prints JSON, used by Claude Code and for quick checks):
  python model.py team                      # win %, projected standings, category odds, punt suggestions
  python model.py trade --give "A" --get "B, C"
  python model.py ideas --mode finesse      # fair | finesse
  python model.py search --get "Wembanyama" --tier easy --lock "Jokic"   # offers for a target, see --help
                                            # every trade and search result is priced on the market too
  python model.py waivers                   # trades and search are scored on top of the free moves it lists
  python model.py movers                    # sell-high / buy-low
  python model.py week --vs "Team"          # this week's matchup, adds left and streams (--vs: the snapshot's opponent)
  python model.py strategy                  # punt planner: every build's waiver adds + up to 3 trades, true odds (~15s)
  python model.py news                      # ESPN news on your players and their teammates since the snapshot
  python model.py compare --players "A, B"  # 2 to 4 players side by side, with your win % with each in a roster spot
  python model.py move --add "A" --drop "B" # any add/drop: win % change this week (--day, else its best day) and season
  python model.py sources                   # when stats, box scores, schedule, injuries, projections, news, live scores were fetched
  add --punt "FT%,TOV" to any of them
"""
import argparse
import collections
import contextlib
import copy
import difflib
import functools
import gzip
import itertools
import json
import os
import re
import sys
import threading
import time
import unicodedata
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).parent
DATA = ROOT / "data"
SNAPS = ROOT / "snapshots"  # the league's text snapshots, one a day (Nov 15: 20 of them sat in the project folder)


def snapshots():
    """Every snapshot file, oldest name first: snapshots/ and any saved into the project folder (the app files those
    away when it loads them, app.refresh())."""
    return sorted([*SNAPS.glob("*snapshot*.txt"), *ROOT.glob("*snapshot*.txt")], key=lambda p: p.name)


def pulls():
    """Every Yahoo API pull's day file (snapshots/yahoo-<day>.json, yahoo.snapshot(): the day's latest pull), oldest
    first: the history's record since Nov 23, beside the text snapshots."""
    return sorted(SNAPS.glob("yahoo-*.json"), key=lambda p: p.name)


def read_snap(path):
    """A snapshot file in parse_text()'s shape: a text one parsed; an API pull's JSON (already built) with its week
    {week, start, end} from the matchup's dates on the season schedule, `from` from the matchup, no `results`."""
    path = Path(path)
    if path.suffix != ".json":
        import yahoo
        return yahoo.parse_text(path.read_text(encoding="utf-8"))
    s = json.loads(path.read_text(encoding="utf-8"))
    m = s.get("matchup") or {}
    wk = next((w for w in s.get("schedule", ()) if w["start"] <= (m.get("week_start") or "") <= w["end"]), None)
    return {**s, "from": m.get("from"), "results": s.get("results", []),
            "week": wk and {"week": wk["week"], "start": m["week_start"], "end": m["week_end"]}}


OLDER, LAST, CUR = "2024-25", "2025-26", "2026-27"
SHORT = {"2019-20": 70, "2020-21": 72}  # seasons under 82 games (COVID; 2019-20's teams played 64-75): fetch() scales GP
CATS = ["FG%", "FT%", "FG3M", "PTS", "REB", "AST", "STL", "BLK", "TOV"]
COUNTING = CATS[2:]
RAW = ["FGM", "FGA", "FTM", "FTA"] + COUNTING
POINTS = {"PTS": 1, "REB": 1.2, "AST": 1.5, "STL": 3, "BLK": 3, "TOV": -1}  # Yahoo default
SHRINK = 20  # production per minute: games of baseline minutes that count as much as this season's minutes played
# A4 (Nov 6): each stat leans on this season at its own pace in ros(): per-minute rates at RATE_K games of baseline minutes
# (else SHRINK; x k / SHRINK, so HYPE and rookies scale it), FG% and FT% at PCT_K games of baseline attempts, with
# FGM = FGA x FG%, FTM = FTA x FT%, PTS = 2 FGM + 3PM + FTM. Shot volume shows at once, steals and percentages take far
# longer: shooters 5+ points off their prior after 3-4 weeks (attempts steady) kept 1-25% of the gap rest of season,
# the one k for everything assumed 36-40%. Fitted 2022-23 to 2025-26 leave-one-season-out (rest-of-season error FG%
# -0.9 to -1.8%, FT% -2.5 to -4.6%, STL -1.2 to -3.6%, PTS -0.7 to -1.2% every season); the weekly matchups with AGE_SLOPE
# (python backtest.py [season], real schedule): category log loss 0.5178 / 0.5129 / 0.5212 / 0.5141 -> 0.5166 / 0.5124 /
# 0.5207 / 0.5137, matchup 0.5671 / 0.5421 / 0.5467 / 0.5045 -> 0.5659 / 0.5415 / 0.5462 / 0.5040
RATE_K = {"FGA": 5, "AST": 15, "STL": 60}
PCT_K = {"FG": 40, "FT": 60}
# a veteran's prior production per minute x (1 + AGE_SLOPE x (age - 27)), ages 20-36 (prior()): before it the prior ran
# +9.7% (22 and under) to -4.8% (35+) on points a minute, -0.4 to -6.8% on rebounds. Rest-of-season error -0.2 to -0.6%
# on top of RATE_K every season (LOSO picked -1.0 to -1.5%; -0.75% wins in all four)
AGE_SLOPE = -0.0075
MIN_SHRINK = 3  # minutes per game: games of baseline that count as much as this season's (a new role shows at once)
RECENT = 45  # days: this season's games weigh 0.5^(days ago / RECENT) in its per-game line (recent()). Fitted with
             # MIN_SHRINK 3 on 2022-23 to 2025-26 (python backtest.py recency, Oct 30). Rerun Nov 4 after M26 and A2
             # (rookies): against the old line (MIN_SHRINK 6, every game alike) weeks 1-6 +1.3 / -0.8 / +0.1 / -0.2%,
             # season -0.4 / -1.4 / -0.3 / -1.3% (was -2.0% everywhere). MIN_SHRINK 4 was 0.04-0.32% better over the
             # season in all four, but the weekly matchups (python backtest.py [season], what win % runs on) were worse
             # at 4 and 6 in three of four seasons (category log loss 0.5135 / 0.5128 / 0.5208 / 0.5141 at 3, real
             # schedule), so both stay; 30-60 days within 0.3%. A 7-day half-life is +5.5%: streaks don't last.
             # Slower minutes for established players' early dips gained nothing
# A6/A7 (Nov 7): the season line (p: trades, standings, waivers' season gains, Strategy, playoff weeks after this one)
# takes slower minutes, MIN_SHRINK_SEASON games of baseline, and nets out NET_SEASON of had() (what backups got while a
# regular sat: absences recur, and availability already counts the starter's missed games), plus the known lifts
# (ahead). This week (p_week) keeps MIN_SHRINK and the fully netted line: next week's minutes follow last week's.
# Fitted on 2022-23 to 2025-26 (python backtest.py season): rest-of-season error against the old season line (MIN_SHRINK,
# all of had()) -1.87 / -0.28 / -3.09 / -2.04%; no netting at all lost 2023-24 (+0.68%), a minutes-only half-life of
# 20-30 days another -0.1% (not shipped). Playoff odds (python backtest.py playoffs, real schedule) 0.3306 either way,
# title 0.2771 -> 0.2750. priced_in() keeps MIN_SHRINK's share for both lines (at 6: within 0.01%)
MIN_SHRINK_SEASON, NET_SEASON = 6, 0.5
OLDER_W, REGRESS = 0.5, 25  # baseline: a game two seasons ago counts half; 25 games of a fringe line pull small samples in
# M26: a player no expert projects (deep bench, two-way, undrafted) is pulled toward BENCH_MIN minutes at the fringe
# line's rates, not the fringe line's ~26 minutes (prior(); ros() for a rookie with no line); None = off. Fitted Nov 4
# (python backtest.py bench, 2022-23 to 2025-26): those players ran ~2 min a game high in weeks 1-6 (15.8 projected,
# 13.8 played); rest-of-season stats error -2.2 / -3.5 / -2.1 / -0.6% for everyone (theirs -7.0 / -10.6 / -6.4 / -1.6%),
# 10-15 about as good. Next week's stats (teammates) better in 2025-26 and 2024-25 too, minutes 0.3 a game lower.
# Rerun Nov 4 after A2 (rookies' faster rates, empty expert rows): everyone -2.1 / -4.3 / -2.0 / -0.4% (theirs -6.5 /
# -10.3 / -5.9 / -1.0%), still better than the fringe line every season; 15 ties it pooled (-2.2%), so 12 stays
BENCH_MIN = 12
PROJ_W = 0.6  # expert projections' weight in the pre-season line (prior()); fitted by python backtest.py replay
# a rookie (no NBA past, so no baseline): the expert line weighs ROOKIE_W in prior() (the rest is the fringe line), and
# his production per minute leans on this season at ROOKIE_K games of his minutes in ros(), not SHRINK (prior and
# rookies no expert projects alike); None = PROJ_W / SHRINK. Fitted Nov 4 (python backtest.py rookies, 2022-23 to
# 2025-26, audit #3): projected rookies' rest-of-season error -1.5 / -5.5 / -2.5 / -0.5% (weeks 1-6 -1.1 / -5.0 / -2.7
# / -1.8%, week 0 -7.9 / -1.0 / -2.3 / -2.2%), everyone's -0.07 / -0.28 / -0.21 / -0.13%; every weight 0.7-0.8 with
# 8-15 games wins in all four seasons. The expert line alone (1.0) is worse in 2 of 4: a rookie's projection is no
# surer than a veteran's, it just has nothing to blend with
ROOKIE_W, ROOKIE_K = 0.75, 10
HYPE = 10    # same, for how other managers see players (hot starts count more: 3 games = 23%, 10 games = half)
FORM_DAYS, FORM_GP = 14, 3  # recent form: value over the last 14 days, for players with 3+ games in them
# form this far (x League.u) from rest-of-season value: a trend arrow and Hot & cold, at TREND for a window of TREND_GP
# games and x sqrt(TREND_GP / games) for others (trend_cut(), M8): one standard deviation of a 14-day window's gap among
# the 156 best each Monday, 2022-23 to 2025-26 (python backtest.py trend, Nov 4: 4.1 at 3 games, 2.4 at 7, sd x
# sqrt(games) 6.3-7.2, 6.5 pooled, 6.7 in 2025-26), so a third get one whatever the window holds (30-37%; a flat 3.0
# gave 49% of 3-game windows and 22% of 7-game ones). The gap doesn't carry into the next 14 days (slope -0.07 to
# +0.02): an arrow says what happened, not what will
TREND, TREND_GP = 2.5, 7
# the pickup line (W1, Dec 6): a free agent with 3 games in the last FORM_DAYS has his season line's minutes moved
# PICK_MIN of the way to those 3 games' average, his per-minute rates kept, so Waivers, Hot pickups and the season adds
# rank on it (rostered players and This week's line never get it). python backtest.py pickups, 200 random days
# 2022-23 to 2025-26, ~280 free agents a day: the model's ranking beat picking by the last 3 games / 7 / 14 days /
# season average / minutes trend at every top 1 / 3 / 10 and 7 / 14 / 28 days; this term was the one blend that won
# held out (fit on three seasons, scored on the fourth, 0.3 in all four): top 3 over 14 days +4.0 [+2.1, +6.1] a
# pick (+16%), top 1 +6.8, all from minutes going up (a free agent's minutes change carries 35% into the next 14 days,
# a top-156 player's 21%). On everyone's line it made the top 156 worse (+0.8% rest-of-season error at 0.3)
PICK_MIN, PICK_GP = 0.3, 3
# This week's line (bt_factors*.py, Dec 15): a player outside the season's best teams x roster has its minutes moved
# WEEK_MIN of the way to his last PICK_GP games', each less the lift he had in it (game_lifts()), his per-minute rates
# kept. Next game, 63,140 fringe player-games 2021-22 to 2025-26: minutes error -6.6%, value error -0.7%, every season;
# the top 156 gain nothing, so their line stays. None: off
WEEK_MIN = 0.4
# a hot run's parts that last (W1 4b, the same run): role (minutes up with nobody out) keeps ~40% a week later,
# minutes from teammates out ~45% while they sit; hot shooting and per-minute output ~0, blowouts and the opponent
# about 1% of a run each. Free agents' hot runs (last 3 games 1+ sd over the line) keep 12% over 14 days, 4% with
# flat minutes, 0-3% when it's mostly shooting. League.why() splits a free agent's last 3 games into these
SHOOT_K3 = 100  # 3PA of league-average 3P% (0.36) a player's own 3P% is shrunk toward, for why()'s shooting part
OUT = {"O", "INJ", "IL", "IL+", "NA", "SUSP"}  # Yahoo statuses that mean "not playing now"
# Yahoo-wide (all its leagues): % that roster him and its change this week, % that start him today and its change
# since yesterday (Y4). Context only: no number reads them, the market included (A8 decides that in December)
YAHOO_PCT = ("owned", "owned_delta", "started", "started_delta")
BENCH = {"BN", "IL", "IL+", "NA"}  # Yahoo roster slots whose games don't count; any other slot (PG ... Util) starts
# a waiver move with no drop that puts an injured free agent in a free IL slot (B5: mchc allows adding straight to IL;
# Yahoo's default doesn't). _drops() offers it, _gains() scores it, free_moves() returns it as the drop
PARK = "(IL slot)"
# ESPN notes for a rest day ("George will be rested Monday", "Robinson (rest) ...", not "the rest of Sunday's game"): he
# sits one game, so he's tagged REST, not O, and isn't treated as injured (Martin, Nov 2: George and Black sat the second
# night of a back-to-back). ESPN's return date is his team's next game, so availability already counts just that one.
# "Ruled out for Wednesday's game due to rest" (Turner, Nov 11) was read as an injury until Nov 12
REST = re.compile(r"\(rest\)|\brest(ed|ing)\b|\b(due to|for|to|of) rest\b|\brest (day|purposes)\b|load management", re.I)
# ...and for a player gone from the game (Nov 6: Porziņģis "stepping away from basketball", before that "considering
# retirement"): ESPN keeps a placeholder return (Jan 2), which had him back for 68% of games left and 4th-best free agent
# by effective value. He's out for the season, dated as ESPN dates its season-ending injuries (Hukporti: Oct 1)
GONE = re.compile(r"step\w* away from (basketball|the game)|\bretir(e|ed|ing|ement)\b", re.I)
SEASON_OFF = f"{int(CUR[:4]) + 1}-10-01"
POS = ["PG", "SG", "SF", "PF", "C"]
SLOT_POS = {"G": {"PG", "SG"}, "F": {"SF", "PF"}, "Util": set(POS)}  # starting slots that take more than their own name

# Matchup model. DISPERSION, SCHED_CV and PCT_NOISE are fitted to real weeks of 2025-26 box scores (backtest.py: 20
# simulated leagues, predictions from what was known each Monday, injured regulars sitting until a rough return date as
# with ESPN's); re-run it after changing how lines are projected.
# NBA games per team in an average matchup week (the season numbers: trades, standings, Waivers' season gains). A9d,
# Nov 25: mchc's 20 regular-season matchups average 3.435 (3.335 before the NBA Cup's 2 TBD games land in week 7; two
# are 2-week matchups), Mon-Sun weeks 3.28 in 2022-23 to 2025-26. The odds barely care: backtest.py's flat-week mode,
# 3.0 to 3.8, moves category log loss under 0.0016 in every season (3.4 within 0.0006 of each one's best) and the real
# league's season win % by 0.2 points at most
GAMES_WEEK = 3.4
DISPERSION = {"FG3M": 1.75, "PTS": 3.0, "REB": 2.5, "AST": 3.0, "STL": 1.0, "BLK": 1.5, "TOV": 1.25}  # variance / mean
SCHED_CV = 0.10                                    # week-to-week swing beyond box-score noise (schedule, rest, minutes,
                                                   # and projection error); 0.12 before N9, 0.17 before it knew who's out
PCT_NOISE = 1.5                                    # FG%/FT% variance vs coin-flip shooting at each player's rate (was 1.75)
# M9: a week's categories move together. A team that gets more games or minutes than expected (or whose players were
# over-projected) wins PTS, REB, AST, 3PM, STL and BLK together and loses TO; FG% and FT% barely move with it. Measured
# on backtest.py's matchups 2022-23 to 2025-26 (the miss of each category's margin over its sd): counting stats 0.2-0.7
# apart, TO -0.3 to -0.6, one factor carrying most of it. So this week's chance to win the matchup (match_prob) has
# each category's margin load WEEK_LOAD on one shared factor (counting +, TO -, FG%/FT% 0), independent given it. With
# the week's real schedule (This week) matchup log loss 0.5459 / 0.5425 / 0.5497 / 0.5066 -> 0.5436 / 0.5418 / 0.5469 /
# 0.5046 (every season, and with the load fitted on the other three), 10-20% predictions that won 17-19% now win 15-17%.
# On an average week (One Win's season numbers) it measured no better (1 of 4 seasons) and stays off there. A loading
# per category, or one on FG%, gained nothing (python backtest.py corr)
WEEK_LOAD = 0.5
SIT_MIN = 0.003  # today's Start / sit leaves your Yahoo lineup alone for less than this share of the week (AUDIT.md Dec 21: changes under 0.3 points add nothing)
SET_MIN = 30  # minutes: a lineup pulled this close to a tip-off is the one that played (_counted; the app pulls every 15)
GH = (lambda x, w: (x, w / w.sum()))(*np.polynomial.hermite_e.hermegauss(5))  # N(0, 1) nodes, weights (3 give the same)
WEAK = 0.35                                        # a "weak spot" / punt hint: winning a category under 35% of
                                                   # weeks (about the bottom 10% of team-categories once odds are calibrated)
FILL = 0.5                                         # share of a sat-out player's games your bench/streamers cover
# (`python backtest.py fill`, Nov 16: 0.47 of 245 missed games on the real league, 0.36 by an IL move and a pickup, 0.11 a
# full lineup anyway; by team 0.11 to 0.93). Since M31 (Nov 26) each team's season numbers cover at its own rate
# (covers(), _arrs()); FILL is what that rate is shrunk toward, and player tables and z-scores keep it
                                                   # (not in backtest.py: its rosters never change, so nobody fills in)
COVER_K = 20  # M31 (Nov 26): missed games each team's own cover rate is shrunk toward FILL by (covers(); python
# backtest.py fill on Yahoo's daily lineups: predicting each team's later games from its earlier ones, 15-25 best)
HABIT_K = 180  # Y5 (Nov 24): ideal starts of the league's rate each team's own lineup habit is shrunk toward (habits();
# ~4 weeks of a team's: 0, 60, 600 all won out of sample too, python backtest.py habits)
# A status tag with no ESPN return date, on a player who sat his team's last game: the share of availability() he
# plays rest of season (python backtest.py availability, 2022-23 to 2025-26, of each team's games since Oct 30: 0.91
# after sitting 1 game, 0.79 over all, 0.69 after 11+). SUSP is a guess. A tagged player who played his team's last game
# isn't cut (_availability()).
STATUS_AVAIL = {"GTD": 0.91, "DTD": 0.91, "O": 0.8, "SUSP": 0.8, "INJ": 0.7, "IL": 0.7, "IL+": 0.7, "NA": 0.0}
# Game-day designations (M16): ESPN's note names the NBA's listing for one game ("is listed as questionable for
# Wednesday's game"), and that game alone counts at how often players so listed played. Refit Jan 2 on the NBA's 5 PM
# injury reports, 2021-22 to 2025-26, 20+ minute players: questionable 9,430 listings, 55% played (51-59% by season);
# doubtful 1,259, 3%; probable 3,649, 93%. This season's ESPN notes (python backtest.py gameday): 60% of 581, 10% of 58,
# 90% of 114. Nov 3's 48% and 10% rested on 29 and 4 games; 55% and 5% predict better in all five seasons
GAMEDAY = {"probable": 0.92, "questionable": 0.55, "doubtful": 0.05}
DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
# the weekday with or without "'s" (Nov 12: "questionable for Wednesday against the Bucks", "probable to play Wednesday",
# "to face the Knicks on Wednesday" were 17 of 144 listings in the note log, read as plain injuries; they play alike)
DAY = r"\b(" + "|".join(DAYS) + r")(?:'s|s'|\b)"


def listed(words):
    """A designation (one of words) and the weekday it's for, within 60 characters of one sentence, taking the one
    nearest the day: "downgraded from questionable to doubtful ahead of Saturday's game" is doubtful (Nov 21, AI GM
    note: read as questionable, 48% to play for 10%). backtest.py gameday fits GAMEDAY with the same rule."""
    w = "|".join(words)
    return re.compile(r"\b(" + w + r")\b(?:(?!\b(?:" + w + r")\b)[^.]){0,60}?" + DAY, re.I)


LISTED = listed(["probable", "questionable", "doubtful", "game-time decision"])
# Availability (availability()): a game of his better past season counts AVAIL_PAST of one this season, pulled toward
# AVAIL_T by AVAIL_K games. Fitted on 2024-25 and 2025-26 (python backtest.py availability: each Monday's guess vs the
# share of games left that players who were playing then suited up for). Past games barely predict it (correlation
# 0.04-0.18, this season's 0.26), and the worse past season adds nothing, so one lost season isn't fragility.
AVAIL_PAST, AVAIL_K, AVAIL_T = 0.2, 50, 0.7
# One long absence that's healed doesn't count (Dec 31, Martin on Ingram: "past doesn't matter, only going forward"):
# HEAL_MISS+ of his team's games in a row, and HEAL_BACK+ played since. Such players were guessed at 0.69 and played
# 0.77, low in all four seasons (docs/bt-dec31/absence.py); leaving it out makes trades' numbers truer in all four
# (trade_value.py, squared error -0.8%). Every other missed game still counts: ignoring them all is 3.8% worse.
HEAL_MISS, HEAL_BACK = 10, 10
# Healthy but benched (Jan 2, fullseason.py: called 75%, played 54%): off ESPN's list, no tag, yet he sat his team's last
# game(s). {games sat in a row, up to: how often he plays the next}, a cap on This week's chance. Fitted on 2021-22 to
# 2025-26 (docs/bt-jan2/benched.py, 21,600 such games off the NBA's reports; the same slope at every minutes level);
# this season's pulls, not in the fit: log loss 0.807 to 0.589 over 1,538 games, benched_now.py. 10+ is kept at twice what it measured
BENCHED = {1: 0.53, 2: 0.44, 4: 0.37, 9: 0.20, 999: 0.10}
# Late-season rest (A9d #9, Nov 26): in the NBA's last three weeks teams rest players and shut them down, so a player
# plays fewer of those games than availability() says, which is fit on all the games left. 2021-22 to 2025-26, the 200
# best each Monday 1-19 who played their team's last game (python backtest.py late): 0.870-0.923 of the guess in the
# last three weeks a season, 1.01-1.08 before them. Each season held out on the other four: 0.883-0.896, squared error
# better in all five (-6.3% pooled). Dec 29 (the league moved its playoffs a week earlier, off the NBA's last week): by
# week from the NBA season's end, the last one first, whatever weeks the fantasy playoffs are: most of the rest is the
# last week's. A week's games count at its LATE x rate (_late_season()). Not by value tier (no gain held out). By the
# team's record it holds only from March (Mondays
# 19-20: bottom 8 of 30 0.60-0.80, middle 1.01-1.04, top 8 0.95-1.01, -10% held out; from Mondays 1-19 it loses
# 2022-23): ROADMAP's Waiting on data
LATE = (0.79, 0.93, 0.96, 0.96)
# Late news (M17): a player who played his team's last game is ruled out for the next one at HAZARD x (1 - his
# availability) a game, and ONE_GAME of those absences last only that game (else he misses the rest of the week).
# 2022-23 to 2025-26, the 156 best players each Monday (python backtest.py news, Nov 3): 7.2% of games, 5.4% in the
# healthiest fifth to 10.1% in the least, HAZARD 0.30-0.36 a season; ONE_GAME 0.55-0.57. The add plan keeps its last add
# for that unless the move beats it (_reserve())
HAZARD, ONE_GAME = 0.33, 0.56
# This week (M27, fresh_plays()): a player who played his team's last game plays his j-th game from today at that same
# chain, (1 - h)(1 - h(1 - ONE_GAME))^(j-1), h = HAZARD x (1 - availability): injuries come in spells, so the next game
# runs healthiest and each later one a little less. 2022-23 to 2025-26 from every day of the week (python backtest.py
# ahead, Nov 4, 121k player-games): played 0.930 / 0.893 / 0.874 / 0.858 of his next / 2nd / 3rd / 4th game, the chain
# within 2% of each (the flat WEEK_K 0.45 it replaces: +3.2% / -1.0% / -3.1% / -4.9%), the rest of the week from each
# weekday within 1% (was 0.998 Monday to 1.026 Sunday), Brier 84.2 -> 83.6 a thousand games, the same every season
# Back-to-backs (M28, Nov 9): the night after a game he played, a player sits far more often (rest days, sore knees):
# the 156 best each Monday, 2022-23 to 2025-26, played 87.0% of those games against 93.5% of the rest (every season:
# 86-90% vs 93-94%; the least available fifth 75% vs 92%, 32 and older 80% vs 93%), where the chain said 92.7% of
# both. So that game's own hazard is HAZARD x B2B[0], any other game's x B2B[1] (the pooled HAZARD holds both kinds);
# the chain's carry (absences that run on) stays on HAZARD. `python backtest.py ahead` fits and checks it
B2B = (1.8, 0.88)
# Dec 30 (Martin's note on Ingram, who sat his first back-to-back since his heel): B2B split by whether he missed one of
# his team's last BACK_N games. The second night was played 77% after a recent absence, 91% without (the pooled B2B said
# 85 and 88%); every season alike (K / HAZARD 2.1-3.5 against 1.1-1.5; `python backtest.py ahead`)
BACK_N, B2B_LATE, B2B_STEADY = 6, (2.8, 0.98), (1.36, 0.85)
# His own back-to-backs (Jan 1, Martin on Paul George, 87% after sitting one game of 5 of Boston's first 7): b2b_habit()
# moves his chance to sit a second night by his own record. 28,473 second nights, 2021-22 to Jan 1, every season held out
# of its own fit: log loss 0.4017 -> 0.3966, better in all six. Players who sat one in half or more (3+ so far) sat the
# next 38.7% (the model said 20.2%), under a quarter 8.5% (10.5%). First nights not shipped: better in five, worse in
# 2022-23. `python backtest.py ahead`; docs/bt-jan1/
HABIT_N, HABIT_MU, HABIT_W = 12, 0.124, 0.75
# Tonight's game once the day's injury reports are in (Dec 30, Martin on Jaylen Brown, off the report and shown at 71%):
# a player nobody lists sits at REPORTED x (1 - his availability), a back-to-back or not. NBA 5 PM reports 2021-22 to
# 2026-27, 15+ minute players not on them: 97.9% of 86,101 played who had played the last game (K 0.06-0.11 a season;
# the chain said 86-93%), 97.5% of 1,589 who were listed out for it and had missed 1-2. ESPN's feed this season is as good
# from REPORT_AT, ET hour (any game, a back-to-back's second night: its reports come the same day, 90% at 1 PM, 97% at 5)
REPORTED, REPORT_AT = 0.09, (13, 17)
# Coming back (B11, Nov 6, Martin: "we're not certain they're coming back that day"), This week only. ESPN's return date
# is a guess, mostly the next game after the one he's ruled out for: a player it lists out until a date (not a rest day,
# not listed for that game: M16) played his team's 1st game from it 24% of the time, 2nd 39%, 3rd 63%, against
# availability's 67-71% (this season's daily feeds, Oct 27-Nov 4, 41 rotation players, `python backtest.py returns`).
# So he's back by his j-th game from it at 1 - RETURN_LATE^j (fitted 0.62, 90% range over players 0.46-0.72; each half
# of the archive 0.63 / 0.51). Small sample: refit as the feeds pile up
# B15 (Nov 9): by ESPN's status. The 0.62 was fitted on Out players and used for Day-To-Day ones too, who are back
# sooner: feeds Oct 27-Nov 8, day-to-day players (not listed for a game, not resting) played their 1st / 2nd / 3rd
# game from the date 45 / 66 / 67% of the time (47 with 15+ minutes), Out players 23 / 44 / 47% (67), where both counted
# 28 / 45 / 55%. Fitted apart: Day-To-Day 0.35 (90% range 0.20-0.51), Out 0.63 (0.47-0.72); 0.4 until more feeds
# Jan 2 (Martin: "go to the past and see what past prediction dates were and how off they generally were"): 73 archived
# copies of ESPN's injury page, 2023-24 to 2025-26 (docs/bt-jan2/): the 1,490 dates given 411 players listed out were
# played on 28 / 36 / 41 / 46% of the time, his 1st to 4th game from it (26 / 43 / 53 / 59 by 1 - 0.62^j); the real return
# was a median 4 to 7 days late however far off the date was. Still out for the j-th at a x q^(j-1), fitted on those and
# this season's daily feeds, each season weighing the same: better in every season held out for Out and Day-To-Day, in
# three of four for a note that he'll be re-evaluated (202 dates, 23 / 27 / 26 / 32%)
RETURN_LATE = {"O": (0.58, 0.78), "DTD": (0.34, 0.68), "re-evaluated": (0.64, 0.92)}
REEVAL = re.compile(r"re-?evaluat", re.I)
# Listed for a game (M16), his team's games after it: back by the m-th one at 1 - LISTED_LATE^m. 2021-22 to 2025-26, the
# NBA's 5 PM injury reports, 15+ minute players, injuries (Dec 15 backtest and its review): after a doubtful listing on
# the day before's report (442) they played the next three 35 / 52 / 57% of the time, after one on the last report
# before tip (869) 46 / 56 / 62%, against 73% of games overall; q fitted 0.54-0.59 and 0.42-0.46 by season left out,
# 0.55 kept (the morning listing the app mostly reads). Questionable (6,288 last listings): 72 / 76 / 77% against 75%.
# Before, a listing switched the wait off: a doubtful player counted at his full rate from his next game. {} turns it off
LISTED_LATE = {"doubtful": 0.55, "questionable": 0.08}
# ...and his first games back run short (minutes restrictions, conditioning): PTS+REB+AST vs his last 10 before it, for
# 15+ minute players, by team games missed (2022-23 to 2025-26 box scores, 9,000 returns, every season within 3%:
# `python backtest.py returns`): (most games missed, his 1st, 2nd, ... game back; 1 after). Out since before the
# season counts as the longest. Fitted on 15+ minute players, used for all (Dec 23: AUDIT.md)
RAMP = ((2, (0.96, 0.98)), (5, (0.91, 0.94, 0.97, 0.98)), (10, (0.86, 0.90, 0.96)), (20, (0.78, 0.89, 0.89, 0.98)),
        (float("inf"), (0.71, 0.72, 0.73, 0.82) + (0.94,) * 6))
# The NBA opponent (D1, Nov 24): each game this week counts his line x what the other team allowed per game so far ÷ the
# league's, per stat (pace and defense together), shrunk toward 1 by OPP_K of its games (opp_factors()). `python
# backtest.py opponent`, 2022-23 to 2025-26, 77,373 games of 15+ minute lines on each Monday's ros(): against the fifth of
# teams allowing the fewest blocks players made 0.864 of the line, the most 1.123 (factor 0.86 / 1.16); PTS 0.976 /
# 1.059, STL 0.933 / 1.121; with it every fifth reads 0.97-1.05; weekly matchups better in all four seasons
# (docs/MODEL.md §3). The full factor (b = 1) fits: b fitted per stat is
# 0.73-1.05, every held-out season gains at 0.8-1.0 (squared error a game -0.2 to -0.9% by stat, BLK most), and K 5-40
# is within 0.03%. None: off
OPP_K = 10
# Teammates' injuries (lifts()), fitted on 2025-26 box scores (python backtest.py teammates): while a regular (REGULAR+
# minutes) sits, SHARE of his minutes go to teammates playing 10+, split by their room under ROOM minutes x
# e^(ROLE x role similarity) and played at their own rates; USAGE of the USAGE_STATS those minutes don't replace go to
# the same players by their output. The rest goes to the end of the bench. SHARE was 0.37 (the in-sample fit, each
# sitter alone) until M4 (Oct 28): with everyone out at once spread together and the preseason projection's part taken
# out (priced_in()), next week's stats are best at 0.5 in 2025-26 and out of sample in 2024-25, minutes better still
# A9d #7 (Nov 25, backtest.py's scored() on 2022-23 to 2025-26): ROOM 36 -> 40 lowers next week's stats error for
# players a sitter lifts and for everyone in all four seasons (30 < 33 < 36 < 40 <= 48; 48 loses minutes in 2025-26);
# ROLE 0-2 flat within 0.0003, kept; ONOFF_K 2 better minutes in 3 of 4 but worse stats in all 4, 4 kept
REGULAR, SHARE, ROOM, ROLE, USAGE = 25, 0.5, 40, 0.5, 0.25
# M25 (measured by python backtest.py minor): a sitter under FULL minutes (only when REGULAR is below it) hands out
# SHARE_LOW of his, not SHARE; CAP_GIVE caps what one sitter hands out, the team's own split (onoff()) included, at
# his own minutes
FULL, SHARE_LOW, CAP_GIVE = 25, 0.15, False
# Backups (python backtest.py backups, Nov 17): ROLE and USAGE for a sitter under FULL minutes, so a backup center's minutes go to
# the next center rather than across the bench. None: ROLE / USAGE. Only matters with REGULAR below FULL (off as shipped)
ROLE_LOW, USAGE_LOW = None, None
# Each team's own split (onoff(), M13): a receiver's minutes in this season's games a regular sat, vs his games with him,
# pull that sitter's lifts() minutes toward what really happened, as if the rule's guess were worth ONOFF_K games.
# Minutes only: shots in a couple of games are mostly noise (Bey's 25 on his usual 26 min)
ONOFF_K = 4
TERM_DAYS = (7, 30)  # a teammate's absence that lifts a player: short-term if he's back within a week, medium within a month
USAGE_STATS = ["FGM", "FGA", "FTM", "FTA", "PTS", "AST", "TOV"]  # rebounds, steals, blocks and threes barely move

# Playoff odds (season_sim()): how far a team's real weeks land from its projected odds, as logit shifts on every
# category's odds. SEASON_SD: one per team for the whole season (players beating or missing their projection, injuries);
# WEEK_SD: one per matchup (a big week moves most categories together). Without them the rest of a season's category
# wins would spread about 2x too narrowly (2.6x from week 0, 1.8x from week 10). Fitted on 2025-26 (python backtest.py
# playoffs): WEEK_SD matches a week's spread, SEASON_SD the rest of the season's from each Monday (0.37-0.39 in weeks
# 0-1, 0.31-0.36 after), and both give the best playoff log loss (0.351, naive 0.441). A team's strength also drifts
# (its edge in weeks 0-4 carries 0.57 into weeks 5-9, 0.32 into the playoff weeks), but a weekly drift term gained
# nothing. Its rosters never change, so real leagues swing a bit more. Rechecked with the real schedule (M2, Nov 4):
# 0.35 / 0.6 still on the diagonal (log loss 0.3444, title 0.2631); 0.4 / 0.65 0.3430 / 0.2614, too close to move
# Rerun after A2 (Nov 4; its leagues draft differently now, so the levels aren't comparable): 0.35 / 0.6 0.3233 /
# 0.2588, within 0.0001 of 0.35 / 0.5 and 0.7; 0.25 and 0.45 0.3266 / 0.3263
SEASON_SD, WEEK_SD, SIMS = 0.35, 0.6, 4000

# Trade market: what managers pay for a player, from his market rank (League.market): 100 x MARKET^(rank - 1).
# Steep, so a star is worth more than the sum of spare parts: rank 1 = 100, 25 = 48, 50 = 22, 100 = 5, 150 = 1.
# ponytail: starting guess; tune with the trade log (N6).
MARKET = 0.97
# Games until Yahoo's Cur rank counts half in the market (League.market). Market only: HYPE's 10, averaging ranks, let 4
# cold games sink Jalen Brunson (Pre 27, Cur 217) to #81 behind a hot Paul George (Pre 75, Cur 23) at #50 (Martin, Oct 28:
# managers don't trade like that). ponytail: a guess like MARKET; tune with the trade log (N6)
CHASE = 20
# A drafted player Yahoo doesn't rank (below yahoo.MAX_RANK per game: out since the draft, like Ingram) takes this
# as his current rank in the market.
UNRANKED = 500
# Market price cut for a player out with a return date: x (1 - OUT_DISCOUNT x share of his team's games left he misses).
# Out half the season left = 0.63 of his price, out for good 0.25. ponytail: a guess like MARKET; tune with M6's offers.
OUT_DISCOUNT = 0.75
# How far a drafted player's market rank moves toward his ESPN rest-of-season projection rank (geometric; League._market).
# Nov 24: LaMelo (drafted 24, Cur 90, ESPN 20) 43 -> 30 and Amen Thompson (19, 79, 47) 29 -> 36. Off since Nov 25 (Martin:
# Boozer, drafted 48 / Cur 45 / 98% rostered, at #72): ESPN's file is its preseason projection, never updated (A9c), so this
# pulled breakouts toward preseason (Boozer ESPN 99th, Davion Mitchell 131st). backtest.py offers: 0 reads 8 of 19 real
# answers right (0.5: 5), every turned-down offer of Martin's right, the league's trades at a 55% median gap (78%). At 0:
# Boozer #72 -> #52, Mitchell #132 -> #71, LaMelo #29 -> #45, Amen Thompson #39 -> #32
ROS_WEIGHT = 0
# A9c: a player drafted while out (missed his NBA team's first OUT_START games) and back now (has played, off ESPN's
# injury list) starts from his ESPN per-game rank instead of his draft pick, which carried the games he was expected to
# miss, now past (Martin, Nov 25, on Ingram: drafted 97th while out, ESPN 80). ROS_BACK switches it (False: the pick).
OUT_START, ROS_BACK = 5, True
# Hot & cold ONLY, never trades (Martin, Nov 2: "a lot of ppl lean on yahoo current rank ... it should be a mix tho ...
# only for hot and cold and not regular trading"): sell high and buy low price players with Yahoo's current rank
# counting half after this many games instead of CHASE's, so a run moves the price (6 games in: 55% current, 45%
# preseason). Trades, Will they say yes and the finder keep CHASE (League.market). ponytail: a guess like CHASE; tune with M6
HOT_CHASE = 5
# Players traded together are worth less than their sum: managers pay for the best player in a deal (the side taking
# the rest needs roster spots for them), so a package counts its best player in full and each next one at PACKAGE
# times the one before: 100%, 70%, 49%. Three players for one star cost more than their market sum (Martin, Oct 30:
# "if you're consolidating a lot like 3 for 1 then it's hard for ppl to accept even if market is similar"). At 0.7 a
# 2nd- plus a 3rd-round player is even for a 1st-rounder, the usual rule of thumb (it puts the second at 0.64). Balanced
# deals barely move; a throw-in can't dodge it (he counts least). ponytail: a guess like MARKET; tune with the trade log (M6)
PACKAGE = 0.7
EVEN = 5  # market gap (%) that still reads as "even"
# A free move never drops a player the market ranks in the first CHIP rounds (CHIP x teams: 96 in a 12-team league):
# he's a trade chip, sold rather than cut (M3: under FT%+TO the model dropped Lillard, market #33, for Vucevic, and
# every trade and plan was scored on top of it). Waivers' Suggested moves skip him too and say "sell him instead".
# ponytail: a rank cutoff; tune if chips pile up
CHIP = 8
CHIPPED = 1e6  # search()'s drop order: a chip's value plus this, so he's cut last (and a deal cutting one is skipped)
# Trade search difficulty: (min gain for you, min gain for them, both win %; market gap range, % you gain on market).
# easy: they win on market and you still gain. fair: market within 15%, an offer that looks even. finesse: market even
# or in their favour, but the fit is strongly yours. hard: you win on market, needs a pitch (or FAIR_FIT, below).
# No tier overpays over 30%.
# ponytail: starting guesses like the knobs above; tune once real offers get accepted or turned down.
TIERS = {"easy": (0.5, -1, -30, -EVEN), "fair": (1, -np.inf, -15, 15), "finesse": (1.5, -2.5, -30, EVEN),
         "hard": (3, -6, EVEN, np.inf)}
# hard's second route: you win on market by up to this and both teams gain in real odds, so the fit is the pitch ("you
# may send slightly lesser players, as long as the fit helps them", Martin, Oct 26). It was part of fair (both ways)
# until Oct 28, when fair's 15-29% gaps read as unfair (Martin: "some of them don't seem really fair")
FAIR_FIT = 30
VERDICT, MOVE, GUARD = 0.5, 0.5, 1  # trade accept/decline beyond +-; waiver move worth listing; most a cats/team goal
                                    # search may cost you
# M30, Aim for the title (Martin, Nov 24: "if punting fg give me more title odds i wanna be able to see that ... cause i
# wanna win the title"). TITLE_BAR: title-odds points a build, trade or waiver move must gain to be picked on Title
# (Strategy's verdict, trade()'s and add_drop()'s). Seed noise at SIMS (Nov 24, real league, 10 seeds): a build's title
# odds sd 0.58-0.88 points, the gap between two builds on the same seed 0.34-0.97, a trade's or a waiver move's
# 0.49-0.80, so 2 points is about 2 sd of the noisiest gap (16,000 sims cut a gap's to 0.33, at 0.2 s a run, not 0.06)
TITLE_BAR = 2
# The title finder (search(goal="title")): a deal may cost up to TITLE_COST win % (One Win terms, x League.s) while
# your playoff odds stay at PO_FLOOR or above (below it already: they mustn't fall); each team's best TITLE_DEPTH deals
# on the playoff-week score (_po_score()) are re-scored with the season sim.
TITLE_COST, PO_FLOOR, TITLE_DEPTH = 2.5, 0.9, 8
AIMS = ("season", "title")  # Aim for: the regular season (win %, the default) or the title
# The win-% cutoffs above (and accept()'s) are in One Win terms. A categories league's win % moves about 2.5x less
# per move (measured Oct 26 on the real league), so League scales them by this.
CAT_SCALE = 0.4
# Punt planner (strategy()): staying balanced, every single-category punt, and these pairs
PAIRS = [("FT%", "TOV"), ("FG%", "TOV"), ("FG%", "FT%"), ("AST", "TOV"), ("FG3M", "FT%"), ("FG%", "FG3M")]


ACCEPT = ["Long shot", "Maybe", "Likely yes"]


def accept_level(mkt, their_net, s=1.0):
    """How likely the other manager says yes, as an index into ACCEPT: mostly on market value (priced()'s diff_pct), a
    little on real fit. Within 15% on the market, or a lowball up to FAIR_FIT that helps them, is at least a Maybe.
    Works on arrays (search() ranks with it)."""
    likely = (mkt <= -EVEN) & (their_net > -s)
    return np.where(likely, 2, np.where((mkt <= TIERS["fair"][3]) | ((their_net > 0) & (mkt <= FAIR_FIT)), 1, 0))


def accept(mkt, their_net, s=1.0):
    return ACCEPT[int(accept_level(mkt, their_net, s))]


def package(values):
    """Market value of players traded together: the best in full, each next one at PACKAGE times the one before."""
    return float(sum(v * PACKAGE ** i for i, v in enumerate(sorted(values, reverse=True))))


def priced(give, get, sums=None):
    """A trade on the market, from the market value each side ends up with (roster spots included). diff_pct: what
    you gain as a share of the bigger side, so a deal is the same size from both ends (+20% for you = -20% for them).
    give / get are packages (package()), what acceptance reads; sums: the same with each side's plain sum, shown next
    to it as "sum" (Martin, Oct 31: see both)."""
    d = round(100 * (get - give) / max(give, get, 1), 1)
    out = {"give": round(give, 1), "get": round(get, 1), "diff_pct": d,
           "verdict": "even" if abs(d) < EVEN else f"you overpay {-d:.0f}%" if d < 0 else f"they overpay {d:.0f}%"}
    return {**out, "sum": priced(*sums)} if sums else out


def punts(p):
    """Punted categories from the app, the CLI or the AI GM: a list or "FT%,TOV" text, any case, Yahoo's TO / 3PTM
    for TOV / FG3M. KeyError for anything else, so a typo never quietly scores unpunted."""
    p = [{"TO": "TOV", "3PTM": "FG3M", "3PM": "FG3M"}.get(c.strip().upper(), c.strip().upper())
         for c in (p.split(",") if isinstance(p, str) else p or []) if c.strip()]
    if bad := [c for c in p if c not in CATS]:
        raise KeyError(f"Can't punt {', '.join(bad)}: pick from {', '.join(CATS)}")
    return list(dict.fromkeys(p))


def weights(text):
    """Category weights from the CLI or the AI GM, "PTS=2, TOV=0.5" -> {"PTS": "2", "TOV": "0.5"} (League._leaning()
    checks them); None for no text."""
    return {c.strip(): x.strip() for c, _, x in (p.partition("=") for p in (text or "").split(",") if p.strip())} or None


def norm(name):
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    name = re.sub(r"[^a-z0-9 ]", "", name)
    return " ".join(re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", name).split())


class Back(str):
    """The day one of yours, dropped this week, is back on your roster (S5): a starts()-style first day that also says
    his first stretch ran from `first` (None: today) through `off`. game_days() is the one place that reads it."""
    def __new__(cls, day, off, first=None):
        x = super().__new__(cls, day)
        x.off, x.first = off, first
        return x


def match(name, keys, data=False):
    """The stats key a name means (League.find): the same name once accents and Jr/III are dropped, a unique last name
    ("Jokic", "Gilgeous-Alexander"), or a close spelling. None when nothing fits, or when it could be more than one
    player: a shared last name ("Johnson") or two spellings about as close ("Jaylen Williams": Jalen or Jaylin), so a
    trade never quietly gets the wrong one.
    data: a name from a feed, not typed: a close spelling also needs first and last names that start alike (Nic / Nicolas,
    S. / Shai, Jokich). Jan 2: Nikola Jović, hurt and with no stats yet, read as Jokić and had him out; of this
    season's 639 names only "S. Gilgeous-Alexander" needs the closeness at all."""
    k = norm(name)
    if k in keys:
        return k
    if last := [x for x in keys if x.endswith(" " + k)]:
        return last[0] if len(last) == 1 else None
    # a close spelling starts with the same letter (Jalen / Jaylen): Nov 23, Dane Goodwin (no stats yet) read as Jordan
    # Goodwin, listing him twice in Waivers and overwriting his tag and rank with Dane's
    close = difflib.get_close_matches(k, keys, n=2, cutoff=0.8)
    score = [difflib.SequenceMatcher(None, k, x).ratio() for x in close]
    one = close[0] if len(close) == 1 or len(close) == 2 and score[0] - score[1] > 0.05 else None
    if not one or one[:1] != k[:1]:
        return None
    like = lambda a, b: a.startswith(b) or b.startswith(a)
    return one if not data or like(k.split()[0], one.split()[0]) and like(k.split()[-1], one.split()[-1]) else None


# Freshness (Q9): the caches load() reads, as (key, label, file in data/, refresh window in hours, what's lost without it)
SOURCES = [("stats", "Stats", f"stats_{CUR}.csv", 12, "this season's stats"),
           ("logs", "Box scores", f"gamelogs_{CUR}.csv", 12, "recent form, the card's recent lines and teammates' injury boosts"),
           ("schedule", "Schedule", f"schedule_{CUR}.json", 24, "NBA games per week (a flat 3.4 is used)"),
           ("opponents", "Opponents", f"opponents_{CUR}.json", 24, "each game's NBA opponent (This week counts every "
            "game at the player's own line)"),
           ("injuries", "Injuries", "injuries.json", 3, "ESPN's injury notes and return dates (Yahoo's tags still count)"),
           ("projections", "Projections", f"projections_{CUR}.json", 24, "ESPN's projections (Yahoo's still count)"),
           ("fantasypros", "FantasyPros", "fp_ros.json", 24, "FantasyPros' rest-of-season projections (the model's own "
            "line runs alone, as before Nov 26)"),
           ("news", "News", "news_index.json", 3, "ESPN's news"),
           ("live", "Live scores", "live.json", 0.5, "tonight's games: the score waits for tomorrow's box scores and "
            "games under way still count as to play")]
FAILED = {}  # cache file name -> why its last refresh failed in this process; a good refresh clears it


def fetch(season, max_age_hours=None):
    """Per-game stats from stats.nba.com, cached in data/, GP out of 82 games (SHORT). The current season refreshes when
    the cache is stale; offline, the old copy (logged in FAILED for freshness()). No copy at all and no network raises."""
    cache = DATA / f"stats_{season}.csv"
    stale = max_age_hours and cache.exists() and time.time() - cache.stat().st_mtime > max_age_hours * 3600
    stale = stale or cache.exists() and "AGE" not in pd.read_csv(cache, nrows=0).columns  # prior()'s AGE_SLOPE
    if not cache.exists() or stale:
        try:
            from nba_api.stats.endpoints import leaguedashplayerstats
            df = leaguedashplayerstats.LeagueDashPlayerStats(
                season=season, per_mode_detailed="PerGame", timeout=60).get_data_frames()[0]
            _save_csv(df[["PLAYER_NAME", "TEAM_ABBREVIATION", "GP", "MIN"] + RAW + ["AGE"]], cache)
            FAILED.pop(cache.name, None)
        except Exception as e:
            FAILED[cache.name] = str(e)[:200]
            if not cache.exists():
                raise
            print(f"Couldn't refresh {cache.name} ({e}); using the old copy.", file=sys.stderr)
    df = keyed(pd.read_csv(cache))
    return df.assign(GP=df.GP * 82 / SHORT[season]) if season in SHORT else df


TRICODE = {"GS": "GSW", "NY": "NYK", "SA": "SAS", "NO": "NOP", "PHO": "PHX", "WSH": "WAS", "UTAH": "UTA", "BRK": "BKN",
           "CHO": "CHA"}  # Yahoo/ESPN short forms -> NBA tricodes


def _write(path, text):
    """Write a copy, then swap it in: the app's live() thread, a Refresh and the AI GM's model.py runs read these
    files while another writes them, and never see half of one."""
    path.parent.mkdir(exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _save_csv(df, cache):
    """A fetched table in for its cache (as _write()), unless it came back empty or short: a season's stats and box
    scores only grow, so fewer rows than the saved copy's (5% off) is a bad reply and the old copy stays (the caller
    logs it in FAILED). An empty stats table read as nobody having played this season. With no saved rows anything
    goes: before opening night the season's tables are empty."""
    old = sum(1 for _ in open(cache, encoding="utf-8")) - 1 if cache.exists() else 0
    if old > 0 and len(df) < 0.95 * old:
        raise ValueError(f"{len(df)} rows came back, the saved copy has {old}")
    _write(cache, df.to_csv(index=False, lineterminator="\n"))  # "\n": write_text adds Windows' own line ends


def _json(req, timeout=60):
    """A JSON reply, asked for gzipped (Nov 13: ESPN's injury feed is 1.2 MB plain and took 5-19 s of every Refresh;
    gzipped it's 57 KB, about a second). req: a URL or a urllib Request."""
    req = urllib.request.Request(req) if isinstance(req, str) else req
    req.add_header("Accept-Encoding", "gzip")
    with urllib.request.urlopen(req, timeout=timeout) as r:
        raw = r.read()
    return json.loads(gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw)


def _cached(cache, hours, get, force=False):
    """Read a JSON cache, refreshing it with get() when older than `hours` (or `force`). Offline: the stale cache, or {}.
    A failed refresh is logged in FAILED for freshness(), and an empty reply is one (ESPN's feeds answer {} when
    something's wrong on their side: no injuries at all read every injured player as healthy)."""
    if force or not cache.exists() or time.time() - cache.stat().st_mtime > hours * 3600:
        try:
            DATA.mkdir(exist_ok=True)  # get() may archive the day's copy there
            if not (got := get()):
                raise ValueError("an empty reply")
            _write(cache, json.dumps(got, ensure_ascii=False))
            FAILED.pop(cache.name, None)
        except Exception as e:
            FAILED[cache.name] = str(e)[:200]
            print(f"Couldn't refresh {cache.name} ({e}); using {'the old copy' if cache.exists() else 'nothing'}.",
                  file=sys.stderr)
    return json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}


def schedule(season=CUR, force=False):
    """{NBA tricode: sorted game dates "YYYY-MM-DD"} from stats.nba.com, cached in data/ for a day. The same fetch
    writes opponents()' file (D1), so the two always agree. A side still TBD (the NBA Cup's knockouts) is left out:
    no NaN team, and its opponent's game has no opponent yet (factor 1).
    Dec 1 (the AI GM's note Nov 30; Martin: "they only have 4 games cause theyre in the nba cup no?"): regular-season
    games only (gameId 002: not preseason, not the Cup final, which doesn't count), and a team short of the others'
    total while a game still has no teams (the 8 quarterfinalists at 81: a semifinal or the losers' 82nd game) gets
    one on the first such game's date, until the NBA names it.
    ponytail: the losers' real date isn't posted; the semifinal's (Dec 8) stands in, the same 14-day matchup"""
    def get():
        from nba_api.stats.endpoints import scheduleleaguev2
        d = scheduleleaguev2.ScheduleLeagueV2(season=season, timeout=60).get_data_frames()[0]
        d = d[d.gameId.astype(str).str.startswith("002")]
        day, out, opp = pd.to_datetime(d.gameDate).dt.strftime("%Y-%m-%d"), {}, {}
        ok = lambda t: isinstance(t, str) and bool(t)
        tbd = []
        for a, b, dt in zip(d.homeTeam_teamTricode, d.awayTeam_teamTricode, day):
            if not ok(a) and not ok(b):
                tbd.append(dt)
            for t, o in ((a, b), (b, a)):
                if ok(t):
                    out.setdefault(t, []).append(dt)
                    if ok(o):
                        opp.setdefault(t, {})[dt] = o
        if tbd and out:
            top = max(map(len, out.values()))
            for t, ds in out.items():
                ds += [min(tbd)] * (top - len(ds))
        if out:
            _write(DATA / f"opponents_{season}.json", json.dumps(opp))
        return {t: sorted(ds) for t, ds in out.items()}
    return _cached(DATA / f"schedule_{season}.json", 24, get, force)


def opponents(season=CUR):
    """{NBA tricode: {game date: the other team's tricode}} (D1): written by schedule()'s fetch (refetched now if the
    file isn't there yet). Offline with no file: {}, and This week counts every game at the player's own line."""
    f = DATA / f"opponents_{season}.json"
    schedule(season, force=not f.exists())
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else {}


def opp_factors(logs):
    """{NBA tricode: what that team allowed per game ÷ the league's per team-game, as a RAW array} from these box scores
    (D1): its opponents' team totals in its games, shrunk toward 1 by OPP_K games. {} with OPP_K None or no box scores.
    ponytail: pace and defense in one number per stat; home / away and rest left out"""
    if OPP_K is None or logs is None or not len(logs) or "MATCHUP" not in logs:
        return {}
    tg = logs.assign(OPP=logs.MATCHUP.str[-3:]).groupby(["GAME_ID", "OPP"])[RAW].sum()  # a team's line in one game
    by, n = tg.groupby(level="OPP"), tg.groupby(level="OPP").size()
    f = (by.mean() / tg.mean()).mul(n, axis=0).add(OPP_K).div(n + OPP_K, axis=0)
    f["FTM"] = f["FTA"]  # his FT% is his own: a defense sends him to the line, it doesn't make his free throws
    return {t: r.to_numpy(float) for t, r in f.iterrows()}


def injuries(force=False):
    """{player name: {status, note, return}} from ESPN's public injury feed, cached for 3 hours (`force`: refetch now,
    keeping the old copy if that fails), each day's last copy kept as data/injuries_<date>.json: the return dates it
    gave, to measure backtest.py's RETURN_NOISE against later.
    ponytail: unofficial endpoint (personal use); if ESPN changes it, this goes quiet and Yahoo's status tags still work."""
    def get():
        url = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
        feed = _json(url, 30)
        status = {"Out": "O", "Day-To-Day": "DTD", "Suspension": "SUSP"}
        out = {i["athlete"]["displayName"]: {"status": status.get(i.get("status"), ""), "note": i.get("shortComment", ""),
                                             "return": i.get("details", {}).get("returnDate", ""), "date": i.get("date", ""),
                                             "team": i["athlete"].get("team", {}).get("abbreviation", "")}
               for team in feed.get("injuries", []) for i in team.get("injuries", [])}
        if not out:  # before the day's archive: an empty feed isn't the day's last copy
            raise ValueError("ESPN's injury feed came back empty")
        (DATA / f"injuries_{date.today()}.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        # every note the first time it's seen (the day's archive keeps only its last copy, so a morning "questionable"
        # upgraded by tip-off was lost): what M16's rates are refit on
        log, seen = DATA / "injury_notes.jsonl", set()
        if log.exists():
            seen = {(r["name"], r["note"]) for r in map(json.loads, log.read_text(encoding="utf-8").splitlines())}
        with open(log, "a", encoding="utf-8") as f:
            for name, i in out.items():
                if (name, i["note"]) not in seen:
                    f.write(json.dumps({"name": name, "seen": datetime.now(timezone.utc).isoformat(timespec="seconds"), **i},
                                       ensure_ascii=False) + "\n")
        return out
    return _cached(DATA / "injuries.json", 3, get, force)


def listed_on(day, n=10):
    """{player name: the last day, of the n up to `day`, ESPN's feed listed him} from injuries()' daily archive."""
    out = {}
    for i in range(n, -1, -1):
        f = DATA / f"injuries_{day - timedelta(i)}.json"
        if f.exists():
            out.update(dict.fromkeys(json.loads(f.read_text(encoding="utf-8")), (day - timedelta(i)).isoformat()))
    return out


ESPN_STAT = {"MIN": "40", "FGM": "13", "FGA": "14", "FTM": "15", "FTA": "16", "FG3M": "17", "PTS": "0", "REB": "6",
             "AST": "3", "STL": "2", "BLK": "1", "TOV": "11"}  # ESPN's stat ids (checked Oct 27: PTS = 2 FGM + 3PM + FTM)


def espn(season=CUR):
    """{player name: per-game projection} from ESPN's public fantasy API (its season projection), cached a day, each
    day's copy kept as data/projections_<date>.json for a later fit. A past season gives its preseason projection,
    fetched once: 2025-26's misses that season as much as baseline() does, so it wasn't updated with hindsight.
    ponytail: unofficial endpoint like injuries(); if ESPN changes it, this goes quiet and Yahoo's projections still work."""
    yr = int(season[:4]) + 1
    def get():
        only = {"players": {"limit": 2000, "sortPercOwned": {"sortPriority": 1, "sortAsc": False},  # a sort is required
                            "filterStatsForSourceIds": {"value": [1]},  # 1 = projections
                            "filterStatsForSplitTypeIds": {"value": [0]}, "filterStatsForExternalIds": {"value": [yr]}}}
        req = urllib.request.Request(f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{yr}/segments/0"
                                     "/leaguedefaults/3?view=kona_player_info", headers={"X-Fantasy-Filter": json.dumps(only)})
        players = _json(req)["players"]
        out = {p["player"]["fullName"]: {c: round(a[i], 2) for c, i in ESPN_STAT.items() if i in a}
               for p in players for s in p["player"].get("stats", ())
               if s.get("statSourceId") == 1 and s.get("seasonId") == yr and (a := s.get("averageStats"))}
        if not out:
            raise ValueError("ESPN's projections came back empty")
        if season == CUR:
            (DATA / f"projections_{date.today()}.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
        return out
    return _cached(DATA / f"projections_{season}.json", 24 if season == CUR else np.inf, get)


# P1 (Nov 26): FantasyPros' rest-of-season projections, blended into both lines (League.p, p_week) at w = FP_W x FP_K /
# (FP_K + games this season) (fp_w(), fp_blend()). python backtest.py fp, 6 seasons with ESPN's preseason file (2017-18
# to 2024-25, 18,394 player-Mondays): rest-of-season error -0.54% in-sample, -0.26% held out (W, K fit on the other five
# seasons; 4 of 6 better), 0-5 games this season -1.90%, back from 10+ missed with 1-5 played (Ingram) -0.69%. Alone it's
# 6-26% worse than the model's own line in every group, so it only tops up players with few games
FP_W, FP_K = 0.3, 20
FP_PAGE = "https://www.fantasypros.com/nba/projections/ros-overall.php"
FP_API = "https://api.fantasypros.com/public/v2/json/nba/{yr}/projections?type=ros&stype=avg&stat_values=precise&fpIds="
FP_COLS = {"PTS": "PTS", "REB": "REB", "AST": "AST", "BLK": "BLK", "STL": "STL", "3PM": "FG3M", "TO": "TOV", "MIN": "MIN"}
FP_MIN = 300  # a page copy with fewer players is a bad one: the API instead (493 on Nov 26)
# the API's free tier answers 10 players a call, ~100 calls a day by its terms, yet a 429 came at the day's 51st call
# (Nov 26, the backup's real test: 45 answered a second apart). One backup try a day, at most this many calls, 1.5 s
# apart: the page's first 400 players (it lists them best first)
FP_CALLS = 40
FP_STALE = 9  # days: an older copy isn't blended (backtest.py fp measured copies up to 9 days old)
BROWSER = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"


def fp_table(html):
    """FantasyPros' projections page (its table id="data", 2014 to now) -> {name: {its column: number}}, totals as
    printed (GP = games left), plus `fpid` (its player id, from the link's fp-id-NNNN) where the page has one: the
    API backup asks by id (fp_api())."""
    i = html.find('id="data"')
    t = html[i:html.find("</table>", i)] if i >= 0 else ""
    head = re.findall(r"<th[^>]*>([^<]*)</th>", t[:t.find("<tbody")])
    out = {}
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", t[t.find("<tbody"):], re.S):
        name = re.search(r'href="/nba/players/[^"]*"[^>]*>([^<]+)</a>', row)
        cells = re.findall(r"<td[^>]*>([^<]*)</td>", row)
        if name and len(cells) == len(head) - 1:
            out[name.group(1).strip()] = {h: float(c.replace(",", "") or 0) for h, c in zip(head[1:], cells)}
            if fid := re.search(r"fp-id-(\d+)", row):
                out[name.group(1).strip()]["fpid"] = int(fid[1])
    return out


def fp_api(ids, season=CUR):
    """FantasyPros' API (the page's backup): these player ids' rest-of-season lines as fp_table() rows (its per-game
    numbers x its games, so fp_line() reads both alike: Nov 26, 10 players' matched the page's to its rounding), and
    why it stopped short ("" when it didn't). FANTASYPROS_API_KEY from .env (never printed). The free tier answers 10
    players a call, so it's one try a day (data/fp_api.json: the day and its calls), FP_CALLS calls at most, 1.5 s
    apart; a failed call ends it with the players it has (none: it raises). No retry."""
    log, today = DATA / "fp_api.json", date.today().isoformat()
    tried = json.loads(log.read_text(encoding="utf-8")) if log.exists() else {}
    if tried.get("day") == today:
        raise ValueError(f"its API was tried already today ({tried.get('calls')} calls)")
    from dotenv import dotenv_values
    key = os.environ.get("FANTASYPROS_API_KEY") or dotenv_values(ROOT / ".env").get("FANTASYPROS_API_KEY")
    if not key or not ids:
        raise ValueError("no FANTASYPROS_API_KEY in .env" if not key else "no player ids from an earlier copy of the page")
    out, calls, short, n = {}, 0, "", lambda p, f: float(p.get(f) or 0)
    try:
        for i in range(0, min(len(ids), 10 * FP_CALLS), 10):
            time.sleep(1.5 if calls else 0)
            calls += 1
            req = urllib.request.Request(FP_API.format(yr=season[:4]) + ",".join(map(str, ids[i:i + 10])),
                                         headers={"x-api-key": key, "User-Agent": BROWSER})
            try:
                got = _json(req, 30).get("player", ())
            except Exception as e:
                if not out:
                    raise
                short = f"{len(out)} of {len(ids)} players (call {calls}: {str(e)[:100]})"
                break
            for p in got:
                g = n(p, "games_played")
                out[p["name"]] = {"PTS": n(p, "points") * g, "REB": n(p, "rebounds") * g, "AST": n(p, "assists") * g,
                                  "BLK": n(p, "blocks") * g, "STL": n(p, "steals") * g, "FG%": n(p, "field_goals_pct"),
                                  "FT%": n(p, "free_throws_pct"), "3PM": n(p, "three_points_made") * g, "GP": g,
                                  "MIN": n(p, "minutes") * g, "TO": n(p, "turnovers") * g, "fpid": p.get("fpid")}
    finally:
        _write(log, json.dumps({"day": today, "calls": calls}))
    return out, short


def fantasypros(force=False):
    """FantasyPros' rest-of-season projections (P1): {source: "page" | "api", error: why the page failed (api only),
    players: {name: fp_table() row}}, cached a day like espn(), each day's copy kept as data/fp_ros_<date>.json (this
    season's own record). Its page first (server-rendered, no login; a browser User-Agent); if that fails or lists
    under FP_MIN players, its API for the ids the last copy listed (fp_api(), its first 10 x FP_CALLS). Both down:
    the old copy, in FAILED for freshness() (or {}: the model runs alone)."""
    cache = DATA / "fp_ros.json"
    def get():
        try:
            req = urllib.request.Request(FP_PAGE, headers={"User-Agent": BROWSER, "Accept-Encoding": "gzip"})
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
            players = fp_table((gzip.decompress(raw) if raw[:2] == b"\x1f\x8b" else raw).decode("utf-8", "replace"))
            if len(players) < FP_MIN:
                raise ValueError(f"the page listed {len(players)} players")
            out = {"source": "page", "players": players}
        except Exception as e:
            page = f"its page: {str(e)[:150]}"
            print(f"Couldn't read FantasyPros' page ({e}); trying its API.", file=sys.stderr)
            old = next((f for f in [cache, *sorted(DATA.glob("fp_ros_20??-??-??.json"), reverse=True)] if f.exists()), None)
            old = json.loads(old.read_text(encoding="utf-8")).get("players", {}) if old else {}
            try:
                players, short = fp_api([r["fpid"] for r in old.values() if r.get("fpid")])
                out = {"source": "api", "error": page + (f"; its API stopped at {short}" if short else ""), "players": players}
            except Exception as e2:
                raise RuntimeError(f"{page}; its API: {str(e2)[:150]}") from e2
        _write(DATA / f"fp_ros_{date.today()}.json", json.dumps(out, ensure_ascii=False))
        return out
    return _cached(cache, 24, get, force)


def fp_line(tab, line):
    """FantasyPros' totals (fp_table()) as per-game lines on `line`'s players (match()ed names; a name two rows share is
    left out): counting stats over its GP, makes = its FG% / FT% x the model's attempts (the page has no FGA / FTA; the
    API's are left unused, so both sources give the same line). backtest.py fp measured exactly this."""
    d = pd.DataFrame.from_dict(tab, orient="index")
    d = d[d.GP > 0] if len(d) else d
    keys = {n: match(n, line.index, data=True) for n in d.index}
    d = d[[k is not None for k in keys.values()]].rename(index=keys)
    d = d[~d.index.duplicated(keep=False)]
    out = pd.DataFrame({m: d[c] / d.GP for c, m in FP_COLS.items()}, index=d.index, dtype=float)
    out["FGA"], out["FTA"] = line.FGA.reindex(out.index), line.FTA.reindex(out.index)
    out["FGM"], out["FTM"] = d["FG%"] * out.FGA, d["FT%"] * out.FTA
    return out


def fp_w(gp, W=None, K=None):
    """FantasyPros' weight in a player's line at `gp` games this season: W x K / (K + gp), FP_W and FP_K unless given
    (0.3 at none, 0.15 at 20)."""
    W, K = FP_W if W is None else W, FP_K if K is None else K
    return W * K / (K + np.asarray(gp, float))


def fp_blend(m, f, w):
    """The model's per-game lines m blended with FantasyPros' f (fp_line(): the same rows, RAW columns, as arrays) at
    weight w (a number or one per row, fp_w()): w x f + (1 - w) x m for each stat, PTS too. backtest.py fp's error is
    this. PTS from the blended makes instead (2 FGM + 3PM + FTM over the model's own) measured worse: -0.49% against
    -0.54%, PTS alone +0.31% against -0.39% (Nov 26): FantasyPros' points carry its own shot volume."""
    w = np.asarray(w, float).reshape(-1, 1) if np.ndim(w) else w
    return w * f + (1 - w) * m


def fp_on(line, tab):
    """P1: `line` (a per-game frame with GP_CUR, ros()'s) with each player FantasyPros projects (tab: fp_table() rows)
    blended in at fp_w(his games this season), in place; everyone else, and MIN (not scored), unchanged."""
    if not tab:
        return line
    f = fp_line(tab, line)[RAW].dropna()
    k = f.index
    line.loc[k, RAW] = fp_blend(line.loc[k, RAW].to_numpy(float), f.to_numpy(float), fp_w(line.loc[k, "GP_CUR"]))
    return line


def news_index():
    """{player name: [ESPN id, time of his latest news (UTC ISO) or None]} for ESPN's 1000 most-owned players, cached
    3 hours. ponytail: unofficial endpoint like espn()."""
    yr = int(CUR[:4]) + 1
    def get():
        only = {"players": {"limit": 1000, "sortPercOwned": {"sortPriority": 1, "sortAsc": False},  # a sort is required
                            "filterStatsForSourceIds": {"value": [1]},  # any stats filter: none at all sends 3 MB
                            "filterStatsForSplitTypeIds": {"value": [0]}, "filterStatsForExternalIds": {"value": [yr]}}}
        req = urllib.request.Request(f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{yr}/segments/0"
                                     "/leaguedefaults/3?view=kona_player_info", headers={"X-Fantasy-Filter": json.dumps(only)})
        players = _json(req)["players"]
        utc = lambda ms: datetime.fromtimestamp(ms / 1000, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        return {p["player"]["fullName"]: [p["player"]["id"], (t := p["player"].get("lastNewsDate")) and utc(t)]
                for p in players}
    return _cached(DATA / "news_index.json", 3, get)


NEWS, news_lock = DATA / "news.json", threading.Lock()


def news(keys, since=""):
    """{stats key: ESPN's fantasy news on him (Rotowire's blurbs), newest first: [{date (UTC ISO), headline, story}]}
    for the keys ESPN lists (news_index()) with news since `since`. A player's news is fetched again only once the index
    shows something newer; kept in data/news.json. Offline: what's saved."""
    ix = news_index()
    names = {norm(n): n for n in ix}
    found = {k: ix[names[m]] for k in keys if (m := match(k, names, data=True)) and (ix[names[m]][1] or "") >= since}
    read = lambda: json.loads(NEWS.read_text(encoding="utf-8")) if NEWS.exists() else {}
    with news_lock:
        saved = read()
    def get(pid):
        url = f"https://site.api.espn.com/apis/fantasy/v2/games/fba/news/players?playerId={pid}"
        try:
            with urllib.request.urlopen(url, timeout=20) as r:
                feed = json.load(r).get("feed", [])
        except Exception as e:
            print(f"Couldn't fetch news for ESPN player {pid} ({e}).", file=sys.stderr)
            return None
        return [{"date": x["published"], "headline": x.get("headline", ""), "story": x.get("story", "")}
                for x in feed if x.get("type") == "Rotowire"]
    stale = {str(pid): last for pid, last in found.values() if saved.get(str(pid), {}).get("last") != last}
    if stale:
        with ThreadPoolExecutor(8) as ex:
            got = {pid: {"last": stale[pid], "items": items} for pid, items in zip(stale, ex.map(get, stale)) if items is not None}
        with news_lock:  # re-read: the card and the panel can fetch at once
            saved = {**read(), **got}
            _write(NEWS, json.dumps(saved, ensure_ascii=False))
    return {k: [x for x in saved[str(pid)]["items"] if x["date"] >= since]
            for k, (pid, _) in found.items() if str(pid) in saved}


def gamelogs(season=CUR, max_age_hours=None):
    """Every player's regular-season box scores from stats.nba.com, keyed like the stats, cached in data/ and refetched
    once older than max_age_hours. Offline: the old copy, or None."""
    cache = DATA / f"gamelogs_{season}.csv"
    if not cache.exists() or max_age_hours and time.time() - cache.stat().st_mtime > max_age_hours * 3600:
        try:
            from nba_api.stats.endpoints import leaguegamelog
            g = leaguegamelog.LeagueGameLog(season=season, player_or_team_abbreviation="P", timeout=90,
                                            season_type_all_star="Regular Season").get_data_frames()[0]
            _save_csv(g, cache)
            FAILED.pop(cache.name, None)
        except Exception as e:
            FAILED[cache.name] = str(e)[:200]
            print(f"Couldn't refresh {cache.name} ({e}); using {'the old copy' if cache.exists() else 'nothing'}.",
                  file=sys.stderr)
    if not cache.exists():
        return None
    g = pd.read_csv(cache, parse_dates=["GAME_DATE"])
    g = g[g.WL.notna()]  # a game still being played has no result yet (Oct 31: CHA-PHI at halftime, Maxey 17 min)
    return g.assign(key=g.PLAYER_NAME.map(norm))


# Live scores (M18): nba_api's live endpoints (cdn.nba.com): today's games with tip-off and status (1 not started, 2 under
# way, 3 final), and each started game's box score. Checked Nov 3 on 4 of Nov 2's games: its played lines equal
# stats.nba.com's game logs (84 players, every stat)
LIVE_POLL = 5  # minutes between live fetches while a game is on (live_on()); else SOURCES' half hour
LIVE_STAT = {"FGM": "fieldGoalsMade", "FGA": "fieldGoalsAttempted", "FTM": "freeThrowsMade", "FTA": "freeThrowsAttempted",
             "FG3M": "threePointersMade", "PTS": "points", "REB": "reboundsTotal", "AST": "assists", "STL": "steals",
             "BLK": "blocks", "TOV": "turnovers"}


def live_on(games, now=None):
    """A game under way, or past its tip-off (within 3 hours: a postponed one never starts) and not yet marked: live
    scores refetch every LIVE_POLL minutes then, and app.py's live() polls that often."""
    now = now or datetime.now(timezone.utc)
    return any(g["status"] == 2 or g["status"] == 1 and timedelta(0) <= now - datetime.fromisoformat(g["tip"]) < timedelta(hours=3)
               for g in games.values())


def next_poll(games, idle, now=None):
    """Seconds until app.py's live() polls again: LIVE_POLL minutes while a game is on (live_on()), else `idle` seconds
    or a minute after the next tip-off if that comes first, so its players lock on time."""
    now = now or datetime.now(timezone.utc)
    if live_on(games, now):
        return LIVE_POLL * 60
    return min([idle] + [(t - now).total_seconds() + 60 for g in games.values()
                         if g["status"] == 1 and (t := datetime.fromisoformat(g["tip"])) > now])


def _box(game):
    """{player name: {team, played, sat: inactive or a not-playing reason (DND_INJURY, DND_REST...), RAW}} from a live
    box score's game."""
    return {p["name"]: {"team": t["teamTricode"], "played": p.get("played") == "1",
                        "sat": p.get("status") != "ACTIVE" or bool(p.get("notPlayingReason")),
                        **{c: p.get("statistics", {}).get(f, 0) for c, f in LIVE_STAT.items()}}
            for t in (game["homeTeam"], game["awayTeam"]) for p in t.get("players", ())}


def game_left(g):
    """Share of a live game (scores()' entry) still to play, by its period and clock: 1 before its box score has a
    period (just tipped), 0 once final; regulation is 48 minutes, an overtime counts what's left of it against them.
    Dec 6 (Martin: "as soon as the game times start the win rate drops dramatically"): a starter's game left the rest
    of the week at tip-off while his live line was still near 0; now the part left counts (starts(), _week_plan())."""
    if g.get("status", 1) >= 3:
        return 0.0
    m = re.match(r"PT(\d+)M([\d.]+)S", g.get("clock") or "")
    p, c = g.get("period") or 0, int(m[1]) + float(m[2]) / 60 if m else 0.0
    if not p:
        return 1.0
    return max(0.0, ((4 - p) * 12 + c) / 48 if p <= 4 else c / 48)


def scores(force=False):
    """Live games (M18): {"games": {game id: {date (ET, as the schedule's), tip (UTC), status, teams [away, home],
    players: _box()}}}: today's from nba_api's live scoreboard, each under way or final with its box score (a final one
    fetched once), and the last two days' kept from the last copy, so last night's late games count until the box scores
    (gamelogs()) have them. Cached in data/live.json: refetched every LIVE_POLL minutes while a game is on (live_on()),
    else every half hour, now with `force`. Fails soft: no scoreboard keeps the old copy (FAILED), no box score that
    game's last one."""
    cache = DATA / "live.json"
    old = json.loads(cache.read_text(encoding="utf-8")).get("games", {}) if cache.exists() else {}

    def get():
        from nba_api.live.nba.endpoints import boxscore, scoreboard
        keep = (date.today() - timedelta(2)).isoformat()
        games = {i: g for i, g in old.items() if g["date"] >= keep}
        for g in scoreboard.ScoreBoard(timeout=30).get_dict()["scoreboard"]["games"]:
            games[g["gameId"]] = {**games.get(g["gameId"], {}), "date": g["gameEt"][:10], "tip": g["gameTimeUTC"],
                                  "status": g["gameStatus"], "teams": [g["awayTeam"]["teamTricode"], g["homeTeam"]["teamTricode"]]}
        for i, g in games.items():
            if g["status"] > 1 and g.get("box") != 3:  # under way, or final without its final box score yet
                try:
                    try:
                        b = boxscore.BoxScore(i, timeout=30).get_dict()["game"]
                    except ValueError:  # an empty answer (Dec 6: the two late games, 4th quarter, for minutes): once more
                        time.sleep(2)
                        b = boxscore.BoxScore(i, timeout=30).get_dict()["game"]
                    g.update(status=b["gameStatus"], box=b["gameStatus"], players=_box(b),
                             period=b.get("period"), clock=b.get("gameClock"),  # how much is left (game_left())
                             at=datetime.now(timezone.utc).isoformat(timespec="seconds"))  # when (checks()' totals)
                except Exception as e:  # the box only exists from tip-off; keep the last one
                    print(f"Couldn't fetch game {i}'s box score ({e}).", file=sys.stderr)
        return {"games": games}
    return _cached(cache, LIVE_POLL / 60 if live_on(old) else 0.5, get, force)


def freshness(now=None, data=None, failed=None, times=None):
    """When each cache load() reads was last fetched (SOURCES): [{key, label, fetched (UTC ISO, "" when missing),
    hours (its refresh window), age (hours), status, error, lost}]. status: "ok" inside the window; "stale" past it
    (refetched on the next load, i.e. Refresh); "failed" = the last refresh failed, so this is the old copy; "missing" =
    no copy at all, so the model runs without it (`lost`). `times` = {file name: mtime or None} in place of the files'
    own (a League's copies as loaded). Never fetches."""
    now, data, failed = now or time.time(), Path(data or DATA), FAILED if failed is None else failed
    out = []
    # Yahoo's API (Nov 23): league.json's time is the last pull that answered (yahoo.snapshot() touches it when nothing
    # changed), a failed one is in FAILED; the app pulls every 15 minutes, so half an hour without one is stale
    api = [("yahoo", "Yahoo league", "league.json", 0.5, "rosters, moves and this week's score (the last pull's stay)")]
    for key, label, name, hours, lost in SOURCES + api * bool(os.environ.get("YAHOO_LEAGUE_ID")):
        t = times[name] if times and name in times else mtime(data / name)
        age = None if t is None else (now - t) / 3600
        status = "missing" if t is None else "failed" if name in failed else "stale" if age > hours else "ok"
        out.append({"key": key, "label": label, "hours": hours, "status": status, "error": failed.get(name, ""),
                    "fetched": "" if t is None else datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "age": None if age is None else round(age, 1), "lost": lost})
        if key == "fantasypros" and t is not None:  # P1: this copy came from its API, the page's backup: why, for the alert
            with contextlib.suppress(Exception):
                if (fp := json.loads((data / name).read_text(encoding="utf-8"))).get("source") == "api":
                    out[-1]["backup"] = fp.get("error") or "its page failed"
    return out


def mtime(f):
    return f.stat().st_mtime if f.exists() else None


def keyed(df):
    return df.assign(key=df.PLAYER_NAME.map(norm)).drop_duplicates("key").set_index("key")


def baseline(last, older):
    """Pre-season per-game line from the last two seasons: GP-weighted, a game two seasons ago counting OLDER_W of one
    last season, pulled toward a fringe-rotation line by REGRESS games (so a 5-game season doesn't count as gospel, and
    a player who missed all of last season isn't treated as a rookie). GP = games in his better season (of 82: fetch()
    scales SHORT seasons), for availability(). Backtested on 2025-26 (backtest.py): slightly better weekly odds than
    last season alone."""
    cols = ["MIN"] + RAW
    keys = last.index.union(older.index)
    # A9d #6 (Nov 25): ranks 221-280 by minutes (22 min a game), was 141-200 (26). 2022-23 to 2025-26, every season:
    # rest-of-season error week 0 -0.57 to -1.49%, season -0.12 to -0.36%; backtest.py's category log loss -0.0023 to
    # -0.0076 (average weeks) and -0.0048 to -0.0073 (real schedule), matchups better too. 341-400 cut the error more
    # but lost category odds in 2023-24 and 2024-25. OLDER_W and REGRESS swept with it, both kept (ROADMAP A9)
    fringe = last.nlargest(280, "MIN").tail(60)[cols].mean().to_numpy()
    w1, w2 = last.GP.reindex(keys).fillna(0), OLDER_W * older.GP.reindex(keys).fillna(0)
    x1, x2 = last[cols].reindex(keys).fillna(0), older[cols].reindex(keys).fillna(0)
    line = (x1.mul(w1, axis=0) + x2.mul(w2, axis=0) + REGRESS * fringe).div(w1 + w2 + REGRESS, axis=0)
    pull = REGRESS / (w1 + w2 + REGRESS)  # the fringe line's share of his line, and its minutes (prior()'s bench, M26)
    return line.assign(PLAYER_NAME=last.PLAYER_NAME.combine_first(older.PLAYER_NAME).reindex(keys),
                       TEAM_ABBREVIATION=last.TEAM_ABBREVIATION.combine_first(older.TEAM_ABBREVIATION).reindex(keys),
                       GP=pd.concat([last.GP, older.GP], axis=1).max(axis=1).reindex(keys), PULL=pull,
                       PULL_MIN=pull * fringe[0],  # this season's age (prior()'s AGE_SLOPE), NaN in a cache without it
                       AGE=(last.get("AGE", pd.Series(dtype=float)) + 1).reindex(keys).fillna((older.get("AGE", pd.Series(dtype=float)) + 2).reindex(keys)))


def trend_cut(games):
    """How far form must run from rest-of-season value for a trend arrow / Hot & cold (M8): TREND at TREND_GP games in
    the window, scaled by sqrt(TREND_GP / games) (Series work)."""
    return TREND * np.sqrt(TREND_GP / games)


def b2b_pairs(logs):
    """{(player, team): (n, one)}: his team's back-to-backs so far this season (since his first game for it) that he
    played at all, and how many of those he sat one game of. logs: box scores so far."""
    T, day, out = "TEAM_ABBREVIATION", pd.Timedelta(days=1), {}
    dates = pd.to_datetime(logs.GAME_DATE)
    seen = set(zip(logs.key, logs[T], dates))
    pairs = {t: [(d, d + day) for d in x if d + day in x] for t, x in dates.groupby(logs[T]).agg(set).items()}
    for (k, t), first in dates.groupby([logs.key, logs[T]]).min().items():
        on = [((k, t, a) in seen) + ((k, t, b) in seen) for a, b in pairs[t] if a >= first]
        out[k, t] = sum(x > 0 for x in on), on.count(1)
    return out


def b2b_habit(n, one):
    """How much likelier than most he is to sit a back-to-back's second night, in log odds, from his b2b_pairs(): the
    share he sat one game of, shrunk toward the usual HABIT_MU by HABIT_N back-to-backs, x HABIT_W. Arrays work."""
    r = (one + HABIT_N * HABIT_MU) / (n + HABIT_N)
    return HABIT_W * (np.log(r / (1 - r)) - np.log(HABIT_MU / (1 - HABIT_MU)))


def still_out(late, j):
    """How likely he's still out for his team's j-th game from ESPN's date (RETURN_LATE's pair)."""
    return late[0] * late[1] ** (j - 1)


def fresh_plays(rate, j, b2b=False, late=None, habit=0):
    """This week (M27): the chance a player who played his team's last game plays his j-th game from today (1 = his
    next), at availability `rate`: each game he's newly ruled out at HAZARD x (1 - rate), ONE_GAME of those for that game
    only, the rest for the rest of the week (M17's late news), so (1 - h)(1 - h(1 - ONE_GAME))^(j - 1). b2b (M28): the
    game is the night after another of his team's, when he sits more: that game's own h x B2B[0], else x B2B[1].
    late (Dec 30): whether he missed one of his team's last BACK_N games, B2B_LATE or B2B_STEADY in B2B's place (None:
    not known, B2B). habit (Jan 1): b2b_habit()'s log odds, added to his chance to sit that night. Arrays work."""
    h = HAZARD * (1 - rate)
    k = np.where(b2b, *B2B) if late is None else np.where(late, np.where(b2b, *B2B_LATE), np.where(b2b, *B2B_STEADY))
    sit = h * k
    sit = np.where(b2b, sit / (sit + (1 - sit) * np.exp(-np.asarray(habit, float))), sit)
    return (1 - sit) * (1 - h * (1 - ONE_GAME)) ** (j - 1)


def healed(logs):
    """{player: games in his longest absence this season} for those it's behind: HEAL_MISS+ of his team's games in a row,
    then HEAL_BACK+ played. availability() leaves them out of `games`. logs: box scores so far. A game missed belongs to
    the team he next played for, so a traded player's new team's earlier games aren't an absence."""
    T, out = "TEAM_ABBREVIATION", {}
    days = logs.groupby(T).GAME_DATE.unique().map(np.sort)
    for k, x in logs.sort_values("GAME_DATE").groupby("key"):
        d, t = x.GAME_DATE.to_numpy(), x[T].to_numpy()
        if len(d) < HEAL_BACK:
            continue
        miss = [np.searchsorted(days[t[i]], d[i]) - (np.searchsorted(days[t[i]], d[i - 1], "right") if i else 0) for i in range(len(d))]
        i = int(np.argmax(miss))
        if miss[i] >= HEAL_MISS and len(d) - i >= HEAL_BACK:
            out[k] = miss[i]
    return pd.Series(out, dtype=float)


def availability(best, played, games):
    """Share of the games left a player suits up for, before injury news: games in his better past season (`best`, of
    82; NaN for a rookie), this season's `played` of the `games` his team has played so far, less a healed() absence
    (AVAIL_PAST and friends). A rookie: this season pulled toward 85%."""
    a = (AVAIL_PAST * best + played + AVAIL_K * AVAIL_T) / (AVAIL_PAST * 82 + games + AVAIL_K)
    return a.where(best.notna(), (played + AVAIL_K * 0.85) / (games + AVAIL_K))


def experts(yahoo, espn, base, keys=(), cur=None):
    """One expert per-game line per player, with its source: ESPN's where it has him, else Yahoo's (the snapshot's).
    B22 (Nov 25, `python backtest.py experts`, 29 text snapshots, 10,439 player-weeks): Yahoo first had never been
    measured. It tied ESPN on everyone (error -0.0001 +- 0.0008) and was worse for players out on the snapshot (+0.0048
    same day, +0.0090 +- 0.0060 a week old: ESPN better in 95 of 134), since Yahoo's rest-of-season totals over its
    projected games bake missed games in (Ingram, in an IL slot Nov 22: 14.5 points, ESPN 22.6). The API has no
    projections, so Yahoo's line also freezes at the last text snapshot; ESPN's file is preseason and doesn't move
    either (0 of 348 changed Nov 5-24), and ros() leans on this season's games from there. ESPN first ties both.
    A Yahoo line under half of the baseline's or of this season's (`cur`, 3+ games) isn't a per-game line (Oct 30:
    Jaxson Hayes 1.7 points while playing 27 minutes a game, Capela 0.4; games missed look baked in). (Nov 4 audit:
    Kobe Sanders 1.9 points, 11.0 this season; Brandon Williams, Quenton Jackson, Huff, Bamba), and the player goes on
    as one no expert projects (prior()'s BENCH_MIN). Checked on the Oct 26-31 snapshots against the games after each:
    those players' error -2.0% (40 of 70 player-weeks better), everyone else's unchanged. Names are matched to `keys`
    (the stats' players) like League.find, so a spelling variant lands on the player it means; the rest are rookies yet
    to play. Yahoo shows no minutes, so his are the baseline's scaled by how much more or less Yahoo has
    him scoring, rebounding and assisting: a role change moves minutes, not rates. A stat a source leaves out is 0:
    ESPN drops zeros (Duren: no 3PM, PTS = 2 FGM + FTM)."""
    def frame(d):  # a row with no numbers at all is no projection, not a zero line (ESPN's 2023-24 file lists 43 of
        d = {n: x for n, x in d.items() if any(x.get(c) for c in RAW)}  # that season's rookies that way, D'Angelo Russell now)
        df = pd.DataFrame([{"PLAYER_NAME": n, **x} for n, x in d.items()], columns=["PLAYER_NAME", "MIN"] + RAW)
        df[RAW] = df[RAW].fillna(0)
        df["key"] = [match(n, keys, data=True) or norm(n) for n in df.PLAYER_NAME]
        return df.drop_duplicates("key").set_index("key").astype({c: float for c in ["MIN"] + RAW})
    y, e = frame(yahoo), frame(espn)
    y = y[~y.index.isin(e.index)]  # B22: ESPN's line first (above)
    vol = lambda d: d[["PTS", "REB", "AST"]].sum(axis=1)
    seen = vol(cur).where(cur.GP >= 3) if cur is not None else pd.Series(dtype=float)
    own = pd.concat([vol(base).reindex(y.index), seen.reindex(y.index)], axis=1).max(axis=1)  # under half of either
    y = y[~(vol(y) < 0.5 * own)]
    ref = base.reindex(y.index)
    y["MIN"] = ref.MIN * vol(y) / vol(ref).clip(lower=1)
    return pd.concat([y.dropna(subset=["MIN"]).assign(src="Yahoo"),  # a rookie only Yahoo projects: no minutes to go on
                      e[~e.index.isin(y.index)].assign(src="ESPN")])


def prior(base, proj, w=PROJ_W):
    """Pre-season line: baseline() blended with the experts' line (experts(), weighing w). A rookie's baseline is the
    fringe-roster line ros() starts unprojected rookies from, and his expert line weighs ROOKIE_W (GP 0 marks him for
    ros()). ros() then leans on this season as games pile up.
    BENCH_MIN (M26): one no expert projects has the fringe line's part of his baseline at BENCH_MIN minutes instead
    (his rates kept)."""
    cols = ["MIN"] + RAW
    fringe = base.nlargest(200, "MIN").tail(60)[cols].mean()
    new = proj.loc[proj.index.difference(base.index), ["PLAYER_NAME"]].assign(GP=0.0, **fringe.to_dict())
    out = pd.concat([base, new]) if len(new) else base.copy()
    if BENCH_MIN is not None and "PULL" in out:
        k = out.index.difference(proj.index)
        mins = (out.loc[k, "MIN"] - out.loc[k, "PULL_MIN"] + out.loc[k, "PULL"] * BENCH_MIN).clip(lower=0.1)
        out.loc[k, RAW] = out.loc[k, RAW].mul(mins / out.loc[k, "MIN"].clip(lower=0.1), axis=0)
        out.loc[k, "MIN"] = mins
    wt = pd.Series(float(w), index=proj.index)
    if ROOKIE_W is not None:
        wt[new.index] = ROOKIE_W
    out.loc[proj.index, cols] = out.loc[proj.index, cols].mul(1 - wt, axis=0) + proj[cols].mul(wt, axis=0)
    if "AGE" in out:  # A4: veterans' production per minute by age (rookies have none: their own ROOKIE_* rules)
        vet = out.index[out.GP > 0]
        out.loc[vet, RAW] = out.loc[vet, RAW].mul(1 + AGE_SLOPE * (out.loc[vet, "AGE"].clip(20, 36) - 27).fillna(0), axis=0)
    return out


def ros(base, cur, k=SHRINK, k_min=MIN_SHRINK):
    """Rest-of-season per-game line = projected minutes x production per minute. Minutes lean on this season fast,
    GP / (GP + k_min), since a new role or team shows up at once and sticks. Production per minute leans on it slowly:
    this season's minutes played / (those + k games of baseline minutes), so a player stuck at 8 minutes a night barely
    moves his rates. Rookies no expert projects (prior()) start from a fringe-roster line, so 3 hot games don't make
    them stars. A rookie (no baseline: prior()'s GP 0, or none at all) has his rates lean on ROOKIE_K games instead of k
    (k if lower: HYPE).
    A4 (Nov 6): each stat leans at its own RATE_K (x k / SHRINK), FG% and FT% at PCT_K games of baseline attempts:
    makes = attempts x percentage, PTS = 2 FGM + 3PM + FTM (a line's points beyond its shots, rounding, at SHRINK).
    Replayed on 2025-26 (each Monday's rest-of-season line vs what players did after, stats scaled equally): 8% less
    error than one GP / (GP + 20) blend in weeks 1-6, 9% less for players whose minutes moved 6+, even late in the
    season. Faster minutes for players on a new team gained nothing."""
    rookies = cur.index.difference(base.index)
    new = rookies.union(base.index[base.GP.eq(0)])  # no NBA past: unprojected rookies and prior()'s projected ones
    out = pd.concat([base, cur.loc[rookies]])
    fringe = base.nlargest(200, "MIN").tail(60)[["MIN"] + RAW].mean()
    if BENCH_MIN is not None:  # M26: at the fringe line's rates, bench minutes
        fringe = fringe * BENCH_MIN / fringe.MIN
    out.loc[rookies, ["MIN"] + RAW] = fringe.to_numpy()
    both = out.index.intersection(cur.index)
    C, B = cur.loc[both], out.loc[both]
    gp, cm, bm = C.GP.to_numpy(float), C.MIN.to_numpy(float), B.MIN.to_numpy(float)
    mins = (gp * cm + k_min * bm) / (gp + k_min)
    scale = np.where(both.isin(new), min(k, ROOKIE_K if ROOKIE_K is not None else k), k) / SHRINK

    def weight(kk, c, b):  # this season's share: its games of c against kk games of b
        d = gp * c + kk * scale * b
        return np.divide(gp * c, d, out=np.zeros_like(d), where=d > 0)

    per = lambda s, kk: (weight(kk, cm, bm) * C[s].to_numpy() / np.clip(cm, 1, None)
                         + (1 - weight(kk, cm, bm)) * B[s].to_numpy() / bm)
    rate = {s: per(s, RATE_K.get(s, SHRINK)) for s in ["FGA", "FTA", "FG3M", "REB", "AST", "STL", "BLK", "TOV"]}
    for m, a, kk in (("FGM", "FGA", PCT_K["FG"]), ("FTM", "FTA", PCT_K["FT"])):
        ca, ba = C[a].to_numpy(float), B[a].to_numpy(float)
        lam = weight(kk, ca, ba)
        pc = np.divide(C[m].to_numpy(float), ca, out=np.zeros_like(ca), where=ca > 0)
        pb = np.divide(B[m].to_numpy(float), ba, out=np.zeros_like(ba), where=ba > 0)
        rate[m] = rate[a] * (lam * pc + (1 - lam) * pb)
    off = lambda X, m: (X.PTS - 2 * X.FGM - X.FG3M - X.FTM).to_numpy() / m
    wp = weight(SHRINK, cm, bm)
    rate["PTS"] = 2 * rate["FGM"] + rate["FG3M"] + rate["FTM"] + wp * off(C, np.clip(cm, 1, None)) + (1 - wp) * off(B, bm)
    for s, r in rate.items():
        out.loc[both, s] = r * mins
    out.loc[both, "MIN"] = mins
    out["GP_CUR"] = cur.GP.reindex(out.index).fillna(0)
    return out


def lifts(line, team, sets, adj=None):
    """Per-game change to teammates' lines (MIN + RAW) while each set of players sits together (one set per stretch of
    days or per game; players out in a set can't take minutes). A team's regulars in a set (REGULAR+ minutes) hand
    SHARE of their minutes, most minutes first, to its rotation (10+) minus everyone in the set, by room under ROOM
    (less what the set's earlier sitters already gave) x e^(ROLE x role similarity: cosine of per-minute AST, REB,
    BLK and 3PM, standardized over the rotation), nobody past ROOM (what nobody has room for goes to the end of the
    bench). adj (onoff()): each team's own split moves those minutes, still within ROOM and never below zero minutes.
    They play them at their own rates, and take USAGE of the shots,
    points, assists and turnovers those minutes don't replace, by output. line: per-game lines of everyone who can
    take minutes (this season's players) and of the regulars; team: {player: NBA team}. Rows (player, by, set: its
    position in `sets`)."""
    adj = {} if adj is None or not len(adj) else {j: s.droplevel("by") for j, s in adj.groupby(level="by")}
    cols = ["MIN"] + RAW
    rot = line.loc[line.MIN >= 10, cols].astype(float)
    pm = rot[["AST", "REB", "BLK", "FG3M"]].div(rot.MIN, axis=0)
    prof = ((pm - pm.mean()) / pm.std()).to_numpy()
    at, tm = {k: i for i, k in enumerate(rot.index)}, pd.Series(team).reindex(rot.index).to_numpy()
    mins_all, rate_all = rot.MIN.to_numpy(), rot[RAW].div(rot.MIN, axis=0).to_numpy()
    use = [RAW.index(c) for c in USAGE_STATS]
    done, out = {}, []
    for s, members in enumerate(sets):
        for t in {team.get(j) for j in members}:
            sit = frozenset(j for j in members if team.get(j) == t)
            if (t, sit) not in done:  # the same players out on the same team: the same lifts (had()'s games repeat)
                done[t, sit] = rows = []
                mates = (tm == t) & ~rot.index.isin(list(sit))
                given = np.zeros(mates.sum())
                if not mates.any():
                    continue
                for j in sorted((j for j in sit if j in at and mins_all[at[j]] >= REGULAR), key=lambda j: (-mins_all[at[j]], j)):
                    p, q = prof[mates], prof[at[j]]
                    sim = p @ q / np.sqrt((p * p).sum(1) * (q @ q) + 1e-9)
                    room = np.clip(ROOM - mins_all[mates] - given, 0, None)
                    low = mins_all[at[j]] < FULL
                    w = room * np.exp((ROLE_LOW if low and ROLE_LOW is not None else ROLE) * sim)
                    share = SHARE_LOW if low else SHARE
                    m, todo, on = np.zeros(len(w)), share * mins_all[at[j]], w > 0  # no room at all: usage only
                    while todo > 1e-9 and on.any():  # split by weight; whoever reaches ROOM is full, the rest re-split
                        x = todo * np.where(on, w, 0) / w[on].sum()
                        full = on & (m + x > room)
                        if not full.any():
                            m += x
                            break
                        todo -= (room - m)[full].sum()
                        m[full], on = room[full], on & ~full
                    if j in adj:
                        m = np.clip(m + adj[j].reindex(rot.index[mates]).fillna(0).to_numpy(), -mins_all[mates], room)
                    if CAP_GIVE and (tot := m.clip(min=0).sum()) > mins_all[at[j]]:  # never more than he plays
                        m = np.where(m > 0, m * mins_all[at[j]] / tot, m)
                    given += m
                    rate = rate_all[mates]
                    d = rate * m[:, None]  # his minutes at their own rates
                    used = rate[:, use] * (mins_all[mates] + given)[:, None]  # and what those don't replace, by output
                    left = rot.loc[j, USAGE_STATS].to_numpy() - d[:, use].sum(0)
                    d[:, use] += (USAGE_LOW if low and USAGE_LOW is not None else USAGE) * used / used.sum(0).clip(min=1e-9) * left
                    rows.append(pd.DataFrame(np.column_stack([m, d]), index=rot.index[mates], columns=cols).assign(by=j))
            out += [r.assign(set=s) for r in done[t, sit]]
    if not out:
        return pd.DataFrame(columns=cols, index=pd.MultiIndex.from_tuples([], names=["key", "by", "set"]), dtype=float)
    return pd.concat(out).set_index(["by", "set"], append=True).rename_axis(["key", "by", "set"])[cols]


def stretches(out, team, start):
    """[(from, until, players out)]: each team's stretches between its injured players' returns. out: {player: the
    day he plays again}; a stretch runs from its first day up to (not including) `until`, with everyone not back yet."""
    spans = []
    for t in {team.get(k) for k in out}:
        mine = {k: r for k, r in out.items() if team.get(k) == t}
        ends = sorted(set(mine.values()))
        spans += [(a, b, frozenset(k for k, r in mine.items() if r > a)) for a, b in zip([start] + ends[:-1], ends)]
    return spans


def priced_in(lift, played, gp, expert, rookies=()):
    """lifts() less what an expert projection already counts: a sitter out since before the season (no games in it)
    was in the preseason line, which is PROJ_W of a player's prior (ROOKIE_W of a rookie's: `rookies`, his expert line
    and no baseline), and the prior holds MIN_SHRINK / (GP + MIN_SHRINK) of his minutes (ros()). played: players with
    games this season; gp: {player: games this season}; expert: players with an expert line. Without it, teammates of
    preseason absentees ran 0.15-0.3 min a game over at SHARE 0.65-0.8 (2025-26), the rest under. ponytail: a
    projection updated after a mid-season injury isn't spotted (Yahoo's may be)."""
    k, j = lift.index.get_level_values("key"), lift.index.get_level_values("by")
    w = np.where(k.isin(list(rookies)) & (ROOKIE_W is not None), ROOKIE_W or 0, PROJ_W)
    keep = 1 - w * MIN_SHRINK / (pd.Series(gp).reindex(k).fillna(0).to_numpy() + MIN_SHRINK) * k.isin(list(expert))
    return lift.mul(np.where(j.isin(list(played)), 1.0, keep), axis=0)


def recent(logs, today, hl=RECENT):
    """This season's per-game line from box scores (MIN + RAW; GP = games played), each game weighted 0.5^(days before
    `today` / hl), so later games say more about the rest of the season (hl None: every game alike)."""
    cols, wt = ["MIN"] + RAW, age_wt(logs.GAME_DATE, today, hl)
    s = logs[cols].mul(wt, axis=0).assign(key=logs.key, wt=wt).groupby("key").sum()
    return s[cols].div(s.wt, axis=0).assign(GP=logs.groupby("key").size())


def age_wt(dates, today, hl=RECENT):
    """recent()'s weight for games on these dates: 0.5^(days before today / hl); 1 with hl None."""
    return 0.5 ** ((pd.Timestamp(today) - dates).dt.days / hl) if hl else pd.Series(1.0, index=dates.index)


def sat(logs, team, regs):
    """The games each of the regulars `regs` sat out: rows (TEAM_ABBREVIATION, GAME_ID, by), one of his team's games
    from his first for it, or all of them if he's yet to play. Dec 2 (the AI GM's note: Green PHX → NOP for Murray): one
    traded who's yet to play for his new team sat none of its games, not its whole season (Murray at PHX, hurt since
    Nov 13, had trimmed Booker 24.5 → 24.1 PTS for a lift he never had); lifts() still covers his games out from here.
    ponytail: the trade's date isn't known, so a new team's games between it and his debut aren't counted as sat"""
    T = "TEAM_ABBREVIATION"
    games, out = logs.drop_duplicates([T, "GAME_ID"]), []
    for j in regs:
        mine = logs[(logs.key == j) & (logs[T] == team.get(j))]
        here = (games.GAME_DATE >= mine.GAME_DATE.min()) if len(mine) else not (logs.key == j).any()
        tg = games[(games[T] == team.get(j)) & here]
        out.append(tg.loc[~tg.GAME_ID.isin(mine.GAME_ID), [T, "GAME_ID"]].assign(by=j))
    return pd.concat(out) if out else pd.DataFrame(columns=[T, "GAME_ID", "by"])


def onoff(logs, team, line, regs, today=None):
    """Each team's own split of a sitter's minutes (M13): {(receiver, sitter): minutes to add to lifts()'s}. Per
    receiver in the rotation (lifts()'s 10+), his minutes in his games for his team so far, weighted as recent() weighs
    them from `today`, on which of its regulars sat each one (sat()), each sitter's effect pulled toward what lifts()
    gives the receiver while that sitter sits alone, as if that guess were ONOFF_K more games (a ridge on it, his minutes with
    everyone in free). Several out at once are split apart where the games allow, else stay at the rule's guess.
    line, regs: as had()'s."""
    T = "TEAM_ABBREVIATION"
    s, none = sat(logs, team, regs), pd.Series(dtype=float, index=pd.MultiIndex.from_tuples([], names=["key", "by"]))
    if not len(s):
        return none
    prior =lifts(line, team, [frozenset([j]) for j in s.by.unique()]).MIN.droplevel("set")
    rot, out = set(line.index[line.MIN >= 10]), {}
    for t, st in s.groupby(T):
        by = list(st.by.unique())
        g = logs[(logs[T] == t) & logs.key.isin(rot) & (logs.key.map(team) == t)]
        x = pd.crosstab(st.GAME_ID, st.by).reindex(index=g.GAME_ID, columns=by, fill_value=0).clip(upper=1).to_numpy(float)
        w = (age_wt(g.GAME_DATE, today) if today else pd.Series(1.0, index=g.index)).to_numpy()
        for i, rows in g.groupby("key").indices.items():
            xi, wi, yi = x[rows], w[rows], g.MIN.to_numpy(float)[rows]
            cols = [c for c, j in enumerate(by) if j != i and xi[:, c].any()]
            if not cols:
                continue
            xi = np.column_stack([np.ones(len(rows)), xi[:, cols]])
            p = np.array([prior.get((i, by[c]), 0.0) for c in cols])
            pen = np.diag([0.0] + [ONOFF_K] * len(cols))
            beta = np.linalg.solve(xi.T @ (wi[:, None] * xi) + pen, xi.T @ (wi * yi) + pen @ np.r_[0.0, p])[1:]
            out.update({(i, by[c]): float(b - q) for c, b, q in zip(cols, beta, p)})
    return pd.Series(out, dtype=float).rename_axis(["key", "by"]) if out else none


def had(logs, team, line, regs, today=None, adj=None):
    """The lift (lifts(), with each team's own split `adj`: onoff()) each player had per game in these box scores:
    every game some of the regulars `regs` sat out (sat()) adds what those players out together handed him, averaged
    over the player's games (each weighted as recent() weighs it, from `today`; None: alike). ros() reads this season
    net of it, as if everyone played. line: as lifts()'."""
    T, cols = "TEAM_ABBREVIATION", ["MIN"] + RAW
    s = sat(logs, team, regs)
    if not len(s):
        return pd.DataFrame(columns=cols, dtype=float)
    out = s.groupby([T, "GAME_ID"]).by.agg(frozenset).rename("sit").reset_index()
    sets = list(out.sit.unique())
    lift = lifts(line, team, sets, adj).groupby(level=["key", "set"]).sum()  # each player's lift per set, all sitters
    out["set"] = out.sit.map({s: i for i, s in enumerate(sets)})
    wt = logs[[T, "GAME_ID", "key"]].assign(wt=age_wt(logs.GAME_DATE, today) if today else 1.0)
    pg = wt.merge(out[[T, "GAME_ID", "set"]], on=[T, "GAME_ID"])  # games played while some sat
    pg = pg[pd.MultiIndex.from_frame(pg[["key", "set"]]).isin(lift.index)]
    n = pg.groupby(["key", "set"]).wt.sum()
    return lift.loc[n.index].mul(n, axis=0).groupby(level="key").sum().div(wt.groupby("key").wt.sum(), axis=0).dropna()


def game_lifts(logs, rows, team, regs, line, adj=None):
    """The minutes lift each box-score row had from the regulars who sat that game (had()'s maths, one game at a time)."""
    T = "TEAM_ABBREVIATION"
    s = sat(logs, team, regs)
    sit = s[s.GAME_ID.isin(rows.GAME_ID.unique())].groupby([T, "GAME_ID"]).by.agg(frozenset)
    if not len(sit):
        return pd.Series(0.0, index=rows.index)
    sets = list(sit.unique())
    lift = lifts(line, team, sets, adj).MIN.groupby(level=["key", "set"]).sum()
    n = sit.map({x: i for i, x in enumerate(sets)}).reindex(pd.MultiIndex.from_arrays([rows[T], rows.GAME_ID])).fillna(-1)
    return pd.Series(lift.reindex(pd.MultiIndex.from_arrays([rows.key, n.astype(int).to_numpy()])).fillna(0).to_numpy(), index=rows.index)


def net(cur, h, share=1.0):
    """This season's line less `share` of the lift each player had (had()), floored at 0: as if everyone played."""
    out = cur.copy()
    out.loc[h.index, h.columns] = (out.loc[h.index, h.columns] - share * h).clip(lower=0)
    return out


def zscores(df, pool_size, ref=None):
    """z per category vs the top `pool_size` players by minutes (of `ref`, default df itself). FG%/FT% are
    volume-weighted, TOV inverted."""
    pool = (df if ref is None else ref).nlargest(pool_size, "MIN")
    z = pd.DataFrame(index=df.index)
    for pct, m, a in [("FG%", "FGM", "FGA"), ("FT%", "FTM", "FTA")]:
        rate = pool[m].sum() / pool[a].sum()
        val, pv = df[m] - rate * df[a], pool[m] - rate * pool[a]
        z[pct] = (val - pv.mean()) / pv.std()
    for c in COUNTING:
        z[c] = (df[c] - pool[c].mean()) / pool[c].std()
    z["TOV"] *= -1
    return z[CATS]


def phi(x):
    """Standard normal CDF (Abramowitz-Stegun erf, error < 2e-7), vectorized without scipy."""
    z = np.abs(x) / np.sqrt(2)
    t = 1 / (1 + 0.3275911 * z)
    y = 1 - ((((1.061405429 * t - 1.453152027) * t + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * np.exp(-z * z)
    return 0.5 * (1 + np.sign(x) * y)


def cat_probs(A, B, cats, A0=None, B0=None, ties=False):
    """P(team A beats team B) in each category. A, B: (..., len(RAW)) weekly totals -> (..., len(cats)).
    A0, B0: totals already banked this week. They move the final totals but add no variance.
    ties: also return P(tie) per category, the odds the counting stat's difference lands on 0 (a win is p - tie / 2).
    Percentages never tie. Matches 2025-26 (backtest.py): STL 3.9% predicted vs 3.4% real, BLK 4.1% vs 4.3%."""
    TA, TB = (A, B) if A0 is None else (A + A0, B + B0)
    out, tie = [], []
    for c in cats:
        if c in ("FG%", "FT%"):
            m, a = RAW.index(c[:2] + "M"), RAW.index(c[:2] + "A")
            na, nb = np.maximum(TA[..., a], 1e-9), np.maximum(TB[..., a], 1e-9)  # no shots at all: 0%, not NaN
            pa, pb = np.clip(TA[..., m] / na, 0, 1), np.clip(TB[..., m] / nb, 0, 1)  # IL rows can net makes > tries
            var = PCT_NOISE * (pa * (1 - pa) * np.maximum(A[..., a], 0) / na ** 2  # everyone sat: -1e-16 shots left, not NaN
                               + pb * (1 - pb) * np.maximum(B[..., a], 0) / nb ** 2)
            diff = pa - pb
            tie.append(np.zeros_like(diff))
        else:
            i, d = RAW.index(c), DISPERSION.get(c, 1.0)
            ta, tb = A[..., i], B[..., i]
            var = d * (ta + tb) + (SCHED_CV * ta) ** 2 + (SCHED_CV * tb) ** 2
            diff = TB[..., i] - TA[..., i] if c == "TOV" else TA[..., i] - TB[..., i]
            sd = np.sqrt(var + 1e-12)
            tie.append(phi((diff + 0.5) / sd) - phi((diff - 0.5) / sd))
        out.append(phi(diff / np.sqrt(var + 1e-12)))  # no games left: a banked lead is a sure win
    return (np.stack(out, -1), np.stack(tie, -1)) if ties else np.stack(out, -1)


def lineup(slots, pos, held=None):
    """{slot index: player index} for the day's starters, given the starting slots (["PG", "G", "Util", ...]) and each
    player's positions (sets, best player first; an empty set, position unknown, fits anywhere). Each player starts if
    the ones kept so far can still be fitted around him (an augmenting path moves them between slots), which gives the
    best lineup: the sets of players that fit together form a matroid, so greedy by value is optimal. held: who's in a
    slot already ({slot index: player index}): they start, and move only when someone else can't be fitted otherwise."""
    seed = held or {}
    held = dict(seed)

    def place(j, seen):
        for i, s in sorted(enumerate(slots), key=lambda x: x[0] in held) if seed else enumerate(slots):  # an open one first
            if i not in seen and (not pos[j] or pos[j] & SLOT_POS.get(s, {s})):
                seen.add(i)
                if i not in held or place(held[i], seen):
                    held[i] = j
                    return True
        return False

    for j in range(len(pos)):
        if len(held) == len(slots):
            break
        if j not in seed.values():
            place(j, set())
    return held


def span(a, b):
    """The ISO days from a through b (none when b is before a)."""
    d, out = date.fromisoformat(a), []
    while (x := d.isoformat()) <= b:
        out.append(x)
        d += timedelta(1)
    return out


def shift(d, n=1):
    """The ISO day n days after d (before, n < 0)."""
    return (date.fromisoformat(d) + timedelta(n)).isoformat()


def total(v, c):
    """A weekly total as shown: FG%/FT% in percent (None before any attempts), counting stats to one decimal."""
    if c in ("FG%", "FT%"):
        a = v[RAW.index(c[:2] + "A")]
        return round(100 * float(v[RAW.index(c[:2] + "M")] / a), 1) if a else None
    return round(float(v[RAW.index(c)]), 1)


def phinv(p):
    """Inverse of phi() (Acklam's rational approximation, error < 1.2e-9), vectorized without scipy; p is clipped to
    1e-12 from 0 and 1 (a punted category's 0 stays a sure loss)."""
    a = (-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02,
         -3.066479806614716e+01, 2.506628277459239e+00)
    b = (-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01)
    c = (-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00,
         4.374664141464968e+00, 2.938163982698783e+00)
    d = (7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00)
    p = np.clip(p, 1e-12, 1 - 1e-12)
    q = np.minimum(p, 1 - p)  # the lower tail, then the sign
    r = np.sqrt(-2 * np.log(np.where(q < 0.02425, q, 0.5)))
    tail = (((((c[0] * r + c[1]) * r + c[2]) * r + c[3]) * r + c[4]) * r + c[5]) / ((((d[0] * r + d[1]) * r + d[2]) * r + d[3]) * r + 1)
    u = q - 0.5
    t = u * u
    mid = (((((a[0] * t + a[1]) * t + a[2]) * t + a[3]) * t + a[4]) * t + a[5]) * u / (((((b[0] * t + b[1]) * t + b[2]) * t + b[3]) * t + b[4]) * t + 1)
    x = np.where(q < 0.02425, tail, mid)
    return np.where(p < 0.5, x, -x)


def match_prob(p, cats=CATS, load=0.0):
    """P(win the matchup) = P(more category wins than losses); a tie counts half. load 0: categories independent.
    load (M9, WEEK_LOAD: this week on its real schedule): each category's margin loads `load` on one shared factor F
    (counting stats +, TOV -, FG% / FT% 0), independent given it, so category c is won with Phi((phinv(p_c) + l_c F) /
    sqrt(1 - l_c^2)) at F, integrated over GH's nodes. Each category's own odds stay p (the average over F); only how
    they go together changes. A banked lead is in p already, so it moves only what's left of the week."""
    dist = won_dist(p, cats, load)
    n = p.shape[-1]
    wins = np.arange(n + 1)
    return (dist * (wins > n / 2)).sum(-1) + 0.5 * (dist * (wins == n / 2)).sum(-1)


SWEEP = 7  # a big week (Martin, Dec 31: "im not lookgin to just wan teh week im tryna go 7-2"): 7 or more categories won


def sweep_prob(p, cats=CATS, load=0.0):
    """P(win SWEEP or more categories), the categories moving together as match_prob() has them."""
    return won_dist(p, cats, load)[..., SWEEP:].sum(-1)


def won_dist(p, cats=CATS, load=0.0):
    """P(win exactly k categories) for k = 0..n, on the last axis; load: match_prob()'s shared factor."""
    if load:
        lam = np.array([0.0 if c in ("FG%", "FT%") else -load if c == "TOV" else load for c in cats])
        mu, s = phinv(p), np.sqrt(1 - lam ** 2)
        return sum(w * won_dist(phi((mu + lam * x) / s)) for x, w in zip(*GH))
    n = p.shape[-1]
    dist = np.zeros(p.shape[:-1] + (n + 1,))
    dist[..., 0] = 1
    for k in range(n):
        pk = p[..., k:k + 1]
        dist = dist * (1 - pk) + np.concatenate([np.zeros_like(pk), dist[..., :-1]], -1) * pk
    return dist


def season_sim(wins, weeks, bracket, seats, sims=SIMS, seed=0, sd=None, meet=False):
    """Playoff and title odds by simulating the rest of a categories season. wins: (n,) category wins so far (a tie
    counts half). weeks: [(I, J, p, tie)] for each regular-season week left: both teams of each pairing and their
    category odds and tie odds (pairings, cats), cat_probs(ties=True). bracket: [(p, tie)] for each playoff round,
    (n, n, cats) for every pairing. The top `seats` make it, reseeded each round (best seed plays the worst left, byes
    to the top seeds), and a playoff week goes to whoever wins more categories, the higher seed on a tie.
    sd: (SEASON_SD, WEEK_SD) to try others. -> (P(playoffs), P(title), expected final wins) per team, and with meet
    (M30) a 4th: (rounds, n, n), the chance i plays j in each round (counted off the same draws: the odds don't move).
    ponytail: equal wins are seeded at random; Yahoo's tiebreak isn't in the snapshot."""
    rng, n = np.random.default_rng(seed), len(wins)
    season_sd, week_sd = sd or (SEASON_SD, WEEK_SD)
    u = rng.normal(0, season_sd, (sims, n))
    logit = lambda p: np.log(p / (1 - p))

    def play(I, J, p, tie):  # I, J: (sims, pairings) -> categories won by I (ties half) in each pairing
        shift = np.take_along_axis(u, I, 1) - np.take_along_axis(u, J, 1) + rng.normal(0, week_sd, I.shape)
        z = logit(np.clip(p, 1e-6, 1 - 1e-6)) + shift[..., None]
        q = 1 / (1 + np.exp(-z))
        t = np.minimum(tie, 2 * np.minimum(q, 1 - q))
        r = rng.random(q.shape)
        return ((r < q - t / 2) + 0.5 * ((r >= q - t / 2) & (r < q + t / 2))).sum(-1)

    total = np.broadcast_to(np.asarray(wins, float), (sims, n)).copy()
    for I, J, p, tie in weeks:
        w = play(np.broadcast_to(I, (sims, len(I))), np.broadcast_to(J, (sims, len(J))), p, tie)
        np.add.at(total, (np.arange(sims)[:, None], I), w)
        np.add.at(total, (np.arange(sims)[:, None], J), p.shape[-1] - w)
    order = np.argsort(-(total + rng.random(total.shape) * 1e-3), 1)  # best first
    seed_of = np.argsort(order, 1)
    alive, rows = order[:, :seats], np.arange(sims)[:, None]
    rounds = int(np.ceil(np.log2(seats))) if seats > 1 else 0
    met = np.zeros((rounds, n, n))
    for r in range(rounds):
        bye = 2 ** rounds - seats if r == 0 else 0
        hi, lo = alive[:, bye:], alive[:, bye:][:, ::-1]
        k = hi.shape[1] // 2
        hi, lo = hi[:, :k], lo[:, :k]
        if meet:
            np.add.at(met[r], (hi.ravel(), lo.ravel()), 1 / sims)
        p, tie = bracket[min(r, len(bracket) - 1)]
        w = play(hi, lo, p[hi, lo], tie[hi, lo])
        alive = np.concatenate([alive[:, :bye], np.where(w >= p.shape[-1] / 2, hi, lo)], 1)
        alive = np.take_along_axis(alive, np.argsort(seed_of[rows, alive], 1), 1)  # reseed
    made = np.zeros((sims, n), bool)
    made[rows, order[:, :seats]] = True
    champ = np.bincount(alive[:, 0], minlength=n) / sims if seats else np.zeros(n)
    return (made.mean(0), champ, total.mean(0)) + ((met + met.transpose(0, 2, 1),) if meet else ())


# What if (Q27; Martin, Nov 12: "can i not check what if someone breaks out ... the winning percentage thing is so
# rigid"): a player's line or health as you set it, and every number rebuilt on it until it's cleared. Saved in
# data/whatif.json {player name: {line, pct, min, health, until}}; only the app and the CLI read it (load(what=
# whatif())), never tests or backtests. line: his per-game line swapped for one of LINES; pct: production +/- %; min:
# minutes a game (his line scaled per minute); health: "healthy" (no injury, back now), "out" until a date (the rest of
# the season without one; his teammates get his minutes, lifts()), "sit" (his next game only, a rest day).
WHATIF = DATA / "whatif.json"
LINES = {"form": "keeps up his last 14 days", "season": "plays to this season's averages so far",
         "last": "plays at last season's level"}
HEALTH = ("healthy", "out", "sit")


def whatif(name=None, clear=False, **w):
    """The saved what-ifs {player name: {...}}. With a name: set his (fields left out or empty are dropped; none left,
    or clear: his is removed). clear with no name: all removed. Bad values raise KeyError (the AI GM's input)."""
    got = json.loads(WHATIF.read_text(encoding="utf-8")) if WHATIF.exists() else {}
    made = got.pop(MOVES, [])  # plan picks (Q30) live in the same file: moves()
    if name is None and not clear:
        return got
    w = {k: v for k, v in w.items() if v not in (None, "", 0)}
    if w.get("line") not in (None, *LINES) or w.get("health") not in (None, *HEALTH) or set(w) - {"line", "pct", "min", "health", "until"}:
        raise KeyError(f"What if takes line ({', '.join(LINES)}), pct, min, health ({', '.join(HEALTH)}) and until")
    try:
        w.update({k: float(w[k]) for k in ("pct", "min") if k in w})
        if not (-90 <= w.get("pct", 0) <= 200 and 4 <= w.get("min", 30) <= 44):
            raise ValueError
        if w.get("until"):
            w["until"] = date.fromisoformat(w["until"]).isoformat()
    except ValueError:
        raise KeyError("What if: pct runs -90 to 200, min 4 to 44, until is a date like 2026-12-01") from None
    got = {} if name is None else {k: v for k, v in got.items() if k != name}
    if name is not None and w and not clear:
        got[name] = w
    _write(WHATIF, json.dumps({**got, **({MOVES: made} if made else {})}, indent=1, ensure_ascii=False))
    return got


def what_text(w):
    """A what-if in words: "keeps up his last 14 days, +20% production, 32 minutes a game, out until Dec 1"."""
    day = lambda d: f"{date.fromisoformat(d):%b} {date.fromisoformat(d).day}"
    return ", ".join(x for x in (
        LINES.get(w.get("line")), w.get("pct") and f"{w['pct']:+.0f}% production", w.get("min") and f"{w['min']:g} minutes a game",
        {"healthy": "healthy from today", "sit": "sits his next game",
         "out": f"out until {day(w['until'])}" if w.get("until") else "out for the season"}.get(w.get("health"))) if x)


# Plan picks (Q30, Y3): a move you've picked but not made on Yahoo yet (Who to drop's "Use this", or the AI GM's
# `what --plan`), so every tab counts it. Moves made on Yahoo come in with the next pull (every 15 minutes), so since
# Nov 24 nothing else is saved. In data/whatif.json under "moves", in the order picked: [{id, at, me, add, drop,
# activate, park, plan}], names as the snapshot spells them (League.made() builds one). load() applies them to the
# snapshot before the league is built (moved()); like the player what-ifs, only the app and the CLI read them.
MOVES = "moves"
IL_SLOTS = ("IL", "IL+", "NA")


def moves(new=None, undo=None):
    """The saved plan picks. new: one more (it gets an id and the time). undo: an id, a list of ids, or "all".
    Y3: a move recorded as made on Yahoo (no `plan`, from before Nov 24) is left out, and gone at the next write."""
    got = json.loads(WHATIF.read_text(encoding="utf-8")) if WHATIF.exists() else {}
    ms = [m for m in got.get(MOVES, []) if m.get("plan")]
    if new is None and undo is None:
        return ms
    if new:
        ms = ms + [{**new, "id": f"{time.time_ns():x}"[-8:], "at": datetime.now().isoformat(timespec="seconds")}]
    if undo:
        ms = [] if undo == "all" else [m for m in ms if m["id"] not in ([undo] if isinstance(undo, str) else undo)]
    _write(WHATIF, json.dumps({**{k: v for k, v in got.items() if k != MOVES}, **({MOVES: ms} if ms else {})},
                              indent=1, ensure_ascii=False))
    return ms


def move_text(m):
    """A pick in words: "Drop Daniel Gafford, activate Jalen Suggs"."""
    said = lambda ns: ", ".join(ns[:-1]) + " and " + ns[-1] if len(ns) > 1 else ns[0]
    L = lambda f: m.get(f) or []
    t = ", ".join(x for x in (L("add") and f"add {said(L('add'))}", L("drop") and f"drop {said(L('drop'))}",
                              L("activate") and f"activate {said(L('activate'))}",
                              L("park") and f"move {said(L('park'))} to an IL slot") if x)
    return t[:1].upper() + t[1:]


def moved(snap, ms):
    """The snapshot with the plan picks on it, in the order picked (Q30), before anything is computed ->
    (snapshot, [{**move, text, state: "plan"}], [ids to drop from the file]). Each against the snapshot as the earlier
    ones left it: one it already shows (made on Yahoo, every player where the pick put him) or that can't be made on
    it any more (the drop isn't yours, the add was taken) comes back as an id, so load() drops it from the file and
    the pull's rosters stand; else it's applied: drops go to the free agents, activate / park change the slot, adds
    come off the free agents onto the bench, each a transaction dated the pick's day, which adds() counts against the
    week's cap (and on the snapshot's own count while the pick is in the snapshot's week). Names match through
    norm() (accents, Jr/III). ponytail: a dropped player gets no waiver date (he reads as free today)."""
    if not ms:
        return snap, [], []
    snap = {**snap, "teams": {t: [dict(p) for p in ps] for t, ps in snap["teams"].items()},
            "free_agents": [dict(p) for p in snap.get("free_agents", [])],
            "transactions": list(snap.get("transactions", [])), "adds": dict(snap.get("adds", {}))}
    wk = snap.get("matchup") or {}
    out, gone_ids = [], []
    for m in ms:
        me, L = m.get("me") or snap["me"], lambda f: m.get(f) or []
        mine, fa = snap["teams"].get(me, []), snap["free_agents"]
        at = lambda ps, n: next((p for p in ps if norm(p["name"]) == norm(n)), None)
        on, parked = lambda n: at(mine, n) is not None, lambda n: (at(mine, n) or {}).get("slot") in IL_SLOTS
        shown = (all(on(n) for n in L("add")) and not any(on(n) for n in L("drop"))
                 and all(on(n) and not parked(n) for n in L("activate")) and all(parked(n) for n in L("park")))
        can = (all(at(fa, n) for n in L("add")) and all(on(n) for n in L("drop")) and all(parked(n) for n in L("activate"))
               and all(n in L("add") or on(n) and not parked(n) for n in L("park")))
        if shown or not can:
            gone_ids.append(m["id"])
            continue
        day = datetime.fromisoformat(m["at"])
        when = f"{day:%b} {day.day} {day.hour % 12 or 12}:{day:%M}{'am' if day.hour < 12 else 'pm'}"
        def go(n, src, dst, slot=None):  # the player from one list to another; on a roster he takes a slot
            if p := at(src, n):  # never an error: the app has to load
                src.remove(p)
                dst.append({**{k: v for k, v in p.items() if k not in ("slot", "waiver")}, **({"slot": slot} if slot else {})})
        for n in L("drop"):
            go(n, mine, fa)
        for n in L("activate"):
            if p := at(mine, n):
                p["slot"] = "BN"
        tx = []
        for i, n in enumerate(L("add")):
            go(n, fa, mine, "BN")
            tx.append({"when": when, "team": me, "type": "add", "player": n, **({"dropped": L("drop")[i]} if i < len(L("drop")) else {})})
            if me in snap["adds"] and wk.get("week_start", "9") <= m["at"][:10] <= wk.get("week_end", ""):
                snap["adds"][me] += 1
        tx += [{"when": when, "team": me, "type": "drop", "player": n} for n in L("drop")[len(L("add")):]]
        snap["transactions"][:0] = tx  # newest first, as the snapshot lists them
        for n in L("park"):
            if p := at(mine, n):
                p["slot"] = "IL"
        out.append({**m, "text": move_text(m), "state": "plan"})
    return snap, out, gone_ids


class League:
    streams = True  # M20: other teams' open spots streamed this week; no_streams() turns it off
    """A league snapshot (see yahoo.py) joined with NBA stats."""

    def __init__(self, snap, base=None, cur=None, sched=None, inj=None, today=None, logs=None, proj=None, news=None,
                 live=None, now=None, inj_at=None, what=None, habit=None, opps=None, cover=None, fpros=None, listed=None):
        s = snap["settings"]
        self.opps = opps or {}  # D1: {NBA team: {date: opponent}} (opponents()), for _gm
        self.habit = habit or {}  # Y5: each team's lineup habit on its rest of This week (habits(), _rest())
        self.cover = cover or {}  # M31: each team's own cover rate for missed games in its season numbers (covers())
        self._by_team = {}  # _arrs() / _rows() cache: cover rate -> the average week's arrays and rows at it
        self.snap, self.teams_n, self.roster_n = snap, s.get("teams", 12), s.get("roster", 13)
        self.slots = s.get("slots") or []  # starting slots by position (yahoo.py reads them); none = any players start
        self.lineup = len(self.slots) or s.get("starters", 10)  # players whose games count each day
        self._weeks = {}  # _sched_week() cache: (start, end) -> a schedule week's arrays (M2)
        self._lineups = {}  # _lineup() cache: players with a game -> starters; _subs(): (them, chances) -> starts
        self.mode = s.get("mode", "9cat")
        self.scoring = s.get("scoring", "categories")  # Yahoo's H2H default; "one_win" = only the matchup counts
        self.s = 1.0 if self.scoring == "one_win" else CAT_SCALE  # scales the One Win cutoffs
        self.u = 3.0 if self.mode == "points" else 1.0  # FP/game spreads ~3x wider than 9-cat z-sums; scales thresholds
        self.cats = [c for c in s.get("cats", CATS) if c in CATS] or CATS
        self.points = s.get("points") or POINTS
        self.me = snap["me"]
        self.free = {}  # {team: free moves already made on this copy} (after_free)
        self.moves = []  # Q30: the plan picks this snapshot carries (load(made=): moved()'s notes), for the banner
        self.checked = None  # A9a: checks() as load() ran them (on the pull's rosters and Yahoo's lineups); None: ask
        self._dropc = {}  # drops() and _drop_pick() by punt: This week reads the pick on every call
        self.trades = []  # trades already made on this copy (after_trade)
        # your players in a trade still pending (yahoo.py's pull, "proposed"): Yahoo won't move them to an IL slot
        # (Nov 27, Martin: "i cant move dame to il cause hes in a pending trade"). Nov 30 (Martin: "i can lowk js get rid
        # of trade offer and then move them and then reoffer"): they still park; the roster check says to cancel first
        self.offered = {n for t in snap.get("trades") or () if t.get("status") == "proposed"
                        for n in (t["give"] if t.get("from") == self.me else t["get"] if t.get("to") == self.me else ())}
        base = baseline(fetch(LAST), fetch(OLDER)) if base is None else base
        cur = fetch(CUR, max_age_hours=12) if cur is None else cur
        self.cur, self.logs = cur, logs  # this season's per-game stats and box scores (gamelogs()), for card()
        self.news = news  # news() from load(), for card() and roster_news(); never moves a number
        self.loaded = None  # {cache file: mtime or None} this copy was built from (load()), for freshness()
        pool = self.teams_n * self.roster_n
        self.today = (today or date.today()).isoformat()
        # expert projections: the snapshot's (Yahoo), and ESPN's (proj, from load()) for players Yahoo doesn't list
        self.espn = proj or {}  # ESPN's per-game projections as fetched: the market's rest-of-season view (_market)
        self.proj = experts(snap.get("projections", {}), proj or {}, base, base.index.union(cur.index), cur)
        pre = prior(base, self.proj)
        # this season from the box scores, recent games weighing more (recent()), where they hold the games fetch()
        # counts (a stale cache either side: fetch()'s line). Regulars come from it too, as in backtest.py's mondays()
        wcur = cur.copy()
        if logs is not None:
            r = recent(logs, self.today).reindex(cur.index).dropna()
            r = r[r.GP == cur.GP.reindex(r.index)]
            wcur.loc[r.index, ["MIN"] + RAW] = r[["MIN"] + RAW]
        line = ros(pre, wcur)
        cols = ["PLAYER_NAME", "MIN", "GP_CUR"] + RAW
        self.p = line[cols].copy()  # find() works from here; teammates' injuries adjust the numbers below
        self.meta, self.rosters = {}, {}
        for team, players in snap["teams"].items():
            self.rosters[team] = self._keys(players)
        self.fa = self._keys(snap.get("free_agents", []))
        # NBA schedule + injury news: games left this week, and return dates for availability
        self.sched, self.inj = sched or {}, {}
        sunday = (date.fromisoformat(self.today) + timedelta(6 - date.fromisoformat(self.today).weekday())).isoformat()
        nba = cur.TEAM_ABBREVIATION.combine_first(base.TEAM_ABBREVIATION).to_dict()
        # one yet to play this season has last season's team there; ESPN's injury feed has his new one (Nov 6: Tobias
        # Harris at DET, a Spur since the summer, so sat() had him sitting Detroit's games and his lift came off their
        # box scores while the Spurs' got none; Simmons, Devin Carter, Kam Jones, Hukporti and Trey Alexander too)
        nba.update({k: i["team"] for n, i in (inj or {}).items()
                    if i.get("team") and (k := self.find(n, strict=False)) and k not in cur.index})
        nba.update({k: m["nba"] for k, m in self.meta.items() if m.get("nba")})  # the league's view is more current
        self.nba = {k: TRICODE.get(str(t).upper(), str(t).upper()) for k, t in nba.items()}
        # what if (Q27): {player: what's set}. Health first, as an injury feed that says so: nothing on him and no Yahoo
        # tag (healthy), out until the date, or his next game off as a rest day (REST); lines further down (swap)
        self.what = {k: w for n, w in (what or {}).items() if (k := self.find(n, strict=False))}
        if hw := {k: w for k, w in self.what.items() if w.get("health")}:
            inj = {n: i for n, i in (inj or {}).items() if self.find(n, strict=False) not in hw}
            for k, w in hw.items():
                if k in self.meta:
                    self.meta[k]["status"] = ""
                nxt = next((d for d in (sched or {}).get(self.nba.get(k), ()) if d >= self.today), self.today)
                back = {"out": w.get("until") or SEASON_OFF, "sit": (date.fromisoformat(nxt) + timedelta(1)).isoformat()}.get(w["health"])
                if back:
                    inj[self.p.at[k, "PLAYER_NAME"]] = {"status": "O", "return": back, "date": self.today, "team": self.nba.get(k, ""),
                                                        "note": "What if: " + ("(rest)" if w["health"] == "sit" else "out")}
        for name, i in (inj or {}).items():
            if k := self.find(name, strict=False):
                m = self.meta.setdefault(k, {})
                if GONE.search(i.get("note", "")):
                    i = {**i, "return": max(i.get("return") or "", SEASON_OFF)}
                if REST.search(i.get("note", "")):  # one game off: REST until it's played, then nothing (over
                    i = {**i, "status": "REST" if (i.get("return") or "") > self.today else ""}  # Yahoo's O or GTD too)
                    if m.get("status", "") in ("", "O", "GTD", "DTD"):
                        m["status"] = i["status"]
                # Yahoo's O, pulled after ESPN's note, when ESPN has him back by the pull day: out that day's game, back
                # from the next (Nov 27, Martin: LaMelo Ball out, ESPN still DTD back 11-27, counted at 57%). Snapshots
                # Nov 4-23: 7 of 7 such players sat that day (Tatum, Hart, Shannon, Powell, Giannis, Claxton, Washington)
                elif m.get("status") == "O" and i.get("status") != "O" and snap.get("pulled") and i.get("date") and (
                        pulled := datetime.fromisoformat(snap["pulled"])) > datetime.fromisoformat(i["date"].replace("Z", "+00:00")) and (
                        i.get("return") or "") <= (day := pulled.astimezone().date().isoformat()):
                    i = {**i, "return": shift(day)}
                self.inj[k] = i
                m["status"] = m.get("status") or i["status"]  # the league's own tag wins
        # Yahoo's O from today's pull, after the day's first injury reports (1 PM ET), on a player ESPN doesn't list yet: out
        # today, back tomorrow at the soonest (Dec 16, Martin: Paul George in his IL slot, counted in tonight's lineup, so
        # his open spot looked full and every add wanted a drop; Kawhi Leonard, Dec 14, sat too)
        if snap.get("pulled"):
            at = datetime.fromisoformat(snap["pulled"]).astimezone(ZoneInfo("America/New_York"))
            if at.date().isoformat() == self.today and at.hour >= 13:
                self.inj.update({k: {"status": "O", "return": shift(self.today), "date": self.today, "team": self.nba.get(k, ""),
                                     "note": "Yahoo lists him out today; ESPN has nothing on him yet."}
                                 for k, m in self.meta.items() if m.get("status") == "O" and k not in self.inj})
        # ...unless ESPN's feed, fetched after the snapshot was pulled (inj_at, load()), no longer lists him: the tag is
        # stale (ESPN dates everyone it lists). Nov 5: Tatum rested Nov 4, the 11:23 PM pull kept Yahoo's O, ESPN dropped
        # him the next morning, and the O cut him to 61% of games all season. Snapshots Oct 27-Nov 4: tagged players who
        # sat their team's last game and weren't on the pull day's last feed played 7 of 8 next games (O 3 of 3, GTD 4
        # of 5; those it listed: O 13%, GTD 47%). An empty feed (ESPN down) clears nothing
        if inj and inj_at and snap.get("pulled") and inj_at > datetime.fromisoformat(snap["pulled"]).timestamp():
            for k, m in self.meta.items():
                if m.get("status") in ("O", "GTD", "DTD") and k not in self.inj:
                    m["status"] = ""
        # when that feed was fetched (tonight's reports in it: _clear()), and the last day ESPN listed each player
        # (listed_on()): one listed for his team's last game and off the feed now has been cleared (_availability)
        self.inj_at = datetime.fromtimestamp(inj_at, timezone.utc) if inj and inj_at else None
        self.listed = {k: d for n, d in (listed or {}).items() if (k := self.find(n, strict=False))}
        # game-day listings (M16): {player: (the game's date, how often players so listed play, listing)}, today's and later
        # games only. The note names a weekday: his team's first game on it from the day before ESPN wrote the note
        # (its time is UTC, so an evening note is dated a day late), else from today
        self.gameday = {}
        for k, i in self.inj.items():
            if m := LISTED.search(i.get("note", "")):
                lo = date.fromisoformat((i.get("date") or self.today)[:10]) - timedelta(1)
                want, rate = DAYS.index(m[2].lower()), GAMEDAY.get(m[1].lower(), GAMEDAY["questionable"])
                d = next((d for d in self.sched.get(self.nba.get(k), ()) if lo <= date.fromisoformat(d) <= lo + timedelta(7)
                          and date.fromisoformat(d).weekday() == want), None)
                if d and d >= self.today:
                    self.gameday[k] = (d, rate, m[1].lower() if m[1].lower() in GAMEDAY else "questionable")
        # games under way (M18): live scores from load() (scores(), regular season only). Today's games as [(teams,
        # status)], a game past its tip-off counted under way (Yahoo locks a player at the scheduled tip; nba.com marks
        # it at the real one), and the NBA teams whose game has tipped off: their players' game today is locked, its
        # stats banked (_so_far, _held), no longer one to play (game_days). No schedule, no rest of the week to take it
        # from: nothing locks
        games = {i: g for i, g in (live or {}).get("games", {}).items() if i.startswith("002")}
        self.now = now = now or datetime.now(timezone.utc)
        self.live = games
        self.tonight = [(g["teams"], max(g["status"], 2 if datetime.fromisoformat(g["tip"]) <= now else 1))
                        for g in games.values() if g["date"] == self.today] if self.sched else []
        self.tipped = {t for ts, st in self.tonight if st > 1 for t in ts}
        # how much of each team's game today is still to play (game_left()): a starter locked in it counts that share of
        # his line in the rest of the week (_left()), his stats so far in the score
        self.left = {t: game_left(g) for g in games.values() if g["date"] == self.today for t in g["teams"]} if self.sched else {}
        # their box scores: one row per player and game, like logs (played: he got in; sat: inactive or not playing)
        box = pd.DataFrame([{"key": norm(n), "GAME_ID": int(i), "GAME_DATE": pd.Timestamp(g["date"]), **x}
                            for i, g in games.items() for n, x in g.get("players", {}).items()],
                           columns=["key", "GAME_ID", "GAME_DATE", "team", "played", "sat"] + RAW)
        self.box = box = box.astype({"played": bool, "sat": bool})
        now_box = box[box.GAME_DATE == pd.Timestamp(self.today)]
        self.played_today, self.sat_today = set(now_box.key[now_box.played]), set(now_box.key[now_box.sat])
        # this week's opponent and totals so far (Yahoo pull, snapshot, or picked in the app). Once that week is over,
        # the season schedule names the next opponent and its dates (weeks 7 and 17 run 14 days), with no score yet.
        # ponytail: without either, weeks are assumed to run Monday-Sunday
        m = snap.get("matchup") or {}
        self.rolled = bool(m) and (m.get("week_end") or "") < self.today
        if not m or self.rolled:
            wk = next((w for w in snap.get("schedule", ()) if w["start"] <= self.today <= w["end"]), None)
            opp = next((t for pr in wk["matchups"] if self.me in pr for t in pr if t != self.me), None) if wk else None
            m = {"week_start": wk["start"], "week_end": wk["end"], **({"opponent": opp} if opp else {})} if wk else {}
        self.matchup = m
        self.week_end = m.get("week_end") or sunday
        # games under way lock only while this week's score carries them (M18: _so_far): with no totals for you (last
        # week's snapshot) tonight's games count as to play, as before
        if self.rolled or self.me not in {t for pr in snap.get("matchups", ()) for t in pr.get("totals", {})} | set(m.get("totals", {})):
            self.tonight, self.tipped = [], set()
        # an API pull (Nov 23) keeps today: the NBA teams whose game had tipped when it was pulled (`held`) are in Yahoo's
        # totals, so they lock (even without the live scoreboard) and their game is never banked again (_so_far), that
        # day or after; later tips that day still play, then bank live (M18)
        h = m.get("held") or {}
        self.held_day, self.held = h.get("day"), set(h.get("teams", ()))
        if self.held_day == self.today and self.sched and not self.rolled:
            self.tipped |= self.held
            self.left.update(h.get("left", {}))  # Yahoo's totals stop at the pull: the rest of its games from there (Dec 6)
        # teammates' injuries: the lifts players had in this season's box scores while regulars sat (had()) come off,
        # so a teammate's minutes while he sat aren't counted as the new normal. Then the injured go back on: each
        # team's players out with a return date sit together in stretches between their returns (stretches()), each
        # stretch's lifts (lifts()) counted over each teammate's games in it (_boost): rest of season here, this week
        # in p_week
        # in the league now: a game this season or on ESPN's injury list (before any games, everyone). A regular who's
        # neither (Westbrook, Rozier, deep-bench players regressed onto the fringe line) isn't sitting out: counting him
        # took up to 9 minutes a game off his old teammates' lines (Oct 30 audit: Dean Wade 27.3 -> 19.4)
        played = cur.index[cur.GP > 0]
        self.here = line.index[line.index.isin(played) | line.index.isin(list(self.inj)) | (len(played) == 0)]
        regs = line.index[(line.MIN >= REGULAR) & line.index.isin(self.here)]
        takers = line[line.index.isin(cur.index) | line.index.isin(regs)]  # who can take minutes, and the regulars
        # each team's own split of its sitters' minutes (onoff(), M13): Fears 21-24 min -> 29-31 while Murray sat
        self.adj = onoff(logs, self.nba, takers, regs, self.today) if logs is not None and ONOFF_K else None
        if logs is not None:  # net of the lifts they had
            h = had(logs, self.nba, takers, regs, self.today, self.adj).reindex(cur.index).dropna()
            week, line = ros(pre, net(wcur, h)), ros(pre, net(wcur, h, NET_SEASON), k_min=MIN_SHRINK_SEASON)
        else:
            week, line = line, ros(pre, wcur, k_min=MIN_SHRINK_SEASON)
        out ={k: i["return"] for k, i in self.inj.items() if (i.get("return") or "") > self.today}
        spans = stretches(out, self.nba, self.today)
        lift = priced_in(lifts(takers, self.nba, [s for _, _, s in spans], self.adj), cur.index[cur.GP > 0], cur.GP,
                         self.proj.index, self.proj.index.difference(base.index))
        self.lift = lift.set_axis(pd.MultiIndex.from_tuples([(k, j, *spans[s][:2]) for k, j, s in lift.index],
                                                            names=["key", "by", "from", "until"]))
        # Dec 14 (Martin: Hyland while LaMelo's questionable, Edwards past a 7-week-old date): a regular who may still
        # sit a game from his date on (_late: still_out(), his own line's chance) or is listed for one (GAMEDAY)
        # hands his teammates that game's lift times his chance to sit it, with whoever's out then sitting too. Before,
        # the lift stopped dead at his date while his own line had him likely still out (docs/MODEL.md 4)
        sit = {(j, g[0]): 1 - g[1] for j in regs if (g := self.gameday.get(j)) and g[0] >= (self.inj[j].get("return") or "")}
        sit.update({(j, d): still_out(q, n) for j in regs if (q := self._late(j)) for n, d in enumerate(self.game_days(j, self.week_end), 1)})
        sit.update({(j, d): 1 - p for j in regs if j in self.gameday for d, p in self._after_listed(j).items()})
        if sit := {x: w for x, w in sit.items() if w > 0.01}:
            sets = [frozenset({j} | {k for k, r in out.items() if r > d}) for j, d in sit]
            tl = priced_in(lifts(takers, self.nba, sets, self.adj), cur.index[cur.GP > 0], cur.GP,
                           self.proj.index, self.proj.index.difference(base.index))
            keep = [i for i, (k, j, s) in enumerate(tl.index) if j == list(sit)[s][0]]
            tl = tl.iloc[keep].mul([sit[x] for x in (list(sit)[s] for _, _, s in tl.index[keep])], axis=0)
            nxt = lambda d: (date.fromisoformat(d) + timedelta(1)).isoformat()
            self.lift = pd.concat([self.lift, tl.set_axis(pd.MultiIndex.from_tuples(
                [(k, j, list(sit)[s][1], nxt(list(sit)[s][1])) for k, j, s in tl.index], names=self.lift.index.names))])
        self.ahead = ahead = self._boost("9999")  # each player's lift averaged over the rest of the season
        line.loc[ahead.index, ahead.columns] += ahead
        # P1: FantasyPros' rest-of-season line blended in (fpros: fantasypros()' players, from load()), on the season
        # line as backtest.py fp measured it (season_line(), lifts ahead included), before the what-ifs; p_week the same
        self.fp_keys = set(fp_line(fpros, line)[RAW].dropna().index) if fpros else set()  # who FantasyPros projects
        fp_on(line, fpros)
        # W1: the pickup line, free agents only (PICK_MIN), before the what-ifs (one of those sets his line as asked)
        self.pick_min = pd.Series(dtype=float)
        if logs is not None and PICK_MIN:
            l3 = logs[logs.GAME_DATE >= pd.Timestamp(self.today) - pd.Timedelta(days=FORM_DAYS)].sort_values("GAME_DATE").groupby("key").tail(PICK_GP)
            m3 = l3.groupby("key").MIN.agg(["mean", "size"])
            fa = line.index[line.index.isin(self.fa) & line.index.isin(m3.index[m3["size"] == PICK_GP])]
            old = line.loc[fa, "MIN"].astype(float)
            new = old + PICK_MIN * (m3.loc[fa, "mean"] - old)
            line.loc[fa, RAW] = line.loc[fa, RAW].mul(new / old.clip(lower=1), axis=0)
            line.loc[fa, "MIN"] = new
            self.pick_min = (new - old).round(1)
        def swap(df):  # what if (Q27): his line as set: one of LINES whole, then +/- %, then his minutes (per-minute rates kept)
            for k, w in self.what.items():
                if k not in df.index:
                    continue
                src = {"season": cur, "last": base}.get(w.get("line"))
                if w.get("line") == "form":  # his last FORM_DAYS (any games in them, else this season's)
                    g = logs[(logs.key == k) & (logs.GAME_DATE >= pd.Timestamp(self.today) - pd.Timedelta(days=FORM_DAYS))] if logs is not None else []
                    src = g[["MIN"] + RAW].mean().to_frame(k).T if len(g) else cur
                if src is not None and k in src.index:
                    df.loc[k, ["MIN"] + RAW] = src.loc[k, ["MIN"] + RAW].to_numpy(float)
                if w.get("pct"):
                    df.loc[k, RAW] = df.loc[k, RAW].to_numpy(float) * (1 + w["pct"] / 100)
                if w.get("min"):
                    df.loc[k, RAW] = df.loc[k, RAW].to_numpy(float) * w["min"] / max(float(df.at[k, "MIN"]), 1.0)
                    df.at[k, "MIN"] = w["min"]
        swap(line)
        self.p = line[cols].copy()
        self.z = zscores(line, pool)[self.cats]                      # ROS value
        # "cur" = perceived value: reputation plus a heavily weighted hot/cold start (roughly what Yahoo ranks show)
        seen = ros(pre, cur, HYPE)
        self.zcur = zscores(seen, pool)[self.cats]
        self.fp = sum(line[c] * w for c, w in self.points.items() if c in line)
        self.fp_cur = sum(seen[c] * w for c, w in self.points.items() if c in seen)
        # recent form: per-game lines over the last FORM_DAYS (this season's without box scores), scored against the
        # rest-of-season pool so form - value is a real gap
        if logs is not None:
            g = logs[logs.GAME_DATE >= pd.Timestamp(self.today) - pd.Timedelta(days=FORM_DAYS)]
            form = g.groupby("key")[["MIN"] + RAW].mean().assign(GP=g.groupby("key").size())
        else:
            form = cur[["MIN", "GP"] + RAW]
        form = form[form.GP >= FORM_GP]
        self.form_gp, self.zform = form.GP, zscores(form, pool, line)[self.cats]
        self.fp_form = sum(form[c] * w for c, w in self.points.items() if c in form)
        # this week's per-game lines (A6/A7): fast minutes, fully netted, the lifts for this week's games
        self.p_week = week[cols].copy()
        wk = self._boost(self.week_end)
        self.p_week.loc[wk.index, wk.columns] += wk
        if logs is not None and len(logs) and WEEK_MIN:
            deep = self.z.sum(axis=1).rank(ascending=False) > pool
            l3 = logs[logs.key.isin(deep.index[deep])].sort_values("GAME_DATE").groupby("key").tail(PICK_GP)
            own = (l3.MIN - game_lifts(logs, l3, self.nba, regs, takers, self.adj)).groupby(l3.key).mean()
            k = own.index.intersection(self.p_week.index)
            old = self.p_week.loc[k, "MIN"].astype(float).clip(lower=1)
            new = (old + WEEK_MIN * (own[k] - week.loc[k, "MIN"])).clip(lower=0.1 * old)
            self.p_week.loc[k, RAW] = self.p_week.loc[k, RAW].mul(new / old, axis=0)
            self.p_week.loc[k, "MIN"] = new
        fp_on(self.p_week, fpros)  # P1: after this week's lifts, as p's after its lifts ahead
        swap(self.p_week)
        self.rate, self.avail, self.back, self.rate_week, self.fresh = self._availability(base, cur)
        self.games_week = pd.Series({k: len(self.game_days(k, self.week_end)) for k in self.p.index}, dtype=float)
        # expected weekly contribution: games played at his line, missed games partly covered at waiver level
        fill = self.p.loc[self._waiver_level(self.value()), RAW].mean()
        self._fill_line = fill.to_numpy()  # a missed game's half-covered waiver line (_sched_week(), M2)
        # what a missed game is worth in value units: the half-covered waiver line (zero point for effective())
        f = pd.DataFrame([FILL * fill], index=["_fill"]).assign(MIN=0.0)
        self.zfill = {"ros": zscores(pd.concat([line, f]), pool).loc["_fill", self.cats],
                      "cur": zscores(pd.concat([seen, f]), pool).loc["_fill", self.cats]}
        a = self.avail.to_numpy()[:, None]
        self.week = GAMES_WEEK * (a * self.p[RAW] + (1 - a) * FILL * fill.to_numpy())
        # parked in an IL slot (IL, IL+, NA): he holds no active spot, so nobody covers his missed games, and from his
        # return (the share `back` of games left) he takes an open active spot, else his team's weakest player's (_return())
        self.il = {t: {k for k in ks if self.meta[k].get("slot") in ("IL", "IL+", "NA")} for t, ks in self.rosters.items()}
        self.il_n = s.get("il", max(map(len, self.il.values()), default=0))  # IL slots per team (yahoo.py reads them)
        # Dec 29 (DeRozan, off the Nuggets, on Wesburn's bench: 38.3% with him held all season, worse than an empty spot):
        # one Yahoo lists NA with no return date plays no games, and his manager drops him. On another team he holds no
        # spot, so it's an open one (_room(), vec()). Yours stays: Who to drop says to cut him.
        # shortcut: he sits in il as one never back, so _after() counts one IL slot fewer for that team; split it if a full IL meets one
        self.gone = set()
        for t, ks in self.rosters.items():
            if t != self.me and (gone := {k for k in ks if self.meta[k].get("status") == "NA" and not self.rate[k]}):
                self.il[t] |= gone
                self.back[list(gone)] = self.games_week[list(gone)] = 0.0
                self.gone |= gone
        # the lineups the snapshot shows (B8): each team's slots on the day it was pulled (its `pulled` date; Yahoo
        # shows today's). Yahoo scores starting slots only and has no auto-subs, so that day counts these, not a guess
        # (_counted). From the next day they're stale. A snapshot with no slots read (a hand-typed list, the demo): none
        self.slot_day = (snap.get("pulled") or "")[:10] or None
        self.slotted = {t: {k: self.meta[k]["slot"] for k in ks if self.meta[k].get("slot")} for t, ks in self.rosters.items()}
        if not any(self.slotted.values()):
            self.slot_day = None
        w, r = self._waiver_level(self.value()), self.rate.to_numpy()[:, None]
        # an open active spot on another team holds the waiver level's week until a player back from its IL slots takes
        # it (vec(), _open()): its manager can stream it, and has to drop someone only once more come back than it has
        # spots. Nov 2: Shanghai dropped two IL players and parked Murray, Sarr and Johnson (all back Nov 4); with its 2
        # open spots counted empty all season and the three pushing out its weakest, it fell from 55.9% to 45.1%
        self.level = self.week.reindex(w).mean().to_numpy()
        self.level_keys = list(w)  # who'd stream it this week (_week_side, M20)
        healthy = GAMES_WEEK * (r * self.p[RAW] + (1 - r) * FILL * fill.to_numpy())  # his week once he's back
        self.week_il = healthy.mul(self.back, axis=0)  # from his return, before the player he pushes out
        floor = float(self.zfill["ros"].sum())
        # _return()'s arrays, one row per player (_ix) plus nobody at the end: value as he is (effective) and back
        # healthy, share of games after his return, week and week from his return
        self._ix = dict(zip(self.p.index, range(len(self.p))))
        hv = (floor + self.rate * (self.value() - floor)).where(self.back > 0, -np.inf)  # out for good: never back
        # then two open active spots (_open()): the weakest, so a player back from an IL slot takes one before he pushes
        # anyone out; another team's holds a waiver-level week until then, yours nothing
        self._ev = np.r_[self.effective().to_numpy(), np.inf, -np.inf, -np.inf]
        self._hv = np.r_[hv.to_numpy(), -np.inf, -np.inf, -np.inf]
        self._bk = np.r_[self.back.to_numpy(), 0.0, 0.0, 0.0]
        self._wk = np.vstack([self.week.to_numpy(), np.zeros(len(RAW)), self.level, np.zeros(len(RAW))])
        self._cr = np.vstack([self.week_il.to_numpy(), np.zeros((3, len(RAW)))])
        # M31: what each row gains per point of a team's cover rate over FILL (_arrs()): his missed games at the waiver
        # line, in the week and from his return; nobody and open spots none (the level keeps FILL)
        miss = lambda x: np.vstack([GAMES_WEEK * x[:, None] * fill.to_numpy(), np.zeros((3, len(RAW)))])
        self._avg = (self._wk, self._bk, self._cr, miss(1 - self.avail.to_numpy()), miss((1 - r[:, 0]) * self.back.to_numpy()))
        # an open roster spot on the trade market: the waiver level's market value, fixed now so a player dropped on a
        # copy (free moves) never prices a pickup at his own rank
        self.spot = float(self.market["value"].reindex(w).mean())
        self._cuts = {}  # (the slopes are taken on the old rule: effective())
        self._cuts = self._cut_values()  # who's cut for a player back, by what he's worth to each team (_return())

    def _keys(self, players):
        keys = []
        for pl in players:
            k = self.find(pl["name"], strict=False)
            if k and k not in keys:  # two names for one player: the first listed keeps him
                self.meta[k] = dict(pl)  # a copy: ESPN's injury tags land here, never in the snapshot it came from
                keys.append(k)
        return keys

    gone = frozenset()  # set in __init__, which asks for game days before it knows

    def game_days(self, k, end="9999", start=None):
        """Dates k's NBA team plays from today (or `start`, his return date, or the first day the matchup totals don't
        cover yet, if later) through `end`. A game today that has tipped off isn't one left to play (M18: _held).
        A Back start (S5): his days before the drop and from the day he's back."""
        if k in self.gone:  # waived, on another team: his old team's games aren't his
            return []
        if isinstance(start, Back):
            return [*self.game_days(k, min(end, start.off), start.first), *self.game_days(k, end, str(start))]
        start = max(start or self.today, self.today, self.matchup.get("from", ""),
                    self.inj.get(k, {}).get("return") or "")
        return [d for d in self.sched.get(self.nba.get(k), ()) if start <= d <= end and not (d == self.today and self._locked(k))]

    def _locked(self, k):
        """His team's game today has tipped off (M18): Yahoo locks him for the day (no lineup change, no drop)."""
        return self.nba.get(k) in self.tipped

    def _held(self, keys, start=None):
        """Today's starters in games that have tipped off among keys (M18, _tipoff), best first: the slots they hold are
        set, so today's other games fill around them (_days), and their games count in the score so far (_so_far), not
        as games left (starts()). None for a later week (`start` a date after today)."""
        if isinstance(start, str) and start > self.today:
            return []
        return [k for k in sorted(keys, key=self._value.get, reverse=True) if k in self._tipoff]

    @functools.cached_property
    def _tipoff(self):
        """Every team's starters today whose games have tipped off (M18): each team's lineup over its active players
        with a game today (_counted: the rule _so_far() uses for a finished day; the snapshot's lineup when it was
        pulled today, B8, else the best per-game values), as it stood at tip-off, so before any move this week's plans
        make (all later), the ones whose game has tipped. A player with a game today counts unless he's out with a
        return date after today or sat it (the live box score's inactive / not playing; one who got in always counts).
        Empty once the snapshot's totals hold today (`from`).
        ponytail: on a day after the snapshot's, the lineup the manager really set may have differed"""
        if (t := self.__dict__.get("_tip_real")) is not None:  # _claimed()'s copies: Yahoo's lineup, the claim not in yet
            return t
        if not self.tipped or self.matchup.get("from", "") > self.today:
            return set()
        plays = lambda k: self.today in self.sched.get(self.nba.get(k), ()) and (k in self.played_today or k not in self.sat_today
                                                                               and (self.inj.get(k, {}).get("return") or "") <= self.today)
        return {k for t, ks in self.rosters.items()
                for k in self._counted(t, filter(plays, self._playing(ks)), self.today) if self._locked(k)}

    def _counted(self, team, keys, d):
        """Whose games count for `team` on day d among keys (its active players with a game that day who play: the
        box score's, or today's expected): Yahoo scores starting slots only, no auto-subs. On the snapshot's own day
        (slot_day, B8) the lineup it shows: its starters, and a starting slot empty at the pull taken by the best bench
        player who plays and fits it (a manager fills one: 3 of 3 in the Oct 27-Nov 4 replay). Any other day, or a
        team with no slots read: the best per-game values that fit the slots (_lineup). Best first. The same rule for
        today's games under way (_tipoff) and for a finished day (_so_far), so the score doesn't jump at midnight.
        `python backtest.py lineups` (Oct 27-30, Nov 4: each pre-tip snapshot's night against the next snapshot's
        totals): |error| over teams and stats 1,071 with the guess, 660 with the starters, 576 with the empty slot.
        Rerun Nov 9 (8 nights to Nov 7): 2,038 / 1,186 / 1,701, the empty-slot rule right 3 of 5 times and far off
        the other two, a team with no starter set at all (B14): those count nothing now, 1,076.
        ponytail: a starter swapped out or a player added after the pull isn't seen (the rest of that error)"""
        keys = sorted(keys, key=self._value.get, reverse=True)
        slot = self.slotted.get(team) if d == self.slot_day else None
        if not slot:
            return self._lineup(keys)
        starters = [k for k, s in slot.items() if s not in BENCH and k in self.rosters.get(team, ())]
        if not starters:  # B14: every starting slot empty, so the lineup wasn't set (Yahoo carries yesterday's over) and
            return []     # nothing counts: John Ball, Nov 6 and 7, banked 0 both nights where the fill-in gave him 413 and 212
        # Dec 27: one still on the bench in a pull after his game tipped, or in the last SET_MIN minutes before it (the app
        # pulls every 15), stayed there: a slot left empty on purpose isn't filled. Suggs and Black, benched at 3:56 for a
        # 4:00 tip, counted as started until the next pull
        at = self.snap.get("pulled") and datetime.fromisoformat(self.snap["pulled"]).astimezone(timezone.utc)
        sat = {n for g in self.live.values() if at and g["date"] == d and g.get("tip") and datetime.fromisoformat(g["tip"]) <= at + timedelta(minutes=SET_MIN) for n in g["teams"]}
        held, bench = set(starters), [k for k in keys if slot.get(k) == "BN" and self.nba.get(k) not in sat]
        empty = [k for k in self._lineup(starters + bench) if k not in held][:max(self.lineup - len(starters), 0)]
        return [k for k in keys if k in held] + empty

    def _left(self, k):
        """The share of k's game today still to play once it has tipped off (M18 + Dec 6): his team's (self.left), 0 if
        he sat it (inactive / not playing and never got in) or nothing says (a team the pull held without a live box)."""
        if k in self.sat_today and k not in self.played_today:
            return 0.0
        return self.left.get(self.nba.get(k), 0.0)

    def _move_day(self, drops):
        """The first day a move dropping these can be made: tomorrow once one's game today has tipped off (Yahoo locks
        him for the day, M18), else today."""
        return (date.fromisoformat(self.today) + timedelta(1)).isoformat() if any(map(self._locked, drops)) else self.today

    def starts(self, keys, start=None, until=None, by=None, plays=False, ramp=False, live=False):
        """{player: games he starts the rest of this week}. Yahoo only scores starters, so each day the best `lineup`
        players with a game count and bench games fill in on light days. start: {player: first day}, for claims and
        timed adds; until: {player: last day}, for a drop made later in the week (Q11); by: the ranking (_days).
        plays: his expected starts instead: each game at his chance to play it (_plays()), a bench player filling in
        for a starter who sits (M19, _subs). Today's starters in games under way hold their slots and count 0, or with `live` (week_vec(), stats only) the part of the game still to play (_left(), Dec 6):
        their stats are in the score so far (M18, _held). ramp: each start weighted by his line's share that game, back
        from missing games (B11, _ramp) and by the NBA opponent's factor per stat (D1): _gm, for week_vec().
        ponytail: best = per-game value, each in a slot his positions fit (_lineup); a lineup set by hand can count fewer."""
        day, n = self._days(keys, self.week_end, start or {}, until, by), collections.Counter()
        for d, ks in day.items():
            if plays:  # a locked player here is one of today's held starters (game_days() drops the rest): his slot is set
                w = self._subs(ks, [1.0 if d == self.today and self._locked(k) else self._plays(k, d) for k in ks])
            else:
                on = set(self._lineup(ks))
                w = [k in on for k in ks]
            for k, x in zip(ks, w):
                if x and (d != self.today or not self._locked(k)):
                    n[k] += x * (self._gm.get((k, d), 1.0) if ramp else 1)  # ramp: an array per RAW stat (D1)
                elif x and live:  # a held starter in a game under way: the part still to play, for stats (Dec 6); a count of games leaves it out
                    n[k] += x * self._left(k) * (self._gm.get((k, d), 1.0) if ramp else 1)
        return n

    def _subs(self, ks, p):
        """A day's expected starts (M19): ks = the players with a game in the order the lineup is filled (best first),
        p = each one's chance to play. Whoever plays starts, best first, while the slots fit him (_lineup), so a bench
        player fills in for a starter who sits. One on everyone's lineup starts whenever he plays (a sitter only frees
        slots); a bench player when he plays and the players above him who do leave him a slot: decided one at a time
        (plays / sits) until the rest can't change it, so it's exact and stops early. Only positions matter to who fits
        (_fit_n)."""
        key = (tuple(ks), tuple(p), self.lineup)
        if (w := self._lineups.get(key)) is None:
            on, w, pos = set(self._lineup(ks)), list(p), [",".join(sorted(self._pos(k))) for k in ks]

            def fits(xs, b):  # one more fits with xs (positions): cached with _fit_n's, B20's deep search asks millions of times
                if (f := self._lineups.get(("fits", self.lineup, xs, b))) is None:
                    f = self._lineups["fits", self.lineup, xs, b] = self._fit_n(tuple(sorted((*xs, b)))) > self._fit_n(tuple(sorted(xs)))
                return f

            @functools.cache
            def room(j, i, up):  # P(player j gets a slot | the ones above him before i: up (positions) play)
                if fits(up + tuple(pos[i:j]), pos[j]):  # a slot even if all the rest play
                    return 1.0
                if not fits(up, pos[j]):  # none even if they all sit
                    return 0.0
                return p[i] * room(j, i + 1, tuple(sorted((*up, pos[i])))) + (1 - p[i]) * room(j, i + 1, up)
            for j, b in enumerate(ks):
                if b not in on and p[j]:
                    w[j] = p[j] * room(j, 0, ())
            self._lineups[key] = w
        return w

    def _fit_n(self, pos):
        """How many of these players (sorted position strings) can start together: lineup() on the slots, else up to
        `lineup`."""
        if not self.slots:
            return min(len(pos), self.lineup)
        if (n := self._lineups.get(("rank", pos))) is None:
            n = self._lineups["rank", pos] = len(lineup(self.slots, [set(filter(None, x.split(","))) for x in pos]))
        return n

    @functools.cached_property
    def _rw(self):  # rate_week as a dict: starts() reads it for every game
        return self.rate_week.to_dict()

    def _plays(self, k, d, rate=None):
        """His chance to play the game on day d: a game-day listing's rate for that game (self.gameday, M16), else
        `rate` (a later week: the season's), else this week's: one who played his team's last game at fresh_plays() for
        the game's place among his games left (M27, _week_p), anyone else at rate_week."""
        g = self.gameday.get(k)
        if g and g[0] == d:
            return g[1]
        if rate is not None:
            return float(rate[k])
        return x if (x := self._week_p.get((k, d))) is not None else self._rw[k]

    def _clear(self, k, d):
        """Dec 30: his game on day d is today's, the day's injury reports are in ESPN's feed (fetched past REPORT_AT) and
        nobody lists him; or your own "healthy" what-if says he plays."""
        if d != self.today or k not in self.fresh or k in self.inj or self.meta.get(k, {}).get("status"):
            return False
        if self.what.get(k, {}).get("health") == "healthy":
            return True
        hour = REPORT_AT[shift(d, -1) in self.sched.get(self.nba.get(k), ())]
        return self.inj_at is not None and self.inj_at >= datetime.combine(
            date.fromisoformat(d), datetime.min.time().replace(hour=hour), ZoneInfo("America/New_York"))

    @functools.cached_property
    def _recent(self):
        """Dec 30: the players who missed one of their NBA team's last BACK_N games since their first for it (fresh_plays'
        `late`: they sit back-to-backs more). None without box scores."""
        if self.logs is None or not len(self.logs):
            return None
        T = "TEAM_ABBREVIATION"
        days = self.logs.groupby(T).GAME_DATE.unique().map(lambda x: sorted(x)[-BACK_N:])
        first, seen = self.logs.groupby(["key", T]).GAME_DATE.min().to_dict(), set(zip(self.logs.key, self.logs.GAME_DATE))
        return {k for k in self.p.index if (f := first.get((k, t := self.nba.get(k)))) is not None
                and any(d > f and (k, d) not in seen for d in days[t])}

    @functools.cached_property
    def _week_p(self):
        """{(player, date): his chance to play that game} this week for players who played their team's last game
        (M27): fresh_plays() by its place among his games left from today (game_days(): a locked game isn't one), lower
        the night after another of his team's games (M28); and
        (B11) for one ESPN lists out until a date (_late(): also one hurt in that last game), his availability times the
        chance he's back by his j-th game from that date, 1 - still_out() (game_days() starts there)."""
        day = {t: set(ds) for t, ds in self.sched.items()}  # M28: a game the night after another of his team's
        b2b = lambda k, d: (date.fromisoformat(d) - timedelta(1)).isoformat() in day.get(self.nba.get(k), ())
        p, habit = {}, {} if self.logs is None or not len(self.logs) else b2b_pairs(self.logs)
        for k in self.fresh & set(self.rate.index):
            days, late = self.game_days(k, self.week_end), None if self._recent is None else k in self._recent
            on = bool(days) and self._clear(k, days[0])  # tonight's news is in: the chain starts from the game after it
            skip = on and k not in self.cleared  # (not one just cleared: he sits the next one more, 84% against 93%)
            for j, d in enumerate(days, 1):
                p[k, d] = (1 - REPORTED * (1 - float(self.rate[k])) if on and j == 1
                           else float(fresh_plays(self.rate[k], j - skip, b2b(k, d), late, b2b_habit(*habit.get((k, self.nba.get(k)), (0, 0))))))
        p.update({(k, d): self._rw[k] * (1 - still_out(q, j)) for k in self.inj if (q := self._late(k)) and k in self._rw
                  for j, d in enumerate(self.game_days(k, self.week_end), 1)})
        p.update({(k, d): float(self.rate[k]) * x for k in self.gameday if k in self.rate.index for d, x in self._after_listed(k).items()})
        return p

    def _after_listed(self, k):
        """{date: the chance he's back by then} for this week's games after the one he's listed for (LISTED_LATE)."""
        day, as_ = self.gameday[k][0], self.gameday[k][-1]
        if not (q := LISTED_LATE.get(as_)) or REST.search(self.inj.get(k, {}).get("note", "")):
            return {}
        return {d: 1 - q ** m for m, d in enumerate([d for d in self.game_days(k, self.week_end) if d > day], 1)}

    def _late(self, k):
        """ESPN lists him out until a date from today on that's a guess (B11): RETURN_LATE for his status (B15: a
        day-to-day player is back sooner than one listed out), else None: not a one-game rest (his note says so, also
        on the day he's due back, when the REST tag is gone), nor listed for a game (M16 has that one's chance), nor a
        what-if's date: that one is yours, so he's back for his first game from it (AI GM note, Nov 19)."""
        i = self.inj.get(k, {})
        if (i.get("return") or "") < self.today or REST.search(i.get("note", "")) or k in self.gameday or (
                i.get("note", "").startswith("What if")):
            return None
        if i.get("status") != "DTD" and REEVAL.search(i.get("note", "")):
            return RETURN_LATE["re-evaluated"]
        return RETURN_LATE.get(i.get("status"), RETURN_LATE["O"])

    def _back_day(self, q):
        """The day a player back from an IL slot takes his spot this week (M21): his first game left, or with an ESPN
        date (_late, B11) the first he's likelier back for than not, his 2nd (still_out() <= 0.5), since you'd
        keep who he replaces until he's active. None: not this week.
        ponytail: one day for the mix of days he could be back on; the cut's games between count in full, his own at
        his chance"""
        g = self.game_days(q, self.week_end)
        if q in self.gameday and self.gameday[q][-1] == "doubtful" and LISTED_LATE.get("doubtful"):  # not the game he's doubtful for
            return next((d for d, p in self._after_listed(q).items() if p >= 0.5), None)
        j = next(j for j in itertools.count(1) if still_out(late, j) <= 0.5) if (late := self._late(q)) else 1
        return g[j - 1] if len(g) >= j else None

    def _tag_off(self, q):
        """B20: the first day one of yours back from an IL slot blocks adds there (his Yahoo O tag expected gone,
        _stuck()'s rule): _back_day(), but never today. He's O now (else he's stuck: Q30), so an add made now goes
        through (A9d #10, Nov 26: on the snapshots a day up to _back_day() was blocked 19-27% of the time, so the day
        is kept; docs/MODEL.md 5). None: not back this week."""
        on = self._back_day(q)
        return on and max(on, shift(self.today))

    @functools.cached_property
    def _ramp(self):
        """{(player, date): his line's share that game} this week for one back from missing games (B11): RAMP for his
        j-th game left, by his team's games he'll have missed (box scores since his last one, plus the ones left before
        his first game here; none this season and injured: the longest). Every line: a 15-minute cutoff made a fringe
        player's game jump up to 28% when his line crossed it (Dec 23, backtest.py jumps), and under 15 they run short too.
        One already back picks up where he is (Dec 14: Harris, back Dec 13 after the season's first 25 games, read as
        fully ramped from his 2nd game). ponytail: his j-th game left is taken as his j-th back, though one late back
        (RETURN_LATE) is earlier in his ramp"""
        if self.logs is None or not len(self.logs):
            return {}
        T = "TEAM_ABBREVIATION"
        team = self.logs.drop_duplicates([T, "GAME_DATE"]).groupby(T).GAME_DATE.apply(
            lambda x: [d.date().isoformat() for d in x])
        last = self.logs.groupby("key").GAME_DATE.max().map(lambda d: d.date().isoformat())
        seen = self.logs.groupby("key").GAME_DATE.apply(lambda x: {d.date().isoformat() for d in x})
        hurt = set(self.inj) | {k for ks in self.il.values() for k in ks}
        out = {}
        for k in self.p_week.index:
            if not (days := self.game_days(k, self.week_end)) or (k not in last and k not in hurt):
                continue
            t, done = self.nba.get(k), 0
            missed = sum(d > last[k] for d in team.get(t, ())) if k in last else 10 ** 9
            # not tonight's game once it has tipped (Dec 14, backtest.py jumps: on every pull after tip-off it read as missed,
            # so everyone whose team played tonight ran at RAMP's 0.96 / 0.98 for his next two games)
            missed += sum(self.today <= d < days[0] and not (d == self.today and self._locked(k)) for d in self.sched.get(t, ()))
            if not missed and k in last:  # Dec 14 (Martin on Tobias Harris, 15 min in his first game back): already
                ds = team.get(t, [])  # back, he's `done` games into his ramp, after the games he missed before them
                done = next((i for i, d in enumerate(reversed(ds)) if d not in seen[k]), len(ds))
                missed = len(ds) - done - max((i for i, d in enumerate(ds[:len(ds) - done]) if d in seen[k]), default=-1) - 1
                if not done or not missed:  # a player new to the team since: no ramp read off its games
                    continue
            f = next(f for m, f in RAMP if missed <= m) if missed else ()
            out.update({(k, d): f[done + j] for j, d in enumerate(days) if done + j < len(f)})
        return out

    @functools.cached_property
    def _gm(self):
        """{(player, date): his line's multiplier that game this week}: _ramp's share (B11) x the NBA opponent's factor
        per RAW stat (D1, opp_factors(): an array), for games with either. week_vec(), _week_plan(), game_night() and
        record() read it where they read _ramp; a later week counts it through _sched_week() (_opp_week(), A9d #5), the
        average week of season numbers doesn't (it averages out over a season)."""
        f, ramp, out = self._opp_f, self._ramp, {}
        for k in self._ix:
            vs = self.opps.get(self.nba.get(k), {})
            for d in self.game_days(k, self.week_end):
                x = f.get(vs.get(d))
                if x is not None or (k, d) in ramp:
                    out[k, d] = ramp.get((k, d), 1.0) * (1.0 if x is None else x)
        return out

    def _pos(self, k):
        return {x for x in self.meta.get(k, {}).get("pos", "").split(",") if x}

    def _lineup(self, ks):
        """A day's starters among ks (players with a game, best first): lineup() on the league's starting slots, else
        the best `lineup`. Best first too."""
        if not self.slots:
            return ks[:self.lineup]
        key = tuple(ks)
        if key not in self._lineups:
            self._lineups[key] = [ks[j] for j in sorted(lineup(self.slots, [self._pos(k) for k in ks]).values())]
        return self._lineups[key]

    def _seat(self, team, on):
        """[[starting slot, player or None], ...] in Yahoo's order for a day's starters: whoever is in a starting slot on
        the snapshot keeps it, the rest go in around them (Dec 23, Martin: "everyone is in the wrong order")."""
        at = {}
        for k, s in self.slotted.get(team, {}).items():
            i = next((i for i, x in enumerate(self.slots) if x == s and i not in at), None)
            if i is not None and k in on and (not self._pos(k) or self._pos(k) & SLOT_POS.get(s, {s})):
                at[i] = on.index(k)
        at = lineup(self.slots, [self._pos(k) for k in on], at) if self.slots else {}
        return [[s, on[at[i]] if i in at else None] for i, s in enumerate(self.slots)]

    def _days(self, keys, end, start=None, until=None, by=None):
        """{date: players with a game that day, best first (per-game value, or the Series `by`: the planner's build)},
        from today through `end`. start: a first day for everyone (a later week), or {player: first day} (claims);
        until: {player: last day} (a later drop); game_days() adds return dates. Today's starters in games under way
        (_held, M18) come first today, so the day's other players fill the slots they leave."""
        day, until = {}, until or {}
        for k in sorted(keys, key=(self._value if by is None else by).get, reverse=True):
            for d in self.game_days(k, min(end, until.get(k, end)), start.get(k) if isinstance(start, dict) else start):
                day.setdefault(d, []).append(k)
        if self.today <= end and (held := self._held(keys, start)):
            day = {self.today: held + day.pop(self.today, []), **day}
        return day

    def _boost(self, end):
        """Per-game lift each player gets from injured teammates (self.lift) over his games from today through `end`:
        each stretch's lift (who's out together then) times the share of those games in it."""
        share = []
        for k, j, a, b in self.lift.index:
            days = self.game_days(k, end)
            share.append(sum(a <= d < b for d in days) / max(len(days), 1))
        return self.lift.mul(share, axis=0).groupby(level="key").sum()

    cleared = frozenset()  # _availability(): no box scores, nobody

    def _availability(self, base, cur):
        """Share of games a player suits up for: availability() (his better past season and this one, of the games his
        team has played in the box scores; without them, the most anyone has played), then cut by injury status.
        Returns (rate, rest-of-season, share of games left after his return, this week's rate, fresh). A known return date
        (today counts) replaces the status guess: rest of season he plays the share of remaining games after it.
        Without one, a tag cuts nothing if he played his team's last game (players who did play what availability()
        says). This week (self.fresh: a player who played his team's last game; before any games, anyone untagged) his
        j-th game from today plays at fresh_plays() (M27: rate_week holds his next game's chance, _week_p each game's).
        ponytail: one status cut for both horizons; This week runs high for an undated O who sat (0.47 of his rate this
        week, 0.8 rest of season, backtest.py availability). ESPN dates everyone it lists, so it's rare; split it if not."""
        games, played_last = cur.GP.max() if len(cur) else 0, None
        if self.logs is not None and len(self.logs):  # each team's games so far (PHX had played 3 when others had 6)
            team = self.logs.drop_duplicates(["TEAM_ABBREVIATION", "GAME_DATE"]).groupby("TEAM_ABBREVIATION").size()
            games = pd.Series([team.get(self.nba.get(k), games) for k in self.p.index], index=self.p.index, dtype=float)
            last, seen = self.logs.groupby("TEAM_ABBREVIATION").GAME_DATE.max(), set(zip(self.logs.key, self.logs.GAME_DATE))
            played_last = self.p.index[[(k, last.get(self.nba.get(k))) in seen for k in self.p.index]]
            # cleared (Dec 30): out for his team's last game and off ESPN's feed since, or your own "healthy" what-if. He's
            # as likely to play as one who played it, where the season's share had Jaylen Brown at 71% and Lillard 66%.
            # This season's feeds: 118 of 124 cleared by the evening before played, after 1 missed game or 20
            out = {t: shift(d.date().isoformat(), -1) for t, d in last.items()}
            self.cleared = {k for k in self.p.index.difference(played_last)
                            if k not in self.inj and not self.meta.get(k, {}).get("status")
                            and (self.what.get(k, {}).get("health") == "healthy"
                                 or self.listed.get(k, "") >= out.get(self.nba.get(k), "9999"))}
            played_last = played_last.union(list(self.cleared))
            # his team's first game is still to come while others have played (opening week): untagged, he's not a sitter
            # (Jan 2, fullseason.py: 213 such games called 74%, 98% played)
            played_last = played_last.union([k for k in self.p.index if (t := self.nba.get(k)) in self.sched and t not in last
                                             and k not in self.inj and not self.meta.get(k, {}).get("status")])
            games = games.sub(healed(self.logs).reindex(games.index).fillna(0))
        a = availability(base.GP.reindex(self.p.index), cur.GP.reindex(self.p.index).fillna(0), games)
        status = pd.Series({k: STATUS_AVAIL.get(m.get("status", ""), 1.0) for k, m in self.meta.items()}, dtype=float)
        if played_last is None:  # before any games: whoever has no tag
            fresh = status.reindex(a.index).fillna(1.0).eq(1.0)
        else:
            fresh = a.index.to_series().isin(played_last)
            status[status.index.intersection(played_last)] = 1.0
        share = pd.Series(1.0, index=a.index)
        for k, i in self.inj.items():
            rest = [d for d in self.sched.get(self.nba.get(k), ()) if d >= self.today]
            if (i.get("return") or "") >= self.today and rest and k in share.index:
                status[k], share[k] = 1.0, sum(d >= i["return"] for d in rest) / len(rest)
        rate = a * status.reindex(a.index).fillna(1.0)
        week = rate.where(~fresh, fresh_plays(rate, 1))
        if played_last is not None:
            mine = self.logs.sort_values("GAME_DATE").groupby("key")[["TEAM_ABBREVIATION", "GAME_DATE"]].last()
            for k in mine.index.intersection(fresh.index[~fresh]):
                t, d = mine.loc[k]
                if t == self.nba.get(k) and k not in self.inj and not self.meta.get(k, {}).get("status"):  # not just traded
                    sat = self.logs.GAME_DATE[(self.logs.TEAM_ABBREVIATION == t) & (self.logs.GAME_DATE > d)].nunique()
                    week[k] = min(week[k], next(p for n, p in BENCHED.items() if sat <= n))
        return rate, rate * share, share, week, set(fresh.index[fresh])

    def next_week(self):
        """This week's league: next week's (a copy dated its Monday, no score yet, adds reset: the `rolled` path) once
        load() found this week over (week_done()), else this one. Only This week, its lineups and Today use it: the
        season numbers stay on today's league, since Yahoo posts the finished week's result overnight."""
        f = getattr(self, "_ahead", None)
        if f is None or isinstance(f, League):
            return f or self
        f = self._ahead = f()
        f.moves, f.checked, f.loaded, f.ended = self.moves, self.checked, self.loaded, self.matchup.get("week_end")
        return f

    def find(self, name, strict=True):
        if (k := match(name, self.p.index, data=not strict)) or not strict:
            return k
        raise KeyError(f"Player not found: {name}")

    def owner(self, k):
        return next((t for t, ks in self.rosters.items() if k in ks), "FA" if k in self.fa else None)

    # --- value -------------------------------------------------------------
    def active(self, punt=()):
        return [c for c in self.cats if c not in punt]

    def value(self, keys=None, punt=(), frame="ros"):
        """One number per player: z-sum over non-punted cats (9cat) or fantasy points per game."""
        if self.mode == "points":
            v = {"ros": self.fp, "cur": self.fp_cur, "form": self.fp_form}.get(frame, self.fp)
        else:  # form: only players with FORM_GP+ games in the window
            v = {"cur": self.zcur, "form": self.zform}.get(frame, self.z)[self.active(punt)].sum(axis=1)
        return v if keys is None else v.reindex(keys).fillna(0)

    def replacement(self, punt=(), frame="ros"):
        """What you can grab off waivers: average of the 5 best free agents (or the pool edge without FA data)."""
        v = self.value(punt=punt, frame=frame)
        pick = self._waiver_level(v)
        z = self.zcur if frame == "cur" else self.z
        return float(v[pick].mean()), z.loc[pick].mean()

    def effective(self, punt=(), frame="ros"):
        """Value over the games a player will actually play: his per-game value where he plays (avail), the
        half-covered waiver line the matchup model uses where he sits. A player who never plays sits below any
        healthy free agent (a plain value x avail would rank him above them, since most values are negative)."""
        v, floor = self.value(punt=punt, frame=frame), float(self.zfill[frame][self.active(punt)].sum())
        return floor + self.avail.reindex(v.index).fillna(0.85) * (v - floor)

    def perceived(self):
        """(waiver level, every player's perceived value): how a player looks on this season's hype over the games he
        plays (Yahoo ranks run on totals, and managers remember who missed a season), floored at what the best free
        agents look like, since anyone worse is just a droppable roster spot."""
        raw = self.effective(frame="cur")
        cv = float(raw[self._waiver_level(raw)].mean())
        return cv, raw.clip(lower=cv)

    @functools.cached_property
    def market(self):
        """Every player's trade-market rank and value (MARKET curve), _market() at CHASE."""
        return self._market(CHASE)

    @functools.cached_property
    def hot_market(self):
        """Hot & cold's price (movers() only, not trades): _market() at HOT_CHASE, leaning on Yahoo's current rank."""
        return self._market(HOT_CHASE)

    def _market(self, chase):
        """Rank: Yahoo's preseason rank blended with its season-to-date one, weighted GP / (GP + chase) (Cur is noise
        early, and injured players sink to 600+), as a geometric mean so a cold start moves a player as much as an
        equally hot one (Cur runs to 700 but can't beat 1), then re-ranked. Players Yahoo didn't rank take the model's
        perceived rank (yahoo False). Players outside the league (not in the snapshot or League.here: Westbrook, Chris
        Paul) rank after everyone in it."""
        rank = self.effective(frame="cur").rank(ascending=False)
        yahoo = [k for k, m in self.meta.items() if m.get("rank")]
        # the starting price is where this league drafted him (Yahoo API pulls, Nov 23): Edwards went 5th on Yahoo's
        # preseason 79, LaMelo 24th. Nobody paid for an undrafted player, so he starts from Yahoo's preseason rank and
        # his form takes over at HOT_CHASE's pace (Martin, Nov 23: "ppl that didnt get drafted but picked up can be rlly
        # good too": after-the-last-pick at CHASE had Anthony Black, Cur 71, at #116 and Christian Braun, Cur 35, at
        # #81). A snapshot alone (no draft): everyone at chase, on Yahoo's preseason rank.
        drafted = self.snap.get("draft") or {}
        draft = {k: p for n, p in drafted.items() if (k := self.find(n, strict=False)) in rank.index}
        # rest of the season (Martin, Nov 24: "shouldnt market value not only be based on preseason but also ros"): a
        # drafted player's price moves ROS_WEIGHT of the way (geometrically) to his rank on ESPN's projection, which
        # managers read too, never the model's own values (trades judge the other side on the market). Undrafted
        # pickups keep their form: ESPN lags breakouts (Nov 24: Anthony Black 153rd, Christian Braun 194th)
        ros = pd.Series(dtype=float)
        if draft and self.espn and self.mode != "points":
            e = pd.DataFrame(self.espn).T.apply(pd.to_numeric, errors="coerce").dropna(subset=["MIN", *RAW])
            e.index = [self.find(n, strict=False) for n in e.index]
            e = e[e.index.notna() & ~e.index.duplicated()]
            ros = zscores(e, 156)[self.cats].sum(axis=1).rank(ascending=False)
        back = self.back_from_draft() & set(ros.index) & draft.keys() if ROS_BACK else set()
        for k in {*yahoo, *draft}:
            r = self.meta.get(k, {}).get("rank") or {}
            c = chase if k in draft or not drafted else min(chase, HOT_CHASE)
            w = self.p.at[k, "GP_CUR"] / (self.p.at[k, "GP_CUR"] + c)
            start = ros[k] if k in back else draft.get(k) or r["pre"]  # A9c: back from a draft-day injury
            rank[k] = start ** (1 - w) * max(r.get("cur") or UNRANKED, 1) ** w
        for k in draft.keys() & set(ros.index):
            rank[k] = rank[k] ** (1 - ROS_WEIGHT) * ros[k] ** ROS_WEIGHT
        yahoo = [*{*yahoo, *draft}]
        # out with a return date: his price cut by OUT_DISCOUNT x the share of his team's games left he misses, as the
        # same drop on the MARKET curve (Martin, Nov 23: "injured ppl should have a discount")
        for k in (k for k in self.inj if k in rank.index):
            left = [d for d in self.sched.get(self.nba.get(k), ()) if d >= self.today]
            if left and (missed := 1 - len(self.game_days(k)) / len(left)) > 0:
                rank[k] += np.log1p(-OUT_DISCOUNT * missed) / np.log(MARKET)
        inside = rank.index.isin(self.here) | rank.index.isin(list(self.meta))
        rank = (rank + np.where(inside, 0, len(rank))).rank(method="first")
        return pd.DataFrame({"rank": rank.astype(int), "value": 100 * MARKET ** (rank - 1),
                             "yahoo": rank.index.isin(yahoo)})

    def back_from_draft(self):
        """A9c: players out at the draft (missed their NBA team's first OUT_START games in the box scores) who are back:
        they've played and ESPN's injury feed no longer lists them. _market() leans their price on ESPN's rest of season."""
        if self.logs is None or not len(self.logs):
            return set()
        T = "TEAM_ABBREVIATION"
        first = self.logs.groupby("key").GAME_DATE.min()
        days = self.logs.drop_duplicates([T, "GAME_DATE"]).groupby(T).GAME_DATE.apply(np.sort)
        return {k for k, f in first.items() if k not in self.inj and self.nba.get(k) in days.index
                and (days[self.nba[k]] < f).sum() >= OUT_START}

    def _tier(self, tier, you, them, mkt, max_overpay=None, cost=None):
        """Which deals clear a difficulty tier (TIERS): win-% gains for you and them, market gap in % (priced()).
        max_overpay (%) can only tighten a tier's floor. cost (M30, the title goal: TITLE_COST): you may lose up to
        that much win % (One Win terms) in place of the tier's gain. Works on scalars and arrays."""
        y, t, lo, hi = TIERS[tier]
        floor = -np.inf if max_overpay is None else -max_overpay
        mine = lambda g: you > (g if cost is None else -cost) * self.s
        ok = mine(y) & (them > t * self.s) & (mkt >= max(lo, floor)) & (mkt <= hi)
        if tier == "hard":  # or you win on market by up to FAIR_FIT and both teams gain: the fit is the pitch
            ok = ok | (mine(TIERS["fair"][0]) & (them > 0) & (mkt >= EVEN) & (mkt <= FAIR_FIT))
        return ok

    @staticmethod
    def _aim(aim):
        """Aim for (M30): "season" (win %, the default) or "title"; KeyError otherwise (the page's and the AI GM's input)."""
        if (aim or "season") not in AIMS:
            raise KeyError(f"Aim for one of {', '.join(AIMS)}, not {aim}")
        return aim or "season"

    def weakest(self, team, m, pv):
        """Perceived cost of the m players `team` would drop to make room: its weakest active ones by perceived value."""
        return float(pv.reindex(self._playing(self.rosters[team])).nsmallest(m).sum()) if m > 0 else 0.0

    def best_fa(self, n, skip=(), punt=()):
        """The n free agents a team would pick up for open spots: per-game value times share of games played, so an
        injured name on waivers isn't who fills the spot. punt: yours only, as in free_moves() (Oct 29: punting FG% and
        TO, a spot your trade opened got Gafford, a shot-blocker, not Wagler: 0.4 win % on average over 18 deals, 1.1 at
        most, and about 11 points of BLK odds)."""
        if not self.fa:
            return []
        v = self.effective(punt).reindex(self.fa)
        return v[~v.index.isin(list(skip))].nlargest(n).index.tolist()

    def _waiver_level(self, v):
        """The 5 best free agents by v, or the 10 players just outside the rostered pool without FA data."""
        if self.fa:  # healthy ones only: an NA or IL free agent isn't who you'd grab
            fa = [k for k in self.fa if self.meta.get(k, {}).get("status", "") not in OUT]
            return v.reindex(fa or self.fa).nlargest(5).index
        n = self.teams_n * self.roster_n
        return v.nlargest(n + 10).index[n:]

    def player(self, k, punt=()):
        m = self.meta.get(k, {})
        return {"name": self.p.at[k, "PLAYER_NAME"], "team": self.owner(k), "pos": m.get("pos", ""),
                "status": m.get("status", ""), "value": round(float(self.value([k], punt).iloc[0]), 2),
                "value_now": round(float(self.value([k], punt, "cur").iloc[0]), 2),
                **self._form(k, punt),
                "fp": round(float(self.fp[k]), 1), "gp": int(self.p.at[k, "GP_CUR"]),
                "avail": round(float(self.avail[k]), 2),
                "mkt": round(float(self.market.at[k, "value"]), 1), "mkt_rank": int(self.market.at[k, "rank"]),
                **({} if self.market.at[k, "yahoo"] else {"mkt_model": True}),  # no Yahoo rank: the model's own
                **({"games": int(self.games_week[k])} if self.sched else {}),
                **({"playoff_games": self.playoff_games(k)} if self.sched and self._po_spans else {}),  # M30
                **({"injury": self.inj[k]["note"], "return": self.inj[k]["return"]} if k in self.inj else {}),
                **({"listed": {"as": g[2], "day": g[0], "plays": round(100 * g[1])}} if (g := self.gameday.get(k)) else {}),
                **({"lift": self.lifted[k]} if k in self.lifted else {}),  # injured teammates whose minutes he takes
                **({"why": self._why[k]} if k in self._why else {}),  # W1: a free agent's hot last 3 games, in parts
                **({"il": True} if k in self.il.get(self.owner(k), ()) else {}),  # parked in an IL / IL+ / NA slot
                **({"proj": self.proj.at[k, "src"]} if k in self.proj.index else {}),  # whose projection his line blends in
                **{f: m[f] for f in YAHOO_PCT + ("waiver",) if f in m},  # Yahoo-wide roster and start % (Y4) / on waivers until
                **({"what": what_text(self.what[k])} if k in self.what else {}),  # Q27: his numbers are on a what-if
                "z": {c: round(float(self.z.at[k, c]), 2) for c in self.cats}}

    def _form(self, k, punt=()):
        """His value over the last FORM_DAYS (form, form_gp games) and trend: up / down when it's trend_cut() off his
        rest-of-season value (fewer games, a bigger gap: M8). Nothing with under FORM_GP games in the window."""
        if k not in self.form_gp.index:
            return {}
        f, v = (float(self.value([k], punt, fr).iloc[0]) for fr in ("form", "ros"))
        return {"form": round(f, 2), "form_gp": int(self.form_gp[k]),
                **({"trend": "up" if f > v else "down"} if abs(f - v) >= trend_cut(self.form_gp[k]) * self.u else {})}

    @functools.cached_property
    def _why(self):
        """W1 4b: {free agent: his last PICK_GP games (all in the last FORM_DAYS) against his line, when they run
        trend_cut(PICK_GP) or more over it, split into parts}: gap (value of the 3 games minus his line's, every
        category), min (their minutes minus the line's), minutes (the gap his line at those minutes explains: role,
        teammates out), shooting (the gap his made shots over his own FG% / FT% / 3P% on the same attempts explain;
        3P% shrunk to 0.36 by SHOOT_K3 attempts), other (per-minute output, what's left) and counted (PICK_MIN's minutes
        in his pickup line). Shooting and per-minute output didn't last in the backtest; role ~40%, teammates out ~45%
        while they sit. Categories leagues only."""
        if self.logs is None or self.mode == "points" or not self.fa:
            return {}
        g = self.logs[self.logs.GAME_DATE >= pd.Timestamp(self.today) - pd.Timedelta(days=FORM_DAYS)]
        g = g[g.key.isin(self.fa)].sort_values("GAME_DATE").groupby("key").tail(PICK_GP)
        g = g[g.key.map(g.key.value_counts()) == PICK_GP]
        if g.empty:
            return {}
        l3 = g.groupby("key")[["MIN", "FG3A"] + RAW].mean()
        l3 = l3[l3.index.isin(self.p.index)]
        base = self.p.loc[l3.index, ["MIN"] + RAW].astype(float)
        if len(self.pick_min):  # his line before the pickup term: the gap is against what he's projected to do
            m = base.MIN - self.pick_min.reindex(base.index).fillna(0)
            base[RAW] = base[RAW].mul(m / base.MIN.clip(lower=1), axis=0)
            base["MIN"] = m
        z = lambda df: zscores(df, self.teams_n * self.roster_n, self.p)[self.cats].sum(axis=1)
        v = z(base)
        gap = z(l3) - v
        at = base.copy()
        at[RAW] = base[RAW].mul(l3.MIN / base.MIN.clip(lower=1), axis=0)
        season = self.logs[self.logs.key.isin(l3.index)].groupby("key")[["FG3M", "FG3A"]].sum().reindex(l3.index).fillna(0)
        p3 = (season.FG3M + 0.36 * SHOOT_K3) / (season.FG3A + SHOOT_K3)
        fair = l3.copy()
        fair["FGM"] = l3.FGA * base.FGM / base.FGA.clip(lower=0.01)
        fair["FTM"] = l3.FTA * base.FTM / base.FTA.clip(lower=0.01)
        f3 = l3.FG3A * p3
        fair["PTS"] = l3.PTS - 2 * (l3.FGM - fair.FGM) - (l3.FTM - fair.FTM) - (l3.FG3M - f3)
        fair["FG3M"] = f3
        shoot, mins = z(l3) - z(fair), z(at) - v
        hot = gap.index[gap >= trend_cut(PICK_GP) * self.u]
        r = lambda x: round(float(x), 1)
        return {k: {"gap": r(gap[k]), "min": r(l3.at[k, "MIN"] - base.at[k, "MIN"]), "minutes": r(mins[k]),
                    "shooting": r(shoot[k]), "other": r(gap[k] - mins[k] - shoot[k]),
                    "counted": r(self.pick_min.get(k, 0.0))} for k in hot}

    @functools.cached_property
    def lifted(self):
        """{player: [each injured teammate whose minutes he takes (self.lift), back when (days from today, and term:
        short / medium / long by TERM_DAYS), how many of the player's games come before that (game_days(), so after his
        own return), and his per-game lift in them, averaged over the stretches with whoever else is out, plus what he
        really did this season `with` and `without` that teammate (games, MIN, PTS; onoff()'s evidence) when he has
        games both ways]}, for lifts of half a minute or more in at least one game."""
        out, T = {}, "TEAM_ABBREVIATION"
        logs = self.logs if self.logs is not None else pd.DataFrame(columns=["key", T, "GAME_ID", "GAME_DATE", "MIN", "PTS"])
        gone = sat(logs, self.nba, self.lift.index.get_level_values("by").unique())
        for (k, j), rows in self.lift.groupby(level=["key", "by"]):
            n = [sum(a <= x < b for x in self.game_days(k)) for _, _, a, b in rows.index]  # his games in each stretch
            d = rows.mul(n, axis=0).sum() / max(sum(n), 1)  # the lift over all of them
            if d.MIN >= 0.5 and sum(n):
                mine = logs[(logs.key == k) & (logs[T] == self.nba.get(k))]
                off = mine.GAME_ID.isin(gone.GAME_ID[(gone.by == j) & (gone[T] == self.nba.get(k))])
                seen = lambda g: {"games": len(g), "MIN": round(float(g.MIN.mean()), 1), "PTS": round(float(g.PTS.mean()), 1)}
                out.setdefault(k, []).append({"by": self.p.at[j, "PLAYER_NAME"], "return": self.inj[j]["return"],
                                              "games": sum(n), **self._term(j),
                                              **{c: round(float(d[c]), 1) for c in ["MIN"] + COUNTING},
                                              **({"with": seen(mine[~off]), "without": seen(mine[off])}
                                                 if off.any() and (~off).any() else {})})
        return out

    def _term(self, j):
        """How long injured player j is out from today: days, and term (short / medium / long by TERM_DAYS)."""
        days = (date.fromisoformat(self.inj[j]["return"]) - date.fromisoformat(self.today)).days
        return {"days": days, "term": "short" if days <= TERM_DAYS[0] else "medium" if days <= TERM_DAYS[1] else "long"}

    def weeks(self, n=3):
        """The n matchup weeks after this one, (start, end): the season schedule's (some run 14 days), else
        Monday to Sunday."""
        out = [(w["start"], w["end"]) for w in self.snap.get("schedule", ()) if w["start"] > self.week_end][:n]
        while len(out) < n:
            s = date.fromisoformat(out[-1][1] if out else self.week_end) + timedelta(1)
            out.append((s.isoformat(), (s + timedelta(6)).isoformat()))
        return out

    def card(self, name, punt=(), news=True, every=False):
        """One player in full (the app's player card): player() plus per-game lines (rest of season; the Yahoo or ESPN
        projection blended into it; this season, the last 30, 14 and 7 days from the box scores, or this season's stats
        without them; a window is left out when it holds no games, or the same games as the one before unless `every`), his NBA games left this
        matchup week and in the next 3, and his rank on your build (effective(), valued on the MARKET curve like
        strategy()'s buy list) to set against his market rank."""
        k, cols = self.find(name), ["MIN"] + RAW
        lines = {"ros": (self.p.loc[k, cols], None)}
        if k in self.proj.index:  # the expert line blended into his
            x, src = self.proj.loc[k, cols].astype(float), self.proj.at[k, "src"]
            if src == "Yahoo":
                x["MIN"] = np.nan  # Yahoo shows none; experts() estimates them
            lines[src.lower()] = (x, None)
        if self.logs is None:
            if k in self.cur.index:
                lines["season"] = (self.cur.loc[k, cols], self.cur.at[k, "GP"])
        else:
            g, n = self.logs[self.logs.key == k], 0
            for w, days in (("season", None), ("last30", 30), ("last14", 14), ("last7", 7)):
                x = g if days is None else g[g.GAME_DATE >= pd.Timestamp(self.today) - pd.Timedelta(days=days)]
                if len(x) and (len(x) != n or every):
                    lines[w], n = (x[cols].mean(), len(x)), len(x)
        pct = lambda s, m, a: round(100 * float(s[m] / s[a]), 1) if s[a] else None
        fit = self.effective(punt).rank(ascending=False, method="first")[k]
        weeks = [(self.today, self.week_end)] + self.weeks(3) if self.sched else []
        return {**self.player(k, punt), "nba": self.nba.get(k, ""),
                "lines": {w: {"gp": gp and int(gp), "MIN": None if pd.isna(s.MIN) else round(float(s.MIN), 1),
                              "FG%": pct(s, "FGM", "FGA"), "FT%": pct(s, "FTM", "FTA"),
                              **{c: round(float(s[c]), 1) for c in COUNTING}}
                          for w, (s, gp) in lines.items()},
                "weeks": [{"start": s, "end": e, "games": len(self.game_days(k, e, s))} for s, e in weeks],
                "fit_rank": int(fit), "fit": round(100 * MARKET ** (fit - 1), 1),
                **({"news": self.news([k]).get(k, [])[:3]} if self.news and news else {})}

    def compare(self, names, punt=()):
        """2 to 4 players side by side (Q3): each one's card() without news, every box-score window that holds games
        (so the same window lines up across players), and, in 9-cat, `slot`: your season win %
        with him in one of your roster spots. The compared players you own all leave, he comes in, and _after() keeps
        your number of active players as a trade would (an injured one parks in a free IL slot, a spot too many drops
        whoever you'd miss least, which can be him: `cut`; a spot short takes the best free agent outside the
        comparison). So "keep A or B" and "trade for C or D" read off the same number. `win` is today's win %; `best`
        names who's ahead on each number where higher is better (nobody when they're all level)."""
        keys = list(dict.fromkeys(self.find(n) for n in names))
        if not 2 <= len(keys) <= 4:
            raise KeyError("Pick 2 to 4 different players to compare")
        cards = [self.card(self.p.at[k, "PLAYER_NAME"], punt, news=False, every=True) for k in keys]
        out = {"players": cards}
        if self.mode != "points":
            mine, w0 = [k for k in keys if k in self.rosters[self.me]], self.outlook(self.me, punt=punt)["win"]
            for c, k in zip(cards, keys):
                ks, dropped, added, il = self._after(self.me, mine, [k], punt)
                if set(added) & set(keys):  # another compared free agent never fills the open spot
                    ks = [x for x in ks if x not in added]
                    added = self.best_fa(len(added), skip=ks + keys, punt=punt)
                    ks += added
                win = self.outlook(self.me, {self.me: self.vec(ks, il)}, punt)["win"]
                c["slot"] = {"win": round(100 * win, 1), "delta": round(100 * (win - w0), 1) + 0.0, "cut": k in dropped,
                             "drop": self.names([x for x in dropped if x != k]), "add": self.names(added)}
            out["win"] = round(100 * w0, 1)
        nums = {"value": lambda c: c["value"], "value_now": lambda c: c["value_now"], "form": lambda c: c.get("form"),
                "avail": lambda c: c["avail"], "fit": lambda c: c["fit"],
                "games": lambda c: sum(w["games"] for w in c["weeks"]) if c["weeks"] else None,
                "slot": lambda c: c["slot"]["win"] if "slot" in c else None,
                **{f"z.{cat}": (lambda cat: lambda c: c["z"][cat])(cat) for cat in self.cats},
                **{f"week{i}": (lambda i: lambda c: c["weeks"][i]["games"] if c["weeks"] else None)(i) for i in range(4)}}
        best = {}
        for f, get in nums.items():
            xs = {c["name"]: get(c) for c in cards if get(c) is not None}
            if len(set(xs.values())) > 1:
                best[f] = [n for n, v in xs.items() if v == max(xs.values())]
        return {**out, "best": best}

    def roster_news(self, days=2):
        """News on your players and their NBA teammates in the rotation (10+ min), newest first: since the snapshot or
        the last `days` days, whichever is longer. new = after the snapshot."""
        mine = set(self.rosters[self.me])
        teams = {self.nba.get(k) for k in mine} - {None, ""}
        keys = mine | {k for k in self.p.index if self.nba.get(k) in teams and self.p.at[k, "MIN"] >= 10}
        utc = lambda t: t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        pulled = utc(datetime.fromisoformat(self.snap["pulled"])) if self.snap.get("pulled") else ""
        since = min(pulled or "9", utc(datetime.now(timezone.utc) - timedelta(days)))
        got = self.news(keys, since) if self.news else {}
        return sorted(({"name": self.p.at[k, "PLAYER_NAME"], "nba": self.nba.get(k, ""), "team": self.owner(k),
                        "mine": k in mine, "new": x["date"] > pulled, **x} for k, xs in got.items() for x in xs),
                      key=lambda x: x["date"], reverse=True)

    # --- matchup model (9-cat) -----------------------------------------------
    def vec(self, keys, il=None, team=None, wk=None):
        """Weekly totals: each active player's week, plus what the ones in `il` (default: parked here) add when they
        return (_return()): into an open active spot first (_open()), then in place of the weakest. Until then another
        team's (`team`, not yours) open spot holds a waiver-level week (self.level); yours holds nothing, so Waivers says
        to fill it. wk: one schedule week's (week, back, from-return) arrays instead of the average week's
        (_sched_week(), M2). Missed games are covered at the team's own rate (_arrs(), M31)."""
        il = self._parked if il is None else set(il)
        on, off = [k for k in keys if k not in il], [k for k in keys if k in il]
        S = np.r_[self._ids(on), self._open(team, self.roster_n - len(on))].astype(int)
        wk = self._arrs(team, wk)
        return wk[0][S].sum(0) + self._return(S, self._ids(off), wk=wk, team=team)

    def _cover(self, team=None):
        """M31: the share of a missed game `team` covers at the waiver level (yours with None): its own rate
        (covers()), FILL without one."""
        return float(self.cover.get(self.me if team is None else team, {}).get("f", FILL))

    def _arrs(self, team=None, wk=None):
        """vec()'s arrays for `team` (M31): wk (default the average week; _sched_week()'s or _po_wk()'s) with its
        players' missed games covered at the team's rate instead of FILL (_cover()). A 3-tuple is one team's already
        and comes back as it is, so nothing counts the rate twice. -> (week, back share, from-return week)"""
        W, B, C, *M = self._avg if wk is None else wk
        a = self._cover(team) - FILL
        if not M or not a:
            return W, B, C
        if wk is None:
            if a not in self._by_team:
                self._by_team[a] = (W + a * M[0], B, C + a * M[1])
            return self._by_team[a]
        return W + a * M[0], B, C + a * M[1]

    def _rows(self, team=None):
        """rows for `team` (M31): each player's week at its cover rate (_arrs())."""
        if not (a := self._cover(team) - FILL):
            return self.rows
        if ("rows", a) not in self._by_team:
            self._by_team["rows", a] = dict(zip(self.week.index, self._arrs(team)[0][:len(self.week)]))
        return self._by_team["rows", a]

    def _sched_week(self, start, end):
        """One week of the season schedule as vec()'s arrays (M2), from each player's NBA games from start through end
        (self.sched): his line x games from his return (an ESPN date after today) x his rate, the rest half-covered at
        the waiver level, as `week` does over an average week; parked players' healthy weeks from their return, and the
        share of the week's games that is (_return()'s back); open spots the waiver level's week x days / 7. A player
        with no NBA team in the schedule keeps his average week x days / 7. A late week's rate is x LATE (_late_season(),
        A9d #9). Cached per week (copies share it: nothing here reads rosters). -> (week, back share, from-return week,
        and the two weeks' missed games at the waiver line for _arrs(), M31)"""
        if (hit := self._weeks.get((start, end))) is not None:
            return hit
        days = (date.fromisoformat(end) - date.fromisoformat(start)).days + 1
        rate, line = self.rate.reindex(self.p.index).fillna(1.0).to_numpy() * self._late_season(start), self.p[RAW].to_numpy(float)
        cal = {t: np.array(sorted(ds)) for t, ds in self.sched.items() if ds}
        n = lambda t, a, b: max(int(np.searchsorted(cal[t], b, "right") - np.searchsorted(cal[t], a)), 0) if t in cal else np.nan
        team = {t: n(t, start, end) for t in cal}
        g = np.array([team.get(self.nba.get(k), np.nan) for k in self.p.index], float)
        a = g.copy()
        for k, i in self.inj.items():  # from his return date only
            if (i.get("return") or "") > self.today and k in self._ix and self.nba.get(k) in cal:
                a[self._ix[k]] = n(self.nba[k], max(start, i["return"]), end)
        no, line = np.isnan(g), line * self._opp_week(start, end)
        played = (a * rate)[:, None]
        wk = played * line + (np.nan_to_num(g)[:, None] - played) * FILL * self._fill_line
        cr = a[:, None] * (rate[:, None] * line + (1 - rate[:, None]) * FILL * self._fill_line)
        bk = np.where(g > 0, a / np.where(g > 0, g, 1), 0.0)
        mw = (np.nan_to_num(g)[:, None] - played) * self._fill_line  # M31: the missed games _arrs() covers at a team's rate
        mc = a[:, None] * (1 - rate[:, None]) * self._fill_line
        wk[no], cr[no], bk[no] = self.week.to_numpy()[no] * days / 7, self.week_il.to_numpy()[no] * days / 7, self.back.to_numpy()[no]
        mw[no], mc[no] = self._avg[3][:-3][no] * days / 7, self._avg[4][:-3][no] * days / 7
        z = np.zeros((3, len(RAW)))
        self._weeks[start, end] = out = (np.vstack([wk, np.zeros(len(RAW)), self.level * days / 7, np.zeros(len(RAW))]),
                                         np.r_[bk, 0.0, 0.0, 0.0], np.vstack([cr, z]), np.vstack([mw, z]), np.vstack([mc, z]))
        return out

    def _late_season(self, start):
        """A9d #9: LATE for a week starting in the NBA season's last ones (its schedule's last game; teams rest and shut
        players down then), else 1. On the NBA's calendar, not the fantasy playoffs': the league can move those."""
        i = (date.fromisoformat(self._nba_end) - date.fromisoformat(start)).days // 7 if self._nba_end else -1
        return LATE[i] if 0 <= i < len(LATE) else 1.0

    @functools.cached_property
    def _nba_end(self):
        """The NBA regular season's last game day (self.sched), None without a schedule."""
        return max((ds[-1] for ds in self.sched.values() if ds), default=None)

    @functools.cached_property
    def _opp_f(self):
        """opp_factors() on the box scores so far ({} without opponents): _gm's and _opp_week()'s."""
        return opp_factors(self.logs) if self.opps else {}

    def _opp_week(self, start, end):
        """A9d #5 (Nov 25): each player's line multiplier in a later week (_sched_week()), per RAW stat: the mean of
        his NBA team's opponents' factors (opp_factors(), D1) over its games from start through end, 1 without any.
        `python backtest.py opponent` measured the full factor still fits 13+ weeks ahead (share 0.6-1.1 by stat) and
        from weeks 1-8 into the last 3. ponytail: the team's games, not just his from a return date"""
        f, one = self._opp_f, np.ones(len(RAW))
        by = {t: np.mean([f.get(o, one) for d, o in vs.items() if start <= d <= end] or [one], 0) for t, vs in self.opps.items()}
        return np.array([by.get(self.nba.get(k), one) for k in self.p.index])

    def _open(self, team, n):
        """n open active spots as _return() ids: another team's (holds a waiver-level week) or yours (nothing)."""
        return [len(self._ix) + (1 if team not in (None, self.me) else 2)] * max(n, 0)

    def _ids(self, keys):
        """Players' rows in _return()'s arrays (anyone unknown, or None: nobody)."""
        return np.array([self._ix.get(k, len(self._ix)) for k in keys], dtype=int)

    def _return(self, S, Q, n=None, wk=None, team=None):
        """What players parked in IL slots add, back from injury: each takes the spot of the weakest active player left
        (effective value) from his return (`back`), the best one first, while he beats him (else he's the one cut).
        S / Q: active and parked players (_ids), padded with nobody, any leading dims; n: at most that many parked.
        -> weekly totals per leading index. wk: a schedule week's arrays (vec()); team: whose cover rate (_arrs(),
        M31; yours with None). ponytail: punt-free values pick who goes, and the best one back pushes out the weakest,
        whoever returns first"""
        n, (ev, hv) = min(S.shape[-1], Q.shape[-1], n if n is not None else Q.shape[-1]), self._cutv(team)
        S = np.take_along_axis(S, np.argsort(ev[S], -1)[..., :n], -1)
        Q = np.take_along_axis(Q, np.argsort(-hv[Q], -1)[..., :n], -1)
        on = np.cumprod(hv[Q] > ev[S], -1).astype(bool)[..., None]
        W, B, C = self._arrs(team, wk)
        # Dec 15: of those who come in, the first one back takes the first spot (an open one, then the weakest player's)
        Q = np.take_along_axis(Q, np.argsort(np.where(on[..., 0], -B[Q], np.inf), -1, kind="stable"), -1)
        return (on * (C[Q] - B[Q][..., None] * W[S])).sum(-2)

    def _cutv(self, team=None):
        """(value now, healthy value) by _ix, _return()'s ranking of who's cut for a player back: `team`'s (yours with None)."""
        return self._cuts.get(self.me if team is None else team, (self._ev, self._hv))

    def _cut_values(self):
        """{team: _cutv()}: each player's week, and his healthy one from his return, at what one more of each stat is
        worth to that team in win % (the slope of its odds at its totals on the rosters as loaded; copies keep it, so
        a move never reorders the others). Dec 15 (Martin: Scoot for Coulibaly title 24.2%, the better Caruso 21.6%):
        the rule ranked on effective() (z-scores, every category alike) while the result is scored on category odds,
        so a pickup a shade above Ingram on z stayed and Ingram was cut. {} in a points league: _ev / _hv.
        ponytail: a slope, not every way to cut (_il_cut() tries them all, for you)"""
        if self.mode == "points" or len(self.rosters) < 2:
            return {}
        V, out, i = {t: self.vec(ks, team=t) for t, ks in self.rosters.items()}, {}, len(self._ix)
        for t, v in V.items():  # V: on the old rule, the totals the slopes are taken at
            h, O = np.maximum(0.01 * np.abs(v), 0.05), np.stack([x for u, x in V.items() if u != t])
            w = self._score(cat_probs(np.concatenate([v + np.diag(h), v - np.diag(h)])[:, None], O[None], self.cats)).mean(-1)
            g, (W, B, C) = (w[:len(v)] - w[len(v):]) / (2 * h), self._arrs(t)
            ev, hv = W @ g, np.where(B > 0, C @ g / np.where(B > 0, B, 1), -np.inf)
            ev[i:], hv[i:] = self._ev[i:], -np.inf  # nobody, then the two open spots
            out[t] = ev, hv
        return out

    @property
    def _parked(self):
        return set().union(*self.il.values())

    def week_vec(self, keys, start=None, until=None, by=None):
        """This week's expected totals: per-game line x games he starts the rest of this week (starts(), start /
        until / by as there), his expected starts: each game at his chance to play it (rate_week, or a game-day listing's
        rate: _plays()), a bench player filling in for a starter who sits (M19), the first games back from missing some
        short (B11, _ramp), each game against its NBA opponent (D1, _gm). Without a schedule it's the
        season-average week, vec()."""
        if not self.sched:
            return self.vec(keys)
        g = self.starts([k for k in keys if k in self._ix], start, until, by, plays=True, ramp=True, live=True)
        if not g:
            return np.zeros(len(RAW))
        W = np.array([np.broadcast_to(v, len(RAW)) for v in g.values()])  # starts per RAW stat (D1's factor in)
        return (W * self._pw[[self._ix[k] for k in g]]).sum(0)

    @functools.cached_property
    def _pw(self):  # p_week's RAW lines as an array, rows as _ix (week_vec() runs thousands of times a view); p_week
        return self.p_week.loc[list(self._ix), RAW].to_numpy(float)  # is fixed at load

    def _week_roster(self, team, punt=(), pairs=None):
        """This week's players (M21): the team's active ones plus each one parked in an IL slot with a game left this
        week from his return (game_days(): his return date; a game-day listing's chance through _plays(), M16; an ESPN
        date's, B11), who starts in place of the player his team cuts once he's likelier back than not (_back_day). He
        takes an open active spot first (it holds nothing this week), else another team's follows _return()'s rule (the
        best one back pushes out its weakest active player by effective() while he beats him; else he's the one cut and
        stays parked). The cut plays until the day before (one whose game today has tipped off, through today: M18);
        none this week if that's after it. Yours: _week_mine() (B17: activating him is your choice, by day, so he can
        stay parked). -> (keys, {cut: last day}); pairs (a dict, yours only): filled with {player back: who he's
        counted in for} (Q29: This week says the assumption). Your players' first days are _week_side()'s start
        ponytail: today's roster plans the cut; one returning days after another is cut in the same order; one back for
        a later game today than his locked cut's still plays it"""
        if team == self.me:
            w = self._week_mine(punt)
            if pairs is not None:
                pairs.update(w["pairs"])
            return list(w["keys"]), dict(w["until"])
        prev = lambda d: (date.fromisoformat(d) - timedelta(1)).isoformat()
        act, room = self._playing(self.rosters[team]), self._room(team)
        back = {k: g[0] for k in self.il[team] if self.back.get(k, 0) > 0 and (g := self.game_days(k, self.week_end))}
        keys, until = list(act), {}
        # the cut plays until the day before; one locked today can't go before tomorrow (M18: _move_day)
        day = lambda c, d: max(prev(d), prev(self._move_day([c])))
        (ev_, hv), pool = self._cutv(team), list(act)
        ev = lambda k: ev_[self._ix[k]]
        for i, q in enumerate(sorted(back, key=lambda k: -hv[self._ix[k]])):
            if i >= room:
                w = min(pool, key=ev)
                if hv[self._ix[q]] <= ev(w):
                    break
                pool.remove(w)
                if on := self._back_day(q):
                    until[w] = day(w, on)
            keys.append(q)
        return keys, until

    def _week_mine(self, punt=()):
        """Your players this week (cached by punt): {keys, start: {player back: the day he comes in}, until: {cut: last
        day}, pairs: {player back: who he's counted in for}, held: [what was weighed for each one back, see below],
        by: {day, player} the last day an add goes through (one left parked), or None; blocks: [{player, from, to,
        parked}] the days no add goes through, block: those days as a set (B20)}.
        Q30 (Martin, Nov 16: "am i not supposed to be picking the simulation be based on that?"): a healthy player
        stuck in an IL slot means a drop, and This week counts Who to drop's overall pick as gone from the day of the
        swap (_swap(), as drops() scores that row), so the panel and This week agree. Use this / Done on Yahoo (a saved move)
        changes the roster itself, so that only runs until you pick.
        B17 (Martin, Nov 16: "he might not even come back?? its not confirmed and also i can leave brandon ingram in
        the IR slot even when hes back"): a parked player due back this week isn't activated by rule (M21 swapped him
        in on _back_day() and cut someone the day before). Each of his game days from _back_day() on (the first he's
        likelier back for than not; none this week: he stays parked) is an option (he plays from that day at his
        chance, _plays(), no game before it; il_plan()'s cut with the fewest games left from then, then the weakest
        by effective(punt), plays until the day before), and so is leaving him parked through the week (nobody cut);
        the best on _wscore against the snapshot's opponent is taken, the earliest day on a tie. Nov 16 snapshot: Ingram
        (O, back Nov 19, games Nov 19 and 21) for Washington (games Nov 18, 21, 22) read 53.9%; parked, 57.8%. With no
        opponent or schedule there's nothing to score: M21's rule. Another team keeps M21's too (_week_roster).
        Left parked, his Yahoo tag is gone by the morning after he first plays (TAGS, docs/MODEL.md 5: every return
        in the Oct 26-Nov 16 snapshots, some by that game's own morning), and from then no add goes through until he's moved
        (_stuck()'s rule), so the plan's adds stop the day before _back_day(), today at the earliest (`by`, _tag_off();
        _timed, _reserve). B20: the same
        holds while he waits to be activated on a later day: no add from _back_day() until the day he comes in
        (`block`: Nov 23, Boozer likelier back than not Friday and counted in Sunday blocks Friday and Saturday's adds).
        ponytail: the choice is made before any add (a late add given up by leaving him parked isn't weighed); a day is
        picked ahead, though you'd only activate him once he's really back, so activating reads a little low; two back
        the same week are decided in turn, the earlier first"""
        if (key := ("week", tuple(punt))) in self._dropc:
            return self._dropc[key]
        prev, me = lambda d: (date.fromisoformat(d) - timedelta(1)).isoformat(), self.me
        if pk := self._drop_pick(punt):
            # the pick stays in the list until the day before the swap (_swap(): Dec 30), so a stream can't count dropping
            # him as free; with no schedule there are no days: he's left out
            lg, cuts, stuck = pk
            w, cuts = lg._week_mine(punt), [c for c in cuts if c not in self.il[me]]  # one picked in his IL slot never played
            out = {**w, "pairs": {**w["pairs"], **dict(zip(stuck, cuts))}}
            if self.sched:
                opp = self._opponent()
                keys, start, until, days = lg._swap(stuck, cuts, punt, self._their_week(opp, punt)[2] if opp else None)
                # healthy in his IL slot until the swap, he blocks every add from today (B20)
                blocks = w["blocks"] + [{"player": q, "from": self.today, "to": min(prev(d), self.week_end), "parked": d > self.week_end}
                                        for q, (c, d) in days.items() if d > self.today]
                stay = {q: c for q, (c, d) in days.items() if d > self.week_end}  # parked all week, nobody cut, as B17's
                keys, start = [k for k in keys if k not in stay], {k: d for k, d in start.items() if k not in stay}
                until = {k: d for k, d in until.items() if k not in stay.values()}
                out.update(keys=keys, start=start, until=until, pairs={**w["pairs"], **{q: c for q, (c, d) in days.items()}}, blocks=blocks,
                           swaps={q: d for q, (c, d) in days.items()},
                           block=frozenset(x for b in blocks for x in span(b["from"], b["to"])))
            self._dropc[key] = out
            return out
        act, room = self._playing(self.rosters[me]), self._room(me)
        back = {k: g for k in self.il[me] if self.back.get(k, 0) > 0 and (g := self.game_days(k, self.week_end))}
        keys, start, until, pairs, held, by, blocks = list(act), {}, {}, {}, [], None, []
        for a, (d, c) in self._claims.items():  # Q35: a pending claim plays from the day it clears, its drop until then
            if a not in self.rosters[me]:  # _claimed()'s copy only: on Yahoo's roster the claim isn't in yet
                continue
            start[a] = c
            if d and self.sched and d in self._ix:
                keys.append(d)
                until[d] = prev(c)
        # the cut plays until the day before; one locked today can't go before tomorrow (M18: _move_day)
        day = lambda c, d: max(prev(d), prev(self._move_day([c])))
        cut, ev = (self._il_cut(punt) or ((), ()))[1], self.effective(punt)
        cuts = [k for k in act if k in cut]
        opp = self._opponent() if self.sched and self.mode != "points" else None
        odds = self._their_week(opp, punt)[2] if opp else None
        # Jan 2: two back the same day, the better one takes the open spot (a set's order changed with every restart: Dec 31
        # read 83.8 or 84.8%)
        for i, q in enumerate(sorted((k for k in back if k not in cut), key=lambda k: (back[k][0], -ev[k], k))):
            if i < room or not cuts:  # an open spot is his: nobody's cut
                keys.append(q)
            elif odds is None:  # M21: in on _back_day() for the plan's cut with the fewest games left, then the weakest
                keys.append(q)
                if on := self._back_day(q):
                    c = min(cuts, key=lambda k: (len(self.game_days(k, self.week_end, on)), ev[k]))
                    cuts.remove(c)
                    until[c], pairs[q] = day(c, on), c
            elif on := self._back_day(q):  # not likelier back than not this week: he stays parked, nobody's cut
                best = None
                for d in (x for x in back[q] if x >= on):
                    c = min([c for c in cuts if start.get(c, "") < d] or cuts, key=lambda k: (len(self.game_days(k, self.week_end, d)), ev[k]))
                    p = odds(self.week_vec(keys + [q], {**start, q: d}, {**until, c: day(c, d)}))
                    if best is None or float(self._wscore(p)) > best[0] + 1e-9:
                        best = (float(self._wscore(p)), d, c, p)
                p = odds(self.week_vec(keys, start, until))
                stay = float(self._wscore(p)) > best[0] + 1e-9
                win = lambda x: round(100 * float(match_prob(x, self.cats, WEEK_LOAD)), 1)
                _, d, c, pb = best
                held.append({"player": q, "parked": stay, "day": d, "cut": c, "back": self.inj.get(q, {}).get("return"),
                             "win": [win(p), win(pb)] if stay else [win(pb), win(p)],  # as counted, then the other way
                             "games": [len(self.game_days(c, self.week_end, d)), len(self.game_days(q, self.week_end, d))],
                             "plays": [round(100 * float(self._plays(q, x))) for x in back[q] if x >= d]})
                off = self._tag_off(q)  # A9d #10: never today, he's O now
                if stay:  # his tag is expected gone once he's likelier back than not: adds only before that day
                    if by is None or prev(off) < by["day"]:
                        by = {"day": prev(off), "player": q}
                else:
                    keys.append(q)
                    cuts.remove(c)
                    start[q], until[c], pairs[q] = d, day(c, d), c
                # B20: healthy in his IL slot from `off` (tag gone) until he's activated, he blocks every add then too
                if (to := self.week_end if stay else prev(d)) >= off:
                    blocks.append({"player": q, "from": off, "to": to, "parked": stay})
        self._dropc[key] = out = {"keys": keys, "start": start, "until": until, "pairs": pairs, "held": held, "by": by,
                                  "blocks": blocks, "block": frozenset(x for b in blocks for x in span(b["from"], b["to"]))}
        return out

    def _going(self, punt=()):
        """Yours no stream can drop, as they're going anyway: one counted out for a player stuck in an IL slot (Dec 28), or
        the drop of a claim clearing after this week (Jan 2: Yahoo refuses the claim once he's gone)."""
        return set((self._drop_pick(punt) or ((), ()))[1]) | {d for d, c in self._claims.values() if d and c > self.week_end}

    def _over(self, stuck):
        """Whether activating these players stuck in IL slots takes a drop: no open spot left for them, nor one an out
        player frees by parking (Nov 30, Kuzma: roster_check's count)."""
        return len(self._playing(self.rosters[self.me])) + len(stuck) - len(self._parkable(len(stuck))) > self.roster_n

    def _swap(self, ins, cuts, punt=(), odds=None):
        """Dec 30 (Martin: "damian lillard literally dosent play until saturday ... i can literally let obi toppin play his
        game tomorrow first"): the day to drop each of `cuts` and activate one of `ins` (healthy, stuck in an IL slot) for
        him. Every day left is scored on _wscore, through the day after the week (he stays put this week); the best is
        taken, a later one only for 0.05 points more, since he blocks adds until then. It was always today. Runs on the league after the
        swap (cuts gone, ins active). An open spot goes to whoever plays first. No odds: today.
        -> (keys, start, until, {in: (cut, day)}) for week_vec()
        ponytail: a late add given up by waiting isn't weighed here; the deep search tries every day (_bases)"""
        keys, start, until = self._week_side(self.me, punt)
        keys, start, days = [*keys, *(c for c in cuts if c not in keys)], dict(start), {}
        until = {**until, **{c: shift(self._move_day([c]), -1) for c in cuts}}
        late = sorted(ins, key=lambda q: (self.game_days(q, self.week_end) or ["9"])[0], reverse=True)
        for q, c in zip(late, cuts):
            first, best = self._move_day([c]), None
            for d in span(first, shift(self.week_end)) if odds else [first]:
                st, un = {**start, q: d}, {**until, c: shift(d, -1)}
                v = float(self._wscore(odds(self.week_vec(keys, st, un)))) if odds else 0
                if best is None or v > best[0] + 5e-4:
                    best = (v, d, st, un)
            _, d, start, until = best
            days[q] = (c, d)
        return keys, start, until, days

    def _drop_pick(self, punt=()):
        """(the league with Who to drop's overall pick gone and the players stuck in IL slots activated, the
        picks, the players activated; the day: _swap()) while a player stuck in an IL slot means a drop (Q30); else None. drops() is the
        one place a pick is made (cached by punt, against the snapshot's opponent, as the panel shows it).
        Dec 15: as many picks as drops are needed, each on the league after the one before (two back the same day left
        14 active), and a pick can be a stuck player himself (he's gone, nobody's activated for him: it returned None,
        so _leaning() activated him as a 14th active player: Nov 14, title 30.2 -> 43.5% before any move)."""
        key = ("pick", tuple(punt))
        if key not in self._dropc:
            self._dropc[key] = None  # drops() scores copies with nobody stuck; this guards a loop all the same
            me, lg, cuts, stuck = self.me, self, [], self._stuck() if self.mode != "points" else []
            while stuck and lg._over(stuck) and (
                    name := lg.drops(punt)["picks"].get("overall")):
                k = self.find(name)
                cuts, stuck = cuts + [k], [x for x in stuck if x != k]
                lg = lg._copy({me: [x for x in lg.rosters[me] if x != k]}, [*lg.fa, k], {me: lg.il[me] - {k}})
            if cuts:
                lg = lg._copy({}, lg.fa, {me: lg.il[me] - set(stuck)})
                if park := lg._parkable():  # Jan 1: _over() counts out players parked in the slots these free (Edgecombe)
                    lg = lg._copy({}, lg.fa, {me: lg.il[me] | set(park)})
                    lg.parks = (*self.parks, *park)
                self._dropc[key] = lg, cuts, stuck
        return self._dropc[key]

    def _week_side(self, team, punt=()):
        """A team's rest of this week as week_vec()'s (keys, start, until): _week_roster()'s, plus (M20) another team's
        open active spots streamed from tomorrow, while it has adds left (adds()), each by the waiver level's free agent
        (level_keys) with the most games in it, until a player back from its IL slots takes the spot (the day before
        his first game, M21). Yours stays empty, as season-long (vec()): Waivers says to fill it.
        ponytail: the stream plays his own line, not the level's average; a free agent you'd stream can be theirs too"""
        keys, until = self._week_roster(team, punt)
        room, cap = self._room(team), self.adds(team)
        n = min(room, cap["left"] if cap else room)
        if team == self.me:  # B17: one back from an IL slot plays from the day you activate him (_week_mine)
            return keys, dict(self._week_mine(punt)["start"]), until
        if not self.sched or n <= 0 or self._stuck(team) or not self.streams:  # Nov 24: one not IL-eligible in its IL slot blocks its adds
            return keys, {}, until
        day = lambda d, k: (date.fromisoformat(d) + timedelta(k)).isoformat()
        tom, until = day(self.today, 1), dict(until)
        # the first room() players back from IL slots took the open spots (_week_roster): each holds one until then
        rets = keys[len(self._playing(self.rosters[team])):][:room]
        ends = [day(on, -1) if (on := self._back_day(q)) else self.week_end for q in rets] + [self.week_end] * (room - len(rets))
        free, start = [k for k in self.level_keys if k in set(self.fa) and k in self._ix], {}
        for e in sorted(ends, reverse=True)[:n]:
            g = {k: len(self.game_days(k, e, tom)) for k in free if k not in start}
            if g and (a := max(g, key=lambda k: (g[k], self._value.get(k, 0)))) and g[a]:
                keys, start[a] = keys + [a], tom
                if e < self.week_end:
                    until[a] = e
        return keys, start, until

    def _habit(self, team):
        """Another team's lineup habit (Y5, habits()): the share of its best lineups' starts it really banks, against
        the league's. Yours is 1: This week plans your lineup."""
        return 1.0 if team == self.me else self.habit.get(team, {}).get("f", 1.0)

    def _rest(self, team, punt=()):
        """A team's expected rest of this week: week_vec() on _week_side(), times its lineup habit (_habit, Y5)."""
        return self.week_vec(*self._week_side(team, punt)) * self._habit(team)

    @staticmethod
    def _handoff(until, ends, drops, a, s):
        """starts()'s until once a is added on day s for drops: each drop plays until the day before, and one his team
        cuts anyway for a player back from its IL slots (ends: {cut: last day}, _week_roster) hands a that last day,
        since a is the one cut then (M21)."""
        day = (date.fromisoformat(s) - timedelta(1)).isoformat()
        un = {**until, **{d: min(day, ends.get(d, day)) for d in drops}}
        un.update({a: ends[d] for d in drops if d in ends})
        return un

    @functools.cached_property
    def _value(self):
        return self.value()

    @functools.cached_property
    def vecs(self):
        return {t: self.vec(ks, team=t) for t, ks in self.rosters.items()}

    @functools.cached_property
    def rows(self):
        """Weekly vector per player, as a dict of arrays for fast summing in loops."""
        return dict(zip(self.week.index, self.week.to_numpy()))

    def _contrib(self, team, keys, punt=()):
        """Each player's worth to `team` in win %, for ranking drops: what its current roster loses without his line,
        for its own players and anyone else alike. (Gains with an outsider, losses without an own player, sat on opposite
        sides of the odds curve: a team behind kept a worse incoming scrub over its own better player.)
        ponytail: measured on the current roster, not the post-trade one; exact would mean a pass per combo."""
        keys, base = list(keys), self.vecs[team]
        if not keys:
            return {}
        R = self._rows(team)  # his week at this team's cover rate (M31)
        V = np.stack([base - R[k] for k in keys])
        _, O = self._others(team)
        w = self._score(self._concede(cat_probs(V[:, None], O[None], self.cats), punt)).mean(-1)
        w0 = self.outlook(team, punt=punt)["win"]
        return {k: float(w0 - x) for k, x in zip(keys, w)}

    def _surplus(self, keys, punt=()):
        """B21 (Martin, Nov 24: "are they even sure dropping smo to stream is worth like some people js not worth"):
        what dropping each of `keys` (yours) costs the rest of the season, in This week's units (win-% points of one
        week): his worth over the best healthy free agent you could hold in his place (season win %, as _contrib but
        with that replacement in his spot: the best of the 20 best free agents by effective()), times the matchup
        weeks left after this one, playoffs included. Never below 0: one no better than what's on waivers costs nothing
        to stream. Nov 24: Coulibaly 0, Ingram ~10 (-0.6 a week).
        ponytail: on today's roster, IL returns as vec() has them; the 20 best by effective() stand in for every free agent"""
        keys, me = list(keys), self.me
        n = sum(1 for w in self.snap.get("schedule", ()) if w["start"] > self.week_end)
        ev, gone = self.effective(punt), self._dropped()
        fas = sorted((k for k in self.fa if k in self.rows and k not in gone
                      and self.meta.get(k, {}).get("status", "") not in OUT), key=lambda k: -float(ev.get(k, -99)))[:20]
        if not keys or not n or not fas:
            return {k: 0.0 for k in keys}
        base, R = self.vecs[me], self._rows(me)
        V = np.stack([base - R[d] + R[r] for d in keys for r in fas])
        _, O = self._others(me)
        w = self._score(self._concede(cat_probs(V[:, None], O[None], self.cats), punt)).mean(-1).reshape(len(keys), len(fas)).max(1)
        w0 = self.outlook(me, punt=punt)["win"]
        return {d: max(0.0, float(w0 - x)) * 100 * n for d, x in zip(keys, w)}

    both = False  # with_next(): This week's streams and plan count next week too

    def with_next(self):
        """This league with next week counted in This week's streams and add plan (Martin, Dec 31: "is that the best for
        this week adn next week? i wana win next week cause its a lot harder"): _next_week() scores who you're left with."""
        lg = copy.copy(self)
        lg.both = True
        return lg

    def _next_week(self):
        """Next week vs your real opponent on the NBA calendar, as weeks_ahead() scores it (_capped()): {week, start, end,
        opponent, odds(out, inn): your category odds with these of yours gone and these added, worth(out, inn): that in
        This week's units x 100 (a category won next week counts as much as one won this week, a lean or a goal is for
        this week only)}. None without with_next(), a schedule or an opponent then (the season's last week).
        shortcut: next week's own adds aren't planned, so a player held into it is worth a little less than this says
        once you'd stream his spot anyway; plan both weeks' adds together if that ever flips a pick"""
        w = next((w for w in self.snap.get("schedule") or () if w["start"] > self.week_end), None) if self.both and self.sched else None
        opp = next((t for pr in (w or {}).get("matchups") or () if self.me in pr for t in pr if t != self.me), None)
        if opp not in self.rosters:
            return None
        them, got = self._capped(self.rosters[opp], opp, w["start"], w["end"])[0], {}

        def odds(out=(), inn=()):
            keys = [k for k in self.rosters[self.me] if k not in out]
            keys += [k for k in inn if k not in keys]
            if (key := frozenset(keys)) not in got:
                got[key] = cat_probs(self._capped(keys, self.me, w["start"], w["end"])[0], them, self.cats)
            return got[key]

        def worth(out=(), inn=()):
            p = odds(out, inn)
            return 100 * float(match_prob(p, self.cats, WEEK_LOAD) if self.scoring == "one_win" else
                               p.sum() / (len(self.cats) if self.lean is None else self.lean.sum()))
        return {"week": w.get("week"), "start": w["start"], "end": w["end"], "opponent": opp, "odds": odds, "worth": worth}

    def _charges(self, cost, fas, punt=(), picked=False, nx=None):
        """Who a stream may drop, and what each move costs past this week: (drops, season, hold). cost: _contrib() of who
        could go. season = _surplus() (B21), nothing when you picked them (picked: all of them may go). hold (nx,
        _next_week()): what each drop and each free agent is worth to next week, in the same units: a move costs its
        drop's and gives back its add's, so a chain of streams only pays for who you end up with. The drops are the 3
        that cost least on both (then the cheapest to lose). A free agent's is on the roster without the cheapest drop."""
        season = {k: 0.0 for k in cost} if picked else self._surplus(list(cost), punt)
        now = nx["worth"]() if nx else 0.0
        hold = {k: now - nx["worth"]([k]) for k in cost} if nx else {}
        drops = sorted(cost, key=lambda k: (round(season[k] + hold.get(k, 0), 1), cost[k]))[:len(cost) if picked else 3]
        hold = {k: hold[k] for k in drops if k in hold}
        if nx and drops:
            left = nx["worth"](drops[:1])
            hold.update({a: nx["worth"](drops[:1], [a]) - left for a in fas})
        return drops, {k: season[k] for k in drops if season[k] > 0}, hold

    def _credit(self, pen, a):
        """What adding a gives back past this week (pen: _charges()'s): one of yours claimed back only if no team gets
        him first (S5)."""
        return pen.get(a, 0) * (1 - self._back_risk(a) if a in self.rosters[self.me] else 1)

    def _score(self, p):
        """What a week is worth in the standings, from category odds p (..., cats): the expected share of categories
        won (categories: each one counts as a win), or the chance to win the matchup (one win). An average week of
        the season: categories independent (M9's shared factor measured no better there)."""
        return match_prob(p) if self.scoring == "one_win" else p.mean(-1)

    def _wscore(self, p):
        """_score() for this week on its real schedule (streams, the add plan, Start / sit, Try a move's week): in One
        Win, the chance to win the matchup with the categories moving together (M9, WEEK_LOAD); in categories the same
        share of categories won."""
        if self.scoring == "one_win":
            return match_prob(p, self.cats, WEEK_LOAD)
        return p.mean(-1) if self.lean is None else (p * self.lean).sum(-1) / self.lean.sum()

    TIMED = 20  # This week: the plan's pool, the best free agents by their timed gains (every healthy one is timed).
                # Nov 23: 10 → 20 (27 snapshots: never lower, up on 3, Nov 23's plan 69.6 → 70.7; 40 the same as 20)
    lean = None  # Q34: This week's category weights, by self.cats (_leaning() makes the copy carrying them)

    def _leaning(self, weights=None, keep=None):
        """Q34 (Martin, Nov 17: "i should be able to pick if i think i have a chance"): the league This week runs on
        when you lean on categories or keep players: self if nothing changes, else a copy whose _wscore() counts each
        category `weights` times ({category: 0 to 5}, the rest 1: 2 = double, 0 = not at all) and whose _il_cut() never
        cuts `keep` (B19). Everything This week picks follows the copy: Start / sit, the day a player back from an IL
        slot comes in, open-spot fills, streams and the plan. The odds, score and chance to win it reports stay real
        (every category is still one win on Yahoo), so a lean shows what it costs. weights None: as they are.
        KeyError for a category the league doesn't score or a weight outside 0 to 5; all zero is no lean.
        Nov 20: the copy also has your players who are out in active spots moved to free IL slots (_parkable(),
        `parks`), so the spot each frees takes an add with no drop (B18's _fills) and he's B17's choice when he's back."""
        lean = self.lean
        if weights is not None:
            try:
                w = {punts([c])[0]: float(x) for c, x in dict(weights).items()}
                bad = [f"{c}={x:g}" for c, x in w.items() if c not in self.cats or not 0 <= x <= 5]
            except (KeyError, ValueError, IndexError):
                bad = [f"{c}={x}" for c, x in dict(weights).items()]
            if bad:
                raise KeyError(f"Weights are 0 to 5 on {', '.join(self.cats)}, like PTS=2: not {', '.join(bad)}")
            lean = np.array([w.get(c, 1.0) for c in self.cats])
            lean = None if (lean == 1).all() or not lean.any() else lean
        kept = self.kept if keep is None else frozenset(keep)
        # Nov 20: out in an active spot, an IL slot free. Nov 30: with nobody to drop (_drop_pick), a healthy player stuck
        # in an IL slot is activated today and the out players park in his slot too, as roster_check() says
        stuck = self._stuck() if self.mode != "points" and not self._drop_pick() else []
        park = self._parkable(len(stuck)) if self.mode != "points" else []
        # Dec 14 (AI GM note): stuck with nothing to park still activates him; it returned self, so This week offered his
        # open spot a no-drop add on top of him (LaMelo, Hield and Coulibaly active together: 14 for 13 spots)
        if not park and not stuck and kept == self.kept and (lean is None) == (self.lean is None) and (lean is None or np.array_equal(lean, self.lean)):
            return self
        lg = self._copy({}, self.fa, (park or stuck) and {self.me: self.il[self.me] - set(stuck) | set(park)})
        lg.kept, lg.lean, lg.parks = kept, lean, (*self.parks, *park)
        return lg

    parks = ()  # Nov 20: your players out in active spots that _leaning() counts moved to free IL slots

    def _concede(self, p, punt):
        """Punted categories count as losses for you: that's what committing to a punt means."""
        idx = [self.cats.index(c) for c in punt if c in self.cats]
        if idx:
            p = p.copy()
            p[..., idx] = 0.0
        return p

    def _others(self, *skip):
        names = [t for t in self.rosters if t not in skip]
        return names, (np.stack([self.vecs[t] for t in names]) if names else np.zeros((0, len(RAW))))

    def outlook(self, team, override=None, punt=()):
        """A team's win % (_score) vs every other team and on average, and per-category odds (averaged)."""
        override = override or {}
        v = override.get(team, self.vecs[team])
        opp = [t for t in self.rosters if t != team]
        O = np.stack([override.get(t, self.vecs[t]) for t in opp])
        p = self._concede(cat_probs(v[None], O, self.cats), punt)
        m = self._score(p)
        return {"win": float(m.mean()), "odds": dict(zip(self.cats, p.mean(0).tolist())),
                "vs": dict(zip(opp, m.tolist())), "cats_won": dict(zip(opp, p.sum(-1).tolist())),
                "vs_cats": {t: dict(zip(self.cats, r)) for t, r in zip(opp, p.tolist())}}

    @functools.cached_property
    def outlooks(self):
        return {t: self.outlook(t) for t in self.rosters}

    def standings(self, override=None, gain=0.0):
        """Projected finish: every team's average weekly win % vs the rest of the league. gain: win-% points added to
        your own row (trade()'s best IL cut, B13), so its rank and rival flags read what its headline does."""
        wins = ({t: o["win"] for t, o in self.outlooks.items()} if not override
                else {t: self.outlook(t, override)["win"] for t in self.rosters})
        if gain:
            wins[self.me] += gain / 100
        order = sorted(wins, key=lambda t: -wins[t])
        return {t: {"win": round(wins[t], 3), "rank": i + 1} for i, t in enumerate(order)}

    @functools.cached_property
    def playoffs(self):
        """season() at its seed: the odds every view shows (None without a schedule or outside a categories league)."""
        return self._po_run and self._po_run[0]

    @functools.cached_property
    def _po_run(self):  # (playoffs, its bracket: teams, each playoff week's team totals, odds and who meets whom)
        return self.season(meet=True)

    def season(self, seed=0, sims=SIMS, meet=False):
        """Each team's odds to make the playoffs and win the title (season_sim()), from its record so far (the
        snapshot's category W-L-T) and the season schedule's weeks left. The live week counts its totals so far plus
        the rest of it (week_vec on _week_side(), as This week does); each later week is that week on the real NBA
        schedule (M2, _sched_week(): each player's games in it, none before his ESPN return date, missed games half
        filled; weeks 7 and 17 run 14 days), or without a schedule an average week (vecs) scaled by its days. Real
        odds: nobody concedes a punt. {seats, weeks_left, teams: {team: w, l, t, proj (expected final W-L), playoffs,
        title}}, or None without a schedule or outside a categories league. seed / sims: season_sim()'s (M30 measured
        the seed noise with them). meet: (that, {teams, weeks: each playoff week's team totals (n, RAW), bracket: its
        (p, tie), meet: season_sim()'s chance each pair meets in each round}) for the Playoffs view and the title finder.
        ponytail: a stale snapshot's week plays as a fresh one. One Win records count matchups, not categories: None
        there until a One Win league needs it."""
        weeks = [w for w in self.snap.get("schedule", ()) if w.get("matchups")]
        if self.mode == "points" or self.scoring == "one_win" or not weeks:
            return None
        teams, n = list(self.rosters), len(self.cats)
        ix, rec = {t: i for i, t in enumerate(teams)}, self.snap.get("records", {})
        r = lambda t, k: rec.get(t, {}).get(k, 0)
        done = round(max(r(t, "w") + r(t, "l") + r(t, "t") for t in teams) / n)
        days = lambda w: ((date.fromisoformat(w["end"]) - date.fromisoformat(w["start"])).days + 1) / 7
        V = np.stack([self.vecs[t] for t in teams])
        # each later week from the real NBA schedule (M2): players' games that week, from their return dates; without
        # a schedule, the average week x its days
        week_v = lambda w: (np.stack([self.vec(self.rosters[t], team=t, wk=self._sched_week(w["start"], w["end"]))
                                      for t in teams]) if self.sched else days(w) * V)
        live = self._so_far()
        left = []
        for w in weeks[done:]:
            pr = [(ix[a], ix[b]) for a, b in w["matchups"] if a in ix and b in ix]
            I, J = np.array(pr, int).reshape(-1, 2).T
            if not self.rolled and w["start"] == self.matchup.get("week_start") and all(t in live for t in teams):
                so_far = np.array([[float(live[t].get(c, 0)) for c in RAW] for t in teams])
                rest = np.stack([self._rest(t) for t in teams])
                left.append((I, J, *cat_probs(rest[I], rest[J], self.cats, so_far[I], so_far[J], ties=True)))
            else:
                Vw = week_v(w)
                left.append((I, J, *cat_probs(Vw[I], Vw[J], self.cats, ties=True)))
        post = [w for w in self.snap["schedule"] if not w.get("matchups") and w["start"] > weeks[-1]["end"]]
        PV = [week_v(w) for w in post] or [V]
        bracket = [cat_probs(Vw[:, None], Vw[None], self.cats, ties=True) for Vw in PV]
        seats = min(self.snap["settings"].get("playoff_teams", 6), len(teams))  # 6: Yahoo's default for 12 teams
        made, champ, final, *met = season_sim([r(t, "w") + r(t, "t") / 2 for t in teams], left, bracket, seats, sims,
                                               seed, meet=meet)
        out = {"seats": seats, "weeks_left": len(left),
               "teams": {t: {"w": r(t, "w"), "l": r(t, "l"), "t": r(t, "t"),
                             "proj": [round(float(final[i]), 1), round(n * len(weeks) - float(final[i]), 1)],
                             "playoffs": round(float(made[i]), 3), "title": round(float(champ[i]), 3)}
                         for t, i in ix.items()}}
        return (out, {"teams": teams, "weeks": PV, "bracket": bracket, "meet": met[0],
                      "spans": [(w["start"], w["end"]) for w in post]}) if meet else out

    def _po_wk(self, r):
        """Playoff round r's week as vec()'s arrays (wk=), the ones season() plays it on: its real NBA week
        (_sched_week()), its days x the average week without an NBA schedule, the average week when the season
        schedule names no playoff weeks."""
        spans = self._po_run[1]["spans"]
        if not spans:
            return self._avg
        s, e = spans[min(r, len(spans) - 1)]
        if self.sched:
            return self._sched_week(s, e)
        d = ((date.fromisoformat(e) - date.fromisoformat(s)).days + 1) / 7
        return tuple(x if i == 1 else x * d for i, x in enumerate(self._avg))

    @functools.cached_property
    def _po_q(self):
        """M30: who you'd meet in each playoff round: your chance to play each team there given you play that round
        (season_sim()'s meet), every other team alike in a round you never reach. -> (rounds, n), rows summing to 1"""
        b = self._po_run[1]
        i, n = b["teams"].index(self.me), len(b["teams"])
        m = b["meet"][:, i]
        tot = m.sum(1, keepdims=True)
        return np.where(tot > 0, m / np.where(tot > 0, tot, 1), np.where(np.arange(n) == i, 0.0, 1 / max(n - 1, 1)))

    def _po_score(self, mine, other=None, theirs=None):
        """M30's playoff-week score: your chance to win every playoff round against the teams you'd meet in it
        (_po_q), a product over the rounds of each one's expected matchup odds (that week's totals, the categories
        independent as season_sim() plays them, since it stands in for the title odds; WEEK_LOAD found the same best
        deals on the Nov 7 and Nov 24 leagues). The title finder ranks deals on it and trade() reports it.
        mine: (..., rounds, RAW) your totals in each round's week (_po_wk); other / theirs: a trade partner and his
        totals after the deal, in place of his row. -> (...)"""
        b, q = self._po_run[1], self._po_q
        j = b["teams"].index(other) if other else None
        out = 1.0
        for r in range(len(q)):
            m = match_prob(cat_probs(mine[..., r, None, :], b["weeks"][min(r, len(b["weeks"]) - 1)], self.cats))
            if j is not None:
                m[..., j] = match_prob(cat_probs(mine[..., r, :], theirs[..., r, :], self.cats))
            out = out * (m * q[r]).sum(-1)
        return out

    def playoff_view(self):
        """M30, League's Playoffs period: your roster in each playoff round's week (its real NBA games, from each
        player's return) against the teams you'd likely meet there, by season_sim()'s draws (`meet`: your chance to
        play each one, given you play that round), and where you're thin. Real odds: the playoffs score every category,
        so a punt concedes nothing here. Each opponent's `win` is that week's matchup odds as weeks_ahead() counts them
        (match_prob at WEEK_LOAD, no seed tiebreak), `score` the categories you'd expect to take; a round's `cats` are
        your odds in each against the likely opponents (weighted by meet), `thin` the ones under 50%, weakest first.
        {seats, playoffs, title, rounds: [{round, week, start, end, reach, games, opponents, cats, thin}]}; None
        without playoff odds."""
        if not self.playoffs:
            return None
        b, q, me = self._po_run[1], self._po_q, self.me
        i, pct1 = b["teams"].index(me), lambda x: round(100 * float(x), 1)
        spans, nums = b["spans"], [w for w, _, _ in self.playoff_weeks()]
        act = self._playing(self.rosters[me])
        rounds = []
        for r in range(len(q)):
            p = b["bracket"][min(r, len(b["bracket"]) - 1)][0][i]  # (n, cats): your odds against each team that week
            opp = [{"team": t, "meet": pct1(q[r, j]), "win": pct1(match_prob(p[j], self.cats, WEEK_LOAD)),
                    "score": round(float(p[j].sum()), 1), "cats": {c: pct1(x) for c, x in zip(self.cats, p[j])}}
                   for j, t in enumerate(b["teams"]) if j != i and q[r, j] >= 0.005]
            opp.sort(key=lambda x: -x["meet"])
            avg = (q[r][:, None] * p).sum(0)
            s_, e_ = spans[min(r, len(spans) - 1)] if spans else (None, None)
            rounds.append({"round": r + 1, "week": nums[r] if r < len(nums) else None, "start": s_, "end": e_,
                           "reach": pct1(b["meet"][r, i].sum()),
                           "games": sum(len(self.game_days(k, e_, s_)) for k in act) if s_ and self.sched else None,
                           "opponents": opp, "cats": {c: pct1(x) for c, x in zip(self.cats, avg)},
                           "thin": [c for c in sorted(self.cats, key=lambda c: avg[self.cats.index(c)]) if avg[self.cats.index(c)] < 0.5]})
        po = self.playoffs["teams"][me]
        return {"seats": self.playoffs["seats"], "playoffs": pct1(po["playoffs"]), "title": pct1(po["title"]), "rounds": rounds}

    def _po_vec(self, keys, il=None, team=None):
        """A roster's totals in each playoff round's week (vec() on _po_wk()): _po_score()'s input. -> (rounds, RAW)"""
        return np.array([self.vec(keys, il, team, wk=self._po_wk(r)) for r in range(len(self._po_q))]).reshape(-1, len(RAW))

    @functools.cached_property
    def _po_spans(self):
        """The fantasy playoff weeks as (start, end), cached (playoff_weeks())."""
        return [(s, e) for _, s, e in self.playoff_weeks()]

    def playoff_games(self, k):
        """M30: his NBA games in each fantasy playoff week, from his return date (game_days(), as season() counts them)."""
        return [len(self.game_days(k, e, s)) for s, e in self._po_spans]

    def po_games(self, keys):
        """A roster's NBA games in the playoff weeks (trade()'s playoff_games): the roster_n best by value who play
        then. By March everyone parked is back, so a free agent added for an IL slot a trade opens is cut again (Nov 25,
        Martin: LaMelo + Lillard for Curry + Anunoby read 166 -> 179, 11 of it Walter's, picked up for Curry's spot)."""
        v = self.value()
        ks = sorted((k for k in keys if sum(self.playoff_games(k))), key=lambda k: -v.get(k, -99))[:self.roster_n]
        return sum(sum(self.playoff_games(k)) for k in ks)

    def weeks_ahead(self, week=1, n=1, add=None, drop=None):
        """The league over n schedule weeks, starting `week` weeks after this one (0 = the rest of this week, with the
        score so far, as playoffs counts it). Martin, Nov 13: "the league rankings are rest of season ... i need
        projections for specific weeks too given the players who's injured ... and for a month"; the AI GM's note the
        same day: next week vs the next opponent, to pick which player to drop for one coming back. Each week on the
        real NBA calendar (_sched_week(), M2: each player's games in it from his return date at his rate, missed games
        half filled at the waiver level, IL players in from their return for the weakest player, others' open spots
        streamed), under the daily lineup limit (_capped()), real odds, no punt conceded.
        add / drop: your roster with that move made, and `before` without it (a later week only: this week is
        add_drop()'s). -> {weeks: [{week, start, end, matchups: [{a, b, score, win: a's chance, %}]}], teams: [{team,
        win: share of categories it would win against every other team, %, averaged over the weeks, rank, games: its
        players' NBA games, starts: the ones its lineup has room for (everyone playing), cats: expected categories won-lost in its real matchups}], you: [{week, opponent, score,
        win, games, cats: {cat: {you, them, odds}}}], before: `you` without the move}."""
        if self.mode == "points":
            raise KeyError("Weeks ahead need a category league")
        sch = self.snap.get("schedule") or []
        i0 = next((i for i, w in enumerate(sch) if w["end"] >= self.week_end), None)
        if i0 is None or week < 0 or not (pick := sch[i0 + week:i0 + week + max(n, 1)]):
            raise KeyError("No week that far ahead in the league's schedule" if sch else "The snapshot has no season schedule")
        teams, me = list(self.rosters), self.me
        ix = {t: i for i, t in enumerate(teams)}
        out, inn = [self.find(x) for x in drop or ()], [self.find(x) for x in add or ()]
        if bad := [self.p.at[k, "PLAYER_NAME"] for k in out if k not in self.rosters[me]] + \
                  [self.p.at[k, "PLAYER_NAME"] for k in inn if k not in self.fa]:
            raise KeyError(f"{', '.join(bad)}: drop your own players and add free agents")
        live = self._so_far()
        def one(w, moved):
            now = w["start"] <= self.today and not self.rolled and all(t in live for t in teams)
            if now and (out or inn):
                raise KeyError("A move this week is `move` (Try a move): --week 1 or later here")
            mine = [k for k in self.rosters[me] if k not in out] + inn if moved else self.rosters[me]
            keys = {t: mine if t == me else self.rosters[t] for t in teams}
            if now:  # the live week: banked totals plus the rest of it, as This week counts it
                V = np.stack([self._rest(t) for t in teams])
                S = np.array([[float(live[t].get(c, 0)) for c in RAW] for t in teams])
                st = [sum(self.starts(*self._week_side(t)).values()) for t in teams]
            elif self.sched:  # a later week, each team's games under the daily lineup limit (_capped)
                V, st = map(list, zip(*(self._capped(keys[t], t, w["start"], w["end"]) for t in teams)))
                V = np.stack(V)
                S = np.zeros_like(V)
            else:
                days = ((date.fromisoformat(w["end"]) - date.fromisoformat(w["start"])).days + 1) / 7
                V, st = np.stack([days * self.vec(keys[t], team=t) for t in teams]), None
                S = np.zeros_like(V)
            P = cat_probs(V[:, None], V[None], self.cats, S[:, None], S[None])
            games = [sum(len(self.game_days(k, w["end"], w["start"])) for k in keys[t]) for t in teams] if self.sched else None
            return V + S, P, games, st
        weeks, you, before, share, rec = [], [], [], np.zeros(len(teams)), np.zeros((len(teams), 2))
        games, starts = np.zeros(len(teams)), np.zeros(len(teams))
        off = ~np.eye(len(teams), dtype=bool)
        for w in pick:
            T, P, g, st = one(w, True)
            share += (P.mean(-1) * off).sum(1) / max(len(teams) - 1, 1)
            games += np.array(g or 0)
            starts += np.array(st or 0)
            ms = []
            for a, b in w.get("matchups") or ():
                if a in ix and b in ix:
                    p = P[ix[a], ix[b]]
                    ms.append({"a": a, "b": b, "score": [round(float(p.sum()), 1), round(len(self.cats) - float(p.sum()), 1)],
                               "win": round(100 * float(match_prob(p, self.cats, WEEK_LOAD)), 1)})
                    rec[ix[a]] += p.sum(), len(self.cats) - p.sum()
                    rec[ix[b]] += len(self.cats) - p.sum(), p.sum()
            weeks.append({"week": w.get("week"), "start": w["start"], "end": w["end"], "matchups": ms})
            for moved, rows in ((True, you), (False, before)):
                if moved or out or inn:
                    Tm, Pm, gm, sm = (T, P, g, st) if moved else one(w, False)
                    opp = next((t for pr in w.get("matchups") or () if me in pr for t in pr if t != me), None)
                    p = Pm[ix[me], ix[opp]] if opp else None
                    call = self._calls(p) if opp else {}
                    rows.append({"week": w.get("week"), "start": w["start"], "end": w["end"], "opponent": opp,
                                 **({"games": gm[ix[me]], "starts": int(sm[ix[me]])} if gm else {}),
                                 "all": round(100 * float((Pm[ix[me]].mean(-1) * off[ix[me]]).sum() / max(len(teams) - 1, 1)), 1),
                                 **({"score": [round(float(p.sum()), 1), round(len(self.cats) - float(p.sum()), 1)],
                                     "win": round(100 * float(match_prob(p, self.cats, WEEK_LOAD)), 1),
                                     "cats": {c: {"you": total(Tm[ix[me]], c), "them": total(Tm[ix[opp]], c),
                                                  "odds": round(100 * float(x), 1), "call": call[c]} for c, x in zip(self.cats, p)}} if opp else {})})
        order = np.argsort(-share)
        return {"from": pick[0]["start"], "to": pick[-1]["end"], "weeks": weeks,
                "teams": [{"team": teams[i], "rank": r + 1, "win": round(100 * float(share[i]) / len(pick), 1),
                           **({"games": int(games[i]), "starts": int(starts[i])} if self.sched else {}),
                           "cats": [round(float(rec[i, 0]), 1), round(float(rec[i, 1]), 1)]} for r, i in enumerate(order)],
                "you": you, **({"before": before, "add": [self.p.at[k, "PLAYER_NAME"] for k in inn],
                                "drop": [self.p.at[k, "PLAYER_NAME"] for k in out]} if out or inn else {})}

    def week_days(self, week=1):
        """A later week in full, for Matchup's Week menu (Martin, Dec 29: "cant even see their games or any other info"):
        weeks_ahead()'s row for you, plus them: {games, starts}; days: each date, the games each side's lineup has room
        for, both sides' players with a game (Yahoo's slots, then the bench; plays: his chance to play, %; il: in an IL
        slot now, there from his return), and the totals, score and win chance if the week ended that night (the last
        day is the row's own); players: [yours, theirs], each one's games, expected starts and what those starts add up
        to. A team's total runs over its players' sum: missed games are part covered by a pickup (_sched_week()), and one
        back from IL takes the weakest player's spot (_return()). The row alone without an opponent or a schedule."""
        if week < 1:
            raise KeyError("This week's days are Matchup's own: --week 1 or later here")
        r = self.weeks_ahead(week)
        y, me = r["you"][0], self.me
        opp, a, b = y["opponent"], y["start"], y["end"]
        if not opp or not self.sched:
            return y
        rate, vs = self.rate * self._late_season(a), lambda k, d: self.opps.get(self.nba.get(k), {}).get(d)
        by = {t: self._days(self.rosters[t], b, a) for t in (me, opp)}
        lines = self.p[RAW].to_numpy(float) * self._opp_week(a, b)

        def who(t, d):
            ks = by[t].get(d, [])
            on = self._lineup(ks)
            seats = [(s, k) for s, k in self._seat(t, on) if k] or [("Start", k) for k in on]
            return [{"name": self.p.at[k, "PLAYER_NAME"], "nba": self.nba.get(k), "vs": vs(k, d), "slot": s, "start": s != "BN",
                     "plays": round(100 * self._plays(k, d, rate)), **({"il": True} if k in self.il[t] else {})}
                    for s, k in seats + [("BN", k) for k in ks if k not in on]]

        def players(t):
            n, g = collections.Counter(), collections.defaultdict(list)
            for d, ks in by[t].items():
                for k, x in zip(ks, self._subs(ks, [self._plays(k, d, rate) for k in ks])):
                    n[k] += x
                    g[k].append({"date": d, "vs": vs(k, d)})
            return [{"name": self.p.at[k, "PLAYER_NAME"], "nba": self.nba.get(k), "pos": self.meta.get(k, {}).get("pos", ""),
                     "status": self.meta.get(k, {}).get("status", ""), **({"il": True} if k in self.il[t] else {}),
                     "games": sorted(g[k], key=lambda x: x["date"]), "starts": round(float(n[k]), 1),
                     "line": {c: total(n[k] * lines[self._ix[k]], c) for c in self.cats}}
                    for k in sorted(self.rosters[t], key=lambda k: (-n[k] > -0.05, -self._value.get(k, -99)))]
        days, prev = [], (0, 0)
        for i in range((date.fromisoformat(b) - date.fromisoformat(a)).days + 1):
            d = (date.fromisoformat(a) + timedelta(i)).isoformat()
            (v, n), (o, m) = (self._capped(self.rosters[t], t, a, d) for t in (me, opp))
            p = cat_probs(v, o, self.cats)
            days.append({"date": d, "games": [n - prev[0], m - prev[1]], "players": [who(me, d), who(opp, d)],
                         "score": [round(float(p.sum()), 1), round(len(self.cats) - float(p.sum()), 1)],
                         "win": round(100 * float(match_prob(p, self.cats, WEEK_LOAD)), 1),
                         "cats": {c: [total(v, c), total(o, c), round(100 * float(x), 1)] for c, x in zip(self.cats, p)}})
            prev = n, m
        return {**y, "them": {k: next(t for t in r["teams"] if t["team"] == opp)[k] for k in ("games", "starts")},
                "days": days, "players": [players(me), players(opp)]}

    def _capped(self, keys, team, start, end):
        """A team's totals over a later schedule week under the daily lineup limit (Martin, Nov 13: "why don't they
        count lineup limit"): _sched_week()'s rows, each player's scaled by the share of the games he plays that his
        team's lineup has room for. Day by day (_days), everyone on the roster with a game (IL players from their
        return) at his season rate, best first, whoever plays starting while the slots fit him and a bench player
        filling in for a starter who sits (_subs, as This week does). -> (totals, games the lineup has room for with
        everyone playing: what Yahoo's "games played" can reach; Nov 2-12, 24 team-weeks from the Monday snapshot, the
        real teams started 676 against 712 that fit and 785 scheduled. Totals against what they banked: mean error
        21.5% a team, week and stat, 21.8% without the limit).
        ponytail: an IL player back that week is in the lineup next to the player _return() has him replace, so a
        full day reads a start or two tight; another team's open spot (the waiver level's week) isn't capped."""
        W, B, C, MW, MC = self._sched_week(start, end)
        n, fit, rate = collections.Counter(), 0, self.rate * self._late_season(start)  # a late week's rate, as _sched_week's
        for d, ks in self._days(keys, end, start).items():
            fit += len(self._lineup(ks))
            for k, x in zip(ks, self._subs(ks, [self._plays(k, d, rate) for k in ks])):
                n[k] += x
        W, C, MW, MC = W.copy(), C.copy(), MW.copy(), MC.copy()
        for k in keys:
            g = len(self.game_days(k, end, start)) * float(rate.get(k, 1.0))
            if g > 0 and k in self._ix:
                for X in (W, C, MW, MC):
                    X[self._ix[k]] *= min(n[k] / g, 1.0)
        return self.vec(keys, team=team, wk=(W, B, C, MW, MC)), fit

    def _after(self, team, out, inn, punt=(), skip=(), drop=()):
        """Roster after a trade, keeping its number of active players: injured players coming in take its free IL slots
        (longest out first), extra active players fill its open active spots (_room) and past those mean dropping
        whoever costs the least win % (an injured one coming in isn't dropped; a trade chip only when nobody else is
        left, M24: Yahoo has the manager pick the drop, and nobody cuts one, as in free_moves()), spots the trade opens get
        the best free agents (one it already had stays open: filling it isn't the trade), never one in `skip` (the other
        side's pickups: you pick first). Players parked in IL slots hold no active spot. drop: the players this team's
        manager cuts himself (Martin, Nov 13: "i wanna pick drops too"): they go first, the rule fills what's still
        needed, and a spot they open beyond the trade's needs gets the best free agent. -> (keys, dropped, added, parked)"""
        hurt = sorted((k for k in inn if self.meta.get(k, {}).get("status", "") in OUT), key=lambda k: (self.back[k], k))
        il = [k for k in self.il[team] if k not in out]
        il += hurt[:max(self.il_n - len(il), 0)]
        keys = [k for k in self.rosters[team] if k not in out] + list(inn)
        n = len(keys) - len(il) - len(self._playing(self.rosters[team]))
        n = max(n - self._room(team), 0) if n > 0 else n
        dropped, added = [k for k in drop if k in keys and k not in il], []
        keys, n = [k for k in keys if k not in dropped], n - len(dropped)
        if n > 0:
            c = self._contrib(team, [k for k in keys if k not in il and k not in hurt], punt)
            chip = self.chips(c)
            dropped += sorted(c, key=lambda k: (k in chip, c[k]))[:n]
            keys = [k for k in keys if k not in dropped]
        elif n < 0 and self.fa:
            added = self.best_fa(-n, skip=[*keys, *skip], punt=punt)
            keys += added
        return keys, dropped, added, il

    def _room(self, team):
        """Open active spots: how many players a team can take in a trade before it has to drop one."""
        return max(self.roster_n - len(self._playing(self.rosters[team])), 0)

    # --- trades ------------------------------------------------------------
    def names(self, keys):
        return [self.p.at[k, "PLAYER_NAME"] for k in keys]

    def pool(self, fa=False):
        """Every rostered player as {name, team, pos}, plus the snapshot's free agents (team "FA") with `fa`, by name: the
        app's player searches (Trades, Compare, the top bar). Each name opens his card through find()."""
        teams = {**self.rosters, **({"FA": self.fa} if fa else {})}
        return sorted(({"name": n, "team": t, "pos": self.meta.get(k, {}).get("pos", "")} for t, ks in teams.items() for k, n in zip(ks, self.names(ks))), key=lambda p: p["name"])

    def _check(self, give, get):
        """Keys for a trade's players. Every give must be yours and every get from one other team (KeyError)."""
        give, get = list(dict.fromkeys(map(self.find, give))), list(dict.fromkeys(map(self.find, get)))  # a name twice: once
        if not_mine := [k for k in give if k not in self.rosters[self.me]]:
            raise KeyError(f"Not on your roster: {', '.join(self.names(not_mine))}")
        if len({self.owner(k) for k in get}) > 1 or any(self.owner(k) in (None, "FA", self.me) for k in get):
            raise KeyError("Players you get must all come from one other team: "
                           + ", ".join(f"{p} ({self.owner(k) or 'no team'})" for k, p in zip(get, self.names(get))))
        return give, get

    def trade(self, give, get, punt=(), free=True, their_free=False, drop=(), aim="season"):
        """Evaluate a trade for you. 9-cat: change in your weekly win % vs the league, both rosters updated
        (extra players dropped, open spots filled from waivers), on top of your free moves (after_free; free=False
        scores it on today's rosters). their_free: the other team's too; off by default, since managers judge the
        deal itself, not their own waiver options (Martin, Oct 27). Points: value net of replacement level. drop: who you
        cut to fit it, your pick over the model's (_after(drop=)); your free moves never drop them first.
        aim (M30): "title" gives the verdict on your title odds (accept / decline past TITLE_BAR points, decline when
        your playoff odds fall under PO_FLOOR) and tiers it as the title finder does (TITLE_COST), the win-% verdict
        in season_verdict; "season" (the default) on win %. Both carry the playoff-week score (po_score) and
        playoff-week games."""
        aim = self._aim(aim)
        give, get = self._check(give, get)
        drop = list(dict.fromkeys(self.find(x) for x in drop))
        if bad := [k for k in drop if k not in self.rosters[self.me] or k in give]:
            raise KeyError(f"Drop players on your roster who aren't in the deal: {', '.join(self.names(bad))}")
        if free or their_free:
            lg = self.after_free(punt, keep=give + drop) if free else self
            if their_free and get:
                lg = lg.after_free(keep=get, team=lg.owner(get[0]))
            return lg.trade(give, get, punt, free=False, drop=drop, aim=aim)
        name = self.names
        n = len(get) - len(give)
        rv, rz = self.replacement(punt)
        cats = (self.z.loc[get].sum() - self.z.loc[give].sum() - n * rz)
        mine = float(self.value(get, punt).sum() - self.value(give, punt).sum() - n * rv)
        other = self.owner(get[0]) if get else None
        tp = self.build(other) if other in self.rosters else []
        theirs = float(self.value(give, tp).sum() - self.value(get, tp).sum() + n * self.replacement(tp)[0])
        cv, pv = self.perceived()
        swap = float(pv.reindex(give).sum() - pv.reindex(get).sum())
        seen = swap + (-self.weakest(other, -n, pv) if n < 0 and other in self.rosters else n * cv)
        out = {"give": [self.player(k, punt) for k in give], "get": [self.player(k, punt) for k in get],
               "cats": {c: round(float(cats[c]), 2) for c in self.cats}, "net": round(mine, 2), "unit": "value",
               "other_team": other, "their_build": tp, "their_net": round(theirs, 2), "their_view": round(seen, 2),
               "free": self._moves_out(self.free.get(self.me, ())),
               "their_free": self._moves_out(self.free.get(other, ())),
               "verdict": "accept" if mine > 0.25 * self.u else "decline" if mine < -0.25 * self.u else "toss-up"}
        if self.mode == "points" or other not in self.rosters:
            return out
        mk, md, ma, mil = self._after(self.me, give, get, punt, drop=drop)
        tk, td, ta, til = self._after(other, get, give, skip=ma)
        ov = {self.me: self.vec(mk, mil), other: self.vec(tk, til, other)}
        out["their_view"] = round(swap - self.weakest(other, len(td), pv) + len(ta) * cv, 2)  # IL slots counted
        b, a = self.outlook(self.me, punt=punt), self.outlook(self.me, ov, punt)
        to = self.outlook(other, ov)
        tb, tw = self.outlooks[other]["win"], to["win"]
        lt = self._copy({self.me: mk, other: tk}, self.fa, {self.me: set(mil), other: set(til)})
        # B13: your side before and after on the best cut once your IL players are back (_il_cut's gain over _return()'s
        # rule): the rule can leave one parked all season behind a pickup (Ingram behind Bey, Nov 7)
        c0, c1 = self._il_cut(punt), lt._il_cut(punt)
        g0, g1 = (c[2] if c else 0.0 for c in (c0, c1))
        net = 100 * (a["win"] - b["win"]) + g1 - g0
        # your standings row takes it too, so the rank and the rival flags agree with the headline (Nov 7: "+1.0" next
        # to "Kerala gains more than you (+1.4% vs +1.2%)"). With a punt the headline is on your build and standings are
        # real odds, two frames already: the row stays on the rule (the real-odds best cut is a roster you'd never field)
        sb, sa = self.standings(gain=0 if punt else g0), self.standings(ov, gain=0 if punt else g1)
        pct1 = lambda x: round(100 * x, 1)
        po = ti = ps = None  # playoff and title odds (Q5) before -> after, both sides: real odds, a punt concedes nothing there
        if self.playoffs:
            after = lt.playoffs
            po, ti = ({s: [pct1(x["teams"][t][c]) for x in (self.playoffs, after)] for s, t in (("you", self.me), ("them", other))}
                      for c in ("playoffs", "title"))
            # M30: the playoff-week score the title finder ranks on (_po_score), before -> after, in %
            ps = [pct1(self._po_score(self._po_vec(self.rosters[self.me], team=self.me))),
                  pct1(self._po_score(self._po_vec(mk, mil), other, self._po_vec(tk, til, other)))] if len(self._po_q) else None
        pg = self.po_games if self.sched and self._po_spans else None  # M30
        side = lambda v0, v1, o0, o1, c: {"total": [total(v0, c), total(v1, c)], "odds": [pct1(o0[c]), pct1(o1[c])]}
        cats_detail = {c: {"you": side(self.vecs[self.me], ov[self.me], b["odds"], a["odds"], c),
                           "them": side(self.vecs[other], ov[other], self.outlooks[other]["odds"], to["odds"], c)}
                       for c in self.cats}
        roster = lambda keys, inn, dropped, added, il: (  # il: who's parked in an IL slot after the trade
            sorted(({**self.player(k, punt), "il": k in il, "move": "in" if k in inn else "add" if k in added else ""}
                    for k in keys), key=lambda p: -p["value"]) + [{**self.player(k, punt), "move": "drop"} for k in dropped])
        mine_d = sa[self.me]["win"] - sb[self.me]["win"]
        rival = {t for t in sa if t != self.me and (t == other or sb[t]["rank"] <= 4)
                 and sa[t]["win"] - sb[t]["win"] > max(mine_d, 0)}  # Q37: a real gain, never "-0.2% vs -0.3%"
        flags = []
        for k in get:
            p, why = self.player(k), []
            if p["status"] in OUT:
                why.append(f"listed {p['status']}")
            if p["avail"] < 0.7:
                why.append(f"expected to play {round(100 * p['avail'])}% of games")
            if p["gp"] < 10:
                why.append(f"only {p['gp']} games this season")
            if why:
                flags.append(f"{p['name']}: {', '.join(why)}.")
            if p["value_now"] - p["value"] > 0.5:
                flags.append(f"{p['name']} is playing {p['value_now'] - p['value']:.1f} above his real value: "
                             "you'd be buying at peak hype.")
        # positions: a starting slot none of your active players fits stays empty every day. The season numbers don't
        # see it (no C-eligible player costs fatty zhou ~6% of his games, Oct 28), so it's a flag
        on = lambda ks, il: self._lineup([k for k in ks if k not in il])
        if self.slots and (n := self.lineup - len(on(mk, mil))) > self.lineup - len(on(self.rosters[self.me], self.il[self.me])):
            flags.append(f"Leaves {n} of your {self.lineup} starting slots with nobody to fill {'it' if n == 1 else 'them'}: "
                         f"you'd need a {' or '.join(self._fill(on(mk, mil)))}.")
        if cut := [k for k in md if k in get]:
            flags.append(f"You'd drop {' and '.join(name(cut))} as soon as he arrives: leave him out. It's the same deal "
                         "for you, and it only hands them a roster spot.")
        if cut := [k for k in td if k in give]:
            flags.append(f"They'd drop {' and '.join(name(cut))} as soon as he arrives: leave him out. It's the same deal "
                         "for them, and you keep him.")
        # a drop the deal forces that's a trade chip (M24): nobody else was left to cut, so the deal gives him away
        if cut := [k for k in self.chips(md) if k not in get]:
            flags.append(f"To fit this you'd have to drop {' and '.join(name(cut))}, a trade chip: put him in the deal "
                         "(or another one) instead of cutting him.")
        if cut := [k for k in self.chips(td) if k not in give]:
            flags.append(f"To fit this they'd have to drop {' and '.join(name(cut))}, a trade chip: they won't. Take "
                         "fewer players or send more.")
        flags += [f"{t} gains more than you ({100 * (sa[t]['win'] - sb[t]['win']):+.1f}% vs {100 * mine_d:+.1f}%)"
                  + (", and they're your trade partner." if t == other else f", and they're projected {sb[t]['rank']}.")
                  for t in sorted(rival, key=lambda t: sb[t]["rank"])]
        mkt = self._priced(give, get, md, ma, td, ta)
        d, fair = mkt["diff_pct"], TIERS["fair"][3]
        if d < -fair:
            flags.append(f"You overpay on the market: you send {mkt['give']:.0f} in market value for {mkt['get']:.0f}.")
        elif d > fair:
            flags.append(f"Lowball on the market: you get {mkt['get']:.0f} in market value for {mkt['give']:.0f}. "
                         "Expect a no unless the fit sells it.")
        if len(give) != len(get):  # the side with more players counts them as a package (PACKAGE), not their sum
            big = give if len(give) > len(get) else get
            v = self.market["value"].reindex(big)
            if v.sum() - package(v) >= 1:
                flags.append(f"{len(give)}-for-{len(get)}: the market counts the {len(big)} players you "
                             f"{'send' if big is give else 'get'} as {package(v):.0f}, not their sum of {v.sum():.0f}. "
                             "Managers pay extra for the best player in a deal.")
        out.update({
            "cats_detail": cats_detail,
            "vs": {t: [pct1(b["vs"][t]), pct1(a["vs"][t])] for t in b["vs"]},
            # the same by category: your odds against that team and its weekly total, before -> after
            "vs_cats": {t: {c: {"odds": [pct1(b["vs_cats"][t][c]), pct1(a["vs_cats"][t][c])],
                                "them": [total(self.vecs[t], c), total(ov.get(t, self.vecs[t]), c)]} for c in self.cats}
                        for t in b["vs"]},
            "standings": {t: {"rank": [sb[t]["rank"], sa[t]["rank"]], "win": [pct1(sb[t]["win"]), pct1(sa[t]["win"])],
                              "rival": t in rival} for t in sb},
            "roster_after": {"you": roster(mk, get, md, ma, mil), "them": roster(tk, give, td, ta, til)},
            "flags": flags, "build_after": self._weak(self.outlook(self.me, ov)["odds"])})
        out.update({
            "unit": "win%", "value_net": out["net"], "net": round(net, 1), "their_net": round(100 * (tw - tb), 1),
            "win": round(100 * b["win"] + g0, 1), "win_after": round(100 * a["win"] + g1, 1),
            "il_cut": {"back": name(dict.fromkeys([*(c0[0] if c0 else ()), *(c1[0] if c1 else ())])),  # who's cut when
                       "now": name(c0[1]) if c0 else [], "after": name(c1[1]) if c1 else []} if c0 or c1 else None,
            "their_win": round(100 * tb, 1), "their_win_after": round(100 * tw, 1),
            "rank": sb[self.me]["rank"], "rank_after": sa[self.me]["rank"], "playoffs": po, "title": ti, "po_score": ps,
            "playoff_games": pg and {"you": [pg(self.rosters[self.me]), pg(mk)], "them": [pg(self.rosters[other]), pg(tk)]},
            "odds": {c: round(100 * (a["odds"][c] - b["odds"][c]), 1) for c in self.cats},
            "you_drop": name(md), "you_add": name(ma), "they_drop": name(td), "they_add": name(ta), "market": mkt,
            "tiers": [t for t in TIERS if self._tier(t, net, 100 * (tw - tb), d)],
            "accept": accept(d, 100 * (tw - tb), self.s),
            "verdict": "accept" if net > VERDICT * self.s else "decline" if net < -VERDICT * self.s else "toss-up"})
        if aim == "title" and ti:  # M30: the title's verdict, the win %'s beside it; tiers as the title finder's
            dt, low = ti["you"][1] - ti["you"][0], after["teams"][self.me]["playoffs"] < min(self.playoffs["teams"][self.me]["playoffs"], PO_FLOOR)
            out.update({"aim": "title", "season_verdict": out["verdict"],
                        "verdict": "decline" if low or dt <= -TITLE_BAR else "accept" if dt >= TITLE_BAR else "toss-up",
                        **({"tiers": [t for t in TIERS if self._tier(t, net, 100 * (tw - tb), d, cost=TITLE_COST)]} if dt > 0 and not low else {})})
        return out

    def _priced(self, give, get, md, ma, td, ta):
        """priced() for a trade: the market value each side ends up with: the players it gets as a package (package()),
        net of the players it drops (md, td) and the open spots it fills (ma, ta: a free agent is free, so each is
        worth `spot`, whoever it is)."""
        mv = lambda ks: self.market["value"].reindex(list(ks))
        side = lambda f, inn, out, n: f(mv(inn)) - float(mv(out).sum()) + n * self.spot
        return priced(side(package, give, td, len(ta)), side(package, get, md, len(ma)),
                      (side(np.sum, give, td, len(ta)), side(np.sum, get, md, len(ma))))

    def after_trade(self, give, get, punt=()):
        """The league after a trade (checked as in trade()): both rosters as trade() scores them (extra players dropped,
        yours by `punt`; open spots filled from waivers), the drops back on waivers. Recorded in .trades, with your
        drops and pickups and its market price."""
        give, get = self._check(give, get)
        other = self.owner(get[0])
        mk, md, ma, mil = self._after(self.me, give, get, punt)
        tk, td, ta, til = self._after(other, get, give, skip=ma)
        lg = self._copy({self.me: mk, other: tk}, [k for k in self.fa if k not in ma + ta] + md + td,
                        {self.me: set(mil), other: set(til)})
        lg.trades = [*self.trades, {"team": other, "give": give, "get": get, "drop": md, "add": ma,
                                    "market": self._priced(give, get, md, ma, td, ta)}]
        return lg

    def _step(self, x, punt=()):
        """One trade of a strategy() plan on this league (x: give and get names), then its follow-up free moves (the
        players the plan brought in are kept). None when it offers a player who's gone, or fails the fair tier's terms
        for the other side (their odds and the market, any gain for you). win: your true odds after, obj: on `punt`.
        add / drop: your waiver moves around it, net (an open spot's pickup that a free move swaps out isn't one)."""
        try:
            lg = self.after_trade(x["give"], x["get"], punt)
        except KeyError:
            return None
        t = lg.trades[-1]
        them, mkt = 100 * (lg.outlook(t["team"])["win"] - self.outlooks[t["team"]]["win"]), t["market"]["diff_pct"]
        if not self._tier("fair", np.inf, them, mkt):
            return None
        n = len(lg.free.get(self.me, ()))
        lg = lg.after_free(punt, keep=[k for tr in lg.trades for k in tr["get"]])
        new = lg.free.get(self.me, [])[n:]
        add, drop = t["add"] + [a for a, _, _ in new], t["drop"] + [d for _, d, _ in new if d not in (None, PARK)]
        return {"lg": lg, "free": lg._moves_out(new), "add": self.names(k for k in add if k not in drop),
                "drop": self.names(k for k in drop if k not in add),
                "win": lg.outlook(self.me)["win"], "obj": lg.outlook(self.me, punt=punt)["win"],
                "trade": {"team": t["team"], "give": self.names(t["give"]), "get": self.names(t["get"]),
                          "their_net": round(them, 1), "market": t["market"], "accept": accept(mkt, them, self.s)}}

    def ideas(self, mode="fair", punt=(), team=None, limit=20, depth=10):
        """Trade finder. 9-cat goes through search() with mode as the tier.

        Points leagues search 1-for-1 up to 2-for-2 (no categories to trade around, so every deal is zero-sum):
        fair:    you gain a little, it's near even for them and doesn't look bad to them
        finesse: you gain more, they *look* like winners on hype (hot starts) but lose a little in reality
        """
        if self.mode != "points":
            return self.search(team=team, tier=mode, punt=punt, limit=limit, depth=depth)
        cv, pv = self.perceived()
        vm, vc = self.value(punt=punt).to_dict(), pv.to_dict()
        mine = self.value(self.rosters[self.me], punt).nlargest(depth).index.tolist()
        rv = self.replacement(punt)[0]
        u = self.u
        combos = lambda ks: [c for r in (1, 2) for c in itertools.combinations(ks, r)]
        total = lambda v, ks: sum(v[k] for k in ks)
        out = []
        for t, keys in self.rosters.items():
            if t == self.me or (team and t != team):
                continue
            vg, gv = self.value().to_dict(), self.replacement()[0]
            theirs = self.value(keys).nlargest(depth).index.tolist()
            for g in combos(mine):
                for r in combos(theirs):
                    n = len(r) - len(g)
                    me = total(vm, r) - total(vm, g) - n * rv
                    them = total(vg, g) - total(vg, r) + n * gv
                    seen = total(vc, g) - total(vc, r) + n * cv
                    if mode == "finesse":
                        ok = me > 0.6 * u and seen > 0.3 * u and them > -3 * u
                    else:
                        ok = me > 0.3 * u and them > -u and seen > -0.5 * u
                    if ok:
                        out.append((me, t, g, r, them, seen))
        return self._top_ideas(out, mode, limit, "value", 2)

    def search(self, give=(), get=(), lock=(), team=None, size=3, tier="fair", goal="win", goal_cats=(),
               goal_team=None, healthy_only=False, shape=None, punt=(), limit=20, depth=None, free=True,
               their_free=False, max_overpay=None, outside=0):
        """9-cat trade search scored by the matchup model, vectorized over every give/get combo per team.

        give / get: players every deal must include. Pinning a get fixes the team and searches both whole rosters,
               otherwise it's your top `depth` vs theirs: 10, or everyone when you pick a team.
        lock:  players never offered or asked for. outside: also every player in the market's top `outside`
               (League.market rank), both sides: a role-player search (Q14). Pinned give / get stay in.
        tier:  how likely they say yes (TIERS: your gain, theirs, and the market gap). easy: they win on market, you
               still gain. fair: market within 15%. finesse: market even or in their favour, the fit strongly yours.
               hard: you win on market (up to 30% when both gain). max_overpay (%): tightens the tier's market floor.
               No deal has a player the side taking him would cut on arrival (the deal without him is the same), or
               fits only by a side cutting a trade chip (M24: chips go last, trade() flags it).
        goal:  "win" (weekly win %), "cats" (your odds in goal_cats), "team" (head-to-head vs goal_team) or "title"
               (your title odds, with `playoffs` / `title` before -> after on each deal): what ranks the deals. The
               tier is on win % (as trade()'s), and cats / team also skip deals that cost you more than GUARD win %.
               Title (M30) searches on the playoff weeks: the tier's gain for you becomes a cost of up to TITLE_COST
               win %, every deal that clears it gets the playoff-week score (_po_score(), `po_score`: its change, in
               points) in the vectorized pass, the ones that raise it rank on it, and each team's best TITLE_DEPTH
               (`limit` with a team picked) are re-scored with the season sim (0.06 s a deal), kept while your playoff
               odds stay at PO_FLOOR (or don't fall, below it), and ranked on the title's change (`score`).
        shape: "consolidate" (you send more players) or "depth" (you get more).
        free:  score deals on top of your free moves (after_free), never offering the players they pick up.
               their_free: each partner's too (as in trade()).
        """
        if self.mode == "points":
            raise KeyError("Trade search needs a category league")
        if tier not in TIERS:
            raise KeyError(f"Unknown tier {tier}: pick one of {', '.join(TIERS)}")
        if goal == "cats" and not (goal_cats and set(goal_cats) <= set(self.cats)):
            raise KeyError(f"Goal 'cats' needs categories from {', '.join(self.cats)}")
        if goal == "team" and (goal_team not in self.rosters or goal_team == self.me):
            raise KeyError(f"Goal 'team' needs another team: {', '.join(t for t in self.rosters if t != self.me)}")
        if goal == "title" and not self.playoffs:
            raise KeyError("Goal 'title' needs the season schedule (playoff odds)")
        give, get = self._check(give, get)
        team = team or (self.owner(get[0]) if get else None)  # a pinned get fixes the team (and lifts _rank's cap)
        depth = depth or (max(map(len, self.rosters.values())) if team else 10)
        if free or their_free:
            lg, out = self.after_free(punt, keep=give) if free else self, []
            each = their_free and not team  # one search per partner, each on top of its own free moves
            for t in [x for x in self.rosters if x != self.me] if each else [team]:
                lt = lg.after_free(keep=get, team=t) if their_free and t else lg
                out += lt.search(give, get, [*lock, *(a for ms in lt.free.values() for a, _, _ in ms)], t, size, tier,
                                 goal, goal_cats, goal_team, healthy_only, shape, punt, limit, depth, free=False,
                                 max_overpay=max_overpay, outside=outside)
            return self._rank(out, tier, team, limit, goal)
        if max(len(give), len(get)) > size:
            raise KeyError(f"More than {size} pinned players on one side")
        if get:
            if team and team != self.owner(get[0]):
                raise KeyError(f"{self.names(get)[0]} plays for {self.owner(get[0])}, not {team}")
            team = self.owner(get[0])
        lock = ({self.find(n) for n in lock} | set(self.market.index[self.market["rank"] <= outside])) - set(give) - set(get)
        cats, me, wide = self.cats, self.me, bool(get)
        cv, pv = self.perceived()
        vg, vc, vm = self.value().to_dict(), pv.to_dict(), self.value(punt=punt).to_dict()
        mv = self.market["value"].to_dict()
        chip = self.chips(self.market.index)

        def combos(keys, pins, v, skip=()):
            free = sorted((k for k in keys if k not in lock and k not in pins and k not in skip), key=lambda k: -v[k])
            free = free if wide else free[:depth]
            return [tuple(pins) + c for s in range(max(1, len(pins)), size + 1)
                    for c in itertools.combinations(free, s - len(pins))]

        injured = lambda k: self.meta.get(k, {}).get("status", "") in OUT
        healthy = lambda cs: [[k for k in c if not injured(k)] for c in cs]  # an injured player coming in stays
        # IL slots: who a side's parked players push out on their return moves with the deal (_return())
        nobody, L, ev = len(self._ix), max([self.il_n, *map(len, self.il.values())]), lambda k, t: self._cutv(t)[0][self._ix[k]]
        pad = lambda ls, w: np.array([[*self._ids(x), *[nobody] * (w - len(x))] for x in ls], dtype=int).reshape(len(ls), w)

        def vsum(cs, R, il=()):  # summed weekly vectors at the receiving side's cover rate (R: _rows(), M31): all,
            # or as held (il: parked ones count in _return())
            return np.stack([sum((R[k] for k in c if k not in il), np.zeros(len(RAW))) for c in cs])

        def stack(cs, il):  # players, active players, parked ones, summed perceived value and market value as a package
            return (np.array([len(c) for c in cs]), np.array([sum(k not in il for k in c) for c in cs]),
                    np.array([sum(k in il for k in c) for c in cs]),
                    np.array([sum(vc[k] for k in c) for c in cs]), np.array([package(mv[k] for k in c) for c in cs]))

        def parked(cs, R):  # per combo: injured players (they take the receiver's free IL slots, as in _after), what
            # parking the first 0..size of them takes off its active week (R: the receiver's _rows()), and who they are
            # in that order (_ids)
            cut, hurt = np.zeros((len(cs), size + 1, len(RAW))), [sorted(filter(injured, c), key=lambda k: (self.back[k], k)) for c in cs]
            for i, h in enumerate(hurt):
                for j, k in enumerate(h):
                    cut[i, j + 1:] += R[k]
            return np.array(list(map(len, hurt))), cut, pad(hurt, size)

        def side(team, cs):  # per combo, for _return(): the team's weakest active players left (enough to cut `size`
            # and still push out L) and its parked ones left
            il = self.il[team]
            return (pad([sorted((k for k in self.rosters[team] if k not in c and k not in il), key=lambda k: ev(k, team))[:L + size] for c in cs], L + size),
                    pad([[k for k in il if k not in c] for c in cs], len(il)))

        def returns(rest, park, ok, hurt, n_park, drop, fa_ids, n_fa, team, n_open, wk=None):  # what a side's parked
            # players add after the deal: its active players are `rest` less `drop`, plus the healthy ones coming in
            # (ok), the injured ones past the first n_park (those park, next to `park`), n_fa free agents and n_open open
            # spots; wk: a schedule week's arrays (the title goal's playoff weeks)
            if not park.shape[-1] and not n_park.any():  # nobody parked, before or after
                return 0.0
            j, b = np.arange(size), lambda x: np.broadcast_to(x, n_park.shape + x.shape[-1:])
            o = np.arange(self._room(team))
            S = np.concatenate([b(rest), b(ok), np.where(j >= n_park[..., None], b(hurt), nobody),
                                np.where(j < n_fa[..., None], b(fa_ids), nobody),
                                np.where(o < n_open[..., None], self._open(team, 1)[0], nobody)], -1)
            S = np.where((S[..., None] == drop[..., None, :]).any(-1), nobody, S)
            return self._return(S, np.concatenate([b(park), np.where(j < n_park[..., None], b(hurt), nobody)], -1), L, wk, team)

        def low(groups, c, R):  # per group: the `size` players the team would miss least (padded with inf), vectors
            # (R: that team's _rows()), market, _ids. A trade chip goes last (CHIPPED on top of his value: _after()'s rule, M24)
            vals, vecs, mk = (np.full((len(groups), size), np.inf), np.zeros((len(groups), size, len(RAW))),
                              np.zeros((len(groups), size)))
            low = [sorted(g, key=lambda k: (k in chip, c[k]))[:size] for g in groups]
            for i, g in enumerate(low):
                for j, k in enumerate(g):
                    vals[i, j], vecs[i, j], mk[i, j] = c[k] + CHIPPED * (k in chip), R[k], mv[k]
            return vals, vecs, mk, pad(low, size)

        def drops(A, B, n, inn):  # vector and market value of the n cheapest of A's (per give combo) and B's (per get
            # combo), whether one of them is a player coming in (inn: "A" or "B"), cut as soon as he arrives, or a trade
            # chip (M24: the deal only fits by cutting one), and who
            a, b = len(A[0]), len(B[0])
            pair = lambda x, y: np.concatenate([np.broadcast_to(x[:, None], (a, b) + x.shape[1:]),
                                                np.broadcast_to(y[None], (a, b) + y.shape[1:])], 2)
            vals = pair(A[0], B[0])
            pick = np.argsort(vals, -1)[..., :size]
            cut, mk = np.take_along_axis(pair(A[1], B[1]), pick[..., None], 2), np.take_along_axis(pair(A[2], B[2]), pick, 2)
            on = np.arange(size) < n[..., None]
            v = np.take_along_axis(vals, pick, 2)
            new = on & np.isfinite(v) & ((pick >= size) == (inn == "B"))
            chipped = on & np.isfinite(v) & (v >= CHIPPED / 2)
            who = np.where(on, np.take_along_axis(pair(A[3], B[3]), pick, 2), nobody)
            return (on[..., None] * cut).sum(2), (on * mk).sum(2), new.any(-1) | chipped.any(-1), who

        def fills(p, skip=()):  # the best `size` free agents, for open spots: yours on your build, theirs real (_ids)
            return pad([self.best_fa(size, skip=skip, punt=p)], size)[0]
        fvec = lambda ids, W: np.concatenate([np.zeros((1, len(RAW))), np.cumsum(W[ids], 0)])  # the first 0..size summed
        # you pick first (as in trade()): theirs after your first j pickups, [j, theirs]. Market: any free agent is worth
        # spot, as many as there are
        mine_fa, j = self.best_fa(size, punt=punt), np.arange(size + 1)
        fa_me_ids, fa_ids = fills(punt), np.stack([fills((), mine_fa[:i]) for i in j])
        R_me = self._rows(me)  # M31: what comes your way counts at your cover rate, what goes theirs at theirs
        fa_me = fvec(fa_me_ids, self._arrs(me)[0])
        fam_me, fam = np.minimum(j, len(self.fa)) * self.spot, np.minimum(j[None], np.maximum(len(self.fa) - j[:, None], 0)) * self.spot

        roster, il_me = self.rosters[me], self.il[me]
        mine = combos(roster, give, vm)
        if not mine:  # everyone you have is locked (or outside=)
            return []
        gn, ga, gp, gseen, gmk = stack(mine, il_me)
        GH, (g_hurt, _, g_ids) = vsum(mine, R_me, il_me), parked(mine, R_me)
        (rest_g, park_g), ok_g = side(me, mine), pad(healthy(mine), size)
        now_me = self._return(np.r_[self._ids(self._playing(roster)), self._open(me, self._room(me))].astype(int), self._ids(il_me), team=me)
        my_rest = low([[k for k in roster if k not in c and k not in il_me] for c in mine], self._contrib(me, roster, punt), R_me)
        I = np.arange(len(mine))[:, None]
        before = self.outlook(me, punt=punt)
        g0 = c[2] if (c := self._il_cut(punt)) else 0.0  # B13, as in trade()
        title = goal == "title" and len(self._po_q) > 0  # one seat: no playoff round, the title is the top seed (win %)
        if title:  # M30: each playoff round's week as vec()'s arrays; the score today; give combos' players as ids
            WK = [self._po_wk(r) for r in range(len(self._po_q))]
            ids = lambda cs, skip=(): pad([[k for k in c if k not in skip] for c in cs], size)
            gv_ids, gh_ids = ids(mine), ids(mine, il_me)
            now_ids = lambda t, ks: (np.r_[self._ids(self._playing(ks)), self._open(t, self._room(t))].astype(int), self._ids(self.il[t]))
            v_me = [self.vec(roster, team=me, wk=w) - self._return(*now_ids(me, roster), wk=w, team=me) for w in WK]
            po0 = float(self._po_score(np.stack([self.vec(roster, team=me, wk=w) for w in WK])))
            msk = lambda n: (np.arange(size) < n[:, None])[..., None]
        out = []
        for t, keys in self.rosters.items():
            if t == me or (team and t != team):
                continue
            hurt = [k for k in keys if healthy_only and self.meta.get(k, {}).get("status", "") in OUT]
            theirs = combos(keys, get, vg, hurt)
            if not theirs:
                continue
            il_t, J, R_t = self.il[t], np.arange(len(theirs))[None], self._rows(t)
            rn, ra, rp, rseen, rmk = stack(theirs, il_t)
            RV, RH, GV, g_cut = vsum(theirs, R_me), vsum(theirs, R_t, il_t), vsum(mine, R_t), parked(mine, R_t)[1]
            fa = np.stack([fvec(x, self._arrs(t)[0]) for x in fa_ids])
            r_hurt, r_cut, r_ids = parked(theirs, R_me)
            (rest_r, park_r), ok_r = side(t, theirs), pad(healthy(theirs), size)
            c_in = self._contrib(me, {k for c in theirs for k in c}, punt)  # what their players would add for you
            c_t = self._contrib(t, set(keys) | {k for c in mine for k in c})
            # injured players coming in park in free IL slots (the ones a side sends free theirs up); the rest need
            # active spots: n_me / n_t extra active players you / they end up with
            to_me = np.minimum(r_hurt[None], np.maximum(self.il_n - len(il_me) + gp[:, None], 0))
            to_t = np.minimum(g_hurt[:, None], np.maximum(self.il_n - len(il_t) + rp[None], 0))
            n_me0, n_t0 = rn[None] - to_me - ga[:, None], gn[:, None] - to_t - ra[None]
            n_me = np.where(n_me0 > 0, np.maximum(n_me0 - self._room(me), 0), n_me0)  # open active spots take extras
            n_t = np.where(n_t0 > 0, np.maximum(n_t0 - self._room(t), 0), n_t0)
            took_me, took_t = np.clip(n_me0, 0, self._room(me)), np.clip(n_t0, 0, self._room(t))  # open spots filled
            filled = took_t[..., None] * self.level  # what their open spots held (vec())
            my_drop, my_drop_m, my_cut, my_who = drops(my_rest, low(healthy(theirs), c_in, R_me), n_me, "B")
            their_drop, their_drop_m, their_cut, their_who = drops(
                low(healthy(mine), c_t, R_t), low([[k for k in keys if k not in c and k not in il_t] for c in theirs], c_t, R_t), n_t, "A")
            adds = np.clip(-n_me, 0, size), np.clip(-n_t, 0, size)  # open spots each side fills
            back_me = returns(rest_g[:, None], park_g[:, None], ok_r[None], r_ids[None], to_me, my_who, fa_me_ids, adds[0],
                              me, self._room(me) - took_me)
            back_t = returns(rest_r[None], park_r[None], ok_g[:, None], g_ids[:, None], to_t, their_who, fa_ids[adds[0]],
                             adds[1], t, self._room(t) - took_t)
            now_t = self._return(np.r_[self._ids(self._playing(keys)), self._open(t, self._room(t))].astype(int), self._ids(il_t), team=t)
            me_after = self.vecs[me] - now_me - GH[:, None] + RV[None] - r_cut[J, to_me] - my_drop + fa_me[adds[0]] + back_me
            them_after = (self.vecs[t] - now_t - RH[None] + GV[:, None] - g_cut[I, to_t] - their_drop + fa[adds] + back_t
                          - filled)
            give_m = gmk[:, None] - their_drop_m + fam[adds]  # market value each side ends up with
            get_m = rmk[None] - my_drop_m + fam_me[adds[0]]
            mkt = 100 * (get_m - give_m) / np.maximum(np.maximum(give_m, get_m), 1)  # as in priced()
            names, O = self._others(me, t)
            k = len(O) + 1
            p_mt = cat_probs(me_after, them_after, cats)
            # f(odds vs each other team), (give combo, get combo, other team, cat), 64 give combos at a time: whole
            # rosters (one team picked) are ~480k deals, 2 GB at once
            vs = lambda X, f: np.concatenate([f(cat_probs(X[i:i + 64, :, None], O[None, None], cats)) for i in range(0, len(X), 64)])
            m_o, m_t = vs(me_after, lambda p: self._score(self._concede(p, punt))), self._score(self._concede(p_mt, punt))
            dme = 100 * ((m_o.sum(-1) + m_t) / k - before["win"])
            t_o = vs(them_after, self._score).sum(-1)
            dthem = 100 * ((t_o + self._score(1 - p_mt)) / k - self.outlooks[t]["win"])
            weak = np.concatenate([[0], np.cumsum(np.sort(pv.reindex(self._playing(keys)).to_numpy()))])  # for drops
            seen = gseen[:, None] - rseen[None] + np.where(n_t < 0, -n_t * cv, -weak[np.clip(n_t, 0, len(weak) - 1)])
            if goal == "team":
                h2h = m_t if goal_team == t else m_o[..., names.index(goal_team)]
                score = 100 * (h2h - before["vs"][goal_team])
            elif goal == "cats":
                idx = [cats.index(c) for c in goal_cats]
                odds = ((vs(me_after, lambda p: p.sum(-2)) + p_mt) / k)[..., idx].mean(-1)
                # real odds before, as after: a punted goal category read its conceded 0% before (+30 for every deal)
                score = 100 * (odds - np.mean([self.outlooks[me]["odds"][c] for c in goal_cats]))
            else:
                score = dme
            # a player cut on arrival adds nothing to the side taking him and hands the other a roster spot (a waiver
            # move it could make anyway): the deal without him is the real one. A deal that only fits by cutting a
            # trade chip (M24) is out too: trade() flags it. The tier is on win % for every goal, as trade()'s tiers
            # (B6: a cats or team goal's score passed Fair with win % down, and the builder then listed no tier); the
            # goal's score only ranks the deals that clear it
            ok = self._tier(tier, dme, dthem, mkt, max_overpay, TITLE_COST if goal == "title" else None) & ~my_cut & ~their_cut
            if goal not in ("win", "title"):
                ok &= dme > -GUARD * self.s
            if shape == "consolidate":
                ok &= gn[:, None] > rn[None]
            elif shape == "depth":
                ok &= gn[:, None] < rn[None]
            G, R = np.nonzero(ok)  # fair, easy: both gain; finesse, hard: likelier to be accepted, then your gain
            if title and len(G):  # M30: both sides' totals in each playoff week after the deal, as me_after /
                # them_after are built on the average week, for the deals that clear (the playoff-week score)
                rv_ids, rh_ids, v_t = ids(theirs), ids(theirs, il_t), [self.vec(keys, team=t, wk=w) - self._return(*now_ids(t, keys), wk=w, team=t) for w in WK]
                a0, a1, tm, tt, mw, tw = adds[0][G, R], adds[1][G, R], to_me[G, R], to_t[G, R], my_who[G, R], their_who[G, R]
                pm, pt = [], []
                for w, vm_, vt_ in zip(WK, v_me, v_t):
                    W0, W1 = self._arrs(me, w)[0], self._arrs(t, w)[0]  # each side at its cover rate (M31)
                    pm.append(vm_ - W0[gh_ids[G]].sum(1) + W0[rv_ids[R]].sum(1) - (W0[r_ids[R]] * msk(tm)).sum(1) - W0[mw].sum(1)
                              + (W0[fa_me_ids] * msk(a0)).sum(1)
                              + returns(rest_g[G], park_g[G], ok_r[R], r_ids[R], tm, mw, fa_me_ids, a0, me, self._room(me) - took_me[G, R], w))
                    pt.append(vt_ - W1[rh_ids[R]].sum(1) + W1[gv_ids[G]].sum(1) - (W1[g_ids[G]] * msk(tt)).sum(1) - W1[tw].sum(1)
                              + (W1[fa_ids[a0]] * msk(a1)).sum(1) - took_t[G, R][:, None] * W1[nobody + 1]
                              + returns(rest_r[R], park_r[R], ok_g[G], g_ids[G], tt, tw, fa_ids[a0], a1, t, self._room(t) - took_t[G, R], w))
                ps = 100 * (self._po_score(np.stack(pm, 1), t, np.stack(pt, 1)) - po0)
                up = ps > 0  # only deals that help in the playoff weeks
                G, R, ps = G[up], R[up], ps[up]
                score = np.zeros_like(dme)
                score[G, R] = ps
            # the title's playoff-week score ranks alone: their side's min() is in win %, another unit (the tier vets it)
            rank = ((score if title else np.minimum(score, dthem)) if tier in ("easy", "fair") else
                    1000 * accept_level(mkt, dthem, self.s) + score)[G, R]
            # ponytail: re-scores at most 10 x limit a team (2-4 ms each) to fill `limit` after the re-check below (a
            # picked team at 30 needed 71-109, Nov 7); a team whose whole top 10 x limit falls under the line shows fewer
            top, kept, tried = np.argsort(-rank)[:10 * limit], 0, 0
            for gi, ri in zip(G[top], R[top]):
                if kept == limit or goal == "title" and tried == (limit if team else TITLE_DEPTH):
                    break
                net = float(dme[gi, ri])
                # B13: the deals shown on your best IL cut, as trade() scores them (ponytail: found and tiered on
                # _return()'s rule: the best cut is ~560 rosters a deal, so a deal the re-score would lift into the
                # tier stays unfound)
                il_back = any(self.back.get(k, 0) > 0 for k in [*il_me, *filter(injured, theirs[ri])])
                if il_back or goal == "title":  # the league after the deal, as trade() builds it
                    mk_, _, ma_, mil_ = self._after(me, mine[gi], theirs[ri], punt)
                    tk_, _, _, til_ = self._after(t, theirs[ri], mine[gi], skip=ma_)
                    lt = self._copy({me: mk_, t: tk_}, self.fa, {me: set(mil_), t: set(til_)})
                if il_back:
                    c1 = lt._il_cut(punt)
                    net += (c1[2] if c1 else 0.0) - g0
                    # ... and tiered again on it, as the builder tiers it (Nov 7: 5 of the 20 default deals sat just
                    # under Fair there, the before-gain +0.2 off each)
                    if not (self._tier(tier, net, dthem[gi, ri], mkt[gi, ri], max_overpay, TITLE_COST if goal == "title" else None)
                            and (goal in ("win", "title") or net > -GUARD * self.s)):
                        continue
                if goal == "title":  # the season sim (trade()'s); playoff odds stay at PO_FLOOR, or don't fall below it
                    tried += 1
                    p0, p1 = (x["teams"][me]["playoffs"] for x in (self.playoffs, lt.playoffs))
                    if p1 < min(p0, PO_FLOOR):
                        continue
                kept += 1
                gs, rs = sum(mv[k] for k in mine[gi]) - gmk[gi], sum(mv[k] for k in theirs[ri]) - rmk[ri]  # sum - package
                m = priced(float(give_m[gi, ri]), float(get_m[gi, ri]), (float(give_m[gi, ri] + gs), float(get_m[gi, ri] + rs)))
                if goal == "title":  # your playoff and title odds before -> after (trade()'s, the same seed), in %
                    po = {**{c: [round(100 * x["teams"][me][c], 1) for x in (self.playoffs, lt.playoffs)] for c in ("playoffs", "title")},
                          **({"po_score": round(float(score[gi, ri]), 1)} if title else {})}
                    sc = 100 * (lt.playoffs["teams"][me]["title"] - self.playoffs["teams"][me]["title"])
                else:
                    po, sc = {}, float(score[gi, ri])
                out.append({"team": t, "give": self.names(mine[gi]), "get": self.names(theirs[ri]),
                            "net": round(net, 1), "their_net": round(float(dthem[gi, ri]), 1),
                            "their_view": round(float(seen[gi, ri]), 2), "unit": "win%", "market": m,
                            "accept": accept(m["diff_pct"], dthem[gi, ri], self.s),
                            **({"score": round(sc, 1)} if goal != "win" else {}), **po})
        return self._rank(out, tier, team, limit, goal)

    @staticmethod
    def _rank(out, tier, team, limit, goal="win"):
        # title odds rank alone: their side's min() is in win %, another unit (the tier already vets it)
        s = lambda x: x.get("score", x["net"])
        out.sort(key=lambda x: (-ACCEPT.index(x["accept"]), -s(x)) if tier not in ("easy", "fair")
                 else -s(x) if goal == "title" else -min(s(x), x["their_net"]))
        if not team:  # spread suggestions across teams
            per_team = {}
            out = [o for o in out if per_team.setdefault(o["team"], []).append(o) or len(per_team[o["team"]]) <= 3]
        return out[:limit]

    def _top_ideas(self, out, mode, limit, unit, digits):
        out.sort(key=lambda x: -min(x[0], x[4]) if mode == "fair" else -x[0])
        per_team = {}
        out = [o for o in out if per_team.setdefault(o[1], []).append(o) or len(per_team[o[1]]) <= 3]
        names = lambda ks: [self.p.at[k, "PLAYER_NAME"] for k in ks]
        return [{"team": t, "give": names(g), "get": names(r), "net": round(me, digits), "their_net": round(th, digits),
                 "their_view": round(se, 2), "unit": unit} for me, t, g, r, th, se in out[:limit]]

    # --- team / waivers / movers -------------------------------------------
    @functools.cached_property
    def totals(self):
        """Per-team category totals: sum of player z per game."""
        return pd.DataFrame({t: self.z.loc[ks].sum() for t, ks in self.rosters.items()}).T

    def build(self, team):
        """Categories a team is effectively punting: up to 2 it wins under WEAK of the time across the league."""
        return [] if self.mode == "points" else self._weak(self.outlooks[team]["odds"])

    @staticmethod
    def _weak(odds):
        return [c for c in sorted(odds, key=odds.get)[:2] if odds[c] < WEAK]

    def profile(self):
        """Your weekly win %, projected standings, per-category odds and category standings (every team's odds
        and rank in each category), H2H vs each team, punt suggestions."""
        tot = self.totals
        odds = pd.DataFrame({t: o["odds"] for t, o in self.outlooks.items()}).T[self.cats]  # team x category
        ranks = odds.rank(ascending=False, method="min").astype(int)  # projected category standings
        o, n = self.outlooks[self.me], len(self.cats)
        vs = {t: {"pct": round(o["vs"][t], 3), "win": round(o["cats_won"][t], 1), "loss": round(n - o["cats_won"][t], 1)}
              for t in o["vs"]}
        st = self.standings()
        return {"totals": tot.round(2).to_dict("index"), "ranks": ranks.to_dict("index"), "vs": vs,
                "cat_odds": odds.round(3).to_dict("index"), "scoring": self.scoring,
                "odds": {c: round(p, 3) for c, p in o["odds"].items()}, "win": round(o["win"], 3),
                "rank": st[self.me]["rank"], "standings": st, "playoffs": self.playoffs,
                "punt_suggestions": self.build(self.me), "builds": {t: self.build(t) for t in self.rosters},
                "strengths": sorted(o["odds"], key=lambda c: -o["odds"][c])[:3], "cheap": self.cheapest(),
                "cover": {t: {"rate": round(c["f"], 3), "covered": c["covered"], "games": c["games"]}  # M31
                          for t, c in self.cover.items()}}

    def cheapest(self):
        """Categories where one more player-z (a week of games) raises your odds most, averaged over the league: where a
        trade or stream pays off. Odds near 50% move most, but a noisy category (STL) moves less than its odds suggest."""
        pool = self.p.nlargest(self.teams_n * self.roster_n, "MIN")  # zscores()' pool: one z = one pool std
        unit = np.zeros((len(self.cats), len(RAW)))
        for i, c in enumerate(self.cats):
            if c in ("FG%", "FT%"):  # makes over the pool's rate at the same attempts
                m, a = c[:2] + "M", c[:2] + "A"
                unit[i, RAW.index(m)] = (pool[m] - pool[m].sum() / pool[a].sum() * pool[a]).std()
            else:
                unit[i, RAW.index(c)] = pool[c].std() * (-1 if c == "TOV" else 1)
        _, O = self._others(self.me)
        up = cat_probs((self.vecs[self.me] + GAMES_WEEK * unit)[:, None], O[None], self.cats).mean(1).diagonal()
        odds = self.outlooks[self.me]["odds"]
        return sorted(({"cat": c, "odds": round(odds[c], 3), "per_z": round(100 * float(u - odds[c]), 1)}
                       for c, u in zip(self.cats, up)), key=lambda x: -x["per_z"])

    def strategy(self, size=3, top=5, steps=3, aim="season"):
        """Punt planner. Conceding a category only lowers today's odds: a punt pays off through the moves it unlocks,
        often over several trades, the first of which costs the most. So each build (staying balanced, each category,
        PAIRS) makes its own free moves, then up to `steps` trades in a row: each the one that lifts its own (punted)
        odds most of its top `top` fair deals (search() with that punt on the rosters by then, size 2 after the first
        for speed), followed by its free moves again (_step). Every step is scored on true odds, nothing conceded, and
        a build keeps its best prefix, or the single trade that lifts true odds most. Balanced also tries every build's
        first deals and replays every build's chain while each trade lifts true odds, since it could make them too: a
        punt only wins through what it alone unlocks (its waiver moves, or trades that only pay after a costly first
        one). pick: the build to play, [] (stay balanced) unless a punt beats balanced by more than VERDICT.
        stars: your top 5 players' weak spots (z <= -1) the build concedes. buy: the 5 players on other teams the
        market prices furthest below their worth to the build (its effective() rank on the MARKET curve). sell: its
        mirror on your team, each with why (sell()).
        aim (M30, Aim for): "title" plays each build's plan to the step with the most title odds, sorts the builds by
        title, and picks a punt only when its title odds beat staying balanced by TITLE_BAR points (edge in title
        points); season_pick names the build with the best win % when it beats the pick's by VERDICT. "season" (the
        default): all on win %, and title_pick names the most title odds when TITLE_BAR ahead of the pick's build."""
        if self.mode == "points":
            raise KeyError("The punt planner needs a category league")
        title = self._aim(aim) == "title"
        if title and not self.playoffs:
            raise KeyError("Aim for the title needs the season schedule (playoff odds)")
        me, now = self.me, round(100 * self.outlook(self.me)["win"], 1)
        builds = [[]] + [[c] for c in self.cats] + [list(p) for p in PAIRS if set(p) <= set(self.cats)]
        found = [self.search(tier="fair", punt=b, size=size, limit=top) for b in builds]
        every = list({(frozenset(x["give"]), frozenset(x["get"])): x for xs in found for x in xs}.values())
        lifts = lambda st, xs, b: [s for x in xs if (s := st["lg"]._step(x, b)) and s["obj"] > st["obj"]]
        plans = []
        for b, xs in zip(builds, found):
            lg = self.after_free(b)
            free = lg._moves_out(lg.free.get(me, ()))
            path = [{"lg": lg, "free": free, "trade": None, "add": [m["add"] for m in free],
                     "drop": [m["drop"] for m in free if m["drop"]],
                     "win": lg.outlook(me)["win"], "obj": lg.outlook(me, punt=b)["win"]}]
            nxt = lifts(path[0], xs if b else every, b)
            opts = [path[:1]] + ([[path[0], max(nxt, key=lambda s: s["win"])]] if nxt else [])
            while nxt:
                path.append(max(nxt, key=lambda s: s["obj"]))
                if len(path) > steps:
                    break
                cur = path[-1]["lg"]  # players the plan brought in or sent away are never traded again
                nxt = lifts(path[-1], cur.search(tier="fair", punt=b, size=min(size, 2), limit=top, free=False,
                                                 lock=set(cur.rosters[me]) ^ set(self.rosters[me])), b)
            plans.append((b, path, opts + [path[:i] for i in range(2, len(path) + 1)]))
        (_, (start, *_), flat_opts) = plans[0]
        for _, path, _ in plans[1:]:  # balanced replays each chain while every trade lifts true odds
            r = [start]
            while len(r) < len(path) and (s := lifts(r[-1], [path[len(r)]["trade"]], [])):
                r += s
            flat_opts.extend(r[:i] for i in range(2, len(r) + 1))
        top5 = self.value(self.rosters[me]).nlargest(5).index
        theirs = [k for t, ks in self.rosters.items() if t != me for k in ks]
        later = lambda t: not (set(t["give"]) <= set(self.rosters[me])  # needs an earlier step first
                               and {self.owner(k) for k in t["get"]} == {t["team"]})
        # playoff and title odds after the plan (Nov 7 note): the playoffs are one matchup a week, won on 5 of 9, so a
        # build that's dominant in 5 can beat its category share there. Real odds, season_sim's seed: builds compare on
        # the same draws
        odds = lambda lg: {c: round(100 * lg.playoffs["teams"][me][c], 1) for c in ("playoffs", "title")} if self.playoffs else {}
        goal = (lambda p: p[-1]["lg"].playoffs["teams"][me]["title"]) if title else (lambda p: p[-1]["win"])
        out = []
        for b, _, opts in plans:
            best = max(opts, key=goal)  # the first best, so the fewest moves on a tie
            win = round(100 * best[-1]["win"], 1)
            fit = self.effective(b).rank(ascending=False)
            gap = 100 * MARKET ** (fit - 1) - self.market["value"]
            out.append({"punt": b, "win": win, "gain": round(win - now, 1), **odds(best[-1]["lg"]),
                        "steps": [{"trade": s["trade"] and {**s["trade"], "later": later(s["lg"].trades[-1])},
                                   **{k: s[k] for k in ("free", "add", "drop")}, "win": round(100 * s["win"], 1)}
                                  for s in best],
                        "stars": [{"name": self.p.at[k, "PLAYER_NAME"], "cat": c, "z": round(float(self.z.at[k, c]), 1)}
                                  for k in top5 for c in b if self.z.at[k, c] <= -1],
                        "buy": [{**self.player(k, b), "fit_rank": int(fit[k]), "gap": round(float(g), 1)}
                                for k, g in gap.reindex(theirs).nlargest(5).items() if g > 0],
                        "sell": self.sell(b)})
        key = "title" if title else "win"
        out.sort(key=lambda x: -x[key])  # stable: balanced wins ties
        edge = round(out[0][key] - next(x[key] for x in out if not x["punt"]), 1)  # 62.1 - 61.9 isn't 0.2 in floats
        pick = out[0]["punt"] if (edge >= TITLE_BAR if title else edge > VERDICT * self.s) else []
        mine = next(x for x in out if x["punt"] == pick)
        if title:  # the regular season's best, when it beats the title pick's build by VERDICT
            top = max(out, key=lambda x: x["win"])
            se = round(top["win"] - mine["win"], 1)
            return {"aim": "title", "win": now, **odds(self), "builds": out, "pick": pick, "edge": edge,
                    "season_pick": top["punt"] if se > VERDICT * self.s else None, "season_edge": se}
        # the best build for the title, when it isn't the pick's by TITLE_BAR (M30 measured the seed noise; Nov 7: punt
        # FG% 30.8% vs balanced 23.6%, its playoff weeks won 75.6% vs 67.8% against the likely playoff teams, M9's load on)
        top = max(out, key=lambda x: x.get("title", 0))
        ti = round(top.get("title", 0) - mine.get("title", 0), 1)
        return {"aim": "season", "win": now, **odds(self), "builds": out, "pick": pick, "edge": edge,
                "title_pick": top["punt"] if ti >= TITLE_BAR else None, "title_edge": ti}

    def sell(self, punt=(), n=5):
        """The buy list's mirror: up to n players on your team the market prices furthest above their worth to the build
        (its effective() rank on the MARKET curve), 5 points or more, each with why. The gap splits into parts on that
        curve that add up to it, and why names the biggest: a hot start (market rank above Yahoo's projected one, Cur
        ahead of Pre), Yahoo (the rest of the market rank against our per-game one; without a Yahoo rank, the model's
        read of this season), games (our per-game rank against the one over the games he'll play) and the build (his
        value is in what it punts)."""
        V = lambda r: 100 * MARKET ** (r - 1)
        fit, eff = self.effective(punt).rank(ascending=False), self.effective().rank(ascending=False)
        per, mk = self.value().rank(ascending=False), self.market
        rostered = self.avail.reindex([k for ks in self.rosters.values() for k in ks]).mean()
        out = []
        for k, g in (mk["value"] - V(fit)).reindex(self.rosters[self.me]).nlargest(n).items():
            if g < 5:  # the player card's "about right" band
                break
            y, z, r = self.meta[k]["rank"] if mk.at[k, "yahoo"] else None, self.z.loc[k], mk.at[k, "rank"]
            hot = V(r) - V(y["pre"]) if y and y["cur"] < y["pre"] else 0
            cats = sorted((c for c in punt if round(z[c], 1) > 0), key=lambda c: -z[c])
            parts = [(hot, y and f"hot start: Yahoo #{y['cur']} this season, #{y['pre']} projected"),
                     (V(r) - V(per[k]) - hot, f"Yahoo projects him #{y['pre']}, we have him #{per[k]:.0f}" if y
                      else "no Yahoo rank, so the market reads his season so far"),
                     (V(per[k]) - V(eff[k]), f"plays {self.avail[k]:.0%} of games (rostered players: {rostered:.0%})"),
                     (V(eff[k]) - V(fit[k]), "his value is in " + ", ".join(f"{c} ({z[c]:+.1f})" for c in cats) if cats
                      else "the punt lifts other players past him")]
            top = max(p for p, _ in parts)
            why = "; ".join(t for p, t in sorted(parts, key=lambda x: -x[0]) if p >= top / 3)
            out.append({**self.player(k, punt), "fit_rank": int(fit[k]), "gap": round(float(g), 1),
                        "why": why[0].upper() + why[1:]})
        return out

    def waivers(self, punt=(), limit=15, cats=(), aim="season"):
        """Best free agents for your team + add/drop pairs. 9-cat: scored by the change in your weekly win %.
        cats (Q32, Play for): the free agents ranked on those categories' odds (goal_fit), the full number (fit) beside
        it; the moves stay on the full number. Punted ones are left out of the goal, as in Start / sit.
        aim "title" (M30): each suggested move also carries your title odds before -> after (`title`, the season sim on
        the league after it, ~0.06 s a move), and they're listed most title first; they're still the moves that clear
        MOVE on win %."""
        if self.mode != "points" and self.fa:
            return self._waivers_matchup(punt, limit, self.goal(cats, punt), self._aim(aim))
        fa = self.value(self.fa, punt).nlargest(limit)
        roster = [k for k in self.rosters[self.me] if self.meta.get(k, {}).get("status", "") not in OUT]
        drops = self.value(roster, punt).nsmallest(3)
        moves = [{"add": self.p.at[a, "PLAYER_NAME"], "drop": self.p.at[d, "PLAYER_NAME"],
                  "gain": round(float(fa[a] - dv), 2), "unit": "value"}
                 for a in fa.index for d, dv in drops.items() if fa[a] - dv > 0.3 * self.u]
        moves.sort(key=lambda m: -m["gain"])
        return {"free_agents": [self.player(k, punt) for k in fa.index],
                "drop_candidates": [self.player(k, punt) for k in drops.index], "moves": moves[:8]}

    def _waivers_matchup(self, punt, limit, goal=(), aim="season"):
        """Every (add, drop) pair scored by the change in your weekly win % vs the league (drop None: an open spot),
        and the free moves trades are scored on top of. goal: rank the free agents on those categories (goal_fit, its
        drop goal_drop), from the 40 best on your build and the 40 best on them. Each row has `next`: his games in the
        next matchup week (Q32's Waivers columns)."""
        roster = self.rosters[self.me]
        adds, drops = self._adds(punt), self._drops(roster, team=self.me)  # PARK with a free IL slot (B5)
        if goal:
            adds = list(dict.fromkeys(adds + self._adds([c for c in self.cats if c not in goal])))
        gain = self._gains(self.me, roster, adds, drops, punt)
        chip = np.array([d in self.chips(roster) for d in drops])  # never the drop, as in free_moves(): sell him
        fit, best_drop = np.where(chip, -np.inf, gain).max(1), np.where(chip, -np.inf, gain).argmax(1)
        sell = lambda i: {"sell": self.p.at[drops[gain[i].argmax()], "PLAYER_NAME"]} if chip[gain[i].argmax()] else {}
        rank, extra = fit, lambda i: {}
        if goal:
            gg = np.where(chip, -np.inf, self._gains(self.me, roster, adds, drops, punt, cats=goal))
            rank = gg.max(1)
            extra = lambda i: {"goal_fit": round(float(rank[i]), 1), "goal_drop": self._moves_out([(adds[i], drops[gg[i].argmax()], 0)])[0]["drop"]}
        order = np.argsort(-rank, kind="stable")[:limit]
        picked = [i for i in np.argsort(-fit) if fit[i] > MOVE * self.s][:8]
        moves = [{**self._moves_out([(adds[i], drops[best_drop[i]], fit[i])])[0], "unit": "win%", **sell(i)} for i in picked]
        if aim == "title" and self.playoffs:  # M30: the title odds after each (a PARK add goes in a free IL slot)
            t0, il = self.playoffs["teams"][self.me]["title"], set(self.il[self.me])
            for m, i in zip(moves, picked):
                a, d = adds[i], drops[best_drop[i]]
                lt = self._copy({self.me: [k for k in roster if k != d] + [a]},
                                [x for x in self.fa if x != a] + ([d] if d not in (None, PARK) else []),
                                {self.me: il | ({a} if d == PARK else set())})
                m["title"] = [round(100 * t0, 1), round(100 * lt.playoffs["teams"][self.me]["title"], 1)]
            moves.sort(key=lambda m: m["title"][0] - m["title"][1])
        cheap = [j for j in np.argsort(-gain.max(0)) if drops[j] not in (None, PARK) and not chip[j]][:3]  # drops that cost least when swapped for the best add
        nxt, wk = self.weeks(1)[0] if self.sched else None, self._week_gains([adds[i] for i in order], punt)
        return {"free_agents": [{**self.player(adds[i], punt), "fit": round(float(fit[i]), 1), **extra(i),
                                 **({"week": round(float(wk[adds[i]]), 1)} if adds[i] in wk else {}),
                                 **({"next": len(self.game_days(adds[i], nxt[1], nxt[0]))} if nxt else {})} for i in order],
                "drop_candidates": [self.player(drops[j], punt) for j in cheap], "moves": moves,
                "free": self._moves_out(self.free_moves(punt)), **({"goal": list(goal)} if goal else {})}

    def _week_gains(self, adds, punt=()):
        """Q32 (Waivers' This week column): {add: change in this week's share of categories if he's added today for
        whichever of your 3 cheapest healthy players helps most}, This week's first screen of its streams before
        they're timed (this_week()); {} with no opponent, no schedule or no adds left. Swaps only: an open spot's
        fill is This week's to score (_fills(), B18)."""
        cap = self.adds()
        if self.mode == "points" or not self.sched or not adds or not (opp := self._opponent(None)) or (cap and not cap["left"]):
            return {}
        _, left, odds = self._matchup(opp, punt)
        mine, st0, ends = self._week_side(self.me, punt)
        cost = self._contrib(self.me, [k for k in self._playing(self.rosters[self.me])
                                       if self.meta.get(k, {}).get("status", "") not in OUT], punt)
        drops = [d for d in sorted(cost, key=cost.get)[:3] if d in mine]
        if not drops:
            return {}
        V = np.array([[self.week_vec([k for k in mine if k != d] + [a], {**st0, **self._clears(a)},
                                     self._handoff(ends, ends, [d], a, self.today)) for d in drops] for a in adds])
        g = 100 * (self._wscore(odds(V)) - float(self._wscore(odds(left[self.me]))))
        return dict(zip(adds, g.max(1).astype(float)))

    def goal(self, cats, punt=()):
        """Play for (Q32): the categories asked for that the league scores and you don't punt, in its order; KeyError
        for one it doesn't score."""
        try:
            want = punts(cats)
        except KeyError:
            want = [None]
        if None in want or not set(want) <= set(self.cats):
            raise KeyError(f"Play for one or more of {', '.join(self.cats)}, not {cats}")
        return [c for c in self.cats if c in want and c not in punt]

    def chips(self, keys):
        """The players in keys the market ranks in the first CHIP rounds: free moves don't drop them, they're sold."""
        r = self.market["rank"].reindex(list(keys))
        return set(r.index[r <= CHIP * len(self.rosters)])

    def _adds(self, punt):
        return self.value(self.fa, punt).nlargest(40).index.tolist()

    def _drops(self, roster, keep=(), il=None, team=None):
        """Who an add can replace: healthy active players outside `keep`, plus nobody (None) while the active roster has
        an open spot, plus a free IL slot (PARK, B5) when `team`'s roster has one: an injured add's no-drop move.
        il: who's parked (default: the league's IL slots)."""
        il = self._parked if il is None else set(il)
        act = [k for k in roster if k not in il]
        drops = [k for k in act if k not in keep and self.meta.get(k, {}).get("status", "") not in OUT]
        stuck = sum(k in il for k in self._stuck(team))  # healthy in an IL slot: an open spot is his (Jan 2)
        return (drops + [None] * (len(act) + stuck < self.roster_n)
                + [PARK] * (team is not None and len(roster) - len(act) < self.il_n))

    def _stash(self, k, il):
        """B5: an injured free agent (OUT) goes straight into a free IL slot (`il`: the team's parked players): no active
        spot, no cover for the games he misses, and from his return he takes an open active spot, else the weakest
        (_return(), as anyone parked). The one rule for free_moves(), Waivers, Hot & cold, after_free() and add_drop()."""
        return self.meta.get(k, {}).get("status", "") in OUT and len(il) < self.il_n

    def _gains(self, team, roster, adds, drops, punt, il=None, cats=()):
        """Change in team's win % vs the league from swapping each add in for each drop on `roster`: (adds, drops).
        cats (Q32, Play for): the change in the average of those categories' odds instead.
        il: who's parked on it (default: the league's IL slots). An injured add with a free IL slot parks (_stash(), B5):
        his only move is PARK, no drop and no active spot, and he counts through _return() from his return. Dropping
        someone as well would be a second move (another team's open spot holds a stream, so it'd ride on his), and
        nobody else can take PARK (-inf)."""
        il = self._parked if il is None else set(il)
        act, (spot,), nobody = [k for k in roster if k not in il], self._open(team, 1), len(self._ix)
        offk = [k for k in roster if k in il]
        pk, parks = np.array([self._stash(a, offk) for a in adds]), np.array([k == PARK for k in drops])
        V = self.vec(roster, il, team)  # an add into an open spot replaces what it held
        W, R = self._arrs(team)[0], self._rows(team)  # at the team's cover rate (M31)
        D = np.stack([np.zeros(len(RAW)) if k == PARK else R[k] if k else W[spot] for k in drops])
        # who his parked players push out on their return (an open spot first) moves with the swap
        on = np.r_[self._ids(act), self._open(team, self.roster_n - len(act))].astype(int)
        off = self._ids(offk)
        S = np.where(on[None] == self._ids(drops)[:, None], nobody, on[None])
        for i in [i for i, k in enumerate(drops) if k is None][:1]:  # an add into an open spot takes the first one
            S[i, np.flatnonzero(on == spot)[:1]] = nobody
        last = np.where(pk, nobody, self._ids(adds))[:, None].repeat(len(drops), 1)  # the add's active spot (none: parked)
        S = np.concatenate([np.broadcast_to(S, (len(adds), *S.shape)), last[..., None]], -1)
        Q = np.concatenate([np.broadcast_to(off, S.shape[:2] + off.shape),
                            np.where(pk, self._ids(adds), nobody)[:, None, None].repeat(len(drops), 1)], -1)
        back = self._return(S, Q, team=team) - self._return(on, off, team=team)
        _, O = self._others(team)
        idx = [self.cats.index(c) for c in cats]
        score = (lambda p: p[..., idx].mean(-1)) if idx else self._score
        win = lambda X: score(self._concede(cat_probs(X[..., None, :], O, self.cats), punt)).mean(-1)
        g = 100 * (win(V - D[None] + W[last] + back) - win(V))
        return np.where(parks[None] == pk[:, None], g, -np.inf)

    def free_moves(self, punt=(), keep=(), team=None):
        """Waiver moves worth making without a trade: the best add/drop (or plain add into an open spot) by win %,
        repeated while one still clears MOVE. keep: players never dropped (a trade's). team: yours by default (punt is
        only yours). [(add, drop or None, gain)]
        ponytail: greedy and ignores the weekly adds cap; a cap only delays moves, rest of season."""
        if self.mode == "points" or not self.fa:
            return []
        team = team or self.me
        roster, il, adds, moves = list(self.rosters[team]), list(self.il[team]), self._adds(punt), []
        while adds:
            drops = self._drops(roster, {*keep, *self.chips(roster)}, il, team)
            if not drops:
                break
            g = self._gains(team, roster, adds, drops, punt, il)
            i, j = np.unravel_index(g.argmax(), g.shape)
            if g[i, j] <= MOVE * self.s:
                break
            moves.append((adds.pop(i), drops[j], float(g[i, j])))
            il += [moves[-1][0]] * self._stash(moves[-1][0], il)  # B5: an injured add parks (drops[j] PARK: no drop)
            roster = [k for k in roster if k != drops[j]] + [moves[-1][0]]
        return moves

    def after_free(self, punt=(), keep=(), team=None):
        """The league after a team's free moves (yours by default): trades and search are scored on top of it, so a
        deal gets no credit for a pickup that team could make anyway, and an open spot it leaves gets the next-best
        free agent. .free[team] holds every free move made on the copy so far."""
        team = team or self.me
        moves = self.free_moves(punt, keep, team)
        if not moves:
            return self
        roster, fa, il = list(self.rosters[team]), list(self.fa), list(self.il[team])
        for a, d, _ in moves:  # as free_moves() made them: an injured add parks in a free IL slot (B5)
            il += [a] * self._stash(a, il)
            roster, fa = [k for k in roster if k != d] + [a], [k for k in fa if k != a] + [d] * (d not in (None, PARK))
        lg = self._copy({team: roster}, fa, {team: set(il)})
        lg.free = {**self.free, team: [*self.free.get(team, ()), *moves]}
        return lg

    def healthy_fa(self):
        """This league with injured free agents (OUT) off waivers: Waivers' "Healthy only". Its suggestions, the free
        moves trades and Strategy are scored on top of and the open spots trades fill skip them. Rosters don't change,
        so the cached team numbers stay."""
        lg = copy.copy(self)
        lg.fa = [k for k in self.fa if self.meta.get(k, {}).get("status", "") not in OUT]
        return lg

    def without(self, names=()):
        """This league with these free agents off waivers (Martin, Nov 19: "what if the guy i want gets picked up"):
        This week's skip list, so the streams and the plan go to the next best. A name that isn't a player is an error
        (the AI GM's input); one no longer a free agent (a new snapshot has him on a team) changes nothing."""
        if not names:
            return self
        gone = {self.find(n) for n in names}
        lg = copy.copy(self)
        lg.fa = [k for k in self.fa if k not in gone]
        return lg

    def _copy(self, rosters, fa, il=None):
        """A copy of the league with these rosters, free agents and IL slots (after_free, after_trade)."""
        lg = copy.copy(self)
        for c in ("vecs", "outlooks", "totals", "playoffs", "_po_run", "_po_q", "_tipoff"):  # cached on today's rosters
            lg.__dict__.pop(c, None)
        lg.rosters, lg.fa, lg.il = {**self.rosters, **rosters}, fa, {**self.il, **(il or {})}
        lg._dropc = {}
        return lg

    def _moves_out(self, moves):
        """[(add, drop, gain)] as {add, drop, gain}; a PARK move (B5) is drop None and park True."""
        name = lambda k: self.p.at[k, "PLAYER_NAME"] if k and k != PARK else None
        return [{"add": name(a), "drop": name(d), "gain": round(float(g), 1), **({"park": True} if d == PARK else {})}
                for a, d, g in moves]

    def _playing(self, keys):
        """Players not parked in an IL slot: the ones on the active roster."""
        parked = self._parked
        return [k for k in keys if k not in parked]

    def _txday(self, when):
        """A transaction's date ("Oct 28 3:55am", league time) as ISO; a date after today is last year's."""
        d = datetime.strptime(f"{' '.join(when.split()[:2])} {self.today[:4]}", "%b %d %Y").date()
        return (d.replace(year=d.year - 1) if d > date.fromisoformat(self.today) + timedelta(1) else d).isoformat()

    def adds(self, team=None):
        """Adds used this matchup week and left under settings' max_adds (Q11: 4 in Martin's league), None when
        settings has no max_adds (the demo). used = the higher of the snapshot's count (`adds`, only while the
        snapshot was pulled this week: Yahoo's own for you, counted from the log for the rest) and the transaction
        log's adds and waiver claims dated this matchup week (trades and drops don't count), so it never shows an add
        you don't have. ponytail: moves made after the snapshot aren't seen, and the log holds only the last 50."""
        cap = self.snap["settings"].get("max_adds")
        if cap is None:
            return None
        team, today = team or self.me, date.fromisoformat(self.today)
        start = self.matchup.get("week_start") or (today - timedelta(today.weekday())).isoformat()
        counted = sum(1 for t in self.snap.get("transactions", ()) if t.get("team") == team
                      and re.search(r"add|claim", t.get("type", "")) and start <= self._txday(t["when"]) <= self.week_end)
        pulled = (self.snap.get("pulled") or "")[:10]
        # Yahoo's count is for the pull's own matchup week: Dec 21, a 12:43 AM pull still had last week's 4 (Yahoo rolls
        # over later), which the pulled date alone put in the new week
        own = (self.snap.get("matchup") or {}).get("week_start")
        listed = self.snap.get("adds", {}).get(team) if (own in (None, start) and (start <= pulled <= self.week_end if pulled
                                                                                    else not self.rolled)) else None
        # Q35: a pending claim spends an add in the week it clears (Yahoo counts it then); yours only
        claims = sum(start <= c <= self.week_end for _, c in self._claims.values()) if team == self.me else 0
        used = max(counted, listed or 0) + claims
        order = self.snap.get("waiver_order") or []  # A9d #10: a claim goes to the team highest on it (rolling list)
        return {"used": used, "max": cap, "left": max(cap - used, 0), "counted": counted, "listed": listed, "claims": claims,
                "week_start": start, "resets": (date.fromisoformat(self.week_end) + timedelta(1)).isoformat(),
                "priority": order.index(team) + 1 if team in order else None}

    @staticmethod
    def _can_add(days, first, block):
        """B20: the days among `days` (sorted) an add can be made on: one in `block` (Yahoo takes no add then: one of
        yours healthy in an IL slot, _week_mine) gives way to the last open day from `first` before it, so his game that
        day still counts."""
        if not block:
            return days
        out = set()
        for d in days:
            while d in block and d >= first:
                d = shift(d, -1)
            if d >= first:
                out.add(d)
        return sorted(out)

    def _submit_by(self, c, block, frm=None):
        """Q35: the last day from `frm` (today) before c, the day a's waiver claim clears, on which Yahoo takes the
        claim (not in `block`), or None. Yahoo checks IL eligibility when a claim is submitted, not when it clears
        (Martin, Nov 24; kobe colorado's Shead claim, Nov 14, went through with a healthy Miller in an IL slot)."""
        d, frm = shift(c, -1), frm or self.today
        while d >= frm and d in block:
            d = shift(d, -1)
        return d if d >= frm else None

    def _claim_note(self, a, block):
        """For a plan move or stream adding a: {claim: the day it clears} when a is on waivers (A9d #10: a claim, which
        a team ahead in the waiver order can take first, adds()' `priority`; {} for a free agent), plus Q35's
        submit_by, the last day Yahoo takes it, when a block (one of yours healthy in an IL slot) starts by the day it
        clears. Put it in by then: once he's healthy in the slot no new claim goes in until he's moved."""
        c = self._clears(a).get(a)
        if not c or c <= self.today:
            return {}
        return {"claim": c, **({"submit_by": self._submit_by(c, block)} if block and min(block) <= c else {})}

    def _claim_block(self, a, block, frm=None):
        """Q35: `block` as it stands for adding a: the day his claim clears is open when the claim can go in before it
        (_submit_by), so it clears inside the block all the same, and shut when it can't (every day before it blocked)."""
        c = self._clears(a).get(a)
        if not block or not c or c <= (frm or self.today):
            return block
        return block - {c} if self._submit_by(c, block, frm) else block | {c}

    def _timed(self, keys, a, drops, odds, s0, start=None, until=None, ends=None, block=()):
        """The best day this week to add a for drops (Q11): each of a's games left (from the day his claim clears, after
        any of drops was added himself, and from tomorrow when a drop's game today has tipped off: M18), or the day after a drop's last game this week (a move that only costs
        this week is cheapest once the drop has played), the drops playing until the day before. keys: the lineup
        before the move (drops in it); start / until: earlier moves' (starts()); ends: drops cut anyway for players back
        from IL slots (_week_roster), whose last day a takes (_handoff). -> (gain in this week's win %, day,
        start, until), the earliest day on a tie: waiting longer only risks losing him. block (B17, B20): days no add goes
        through (_week_mine()'s: one of yours healthy in an IL slot), each giving way to the open day before it
        (_can_add); none left: a gain of -inf."""
        first = max([self.today, self.matchup.get("from", ""), self._clears(a).get(a, ""), self._move_day(drops)]
                    + [(date.fromisoformat(start[d]) + timedelta(1)).isoformat() for d in drops if d in (start or {})])
        after = {(date.fromisoformat(g[-1]) + timedelta(1)).isoformat() for d in drops
                 if (g := self.game_days(d, min(self.week_end, (until or {}).get(d, "9999")), (start or {}).get(d)))}
        end = self.week_end
        days = self._can_add(sorted(set(self.game_days(a, end, first)) | {x for x in after if first <= x <= end}) or [first], first,
                             self._claim_block(a, block))
        if first > end or not days:
            return float("-inf"), first, start or {}, until or {}
        best = None
        for s in days:
            st, un = {**(start or {}), a: s}, self._handoff(until or {}, ends or {}, drops, a, s)
            g = 100 * (float(self._wscore(odds(self.week_vec(list(keys) + [a], st, un)))) - s0)
            if best is None or g > best[0] + 1e-9:
                best = (g, s, st, un)
        return best

    def _reserve(self, keys, cands, drops, odds, start, until, ends, block=(), pen=None):
        """What an add kept for late news is worth this week (M17), in this week's win %: any player in `keys` can be
        ruled out from any of his games left (HAZARD x (1 - rate) a game; ONE_GAME of those last only that game, the
        rest run to the week's end, as his last game always does), and the add then streams the best of `cands` for
        one of `drops` (or for nobody, with him in a free IL slot) from that day (from his claim, _clears()), scored
        with him out the rest of the week. Played day by day from the last: a day's news, the biggest first, takes the
        add when it beats keeping it for later. keys / start / until / ends: the plan so far (_plan). block (B20): days
        no add goes through (_week_mine): news then is acted on the next open day, if there is one. Parked with no drop,
        the add holds his spot only as long as he would have: one leaving later in the plan hands it on that day (B20:
        Ingram out Monday, Wolf for him "to Sunday" while da Silva took Ingram's spot Saturday); and he sits from the
        news day even when the add comes later (a claim clearing Wednesday had him play Monday and Tuesday). Nov 23's
        old plan: 2.79 before, 2.60 / 2.17 / 1.97 with each fix and the block.
        ponytail: one-game absences take no stream (a game's worth); the stream starts on the news day (its best day
        from then, as _timed() picks, moved Nov 3's +0.76 to +0.80 at twice the time); news before a later planned
        move could take that move's add instead, which this counts as a spare one; an add unused at the week's end
        counts nothing; every game at the pooled HAZARD, a back-to-back's second night (M28) like any other"""
        day = lambda d, n: (date.fromisoformat(d) + timedelta(n)).isoformat()
        ev, park, pen = [], len(self.il[self.me]) < self.il_n, pen or {}  # (day, chance, gain); a free IL slot takes him, no drop; pen: B21
        for k in keys:
            games = self.game_days(k, min(self.week_end, until.get(k, "9999")), start.get(k))
            h = HAZARD * (1 - float(self.rate.get(k, 1)))
            for i, d in enumerate(games):
                un = {**until, k: day(d, -1)}
                s = float(self._wscore(odds(self.week_vec(keys, start, un))))
                V, P = [], []
                for a in (a for a in cands if a not in keys):
                    for x in [*drops, *([k] if park and k not in drops else [])]:
                        f = max(d, self._clears(a).get(a, d), self._move_day([x]))
                        while f in self._claim_block(a, block, d):  # Q35: a claim put in on the news day clears in it
                            f = shift(f)
                        if f > self.week_end:
                            continue
                        u2 = self._handoff(un, {**ends, k: until[k]} if x == k and k in until and k not in ends else ends, [x], a, f)
                        u2[k] = un[k]  # out from the news day, whenever the add comes
                        V.append(self.week_vec(keys + [a], {**start, a: f}, u2))
                        P.append(pen.get(x, 0) - self._credit(pen, a) if x != k else 0)  # B21: net past this week; in k's own spot he's only borrowing it
                if V:
                    p = h * (REPORTED / HAZARD if self._clear(k, d) else 1) * (1 if i == len(games) - 1 else 1 - ONE_GAME)
                    ev.append((d, p, float((100 * (self._wscore(odds(np.array(V))) - s) - np.array(P)).max())))
        v = 0.0
        for d in sorted({e[0] for e in ev}, reverse=True):
            stay, add = 1.0, 0.0
            for g, p in sorted(((g, p) for x, p, g in ev if x == d and g > v), reverse=True):
                add, stay = add + stay * p * (g - v), stay * (1 - p)
            v += add
        return v

    def _plan(self, keys, cands, drops, odds, s0, n, ends=None, hold=True, first=None, start=None, block=(), pen=None):
        """Streams for the adds left (Q11): up to n moves, each the best (add, drop, day) on top of the ones before
        (_timed): a drop is one of `drops` or a streamer added earlier in the plan, so a later stream can replace an
        earlier one once his games are used. Stops when the next one adds under 0.1, and the last add only goes on a
        move that beats keeping it for late news (_reserve(), M17). -> (moves, start, until, news): each
        move's day, add, drop and gain, in day order (Q13: each gain recounted on top of the days before, so one can
        come out under 0.1; the total stays); start / until for starts(); news: {worth: the kept add's value, move:
        the last add's best move, kept}, None when the plan stops before its last add or hold is off (no weekly cap).
        ends: players cut for ones back from IL slots (_week_roster): each can still be a stream's drop, the stream then
        cut in his place (end: that day). first: (add, drop) the plan must open with (this_week()'s other paths).
        start: your players back from IL slots' first days (B17, _week_side); block: days no add goes through (B20).
        pen (B21, _charges): {drop: what dropping him costs past this week, add: what holding him gives back}; each move is
        picked, and has to clear 0.1, net of it (a streamer added earlier costs the season nothing); gains stay this week's."""
        pen = pen or {}
        net = lambda g, a, d: g - pen.get(d, 0) + self._credit(pen, a)
        ends0 = ends = dict(ends or {})
        st0 = dict(start or {})
        start, until, moves, keys, base, prev, news = dict(st0), dict(ends), [], list(keys), list(keys), s0, None
        for i in range(n):
            best, dr = None, [x for x in [*drops, *(k for k in start if k not in st0)] if x not in until or x in ends]
            for a in ([first[0]] if first and not i else [x for x in cands if x not in keys]):
                for d in ([first[1]] if first and not i else dr):
                    g, s, st, un = self._timed(keys, a, [d], odds, s0, start, until, ends, block)
                    if best is None or net(g, a, d) > net(best[0], *best[4:]) + 1e-9:
                        best = (g, s, st, un, a, d)
            if best is None or net(best[0], *best[4:]) < 0.1:
                break
            if hold and i == n - 1:  # the last add: spend it only on a move worth more than keeping it for late news
                r = self._reserve(keys, cands, dr, odds, start, until, ends, block, pen)
                news = {"worth": r, "move": {"day": best[1], "add": best[4], "drop": best[5], "gain": best[0]},
                        "kept": net(best[0], *best[4:]) < r}
                if news["kept"]:
                    break
            g, s, start, until, a, d = best
            keys.append(a)
            s0 += g / 100
            ends = {**{k: x for k, x in ends.items() if k != d}, **({a: ends[d]} if d in ends else {})}
            moves.append({"day": s, "add": a, "drop": d, "gain": g, "end": until.get(a), "order": i})
        moves.sort(key=lambda x: x["day"])
        for i, x in enumerate(moves):
            done = moves[:i + 1]
            s = float(self._wscore(odds(self.week_vec(base + [y["add"] for y in done], {**st0, **{y["add"]: y["day"] for y in done}},
                                                     {**ends0, **{y["add"]: y["end"] for y in done if y["end"]},
                                                      **{y["drop"]: until[y["drop"]] for y in done}}))))
            x["gain"], prev = 100 * (s - prev), s
        return moves, start, until, news

    def _fills(self, odds, punt=(), on=None, n=10, pen=None):
        """B18 (Martin, Nov 17: "walker kessler js got injured short term ... i needa pick up smo short term"): adds
        into your open active spot, no drop, best first on this week's win %: [{a, day, gain, win, lc, side, then}].
        Each is scored on the league after it (lc, _copy): the open spot was your parked player's on his return
        (_week_mine: nobody cut), and with it filled he's B17's choice there (in on a day for a cut, or left parked),
        so the add and the player back never share the spot. side: lc's (keys, start, until) with the add in from his
        best day (the earliest on a tie; from his claim; not on a day lc blocks adds, B20); then:
        who's cut for each player back on lc, [{back, day, cut} or {back, parked}]. on: earlier fills' days (a second
        open spot). odds: _matchup()'s. The n best by the add alone on today's league (pen: with next week's worth) are tried.
        ponytail: the cut for the player back is today's il_plan() on lc, decided before any later stream"""
        me, gone = self.me, self._dropped()
        fas = [k for k in self.fa if self.meta.get(k, {}).get("status", "") not in OUT and k not in gone]
        # Dec 28: players stuck in IL slots take the open spots first (_drop_pick's count): with Ingram and Collins due out
        # of theirs and one spot open, "Stirtz, no drop" was a 14th active player, and each try reran Who to drop (19 s)
        if self._room(me) + len(self._parkable(len(st := self._stuck()))) * bool(st) <= len(st) or not fas:
            return []
        mine, st0, ends = self._week_side(me, punt)
        st0, name = {**st0, **(on or {})}, lambda k: self.p.at[k, "PLAYER_NAME"]
        s0 = float(self._wscore(odds(self.week_vec(mine, st0, ends))))
        quick = self._wscore(odds(np.array([self.week_vec(mine + [a], {**st0, **self._clears(a)}, ends) for a in fas])))
        quick = quick + np.array([(pen or {}).get(a, 0) for a in fas]) / 100
        out = []
        for a in [fas[i] for i in np.argsort(-quick)[:n]]:
            lc = self._copy({me: self.rosters[me] + [a]}, [k for k in self.fa if k != a])
            (ks, st, un), mw = lc._week_side(me, punt), lc._week_mine(punt)
            first = max(self.today, self.matchup.get("from", ""), self._clears(a).get(a, ""),
                        *([shift(self.today, 1)] if any(self._locked(k) for k in self.parks) else []))  # parked from tomorrow
            best = None  # B20: not on a day lc's player back from an IL slot blocks adds (_week_mine)
            for d in [x for x in self._can_add(self.game_days(a, self.week_end, first) or [first], first,
                                                self._claim_block(a, mw["block"])) if x <= self.week_end]:
                side = (ks, {**st, **(on or {}), a: d}, un)
                p = odds(lc.week_vec(*side))
                if best is None or float(lc._wscore(p)) > best[0] + 1e-9:
                    best = (float(lc._wscore(p)), d, side, p)
            if best:
                s, d, side, p = best
                out.append({"a": a, "day": d, "gain": 100 * (s - s0), "lc": lc, "side": side,
                            "win": round(100 * float(match_prob(p, self.cats, WEEK_LOAD)), 1),
                            "then": [{"back": name(h["player"]), "parked": True} if h["parked"] else
                                     {"back": name(h["player"]), "day": h["day"], "cut": name(h["cut"])} for h in mw["held"]]})
        return sorted(out, key=lambda x: -x["gain"])

    def _bases(self, punt=()):
        """B20: the rosters This week's deep search starts from, [(keys, start, until, block, activate)]: first the week
        as _week_mine() counts it (activate None), then, with one of yours back from an IL slot weighed (B17's `held`),
        every other way to have him: left parked (no add from _back_day() on), or in on any day from _back_day(), not
        only his game days, since activating him sooner ends the add block sooner (no add between), for that day's cut
        (B17's rule: the fewest games left from then, then the weakest). activate: {player, parked} or {player, day,
        cut}. One stuck in an IL slot (Who to drop's pick, Q30): the swap on every other day left (_swap()), so an add worth
        more than the games waiting keeps can win. Two weighed: the first base only.
        ponytail: two players back the same week aren't varied together"""
        if (key := ("bases", tuple(punt))) in self._dropc:
            return self._dropc[key]
        mw, (k0, s0, u0) = self._week_mine(punt), self._week_side(self.me, punt)
        out = [(k0, s0, u0, mw["block"], None)]
        if len(mw["held"]) == 1 and not self._drop_pick(punt):
            h = mw["held"][0]
            q, on, off = h["player"], self._back_day(h["player"]), self._tag_off(h["player"])
            kb, sb, ub = [k for k in k0 if k != q], {k: v for k, v in s0.items() if k != q}, dict(u0)
            if not h["parked"]:
                ub.pop(h["cut"], None)
            cut, ev = (self._il_cut(punt) or ((), ()))[1], self.effective(punt)
            cuts = [k for k in self._playing(self.rosters[self.me]) if k in cut]
            if not h["parked"]:
                out.append((kb, sb, ub, frozenset(span(off, self.week_end)), {"player": q, "parked": True}))
            for d in span(on, self.week_end):
                if d != h["day"] or h["parked"]:
                    c = min(cuts, key=lambda k: (len(self.game_days(k, self.week_end, d)), ev[k]))
                    out.append(([*kb, q], {**sb, q: d}, {**ub, c: max(shift(d, -1), shift(self._move_day([c]), -1))},
                                frozenset(span(off, shift(d, -1))), {"player": q, "day": d, "cut": c}))
        elif not mw["held"] and (pk := self._drop_pick(punt)) and len(pk[1]) == len(pk[2]) == 1 and self.sched:
            (c,), (q,) = pk[1:]
            for d in span(self._move_day([c]), self.week_end):
                if d != s0.get(q):
                    out.append(([*k0, *[q] * (q not in k0)], {**s0, q: d}, {**u0, c: shift(d, -1)}, frozenset(span(self.today, shift(d, -1))),
                                {"player": q, "day": d, "cut": c}))
        self._dropc[key] = out
        return out

    WAIVE = 3  # days a dropped player sits on waivers: 86 of 87 drops in the league's log, Nov 21 - Dec 21 (S5)

    def _back_risk(self, k):
        """The chance another team claims him off waivers before you get him back (S5): the league's own claims (A9d #10),
        6 of 20 waiver players rostered in 40%+ of Yahoo leagues, almost none under 20%; between, half of that."""
        o = self.meta.get(k, {}).get("owned")
        return 0.3 if o is None or o >= 40 else 0.15 if o >= 20 else 0.0

    @staticmethod
    def _return_side(base, moves, start, until):
        """week_vec()'s (keys, start, until) with moves [(day, add, drop)] on the base's keys, for a plan that may claim
        back one of yours it dropped (S5): he's one player with two stretches (Back), not two."""
        keys, start, until, off = list(base[0]), dict(start), dict(until), {d: shift(x, -1) for x, _, d in moves}
        for x, a, _ in moves:
            if a in off and a in base[0]:
                start[a] = Back(x, off[a], base[1].get(a))
                if until.get(a, "9999") < x:  # his first stretch's end, not a cut after he's back
                    del until[a]
            elif a not in keys:
                keys.append(a)
        return keys, start, until

    quit = staticmethod(lambda: False)  # the app's: True once a newer search or a changed roster makes this one's answer useless
    DEEP = 1000  # B20: the deep search's beam, plans kept at each number of adds (the oracle's best per count was the
                 # same at 1000 and 2000 on Nov 23)

    def _deep(self, bases, drops, fas, odds, n, width=None, seeds=(), pen=None):
        """B20 (Martin, Nov 23: "I don't mind if it takes longer to calculate as long as it finds the best options"):
        the week's plan by a beam search over whole plans, every free agent on every day, against _plan()'s greedy
        runs from 8 openings (which missed the best 3- and 4-add weeks by ~0.01 categories: they start with a one-game
        "bridge" streamer, Coulibaly for Missi the day after Missi's game, that ranks low as an opening).
        bases: [(keys, start, until, block, activate)] the rosters a plan can start from (_bases: each way to activate
        one of yours back from an IL slot); drops: who a stream may drop, besides the plan's own streamers; fas: who
        may be added; n: adds left; seeds: [(base, [(day, add, drop)])] plans every level keeps (the fast plan's), so
        the deep one never ends below it.
        Level k holds plans of k moves. A child adds (s, a, d) to a plan one level up: d one of drops or a streamer the
        plan added, not dropped yet; a anyone in fas not on the roster; s from the first day the move can be made
        (today or the matchup's first day, a's claim clearing, the day after d was added, tomorrow when d's game today
        has tipped: _timed's rule) through d's last day (`until`: the cut for a player back, or the stream before him
        in that spot, whose last day a takes, as _handoff does), not a day the base blocks adds (_week_mine), and a has
        a game from s to then. Days that split the games the same way (a's games, d's games before s) are one week:
        the earliest is kept. Each plan is scored as week_vec() does, day by day (one expected line per day's players
        with a game, cached: equal to week_vec to 1e-12), and the `width` best on _wscore go on.
        -> {k: [(share, base index, moves, start, until)] best first}: moves sorted (day, add, drop), the roster
        the base's keys plus the adds. pen (B21, _charges): {drop: what he costs past this week, add: what
        he gives back}; each plan is ranked and scored on its share net of them (/100: share, not win-% points).
        S5 (Martin, Dec 22: drop Kalkbrenner, stream his spot, "pick him back up on the 26 when he clears"): a child may
        also add one of yours the plan dropped, WAIVE days after, once."""
        pen = pen or {}
        # S5: one of yours claimed back costs the season only if another team gets him first
        back = {k: self._credit(pen, k) for k in pen}
        cost = lambda P: sum(pen.get(m[2], 0) - back.get(m[1], 0) for m in P) / 100
        width, END, today = width or self.DEEP, self.week_end, self.today
        D0, tom = max(today, self.matchup.get("from", "")), shift(today)
        days, zero, cache = span(D0, END), np.zeros(len(RAW)), {}
        val, ix, ramp, plays, subs, locked = self._value.to_dict(), self._ix, self._gm, self._plays, self._subs, self._locked
        every = {k for b in bases for k in b[0]} | set(fas) | set(drops)
        G = {k: tuple(self.game_days(k, END)) if k in ix else () for k in every}
        row = {k: self._pw[ix[k]] for k in every if k in ix}
        clr = {a: self._clears(a).get(a, "") for a in fas}
        hp = tuple(self._held(bases[0][0], {})) if D0 == today else ()  # today's starters in games under way (M18)

        pos = {k: ",".join(sorted(self._pos(k))) for k in every}

        def dv(x, ks):  # one day's expected line with ks (best first) having a game: starts(plays, ramp) @ _pw
            if (v := cache.get((x, ks))) is None:
                t = x == today
                p = [1.0 if t and locked(k) else plays(k, x) for k in ks]
                # all of them fit the slots: each starts whenever he plays (what _subs() gives then, without its search)
                w = p if len(ks) <= self.lineup and self._fit_n(tuple(sorted(pos[k] for k in ks))) == len(ks) else subs(list(ks), p)
                v = zero
                for k, y in zip(ks, w):
                    if y and not (t and locked(k)):
                        v = v + y * ramp.get((k, x), 1.0) * row[k]
                cache[x, ks] = v
            return v

        def state(b):
            keys, start, until = bases[b][:3]
            L = {}
            for k in sorted((k for k in keys if k in ix), key=val.get, reverse=True):
                s, u = start.get(k), min(END, until.get(k, END))
                for g in G[k]:
                    if (s is None or g >= s) and g <= u:
                        L.setdefault(g, []).append(k)
            if hp:
                L[today] = [*hp, *L.get(today, ())]
            L = {x: tuple(v) for x, v in L.items()}
            return [b, (), frozenset(keys), dict(start), dict(until), {}, L, sum((dv(x, t) for x, t in L.items()), zero)]

        def change(st, s, a, d):  # the days the move changes: {day: players with a game then}, and the vector after
            _, _, _, start, until, _, L, vec = st
            to, sd = min(until.get(d, END), END), start.get(d)
            gd = {g for g in G[d] if (sd is None or g >= sd) and s <= g <= to}
            new = {}
            for x in sorted(gd | {g for g in G[a] if s <= g <= to}):
                old = L.get(x, ())
                t = tuple(k for k in old if k != d) if x in gd else old
                if a in row and s <= x <= to and x in G[a]:
                    i, va = len(hp) if x == today else 0, val[a]
                    while i < len(t) and val[t[i]] >= va:
                        i += 1
                    t = t[:i] + (a,) + t[i:]
                new[x] = t
                vec = vec + dv(x, t) - dv(x, old)
            return new, vec, to

        def apply(st, s, a, d):
            new, vec, to = change(st, s, a, d)
            b, P, keys, start, until, frm, L, _ = st
            sa = Back(s, until[a], start.get(a)) if a in keys else s  # S5: yours, back
            until = {k: v for k, v in {**until, d: shift(s, -1), a: to if to < END else None}.items() if v}
            return [b, tuple(sorted((*P, (s, a, d)))), keys | {a}, {**start, a: sa}, until, {**frm, a: s}, {**L, **new}, vec]

        # every free agent's games and line by day (his starts when everyone with a game fits the slots), for children
        # scored many at a time: a day where the roster with him fits the slots adds his line; a crowded one goes
        # through dv() (the bench maths)
        fas = [a for a in fas if a in row and G[a]]
        nd, fi = len(days), {a: i for i, a in enumerate(fas)}
        di, gm, C = {x: j for j, x in enumerate(days)}, np.zeros((len(fas), nd), bool), np.zeros((len(fas), nd, len(RAW)))
        for i, a in enumerate(fas):
            for g in G[a]:
                gm[i, di[g]], C[i, di[g]] = True, plays(a, g) * ramp.get((a, g), 1.0) * row[a]
        fst = np.array([di.get(f := max(D0, clr[a]), nd if f > END else 0) for a in fas])
        isc = np.array([clr[a] > today for a in fas], bool)  # on waivers: a claim
        kinds = sorted({pos[a] for a in fas})
        pa, bits = np.array([kinds.index(pos[a]) for a in fas], int), 1 << np.arange(nd)

        def ins(t, a, x):  # a into a day's players, best first (after today's held starters)
            i, va = len(hp) if x == today else 0, val[a]
            while i < len(t) and val[t[i]] >= va:
                i += 1
            return t[:i] + (a,) + t[i:]

        def kids(st):  # every child of a plan (one day per split of games) -> (their vectors, their moves)
            b, P, keys, start, until, frm, L, vec = st
            gone, free, V, M = {m[2] for m in P}, np.ones(len(fas), bool), [], []
            free[[fi[m[1]] for m in P if m[1] in fi]] = False
            for d in [*(x for x in drops if x not in gone), *(m[1] for m in P if m[1] not in gone)]:
                to, sd = min(until.get(d, END), END), start.get(d)
                lo = max(D0, tom if locked(d) else today, shift(frm[d]) if d in frm else D0)
                if lo > to:
                    continue
                j0, tx = di[lo], di[to]
                dg = {x for x in G[d] if (sd is None or x >= sd) and x <= to} if d in row else set()
                Rm, Dx, fit = {}, np.zeros((nd + 1, len(RAW))), np.zeros((nd, len(kinds)), bool)
                for j in range(j0, tx + 1):  # each day: his players without d, what losing d costs, who'd still fit
                    x = days[j]
                    old = L.get(x, ())
                    Rm[j] = t = tuple(k for k in old if k != d) if x in dg else old
                    if x in dg:
                        Dx[j] = dv(x, t) - dv(x, old)
                    if len(t) < self.lineup:
                        ps = [pos[k] for k in t]
                        fit[j] = [self._fit_n(tuple(sorted([*ps, q]))) == len(t) + 1 for q in kinds]
                Dx = np.cumsum(Dx[::-1], 0)[::-1]  # from day j through to
                was, wnb, crowd = np.full(len(fas), -1), np.full(len(fas), -1), {}
                for j in range(j0, tx + 1):
                    # a blocked day takes only claims clearing on it that could go in before (Q35, _claim_block)
                    sub = isc.any() and self._submit_by(days[j], bases[b][3]) is not None
                    if (shut := days[j] in bases[b][3]) and not sub:
                        continue
                    ga = gm[:, j:tx + 1]
                    packed, nb = ga @ bits[j:tx + 1], sum(x < days[j] for x in dg)  # his games from j by date, not by offset
                    ok = free & ((fst == j) & isc if shut else (fst <= j) & ~((fst == j) & isc & (not sub and bool(bases[b][3])))) & (packed > 0)
                    idx = np.flatnonzero(ok & ((packed != was) | (nb != wnb)))
                    was, wnb = np.where(ok, packed, was), np.where(ok, nb, wnb)
                    if not len(idx):
                        continue
                    on, S = ga[idx], fit[j:tx + 1][:, pa[idx]].T
                    delta = Dx[j] + np.einsum("fm,fmr->fr", on & S, C[idx, j:tx + 1])
                    for r, c in zip(*np.nonzero(on & ~S)):  # a crowded day: the bench maths (once a day and add)
                        if (q := (j + c, idx[r])) not in crowd:
                            x, a = days[j + c], fas[idx[r]]
                            crowd[q] = dv(x, ins(Rm[j + c], a, x)) - dv(x, Rm[j + c])
                        delta[r] += crowd[q]
                    V.append(vec + delta)
                    M += [(days[j], fas[i], d) for i in idx]
                for x0, _, y in P:  # S5: one of yours the plan dropped, off waivers again
                    if y not in bases[b][0] or y not in row or any(m[1] == y for m in P):
                        continue
                    splits = set()
                    for x in span(max(lo, shift(x0, self.WAIVE)), to):
                        sp = (tuple(g for g in G[y] if x <= g <= to), sum(g < x for g in dg))
                        if x in bases[b][3] or not sp[0] or sp in splits:
                            continue
                        splits.add(sp)
                        V.append(change(st, x, y, d)[1][None])
                        M.append((x, y, d))
            return (np.concatenate(V) if V else np.zeros((0, len(RAW)))), M

        score = lambda V: self._wscore(odds(np.asarray(V)))
        ranked = lambda L: [(float(x), st) for x, st in sorted(zip(score([st[-1] for st in L]) - np.array([cost(st[1]) for st in L]), L),
                                                               key=lambda r: -r[0])]
        level = [state(b) for b in range(len(bases))]
        out = {0: ranked(level)}
        seed = {}  # each seed's state after k of its moves (in day order)
        for b, ms in seeds:
            st = state(b)
            for k, m in enumerate(sorted(ms), 1):
                st = apply(st, *m)
                seed.setdefault(k, []).append(st)
        for k in range(1, n + 1):
            got, thr = {}, -np.inf  # {(base, moves): (share, parent, move)}: a plan reached from two parents is one
            for i, st in enumerate(level):
                if self.quit():
                    raise InterruptedError("a newer search took over")
                V, M = kids(st)
                if not M:
                    continue
                sc = score(V) - cost(st[1]) - np.array([pen.get(m[2], 0) - back.get(m[1], 0) for m in M]) / 100
                for j in np.flatnonzero(sc > thr):
                    key = (st[0], tuple(sorted((*st[1], M[j]))))
                    if key not in got:
                        got[key] = (float(sc[j]), i, M[j])
                if len(got) > 3 * width:
                    thr = np.partition(np.array([g[0] for g in got.values()]), -width)[-width]
                    got = {q: g for q, g in got.items() if g[0] >= thr}
            top = sorted(got.items(), key=lambda kv: -kv[1][0])[:width]
            have = {q for q, _ in top}
            level = [apply(level[i], *m) for _, (_, i, m) in top] + [st for st in seed.get(k, ()) if (st[0], st[1]) not in have]
            if not level:
                break
            out[k] = ranked(level)
            level = [st for _, st in out[k]]
        return {k: [(x, st[0], st[1], st[3], st[4]) for x, st in v] for k, v in out.items()}

    def _fill_fix(self, punt=()):
        """roster_check()'s fix for an open spot: the best add into it this week by name, with This week's chance to
        win before and after (_fills(), B18); None with no opponent, no adds left, or nobody worth 0.1."""
        opp, cap = self._opponent(None) if self.mode != "points" else None, self.adds()
        if not opp or (cap is not None and not cap["left"]):
            return None
        _, left, odds = self._matchup(opp, punt)
        f = self._fills(odds, punt)[:1]
        if not f or f[0]["gain"] < 0.1:
            return None
        day = "today" if f[0]["day"] == self.today else date.fromisoformat(f[0]["day"]).strftime("%A")
        now = round(100 * float(match_prob(odds(left[self.me]), self.cats, WEEK_LOAD)), 1)
        return (f"Add {self.names([f[0]['a']])[0]} {day}, no drop: {now}% to win this week goes to {f[0]['win']}%. "
                "The add plan lists the others.")

    def this_week(self, opp=None, punt=(), limit=5, keep=(), _on=None, weights=None, cats=(), choose=None, deep=False, adds=None,
                  pool=None, claims=True):
        """This week's matchup: totals so far + the rest of the week (week_vec; players in IL slots sit until they're
        back, then start in place of who's cut: _week_roster, M21) -> odds per
        category, the expected score, the chance to win more categories (win), a safe / chase / lost call per
        category, and streaming adds scored on this week's win % (_score; the 0.1 floor is display resolution).
        Games under way (M18): their starters' live lines are in the score so far, the rest of today fills around them,
        a move dropping one waits for tomorrow; tonight = today's NBA games under way, final and to come.
        opp defaults to the snapshot's opponent; with none, returns {"opponent": None, "teams": [...]} to pick from.
        keep (Martin, Nov 16: "i dont rlly wanna drop john collins need option to select that"): your players no stream
        or plan may drop; the drops are then the 3 cheapest of the rest (`drops`; `keep` = the kept ones on your roster).
        An open active spot (B18, _fills()): streams list the adds into it (`drop` None, `then`: who's cut when your
        parked player is back), and the plan opens with the best one, then runs on the league after it (this call
        again on that copy, `_on` = (the fills' days, adds spent) -> {plan, paths} only).
        weights (Q34, _leaning()): {category: weight}; streams, the plan, fills and Start / sit then favour those
        categories (`gain`s are on the weighted share, `weights` in the output says so); win, score and odds stay real.
        cats (Q32, Start / sit's Play for): those categories only, the rest weighted 0 (`goal` in the output); a stream's
        `win` and each row's and the plan's `cats` ({category: [odds now, after]}) stay real, so the cost shows.
        Every healthy free agent is timed; the plan picks from the best TIMED of them (2x with a lean or a goal).
        choose (Martin, Nov 17: pick how many adds to use): a path's `key` ("none" = no move): that path is the plan
        (`chosen` true, no late-news check: you picked it), else the model's pick. In an open-spot week a key starts with
        the fill, "<day> <name>>".
        adds (B20, Martin, Nov 23: "selecting how many adds I can use"): the best path with that many adds is the plan
        (the most there are, if fewer; 0 = no move), as choosing its key. deep (B20): the deep search (_deep(), ~15-20 s
        on the real league) builds the paths and the plan, from each way to activate your player back from an IL slot
        (_bases(): a path or plan on another way carries `activate`); `deep` in the output = its seconds.
        B21 (Martin, Nov 24): a stream's drop costs the season what he's worth over the best free agent you could hold
        instead, every week left (_surplus); streams, the plan and the deep search pick net of it (gains shown stay this
        week's), and the drops are the 3 who cost least (then the cheapest by _contrib). `drop_cost` = {name: that cost}.
        pool (Martin: "doesnt it make more sense to be able to pick who to drop"): the players a stream may drop, by name,
        in place of the model's 3: every one of them, charged nothing (your call), the rest of your roster never dropped
        (also for a player back from an IL slot, as `keep`); `picked` true in the output. Names no longer on your roster
        are left out (`pool_gone`), and with none of the pick left it's the model's 3 again.
        with_next() (Dec 31): streams, the plan and paths are picked on this week and next week together (_charges(), each
        path then scored exactly on who it leaves you with); `next` = next week as you stand {opponent, win, won, score}, on
        each stream, path and the plan after it. `gain`s stay this week's; a path's `net` is what it's picked on.
        `won` = expected categories won to 2 places, `seven` = the chance to win SWEEP or more.
        claims (Q38): False plays the week as if your pending claims clearing this week were withdrawn (_no_claims(): the
        adds they hold free from today), `claims_ignored` = [{add, clears}] in the output."""
        if self.mode == "points":
            raise KeyError("This week needs a category league")
        if pool and (gone := [n for n in pool if self.find(n, strict=False) not in self.rosters[self.me]]):
            # Dec 20 (Martin: "why it shows players i dont have"): picks you've since dropped are let go; none left: the model's 3
            pool = [n for n in pool if n not in gone] if len(gone) < len(pool) else None
            return {**self.this_week(opp, punt, limit, keep, _on, weights, cats, choose, deep, adds, pool, claims), "pool_gone": gone}
        if not claims and (nc := self._no_claims()):  # Q38: the week as if you withdrew your pending claims
            return {**nc.this_week(opp, punt, limit, keep, _on, weights, cats, choose, deep, adds, pool),
                    "claims_ignored": [{"add": self.p.at[a, "PLAYER_NAME"], "clears": c} for a, (_, c) in self._claims.items()
                                       if c <= self.week_end]}
        if claims and (wc := self._claimed) is not self:  # Dec 13: the claims come in on This week's copy only
            return wc.this_week(opp, punt, limit, keep, _on, weights, cats, choose, deep, adds, pool)
        if pool is not None:  # your pick (none: nobody): everyone else on your roster is kept, as keep does (B19 too)
            inn = {self.find(n) for n in pool}
            keep = list(dict.fromkeys([*keep, *(self.p.at[k, "PLAYER_NAME"] for k in self._playing(self.rosters[self.me]) if k not in inn)]))
        if goal := self.goal(cats, punt) if cats else []:  # Play for: a lean with the rest at 0
            w0 = {punts([c])[0]: x for c, x in (weights or {}).items()}
            out = self.this_week(opp, punt, limit, keep, _on, {c: w0.get(c, 1) if c in goal else 0 for c in self.cats}, choose=choose,
                                 deep=deep, adds=adds, pool=pool)
            if out.get("lineups") is not None and set(goal) != set(self.cats):  # Start / sit's Play for: the lineups for those categories
                lg = self._leaning(weights, {self.find(n) for n in keep})
                out["lineups"] = lg.start_sit(out["opponent"], punt, goal)
            return {**out, "goal": goal}
        never = {self.find(n) for n in keep}
        # B19: the list rules who's cut for a player back too (_il_cut), and Q34: category weights steer every pick,
        # so the whole week is built on a copy carrying both; its own copies (_fills) inherit them
        if (lg := self._leaning(weights, never)) is not self:
            return lg.this_week(opp, punt, limit, keep, _on, choose=choose, deep=deep, adds=adds, pool=pool)
        me, m, t0 = self.me, self.matchup, time.time()
        others = [t for t in self.rosters if t != me]
        opp = self._opponent(opp)
        if not opp:
            return {"opponent": None, "teams": others, "week_end": self.week_end}
        so_far, left, odds = self._matchup(opp, punt)
        play = lambda t: self._playing(self.rosters[t])
        wk = {t: self._week_side(t, punt) for t in (me, opp)}
        mine, st0, ends = wk[me]  # with players back from IL slots (from the day each comes in), and who's cut for them then
        mw = self._week_mine(punt)  # B17: who's left parked this week, and the days no add goes through then (B20)
        block = mw["block"]
        p = odds(left[me])
        if _on:  # B18: the league after an open-spot add, who plays from the day he's added
            st0 = {**st0, **_on[0]}
            wk[me], p = (mine, st0, ends), odds(self.week_vec(mine, st0, ends))
        win = float(match_prob(p, self.cats, WEEK_LOAD))  # M9: this week's categories move together

        # streams: each healthy free agent for whichever of your 3 cheapest healthy players (season win-% cost) helps most,
        # scored on the whole lineup since an add only counts on days he cracks your top `lineup`, each on his best day:
        # the drop plays until the day before (_timed). Each one is an add,
        # so with none left this week there are none; plan = the best way to spend the adds left (_plan)
        healthy = lambda ks: [k for k in ks if self.meta.get(k, {}).get("status", "") not in OUT]
        cut0 = self._going(punt)
        cost = self._contrib(me, [k for k in healthy(play(me)) if k not in never and k not in cut0], punt)
        gone = self._dropped()  # B20: yours on waivers, never offered back
        fas, cap, nx = [k for k in healthy(self.fa) if k not in gone], self.adds(), self._next_week()
        # B21: the 3 whose drop costs least past this week; yours when you pick them (pool)
        drops, sea, hold = self._charges(cost, fas, punt, pool is not None, nx)
        pen = {k: x for k in {**sea, **hold} if (x := sea.get(k, 0) + hold.get(k, 0))}
        nw = nx["worth"] if nx else lambda *_: 0.0
        nw0, net = nw(), lambda g, a, d: g - pen.get(d, 0) + self._credit(pen, a)

        def after(out=(), inn=()):  # next week with these moves made
            if not nx:
                return {}
            q = nx["odds"](out, inn)
            return {"next": {"win": round(100 * float(match_prob(q, self.cats, WEEK_LOAD)), 1), "won": round(float(q.sum()), 2)}}

        def tells(q):  # a week's odds as every row says them
            return {"win": round(100 * float(match_prob(q, self.cats, WEEK_LOAD)), 1), "won": round(float(q.sum()), 2),
                    "seven": round(100 * float(sweep_prob(q, self.cats, WEEK_LOAD)), 1),
                    "odds": [round(100 * float(x), 1) for x in q],
                    "score": [round(float(q.sum()), 1), round(len(self.cats) - float(q.sum()), 1)]}
        if _on and cap:
            cap = {**cap, "left": max(cap["left"] - _on[1], 0)}
        streams, plan, paths, name = [], None, [], lambda k: self.p.at[k, "PLAYER_NAME"]
        if drops and fas and (cap is None or cap["left"]):
            s0 = float(self._wscore(p))
            season0 = self.outlook(me, punt=punt)["win"]
            season = lambda out, inn: round(100 * (self.outlook(me, {me: self.vec(
                [k for k in self.rosters[me] if k not in out] + list(inn))}, punt)["win"] - season0), 1)
            # every healthy free agent is timed (Martin, Nov 17: "the point of streaming is to get specialized players for
            # specifically what i need"): ranked on being added today, the 10 kept missed Gafford for Huerter on Saturday,
            # 58.4% against the plan's 56.1%, his worth being a late add that keeps the drop's games. The plan's pool
            # (cands) is then the best on their timed gains
            timed = sorted(((*self._timed(mine, a, [d], odds, s0, st0, ends, ends, block), a, d) for a in fas for d in drops),
                           key=lambda x: -net(x[0], *x[4:]))  # B21: net of what it costs past this week
            cands = list(dict.fromkeys(x[4] for x in timed))[:max(limit, self.TIMED if self.lean is None else 2 * self.TIMED)]
            fills = self._fills(odds, punt, _on and _on[0], pen=hold)  # B18: an open spot takes an add with no drop
            for f in fills:
                f["net"] = f["gain"] + nw([], [f["a"]]) - nw0
            fills.sort(key=lambda f: -f["net"])
            fk, seen = {f["a"]: f for f in fills}, set()
            for g, s, st, un, a, d in sorted([*timed, *((f["gain"], f["day"], *f["side"][1:], f["a"], None) for f in fills)],
                                             key=lambda x: -(net(x[0], *x[4:]) if x[5] else fk[x[4]]["net"])):
                if (net(g, a, d) if d else fk[a]["net"]) < 0.1 or len(streams) == limit:
                    break
                if a not in seen:
                    seen.add(a)
                    c = self.starts(mine + [a] if d else fk[a]["side"][0], st, un)  # kept: the drop's starts before the add
                    q = odds(self.week_vec(mine + [a], st, un)) if d else odds(fk[a]["lc"].week_vec(*fk[a]["side"]))
                    streams.append({**self.player(a, punt), **({"games": c[a], "kept": c[d] if d else 0} if self.sched else {}),
                                    "gain": round(g, 1), "drop": d and name(d), "day": s, "season": season([d] * bool(d), [a]),
                                    **self._claim_note(a, block),  # Q35: put the claim in before he blocks it
                                    # Q32: what he gives, category by category (the odds now -> with him), and the real
                                    # chance to win after it, beside a gain that a lean or a goal weighs
                                    **{k: v for k, v in tells(q).items() if k in ("win", "won", "seven")}, **after([d] * bool(d), [a]),
                                    "cats": {c: [round(100 * float(x), 1), round(100 * float(y), 1)] for c, x, y in zip(self.cats, p, q)},
                                    **({} if d else {"then": fk[a]["then"]})})
            # every opening (Nov 13; Martin: "account for games and total number of pickups to win the week and all the
            # different paths"): _plan() takes the best single move first, which can block a better week (vs Shanghai
            # that day: Wagler for Collins on Sunday, then Hunter, 4.9 categories; Wagler for Gafford on Friday, Risacher
            # for him on Saturday, Hunter for Collins on Sunday, 5.1). So the plan is run from each of the 8 best first
            # moves, nothing held back, and the one that ends highest is the plan (then its last add against late news,
            # M17). paths: the week with no move, the best found with 1, 2, ... adds, and the next best other plans,
            # each with its games, expected score and chance to win the matchup
            fill = fills[0] if fills and fills[0]["net"] >= 0.1 else None
            n_left = 0 if fill else limit if cap is None else cap["left"]  # B18: with a fill the plan is built below
            ask = (choose, adds)
            if fill:
                choose = adds = None
            # every plan weighed, by key (base, {(add, drop, day)}): (base, its moves in day order, start, until).
            # Base 0 is the week as counted; the deep search's others activate a player back from an IL slot another
            # way (B20, _bases)
            bases, cand = [(mine, st0, ends, block, None)], {}
            act_name = lambda x: x and ({"name": name(x["player"]), "parked": True} if x.get("parked") else
                                        {"name": name(x["player"]), "day": x["day"], "for": name(x["cut"])})

            def held(b, pairs, un):  # (yours gone, adds held) once a plan's (add, drop)s are done; a spot cut for a player back stays his
                on = {a for a, _ in pairs if a not in un}
                return [d for _, d in pairs if d in bases[b][0] and d not in bases[b][2] and d not in on], [a for a in on if a not in bases[b][0]]

            def path(key, **kw):  # a plan as Every path shows it
                b, mv, st2, un3 = cand[key]
                pairs = [(x["add"], x["drop"]) for x in mv]
                end = held(b, pairs, un3)
                ks = list(dict.fromkeys(bases[b][0] + [x["add"] for x in mv]))
                q = odds(self.week_vec(ks, st2, un3))
                # B21: picked net of what its drops cost the season, plus what next week makes of who's left
                risk = lambda a: self._back_risk(a) if a in bases[b][0] else 0
                past = nw(*end) - nw0 - sum(sea.get(d, 0) - sea.get(a, 0) * (1 - risk(a)) + hold.get(a, 0) * risk(a) for a, d in pairs)
                share = float(self._wscore(q)) + past / 100
                return {"adds": len(mv), "gain": round(100 * (float(self._wscore(q)) - s0), 1), "share": share, "net": round(100 * (share - s0), 2),
                        **tells(q), **after(*end),
                        "moves": [{"day": x["day"], "add": name(x["add"]), "drop": name(x["drop"]), **({"back": True} if x["add"] in bases[b][0] else {})} for x in mv],
                        **({"games": sum(self.starts(ks, st2, un3).values())} if self.sched else {}),
                        **({"activate": act_name(bases[b][4])} if b else {}), **kw}

            def regain(key):  # its moves with each gain on top of the days before (Q13), from its base's week
                b, mv, st2, un3 = cand[key]
                kb, sb, ub = bases[b][:3]
                prev, out = float(self._wscore(odds(self.week_vec(kb, sb, ub)))), []
                for i, x in enumerate(mv):
                    done = mv[:i + 1]
                    q = self.week_vec(*self._return_side((kb, sb), [(y["day"], y["add"], y["drop"]) for y in done],
                                      {**sb, **{y["add"]: y["day"] for y in done}},
                                      {**ub, **{y["drop"]: un3.get(y["drop"], shift(y["day"], -1)) for y in done}, **{y["add"]: y["end"] for y in done if y["end"]}}))
                    s = float(self._wscore(odds(q)))
                    out.append({**x, "gain": 100 * (s - prev)})
                    prev = s
                return out

            found, full = {}, []  # {key: path}, each opening's whole plan
            for _, _, _, _, a, d in timed[:8]:
                mv, _, un2, _ = self._plan(mine, cands, drops, odds, s0, n_left, ends, False, (a, d), st0, block, pen)
                for k in range(1, len(mv) + 1):
                    part = sorted((x for x in mv if x["order"] < k), key=lambda x: (x["day"], x["order"]))
                    key = (0, frozenset((x["add"], x["drop"], x["day"]) for x in part))
                    if key not in cand:
                        cand[key] = (0, part, {**st0, **{x["add"]: x["day"] for x in part}},
                                     {**ends, **{x["add"]: x["end"] for x in part if x["end"]}, **{x["drop"]: un2[x["drop"]] for x in part}})
                        found[key] = path(key)
                    if k == len(mv):
                        full.append(((a, d), key))
            if deep and n_left:
                # B20: the deep search, seeded with every plan above, from each way to have a player back from an IL slot
                bases = bases if _on else self._bases(punt)
                dres = self._deep(bases, drops, fas, odds, n_left,
                                  seeds=[(0, [(x["day"], x["add"], x["drop"]) for x in c[1]]) for c in cand.values()], pen=pen)
                if nx:  # the search adds up each player's next week; every plan it kept, on the roster it really leaves
                    fix = lambda b, P, un: nw(*held(b, [(a, d) for _, a, d in P], un)) - nw0 - sum(hold.get(a, 0) - hold.get(d, 0) for _, a, d in P)
                    dres = {k: sorted(((x + fix(b, P, un) / 100, b, P, st2, un) for x, b, P, st2, un in L), key=lambda r: -r[0]) for k, L in dres.items()}
                found, best = {}, {}
                for k, L in dres.items():
                    seen = set()  # two plans with the same players on the same days are one week (two drops swapped)
                    for _, b, P, st2, un3 in L:
                        if len(seen) == (1 if k < max(dres) else 4):
                            break
                        if (sig := frozenset((g, x) for x in [*bases[b][0], *(m[1] for m in P)] for g in
                                             self.game_days(x, min(self.week_end, un3.get(x, "9999")), st2.get(x)))) in seen:
                            continue
                        seen.add(sig)
                        key, u, mv = (b, frozenset((a, d, x) for x, a, d in P)), dict(bases[b][2]), []
                        for j, (x, a, d) in enumerate(P):  # day order; `end`: the cut day a stream inherits, as _plan() sets it
                            to = min(u.get(d, self.week_end), self.week_end)
                            mv.append({"day": x, "add": a, "drop": d, "end": to if to < self.week_end else None, "order": j})
                            u[d] = shift(x, -1)
                            u.pop(a, None)  # S5: one of yours back
                            if to < self.week_end:
                                u[a] = to
                        cand[key] = (b, mv, st2, un3)
                        found[key] = path(key)
                        best.setdefault(k, key)
                found.pop(best[0], None)
                full = [(None, key) for key in found if found[key]["adds"] == max(dres)]
                # the plan: the best count of adds, one fewer while the last adds under 0.1, and its last add against
                # late news (M17): kept unless the best plan with it beats the best one add short by more than that's worth
                sh = {k: dres[k][0][0] for k in best}
                n = max(sh, key=lambda k: (sh[k], -k))
                while n and 100 * (sh[n] - sh[n - 1]) < 0.1:
                    n -= 1
                news = None
                if n and cap is not None and n == n_left:
                    _, b0, P0, st2, un3 = dres[n - 1][0]
                    gone0 = {x[2] for x in P0}
                    avail = [x for x in [*drops, *(x[1] for x in P0)] if x not in gone0]
                    r = self._reserve(list(dict.fromkeys(bases[b0][0] + [x[1] for x in P0])), cands, avail, odds, st2, un3,
                                      {x: un3[x] for x in avail if x in un3}, bases[b0][3], pen)
                    ext = next((P for _, b, P, *_ in dres[n] if b == b0 and set(P0) < set(P)), None)  # the best with one more
                    last = cand[best[n]][1][-1]
                    mvx = next(iter(set(ext) - set(P0))) if ext else (last["day"], last["add"], last["drop"])
                    xs = next(x for x, b, P, *_ in dres[n] if P == ext) if ext else sh[n]
                    news = {"worth": r, "kept": 100 * (sh[n] - sh[n - 1]) < r,
                            "move": {"day": mvx[0], "add": mvx[1], "drop": mvx[2], "gain": 100 * (xs - sh[n - 1])}}
                    if news["kept"]:
                        n -= 1
                top_key = best.get(n) if n else None
            else:
                top = max(full, key=lambda x: found[x[1]]["share"], default=None)
                moves, st, un, news = self._plan(mine, cands, drops, odds, s0, n_left, ends, cap is not None, top and top[0], st0, block, pen)
                top_key = (0, frozenset((x["add"], x["drop"], x["day"]) for x in moves))
                if moves and top_key not in cand:
                    cand[top_key] = (0, moves, st, un)
                    found[top_key] = path(top_key)

            def keyed(key):
                b, fs = key
                x = act_name(bases[b][4]) if b else None
                return "; ".join([*sorted(f"{d} {name(a)}>{name(y)}" for a, y, d in fs),
                                  *([f"park {x['name']}" if x.get("parked") else f"activate {x['day']} {x['name']}>{x['for']}"] if x else [])]) or "none"
            if choose and choose != "none" and not deep and not any(keyed(k) == choose for k in cand):
                # Dec 21: a pick from the deep search, replayed from its key (~2 s, not the search again)
                acts, mv, st2 = [], [], None
                for part in choose.split("; "):
                    if hit := re.fullmatch(r"(\d{4}-\d\d-\d\d) (.+)>(.+)", part):
                        mv.append((hit[1], self.find(hit[2], strict=False), self.find(hit[3], strict=False)))
                    else:
                        acts.append(part)
                bs = self._bases(punt) if acts else bases
                b = next((i for i, x in enumerate(bs) if (i > 0) == bool(acts) and (not acts or (y := act_name(x[4])) and acts == [
                    f"park {y['name']}" if y.get("parked") else f"activate {y['day']} {y['name']}>{y['for']}"])), None)
                own, plan_mv = set(bs[b][0]) if b is not None else set(), []
                if b is not None and len(mv) <= n_left and all(x >= self.today and (a in fas or a in drops and any(
                        d2 == a and x >= shift(x2, self.WAIVE) for x2, _, d2 in mv)) for x, a, _ in mv):
                    st2, u = dict(bs[b][1]), dict(bs[b][2])
                    for j, (x, a, d) in enumerate(mv):
                        if d not in own:
                            plan_mv = None
                            break
                        to = min(u.get(d, self.week_end), self.week_end)
                        plan_mv.append({"day": x, "add": a, "drop": d, "end": to if to < self.week_end else None, "order": j})
                        st2[a] = Back(x, u.pop(a), bs[b][1].get(a)) if a in bs[b][0] else x  # S5
                        own, u[d] = own - {d} | {a}, shift(x, -1)
                        if to < self.week_end:
                            u[a] = to
                    if plan_mv:
                        bases = bs
                        key = (b, frozenset((a, d, x) for x, a, d in mv))
                        cand[key] = (b, plan_mv, st2, u)
                        found[key] = path(key)
            by_n = {}
            for key, x in found.items():
                if x["adds"] not in by_n or x["share"] > found[by_n[x["adds"]]]["share"]:
                    by_n[x["adds"]] = key
            if adds is not None and choose is None:  # B20: how many adds to use: the best path with that many
                choose = keyed(by_n[max((k for k in by_n if k <= adds), default=0)]) if adds and by_n else "none"
            mine_k = next((k for k in [(0, frozenset()), *cand] if choose and keyed(k) == choose), None)
            if mine_k is not None:  # your pick: the plan is that path
                top_key, news = mine_k, None
            pb = top_key[0] if top_key and top_key in cand else 0
            if top_key in cand and (mine_k is not None or deep):
                moves = regain(top_key)
                _, _, st, un = cand[top_key]
            elif mine_k is not None or (deep and n_left):
                moves, st, un = [], st0, ends
            if moves or news:
                own = set(bases[pb][0])
                g = self.starts(list(dict.fromkeys(bases[pb][0] + [x["add"] for x in moves])), st, un)
                for x in moves:  # S5: one of yours back: the starts of each stretch
                    if x["add"] in own:
                        a = x["add"]
                        b4 = self.starts(list(dict.fromkeys(bases[pb][0] + [y["add"] for y in moves])), {**st, a: st[a].first or ""}, {**un, a: st[a].off})[a]
                        g[a, "back"], g[a] = g[a] - b4, b4
                kept = [x["add"] for x in moves if x["add"] not in un]
                plan = {"moves": [{**x, "add": name(x["add"]), "drop": name(x["drop"]), "gain": round(x["gain"], 1),
                                   **({"back": True, "claim": shift(next(y["day"] for y in moves if y["drop"] == x["add"]), self.WAIVE)}
                                      if x["add"] in own else self._claim_note(x["add"], bases[pb][3])),
                                   **({"games": g[(x["add"], "back") if x["add"] in own else x["add"]], "kept": g[x["drop"]]} if self.sched else {})} for x in moves],
                        "gain": round(sum(x["gain"] for x in moves), 1), "keep": [name(k) for k in kept],
                        "season": season([x["drop"] for x in moves if x["drop"] in drops], kept),
                        # the last add kept for late news (M17) unless its move beats what that's worth
                        "news": news and {"worth": round(news["worth"], 1), "kept": news["kept"],
                                          "move": {**news["move"], "add": name(news["move"]["add"]),
                                                   "drop": name(news["move"]["drop"]), "gain": round(news["move"]["gain"], 1)}}}
                if pb:  # B20: this plan activates your player back from an IL slot another way than This week counts him
                    sb = float(self._wscore(odds(self.week_vec(*bases[pb][:3]))))
                    plan["activate"] = {**act_name(bases[pb][4]), "gain": round(100 * (sb - s0), 1)}
                    plan["gain"] = round(plan["gain"] + plan["activate"]["gain"], 1)
            if not fill:
                picked = top_key if moves else (0, frozenset())
                rows = [by_n[k] for k in sorted(by_n)]
                rows += [key for key in dict.fromkeys(k for _, k in sorted(full, key=lambda x: -found[x[1]]["share"])) if key not in rows][:3]
                if picked[1] and picked not in rows:
                    rows.append(picked)
                    found.setdefault(picked, path(picked))
                zero = odds(self.week_vec(*wk[me]))
                paths = [{"adds": 0, "gain": 0.0, "net": 0.0, "moves": [], **tells(zero), **after(),
                          **({"games": sum(self.starts(*wk[me]).values())} if self.sched else {}), **({} if picked[1] or pb else {"pick": True})},
                         *({k: v for k, v in {**found[key], **({"pick": True} if key == picked and (picked[1] or pb) else {})}.items() if k != "share"}
                           for key in rows)]
                for x, key in zip(paths, [(0, frozenset()), *rows]):
                    x["key"] = keyed(key)
            if fill:
                # B18: the plan opens with the best add into the open spot (no drop: it beat every swap here, +2.8 vs
                # +1.5 on Nov 17), then it's this week's plan on the league after it, one add spent. The last add
                # still has to beat keeping it for late news (M17).
                # ponytail: the fill always goes first; a swap-only week isn't weighed against it
                a, d, lc, side = fill["a"], fill["day"], fill["lc"], fill["side"]
                at = lambda L, q, sd, **kw: {**kw, **tells(q), **({"games": sum(L.starts(*sd).values())} if self.sched else {})}
                fm = {"day": d, "add": name(a), "drop": None}
                news = None
                if cap is not None and cap["left"] == 1:
                    r = self._reserve(mine, cands, drops, odds, st0, dict(ends), ends, block, pen)
                    news = {"worth": round(r, 1), "kept": fill["net"] < r, "move": {**fm, "gain": round(fill["gain"], 1)}}
                # Dec 28 (Martin: "why does it only let me check between 0 adn 1 adds??"): these paths had no key, so no
                # number of adds could be picked in an open-spot week: the fill's key, then the rest's on the league after it
                (choose, adds), fk = ask, f"{d} {name(a)}>"
                if adds is not None and (choose or adds < 1):
                    choose, adds = choose or "none", None
                rest = None if choose in (None, "none") else "none" if choose == fk else choose[len(fk) + 2:] if choose.startswith(fk + "; ") else None
                if choose == "none" or rest or adds:  # your pick: no late-news check
                    news = None
                kept = choose == "none" or bool(news and news["kept"])
                sub = {"plan": None, "paths": []} if kept else lc.this_week(
                    opp, punt, limit, keep, _on=({**(_on[0] if _on else {}), a: d}, (_on[1] if _on else 0) + 1), deep=deep, pool=pool,
                    choose=rest, adds=adds and adds - 1)
                sp, pp = sub["plan"] or {"moves": [], "gain": 0, "keep": [], "season": 0, "news": None}, sub["paths"]
                later = [{**x, "order": x["order"] + 1} for x in sp["moves"]]
                out = next((x for x in later if x["drop"] == name(a)), None)  # a later stream takes his place
                first = {**fm, "gain": round(fill["gain"], 1), "end": side[2].get(a), "order": 0, "then": fill["then"],
                         **self._claim_note(a, block),
                         **({"games": out["kept"] if out else lc.starts(*side)[a], "kept": 0} if self.sched else {})}
                plan = {"moves": [] if kept else sorted([first, *later], key=lambda x: x["day"]),
                        "gain": 0.0 if kept else round(fill["gain"] + sp["gain"], 1),
                        "keep": [] if kept else [name(a)] * (not out and a not in side[2]) + sp["keep"],
                        "season": 0.0 if kept else round(season([], [a]) + sp["season"], 1), "news": news or sp["news"],
                        **({"activate": sp["activate"]} if sp.get("activate") else {})}
                zero = odds(self.week_vec(*wk[me]))
                paths = [at(self, zero, wk[me], adds=0, gain=0.0, net=0.0, moves=[], key="none", **after(), **({"pick": True} if kept else {})),
                         at(lc, odds(lc.week_vec(*side)), side, adds=1, gain=round(fill["gain"], 1), net=round(fill["net"], 2), moves=[fm], key=fk, **after([], [a]),
                            **({"pick": True} if not kept and not later else {})),
                         *({**x, "adds": x["adds"] + 1, "gain": round(x["gain"] + fill["gain"], 1), "net": round(x["net"] + fill["net"], 2), "key": f"{fk}; {x['key']}",
                            "moves": sorted([fm, *x["moves"]], key=lambda m: m["day"])} for x in pp[1:])]
                if adds:
                    choose = next((x["key"] for x in paths if x.get("pick")), None)
        if plan and (pk := next((x for x in paths if x.get("pick")), None)):  # Q32: what the plan gives, by category
            plan["cats"] = {c: [round(100 * float(x), 1), y] for c, x, y in zip(self.cats, p, pk["odds"])}
            plan.update({k: pk[k] for k in ("won", "seven", "next") if k in pk})
        if plan and not _on:  # Nov 23 (Martin: "where does it even say how he improves my team?"): each move's odds by
            # category on top of the moves before it in the table's (day) order, and the add kept for late news on all of them
            act = {"activate": plan["activate"]} if plan.get("activate") else {}  # B20: on top of activating him that way
            moves, ms, prev = [dict(x) for x in plan["moves"]], [], odds(self.week_vec(*self._plan_side(act, punt))) if act else p
            cats = lambda a, b: {c: [round(100 * float(x), 1), round(100 * float(y), 1)] for c, x, y in zip(self.cats, a, b)}
            for x in moves:
                ms.append(x)
                q = odds(self.week_vec(*self._plan_side({"moves": ms, **act}, punt)))
                x["cats"], prev = cats(prev, q), q
            plan["moves"] = moves
            if (plan.get("news") or {}).get("kept") and (nm := plan["news"].get("move")) and nm.get("add"):
                nm["cats"] = cats(prev, odds(self.week_vec(*self._plan_side({"moves": [*ms, nm], **act}, punt))))
        if _on:
            return {"plan": plan, "paths": paths}
        call = self._calls(p, punt)
        stuck, pairs = self._stuck(), {}  # who each one stuck in an IL slot is counted in for (Q29)
        if stuck:
            self._week_roster(me, punt, pairs)
        return {"opponent": opp, "teams": others, "week_end": self.week_end, "week_start": self.matchup.get("week_start"),
                **({"after": self.ended} if getattr(self, "ended", None) else {}),  # next_week(): the week that just ended
                "live": all(t in self._so_far() for t in (me, opp)),
                **({"yahoo_games": {"you": m["games"][me], "them": m["games"][opp]}}  # Yahoo's played / left, as set
                   if m.get("opponent") == opp and all(t in m.get("games", {}) for t in (me, opp)) else {}),
                **{k: v for k, v in tells(p).items() if k != "odds"},
                **({"next": {**{k: nx[k] for k in ("week", "start", "end", "opponent")}, **after()["next"]}} if nx else {}),
                # Dec 27 (Martin: "why does it keep telling me to sit jaxson hayes when i dont have him"): your roster, never
                # the suggested adds'; one counts here once it's made (on Yahoo, or picked with Use this on a move)
                "lineups": self.start_sit(opp, punt),
                **({"games": {t: sum(self.starts(*wk[x]).values()) for t, x in (("you", me), ("them", opp))}}
                   if self.sched else {}),
                "cats": {c: {"you": [total(so_far[me], c), total(so_far[me] + left[me], c)],
                             "them": [total(so_far[opp], c), total(so_far[opp] + left[opp], c)],
                             "odds": round(100 * float(x), 1), "call": call[c]} for c, x in zip(self.cats, p)},
                "today": max(self.today, m.get("from", "")), "adds": cap, "streams": streams, "plan": plan, "paths": paths,
                # Y5: their lineup habit, on their rest of the week: the share of their best lineups' starts they bank
                **({"habit": {"factor": round(h["f"], 3), "banked": round(100 * h["eff"], 1), "league": round(100 * h["league"], 1),
                              "days": h["days"]}} if (h := self.habit.get(opp)) and opp != me else {}),
                **({"chosen": True} if choose and any(x.get("pick") and x.get("key") == choose for x in paths) else {}),
                **({"deep": round(time.time() - t0, 1)} if deep else {}),  # B20: the deep search ran, in this many seconds
                **({} if self.lean is None else {"weights": {c: float(x) for c, x in zip(self.cats, self.lean) if x != 1}}),
                "drops": self.names(drops), "keep": self.names([k for k in self.rosters[me] if k in never]),
                # B21: what each drop costs the season (win-% points of one week, the plan's units); pool: you picked them
                "drop_cost": {self.p.at[k, "PLAYER_NAME"]: round(sea.get(k, 0.0), 1) for k in drops}, **({"picked": True} if pool is not None else {}),
                "roster": self.names([k for k in healthy(play(me)) if k not in cut0]),  # who the page offers to pick from (pool)
                # today's NBA games (M18): under way (tipped off), final, still to come; when the live scores were fetched
                **({"tonight": {"on": sum(s == 2 for _, s in self.tonight), "final": sum(s == 3 for _, s in self.tonight),
                                "to_come": sum(s == 1 for _, s in self.tonight),
                                "lineups": self.slot_day == self.today,  # B8: the snapshot's lineup counts (pulled today)
                                "fetched": (ft := (self.loaded or {}).get("live.json")) and
                                datetime.fromtimestamp(ft, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}}
                   if self.tonight and m.get("from", self.today) <= self.today else {}),
                # Q29: a player stuck in an IL slot (not IL-eligible: _stuck()) is counted in from his first game for who's cut,
                # a move you haven't made yet: the page says so
                "assumes": [{"in": name(q), "for": (c := pairs.get(q)) and name(c),
                             "from": mw["start"].get(q, self.today) if self._drop_pick(punt) else self._back_day(q)} for q in stuck if q in mine and ends.get(q, "9") >= self.today],
                # B17: each of your players due back from an IL slot this week, as counted: left parked (nobody cut) or
                # in on `day` for `for`; win: this week's chance that way, then the other way; games: the cut's from
                # that day and his, plays: his chance to play each of them. add_by: left parked, the last day an
                # add goes through (his tag drops once he plays, and Yahoo then blocks adds until he's moved)
                "held": [{"name": name(h["player"]), "parked": h["parked"], "day": h["day"], "for": name(h["cut"]),
                          "back": h["back"], "win": h["win"], "games": h["games"], "plays": h["plays"]} for h in mw["held"]],
                "add_by": mw["by"] and {"day": mw["by"]["day"], "player": name(mw["by"]["player"])},
                # B20: the days no add goes through, each while one of yours is healthy in an IL slot (parked, or until
                # the day he's counted in)
                "blocked": [{**b, "player": name(b["player"])} for b in mw["blocks"]],
                # Q35: your claims still pending on Yahoo, counted as they'll process; one with no drop takes the open
                # spot, so a player back from an IL slot (`returning`) comes in only with a drop until it clears
                "claims": [{"add": name(a), "drop": d and name(d), "clears": c,
                            **({"returning": [name(h["player"]) for h in mw["held"]]} if not d and mw["held"] else {})}
                           for a, (d, c) in self._claims.items()],
                # Nov 20: out in an active spot with an IL slot free, counted as moved there (_leaning): not done on Yahoo yet
                **({"parks": self.names(pa)} if (pa := self.parks or (self._drop_pick(punt) or (self,))[0].parks) else {}),
                # players back from IL slots this week (M21): from their first game, in place of who's cut after his last
                "back": {t: {"in": [{"name": name(k), "day": wk[x][1].get(k, g[0])} for k in wk[x][0] if k in self.il[x] and (g := self.game_days(k, self.week_end))],
                             "cut": [{"name": name(k), "last": d} for k, d in wk[x][2].items() if k not in wk[x][1]],
                             # their open spot's stream from tomorrow (M20), until a player back takes it
                             "stream": [{"name": name(k), "from": d, "until": wk[x][2].get(k)} for k, d in wk[x][1].items()]}
                         for t, x in (("you", me), ("them", opp))}}

    def _opponent(self, opp=None):
        """This week's opponent: opp, else the snapshot's (None when neither names one). KeyError for an unknown team."""
        opp = opp or self.matchup.get("opponent")
        others = [t for t in self.rosters if t != self.me]
        if opp and opp not in others:
            raise KeyError(f"Unknown opponent {opp}: pick one of {', '.join(others)}")
        return opp

    def _box_since(self, f):
        """Every box score line from day f through yesterday: the box scores, and the live ones for a game they don't
        have yet (M18: last night's late games). _so_far() and checks() (A9a)."""
        live, today = self.box[self.box.played], pd.Timestamp(self.today)
        g = live.iloc[:0] if self.logs is None else self.logs
        return pd.concat([g[(g.GAME_DATE >= f) & (g.GAME_DATE < today)],
                          live[(live.GAME_DATE >= f) & (live.GAME_DATE < today) & ~live.GAME_ID.isin(g.GAME_ID)]])

    def _so_far(self):
        """{team: this week's totals so far}, from every pairing in the snapshot (an opponent picked in the app has
        them too), {} once the snapshot's week is over. A snapshot from an earlier day misses the days from its `from`
        to yesterday: their box scores go on, each day's starters by _counted() (the snapshot's own day: its lineup,
        B8; a later one: the best active players), so the rest of the week can still start today; a game the box
        scores don't have yet comes from the live ones (M18: last night's late games). Today (M18), the live lines of
        the starters in games that have tipped off (_held: the same rule) go on as they're played, unless the
        snapshot's totals already hold today (`from`).
        ponytail: after the snapshot's day, the lineup a manager set by hand may have differed"""
        if self.rolled:
            return {}
        tot = {**{t: x for pr in self.snap.get("matchups", ()) for t, x in pr.get("totals", {}).items()},
               **self.matchup.get("totals", {})}
        f = self.matchup.get("from", self.today)
        if f > self.today:
            return tot
        g, today = self._box_since(f), pd.Timestamp(self.today)
        if self.held and len(g):  # games the pull's totals already hold (its day, its teams that had tipped)
            g = g[[not (str(d.date()) == self.held_day and self.nba.get(k) in self.held) for k, d in zip(g.key, g.GAME_DATE)]]
        now = self.box[self.box.GAME_DATE == today].set_index("key")
        for t in tot:
            on = self._playing(self.rosters.get(t, ()))
            for d, day in g[g.key.isin(on)].groupby("GAME_DATE"):
                got = day.set_index("key").loc[self._counted(t, day.key, d.date().isoformat()), RAW].sum()
                tot[t] = {**tot[t], **{s: float(tot[t].get(s, 0)) + float(got[s]) for s in RAW}}
            if held := [k for k in self._held(on) if k in now.index
                        and not (self.today == self.held_day and self.nba.get(k) in self.held)]:
                got = now.loc[held, RAW].sum()
                tot[t] = {**tot[t], **{s: float(tot[t].get(s, 0)) + float(got[s]) for s in RAW}}
        return tot

    def _matchup(self, opp, punt=()):
        """This week vs opp: ({team: totals so far}, {team: the rest of the week's, week_vec of its players this week
        (_week_side: players back from IL slots in for who's cut then, their open spot streamed, M20)},
        odds(v): your category odds with v as your rest of the week, any leading shape). A side with no totals so far
        zeroes both: the rest of the week alone, never your week against their nothing. Real odds, punts not conceded
        (Nov 6, Martin: Yahoo scores the matchup on every category, so a punted one you win still counts; TOV punted
        read 93.7 -> 92.2% with TOV at 0.2%). The punt still picks who's cut for a player back (_week_roster) and the
        season numbers."""
        so_far, them, odds = self._their_week(opp, punt)
        return so_far, {self.me: self.week_vec(*self._week_side(self.me, punt)), opp: them}, odds

    def _their_week(self, opp, punt=()):
        """_matchup() without your rest of the week: (totals so far, opp's rest of the week, odds(v)). drops() scores
        every cut against it, and your own side now reads drops()'s pick (_week_roster, Q30)."""
        me, tot = self.me, self._so_far()
        tot = tot if me in tot and opp in tot else {}
        so_far = {t: np.array([float(tot.get(t, {}).get(s, 0)) for s in RAW]) for t in (me, opp)}
        them = self._rest(opp, punt)  # their open spot streamed (M20), their lineup habit (Y5)
        return so_far, them, lambda v: cat_probs(v, them, self.cats, so_far[me], so_far[opp])

    def _week_plan(self, opp=None, punt=(), span=None, cats=(), bench=True):
        """Who starts each day this week vs opp for the most category wins (Q18). From per-game value's lineups, every
        one-game change (sit a starter, start a bench player who fits, swap the two) is scored on the week's odds
        (_matchup: real odds, a punted category counts like any) and the best one made while one helps, so a close
        category counts, a decided one doesn't, and a FG%, FT% or TO lead can be worth sitting someone for even with a slot open (bench=False: swaps only, the
        Schedule's lineups). cats: play for those categories only (the share of them won). span: a later matchup week
        (start, end) vs the team the season schedule pairs you with, on rest-of-season lines and no score yet.
        A day's value is its expected line with the plan's starters (dv): a bench player who doesn't fit next to them
        fills in for one who sits, best first (M19, _subs); one who'd fit with a slot open sits by choice.
        -> {opp, day: {date: players with a game, best first}, base / plan: {date: starters} on per-game value / here,
        one: {(date, player): that game's expected line, with the lift from teammates out that day, not the week's
        average}, dv(date, starters): that day's expected line, bump: {player: [(from, until, teammate out, MIN + RAW
        lift)]}, rate, fits, odds, goal, v0 / v: your rest of the week on each, now: goal of v, moves: the last round's
        changes [(date, sits, starts)], g: their goal}, None with no opponent or schedule.
        Today's starters in games that have tipped off (_held, M18) are set (lock: (date, player)): they hold their
        slots, count only the part of the game left here (their stats so far are in the score; _left(), Dec 6), no change moves them and nobody fills in
        for them.
        Today, once its Yahoo lineup is in (slot_day), starts from that lineup (yahoo: {today: its starters with a game},
        as set), and sitting or swapping someone in it has to gain SIT_MIN (Dec 23: it sat Podziemski for Collins for 0.0).
        An empty slot is filled when that helps at all, never by default (Dec 27, Martin: "shouldnt i be only focused on
        fg rn": it started Ball and Suggs in two empty slots, FG% 80.2 -> 77.0 with every other category decided).
        ponytail: a fill-in is counted whenever a starter sits, though one ruled out after the bench's game tipped off
        can't be replaced; one change at a time finds a local best, not every lineup's."""
        if self.mode == "points" or not self.sched:
            return None
        play = lambda t: [k for k in self._playing(self.rosters[t]) if k in self.p.index]
        if span:
            s, e = span
            wk = next((w for w in self.snap.get("schedule", ()) if w["start"] == s), {})
            if not (opp := next((t for pr in wk.get("matchups", ()) if self.me in pr for t in pr if t != self.me), None)):
                return None
            rate, line, days, mine = self.rate, self.p, lambda ks: self._days(ks, e, s), play(self.me)
        else:
            if not (opp := self._opponent(opp)):
                return None
            # players back from IL slots in, who's cut out then (M21, B17)
            mine, st, until = self._week_side(self.me, punt)
            rate, line, days = None, self.p_week, lambda ks: self._days(ks, self.week_end, st, until)
        zero = np.zeros(len(RAW))
        if span:
            ks = play(opp)  # their lines with the lift averaged over the season (they set their own lineups)
            g = dict(zip(ks, line.loc[ks, RAW].to_numpy(float)))
            theirs = sum((w * g[k] for d, x in days(ks).items() for k, w in zip(x, self._subs(x, [self._plays(k, d, rate) for k in x]))), zero)
            odds = lambda v: cat_probs(v, theirs, self.cats)  # real odds, as _matchup()
        else:
            _, _, odds = self._matchup(opp, punt)
        # a game each, with the lift from teammates out that day (self.lift) in place of the one `line` averages in
        day, avg = days(mine), self.ahead if span else self._boost(self.week_end)
        flat = dict(zip(mine, (line.loc[mine, RAW] - avg.reindex(mine, fill_value=0)[RAW]).to_numpy(float)))
        bump = collections.defaultdict(list)  # {player: [(from, until, who's out, MIN + RAW)]}
        for (k, j, a, b), x in zip(self.lift.index, self.lift[["MIN"] + RAW].to_numpy(float)):
            if k in flat:
                bump[k].append((a, b, j, x))
        # today's starters in games under way (_held, M18): set (they hold their slots: plays 1), their stats so far in
        # the score and the part of the game still to play here (_left(), Dec 6: it was a line of 0)
        lock = {(d, k) for d, ks in day.items() if d == self.today for k in ks if self._locked(k)}
        per = {(d, k): (self._left(k) if (d, k) in lock else 1.0) * self._gm.get((k, d), 1.0) * (  # back from missing games (B11), the opponent (D1)
               flat[k] + sum((x[1:] for a, b, _, x in bump[k] if a <= d < b), zero)) for d, ks in day.items() for k in ks}
        pl = {x: 1.0 if x in lock else self._plays(x[1], x[0], rate) for x in per}
        one = {x: pl[x] * per[x] for x in per}
        idx = [self.cats.index(c) for c in cats if c in self.cats and c not in punt]
        goal = (lambda p: p[..., idx].mean(-1)) if idx else self._wscore
        fit = {}

        def fits(ks):
            if (key := frozenset(ks)) not in fit:
                fit[key] = len(lineup(self.slots, [self._pos(k) for k in ks])) == len(ks) if self.slots else len(ks) <= self.lineup
            return fit[key]
        memo = {}

        def dv(d, on):  # the day's expected line with `on` (day order) starting and the bench who don't fit filling in
            if (key := (d, frozenset(on))) not in memo:
                ks = on + [k for k in day[d] if k not in on and not fits(on + [k])]
                memo[key] = sum((w * per[d, k] for k, w in zip(ks, self._subs(ks, [pl[d, k] for k in ks]))), zero)
            return memo[key]
        new = lambda d, j, k: [x for x in day[d] if x == k or (x != j and x in plan[d])]  # plan[d] after a change
        base = {d: self._lineup(ks) for d, ks in day.items()}
        plan, yahoo, t = dict(base), {}, self.today
        if not span and self.slot_day == t and t in day and (sl := self.slotted.get(self.me)):
            if set_ := [k for k in day[t] if (t, k) in lock or sl.get(k, "BN") not in BENCH]:  # nobody: not set yet (B14)
                yahoo, on = {t: set_}, set(self._lineup(set_))
                plan[t] = [k for k in day[t] if k in on]
        v0 = sum((dv(d, on) for d, on in base.items()), zero)
        v = sum((dv(d, on) for d, on in plan.items()), zero) if yahoo else v0
        now = float(goal(odds(v)))
        while True:
            moves = [(d, j, None) for d, on in plan.items() for j in on if (d, j) not in lock] if bench else []
            moves += [(d, j, k) for d, ks in day.items() for k in ks if k not in plan[d]
                      for j in [None, *plan[d]] if (d, j) not in lock and fits([x for x in plan[d] if x != j] + [k])]
            D = np.array([dv(d, new(d, j, k)) - dv(d, plan[d]) for d, j, k in moves]).reshape(-1, len(RAW))
            g = goal(odds(v + D)) if moves else np.zeros(0)
            least = np.array([SIT_MIN if d in yahoo and j else 1e-6 for d, j, _ in moves])
            if not moves or not (ok := g > now + least).any():
                break
            d, j, k = moves[i := int(np.where(ok, g - least, -np.inf).argmax())]  # - least: a plain start before a swap barely better
            plan[d] = new(d, j, k)
            v, now = v + D[i], float(g[i])
        return {"opp": opp, "day": day, "base": base, "plan": plan, "one": one, "dv": dv, "bump": bump, "rate": rate, "fits": fits,
                "odds": odds, "goal": goal, "v0": v0, "v": v, "now": now, "moves": moves, "g": g, "lock": lock, "yahoo": yahoo}

    def _plan_side(self, plan, punt=()):
        """Your rest of the week as week_vec()'s (keys, start, until) after a this_week() plan's moves (names), in day
        order: each add from his day (from his claim's), each drop until the day before (_handoff: one cut anyway for a
        player back hands the add his last day, and so on down the spot's chain of streams), an add with `end` cut then.
        None with no moves. B20: a move without `end` (the held late-news add) in that spot was played past the cut,
        14 active on Sunday; a claim dated before it clears played those days. The plan's own odds run on it; Start / sit
        doesn't (Dec 27: your roster only, never a suggested add).
        An open-spot fill (no drop) starts from the roster with it on (_fills()' copy): the player back from an IL slot
        whose spot it takes is then parked or in later for a cut, as the plan scored it (Dec 14, AI GM note: Rollins
        into LaMelo's spot had LaMelo back today here, 14 active for 13 spots in Start / sit)."""
        if not plan or not plan.get("moves") and not plan.get("activate"):
            return None
        keys, start, until = self._week_side(self.me, punt)
        if fill := [self.find(m["add"]) for m in plan.get("moves", ()) if m.get("add") and not m["drop"]]:
            lc = self._copy({self.me: self.rosters[self.me] + fill}, [k for k in self.fa if k not in fill])
            keys, start, until = lc._week_side(self.me, punt)
            keys = [k for k in keys if k not in fill]  # back in below, each from his day
        if act := plan.get("activate"):  # B20: a deep plan activating your player back from an IL slot another way
            keys, start, until = next((x[:3] for x in self._bases(punt)[1:] if self.names([x[4]["player"]])[0] == act["name"]
                                       and x[4].get("day") == act.get("day")), (keys, start, until))
        keys, start, ends, until = list(keys), dict(start), dict(until), dict(until)
        for m in sorted(plan.get("moves", ()), key=lambda m: (m["day"], m.get("order", 0))):
            a, d = self.find(m["add"]), m["drop"] and self.find(m["drop"])
            s = max(m["day"], self._clears(a).get(a, ""))  # B20: a claim (and its drop) goes through the day it clears
            if a in keys:  # S5: one of yours the plan dropped, claimed back
                start[a] = Back(s, until.pop(a, shift(s, -1)), start.get(a))
            else:
                keys, start[a] = keys + [a], s
            if d:
                until = self._handoff(until, ends, [d], a, s)
                if d in ends:  # B20: so a later stream in the spot cut for a player back is cut that day too
                    ends[a] = ends.pop(d)
            if m.get("end"):
                until[a] = m["end"]
        return keys, start, until

    def stream_board(self, opp=None, punt=(), keep=(), weights=None, cats=(), pool=None, unsure=()):
        """Every free agent with a game left this week, to browse (Dec 21, Martin: "i should be able to easily access and
        see a lot of stuff"): this_week()'s streams without the cut to the best 5, helpful or not, a choice per day he can
        be added. Same drops, season cost, claims, blocked days and timing (_timed()'s rules), so his best choice is that
        list's row (test_model). unsure: names whose news you're waiting for tonight: an add today must tip no earlier
        than the last of them, and today's drop can't have tipped before it (as if_tonight()).
        -> {win: now, days: [this week's days left], blocked: [days Yahoo takes no add], drops: who may go, adds, rows: best
        first [{name, nba, pos, status, listed, owned, line: per game, games: [{date, vs, at (today), plays %}], claim,
        opts: [{day, drop (None: the open spot), gain (points of the week's share), net (less the drop's season cost, and next week's change with with_next()), win,
        cats: {category: [odds now, after]}}] best first}]}; None without an opponent or schedule."""
        if self.mode == "points" or not self.sched or not (opp := self._opponent(opp)):
            return None
        if (wc := self._claimed) is not self:
            return wc.stream_board(opp, punt, keep, weights, cats, pool, unsure)
        me = self.me
        if pool:  # names since dropped are let go, as this_week()
            pool = [n for n in pool if self.find(n, strict=False) in self.rosters[me]] or None
        if pool is not None:
            inn = {self.find(n) for n in pool}
            keep = [*keep, *(self.p.at[k, "PLAYER_NAME"] for k in self._playing(self.rosters[me]) if k not in inn)]
        if goal := self.goal(cats, punt) if cats else []:
            w0 = {punts([c])[0]: x for c, x in (weights or {}).items()}
            weights = {c: w0.get(c, 1) if c in goal else 0 for c in self.cats}
        never = {self.find(n) for n in keep}
        if (lg := self._leaning(weights, never)) is not self:
            return lg.stream_board(opp, punt, self.names(never), pool=pool, unsure=unsure)
        name, d0, end = (lambda k: self.p.at[k, "PLAYER_NAME"]), self.today, self.week_end
        tip = {t: g["tip"] for g in self.live.values() if g["date"] == d0 for t in g["teams"]}
        at = lambda k: tip.get(self.nba.get(k), "")
        by = max((at(self.find(n)) for n in unsure), default="")
        clock = lambda iso: datetime.fromisoformat(iso).astimezone().strftime("%I:%M %p").lstrip("0")
        _, left, odds = self._matchup(opp, punt)
        mine, st0, ends = self._week_side(me, punt)
        block, p0 = self._week_mine(punt)["block"], odds(left[me])
        s0, healthy = float(self._wscore(p0)), lambda ks: [k for k in ks if self.meta.get(k, {}).get("status", "") not in OUT]
        cut0 = self._going(punt)
        cost = self._contrib(me, [k for k in healthy(self._playing(self.rosters[me])) if k not in never and k not in cut0], punt)
        gone, nx = self._dropped(), self._next_week()
        drops, sea, hold = self._charges(cost, [k for k in healthy(self.fa) if k not in gone], punt, pool is not None, nx)
        fills = {f["a"]: f for f in self._fills(odds, punt, None, pen=hold)}  # an open spot: no drop
        rows = []
        for a in (k for k in healthy(self.fa) if k not in gone):
            if not (gs := self.game_days(a, end)):
                continue
            best, clr = {}, self._clears(a).get(a)
            for d in drops:
                first = max(d0, self.matchup.get("from", ""), clr or "", self._move_day([d]))
                if by and first == d0 and (at(d) and at(d) < by or at(a) and at(a) < by):
                    first = shift(d0)  # locked by the time you know
                g = self.game_days(d, min(end, ends.get(d, "9999")), st0.get(d))
                days = sorted({x for x in gs if x >= first} | ({x} if g and first <= (x := shift(g[-1])) <= end else set()))
                for s in self._can_add(days, first, self._claim_block(a, block)) if first <= end and days else ():
                    p = odds(self.week_vec(mine + [a], {**st0, a: s}, self._handoff(ends, ends, [d], a, s)))
                    x = 100 * (float(self._wscore(p)) - s0)
                    c = sea.get(d, 0) + hold.get(d, 0) - hold.get(a, 0)
                    if s not in best or x - c > best[s][0] - best[s][1] + 1e-9:
                        best[s] = (x, c, d, p)
            if f := fills.get(a):
                best[f["day"]] = (f["gain"], (nx["worth"]() - nx["worth"]([], [a])) if nx else 0.0, None, odds(f["lc"].week_vec(*f["side"])))
            line, g0 = self.p_week.loc[a, RAW].to_numpy(float), self.gameday.get(a)
            m = self.meta.get(a, {})
            rows.append({"name": name(a), "nba": self.nba.get(a), "pos": m.get("pos", ""), "status": m.get("status", ""),
                         **({"listed": {"day": g0[0], "as": g0[2]}} if g0 else {}), "owned": m.get("owned"),
                         "line": {"MIN": round(float(self.p_week.at[a, "MIN"]), 1), **{c: total(line, c) for c in self.cats}},
                         "games": [{"date": x, "vs": self.opps.get(self.nba.get(a), {}).get(x), "plays": round(100 * self._plays(a, x)),
                                    **({"at": clock(at(a))} if x == d0 and at(a) else {})} for x in gs],
                         **({"claim": clr} if clr else {}),
                         "opts": [{"day": s, "drop": d and name(d), "gain": round(x, 1) + 0.0, "net": round(x - c, 1) + 0.0,
                                   "win": round(100 * float(match_prob(p, self.cats, WEEK_LOAD)), 1),
                                   "cats": {c_: [round(100 * float(u)), round(100 * float(v))] for c_, u, v in zip(self.cats, p0, p)}}
                                  for s, (x, c, d, p) in sorted(best.items(), key=lambda kv: (-(kv[1][0] - kv[1][1]), kv[0]))]})
        rows.sort(key=lambda r: -r["opts"][0]["net"] if r["opts"] else 99)
        return {"opponent": opp, "today": d0, "win": round(100 * float(match_prob(p0, self.cats, WEEK_LOAD)), 1), "days": span(d0, end),
                "blocked": sorted(x for x in span(d0, end) if x in block), "by": by and clock(by), "drops": self.names(drops),
                "adds": self.adds(), "cats": list(self.cats), "rows": rows}

    def start_sit(self, opp=None, punt=(), cats=(), weights=None):
        """This week's lineups (Q18): each day left with a game for you, who starts for the most category wins vs opp
        (_week_plan; cats: playing for those categories only) and who sits. in / out = who starts or sits only on this
        plan, against starting the best per-game values (yahoo: against the lineup set on Yahoo, today); bench = sits with a slot open he fits; why = the category odds
        that day's changes move; slots = [slot, starter]; options = each player with a game, the chance he plays (plays,
        %), what he gets from teammates out that day (lift: MIN, PTS, out: who, back when, term), and what changing his call does (flip:
        points of the goal, with = who he'd swap with, cats = a benched one's: {category: points of its odds} if he starts), locked: his game today has tipped off (M18: he keeps his slot,
        his stats are in the score so far). gain: win-% points over those lineups;
        cats: {category: [odds on per-game value's lineups, on these]} that move; goal / goal_gain: the categories
        played for and theirs. benched: [{name, why}] for each one sitting that day: no slot left (and which are open),
        or sat on purpose with one open. None with no opponent or schedule."""
        if (lg := self._leaning(weights)) is not self:  # Q34: lineups on the weighted share
            return lg.start_sit(opp, punt, cats)
        if not (r := self._week_plan(opp, punt, cats=cats)):
            return None
        odds, dv, fits, plan, base = r["odds"], r["dv"], r["fits"], r["plan"], r["base"]
        v0 = r["v0"] + sum(dv(d, on) - dv(d, base[d]) for d, on in r["yahoo"].items())
        base = {**base, **r["yahoo"]}  # today is measured against the lineup you've set
        name = lambda k: self.p.at[k, "PLAYER_NAME"]
        names = lambda ks: [name(k) for k in ks]
        p, p0 = odds(r["v"]), odds(v0)
        def lift(d, k):  # what he gets that day from teammates out (minutes, or shots without them): half a minute or point
            x = [(j, m) for a, b, j, m in r["bump"][k] if a <= d < b]
            t = sum((m for _, m in x), np.zeros(len(RAW) + 1))[[0, 1 + RAW.index("PTS")]]
            out = [{"name": name(j), "return": self.inj[j]["return"], **self._term(j)} for j, _ in x]
            return {"lift": {"MIN": round(float(t[0]), 1), "PTS": round(float(t[1]), 1), "out": out}} if t.max() >= 0.5 else {}
        def moved(d, k, j):  # the categories starting a benched k (over j) moves by half a point or more, biggest first
            on = [x for x in r["day"][d] if x == k or x != j and x in plan[d]]
            x = 100 * (odds(r["v"] - dv(d, plan[d]) + dv(d, on)) - p)
            return {c: round(float(v), 1) for v, c in sorted(zip(x, self.cats), key=lambda a: -abs(a[0])) if abs(v) >= 0.5}
        flip = {}  # (date, player): the best change of his call, (its goal, who it swaps him with)
        for (d, j, k), x in zip(r["moves"], r["g"]):
            for a, b in ((j, k), (k, j)):
                if a and x > flip.get((d, a), (-1,))[0]:
                    flip[d, a] = (float(x), b)
        flip.update({(d, k): (float(x), None) for (d, j, k), x in zip(r["moves"], r["g"]) if not j})  # a slot is open: no swap needed
        days = []
        for d, ks in sorted(r["day"].items()):
            on, was = plan[d], base[d]
            sit = [k for k in ks if k not in on]
            why = 100 * (p - odds(r["v"] - dv(d, on) + dv(d, was)))
            seats = self._seat(self.me, on)
            # why each one is on the bench that day (Q30: "Sit" next to a drop alert read like "dropped"; Nov 16, Suggs
            # sat only because 10 players had a game and the one open slot was a C)
            free = [sl for sl, k in seats if not k]
            full = (f"no slot left: the open one{'s are' if len(free) > 1 else ' is a'} {' and '.join(free)}" if free
                    else f"all {len(self.slots) or self.lineup} slots are full")
            days.append({"date": d, "start": names(on), "sit": names(sit), "in": names(k for k in on if k not in was),
                         "benched": [{"name": name(k), "why": "a slot is open: sat on purpose, see Change" if fits(on + [k]) else full}
                                     for k in sit],
                         "out": names(k for k in was if k not in on), "bench": names(k for k in sit if fits(on + [k])),
                         "why": {c: round(float(x), 1) for c, x in zip(self.cats, why) if abs(x) >= 0.5},
                         # every starting slot in Yahoo's order, None where nobody starts (Nov 2: no SF with George
                         # and Black resting)
                         "slots": [[sl, k and name(k)] for sl, k in seats], **({"yahoo": True} if d in r["yahoo"] else {}),
                         "options": [{"name": name(k), "start": k in on, "plays": round(100 * self._plays(k, d, r["rate"])),
                                      **({"locked": True} if (d, k) in r["lock"] else {}),
                                      **lift(d, k), **({"flip": round(100 * (flip[d, k][0] - r["now"]), 1),
                                          "with": flip[d, k][1] and name(flip[d, k][1]),
                                          **({} if k in on else {"cats": moved(d, k, flip[d, k][1])})} if (d, k) in flip else {})}
                                     for k in ks]})
        goal = [c for c in cats if c in self.cats and c not in punt]
        return {"opponent": r["opp"], "gain": round(100 * float(self._wscore(p) - self._wscore(p0)), 1), "days": days,
                "cats": {c: [round(100 * float(a), 1), round(100 * float(b), 1)] for c, a, b in zip(self.cats, p0, p)
                         if abs(b - a) >= 0.005},
                **({"goal": goal, "goal_gain": round(100 * (r["now"] - float(r["goal"](p0))), 1)} if goal else {})}

    def _calls(self, p, punt=()):
        """{category: safe / chase / close / lost / punt} from the week's odds. Martin, Dec 14: "chase" lit 7 of 9; now only
        the 2 in-between categories nearest 50% (the most movable), the rest "close"."""
        band = sorted((abs(float(x) - 0.5), c) for c, x in zip(self.cats, p) if c not in punt and WEAK < x < 1 - WEAK)
        top = {c for _, c in band[:2]}
        return {c: "punt" if c in punt else "safe" if x >= 1 - WEAK else "lost" if x <= WEAK else "chase" if c in top else "close"
                for c, x in zip(self.cats, p)}

    def try_lineup(self, day=None, key=None, on=None, tap=None, adds=(), use=None, opp=None, punt=(), cats=(), weights=None, claims=True, held=None):
        """Start / sit's picker (Dec 27, Martin: "the start sit should actually have options to choose what to do to win"):
        one day's lineups side by side, each with the week's odds and projected totals if you start it, every other day as
        Start / sit has it, or as you picked it (held: {day: names, "yours" or "full"}; one that no longer fits is let go).
        options: yours (as set on Yahoo, today), best (Start / sit's), full (every slot filled, best per-game values), and
        "add:<name>" for up to 3 of `adds` ([(add, drop or None)]) with a game that day that beat your own best: him in
        and the drop out from that day on, then the best lineup. One that starts the same players as an earlier one is
        left out. use: whose add your own `on` counts. pick: the one on screen, `key` (none: yours, else best) or your own `on` (names) with `tap`
        flipped: a starter sits; a benched one starts, in place of whoever costs least when no slot is left (`out`).
        Each: {key, add, drop, start, sit, slots, cats: {category: odds}, proj: {category: your projected final}, calls, win,
        seven, score, top: the highest}; pick also change (against
        Yahoo's lineup, today) and players: [{name, start, plays, locked, tap: what flipping him does: {cats, gain, with}}].
        None with no opponent, schedule or game left."""
        if not claims and (nc := self._no_claims()):
            return nc.try_lineup(day, key, on, tap, adds, use, opp, punt, cats, weights, held=held)
        if claims and (wc := self._claimed) is not self:
            return wc.try_lineup(day, key, on, tap, adds, use, opp, punt, cats, weights, held=held)
        lg = self._leaning(weights)
        if not (r := lg._week_plan(opp, punt, cats=cats)) or not r["day"]:
            return None
        d = day if day in r["day"] else min(r["day"])
        name = lambda k: self.p.at[k, "PLAYER_NAME"]
        so_far = lg._their_week(r["opp"], punt)[0][self.me]

        def on_day(s, e):  # who starts another day: your own pick for it while it fits, else Start / sit's
            h = (held or {}).get(e)
            if h in (None, "yours", "full"):
                ks = s["yahoo"].get(e) if h == "yours" else s["base"][e] if h else None
            else:
                hs = {self.find(n, strict=False) for n in h}
                ks = [k for k in s["day"][e] if k in hs or (e, k) in s["lock"]]
                ks = ks if ks or not h else None  # none of them are yours any more (another team picked)
            return ks if ks is not None and s["fits"](ks) else s["plan"][e]
        # the rest of the week around day d: with an add, your roster before it and his from it
        rest = lambda q: sum((s["dv"](e, on_day(s, e)) for s, on in ((r, lambda e: e < d), (q, lambda e: e > d)) for e in s["day"] if on(e)), np.zeros(len(RAW)))
        base = rest(r)

        def ahead(q, ks):
            return q.get("rest", base) + q["dv"](d, [k for k in q["day"][d] if k in ks])

        def odds(q, ks):
            return q["odds"](ahead(q, ks))

        def row(L, r, key, ks):
            on, p, v = [k for k in r["day"][d] if k in ks], odds(r, ks), so_far + ahead(r, ks)
            return {"key": key, **{t: r[t] and name(r[t]) for t in ("add", "drop") if t in r}, "start": [name(k) for k in on], "sit": [name(k) for k in r["day"][d] if k not in ks],
                    "slots": [[sl, k and name(k)] for sl, k in L._seat(self.me, on)],
                    "cats": {c: round(100 * float(v), 1) for c, v in zip(self.cats, p)}, "goal": float(r["goal"](p)),
                    "proj": {c: total(v, c) for c in self.cats}, "calls": self._calls(p, punt),
                    "seven": round(100 * float(sweep_prob(p, self.cats, WEEK_LOAD)), 1),
                    "score": [round(float(p.sum()), 1), round(len(self.cats) - float(p.sum()), 1)],
                    "win": round(100 * float(match_prob(p, self.cats, WEEK_LOAD)), 1)}
        ya = r["yahoo"].get(d)
        opts = [("yours", lg, r, ya if ya and r["fits"](ya) else None), ("best", lg, r, r["plan"][d]), ("full", lg, r, r["base"][d])]
        top = max(float(r["goal"](odds(r, ks))) for _, _, _, ks in opts if ks is not None)
        for a, x in adds:
            a, x = self.find(a), x and self.find(x)
            if len(opts) > 5:
                break
            if (a not in lg.fa or x and x not in lg.rosters[self.me] or d == self.today and any(map(self._locked, filter(None, (a, x))))
                    or self._clears(a).get(a, "") > d or d not in self.sched.get(self.nba.get(a), ())):
                continue
            L2 = lg._copy({self.me: [k for k in lg.rosters[self.me] if k != x] + [a]}, [k for k in lg.fa if k != a])
            r2 = L2._week_plan(opp, punt, cats=cats)
            r2.update(add=a, drop=x, rest=rest(r2))
            if a in r2["day"].get(d, ()) and float(r2["goal"](odds(r2, r2["plan"][d]))) > top + 1e-6:
                opts.append((f"add:{name(a)}", L2, r2, r2["plan"][d]))
        seen, rows, by = set(), [], {}
        for k, L, q, ks in opts:
            if ks is not None:
                by[k] = (L, q, frozenset(ks))
                if frozenset(ks) not in seen:
                    seen.add(frozenset(ks))
                    rows.append(row(L, q, k, ks))
        same = lambda ks: next((o["key"] for o in rows if by[o["key"]][2] == ks), "custom")
        L, q, cur = by.get(key) or by.get("yours") or by["best"]
        if on is not None:
            cur = {self.find(n) for n in on}
            L, q = by[u][:2] if (u := f"add:{use}") in by else (lg, r)
        ks, lock = q["day"][d], {k for t, k in q["lock"] if t == d}
        cur = frozenset(k for k in ks if k in cur or k in lock)
        if not q["fits"](list(cur)):
            raise KeyError("Those players don't fit your starting slots together")

        def flip(k):  # -> (starters after flipping his call, who makes room), None when his game has started or nobody can
            if k in lock:
                return None
            if k in cur:
                return cur - {k}, None
            if q["fits"]([*cur, k]):
                return cur | {k}, None
            swaps = [(float(q["goal"](odds(q, new))), j, new) for j in cur - lock if q["fits"](list(new := cur - {j} | {k}))]
            return (lambda b: (b[2], b[1]))(max(swaps)) if swaps else None
        out = None
        if tap:
            if (k := self.find(tap)) not in ks or not (f := flip(k)):
                raise KeyError(f"{name(k)} can't be moved: " + ("his game has started" if k in lock else "no open slot fits him"))
            cur, out = f
        p0, g0, players = odds(q, cur), None, []
        g0 = float(q["goal"](p0))
        for k in ks:
            t = {}
            if f := flip(k):
                p = odds(q, f[0])
                t = {"tap": {"gain": round(100 * (float(q["goal"](p)) - g0), 1), "with": f[1] and name(f[1]),
                             "cats": {c: round(100 * float(v), 1) for c, v in zip(self.cats, p - p0) if abs(v) >= 0.005}}}
            players.append({"name": name(k), "start": k in cur, "plays": round(100 * self._plays(k, d, q["rate"])),
                            **({"locked": True} if k in lock else {}), **({"add": True} if k == q.get("add") else {}), **t})
        pick = {**row(L, q, same(cur), cur), "players": players, "out": out and name(out)}
        if (ya := q["yahoo"].get(d)) is not None:
            pick["change"] = {"start": [name(k) for k in ks if k in cur and k not in ya], "sit": [name(k) for k in ya if k not in cur]}
        best = max(o["goal"] for o in rows)
        for o in rows + [pick]:
            o["top"] = o.pop("goal") > best - 1e-9
        return {"date": d, "options": rows, "pick": pick}

    def game_night(self, opp=None, punt=(), keep=(), weights=None, week=None):
        """Game day (Q31): tonight in one place, all of it read off This week (no new maths, only cut by day).
        games: today's NBA games, [{teams [away, home], tip (UTC), at (local time), status 1 to come / 2 on / 3 final}]
        (until the scoreboard feed is on today, from the schedule: tip and at None);
        lock: the first tip (`at`) and the next one still to come; you / them: each side's players with a game today,
        starters in slot order then the bench (yours: Start / sit's lineup for today; theirs: _counted(), the lineup
        the score so far counts them on), each with slot, NBA team, vs, tip, status, plays (%), locked, and once his game
        tips his live box-score line (`line`, RAW + played); empty: your starting slots left empty, sat: who fits one but is better sat;
        change: on the snapshot's own day, who its lineup starts or benches against the plan (set before tip);
        decide: your players listed probable / questionable / doubtful (M16) or day-to-day with a game today;
        moves: the plan's moves for today, adds: adds left; night (once a game tips): each side's live totals so far
        against the night's expected (every starter tonight at his chance to play), by category;
        days: each day left, games each side starts that day (`players`: [yours, theirs], who has a game, starters
        first, `add` a free agent their open spot is streamed with, M20; `mine`: yours in Start / sit's lineup, in slot order), the expected running totals, score and win chance if the
        week ended after it, so the last row is This week's headline. week: this_week()'s output for the same opp,
        punt, keep and weights when the caller has it (the page's /api/week), else computed. None in a points league
        or without a schedule.
        ponytail: Play for's categories (this_week(cats=)) aren't passed to the day table's copy, only weights"""
        if self.mode == "points" or not self.sched:
            return None
        if (wc := self._claimed) is not self:  # This week's roster: a pending claim from the day it clears
            return wc.game_night(opp, punt, keep, weights, week)
        w = week or self.this_week(opp, punt, keep=keep, weights=weights)
        lg, me, d0, opp = self._leaning(weights, {self.find(n) for n in keep}), self.me, self.today, w.get("opponent")
        clock = lambda iso: datetime.fromisoformat(iso).astimezone().strftime("%I:%M %p").lstrip("0")
        games = sorted(({"teams": g["teams"], "tip": g["tip"], "at": clock(g["tip"]),
                         "status": max(g["status"], 2 if datetime.fromisoformat(g["tip"]) <= self.now else 1)}
                        for g in self.live.values() if g["date"] == d0), key=lambda g: g["tip"])
        if not games:  # Dec 22: past midnight the scoreboard feed is still on last night until the morning; the schedule isn't
            pairs = {tuple(sorted((t, o))) for t, ds in self.sched.items() if d0 in ds and (o := self.opps.get(t, {}).get(d0))}
            games = [{"teams": list(p), "tip": None, "at": None, "status": 1} for p in sorted(pairs)]  # no tip times yet
        vs = {t: (g, ("" if not g["tip"] else "@ " if i == 0 else "vs ") + g["teams"][1 - i]) for g in games for i, t in enumerate(g["teams"])}
        box = self.box[self.box.GAME_DATE == pd.Timestamp(d0)].drop_duplicates("key").set_index("key")
        name, by = (lambda k: self.p.at[k, "PLAYER_NAME"]), {self.p.at[k, "PLAYER_NAME"]: k for ks in [*self.rosters.values(), self.fa] for k in ks}

        def row(k, slot):
            g, v = vs.get(self.nba.get(k), (None, None))
            locked = self._locked(k)
            return {"slot": slot, "name": name(k), "nba": self.nba.get(k), "vs": v, "tip": g and g["tip"], "at": g and g["at"],
                    "status": self.meta.get(k, {}).get("status", ""), **({"locked": True} if locked else {}),
                    "plays": round(100 * self._plays(k, d0)),
                    **({"line": {"played": bool(box.at[k, "played"]), **{s: int(box.at[k, s]) for s in RAW}}}
                       if g and g["status"] > 1 and k in box.index else {})}
        day = next((x for x in (w.get("lineups") or {}).get("days", ()) if x["date"] == d0), None)
        you = [row(by[n], sl) for sl, n in day["slots"] or [["Start", n] for n in day["start"]] if n] \
            + [row(by[n], "BN") for n in day["sit"]] if day else []
        on = {me: [by[n] for n in day["start"]] if day else []}
        out = {"date": d0, "games": games,
               "lock": games and {"at": games[0]["at"], "tip": games[0]["tip"],
                                  "next": next(({"at": g["at"], "tip": g["tip"]} for g in games if g["status"] == 1), None)},
               "you": you, "empty": [sl for sl, n in day["slots"] if not n] if day else [],
               "sat": day["bench"] if day else [],  # who fits one of those but costs more than he adds
               "moves": [m for m in (w.get("plan") or {}).get("moves", ()) if m["day"] == d0], "adds": w.get("adds")}
        if self.slot_day == d0 and (sl := self.slotted.get(me)) and day:  # is the lineup on Yahoo right (B8)?
            yahoo = {k for k, s in sl.items() if s not in BENCH and not self._locked(k)}
            plan = {by[n] for n in day["start"]} - {k for k in by.values() if self._locked(k)}
            mine = {by[n] for n in day["start"] + day["sit"]}
            # Dec 14: only players Yahoo has on your roster; the plan's adds today aren't (Do now lists them as adds)
            out["change"] = {"start": self.names(sorted((plan - yahoo) & set(sl))), "sit": self.names(sorted((yahoo - plan) & mine)),
                             "pulled": self.snap.get("pulled")}
        out["decide"] = [{"name": r["name"], "as": g[2] if (g := self.gameday.get(by[r["name"]])) and g[0] == d0 else "day-to-day",
                          "plays": r["plays"], "at": r["at"]} for r in you if not r.get("locked") and
                         ((g := self.gameday.get(by[r["name"]])) and g[0] == d0 or r["status"] in ("GTD", "DTD"))]
        if not opp:
            return out
        plays = lambda k: k in self.played_today or k not in self.sat_today and (self.inj.get(k, {}).get("return") or "") <= d0
        ks = [k for k in self._playing(self.rosters[opp]) if d0 in self.sched.get(self.nba.get(k), ())]
        on[opp] = self._counted(opp, [k for k in ks if plays(k)], d0)
        slot = {k: sl for sl, k in self._seat(opp, on[opp]) if k}
        out["them"] = [row(k, slot.get(k, "Start")) for k in sorted(on[opp], key=lambda k: list(slot).index(k) if k in slot else 99)] \
            + [row(k, "BN") for k in sorted(set(ks) - set(on[opp]), key=self._value.get, reverse=True)]
        if any(g["status"] > 1 for g in games):  # tonight's lines so far against the night the model expected
            zero = np.zeros(len(RAW))
            got = {t: sum((box.loc[k, RAW].to_numpy(float) for k in on[t] if k in box.index and self._locked(k)), zero) for t in on}
            exp = {t: sum((self._plays(k, d0) * self._gm.get((k, d0), 1.0) * self.p_week.loc[k, RAW].to_numpy(float)
                           for k in on[t] if k in self.p_week.index), zero) for t in on}
            out["night"] = {c: {"you": [total(got[me], c), total(exp[me], c)], "them": [total(got[opp], c), total(exp[opp], c)]}
                            for c in self.cats}
        so_far, _, _ = lg._their_week(opp, punt)
        sides = {t: lg._week_side(t, punt) for t in (me, opp)}
        dates = sorted({d for ks, st, un in sides.values() for d in lg._days(ks, lg.week_end, st, un)})
        rows, prev = [], {t: -len(lg._held(ks)) for t, (ks, _, _) in sides.items()}  # tonight's games include tipped ones
        full = {t: lg._days(ks, lg.week_end, st, un) for t, (ks, st, un) in sides.items()}
        fa = set(self.fa)

        def who(t, d):  # that day's players with a game: starters first (the Games count), then who sits; add = an M20 stream
            ks = [k for k in full[t].get(d, ()) if not (d == d0 and self._locked(k))]
            on = set(lg._lineup(full[t].get(d, [])))
            return [{"name": name(k), "nba": self.nba.get(k), "vs": self.opps.get(self.nba.get(k), {}).get(d), "start": k in on, **({"add": True} if k in fa else {})}
                    for k in sorted(ks, key=lambda k: k not in on)]
        plan = {x["date"]: x for x in (w.get("lineups") or {}).get("days", [])}

        def mine(d):  # your side in Start / sit's lineup for that day (None: no lineup for it)
            if not (x := plan.get(d)):
                return None
            plays = {o["name"]: o["plays"] for o in x["options"]}
            rows = [[sl, n] for sl, n in (x["slots"] or [["", n] for n in x["start"]]) if n] + [["BN", n] for n in x["sit"]]
            return [{"name": n, "nba": (t := self.nba.get(by.get(n))), "vs": self.opps.get(t, {}).get(d), "slot": sl, "start": sl != "BN", "plays": plays.get(n)} for sl, n in rows]
        for d in dates:
            cut = {t: (ks, st, {k: min(un.get(k, d), d) for k in ks}) for t, (ks, st, un) in sides.items()}
            v = {t: lg.week_vec(*x) * lg._habit(t) for t, x in cut.items()}
            n = {t: sum(lg.starts(*x).values()) for t, x in cut.items()}
            p = cat_probs(v[me], v[opp], self.cats, so_far[me], so_far[opp])
            rows.append({"date": d, "games": [n[me] - prev[me], n[opp] - prev[opp]], "players": [who(me, d), who(opp, d)], "mine": mine(d),
                         "score": [round(float(p.sum()), 1), round(len(self.cats) - float(p.sum()), 1)],
                         "win": round(100 * float(match_prob(p, self.cats, WEEK_LOAD)), 1),
                         "cats": {c: [total(so_far[me] + v[me], c), total(so_far[opp] + v[opp], c), round(100 * float(x), 1)]
                                  for c, x in zip(self.cats, p)}})
            prev = n
        return {**out, "opponent": opp, "days": rows}

    def _dropped(self):
        """B20: players you've dropped in a plan pick (Q30), not on a snapshot yet. Each goes to
        waivers, which moved() can't date, so This week never offers adding him back (Nov 23: Larsson, dropped in a
        planned move, read as a free agent from today). One a snapshot shows dropped carries Yahoo's own waiver date
        (_clears): Washington, dropped Nov 16, was a free agent again by Nov 20."""
        me = self.me
        return {k for m in self.moves if (m.get("me") or me) == me
                for n in m.get("drop") or () if (k := self.find(n, strict=False))} | {d for d, _ in self._claims.values() if d}

    @functools.cached_property
    def _claims(self):
        """Q35: your pending waiver claims (yahoo.py's `claims`): {add: (drop or None, the day it clears)}, only ones
        clearing after today that can still go through (the add a free agent, the drop yours; on _claimed()'s copy the
        add is yours and the drop a free agent)."""
        out, me = {}, self.rosters.get(self.me, ())
        for c in self.snap.get("claims") or ():
            a, d = self.find(c["add"], strict=False), c.get("drop") and self.find(c["drop"], strict=False)
            if c["clears"] > self.today and a and (a in self.fa and (not c.get("drop") or d in me)
                                                   or a in me and (not c.get("drop") or d in self.fa)):
                out[a] = (d or None, c["clears"])
        return out

    @property
    def _claimed(self):
        """Dec 13 (Martin: "assume it doesnt change anything to the roster until it actually happens"): a pending claim
        leaves your roster as Yahoo has it (the drop yours, the add a free agent) everywhere but This week, which runs
        on this copy: each claim clearing this week as it will process, the add on your roster (one Out with no drop
        in a free IL slot, Nov 25: on the bench Morant was a 14th active player), the drop on the free agents, and
        _week_mine() plays the add from the day it clears and the drop until the day before. Today's lineup stays
        Yahoo's (_tipoff): Dec 12, Cissoko's claim drop held a Util slot in a game under way and Tonight left him out
        (F and C empty). self with none.
        ponytail: Waivers' and a trade's week numbers (add_drop(), _week_side() on self) don't see the claim"""
        if (c := self.__dict__.get("_claimed_c")) and c[0] is self:  # cached per league, not carried onto its copies
            return c[1]
        me, mine = self.me, {a: v for a, v in self._claims.items() if v[1] <= self.week_end and a in self.fa}
        if not mine:
            self._claimed_c = (self, self)
            return self
        drops = {d for d, _ in mine.values() if d}
        free = max(self.snap["settings"].get("il", 0) - len(self.il[me]), 0)
        park = {a for a, (d, _) in mine.items() if not d and self.meta[a].get("status") == "O"}
        park = set(sorted(park)[:free])
        lg = self._copy({me: [k for k in self.rosters[me] if k not in drops] + list(mine)},
                        [k for k in self.fa if k not in mine] + list(drops), {me: self.il[me] | park})
        lg._tip_real = self._tipoff
        self._claimed_c = (self, lg)
        return lg

    def no_streams(self):
        """M20 off (Martin, Nov 28: "cant i select whether they stream or not"): the league with no other team's open
        spot streamed this week, so This week counts only the players they have."""
        lg = self._copy({}, self.fa)
        lg.streams = False
        return lg

    def _no_claims(self):
        """Q38 (Martin, Nov 25: "im porbably not ognna get the ja morant anyway ... why cant i js see the reuglar stream
        screen"): the league with your pending claims clearing this week withdrawn: the roster as it is (each add on
        waivers, its drop kept), the adds they held free from today. None without one."""
        if not any(c <= self.week_end for _, c in self._claims.values()):
            return None
        lg = self._copy({}, self.fa)
        lg.__dict__["_claims"] = {}
        return lg

    def _clears(self, k):
        """{k: the day his waiver claim clears} ("Jan 2" read on Dec 30 is next year), {} when he isn't on waivers:
        a claim only plays from then (starts(), week_vec())."""
        w = self.meta.get(k, {}).get("waiver")
        if not w:
            return {}
        d = datetime.strptime(f"{w} {self.today[:4]}", "%b %d %Y").date()
        return {k: (d.replace(year=d.year + 1) if d < date.fromisoformat(self.today) - timedelta(60) else d).isoformat()}

    def add_drop(self, add, drop=None, punt=(), opp=None, day=None, aim="season"):
        """Any add and any drop, scored like the trade builder (Q7). 9-cat: the change in your season win % (outlook())
        and in this week's (this_week()'s maths vs opp, else the saved opponent: starts() from the day a claim clears,
        players in IL slots sit). This week's move is made on `day` (ISO), else on its best day (_timed, Q11: the
        drops play until the day before); with no adds left this week (adds()) it waits for next week (`capped`,
        no week numbers). Scored on today's roster, like the Waivers table (_gains()), not on top of your free
        moves: it answers "what does this move do", and the best free move would already have made it.
        IL slots as in _after(): an injured add parks in a free IL slot; dropping a parked player frees no active
        spot, so whoever you'd miss least goes too (healthy players first, like _drops(); never the add). drop None:
        an open active spot, else that same pick. A spot the move leaves open stays open (`open`), since filling it
        is another add. Points: value per game, the add's minus the drop's. KeyError unless add is a free agent and
        drop is on your roster (AI tool input comes through here). add None (Q29): a drop alone, which activates any
        player stuck in an IL slot (_stuck(): not IL-eligible) today or opens a spot; this week is drops()'s maths
        (the league after it, _copy(), as This week counts it). B20: the add goes on a day Yahoo takes adds
        (_week_mine()'s `block`: one of yours healthy in an IL slot); a day you name in it moves to the next open one,
        and with none left this week it's scored on its day all the same, `week.blocked` true. M30: `playoffs` /
        `title` before -> after (season(), the league after the move: real odds), and aim "title" gives the verdict on
        the title (TITLE_BAR points, decline under PO_FLOOR), the win-% one in season_verdict. This week's numbers
        are this week's either way."""
        if not add and not drop:
            raise KeyError("Pick a player to add, one to drop, or both")
        aim = self._aim(aim)
        # Nov 20: on the league This week runs on, your player who's out moved to a free IL slot (_leaning, `parks`),
        # so an add takes his spot with no drop as This week's stream does; dropping him instead frees it on its own,
        # and an injured add who'd go in the IL slot himself (B5, _stash) keeps it
        if (lg := self._leaning()) is not self and not (drop and lg.find(drop) in lg.parks) and not (
                add and self._stash(self.find(add), self.il[self.me])):
            return {**lg.add_drop(add, drop, punt, opp, day, aim), "parks": lg.names(lg.parks)}
        k, me = self.find(add) if add else None, self.rosters[self.me]
        if k is not None and k not in self.fa:
            who = self.owner(k)
            raise KeyError(f"{self.names([k])[0]} " + (f"is on {who}: that takes a trade" if who else "isn't a free agent"))
        d = self.find(drop) if drop else None
        if d is not None and d not in me:
            raise KeyError(f"Not on your roster: {self.names([d])[0]}")
        stuck = [] if k else self._stuck()  # a drop alone activates them (Q29)
        il = [x for x in self.il[self.me] if x != d and x not in stuck]
        il += [k] * self._stash(k, il) if k else []  # B5: the rule free_moves() and Waivers use
        keys = [x for x in me if x != d] + [k] * bool(k)
        n = len(keys) - len(il) - max(self.roster_n, len(self._playing(me)))  # active players over the limit
        cands = [x for x in self._drops([x for x in keys if x not in il], keep=[k]) if x]
        cands = cands or [x for x in keys if x not in il and x != k]
        # not one This week already has leaving (cut for a player back, Who to drop's pick): dropping him changes
        # nothing, and _handoff gave the add his last day (AI GM note, Nov 18: P.J. Washington for Williams III, 0 games)
        cut = self._week_roster(self.me, punt)[1]
        cands = [x for x in cands if x not in cut] or cands
        if n > 0 and self.mode == "points":
            auto = self.value(cands, punt).nsmallest(n).index.tolist()
        elif n > 0:
            c = self._contrib(self.me, cands, punt)
            auto = sorted(c, key=c.get)[:n]
        else:
            auto = []
        keys = [x for x in keys if x not in auto]
        cap = self.adds()
        out = {"add": k and {**self.player(k, punt), "parks": k in il}, "adds": cap, "capped": bool(k and cap) and not cap["left"],
               **({"activate": self.names(stuck)} if stuck and d not in stuck else {}),
               "drop": [{**self.player(x, punt), "auto": x != d, "parked": x in self.il[self.me]} for x in [d] * bool(d) + auto],
               "open": max(-n, 0)}
        if self.mode == "points":
            net = float(self.value([k] * bool(k), punt).sum() - self.value([d] * bool(d) + auto, punt).sum())
            return {**out, "unit": "value", "net": round(net, 2), "week": None,
                    "verdict": "accept" if net > 0.3 * self.u else "decline" if net < -0.3 * self.u else "toss-up"}
        ov = {self.me: self.vec(keys, il)}
        b, a = self.outlook(self.me, punt=punt), self.outlook(self.me, ov, punt)
        sb, sa = self.standings(), self.standings(ov)
        net, pct1 = 100 * (a["win"] - b["win"]), lambda x: round(100 * float(x), 1)
        cats = {c: {"season": [pct1(b["odds"][c]), pct1(a["odds"][c])], "week": None} for c in self.cats}
        week, opp = None, self._opponent(opp)
        if day is not None and not re.fullmatch(r"\d{4}-\d\d-\d\d", str(day)) or (day or "") > self.week_end:
            raise KeyError(f"Pick a day from today to {self.week_end} (YYYY-MM-DD), not {day}")
        if opp and not out["capped"]:
            _, left, odds = self._matchup(opp, punt)
            (act, st0, ends), claim = self._week_side(self.me, punt), self._clears(k)  # with players back from IL slots (M21, B17)
            gone = [x for x in [d] * bool(d) + auto if x in act]  # active players leaving: they play until the move
            p0 = odds(left[self.me])
            lw, base, blocked = self, (act, st0, ends), False
            if k is not None and k not in il and not gone:
                # B18: he takes your open spot, which was your parked player's on his return (_week_mine): the league
                # after the add, where that player is in for a cut or left parked (B17). Counting both in the spot
                # read Huerter 55.8% on Nov 17; 52.0% here
                lw = self._copy({self.me: keys}, [x for x in self.fa if x != k], {self.me: set(il)})
                act, st0, ends = lw._week_side(self.me, punt)
                act = [x for x in act if x != k]
            if k is None:  # a drop alone (Q29): the league after it, as This week counts it (drops()); one locked today
                # plays it and goes tomorrow (M18)
                stay = {x: self.today for x in gone if self._locked(x)}
                lc = self._copy({self.me: keys}, [*self.fa, *([d] if d else [])], {self.me: set(il)})
                after, start, until = lc._week_side(self.me, punt)
                after, until, when = after + [x for x in stay if x not in after], {**until, **stay}, self._move_day(gone)
                if self.sched and gone and stuck and d not in stuck and self._over(stuck):  # Dec 30: on its best day, as drops()
                    after, start, until, days = lc._swap(stuck, gone, punt, odds)
                    when = next((x for c, x in days.values() if c == d), when)
            elif k in il:  # parked: the drops go now (one locked today, tomorrow: M18), and he plays from his return in
                # place of who's cut then, as a player already in an IL slot does (B5: _week_roster on the roster after it,
                # M21; he used to sit the whole week)
                stay = {x: self.today for x in gone if self._locked(x)}
                lc = self._copy({self.me: keys}, [x for x in self.fa if x != k], {self.me: set(il)})
                back, st2, ends2 = lc._week_side(self.me, punt)
                when, start = None, {**st2, **({k: max(claim[k], st2.get(k, ""))} if claim else {})}
                after = back + [x for x in stay if x not in back]
                until = {**{x: e for x, e in ends2.items() if x not in gone}, **stay}
            elif day:
                when = max(day, self.today, self.matchup.get("from", ""), claim.get(k, ""), self._move_day(gone))
                while when in (blk := self._claim_block(k, lw._week_mine(punt)["block"])) and when < self.week_end:  # B20: the next day Yahoo takes it (Q35: a claim's own day once it can go in before)
                    when = shift(when)
                blocked = when in blk
                start, until = {**st0, k: when}, self._handoff(ends, ends, gone, k, when)
                after = act + [k]
            else:  # its best day Yahoo takes an add on (B20); none left this week: its best day all the same, flagged
                blk = lw._week_mine(punt)["block"]  # _timed takes a claim's own day out of it (Q35)
                g, when, start, until = lw._timed(act, k, gone, odds, float(self._wscore(p0)), st0, ends, ends, blk)
                if blocked := g == float("-inf"):
                    _, when, start, until = lw._timed(act, k, gone, odds, float(self._wscore(p0)), st0, ends, ends)
                after = act + [k]
            p1 = odds(lw.week_vec(after, start, until))
            for c, x0, x1 in zip(self.cats, p0, p1):
                cats[c]["week"] = [pct1(x0), pct1(x1)]
            week = {"opponent": opp, "net": round(100 * float(self._wscore(p1) - self._wscore(p0)), 1) + 0.0,
                    "win": [pct1(match_prob(p0, self.cats, WEEK_LOAD)), pct1(match_prob(p1, self.cats, WEEK_LOAD))],
                    "score": [round(float(p0.sum()), 1), round(float(p1.sum()), 1)],
                    **({"claim": claim[k]} if claim else {}), **({"day": when} if when else {}),
                    **({"blocked": True} if k is not None and k not in il and when and blocked else {}),
                    "today": max(self.today, self.matchup.get("from", ""))}
            if self.sched:
                g0, g1 = self.starts(*base), lw.starts(after, start, until)
                week["games"] = {"add": g1[k] if k else None, "drop": sum(g0[x] - g1[x] for x in gone), "kept": sum(g1[x] for x in gone),
                                 "you": [sum(g0.values()), sum(g1.values())]}
        out.update({"unit": "win%", "net": round(net, 1) + 0.0, "win": pct1(b["win"]), "win_after": pct1(a["win"]),
                    "rank": sb[self.me]["rank"], "rank_after": sa[self.me]["rank"], "cats": cats, "week": week,
                    "verdict": "accept" if net > MOVE * self.s else "decline" if net < -MOVE * self.s else "toss-up"})
        if self.playoffs:  # M30: the season's playoff and title odds after the move (real odds), and the title's verdict
            gone = [d] * bool(d) + auto
            p0 = self.playoffs["teams"][self.me]
            p1 = self._copy({self.me: keys}, [x for x in self.fa if x != k] + gone, {self.me: set(il)}).playoffs["teams"][self.me]
            out.update({c: [pct1(p0[c]), pct1(p1[c])] for c in ("playoffs", "title")})
            if aim == "title":
                dt, low = out["title"][1] - out["title"][0], p1["playoffs"] < min(p0["playoffs"], PO_FLOOR)
                out.update({"aim": "title", "season_verdict": out["verdict"],
                            "verdict": "decline" if low or dt <= -TITLE_BAR else "accept" if dt >= TITLE_BAR else "toss-up"})
        return out

    def playoff_weeks(self):
        """The fantasy playoffs' matchup weeks as (week, start, end): settings' playoff_weeks (yahoo.py reads the
        snapshot's Playoffs line), else the season schedule's weeks with no pairings after the last week with some."""
        sched = self.snap.get("schedule", ())
        nums = self.snap["settings"].get("playoff_weeks")
        if nums is None:
            last = max((w["week"] for w in sched if w["matchups"]), default=None)
            nums = [w["week"] for w in sched if last is not None and w["week"] > last and not w["matchups"]]
        return [(w["week"], w["start"], w["end"]) for w in sched if w["week"] in nums]

    def dates(self):
        """M30's key dates, soonest first, each with days to go (0 = today): the trade deadline (settings' trade_end,
        Yahoo's trade_end_date or the snapshot's "Trade deadline" line; kept once past, days < 0), the season
        schedule's long weeks (14 days: the All-Star break's), its last regular week and each playoff round, while
        they're still to play. trade_closed: the deadline has passed. {today, trade_end, trade_closed, items: [{what,
        start, end, days}]}"""
        left = lambda d: (date.fromisoformat(d) - date.fromisoformat(self.today)).days
        sched, end = self.snap.get("schedule") or (), self.snap["settings"].get("trade_end")
        regular = [w for w in sched if w.get("matchups")]
        po = self.playoff_weeks()
        long = [w for w in regular if left(w["end"]) >= 0 and (date.fromisoformat(w["end"]) - date.fromisoformat(w["start"])).days >= 13]
        items = ([{"what": "Trade deadline", "start": end, "end": end, "days": left(end)}] if end else []) + [
            {"what": f"Week {w['week']} runs 14 days", "start": w["start"], "end": w["end"], "days": left(w["start"])} for w in long] + (
            [{"what": f"Last regular-season week (week {regular[-1]['week']})", "start": regular[-1]["start"], "end": regular[-1]["end"],
              "days": left(regular[-1]["start"])}] if regular and left(regular[-1]["end"]) >= 0 else []) + [
            {"what": f"Playoffs round {i + 1} (week {wk})", "start": s, "end": e, "days": left(s)}
            for i, (wk, s, e) in enumerate(po) if left(e) >= 0]
        items.sort(key=lambda x: x["start"])
        return {"today": self.today, "trade_end": end, "trade_closed": bool(end) and left(end) < 0, "items": items}

    def planner(self, punt=(), n=3):
        """Schedule planner (Q4): your active players' NBA games per day for the rest of this matchup week and the
        next n (weeks()), each day's starters (the best `lineup` with a game, as starts() picks them but on the build's
        value, Q13; for the most category wins vs the week's opponent, `vs`, when one is known: _week_plan, swaps only), who sits on an overflow
        day, and open slots (fewer than `lineup` of yours play while the NBA does: room to stream). Players in IL slots sit, injured players count from their return date;
        one back from an IL slot this week plays from his first game in place of who's cut then (_week_roster, M21) and has
        a row (sched None for later weeks). A week's starts and sit are the sums of its rows' (B4): a game under way
        today counts on neither (the day's players / sit still list him), a cut player's games after his cut on neither. teams: every NBA
        team's games in those weeks, on your open days (games a streamer from there would start), and in the fantasy playoff weeks, with your
        players there and the best healthy free agent on your build (effective()). Starters fill the league's slots by
        position (_lineup), so a player can sit with a spot open (fill: the positions that could take it).
        ponytail: today's roster in every week, a player tagged out with no return date still counts, and the teams'
        open-day counts don't check the streamer's position."""
        if not self.sched:
            return {"lineup": self.lineup, "slots": self.slots, "weeks": [], "teams": [], "roster": [], "il": [], "playoffs": [], "adds": self.adds()}
        me = self.rosters[self.me]
        play, name = self._playing(me), lambda ks: [self.p.at[k, "PLAYER_NAME"] for k in ks]
        spans = [(max(self.today, self.matchup.get("from", "")), self.week_end)] + self.weeks(n)
        sched = self.snap.get("schedule", ())
        nba = {t: ds for t, ds in self.sched.items() if t in set(self.nba.values())}  # no All-Star or exhibition teams
        busy = collections.Counter(d for ds in nba.values() for d in ds)  # NBA teams playing each day
        weeks, opened, starts = [], [], collections.defaultdict(list)
        eff, val = self.effective(punt), self.value(punt=punt)
        now = self._week_side(self.me, punt)  # this week: players back from IL slots in, who's cut out then (M21, B17)
        rows = list(play) + [k for k in now[0] if k not in play]  # B4: one back from an IL slot this week has a row too
        for i, (s, e) in enumerate(spans):  # starters for the most category wins vs each week's opponent (_week_plan)
            wp = self._week_plan(punt=punt, span=(s, e) if i else None, bench=False)
            day, days, c, g = self._days(now[0] if i == 0 else play, e, s if i else now[1], until=None if i else now[2], by=val), [], collections.Counter(), collections.Counter()
            d = date.fromisoformat(s)
            while d.isoformat() <= e:
                x, ks = d.isoformat(), day.get(d.isoformat(), [])
                fit = self._lineup(ks)
                on = wp["plan"].get(x, fit) if wp else fit
                left = [k for k in ks if x != self.today or not self._locked(k)]  # under way: not a game left (M18)
                c.update(k for k in on if k in left)
                g.update(left)
                o = self.lineup - len(fit) if busy[x] else 0
                days.append({"date": x, "nba": busy[x], "players": name(on), "sit": name(k for k in ks if k not in on),
                             "open": o, **({"fill": self._fill(fit)} if o and self.slots else {})})
                d += timedelta(1)
            for k in rows:  # B4: the rows are the week's counts, so Starts and Sit are their sums (an IL player back this
                starts[k].append({"games": g[k], "starts": c[k]} if i == 0 or k in play else None)  # week only in it)
            opened.append({x["date"] for x in days if x["open"]})
            weeks.append({"start": s, "end": e, "week": next((w["week"] for w in sched if w["start"] <= s <= w["end"]), None),
                          **({"vs": wp["opp"]} if wp else {}),
                          "games": sum(len(x["players"]) + len(x["sit"]) for x in days),
                          "starts": sum(c.values()), "sit": sum(g.values()) - sum(c.values()),
                          "open": sum(x["open"] for x in days), "days": days})
        po = self.playoff_weeks()
        within = lambda ds, s, e: sum(s <= d <= e for d in ds)
        healthy = [k for k in self.fa if self.meta.get(k, {}).get("status", "") not in OUT]
        fa = {}
        for k in sorted(healthy, key=eff.get, reverse=True):
            fa.setdefault(self.nba.get(k), k)
        teams = [{"nba": t, "weeks": [within(ds, s, e) for s, e in spans], "open": [len(o & set(ds)) for o in opened],
                  "playoffs": [within(ds, s, e) for _, s, e in po], "mine": name(k for k in me if self.nba.get(k) == t),
                  **({"fa": {"name": self.p.at[fa[t], "PLAYER_NAME"], "value": round(float(val[fa[t]]), 2)}} if t in fa else {})}
                 for t, ds in nba.items()]
        for t in teams:
            t["total"] = sum(t["weeks"])
        teams.sort(key=lambda t: (-t["total"], -sum(t["playoffs"]), t["nba"]))
        roster = [{**self.player(k, punt), "sched": starts[k], **({"il": True} if k not in play else {})}
                  for k in sorted(rows, key=val.get, reverse=True)]
        return {"lineup": self.lineup, "slots": self.slots, "weeks": weeks, "teams": teams, "roster": roster,
                "il": [{"name": self.p.at[k, "PLAYER_NAME"], **({"return": self.inj[k]["return"]} if self.inj.get(k, {}).get("return") else {})}
                       for k in me if k not in rows],
                "playoffs": [{"week": w, "start": s, "end": e} for w, s, e in po], "adds": self.adds()}

    def _fill(self, on):
        """Positions a streamer could play to start next to these starters (an open slot he fits, maybe after moving
        theirs)."""
        pos = [self._pos(k) for k in on]
        return [x for x in POS if len(lineup(self.slots, pos + [{x}])) > len(on)]

    def movers(self, punt=(), limit=10):
        """Hot and cold runs worth acting on. gap = value on your build over the last FORM_DAYS (this season without
        box scores) minus rest of season, past trend_cut() for his games in it (M8). edge = Hot & cold's price (League.hot_market: Yahoo's current
        rank counts more than in trades, Nov 2) against his worth to you (his rank on your build, effective(), on the
        same curve), in % as priced(); past fair's 15% either way.
        Sell high: your players running hot that the market prices above their worth to you. Buy low: players on
        other teams running cold, worth more to you than the waiver level over the games they'll play (Nov 2: on
        per-game value Jalen Williams, out till March and 20% plays, was listed), that the market prices below it. Nov 1 the
        gap alone listed SGA (market #4) to buy low and Anthony Black (#122) to sell high. Hot pickups: free agents
        running hot that would raise your win % by MOVE (_gains(), as Waivers; points: value over your weakest
        healthy player), back for 90%+ of the games left: the gap alone listed Mo Bamba, below the waiver level."""
        form = self.value(punt=punt, frame="form")
        gap = form - self.value(form.index, punt)
        need = trend_cut(self.form_gp.reindex(gap.index)) * self.u  # fewer games in the window, a bigger gap (M8)
        hot, cold = gap[gap >= need], gap[gap <= -need]
        mk, cut = self.hot_market, TIERS["fair"][3]  # not the trade market (HOT_CHASE)
        mine = mk.index.isin(list(self.here)) | mk.index.isin(list(self.meta))  # ranked as the market is
        eff = self.effective(punt)
        worth = 100 * MARKET ** (eff.reindex(mk.index[mine]).rank(ascending=False, method="first") - 1)
        floor = float(eff[self._waiver_level(eff)].mean())  # the best free agents, over the games they'll play too
        edge = (100 * (mk["value"] - worth) / np.maximum(mk["value"], worth)).reindex(gap.index)
        others = {k for t, ks in self.rosters.items() if t != self.me for k in ks}
        sell = edge[hot.index[hot.index.isin(self.rosters[self.me])]]
        sell = sell[sell >= cut].nlargest(limit)
        buy = edge[[k for k in cold.index if k in others and eff.get(k, -np.inf) > floor]]
        buy = buy[buy <= -cut].nsmallest(limit)
        # a pickup has to play: not one out past a tenth of the games left (Champagnie, out till Feb 25, was listed)
        adds = [k for k in hot.index if k in self.fa and self.back.get(k, 1.0) >= 0.9]
        roster, gain = self.rosters[self.me], pd.Series(dtype=float)
        drops = self._drops(roster, self.chips(roster), team=self.me)  # never a trade chip, as in free_moves(); PARK (B5)
        if adds and self.mode == "points" and any(k not in (None, PARK) for k in drops):
            gain = self.value(adds, punt) - self.value([k for k in drops if k not in (None, PARK)], punt).min()
        elif adds and drops:
            gain = pd.Series(self._gains(self.me, roster, adds, drops, punt).max(1), adds)
        pick = gain[gain >= (0.3 * self.u if self.mode == "points" else MOVE * self.s)].nlargest(limit)
        fmt = lambda s, k2: [{**self.player(k, punt), "gap": round(float(gap[k]), 2), k2: round(float(v), 1),
                              "price_rank": int(mk.at[k, "rank"])} for k, v in s.items()]
        window = f"the last {FORM_DAYS} days" if self.logs is not None else "this season"
        return {"sell_high": fmt(sell, "edge"), "buy_low": fmt(buy, "edge"), "pickups": fmt(pick, "gain"),
                "unit": "value" if self.mode == "points" else "win%",
                "window": window, "note": f"Only players with {FORM_GP}+ games in it. Small samples swing hard."}

    def dropped(self, punt=(), limit=10):
        """Players dropped in the snapshot's transactions (newest first) that nobody has picked up since."""
        out, seen = [], set()
        for t in self.snap.get("transactions", ()):
            name = t.get("dropped") or (t["player"] if t["type"] == "drop" else None)
            k = self.find(name, strict=False) if name else None
            if k and k not in seen and not any(k in ks for ks in self.rosters.values()):
                seen.add(k)
                out.append({**self.player(k, punt), "by": t["team"], "when": t["when"]})
        return out[:limit]

    def watchlist(self, saved, punt=(), at=None):
        """Q32's watchlist on this league: a row per watched player (`saved`: watch()'s {name: {since, seen, prev}}),
        player() plus `since`; a free agent's `gain` (your season win %, _gains() as Waivers scores it, the best drop
        that isn't a trade chip: `drop`, None for an open spot) and `worth` (MOVE or more); and `changes` since the last
        snapshot: back from injury, newly hurt, dropped by a team, picked up, newly worth adding. Each player as seen
        at this snapshot (`at`, default its fetched time) is written into `saved` (seen; the one before is prev), and
        the changes are prev against now, so they show for as long as this snapshot is the one loaded. A name the
        league no longer knows is {name, missing}. -> (rows, whether `saved` changed)."""
        at = at or self.snap.get("fetched") or self.snap.get("pulled") or self.today
        roster, keys = self.rosters[self.me], {n: self.find(n, strict=False) for n in saved}
        fa = [k for k in keys.values() if k in self.fa]
        drops = self._drops(roster, team=self.me) if fa and self.mode != "points" else []
        if drops:
            chip = np.array([d in self.chips(roster) for d in drops])
            g = np.where(chip, -np.inf, self._gains(self.me, roster, fa, drops, punt))
            best = {k: (float(g[i].max()), drops[g[i].argmax()]) for i, k in enumerate(fa)}
        rows, dirty = [], False
        for n, x in saved.items():
            if (k := keys[n]) is None:
                rows.append({"name": n, "missing": True, "since": x.get("since")})
                continue
            gain = {"gain": round(best[k][0], 1), "drop": self._moves_out([(k, best[k][1], 0)])[0]["drop"],
                    "worth": best[k][0] >= MOVE * self.s} if drops and k in best else {}
            now = {"team": self.owner(k), "status": self.meta.get(k, {}).get("status", ""), "worth": gain.get("worth", False)}
            if (x.get("seen") or {}).get("at") != at:
                x["prev"], x["seen"], dirty = x.get("seen"), {**now, "at": at}, True
            was, ch = x.get("prev"), []
            if was:
                if was["status"] in OUT and now["status"] not in OUT:
                    ch.append("back from injury")
                elif now["status"] in OUT and was["status"] not in OUT:
                    ch.append(f"hurt ({now['status']})")
                if was["team"] not in (None, "FA") and now["team"] == "FA":
                    ch.append(f"dropped by {was['team']}")
                elif was["team"] in (None, "FA") and now["team"] not in (None, "FA"):
                    ch.append(f"picked up by {now['team']}")
                if now["worth"] and not was["worth"]:
                    ch.append("worth adding now")
            rows.append({**self.player(k, punt), "since": x.get("since"), "changes": ch, **gain})
        return rows, dirty

    def state(self, punt=(), aim="season"):
        return {"league": self.snap.get("name", "League"), "mode": self.mode, "scoring": self.scoring, "cats": self.cats,
                "me": self.me, "teams": list(self.rosters), "fetched": self.snap.get("fetched", ""), "demo": self.snap.get("demo", False),
                "pulled": self.snap.get("pulled", ""), "rolled": self.rolled,  # snapshot time; its week is over
                "api": self.snap.get("source") == "yahoo",  # from Yahoo's API (pulled every 15 min), not a snapshot file
                "adds": self.adds(),  # adds used and left this matchup week (None: no weekly cap)
                "what": self.whats(),  # Q27: the what-ifs every number here is on
                "moves": self.moves,  # Q30: plan picks (not made on Yahoo yet), already on these rosters
                # the season schedule's weeks from this one, for League's period picker (weeks_ahead())
                "weeks": [{"week": w.get("week"), "start": w["start"], "end": w["end"],
                           "opponent": next((t for pr in w.get("matchups") or () if self.me in pr for t in pr if t != self.me), None)}
                          for w in self.snap.get("schedule") or () if w["end"] >= self.week_end] if self.mode != "points" else [],
                "matchup_days": [max(self.today, self.matchup.get("from", "")), self.week_end],  # days a move can still count
                "sources": self.sources(),  # when stats, box scores, schedule, injuries, projections, news were fetched
                "roster": sorted((self.player(k, punt) for k in self.rosters[self.me]), key=lambda p: -p["value"]),
                "profile": self.profile() if self.mode != "points" else None,
                "il_plan": self.il_plan(punt),  # who to cut once your IL players are back
                "check": self.roster_check(punt),  # Q29: what's wrong with your roster now (the page's alert)
                "waivers": {**self.waivers(punt, 40, aim=aim), "dropped": self.dropped(punt)}, "movers": self.movers(punt),
                "dates": self.dates()}  # M30: key dates (trade deadline, long weeks, playoff rounds) with days to go

    def record(self):
        """Q33: this snapshot's headline numbers, a data/history.jsonl row (history(), on replay()'s league): your
        season win % (outlook, as My team's), rank, playoff and title odds, adds used; every pairing's odds this week
        (`pairs`: the totals so far plus week_vec on each _week_side, This week's headline and backtest.py league's
        odds; `win` = its first team's chance to win the week, match_prob at WEEK_LOAD); and `players`: each of yours
        in this week's numbers, his expected games for the rest of it (each at his chance to play, _plays) and his line
        over them (his _ramp and opponents in: _gm), lineup limits aside, so it reads against his box scores."""
        so, me, cap = self._so_far(), self.me, self.adds()  # a snapshot pulled after its week ended: no week to call
        v = lambda t: np.array([float(so[t].get(c, 0)) for c in RAW])
        left = {t: self._rest(t) for t in self.rosters if t in so}
        pairs = []
        for a, b in (pr["teams"] for pr in self.snap.get("matchups", ())):
            if a in left and b in left:
                p = cat_probs(left[a], left[b], self.cats, v(a), v(b))
                pairs.append({"teams": [a, b], "win": round(100 * float(match_prob(p, self.cats, WEEK_LOAD)), 1),
                              "odds": {c: round(100 * float(x), 1) for c, x in zip(self.cats, p)}})
        keys, start, until, players = *self._week_side(me), {}
        for k in (k for k in keys if k in self._ix and not self.rolled):
            g = [(self._plays(k, d), self._gm.get((k, d), 1.0)) for d in self.game_days(k, until.get(k, self.week_end), start.get(k))]
            line = self.p_week.loc[k, RAW] * sum((x * r for x, r in g), np.zeros(len(RAW)))
            players[self.p.at[k, "PLAYER_NAME"]] = {"g": round(sum(x for x, _ in g), 2), **{c: round(float(line[c]), 2) for c in RAW}}
        st, po = self.standings()[me], ((self.playoffs or {}).get("teams") or {}).get(me, {}) if self.mode != "points" else {}
        pct = lambda x: None if x is None else round(100 * x, 1)
        return {"me": me, "opponent": (self.snap.get("matchup") or {}).get("opponent"), "season": pct(st["win"]), "rank": st["rank"],
                "playoffs": pct(po.get("playoffs")), "title": pct(po.get("title")),
                "adds": cap and cap["used"], "pairs": pairs, "players": players}

    def recap(self, week=-1, rows=None):
        """Q33: last week (week -1, the last finished one in data/history.jsonl; or that week's number), for your team:
        its call (`call`: the week's first snapshot, finished(): your chance to win it and the expected score) against
        how it ended (`score` won-lost-tied: Yahoo's own when a later snapshot lists it, `yahoo` true, else from each
        category's final, outcome(); `checked` = the categories' finals give the same score, `ours` = theirs when
        not), `text` ("Called 54%, won 7-2"); `cats` each
        category's odds then, both final totals and the result, `upsets` = the ones that went against the odds; your
        `players` (those in the call) each with his games and counting stats for the week against the call's (box scores
        while he was yours: a drop's last day goes by the transaction log, 5 PM league time), `net` = the gap in
        percentage points of your team's projected week summed over the counting stats (TO the other way; FG% / FT%
        left out), best first, `carried` / `let_down` the top and bottom three; `adds` = each pickup that week and his
        lines while yours. Then for the season: `weeks` = every finished week's one line, `record` = season_record() on
        all six matchups a week, `trend` = each snapshot's season win %, rank, playoff and title odds (My team's lines).
        rows: the history (tests), else the file. KeyError for a week that isn't finished in it."""
        rows = history_rows() if rows is None else rows
        fw, who, days = finished(rows), _ids(rows), [r for r in rows if "final" not in r]
        team = who(max(days, key=lambda r: (r["day"], r["pulled"]))["file"], self.me) if days else self.me.lower()
        yahoo_ = _scores(rows, who)

        def line(call, fin):
            pr = next((p for p in call["pairs"] if team in (who(call["file"], t) for t in p["teams"])), {"teams": []})
            ids = [who(call["file"], t) for t in pr["teams"]]
            tot = {who(fin["file"], t): np.array([x.get(c, 0) for c in RAW], float) for t, x in fin["totals"].items()}
            if not ids or not all(t in tot for t in ids):
                return None
            i = ids.index(team)
            them, A, B = pr["teams"][1 - i], tot[team], tot[ids[1 - i]]
            res = outcome(A, B, self.cats)
            sc = [int((res == 1).sum()), int((res == 0).sum()), int((res == 0.5).sum())]
            win = pr["win"] if i == 0 else round(100 - pr["win"], 1)
            odds = {c: o if i == 0 else round(100 - o, 1) for c, o in pr["odds"].items()}
            y = yahoo_.get((fin["final"], frozenset(ids)))
            ours, sc = sc, [y[team], y[ids[1 - i]], len(self.cats) - y[team] - y[ids[1 - i]]] if y else sc
            said = "won" if sc[0] > sc[1] else "lost" if sc[0] < sc[1] else "tied"
            return {"week": fin["final"], "start": fin["start"], "end": fin["end"], "opponent": them,
                    "call": {"day": call["day"], "from": call["from"], "win": win,
                             "score": [round(sum(odds.values()) / 100, 1), round(len(self.cats) - sum(odds.values()) / 100, 1)]},
                    "score": sc, "result": said, "text": f"Called {int(win + 0.5)}%, {said} {sc[0]}–{sc[1]}" + (f"–{sc[2]}" if sc[2] else ""),
                    "yahoo": bool(y), **({"checked": ours == sc} if y else {}), **({"ours": ours} if y and ours != sc else {}),
                    "_": (A, B, res, odds)}
        weeks = [x for c, f in fw if (x := line(c, f))]
        out = {"weeks": [{k: v for k, v in x.items() if k != "_"} for x in weeks], "record": season_record(rows, self.cats),
               "trend": [{k: r.get(k) for k in ("day", "week", "season", "rank", "playoffs", "title")}
                         for r in days if who(r["file"], r["me"]) == team]}
        if not weeks:
            if week != -1:
                raise KeyError(f"No finished week {week} in the history yet")
            return {"week": None, **out}
        w = weeks[-1] if week == -1 else next((x for x in weeks if x["week"] == week), None)
        if w is None:
            raise KeyError(f"No finished week {week} in the history: " + ", ".join(str(x["week"]) for x in weeks))
        call = next(c for c, f in fw if f["final"] == w["week"])
        A, B, res, odds = w.pop("_")
        cats = [{"cat": c, "odds": odds[c], "you": total(A, c), "them": total(B, c),
                 "result": "won" if r == 1 else "lost" if r == 0 else "tied"} for c, r in zip(self.cats, res)]
        upsets = [x["cat"] for x in cats if x["result"] != "tied" and (x["odds"] >= 50) != (x["result"] == "won")]
        # your players' weeks: box scores while each was yours, against the call's line for him
        mv = {tuple(m.get(k) for k in ("day", "type", "player", "dropped")): m for r in days
              for m in r.get("moves", ()) if who(r["file"], m["team"]) == team and w["start"] <= m["day"] <= w["end"]}
        mv = sorted(mv.values(), key=lambda m: m["day"])
        nxt = lambda d, n: (date.fromisoformat(d) + timedelta(n)).isoformat()
        gone = {}  # name -> his last day as yours this week
        for m in mv:
            for n in ([m["player"]] if m["type"] == "drop" else [m["dropped"]] if m.get("dropped") else []):
                gone.setdefault(n, m["day"] if m["late"] else nxt(m["day"], -1))
        logs = self.logs
        def box(name, first, last):
            k = self.find(name, strict=False)
            g = logs[(logs.key == k) & (logs.GAME_DATE >= first) & (logs.GAME_DATE <= last)] if k and logs is not None else None
            return (0, {c: 0.0 for c in RAW}) if g is None else (len(g), {c: float(g[c].sum()) for c in RAW})
        proj = call["players"] if who(call["file"], call["me"]) == team else {}
        team_c = {c: sum(p[c] for p in proj.values()) for c in COUNTING}
        players = []
        for n, p in proj.items():
            g, got = box(n, call["from"], gone.get(n, w["end"]))
            net = sum((-1 if c == "TOV" else 1) * (got[c] - p[c]) / team_c[c] for c in COUNTING if team_c[c])
            players.append({"name": n, "games": [g, round(p["g"], 1)], "net": round(100 * net, 1),
                            "line": {c: [round(got[c], 1), round(p[c], 1)] for c in COUNTING},
                            **{c: [total(np.array([got[x] for x in RAW]), c), total(np.array([p[x] for x in RAW]), c)]
                               for c in ("FG%", "FT%")}})
        players.sort(key=lambda x: -x["net"])
        adds = []
        for m in mv:
            if re.search(r"add|claim", m["type"]):
                first = nxt(m["day"], 1) if m["late"] else m["day"]
                last = min([x["day"] if x["late"] else nxt(x["day"], -1) for x in mv if x["day"] >= m["day"] and m["player"] in (
                    x.get("dropped"), x["player"] if x["type"] == "drop" else None)] or [w["end"]])
                g, got = box(m["player"], first, last)
                adds.append({"name": m["player"], "day": m["day"], "dropped": m.get("dropped"), "until": last if last < w["end"] else None,
                             "games": g, "line": {c: round(got[c], 1) for c in COUNTING},
                             **{c: total(np.array([got[x] for x in RAW]), c) for c in ("FG%", "FT%")}})
        return {**w, "cats": cats, "upsets": upsets, "players": players,
                "carried": [x["name"] for x in players[:3] if x["net"] > 0],
                "let_down": [x["name"] for x in players[::-1][:3] if x["net"] < 0], "adds": adds, **out}

    def made(self, add=(), drop=(), activate=(), park=()):
        """A plan pick for moves(new=) (Q30), checked against this roster (which already carries the saved ones) and
        spelled as the snapshot spells the names: add (free agents), drop (yours), activate (yours, out of an IL slot),
        park (yours or coming in, into an IL slot). KeyError when it can't be made (the AI GM's and the page's input
        come through here)."""
        me, il = self.rosters[self.me], self.il[self.me]
        ks = lambda ns: [self.find(n) for n in ([ns] if isinstance(ns, str) else ns or ()) if n]
        add, drop, activate, park = map(ks, (add, drop, activate, park))
        nm = lambda xs: [self.meta.get(k, {}).get("name") or self.p.at[k, "PLAYER_NAME"] for k in xs]
        said = lambda xs: ", ".join(self.names(xs))
        if not (add or drop or activate or park):
            raise KeyError("A move needs a player to add, drop, activate or park")
        if bad := [k for k in add if k not in self.fa]:
            raise KeyError(f"{said(bad)}: not a free agent on this snapshot (on {self.owner(bad[0]) or 'no list'})")
        if bad := [k for k in drop + activate if k not in me] + [k for k in park if k not in me + add]:
            raise KeyError(f"Not on your roster: {said(bad)}")
        if bad := [k for k in activate if k not in il] + [k for k in park if k in il]:
            raise KeyError(f"{said(bad)}: activate takes a player in an IL slot, park one who isn't")
        if len(il - set(drop + activate)) + len(park) > self.il_n:
            raise KeyError(f"No IL slot free for {said(park)}")
        return {k: v for k, v in {"me": self.me, "add": nm(add), "drop": nm(drop), "activate": nm(activate),
                                  "park": nm(park), "plan": True}.items() if v}

    def whats(self):
        """The what-ifs this league was built on (Q27): [{name, text, line, pct, min, health, until}]."""
        return [{"name": self.p.at[k, "PLAYER_NAME"], "text": what_text(w), **w} for k, w in self.what.items()]

    def sources(self):
        """freshness() of the caches this copy was built from (news live: news() reads its index on each call).
        [] for a League built directly (tests), which reads no caches."""
        return [] if self.loaded is None else freshness(times=self.loaded)

    def il_plan(self, punt=()):
        """Who to cut once your players in IL slots are back (Martin, Nov 2: "replace the right person, not just the
        worst player"): every way to keep your active spots' worth of your active players plus them, healthy, scored on
        your build like the season numbers. {back: [{name, return}], cut: the best set's leftovers, gain: its win % over
        the season numbers' own rule (_return(): each one back pushes out the weakest by effective value), rule: who that
        rule cuts}; None with nobody coming back or nothing to cut. Nov 3: it keeps Keegan Murray and cuts Anthony
        Black, a guard on a guard-heavy roster, +0.2; the rule matched the best cut on 7 of 9 teams. Categories only:
        positions move season numbers 0.0-0.1% (This week's start/sit fills them)."""
        if not (c := self._il_cut(punt)):
            return None
        back, cut, gain, rule = c
        return {"back": [{"name": self.p.at[k, "PLAYER_NAME"], "return": self.inj.get(k, {}).get("return")} for k in back],
                "cut": self.names(cut), "gain": round(gain, 1), "rule": self.names(rule)}

    kept = frozenset()  # B19: This week's never-drop list (this_week(keep=) runs on a copy carrying it)

    def _il_cut(self, punt=()):
        """il_plan()'s keys: (back, cut, gain, rule cuts), None as there. This week reads the cut too (_week_roster), and
        trades the gain on both sides of a deal (B13: _after_cut). B19 (the AI GM's note, Nov 17: `week --keep
        "Robert Williams III"` still said to cut him when Kessler is back): the best set keeps everyone in `kept`
        while a set that does exists; gain is then that set's over the rule's."""
        if self.mode == "points":
            return None
        me, act = self.me, self._playing(self.rosters[self.me])
        back = sorted((k for k in self.il[me] if self.back.get(k, 0) > 0), key=lambda k: (self.inj.get(k, {}).get("return", ""), k))
        pool, n = act + back, len(act) + self._room(me)
        if not back or len(pool) <= n:
            return None
        (_, _, C), R = self._arrs(me), self._rows(me)  # at your cover rate (M31)
        W = np.stack([C[self._ix[k]] / self.back[k] if k in back else R[k] for k in pool])  # healthy weeks
        keep = np.array(list(itertools.combinations(range(len(pool)), n)))
        _, O = self._others(me)
        win = 100 * self._score(self._concede(cat_probs(W[keep].sum(1)[:, None], O[None], self.cats), punt)).mean(-1)
        must = [i for i, k in enumerate(pool) if k in self.kept]
        ok = np.isin(keep, must).sum(1) == len(must)
        top = int(np.where(ok, win, -np.inf).argmax()) if ok.any() else int(win.argmax())
        best = set(keep[top])
        rule, (ev, hv) = list(act), self._cutv(me)  # the season numbers' rule, as _return() runs it: open spots first
        for i, q in enumerate(sorted(back, key=lambda k: -hv[self._ix[k]])):
            w = min(rule, key=lambda k: ev[self._ix[k]])
            if i < self._room(me) or hv[self._ix[q]] > ev[self._ix[w]]:
                rule = [k for k in rule if i < self._room(me) or k != w] + [q]
        at = {k: i for i, k in enumerate(pool)}
        r = win[np.flatnonzero((np.isin(keep, [at[k] for k in rule])).all(1))[0]]
        return (back, [k for i, k in enumerate(pool) if i not in best], float(win[top] - r), [k for k in pool if k not in rule])

    def _stuck(self, team=None):
        """Players in a team's IL / IL+ slots on the snapshot who aren't IL-eligible (Q29): Yahoo's own flag (`il`:
        "IL" / "IL+" among his eligible positions, the API's pulls), else (text snapshots, demo) a tag other than O.
        Martin, Nov 24: in mchc only Out can sit in an IL slot, so a Q / GTD / DTD one there is stuck too. Yahoo (help
        SLN6863): "you can't complete any transaction that adds a player" until he's moved. One the model parks only
        on a copy (_parkable, _stash, a trade) isn't on the snapshot's IL slot, so he's never stuck (docs/MODEL.md 5).
        A what-if "healthy" one is stuck too (AI GM note, Dec 14: LaMelo set healthy in his IL slot still left an open
        spot and a no-drop add, 14 actives for 13 spots: healthy means his O tag is gone, and Yahoo's flag with it)."""
        team = team or self.me
        snap = {k: p for p in self.snap["teams"].get(team, ()) if (k := self.find(p["name"], strict=False))}
        return [k for k in self.rosters[team] if k in self.il[team] and (p := snap.get(k)) and p.get("slot") in ("IL", "IL+")
                and (self.what.get(k, {}).get("health") == "healthy" or not p.get("il", p.get("status") == "O"))]

    def _parkable(self, extra=0):
        """Your players in active spots who are out now, as many as your free IL slots take, longest out first: This
        week counts them parked (_leaning) and the roster check says to move them (Martin, Nov 20: Boozer ruled out at
        4 PM on an 11 AM snapshot, "it still assumes i have him used rn"). Out is the league's tag or ESPN's feed
        (meta), so news since the snapshot counts; Yahoo takes him once it tags him O (mchc: only Out goes in an IL
        slot), and never a suspension. One whose game today has tipped off is locked for the day, so he's parked from
        tomorrow: the add into his spot waits for it (_fills; Martin, Nov 25: LaMelo hurt in tonight's game, "if lamelo
        is out for the week???? then i can add smo no?", was left in his spot all week). extra: IL slots a stuck player
        frees once he's moved (roster_check). One in a pending offer parks too (Nov 30, Martin: cancel it, move him,
        resend it; skipping him cost Kuzma): roster_check()'s park fix says to cancel first."""
        me = self.me
        # Dec 14: not one Yahoo has in an IL slot and says isn't eligible (stuck, ESPN's out or not: Kuzma, Nov 29):
        # activated on This week's copy, he was parked back and stuck again, round and round (RecursionError)
        no = {k for p in self.snap["teams"].get(me, ()) if p.get("slot") in ("IL", "IL+") and not p.get("il", p.get("status") == "O")
              and (k := self.find(p["name"], strict=False))}
        no |= set(self._claims)  # nor one still on waivers (Jan 2: his spot read as open days before he's yours)
        hurt = [k for k in self._playing(self.rosters[me]) if self.meta.get(k, {}).get("status") in OUT - {"SUSP"} and k not in no]
        hurt.sort(key=lambda k: self.inj.get(k, {}).get("return") or SEASON_OFF, reverse=True)
        return hurt[:max(self.il_n - len(self.il[me]) + extra, 0)]

    def roster_check(self, punt=()):
        """What's wrong with your roster right now (Q29, Martin Nov 16: "i have too many players rn cause one of my il
        players returned"), worst first. -> {active, il, spots, il_slots, problems: [{kind, players, text, fix}]}. kinds:
        il: a player in an IL slot who isn't IL-eligible (_stuck(): not out; Yahoo blocks adds until he's moved); drop: more
        players than active spots once he's activated (who: drops()); park: an injured player in an active spot while
        an IL slot is free (_parkable(): Yahoo's O, or ESPN's since the snapshot), which frees a spot with no drop;
        open: an open active spot (yours holds nothing, vec(), so every day it's open costs games; its fix is scored
        with the park made, as This week counts it); lineup: on the snapshot's own day (B8, slot_day), a starter who's out
        or an empty starting slot Start / sit fills with a benched player. notes (B17): nothing to fix now, each
        {kind: "back", players, text, fix}: one of yours due back from an IL slot this week, and whether This week leaves
        him parked or activates him, on which day and for whom (_week_mine(); the cut depends on the build, so punt).
        data (A9a): a load check failed (checks(): a number may be off, not your roster); checks: all of them."""
        me, il, stuck = self.me, self.il[self.me], self._stuck()
        act = self._playing(self.rosters[me])
        said = lambda ks: (lambda ns: ", ".join(ns[:-1]) + " and " + ns[-1] if len(ns) > 1 else ns[0])(self.names(ks))
        many = lambda ks, one, more: more if len(ks) > 1 else one
        tag = {k: p.get("status") or "" for p in self.snap["teams"].get(me, ()) if (k := self.find(p["name"], strict=False))}
        # Nov 30 (Martin dropped Kuzma, stuck in an IL slot, while LaMelo and Lillard were out but in his pending offers):
        # a stuck player's IL slot frees once he's moved, and one in an offer parks once it's cancelled (then resent)
        park, n, out = self._parkable(len(stuck)), len(act) + len(stuck), []
        held = [k for k in park if k in {self.find(x, strict=False) for x in self.offered}]
        news = [k for k in park if tag.get(k) not in OUT]  # ESPN has him out since the snapshot: Yahoo may not yet
        # Dec 30: the day This week makes the swap (_swap()), when waiting for it is better than today
        st = self._week_mine(punt).get("swaps", {}) if stuck else {}
        # Jan 2: only when none of them goes in today (Holmgren today, Ball in two days: it said wait, Start / sit had him in)
        on = min((st.get(q, "") for q in stuck), default="")
        on = on if on > self.today else None
        if stuck:
            out.append({"kind": "il", "players": self.names(stuck), **({"day": on} if on else {}),
                        "text": f"{said(stuck)} {many(stuck, 'is', 'are')} in an IL slot but not out, and only out players can stay there. You can't add "
                                f"anyone until {many(stuck, "he's", "they're")} moved.",
                        "fix": f"Move {many(stuck, 'him', 'them')} to an active spot, or drop {many(stuck, 'him', 'them')}."})
        if (need := n - self.roster_n - len(park)) > 0:
            out.append({"kind": "drop", "players": [], **({"day": on} if on else {}),
                        "text": f"You have {n} players for {self.roster_n} active spots, so "
                                + (f"activating {many(stuck, 'him', 'them')} means " if stuck else "")
                                + ("a drop." if need == 1 else f"{need} drops.")
                                + (f" Wait until {date.fromisoformat(on):%A %b %-d}: that keeps games you'd lose by doing it today. You can't "
                                   "add anyone before then." if on else
                                   f" {said(stuck)} can stay in the IL slot until you're ready, but you can't add anyone until then." if stuck else ""),
                        "fix": "Drop " + ("one" if need == 1 else str(need)) + ": see Who to drop on Players."})
        if park:
            out.append({"kind": "park", "players": self.names(park),
                        "text": f"{said(park)} {many(park, 'is', 'are')} out and in an active spot while an IL slot is free.",
                        "fix": (f"Cancel your trade offers with {said(held)} (Yahoo won't move a player in a pending trade), move "
                                if held else "Move ") + f"{many(park, 'him', 'them')} to the IL slot"
                               + (", then send the offers again" if held else "") + ": that frees an active spot, no drop needed."
                               + (f" ESPN has {said(news)} out since your snapshot, so Yahoo may need a little longer to "
                                  f"tag {many(news, 'him', 'them')} O first." if news else "")})
        if n - len(park) < self.roster_n:  # the fill is scored with them parked, as This week counts it (_leaning)
            out.append({"kind": "open", "players": [],
                        "text": f"You have {n - len(park)} players for {self.roster_n} active spots. An open spot holds "
                                "nothing, so every day it's open costs you games.",
                        "fix": self._leaning()._fill_fix(punt) or "Add a free agent (Players)."})
        if self.slot_day == self.today and self.slots and (sl := self.slotted.get(me)):
            plays = lambda k: self.today in self.sched.get(self.nba.get(k), ()) and not self._locked(k)
            on = [k for k, s in sl.items() if s in self.slots]
            off = [k for k in on if plays(k) and (self.meta[k].get("status") in OUT or (self.inj.get(k, {}).get("return") or "") > self.today)]
            pos = [self._pos(k) for k in on]
            fill = [k for k in act if sl.get(k) == "BN" and plays(k) and self.meta[k].get("status") not in OUT
                    and len(lineup(self.slots, pos + [self._pos(k)])) > len(on)] if len(on) < len(self.slots) else []
            if fill and (r := self._week_plan(punt=punt)) and self.today in r["plan"]:  # Dec 27: only one Start / sit would start
                fill = [k for k in fill if k in r["plan"][self.today]]
            if off or fill:
                out.append({"kind": "lineup", "players": self.names(off + fill[:1]),
                            "text": (f"{said(off)} {many(off, 'is', 'are')} in your lineup today but out. " if off else "")
                                    + (f"A starting slot is empty today and {self.names(fill[:1])[0]} on your bench plays." if fill else ""),
                            "fix": "Set today's lineup on Yahoo before tip-off."})
        wd = lambda d: date.fromisoformat(d).strftime("%A") + (date.fromisoformat(d).strftime(" %b %-d") if d > (date.fromisoformat(self.today) + timedelta(6)).isoformat() else "")  # Dec 1: a 14-day matchup has two of each day
        notes, mw = [], self._claimed._leaning()._week_mine(punt)  # as This week counts it: parks made, claims in
        for h in mw["held"]:
            q, c = self.names([h["player"], h["cut"]])
            n, pl = h["games"][0], " and ".join(f"{x}%" for x in h["plays"])
            due = f"{q} is due back {wd(h['back'])}. " if h["back"] else ""
            # Dec 1 (Martin on Lillard, O and due back Thursday: "why is it assuming dame out for the rest of the week"):
            # a gap under 1 point on a 14-day matchup is a coin flip decided days early, so the note says so
            close = abs(h["win"][0] - h["win"][1]) < 1
            if h["parked"] and close:
                by = mw["by"] if mw["by"] and mw["by"]["player"] == h["player"] else None
                notes.append({"kind": "back", "players": [q, c],
                              "text": f"{due}Activating him or leaving him parked is about even this week ({h['win'][0]}% parked, "
                                      f"{h['win'][1]}% in for {c} {wd(h['day'])}, with his {len(h['plays'])} game{'s' * (len(h['plays']) != 1)} "
                                      f"from then at {pl} to play). Decide once he's cleared: his chances go up then.",
                              "fix": f"Leave him in his IL slot for now."
                                     + (f" Make this week's adds by {wd(by['day'])}: once he plays his tag drops, and Yahoo "
                                        f"blocks adds until he's moved." if by else "")})
            elif h["parked"]:
                by = mw["by"] if mw["by"] and mw["by"]["player"] == h["player"] else None
                notes.append({"kind": "back", "players": [q, c],
                              "text": f"{due}Leave him in his IL slot this week: {c}'s {n} game{'s' * (n != 1)} from {wd(h['day'])} "
                                      f"beat{'s' * (n == 1)} his {len(h['plays'])} at {pl} to play ({h['win'][0]}% to win the week, "
                                      f"{h['win'][1]}% activating him {wd(h['day'])}).",
                              "fix": f"Activate him {wd((date.fromisoformat(self.week_end) + timedelta(1)).isoformat())} for {c}."
                                     + (f" Make this week's adds by {wd(by['day'])}: once he plays his tag drops, and Yahoo "
                                        f"blocks adds until he's moved." if by else "")})
            else:
                notes.append({"kind": "back", "players": [q, c],
                              "text": f"{due}Best this week: activate him {wd(h['day'])} for {c} ({h['win'][0]}% to win the "
                                      f"week, {h['win'][1]}% leaving him in his IL slot).", "fix": ""})
        # A9a: a load check that failed means a number on the page may be off, so it lights the nav dot too
        checks = self.checked if self.checked is not None else self.checks()
        out += [{"kind": "data", "players": [], "text": f"Data check failed ({c['check']}): {c['text']}",
                 "fix": "Refresh. If it's still there, tell the AI GM so it writes it down: this is a bug, not your roster."}
                for c in checks if c["ok"] is False]
        return {"active": len(act), "il": len(il), "spots": self.roster_n, "il_slots": self.il_n, "problems": out, "notes": notes,
                "checks": checks}

    def checks(self, raw=None, days=None):
        """A9a (Martin, Nov 25: "make its all very liek actually sturdy"): the league checked against itself and
        Yahoo's own numbers, at every load (load(), `checked`); a failure goes in roster_check()'s problems (kind
        data). Nov 25's pending claim made a 14th active player on 13 spots and nothing flagged it: check 1 does.
        raw: the snapshot as pulled, before moved() (Yahoo's numbers are on those rosters); days: Yahoo's
        daily lineups (lineup_days()). -> [{check, ok, text}], ok None when it can't run here (why in text).
        roster: each team's active players (any slot read but IL / IL+ / NA: a hand-typed row has none) <= spots,
        IL / IL+ <= settings' il, after claims and plan picks. owners: nobody on two rosters, or on one and the free
        agents. found: every rostered name matches a player (find()); projected: every rostered player has an expert
        line (ESPN or Yahoo, experts()), when any loaded: yours only (another team's bench has a few with none, M26's
        fringe line, and each card shows its source). adds: used <= max for every team. On a pull made today (its
        `from`): games: each team's Yahoo games left (the scoreboard's remaining_games) <= its active players' games
        from today, the most the lineup fits each day, today's under way at the pull left out. Only a bound: Yahoo
        counts the lineups as set for each day, so a team that benched someone ahead is lower (Nov 25: 9 of 12 teams
        equal with O-tagged players left out, 3 lower by 1-5); above it, our schedule or rosters are missing games.
        totals: each team's Yahoo totals = its starters' box scores each day of the week before today
        (Yahoo's lineups) plus today's live lines of its starters in games under way at the pull, within 1
        a stat, 3 PTS (Yahoo can differ by a stat correction: Mumbai's STL, Nov 25; kobe colorado's PTS by 2, Nov 21
        and 22). records: each team's W-L-T adds up to the categories of the weeks played (9 a week; 1 in One Win or
        points), or a week fewer on a week's first day (Nov 22's 9 PM snapshot still had 4 weeks)."""
        raw, s, out = raw or self.snap, self.snap["settings"], []
        def res(check, bad, skip=None):
            text = "; ".join(bad[:5]) + (f" (and {len(bad) - 5} more)" if len(bad) > 5 else "")
            out.append({"check": check, "ok": None if skip else not bad, "text": skip or text})
        name = lambda k: self.p.at[k, "PLAYER_NAME"]
        teams = self.snap["teams"]
        bad = []
        for t, ps in teams.items():
            act, il = sum(p.get("slot") not in (None, "", *IL_SLOTS) for p in ps), sum(p.get("slot") in ("IL", "IL+") for p in ps)
            if act > self.roster_n:
                bad.append(f"{t} has {act} active players for {self.roster_n} spots")
            if s.get("il") is not None and il > s["il"]:
                bad.append(f"{t} has {il} players in IL slots for {s['il']}")
        res("roster", bad)
        on = collections.defaultdict(list)
        for t, ps in teams.items():
            for p in ps:
                on[self.find(p["name"], strict=False)].append(t)
        fa = {self.find(p["name"], strict=False) for p in self.snap.get("free_agents", ())}
        res("owners", [f"{name(k)} is on {' and '.join(ts + ['the free agents'] * (k in fa))}"
                       for k, ts in on.items() if k and len(ts) + (k in fa) > 1])
        res("found", [f"{p['name']} ({t})" for t, ps in teams.items() for p in ps if not self.find(p["name"], strict=False)])
        res("projected", [name(k) for k in self.rosters[self.me] if k not in self.proj.index and k not in self.fp_keys],
            None if len(self.proj) else "no expert projections loaded")
        cap = {t: self.adds(t) for t in self.rosters}
        res("adds", [f"{t} has used {a['used']} adds of {a['max']}" for t, a in cap.items() if a and a["used"] > a["max"]],
            None if s.get("max_adds") is not None else "no weekly add cap")
        fresh = ("the snapshot's week is over" if self.rolled else "no NBA schedule" if not self.sched
                 else "the snapshot isn't from today" if self.matchup.get("from") != self.today else None)
        held = self.held if self.held_day == self.today else set()
        here = lambda k, d: d in self.sched.get(self.nba.get(k), ()) and not (d == self.today and self.nba.get(k) in held)
        left = pd.date_range(self.today, self.week_end).strftime("%Y-%m-%d")
        keys = lambda t, slots: sorted({k for p in raw["teams"].get(t, ()) if p.get("slot") not in slots
                                        and (k := self.find(p["name"], strict=False))}, key=lambda k: -self._value.get(k, 0))
        bad = []
        for pr in [] if fresh else raw.get("matchups", ()):
            for t, g in pr.get("games", {}).items():
                ks = keys(t, IL_SLOTS)
                n = sum(len(self._lineup([k for k in ks if here(k, d)])) for d in left)
                if g["left"] > n:
                    bad.append(f"{t}: Yahoo has {g['left']} games left, its active players' games fill at most {n}")
        res("games", bad, fresh or (None if any(pr.get("games") for pr in raw.get("matchups", ())) else "no Yahoo games left"))
        past = [] if fresh else list(pd.date_range(self.matchup.get("week_start", self.today), self.today, inclusive="left").strftime("%Y-%m-%d"))
        gone = [d for d in past if d not in (days or {})]
        bad = []
        # a live box older than the pull (nba.com's box answered empty, the old copy kept: Dec 6, LAC-MIN and LAL-OKC
        # 4th quarters, Yahoo's 19:20 totals 2-77 a stat above it for 7 teams) is behind Yahoo, and so are the live
        # numbers built on it (Tonight so far, games tipped since the pull): still a failure, named so it says why
        pulled = datetime.fromisoformat(raw["pulled"]) if raw.get("pulled") else None
        stale = {t for g_ in self.live.values() if g_["date"] == self.today and g_.get("status", 1) == 2
                 and (not pulled or not g_.get("at") or datetime.fromisoformat(g_["at"]) < pulled) for t in g_["teams"]}
        if not fresh and not gone:
            g, now = self._box_since(past[0]) if past else self.box.iloc[:0], self.box[self.box.GAME_DATE == pd.Timestamp(self.today)].set_index("key")
            for pr in raw.get("matchups", ()):
                for t, y in pr.get("totals", {}).items():
                    if any(t not in days[d] for d in past):  # renamed since (Nov 12's "langangsters"): no lineups
                        continue
                    lo = collections.Counter()
                    for d in past:
                        st = [self.find(r[0], strict=False) for r in days[d].get(t, ()) if r[3] not in BENCH]
                        lo.update(g[(g.GAME_DATE == pd.Timestamp(d)) & g.key.isin(st)][RAW].sum().to_dict())
                    st = [k for k in keys(t, BENCH) if self.nba.get(k) in held]
                    hi = now.reindex(st)[RAW].sum().to_dict() if set(st) <= set(now.index) else dict.fromkeys(RAW, np.inf)
                    tol = lambda c: 3 if c == "PTS" else 1  # one stat correction: a basket is 2-3 points
                    off = [f"{c} {y[c]:g} vs {lo[c]:g}" + (f"-{lo[c] + hi[c]:g}" if 0 < hi[c] < np.inf else " or more" if hi[c] else "") for c in RAW
                           if c in y and not lo[c] - tol(c) <= y[c] <= lo[c] + hi[c] + tol(c)]
                    if off:
                        late = sorted({"-".join(g_["teams"]) for g_ in self.live.values() if g_["date"] == self.today
                                       and set(g_["teams"]) & stale & {self.nba.get(k) for k in st}})
                        bad.append(f"{t}: Yahoo's {', '.join(off)} from the box scores"
                                   + (f" (nba.com's live box for {', '.join(late)} is older than Yahoo's pull: live numbers lag until it answers)" if late else ""))
        res("totals", bad, fresh or (f"no Yahoo lineups for {gone[0]}" if gone else None))
        rec, wk = self.snap.get("records") or {}, self.matchup.get("week_start", self.today)
        done = sum(1 for w in self.snap.get("schedule", ()) if w.get("matchups") and w["end"] < wk)
        per = len(self.cats) if self.scoring == "categories" and self.mode != "points" else 1
        n = {t: sum(rec.get(t, {}).get(x, 0) for x in "wlt") for t in self.rosters}
        ok = {per * done} | ({per * (done - 1)} if self.today == wk else set())  # Yahoo posts last week overnight
        res("records", [f"{t}'s record adds up to {n[t]} results, {done} weeks played make {per * done}"
                        for t in self.rosters if n[t] not in ok],
            "no records" if not rec else "no season schedule" if not done and not self.snap.get("schedule") else
            "the snapshot's week is over" if self.rolled else None)
        return out

    def drops(self, punt=(), opp=None):
        """Who to drop (Q29, Martin Nov 16: "show who i should drop to like win this week or for like the season or like
        overall best choice"). A row per player you could cut: each active one (`tomorrow`: locked in a game under way,
        M18, he plays it out and goes tomorrow) and each one stuck in an IL slot (_stuck(): dropping him; leaving him parked counts the same
        but blocks adds). Each row is the league with him gone and the stuck players activated (_copy()), this week from the
        best day for that swap (_swap(); `swap` when it's worth waiting for: {day, in, first: his first game, last: the
        cut's last before the day, now: this week's chance doing it at once}):
        week: this week's chance to win vs opp (week_vec() on _week_side(), as This week; their side once), next: next
        week's vs that week's opponent (_capped(), as weeks_ahead()), season: your win % (vec()'s maths, every row in
        one pass, as _il_cut()), playoffs / title (season_sim(), the same seed every row, so the gaps aren't noise).
        then: who's cut when the next player is back from an IL slot by next week's end (_il_cut() on that roster: "drop
        A now, B Thursday", scored on top of it; wait (B17): the ones back that This week leaves parked, so B goes
        next week); chip: a trade chip (chips(), M3 / M24: worth more in a trade than
        dropped); fa: the best free agent (best_fa()) in place of the stuck players beats keeping them by MOVE, with that
        season number. picks: best this week, best for the season, overall (the season pick, unless another row is
        within 0.1 win % on the season, then the best of those this week). need: how many have to go now (0: the rows
        answer "who would I drop to open a spot"). ~3 s on the real league (Nov 16), mostly the copies' This week."""
        if self.mode == "points":
            raise KeyError("Who to drop needs a category league")
        if (key := (tuple(punt), opp)) in self._dropc:
            return self._dropc[key]
        me, name, stuck = self.me, lambda k: self.p.at[k, "PLAYER_NAME"], self._stuck()
        act, il = self._playing(self.rosters[me]), self.il[me] - set(stuck)
        # Nov 22 (Martin: "why would i drop brandon ingram over pelle larsson"): a player locked in a game under way
        # used to be left out, so on a Sunday night 8 of 13 were missing and Ingram won; he's a row now, `tomorrow`,
        # playing tonight out as add_drop() counts him (M18)
        # Jan 2: who's out parks in the slots they free (_over()): off the active count (need: it said to drop Barlow when
        # parking Edgecombe was enough), and no row, since dropping him frees no active spot
        park = self._parkable(len(stuck)) if stuck else []
        il, act = il | set(park), [k for k in act if k not in park]
        cands, swap, over = act + stuck, {}, bool(self.sched and stuck) and self._over(stuck)
        rosters = [[x for x in self.rosters[me] if x != k] for k in cands]
        nobody, _, O = len(self._ix), *self._others(me)

        def season(rs):  # vec(keys, il, you) for every roster at once, then outlook()'s win % on your build
            on, off = [[k for k in r if k not in il] for r in rs], [[k for k in r if k in il] for r in rs]
            m, q = max(self.roster_n, *map(len, on)), max(1, *map(len, off))
            S = np.array([[*self._ids(o), *self._open(me, self.roster_n - len(o))] + [nobody] * (m - max(len(o), self.roster_n)) for o in on])
            Q = np.array([[*self._ids(f)] + [nobody] * (q - len(f)) for f in off])
            W = self._arrs(me)[0][S].sum(1) + self._return(S, Q, team=me)
            return 100 * self._score(self._concede(cat_probs(W[:, None], O[None], self.cats), punt)).mean(-1)
        S = season(rosters) if cands else []
        fa = self.best_fa(1, skip=cands, punt=punt) if stuck and cands else []
        F = season([[x for x in r if x not in stuck] + fa for r in rosters]) if fa else None
        opp = self._opponent(opp)
        if opp:
            _, _, odds = self._their_week(opp, punt)
            pct_ = lambda lg, *side: 100 * float(match_prob(odds(lg.week_vec(*side)), self.cats, WEEK_LOAD))
            def week(lg, k):  # one locked today plays tonight out and goes tomorrow (add_drop()'s `stay`)
                if over and k not in stuck:  # Dec 30: he plays until the swap's best day
                    a, s, u, days = lg._swap(stuck, [k], punt, odds)
                    (q, (_, d)), first = *days.items(), self._move_day([k])
                    if d > first:
                        g = self.game_days(k, shift(d, -1))
                        swap[k] = {"day": d, "in": name(q), "first": (self.game_days(q, self.week_end) or [None])[0], "last": g[-1] if g else None,
                                   "now": round(pct_(lg, a, {**s, q: first}, {**u, k: shift(first, -1)}), 1)}
                    return pct_(lg, a, s, u)
                a, s, u = lg._week_side(me, punt)
                if self._locked(k):
                    a, u = a + [k], {**u, k: self.today}
                return pct_(lg, a, s, u)
        sch = self.snap.get("schedule") or []
        i0 = next((i for i, w in enumerate(sch) if w["end"] >= self.week_end), len(sch))
        nw = sch[i0 + 1] if i0 + 1 < len(sch) else {}
        nopp = next((t for pr in nw.get("matchups") or () if me in pr for t in pr if t != me), None)
        if nopp and self.sched:  # as weeks_ahead(1): each side under the daily lineup limit, real odds
            Vo = self._capped(self.rosters[nopp], nopp, nw["start"], nw["end"])[0]
            nxt = lambda lg: 100 * float(match_prob(cat_probs(lg._capped(lg.rosters[me], me, nw["start"], nw["end"])[0], Vo,
                                                               self.cats), self.cats, WEEK_LOAD))
        end = nw.get("end", self.week_end)

        def then(lg):  # who's cut when the next one's back from an IL slot (by next week's end) on this roster
            c = lg._il_cut(punt)
            back = [k for k in c[0] if (self.inj.get(k, {}).get("return") or "") <= end] if c else []
            wait = [name(h["player"]) for h in lg._week_mine(punt)["held"] if h["parked"] and h["player"] in back]
            return back and {"back": [{"name": name(k), "return": self.inj.get(k, {}).get("return")} for k in back],
                             "cut": self.names(c[1]), **({"wait": wait} if wait else {})}  # B17: not this week
        rows, raw = [], []
        for i, (k, r) in enumerate(zip(cands, rosters)):
            lg = self._copy({me: r}, [*self.fa, k], {me: il})
            w, x = week(lg, k) if opp else None, nxt(lg) if nopp and self.sched else None
            po = (lg.playoffs or {}).get("teams", {}).get(me, {})
            raw.append((float(S[i]), w))
            rows.append({"name": name(k), "status": self.meta.get(k, {}).get("status", ""), **({"stuck": True} if k in stuck else {}),
                         **({"tomorrow": True} if self._locked(k) else {}), **({"swap": swap[k]} if k in swap else {}),
                         "week": None if w is None else round(w, 1), "next": None if x is None else round(x, 1),
                         "season": round(float(S[i]), 2), **({"playoffs": po["playoffs"], "title": po["title"]} if po else {}),
                         **({"chip": True} if self.chips([k]) else {}),
                         **({"fa": {"name": name(fa[0]), "season": round(float(F[i]), 2)}}
                            if F is not None and k not in stuck and F[i] - S[i] > MOVE * self.s else {}),
                         **({"then": t} if (t := then(lg)) else {})})
        picks = {}
        if rows:
            by_week = lambda i: (-1 if raw[i][1] is None else raw[i][1], raw[i][0])
            top = max(range(len(rows)), key=lambda i: raw[i][0])
            picks = {"week": rows[max(range(len(rows)), key=by_week)]["name"] if opp else None, "season": rows[top]["name"],
                     "overall": rows[max((i for i in range(len(rows)) if raw[i][0] >= raw[top][0] - 0.1), key=by_week)]["name"]}
            # S4 (Nov 16: the tag was on 10 of 14 rows, anyone the market ranks in the top 96): "trade chip" only where
            # it changes a call, a pick or a row within MOVE of the best season row; nobody cuts the rest anyway
            for i, r in enumerate(rows):
                if r.get("chip") and r["name"] not in picks.values() and raw[i][0] < raw[top][0] - MOVE * self.s:
                    del r["chip"]
        hurt = lambda x: x["status"] in OUT
        self._dropc[key] = {
            "need": max(len(act) + len(stuck) - self.roster_n, 0), "activate": self.names(stuck),
            "players": len(act) + len(stuck), "spots": self.roster_n, "unit": "win%", "opponent": opp,
            "next": {"week": nw.get("week"), "start": nw["start"], "opponent": nopp} if nopp else None,
            "rows": sorted(rows, key=lambda x: (hurt(x), -x["season"])), "picks": picks}
        return self._dropc[key]

    def team_roster(self, team, punt=()):
        return sorted((self.player(k, punt) for k in self.rosters[team]), key=lambda p: -p["value"])

    def wants(self, team):
        """What `team` wants from you (Trades): every player's worth to it in win %, its win % with him minus with the
        best healthy free agent (`spot`) in his spot, both through _after() as in a trade (drops, IL slots). One
        yardstick for both sides, so in a 1-for-1 its gain is about yours minus its own (Oct 29, real league: within
        0.3 on average, 0.8 at worst, over 210 deals with three teams). give: your players, best for it first, with who
        it'd drop; keep: its own players (low or negative = it'd let him go). Real odds, nothing conceded: a player
        strong where it's far behind barely moves it, so a punt shows without guessing it (value on its build() misread
        it: langangsters are weak in BLK and REB, Kessler is -3.6 there and among their best gets)."""
        if self.mode == "points" or team not in self.rosters or team == self.me:
            raise KeyError(f"What a team wants needs a category league and another team: "
                           f"{', '.join(t for t in self.rosters if t != self.me)}")
        name = lambda k: self.p.at[k, "PLAYER_NAME"]
        fa = self._waiver_level(self.effective())[:1].tolist()  # healthy: an injured one would sit in an IL slot
        win = lambda r: 100 * self.outlook(team, {team: self.vec(r[0], r[3], team)})["win"]
        spot, now = win(self._after(team, [], fa)), 100 * self.outlooks[team]["win"]
        give = [{"name": name(k), "worth": round(win(r) - spot, 1), "they_drop": self.names(r[1])}
                for k in self.rosters[self.me] for r in [self._after(team, [], [k])]]
        keep = {name(k): round(now - win(self._after(team, [k], fa)), 1) for k in self.rosters[team]}
        return {"team": team, "build": self.build(team), "spot": self.names(fa),
                "give": sorted(give, key=lambda p: -p["worth"]), "keep": keep}


def switched(snap, team):
    """This week's matchup once `team` is yours (/api/me): the week stays (its dates, `from`, Yahoo's games played /
    left, the totals); the opponent was the old team's, so it's the new team's from the season schedule (none without
    one: This week asks). B1 (audit #13): the switch saved no matchup, so `from` fell back to today and the nights
    from the snapshot's `from` to yesterday were in neither the score so far (_so_far) nor the games left (game_days),
    and an opponent picked after it saved that until Refresh."""
    m = {k: v for k, v in (snap.get("matchup") or {}).items() if k != "opponent"}
    if not m:
        return None
    wk = next((w for w in snap.get("schedule", ()) if w["start"] <= (m.get("week_start") or "") <= w["end"]), {})
    opp = next((t for pr in wk.get("matchups", ()) if team in pr for t in pr if t != team), None)
    return {**m, **({"opponent": opp} if opp else {})}


@functools.lru_cache(maxsize=2)
def _seen_pos(files):
    """{norm(name): positions} as the latest of these snapshot files (name, mtime) to list him showed them."""
    import yahoo
    out = {}
    for f, _ in files:
        for line in open(f, encoding="utf-8"):
            if " - " in line and (m := yahoo.PLAYER.search(line.strip())):
                out[norm(m[1].strip())] = m[3]
    return out


def positions(snap):
    """B20: in a league read from a text snapshot, each player it lists with no positions gets the ones the latest
    snapshot in snapshots/ to list him showed. yahoo.py pads the free agents a snapshot leaves out with none, and
    lineup() then fits them in any slot, C included: Nov 23, 87 of 182 healthy free agents (Danny Wolf, PF/C, in most
    of the best plans); 31 of the 100 padded ones get theirs back (~0.1 s). The rest still fit anywhere. Y3: an API
    pull's free agents carry Yahoo's positions (the 20 rank pages list everyone who's played and isn't rostered:
    nobody padded on Nov 24), so it's skipped there."""
    if snap.get("text") and (miss := [p for ps in [*snap["teams"].values(), snap.get("free_agents", ())] for p in ps if not p.get("pos")]):
        seen = _seen_pos(tuple((str(f), f.stat().st_mtime) for f in snapshots()))
        for p in miss:
            p["pos"] = seen.get(norm(p["name"]), "")
    return snap


IFS = 3  # undecided players a tonight table takes: 2^3 cases, ~2 s each


def if_tonight(make, punt=(), opp=None, names=(), keep=(), what=None):
    """Dec 21 (Martin: "cam boozer might be in or might be out ... same as beef stew ... if both are out it can see what
    to do"): tonight for every mix of the undecided players in or out, side by side. make(what) -> the League on those
    what-ifs (nothing is saved). what: the what-ifs already on.
    who: the undecided, at most IFS: `names` first (anyone with a game to come tonight), then yours listed questionable,
    doubtful or day-to-day (IL slots too), then the best so listed free agent among tonight's 15 best adds who tips no
    earlier (two if none of yours is undecided); each with his tip and the chance he plays. cases: every mix, each {in, out, chance (independent), win (this week, before any add),
    activate / cut (your IL player who then comes in today, and for whom; parked: `win` leaving him in his slot all week), empty (starting slots nobody fills tonight),
    adds: the best 3 adds who'd start tonight and any undecided free agent who's in, `gain` in points of the week's share as streams, net of the drop's season
    cost in the ranking, `win` with him, `worth`: a real gain that doesn't cost the week}. An add must tip at or after the last undecided tip (`by`), and a drop can't have
    tipped before it: you act once the news is in. now: the same adds without waiting, on today's chances. locks: your
    players who tip before `by`, so they can't be dropped once you know.
    ponytail: one deadline a table, the last undecided tip; news usually comes ~30 min before each one's own"""
    base = make(dict(what or {}))
    if base.mode == "points" or not base.sched or not (opp := base._opponent(opp)):
        return None
    d0, clock = base.today, lambda t: datetime.fromisoformat(t).astimezone().strftime("%I:%M %p").lstrip("0")
    tip = {t: g["tip"] for g in base.live.values() if g["date"] == d0 and g["status"] == 1 and datetime.fromisoformat(g["tip"]) > base.now for t in g["teams"]}
    at, name = (lambda k: tip.get(base.nba.get(k))), (lambda k: base.p.at[k, "PLAYER_NAME"])
    if not tip:
        return {"who": [], "can": [], "cases": [], "now": None, "locks": [], "by": None}
    fa = [k for k in sorted(base.fa, key=base._value.get, reverse=True) if at(k) and base.meta.get(k, {}).get("status", "") not in OUT]
    mine = [k for k in base.rosters[base.me] if at(k)]

    def unsure(k):  # listed for tonight and not probable, or day-to-day
        g = base.gameday.get(k)
        return g[2] != "probable" if g and g[0] == d0 else base.meta.get(k, {}).get("status", "") in ("GTD", "DTD")
    up4 = [k for k in mine if unsure(k) or base.meta.get(k, {}).get("status", "") not in OUT]  # not one just out
    asked = [base.find(n) for n in names]
    if bad := [name(k) for k in asked if not at(k)]:
        raise KeyError(f"No game to come tonight: {', '.join(bad)}")
    who = list(dict.fromkeys([k for k in mine if unsure(k)] + asked))[:IFS]
    by = max((at(k) for k in who), default=None)
    def night(lg, after, sit=(), top=0, show=()):
        """That league's tonight: who can still be added at `after`, and who can't be dropped by then."""
        late = [k for k in mine if after and at(k) < after]
        lg = lg._leaning(None, {lg.find(n) for n in keep} | set(late))
        me = lg.me
        act, st, ends = lg._week_side(me, punt)
        _, left, odds = lg._matchup(opp, punt)
        p0 = odds(left[me])
        s0 = float(lg._wscore(p0))
        on = lg._days(act, d0, st, ends).get(d0, [])
        used = lineup(lg.slots, [lg._pos(k) for k in lg._lineup(on)]) if lg.slots else {}
        up = [k for k in lg.il[me] if k in act and st.get(k, d0) <= d0 and at(k)]
        cut = [k for k in act if ends.get(k, "9999") < d0]
        res = {"win": round(100 * float(match_prob(p0, lg.cats, WEEK_LOAD)), 1), "activate": lg.names(up), "cut": lg.names(cut),
               "empty": [sl for i, sl in enumerate(lg.slots) if i not in used], "adds": []}
        if (cap := lg.adds()) and not cap["left"]:
            return (res, []) if top else res
        ok = [k for k in act if k not in cut and k not in up and k not in late and k not in lg.kept and not lg._locked(k)
              and lg.meta.get(k, {}).get("status", "") not in OUT]
        cost = lg._contrib(me, ok, punt)
        pen = lg._surplus(list(cost), punt)
        drops = sorted(cost, key=lambda k: (round(pen[k], 1), cost[k]))[:3]
        room = lg.roster_n > len([k for k in lg.rosters[me] if k not in lg.il[me]]) - len(cut) + len(up)
        clr, rows = lg._clears, []
        for a in [k for k in fa if (not after or at(k) >= after or k in show) and k not in sit and not clr(k)][:40]:
            for d in [None] if room else drops:
                un = lg._handoff(ends, ends, [d], a, d0) if d else ends
                ks, s1 = act + [a], {**st, a: d0}
                if a not in lg._lineup(lg._days(ks, d0, s1, un).get(d0, [])):
                    continue  # he'd sit tonight
                p = odds(lg.week_vec(ks, s1, un))
                rows.append((100 * (float(lg._wscore(p)) - s0), pen.get(d, 0.0), a, d, p))
        seen = set()
        for g, c, a, d, p in sorted(rows, key=lambda r: r[1] - r[0]):
            if a not in seen and (sum(x not in show for x in seen) < 3 or a in show):
                seen.add(a)
                res["adds"].append({"name": name(a), "nba": lg.nba.get(a), "at": clock(at(a)), "drop": d and name(d), "gain": round(g, 1) + 0.0,
                                    "cost": round(float(c), 1), "worth": bool(g - c >= 0.1 and match_prob(p, lg.cats, WEEK_LOAD) >= match_prob(p0, lg.cats, WEEK_LOAD)), "plays": round(100 * lg._plays(a, d0)),
                                    "win": round(100 * float(match_prob(p, lg.cats, WEEK_LOAD)), 1),
                                    "cats": {c_: [round(100 * float(x), 1), round(100 * float(y), 1)] for c_, x, y in zip(lg.cats, p0, p)}})
        return (res, list(dict.fromkeys(a for _, _, a, _, _ in sorted(rows, key=lambda r: r[1] - r[0])))[:15]) if top else res
    # the free agents so listed worth knowing about: not one who tips before your own news is in
    now, rank = night(base, None, top=len(fa))
    own = max((at(k) for k in who if k not in asked), default=None)  # yours that are listed: one added by hand moves nobody off
    who = (who + [k for k in rank if k not in who and unsure(k) and (not own or at(k) >= own)][:1 if len(who) > len(asked) else 2])[:IFS]
    by = max((at(k) for k in who), default=None)
    out = {"who": [{"name": name(k), "at": clock(at(k)), "yours": k in mine, "plays": round(100 * base._plays(k, d0)),
                    "il": k in base.il[base.me], "note": base.inj.get(k, {}).get("note", "")} for k in who],
           "can": [name(k) for k in up4 if k not in who], "by": by and clock(by),
           "locks": [{"name": name(k), "at": clock(at(k))} for k in up4 if by and at(k) < by and k not in who], "adds": base.adds(), "now": now}
    pl, cases = {k: base._plays(k, d0) for k in who}, []
    for mix in itertools.product((True, False), repeat=len(who)) if who else ():
        lg = make({**(what or {}), **{name(k): {"health": "healthy" if x else "sit"} for k, x in zip(who, mix)}})
        no, il = [k for k, x in zip(who, mix) if not x], [k for k, x in zip(who, mix) if x and k in base.il[base.me]]
        row = night(lg, by, no, show=[k for k, x in zip(who, mix) if x and k in fa])
        if il:  # or leave him in his IL slot all week: Yahoo then blocks every add from when his tag drops
            pk = make({**(what or {}), **{name(k): {"health": "healthy" if x else "sit"} for k, x in zip(who, mix)},
                       **{name(k): {"health": "out", "until": shift(base.week_end)} for k in il}})
            row["parked"] = round(100 * float(match_prob((x := pk._matchup(opp, punt))[2](x[1][pk.me]), pk.cats, WEEK_LOAD)), 1)
        cases.append({"in": [name(k) for k, x in zip(who, mix) if x], "out": [name(k) for k in no],
                      "chance": round(100 * float(np.prod([pl[k] if x else 1 - pl[k] for k, x in zip(who, mix)]))), **row})
    return {**out, "cases": cases}


def load(path=DATA / "league.json", refetch=(), what=None, made=None):
    """The league from the snapshot, with every cache refreshed once past its window. refetch: "injuries" and "live"
    (scores()) now, "stats" (this season's stats and box scores) once 15 minutes old: Refresh (Nov 1: a 9:57pm Refresh
    read 1:06pm stats, before the day's games). It keeps each cache's file time (`loaded`), so sources() shows what this copy was
    built from. made: the saved plan picks (moves(), Q30), put on the snapshot before anything is computed
    (moved()); the ones the snapshot already shows, or that can't be made on it, are dropped from the file here."""
    if not Path(path).exists() and Path(path) == DATA / "league.json":  # first run: the demo league (yahoo.demo()
        import yahoo                                                    # writes there, never to another path)
        yahoo.demo()
    live = scores("live" in refetch)
    hours = 0.25 if "stats" in refetch else 12
    logs = gamelogs(CUR, hours)
    # a regular-season game gone final that the box scores don't have yet (M18): this season's stats and box scores
    # again (together, so their games agree, as Refresh does) once half an hour old, not on the 12-hour clock
    if logs is not None and {int(i) for i, g in live.get("games", {}).items()
                             if i.startswith("002") and g["status"] == 3} - set(logs.GAME_ID):
        hours = min(hours, 0.5)
        logs = gamelogs(CUR, hours)
    inj = injuries("injuries" in refetch)
    fp = fantasypros().get("players")  # P1: blended only while the copy is at most FP_STALE days old
    fp = fp if (t := mtime(DATA / "fp_ros.json")) and time.time() - t < FP_STALE * 86400 else None
    raw = positions(json.loads(Path(path).read_text(encoding="utf-8")))
    snap, notes, shown = moved(raw, made)  # Dec 13: a pending claim stays off the roster (_claimed)
    days = lineup_days()
    if shown:
        moves(undo=shown)
    kw = dict(cur=fetch(CUR, max_age_hours=hours), sched=schedule(), opps=opponents(),
              inj=inj, logs=logs, proj=espn(), news=news, inj_at=mtime(DATA / "injuries.json"), what=what,
              listed=listed_on(date.today()),
              habit=habits(days, logs, snap["settings"].get("slots"), _keys_of(snap),
                           (date.today() - timedelta(1)).isoformat()),
              cover=covers(days, logs, snap["settings"], _keys_of(snap), (date.today() - timedelta(1)).isoformat()),
              fpros=fp)
    nxt = copy.deepcopy(snap) if week_done(snap, live, date.today().isoformat()) else None
    lg = League(snap, live=live, **kw)
    if nxt:  # Dec 20: the week's over, so This week can plan the next one (League.next_week(), built when asked)
        lg._ahead = lambda: League(nxt, live=None, today=date.fromisoformat(nxt["matchup"]["week_end"]) + timedelta(1), **kw)
    lg.moves = notes
    lg.checked = lg.checks(raw, days)
    log_checks(lg)
    news_index()  # news() reads it when a card or the News panel asks (My team, at once); fetch it now so its time shows
    lg.loaded = {name: mtime(DATA / name) for _, _, name, _, _ in SOURCES if name != "news_index.json"}
    return lg


def week_done(snap, live, today):
    """The matchup's last day with nothing left to play: Yahoo has no games left for either side and tonight's NBA games
    are final (Dec 20, Martin: "why cant i see my next week game so i can see streams"; Yahoo rolls the matchup over
    overnight). ponytail: with no live scores (fetch failed) Yahoo's count alone decides, and it drops a game at tip."""
    m = snap.get("matchup") or {}
    left = [g.get("left") for g in (m.get("games") or {}).values() if g]
    if m.get("week_end") != today or not left or any(left):
        return False
    return all(g["status"] == 3 for i, g in (live or {}).get("games", {}).items() if i.startswith("002") and g["date"] == today)


CHECKS = DATA / "checks.log"


def log_checks(lg):
    """A9a: each load check that failed, once a day per failure, in data/checks.log ("day check: text"), and on
    stderr (the app's Terminal; the CLI's JSON stays clean)."""
    seen = set(CHECKS.read_text(encoding="utf-8").splitlines()) if CHECKS.exists() else set()
    new = [ln for c in lg.checked if c["ok"] is False and (ln := f"{lg.today} {c['check']}: {c['text']}") not in seen]
    for ln in new:
        print(f"Load check failed: {ln}", file=sys.stderr)
    if new:
        with CHECKS.open("a", encoding="utf-8") as f:
            f.write("".join(ln + "\n" for ln in new))


NOTES = DATA / "notes.md"


def note(text="", close=None):
    """The AI GM's notes for Claude Code (Martin, Nov 3: "can it write stuff down for you to read and see if there's
    stuff to fix"): what Martin flags in the chat that the model gets wrong or misses, appended to data/notes.md as an
    open item (- [ ]), never a code change. Claude Code reads the open ones before new work and ticks them. No text:
    the open notes. close (Martin, Nov 17: "why cant ai gm delete notes"): the open note with that number (1 = the
    first listed) is ticked with `text` as the reason: one it wrote on a misunderstanding. Ticked, not deleted, so
    Claude Code still sees what was flagged and why it was dropped. KeyError without a reason or with no such note."""
    text = " ".join(text.split())
    if close is not None:
        lines = NOTES.read_text(encoding="utf-8").splitlines() if NOTES.exists() else []
        at = [i for i, x in enumerate(lines) if x.startswith("- [ ] ")]
        if not text or not 1 <= close <= len(at):
            raise KeyError(f"Say why, and pick an open note from 1 to {len(at)}" if at else "No open notes")
        i = at[close - 1]
        lines[i] = f"- [x] {lines[i][6:]} — closed by the AI GM {datetime.now():%b %-d}: {text}"
        NOTES.write_text("\n".join(lines) + "\n", encoding="utf-8")
    elif text:
        DATA.mkdir(exist_ok=True)
        with open(NOTES, "a", encoding="utf-8") as f:
            f.write(f"- [ ] {datetime.now():%Y-%m-%d %H:%M} {text}\n")
    open_ = [x[6:] for x in (NOTES.read_text(encoding="utf-8").splitlines() if NOTES.exists() else ()) if x.startswith("- [ ] ")]
    return {"closed": close, "open": open_} if close is not None else {"saved": text, "file": "data/notes.md", "open": open_} if text else {"open": open_}


WATCH = DATA / "watch.json"


def watch(add=None, remove=None):
    """Q32's watchlist, data/watch.json: {name: {since, seen, prev}} (League.watchlist() fills seen / prev). A file,
    not the browser, so the AI GM and every tab read the same list (model.py watch). add / remove: a name as the
    league spells it."""
    w = json.loads(WATCH.read_text(encoding="utf-8")) if WATCH.exists() else {}
    if add and add not in w:
        w[add] = {"since": date.today().isoformat()}
    if remove:
        w.pop(remove, None)
    if add or remove:
        _write(WATCH, json.dumps(w, indent=1, ensure_ascii=False))
    return w


def watching(lg, punt=(), add=None, remove=None):
    """The watchlist's rows on lg (app.py's state, /api/watch, model.py watch), adding or removing a player first
    (KeyError for a name the league doesn't know; one already gone can still be removed as saved); what each one
    looked like at this snapshot is saved, so the next snapshot can say what changed."""
    name = lambda n: lg.p.at[lg.find(n), "PLAYER_NAME"]
    w = watch(add and name(add), remove and (remove if remove in watch() else name(remove)))
    rows, dirty = lg.watchlist(w, punt)
    if dirty:
        _write(WATCH, json.dumps(w, indent=1, ensure_ascii=False))
    return rows


# Q33: the record. data/history.jsonl holds one row per snapshot file, each the league backtest's replay of that
# snapshot (replay(): its own forecast, nothing seen after it, no what-ifs or saved moves), and a `final` row per
# finished week (its last snapshot plus the box scores to its end). League.recap() reads them.
HISTORY = DATA / "history.jsonl"


def outcome(A, B, cats=CATS):
    """A week's real result per category for A against B: 1 won, 0.5 tied, 0 lost. A, B: (..., len(RAW)) totals; TOV
    lower wins, FG% / FT% are makes over attempts."""
    out = []
    for c in cats:
        if c in ("FG%", "FT%"):
            m, a = RAW.index(c[:2] + "M"), RAW.index(c[:2] + "A")
            x, y = A[..., m] / np.maximum(A[..., a], 1e-9), B[..., m] / np.maximum(B[..., a], 1e-9)
        else:
            x, y = A[..., RAW.index(c)], B[..., RAW.index(c)]
            if c == "TOV":
                x, y = y, x
        out.append(np.where(x > y, 1.0, np.where(x < y, 0.0, 0.5)))
    return np.stack(out, -1)


@functools.lru_cache(maxsize=1)
def _replay_data(at):
    """replay()'s caches: this season's box scores, the baseline, the NBA schedule and each game's opponent (D1; {}
    without the file), read from disk once per box-score file time."""
    opp = DATA / f"opponents_{CUR}.json"
    return (gamelogs(CUR), baseline(fetch(LAST), fetch(OLDER)),
            json.loads((DATA / f"schedule_{CUR}.json").read_text(encoding="utf-8")),
            json.loads(opp.read_text(encoding="utf-8")) if opp.exists() else {})


def replay(path, end=None, bank=False):
    """The league as the app stood at snapshot file `path` (backtest.py league's replay, Nov 9): its rosters and
    totals, box scores before its `from`, the day before's last injury feed (data/injuries_<day>.json: a day's archive
    keeps its last copy, after the pull), ESPN's projections from that day or before, FantasyPros' (P1) from the
    FP_STALE days up to it; no live scores, news, what-ifs or saved moves. end: the week counted through that day only (backtest.py league's last snapshot). bank (Q33's final):
    the box scores through `end` banked on its totals instead (_so_far(): each day's starters by _counted()), as of the
    next morning."""
    import yahoo
    s = read_snap(path)
    if Path(path).suffix == ".json":  # an API pull: already built
        snap = {k: v for k, v in s.items() if k not in ("week", "results", "from")}
    else:
        with contextlib.redirect_stdout(sys.stderr):  # build()'s "Left out ..." line stays out of the CLI's JSON
            snap = yahoo.build(s, text=str(path), write=False)
    logs, base, sched, opps = _replay_data(mtime(DATA / f"gamelogs_{CUR}.csv"))
    d = s["from"]
    day = lambda x, n: (date.fromisoformat(x) + timedelta(n)).isoformat()
    past = logs[logs.GAME_DATE < pd.Timestamp(d)]
    cur = past.groupby("key").agg(PLAYER_NAME=("PLAYER_NAME", "last"), TEAM_ABBREVIATION=("TEAM_ABBREVIATION", "last"),
                                  GP=("GAME_ID", "count"), **{c: (c, "mean") for c in ["MIN"] + RAW})
    inj = DATA / f"injuries_{day(d, -1)}.json"
    ps = sorted(x for x in DATA.glob("projections_20??-??-??.json") if x.name[-15:-5] <= d)
    fs = [x for x in DATA.glob("fp_ros_20??-??-??.json") if day(d, -FP_STALE) <= x.name[-15:-5] <= d]  # P1, as load()
    if end:
        snap["matchup"] = {**snap.get("matchup", {}), "week_end": day(end, 1) if bank else end}
    return League(snap, base, cur, sched, json.loads(inj.read_text(encoding="utf-8")) if inj.exists() else {},
                  today=date.fromisoformat(day(end, 1) if bank else d),
                  logs=logs[logs.GAME_DATE <= pd.Timestamp(end)] if bank else past,
                  proj=json.loads(ps[-1].read_text(encoding="utf-8")) if ps else {}, opps=opps,
                  habit=habits(lineup_days(), past, snap["settings"].get("slots"), _keys_of(snap), day(d, -1)),
                  cover=covers(lineup_days(), past, snap["settings"], _keys_of(snap), day(d, -1)),
                  fpros=json.loads(max(fs).read_text(encoding="utf-8")).get("players") if fs else None,
                  listed=listed_on(date.fromisoformat(d) - timedelta(1)))


LINEUPS = DATA / "yahoo_lineups.json"  # every team's lineup on each past day, yahoo.lineups() (Y5)


def _keys_of(snap):
    """{team: its players' names as stats keys (norm())}, for habits()' names."""
    return {t: [norm(p["name"]) for p in ps] for t, ps in snap.get("teams", {}).items()}


def lineup_days():
    """yahoo.lineups()' days: {date: {team: [[name, NBA team, positions, slot], ...]}}; {} before the first fetch."""
    try:
        return json.loads(LINEUPS.read_text(encoding="utf-8"))["days"]
    except (OSError, ValueError, KeyError):
        return {}


def habits(days, logs, slots, rosters=None, until=None, k=HABIT_K):
    """Y5 (Nov 24): each team's lineup habit, a factor on its rest of This week (_rest()). Each day with games a team
    banks the players in its starting slots who played (Yahoo has no auto-subs); the best lineup that day would have
    banked the most of its active players who played that fit the slots (lineup(): a matroid, so its size is the
    most), which is what This week's expected starts assume for every team (_subs(): whoever plays starts). A team's
    banked / best over the season so far, shrunk toward the league's by k best starts, over the league's.
    A day with nobody in a starting slot is left out (B14: the lineup wasn't set; John Ball's three were accidents,
    Martin, Nov 17). Measured on Yahoo's daily lineups Oct 20-Nov 23 (python backtest.py habits): 95.7% banked
    league-wide, Mathmagicians 88.6% and Wesburn 89.1% to Shanghai 99.6%, the same teams low week after week; on
    weeks 2-5's 25 pre-tip snapshots (275 team-days, 150 matchup-days) it beat the shipped rest of the week out of
    sample (each week left out): PTS error 37.2 -> 35.6 a team-day, category log loss 0.4111 -> 0.4040, matchups
    0.3604 -> 0.3431, every week better (fitted only on the days before each snapshot, as the app has it: 36.1,
    0.4049, 0.3463); streaming habits (adds a week) measured worse and aren't in (ROADMAP Y5).
    days: lineup_days(); logs: box scores (gamelogs()); rosters: {team: player keys}, to key the result by the
    league's names (the lineup team sharing the most players on the last day); until: the last day counted.
    -> {team: {f: factor, eff: its banked / best, league: the league's, days: team-days counted}}"""
    if not days or logs is None or not len(logs) or not slots:
        return {}
    on = logs.groupby(logs.GAME_DATE.dt.strftime("%Y-%m-%d")).key.apply(set)
    got, last = {}, None
    for d, teams in days.items():
        if until and d > until or d not in on.index:
            continue
        last, played = d, on[d]
        for t, ps in teams.items():
            act = [(norm(n), pos, s) for n, _, pos, s in ps if s not in IL_SLOTS]
            if all(s == "BN" for *_, s in act):
                continue
            pl = [(pos, s) for x, pos, s in act if x in played]
            b = got.setdefault(t, [0, 0, 0])
            b[0] += sum(s != "BN" for _, s in pl)
            b[1] += len(lineup(slots, [{x for x in pos.split(",") if x} for pos, _ in pl]))
            b[2] += 1
    if not (e := sum(b for b, _, _ in got.values()) / max(sum(i for _, i, _ in got.values()), 1)):
        return {}
    out = {t: {"f": (b + k * e) / (i + k) / e, "eff": b / max(i, 1), "league": e, "days": n} for t, (b, i, n) in got.items()}
    return _by_roster(out, days, last, rosters)


def _by_roster(out, days, last, rosters):
    """habits()' and covers()' {lineup team: x} keyed by the league's names: the lineup team sharing the most players
    with each roster ({team: keys}) on day `last`. As it is without rosters."""
    if not rosters or not out:
        return out
    names = {u: {norm(p[0]) for p in ps} for u, ps in days[last].items()}
    return {t: out[u] for t, ks in rosters.items() if (u := max(names, key=lambda u: len(names[u] & set(ks)))) in out}


def missed(days, logs, settings, until=None):
    """M31: every game a rostered player missed on Yahoo's daily lineups (days: lineup_days()), as `backtest.py fill`
    counted them on the snapshot days (Nov 16): his NBA team played that day (his team in the box scores), he didn't,
    and he'd played before this season (one parked before his first game is counted exactly: vec()). Covered when he's
    in an IL slot with the active spots full (his replacement plays), or in an active slot on a day the team's active
    players who played fill the starting slots (the lineup was full anyway). logs: box scores (gamelogs()); settings:
    the league's (roster, slots); until: the last day counted.
    ponytail: positions aren't checked for the full lineup; the replacement is taken to be waiver level
    -> DataFrame (day, team, run: his n-th straight missed game, il, full, covered)"""
    cols = ["day", "team", "run", "il", "full", "covered"]
    if not days or logs is None or not len(logs):
        return pd.DataFrame(columns=cols)
    g = logs.assign(d=logs.GAME_DATE.dt.strftime("%Y-%m-%d"))
    team_days, played = g.groupby("TEAM_ABBREVIATION").d.apply(set).to_dict(), g.groupby("key").d.apply(set).to_dict()
    team_of, last = g.sort_values("d").groupby("key").TEAM_ABBREVIATION.last().to_dict(), g.d.max()
    spots, starters = settings.get("roster", 13), len(settings.get("slots") or ()) or settings.get("starters", 10)
    rows = []
    for d, teams in sorted(days.items()):
        if d > last or until and d > until:
            continue
        for t, ps in teams.items():
            act = [norm(n) for n, _, _, s in ps if s not in IL_SLOTS]
            full = sum(d in played.get(k, ()) for k in act) >= starters
            for n, nba, _, s in ps:
                k = norm(n)
                nba, before = team_of.get(k) or nba, [y for y in played.get(k, ()) if y < d]
                if d in team_days.get(nba, ()) and d not in played.get(k, ()) and before:
                    il = s in IL_SLOTS
                    rows.append((d, t, sum(max(before) < y <= d for y in team_days[nba]), il and len(act) >= spots,
                                 not il and full))
    m = pd.DataFrame(rows, columns=cols[:-1])
    return m.assign(covered=m.il | m.full)


def covers(days, logs, settings, rosters=None, until=None, k=COVER_K):
    """M31 (Nov 26): each team's own cover rate for missed games, for its season numbers (_arrs()): the share of its
    missed games covered (missed()), shrunk toward FILL by k games. Measured on Yahoo's daily lineups Oct 23-Nov 25
    (python backtest.py fill): 432 missed games, 0.47 covered league-wide; predicting each team's later games from its
    earlier ones (split every day Nov 1-18) the shrunk rate's squared error is 27% under one rate for every team (k 15-25
    best). Nov 26: Mathmagicians 0.25 (6 of 44) to fatty zhou 0.71 (20 of 22). rosters / until as habits().
    -> {team: {f: rate, covered, games}}"""
    m = missed(days, logs, settings, until)
    if not len(m):
        return {}
    by = m.groupby("team").covered.agg(["sum", "size"])
    out = {t: {"f": (int(c) + k * FILL) / (int(n) + k), "covered": int(c), "games": int(n)} for t, (c, n) in by.iterrows()}
    return _by_roster(out, days, max(d for d in days if d <= m.day.max()), rosters)


def history_rows(path=None):
    path = Path(path or HISTORY)
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()] if path.exists() else []


def history(path=None):
    """Q33: data/history.jsonl brought up to date, and its rows. A snapshot file not in it yet gets its row (replay()'s
    League.record(), with the file's final scores and transactions); a week the history has gone past (a later week's
    snapshot, or its end passed) gets its `final`: {team: totals} from its last snapshot (the latest `from`) with the
    box scores to its end, once they're in (the last NBA game day to its end). Rows already there stay, so a row is
    what that snapshot said then. The first run backfills every snapshot in snapshots/ (~25 s); app.refresh() runs it
    after each new one (~1 s), app.live() after a pull that changed something. Text snapshots and, since Nov 23, the
    API pulls' day files (pulls(): one row a day, from the day's first pull the history saw)."""
    with _HISTORY_LOCK:
        return _history(Path(path or HISTORY))


_HISTORY_LOCK = threading.Lock()


def _history(path):
    import yahoo
    rows, y0 = history_rows(path), int(CUR[:4])
    have, n0 = {r["file"] for r in rows if "final" not in r}, len(rows)
    for f in [*snapshots(), *pulls()]:
        if f.name in have:
            continue
        try:
            s = read_snap(f)
            if not (s.get("pulled") and s.get("week") and s.get("from")):
                continue
            lg = replay(f)
            wk = lg.snap.get("matchup") or {}  # the snapshot's own week: lg.matchup rolls on once it's over
            when = lambda w: datetime.strptime(w.split()[2], "%I:%M%p").hour >= 17  # after 5 PM league time: the next day's
            rows.append({"day": (m[0] if (m := re.search(r"\d{4}-\d{2}-\d{2}", f.name)) else s["pulled"][:10]),
                         "file": f.name, "pulled": s["pulled"], "from": s["from"], "week": s["week"]["week"],
                         "start": wk.get("week_start", s["week"]["start"]), "end": wk.get("week_end", s["week"]["end"]),
                         **lg.record(), "results": s["results"], "rosters": {t: [p["name"] for p in ps] for t, ps in s["teams"].items()},
                         "moves": [{"day": yahoo._day(" ".join(t["when"].split()[:2]), y0), "late": when(t["when"]),
                                    **{k: t[k] for k in ("team", "type", "player", "dropped") if k in t}}
                                   for t in s["transactions"]]})
        except Exception as e:  # a snapshot that can't be replayed (a cache missing) is left out, never the rest
            print(f"history: {f.name} left out ({type(e).__name__}: {e})", file=sys.stderr)
    days, done = [r for r in rows if "final" not in r], {r["final"] for r in rows if "final" in r}
    files = {f.name: f for f in [*snapshots(), *pulls()]}
    for w in sorted({r["week"] for r in days} - done):
        last = max((r for r in days if r["week"] == w), key=lambda r: (r["from"], r["pulled"]))
        end = last["end"]
        if not (any(r["week"] > w for r in days) or date.today().isoformat() > end) or last["file"] not in files:
            continue
        logs, _, sched, _ = _replay_data(mtime(DATA / f"gamelogs_{CUR}.csv"))
        nba = [d for ds in sched.values() for d in ds if last["from"] <= d <= end]
        if nba and (logs is None or logs.GAME_DATE.max() < pd.Timestamp(max(nba))):
            continue  # the last night's box scores aren't in yet
        try:
            tot = replay(files[last["file"]], end, bank=True)._so_far()
        except Exception as e:
            print(f"history: week {w}'s final left out ({type(e).__name__}: {e})", file=sys.stderr)
            continue
        rows.append({"final": w, "start": last["start"], "end": end, "file": last["file"],
                     "totals": {t: {c: round(float(x.get(c, 0)), 1) for c in RAW} for t, x in tot.items()}})
    if len(rows) > n0:
        rows.sort(key=lambda r: (r.get("day") or r["end"], "final" in r, r.get("file", "")))
        _write(path, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return rows


def _ids(rows):
    """Q33: who(file, team) = one id per team across the history's snapshots, so a renamed team is the same team (Oct 28
    John Basketball -> John Ball, Nov 1 Big Tuo Plumbing Inc. -> Umbrella Corp, Nov 18 langangsters -> Langangsters):
    each row's teams matched to the row before's by the most players in common (backtest.py league's rule), the id its
    name in the first row it's in, lower case."""
    ids, prev = {}, None
    for r in sorted((r for r in rows if "rosters" in r), key=lambda r: (r["day"], r["pulled"])):
        for t, ps in r["rosters"].items():
            m = max(prev["rosters"], key=lambda u: len(set(ps) & set(prev["rosters"][u]))) if prev else None
            ids[r["file"], t.lower()] = ids[prev["file"], m.lower()] if m and len(set(ps) & set(prev["rosters"][m])) >= 3 else t.lower()
        prev = r
    return lambda f, t: ids.get((f, t.lower()), t.lower())


def _scores(rows, who):
    """{(week, frozenset of team ids): {id: categories won}}: Yahoo's own final scores, as the snapshots list them
    (Part 6's "WEEK 4 FINAL RESULTS": weeks 3-5 so far)."""
    return {(x["week"], frozenset(who(r["file"], t) for t in x["teams"])): {who(r["file"], t): n for t, n in zip(x["teams"], x["score"])}
            for r in rows if "final" not in r for x in r.get("results", ())}


def finished(rows):
    """Q33: each finished week in the history, oldest first, as (call, final): the call is the week's first row (the
    earliest `from`, the latest pull among those: before as few of its games as any snapshot), the final its row."""
    days, out = [r for r in rows if "final" not in r], []
    for f in sorted((r for r in rows if "final" in r), key=lambda r: r["final"]):
        if wk := [r for r in days if r["week"] == f["final"]]:
            first = min(r["from"] for r in wk)
            out.append((max((r for r in wk if r["from"] == first), key=lambda r: r["pulled"]), f))
    return out


def _won(res):
    """A matchup's result from its categories (outcome()): 1 won more than lost, 0.5 level, 0 lost."""
    w, l = int((res == 1).sum()), int((res == 0).sum())
    return 1.0 if w > l else 0.0 if w < l else 0.5


def calls(calls_):
    """How the favourites did: [(the call's odds for one side, 1 / 0.5 / 0 how it went)] -> every call's favourite
    (odds 50%+) by how sure it was, 50-60% up to 90-100%: n, won (ties half), expected (the odds summed)."""
    fav = [(p, y) if p >= 0.5 else (1 - p, 1 - y) for p, y in calls_]
    bins = []
    for lo in (50, 60, 70, 80, 90):
        x = [(p, y) for p, y in fav if lo <= 100 * p < lo + 10 or lo == 90 and p >= 1]
        if x:
            bins.append({"bin": f"{lo}–{lo + 10}%", "n": len(x), "won": sum(y for _, y in x), "expected": round(sum(p for p, _ in x), 1)})
    return {"n": len(fav), "won": sum(y for _, y in fav), "expected": round(sum(p for p, _ in fav), 1), "bins": bins}


def season_record(rows, cats=CATS):
    """Q33: the model's running record, every finished week's call on all its matchups (finished()) against how the
    week ended: `matchups` (each pairing's chance to win the week: Yahoo's final score where a snapshot lists it, else
    the categories' finals) and `cats` (each category's odds against its final), by calls(). The finals' last night
    reads the last snapshot's lineups (_counted), so a close category can come out wrong: Nov 23, 15 of the 18
    matchups Yahoo lists agree, the other 3 off by one or two categories on the last night."""
    ms, cs, who = [], [], _ids(rows)
    yahoo_ = _scores(rows, who)
    for call, fin in finished(rows):
        tot = {who(fin["file"], t): np.array([x.get(c, 0) for c in RAW]) for t, x in fin["totals"].items()}
        for pr in call["pairs"]:
            a, b = (tot.get(who(call["file"], t)) for t in pr["teams"])
            if a is not None and b is not None:
                res, y = outcome(a, b, cats), yahoo_.get((fin["final"], frozenset(who(call["file"], t) for t in pr["teams"])))
                ya, yb = (y[who(call["file"], t)] for t in pr["teams"]) if y else (0, 0)
                ms.append((pr["win"] / 100, (1.0 if ya > yb else 0.0 if ya < yb else 0.5) if y else _won(res)))
                cs += [(pr["odds"][c] / 100, float(y)) for c, y in zip(cats, res)]
    return {"weeks": len(finished(rows)), "matchups": calls(ms), "cats": calls(cs)}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["team", "trade", "ideas", "search", "waivers", "movers", "roster", "week",
                                    "strategy", "news", "compare", "schedule", "move", "sources", "wants", "lineup",
                                    "note", "ahead", "what", "check", "drop", "watch", "today", "tonight", "recap", "playoffs"])
    ap.add_argument("--aim", default="season", choices=list(AIMS),
                    help="strategy, trade, move, waivers, search: aim for the regular season (win %%) or the title (search's goal then defaults to title)")
    ap.add_argument("--activate", default="", help="what --plan: your players to move out of an IL slot")
    ap.add_argument("--park", default="", help="what --plan: your players to move into an IL slot")
    ap.add_argument("--plan", action="store_true", help="what: record a move picked, not made on Yahoo yet (--add, --drop, --activate, --park)")
    ap.add_argument("--undo", help='what: remove a saved pick by its id, or "all"')
    ap.add_argument("--give", default="")
    ap.add_argument("--get", default="")
    ap.add_argument("--mode", default="fair", choices=["fair", "finesse"])
    ap.add_argument("--team", help="limit ideas / search / show roster for one team")
    ap.add_argument("--punt", default="", help='e.g. "FT%%,TOV"')
    ap.add_argument("--lock", default="", help="search: players never traded")
    ap.add_argument("--tier", default="fair", choices=list(TIERS), help="search: how likely they say yes")
    ap.add_argument("--goal", choices=["win", "cats", "team", "title"], help="search: what ranks the deals (default: win, title with --aim title)")
    ap.add_argument("--cats", default="", help='search --goal cats: e.g. "STL,AST". lineup, week, waivers: play for these categories only')
    ap.add_argument("--remove", help="watch: take this player off the watchlist")
    ap.add_argument("--vs", help="search --goal team: the team to beat. week, move, lineup: this week's opponent")
    ap.add_argument("--size", type=int, default=3, help="search: max players per side")
    ap.add_argument("--healthy", action="store_true", help="search: skip injured players you'd get")
    ap.add_argument("--shape", choices=["consolidate", "depth"])
    ap.add_argument("--max-overpay", type=float, help="search: most you'd overpay on the market, in %%")
    ap.add_argument("--outside", type=int, default=0, help="search: role players only, nobody in the market's top N")
    ap.add_argument("--players", default="", help='compare: 2 to 4 players, e.g. "A, B"; tonight: also see these in or out')
    ap.add_argument("--keep", default="", help='week, today: your players no stream may drop, e.g. "John Collins, Paul George"')
    ap.add_argument("--pool", default="", help='week: the only players streams may drop (your pick, no season cost charged), B21')
    ap.add_argument("--skip", default="", help='week, lineup, today: free agents to leave out (taken, or you don\'t want them), e.g. "P.J. Washington"')
    ap.add_argument("--weight", default="", help='week, lineup, today: lean on categories, e.g. "PTS=2" (double) or "PTS=2,TOV=0.5"; 0 to 5, the rest count 1')
    ap.add_argument("--choose", help='week: a path\'s key from Every path ("none" = no move): the plan follows it')
    ap.add_argument("--deep", action="store_true", help="week, lineup: the deep search for the plan (every free agent, every day, ~10 s)")
    ap.add_argument("--no-next", action="store_true", help="week, today: pick streams and the plan on this week alone, not next week too")
    ap.add_argument("--adds", type=int, help="week, lineup: use this many adds: the plan is the best path with that many (0 = no move)")
    ap.add_argument("--add", default="", help="move: the free agent to add")
    ap.add_argument("--drop", default="", help="move: your player to drop (none: an open spot, else who you'd miss least). trade: who you cut to fit the deal, over the model's pick")
    ap.add_argument("--day", help="move: the day this week to make it, YYYY-MM-DD (default: its best day)")
    ap.add_argument("--no-free", action="store_true", help="trade, search: on today's roster, not after your waiver moves")
    ap.add_argument("--their-free", action="store_true", help="trade, search: the other team after its waiver moves too")
    ap.add_argument("--no-streams", action="store_true", help="week, today, lineup: other teams don't stream their open spots this week (M20 off)")
    ap.add_argument("--healthy-fa", action="store_true", help="injured free agents off waivers (Waivers' Healthy only)")
    ap.add_argument("--text", default="", help="note: what to write down for Claude Code (none: list the open notes)")
    ap.add_argument("--close", type=int, help="note: close open note N (1 = the first listed), with --text as the reason")
    ap.add_argument("--week", type=int, default=0, help="ahead (and week / move): weeks after this one, 1 = next week. recap: that week's number (default: last week)")
    ap.add_argument("--weeks", type=int, default=1, help="ahead: how many weeks from --week (4 = a month)")
    ap.add_argument("--player", help="what: the player the what-if is about (none: list them; with --clear: his only). watch: add him to the watchlist")
    ap.add_argument("--line", choices=list(LINES), help="what: " + "; ".join(f"{k} = {v}" for k, v in LINES.items()))
    ap.add_argument("--pct", type=float, help="what: production up or down, in %%")
    ap.add_argument("--min", type=float, help="what: minutes a game")
    ap.add_argument("--health", choices=HEALTH, help="what: healthy from today, out (--until a date, else the season), sit his next game")
    ap.add_argument("--until", help="what --health out: back on this date, YYYY-MM-DD")
    ap.add_argument("--clear", action="store_true", help="what: remove --player's what-if, or all of them")
    a = ap.parse_args()
    if a.cmd == "note":  # no league needed
        try:
            return print(json.dumps(note(a.text, a.close), indent=1, ensure_ascii=False))
        except KeyError as e:
            raise KeyError(e.args[0])
    split = lambda s: [x.strip() for x in s.split(",") if x.strip()]
    both = lambda g: g if a.no_next else g.with_next()  # streams and the plan count next week too
    if a.cmd == "what" and (a.player or a.clear):  # set or clear one, then show what's on (the app picks it up: watch())
        name = a.player and (lg0 := load()).p.at[lg0.find(a.player), "PLAYER_NAME"]
        whatif(name, a.clear, line=a.line, pct=a.pct, min=a.min, health=a.health, until=a.until)
    if a.cmd == "what" and (a.add or a.drop or a.activate or a.park):  # a plan pick (Q30)
        if not a.plan:
            raise KeyError("Moves made on Yahoo come in with the next pull (every 15 minutes); --plan records one picked, not made yet")
        moves(new=load(what=whatif(), made=moves()).made(split(a.add), split(a.drop), split(a.activate), split(a.park)))
    if a.cmd == "what" and a.undo:
        if a.undo not in ("all", *(m["id"] for m in moves())):
            raise KeyError(f"No saved pick {a.undo}: " + (", ".join(f"{m['id']} ({move_text(m)})" for m in moves()) or "none saved"))
        moves(undo=a.undo)
    lg, punt = load(what=whatif(), made=moves()), punts(a.punt)
    lg = lg.healthy_fa() if a.healthy_fa else lg
    lg = lg.no_streams() if a.no_streams else lg
    if a.week and a.cmd in ("week", "move"):  # a later week (the AI GM's Nov 13 note): the schedule-week projection
        a.cmd = "ahead"
    out = {"team": lambda: {**lg.profile(), "roster": lg.team_roster(lg.me, punt), "il_plan": lg.il_plan(punt)},
           "trade": lambda: lg.trade(split(a.give), split(a.get), punt, not a.no_free, a.their_free, split(a.drop), a.aim),
           "ideas": lambda: lg.ideas(a.mode, punt, a.team),
           "search": lambda: lg.search(split(a.give), split(a.get), split(a.lock), a.team, a.size, a.tier,
                                       a.goal or ("title" if a.aim == "title" else "win"),
                                       split(a.cats), a.vs, a.healthy, a.shape, punt, free=not a.no_free,
                                       their_free=a.their_free, max_overpay=a.max_overpay, outside=a.outside),
           "waivers": lambda: lg.waivers(punt, cats=split(a.cats), aim=a.aim),
           "movers": lambda: lg.movers(punt),
           "week": lambda: both(lg.next_week().without(split(a.skip))).this_week(a.vs, punt, keep=[x.strip() for x in a.keep.split(",") if x.strip()], weights=weights(a.weight),
                                        cats=split(a.cats), choose=a.choose, deep=a.deep, adds=a.adds, pool=split(a.pool) or None),
           "strategy": lambda: lg.strategy(a.size, aim=a.aim),
           "news": lg.roster_news,
           "compare": lambda: lg.compare(split(a.players), punt),
           "schedule": lambda: lg.planner(punt),
           "lineup": lambda: lg.next_week().without(split(a.skip)).this_week(a.vs, punt, keep=split(a.keep), weights=weights(a.weight), cats=split(a.cats), choose=a.choose,
                                                                 deep=a.deep, adds=a.adds)["lineups"],
           "move": lambda: lg.add_drop(a.add, a.drop or None, punt, a.vs, a.day, a.aim),
           "sources": lg.sources,
           "roster": lambda: lg.team_roster(a.team or lg.me, punt),
           "wants": lambda: lg.wants(a.team),
           "ahead": lambda: lg.weeks_ahead(a.week, a.weeks, split(a.add), split(a.drop)),
           "what": lambda: {"players": lg.whats(), "moves": lg.moves},
           "check": lambda: lg.roster_check(punt),
           "drop": lambda: lg.drops(punt, a.vs),
           "watch": lambda: {"watch": watching(lg, punt, a.player, a.remove)},
           "today": lambda: both(lg.next_week().without(split(a.skip))).game_night(a.vs, punt, split(a.keep), weights(a.weight)),
           "tonight": lambda: if_tonight(lambda w: load(what=w, made=moves()).next_week().without(split(a.skip)), punt, a.vs,
                                         split(a.players), split(a.keep), whatif()),
           "recap": lambda: (history(), lg.recap(a.week or -1))[1],
           "playoffs": lambda: {**(lg.playoff_view() or {}), "dates": lg.dates()}}[a.cmd]()  # M30
    # no indent, and a trade's player cards last: the AI GM chat (claude -p) shows only a 2 KB preview of output over
    # ~30 KB, and an indented trade ran 33 KB, its playoff and title odds past the cut (Nov 7 note)
    if a.cmd == "trade":
        out.pop("vs_cats", None)  # the app's Head-to-head only: 5 KB, and a trade is at the limit already
        out = dict(sorted(out.items(), key=lambda kv: kv[0] in ("give", "get", "cats_detail", "roster_after")))
    if lg.what and isinstance(out, dict):  # every number above is on these what-ifs (Q27): say so first
        out = {"what_if": [f"{w['name']}: {w['text']}" for w in lg.whats()], **out}
    if lg.moves and isinstance(out, dict) and a.cmd != "what":  # and on these plan picks (Q30)
        out = {"roster_moves": [m["text"] + " (planned, not made on Yahoo yet)" for m in lg.moves], **out}
    print(json.dumps(brief(a.cmd, out), ensure_ascii=False))


def brief(cmd, out):
    """news and strategy cut to what the AI GM chat can read (Nov 11: news printed 53-104 KB, strategy 82 KB, so the
    chat saw a 2 KB preview of each). The app's own views keep everything.
    news: your players' items whole; a teammate's latest one, headline only; past 27 KB the oldest go, teammates' first.
    strategy: buy / sell rows down to the fields the gm skill names, and plans (steps, buy, sell) for the builds it
    would quote: the best 8, balanced, the pick and the title pick (or, aiming for the title, the season pick)."""
    if cmd == "news":
        seen = set()
        out = [x if x["mine"] else {k: v for k, v in x.items() if k != "story"} for x in out
               if x["mine"] or not (x["name"] in seen or seen.add(x["name"]))]
        while len(json.dumps(out, ensure_ascii=False)) > 27000:
            out.remove(next((x for x in reversed(out) if not x["mine"]), out[-1]))
    if cmd == "strategy":
        quoted = [(), tuple(out["pick"]), tuple(out.get("title_pick") or out.get("season_pick") or ())]
        for i, b in enumerate(out["builds"]):
            for k in ("buy", "sell"):
                b[k] = [{f: x[f] for f in ("name", "team", "fit_rank", "mkt_rank", "gap", "why") if f in x} for x in b[k]]
            if i >= 8 and tuple(b["punt"]) not in quoted:
                del b["steps"], b["buy"], b["sell"]
    return out


if __name__ == "__main__":
    try:
        main()
    except KeyError as e:  # bad input (a name, a date, a week): one line of JSON the AI GM can read, as the app's routes return
        print(json.dumps({"error": str(e.args[0] if e.args else e)}, ensure_ascii=False))
        sys.exit(1)
