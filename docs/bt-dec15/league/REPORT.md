# Matchup odds, advice and opponents: what the replay says (Dec 15)

**Status:** the Mac restarted mid-run and wiped the first copy's outputs. Everything below was rerun in this folder except the 14-day timing table,
`backtest.py jumps`, `habits` and `league`, the lineup-habit shares and the 4-day check against the app's own list (first run, outputs in `TRANSCRIPT.md`).
The simulated and real-league odds came out identical. The advice replay moved by up to 0.02 categories in weeks 2-3 for other teams (weeks 4-7 and
Martin's rows identical); it repeats exactly on the same data, so the likely cause is the data refreshed at 13:40 between the two runs, not proven.

Real league: 48 stored snapshots, weeks 2-7, 36 matchups (6 of them Martin's), truth = Yahoo's daily lineups x box scores (equal to
Yahoo's own final totals in 35 of 36 team-weeks). Everything else: simulated 12-team leagues on the real box scores and injury
reports of 2021-22 to 2025-26, each constant fitted on four seasons and scored on the fifth, 2026-27 never fitted on. Intervals are
95%, resampling matchups, team-weeks or season-weeks, never rows. Nothing in `model.py` or `backtest.py` was changed.

## 1. Verdict

1. **The three losses look like bad luck: no lean toward Martin was found, but his own six matchups can't rule one out.** If 61 / 64 / 70%
   were exactly right he still loses all three 1 time in 24. Across 69,000 simulated matchups favourites won 0.2 points less often than
   called (-0.7 to +0.3). Seeing a 5-point lean takes about 700 real matchups.
2. **The advice works, the order at the top doesn't.** The app's #1 pickup really gained +0.16 categories a week (+3.7 win points), and the top
   three beat what managers really added by 0.06 categories. The #1 did not beat #2 through #10, and its promised gain runs about 20% high.
3. **One number is lopsided: the win % "after the plan" counts your adds and not your opponent's.** The average opponent's later adds cost you
   5 points (2.9 to 7.3). The plain headline counts neither side's and is fair.

## 2. Every question tested

Around 300 intervals were looked at, so about 15 would miss zero by luck. "Real" below means the same sign in every season (or the
interval clear of zero on a question asked in advance); a lone hit is called noise.

Planted errors, all caught: one side's totals raised 2 / 5 / 10% -> its calls read 2.9 / 7.2 / 13.9 points too high; odds made 30% too sure ->
-3.5; the advice's predictions shuffled within the day -> rank correlation +0.43 falls to +0.01; playoff odds made 1.4x too sure -> said 88,
happened 82; the timing simulator's lineup swaps against lineups rebuilt by hand, 300 of 300 equal.

### The odds

| question | n | result | interval | held in | verdict |
|---|---|---|---|---|---|
| Real league, favourites' wins minus called, first call of the week | 36 matchups | +7.1 points | -7.2 to +19.9 | one season | can't tell |
| same, every snapshot | 288 matchup-days, 36 matchups | -0.9 | -11.3 to +8.2 | - | can't tell |
| Real league, categories, first call / every snapshot | 324 / 2,592 | +4.3 / +1.0 | -0.6 to +8.9 / -1.4 to +3.1 | - | no bias seen |
| **Martin's own categories, won minus called** | 6 matchups | -2.2 (first calls -3.6) | -9.6 to +5.4 | - | can't tell |
| Martin's totals against expected, first call | 6 team-weeks | PTS +5%, REB +4%, AST +9%, BLK -10%, TOV +19% | - | - | not overrated; others PTS +3.5% |
| Simulated, 7-day, Monday call, favourites | 69,000 (worth ~31,000 independent) | -0.2 | -0.7 to +0.3 | -1.3 -1.1 +0.4 0.0 +0.9 | **fair** |
| same, 2026-27 (never fitted on, only 6 weeks) | 3,600 | +1.9 | +0.8 to +3.0 | - | too cautious if anything |
| same, categories | 621,000 | +0.9 | +0.6 to +1.2 | 5 of 5, 2026-27 +2.6 | real, small: a little too cautious |
| Called 60-65% / 65-70% | 9,682 / 8,831 | won 62.4 of 62.5 / 68.4 of 67.5 | -1.0 to +0.8 / -0.2 to +2.0 | - | fair |
| By day of week, Monday to Sunday | same | -0.2, 0, +0.4, +0.6, +0.9, +1.2, +0.8 | about 0.3 each way | - | real, small: late in the week slightly too cautious |
| 14-day matchups | 33,000 (worth ~12,000) | -1.0 | -1.9 to -0.2 | -2.7 -3.2 +0.7 -0.4 +0.5; 2026-27 +4.1 | no effect: the sign flips |
| By category | 69,000 | FG% +2.5, REB +2.6, AST +3.1, 3PM +1.0; STL -1.6, PTS -0.9 | about 0.6 each way | FG%, REB, AST, 3PM, STL 5 of 5 | real, small (see 4c) |
| Short weeks (fewest scheduled games) | five groups | -0.8 to +0.6 | all include 0 | - | no effect |
| A side carrying more hurt players: is it overrated? | 56,600 | 0.0 to +0.7 | include 0 | - | **no effect** |
| Both sides together carry 10+ hurt players | 10,329 | favourite -1.8 (0-3 hurt: +1.7) | -2.9 to -0.6 | same in all 3 sets of leagues, which share the same games | probably real, small |
| A team drafted on the model's own numbers: overrated by the model? | 11,500 | +1.3 | -0.3 to +2.8 | 3 of 5 positive | **no effect** |

### Luck

| question | answer |
|---|---|
| Lose all three of 61 / 64 / 70% if fair | 4.2%, 1 in 24. If each were 5 points too high 6.3%, 10 too high 9.0% |
| His six calls expected 3.9 wins, he has 2 | that bad or worse 10.8%; a 3-loss run somewhere in those six 8.2% |
| Some team of 12 having a 3-loss run in six weeks | 99% (each at 50%, taken as independent) |
| A 3-loss run in a 20-week season at 60% / 65% every week | 56% / 43% |
| Matchups needed to see a 5-point bias | 714 for an 80% chance of seeing it (36 seasons of his matchups, or about 6 seasons of the whole league's); a 10-point one 179 |

### Injured players

| question | n | result | verdict |
|---|---|---|---|
| Real league: games expected from players dated out, first call | 69 player-weeks | 99.2 expected, 94 played (95%) | no over-count |
| The other 11 teams / Martin | 60 / 9 player-weeks | 86.3 -> 89 / **12.9 -> 5** | his were unlucky: nine random ones do that badly 2.6% of the time. Langangsters had 7.1 -> 0 |
| Every snapshot, others / Martin | 485 / 58 rows | 480 -> 558 / 59 -> 33 | the model is a bit low for others |
| Weeks 6-7, Ball and Lillard | 2 | 2.75 + 2.63 expected, 0 played | knowing it, week 7 was a 48% call, not 69% |
| All his calls with every injury known ahead | 6 | 29->23, 77->79, 83->79, 53->53, 65->61, 69->48 | injuries cost him about 21 points in week 7, little elsewhere |
| In an IL slot with no later date (the model has him back now) | 27 player-weeks | 51.3 expected, 38 played (-0.5 a player, -1.0 to 0.0) | lean to too high; small sample |
| Five seasons, a held-out chance by games missed, listed out / doubtful | 5,045 games | played / expected 1.10 1.14 1.01 0.96 0.97, 2026-27 1.00 | predictable to within 10-15% a season |
| One hurt player's week | same | off by 1.15 games (sd) on 1.07 expected; 23% of those expected 1.5+ games play none | a no-show is ordinary |
| ESPN's near dates this season, all 20+ minute players: games expected minus played, by games already missed (rerun) | 160 players, 460 dates, 1,270 player-games | played minus expected, share of games: missed 0-2 +0.06 (0.00 to +0.12), 3-5 +0.07, 6-10 +0.03, 11+ -0.05, not played yet -0.04 | no effect by length of absence; if anything too low for short ones |

### Opponents

| what the model assumes | what they did | cost |
|---|---|---|
| no adds by swapping; only open spots are filled (0.10 starts a team-week) | 1.77 adds a team-week (none in 31% of them, all 4 in 21%; Shanghai 3.1, Kerala 2.9, Wesburn 0); 53% gone within 7 days. +2.1 starts, +20.9 PTS net of who they dropped (+3.6%) | **-0.20 categories (-0.29 to -0.12), -5.0 win points (-7.3 to -2.9)** if only their side is counted; every week -1.4 to -10.0 |
| counting both sides' average adds | - | none: log loss 0.5491 -> 0.5500, categories 0.5410 -> 0.5418 |
| lineup habit (`_habit`, Y5) | teams bank 96.6% of the starts their best lineup gives (Mathmagicians 92, Wesburn 93, Kerala 93, Shanghai 99.7, Martin 99.1) | on weeks 6-7, after its fit: PTS error -0.1 (-2.0 to +2.0), matchups -21e-3 (-73 to +26). Can't tell |

### The advice, replayed (312 team-days, 72 team-weeks, consecutive days with the same pick counted once)

| question | n | result | interval | verdict |
|---|---|---|---|---|
| Top pickup against no move, this week | 238 picks | said +0.200 categories / +4.7 points, real **+0.160 / +3.7** | +0.132 to +0.189 / +2.9 to +4.5 | real |
| the same, Martin's | 28 picks | said +0.117 / +2.6, real +0.096 / +2.1 | +0.054 to +0.136 / +0.8 to +3.3 | real, smaller |
| How often it helped / hurt | 238 | 77% / 20% (Martin 64% / 25%) | - | - |
| Is the #1 pick's gain overstated? | 238 | by 0.040 categories, about a fifth; ranks 2-10 by 0.003 | +0.017 to +0.062 | real: the top of a list is partly luck |
| #1 against #2 / #3 / #4-5 / #6-10 | same days | +0.004 / -0.011 / +0.016 / +0.015 | all include 0 | **no difference seen** |
| #1 against #11-20 | same days | +0.034 | +0.012 to +0.056 | real |
| Order over all free agents / inside the top 10 | same | 0.43 / 0.06 rank correlation | 0.39-0.47 / 0.01-0.10 | real / next to nothing |
| Who to drop: the pick against the rest of the roster, next 14 days | 145 picks | 14.6 against 33.6 total value; worst 3 of the roster 46% of the time (chance 23%) | -19.0, -22.2 to -15.9 | real |
| the same, Martin's | 23 | 20.8 against 37.8 | -17.1, -21.4 to -13.1 | real |
| Best free agent by season value against the man to drop | 145 | +7.6 total value over 14 days | +2.5 to +12.6 | real |
| Real adds by all managers: how the model had them | 106 of 128 | median 22nd of 184 this week, 14th by season value; said +0.115, real +0.128 | +0.082 to +0.173 | rated fairly |
| Model's #1 that day minus the real add, all teams | 106 | +0.039 categories (first run +0.058, +0.013 to +0.106) | -0.021 to +0.097 | **can't tell**: it changed sides between two runs |
| Average of the model's top 3 minus the real add | 106 | +0.064 (first run +0.069) | +0.024 to +0.107 | real, small |
| #1 minus Martin's own adds | 12 | -0.046 | -0.188 to +0.089 | can't tell |
| Next 14 days, model's top 3 by season value minus the real add | 106 | +1.0 total value | -4.2 to +6.5 | no difference |

### Timing of adds
My own add-timing simulator (nothing shared with `backtest.py stream`): one side adds by a rule, the other stands still, the forecast is
remade every morning from that morning's lines and the evening before's injury report. "Planner" = each add waits for its best day:
my imitation of the app's `_plan()`, not the same code. From the first run (14.7 min).

14-day matchups, 9,900 team-matchups, 55 season-weeks:

| rule | categories won | against the planner | interval | by season | matchups won |
|---|---|---|---|---|---|
| no adds | 4.53 | -0.702 | -0.752 to -0.652 | 0 of 5 better | 50.1% |
| add as soon as anything gains | 5.03 | **-0.201** | -0.229 to -0.175 | 0 of 5 | 62.5% |
| planner | 5.23 | - | - | - | 66.7% |
| keep 1 for week 2 | 5.25 | +0.016 | +0.003 to +0.029 | 5 of 5 (+0.005 to +0.028) | 66.8% |
| **keep 2 for week 2 (ROADMAP S1)** | 5.24 | +0.013 | -0.006 to +0.034 | **2 of 5** (+0.020 -0.007 -0.004 -0.009 +0.066) | 67.0% |
| keep 3 for week 2 | 5.22 | -0.006 | -0.029 to +0.019 | 2 of 5 | 66.7% |
| all 4 in week 2 | 5.14 | **-0.092** | -0.127 to -0.058 | 0 of 5 | 64.5% |
| keep 2 until one of yours is newly out, else week 2 | 5.25 | +0.018 | +0.007 to +0.031 | 5 of 5 (+0.013 to +0.027) | 67.3% |
| one each half-week | 5.24 | +0.012 | -0.011 to +0.035 | 4 of 5 | 66.8% |

Read: adding well matters (+0.7 categories), rushing costs 0.2, saving all four costs 0.09, and everything in between is the same to
within 0.02 categories. ROADMAP's S1 (+0.019 ± 0.012, every season) is not confirmed: about the same size here, but the sign
flips between seasons and the interval includes zero. The planner
already leaves 0.8 of its 4 adds for week 2 on its own.

7-day matchups, 11,040 team-matchups, 115 season-weeks (finished after the restart):

| rule | categories won | against the planner | interval | by season | matchups won |
|---|---|---|---|---|---|
| no adds | 4.49 | -0.799 | -0.836 to -0.762 | 0 of 5 better | 50.2% |
| add as soon as anything gains | 5.05 | **-0.231** | -0.254 to -0.209 | 0 of 5 | 63.4% |
| planner | 5.28 | - | - | - | 68.6% |
| no adds before Wednesday / Thursday / Friday | 5.22 / 5.18 / 5.10 | **-0.060 / -0.106 / -0.185** | none includes 0 | 0 of 5 each | 66.9 / 66.2 / 64.1% |
| keep 1 to Friday / Saturday | 5.29 / 5.29 | +0.006 / +0.003 | -0.004 to +0.016 / -0.009 to +0.015 | 5 of 5 / 2 of 5 | 68.6 / 68.3% |
| keep 1 for late news | 5.28 | -0.009 | -0.019 to +0.002 | 1 of 5 | 68.2% |
| only 2 adds a week | 5.00 | -0.281 | -0.299 to -0.262 | 0 of 5 | 62.3% |

Read: use all four adds, each on its best day. Sitting on every add until midweek costs 0.06 to 0.19 categories; holding one back neither helps
nor hurts; holding one for news gains nothing. The other side never adds here and there are no positions, so the gaps between rules
count, not the levels.

### Season, playoff and title odds
| question | n | result | verdict |
|---|---|---|---|
| Martin's odds from one day to the next, as said then | 48 days | mean / largest change: season 0.38 / 4.4, playoffs 0.51 / 2.8, title 1.08 / 10.8 points (Nov 27) | `backtest.py jumps` finds a cause for all 336 changes past its cutoffs, 0 unexplained |
| How much is the simulation's own noise? | same snapshot, 12 seeds, 4,000 sims | sd: playoffs about 0.5 points (worst team 1.1), title 0.4 (worst 0.8) | none of it shows in the app, whose seed is fixed |
| Playoff odds on five seasons (`backtest.playoffs`, shipped constants; finished after the restart) | 200 leagues, 45,600 team-Mondays | said 12 / 30 / 50 / 71 / 88 / 99%, happened 11 / 30 / 50 / 70 / 89 / 99% | **calibrated**; no bin is off by more than 4 points in any season |
| Title odds, the same | same | said 0.7 / 3.4 / 7.4 / 13.9 / 23.6 / 34.8%, happened 0.9 / 4.5 / 7.7 / 13.1 / 21.9 / 32.7% | calibrated under 20%. At 20%+: -1.8 points (-5.5 to +2.2), can't tell: one champion a league, and leagues of a season share the same games |
| Title odds of 20-30% on Mondays 6-10, where the league is now | 735 | said 23.6%, happened 19.3% (-4.2, -8.8 to +0.7), low in 4 of 5 seasons | can't tell; maybe a few points high |
| Normal movement | same leagues, week to week | playoffs 6.6 points, title 2.0 | his changes are ordinary |

## 3. Bugs found

No bug that moves a matchup call was found. Two things to fix or relabel:

1. **"After the plan" win % is lopsided.** `model.py:4972` and `:4999` (each stream's and path's `win`) and `:4620` put your planned adds against
   the opponent's `_rest()` (`model.py:2974`), which holds none of his swap adds. Reproduce: `.venv/bin/python bt_cost.py | tail -8`, then
   `.venv/bin/python bt_cost_ci.py`. The level is about 5 points too high at a first call; how
   much the gains between your own paths shift was not measured.
2. **`backtest.py league` always ends "data/history.jsonl DIFFERS"** (`backtest.py:1689`; its docstring at `:1600` says "they must agree"). It
   compares today's replay with calls stored by older versions of the model, so they can't. The check can no longer catch anything.
   Reproduce: `.venv/bin/python backtest.py league | tail -2`.

Mine: when the scripts were rebuilt after the restart one in-place edit to `bt_sim.py` was missing; it crashed, was put back, and the
simulated results came out identical to the first run.

## 4. Proposed changes, ranked

| | change | measured gain | risk |
|---|---|---|---|
| a | Show pickups within 0.02 categories of the best as a tie, and say so in the AI GM; let season value or the drop's cost break it | no gain in wins; it stops a coin flip being sold as a ranking. #1 against #2-10 is -0.011 to +0.016, all intervals include 0. Nothing held out: it's a wording change | none to the numbers. The list gets less decisive |
| b | Label the after-plan win % "if he makes no moves", or take the opponent's usual adds off it | a 5-point overstatement removed (2.9 to 7.3). It does not make calls more accurate: log loss is unchanged when both sides' adds are counted | one opponent's habit is noisy (by team -15 to 0 points), so use the league's average, not his own. `backtest.py habits` already found the per-team version worse |
| c | Category sharpness: the weekly misses in FG%, REB and AST are 0.82-0.87 of what `DISPERSION` / `PCT_NOISE` (`model.py:193-196`) assume, STL and PTS 1.04-1.05 | held out, categories -0.5 to -1.7e-3 log loss in every season by variance, -1.7 to -2.6e-3 by a plain factor; 2026-27 -2.4 / -3.4e-3. Matchups: between -1.3 and +1.5e-3, no gain by variance | **don't ship yet.** On the real 36 matchups it is +3.3e-3 (worse; -3 to +11), and the simulator has no teammate lifts or adds. Worth about 3 points on a 70% rebounds or assists call, nothing on the matchup |
| d | ROADMAP S1 (hold 2 adds for week 2) | +0.013 categories a 14-day matchup (-0.006 to +0.034), 2 of 5 seasons; with two such matchups a season, about 0.03 categories a year | **don't build it as a rule.** Keeping 1, or 2 until someone is newly out, held in 5 of 5 but is worth +0.016 to +0.018. Telling Martin "holding one or two adds costs nothing, rushing does" is accurate and free |

Not proposed: shrinking the matchup odds, discounting injured players' games further, or an own-team correction. The data show no such lean.

## 5. What could not be tested

- **Whether the odds lean Martin's way in this league.** Six matchups. The interval on his categories is 15 points wide.
- **Weeks 6-7 as a clean test.** Weeks 2-5 helped fit `_habit` and `RETURN_LATE`, so only 12 matchups came after, two of them his.
- **ESPN's return dates in past seasons.** No archive, so five-season injury results use the NBA's own reports; the ESPN rule is checked on this season only.
- **Positions, IL slots, teammate lifts and adds in the simulated leagues.** They have none. Both sides' totals land 2-3% over there, evenly.
- **Trade advice and Start / sit.** Not in this brief; not replayed.
- **The deep search and choosing the number of adds.** The replay used the app's quick ranking (equal to the app's own streams list on the 4 days compared).
  The add-by-add plan as a whole was replayed only in the timing simulator, which has its own planner.
- **Real opponents' reactions** (a manager who adds because you did).
- The injury-report file was used as given. Every forecast reads the report of the evening before, never the same day's, so the rows of games
  already under way can't leak in; it also means late scratches known by 5 PM aren't used.

## 6. Commands

From this folder. `./run_all.sh` rebuilds the data and runs every check except the four slow ones below, about 3 min; `./run_all.sh fast` uses the
stored pickles in `out/`, about 1.5 min. Output lands in `out/<name>.txt`.

| command (`.venv/bin/python ...`) | what | time |
|---|---|---|
| `bt_league.py collect`, then `check` | the real league: every snapshot's calls and what happened; check = against Yahoo's finals | 55 s |
| `bt_real.py`, `bt_hurt.py`, `bt_hurt_luck.py`, `bt_opp.py`, `bt_habit67.py`, `bt_luck.py`, `bt_odds_moves.py` | calibration, injuries, opponents, luck, daily movement | 1-4 s each |
| `bt_cost.py`, `bt_cost_ci.py` | calls with injuries known; opponents' adds and the interval | 17 s, 7 s |
| `bt_dates.py` | ESPN's dates this season | 41 s |
| `bt_sim.py prep`, `bt_sim.py run 100`, `bt_sim_report.py` | five seasons of simulated leagues | 19 s, 18 s, 5 s |
| `bt_arrive.py`, `bt_fix.py`, `bt_spread.py` | NBA-report arrivals; category sharpness and the planted errors | 1 s, 6 s, 27 s |
| `bt_advice.py collect`, `bt_advice_report.py`, `bt_adds.py` | the advice replayed | about 5 min, 1 s, 2 s |
| `bt_timing.py check`, `run 14 30`, `run 7 16`, `report` | timing of adds | 0 s, 15 min, 8 min, 1 s |
| `bt_season.py 40` | playoff and title odds | 2 min 20 s |
| `PYTHONHASHSEED=1` (then 2) `bt_advice_seed.py 12` | 26 team-days of the advice replay twice: identical | 45 s each |

The slow ones use 2 processes. `bt_sim.py prep` and everything after it need `data/nba_injury_reports.csv`.
