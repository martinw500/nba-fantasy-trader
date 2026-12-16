# The pick itself: does This week's #1 free agent really help most?

STATUS (Dec 15, final): 2021-22 to 2025-26, seeds 0 and 1 (12,000 team-weeks, 598 days, 95 NBA weeks), plus the untouched 2026-27
test (1,080 team-weeks, 45 days). Built on main before the Dec 15 fixes. Full output: report_full.txt (`bt_picks_report.py`).

Units. **Share pt** = 1 point of the share of categories won, the app's own `gain`: 1 share pt = 0.09 categories a week = about 2.4
points of matchup win %. "Came true" = the same odds maths with the pickup's and the drop's REAL box scores put in (it has much less
luck in it than win/loss); "real cats" = categories actually won, no model in it. Intervals are 95%, whole NBA weeks resampled.

## 1. Verdict
1. Yes. #1 beats every simple way of picking (form, minutes, season average, most games) by 0.9 to 1.8 share pts, about half of what a pickup is worth, in every season, and on 2026-27 (+1.2 to +2.0).
2. #1 really is better than #2 to #10, but by little: +0.31 share pts, +0.04 categories a week over #2 (2026-27: +0.25, +0.01). Under a 0.3 pt gap it's a coin flip (50.5 / 52.9 / 53.7% by 0.1 band), so show those as a tie.
3. Tie-breakers: the ones a manager can see (form, games, later value, "just back") don't beat the model's order. One of about 20 does, held out: the line with the last 3 games' minutes, +0.05 [+0.02, +0.09] at width 0.3, up in 4 of 5 seasons. Put into the line itself it is +0.018 [-0.014, +0.049], not proven, and the shipped WEEK_MIN (another formula) replayed as neutral (compare_out.txt).

## 2. Every question
(five seasons x 2 seeds; 2026-27 never fitted)

| Question | n | Effect | 95% | 2026-27 | Held in | Verdict |
|---|---|---|---|---|---|---|
| #1 vs no move | 12,000 | +2.81 share pts, +0.27 real cats, +6.9 real matchups per 100 | 2.68 to 2.94 | +2.77 | 5 of 5 | real |
| #1 vs last 3 games / 7 / 14 days | 12,000 | +1.47 / +1.57 / +1.43 | 1.2 to 1.75 | +1.87 / +1.97 / +1.85 | 5 of 5 | real |
| #1 vs minutes / season average / most games | 12,000 | +1.18 / +1.35 / +1.27 | 1.0 to 1.5 | +1.19 / +1.75 / +1.19 | 5 of 5 | real |
| #1 vs stream mode's simpler model | 12,000 | +0.22 | 0.15 to 0.29 | +0.00 | 3 of 5 | small |
| #1 vs #2 | 12,000 | +0.31, +0.04 real cats | 0.24 to 0.38 | +0.25, +0.01 | 5 of 5 | real, small |
| #1 vs #5 | 12,000 | +0.75 | 0.65 to 0.86 | +0.77 | 5 of 5 | real |
| Tie-breaker: last-3 minutes line, width 0.2 / 0.3 / 0.5 / 1.0 | 5,795-11,357 | +0.09 / +0.05 / +0.02 / +0.03 held out | | | 4 of 5 at 0.3 | small; not proven in the line itself |
| Matchup pick vs category pick | 12,000 | +0.17 win pts, -0.13 share pts, -0.017 real cats | 0.11 to 0.22 | +0.13 | | real, tiny |
