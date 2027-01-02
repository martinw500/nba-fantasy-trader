"""S10 (Martin, Jan 1): whole past seasons played by the real engine, blind. 12 teams drafted from that October's ADP; one
seat on model.League's own advice every day (roster_check, drops, this_week's plan, Start / sit), 11 on human rules fitted
to this league's add log; then the day's real box scores are banked. Nothing but the seat's League ever decides for it, so
a bug in the engine shows up here as a crash, a broken rule (`bad`) or a lost season.

What a morning knows: box scores before that day, ESPN's preseason projections, the NBA's official 5 PM ET injury report
(data/nbainj_<season>.json: who's out / questionable that day), and the schedule. ESPN's return dates aren't archived by
day, so a player who's out gets one drawn around his real return with ESPN's measured error (RET: `dates`). Left out:
trades, waiver claims (a dropped player is off limits for two days), FantasyPros, live scores, news after 5 PM.

  python fullseason.py run 2023-24 4 [model|human|sharp]   one season from draft seat 4 -> data/fullseason/ (human: the seat
      on the rivals' rules, every add spent; sharp: the model against 11 who price players as it does and never miss a day)
  python fullseason.py all [seasons]                 every seat of every season not run yet, 9 at a time
  python fullseason.py report [sharp]                finishes, titles, odds against results, rules broken
  python fullseason.py leak 2023-24                  scrambles every box score from a day on: no move before it may change
  python fullseason.py parse DIR                     the injury reports' text in DIR -> data/nbainj_<season>.json
  python fullseason.py dates                         the drawn return dates against real ones, to match `backtest.py returns`
"""
import collections
import json
import re
import sys
import time
import traceback
import zlib
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ARGV, sys.argv = sys.argv, sys.argv[:1]  # backtest.py reads argv as its season on import
import numpy as np
import pandas as pd

import backtest as bt
import model

sys.argv = ARGV
SEASONS = ["2021-22", "2022-23", "2023-24", "2024-25", "2025-26"]
OUT = model.DATA / "fullseason"
N, SIZE, IL, ADDS, WEEKS, REG, SEATS = 12, 13, 3, 4, 22, 19, 8  # this league's settings
ET, RAW, CATS = ZoneInfo("America/New_York"), model.RAW, model.CATS
SETTINGS = {"teams": N, "roster": SIZE, "mode": "9cat", "cats": CATS, "starters": 10, "slots": bt.SLOTS, "il": IL, "points": None,
            "scoring": "categories", "max_adds": ADDS, "playoff_teams": SEATS, "playoff_weeks": [20, 21, 22]}
# adds a week of this league's 12 managers, Oct 20 to Jan 1 (data/yahoo_lineups.json), and how much of a lineup they bank
RATES = [0.2, 0.7, 0.8, 1.0, 1.1, 1.2, 1.7, 1.7, 2.7, 2.9, 3.2, 3.4]
FORGET = 0.04
NEAR = 40  # an out player's ESPN date: one of the 40 archived ones (docs/bt-jan2/espn_dates.csv) whose real absence was closest
iso = lambda d: d.isoformat()
plus = lambda d, n: iso(date.fromisoformat(d) + timedelta(n))
rng_of = lambda *x: np.random.default_rng(zlib.crc32(repr(x).encode()))
NBA = {"Atlanta Hawks": "ATL", "Boston Celtics": "BOS", "Brooklyn Nets": "BKN", "Charlotte Hornets": "CHA", "Chicago Bulls": "CHI",
       "Cleveland Cavaliers": "CLE", "Dallas Mavericks": "DAL", "Denver Nuggets": "DEN", "Detroit Pistons": "DET", "Golden State Warriors": "GSW",
       "Houston Rockets": "HOU", "Indiana Pacers": "IND", "LA Clippers": "LAC", "Los Angeles Clippers": "LAC", "Los Angeles Lakers": "LAL",
       "Memphis Grizzlies": "MEM", "Miami Heat": "MIA", "Milwaukee Bucks": "MIL", "Minnesota Timberwolves": "MIN", "New Orleans Pelicans": "NOP",
       "New York Knicks": "NYK", "Oklahoma City Thunder": "OKC", "Orlando Magic": "ORL", "Philadelphia 76ers": "PHI", "Phoenix Suns": "PHX",
       "Portland Trail Blazers": "POR", "Sacramento Kings": "SAC", "San Antonio Spurs": "SAS", "Toronto Raptors": "TOR", "Utah Jazz": "UTA",
       "Washington Wizards": "WAS"}
STATUS = ("Out", "Questionable", "Doubtful", "Probable", "Available")


def read_report(text):
    """[(game date, name key, status, reason, his team)] from one report (pdftotext -layout)."""
    out, day, team = [], None, ""
    for line in text.splitlines():
        tok = re.split(r"\s{2,}", line.strip())
        for t in tok:
            if re.fullmatch(r"\d\d/\d\d/\d{4}", t):
                day = f"{t[6:]}-{t[:2]}-{t[3:5]}"
            team = NBA.get(t, team)
        i = next((i for i, t in enumerate(tok) if t in STATUS), None)
        if i and "," in tok[i - 1] and day:
            last, first = [x.strip() for x in tok[i - 1].split(",", 1)]
            out.append((day, model.norm(f"{first} {last}"), tok[i], " ".join(tok[i + 1:]), team))
    return out


class World:
    """One past season as each morning saw it."""

    def __init__(self, season, scramble=None):
        y = int(season[:4])
        prev = [f"{y - n}-{(y - n + 1) % 100:02d}" for n in (1, 2)]
        self.proj = model.espn(season)  # before CUR: the current season's are downloaded again and filed as today's
        model.CUR, model.LAST, model.OLDER, model.SEASON_OFF = season, *prev, f"{y + 1}-10-01"
        self.season, g = season, model.gamelogs(season).copy()
        g0 = g.copy()
        g["d"] = g.GAME_DATE.dt.strftime("%Y-%m-%d")
        if scramble:  # the leak test: who plays stays (the schedule and reports are known), every later line is another's
            m = (g.d >= scramble).to_numpy()
            g.loc[m, ["MIN"] + RAW] = g.loc[m, ["MIN"] + RAW].sample(frac=1, random_state=1).to_numpy()
        self.g, self.base = g, model.baseline(model.fetch(prev[0]), model.fetch(prev[1]))
        self.sched = {t: sorted(set(x)) for t, x in g.groupby("TEAM_ABBREVIATION").d}
        self.opps = {t: dict(zip(x.d, x.MATCHUP.str[-3:])) for t, x in g.groupby("TEAM_ABBREVIATION")}
        self.played = {k: sorted(x) for k, x in g.groupby("key").d}
        self.box = {(k, d): np.array(v, float) for k, d, *v in g[["key", "d"] + RAW].itertuples(index=False)}
        self.name = {**self.base.PLAYER_NAME.to_dict(), **{model.norm(n): n for n in self.proj}, **g.groupby("key").PLAYER_NAME.first().to_dict()}
        keys = list(self.name)
        self.pos = {k: [p for i, p in enumerate(model.POS) if m >> i & 1] for k, m in zip(keys, bt.positions(keys, g0).tolist())}
        self.moves = {k: list(zip(x.d, x.TEAM_ABBREVIATION)) for k, x in g.sort_values("GAME_DATE").groupby("key")}
        first, last = date.fromisoformat(g.d.min()), date.fromisoformat(g.d.max())
        self.end = iso(last)
        mon, n, weeks = first - timedelta(first.weekday()), collections.Counter(), []
        for d in g.drop_duplicates("GAME_ID").GAME_DATE:
            n[(d.date() - mon).days // 7] += 1
        for w in range(max(n) + 1):  # the Cup's and All-Star's short weeks are one 14-day matchup with the next
            if weeks and weeks[-1][2] and n[w - 1] < 45 and w > 1:
                weeks[-1] = (weeks[-1][0], iso(mon + timedelta(7 * w + 6)), False)
            else:
                weeks.append((iso(max(first, mon + timedelta(7 * w))), iso(mon + timedelta(7 * w + 6)), n[w] < 45 and w > 1))
        self.weeks = [(a, b) for a, b, _ in weeks[:WEEKS]]
        f = model.DATA / f"adp_{season}.json"  # as archived that October (`adp`); none for 2024-25: ESPN's preseason projections' order
        if f.exists():
            order = [model.norm(n) for n in json.loads(f.read_text(encoding="utf-8"))]
        else:
            pre = model.prior(self.base, model.experts({}, self.proj, self.base, self.base.index.union(g.key.unique())))
            order = model.zscores(pre.dropna(subset=["MIN"]), N * SIZE).sum(axis=1).sort_values(ascending=False).index[:250]
        known = set(self.base.index) | {model.norm(n) for n in self.proj}  # one with neither can't be priced until he plays
        self.adp = {k: i + 1 for i, k in enumerate(dict.fromkeys(k for k in order if k in known))}
        curve = np.sort(model.zscores(self.base, N * SIZE).sum(axis=1).to_numpy())[::-1]
        self.pre = {k: float(curve[min(self.adp.get(k, 300), len(curve)) - 1]) for k in keys}
        x = pd.read_csv(Path(__file__).parent / "docs/bt-jan2/espn_dates.csv", parse_dates=["page", "e", "nxt", "end"])
        x = x[(x.st == "O") & (x.e > x.page) & ~x.rest & ~x.listed]
        self.pairs = (x.nxt.fillna(x.end + pd.Timedelta(days=30)) - x.page).dt.days.to_numpy(float), (x.e - x.page).dt.days.to_numpy()
        self._reports()

    def team(self, k, d):
        """His NBA team that morning: his last game's, else (none yet) his first's; "" if he never plays."""
        t = ""
        for x, tm in self.moves.get(k, ()):
            if x >= d and t:
                break
            t = tm
            if x >= d:
                break
        return t

    def _reports(self):
        """feed[d] = ESPN's injury feed that afternoon {name: row}; tag[d] = Yahoo's tags {key: O / GTD}."""
        f = model.DATA / f"nbainj_{self.season}.json"
        rep = json.loads(f.read_text(encoding="utf-8"))
        self.feed, self.tag, self.miss = {}, {}, []
        state, spell, d = {}, {}, self.weeks[0][0]
        while d <= self.weeks[-1][1]:
            rows = [r for r in rep.get(d, ()) if "G League" not in r[3] and r[2] != "Available" and r[1] in self.name]
            on = {t for t, ds in self.sched.items() if d in self._set(t)}
            if d in rep:
                state = {k: v for k, v in state.items() if v[3] not in on}
            else:
                self.miss += [d] * bool(on)
            for day, k, st, why, tm in rows:
                if day == d or day > d and tm not in on:
                    state[k] = (st, why, day, tm)
            feed, tag = {}, {}
            for k, (st, why, day, tm) in state.items():
                wd, nm = model.DAYS[date.fromisoformat(day).weekday()].title(), self.name[k]
                row = {"date": f"{d}T21:30Z", "team": tm or self.team(k, d)}
                if st == "Out":
                    rest = "rest" in why.lower() and "injury" not in why.lower()
                    feed[nm] = {**row, "status": "O", "return": plus(max(day, d), 1) if rest else self._back(k, d, spell),
                                "note": f"{nm} ({'rest' if rest else 'injury'}) is out for {wd}'s game."}
                    tag[k] = "O"
                else:
                    live = day >= d
                    feed[nm] = {**row, "status": "DTD", "return": max(day, d), "note": f"{nm} (injury) is " + (
                        f"{st.lower()} for {wd}'s game." if live else "day-to-day.")}
                    tag[k] = "GTD" if st != "Probable" else ""
            self.feed[d], self.tag[d] = feed, tag
            state = {k: v for k, v in state.items() if (k, d) not in self.box}  # he played: off it
            d = plus(d, 1)

    def _set(self, t, memo={}):
        key = (self.season, t)
        if key not in memo:
            memo[key] = set(self.sched.get(t, ()))
        return memo[key]

    def _back(self, k, d, spell):
        """ESPN's date: drawn when he goes out, redrawn once it has passed or is 10 days old, from what ESPN really said
        about players who turned out to be that many days from playing (2023-24 to 2025-26): no rule looks at his own."""
        was = spell.get(k)
        if was and was[0] > d and (date.fromisoformat(d) - date.fromisoformat(was[1])).days < 10 and was[2] <= d:
            return was[0]
        nxt = next((x for x in self.played.get(k, ()) if x > d), None)
        days = (date.fromisoformat(nxt or plus(self.end, 30)) - date.fromisoformat(d)).days
        real, said = self.pairs
        est = plus(d, max(1, int(rng_of(self.season, k, d).choice(said[np.argsort(np.abs(np.log(real / days)), kind="stable")[:NEAR]]))))
        est = model.SEASON_OFF if est > self.end else est
        spell[k] = (est, d, d)
        return est

    def morning(self, d, sharp=False):
        """(this season's stats, box scores, Yahoo's current rank, managers' value of each player, last 14 days')."""
        past = self.g[self.g.d < d]
        cur = past.groupby("key").agg(PLAYER_NAME=("PLAYER_NAME", "last"), TEAM_ABBREVIATION=("TEAM_ABBREVIATION", "last"),
                                      GP=("GAME_ID", "count"), **{c: (c, "mean") for c in ["MIN"] + RAW})
        z = lambda x: model.zscores(x, N * SIZE).sum(axis=1) if len(x) > N * SIZE else pd.Series(dtype=float)
        now, late = z(cur), z(bt.per_game(past[past.d >= plus(d, -14)]))
        val = dict(self.pre)
        for k, v in now.items():
            n = cur.GP[k]
            val[k] = (n * max(v, -12) + 12 * self.pre[k]) / (n + 12)
        rank = {k: i + 1 for i, k in enumerate(now.sort_values(ascending=False).index)}
        if sharp:  # every rival prices players as the model does (its season line), and chases no hot hand
            if not hasattr(self, "prior"):
                self.prior = model.prior(self.base, model.experts({}, self.proj, self.base, self.base.index.union(self.g.key.unique())))
            v = z(model.ros(self.prior, model.recent(past, d) if len(past) else cur).dropna(subset=["MIN"]))
            return cur, past.drop(columns="d"), rank, {k: max(x, -12) for k, x in v.items()}, {}
        return cur, past.drop(columns="d"), rank, val, {k: max(v, -12) for k, v in late.items()}


def draft(w, seed):
    """A snake draft by ADP, each pick off it by about 8%, at most four pure centers a team."""
    r, left = rng_of("draft", w.season, seed), {k: a for k, a in w.adp.items() if a <= 230}
    teams = [[] for _ in range(N)]
    for i in range(N * SIZE):
        rnd, p = divmod(i, N)
        t = teams[p if rnd % 2 == 0 else N - 1 - p]
        full = sum(w.pos[k] == ["C"] for k in t) >= 4
        k = min((k for k in left if not (full and w.pos[k] == ["C"])), key=lambda k: left[k] * np.exp(r.normal(0, 0.08)) if left[k] < 60 + i else 999 + left[k])
        t.append(k), left.pop(k)
    return teams


class Season:
    def __init__(self, w, seat, policy, seed=0, until=None):
        self.w, self.seat, self.policy, self.until = w, seat, policy, until
        self.T = [f"Team {i + 1}" for i in range(N)]
        self.ros, self.il = dict(zip(self.T, draft(w, seed))), {t: [] for t in self.T}
        self.picks = {w.name[k]: p * N + i + 1 for i, t in enumerate(self.T) for p, k in enumerate(self.ros[t])}
        r = rng_of("rates", w.season, seed)
        self.rate = dict(zip(self.T, [7.0] * N if policy == "sharp" else r.permutation(RATES)))
        self.me = self.T[seat]
        if policy == "human":  # the same seat run by a manager who never misses a day and spends every add
            self.rate[self.me] = 7.0
        self.rng, self.rec, self.wire = rng_of("play", w.season, seed), {t: [0, 0, 0] for t in self.T}, {}
        self.log = {"season": w.season, "seat": seat, "policy": policy, "bad": [], "err": [], "checks": {}, "weeks": [], "moves": [], "plays": [], "days": []}
        rr = bt.round_robin(N)
        self.sched = [{"week": i + 1, "start": a, "end": b, "matchups": [[self.T[x], self.T[y]] for x, y in rr[i % (N - 1)]] if i < REG else []}
                      for i, (a, b) in enumerate(w.weeks)]

    act = lambda self, t: [k for k in self.ros[t] if k not in self.il[t]]

    def table(self):
        return sorted(self.T, key=lambda t: -(self.rec[t][0] + 0.5 * self.rec[t][2]))

    def drop(self, t, k, d):
        self.ros[t].remove(k)
        if k in self.il[t]:
            self.il[t].remove(k)
        self.wire[k] = plus(d, 2)

    def free(self, d):
        on = {k for r in self.ros.values() for k in r}
        return [k for k in self.pool if k not in on and self.wire.get(k, "") <= d]

    # --- human managers -----------------------------------------------------------------------------------------------
    def human(self, t, d, tag, val, late):
        full = t == self.me or self.policy == "sharp"
        if not full and self.rng.random() < 0.15:  # didn't open the app today
            return
        score = lambda k: val.get(k, -12)
        for k in [k for k in self.il[t] if tag.get(k) != "O"]:
            self.il[t].remove(k)
        for k in sorted((k for k in self.act(t) if tag.get(k) == "O"), key=score, reverse=True):
            if len(self.il[t]) < IL and score(k) > -4:
                self.il[t].append(k)
        while len(self.act(t)) > SIZE:
            self.drop(t, min(self.act(t), key=score), d)
        plays = lambda k: d in self.w._set(tm) if (tm := self.w.team(k, d)) else False
        hot = lambda k: 0.5 * score(k) + 0.5 * late.get(k, score(k)) + 0.7 * plays(k)
        n = 0
        while self.adds[t] < ADDS and (len(self.act(t)) < SIZE and self.rng.random() < 0.6 or self.rng.random() < self.rate[t] / 7) and n < 3:
            fa = [k for k in self.fa if k not in self.ros[t] and tag.get(k) != "O" and self.wire.get(k, "") <= d and not any(k in r for r in self.ros.values())]
            if not fa:
                break
            x, a = max(fa, key=hot), self.act(t)
            if len(a) >= SIZE:
                y = min((k for k in a if self.w.adp.get(k, 999) > 60), key=lambda k: score(k) + 0.7 * plays(k), default=None)
                if y is None or hot(x) <= score(y) + 0.7 * plays(y):
                    break
                self.drop(t, y, d)
            self.ros[t].append(x)
            self.adds[t] += 1
            n += 1

    def lineup(self, t, d, tag, val):
        on = sorted((k for k in self.act(t) if tag.get(k) != "O" and (tm := self.w.team(k, d)) and d in self.w._set(tm)), key=lambda k: -val.get(k, -12))
        st = [on[j] for j in model.lineup(bt.SLOTS, [set(self.w.pos[k]) for k in on]).values()]
        return [k for k in st if t == self.me or self.policy == "sharp" or self.rng.random() >= FORGET]

    # --- the model's seat ---------------------------------------------------------------------------------------------
    def league(self, d, wk, opp):
        w, tag = self.w, self.w.tag[d]
        cur, past, rank, _, _ = self.m

        def row(k, t=None):
            o = tag.get(k, "")
            p = {"name": w.name[k], "nba": w.team(k, d), "pos": ",".join(w.pos[k]), "status": o,
                 "rank": {"pre": w.adp.get(k, 400), "cur": rank.get(k, 450)}, "owned": 50}
            return p if t is None else {**p, "slot": "IL" if k in self.il[t] else "BN", "il": o == "O"}
        pulled = datetime.fromisoformat(f"{d}T17:00:00").replace(tzinfo=ET)
        tot = lambda t: dict(zip(RAW, self.tot[t].tolist()))
        tab = self.table()
        snap = {"name": "sim", "me": self.me, "source": "yahoo", "settings": SETTINGS, "pulled": pulled.isoformat(), "fetched": f"{d} 17:00",
                "teams": {t: [row(k, t) for k in self.ros[t]] for t in self.T},
                "free_agents": [row(k) for k in self.free(d)], "projections": {}, "transactions": [], "trades": [],
                "adds": dict(self.adds), "waiver_order": tab[::-1], "schedule": self.sched, "draft": self.picks,
                "records": {t: {"w": a, "l": b, "t": c, "rank": tab.index(t) + 1} for t, (a, b, c) in self.rec.items()},
                "matchups": [{"teams": list(p), "totals": {t: tot(t) for t in p}} for p in self.pairs],
                "matchup": {"opponent": opp, "week_start": wk[0], "week_end": wk[1], "totals": {t: tot(t) for t in (self.me, opp)},
                            "from": d, "held": {"day": d, "teams": [], "left": {}}}}
        return model.League(snap, w.base, cur, w.sched, {k: dict(v) for k, v in w.feed[d].items()}, today=date.fromisoformat(d), logs=past,
                            proj=w.proj, now=pulled, inj_at=pulled.timestamp() + 600, opps=w.opps, listed=self.listed(d))

    def listed(self, d):
        return {n: x for x in (plus(d, -i) for i in range(10, -1, -1)) for n in self.w.feed.get(x, ())}

    def bad(self, d, text):
        self.log["bad"].append([d, text])

    def fix(self, lg, d):
        """roster_check()'s problems, done as its text says. -> whether anything changed."""
        me, tag, rc = self.me, self.w.tag[d], lg.roster_check()
        for c in rc["checks"]:
            if c["ok"] is False:
                self.log["checks"][f"{c['check']}: {c['text']}"] = d
        by = {p["kind"]: p for p in rc["problems"]}
        if "il" in by and not by["il"].get("day"):
            if "drop" in by:
                y = lg.find(lg.drops()["picks"]["overall"])
                if y not in self.ros[me]:
                    return self.bad(d, f"drops() picked {y}, not on the roster") or False
                self.drop(me, y, d)
                self.log["moves"].append([d, None, self.w.name[y], "activate"])
                if len(self.act(me)) + sum(tag.get(k) != "O" for k in self.il[me]) - sum(tag.get(k) == "O" for k in self.act(me)) > SIZE:
                    return True  # another has to go: ask again
            stuck = [k for k in self.il[me] if tag.get(k) != "O"]
            self.il[me] = [k for k in self.il[me] if k not in stuck]
            for k in [k for k in self.act(me) if tag.get(k) == "O"][:max(0, len(self.act(me)) - SIZE)]:
                if len(self.il[me]) < IL:
                    self.il[me].append(k)
            return True
        if "park" in by:
            ks = [lg.find(n) for n in by["park"]["players"]]
            for k in ks:
                if tag.get(k) != "O" or len(self.il[me]) >= IL:
                    self.bad(d, f"park {k}: tag {tag.get(k)}, {len(self.il[me])} in IL")
                    return False
                self.il[me].append(k)
            return True
        if len(self.act(me)) > SIZE:
            self.bad(d, f"{len(self.act(me))} active for {SIZE}, and roster_check says {list(by)}")
            self.drop(me, lg.find(lg.drops()["picks"]["overall"]), d)
            return True
        return False

    def model_day(self, d, wk, opp):
        me, tag, r = self.me, self.w.tag[d], None
        for _ in range(10):
            lg = self.league(d, wk, opp)
            if self.fix(lg, d):
                continue
            r = lg.this_week()
            stuck = any(tag.get(k) != "O" for k in self.il[me])
            mv = next((m for m in (r["plan"] or {}).get("moves", ()) if m["day"] == d), None)
            if not mv:
                break
            x, y = lg.find(mv["add"]), mv["drop"] and lg.find(mv["drop"])
            why = ("no adds left" if self.adds[me] >= ADDS else "blocked by the IL slot" if stuck else "not a free agent" if x not in set(self.free(d))
                   else "drop not on the roster" if y and y not in self.ros[me] else "no open spot" if not y and len(self.act(me)) >= SIZE
                   and not (tag.get(x) == "O" and len(self.il[me]) < IL) else "")
            if why:
                self.bad(d, f"plan: {mv['add']} for {mv['drop']}: {why}")
                break
            if y:
                self.drop(me, y, d)
            self.ros[me].append(x)
            if not y and len(self.act(me)) > SIZE:
                self.il[me].append(x)
            self.adds[me] += 1
            self.log["moves"].append([d, self.w.name[x], y and self.w.name[y], round(mv["gain"], 1)])
        day = next((x for x in r["lineups"]["days"] if x["date"] == d), None) if r and r.get("lineups") else None
        st = [lg.find(n) for n in day["start"]] if day else []
        for k in st:
            if k not in self.act(me) or tag.get(k) == "O":
                self.bad(d, f"starts {k}: {'out' if tag.get(k) == 'O' else 'not active'}")
        if len(model.lineup(bt.SLOTS, [set(self.w.pos[k]) for k in st])) < len(st):
            self.bad(d, f"{len(st)} starters don't fit the slots")
        for o in (day or {}).get("options", ()):
            k = lg.find(o["name"])
            if o.get("plays") is not None:
                b2b = plus(d, -1) in self.w._set(self.w.team(k, d))
                self.log["plays"].append([d, o["name"], o["plays"], int((k, d) in self.w.box), o["start"], tag.get(k, ""), int(b2b)])
        return [k for k in st if k in self.act(me) and tag.get(k) != "O"], r

    # --- the season -----------------------------------------------------------------------------------------------------
    def run(self):
        t0, w, alive, champ = time.time(), self.w, None, None
        for i, wk in enumerate(w.weeks):
            if i < REG:
                self.pairs = [tuple(p) for p in self.sched[i]["matchups"]]
            else:
                if i == REG:
                    alive = self.table()[:SEATS]
                    self.log["finish"], self.log["record"] = self.table().index(self.me) + 1, self.rec[self.me]
                    self.log["table"] = [[t, *self.rec[t]] for t in self.table()]
                self.pairs = [(alive[j], alive[-1 - j]) for j in range(len(alive) // 2)]
            self.adds, self.tot = dict.fromkeys(self.T, 0), {t: np.zeros(len(RAW)) for t in self.T}
            opp = next((a if b == self.me else b for a, b in self.pairs if self.me in (a, b)), None)
            call, d = None, wk[0]
            while d <= wk[1]:
                if self.until and d >= self.until:
                    return self.log
                self.m = cur, past, rank, val, late = w.morning(d, self.policy == "sharp")
                known = set(cur.index) | {k for k, a in w.adp.items() if a <= 250}
                self.pool = sorted(known, key=lambda k: -max(val.get(k, -12), late.get(k, -12)))[:420]
                self.fa = self.pool[:300]
                tag = w.tag[d]
                L = {}
                for t in self.rng.permutation(self.T).tolist():  # the day's moves, everyone in a drawn order
                    if t != self.me or self.policy == "human":
                        self.human(t, d, tag, val, late)
                    elif opp:
                        try:
                            L[t], r = self.model_day(d, wk, opp)
                            call = call or (r and d == wk[0] and {"win": r["win"], "odds": {c: x["odds"] for c, x in r["cats"].items()}})
                            self.log["days"].append([d, i + 1, r["win"], r.get("won")])
                        except Exception:
                            self.log["err"].append([d, traceback.format_exc()[-1500:]])
                for t in self.T:
                    if t not in L:
                        L[t] = self.lineup(t, d, tag, val)
                for t, ks in L.items():
                    for k in ks:
                        if (k, d) in w.box:
                            self.tot[t] += w.box[k, d]
                d = plus(d, 1)
            nxt = []
            for a, b in self.pairs:
                o = bt.outcome(self.tot[a], self.tot[b], CATS)
                x, y = int((o == 1).sum()), int((o == 0).sum())
                if i < REG:
                    for t, p, q in ((a, x, y), (b, y, x)):
                        self.rec[t] = [self.rec[t][0] + p, self.rec[t][1] + q, self.rec[t][2] + 9 - p - q]
                else:
                    nxt.append(a if x >= y else b)
                if self.me in (a, b):
                    mine = o if a == self.me else 1 - o
                    self.log["weeks"].append({"week": i + 1, "opp": opp, "won": float(mine.sum()), "res": mine.tolist(), "call": call, "adds": self.adds[self.me]})
            if i >= REG:
                alive = [t for t in alive if t in nxt]
        self.log["champ"] = alive[0] == self.me
        self.log["secs"] = round(time.time() - t0)
        return self.log


def run(season, seat, policy="model"):
    OUT.mkdir(exist_ok=True)
    log = Season(World(season), seat, policy, seed=seat).run()  # a league of its own per seat: draft, schedule, rivals
    (OUT / f"{season}_{seat}_{policy}.json").write_text(json.dumps(log, default=float), encoding="utf-8")
    return f"{season} seat {seat + 1:2} {policy}: finished {log['finish']}, {log['record']}, champion {log['champ']}, {len(log['bad'])} rules broken, {len(log['err'])} crashes, {log['secs']} s"


def parse():
    """The downloaded reports (text) -> data/nbainj_<season>.json {day: [[game date, key, status, reason]]}."""
    src = Path(ARGV[2])
    for s in SEASONS:
        y = int(s[:4])
        out = {f.stem: read_report(f.read_text(encoding="utf-8", errors="replace")) for f in sorted(src.glob("20*.txt")) if f"{y}-09" < f.stem < f"{y + 1}-08"}
        if out:
            (model.DATA / f"nbainj_{s}.json").write_text(json.dumps(out), encoding="utf-8")
            print(s, len(out), "days,", sum(map(len, out.values())), "rows")


def dates():
    """How often players listed Out played their team's 1st to 4th game from the drawn date, as `backtest.py returns` counts
    ESPN's (this season: 30 / 37 / 44 / 48%)."""
    for s in SEASONS:
        if not (model.DATA / f"nbainj_{s}.json").exists():
            continue
        w, hit, n, seen, listed = World(s), np.zeros(4), 0, set(), [0, 0]
        for d, feed in w.feed.items():
            for nm, r in feed.items():
                k = model.norm(nm)
                if r["status"] == "O" and "(rest)" not in r["note"] and w.base.MIN.get(k, 0) >= 20 and r["return"] < w.end and (k, r["return"]) not in seen:
                    seen.add((k, r["return"]))
                    nxt = [x for x in w.sched.get(r["team"], ()) if x >= r["return"]][:4]
                    if len(nxt) == 4:
                        hit, n = hit + [(k, x) in w.box for x in nxt], n + 1
            for k, t in w.tag[d].items():
                if t == "O" and d in w._set(w.team(k, d)):
                    listed = [listed[0] + ((k, d) in w.box), listed[1] + 1]
        print(s, "played 1st-4th game from the date:", (100 * hit / n).round(), "n", n, "| tagged out, played that day:", listed, "| days with no report:", len(w.miss))


def _run(a):
    try:
        return run(*a)
    except Exception:
        return f"{a} FAILED\n{traceback.format_exc()[-1500:]}"


def all_():
    """Every seat, model and human, of each season with its injury reports, skipping the ones already played."""
    from concurrent.futures import ProcessPoolExecutor, as_completed
    todo = [(s, seat, p) for ps in (("human",), ("model", "sharp")) for seat in range(N) for p in ps for s in (ARGV[2:] or SEASONS)
            if not (OUT / f"{s}_{seat}_{p}.json").exists()]
    with ProcessPoolExecutor(8, max_tasks_per_child=1) as ex:  # a process per run: World sets model.CUR
        for f in as_completed([ex.submit(_run, a) for a in todo]):
            print(f.result(), flush=True)


def leak():
    """A month from seat 1, twice: as it was, and with every box score from Nov 20 on swapped between players."""
    day = f"{ARGV[2][:4]}-11-20"
    a, b = (Season(World(ARGV[2], x), 0, "model", until=plus(day, 3)).run() for x in (None, day))
    cut = lambda L, k, to: [x for x in L[k] if x[0] <= to]
    for k in ("moves", "plays", "days"):
        x, y = cut(a, k, day), cut(b, k, day)
        print(k, len(x), "by that morning:", "identical" if x == y else "DIFFERENT", "| after it:", "identical" if cut(a, k, "9") == cut(b, k, "9") else "different, as it should be")


def report():
    L = [json.loads(f.read_text(encoding="utf-8")) for f in sorted(OUT.glob("20*.json"))]
    d = pd.DataFrame([{"season": x["season"], "seat": x["seat"], "policy": x["policy"], "finish": x["finish"], "champ": x["champ"],
                       "won": (x["record"][0] + x["record"][2] / 2) / sum(x["record"]), "matchups": np.mean([w["won"] > 4.5 for w in x["weeks"] if w["week"] <= REG]),
                       "bad": len(x["bad"]), "err": len(x["err"])} for x in L])
    print(d.groupby(["season", "policy"]).agg(seats=("seat", "count"), finish=("finish", "mean"), first=("finish", lambda v: (v == 1).sum()), top4=("finish", lambda v: (v <= 4).sum()),
                                              playoffs=("finish", lambda v: (v <= SEATS).sum()), titles=("champ", "sum"), cats=("won", "mean"), matchups=("matchups", "mean"),
                                              broken=("bad", "sum"), crashes=("err", "sum")).round(3).to_string())
    m = [x for x in L if x["policy"] == (ARGV[2] if len(ARGV) > 2 else "model")]
    c = pd.DataFrame([(x["season"], w["week"], o / 100, r) for x in m for w in x["weeks"] if w["call"] for o, r in zip(w["call"]["odds"].values(), w["res"])], columns=["season", "week", "odds", "won"])
    g = pd.DataFrame([(x["season"], w["week"], w["call"]["win"] / 100, 1.0 if w["won"] > 4.5 else 0.5 if w["won"] == 4.5 else 0.0) for x in m for w in x["weeks"] if w["call"]], columns=["season", "week", "odds", "won"])
    p = pd.DataFrame([(x["season"], *y) for x in m for y in x["plays"]], columns=["season", "day", "name", "odds", "won", "start", "tag", "b2b"])
    p["odds"] /= 100
    for what, t in (("categories, called on the week's first day", c), ("matchups, called on the week's first day", g), ("to play that day", p)):
        b = t.groupby(pd.cut(t.odds, [0, .1, .2, .3, .4, .5, .6, .7, .8, .9, 1], include_lowest=True), observed=True).agg(n=("won", "size"), called=("odds", "mean"), happened=("won", "mean"))
        print(f"\n{what}:\n{b.round(3).to_string()}")
    print("\nto play, by tag and second night:\n" + p.groupby(["tag", "b2b"]).agg(n=("won", "size"), called=("odds", "mean"), happened=("won", "mean")).round(3).to_string())
    for x in m:
        for e in x["err"][:2]:
            print(x["season"], x["seat"], *e)
    print(collections.Counter(re.sub(r"[A-Z][\w.'-]+ [\w.' -]*|\d+", "_", b[1])[:90] for x in m for b in x["bad"]).most_common(20))


if __name__ == "__main__":
    cmd = ARGV[1]
    if cmd == "run":
        print(run(ARGV[2], int(ARGV[3]) - 1, *ARGV[4:5]))
    else:
        {"parse": parse, "dates": dates, "all": all_, "leak": leak, "report": report}[cmd]()
