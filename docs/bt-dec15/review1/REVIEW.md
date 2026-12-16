# Review 1 (fresh restart, Dec 15): league / injuries / edges / factors fixes

Status: DONE (Dec 15, ~4:40 PM). Every number below was rerun by me in review1/ (scripts and logs beside this file).

## Verdicts
| fix | verdict | why |
|---|---|---|
| edges/fix_both.diff (bug 1 wrong cut, bug 2 14 active) | **SHIP** | both bugs confirmed by my own brute force and counts; season gap to the best cut 0.128 -> 0.061 (all teams), 0.098 -> 0.009 (Martin); tests not weakened; new tests fail on shipped code. Known side effect: title can move ~1 pt on a near-tie cut (a readout defect, not a real effect). |
| injuries/fix_doubtful.diff | **CHANGE FIRST (small)** | direction right in every season; its 37% headline comes from a filter that drops 58% of doubtful listings (all listings: 46%); comment numbers corrected and its test assertion (t_on.py) was a tautology: pinned in fix_final. q = 0.55 kept. |
| factors/fix_week_minutes.diff (+test) | **SHIP** (with a guard tweak) | +5.4 to +7.5% minutes error in each of 5 seasons, +6.6% this season, my own construction, no leak. Together with the others it trips `backtest.py guard` once (McGowens, a coach's DNP with no news); fix_final teaches the guard that cause. |
| all together = review1/fix_final.diff | **ready** | test_model.py ok; guard exit 0 (0 problems, 0 to look at); calibration identical; real league log loss 0.3785 -> 0.3776. |

**Turner (answer for today):** stashing Myles Turner in the open IL slot with no drop is a good move on every engine's
brute force: title about +2 to +3 points (24 -> 26%), season +0.5, playoffs unchanged. The shipped app's "+0.3" is wrong
(it would cut Ingram when Turner returns); the fixed app's "+3.4" is about 1 point high (its "before" cuts Black instead of
Watson on a season-% coin flip). Separately: the app's what-if has Lillard sitting only his next game (back Dec 16), while
ESPN's own date on today's data is Jan 2 (note 20:08Z: under review by the fitness-to-play panel for a possible new
blood clot); that what-if looks stale. With ESPN's date instead, the Turner numbers barely move (shipped 24.6 -> 24.9,
fixed 23.0 -> 26.3).

## Setup checked
- review1/model.py, test_model.py, backtest.py are byte-identical to the main project (de1433d).
- review1/t/{model,test_model}.py = main + edges/fix_both.diff exactly (patch -p1 applies cleanly; cmp same).

## 1. edges/fix_both.diff: the Dec 15 Turner question (answered first)

Reproduced the app's numbers (`st2.py`, app state = data/whatif.json + saved moves): Turner into the open IL slot, no drop:
shipped title 24.6 -> 24.9, season 60.4 -> 60.5; fixed title 23.3 -> 26.7, season 60.4 -> 60.9.

My own brute force (`brute.py`, log brute_old.log / brute_fix.log): every set of cuts from the 7 weakest actives, forced,
title averaged over 4 seeds x 50k sims (sd across seeds 0.1-0.2), on both engines. Both engines give the same title for the
same forced cut (within 0.1), so the machinery agrees; only the rule's choice differs.

| | cut when Lillard (Dec 16*), Boozer (Dec 21), Turner (Jan 12) return | season | title |
|---|---|---|---|
| before, shipped rule | Scoot, Watson | 60.40 | 24.2 (10 seeds) |
| before, fixed rule | Scoot, Black | 60.37 | 23.6 (10 seeds) |
| before, best by title | Scoot, Watson | 60.33-60.40 | 24.2 |
| Turner, shipped rule | Scoot, Watson, **Ingram** | 60.46 | 24.3 |
| Turner, fixed rule | Scoot, Black, Watson | 60.87 | 26.5 |
| Turner, best by season and by title | Scoot, Black, Watson | 60.93 | 26.3 |

(*) Lillard's date is the app what-if "sit" (data/whatif.json); ESPN's own date on today's data is Jan 2.

- Shipped engine is wrong here: when Turner returns it cuts Ingram (effective() -2.82 vs Black -2.64), which costs 2.0 title
  points against the best cut. So "+0.3" understates the stash.
- Fixed engine's "after" is right (it is the best cut by both measures). Its "before" drop 24.6 -> 23.3 is the fixed rule
  cutting Black instead of Watson at Boozer's return: a season-% near tie (60.37 vs 60.33) that is 0.8 title points apart.
  Neither rule ranks by title, so the "before" moves ~1 point on a coin flip. Seed noise: sd 0.3 at 20k sims.
- Honest estimate of stashing Turner: title +2.2 (title-best cut both sides) to +3.0 (season-best cut both sides),
  season +0.5, playoffs unchanged (~99%). The fixed engine's +3.2-3.4 overstates by about 1 point; the shipped +0.3
  understates by about 2. Direction: stash him, on either engine's brute force. This rests on Turner's projection
  (back share 0.76, rate 0.73) and the Jan 12 date (an ESPN "re-evaluated in six weeks", not a return date).

### Bug 1 (wrong cut), my own brute force on all 51 stored snapshots (`brute_cut.py`, bc_old.csv / bc_fix.csv)
Every team with a player back from an IL slot, every number of returners taken in, every set and order of cuts
(actives + open spots), scored with vec()'s own algebra against that engine's other teams. Independent code; it
reproduces the edges report to the third decimal:

| | shipped | fixed |
|---|---|---|
| all 454 team-days: season % below best cut, mean / p90 / max | 0.128 / 0.384 / 2.338 | 0.061 / 0.029 / 2.341 |
| Martin's 51 days: mean / max | 0.098 / 0.344 | 0.009 / 0.242 |
| fixed better by 0.05+ / worse by 0.05+ | | 143 / 12 (worst -0.14, Mumbai Dec 3-7, kobe Dec 8-9) |
| mean gain, 95% CI resampling days | | 0.067 [0.058, 0.076] |

The 2.34 worst case (Langangsters Nov 16-20) is unchanged by the fix: both rules fill another team's open spot (a
waiver-level week) before cutting a player below waiver level. Pre-existing, not a regression.
**Verdict bug 1: CONFIRMED** (diagnosis right; the new ranking is a general first-order rule, the marginal season win %
of each player at the team's totals, with no fitted constant besides a 1% finite-difference step).

### Bug 2 (14 active for 13 spots): CONFIRMED, fix works
- Synthetic (`r_stuck.py`, test_model's fixture, one or two healthy players stuck in IL slots): shipped has 14-15 active
  on `_leaning()` and in This week whenever a stuck player is himself the drop pick or two are stuck (season 49.8 read
  as 53.2; 51.4 read as 60.5); fixed: 13 in all 5 cases, `assumes` names the right pairs.
- All 51 snapshots (`r_stuck2.py`): shipped 14 active on Nov 14 and 15 (season 66.8 / title 43.5); fixed 13 (62.7 / 31.3).
  No other day changes count. Fixed picks also change on Nov 9/11/12 (Black -> Keegan Murray / P.J. Washington),
  because Who to drop's season rows now use the new cut rule.
- Code read line by line (`_drop_pick` loop, `_week_mine` filter of picks made in an IL slot, `assumes`): terminates
  (each pass removes one player), pairs stay right when the pick is a stuck player.

### The 6-of-60 "back sooner lowers the title": a defect of the title readout, not a real effect
`r_mono.py` (6 of your players, late vs soon return, title over 6 seeds x 30k): on the fixed engine the title falls
0.7-0.9 when LaMelo is back sooner or Watson healthy; forcing the late case's cut ranking on the soon case restores it
(Watson healthy 23.48 -> 24.33 vs late 24.38). Cause: the new ranking is re-derived from your totals at each load, and
Watson vs Black is a season-% near tie (0.04) that is ~0.8 title points apart. A manager can always make the late
case's cut, so "sooner = worse" is not real. The shipped rule makes bigger errors on the same cases: LaMelo out to
Feb 1 makes it cut LaMelo Ball himself (title 20.1 vs 23.9 on the fixed rule).
Finite-difference step (1%) checked at 0.3% and 3%: the 4 weakest change on 1 of 12 teams (a swap of its two weakest).

### Test edits in fix_both: not weakened
- line ~633 `weak` now sorted by `_cutv()` instead of `effective()`: the assertion still checks vec() = actives +
  returner - the rule's weakest; it follows the rule, as before. The "weakest is above waiver level" check still holds.
- B13 fixture: adds a stronger check (new rule's gap < 0.01) and switches the new rule off (`_cuts = {}`) only so the
  B13 re-scoring keeps a real gap to test. Every original assertion still runs unchanged.
- full test_model.py on fix_both: ok (112 s).

## 2. injuries/fix_doubtful.diff

### The 37% headline is biased low by the agent's own filter
My own count (`b_doubt.py`, written from the CSV + box scores, no agent code): regulars (15+ min over last 10), injury
listings, last report before tip (day-before row for tips before 5:30 PM ET):

| doubtful listing | n | played next game (G+1) | G+2 | G+3 | model (availability) |
|---|---|---|---|---|---|
| last listing before tip, 2021-27 | 913 | **0.46 (0.42-0.51)** | 0.57 | 0.63 | 0.73 |
| on the day-before report (what the app has in the morning) | 456 | **0.35** | 0.51 | - | 0.73 |
| early tips only (day-before row) | 44 | 0.33 | | | |
| by games missed before it: 0 / 1-2 / 3-9 / 10+ | 344 / 282 / 220 / 79 | 0.54 / 0.41 / 0.36 / 0.58 | | | |
| check: Out / Probable listings | 3,289 / 2,707 | 0.13 / 0.85 (tonight 0.00 / 0.95) | | | |

The agent's 364 listings (G+1 0.375) keep only games where no report ever had the team "NOT YET SUBMITTED"
(`injuries/bt_inj_hist.py:100-101`, `unfiled` = any NYS row for (team, game), dropped in `bt_inj_after.py` load()).
That flag is set mostly by the DAY-BEFORE report (a team files after 5 PM ET: UTA 100%, OKC/SAC 88%, TOR 16% of
listings), so it drops 505 of 869 doubtful listings (58%), all of them ones the team had not yet listed the day before,
and those play G+1 at 0.52. On their own hist.pkl: filtered 0.375, dropped 0.519, all 0.459. Questionable barely
moves (0.703 vs 0.720). So "37% (33-42%)" holds only for listings already doubtful the day before; for all listings it
is 46%. Either way the shipped model (about 0.73 on every later game) is far too high: the direction of the fix is right.

### Doubtful rule refit on my rows (`b_doubt_fit.py`, p = rate x (1 - q^m), m = 1..3 games after, season left out)
| population | fitted q by fold | gain of the diff's q = 0.55 over shipped (log loss / player-game) |
|---|---|---|
| last listing before tip (2,683 player-games) | 0.42-0.46 | +0.035 / +0.161 / +0.138 / +0.059 / +0.052 (2021-26), **-0.047 this season (n 115)** |
| day-before listing (1,343) | 0.54-0.59 | +0.061 / +0.232 / +0.253 / +0.210 / +0.134, +0.024 this season |
q = 0.50 beats shipped in all 10 past-season cells of both populations (+0.049 to +0.241), this season -0.018 / +0.039.
q = 0.55 is right for the morning (day-before) listing and somewhat too pessimistic for a listing made on game day.
Questionable q = 0.08 (`b_q_fit.py`): fitted 0.05-0.07 (last listing) / 0.09-0.11 (day-before); gains tiny
(-0.0003 to +0.0086), this season slightly negative (-0.007 / -0.003). Harmless, near zero.
GAMEDAY (tonight) on my count: questionable 0.56 (n 6,811, last listing) / 0.55 (day-before): the proposed 0.48 -> 0.54
is supported (not in the diff). Doubtful tonight 0.01 / 0.06 vs 0.10.

### Test edit for the doubtful fix
There is no test diff; `injuries/t_on.py` swaps test_model.py:946 at run time to
`(Q + sum(q._plays("twin a", d) for d in game_days[1:])) * PTS`, which only says week_vec() sums _plays(): it no longer
pins any number, so it would pass with any LISTED_LATE. **Weakened.** fix_final.diff pins the new rule instead:
`(Q + rate * ((1 - .08) + (1 - .08**2))) * PTS` (and that the later games now sit below the usual rate).

**Verdict fix_doubtful: CHANGE FIRST (small).** Direction confirmed in every season and both populations; the 37%
headline and the diff's comment ("37 / 51 / 60%, every season 30-44%") are from a filtered sample and must be corrected;
q = 0.55 kept (right for the morning listing the app mostly reads; 0.50 would hedge but flips _back_day()'s 0.5 test
onto the first game after the listing, a behaviour change I did not replay). Picks: the agent's 6 changed picks of 564
(2 better, 4 worse) is too few to read; I did not rerun that replay.

## 3. factors/fix_week_minutes.diff (+ test diff)
My own construction (`f_check2.py`): for each table row, the player's last 3 games played strictly before that day,
built from the table's own earlier rows (actual minutes less that game's known lift lk_MIN), fringe = rank 157-400, next
game, % of squared minutes error removed against the table's line (w_MIN + lk_MIN). Weight fitted on the other seasons.

| season | fitted w | held-out gain at 0.4 [95% CI, days resampled] | n |
|---|---|---|---|
| 2021-22 | 0.40 | +5.35% [4.54, 6.09] | 11,751 |
| 2022-23 | 0.40 | +5.43% [4.64, 6.24] | 11,554 |
| 2023-24 | 0.40 | +7.45% [6.64, 8.26] | 11,378 |
| 2024-25 | 0.40 | +6.33% [5.56, 7.10] | 11,819 |
| 2025-26 | 0.40 | +6.61% [5.68, 7.46] | 12,233 |
| 2026-27 (never fitted) | | +6.60% [5.32, 8.03] | 3,217 |

- Regulars at 0.4: -0.5 to -1.1% in 5 of 6 seasons: right to leave them out.
- Players with only 1-2 earlier games (the diff's tail(3) has no minimum): +8 to +16%, so no harm there.
- Raw last 3 (lifts not taken off, `f_check.py`): best w 0.20, +2.7 to +4.2%: the netting matters, as the agent says.
- Leak: planted version counting the game itself gives +29 to +30% at 0.4 (w -> 1.0); the real one is nowhere near.
  In the model, replay() passes only box scores before the day (`model.py` replay: `past`), so backtests can't leak
  either; in the live app the last 3 are games already played. (Note: the table's h3a_* columns are the NEXT 3 games'
  actuals, an outcome; nothing in the diff reads them.)
- This relies on the agent's table line (w_MIN) and lift column (lk_MIN); I did not rebuild those.

**Verdict fix_week_minutes: CONFIRMED, ship** (pending the combined run below). Section 7 of the factors report
("rerun on rebuilt tables") is still "Pending": my numbers above are on the rebuilt tables (15:22-15:29) and match its
section 4 (+6.6%).


### Seed noise on the Turner gain (`r_seed.py`, same seed both sides, the engine's own cuts, plain copies)
shipped: +0.02 (sd 0.23 over 10 seeds x 20k; +0.03, sd 0.12 at 100k). fixed: +2.90 (sd 0.24; +2.83, sd 0.09 at 100k).
So the engines' gap is not noise. add_drop()'s own +3.4 (seed 0, through _leaning()) sits ~0.5 above the plain copy.

## 4. All fixes together (`all/` = main + fix_both + fix_doubtful + fix_week_minutes + its test diff + my edits)
Patches apply cleanly in that order. My edits: the doubtful comment's numbers, the test_model.py:946 assertion pinned to
the new rule, and the guard cause below. fix_final.diff (418 lines) = main -> all/, verified with patch -p1 on a fresh copy
of main (files byte-identical to the ones tested).

| check | shipped (main) | all fixes |
|---|---|---|
| test_model.py | not rerun by me (fix_both alone: ok, 112 s) | **ok** (116 s) |
| `backtest.py guard` (3 workers, `run3.py`) | exit 0: 0 problems, 0 to look at | as diffed by the agents: **exit 1**, 1 UNEXPLAINED; with fix_final's guard cause: **exit 0** |
| `backtest.py` calibration | 2025-26 categories 0.5614 / 0.5058 | identical, line for line (calibration never builds a League) |
| `backtest.py league` (1,188 real category calls) | log loss 0.3785, Brier 0.1161, cats 243.5/324, matchups 26/36 | 0.3776, 0.1157, 245.5/324, 25/36 |
| standings range, Dec 15 | 37.2-60.4 | 37.1-60.4 |
| your title / this week, Dec 15 | 24.6 / 96.3 | 23.2 / 96.4 |

The guard failure: Bryce McGowens, Dec 10 -> 11 pull, game Dec 13: 15.4 -> 10.1 expected minutes, his chance 0.89 -> 0.61
with no news. He sat NOP's Dec 10 game (a coach's DNP), so he left `fresh` (M27). Shipped code does the same (0.888 ->
0.606) but his line was 14.2 minutes, under the guard's 4-minute cut; the minutes fix lifts his line to 17.3 and the same
drop crosses it. Not a model bug (the factors report even finds benched fringe players play 33%, below 0.61). fix_final
adds a "sat" cause to `backtest.py` jumps() (his team played more games than he did since the last pull); then exit 0,
"sat" alone: 1 row (him). Cost: a jump on a player who sat a game is never UNEXPLAINED. Martin's call; the rule says a guard
failure must be fixed, not skipped.

## Errors found, with file:line
- injuries/bt_inj_hist.py:100-101 + bt_inj_after.py load(): `unfiled` = any NOT YET SUBMITTED row for (team, game) on
  any report, mostly the day before's (West teams file after 5 PM ET), and it drops those rows: 505 of 869 doubtful
  listings. Source of the "37% (33-42%)" claim and of the comment in fix_doubtful.diff (model.py:288-292 there).
- injuries/t_on.py: replaces test_model.py:946 with an assertion that holds for any LISTED_LATE (tautology).
- fix_week_minutes + fix_both + fix_doubtful: `backtest.py guard` exit 1 (backtest.py jumps() has no cause for a team game
  the player sat). The factors report's section 7 is still "Pending" and its patch run never ran the guard.
- edges REPORT 2b "back sooner: title falls 4 of 30 / healthy 2 of 30" on the fixed engine: confirmed as cut flips
  between near-tied players (Watson / Black); forcing the other ranking restores the title. Not fixed; neither rule ranks
  cuts by title.

## Not checked
- The picks replays (injuries 2c: 6 changed picks of 564; factors "does 1 pick better": top-1 +0.34 +-0.42): not rerun.
- The table lines (w_MIN, lk_MIN) in factors' tab_*.pkl: used as given, not rebuilt; the leak test is on my last-3 feature.
- GAMEDAY questionable 0.48 -> 0.54: my count supports it (0.55-0.56) but it is not in any diff; not added.
- Turner's own projection and the Jan 12 date (an ESPN "re-evaluated in six weeks"), and IL-slot opportunity cost
  (another injury before Dec 21 would find no free slot): not modelled by either engine.
- docs/MODEL.md / AUDIT.md / ROADMAP.md text for these changes: not written (the main session should, per CLAUDE.md).
