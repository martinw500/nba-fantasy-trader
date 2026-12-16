# What moves a player's next games that the model misses

Folder: `/Users/martin/Code/nba-fantasy-trader/.worktrees/bt/factors`. Seasons 2021-22 to 2025-26 (each scored by weights
fitted on the other four), 2026-27 to Dec 14 as the untouched test. **Status: first written from the measurements made before
the restart; section 7 says which of them were rerun on rebuilt tables and whether they matched.**

## 1. Verdict in three lines

1. **One thing is worth changing: minutes of players outside the top 156.** This week's line is slow to follow a fringe
   player's role. Moving his minutes 40% of the way to his last 3 games' (less what teammates' injuries gave him) cuts the
   minutes error 6.6% and the 9-category error 0.7%, in all five seasons. `fix_week_minutes.diff` does it.
2. **For the top 156 the model is at its limit.** All 46 factors together change the held-out 9-category error by
   -0.03% [-0.16, +0.10]. Home court is the only one that helps alone (0.13%), and it is too small to change a pick.
3. **Single games are mostly noise.** Squared error is 4.3% (regulars) and 6.3% (fringe) above what a perfect knowledge of
   each player's true level would leave. The fix makes lines more accurate; it hardly changes which pick-ups are best.

## How it was measured

One row per player per team game: the model's own This week line as of that morning (`ros()` net of `had()`, plus `lifts()`
for who was out on the NBA's 5 PM report, times `opp_factors()`), and what he then did. Regulars = season rank 1-156 by the
model's line that day, fringe = 157-400. "Value" = the 9 categories added up as z-scores, 0 = an empty slot.
"Gain" = % of squared error removed on the season held out; brackets are 95% intervals clustered by day and by player;
"5/5" = seasons with a gain above zero. Games he played: 46,566 regulars, 63,140 fringe; 2026-27: 2,837 and 3,957.

Error of the model as it is, a game: regulars 5.43 minutes / 7.50 value (squared 29.45 / 56.19); fringe 6.73 / 5.96 (45.34 / 35.57).

Checks on the method, all passed: scrambling every box score from day D on changed no input (3 days tried), changing
yesterday's changed 116-120 of them; planted effects came back (home 0.060 planted, 0.061-0.066 found; minutes carry
0.25 planted, 0.248-0.256 found); shuffled factors gain 0; 200 made-up factors, the 95% intervals covered zero 200 times, so
they are too wide, not too narrow. The table's line agrees with the app's own replayed line (2026-27, 38 days): minutes
correlation 0.974 regulars, 0.969 fringe; mean gap 0.11 and -0.02 minutes; the app's error is within 1% of the table's.

**How many things were tested:** about 830 held-out cells (46 factors plus two references x 2 pools x 3 horizons x 3
measures), about 450 group averages, 25 minutes rules, 13 pick rules. At 95%, some 5% of true nothings look like something,
so only gains that hold 5 of 5 seasons and whose interval clears zero are called real.

## 2. Every factor

Gain alone, next game, on top of a plain recalibration of the line. MIN = minutes, VAL = 9-category value.
"Real" = value gain's interval above zero in 5/5 seasons (or stated). "No effect" = the interval rules out a useful gain
(0.1%) for value. "Minutes only" = it moves minutes, but not the 9 categories.

### Recent form

| Factor | Regulars MIN / VAL | Fringe MIN / VAL | Verdict |
|---|---|---|---|
| Minutes, last 3 games (net of lifts) | +0.58 [.35,.80] / +0.01 [-.01,.03] | **+6.22 [5.54,6.90] / +0.63 [.49,.77]**, 5/5; 2026-27 +6.93 / +0.99 | **Real, fringe only** |
| Same, last game / 5 games / 7 days / 14 days | 14 days +0.76 / +0.01 | +5.54, 5.47, 5.77, 5.34 / +0.60, .50, .55, .49 | Same thing; 3 games is best |
| Shot attempts per minute | 0 / -0.02 | 0 / 0.00 to 0.01 | No effect |
| Hot or cold shooting | 0 / -0.02 | 0 / +0.01 (3 games), +0.03 (14 days); 9-cat -0.05, 0/5 | No effect |
| Per-minute output | 0 / -0.06 | 0 / -0.02 | No effect |
| Whole stat line, last 14 days | +1.18 / -0.07 | +3.35 / +0.09 | Worse than minutes alone |
| Model's own misses, last 3 / 10 games | +0.71, +0.77 / -0.06, -0.07 | +5.15, +3.69 / -0.01, +0.01 | Worse than minutes alone |
| Became a starter (top 5 in minutes lately) | +0.60 / +0.03 [.01,.06] 5/5 | +2.49 / +0.25 5/5 | Real, but it is recent minutes again |
| Volatile minutes | +0.07 / +0.01 | +0.38 / +0.03 5/5 | Too small; does not predict bigger misses either (0.97-1.03) |

A 3-game rise in minutes keeps, per minute: rank 1-50 -0.04, 51-100 0.13, 101-156 0.22, 157-200 0.30, 201-250 0.39,
251-300 0.40, 301-400 0.44. It fades slowly: fringe 0.40 next game, 0.37 over 3 games, 0.34 over 14 days. Each season
0.35-0.49. Three hot games with flat minutes are worth -0.06 (regulars) and +0.08 (fringe) value next game: nothing.

### Coming back, and his own health

| Factor | Regulars MIN / VAL | Fringe MIN / VAL | Verdict |
|---|---|---|---|
| First games back, by length of absence | +0.22 / -0.07 | +0.97 / +0.08 4/5 | Minutes only. Injury first game back, fringe: -0.5 min, -0.10 value |
| First games back, by reason (injury, illness, rest, coach) | -0.01 / -0.05 | +1.04 / -0.01 | See next two rows |
| ...after sitting healthy (coach's choice) | -0.05 min, -0.20 value [-.67,.27], n 1,064 | **-2.85 min, -0.84 value [-.99,-.68]** 5/5, n 4,803; games 2-3 -0.5 / -0.24 | **Real, fringe** |
| ...after an illness of 1-5 games, 1st game | both pools: -0.37 min, -0.64 value [-1.36,+.08], n 256 (4/5 negative) | games 2-3: +0.01 | **Can't tell** (injury, same length, n 2,506: +0.03) |
| Listed questionable but plays | -0.17 min | -0.54 min; gain +0.02 / +0.01 | No effect |

### Teammates

| Factor | Regulars MIN / VAL | Fringe MIN / VAL | Verdict |
|---|---|---|---|
| Lift from a teammate out, more or less of it | +0.02 / +0.01 | +0.69 / +0.01; 9-cat +0.14 5/5 | Size about right; fringe lift ~19% too small |
| ...by how long he has been out | +0.07 / +0.01 | +0.66 / 0.00 | No effect beyond that |
| ...by games already played without him | +0.01 / +0.03 | +0.70 / +0.01 | No effect beyond that |
| Key teammate back, star's first games back | +0.04 / -0.01 | +0.30 / +0.03 [0,.05] 4/5 | Minutes only: the helper keeps 0.5 of the lift in the star's 1st game back (fringe; 0.27 regulars), 0.1 in the 2nd, 0 after |
| Backups out (10-25 min men the model ignores) | +0.20 / -0.01 | **+1.61 / +0.18 [.11,.25]** 5/5; 2026-27 +0.34 | **Real, fringe**: 2+ spare minutes = +1.7 min, +0.5 value |
| Regular traded away / arrived | +0.15 / 0.00 | +0.41 / +0.04 4/5 | Real when it happens (it carries 0.9 of the lift; the model counts nothing until box scores show it), but rare |
| Team's minutes budget (lines adding to more or less than 240) | not used | with minutes: **+7.83 / +0.90 [.72,1.09]** 5/5; 2026-27 +1.31 | **Real, fringe**; does the job of the two rows above |

### The game itself

| Factor | Regulars MIN / VAL | Fringe MIN / VAL | Verdict |
|---|---|---|---|
| Opponent: more or less than the model's factor | 0 / 0.00 | 0 / 0.00 | Already right (dropping the factor costs 1.00% / 0.54%) |
| Opponent's injured | +0.17 / -0.01 | +0.04 / **+0.08 [.03,.13]** 5/5; 2026-27 +0.17 | **Real, fringe, small**: opponent missing 30%+ of its regulars' minutes = +0.79 value [.54,1.04]. Regulars +0.28 [-.04,.59]: can't tell |
| Home / away | +0.01 / **+0.13 [.06,.20]** 5/5; 2026-27 -0.02 | 0 / +0.06 [.01,.10] 5/5; 2026-27 -0.03 | **Real, tiny**: +-0.28 value regulars, +-0.12 fringe (points +-0.8%); also in 2014-18 |
| Opponent on its second night in a row | +0.03 / +0.02 4/5 | 0 / +0.01 | Real, tiny: +0.26 / +0.15 value; also in older seasons |
| His own second night in a row | 0.00 / +0.03 [0,.05] | +0.08 / 0.00 | -0.30 value regulars 4/5, older seasons -0.08: tiny |
| First night of two | +0.04 / -0.01 | -0.01 / -0.01 | No effect |
| Days of rest | -0.01 / +0.02 | +0.01 / -0.01 | No effect |
| Games in 7 days | +0.01 / 0.00 | +1.39 / +0.20 5/5 | Fringe: recent minutes again |
| Travel, time zones, altitude, 3 games in 4 nights | -0.02 / 0.00 | 0 / +0.02 | No effect |
| Pace | +0.02 / -0.01 | -0.01 / 0.00 | No effect |
| Expected margin (blowouts) | +0.39 [.20,.57] / +0.02 | +0.12 / 0.00 | Minutes only: big favourites' regulars lose 0.8 min, no value |

### Season, age, role

| Factor | Regulars MIN / VAL | Fringe MIN / VAL | Verdict |
|---|---|---|---|
| Time of season | +0.03 / 0.00 | +0.12 / +0.06 4/5; 2026-27 +0.64 | Mixed: fringe lines run 0.8 min high in a team's first 12 games 5/5 |
| Losing teams late | -0.02 / -0.02 | +0.53 / +0.06 4/5 | **Real, fringe, last 3 weeks only**: +2.35 min, +0.91 value [.64,1.18] 5/5 |
| Age | +0.05 / -0.01 | +0.51 / +0.03 [-.01,.07] | Small: 33+ -0.94 min / -0.24 value; 22 or under +0.64 / +0.05 |
| Rookies | 0.00 / -0.01 | +0.54 / +0.05 4/5; 2026-27 -0.08 | Small: -0.76 value in games 1-25, +0.36 from game 56 |
| Traded during the season | +0.07 / -0.01 | +0.05 / 0.00 | Minutes only: -1.7 / -1.2 min in the first 5 games |
| New team since summer | +0.01 / 0.00 | +0.16 / +0.02 5/5; 2026-27 +0.31 | Real, small: first 20 games -1.1 min, -0.45 value 5/5 |
| Role against last season | 0 / 0.00 | +0.34 / +0.02 | No effect |

### References

| | Regulars MIN / VAL | Fringe MIN / VAL |
|---|---|---|
| Recalibrating the line (a straight line fitted to it) | +0.15 / -0.01 | +0.42 / +0.10 [.05,.15] |
| All 46 factors together | +2.71 [2.19,3.22] / **-0.03 [-.16,.10]** 2/5 | +9.29 [8.41,10.18] / **+0.99 [.78,1.20]** 5/5; 2026-27 +1.73 |
| Boosted trees on 174 inputs (a ceiling, not a proposal) | +3.54 / +0.11 [-.04,.26] | +10.37 / +1.25 [1.03,1.47]; 2026-27 +1.61 |
| Knowing exactly who sat, not the 5 PM list | +0.40 / +0.03 | +3.28 / +0.52 |
| 14 days ahead, all 46 | value -0.58 [-.97,-.18]: **worse** | value +2.85 [1.99,3.70] 5/5; 2026-27 +0.51 over the model as is |

For regulars a hand-picked best six (home, opponent's second night, his own, lift by games without the sitter, starter,
volatility) give +0.26 [.16,.35], 5/5, 2026-27 +0.20, but they were picked on the same seasons, so that is optimistic.

### How far from the noise floor (one game, value)

| | Spread of games | Model's error | If his true level were known | Model above that | After every factor |
|---|---|---|---|---|---|
| Regulars | 64.1 | 56.2 | 53.9 | 4.3% (minutes 14.9%) | no better |
| Fringe | 39.2 | 35.6 | 33.5 | 6.3% (minutes 37.8%) | 5.1% (minutes 24.5%) |

Of two regulars, the one the model likes more has the better single game 60.8% of the time (fringe 60.1%): 51% when the
lines are within half a point of value, 56-58% at 1-2, 65-69% at 3-5, 74-77% beyond 5. Even with his real minutes known in
advance the error would be 49.9 and 27.6.

### Popular beliefs that do not matter

Hot and cold shooting, more shots lately, rest days, three games in four nights, travel and altitude, pace, blowouts (for the
9 categories), the first night of two, "he is questionable so he will be limited", how long the injured teammate has been out,
volatile players missing by more. Home court, back-to-backs and the opponent's tired legs are real and too small to act on.

### Who plays tonight (side finding)

| Players with no listing | Really played | Model said |
|---|---|---|
| Regulars who played last game, not on the 5 PM report | 0.993 | 0.928 |
| ...on the second night of two | 0.992 | 0.877 |
| ...the day before, ESPN's list, 2026-27 | 0.965 (second night 0.860) | 0.924 (0.865) |
| Fringe who sat healthy last game | **0.329 [.306,.352]** n 12,384; 2026-27 0.348 | **0.603** (2026-27 0.650) |

So the second-night discount is right until the game-day list is out, then too low. A doubtful listing is the injuries
agent's finding (37% against 75-81%) and is not repeated here.

### Who-is-out source

Error removed against no lifts at all: from last box scores 0.72% regulars / 5.20% fringe; the evening report 0.75 / 5.32; the
5 PM report 0.80 / 5.94; the truth 0.83 / 6.43. The existing `RAMP` and opponent factor both earn their place.

## 3. Bugs found

1. **This week's line never got the pick-up rule.** `PICK_MIN` (model.py:157, used at 1891-1896) moves a free agent's season
   line toward his last 3 games; `p_week` does not get it, so a fringe player's This week minutes lag his role. Fixed by the
   diff. Reproduce: `.venv/bin/python bt_factors_rules.py rules`.
2. **A fringe player his coach just benched is given about 60% to play; he plays 33%.** model.py:2306: only players who were
   fresh last game get `fresh_plays()`; one who sat untagged falls back to his season rate. Reproduce:
   `.venv/bin/python bt_factors_play.py`. No diff: correcting it fixes the chance (squared error 109.8 to 92.6 per 1,000,
   every season) but did not improve the best pick-ups (top 5: -0.07 [-.19,.06]).
3. **A team's lines do not add up to 240 minutes.** Average 230.5, spread 24.7, 245 in the first 5 games. Fringe players on a
   team over 240 fall 1.1-1.9 minutes short; 40+ spare gives +2.3. Reproduce: `.venv/bin/python bt_factors_budget.py`.

## 4. Proposed changes, ranked

| | Change | Held-out gain | Risk |
|---|---|---|---|
| 1 | `fix_week_minutes.diff`: This week's line, players outside the top 156, 0.4 of the way to their last 3 games' minutes, lifts taken out, rates kept | Next game: minutes +6.61% [5.93,7.30], value +0.69% [.53,.85], 5/5 (2026-27 +8.20 / +1.18). Next 3 games +1.08, 14 days +1.11. In the real app, 2026-27, 43 days: minutes +6.68% [4.52,8.85], value +1.01% [.53,1.49]; free agents +1.24% [.67,1.81], rostered fringe +0.31% [-.70,1.32]; top 156 unchanged | One existing test asserts season line = week line and needs `WEEK_MIN = None` around it. A player near rank 156 can switch in and out of the rule from day to day. Must stay off for regulars (0.4 there: value -0.21%, 0/5) |
| 2 | Same plus 3% of the team's spare minutes to each fringe player | Value +0.91 next game, +1.68 over 3, +1.95 over 14 days | Not written into model.py; the sum depends on who is listed, so one wrong listing moves a whole team |
| 3 | Chance to play for a healthy player who sat: by line minutes and games sat | Play-chance error -16% fringe, -18% regulars, every season | Picks no better; overlaps the injuries agent's work on the same function |
| 4 | Opponent missing 30%+ of its regulars' minutes: fringe stats up about 2% per 10 points | +0.08% [.03,.13] 5/5 | Too small to be worth code now |

**Does 1 pick better players?** A little, not proven. Best fringe players on each night's slate, 796 nights, value a game:

| | Line as is | With the rule | 2026-27 (48 nights) |
|---|---|---|---|
| Top 1 | 9.76 | +0.34 +-0.42 | -0.35 +-1.91 |
| Top 3 | 9.76 | +0.06 +-0.20 | -0.38 +-0.76 |
| Top 5 | 9.47 | +0.16 +-0.14 | -0.07 +-0.55 |
| Top 5, next 7 days in all | | +0.60 [.30,.91] 5/5 | -0.88 (interval wide) |

It changes 36% of top picks and 23% of top fives. Random is 5.2; picking by the last 3 games' average is 1.4-1.7 worse than
the line in every season. On the real league's 22 weeks (`backtest.py league`): category log loss 0.3786 to 0.3776, Brier
0.1161 to 0.1157, favourites right 243.5 to 246.5 of 324 categories, 26 to 25 of 36 matchups: level.

It does not explain the Scoot / Cam Thomas / Coulibaly case: their values barely move (6.89 to 6.77, 8.02 to 7.99, 7.71 to 7.21).

## 5. What could not be tested

- Draft position (not in the data) and real starting fives (only "top 5 in minutes lately").
- Garbage time (no quarter data), positions, coaching changes.
- Illness against injury beyond n = 256 first games back.
- ESPN's return dates in past seasons: no archive before 2026-27, so the app's return-date discount is not in the table.
- Schedule factors over 3 games and 14 days: they describe the first of those games only.
- The trade factor on 2026-27: 7 games after a regular left and 9 after one arrived, too few to read.

## 6. Commands

From this folder, with `.venv/bin/python`. Run in this order; the later ones read columns the earlier ones add.

| Command | Time | What |
|---|---|---|
| `bt_factors_build.py` | ~14 min, 2 processes | the tables, all six seasons |
| `bt_factors.py` | 4 s | factor columns |
| `bt_factors_more.py checks` | 1 min | planted effects, shuffles, interval coverage |
| `bt_factors_leak.py` | 20 s | leak test |
| `bt_factors_run.py alone` | 17 s | every factor alone (also `effects`, `slopes`, `news`, `horizons`) |
| `bt_factors_rules.py bins` / `rules` | 20 s each | minutes rules; adds columns |
| `bt_factors_budget.py` | 20 s | team minutes budget; adds columns |
| `bt_factors_rules.py horizon picks` | 40 s | 3 games, 14 days, picks |
| `bt_factors_more.py together floor` | 1-2 min | all factors, noise floor (`trees`: several min) |
| `bt_factors_picks2.py`, `bt_factors_play.py` | 1 min each | picks with every factor; who plays tonight |
| `bt_factors_mirror.py` | 85 s | table against the real app, original model.py |
| `patch model.py < fix_week_minutes.diff`, then `bt_factors_app.py`, `lg_run.py off`, `lg_run.py on`, `test_model.py`, `test_off.py` | 2-3 min each | the fix in the real model |

## 7. Rerun on rebuilt tables

Done Dec 16, every command in section 6 but the build, leak, mirror and app ones. Same numbers: fringe minutes +6.61% [5.93, 7.30], value +0.69% [.53, .85],
5/5; regulars at 0.4 value -0.21%, 0/5; benched fringe players play 0.30 against the model's 0.60. Picks with the shipped code: level (../picks/compare_out.txt).
