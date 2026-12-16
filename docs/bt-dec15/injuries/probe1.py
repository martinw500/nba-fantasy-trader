import json, time, model
t=time.time()
lg=model.replay('snapshots/yahoo-2026-12-15.json'); print('replay', time.time()-t, lg.today, lg.week_end, lg.snap.get('pulled'))
k=lg.find('Damian Lillard')
print(lg.inj[k], lg.gameday.get(k), 'late', lg._late(k), 'rate_week', lg._rw[k], 'fresh', k in lg.fresh, 'days', lg.game_days(k, lg.week_end), 'backday', lg._back_day(k))
print([(d, round(lg._plays(k,d),3), round(float(lg._ramp.get((k,d),1)),2)) for d in lg.game_days(k,lg.week_end)])
s=lg.find('Scoot Henderson')
print(lg.lift.xs(s,level='key')[['MIN','PTS','AST']].round(2))
print('p_week MIN', round(lg.p_week.at[s,'MIN'],2), 'boost', lg._boost(lg.week_end).loc[s,['MIN','PTS']].round(2).to_dict() if s in lg._boost(lg.week_end).index else None)
