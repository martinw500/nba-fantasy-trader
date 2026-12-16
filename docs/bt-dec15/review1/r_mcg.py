from rv import *
for f in ("yahoo-2026-12-10.json", "yahoo-2026-12-11.json"):
    lg = M.replay(M.SNAPS / f); k = lg.find("Bryce McGowens")
    print(M.__file__.split("/")[-2], f, "today", lg.today, "team", lg.nba.get(k), "inj", lg.inj.get(k), "gameday", lg.gameday.get(k),
          "rate %.3f rate_week %.3f" % (lg.rate[k], lg.rate_week[k]), "fresh", k in lg.fresh, "days", lg.game_days(k, lg.week_end),
          "pweek MIN %.1f" % lg.p_week.at[k, "MIN"], "ramp", {d: lg._ramp.get((k, d)) for d in lg.game_days(k, lg.week_end)}, "plays", {d: round(lg._plays(k, d), 3) for d in lg.game_days(k, lg.week_end)})
