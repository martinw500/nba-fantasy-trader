from h import *
import random, traceback, time
DAYS=[f.stem[-10:] for f in sorted(pathlib.Path('snapshots').glob('yahoo-2*.json'))]
ALLP=json.load(open('snapshots/yahoo-2027-01-02.json'))
def setp(p, inj, kind, today, rng):
    nm=p['name']
    for n in [n for n in inj if model.norm(n)==model.norm(nm)]: del inj[n]
    e=lambda st,ret,note='': inj.__setitem__(nm,{'status':st,'return':ret,'date':d_(today,-1)+'T20:00Z','team':p.get('nba',''),'note':note})
    W=['Monday','Tuesday','Wednesday','Thursday','Friday','Saturday','Sunday'][date.fromisoformat(today).weekday()]
    st,il={'H':('',False),'O':('O',True),'OD':('O',True),'O0':('O',True),'G':('GTD',False),'G0':('GTD',False),'Q':('GTD',False),'E':('',False)}[kind]
    p['status']=st; p['il']=il
    if kind in('O','E'): e('O',d_(today,rng.choice([1,1,2,2,3,4,5,8,20])))
    if kind=='OD': e('DTD',d_(today,rng.choice([0,0,1,2])))
    if kind=='G': e('DTD',d_(today,rng.choice([0,0,1,2])))
    if kind=='Q': e('DTD',today,f"{nm} is listed as {rng.choice(['questionable','doubtful','probable'])} for {W}'s game.")
def mutate(rng, day, desc, opp_too=True, daytime=None):
    def mut(snap, inj):
        me=snap['me']; T=snap['teams']; fa=snap['free_agents']; today=day
        m=snap['matchup']
        dt = rng.random()<.6 if daytime is None else daytime
        if dt:
            m['held']={'day':day,'teams':[],'left':{}}
            snap['pulled']=day+rng.choice(['T08:30:00-07:00','T14:00:00-07:00'])
        desc['daytime']=dt
        mine=T[me]
        nil=rng.choice([0,1,2,3,3]); room=rng.choice([0,0,0,0,1,2])
        rng.shuffle(mine)
        good=[p for p in mine]
        ilp=good[:nil]; act=good[nil:]
        # fill / trim the active spots
        want=13-room
        while len(act)>want:
            p=act.pop(); p={k:v for k,v in p.items() if k!='slot'}; p['status']='';fa.append(p)
        pool=[p for p in sorted(fa,key=lambda p:-(p.get('owned') or 0))[:60] if not p.get('waiver')]
        rng.shuffle(pool)
        while len(act)<want and pool:
            p=pool.pop(); fa.remove(p); act.append({**p,'slot':'BN'})
        for p in ilp:
            p['slot']='IL'; setp(p,inj,rng.choices(['O','OD','O0','H','G','E'],[6,2,1,2,1,0])[0],today,rng)
        for p in act:
            p['slot']='BN'; setp(p,inj,rng.choices(['H','O','OD','O0','G','G0','Q','E'],[30,2,1,.7,1.5,.7,1.5,.7])[0],today,rng)
        # a lineup: greedy fill of slots
        sl=snap['settings']['slots']; used=set()
        for s in sl:
            c=next((p for p in act if id(p) not in used and set((p.get('pos')or'').split(','))&model.SLOT_POS.get(s,{s})),None)
            if c and rng.random()<.93: c['slot']=s; used.add(id(c))
        T[me]=act+ilp
        desc['me']=[(p['name'],p['slot'],p['status'],(lambda i:(i['status'],i['return'],i['note'][-30:]) if i else None)(next((inj[n] for n in inj if model.norm(n)==model.norm(p['name'])),None))) for p in T[me]]
        a=rng.choice([0,1,2,3,4]); snap['adds'][me]=a; snap['transactions']=[t for t in snap['transactions'] if t.get('team')!=me]; desc['adds']=a
        if opp_too and m.get('opponent'):
            for p in T[m['opponent']]:
                if rng.random()<.25: setp(p,inj,rng.choice(['H','O','OD','O0','G','Q']),today,rng)
        # waivers
        for p in fa:
            if rng.random()<.15: dd=date.fromisoformat(d_(today,rng.choice([1,2,3]))); p['waiver']=f"{dd:%b} {dd.day}"
            elif p.get('waiver') and rng.random()<.5: p.pop('waiver')
        snap['claims']=None
        if rng.random()<.25:
            w=[p for p in fa if p.get('waiver')][:30]; c=rng.choice(w); dd=datetime.strptime(c['waiver']+f" {today[:4]}","%b %d %Y").date()
            if dd<date.fromisoformat(today)-timedelta(60): dd=dd.replace(year=dd.year+1)
            nd = None if len(act)<13 and rng.random()<.6 else rng.choice(act)['name']
            if dd>date.fromisoformat(today):
                snap['claims']=[{'add':c['name'],'drop':nd,'clears':dd.isoformat(),'priority':1}]
        desc['claims']=snap['claims']
    return mut
def case(seed, **k):
    rng=random.Random(seed); day=k.pop('day',None) or rng.choice(DAYS+[d for d in DAYS if d in('2026-11-30','2026-12-01','2026-12-13','2026-12-20','2026-12-27','2027-01-02')]*2)
    desc={'seed':seed,'day':day}
    st=rng.getstate()
    def mut(s,i):
        rng.setstate(st); mutate(rng,day,desc,**k)(s,i)
    return desc, mut
