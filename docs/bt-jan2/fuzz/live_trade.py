"""Jan 2: what fuzz.py left out. python docs/bt-jan2/fuzz/live_trade.py trades|live SEED0 SEED1
trades: random deals on real pulls (roster limits, whole numbers add up, search() agrees with trade(), no crash, no NaN).
live:   a pull's own night played from the real box scores (not tipped, half time, final): every page, locked players never
        moved, and the final live score against what Yahoo's next-morning pull really says."""
import sys; sys.path.insert(0, 'docs/bt-jan2/fuzz')
from h import *
import math, random, traceback, collections
DAYS = [f.stem[-10:] for f in sorted(pathlib.Path('snapshots').glob('yahoo-2*.json'))]
BAD = collections.Counter(); SHOW = {}
def bad(kind, *a):
    BAD[kind] += 1; SHOW.setdefault(kind, []).append(a)
def nans(x, path=''):
    if isinstance(x, dict):
        for k, v in x.items(): yield from nans(v, f'{path}.{k}')
    elif isinstance(x, (list, tuple)):
        for i, v in enumerate(x): yield from nans(v, f'{path}[]')
    elif isinstance(x, float) and not math.isfinite(x): yield path
def run(kind, who, f, *a, **k):
    try: r = q(f, *a, **k)
    except Exception as e:
        bad(f'{kind} crash {type(e).__name__}', who, str(e)[:150], traceback.extract_tb(e.__traceback__)[-1].lineno); return None
    for p in set(nans(r)): bad(f'{kind} NaN', who, p)
    return r
def box_on(day):
    g = model.gamelogs(model.CUR, 1e9); g = g[g.GAME_DATE == day]; games = {}
    for gid, x in g.groupby('GAME_ID'):
        t = [model.TRICODE.get(z, z) for z in x.TEAM_ABBREVIATION.unique()]
        if len(t) == 2: games[str(gid).zfill(10)] = (t, x)
    return games
def live_at(day, stage, rng):
    """stage 0 none tipped, 1 half the games at half time, 2 all at half time, 3 all final"""
    out = {}; d1 = d_(day, 1)
    for i, (gid, (t, x)) in enumerate(sorted(box_on(day).items())):
        st = 1 if stage == 0 or (stage == 1 and i % 2) else 3 if stage == 3 else 2; f = 1 if st == 3 else .5
        pl = {r.PLAYER_NAME: {'team': model.TRICODE.get(r.TEAM_ABBREVIATION, r.TEAM_ABBREVIATION), 'played': True, 'sat': False, **{c: int(getattr(r, c) * f) for c in model.RAW}} for r in x.itertuples()}
        out[gid] = {'date': day, 'tip': f'{d1}T00:00:00Z', 'status': st, 'teams': t, **({'box': st, 'players': pl, 'period': 2 if st == 2 else 4, 'clock': 'PT00M00.00S', 'at': f'{d1}T01:30:00+00:00'} if st > 1 else {})}
    return {'games': out}
def night(day, stage, rng, mut=None):
    L = model.League; before = read(d_(day, -1))  # the pull is from after the games: put the evening before's score back on it
    tb = {t: x for pr in before.get('matchups', ()) for t, x in pr.get('totals', {}).items()}
    now = datetime.fromisoformat(day + 'T20:00:00+00:00') if stage == 0 else datetime.fromisoformat(d_(day, 1) + ('T01:30:00+00:00' if stage < 3 else 'T07:00:00+00:00'))
    lv = live_at(day, stage, rng); 
    def sub(snap, *a, **k):
        snap = copy.deepcopy(snap); m = snap['matchup']; m['held'] = {'day': day, 'teams': [], 'left': {}}; snap['pulled'] = day + 'T14:00:00-07:00'
        for pr in [*snap.get('matchups', ()), m]:
            for t in pr.get('totals', {}): pr['totals'][t] = copy.deepcopy(tb[t])
        return L(snap, *a, **{**k, 'live': lv, 'now': now})
    model.League = sub
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()): return model.replay(pathlib.Path(f'snapshots/yahoo-{day}.json')), lv
    finally: model.League = L
def trades(seed):
    rng = random.Random(seed); day = rng.choice(DAYS); l = build(day); me = l.me; n0 = lambda L, t: len([k for k in L.rosters[t] if k not in L.il[t]])
    for _ in range(12):
        o = rng.choice([t for t in l.rosters if t != me]); a, b = rng.choice([(1, 1), (2, 1), (1, 2), (2, 2), (3, 1), (1, 3), (3, 2)])
        g, h = rng.sample(sorted(l.rosters[me]), a), rng.sample(sorted(l.rosters[o]), b); who = (seed, day, l.names(g), l.names(h)); free = rng.random() < .5
        r = run('trade', who, l.trade, l.names(g), l.names(h), free=free)
        if not r: continue
        for s, t in (('you', me), ('them', o)):
            for c, v in r['cats_detail'].items():
                if not all(0 <= x <= 100 for x in v[s]['odds']): bad('trade odds outside 0-100', who, c, v[s]['odds'])
        for key, t in (('you', me), ('them', o)):
            BAD['(rosters checked)'] += 1; R = [p for p in r['roster_after'][key] if p.get('move') != 'drop']; act = [p for p in R if not p['il']]
            if R and (len(act) > max(l.snap['settings']['roster'], n0(l, t)) or len(R) - len(act) > max(l.il_n, len(l.il[t]))): bad('trade leaves too many players', who, key, len(act), len(R) - len(act))
            if len({p['name'] for p in R}) != len(R): bad('trade lists a player twice', who, key)
            sent, got = (g, h) if t == me else (h, g)
            if R and set(l.names(sent)) & {p['name'] for p in R}: bad('sent player still on roster', who, key)
        if r.get('unit') != 'value' and r.get('verdict') == 'accept' and r['net'] < 0: bad('accepts a loss', who, r['net'])
    tier = rng.choice(list(model.TIERS)); res = run('search', (seed, day, tier), l.search, tier=tier, size=2, limit=5)
    for x in (res if isinstance(res, list) else (res or {}).get('deals', (res or {}).get('results', [])))[:5]:
        nm = lambda v: [p if isinstance(p, str) else p['name'] for p in v]
        r = run('trade', (seed, day, 'from search'), l.trade, nm(x['give']), nm(x['get'])); z = x.get('net', x.get('gain'))
        BAD['(deals compared)'] += 1
        if r and z is not None and abs(r['net'] - z) > .15: bad('search and trade disagree', (seed, day, tier), nm(x['give']), nm(x['get']), z, r['net'])
def live(seed):
    rng = random.Random(seed); day = DAYS[seed % len(DAYS)]
    if not box_on(day) or d_(day, -1) not in DAYS or read(day)['from'] != day or read(d_(day, -1))['from'] != d_(day, -1): return
    wk = lambda d: {t: pr.get('totals') is not None for pr in read(d).get('matchups', ()) for t in pr.get('totals', {})}
    if not wk(day) or wk(day).keys() != wk(d_(day, -1)).keys() or date.fromisoformat(day).weekday() == 0: return
    for stage in range(4):
        r = run('load', (day, stage), night, day, stage, rng)
        if not r: return
        l, lv = r; who = (day, stage); BAD['(nights x stages)'] += 1
        w = run('this_week', who, l.this_week)
        for nm, f in (('game_night', l.game_night), ('drops', l.drops), ('roster_check', l.roster_check), ('stream_board', l.stream_board), ('try_lineup', l.try_lineup)): 
            x = run(nm, who, f)
            if nm == 'try_lineup' and x and w:
                for o in x['options']:
                    if not 0 <= o['win'] <= 100: bad('try_lineup win', who, o['win'])
        if not w: continue
        tipped = {t for g in lv['games'].values() if g['status'] > 1 for t in g['teams']}; held_day = l.held_day == day
        for m in (w.get('plan') or {}).get('moves', []):
            for s in ('add', 'drop'):
                p = m.get(s); k = p and l.find(p if isinstance(p, str) else p['name'])
                if k and m['day'] == day and l.nba.get(k) in tipped: bad(f'plan {s}s a player whose game tipped, today', who, k)
        if stage == 3:
            T = {t: x for pr in read(day)['matchups'] for t, x in pr.get('totals', {}).items()}; mine = l._so_far(); b = {t: x for pr in read(d_(day, -1))['matchups'] for t, x in pr.get('totals', {}).items()}
            for t in mine: TRUE.append((day, t == l.me, t, mine[t]['PTS'] - T[t]['PTS'], mine[t]['REB'] - T[t]['REB'], mine[t]['AST'] - T[t]['AST'], T[t]['PTS'] - b[t]['PTS']))
def read(day): return model.read_snap(pathlib.Path(f'snapshots/yahoo-{day}.json'))
TRUE = []
if __name__ == '__main__':
    for s in range(int(sys.argv[2]), int(sys.argv[3])):
        try: globals()[sys.argv[1]](s)
        except Exception as e: bad('harness ' + type(e).__name__, s, str(e)[:200], traceback.extract_tb(e.__traceback__)[-1].lineno)
    for k, v in BAD.items():
        print(k, v)
        for x in SHOW.get(k, [])[:4]: print('    ', *x)
    if TRUE:
        import pandas as pd
        t = pd.DataFrame(TRUE, columns='day me team PTS REB AST night'.split()); print('live final minus the real Yahoo score after the games:', len(t), 'team-nights; PTS exact', (t.PTS == 0).mean().round(3), 'within 15', (t.PTS.abs() <= 15).mean().round(3)); print(t[t.PTS != 0].sort_values('PTS').to_string())
