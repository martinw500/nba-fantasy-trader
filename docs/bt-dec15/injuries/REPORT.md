# Injury return dates, and the picks that hang on them (Dec 15, 2026)

Data: the NBA's 5 PM injury reports for 2021-22 to 2025-26 (players averaging 15+ minutes over their last 10 games,
injuries only), this season's ESPN feeds Oct 27 - Dec 14, and the box scores. "Now" = the shipped model (main at de1433d).
"Model" numbers for this season come from the model itself, built as of that morning. For the five earlier seasons they
come from its own functions (`availability()`, `fresh_plays()`) on what was known that day, since no snapshots exist.

## 1. Verdict

1. **One real bug.** When a player is listed **doubtful** (or questionable) for tonight, the model stops doubting his later
   games. After a doubtful listing players took part in their team's next game **37%** of the time (95% interval 33-42%,
   five seasons, 30-44% in each); the model says about **73-80%**. His teammates get no lift at all for those games.
2. **Slipped dates are not the problem.** A date that has slipped 1, 2 or 3+ times still holds slightly more often than
   the model assumes (0.32-0.35 against 0.26-0.29). Waiting longer after each slip did worse on held-out players.
3. **The fix makes the chances right, but it is not shown to make better picks.** On 564 real team-days it changed the top
   add 6 times: 2 did better, 4 worse. What it does correct is the day a doubtful player is brought off IL: wrong 5 times of 5.

## 2. Every question tested

### 2a. Chance to play

| Question | n | Real | Model now | Held in | Verdict |
|---|---|---|---|---|---|
| Next game after **doubtful** | 364 listings, 173 players | 0.37 (0.33-0.42) | 0.75-0.81 by season | 5 of 5 seasons (0.35, 0.30, 0.44, 0.36, 0.43). This season 0.46 (0.20-0.70), 14 listings | **Real** |
| 2nd / 3rd / 4th game after doubtful | same | 0.51 / 0.60 / 0.61 | about 0.73 | 5 of 5 | **Real** |
| Next game after **questionable**, player who had played his last game | 1,430 | 0.69 (0.66-0.71) | about 0.88 | this season 0.68 (0.59-0.77) vs 0.88 | **Real**, smaller |
| Next game after questionable, all | 2,916 | 0.70 (0.68-0.72) | 0.80-0.83 | 5 of 5 | **Real**, smaller |
| Tonight, listed questionable (`GAMEDAY` 0.48) | 3,760 day-before | 0.54 (0.52-0.56) | 0.48 | 0.52-0.57 in 5 of 5; ESPN notes this season 0.59 (0.54-0.65), n 277 | **Real**, small |
| Tonight, listed doubtful (`GAMEDAY` 0.10) | 473 day-before / 398 last report | 0.06 (0.04-0.09) / 0.03 (0.02-0.05) | 0.10 | day-before gain in 4 of 5 | Real, tiny |
| Tonight, probable (0.92) | 1,409 | 0.91 (0.89-0.92) | 0.92 | - | Right already |
| ESPN date, player Out: 1st / 2nd / 3rd game from it | 1,238 / 1,048 / 814 player-mornings, 176 players | 0.28 / 0.41 / 0.50 | 0.26 / 0.43 / 0.54 | this season only | Right already |
| ESPN date, Day-To-Day: 1st / 2nd / 3rd | 356 / 344 / 311, 149 players | 0.53 / 0.66 / 0.72 | 0.48 / 0.67 / 0.74 | this season only | Right already |

**By number of slips (Out, each date counted once, on the morning it was first given):**

| Slips so far | dates | players | played on the date | model |
|---|---|---|---|---|
| 0 | 143 | 120 | 0.43 (0.35-0.52) | 0.30 |
| 1 | 138 | 116 | 0.34 (0.27-0.41) | 0.29 |
| 2 | 92 | 82 | 0.35 (0.26-0.45) | 0.27 |
| 3+ | 148 | 53 | 0.32 (0.25-0.39) | 0.26 |

Day-To-Day: 0.57 / 0.41 / 0.33 after 0 / 1 / 2 slips (127 / 44 / 9 dates), model 0.45-0.50. That hints at a fall, on too few dates.

Counted on the last morning before the date instead, the Out numbers are 0.34 / 0.22 / 0.16 / 0.25. That count uses
hindsight (the last morning is often the one where the date was about to change), so the table above is the fair one.

**Richer return rules, players held out in 10 folds (4,810 player-games, 209 players, log loss gain over the model):**

| Rule | Gain | Verdict |
|---|---|---|
| Refit `RETURN_LATE` by status | -0.0020 (-0.0060 to +0.0020) | No effect |
| **Longer wait after each slip** | **-0.0058 (-0.0116 to -0.0009)** | **Worse** |
| By injury type | +0.0025 (-0.0081 to +0.0123) | No effect |
| By games until the date | +0.0023 (-0.0033 to +0.0078) | No effect |
| By games missed so far | +0.0146 (+0.0024 to +0.0263) | Can't tell (below) |
| Five-season return hazard by games missed, in place of the model | -0.0501 (-0.1317 to +0.0208) | No better |
| Half model, half that hazard with injury type | +0.0245 (-0.0055 to +0.0528) | Can't tell |

The games-missed rule is the one hit among seven. Fitted before Nov 15 and scored after it gained +0.0204 (+0.0041 to
+0.0388); fitted before Nov 25, +0.0174 (-0.0115 to +0.0462). It rests on one season, and its shape (longest wait for a
player who has missed nothing yet) does not match the five-season history, so I do not propose it.

**What the long history does say about slipping:** a player ruled out tonight plays the next game 33% of the time if he
had missed none before it, 17% after 1, 12% after 2, 11% after 3-4, 8% after 5-8, 5% after 9-15, 3% after that. The wait
does lengthen. But ESPN gives long absences far dates, so once a date is near, that information is already in it.

### 2b. Teammates and minutes

| Question | n | Result | Verdict |
|---|---|---|---|
| Is the lift weighted by his chance to sit? | code + replay | Tonight: yes (Scoot's lift x 0.90). Games after an unlisted ESPN date: yes (0.62^j). **Games after a listing: no, it drops to 0** | **Bug** |
| Share of doubtful regulars who sat the next game | 93 regulars, five seasons | 60% sat it, 44% the one after, 38% the third; model gives teammates 0 for all three | **Real** |
| Top teammates (full lift about 3 min) in that next game | 137 teammate-games | +4.0 min, +1.3 pts over their usual. After a *probable* listing the same players show +2.2 min, +1.0 pts, so roughly 2 min is the part the model misses | **Real** in minutes, points unclear |
| Same, this season's real mornings | 8 regulars, 31 teammate-games moved 0.75+ min | short by 1.39 min now, 0.17 over with the fix. Squared error cut +1.21 (-0.88 to +4.20) | Can't tell alone |
| Same, 2nd game after | 7 regulars, 16 moved | short by 4.96 min now, 3.78 with the fix. Squared error cut +2.95 (+1.45 to +4.90) | Right direction |
| Same, after questionable | 89 regulars, 1,568 teammate-games | no change either way | No effect |
| `RAMP`: first games back by length of absence | 4,358 / 1,038 / 404 / 201 / 66 returns | PRA in game 1 back 0.96 / 0.92 / 0.85 / 0.79 / 0.76 after 1-2 / 3-5 / 6-10 / 11-20 / 21+ missed; `RAMP` 0.96 / 0.91 / 0.86 / 0.78 / 0.71. Minutes 0.94 / 0.89 / 0.83 / 0.77 / 0.75. This season agrees (n 152 and 18) | Right already |
| Do teammates keep the lift while he is on a limit? | 245 regulars back from 1-2 missed, 155 from 3-5, 84 from 6-10 | share of the lift kept in game 1 back 0.17 (-0.03 to 0.38), 0.17 (-0.23 to 0.61), 0.37 (-0.39 to 1.05); top teammates +0.1 to +0.5 min | No usable effect |
| ...back from 11+ missed | 59 regulars | 1.20 (0.54-1.96) by slope, but top teammates only +0.7 min | Can't tell |

Minutes "share of lift" runs above 1 even when he is out (1.82 for Out) because other teammates are often out the same
night. Compare rows with each other, not with 1.

### 2c. The decision (every real morning Oct 28 - Dec 13, all 12 teams)

47 mornings, 564 team-days, no errors. Each rule picks its best single add. The pick is then scored with what the added and
dropped players really did from that day to the end of the week, as win % of that week on one common base.

| Comparison | Picks changed | What the changed picks did | Verdict |
|---|---|---|---|
| Listed date taken as certain -> shipped model (a probability) | 145 of 564 (26%): 110 adds, 76 drops | **+1.43 win % points each (+0.57 to +2.43)**; 82 better, 52 worse, 11 same; +0.37 a team-day | **Real: treating the date as a chance is worth it, and the app already does** |
| Shipped -> with the doubtful fix | 6 of 564 (1%): 4 adds, 2 drops | -2.40 each; 2 better, 4 worse | **Can't tell.** Six picks on five days; the bootstrap range (-5.74 to -0.11) means little at that size |

| IL activation day | Changed | He played on the old rule's day | On the new rule's day |
|---|---|---|---|
| Date as certain -> shipped | 211 times, 37 players | 56 of 211 (27%) | 51 of 128 (40%) |
| Shipped -> fix | 5 times, 5 players (Claxton, Missi, Duncan Robinson, Powell, Lillard Dec 12) | **0 of 5** | 1 of 2 (the other 3: stay parked that week) |

The fix moved the week's headline win % by 0.5+ points on 93 team-days (16%), by 2+ on 26, at most 5.3. The six changed
picks are listed by `bt_inj_dec15.py`. The refitted listing rates (proposal 2) were not run through this replay.

Whole-league check (`backtest.py league`, 1,188 real category calls): log loss 0.3786 now, 0.3786 with the fix, 0.3787
with the listing rates refitted too. **No measurable effect on the week's odds.** The fix matters for a few players on a
few days, not for the headline.

## 3. Bugs

**B-1. A game listing switches off the return doubt for every later game.** `model.py` (original line numbers, also in
`model_orig.py`): `_late()` at 2163 returns None for anyone in `self.gameday`; `_week_p` (2148) then leaves him out, and
`_plays()` (2136) falls back to his full weekly rate. Three consequences:
- his own later games count at about 71-88%, where doubtful players really play 37%, then 51%, then 60%;
- his teammates' lift (`League.__init__`, the `sit` block at 1870-1875) covers the listed game only;
- `_back_day()` (2174) takes tonight, a game he is 10% to play, as the day he leaves his IL slot and someone is cut.

A doubtful player is therefore treated as *surer* to play Thursday than one with no listing and the same date (71% vs 44%).
Reproduce: `.venv/bin/python bt_inj_lillard.py`, rows Dec 12 and Dec 15.

**B-2. `GAMEDAY["questionable"]` is 0.48 from 29 games.** Five seasons say 0.54 (3,760 listings). `model.py:229`.
Reproduce: `.venv/bin/python bt_inj_gameday.py`.

## 4. Proposed changes, ranked

1. **`LISTED_LATE = {"doubtful": 0.55, "questionable": 0.08}`** (`fix_doubtful.diff`, about 20 lines). His m-th game after
   the listed one counts at his rate x (1 - q^m); teammates get q^m of the lift; a doubtful player's IL day moves to the
   first later game he is likelier back for than not. Log loss a player-game, each season held out:

   | | 2021-22 | 2022-23 | 2023-24 | 2024-25 | 2025-26 | 2026-27 (never fitted) |
   |---|---|---|---|---|---|---|
   | doubtful | +0.202 | +0.237 | +0.189 | +0.129 | +0.168 | +0.049 (-0.176 to +0.273), 46 games |
   | questionable | +0.037 | +0.021 | +0.027 | +0.035 | +0.015 | +0.031 (-0.002 to +0.067), 453 games |

   All five doubtful intervals exclude 0, and four of the five questionable ones (2025-26: -0.002 to +0.033). This season
   points the same way but cannot confirm it alone. **Value to picks: not shown** (2c). It is worth making
   because the chance, the teammates' minutes and the IL day are wrong without it. *Risk:* low. One self-test assertion states the old rule ("his other
   games at his usual one", `test_model.py:946`) and must change with it. `docs/MODEL.md` M16 / B11 too.
2. **`GAMEDAY` questionable 0.48 -> 0.54.** Gains in 5 of 5 held-out seasons (+0.002 to +0.014) and on ESPN's notes this
   season +0.0200 (+0.0070 to +0.0336). *Risk:* very low. Doubtful 0.10 -> 0.06 is optional; on ESPN's notes it changes nothing.
3. **Not proposed:** a longer wait after each slip (worse), waits by injury type (no effect), by games missed (one
   season; rerun `bt_inj_sliprule.py` in February).

## 5. Damian Lillard, day by day

Each row is the morning view: the last feed of the night before. Chances are the shipped model's for his next games.

| Morning | ESPN said | Date given | Model now | What happened |
|---|---|---|---|---|
| Nov 27 | nothing yet | - | Nov 27 93%, Nov 29 90% | sat both |
| Nov 28 | out Friday | Nov 29 | Nov 29 29%, Dec 1 47% | sat both |
| Nov 29 | out Sunday | Dec 1 (slip 1) | Dec 1 29%, Dec 3 47% | sat both |
| Dec 1 | out Tuesday | Dec 3 (slip 2) | Dec 3 28%, Dec 5 46% | sat both |
| Dec 3 | out Thursday | Dec 5 (slip 3) | Dec 5 28%, Dec 10 46% | sat both |
| Dec 5 | out Saturday | Dec 12 (slip 4) | Dec 12 28% | sat |
| Dec 7 | same note | Dec 10 (moved up) | Dec 10 27%, Dec 12 44% | sat both |
| Dec 10 | out Thursday | Dec 12 (slip 5) | Dec 12 27%, Dec 15 44% | sat Dec 12 |
| **Dec 12** | **doubtful Saturday** | Dec 12 | Dec 12 10%, **Dec 15 71%, Dec 17 71%** | sat Dec 12 |
| Dec 13 | out Saturday | Dec 15 (slip 6) | Dec 15 27%, Dec 17 44% | not played yet |
| **Dec 15** | **doubtful Tuesday** | Dec 15 | Dec 15 10%, **Dec 17 71%, Dec 19 71%** | not played yet |

On ordinary days the model was sceptical enough: about 28%, then 46%. It went wrong only on the two doubtful mornings, when
it became *more* confident about the following games. With the fix Dec 15 reads Dec 17 32%, Dec 19 49%. Scoot
Henderson's lift from Lillard goes from 3.9 / 0 / 0 minutes to 3.9 / 2.3 / 1.3, and his week from 25.8 to 27.0 minutes a
game. Lillard's IL day moves from tonight to Dec 19. This is one case and nothing was tuned to it.

## 6. What could not be tested, and why

- **ESPN dates before this season:** no archive exists. Slips rest on one season to Dec 14 (53 players with 3+ slips).
- **This season's doubtful players:** 14 listings. The rule stands on the five earlier seasons.
- **Which date ESPN attaches to a doubtful listing** in earlier seasons: unknown. The rule counts from the listed game.
- **Points and value for teammates after doubtful:** 0.91 of the lift in PRA (0.16 to 1.74), too wide to size.
- **Lineup limits in the decision replay:** an added player's real games all count, also on days he might sit on the bench.
- **Dec 15 before and after:** the snapshot in this copy is now a later pull with Henderson already on the team, so the
  add of that morning cannot be replayed under both rules.
- **Daily lineup habits and FantasyPros lines** are left out of the decision replay (same for all rules).

About 60 comparisons were made in all (24 held-out fits, 7 return rules, the status, teammate and ramp tables).

## 7. Checks on my own code

- Planted answers: after-listing rule, true q 0.70, recovered 0.71. Teammate share, true 0.50, recovered 0.47-0.54 on the
  Out rows. Slip rule, true +0.1 a slip, found (+0.0175, +0.0124 to +0.0227), so "worse" above is not blindness.
- With `LISTED_LATE = {}` the patched model equals the original exactly (4 days, every line and chance).
- The project's self-test prints `ok` with the rule off (`t_off.py off`), and with it on once that one assertion is updated
  (`t_on.py`). Unedited and with the rule on, it fails at that assertion.
- After the folder was rebuilt, the after-listing fit, the slip tables and the listing rates were rerun and repeat exactly.
  The teammate, ramp, hazard and league numbers are from the first run.
- Two mistakes of mine, found and fixed: the model computes chances on first read, so my first Lillard table and first
  decision run read "now" under the new rule; and my patch raised an unpacking error on a fixture with the rule off.

## 8. Commands (from this folder)

| Command | Time |
|---|---|
| `.venv/bin/python bt_inj_panel.py` (builds panel.pkl) | 40 s |
| `.venv/bin/python bt_inj_slips.py; .venv/bin/python an3.py` (slips.pkl, states.pkl) | 1 min |
| `.venv/bin/python bt_inj_hist.py` (hist.pkl, needs data/nba_injury_reports.csv) | 5 s |
| `.venv/bin/python bt_inj_after.py`; `bt_inj_fit.py [--plant]`; `bt_inj_gameday.py` | 10 s each |
| `.venv/bin/python bt_inj_sliprule.py [--plant]`; `bt_inj_hazard.py` | 20 s each |
| `.venv/bin/python bt_inj_mates.py --build` (then `--plant`) | 5 min |
| `.venv/bin/python bt_inj_ramp.py`; `bt_inj_matedays.py`; `bt_inj_lillard.py` | 1-2 min each |
| `.venv/bin/python bt_inj_league.py` | 2 min |
| `bt_inj_decide.py 0 3`, `1 3`, `2 3` together, then `bt_inj_decide_read.py` | about 45 min |
| `.venv/bin/python bt_inj_dec15.py` (the six changed picks) | 30 s |
| `.venv/bin/python t_off.py off`; `.venv/bin/python t_on.py` (self-test, rule off / on) | 1-3 min each |
