"""The same on this season's pulls, through League itself: unlisted, untagged players who sat their team's last game, the chance This week gives their next game against what happened."""
import sys; sys.argv = ['x', 'live', '0', '0']; sys.path.insert(0, 'docs/bt-jan2/fuzz')
from live_trade import *
import pandas as pd, numpy as np
g = model.gamelogs(model.CUR, 1e9); g['d'] = g.GAME_DATE.dt.strftime('%Y-%m-%d'); pl = set(zip(g.key, g.d)); end = g.d.max(); td = {t: sorted(x.d.unique()) for t, x in g.groupby('TEAM_ABBREVIATION')}; R = []
for d in DAYS:
    l = build(d); lt = l.logs.sort_values('GAME_DATE').groupby('key').last(); own = {k: t for t, ks in l.rosters.items() for k in ks}
    for k in l.p.index:
        if k in l.fresh or k in l.inj or l.meta.get(k, {}).get('status') or k not in lt.index: continue
        t = l.nba.get(k); nx = next((y for y in l.sched.get(t, ()) if y >= l.today), None)
        if not nx or nx > end or lt.at[k, 'TEAM_ABBREVIATION'] != t: continue
        run = sum(lt.at[k, 'GAME_DATE'].strftime('%Y-%m-%d') < y < l.today for y in td.get(t, ()))
        R.append((d, k, nx, run, l.p.at[k, 'MIN'], float(l.rate_week[k]), (k, nx) in pl, k in own))
x = pd.DataFrame(R, columns='pull key game run min said played owned'.split()).drop_duplicates(['key', 'game'], keep='last'); x['r'] = pd.cut(x.run, [0, 1, 2, 4, 9, 99])
for n, z in (('15+ minutes', x[x['min'] >= 15]), ('under 15', x[x['min'] < 15]), ('rostered', x[x.owned])): print(n, '\n', z.groupby('r', observed=True).agg(n=('played', 'size'), said=('said', 'mean'), played=('played', 'mean')).round(2).to_string())


T = lambda r: next(p for n, p in {1: .53, 2: .44, 4: .37, 9: .20, 999: .10}.items() if r <= n); L = lambda p, y: float(-np.log(np.where(y, p, 1 - p)).mean())
for n, z in (('all', x), ('15+', x[x['min'] >= 15])): print(n, len(z), 'log loss as said', round(L(z.said, z.played), 4), '| capped by games sat', round(L(np.minimum(z.said, z.run.map(T)), z.played), 4))
