"""real_today.py <model folder>: the real league on Dec 15 from the cached files (no network): This week's adds, and unlisted players who sat."""
import json, sys
sys.path.insert(0, sys.argv[1])
import model
model._cached = lambda cache, hours, get, force=False: json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
model.scores = lambda force=False: {}
f, g = model.fetch, model.gamelogs
model.fetch, model.gamelogs = lambda s, max_age_hours=None: f(s), lambda s=model.CUR, h=None: g(s)
model.log_checks = lambda lg: None
lg = model.load(what=json.load(open(model.DATA / "whatif.json")) if "what" in sys.argv else None)
w = lg.this_week(limit=12)
print(w["opponent"], w["win"], w["drops"])
for x in w["streams"]:
    k = lg.find(x["name"])
    print(f"{x['name']:<24}{x['drop']:<20}{x['day']} gain {x['gain']} win {x['win']} games {x['games']} chance next {lg._plays(k, (lg.game_days(k, lg.week_end) or ['9999'])[0]) if lg.game_days(k, lg.week_end) else 0:.2f} fresh {k in lg.fresh} line {lg.p_week.at[k, 'MIN']:.1f} min status {lg.meta[k].get('status')}")
n = [k for k in lg.fa if k not in lg.fresh and k not in lg.inj and lg.p.at[k, "GP_CUR"] > 0]
print("free agents who sat their last game unlisted:", len(n), "mean chance", round(float(lg.rate_week[n].mean()), 3))
