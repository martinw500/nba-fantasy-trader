import sys, os, io, contextlib, copy, builtins, pathlib, json
os.chdir('/Users/martin/Code/nba-fantasy-trader'); sys.path.insert(0, os.getcwd())
sys.dont_write_bytecode = True
import warnings; warnings.filterwarnings('ignore')
# hard read-only guard on the repo
ROOT = os.getcwd()
_o = io.open
def _guard(f, mode='r', *a, **k):
    if any(c in mode for c in 'wax+') and str(f).startswith(ROOT) or (any(c in mode for c in 'wax+') and not str(f).startswith('/')):
        raise RuntimeError(f'WRITE BLOCKED {f}')
    return _o(f, mode, *a, **k)
builtins.open = _guard; io.open = _guard
pathlib.Path.write_text = lambda self, *a, **k: (_ for _ in ()).throw(RuntimeError(f'WRITE BLOCKED {self}'))
import urllib.request
urllib.request.urlopen = lambda *a, **k: (_ for _ in ()).throw(RuntimeError('NETWORK BLOCKED'))
_av=sys.argv; sys.argv=["x"]

if os.environ.get('PATCH'):
    import importlib.util, types
    src=open('model.py').read()
    for o,n in json.load(open(os.environ['PATCH'])):
        assert src.count(o)==1,(src.count(o),o[:80]); src=src.replace(o,n)
    model=types.ModuleType('model'); model.__file__=os.path.join(ROOT,'model.py'); sys.modules['model']=model
    exec(compile(src,model.__file__,'exec'),model.__dict__)
import model, backtest
sys.argv=_av
from datetime import date, timedelta, datetime, timezone
_L = model.League
def build(day, mut=None, what=None, inj_at=None, now=None, quiet=True, listed=None):
    """mut(snap, inj) edits copies in place before League is built"""
    def mk(snap, base, cur, sched, inj, **k):
        snap, inj = copy.deepcopy(snap), copy.deepcopy(inj)
        if mut: mut(snap, inj)
        if inj_at: k['inj_at'] = inj_at
        if now: k['now'] = now
        if what: k['what'] = what
        if os.environ.get('SHIFT'): k['today']=k['today']+timedelta(int(os.environ['SHIFT']))
        if listed is not None: k['listed'] = listed
        return _L(snap, base, cur, sched, inj, **k)
    model.League = mk
    try:
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return model.replay(pathlib.Path(f'snapshots/yahoo-{day}.json'))
    finally: model.League = _L
def q(f, *a, **k):
    with contextlib.redirect_stdout(io.StringIO()): return f(*a, **k)
def d_(x, n): return (date.fromisoformat(x)+timedelta(n)).isoformat()
