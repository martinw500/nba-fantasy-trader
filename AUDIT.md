# W1. Pickups backtested: does Best adds pick the player who really does best? (Dec 6, 2026, measured, not shipped)

**Why:** Martin, Dec 6, after adding Bilal Coulibaly (Nov 30, after 12 / 10 / 15 pts) and Sidy Cissoko (Dec 1, after 16 / 4 / 18). Both went cold at once (0, 0 and 4, 2, 2). He wants picks made on measured evidence, and wants to tell a lucky run from a real one: "is there no way to account for hwy they pooped off?? more minutes from injured players? blowouts? hot night? bad opponents?"

**Data and method:** `python backtest.py pickups` (~2 min 15 s on 12 cores: 45 s to build the days, ~65 s for the season-line check, ~14 s for the real league). Box scores 2022-23 to 2025-26, 50 seeded random game days a season (200 days) from week 3 to 28 days before the last game. On each day D, the model's view that morning: the season line (`season_line()` on `season_parts()`, i.e. `League.p`: regulars who sat their team's last game sit until a noisy return, `guess()`), League's availability (cut to the share of games left after a known return), value against the top 156 by minutes, and `effective()` over the half-covered waiver line. The 156 best by `effective()` count as rostered. Everyone else who played in the last 14 days is on waivers (280 a day). Each picker takes its top 1 / 3 / 10. **Truth:** total = games × (value per game − the empty slot's value, −7.20) over the next 7 / 14 / 28 days. A game he doesn't play adds 0, so lost minutes and DNPs count against the pick (the Coulibaly case). Value per game is `zscores()` against the model's own pool. Intervals are 95%, resampling days within each season. Blend weights are held out: fit on three seasons, scored on the fourth, all four ways. Causes (step 4b) are measured in value units with `zscores()`' linear weights, so they add up to the gap:
- **Teammates out:** the model's own `lifts()` (each team's split `onoff()`) from the regulars who sat each game, net of what the line already holds.
- **Blowouts:** his minutes past his line and lift in games decided by 20+.
- **Opponent:** D1's `opp_factors()` at his line.
- **Hot shooting:** makes past his line's FG% and FT%, plus his own 3P% (last season and this one, leaning on 100 league attempts), on the attempts he took.
- **Role:** the rest of his minutes change.
- **Per-minute output:** what's left.

The box scores have no quarters, so garbage time is counted only as minutes in blowout games. Step 5 replays this season's API pulls (`model.replay()`).

**(a) The model wins against every pick-by-eye picker.** Total per pick, next 7 / 14 / 28 days. The model's row is the total with its interval; every other row is its total, then (minus the model, paired by day [95%]):

| top 3 | 7 days | 14 days | 28 days |
|---|---|---|---|
| (a) model (Best adds) | 13.3 [12.2, 14.3] | 24.9 [23.3, 26.5] | 46.0 [43.5, 48.3] |
| (a') model, This week's fast line | 12.3 (−0.9 [−2.1, +0.2]) | 23.5 (−1.3 [−3.0, +0.3]) | 43.3 (−2.7 [−5.4, +0.1]) |
| (b) last 3 games | 9.9 (−3.4 [−4.7, −2.0]) | 18.7 (−6.2 [−8.2, −4.1]) | 35.9 (−10.1 [−13.3, −6.9]) |
| (c) last 7 days | 10.1 (−3.1 [−4.5, −1.8]) | 20.0 (−4.8 [−7.0, −2.6]) | 38.3 (−7.6 [−11.0, −4.1]) |
| (d) last 14 days | 8.4 (−4.9 [−6.2, −3.5]) | 17.2 (−7.6 [−9.8, −5.5]) | 33.9 (−12.1 [−15.4, −8.8]) |
| (e) season average | 5.0 (−8.3 [−9.7, −6.9]) | 10.3 (−14.6 [−16.6, −12.4]) | 21.8 (−24.2 [−27.4, −20.9]) |
| (f) minutes trend (last 3 vs season) | 7.5 (−5.7 [−7.3, −4.2]) | 13.0 (−11.8 [−14.3, −9.5]) | 23.2 (−22.8 [−26.6, −19.1]) |
| (g) model + 0.2 × last-3 gap | 11.8 (−1.4 [−2.7, −0.1]) | 23.6 (−1.3 [−3.3, +0.8]) | 44.9 (−1.1 [−3.9, +1.8]) |
| (g) model + 0.2 × 7-day gap | 12.3 (−1.0 [−2.2, +0.3]) | 24.1 (−0.8 [−2.8, +1.2]) | 45.6 (−0.4 [−3.4, +2.3]) |
| (g) model + 0.2 × 14-day gap | 12.4 (−0.8 [−2.0, +0.4]) | 24.0 (−0.9 [−2.8, +1.1]) | 43.5 (−2.6 [−5.6, +0.4]) |
| **(g) model, minutes 0.3 toward last 3 games'** | **15.2 (+1.9 [+0.6, +3.3])** | **28.8 (+4.0 [+2.1, +6.1])** | **50.7 (+4.6 [+1.7, +7.7])** |
| (g) model, minutes 0.3 toward last 7 days' | 14.7 (+1.4 [+0.3, +2.6]) | 27.8 (+3.0 [+1.1, +5.1]) | 49.6 (+3.6 [+0.7, +6.5]) |

Top 1 and top 10 have the same shape. At 14 days the model is 24.2 / 23.3. Last 3 games is −6.1 [−9.5, −2.8] / −4.7 [−5.8, −3.6], last 14 days −9.3 / −4.8, season average −19.4 / −18.2. The minutes blend is +6.9 [+3.3, +10.7] / +1.3 [+0.6, +2.1].

By season (top 3, 14 days, minus the model): the model alone scores 28.5 / 23.6 / 23.8 / 23.4 for 2022-23 to 2025-26. Last 3 games −10.0 / −7.4 / −4.3 / −2.9. Last 14 days −8.2 / −8.5 / −8.4 / −5.5. The minutes blend +1.6 / +6.3 / +1.7 / +6.3.

What the top-3 picks did over the next 14 days:

| picker | games | value / game | minutes over line | no game |
|---|---|---|---|---|
| model | 5.37 | −2.79 | −0.0 | 2.3% |
| last 3 games | 4.98 | −3.49 | +2.5 | 8.3% |
| last 14 days | 4.32 | −3.29 | +1.9 | 17.2% |
| minutes blend | 5.82 | −2.34 | +3.2 | 0.2% |

Form pickers chase players who then sit or lose the minutes. Their picks' availability averaged 0.59–0.69 against the model's 0.77.

**Blends held out** (minus the model, the four test seasons pooled [95%]; w per test season):
- **Value form** (the last-3 / 7-day / 14-day gap over the line): never better. Top 3 at 14 days scores −0.6 [−1.6, +0.4] / −1.0 [−1.9, −0.1] / −1.9 [−3.2, −0.6]. The weight picked is 0 or 0.1 in most folds.
- **Minutes from the last 3 games** (the line's minutes moved w of the way, its per-minute rates kept). Top 1: +3.7 [+1.3, +6.2] / +6.8 [+3.1, +10.6] / +7.5 [+2.3, +13.1]. Top 3: +1.5 [+0.3, +2.8] / **+4.0 [+2.1, +6.1]** (w 0.3 in all four folds, +16%) / +3.1 [+0.6, +5.8]. Top 10: +0.9 [+0.4, +1.4] / +1.3 [+0.6, +2.1] / +0.0 [−0.9, +1.0]. Eight of nine cells clear zero, at 7 / 14 / 28 days in each case.
- **Minutes from 7 days:** similar but smaller (top 3, 14 days: +2.0 [+0.2, +4.0]).
- **Minutes from 14 days:** about zero at top 3.
- **Healthy pool only** (played his team's last game, 186 a day, what a manager picking by eye sees): the model still beats every form picker (top 3, 14 days: last 3 games −3.8 [−5.9, −1.7]). The minutes blend is smaller there: held out +1.6 [−0.1, +3.5] at top 3 and 14 days, +5.5 [+1.9, +9.4] at top 1.

**Why the minutes blend works.** The edge comes from the up side, a role change. Counting only minutes up: +4.2 [+2.3, +6.3]. Counting only minutes down: +0.4 [−1.0, +1.7]. The blend's top-3 picks the model lacked had played 7.5 min over their line in their last 3 games, and over the next 14 days they played 3.5 min over it (5.86 games, value per game −2.37, total 29.0). The model's picks they replaced played 5.27 games at −2.96 (23.8). A free agent's minutes change carries 35% into the next 14 days (28% into 28 days), every season 0.30–0.37. For the top 156 it carries 21% / 17%.

Moving the line's minutes for everyone doesn't hold up:
- **Next 14 / 28 days' value per game:** free agents −2.0% / −1.4% at w 0.3, top 156 +0.1% / +0.2% (−0.2% / −0.4% at 0.1).
- **Rest of season, `season()`'s measure** (each Monday, 2022-23 to 2025-26): everyone −0.03 / −0.17 / −0.16 / −0.33% at w 0.1, mixed at 0.2. At 0.3 the top 156 are worse in every season (+0.81 / +0.79 / +0.84 / +0.31%).

So this is a waiver-ranking finding. It isn't a better `ros()`.

**Step 4: hot runs** (the last 3 games' value past `trend_cut(3)` = 3.82 over the line that day; "keeps" is the next window's gap per game played over the same line, summed, over the run's):

| group | runs | gap | keeps 7 days | keeps 14 days |
|---|---|---|---|---|
| free agents, 1+ sd | 4,367 | +5.83 | +0.13 [+0.11, +0.15] | +0.12 [+0.10, +0.14] |
| free agents, 2+ sd | 646 | +9.31 | +0.08 [+0.04, +0.12] | +0.07 [+0.04, +0.10] |
| free agents, 3+ sd | 64 | +12.87 | +0.16 [+0.06, +0.27] | +0.09 [+0.03, +0.16] |
| top 156, 1+ sd | 5,861 | +6.30 | +0.04 [+0.02, +0.06] | +0.03 [+0.01, +0.04] |
| top 156, 2+ sd | 1,266 | +9.61 | +0.05 [+0.02, +0.07] | +0.03 [+0.01, +0.04] |
| free agents 1+ sd, minutes up 3+ | 2,913 | +6.09 | +0.17 [+0.15, +0.20] | +0.16 [+0.14, +0.18] |
| free agents 1+ sd, minutes flat (±3) | 1,390 | +5.35 | +0.04 [+0.00, +0.08] | +0.04 [+0.01, +0.08] |
| flat minutes, shooting luck over half the gap | 553 | +5.28 | −0.00 [−0.05, +0.05] | +0.03 [−0.02, +0.07] |

Over every run, not just the hot ones, the next 14 days' gap keeps +0.095 of the run's for free agents and +0.001 for the top 156 (M8's no carry-over, confirmed). The model's line already moves with the games it reads. A fringe run is about 1/8 real beyond that, and the real part is minutes.

**Step 4b: why he popped off** (free agents' hot runs, 1+ sd). Each cause's share of the gap: teammates out 0.13, blowouts 0.01, soft opponents 0.01, hot shooting 0.34, role 0.16, per-minute output 0.36. "Main cause" is a run's largest part. "Own part" is that cause's value now, then in the next 7 / 14 days:

| main cause | share of runs | keeps 7 / 14 days | own part now → 7 / 14 days |
|---|---|---|---|
| teammates out | 6% | +0.12 / +0.10 | +2.75 → +1.23 / +1.00 |
| blowouts | 1% (28 runs) | +0.18 / +0.18 (wide) | +2.31 → −0.51 / −0.25 |
| hot shooting | 42% | +0.10 / +0.10 | +3.56 → −0.17 / −0.13 |
| role (minutes, nobody out) | 8% | **+0.32 / +0.29** | +2.84 → +1.19 / +1.09 |
| per-minute output | 45% | +0.13 / +0.11 | +3.76 → +0.03 / +0.01 |

Teammates out, split by whether he was still lifted in his last game (known that morning):
- **Still lifted (223 runs):** keeps +0.15 / +0.11. His lift falls from 10.7 to 6.6 / 6.0 min a game as teammates return.
- **Not lifted (22 runs):** keeps −0.37 / −0.05, lift 8.1 → 3.3 min.

Over every run on the waiver pool, the share of each part still there in the next 14 days: teammates out +0.37, blowouts +0.17, opponents −0.03, hot shooting −0.01, role +0.35, per-minute output −0.00 (minutes +0.35).

**The expected shape holds.** Teammates out lasts while the teammates sit (about 45% the next week, fading as they return). Role lasts (about 40%). Blowouts, opponents and shooting don't. Per-minute output (boards, assists, steals, usage over a 3-game sample) doesn't either; it was never named, and it's the biggest part. Best adds already counts a lift only while the teammate sits. In `League.__init__` the lifts come only from ESPN-listed players with a return date after today, and `ahead` spreads them over the stretches until those dates. The `still lifted` split above is the measured version of that.

**Step 5: the real league.** 43 adds on 11 days, Nov 23 to Dec 4, scored on box scores through Dec 5 (each add's next 14 days or fewer: 3–12 days, 1–5 games).
- **Where the adds ranked:** by `effective()` among that day's healthy free agents, median 15 (quartiles 5–33); 16% were in the model's top 3.
- **How they did:** total 10.5 per add, against 15.8 / 11.4 for the model's top 1 / top 3 over the same days. The model's top 3 minus each day's adds: +2.1 over 11 days. The minutes blend's top 3 minus the model's: −2.3.
- **By rank:** the adds the model ranked 1–3 did worst (7 adds, total 5.8), 31+ best (12 adds, 14.0).

That is too few adds over too few days to tell anything. Rerun as the season goes.

**Coulibaly and Cissoko, on the data of their mornings** (`model.replay()` of the day's pull, with him put back on waivers):
- **Coulibaly, Nov 30** (box scores through Nov 29):
  - *Where the model had him:* value −3.24 a game, availability 0.76, `effective()` −4.17. Ranked 13 of 273 healthy free agents. Best adds (Waivers, fatty zhou) had him #12 of 40 at +0.0 win %: a coin flip, not a pick. The minutes blend: 16th.
  - *His run:* Nov 22 12 pts, 25 min, 4/6 3P (a 20-point win); Nov 24 10 pts, 22 min, 2/5; Nov 28 15 pts, 27 min, 4/10 (a 25-point loss). In 9-cat value it wasn't a hot run at all: −1.69 a game under his line (−0.4 sd). The points were 3-point shooting, 10 of 21 (hot shooting +2.44), on flat minutes (24.7 against a 24.7 line). He added little else (per-minute output −3.99), and teammates out gave him 0.4 min (Anthony Davis sat Nov 28).
  - *Since:* 2 games, −11.41 a game, total −8.6. The model's top 10 that morning averaged 8.0 (top 3 6.6): Saddiq Bey 14.8, Alex Caruso 22.7, Derrick Jones Jr. 28.5, Jordan Goodwin −7.7.
- **Cissoko, Dec 1** (box scores through Nov 30):
  - *Where the model had him:* value −4.86, availability 0.81, `effective()` −5.28. Ranked 48 of 271 by `effective()` and 57 of 323 by value per game, so he wasn't among the 40 free agents Best adds weighs at all. The minutes blend: 24th, still no pick.
  - *His run:* 30 / 30 / 36 min against a 23.9 line, with Shaedon Sharpe (all three), Damian Lillard (two) and Ja Morant (two) out. A real-looking run: +7.98 a game, 2.1 sd. Its parts: per-minute output +3.25, hot shooting +2.19, role +1.48, teammates out +0.90 (3.4 min), blowouts +0.16. The parts that carry are role and teammates out, about 30% of the run. At 4b's rates (role about 40%, teammates out about 45% while they sit), about 1 of the 8 points was going to last. That would have put his value at about −3.9 a game, still under the free agents the model ranked first (−1.3 to −2.4).
  - *Since:* 3 games, −12.18 a game (25 / 28 / 21 min, 3 of 20 from the floor), total −15.3. The model's top 10 that morning averaged 6.6.

**Verdict: (a) wins against everything a manager picks by eye, and nothing in `model.py` changed.**
- **Form doesn't pick better.** Last 3 games, 7 days, 14 days and season average all pick worse at every size and horizon (top 3 at 14 days: −4.8 to −14.6 per pick). Blending their value gap in loses held out.
- **Is a hot free agent for real?** About an eighth of a hot free agent's run lasts the next two weeks, and it's the minutes. Shooting and per-minute spikes don't last. Minutes from a teammate out last while he's out. A role change (minutes up with nobody out) keeps about 30% of the whole gap.
- **Coulibaly** was a 3-point streak on flat minutes, and the model's ranking already had him as marginal.
- **Cissoko** was minutes plus luck, and the model didn't have him in its top 40.

**Proposal (for Martin; not shipped):** one blend clears the ship rule. In the waiver ranking only, move a free agent's minutes 0.3 of the way to his last 3 games' (all in the last 14 days), with his per-minute rates kept.
- **Held out, w fit on three seasons:** +4.0 [+2.1, +6.1] per pick for the top 3 over 14 days (+16%), +6.8 [+3.1, +10.6] for the top 1. 8 of 9 cells clear zero. w is 0.3 in all four folds at top 3 / 14 days, and every season is better (+1.6 / +6.3 / +1.7 / +6.3).
- **On the healthy pool it's weaker:** +1.6 [−0.1, +3.5] at top 3, +5.5 [+1.9, +9.4] at top 1.
- **The real league's 11 days can't confirm it** (−2.3 against the model's top 3, too few to tell).
- **Where it would go:** Best adds' candidates (`_adds()`, now the top 40 by `value()`) and the add rows `_gains()` scores. It should not go in `p`, where it makes the top 156's rest-of-season lines worse (+0.3–0.8% at 0.3).

The catch: a free agent's number would then drop once he's on a roster, because the season line takes over. Shipping it means deciding that (a separate "pickup line" read only by Waivers, Hot pickups and the plan's adds), then a `test_model.py` check and a rerun of this mode.

Also open to pick: a note on a free agent whose last 3 games run past `trend_cut` with flat minutes, "hot shooting, minutes unchanged". The 553 such runs kept 0–3%. A run with minutes up could get "+8 min (Sharpe, Lillard out)" from `lifts()`. Either is a page change.

**Limits:**
- Rostered means the model's top 156. Real managers roster by name, so the real pool differs.
- The pickers rank on generic 9-cat value. Best adds' real number is win % for your team, with punts and fit.
- No quarter data, so garbage time is only minutes in blowouts.
- The 3P% prior (100 attempts) is chosen, not fitted.
- Adjacent random days share runs, so the intervals may run a little narrow.
- FantasyPros' blend (P1) isn't in the backtest's line (no archive for these seasons, as in `season` and the calibration).

# Each player's own volatility in This week's odds (Nov 26, M32, measured, not shipped)

**Why:** Martin, Nov 17 and Nov 24 (Coulibaly, "sometimes good games sometimes stinkers"): behind in a close category you want the swingy player, ahead the steady one, and `cat_probs()` takes every player's spread as one league-wide `DISPERSION` × his mean.

**Data and method:** `python backtest.py volatility` (~15 s; the full tables are in ROADMAP M32). Box scores 2021-22 to 2025-26. Step 1: each player's game-to-game variance / mean per counting stat, a season's halves and last season against this one, against the pool's ratio. Step 2: `build("schedule")`'s weekly replay (33,000 matchups a season, what was known each Monday), each side's variance summed from its players' shrunk ratios, 28 runs against today's, each season held out on the other three.

**Measured:**
- **It repeats a little for points and rebounds:** correlation 0.43 / 0.44 from last season to this one (0.30 / 0.26 within a season), squared error −21 / −18% shrunk by 80 games toward a line on his average. AST and 3PM barely (−4 to −8%), STL, BLK, TO, FG% and FT% not at all. Coulibaly: 3PM swingier than 92% of the 156 biggest scorers, PTS 72%, steals average.
- **It doesn't move a week's odds:** a team's game-level variance is within ±2–4% of today's (10–13 players × 3–4 games average it out, and `SCHED_CV` carries most of a week's variance). With the league-wide level kept, every run is within ±0.00004 of today's category and matchup log loss in every season (better in 1–2 of 4). Held out, categories / matchups vs today: 2022-23 +0.00002 / +0.00011, 2023-24 +0.00001 / +0.00000, 2024-25 today, 2025-26 +0.00001 / +0.00001. Each category on its own run: categories −0.0002 to −0.0003 but matchups worse in 3 of 4. Calibration within 0.2 points in every bin.
- **In a decision:** a week's last day, behind by 10 points with 120 to come each, swingiest tenth of scorers over the steadiest with the same average: PTS 37.55% → 37.67%.

**Verdict: not shipped.** No model code changed; `DISPERSION` stays league-wide, no "swingy" / "steady" tag. Seen on the way and left to Martin: `DISPERSION`'s level (fitted on 2025-26 alone) reads high for AST and REB and low for STL on all four seasons (AST × 0.8 −0.0023 to −0.0041 AST log loss, REB × 0.8 −0.0006 to −0.0026, STL × 1.1 −0.0005 to −0.0011; matchups ±0.0002). A four-season refit would be its own item.

# This week's add block and claims vs the waiver order (Nov 26, A9d #10: block kept, never today; claims labelled)

**Why:** two ways This week could suggest a move Yahoo rejects (A9b's #10): adds planned while one of yours sits healthy in an IL slot, and claims counted as sure when a team ahead in the waiver order could take the player.

**Data:** every snapshot Oct 26 – Nov 26 (28 text, 4 API pulls: slot and Yahoo tag per player), `data/yahoo_lineups.json` (each day's slots; every add and drop with its time), this season's box scores, and `model.replay()` of each snapshot for `_back_day()`. Scratch scripts, not a `backtest.py` mode.

**The block's rule holds.** 53 snapshot-intervals had a team with a not-O player in an IL slot (mchc: only O is IL-eligible). 44 had no add. The other 9: 8 adds right after the team moved or dropped him (John Ball dropped Marshall 01:54, added 01:55, Oct 28; dropped Grayson Allen and added Washington the same minute, Nov 21; Toronto benched Giannis, then added Risacher, Nov 24; kobe benched Jalen Smith, then added three, Nov 17; Shanghai, Toronto Nov 6, and your Suggs Nov 16 and Ingram Nov 23 the same way) and kobe's Shead claim, put in while Miller was still eligible (Q35).

**Its first day.** Returns where the tag left O while he sat in the slot: 15. Before `_back_day()` in 10 (1–4 days: Q the day before his game, or GTD while still out), on it in 1, the day after in 4 (each with `_back_day()` today). As a forecast, 152 (an O player in an IL slot due back within 7 days), scored as if left parked over the next 7 days:

| day vs `_back_day()` | −3 | −2 | −1 | 0 | +1 | +2 | +3 | +4 |
|---|---|---|---|---|---|---|---|---|
| Yahoo blocked | 15/78 | 20/82 | 23/89 | 26/97 | 34/99 | 31/81 | 32/66 | 28/46 |

| block starts | blocked days left open | open days blocked |
|---|---|---|
| `_back_day()` (before) | 70 | 272 |
| `_back_day()`, never today (shipped) | 71 | 258 |
| the day before `_back_day()`, never today | 48 | 324 |
| the day before his 1st game from ESPN's date, never today | 10 | 444 |
| his 1st game from ESPN's date | 23 | 399 |

ESPN's dates slip (Ingram's six times), so no day this week is likelier blocked than not; starting earlier saves a few rejected adds for many more lost add days. **Shipped:** never today (`_tag_off()`): he's O on the snapshot, so an add made now goes through. No plan changed on the 32 snapshots.

**Claims.** The order is a rolling list with 2-day waivers; you went 12th after your Oct 26 and 28 claims and are 6th now. In-season to Nov 25: 96 drops, 10 claims (2 yours), 100 free-agent adds. Waiver players seen on a snapshot and cleared, by Yahoo-wide % rostered, claimed by another team: 40%+ 6 of 20, 20–39% 2 of 27, under 20% 0 of 24 (winners 1st, 2nd, 2nd, 4th, 5th, 6th, 8th, 11th). This week replayed on 31 snapshots named 11 waiver players with cleared waivers: 10 unclaimed, Keegan Murray (62%, Nov 25) to Birds that I hate, 5th when you were 7th. You never lost a claim in the record. Not enough to model who claims whom. **Shipped:** every plan move and stream on a waiver player carries `claim`, `adds()` has `priority`, and the page's claim tag says you're 6th of 12 and that a team ahead that claims him gets him. The plan already waited for the claim to clear (`_clears()`).

**Real league, Nov 26:** This week unchanged: 59.0%, no adds left (Morant's claim). With the claim ignored, the plan is still Porter Jr. Saturday into the open spot, +2.4. Hyland (waivers until Nov 27) now carries `claim`. `python test_model.py` ok.

# Late-season rest in the playoff weeks (Nov 26, A9d #9, shipped `LATE` 0.89)

**Why:** the playoff weeks (Mar 22 – Apr 11, the NBA's last three) counted every scheduled game at each player's usual rate, while teams rest players and shut them down then (A9b's #9).

**Measured** (`python backtest.py late`; 2021-22 to 2025-26, the 200 best each Monday who played their team's last game; games played / `availability()`'s guess):

| | 2021-22 | 2022-23 | 2023-24 | 2024-25 | 2025-26 |
|---|---|---|---|---|---|
| Mondays 1–19, last three weeks | 0.895 | 0.923 | 0.891 | 0.870 | 0.876 |
| Mondays 1–19, before them | 1.008 | 1.077 | 1.058 | 1.015 | 1.017 |
| bottom 8 by record that Monday | 0.759 | 0.881 | 0.623 | 0.592 | 0.715 |
| top 8 | 0.949 | 0.935 | 0.998 | 0.948 | 0.989 |
| top 50 by value | 0.861 | 0.884 | 0.923 | 0.822 | 0.847 |
| March Mondays 19–20, last three weeks | 0.968 | 0.954 | 0.943 | 0.931 | 0.952 |
| March, bottom 8 / middle / top 8 | 0.747 / 1.025 / 1.007 | 0.802 / 1.013 / 0.975 | 0.613 / 1.030 / 1.011 | 0.601 / 1.016 / 0.951 | 0.663 / 1.037 / 0.965 |

Held out (each season on the other four), squared error ×10⁻³ summed over the five: Mondays 1–19 none 568.0, one factor 532.0 (5 of 5 better; fits 0.883–0.896), by tier 532.2, by record 510.7 (loses 2022-23: 96.1 vs 90.3); March Mondays none 411.7, one 402.9, by tier 403.7, by record 362.2 (5 of 5, 2022-23 a tie). Shipped the one factor; the record split waits for March (ROADMAP Waiting on data).

**`python backtest.py playoffs`** (real schedule, 0.35 / 0.6; LATE 1 is a same-process replay of today's code, LATE 0.89 the mode itself, which the replay matches to the digit):

| | 2022-23 | 2023-24 | 2024-25 | 2025-26 |
|---|---|---|---|---|
| playoff-week counting totals, real / predicted, LATE 1 → 0.89 | 0.919 → 1.033 | 0.913 → 1.026 | 0.846 → 0.950 | 0.846 → 0.951 |
| playoffs log loss (both) | 0.4059 | 0.3605 | 0.3551 | 0.3042 |
| title log loss | 0.2597 → 0.2597 | 0.2587 → 0.2589 | 0.2571 → 0.2569 | 0.2596 → 0.2587 |

Average-week mode (no `LATE`): playoffs 0.4259 / 0.3704 / 0.3574 / 0.3318, title 0.2674 / 0.2616 / 0.2585 / 0.2656. These differ from the Nov 25 numbers recorded at A9d #5 (real schedule 0.3854 / 0.3751 / 0.3261 / 0.3300): the line under them changed since (A9d #6–#7), so today's are the baseline.

**Real league, Nov 26, same data at LATE 1 and 0.89:** standings 36.8–60.8% and playoff odds unchanged; title odds fatty zhou 24.8 → 26.3, John Ball 22.7 → 23.1, Toronto 10.5 → 9.9, Umbrella 8.3 → 9.4, kobe 8.1 → 7.8, Mumbai 8.4 → 7.7, Birds 5.6 → 6.1, Shanghai 5.7 → 5.0, Kerala 2.8 → 2.4, Wesburn 1.7 → 1.2, Langangsters 1.4 → 1.1, Mathmagicians 0.1 → 0.0. Title finder: same best deal (+17.8 title points). `python backtest.py`: unchanged.

# Playoff planning and Aim for the title (Nov 24, M30, shipped)

**Why:** Martin, Nov 24: "i want to be able to decide to do things whether i wanna win title or win regular season ... if punting FG gives me more title odds I wanna be able to see that". Title odds existed per build and per trade (Q23, Q24), but every pick ranked on win %, and the title finder only re-scored each team's best deals on win %.

**Seed noise in the title odds** (`League.season(seed=)`, real league, 10 seeds at the shipped 4,000 sims): a build's title odds sd 0.58–0.88 points (balanced after its waiver moves 20.9% ± 0.87, range 19.8–22.3; FG% 19.4 ± 0.79; FT%+TOV 18.4 ± 0.73); the gap between two builds on the same seed sd 0.34–0.97 (FG3M − balanced −0.18 ± 0.86, FG% − balanced −1.46 ± 0.34); a trade's gap 0.68–0.80 (five finder deals), a waiver move's 0.49–0.74. 16,000 sims cut a gap's sd to 0.33 (0.2 s a run against 0.06). The bar for a pick on Title (`TITLE_BAR`) stays 2 points: about 2 sd of the noisiest gap, so noise alone clears it ~2–5% of the time, and with the seed fixed the same league always gives the same pick. (The Nov 7 note set 2 points on ~0.5 points of noise measured at 40,000 sims.)

**The title finder against Q24's** (`search(goal="title")`, limit 30; Q24's way = each team's best 20 / 30 on win % through the season sim, run from a copy of the old code; back to back on the same inputs):

| League | Q24's way, 20 a team | Q24's way, 30 a team | M30 |
|---|---|---|---|
| Nov 24 (the 4:23 PM pull) | +8.6 in 18.8 s | +8.6 in 27.0 s | **+14.8 in 9.1 s** (Wembanyama + Coward + Kyshawn George for George, Booker, Kessler: 19.8 → 34.6%, +4.6 win %, playoffs 97.1 → 99.0%) |
| Nov 7 snapshot (replayed) | +7.2 in 20.0 s | +7.2 in 28.1 s | **+10.6 in 9.7 s** (Wembanyama + Keyonte and Kyshawn George for Kessler, George, Booker) |
| Nov 15 snapshot | +7.6 in 143.6 s | +7.6 in 222.8 s | **+12.7 in 63.1 s** |
| Nov 20 snapshot | +8.5 in 18.8 s | +8.7 in 26.3 s | **+16.3 in 8.8 s** |

Nov 15 is slow both ways (several players back from IL slots, so every re-scored deal recomputes the best IL cut; another job was running then too). Q24 itself measured +5.9 on the Nov 7 file on Nov 8 in 18 s; replayed with today's code its way finds +6.0 to +7.2 (replays read caches that refresh during the day: an hour apart the same file moved by up to 1.2 points, so compare runs made back to back). The playoff-week score the finder ranks on equals `trade()`'s for the same deal (17.9 vs 17.9, 16.6 vs 16.7, 16.3 vs 16.3 on the real league; test_model checks it within rounding).

**The knobs** (Nov 24 pull and Nov 7, all at limit 30): `TITLE_COST` off (the fair tier's own +0.4 win % gain) / a cost of up to 0.4 / 1.0 / 2.0 win % found the same best deal on both (2–4 of the 30 listed cost win %), so 1.0 (2.5 in One Win terms) ships as the allowance Q24 lacked; `PO_FLOOR` 0.9 never bound (playoff odds 95–98% today); `TITLE_DEPTH` 4 found the same best in 5.6 / 6.1 s, 8 in 8.6 / 9.4 s, 12 and 20 the same in 12–22 s: 8 ships. The score with categories moving together (match_prob at WEEK_LOAD) found the same best deals; it stays independent, as `season_sim()` plays them.

**Strategy on Title, real league (Nov 24 pull):** staying balanced on both aims: its plan (4 waiver moves, 3 trades) 60.4% win %, 25.9% title; next on Title BLK 23.8%, TOV 23.6% (its plan stops after 2 steps, at 22.8% after all 4), AST+TOV 22.4%. 43.8 s on Season, 47.9 s on Title.

**`python backtest.py playoffs`** after `season_sim(meet=)` (which draws nothing new): the same to the digit as Nov 7 at the shipped 0.35 / 0.6: average weeks playoffs log loss 0.3563 (weeks 0–5 0.5278), title 0.2728; the real schedule 0.3306 (0.4769), title 0.2750. Real-schedule calibration 0–10% → 3.2% made, 20–30% → 24.5%, 40–50% → 42.3%, 60–70% → 64.5%, 80–90% → 85.7%, 90–100% → 97.7%; title 0–20% → 7.1%, 20–40% → 18.5%, 40–60% → 43.2%.

**Playoff-week games, by hand:** ESPN's 2026-27 team schedules against `playoff_games()` (Mar 22–28 / Mar 29–Apr 4 / Apr 5–11): Jokić (DEN) 3 / 4 / 4, Anthony Edwards (MIN) 4 / 4 / 4, Jalen Williams (OKC, back Mar 2) 4 / 3 / 4, every date the same as ESPN's (DEN Mar 24, 25, 28; Mar 29, 31, Apr 2, 4; Apr 6, 8, 9, 11, and so on).

# Opponents' real lineups: each team's lineup habit (Nov 24, Y5, shipped)

**Why:** This week counted every other team as setting a perfect lineup each day (`_subs()`: whoever plays starts while the slots fit him), and M31 (Nov 16–17) suspected managers differ. Yahoo's API now gives every team's lineup on any past day (`teams/roster;date=D`: one call a day for all 12 teams), so the season so far (Oct 20–Nov 23) is 35 calls (`yahoo.lineups()`, `data/yahoo_lineups.json`; plus the 168-move add / drop log).

**Measured** (`python backtest.py habits`, 408 team-days). Of the starts a perfect lineup of its active players who played would have banked, the league banked 95.7%: Mathmagicians 88.6%, Wesburn 89.1%, Kerala 92.9%, the rest 95.8–99.6% (Shanghai). The low ones are low every week (Mathmagicians 88/96/88/85/85%, Wesburn 91/88/91/81/91%, weeks 1–5). The per-game guess `_counted()` uses on a day after the pull matched the real starters on 76% of team-days (53% Wesburn to 91% Shanghai). Adds a week 0 (Wesburn) to 2.8 (Shanghai, 93% dropped within 7 days). Rebuilding each team's daily totals from the lineups and box scores reproduced the snapshots' day-to-day totals on 251 of 273 team-spans and Yahoo's week 5 finals within 0–2.

**Test** (weeks 2–5, 25 pre-tip snapshots, 275 opponent team-days, 150 matchup-days, each week left out of the fit): scaling a team's rest of the week by its banked rate over the league's, shrunk by `HABIT_K` = 180 best starts, against the shipped perfect lineup: PTS error a team-day 37.16 → 35.55 (−1.61 ± 0.55), z² 1.011 → 0.989, category log loss 0.4111 → 0.4040 (−0.0071 ± 0.0034), matchup log loss 0.3604 → 0.3431 (−0.0173 ± 0.0060); every week better. Fitted only on the days before each snapshot (what the app has): 36.15, 0.4049, 0.3463. Lost: the absolute rate (z² 1.086: the shipped week was already right on average, PTS actual / predicted 1.002), each team's own past actual / predicted ratio (z² 1.033), and a streaming term from each team's adds (matchup 0.3789). `HABIT_K` 0 / 60 / 600: 0.3259 / 0.3345 / 0.3524, all better than shipped; 180 kept until December's rerun.

**Shipped:** `model.habits()` → `League.habit` → `_rest()` for every team but yours (This week, Game day's day table, the live week of playoffs and weeks ahead, the history's calls). Real league Nov 24: vs Toronto 72.7 → 72.1%; the biggest moves vs Wesburn 76.8 → 80.3 and Shanghai 89.7 → 87.7. `python backtest.py league`: category log loss 0.3788 → 0.3762. `python backtest.py` (simulated leagues, no habits) unchanged. Four finished weeks is little: rerun `backtest.py habits` in December.

# Blocks, 3-pointers and rebounds: how fast they follow this season (Nov 24, not changed)

**Why:** Martin, Nov 24: Jamal Murray blocks 1.0 a game (15 games) after 0.5 and 0.4 the last two seasons. Does the rest-of-season line (trades, standings, waivers) expect that to fall? It does, partly: the model has 0.80 the rest of the way (ESPN 0.51). Blocks, 3PM and rebounds move at `SHRINK` (20 games of baseline minutes); A5 gave steals 60 and never tested these three on their own.

**Measured** (A5's method: `backtest.season()`'s loop, the season line, players with 10+ games left, every Monday to 4 weeks before the end; each stat's own rest-of-season error vs k 20; a scratch script, nothing in the repo changed), 2022-23 / 2023-24 / 2024-25 / 2025-26:
- **BLK:** 10: +2.01 / +2.11 / +1.67 / +1.61%; 15: +0.57 / +0.64 / +0.37 / +0.43%; 30: −0.09 / −0.34 / +0.25 / +0.01%; 40: +0.32 / −0.16 / +0.90 / +0.41%; 60: +1.46 / +0.66 / +2.33 / +1.42%; 90: +2.94 / +1.87 / +4.12 / +2.73%. **20 stays**: blocks hold up far better than steals, so a block jump keeps about half its gap. Murray's 0.80 is what four seasons support.
- **REB:** 10: −0.73 / +0.51 / +1.34 / +0.10%; 15: −0.49 / +0.09 / +0.42 / −0.10%; 30 to 90 worse in 3–4 seasons. 20 stays.
- **3PM:** faster wins every season (10: −0.85 / −1.02 / −0.66 / −0.33%; 15: −0.57 / −0.64 / −0.49 / −0.33%; slower is +1 to +6.7% worse), PTS within ±0.3%. **Weekly gate** (`backtest.py`'s report, real schedule, matchups with the shared factor, k 20 → 10): 0.5759 → 0.5762, 0.5485 → 0.5486, 0.5479 → 0.5481, 0.5186 → 0.5185; categories 0.5263 / 0.5148 / 0.5257 / 0.5135 → 0.5263 / 0.5148 / 0.5258 / 0.5134. Loses three seasons, so not shipped (like A5's 3PA / 3P% split).

# The model's own record, Nov 23 2026 (Q33)

Every snapshot in `snapshots/` (28 files, Oct 26 to Nov 23) replayed as the app stood that day (`model.replay()`, the league backtest's replay: box scores before the snapshot's `from`, the day before's injury feed, that day's ESPN projections, nothing later) and written to `data/history.jsonl`, one row each; weeks 2–5 have finals (each week's last snapshot plus the box scores to Sunday). Each week's call is its first snapshot (Oct 27, Nov 2, Nov 9, Nov 16).

**Are the finals right?** Yahoo's own final scores are in the Nov 9, Nov 16 and Nov 23 snapshots (weeks 3–5). The category tallies from the finals match 15 of those 18 matchups exactly, fatty zhou's three included (week 3 7–2, week 4 7–2 vs Wesburn incident, the week ending Nov 15, week 5 3–6). Week 2 has no results block; all 6 tallies match the standings' W-L-T change from Nov 2 to Nov 9. The 3 misses (week 4 John Ball vs Umbrella Corp 7–1–1 against Yahoo's 6–3; week 5 Langangsters vs kobe colorado 4–5 against 4–4–1, Mumbai Meteors vs Kerala blasters 5–3–1 against 5–4) are one or two categories within a hair on the last night (3PM 71–71, AST 150–150, BLK 12–15): that night is counted on the last pre-tip snapshot's lineups, and a lineup or add changed after the pull. So the record takes Yahoo's score wherever a snapshot lists it, and the recap says when the categories don't add up to it.

**The record, weeks 2–5 (24 matchups, 216 category calls):**

| Favourite at | Matchups won (expected) | Categories won (expected) |
|---|---|---|
| 50–60% | 3.5 of 6 (3.2) | 40.5 of 59 (31.9) |
| 60–70% | 5.5 of 8 (5.1) | 38 of 58 (37.5) |
| 70–80% | 6 of 6 (4.5) | 45.5 of 57 (42.7) |
| 80–90% | 3 of 3 (2.6) | 25 of 27 (22.8) |
| 90–100% | 1 of 1 (0.9) | 14 of 15 (14.2) |
| All | **19 of 24 (16.2)** | **163 of 216 (149.1)** |

`python backtest.py league` replays the same calls and prints the same counts ("data/history.jsonl the same"); its earlier numbers didn't move with the switch to `model.replay()` (output identical to HEAD's). Reading: favourites won a little more often than their odds said, matchups +2.8 and categories +13.9 over expected, most of it in the 50–60% category bin (40.5 of 59 against 31.9). That leans the same way as the league backtest's log loss (0.379, against 0.414 if the odds were exactly calibrated): on real teams the odds are, if anything, a bit timid, never too sure. Four weeks is too few to change anything: 24 matchups can't tell 16 from 19 apart from luck (a binomial sd of about 2). Look again in December with 8+ weeks (ROADMAP's `backtest.py league` item). fatty zhou: called 34% and lost 4–5, 72% won 7–2, 86% won 7–2, 61% lost 3–6.

# Model audit, Nov 9 2026

Martin asked for everything to be gone through, issues found and fixed, backtested, and left alone where it's already good. Claude Code read `model.py`, `backtest.py`, `yahoo.py`, `app.py` and the gm skill end to end, reran every backtest that reads this season's data, and measured each new idea on frozen copies (old and new code side by side, the same caches). `python test_model.py` passes. Details and numbers: each item's ROADMAP section.

**Shipped (all four are This week / data plumbing; no season number moved: standings identical, you 59.0%):**
- **M28, back-to-backs.** A healthy player sits the night after a game twice as often (87.0% played against 93.5%, every season 2022-23 to 2025-26; the least available fifth 75% against 92%). The chain treated every next game alike. Brier 84.26 → 83.60 a thousand games; the weekly matchups a hair better or equal in all four seasons.
- **B15, day-to-day returners.** `RETURN_LATE` was fitted on Out players and used for Day-To-Day ones, who are back sooner (1st game from the date 45% played against 23%). Fitted apart: 0.4 for Day-To-Day (47 players). Also a rest day's return date read as a guess (28%) on the day itself.
- **B14, a lineup that wasn't set.** On the snapshot's day a team with no starter at all banks nothing (John Ball, Nov 6 and 7: 413 and 212 stat-units the fill-in rule gave him). Eight-night replay 1,701 → 1,076.
- **S1, sturdiness.** An empty feed or a short stats table is a failed refresh, not the new copy; every cache and `league.json` is written whole (a copy swapped in).
- **`python backtest.py league`** (new check): the real league's two weeks of snapshots against the model, end to end.

**Real league, Nov 9 (1:23 AM pull), old → new:** you vs Wesburn 89.7 → 87.6% (6.1–2.9 → 6.0–3.0); the plan's adds the same; standings, trades, waivers' season column, playoff and title odds unchanged.

**Measured, nothing to change (don't redo without new data):**
- *The real league end to end:* totals within 2% but FTM +5%, BLK −5%, TO +6%, games +6% (streams); misses 0.8–1.3 of the model's sd; category log loss 0.377 against 0.415 if calibrated. The variance knobs fitted on simulated leagues hold on real managers.
- *Game-day listings:* 215 games, 0.89 / 0.49 / 0.19 against 0.92 / 0.48 / 0.10.
- *Yahoo's live line:* still better than the first-seen one (0.4781 against 0.4839).
- *`RETURN_LATE` for Out players:* refit 0.63 (was 0.62).
- *Nov 4 audit #11 (lifts to 10-minute teammates):* closed. They play more than line + lift (+2.4 min at 10–14), and each lifted minute shows up as 1.07–1.24 real ones in every minutes bucket.
- *ESPN's far dates:* near ones slip a median 4 days; not enough players to move the season numbers. M7 keeps its date.
- *A weaker carry in the play chain* (0.36 for 0.44): Brier 83.56 against 83.60, one more knob, not shipped.
- *This season on the simulated leagues* (`python backtest.py 2026-27`, 3 weeks): categories 0.5217 on the real schedule, in line with 2022-23 to 2025-26 (0.5137–0.5264).

**The open AI GM note (Nov 8, Keegan Murray "questionable" while RotoWire had him starting):** not a bug. ESPN's note said questionable, which plays 49% of the time; he played 23 minutes. The model reads ESPN only. Whether the chat should be able to tell the model "he's playing tonight" is Martin's call (ROADMAP, For Martin).

**Checked and fine while reading:** `cat_probs()` (banked totals add no variance, percentages from summed makes), `season_sim()` (ties, reseeding, byes), `_return()` / `_il_cut()` / `_week_roster()`, `_subs()` (exact by positions), `lineup()`, `match_prob()` with the shared factor, the market and `package()`, `adds()` and `_txday()` across New Year, `switched()`, `parse_text()`'s `from` rule, `live()`'s generation counter.

**Reviewed Nov 9 (a second agent, read-only, on the finished diff):** M28, B15, B14 and `backtest.py league` came back clean (types through `fresh_plays()`, the back-to-back flags per team and week, every `_late()` caller, an empty lineup through `_tipoff` / `_so_far()`; it reran `ahead` and `league` and got the same numbers). Two real problems in S1, both fixed: before opening night an empty stats table (nothing saved yet) raised and the app couldn't load, so the guard now only applies once a copy has rows; and on Windows the swapped-in CSV doubled its line ends, which would have made every later refresh look short. Left: on Windows a swap can fail while another process has the file open (the Mac doesn't care).

**Second pass, Nov 11 (Martin: "did you check the trade model and value and schedule and who's projected to win and what moves to make?"). Read last time, measured now, on a frozen copy with the Nov 9 9:31 AM snapshot; no code changed:**
- *Values against what players did.* The Oct 27 morning's rest-of-season line (box scores before that day only) against the 139 rostered players' games since (5+ each), per-game error as `replay` scores it: the model 0.260, Yahoo's own projection 0.286, ESPN's 0.294, the last two seasons 0.278, this season to date 0.366. From Nov 3 (132 players, 3+ games): 0.319 / 0.340 / 0.348 / 0.351 / 0.353. Rank correlation with what they did per game: model value 0.55, Yahoo's preseason rank 0.47, the trade market 0.50 (Oct 27; over the one week from Nov 3 all three are 0.50–0.53). No odd lines today (no makes over attempts, no NaN, PTS identity within 0.09).
- *Who's projected to win.* Each week's first pre-tip snapshot, all 12 matchups of weeks 2–3: expected against real categories correlate 0.62, mean miss 1.16 categories (4.5 each for everyone: 1.5); the 10 sides given 55%+ to win (74% on average) won 8. You: 4.0–5.0 expected against kobe colorado, lost 4–5; 5.3–3.7 against Mumbai, won 7–2.
- *Trades.* Finder against builder on today's league: 218 deals over all four tiers, an FT% punt, their waiver moves, a category goal, consolidate, one team picked, the title goal: 0 disagree (net, their net, market, accept, tier). The same deal from the other team's seat (the league rebuilt with them as you, 93 deals): the market gap mirrors exactly, the drops and pickups are the same players, and the gains match to 0.0 when the other team has nobody coming back from an IL slot. When it does, its gain reads up to 0.5 lower from your seat (0.08 on average): B13's best cut is only run for your side, as designed. Not changed.
- *Schedule.* The schedule cache has exactly the games in the box scores for all 30 teams through Nov 10; the planner's games per player equal a straight count from the schedule in every week, each week's starts are the sum of its rows, no day has more than 10 starters, the playoff-week games per NBA team match (9 for New Orleans to 12 for five teams). **One thing to know:** the NBA hasn't scheduled Dec 4–11 yet (the Cup's knockout week; every team has 80 of 82 games listed), so the two-week matchup of Nov 30–Dec 13 shows 2–3 games a player, about two short. The cache refetches daily and will pick them up.
- *Moves.* The streams the app listed each morning (12 pre-tip snapshots, Oct 27–Nov 8, as it stood then) against what the add and the drop really did from the move's day to the week's end: the top stream out-produced the drop 8 times of 12 and the other 4 were level (−0.1 to −0.6 category standard deviations), +8.8 on average; all 60 listed: +5.6, 1.4 games played for the add against 0.6 for the drop (1.5 predicted). The season waiver moves over the same mornings were all +0.2 to +0.3 win % (toss-ups by the model's own cutoffs) and too few games have been played since to judge them; today the list is empty. Your cut plan for Ingram, Murray and Suggs is a toss-up too: the eight best ways to cut three are within 0.2 win %, your bottom seven players within 1.2 of value, which is also where the market has them (#98–#136).
- *Found on the way:* the running app is still on the 1:23 AM Nov 9 pull, taken before Yahoo closed week 3: it has you 9-9 where the 9:31 AM file has your 7–2 week in. Playoff and title odds are short that week until Refresh.

**Third pass, Nov 11 (Martin: "could you find any more issues or qol stuff"): the app and the AI GM chat.**
- *Fixed, S2.* The chat reads a 2 KB preview of any `model.py` output past ~30 KB, and two commands were far over: `news` 104 KB (53 KB on a fresh snapshot), `strategy` 82 KB. `brief()` prints 25 KB and 20 KB (your players' news whole, a teammate's latest headline; plans for the best 8 builds, balanced and the picks). All others measured 1–22 KB: `trade` 21–22, `schedule` 19, `team` 16, `week` 13–14, `waivers` 9, `search` 7–9, `compare` 8, `ideas` 8, `roster` 7–8, `movers` 7, `lineup` 6, `wants` 1.5, `sources` 1.3.
- *Fixed, Q25.* A newer snapshot file sat in the folder for two days under a notice telling him to drop one in; the page now says it's there.
- *Fixed, B16 (Nov 12).* ESPN's injury notes against the two patterns that read them, all 651 archived: a rest day written "due to rest" (Myles Turner, Nov 11) was an injury with a guessed return (his next games 29% / 47%, now 77%); 17 of 144 game-day listings name the weekday without "'s" and were counted as day-to-day returners. Both patterns widened, no false match in the archive; the newly read listings played like the others (`gameday`: 326 player-games, probable 0.89, questionable 0.52, doubtful 0.22, out 0.02).
- *Rerun with the Nov 11 snapshot.* `backtest.py league`, 144 team-days: games +6% (streams after the pull), FGM −3%, FTM +5%, BLK −5%, TO +6%, the rest within 1.5%; misses 0.80–1.30 of the model's sd; log loss 0.386 against 0.430 calibrated. Same picture as Nov 9; December rerun stands.
- *As another team.* With the app switched to langangsters (Martin, Nov 11 8:43 PM): all 20 CLI commands run, 1–26 KB, no NaN; 28 click paths in the browser (cards, Try a move, Evaluate, Find, Strategy 37 s, Start / sit days, Schedule days, Compare) with no failed request and nothing broken on screen.
- *Clean.* Every view in the browser, desktop and a 390 px phone frame: no console errors, no NaN / undefined / null on screen, no sideways page scroll. Endpoints: state 0.11 s, This week 0.17 s, Schedule 0.05 s, Find trades 2.6 s. The app's Terminal log since Nov 9 5:24 PM: one failed live-scores fetch (connection reset, old copy kept, recovered), no tracebacks.
- *Nov 11 9:36 AM snapshot (Martin pressed Refresh at 7:58 PM):* fatty zhou 59.9% (1st), 97.6% playoffs, 22.8% title; record 16-11.

**Nov 13 (Martin: Refresh is slow; "why are the trade values fluctuating so much every day"):**
- *Refresh, fixed (S3, Q26).* By step: the snapshot 0.07 s, the league 0.6 s, ESPN's injury feed 5–19 s (1.2 MB uncompressed; 0.4 s gzipped). Refresh 10–20 s → 2.3 s, and a saved snapshot loads by itself.
- *Daily movement, measured, nothing changed.* The league rebuilt as it stood on each of the 18 snapshot days (box scores before that day). The model's value (rostered players, z-sum, spread between players 2.9): a day's move is 0.08 median, 0.18 mean, 0.5+ on 7% of player-days; 0.26 after a game, 0.03 without one. The market price (what other managers would pay, from Yahoo's ranks): 5.9% median, 12.1% mean, 10%+ on 23% of player-days. Its moves mostly stay (variance of a 5-day change / 5 one-day changes 0.83; value 0.73), so they're information more than jitter. Where the big ones come from: Yahoo redoes the "Pre" rank the snapshot carries about weekly (Oct 28, Nov 6, Nov 12: 43 / 15 / 30 players moved 20%+), and every 2x+ move in the top 120 but two was an injured star (Holmgren 31 → 182 → 69, so his price 48 → 2 → 20; Jackson 74 → 183 → 71; Edwards 6 → 70; Jalen Williams 37 → 277). Today's prices for injured stars read sensibly (Holmgren 20, out to Jan 2; Edwards 27, out to Dec 21), and 7 of the 20 fair deals get an injured player. **Left:** whether a manager's price for an injured star swings with Yahoo's weekly re-rank can't be checked without marked offers (M6); a price held across snapshots would need a rank history the app doesn't keep.

**Nov 13, evening: controls, weeks ahead, the week's paths (ROADMAP Q27, Q28, M29).** One model finding on the way: the add plan's greedy first move blocked better weeks (vs Shanghai +3.4 → +6.0 from another opening); the plan now takes the best ending of 8 openings. Weeks ahead reuse the playoff odds' per-week arrays, nothing new fitted. Later the same evening (Martin): later weeks count the daily lineup limit (`_capped()`; 24 real team-weeks: 676 games started, 712 fit, 785 scheduled; totals' mean error 21.5% against 21.8% without) and a trade takes your own drop (`trade(drop=)`). What-ifs change inputs only (an injury entry, a player's line) and are read by the app and CLI alone; `test_model.py` and every backtest are untouched by a saved one.

**Still guesses (no data to fit them here):** (`GAMES_WEEK` measured Nov 25, A9d: 3.4 kept, the odds barely move with it; `FILL` measured Nov 16: #9) `MARKET`, `PACKAGE`, `CHASE`, `CHIP`, `TIERS`, `accept()` (M6: no offers marked yet).

---

# Projection audit, Nov 6 2026

Martin asked for a deep check of the player projections: how this season's minutes feed them, why players are down or up (mechanical or real), whether they bounce back, against analysts, backtested on 2022-23 to 2025-26. Five agents worked in scratch copies (code and data, player by player, analysts, per-stat rates, minutes); Claude Code reproduced every number below that led to a change, old and new code side by side. `python test_model.py` passes. No `data/notes.md`.

**Shipped:**
- **ROADMAP A5:** each stat regresses at its own pace (FG% / FT% by attempts at 40 / 60 games, steals 60, FGA 5, AST 15) plus a veteran age term. Better in all four seasons on rest-of-season lines and on the weekly matchups (rosters held fixed). The weekly numbers were reproduced exactly.
- **ROADMAP B12:** Tobias Harris (and five others yet to play) sat on last season's team, so Detroit's players lost minutes to a phantom lift; Porziņģis ("stepping away") had ESPN's placeholder Jan 2 date and ranked 4th among free agents.
- **Data:** ESPN's 2022-23 projection file had corrupt FTM (FT% 4.9 points low). Repaired.

**Measured, not shipped (don't redo without new data):**
- *Minutes over-react, but no fix passes.* Early minutes gaps (3+ min off the prior, weeks 1–8) kept 52% rest of season against `ros()`'s 71%. Mechanical causes bounce back more: blowouts 44%, ramp games 47%, injury exits 50%, late starts 47%, none of these 56%; new teams persist (70%); rookies' minutes grow (+2.5 rest of season). Every `MIN_SHRINK` variant (5, 6, 8 for 28+ minute priors, with a minutes-only half-life) wins rest of season in all four seasons but loses the weekly gate in at least one. Down-weighting blowout games is worse in every season (blowout minutes are real information); dividing ramp games by `RAMP` is neutral; a minutes-only half-life or trend term is ±0.1%.
- *Regulars picked on prior minutes, or the higher of prior and line* (Duren, Zubac and Coby White under 25 from their own short games): the extra netting and lift cancel. Reed moves by under 0.1 min; `teammates` 0.3983 = 0.3983.
- *Yahoo's minutes rule in `experts()`* (its line over ESPN's minutes): today you'd be 58.75 → 59.25%, but over this season's 10 snapshots the gain is −0.0015 with an interval of −0.0042 to +0.0011, and it reverses with 4–5 games after. Rerun as snapshots pile up.
- *3PA / 3P% split, long-run shooting prior, rookie growth bump:* each loses the weekly gate in a season (A5).
- *Season lines vs `had()`:* the season line looks better without netting in 3 of 4 seasons. Open: ROADMAP A6.

**Analysts (Nov 3–6: ESPN's 9-cat top 150, Hashtag, NBA Fantasy Edge, Parlae, Fantrax points, Basketball Monster season-to-date; FantasyPros needs JavaScript, several are paywalled):** they lean on this season 16–29% against the model's 51%, and correlate .85 with Yahoo's preseason ranks and .48 with current ones. Of 65 players off by 1.5× in rank, 42 had a steals or shooting swing in the disagreement's direction (fixed by A5). The other big group is injured players valued on ESPN's dates read literally, "at least two weeks" included: Haliburton, Holmgren, Edwards, Kawhi. Season-long `RETURN_LATE` / `RAMP` waits for M7's month of feeds.

**Checked and fine:** the `recent()` fallback (1 of 452 players: Chris / Christopher Cenac, 3 min); name keys (no collisions across 2019-20 to 2026-27 stats, box-score player ids, snapshot, Yahoo, ESPN or injuries); line consistency in `p` / `p_week` (no FGM > FGA, FTM > FTA, FG3M > FGM or negatives; PTS identity within 0.1 / 0.23); `had()` netting traced on MIN / TOR / GSW / OKC (no double counting; preseason absentees net in full and `priced_in()` hands the right share back); `seen` on the flat line (intended: Yahoo shows flat averages); box-score minutes rounded, not truncated; games in progress filtered; fringe pools 24.4–26.1 min.

**Checked Nov 7 (Claude Code, local, Nov 7 snapshot with Nov 6's box scores, old and new code side by side):**
- *Did A5 bump Martin's players?* No. His roster's lean above the market went from −0.15 (mean log₂ of model rank / market rank, 2nd biggest in the league) to −0.06; his season win % fell 58.7 → 58.4%. Washington 129 → 97 is mostly A5 (39.8% FG on 98 shots against 45% the last two seasons); his Nov 6 game (26 pts, 6 threes) moves him 102 → 97 on the new code, 129 → 102 on the old. His line (15.0 pts, 7.4 reb, 33 min) is his last two seasons' (14.2–14.7 pts, 7.0–7.8 reb in 31–32 min); the risk is minutes: all 9 games without Lively (back ~Nov 12, a 23.6-minute line, under `REGULAR`, so no netting), about a minute high by the minutes agent's persistence numbers (ROADMAP A7).
- *Trades vs IL returns:* counted, but the quick cut rule misprices consolidation by 0.1–0.2 while the IL is full (ROADMAP B13).
- *Model vs market on 2022-23 to 2025-26 (proxy market):* the model ranks the rest of the season better in 3 of 4 seasons; when they disagree by 1.4×+ players land 72–90% of the way to the model, at 1.15–1.4× about halfway; the market is worth ~17% in a blend (ROADMAP A8).

**Second check Nov 7, evening (Claude Code, local; B13, A6, A7 and Q22 rerun from scratch on two frozen copies: the write-up's file, the Nov 6 11:28 PM pull copied from that session with its clock, and today's, the 9:36 AM re-pull after the 2:15 PM Refresh; old and new knobs side by side). Details in each ROADMAP item's "Checked Nov 7":**
- *Reproduces:* `test_model.py`; `backtest.py season` (every setting, four seasons), `playoffs` (0.3306, title 0.2750), `teammates 2025-26` (byte-identical to the pre-A6/A7 run) and `2025-26` (A5's levels); A7's real-league numbers digit for digit; This week unchanged (`p_week` gap 0.0, 98.2% both, same plan); B13's numbers to the third decimal, though only on the pre-A6/A7 line, since B13 was measured first.
- *Not right, reported to Martin, fixed the same evening (ROADMAP B13 "Fixed Nov 7"):* (1) Find trades listed deals under a tier the builder doesn't give them: 119 of 482 (default search 5 of 20), because the finder tiered on the quick IL rule and only re-scored the shown net. Now 0 of 432 over 11 searches. (2) B13's "the Kyrie pair comes out equal" holds on the old line only: on the shipped line +1.09 vs +1.05 today, shown as +1.1 vs +1.0; the gap is mostly real, so only the write-up changed. (3) Trades' rival flag and standings stayed on the rule while the headline used the best cut (+1.0 next to "+1.2%"); your standings row takes the cut now. (4) Mathmagicians at 35.8% were under CLAUDE.md's 37–59% standings range, but were 35.3% before A6/A7: CLAUDE.md says about 36–59% now. (5) The browser check first couldn't run (the earlier session's Edge held the Playwright profile); after Martin closed it, the Trades checks all pass (ROADMAP Q22).
- *Is it smart? Our top 40 (per-game Value, rest of season) vs Yahoo, the five biggest gaps:* **Giannis** 34th, market 8th (Yahoo preseason 5th, season to date 30th): FT% (64% on heavy volume, z −4.9) and turnovers (−1.7) cost more in 9-cat than his FG%, points and boards make up. Model right, and Yahoo's own season-to-date rank agrees; he's worth most to a team punting FT%. **Durant** 38th, market 16th (season to date 43rd): age 38, steals −1.2, turnovers −1.1. Model right. **Edwards** 6th per game, 31st after availability, market 42nd (knee scope, ESPN Dec 21): mostly right, a buy-low for a team with an IL slot, though 6th per game leans a little on a 4-game start. **Holmgren** 13th per game, 73rd after availability, market 136th (patellar tendon tear, "at least 8–10 weeks", ESPN Jan 2): direction right, size optimistic. 73rd takes Jan 2 at face value, and "at least" dates slip; season numbers don't use B11's late-return odds. A stash, not a buy at that price. **Kawhi** 10th per game, 26th after availability, market 41st (36, knee swelling, ESPN Nov 23): lean market. The per-game line is his usual, but 60% of the games left is generous for a 36-year-old knee, and the model's own title odds drop when you trade for him. Also Ajay Mitchell 36th vs market 80th: his line carries OKC's long absences (Jalen Williams to March, Holmgren to January), right while they sit.
- *Five of today's default Find trades (you 58.7%):* **#1** Booker + LaMelo + Ingram for Gilgeous-Alexander (Wesburn): +1.5, them +1.7, market even, title 20.3 → 20.5%. Yes: three for a top-3 9-cat player plus a streamed spot, and they gain too. **#4** Kessler + Suggs + Ingram for Ty Jerome + Clingan (Kerala): +1.0, title +1.0. Maybe: it sells two IL players at full price, but leans on Jerome's 8-game run (flagged as hype), and Clingan for Kessler is a step down in blocks and FG%. **#6** the same three for Dončić (Kerala): +1.1, but title 20.3 → 18.0% (Kerala, 5th, gets deeper). No: the same package buys SGA in #1. **#7** LaMelo + Suggs + Ingram for Kawhi + Trey Murphy (langangsters): +0.9, playoffs 95.4 → 95.2%, title → 18.5%. No. **#13** George + LaMelo + Ingram for Curry (Birds): +0.5, they gain +1.1, title → 19.2%. No: barely over Fair's line for a 38-year-old. The finder ranks on season win % only; the title change (fixed seed, so signal, not noise) caught all three bad ones. Showing it in Find trades is an idea, not a bug. Ingram, back Nov 8, is in 15 of the 20 deals; #2 and #3 add Cason Wallace (out) as a throw-in that changes nothing.
- *TO punt:* Value moves the right way for everyone (ROADMAP Q22).
- *Martin, Nov 7 evening: "KAT for Dame, Anthony Black and PJ Washington is 0% for me… I need to get rid of 2 players for Suggs and Ingram to return, would that not be a win?"* The freed spots are counted: after the deal the best cut keeps Ingram and Suggs. It's −0.0 on his FT% punt (+0.3 with none) because on that build the best cut without the deal is Collins, Ingram and Murray (Ingram's value is points and free throws: −1.33 vs Black −1.12, Gafford −0.66), so the spot for Ingram wasn't needed. Forcing Ingram and Suggs to stay costs only 0.07, so the deal is +0.1 even then. Black is cut on Ingram's return either way, so the deal is really Lillard + Washington for KAT + a pickup (Bey): FG% +14, REB +11 (already won 74% of weeks), BLK +4, TO +3 against 3PM −12, STL −7, AST −7, PTS −3 (a third big next to Jokić and Kessler), and KAT's 83% FT counts for nothing on the punt. Not a bug. Better uses of the free Black spot on the FT% punt (Find trades, give Black, consolidate): Black + Booker + Lillard for Giannis (langangsters, +1.5, them +2.6) or for Scottie Barnes + Deni Avdija (Wesburn, +1.5, "Likely yes").

**Small backtest parity notes:** `lifted()` keeps only regulars as sitters, while the app lets every ESPN-listed sitter take no minutes; `mondays()` gives a player yet to play his first team later that season (minor look-ahead).

---

# Audit, Nov 4 2026

**Checked Nov 4 (Claude Code, against the code, data and fresh backtest runs) — read this before acting on a finding:**
- **Done Nov 4:** #15, #23, #8 / #25 (ROADMAP A4: This week and Start / sit follow Healthy only; `live()` drops a rebuild started before a team switch, opponent pick or Refresh; `playoffs()`' docstring).
- **Done Nov 4:** #2 + #3 (ROADMAP A2: rookies blend the expert line at 75% and follow this season at 10 games, measured better in all four seasons; freezing Yahoo at the first snapshot measured worse on this season's snapshots, so the live line stays). #1 (ROADMAP A1: no-ESPN Yahoo rows under half of the baseline's or this season's are dropped; Kobe Sanders 7.0 → 7.9, you 57.9 → 57.8%, This week unchanged).
- **Second check Nov 4, after A1–A4 (Claude Code, local; old and new code side by side in scratch copies):** everything the cloud claimed reproduces. `test_model.py` passes, and undoing each A1/A2 change (5 ways) fails it. Real league on the Nov 3 snapshot: every before / after number in ROADMAP A1 / A2 (title 16.9% vs 16.8%, rounding). Backtests `rookies`, `yahoo`, `recency`, `replay`, `teammates`, `bench`, `playoffs`, the 2025-26 calibration and A3's 3-vs-4 weekly runs (four seasons): same numbers to the fourth decimal. App: Healthy only reaches This week (206 → 195 free agents) and a team switch survives `live()` (the old code reverted it). #2's other fix, a lower expert weight on the live Yahoo line, also measured worse, so #2 is closed both ways. Corrected in ROADMAP: A2's "−0.6" (it's +0.6) and A3's "best in three of four" (best outright in two; best on average and head to head). Details in each A item's "Checked" line. On today's Nov 4 snapshot the new code gives you 57.8 → 58.0% (1st), title 16.1 → 16.3%, This week vs Mumbai 74.5 → 75.2%, the same plan.
- **Valid, to do:** ~~#13~~ **done Nov 4 (ROADMAP B1):** a team switch keeps `from`, the week's dates, Yahoo's games and the totals, and takes the new team's opponent from the schedule; on a copy with `from` two days back Toronto's score so far 159 → 315 PTS (the missing nights back), games left unchanged, switching back restores the file's matchup. #1, #2, #3, #15, #23 and #8 / #25 are done (above).
- **Not valid:** #4: M8's `python backtest.py trend` already measured it (a 14-day form gap carries −0.07 to +0.02 into the next 14 days), so a recent-form line for This week would be worse. #22's "`backtest.py ahead` produced an empty log": it runs (re-run Nov 3, numbers as in ROADMAP M27).
- **Unproven, not on the list:** #11 (a hypothesis, no measurement).
- **Answered:** #8's bracket question: the snapshot says "Reseeding: yes", as the sim does.
- **Found while checking #22:** `python backtest.py recency` after M26 gives weeks 1–6 +1.3 / −0.6 / 0.0 / −0.3% (2022-23 to 2025-26), not −2.0%: `MIN_SHRINK` / `RECENT` need a rerun (ROADMAP "Nov 4 check"). **Done Nov 4 (ROADMAP A3):** rerun after A1/A2, both kept (4 games edged 3 on rest-of-season lines by 0.2% but the weekly matchup odds were worse in three of four seasons); the comments carry the new numbers.

**Bugs found after the audit (ROADMAP B1–B7, Q21), fixed Nov 4 in a cloud session.** Measured on the Nov 4 snapshot (`mchc-fantasy-snapshot-2026-11-04.txt`, the newest in the folder; `data/league.json` was already that import). The cloud session had no Playwright MCP, so the page-only items are built but not checked in a browser.
- **B1 (Nov 4):** see #13 below. A team switch keeps the week; Toronto's score so far on a copy with `from` two days back 159 → 315 PTS, games left unchanged, switching back gives the file's matchup.
- **B2 (Nov 4):** My team's **Punt …** button goes through the chips' path (`setPunt()`): every view on the punt reloads, an open trade and Try a move are scored again. Page only; script parses; browser check pending.
- **B3 (Nov 4):** Evaluate, Find and Try a move drop a reply that isn't for the latest request (a token per request; Clear, a new tier / goal / add, a punt change or a team switch cancel it). Page only; script parses; browser check pending.
- **B4 (Nov 4):** Schedule's week Starts / Sit are the sums of the player rows; Ingram's Sunday has a row. Nov 4 file: 34 = 34 (rows were 33); Denver tipped: 33 = 33 (total was stuck at 34). Standings don't move.
- **B5 (Nov 4):** an injured free agent goes into a free IL slot with no drop in free moves, Waivers, Hot & cold, the moves under trades and Try a move (one rule), and This week plays him from his return. Your waivers and standings unchanged (full IL); Wesburn +1.0 for stashing Mark Williams after Gafford, five other teams +0.3 to +0.9; Dëmin this week +0.0 → +1.8.
- **B6 (Nov 4):** the finder's tier is on win % for every goal (the goal only ranks). Fair TOV + FG%: 17 of 20 deals failed the builder, now 0 of 10; Fair beat Mumbai: 17 of 30, now 0 of 30; win % searches unchanged.
- **B7 (Nov 4):** the 5-minute This week reload keeps Play for and the picked day; "back DATE" uses the local date (a Nov 4 return still shows at 6:30 PM Arizona). Page only; browser check pending.
- **Q21 (Nov 4):** names in finder rows, suggested waiver moves, This week's plan and Strategy steps open the player card. Page only; browser check pending.
- **Third check Nov 4, after B1–B7 and Q21 (Claude Code, local; old and new code side by side on the committed Nov 4 file, clock pinned to 10 AM; the page in Playwright on a copy at port 8766):** every number the cloud claimed reproduces (B1 159 → 315 PTS; B4 34 = 34, Denver tipped 33 = 33; B5's stashes team by team and Dëmin +0.0 → +1.8; B6 17 of 20 → 0 of 10 and 17 of 30 → 0 of 30). B2, B3, B7 and Q21 pass in the browser. Three fixes, each in its ROADMAP section's "Checked Nov 4, local": **B5 broke Strategy** (`_step()` read a stash's `PARK` drop as a player: KeyError on the real league, now skipped, test_model covers it); **Q21 put a list's commas at the start of lines** (the names are inline spans with `role="button"` now); **B3 kept Find / Evaluate busy after a cancel** (`running()`). `test_model.py` passes.

**M9 (Nov 5, cloud):** This week's chance to win counts the categories moving together (see #6): matchup log loss better in all four seasons on the real schedule, no category, standings, trade or waiver number moves; you vs Mumbai 93.4% → 90.1%.
**B8 (Nov 5, cloud):** the live score counted guessed lineups. On the day a snapshot is pulled, its lineup now counts (its starters, a starting slot empty at the pull taken by the best bench player who plays; Yahoo has no auto-subs), live and from box scores alike; a later day keeps the guess. `python backtest.py lineups`, five nights with a pre-tip snapshot (Oct 27–30, Nov 4) against the next one's totals: |error| 1,071 → 576; the Nov 4 night file's own lineups reproduce every team's totals (5 = stat corrections). Your Nov 4: 416 → 410 PTS, 80 → 77 AST (now Yahoo's exactly). Today's file moves nothing. This week's expected starts for games not yet tipped measured worse from the snapshot's lineup, so they keep the per-game order. The cloud session's fetches from nba.com and ESPN were blocked (403): every number is from the committed caches.
**Checked Nov 5 (Claude Code, local; old and new code side by side):** B8 and M9 both reproduce. `test_model.py` passes; `backtest.py lineups` and `backtest.py corr` give the same tables; on the real league only This week's and Try a move's chance to win move (vs Mumbai 93.5% → 90.1%), everything else identical; last night replayed through the app now matches Yahoo for your team exactly (8 of 12 teams, was 4). The new This week footnote renders in the browser. No fixes needed. Details in ROADMAP's B8 and M9 "Checked Nov 5, local".

Deep check of player values, team strength, this week, trades, data, backtests, and the app. No code was changed. `python test_model.py` passes. There is no `data/notes.md` (no open AI GM notes).

**Standings at audit:** fatty zhou 57.9% (1st), Mumbai 57.4%, Shanghai 55.0%, … Mathmagicians 35.1%. Playoff odds sum to 8.00, title odds to 1.00. You 93.4% to make it, 16.2% to win it. This week vs Mumbai ~75% (categories 5.4–3.6).

How to read this: **BUG** means a number the app shows is wrong. **GAP** means the maths is doing what it was written to do, but it will cost wins. **SMALL** is real and not worth a session on its own.

---

## Do these first (they move player values)

### 1. BUG — Yahoo's near-zero projection rows still used when ESPN has no line
**FIXED Nov 4 (ROADMAP A1).** Thybulle isn't one of them: ESPN has a row and Yahoo is 58% of it, so he's unchanged. **CONFIRMED.** `experts()` (`model.py` ~597–615) drops a Yahoo row only when its PTS+REB+AST is under half of *ESPN's*. If ESPN has no row, the comparison is NaN, the Yahoo row is kept, and it is 60% of `prior()`.

On today's league, 11 players with 3+ games this season are still on a Yahoo line under half of what they are actually doing. Most are free agents / streamers:

| player | Yahoo PTS | this season | model ROS | owner |
|---|---:|---:|---:|---|
| Kobe Sanders | 1.9 | 11.0 | 7.0 | FA |
| Brandon Williams | 1.2 | 11.6 | 7.5 | FA |
| Quenton Jackson | 1.8 | 10.1 | 7.6 | FA |
| Mo Bamba | 1.1 | 9.0 | 5.7 | FA |
| Matisse Thybulle | 3.5 | 8.6 | 7.7 | FA |
| Jay Huff | 3.6 | 8.3 | 6.6 | Toronto |
| Pat Spencer | 0.4 | 3.0 | 3.1 | Mathmagicians |

Capela 0.4 *is* caught (ESPN has him at 6.6, so ESPN wins). The ROADMAP note about Capela is the wrong example; the leftover is everyone ESPN doesn't project.

**Impact:** waiver ranking and replacement level. Thybulle is 4th among FAs by per-game value (−1.36) but 4th by *effective* too (−3.24) because 66% avail; the junk line still holds his ROS down. Streamers you might actually add (Sanders, Brandon Williams, Jackson) are several points of production too low, so they lose to Gafford / Risacher / Portis.

**Fix:** drop a Yahoo row that is under half of ESPN *or* of `baseline()` / this season's volume, same as the Hayes/Capela rule. Then `prior()` for those players is ESPN or the M26 bench line.

### 2. GAP — in-season Yahoo updates double-count this season
**MEASURED Nov 4, not shipped (ROADMAP A2):** freezing each player's Yahoo line at the first snapshot made this season's lines worse (`python backtest.py yahoo`: 0.551 vs 0.530 for players whose line moved). **CONFIRMED.** `PROJ_W` 0.6 was fitted by `backtest.py replay` on ESPN's *preseason* projections, which barely move (6 of 348 players changed PTS > 0.05 between Oct 27 and Nov 2). Live Yahoo rows in the snapshot *do* chase the start: Acuff 17.3 → 23.3 PTS in a week. `ros()` then leans on this season's games *again* (`MIN_SHRINK` 3, `SHRINK` 20).

So a breakout is in the expert line *and* in `recent()`. A bust is too.

**Impact, today:** concentrated in rookies and role-changers. Stars barely moved (Jokić 27.1 → 26.9). Acuff: Yahoo 23.3, this season 26.1, model 21.8, rank 172. Caleb Wilson: 18.8 / 21.6 / 18.6, rank 75. Boozer: 18.4 / 17.4 / 15.8 (the 40% fringe prior plus slow per-minute shrink; see 3).

**Fix:** for live leagues, either (a) freeze Yahoo at the first snapshot / use ESPN's preseason as the expert, or (b) cut `PROJ_W` as GP grows (`PROJ_W * MIN_SHRINK / (GP + MIN_SHRINK)`), since this season is already in `ros()`. Re-run `python backtest.py replay` after, because the backtest still uses frozen ESPN.

### 3. GAP — rookies with an expert line are still 40% a bench player
**FIXED Nov 4 (ROADMAP A2):** `ROOKIE_W` 0.75, `ROOKIE_K` 10 (`python backtest.py rookies`). **CONFIRMED.** A rookie has no `baseline()`, so `prior()` is 40% the fringe-rotation line (26 min of replacement rates) + 60% expert. Then `ros()` only lets this season's *rates* in at `GP * MIN / (GP * MIN + SHRINK * prior_MIN)` ≈ 25% after 7 games of 32 minutes (`SHRINK` 20). Minutes move fast (`MIN_SHRINK` 3); rates do not.

Boozer, on your roster: prior 15.7 PTS, this season 17.4 in 32 min, ROS **15.8**. Wilson and Lendeborg are the same shape. This is the knob the rest-of-season backtest liked *on average* (hot starts fade). Two weeks in, the rookies who are clearly starters are low.

**Impact:** Boozer #72 by model value, Yahoo Cur #30. You are not starting him enough in your own head if you trust the table; This week also uses this line (see 4). Combined with (2), the two gaps partly cancel for Acuff (Yahoo chased him up, fringe pulled him down) and stack for Boozer (Yahoo didn't chase, fringe + slow rates both pull down).

**Fix with (2), not alone.** A rookie-only faster `SHRINK` is measurable (`python backtest.py replay` split by `base` missing). Don't ship it from one week of 2026-27.

### 4. GAP — This week uses rest-of-season lines, not the last week
**CONFIRMED.** `week_vec()` / `_pw` read `p_week`, which is `ros()` plus this week's injury lifts. `zform` (last 14 days) is only arrows and Hot & cold. A player on a heater is under-projected for *this matchup*; a cold star is over-projected.

**Impact:** the weekly lever is the one that wins you the season (ROADMAP: this week's 3 adds +4.1 win % vs +0.4–1.2 for a good trade). Using a 20-game-shrink ROS line for 2 remaining games is the wrong horizon. Boozer 17.4 vs 15.8 is ~10% on his counting stats; Acuff 26 vs 22 is similar for Umbrella.

**Fix:** `p_week` from `recent(logs, today, hl=something short)` blended with `ros()` at a this-week weight, or just `recent()` with `FORM_DAYS`. Fit on `backtest.py ahead` / a new "this week's stats vs last week's line" split. Don't use raw last-3-games (that's what `RECENT` 45 beat).

---

## Team strength and odds

### 5. Fine — category odds are still calibrated
**CONFIRMED fine.** `python backtest.py` on 2025-26, 33k matchups:

- Categories with the real schedule: log loss 0.5046. Bins sit on the diagonal (30–40% predicted won 34.8%; 80–90% won 85.9%).
- Documented 0.5601 / 0.5062 is stale by ~0.001 after M26/M27. Ignore it.
- FG% and FT% are the noisiest (log loss ~0.62); counting stats are ~0.42–0.52. That's shooting variance, not a bug.

Standings 35–58% on the real league, in the documented 37–59% band. Mathmagicians at 35.1% is a real roster: empty IL slots, Jalen Williams (out until March) and Porziņģis on the bench, Pat Spencer in Util, Caruso starting while Out. The snapshot parser kept them correctly (`IL Empty slot` × 3).

### 6. GAP — P(win the matchup) is overconfident
**FIXED Nov 5 (ROADMAP M9)** for This week: one shared factor (counting stats +, TO −, percentages 0) at `WEEK_LOAD` 0.5; real-schedule matchup log loss better in all four seasons (2025-26 0.5066 → 0.5046), 10–20% bins won 15–17% (were 17–19%). Category odds, standings, trades and waivers unchanged; an average week (One Win's season numbers) measured no better, so it stays independent there. **CONFIRMED, already M9.** Schedule-mode matchup bins: predicted 10–20% won 18.1%; 20–30% won 27.4%; 80–90% won 83.6%. Categories are independent in `match_prob()`. In a categories league this only feeds This week's "75% to win" headline, **not** standings, trades, or waivers (`_score` is the mean of category odds). Don't let it change a stream.

### 7. GAP — everyone is shrunk toward 70% availability, including your healthy stars
**CONFIRMED, by design, costly early.** `availability()` pulls toward `AVAIL_T` 0.7 with `AVAIL_K` 50 games. After 7 of 7 games a 70-GP veteran is ~76% ROS. Rostered players have played 89% of their teams' games so far; the model has them at 74%.

The backtest on 10,631 player-Mondays says the *rest of season* really is ~78.5% (chosen bias −0.7 points). So the 15-point gap vs "so far" is mostly "it's week 2" plus "stars get hurt later". Jokić at 76% avail with 6 GP is the model saying he'll miss ~1 in 4 from here, which is the league average, not Jokić.

**Impact:** season-long win % slightly pessimistic for healthy stars vs replacement (both get ~75%). Effective-value ranks barely move because the shrink is league-wide. This week already uses `fresh_plays()` (~92% for the next game) so streams are mostly fine. ROADMAP already notes weeks 1–2 run healthier.

**Don't retune `AVAIL_*` from two weeks of 2026-27.** The four-season backtest is the evidence.

### 8. Fine — playoff / title sim
Odds sum, 8 seats, 18 regular-season weeks left (this one included), playoff weeks from the snapshot's dateless rounds. Higher seed wins a tied playoff week. `_sched_week()` is what M2 shipped; `playoffs()`'s docstring still says "later weeks are average weeks" (stale, `model.py` ~1817–1821).

**Check with Martin:** Yahoo's playoff bracket. The sim *reseeds* each round. If mchc uses a fixed bracket, title odds move a little (your 16% vs Mumbai/Shanghai), not playoff-make odds.

### 9. GAP — season-long week still ignores the 10-slot cap and uses FILL 0.5
Documented. Average week = `GAMES_WEEK` 3.4 × (avail × line + (1 − avail) × 0.5 × waiver line). Daily cap costs 0.1–0.9% of games season-long. FILL is a guess (not in the backtest; those rosters never stream). **Nov 16: measured.** `python backtest.py fill`: 0.47 of 245 missed games on the real league were covered (0.36 IL move + pickup, 0.11 lineup full anyway), so 0.5 holds league-wide; by team 0.11 (Mathmagicians) to 0.93 (fatty zhou). Per-team fill is ROADMAP M31. A team that actually streams its open slot / empty IL (Mathmagicians does not) is stronger than the model vs one that doesn't. Small on *your* roster (full, 3 IL used).

---

## Injuries and teammates

### 10. Fine — current lifts are on the right NBA teams
0 cross-team lift rows of 390. 0 Yahoo-vs-stats team mismatches for rostered/FA players. Unmatched ESPN names are two-way/G-League (Veesaar, Bilodeau, …), none rostered.

### 11. GAP — ROOM sends star-sitter minutes to 10-minute guys
**CONFIRMED, by design.** Biggest lifts right now: Kobe Brown and Braden Smith +5.3–5.6 min from Haliburton; Jaylen Clark / Bones Hyland +5 min from Edwards (out until Dec 21); Bennett Stirtz from Jalen Williams (out until March). A 10-minute player has 26 minutes of room under `ROOM` 36; a 32-minute starter has 4. M25 measured letting 15–25 min sitters *hand out* minutes as worse, and left it off. The leftover is the *receivers*.

**Impact:** deep-bench FAs and end-of-rotation guys on injured teams look like streamers. If they don't actually play those minutes, This week and Waivers overstate them. `onoff()` (M13) only moves minutes for players with games this season on that team, and ONOFF_K 4 is a strong ridge after 2 weeks, so it does not fully pull this back.

### 12. ESPN return dates — not yet a bug, still M7
Of unique Out listings that have already returned: 26/35 on or before the listed date, 9 after, median 0 days late. Most Out rows are still out (far dates: Simmons/Hukporti Achilles 2027-10-01, Jalen Williams / Sharpe / Wallace March). An earlier 74% "missed" figure was counting daily archive copies and still-out players as misses. Keep M7 for ~Nov 27.

Game-day listings (`GAMEDAY` 0.92 / 0.48 / 0.10) still rest on 104 player-games (5 probable, 29 Q, 4 doubtful). M16's December refit stands.

---

## This week and streams

### 13. BUG — `/api/me` clears `matchup`, so days after the snapshot drop out of This week
**FIXED Nov 4 (ROADMAP B1):** `model.switched()` keeps the week, rebuilds only the opponent.
**CONFIRMED** (the This-week auditor's hung repro; checked in `data/league.json`: `"matchup": null`). `/api/me` does `remember(me=..., matchup=None)`. `League` then rebuilds the pairing from the season schedule **without** `from` or `totals`. `_so_far()` still reads the snapshot's `matchups` totals (Nov 2's 202 pts), but `from` defaults to **today**, so box scores between the snapshot and yesterday are not added. `game_days()` also starts at today, so those days are in neither the score nor the rest of the week.

Fine tonight (Election Day had no games; Nov 4 not in the totals yet). After one more game night without Refresh, This week's score-so-far and remaining games will both skip that night. Re-importing the snapshot, or keeping `from` / `totals` when switching teams, fixes it.

### 13b. Fine — dates, lock, IL-back, adds
Mac is MST (UTC−7). `date.today()` is the local NBA date, not UTC. Week Nov 2–8, not rolled. No games under way at audit (live.json stale is fine overnight). Name matching: **0 unmatched rostered players, 0 unmatched listed FAs.**

Start/sit, `_clears()` (rolling-waiver claim day), `_handoff()` (IL return cuts the stream), and `_reserve()` (last add for late news) match the docs. `python backtest.py news` still gives HAZARD 0.33, ONE_GAME 0.56. `gameday` still matches the shipped table.

### 14. GAP — streams assume a free agent is yours tomorrow
A player on waivers only starts from `_clears()`. A player *not* on waivers is treated as a free add tonight/tomorrow. Rolling waivers (2 days) mean a *drop you just made* isn't addable; the plan doesn't simulate the rest of the league's claims. Fine for "best stream if you get him"; it is not a FAAB/waiver-priority model.

### 15. SMALL — `/api/week` ignores Healthy only
**FIXED Nov 4 (ROADMAP A4)** for `/api/week` and `/api/lineup` (`/api/player` left as is: a card shows one player, not a pick).
`app.py` `/api/state` / trades use `fl = lg.healthy_fa()` when the toggle is on; `/api/week` and `/api/lineup` always use `lg`. Injured FAs can still show as streams. Same for `/api/player`.

---

## Trades, waivers, market

### 16. Fine — finder and builder still agree (tests + a real deal)
`test_model.py` checks search = trade on uneven, IL, open spots, chips. A real 3-for-3 (Booker + Suggs + Kessler → SGA + Bane + Wallace) JSON-serializes, parks Wallace (out until 2027-03-02, 21% avail, 29% of games left) as a low-value piece, and does not need an IL slot on Wesburn (3 empty) to "work". Net +1.3 you / +1.7 them, market they overpay 9%, Maybe. Wallace is a throw-in who sits; the deal is SGA + Bane for Booker + Kessler + a returning Suggs. Don't send it just because Strategy listed it under a FG% punt.

### 17. GAP — accept() / MARKET / PACKAGE are still guesses
Already M6. Almost every finder deal is Maybe. One real trade in the log (Tatum for Chet + Reed) went through as a Long shot. Until ~20 marked offers exist, "will they say yes" is not evidence.

### 18. SMALL — Strategy's best build is a FG% punt you should not commit to
Balanced 57.9%. FG% punt 62.0% after three trades. Pick empty, edge 0.2: the planner itself says don't. The first step (Risacher for Black +0.5) is a waiver move, not a punt.

### 19. Waivers, today
Best add: Gafford for Collins +0.6 season win %. Then a pile of +0.2 dropping Black. Black is REST (one game), form +1.7 over 4 GP, market #116 — a sharp manager keeps him. The model is ranking him as a drop because ROS value −1.80 and REST doesn't cut availability the way Out does (by design: rest is one game). Don't auto-drop him.

---

## Data and backtests

### 20. Fine — snapshots, names, ESPN stat ids
`parse_text` roster sizes, records, IL empty slots, Pre/Cur ranks, adds, schedule uniqueness (`schedule_ok`). ESPN_STAT ids still produce FGM < FGA, sensible REB/BLK for bigs. `keyed()` one row per name. No FGM > FGA, no MIN > 42, no NaN z-scores, avail in (0, 1].

### 21. SMALL — stats CSVs are per-game rounded to 1 decimal
`fetch()` writes NBA.com PerGame already rounded. Baseline FG% / low-volume STL/BLK for last season is slightly noisy. Not worth a Totals fetch unless you are refitting `baseline()`.

### 22. Backtest leakage / misfit
- **Same maths, mostly.** `projections()` / `replay()` / `mondays()` use `recent()` like the app. `lifted()` matches `had()` + `lifts()` + `priced_in()`. Playoff sim is shared. **Live diverges** by using in-season Yahoo (finding 2) and ESPN injury dates (backtest uses exact next-game returns + `RETURN_NOISE`).
- **Leakage:** `mondays()` "out" = sat last game until actual next game (perfect hindsight of the return date, then noise). Live uses ESPN's date. That's M7, not silent leakage in the variance knobs.
- **Simulated leagues** are snake-drafted, no IL, no streaming. Variance knobs transfer anyway (real standings spread matches). `SEASON_SD` / `WEEK_SD` may be a hair low because real rosters change; documented.
- **Recency docs:** shipped `MIN_SHRINK` 3 + `RECENT` 45 is *not* −2.0% in weeks 1–6 on a re-run (2022-23 +1.3%, 2025-26 −0.3% vs k_min 6 every-game-alike). Season totals −0.4 to −1.3%. Knob still reasonable; the −2.0% line in the comment is stale.
- `backtest.py ahead` was launched and produced an empty log in this audit; `news` / `gameday` / `availability` reproduced.

Trust of fitted constants: DISPERSION / SCHED_CV / PCT_NOISE **high**; PROJ_W **high on ESPN preseason, mis-applied to live Yahoo**; AVAIL_* **high for ROS, pessimistic week 1–3**; SHARE 0.5 **medium** (minutes still under when two sit); GAMEDAY **low-n**; MARKET / PACKAGE / CHASE **unfitted**.

---

## App / UI

### 23. SMALL — `live()` can overwrite a team switch
**FIXED Nov 4 (ROADMAP A4):** a generation counter.
`/api/me` writes `me` and `lg = load()`. `live()` may have started `load()` on the old file and assigns `lg = new` when it finishes. One user, rare. Fix: compare `loaded` / mtime, or a generation counter.

### 24. Fine — XSS, punt dimming, JSON
`esc()` on names, news, teams. Main stat tables use `.punted-col`. `json.dumps(state/trade/week)` succeeds (numpy scalars in `market.sum` are still JSON-safe here). `/` only serves `index.html`; API is a fixed set; bound to 127.0.0.1.

### 25. DOC — `playoffs()` docstring and a few backtest numbers are behind M2/M26/M27
**FIXED Nov 4 (ROADMAP A4).**
Not user-facing.

---

## Checked and fine (so you don't re-audit them)

- `cat_probs` FG%/FT% as ratios of summed makes/attempts; TOV inverted; banked totals add no variance.
- `lineup()` augmenting-path slot fill (matroid / greedy-by-value).
- `effective()` = floor + avail × (value − floor), not value × avail.
- `season_sim` logit shifts centered, ties half a category win.
- IL `_return()` / `_week_roster()` / open-spot streaming (M20/M21).
- Chip-last forced drops (M24); `healthy_fa()` shallow copy keeps cached team totals.
- 0 unmatched roster names; Jr/III/accents through `norm()` + `match()`.
- REST regex vs Out; every ESPN row has a return date today.
- `python test_model.py` ok.
- Lineup slots and a guard-heavy roster, season-long (Nov 16, Martin: "no space for jalen suggs today and that should affect win rate right"; scratch run on the Nov 15 snapshot, the 15 schedule weeks Nov 23–Mar 21, everyone playing). This week already has it: `lineup` sits Suggs Nov 16 ("no slot left: the open one is a C"), 48 games, 46 started. Rest of season on fatty zhou's 13 (Gafford and Washington cut): 685 games, 10 sit (1.5%), 2 of them a guard (Suggs, twice); with positions ignored 9 sit, 0 a guard. All 6 pure guards (5 slots take one: PG, SG, G, 2 Util) play on the same night 2 days of 103. League-wide (rosters with IL players in) the limit costs 0.9–6.6% of a team's games, positions 0.0–0.8% of them. All-play category share over those weeks with `_capped()` against without: fatty zhou 59.5 / 59.5 (+0.1), the biggest move John Ball −0.4. So `week`, trades and playoff odds leaving the limit out still holds; no change made.

---

## What to do next (for winning, not for a clean repo)

1. **Finding 1** — junk Yahoo rows. Small code change, moves waiver order this week. Effort `high`.
2. **Finding 4** — This week's line from a shorter window. Biggest weekly lever. Effort `xhigh`, needs a backtest split.
3. **Finding 2+3** together — freeze or decay the expert once this season is in `ros()`, and only then consider a rookie `SHRINK`. Effort `xhigh`.
4. Leave M6 / M7 / M16 / M9 as they are (waiting on data, or not a categories-league number).

Don't retune `AVAIL_*`, `SHARE`, or `GAMEDAY` from this week of 2026-27.

---

## Dec 31: do the trade numbers come true? (simulated; healed absences no longer count, shipped)

Martin: "double check as much as possible for trade value like run simulations", and on missed games "past doesn't matter only now going forward". `python docs/bt-dec31/trade_value.py` (~25 s): 34,560 random 1-1 to 3-2 trades in 96 drafted 12-team leagues, 2022-23 to 2025-26, scored the app's way on what was known that Monday, then on what every player really did the rest of the season (injuries included).

- **The size is right, a little big:** really = 0.86 x said (0.82 / 0.95 / 0.79 / 0.89 by season). Right direction 74%; 81% when it says 1+ point.

| It said (win %) | n | Really | Came out a gain |
|---|---|---|---|
| 0 to +0.5 | 2,560 | +0.19 | 53% |
| +0.5 to +1 | 2,333 | +0.66 | 62% |
| +1 to +2 | 4,284 | +1.25 | 69% |
| +2 to +4 | 5,980 | +2.50 | 82% |
| +4 and up | 3,659 | +4.78 | 94% |

One trade's result spreads +-2.6 points around that, mostly injuries.

| Squared error vs the old rule | All | 95% |
|---|---|---|
| Healed 10+ game absence at half | -0.52% | -0.83 to -0.20 |
| **Healed absence not counted (shipped)** | **-0.77%** | -1.40 to -0.09 |
| Every missed game ignored | +3.75% | +2.03 to +5.66 |
| Plain season averages | +19.43% | +15.25 to +24.30 |

- **Shipped:** `healed()` (10+ of his team's games missed in a row, 10+ played since) comes out of `availability()`'s games. Better on trades in all four seasons. `backtest.py availability` 0.0394 -> 0.0391 (two seasons better, two worse by 0.0001 and 0.0003), its bias -0.007 -> -0.002; `backtest.py` 2025-26 flat weeks log loss 0.5614 -> 0.5598, schedule weeks 0.5058 both. Not counting beats half on trades, half is steadier on availability; Martin's call.
- **A first run of the simulation said the fix made trades worse (+4%). That was the script:** players who hadn't played all season (Irving, Haliburton) were drafted as healthy. They're out of the pool now.
- **The market against real answers** (`backtest.py offers`): 31 of 43 right, but it says no too often: 25 of 25 noes, 4 of 8 yeses, 2 of 10 league trades. Treat "Long shot" as weak evidence.
- **Side effects, small:** This week's chance to play moves up 0.2 to 0.5 points for everyone pooled (`ahead`: a first game 0.938 said, 0.936 real, was 0.936), and `news` would refit `HAZARD` at 0.342 against the 0.33 in use. Left alone.
- **Martin's pending deal** (Lillard + George + Ingram for Durant + Edwards) goes +0.7 -> +0.5 win %, and hangs on Edwards's date: back Jan 18 (ESPN) +0.5, Feb 1 0.0, Feb 15 -0.3, Mar 15 -0.8, never -1.0.
- **The veto isn't modelled.** The league votes (2 days). 4 of the 10 trades managers agreed to were vetoed, both of Martin's among them: Lillard for Edwards (Nov 22), Booker for Edwards + Banchero (Nov 26). Ten trades are too few to fit a rule.

## Dec 31: does a healed long absence still count too much? (measured; shipped the same day, above)

AI GM note, Dec 31 (Martin on Ingram, 0.67: missed the Clippers' first 15, then played 16 of 18): "past absences shouldn't lower his future availability". `python docs/bt-dec31/absence.py` (2022-23 to 2025-26, players who played their team's last game, rookies out: 11,623 player-Mondays, CIs by player-season).

| Group | n (player-seasons) | Guess | Played | Gap (95%) | By season |
|---|---|---|---|---|---|
| Everyone | 11,623 (896) | 0.773 | 0.781 | -0.007 (-0.020, +0.005) | -0.033 -0.018 +0.011 +0.010 |
| Longest absence 5-9, 3 or fewer others missed | 862 (133) | 0.747 | 0.754 | -0.007 (-0.046, +0.035) | -0.001 -0.056 +0.064 -0.024 |
| Longest 10+, 3 or fewer others, back 10+ games (Ingram) | 448 (86) | 0.688 | 0.772 | **-0.084 (-0.131, -0.035)** | -0.139 -0.096 -0.061 -0.027 |
| 5+ missed, no run of 5 (the chronic pattern) | 1,235 (228) | 0.773 | 0.730 | +0.044 (+0.017, +0.071) | +0.024 +0.033 +0.050 +0.078 |

**So he's right:** the guess counts one healed absence like a chronic pattern, and has them the wrong way round (chronic absentees play less than it says).

**Fixes tried**, squared error x1000, by season (shipped 34.15 / 42.45 / 40.83 / 41.13, pooled 39.68):
- Every 10+ game absence at half: 33.18 / 42.03 / 40.62 / 41.30. Loses 2025-26.
- **Only once he's been back 10+ games ("healed"), at half: 33.54 / 42.10 / 40.69 / 41.11, pooled 39.40. Better in all four, barely in the last two.** Picking the weight on the other three seasons: 2022-23 and 2023-24 better, 2024-25 level, 2025-26 worse (41.37; it picks 0).
- Ingram would read 0.72 (from 0.67). On the Lillard + George + Ingram for Durant + Edwards trade: +0.7 win % either way.

Shipped later that day, not counted at all rather than at half (above). Not tried: a penalty for the chronic group.

## Nov 16: is availability too low for a player just back from one injury? (checked, not changed)

Martin, on Jalen Suggs (64% after missing 8 of Orlando's 12 with one injury, listed among the streams' three cheapest drops): "he js came back from injury why does it think hes worse". Replayed 2022-23 to 2025-26 like `backtest.py availability` (the 200 best each Monday who played their team's last game, rookies out: 10,284 player-Mondays), with each player's absences so far that season.

| Group | n | Guess | Played | Guess − played |
|---|---|---|---|---|
| Everyone | 10,284 | 0.775 | 0.782 | −0.007 |
| No game missed yet | 3,601 | 0.790 | 0.811 | −0.021 |
| 5+ missed, one absence | 1,368 | 0.707 | 0.742 | −0.035 |
| 5+ missed, several absences | 2,097 | 0.740 | 0.726 | +0.015 |
| 1–3 games back from a 5+ game absence | 298 | 0.674 | 0.702 | −0.028 |
| Weeks 1–6, 6+ missed in one absence, 1–2 games back (Suggs) | 36 | 0.669 | 0.744 | −0.075 |

**Verdict: a real but small lean, no fix shipped.** The last group is low in all four seasons (−0.05, −0.19, −0.05, −0.03) but is 36 player-Mondays. Counting the longest absence (5+ games) at half a game each takes the one-absence group to +0.003 and the pooled squared error from 0.0389 to 0.0386, but leave-one-season-out it wins 2022-23 and 2023-24 and loses 2024-25 (0.0402 → 0.0405) and 2025-26 (0.0410 → 0.0414), and the several-absences group goes from +0.015 to +0.029. Under the bar the other constants were held to. Suggs would read about 0.71; on fatty zhou's roster that makes him worth 5.2 win % against Collins's 5.1 and Black's 5.4, so he'd still be one of the three cheapest. Same day: `FILL` measured at 0.47 on the real league (#9, `backtest.py fill`), per-team rates left to ROADMAP M31. Rerun with 2026-27 in once the season's done; the scratch script wasn't kept (it is `mondays_played()` plus each player's runs of missed games).

## Nov 17: does a 15–25 minute player sitting lift his backup? (measured, not shipped)

**Why (Martin):** Mo Bamba (free agent, 16.6 min) played 36 min / 26 pts on Nov 15, the one game Jaxson Hayes (21.5 min, out with a knee) missed. The model gives Bamba nothing for Hayes: only regulars (`REGULAR` 25+ min) hand out minutes. M25 (Nov 4) tested spreading a 15–25 min sitter's minutes like a starter's and lost; this tested two narrower versions aimed at the like-for-like backup.

**How:** `python backtest.py backups [season]` (~15 min a season) on all four seasons, 2022-23 to 2025-26: next week's lines on full weeks (`teammates`' scoring, each team's own split on). With `REGULAR` 15: A, the rule hands out nothing (`SHARE_LOW` 0) and only each team's own split (`onoff()`) moves minutes the games show; B, `SHARE_LOW` 0.2 / 0.35 sent mostly to the most similar player (`ROLE_LOW` 2 / 4). Each with the sitter's shots handed out as now and minutes only (`USAGE_LOW` 0, `backups usage`). Groups: everyone, and the "backups" B lifts 1.5+ min a game that the shipped rule doesn't (159–287 a season: the Bamba case).

**Result (stats error, lower is better; shipped → best variant):**
- **Backups:** shipped wins on stats in all four seasons, every variant: 0.4767 → 0.4784 (A, minutes only), 0.4543 → 0.4548 (B 0.2/2), 0.5072 → 0.5089 (A), 0.4909 → 0.4933 (B 0.35/2). Their *minutes* do get better under every variant in all four (e.g. A 0.1950 → 0.1893, 0.1851 → 0.1791, 0.2043 → 0.1971, 0.2097 → 0.2094) and the shipped line runs 1.0–1.7 min short for them, but the extra minutes don't come with the stats: the backup's line is already about right on production.
- **Everyone:** minutes a hair better with A (0.1418 → 0.1417, 0.1449 → 0.1444, 0.1456 → 0.1450, 0.1513 → 0.1504), stats worse in 2022-23 and 2024-25 (0.3887 → 0.3891, 0.3946 → 0.3951), level in 2023-24, better by 0.0003 in 2025-26. B is worse than A almost everywhere, more so at 0.35 and `ROLE_LOW` 4.
- **So nothing ships and no roadmap item:** a backup does play ~1 more minute while a 15–25 min teammate sits, but fantasy stats don't follow, in any season. The switches (`ROLE_LOW`, `USAGE_LOW`, as `SHARE_LOW` / `CAP_GIVE` before them) stay in `model.py`, off. Rerun when this season's box scores are a full season (they only add 2026-27 if `backups 2026-27` is run). Bamba's 36-minute game is one game; his this-week line (18.9 min vs 16.6 season) already carries it through `recent()`.

## Nov 25: Yahoo's projection or ESPN's? (B22, measured, shipped ESPN first)

Martin asked why the model trusted Yahoo over ESPN. It had never been measured: `experts()` took Yahoo's line wherever it had a player. Yahoo's API serves no projections (`stats;type=projected_season` and four other names: 400 "Invalid type"), so since the API pulls every Yahoo line is the Nov 22 text snapshot's. ESPN's file is preseason (0 of 348 lines changed Nov 5–24).

`python backtest.py experts`, the 29 text snapshots, rest-of-season error against each player's games after (2+), paired on the same player-weeks, ± 2 SE over snapshot days:
- **Everyone (10,439):** Yahoo same day −0.0001 ± 0.0008 against ESPN; 7 days old +0.0002 ± 0.0005; 14 days old +0.0003 ± 0.0004. A tie.
- **Both project him (5,003):** −0.0007 ± 0.0014, +0.0001, −0.0000. A tie.
- **Out (O / IL slot) on the snapshot (190):** +0.0048 ± 0.0061 same day (ESPN better in 128), +0.0090 ± 0.0060 a week old (95 of 134), +0.0068 ± 0.0056 two weeks old (40 of 56). Yahoo worse: its rest-of-season totals over projected games bake the missed games in. Ingram (IL slot Nov 22): Yahoo 14.5 pts, ESPN 22.6; the model had him 27.2 min / 16.9 pts all season, now 33.0 / 21.0.
- **ESPN first, Yahoo only where ESPN has none:** ±0.0001 of ESPN everywhere. Shipped.
- **The real league** (`backtest.py league`, 132 matchups, old vs new code on the same data): category log loss 0.3762 → 0.3789, Brier 0.1155 → 0.1162; per matchup +0.0027 ± 0.0042, better in 65, worse in 67: noise. `python backtest.py` (past seasons, ESPN only) unchanged.
- **fatty zhou:** 56.8% season win either way (after the Morant claim fix below), Ingram −1.48 → −0.61. Giddey for Ingram: toss-up → accept (56.8 → 57.2%, title 18.6 → 19.3%).

Same day, a bug: `claimed()` put a no-drop claim for an Out player (Morant) on the bench, a 14th active player, so every season number counted him (60.8% instead of 56.8%, title ~32% instead of ~21%). He goes into a free IL slot now.

## Dec 15: the pick backtest (shipped three fixes, Martin's call)

**Why (Martin):** the app said Meleek Thomas over Scoot Henderson. Five agents (league, injuries, edges, factors, picks), one reviewer who reran the fixes' numbers. Reports, scripts and how to rerun: `docs/bt-dec15/`.

**Measured, no change:**
- **The #1 pickup helps but isn't sharp at the top.** Real league, 238 picks: +0.16 categories / +3.7 win points a week against no move, but no better than #2 to #10 (+0.005 to +0.017, every interval includes 0). Five seasons x 2 seeds, 12,000 team-weeks: #1 beats no move by +2.81 share points (+0.27 real categories) and beats every form / minutes / games picker by 0.9-1.8 share points in 5 of 5 (closest: season or 14-day average x games left); on the untouched 2026-27 (1,080) +2.77 and +1.2 to +2.0. #1 beats #2 by +0.31 (+0.04 real categories); under a 0.3 point gap it's 50.5-53.7%, a coin flip. One tie-breaker of about 20 held out, the line with the last 3 games' minutes, +0.05 [+0.02, +0.09] at width 0.3 (up in 4 of 5 seasons); put into the line itself it gave +0.018 [−0.014, +0.049], not proven. It is not the same formula as WEEK_MIN (0.3 of raw minutes, everyone, against 0.4 net of lifts, fringe only).
- **Odds are fair:** 69,000 simulated matchups over five seasons, favourites −0.2 points (−0.7 to +0.3). Losing at 61 / 64 / 70% is a 1-in-24 run, no lean found. Win % "after the plan" ignores the opponent's adds: ~5 points high at a week's first call.
- **Timing (7-day weeks):** against the planner, adding at once costs 0.23 categories; waiting to Wed / Thu / Fri 0.06 / 0.11 / 0.19. **S1 (keep 2 adds for week 2) not confirmed:** +0.013 (−0.006 to +0.034), 2 of 5 seasons.
- **Factors:** for the top 156, 46 factors together move error −0.03% (−0.16 to +0.10): the model is at its limit there.

**Shipped (commit 3c6fd80, docs/MODEL.md 3 and 5):**
- Cut for a player back by category odds, not z-scores; two stuck players get two drops. Season gap to the best cut 0.128 → 0.061 (all teams), 0.098 → 0.009 (yours).
- A doubtful player's next games wait (`LISTED_LATE` doubtful 0.55): played 35-46% next game vs the old ~73%. Changed 6 picks on 47 real mornings (2 better, 4 worse): too few to read; corrects the chances, not shown to improve picks.
- Fringe This week minutes 0.4 toward the last 3 games net of lifts: −6.6% minutes error, every season.
- Together: `test_model.py` ok; calibration identical (rerun Dec 15 on main, line for line); real league log loss 0.3785 → 0.3776, Brier 0.1161 → 0.1157, categories 243.5 → 245.5 / 324, matchups 26 → 25 / 36; standings 37.1-60.4%; your title / this week 24.6 / 96.3 → 23.2 / 96.4. Guard: one jump (McGowens, coach's DNP) fixed with a "sat" cause.
- **The shipped code's picks, replayed Dec 16** (real `League`, the same 6,000 team-weeks under old and new code, plus 540 of 2026-27): level. All fixes: #1 changes in 21% of cases, +0.039 share points [−0.008, +0.084], real categories −0.004 [−0.012, +0.004]. `WEEK_MIN` alone does nearly all the changing (20%) and is neutral: +0.026 [−0.022, +0.069], real categories −0.008 [−0.016, −0.000], 2026-27 +0.011 [−0.005, +0.028]. Without it: #1 changes in 3%, +0.013 [−0.003, +0.028], real categories +0.004 [+0.001, +0.008]. **So WEEK_MIN makes minutes more accurate, not picks better.**
- **Second review, Dec 16:** picks claims recomputed on separate code (same numbers), factors rerun on the rebuilt tables (minutes +6.61%, value +0.69%, 5 of 5), `backtest.py league` rerun on main (0.3776).
- Turner into the open IL slot, no drop (reviewer's brute force): title +2 to +3 points, season +0.5.

**Not shipped / not checked:** `GAMEDAY` questionable 0.48 → 0.54-0.56 (counted, not replayed). `GAMEDAY` is the one left.

## Dec 21: streams, the four open holes (one bug fixed, no rule changed)

**Why (Martin):** "i wanna run a good workflow to check everything and make sure streams are as good as possible". Scripts: `docs/bt-dec21/`.

1. **FG% in a bigger role (Bitadze note): it doesn't fall.** `roles.py`, 2022-23 to 2025-26: players lifted 4+ minutes by a teammate's absence shot −0.32 ±0.37 points against their line (3,151 player-weeks), 2-4 minutes +0.02 ±0.34, unlifted +0.27 ±0.16; high-FG% players (56%+) lifted 4+: +1.01 ±1.70. No change.
2. **Minutes from a teammate who's back (Bassey note): already taken out.** `had()` nets them; `net.py`: netting all of it (shipped) has the lowest stats error of 7 shares in every season (half: +0.66%, none: +1.93%, all weeks), and a player with 1+ such minutes whose teammate is back lands +0.16 min from his line. Half netted looked better on minutes in full weeks only: that's the healthy-week selection, not the rule. No change.
3. **"Will be re-evaluated" dates (Boozer note): later, but not proven.** `backtest.py returns` (new last lines): on each date's last feed they played by game 1 / 2 / 3 / 4 14 / 32 / 37 / 40% of the time (21 players) against 38 / 50 / 54 / 59%; q 0.75 (90% 0.58-0.86) against 0.50. Held out by player over every feed (`reeval_cv.py`, 25 players) its own q does no better than 0.62: −0.045 a row (90% −0.111 to +0.012), better for 13 of 25. Not shipped; rerun as dates pile up. Boozer himself was listed questionable for Dec 21, the date ESPN gave.
4. **B24, Play for on the real `_week_plan()`:** `playfor.py`, the real `League` rebuilt each morning, 1,200 team-weeks / 100 weeks, 2021-22 to 2025-26, real positions and injury reports, lineups replanned daily, no streams, a neutral opponent who starts everyone (`playfor_out.txt`). Against starting everyone, ±95% clustered by week:

   | From Friday, a change must gain | sits | category won | all categories | matchup |
   |---|---|---|---|---|
   | FG% > 0 (shipped) | 11.1 | +13.1 ±2.0 | −1.53 | −39.9 |
   | FG% > 1 point | 4.8 | +12.0 ±1.8 | −0.69 | -19.4 |
   | FG% > 2 | 2.0 | +6.1 ±1.3 | −0.30 | -9.5 |
   | FG% > 3 | 0.8 | +3.3 ±1.1 | −0.12 | −3.8 |
   | FT% > 0 | 10.7 | +12.0 ±2.0 | −1.39 | −35.8 |
   | FT% > 2 | 1.6 | +7.2 ±1.5 | −0.23 | -6.6 |
   | TO > 0 | 11.2 | +44.9 ±2.2 | −1.75 | −41.8 |

   Every season positive for each. FG% close on Friday (425 weeks): > 0 +22.6, > 1 +22.4, > 2 +11.8. So the sits work, the ones under 1 point of FG% add nothing measurable, and it's only for a week where the other categories are decided. The code is unchanged (it does what's asked); the gm skill now says both.
   **Normal Start / sit** (every category): +0.025 ±0.018 categories a week over starting the best per-game values, matchups −0.1 ±0.7, 1.0 sit a week; making only changes worth 0.3+ points: +0.023 ±0.011 on 0.3 sits, up in 5 of 5 seasons. So two thirds of its sits do nothing. Not shipped, Martin's call.

**Bug fixed:** `cat_probs()` gave NaN for FG% / FT% when a side had a rounding error below zero shots left (-1e-13: Play for with everyone sat), and the lineup search could take NaN as its best. Shots left are now at least 0 (test_model).

**Regression:** calibration line for line the same; `backtest.py stream` keeps its order (planner +0.843 ±0.028 categories vs none, 69.7% won; target 66.6, games 60.4). Nov 23 had the planner at 71.0%; not isolated which of the changes since moved it.

## Dec 23: Start / sit ignored the lineup set on Yahoo (fixed)

**Martin:** "im not sitting podz?? ... everyone is in the wrong order". The pull was right (Podziemski PG; Black, Collins and Barlow benched). Start / sit started from per-game value, took any gain over 0.0001 points (Collins in for Podziemski, shown as 0.0%), and gave out the slots from scratch. Now today starts from the Yahoo lineup, a change needs 0.3 points (the floor B24 measured on Dec 21, left open then; used for today only), and players keep their Yahoo slots. On the Dec 23 pull: all 10 slots and the bench equal Yahoo's, no change suggested, every other number in `model.py week` the same. `test_model.py` ok.

**Found on the way (guard, 5 RAMP SKIP on the Dec 23 pull, the same on the old code):** `_ramp` only covered 15+ minute lines, so Joshua Jefferson, Mogbo and Pierre jumped up to 28% when their line crossed 15. Box scores 2022-23 to 2025-26: players at 5-15 minutes come back short too (first game back 0.67-0.98 of normal after 1-20 missed), and `RAMP` on them cuts the squared error 1.2-1.5% (95% 1.0 to 1.8, 8,214 games, better in 4 of 4 seasons). Cutoff dropped; `backtest.py` calibration still on the diagonal.
Not changed: a player back from a long absence who plays, sits one and returns restarts on the short ramp (Cormac Ryan, Jalen Wilson: 0.72 to 0.96). Keeping the lower of the two ramps: error about -0.5% (95% -1.9 to +1.0, 1,876 games), 2.6% worse after 21+ missed. `backtest.py jumps` now tags that change "sat" instead of RAMP SKIP; one with no missed game is still flagged.

## Dec 27: Start / sit listed a player Martin didn't have and filled slots that hurt (fixed)

**Martin:** "why does it keep telling me to sit jaxson hayes when i dont have him???", "shouldnt i be only focused on fg rn cause im basically guaranteed to win everything else", "whys it telling me to start jalen suggs". He was right on all three. (1) The lineups ran on the add plan's roster (Nov 17). (2) `_week_plan()` filled today's empty slots before testing anything. Last day vs Umbrella Corp, turnovers lost and every other category 99%+ except FG%: his lineup as set (Ball and Suggs benched) wins FG% 80.2%, with both started 77.0%. Every lineup possible that day scored: the best was 0.03 points of the week above his. (3) `roster_check()` flagged the empty slot whatever it did to the odds. (4) `_counted()` would have credited benched players' live stats to a slot left empty on purpose.

**Checked:** `test_model.py` ok with new cases for each; `backtest.py rosters` 35 snapshots, 182 scenarios: the same 3 problems before and after, all on the Dec 27 pull with an IL player marked healthy: the audit's own mistake, not the app's (11 active for 13 spots, so one is still open once he's in; it assumed one open spot). Rule fixed, 0 problems. Browser at 1280 px and 390 px, no console errors. Hayes into the open spot with Ball and Suggs still benched: FG% 80.2 -> 83.3%.

**Picker (same day):** `try_lineup()`'s best option equals Start / sit's lineup on every day of the Dec 23 replay and today; a tap changes the odds by what the row said (test_model). **Guard:** `jumps` had 2 UNEXPLAINED on old and new code alike (LeBron, Shamet Dec 25: due back that day, pulled 11 PM with the game tipped and both still out, so their next game goes 46% to 28%, rightly). Named "missed his return game"; only those 2 needed it. 0 to look at.

**Overview counted a lineup Martin hadn't set (same day, fixed):** its projected final filled all 10 slots while he had 7 starting. Before / after on the 3:47 PM pull: FG% 45.0 / 45.2 (81.7% / 85.7% to win it), 3PM 74 / 67, PTS 708 / 658, REB 261 / 247, AST 196 / 179, TO 106 / 99. `try_lineup()` with every day on "full" equals the old headline to 0.2 on all nine categories (test_model). Untested: whether the actual-lineup odds are better calibrated than the filled-slots ones; no replay of set lineups does that yet.

**Benched at 3:56, counted as started at 4:00 (same day, fixed):** the empty-slot rule (AUDIT's `lineups` replays, all on pulls hours before tip) put Suggs and Black in Martin's 3 empty slots the minute they tipped, until the next pull. A pull within `SET_MIN` (30) minutes of a tip now stands. The 30 is two pulls of 15, picked by hand, not fitted.

**Not changed:** the add plan and the headline odds still assume your best per-game lineup, so they show FG% 77% (80% with Hayes) where Start / sit's lineup gives about 80% (83%).

## Dec 28: Streams offered 0 or 1 add of 4 (fixed)

**Martin:** "why does it only let me check between 0 adn 1 adds??" With Ingram and Collins healthy in IL slots and 12 active of 13, `_fills()` saw an open spot that was really theirs. So Best add combos opened with a no-drop add Yahoo would refuse, its paths had no key (no count could be picked), counts 2 to 4 only came with the deep search, and `/api/week` took 19 s (333 season simulations for Who to drop). `_fills()` now counts stuck players first, open-spot paths have keys, and the page shows every count.

**Measured** on the real league: This week 19.7 -> 1.7 s, the deep search 5 to 9 s, a pick 0.7 s in the browser. Every path the deep search returned on the 1:01 PM pull was the plan once picked, at the same win % (0 to 4 adds: 81.9, 83.7, 84.4, 86.2, 86.7%). `test_model.py`: every open-spot path, quick and deep, by key and by count; a stuck player leaves no fill.

**Not changed:** "our pick" is still the quick search's (no adds that day) where the deep search preferred 3; the page now names that one beside it. The 0.3 chance of losing a dropped player you mean to claim back is 6 of 20 past claims, a small sample.

**The IL swap was counted but not shown (same day, fixed):** Martin: "does this even account for the fact that i have an extra player in il i needa take off??" The odds had Collins in and Hayes out all along. But Streams didn't say it, and Hayes still filled one of the 3 drop spots though dropping him again gives nothing. With Reed in his place (1:45 PM pull), 0 to 4 adds: 82.6, 84.4, 85.1, 86.9, 86.8%.

**Streams' text cut to a picture (same day):** Martin: "thsi is so hard to see". The IL move is a band with both faces and a menu for who to drop; picking one rebuilds the week (about 4 s alone, up to 12 s in back-to-back changes; the face changes at once). A search nobody waits for any more now stops (`League.quit`). Checked at 1280 px and 390 px, light and dark: no sideways scroll, the adds picker doesn't move, 0 console errors on desktop.

## Dec 28: the opponent menu put next week's opponent into this week (fixed)

**Martin:** "on the matchup overview i can pick my opponents but why does it show stats for this week? shouldnt it show for the week i actually face them?" Picking Shanghai Sharks (week 11) saved them as week 10's opponent, so the score, streams and lineups ran against the wrong team, and `yahoo.week_of()` kept the pick through every pull. Now Overview has a Week menu (this week, then each week of the real schedule with its opponent, on `weeks_ahead()`), nothing is saved, and Yahoo's opponent always wins. `test_model.py` covers both; browser at 1280 and 390 px, 0 console errors. A later week showed the score only (fixed the next day, below).

**Dec 29, a later week in full, and picks that didn't take.** Martin: "cant even see their games or any other info?? and also first click doesnt work". (1) `League.week_days()` adds each day's games and lineups for both sides and each player's games, expected starts and totals; its last day equals the week's own odds on all 10 later weeks of the live league (about 0.02 s a week). Picking starters and adds stays this week's. (2) The page redrew itself 6 times in its first 5 s and replaced the open menu each time, so the pick was lost. A redraw now waits while any dropdown is open (`S.picking`): opened while loading, held 7 s, the pick showed in 41 ms. Simulated events in Edge, not a real mouse on the native menu. 1280 px light and 390 px dark: no sideways scroll. Known limit: players back from IL are listed next to whoever they'd replace, so a full day can show both.

**Dec 29, the guard caught a waived player.** Wesburn incident's season win % moved 2.5 points on the day's pull: DeRozan was waived and the model had them keep him, at 0 games, all season. First case in 37 snapshots. A player like that on another team now leaves an open spot (docs/MODEL.md): 38.3 -> 41.5%, every other team within 0.4.

## Jan 2: whole-app checks the night of Jan 1-2

**Martin:** "FULL testing so youre 1000% sure there wont be like bugs and stuff and you can confirm with the yahoo api?" What was checked, against what, and what came out. The whole-season replay has its own entry below.

**Against Yahoo's own numbers.** Finished weeks 5 to 9, 30 matchups: 0 wrong scores (`docs/bt-jan2/yahoo_truth.py`; weeks 1 to 4 aren't stored). Every pull's week-to-date totals, 372 team totals: 318 exact in all 11 stats; off by 5+ points only in three pulls (`docs/bt-jan2/pull_truth.py`). One was Yahoo's own mistake: at 11:58 PM on Dec 11 its live totals were 7 to 22 points too high for five teams, and right again by the next day's pull. 30 game nights rebuilt live from box scores on the evening before's score, 360 team-nights: 89% land on Yahoo's points exactly, 98% within 15; the big misses are starting slots left empty on purpose, which a pull set at 2 PM has the app fill, and the nights after that Yahoo mistake.

**Fuzzed** (`docs/bt-jan2/fuzz/`). ~270 changed rosters on 41 real pulls: eight bugs, all fixed (docs/MODEL.md, `80cd0fa`). Trades: 840 rosters after a deal within the limits, no player twice, 350 finder deals equal to the trade page. Live nights at four moments each (120): every page loads, no impossible number, no planned move on a player whose game had tipped. 0 problems in both.

**Refits.** Return dates on 1,490 of ESPN's past predictions (`b663868`); questionable 48% to 55% and doubtful 10% to 5% on 10,689 listings, better in all five seasons (`9d35f6d`); opening week, 213 games called 74% where 98% played (`957f252`). Healthy but benched players, called about 75% however long they'd sat and really 53% down to 5%: capped, and this season's log loss on them goes 0.807 to 0.589 (1,538 games, not in the fit).

**Looked at, left alone:** a player Yahoo tags O that ESPN doesn't list still counts at about 95%. It happened 7 times in the 41 pulls, whole league, and 3 of the 7 played: too few for a rule, so check the tag yourself when you see one. A claim on top of four used adds reads "5 of 4", and offers no more adds, as it should.

**Still untested:** AI GM chat answers; tonight's in-or-out page under fuzz; points leagues; waiver claims lost to another team; the trade votes.

## Jan 2: five whole seasons played blind (S10)

**Martin:** "simulate an actual full league and mock drafts with past adps and teams and then try to win using your model on a team and simulate full data without knowing the outcome". `fullseason.py`: a 12-team draft on that October's draft list, then every day to the final, 2021-22 to 2025-26, all 12 draft seats. Each morning the engine sees only box scores to the day before, ESPN's preseason lines and the NBA's own injury report. Scrambling every box score from Nov 20 on changes no move before it. Each seat below is a full season; per seat in `docs/bt-jan2/fullseason_results.csv`.

| Who plays your seat | Seasons | Average finish | 1st in the season | Top 4 | Titles | Categories won | Weeks won |
|---|---|---|---|---|---|---|---|
| Simple rules like the rivals', 4 adds a week | 60 | 5.4 | 10 | 25 | 8 | 52.5% | 56% |
| The model, same rivals | 60 | 1.8 | 38 | 58 | 20 | 62.5% | 75% |
| The model, tougher rivals | 60 | 3.9 | 21 | 35 | 12 | 56.0% | 62% |

Luck alone gives 5 titles in 60. The model finished above the simple rules from the same seat 48 times, below once. Tougher rivals price players with the model's own season line, use every add and never miss a day. Crashes 0, broken roster rules 0, in all 120 model seasons. Four seats replayed after the benched-player fix: same or better records, clean.

**The odds.** Called on the week's first day, before its adds: categories 53.2% called, 62.3% won (tougher league 51.0% and 55.9%); weeks 56.9% and 74.0% (52.3% and 61.7%). They run low in every band but the top one. The likely reason is that they count no adds the seat goes on to make, and the gap is smaller against rivals who add too; how much is the adds wasn't separated. Chance to play: 98.0% called, 99.3% played; questionable 50% and 52%.

**What it isn't.** The rivals are code, not people: no trades, no waiver claims, no grudges. An AI manager would already know how these seasons ended, so none was used. Real return dates by day aren't archived, so each is drawn from ESPN's real misses. 2024-25 drafts on ESPN's preseason order (no list found) and 2021-22's list is from a week into the season. Some of the model's constants were fitted on these same seasons. Seats in one season share its injuries, so 60 is fewer than 60 independent seasons. It shows the daily advice beats simple managing; it doesn't say what the title odds are in the real league.
