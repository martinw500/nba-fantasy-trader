"""Property-based stress tester for model.py (edge cases and contradictions, not forecasting skill).
  .venv/bin/python bt_edges.py GROUP [--every N] [--from I] [--n N] [--seed S] [--live]
GROUP: names | struct | season | week | order | fresh | near | mono | calendar. Each failure prints one line: property, size, the
smallest situation that shows it. Seeded: the same arguments give the same situations."""
import argparse, collections, itertools, random, time, traceback
from edge_lib import *
from edge_lib import _parts

FAILS = collections.defaultdict(list)
RUNS = collections.Counter()


def check(prop, bad, size=0.0, what=""):
    RUNS[prop] += 1
    if bad:
        FAILS[prop].append((abs(float(size)), what))


def nm(lg, k):
    return k and lg.p.at[k, "PLAYER_NAME"]


def spots(lg, keys, start, until):
    """{day: active players holding a spot} for week_vec()'s side: each holds one from his start (today) to his last day."""
    days = model.span(lg.today, lg.week_end)
    # one back from an IL slot holds a spot from the day the model has him likelier back than not (none: he stays parked)
    frm = {k: lg._back_day(k) or "9999" for k in lg._parked}
    return {d: [k for k in keys if max(start.get(k, ""), frm.get(k, "")) <= d <= until.get(k, "9999")] for d in days}


def who(lg):
    return f"{lg.today} {lg.me}"


# --- names and lines ---------------------------------------------------------------------------------------------
def g_names(lg, rng, a, snap=None):
    raw = snap
    seen = {}
    for t, ps in [*raw["teams"].items(), ("FA", raw.get("free_agents", []))]:
        for p in ps:
            k = lg.find(p["name"], strict=False)
            check("name: snapshot player not found", k is None, 1, f"{lg.today} {t}: {p['name']} ({p.get('nba')})")
            if k is None:
                continue
            check("name: two snapshot players on one key", k in seen and seen[k] != (t, p["name"]), 1, f"{lg.today} {p['name']} ({t}) = {k} = {seen.get(k)}")
            seen[k] = (t, p["name"])
            check("name: matched under another name", model.norm(p["name"]) != k, 1, f"{p['name']} -> {k}")
            check("name: no NBA team in the schedule", lg.nba.get(k) not in lg.sched, 1, f"{lg.today} {t} {p['name']} nba={lg.nba.get(k)!r} avail {lg.avail[k]:.2f} val {lg._value[k]:.1f}")
    num = lg.p[model.RAW + ["MIN"]].to_numpy(float)
    check("line: NaN or inf in the season line", not np.isfinite(num).all(), 1, f"{lg.today} {list(lg.p.index[~np.isfinite(num).all(1)])[:5]}")
    check("line: negative stat in the season line", (num < -1e-9).any(), -num.min(), f"{lg.today} {list(lg.p.index[(num < -1e-9).any(1)])[:5]}")
    w = lg.p_week[model.RAW + ["MIN"]].to_numpy(float)
    check("line: NaN or inf in this week's line", not np.isfinite(w).all(), 1, f"{lg.today} {list(lg.p.index[~np.isfinite(w).all(1)])[:5]}")
    check("line: negative stat in this week's line", (w < -1e-9).any(), -w.min(), f"{lg.today} {list(lg.p.index[(w < -1e-9).any(1)])[:5]}")
    own = [k for ks in [*lg.rosters.values(), lg.fa] for k in ks]
    for c, d in (("season", lg.p), ("week", lg.p_week)):
        q = d.loc[own]
        for m_, at in (("FGM", "FGA"), ("FTM", "FTA")):
            bad = q.index[q[m_] > q[at] + 1e-6]
            check(f"line: more makes than attempts ({c})", len(bad) > 0, (q[m_] - q[at]).max(), f"{lg.today} {m_} {list(bad)[:4]}")
        bad = q.index[(q.MIN > 42)]
        check(f"line: over 42 minutes ({c})", len(bad) > 0, q.MIN.max(), f"{lg.today} {[(k, round(q.MIN[k], 1)) for k in bad][:4]}")
        pts = 2 * q.FGM + q.FG3M + q.FTM
        bad = (pts - q.PTS).abs()
        check(f"line: PTS differs from its shots by 1+ ({c})", bad.max() > 1, bad.max(), f"{lg.today} {bad.idxmax()} PTS {q.PTS[bad.idxmax()]:.1f} from shots {pts[bad.idxmax()]:.1f}")
    r = lg.rate
    check("rate outside 0..1", ((r < 0) | (r > 1) | r.isna()).any(), 1, f"{lg.today} {list(r.index[(r < 0) | (r > 1) | r.isna()])[:4]}")
    rw = lg.rate_week
    check("rate_week outside 0..1", ((rw < 0) | (rw > 1) | rw.isna()).any(), 1, f"{lg.today} {list(rw.index[(rw < 0) | (rw > 1) | rw.isna()])[:4]}")


# --- structure of This week's plan -------------------------------------------------------------------------------
def legal(lg, side, label, team=None):
    keys, start, until = side
    team = team or lg.me
    # the roster limit; a snapshot already over it (Yahoo lets a manager sit there) keeps its own count
    limit = max(lg.roster_n, sum(p.get("slot") not in ("IL", "IL+", "NA") for p in lg.snap["teams"][team]))
    for d, ks in spots(lg, keys, start, until).items():
        check(f"spots: over the roster limit on a day ({label})", len(ks) > limit, len(ks) - limit, f"{who(lg)} {d} {team}: {len(ks)} active for {limit} spots")
        check(f"spots: the same player twice ({label})", len(ks) != len(set(ks)), 1, f"{who(lg)} {d} {team}")


def g_struct(lg, rng, a, snap=None):
    for t in lg.rosters:
        legal(lg, lg._week_side(t), "as counted" if t == lg.me else "another team", t)
    W = lg.this_week(limit=8)
    if not W.get("opponent"):
        return
    L = lg._claimed._leaning()
    legal(L, L._week_side(L.me), "as This week counts it")
    b, n = L.outlook(L.me)["win"], len(L._playing(L.rosters[L.me]))
    check("spots: Try a move and This week start from more active players than spots", n > max(lg.roster_n, len(lg._playing(lg.rosters[lg.me]))), 100 * (b - lg.outlook(lg.me)["win"]),
          f"{who(lg)} {n} active for {lg.roster_n}; stuck {lg._stuck()}; season win {100 * lg.outlook(lg.me)['win']:.1f} -> {100 * b:.1f}, title {100 * lg.playoffs['teams'][lg.me]['title']:.1f} -> {100 * L.playoffs['teams'][L.me]['title']:.1f}")
    cap, plan = lg._claimed.adds(), W["plan"]
    for pth in W["paths"]:
        check("adds: a path uses more adds than are left", cap and pth["adds"] > cap["left"], pth["adds"], f"{who(lg)} {pth['adds']} of {cap}")
    if plan and plan["moves"]:
        legal(L, L._plan_side(plan), "the plan")
        by = {}
        for m in plan["moves"]:
            x, d = L.find(m["add"]), m["drop"] and L.find(m["drop"])
            check("plan: adds a player who isn't a free agent", x not in L.fa, 1, f"{who(lg)} {m}")
            check("plan: a day outside today..week end", not L.today <= m["day"] <= L.week_end, 1, f"{who(lg)} {m}")
            check("plan: a day before the claim clears", m["day"] < L._clears(x).get(x, ""), 1, f"{who(lg)} {m}")
            check("plan: adds an injured player", L.meta.get(x, {}).get("status") in model.OUT, 1, f"{who(lg)} {m}")
            check("plan: adds a player with no games left", not m.get("games"), 1, f"{who(lg)} {m['day']} {m['add']} for {m['drop']} gain {m['gain']}")
            check("plan: drops a locked player today", d and L._locked(d) and m["day"] == L.today, 1, f"{who(lg)} {m}")
        pk = next((x for x in W["paths"] if x.get("pick")), None)
        check("plan: no path is marked as the pick", pk is None, 1, who(lg))
        if pk:
            check("plan: gain differs from its path's", abs(pk["gain"] - plan["gain"]) > 0.15, pk["gain"] - plan["gain"], f"{who(lg)} plan {plan['gain']} path {pk['gain']}")
            check("plan: its moves' gains don't add up", abs(sum(m["gain"] for m in plan["moves"]) + (plan.get("activate") or {}).get("gain", 0) - plan["gain"]) > 0.05 * (len(plan["moves"]) + 1), sum(m["gain"] for m in plan["moves"]) - plan["gain"], f"{who(lg)}")
            best = max(W["paths"], key=lambda x: x["win"])
            check("plan: another listed path has a higher chance to win (0.5+)", best["win"] - pk["win"] > 0.5, best["win"] - pk["win"], f"{who(lg)} pick {pk['win']} ({pk['adds']} adds), {best['win']} ({best['adds']} adds); news {plan.get('news') and plan['news']['kept']}")
        last = [list(m["cats"].values()) for m in plan["moves"] if m.get("cats")]
        for (x, y) in zip(last, last[1:]):
            check("plan: its moves' category odds don't chain", max(abs(p[1] - q[0]) for p, q in zip(x, y)) > 0.11, max(abs(p[1] - q[0]) for p, q in zip(x, y)), who(lg))
    for s in W["streams"]:
        check("stream: no games", not s.get("games"), 1, f"{who(lg)} {s['name']} {s['day']} for {s['drop']} gain {s['gain']}")
        check("stream: gain differs from its categories'", lg.lean is None and abs(sum(y - x for x, y in s["cats"].values()) / len(lg.cats) - s["gain"]) > 0.11, sum(y - x for x, y in s["cats"].values()) / len(lg.cats) - s["gain"], f"{who(lg)} {s['name']}")
    LN = W.get("lineups")
    for day in (LN or {}).get("days", ()):
        check("lineup: more starters than slots", len(day["start"]) > L.lineup, len(day["start"]), f"{who(lg)} {day['date']}")
        if L.slots:
            ks = [L.find(n) for n in day["start"]]
            check("lineup: starters who don't fit the slots", len(model.lineup(L.slots, [L._pos(k) for k in ks])) < len(ks), 1, f"{who(lg)} {day['date']} {day['start']}")
        check("lineup: both starts and sits", set(day["start"]) & set(day["sit"]), 1, f"{who(lg)} {day['date']}")
    zero = W["paths"][0]["win"] if W["paths"] else W["win"]
    check("week: no-move path differs from the headline", abs(zero - W["win"]) > 0.05, zero - W["win"], who(lg))
    if LN and not (plan and plan["moves"]):
        pass
    # each stream against Try a move on the same day
    for s in W["streams"][:3]:
        try:
            r = lg.add_drop(s["name"], s["drop"], day=s["day"])
        except KeyError as e:
            check("stream vs move: move refuses it", True, 1, f"{who(lg)} {s['name']} {e}"); continue
        if r["week"]:
            check("stream vs move: this week's gain", abs(r["week"]["net"] - s["gain"]) > 0.11, r["week"]["net"] - s["gain"], f"{who(lg)} +{s['name']} -{s['drop']} {s['day']}: stream {s['gain']}, move {r['week']['net']} claims={bool(lg._claims)}")
            check("stream vs move: chance to win", abs(r["week"]["win"][1] - s["win"]) > 0.11, r["week"]["win"][1] - s["win"], f"{who(lg)} +{s['name']} -{s['drop']} {s['day']}: stream {s['win']}, move {r['week']['win'][1]}")
            check("stream vs move: games", s.get("games") != r["week"]["games"]["add"], 1, f"{who(lg)} {s['name']} {s.get('games')} vs {r['week']['games']['add']}")
        check("stream vs move: season", abs(r["net"] - s["season"]) > 0.11, r["net"] - s["season"], f"{who(lg)} +{s['name']} -{s['drop']}: stream {s['season']}, move {r['net']}")


# --- season numbers of the same move -----------------------------------------------------------------------------
def g_season(lg, rng, a, snap=None):
    me = lg.me
    ks = lg.rosters[me]
    adds, drops = lg._adds(()), lg._drops(ks, team=me)
    G = lg._gains(me, ks, adds, drops, ())
    hurt = {k for k in lg.fa if lg.meta.get(k, {}).get("status") in model.OUT}
    for _ in range(a.n):
        i, j = rng.randrange(len(adds)), rng.randrange(len(drops))
        if not np.isfinite(G[i, j]) or drops[j] == model.PARK:
            continue
        x, d = adds[i], drops[j]
        r = lg.add_drop(nm(lg, x), nm(lg, d) if d else None)
        check("move vs Waivers: season gain", abs(r["net"] - G[i, j]) > 0.11, r["net"] - G[i, j], f"{who(lg)} +{x} -{d}: move {r['net']}, Waivers {G[i, j]:.2f} parks {r.get('parks')} auto {[y['name'] for y in r['drop'] if y['auto']]}")
        check("move: verdict against its number", (r["net"] > 0.35 * lg.s and r["verdict"] == "decline") or (r["net"] < -0.35 * lg.s and r["verdict"] == "accept"), r["net"], f"{who(lg)} {r['net']} {r['verdict']}")
        if r.get("title"):
            dt = r["title"][1] - r["title"][0]
            check("move: season win % and title odds clearly disagree", r["net"] * dt < 0 and abs(r["net"]) >= 0.3 and abs(dt) >= 1.0, dt, f"{who(lg)} +{x} -{d}: season {r['net']}, title {r['title']}")
    D = lg.drops()
    for row in D["rows"]:
        r = lg.add_drop(None, row["name"])
        if len(lg._stuck()) == 0:
            check("drop row vs move: season", abs(r["win_after"] - row["season"]) > 0.06, r["win_after"] - row["season"], f"{who(lg)} -{row['name']} row {row['season']} move {r['win_after']}")
            if r["week"] and row["week"] is not None:
                check("drop row vs move: week", abs(r["week"]["win"][1] - row["week"]) > 0.06, r["week"]["win"][1] - row["week"], f"{who(lg)} -{row['name']} row {row['week']} move {r['week']['win'][1]}")
            if r.get("title") and "title" in row:
                check("drop row vs move: title", abs(r["title"][1] - 100 * row["title"]) > 0.06, r["title"][1] - 100 * row["title"], f"{who(lg)} -{row['name']}")
    c = lg._il_cut()
    if c:
        check("cut: the plan's cut isn't who the season numbers cut", set(c[1]) != set(c[3]), c[2], f"{who(lg)} plan cuts {c[1]}, season numbers cut {c[3]}, gap {c[2]:.2f}")


# --- order of lists, add then undo ---------------------------------------------------------------------------------
def g_order(lg, rng, a, snap=None):
    W0 = lg.this_week()
    lg2 = lg._copy({t: rng.sample(ks, len(ks)) for t, ks in lg.rosters.items()}, rng.sample(lg.fa, len(lg.fa)))
    for f in ("vecs",):
        for t in lg.rosters:
            dv = np.abs(lg.vecs[t] - lg2.vecs[t]).max()
            check("order: a team's season totals change with the roster's order", dv > 1e-6, dv, f"{who(lg)} {t}")
    W1 = lg2.this_week()
    if W0.get("opponent"):
        check("order: this week's chance changes with the roster's order", W0["win"] != W1["win"], W0["win"] - W1["win"], who(lg))
        s = lambda W: [(x["name"], x["drop"], x["day"], x["gain"]) for x in W["streams"]]
        check("order: the streams change with the roster's order", s(W0) != s(W1), 1, f"{who(lg)} {s(W0)[:2]} / {s(W1)[:2]}")
        pl = lambda W: [(m["day"], m["add"], m["drop"]) for m in (W["plan"] or {"moves": []})["moves"]]
        g = lambda W: (W["plan"] or {"gain": 0})["gain"]
        check("order: the plan changes with the roster's order", pl(W0) != pl(W1), g(W0) - g(W1), f"{who(lg)} {pl(W0)} {g(W0)} / {pl(W1)} {g(W1)}")
    t0, t1 = (x.playoffs and x.playoffs["teams"][x.me]["title"] for x in (lg, lg2))
    check("order: title odds change with the roster's order", t0 != t1, 100 * ((t0 or 0) - (t1 or 0)), who(lg))
    # make a move on a copy and take it back
    me = lg.me
    for _ in range(a.n):
        x, d = rng.choice(lg.fa), rng.choice(lg._playing(lg.rosters[me]))
        m = lg._copy({me: [k for k in lg.rosters[me] if k != d] + [x]}, [k for k in lg.fa if k != x] + [d])
        u = m._copy({me: [k for k in m.rosters[me] if k != x] + [d]}, [k for k in m.fa if k != d] + [x])
        dv = np.abs(lg.vecs[me] - u.vecs[me]).max()
        check("undo: season totals differ after add and undo", dv > 1e-6, dv, f"{who(lg)} +{x} -{d}")
        if lg._opponent():
            dw = np.abs(lg._rest(me) - u._rest(me)).max()
            check("undo: this week differs after add and undo", dw > 1e-6, dw, f"{who(lg)} +{x} -{d}")
    # two independent moves, either order
    for _ in range(a.n):
        (x1, x2), (d1, d2) = rng.sample(lg.fa, 2), rng.sample(lg._playing(lg.rosters[me]), 2)
        def both(p, q):
            L = lg
            for x, d in (p, q):
                L = L._copy({me: [k for k in L.rosters[me] if k != d] + [x]}, [k for k in L.fa if k != x] + [d])
            return L
        A, B = both((x1, d1), (x2, d2)), both((x2, d2), (x1, d1))
        check("two moves: order changes the season totals", np.abs(A.vecs[me] - B.vecs[me]).max() > 1e-6, np.abs(A.vecs[me] - B.vecs[me]).max(), f"{who(lg)} {x1}/{d1} {x2}/{d2}")
        if lg._opponent():
            check("two moves: order changes this week", np.abs(A._rest(me) - B._rest(me)).max() > 1e-6, np.abs(A._rest(me) - B._rest(me)).max(), f"{who(lg)} {x1}/{d1} {x2}/{d2}")


# --- what-ifs and monotonicity, on the Dec 15 data as the app loads it --------------------------------------------
def better(cur, k, up=1.25):
    """cur with k's points, threes, rebounds, assists, steals and blocks up, everything else (makes, shots, TO) the same."""
    c = cur.copy()
    for s in ("FG3M", "PTS", "REB", "AST", "STL", "BLK"):
        c.loc[k, s] = float(c.loc[k, s]) * up + 0.1
    return c


def nums(lg):
    """(season win %, title %, this week's chance to win, its share of categories) for you, with no move made."""
    o, p = lg._opponent(), lg.playoffs
    L = lg._claimed._leaning()
    _, left, odds = L._matchup(o)
    q = odds(left[L.me])
    return np.array([100 * lg.outlook(lg.me)["win"], 100 * p["teams"][lg.me]["title"],
                     100 * float(model.match_prob(q, lg.cats, model.WEEK_LOAD)), 100 * float(q.mean())])


NAMES = ("season win", "title", "week win", "week share")
TOL = (0.05, 0.6, 0.05, 0.05)  # title: the season sim's own noise on a tiny change (2,000+ seasons, one seed)


def falls(prop, n0, n1, what, cols=(0, 1, 2, 3)):
    """n1 is the better situation: no number may fall by more than its tolerance."""
    for i in cols:
        check(f"{prop}: {NAMES[i]} falls", n0[i] - n1[i] > TOL[i], n0[i] - n1[i], f"{what}: {NAMES[i]} {n0[i]:.1f} -> {n1[i]:.1f}")


def g_mono(lg, rng, a, snap=None):
    P, me = _parts(), lg.me
    cur, day = P["cur"], lambda n: model.shift(lg.today, n)
    n0 = nums(lg)
    R = P["raw"]
    roomy = lambda n: {**R, "settings": {**R["settings"], "roster": R["settings"]["roster"] + n}}
    falls("one more roster spot", n0, nums(live(raw=roomy(1))), "13 -> 14 spots")
    mine = [k for k in lg.rosters[me] if k in cur.index]
    fas = [k for k in lg._adds(()) if k in cur.index]
    opp = [k for k in lg.rosters[lg._opponent()] if k in cur.index]
    mates = collections.Counter(lg.nba[k] for k in lg.rosters[me])
    for i in range(a.n):
        # a strictly better line for one of yours / a free agent / one of theirs
        x = rng.choice(mine); w = {nm(lg, x): {"line": "season"}}
        falls("better line for your player", nums(live(w)), nums(live(w, cur=better(cur, x))), f"{x} on his season line, +25% counting stats")
        x, d = rng.choice(fas), rng.choice(lg._playing(lg.rosters[me])); w = {nm(lg, x): {"line": "season"}}
        r0, r1 = (L.add_drop(nm(L, x), nm(L, d)) for L in (live(w), live(w, cur=better(cur, x))))
        for i_, (q, t) in enumerate(((lambda r: r["net"], .11), (lambda r: r["title"][1] - r["title"][0], .8), (lambda r: r["week"]["win"][1] - r["week"]["win"][0], .11))):
            check(f"better line for the add: {('season', 'title', 'week')[i_]} gain falls", q(r0) - q(r1) > t, q(r0) - q(r1), f"+{x} -{d}: {q(r0):.1f} -> {q(r1):.1f}")
        x = rng.choice(opp); w = {nm(lg, x): {"line": "season"}}
        falls("worse line for the opponent's player", nums(live(w, cur=better(cur, x))), nums(live(w)), f"{x}", cols=(0, 2, 3))
        # health: the same player back sooner
        x = rng.choice([k for k in lg.rosters[me] if mates[lg.nba[k]] == 1])
        s, e = sorted(rng.sample(range(1, 60), 2))
        late, soon = live({nm(lg, x): {"health": "out", "until": day(e)}}), live({nm(lg, x): {"health": "out", "until": day(s)}})
        falls("back sooner", nums(late), nums(soon), f"{x} back {day(e)} -> {day(s)} {'(IL)' if x in lg.il[me] else ''}")
        well = live({nm(lg, x): {"health": "healthy"}})
        falls("healthy instead of out", nums(soon), nums(well), f"{x} back {day(s)} -> healthy {'(in an IL slot)' if x in lg.il[me] else ''}")


def g_what(lg, rng, a, snap=None):
    """Random what-ifs (1 to 3 players), every view built: no crash, legal rosters, the same move the same everywhere."""
    me = lg.me
    for i in range(a.n):
        W = {}
        for x in rng.sample([*lg.rosters[me], *lg.il[me], *rng.sample(lg.fa, 6), *lg.rosters[lg._opponent()][:6]], rng.randint(1, 3)):
            w = {}
            if rng.random() < .65:
                w["health"] = rng.choice(["healthy", "out", "sit"])
                if w["health"] == "out" and rng.random() < .8:
                    w["until"] = model.shift(lg.today, rng.choice([0, 1, 2, 3, 5, 6, 10, 40]))
            if rng.random() < .4:
                w["line"] = rng.choice(["form", "season", "last"])
            if rng.random() < .2:
                w["pct"] = rng.choice([-90, -20, 20, 200])
            if rng.random() < .2:
                w["min"] = rng.choice([4, 20, 44])
            if w:
                W[nm(lg, x)] = w
        try:
            L = live(W)
            n = len(FAILS)
            before = {p: len(f) for p, f in FAILS.items()}
            g_struct(L, rng, a)
            for p, f in FAILS.items():
                for j in range(before.get(p, 0), len(f)):
                    f[j] = (f[j][0], f"{f[j][1]}  WHAT-IF {W}")
            L.roster_check(); L.waivers(); L.drops(); L.planner(); L.card(rng.choice(list(W)) if W else "Jokic")
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)[-1]
            check("CRASH on a what-if: " + type(e).__name__, True, 1, f"{W}: {e!r} at {tb.name}:{tb.lineno}")


# --- what the app says before a move against what it says once the move is made -----------------------------------
def g_fresh(lg, rng, a, snap=None):
    """Try a move's "after" against the same league rebuilt from a snapshot with the move on it (what the next pull shows)."""
    raw = _parts()["raw"]; me = lg.me
    for _ in range(a.n):
        x, d = rng.choice(lg._adds(())[:25]), rng.choice([k for k in lg._playing(lg.rosters[me])])
        if lg.meta.get(x, {}).get("waiver") or lg.meta.get(x, {}).get("status") in model.OUT: continue
        r = lg.add_drop(nm(lg, x), nm(lg, d), day=lg.today)
        snap2, _, _ = model.moved(raw, [{"id": "x", "at": "2026-12-15T12:54:00", "me": me, "add": [nm(lg, x)], "drop": [nm(lg, d)], "plan": True}])
        L = live(raw=snap2)
        assert x in L.rosters[me] and d not in L.rosters[me]
        n = nums(L)
        w = f"+{x} -{d}"
        check("after the move: season win", abs(n[0] - r["win_after"]) > 0.3, n[0] - r["win_after"], f"{w}: promised {r['win_after']}, then {n[0]:.1f}")
        check("after the move: title", abs(n[1] - r["title"][1]) > 1.0, n[1] - r["title"][1], f"{w}: promised {r['title'][1]}, then {n[1]:.1f}")
        check("after the move: week win", abs(n[2] - r["week"]["win"][1]) > 0.15, n[2] - r["week"]["win"][1], f"{w}: promised {r['week']['win'][1]}, then {n[2]:.1f}; games {r['week'].get('games')}")


# --- the calendar: the last day of a week, a 14-day week, a new week, the playoffs, games under way ---------------
def g_calendar(lg, rng, a, snap=None):
    P = _parts()
    sch = P["raw"]["schedule"]
    ends = [w["end"] for w in sch if w["end"] >= "2026-12-15"]
    days = sorted({model.shift(e, n) for e in ends for n in (-13, -6, -1, 0, 1)} | {"2026-12-15", "2027-03-22", "2027-04-04"})
    for d in [x for x in days if x >= "2026-12-15"][:: a.every]:
        dd = date.fromisoformat(d)
        try:
            L = live(today=dd, now=datetime(dd.year, dd.month, dd.day, 17, tzinfo=timezone.utc))
            n = L.playoffs
            check("calendar: title odds don't add to 1", n and abs(sum(t["title"] for t in n["teams"].values()) - 1) > 0.01, 1, d)
            check("calendar: today outside the matchup week", not (L.matchup.get("week_start") or "") <= d <= L.week_end, 1, f"{d} {L.matchup.get('week_start')}..{L.week_end}")
            o = L._opponent()
            W = L.this_week()
            check("calendar: no opponent this week", not o, 1, f"{d} week_end {L.week_end}")
            if o:
                g_struct(L, rng, a)
                # the day before a week's last game matters: odds in 0..100
                check("calendar: chance to win outside 0..100", not 0 <= W["win"] <= 100, 1, d)
            L.waivers(); L.drops(); L.planner(); L.roster_check(); L.weeks_ahead(1, 4); L.game_night(); L.add_drop(nm(L, L._adds(())[0]))
            L.playoff_view(); L.dates(); L.recap() if False else None
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)[-1]
            check("CRASH on a date: " + type(e).__name__, True, 1, f"{d}: {e!r} at {tb.name}:{tb.lineno}")


GROUPS = {"fresh": g_fresh, "calendar": g_calendar, "mono": g_mono, "what": g_what, "names": g_names, "struct": g_struct, "season": g_season, "order": g_order}


def report(t0):
    print(f"\n{sum(RUNS.values())} checks, {sum(map(len, FAILS.values()))} failures, {time.time() - t0:.0f} s")
    for p in sorted(RUNS, key=lambda p: -len(FAILS[p])):
        f = sorted(FAILS[p], key=lambda x: -x[0])
        print(f"{'FAIL' if f else 'ok  '} {len(f):5d}/{RUNS[p]:<6d} {p}" + (f"  (largest {f[0][0]:.2f}, median {f[len(f) // 2][0]:.2f})" if f else ""))
        for s, w in f[:ARGS.show]:
            print(f"        {s:.2f}  {w}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("group", choices=list(GROUPS)); ap.add_argument("--every", type=int, default=1); ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--n", type=int, default=20); ap.add_argument("--seed", type=int, default=1); ap.add_argument("--show", type=int, default=3)
    ap.add_argument("--only", help="a day, e.g. 2026-12-15")
    ARGS = a = ap.parse_args()
    t0, rng = time.time(), random.Random(a.seed)
    files = ["live"] if a.group in ("mono", "what", "fresh", "calendar") else [p for p in snaps() if a.only in p.name] if a.only else snaps()[a.start::a.every]
    for p in files:
        try:
            lg = live() if p == "live" else rep(p)
            GROUPS[a.group](lg, rng, a, {**lg.snap})
        except Exception as e:
            FAILS["CRASH " + type(e).__name__].append((1, f"{getattr(p, 'name', p)}: {e!r} at {traceback.extract_tb(e.__traceback__)[-1].name}:{traceback.extract_tb(e.__traceback__)[-1].lineno}"))
            RUNS["CRASH " + type(e).__name__] += 1
    report(t0)
