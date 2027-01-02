from fuzz import *
def span_days(a,b): 
    o=[]
    while a<=b: o.append(a); a=d_(a,1)
    return o
def count_on(lg, side, days):
    keys,start,until=side
    from model import Back
    out={}
    for d in days:
        n=[]
        for k in keys:
            s=start.get(k); u=until.get(k,'9999')
            if isinstance(s,Back): ok=(s.first or '')<=d<=s.off or str(s)<=d<=u
            else: ok=(s or '')<=d<=u
            if ok:n.append(k)
        out[d]=n
    return out
def audit(L, seed, deep=False):
    bad=[]; me=L.me
    B=lambda *a: bad.append(' '.join(map(str,a)))
    wk=q(L.this_week,deep=deep); 
    import backtest
    if seed%8==0 and json.dumps({k:v for k,v in q(L.this_week,deep=deep).items() if k!='deep'},default=str)!=json.dumps({k:v for k,v in wk.items() if k!='deep'},default=str): B('NONDET this_week')
    dr=q(L.drops); rc=q(L.roster_check); wv=q(L.waivers)
    today=max(L.today,wk.get('today',L.today)); days=span_days(today,L.week_end)
    plan=wk.get('plan') or {}; nm=lambda k:L.names([k])[0]
    lgc=L._claimed._leaning(); wkm=lgc._week_mine()
    blocked={x for b in wk['blocked'] for x in span_days(b['from'],b['to'])}
    left=wk['adds']['left'] if wk['adds'] else 9
    fa=set(L.fa); ros=set(L.rosters[me])
    # claims in
    cl={L.find(c['add']):c for c in wk['claims']}
    def legal(tag, moves, block=blocked):
        r=set(ros)|set(cl)
        if len([m for m in moves if m.get('add')])>left: B(tag,'too many adds',moves,left)
        for m in sorted(moves,key=lambda m:(m['day'],m.get('order',0))):
            a,d=L.find(m['add']),m.get('drop') and L.find(m['drop'])
            if a in r: B(tag,'adds rostered',m)
            if a not in fa and not m.get('back'): B(tag,'adds non-FA',m)
            if d and d not in r: B(tag,'drops non-roster',m)
            c=L._clears(a).get(a)
            if m['day']<today: B(tag,'past day',m)
            if c and m['day']<c: B(tag,'before waiver clears',m,c)
            if m['day'] in block and not(c and c>today): B(tag,'on a blocked day',{k:m[k] for k in('add','drop','day')},sorted(block))
            if L.meta.get(a,{}).get('status') in model.OUT: B(tag,'adds OUT player',m)
            r.discard(d); r.add(a)
    act=plan.get('activate')
    legal('plan',plan.get('moves',[]), blocked if not act else set())
    for p in wk['paths']: legal('path',p['moves'], blocked if not p.get('activate') else set())
    for s in wk['streams']: legal('stream',[{'add':s['name'],'drop':s['drop'],'day':s['day']}])
    if left==0 and (wk['streams'] or plan.get('moves')): B('streams with 0 left')
    # active counts of this week's base and plan
    for tag,side in (('base',lgc._week_side(me)),('plan',lgc._plan_side(plan))):
        if side:
            for d,ks in count_on(lgc,side,days).items():
                if len(ks)>L.roster_n: B(tag,'active',len(ks),d,L.names(ks)); break
    opp=L._opponent()
    ok_,os_,ou_=L._week_side(opp); os_={**{k:(L._back_day(k) or '9999') for k in ok_ if k in L.il[opp]},**os_}
    for d,ks in count_on(L,(ok_,os_,ou_),days).items():
        if len(ks)>L.roster_n: B('opp active',len(ks),d,'il',L.names(L.il[opp]),'stuck',L.names(L._stuck(opp))); break
    # out never starts
    for dd in wk['lineups']['days']:
        for n in dd['start']:
            k=L.find(n); i=L.inj.get(k)
            if k not in ros and k not in cl: B('lineup starts non-roster',n,dd['date'])
            if i and (i.get('return') or '')>dd['date']: B('OUT starts',n,dd['date'],i['return'])
            if d_(dd['date'],0)==L.today and L.meta[k].get('status') in model.OUT and i and not L._locked(k): B('O starts today',n,L.meta[k]['status'],i)
            sl=L.meta[k].get('slot')
            if sl=='IL' and k not in L._stuck() and dd['date']==L.today and not (wkm['start'].get(k)==L.today): B('IL starts today',n,L.meta[k]['status'],i, wkm['start'].get(k))
    # healthy unlisted
    last=L.logs.groupby('TEAM_ABBREVIATION').GAME_DATE.max()
    for k in ros:
        if k in L.inj or L.meta[k].get('status') : continue
        g=L.game_days(k,L.week_end)
        if g and k in L.fresh and k!='paul george' and min(L._plays(k,x) for x in g)<.6: B('healthy low',nm(k),[(x,round(L._plays(k,x),2)) for x in g],round(float(L.rate[k]),2))
    # drop picks
    nd=next((int(w_) if (w_:=p['text'].split(' means ')[-1].split(' drop')[0].split()[-1]).isdigit() else 1 for p in rc['problems'] if p['kind']=='drop'),0)
    if bool(dr['need'])!=bool(nd): pass
    elif dr['need'] and not wk.get('claims'):
        ov=next(r for r in dr['rows'] if r['name']==dr['picks']['overall'])
        if dr['need']==1 and abs((ov['week'] or 0)-wk['win'])>.3: B('drops week vs this_week',ov['name'],ov['week'],wk['win'])
    # recommended moves don't lower
    if plan.get('moves') and plan.get('gain',0)+ (0) < 0:
        pk=next((x for x in wk['paths'] if x.get('pick')),None)
        if pk and pk['net']<0.05: B('plan net not positive',pk['net'],pk['gain'],plan['moves'])
    if wk['paths']:
        if abs(wk['paths'][0]['won']-wk['won'])>.011: B('paths0 vs week',wk['paths'][0]['won'],wk['won'])
        pk=next((x for x in wk['paths'] if x.get('pick')),None)
        if pk is None: B('no pick in paths')
    # streams vs add_drop
    for s in wk['streams'][:2]:
        if wk['claims']: break
        try: ad=q(L.add_drop,s['name'],s['drop'],day=s['day'])
        except Exception as e: B('add_drop crash',repr(e),s['name'],s['drop']); continue
        if ad['week'] is None: B('add_drop no week',s['name']); continue
        if abs(ad['week']['win'][1]-s['win'])>.3: B('add_drop vs stream',s['name'],s['drop'],s['day'],'stream',s['win'],'add_drop',ad['week']['win'],ad['week'].get('day'),[x['name'] for x in ad['drop']])
        if abs(ad['week']['win'][0]-wk['win'])>.3: B('add_drop before vs week',ad['week']['win'][0],wk['win'])
    for x in wv['moves'][:3]:
        a,d=L.find(x['add']),x.get('drop') and L.find(x['drop'])
        if a not in fa or d and d not in ros: B('waivers move illegal',x)
        if not d and not x.get('park') and (len(L._leaning()._playing(L.rosters[me]))>=13): B('waivers no-drop add on full roster',x)
    kinds=[p['kind'] for p in rc['problems']]
    for p in rc['problems']:
        if p['kind']=='data' and '(games)' not in p['text'] and '(adds)' not in p['text'] and '(totals)' not in p['text']: B('check',p['text'][:200])
    return bad, wk, dr, rc
if __name__=='__main__':
    a,b=int(sys.argv[1]),int(sys.argv[2]); t0=time.time(); n=0
    for seed in range(a,b):
        if time.time()-t0>110: print('stopped at',seed); break
        desc,mut=case(seed)
        try:
            wh=None
            if os.environ.get('WHAT'):
                r2=random.Random(seed); tmp={}
                def grab(s,i,mut=mut): mut(s,i); tmp['n']=[p['name'] for p in s['teams'][s['me']]]
                build(desc['day'],grab); nn=r2.sample(tmp['n'],2)
                wh={n:(lambda h:{'health':h,**({'until':d_(desc['day'],r2.choice([1,3,6]))} if h=='out' else {})})(r2.choice(['healthy','healthy','out','sit'])) for n in nn}
            L=build(desc['day'],mut,what=wh); bad,*_=audit(L,seed, deep=len(sys.argv)>3)
        except Exception as e:
            bad=['CRASH '+repr(e)+' '+' | '.join(f'{f.name}:{f.lineno}' for f in traceback.extract_tb(e.__traceback__)[-4:])]
        n+=1
        for x in bad: print(seed,desc['day'],wh if os.environ.get('WHAT') else '','|',x[:420],flush=True)
    print('cases',n,round(time.time()-t0))
