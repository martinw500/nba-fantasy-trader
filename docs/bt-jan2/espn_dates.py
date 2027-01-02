"""ESPN's estimated return dates on archived injury pages (2021-22 on) against the real return: how often he played his
team's 1st-4th game from the date, and days late by how far off the date was. Out of sample check of model.RETURN_LATE."""
import glob, gzip, html, os, re, sys
import datetime as dt
sys.path.insert(0, os.getcwd())
import numpy as np, pandas as pd, model
T = {v: k for k, v in {"ATL": "Atlanta Hawks"}.items()}
rows = []
cache = {}
def world(s):
    if s not in cache:
        y = int(s[:4]); g = model.gamelogs(s); g["d"] = g.GAME_DATE.dt.date
        base = model.baseline(model.fetch(f"{y-1}-{y%100:02d}"), model.fetch(f"{y-2}-{(y-1)%100:02d}"))
        cache[s] = ({k: sorted(x) for k, x in g.groupby("key").d}, {t: sorted(set(x)) for t, x in g.groupby("TEAM_ABBREVIATION").d},
                    {k: list(zip(x.d, x.TEAM_ABBREVIATION)) for k, x in g.sort_values("GAME_DATE").groupby("key")}, g.groupby("key").MIN.mean().to_dict(), base.MIN.to_dict(), g.d.max())
    return cache[s]
n_pages = 0
for f in sorted(glob.glob(".worktrees/bt/espninj/2*.html")):
    b = open(f, "rb").read(); b = gzip.decompress(b) if b[:2] == b"\x1f\x8b" else b
    s = b.decode("utf8", "replace"); page = dt.datetime.strptime(os.path.basename(f)[:8], "%Y%m%d").date() 
    y0 = page.year if page.month > 8 else page.year - 1
    plays, teams, tm, mins, bmin, end = world(f"{y0}-{(y0+1)%100:02d}")
    got = re.findall(r'col-name Table__TD">(.*?)</td>.*?col-date Table__TD">(.*?)</td>.*?col-stat Table__TD">(.*?)</td>.*?col-desc Table__TD">(.*?)</td>', s, re.S)
    n_pages += bool(got)
    for nm, when, st, note in got:
        nm, when, st, note = (html.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in (nm, when, st, note))
        k = model.norm(nm)
        try:
            e = dt.datetime.strptime(f"{when} 2000", "%b %d %Y").date()
        except ValueError:
            continue
        e = e.replace(year=y0 if e.month >= 9 else y0 + 1)
        if e.month == 10 and page.month < 9: e = e.replace(year=y0 + 1)
        if k not in tm: 
            continue
        cand = [t for d, t in tm[k] if d <= page] or [tm[k][0][1]]
        t = cand[-1]
        nxt = next((d for d in plays[k] if d > page), None)
        rows.append(dict(season=y0, page=page, k=k, st="DTD" if "Day" in st else "O" if st == "Out" else st, e=e, note=note, t=t, nxt=nxt, mins=max(mins.get(k, 0), bmin.get(k, 0)),
                         listed=bool(model.LISTED.search(note)), rest=bool(model.REST.search(note)), reev=bool(re.search("re-?evaluat", note, re.I)), end=end,
                         g=[d in set(plays[k]) for d in teams[t] if d >= e and d > page][:4]))
x = pd.DataFrame(rows)
x.drop(columns="g").to_csv(".worktrees/bt/espn_dates.csv", index=False)
print("pages", n_pages, "rows", len(x), x.st.value_counts().to_dict(), x.groupby("season").page.nunique().to_dict())
# as backtest.returns(): dates still ahead, not resting, not listed for a game, 15+ minute players, four games left to see
u = x[(x.e > x.page) & ~x.rest & ~x.listed & (x.mins >= 15) & (x.g.map(len) == 4)]
u = u.sort_values("page").groupby(["season", "k", "e"]).last().reset_index()
G = lambda z: np.array(z.g.tolist(), float)
RATE = 0.78
def fit(z):
    Y = G(z); qs = np.linspace(.05, .97, 93); j = np.arange(1, 5)
    return qs[int(np.argmax([np.where(Y > 0, np.log(RATE * (1 - q ** j)), np.log(1 - RATE * (1 - q ** j))).sum() for q in qs]))]
def show(lab, z):
    if len(z) < 8: return print(f"{lab}: {len(z)}")
    r = np.random.default_rng(0); ids = z.k.unique(); by = dict(list(z.groupby("k")))
    boot = [fit(pd.concat([by[i] for i in r.choice(ids, len(ids))])) for _ in range(60)]
    print(f"{lab}: n {len(z)}, players {len(ids)}, played 1st-4th {(100 * G(z).mean(0)).round().tolist()}, q {fit(z):.2f} (90% {np.quantile(boot,.05):.2f}-{np.quantile(boot,.95):.2f})")
for s in ("O", "DTD"):
    z = u[u.st == s]; show(f"{s}, model q {model.RETURN_LATE[s]}", z)
    for y, v in z.groupby("season"): show(f"   {y}-{y+1}", v)
z = u[u.st == "O"]; far = (pd.to_datetime(z.e) - pd.to_datetime(z.page)).dt.days
for a, b in ((1, 3), (4, 7), (8, 14), (15, 30), (31, 400)): show(f"O, date {a}-{b} days off", z[(far >= a) & (far <= b)])
show("O, note: to be re-evaluated", z[z.reev]); show("O, no such note", z[~z.reev])
# days late, every Out row with a date this season
o = x[(x.st == "O") & (x.e > x.page) & ~x.rest & (x.mins >= 15) & (x.e < x.end)].sort_values("page").groupby(["season", "k", "e"]).first().reset_index()
far = (pd.to_datetime(o.e) - pd.to_datetime(o.page)).dt.days
late = (pd.to_datetime(o.nxt) - pd.to_datetime(o.e)).dt.days
print("\ndays late (real return minus ESPN's date), by how far off the date was; never = not back that season")
for a, b in ((1, 3), (4, 7), (8, 14), (15, 30), (31, 60), (61, 200)):
    m = (far >= a) & (far <= b); v = late[m].dropna()
    if m.sum() > 5: print(f"  {a}-{b} days: n {m.sum()}, median {v.median():+.0f}, 25-75% {v.quantile(.25):+.0f} to {v.quantile(.75):+.0f}, back within 2 days of it or sooner {100*(late[m]<=2).mean():.0f}%, never {100*o.nxt[m].isna().mean():.0f}%")
