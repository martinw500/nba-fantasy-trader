"""Q1: how often a listed date holds, by how often it has slipped; the model's own chance beside it."""
import json, re
import numpy as np, pandas as pd
import model
from bt_inj_panel import LOGS, SCHED, DONE, shift

rng = np.random.default_rng(0)
P = pd.read_pickle("panel.pkl")
played = set(zip(LOGS.key, LOGS.GAME_DATE.dt.date.astype(str)))
days = {k: sorted(x.dt.date.astype(str)) for k, x in LOGS.groupby("key").GAME_DATE}


def spells(P):
    """One row per (T, player): his absence's id, games missed in a row so far, slips of the date so far in it."""
    out = []
    one = P.drop_duplicates(["T", "key"]).sort_values(["key", "T"])
    for k, x in one.groupby("key"):
        sid, slips, early, prev, prevT = 0, 0, 0, None, None
        for r in x.itertuples():
            fed = shift(r.T, -1)  # the feed's day
            last = max((d for d in days.get(k, ()) if d < r.T), default="")
            tg = [d for d in SCHED.get(r.team, ()) if d < r.T]
            missed = sum(d > last for d in tg) if last else len(tg)
            new = prev is None or (pd.Timestamp(r.T) - pd.Timestamp(prevT)).days > 4 or any(prevT <= d < r.T for d in days.get(k, ()))
            if new:
                sid, slips, early = sid + 1, 0, 0
            elif r.ret > prev and any(prev <= d < r.ret for d in SCHED.get(r.team, ())):
                slips += 1
            elif r.ret < prev:
                early += 1
            prev, prevT = r.ret, r.T
            out.append((r.T, k, f"{k}#{sid}", missed, slips, early, last))
    return pd.DataFrame(out, columns=["T", "key", "spell", "missed", "slips", "early", "last"])


def load():
    d = P.merge(spells(P), on=["T", "key"])
    d = d[d.ret != ""]
    d["back"] = d.d >= d.ret
    d["j"] = d[d.back].groupby(["T", "key"]).d.rank().astype(int)
    d["rest"] = d.note.map(lambda s: bool(model.REST.search(s)))
    # "mechanical": ESPN's date is simply the team's next game after the one he's ruled out of
    nxt = lambda r: next((x for x in SCHED.get(r.team, ()) if x >= r["T"]), "")
    d["lead"] = (pd.to_datetime(d.ret) - pd.to_datetime(d["T"])).dt.days
    return d


def boot(x, f, by="key", B=1000):
    g = [y for _, y in x.groupby(by)]
    v = [f(pd.concat([g[i] for i in rng.integers(0, len(g), len(g))])) for _ in range(B)]
    return np.nanpercentile(v, [2.5, 97.5])


if __name__ == "__main__":
    d = load()
    d.to_pickle("slips.pkl")
    # one row per (absence, date given, game): the last feed before the date, so a date that stood 10 days counts once
    u = d[d.back & (d.ret >= d["T"])].sort_values("T").groupby(["spell", "ret", "d"]).last().reset_index()
    u = u[~u.rest]
    print(len(d), "rows;", len(u), "unique (absence, date, game);", u.key.nunique(), "players", u.spell.nunique(), "absences")
    print("\nfirst game from the date (j=1), the last feed before it, by tag")
    a = u[u.j == 1]
    a = a.assign(tag=np.where(a.listed.notna() & (a.listed_day == a.d), a.listed, a.status))
    print(a.groupby("tag").agg(n=("played", "size"), players=("key", "nunique"), played=("played", "mean"), model=("model", "mean")).round(3))
    for lab, s in (("O, no listing", u[(u.status == "O") & u.listed.isna()]), ("DTD, no listing", u[(u.status == "DTD") & u.listed.isna()])):
        s = s[s.j <= 4].assign(sl=s.slips.clip(upper=3))
        print("\n==", lab, "by slips so far, game j from the date")
        t = s.groupby(["sl", "j"]).agg(n=("played", "size"), players=("key", "nunique"), played=("played", "mean"), model=("model", "mean"))
        for (sl, j), y in s.groupby(["sl", "j"]):
            lo, hi = boot(y, lambda z: z.played.mean(), B=500); t.loc[(sl, j), ["lo", "hi"]] = lo, hi
        print(t.round(2).to_string())
        print("by games missed so far (j=1)")
        y = s[s.j == 1]; print(y.groupby(pd.cut(y.missed, [-1, 0, 1, 2, 4, 8, 16, 99])).agg(n=("played", "size"), players=("key", "nunique"), played=("played", "mean"), model=("model", "mean")).round(2).to_string())
        print("by lead days at the last feed (j=1)")
        print(y.groupby(y.lead.clip(upper=5)).agg(n=("played", "size"), players=("key", "nunique"), played=("played", "mean"), model=("model", "mean")).round(2).to_string())
