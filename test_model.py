"""python test_model.py  (synthetic data, no network)"""
import contextlib
import copy
import functools
import io

import numpy as np
import pandas as pd

import model
import yahoo


def line(name, i, gp=60, **over):
    # player i gets better at everything as i grows
    row = {"PLAYER_NAME": name, "TEAM_ABBREVIATION": "XXX", "GP": gp, "MIN": 10 + i * 0.12, "FGM": 2 + i * 0.03,
           "FGA": 5 + i * 0.05, "FTM": 1 + i * 0.02, "FTA": 1.5 + i * 0.02, "FG3M": i * 0.01, "PTS": 5 + i * 0.1,
           "REB": 2 + i * 0.03, "AST": 1 + i * 0.03, "STL": 0.5 + i * 0.004, "BLK": 0.3 + i * 0.004, "TOV": 1 + i * 0.005}
    return {**row, **over}


def league():
    base = [line(f"Player {i}", i) for i in range(200)] + [line("Nikola Jokić", 199)]
    cur = [line(f"Player {i}", i, gp=5) for i in range(200)]
    cur[150] = line("Player 150", 150, gp=5, PTS=40)  # red-hot start
    cur.append(line("Rookie Guy", 199, gp=3))          # no baseline, 3 great games
    base, cur = model.keyed(pd.DataFrame(base)), model.keyed(pd.DataFrame(cur))
    as_pl = lambda n: {"name": n, "pos": "", "status": ""}
    teams = {"Me": [as_pl(f"Player {i}") for i in range(150, 200, 4)],
             "Them": [as_pl(f"Player {i}") for i in range(151, 200, 4)]}
    snap = {"me": "Me", "teams": teams, "free_agents": [as_pl(f"Player {i}") for i in range(100, 140)],
            "settings": {"teams": 2, "roster": 13, "mode": "9cat", "cats": model.CATS}}
    return model.League(snap, base, cur), base, cur


def test_all():
    lg, base, cur = league()
    assert lg.find("nikola jokic") == "nikola jokic" and lg.p.at["nikola jokic", "PLAYER_NAME"] == "Nikola Jokić"
    assert lg.find("Player 19 jr") == "player 19"
    assert lg.find("Jokic") == "nikola jokic"
    # a name that could be two players matches neither (Oct 31: "Jaylen Williams" got Jalen, out till March, and
    # "Cam Johnson" got AJ Johnson), so a trade never quietly gets the wrong one
    ks = ["aj johnson", "cameron johnson", "jalen williams", "jaylin williams", "nikola jokic"]
    assert model.match("Johnson", ks) is None and model.match("Jaylen Williams", ks) is None
    assert model.match("Cam Johnson", ks) is None and model.match("Jalen Wiliams", ks) == "jalen williams"
    # punts from the app, the CLI and the AI GM: any case and Yahoo's labels; a typo raises, never scores unpunted
    assert model.punts("ft%, TO,3ptm") == ["FT%", "TOV", "FG3M"] and model.punts(None) == [] == model.punts("")
    try:
        model.punts(["FT"])
        raise AssertionError("punted a category that doesn't exist")
    except KeyError:
        pass
    # recent(): each game weighs 0.5^(days ago / RECENT), GP the real count; hl None: the plain mean
    g2 = pd.DataFrame([{**line("Twin", 180, PTS=p), "GAME_DATE": pd.Timestamp(d)}
                       for p, d in ((10, "2026-09-16"), (30, "2026-10-31"))]).assign(key="twin")
    r = model.recent(g2, "2026-10-31")
    assert r.at["twin", "GP"] == 2 and abs(r.at["twin", "PTS"] - (0.5 * 10 + 30) / 1.5) < 1e-9
    assert model.recent(g2, "2026-10-31", None).at["twin", "PTS"] == 20

    # ROS: 5 games of 40 PTS barely moves a 20-PTS baseline (k=20 -> 20% weight; on the same shots, so what the shots
    # don't explain, at SHRINK); rookies start near fringe level
    ros = model.ros(base, cur)
    assert abs(ros.at["player 150", "PTS"] - (0.2 * 40 + 0.8 * base.at["player 150", "PTS"])) < 1e-9
    # A4: a percentage leans on this season far slower than shot volume: a 60% FT start (career 80%) on 5 FTA a game
    # projects 77.1% after 10 games (PCT_K 60 games of his FTA; one k for all gave 73.3%), FGA 2/3 of the way to 12
    b3 = model.keyed(pd.DataFrame([line("Shooter", 150, FTM=4.0, FTA=5.0, FGA=9.0)]))
    c3 = model.keyed(pd.DataFrame([line("Shooter", 150, gp=10, FTM=3.0, FTA=5.0, FGA=12.0)]))
    s3 = model.ros(b3, c3).loc["shooter"]
    assert np.isclose(s3.FTM / s3.FTA, (10 * 5 * 0.6 + model.PCT_K["FT"] * 5 * 0.8) / (10 * 5 + model.PCT_K["FT"] * 5))
    assert 0.77 < s3.FTM / s3.FTA < 0.772 and np.isclose(s3.FGA, (10 * 12 + model.RATE_K["FGA"] * 9) / (10 + model.RATE_K["FGA"]))
    # ...and a veteran's prior production per minute moves with age (AGE_SLOPE): a 33-year-old's 4.5% under a 27's
    old = model.keyed(pd.DataFrame([{**line("Vet", 150), "AGE": 32}, {**line("Kid", 150), "AGE": 26}]))
    pa = model.prior(model.baseline(old, old), model.experts({}, {}, old, old.index))
    assert np.isclose(pa.at["vet", "PTS"] / pa.at["kid", "PTS"], (1 + 6 * model.AGE_SLOPE) / 1) and pa.at["vet", "MIN"] == pa.at["kid", "MIN"]
    # experts(): ESPN's line where it has him (B22, Nov 25: Yahoo first tied it and was worse for players out on the
    # snapshot), Yahoo's only where ESPN has none
    yl = {"Player 100": {"PTS": 1.7, "REB": 1.0, "AST": 0.2}, "Player 101": {"PTS": 9.0, "REB": 4.0, "AST": 1.0}}
    el = {"Player 100": {"MIN": 20.0, "PTS": 8.0, "REB": 5.0, "AST": 1.0}}
    ex = model.experts(yl, el, base, base.index)
    assert ex.at["player 100", "src"] == "ESPN" and ex.at["player 100", "PTS"] == 8.0 and ex.at["player 101", "src"] == "Yahoo"
    # ...and with no ESPN line, one under half of the baseline's or this season's (3+ games) is the same junk (Nov 4
    # audit: Kobe Sanders 1.9 points, 11.0 this season): no expert line at all, so prior()'s bench line
    yl = {"Player 102": {"PTS": 2.0, "REB": 0.8, "AST": 0.2},   # baseline ~24: junk
          "Player 103": {"PTS": 9.0, "REB": 3.0, "AST": 1.0},   # baseline-sized, but 33 a game in 3 games this season
          "Player 104": {"PTS": 9.0, "REB": 3.0, "AST": 1.0},   # the same in 2 games: too few to say
          "Player 105": {"PTS": 14.0, "REB": 5.0, "AST": 3.0}}
    c3 = model.keyed(pd.DataFrame([line("Player 103", 103, gp=3, PTS=25, REB=5, AST=3),
                                   line("Player 104", 104, gp=2, PTS=25, REB=5, AST=3)]))
    ex = model.experts(yl, {}, base, base.index, c3)
    assert "player 102" not in ex.index and "player 103" not in ex.index, ex.index.tolist()
    assert ex.loc[["player 104", "player 105"], "src"].eq("Yahoo").all()

    # trades: upgrade accepted, downgrade declined, 2 scrubs for a star declined (replacement adjustment)
    assert lg.trade(["Player 150"], ["Player 199"])["verdict"] == "accept"
    assert lg.trade(["Player 198"], ["Player 151"])["verdict"] == "decline"
    for bad in ([["Player 199"], ["Player 151"]], [["Player 150"], ["Player 154"]], [["Player 150"], ["Player 120"]]):
        try:
            lg.trade(*bad)
            raise AssertionError(f"accepted impossible trade {bad}")
        except KeyError:
            pass
    assert lg.trade(["Player 198"], ["Player 151", "Player 155"])["verdict"] == "decline"

    # what they want: every player's worth to them (win % with him minus with the best free agent in his spot), your
    # best first, who they'd drop; one yardstick both sides, so a 1-for-1's gain for them is about the difference
    w = lg.wants("Them")
    worth = [x["worth"] for x in w["give"]]
    assert worth == sorted(worth, reverse=True) and w["give"][0]["name"] == "Player 198" and worth[0] > 0
    assert all(len(x["they_drop"]) == 1 for x in w["give"])  # a full roster drops one for him
    assert set(w["keep"]) == set(lg.names(lg.rosters["Them"])) and w["keep"]["Player 199"] == max(w["keep"].values())
    # (their side only: trade() also counts you weaker as their opponent, all of it in a 2-team league, 1/11 in 12)
    mine, now = {x["name"]: x["worth"] for x in w["give"]}, lg.outlooks["Them"]["win"]
    for a, b in (("Player 198", "Player 151"), ("Player 174", "Player 175"), ("Player 150", "Player 199")):
        tk, _, _, til = lg._after("Them", [lg.find(b)], [lg.find(a)])
        swap = 100 * (lg.outlook("Them", {"Them": lg.vec(tk, til)})["win"] - now)
        assert abs(swap - (mine[a] - w["keep"][b])) < 0.5, (a, b, swap)  # about: odds aren't additive
    try:
        lg.wants("Me")
        raise AssertionError("wants accepted your own team")
    except KeyError:
        pass

    # punting a category removes it from value
    full, punted = lg.value(["player 190"]).iloc[0], lg.value(["player 190"], punt=["PTS"]).iloc[0]
    assert abs((full - punted) - lg.z.at["player 190", "PTS"]) < 1e-9

    # hot start: sell high only when the market prices him well above his worth to you (Nov 1: Paul George ran +3.5
    # with the market 28% under him). Without Yahoo ranks the market is perceived value, which half believes a 5-game
    # run (14% over: no); with Yahoo's current rank chasing it, 60% over
    assert lg.player("player 150")["trend"] == "up" and lg.movers()["window"] == "this season"  # no box scores here
    assert lg.movers()["sell_high"] == []
    rk = lambda team, name, pre, now: [{**p, "rank": {"pre": pre, "cur": now}} if p["name"] == name else p
                                       for p in lg.snap["teams"][team]]
    hyped = model.League({**lg.snap, "teams": {**lg.snap["teams"], "Me": rk("Me", "Player 150", 30, 1)}}, base, cur)
    assert [(p["name"], p["edge"] >= 15) for p in hyped.movers()["sell_high"]] == [("Player 150", True)]
    # Hot & cold prices on Yahoo's current rank more than trades do (HOT_CHASE, Martin, Nov 2), and only there: Pre 80,
    # Cur 5 after 5 games is #20 to Hot & cold, a sell, and #44 on the trade market, which wouldn't make him one
    h = model.League({**lg.snap, "teams": {**lg.snap["teams"], "Me": rk("Me", "Player 150", 80, 5)}}, base, cur)
    assert (h.hot_market.at["player 150", "rank"], h.market.at["player 150", "rank"]) == (20, 44)
    assert [(p["name"], p["price_rank"]) for p in h.movers()["sell_high"]] == [("Player 150", 20)]
    model.HOT_CHASE, hot = model.CHASE, model.HOT_CHASE
    assert model.League(h.snap, base, cur).movers()["sell_high"] == []
    model.HOT_CHASE = hot
    # buy low: cold on other teams, above the waiver level, priced well under his worth to you (Yahoo's rank sank).
    # Pickups: hot free agents who'd raise your win %, not a hot scrub (Nov 1: Mo Bamba, below the waiver level)
    cur2 = cur.copy()
    cur2.loc["player 159", "PTS"], cur2.loc["player 139", "PTS"] = 0, 40  # one of Them's cold, a scrub hot
    snap2 = {**lg.snap, "teams": {**lg.snap["teams"], "Them": rk("Them", "Player 159", 60, 400)},
             "free_agents": lg.snap["free_agents"] + [{"name": "Hot FA", "pos": "", "status": ""}]}
    base2 = pd.concat([base, model.keyed(pd.DataFrame([line("Hot FA", 185)]))])
    cur2 = pd.concat([cur2, model.keyed(pd.DataFrame([line("Hot FA", 185, gp=5, PTS=40)]))])
    lg2 = model.League(snap2, base2, cur2)
    mv = lg2.movers()
    assert "Player 159" in [p["name"] for p in mv["buy_low"]] and [p["name"] for p in mv["pickups"]] == ["Hot FA"]
    assert lg2.player("player 139")["trend"] == "up"
    assert all(p["team"] not in (lg2.me, "FA") and p["gap"] <= -model.trend_cut(p["form_gp"]) and p["edge"] <= -15
               for p in mv["buy_low"])
    assert all(p["team"] == "FA" and p["gap"] >= model.trend_cut(p["form_gp"]) and p["gain"] >= model.MOVE * lg2.s
               for p in mv["pickups"])
    # M8: the cutoff shrinks with games in the window, TREND at TREND_GP and x sqrt(TREND_GP / games) (one standard
    # deviation of a 14-day gap at each count): a gap between the 7-game and 3-game cutoffs gets an arrow over 7
    # games, none over 3
    assert np.isclose(model.trend_cut(model.TREND_GP), model.TREND) and model.trend_cut(3) > model.trend_cut(7)
    gaps = (lg2.value(frame="form") - lg2.value(lg2.form_gp.index)).abs()
    mid = gaps[gaps < 0.01].index[0]  # a player in form as usual, then 3.0 hotter in one category
    z0, gp0 = lg2.zform.loc[mid].copy(), lg2.form_gp[mid]
    lg2.zform.loc[mid, lg2.cats[0]] += 3.0
    lg2.form_gp[mid] = 7
    assert lg2.player(mid)["trend"] == "up"
    lg2.form_gp[mid] = 3
    assert "trend" not in lg2.player(mid)
    lg2.zform.loc[mid], lg2.form_gp[mid] = z0, gp0
    # ... unless he's out for over a tenth of the games left (Oct 30: Champagnie, out till Feb 25, was listed)
    days = [str(model.date(2026, 10, 26) + model.timedelta(3 * i)) for i in range(55)]
    hurt = lambda back: model.League(snap2, base2, cur2, today=model.date(2026, 10, 26), sched={"XXX": days},
                                     inj={"Hot FA": {"status": "O", "note": "", "return": back}}).movers()["pickups"]
    assert "Hot FA" not in [p["name"] for p in hurt("2027-02-25")] and "Hot FA" in [p["name"] for p in hurt("2026-10-27")]
    # buy low counts the games he'll play too (Nov 2: Jalen Williams, out till March, was listed on his per-game value)
    out = lambda back: model.League(snap2, base2, cur2, today=model.date(2026, 10, 26), sched={"XXX": days},
                                    inj={"Player 159": {"status": "O", "note": "", "return": back}}).movers()["buy_low"]
    assert "Player 159" not in [p["name"] for p in out("2027-03-01")] and "Player 159" in [p["name"] for p in out("2026-10-27")]
    # a rest day is one game off, not an injury (Nov 2: George and Black, back-to-backs): REST, not O, even over Yahoo's
    # O; it misses the same game an O with that date would; "the rest of Sunday's game" is an injury; once played, no tag
    sat = lambda note, back="2026-10-29", tag="": model.League(
        {**snap2, "teams": {**snap2["teams"], "Me": [{**p, "status": tag} if p["name"] == "Player 150" else p
                                                    for p in snap2["teams"]["Me"]]}},
        base2, cur2, today=model.date(2026, 10, 26), sched={"XXX": days},
        inj={"Player 150": {"status": "O", "note": note, "return": back}}).player("player 150")
    rest, hurt_ = sat("Player 150 will be rested Monday."), sat("Player 150 (knee) is out for the rest of Sunday's game.")
    assert (rest["status"], hurt_["status"], sat("He'll be rested.", tag="O")["status"]) == ("REST", "O", "REST")
    assert "REST" not in model.OUT and rest["avail"] == hurt_["avail"] and sat("(rest)", back="2026-10-26")["status"] == ""
    assert sat("Player 150 has been ruled out for Monday's game due to rest.")["status"] == "REST"  # Turner, Nov 11
    # one gone from the game is out for the season whatever placeholder ESPN dates (Nov 6: Porziņģis, Jan 2)
    gone = sat("Player 150 announced he's stepping away from basketball.", back="2026-11-20")
    assert gone["avail"] == 0 and sat("Player 150 (knee) is out.", back="2026-11-20")["avail"] > 0
    # one yet to play this season is on ESPN's team, not last season's (Nov 6: Tobias Harris, DET -> SAS); one with
    # games keeps this season's
    moved = model.League(snap2, base2, cur2, today=model.date(2026, 10, 26), sched={"XXX": days}, inj={
        n: {"status": "O", "note": "", "return": "2026-11-20", "team": "SA"} for n in ("Nikola Jokić", "Player 150")})
    assert (moved.nba["nikola jokic"], moved.nba["player 150"]) == ("SAS", "XXX")
    # ...and a Yahoo tag that ESPN's feed, fetched after the pull, no longer lists is stale (Nov 5: Tatum rested Nov 4,
    # the night pull kept his O, ESPN dropped him and the O cut him to 61% all season): no cut. A feed from before the
    # pull, or an empty one (ESPN down), keeps the tag
    tagged = lambda inj, at: model.League(
        {**snap2, "pulled": "2026-10-26T09:00:00-07:00",  # 16:00 UTC
         "teams": {**snap2["teams"], "Me": [{**p, "status": "O"} if p["name"] == "Player 150" else p for p in snap2["teams"]["Me"]]}},
        base2, cur2, today=model.date(2026, 10, 26), sched={"XXX": days}, inj=inj, inj_at=at).player("player 150")
    other, utc = {"Player 151": {"status": "O", "note": "", "return": "2026-11-20"}}, lambda h: model.datetime(
        2026, 10, 26, h, tzinfo=model.timezone.utc).timestamp()
    assert tagged(other, utc(18))["status"] == "" and tagged(other, utc(18))["avail"] > tagged(other, utc(15))["avail"]
    assert tagged(other, utc(15))["status"] == tagged({}, utc(18))["status"] == tagged(other, None)["status"] == "O"
    # ...but an O from today's afternoon pull is tonight's news (Dec 16: Paul George, in his IL slot, not on ESPN's list yet):
    # out today, back tomorrow, so his IL slot keeps him and his spot stays open; the next day the old rule clears it
    late = lambda day: model.League(
        {**snap2, "pulled": "2026-10-26T16:42:00-07:00",
         "teams": {**snap2["teams"], "Me": [{**p, "status": "O"} if p["name"] == "Player 150" else p for p in snap2["teams"]["Me"]]}},
        base2, cur2, today=day, sched={"XXX": ["2026-10-26", "2026-10-27", "2026-10-28"]}, inj=other,
        inj_at=model.datetime(2026, 10, 27, 1, tzinfo=model.timezone.utc).timestamp())
    l0, l1 = late(model.date(2026, 10, 26)), late(model.date(2026, 10, 27))
    assert l0.meta["player 150"]["status"] == "O" and l0.game_days("player 150", "2026-10-28") == ["2026-10-27", "2026-10-28"]
    assert l1.meta["player 150"]["status"] == "" and "player 150" not in l1.inj

    # matchup math: symmetric, identical teams are a coin flip, better players raise your odds
    A, B = lg.vecs["Me"], lg.vecs["Them"]
    p_ab, p_ba = model.match_prob(model.cat_probs(A, B, model.CATS)), model.match_prob(model.cat_probs(B, A, model.CATS))
    assert abs(p_ab + p_ba - 1) < 1e-6
    assert abs(model.match_prob(model.cat_probs(A, A, model.CATS)) - 0.5) < 1e-9
    assert abs(model.phi(np.array(1.96)) - 0.975) < 1e-3
    # Play for FG% with everyone sat: rounding leaves -1e-13 shots, which was NaN odds the lineup search took as its best (Dec 21)
    none = np.zeros(len(model.RAW)); none[model.RAW.index("FGM")], none[model.RAW.index("FGA")] = 1e-13, -1e-13
    assert model.cat_probs(none, B, ["FG%"])[0] < 1e-6
    upgraded = A - lg.vec(["player 150"]) + lg.vec(["player 199"])
    assert model.match_prob(model.cat_probs(upgraded, B, model.CATS)) > p_ab
    # the better roster ("Them" holds the odd-numbered, slightly better players) is favoured and ranked first
    st = lg.standings()
    assert st["Them"]["rank"] == 1 and st["Them"]["win"] > 0.5 > st["Me"]["win"]
    # scoring: a categories league (the default) scores a week by the share of categories won, a one-win league by
    # the chance to win the matchup, which moves more per trade (its cutoffs are scaled by CAT_SCALE)
    o = lg.outlook("Me")
    assert lg.scoring == "categories" and abs(o["win"] - np.mean(list(o["odds"].values()))) < 1e-9
    ow = model.League({**lg.snap, "settings": {**lg.snap["settings"], "scoring": "one_win"}}, base, cur)
    assert ow.s == 1 and lg.s == model.CAT_SCALE
    assert ow.standings()["Me"]["win"] == round(float(p_ab), 3) != st["Me"]["win"]
    assert ow.trade(["Player 150"], ["Player 199"])["net"] > lg.trade(["Player 150"], ["Player 199"])["net"] > 0
    # M9: this week's categories move together, one shared factor at WEEK_LOAD (counting stats +, TO -, FG% / FT% 0).
    # Each category's own odds stay (the factor averages out of them), a favourite is less sure than independent
    # categories say, it's symmetric, an all-but-decided week (banked) barely moves, load 0 is the independent rule.
    # This week (_wscore) uses it; season numbers (_score, One Win's too) and a categories league's scores don't
    pc = model.cat_probs(upgraded, B, model.CATS)
    lam = np.array([0, 0] + [model.WEEK_LOAD] * 6 + [-model.WEEK_LOAD])
    back = sum(wi * model.phi((model.phinv(pc) + lam * xi) / np.sqrt(1 - lam ** 2)) for xi, wi in zip(*model.GH))
    assert np.allclose(back, pc, atol=1e-6) and abs(model.phinv(np.array(0.975)) - 1.959964) < 1e-5
    m0, m1 = model.match_prob(pc), model.match_prob(pc, model.CATS, model.WEEK_LOAD)
    assert abs(m1 - 0.5) < abs(m0 - 0.5) and abs(model.match_prob(1 - pc, model.CATS, model.WEEK_LOAD) - (1 - m1)) < 1e-9
    fav = np.array([0.7, 0.6, 0.75, 0.8, 0.7, 0.75, 0.65, 0.6, 0.3])
    assert model.match_prob(fav) - model.match_prob(fav, model.CATS, model.WEEK_LOAD) > 0.02
    done = np.where(fav > 0.5, 0.999, 0.001)  # Sunday night: every category all but decided
    assert abs(model.match_prob(done) - model.match_prob(done, model.CATS, model.WEEK_LOAD)) < 1e-3
    assert model.match_prob(pc, model.CATS, 0) == m0 == ow._score(pc) and ow._wscore(pc) == m1 and lg._wscore(pc) == lg._score(pc)

    # trade verdicts come from the matchup model in 9-cat and update both rosters
    r = lg.trade(["Player 150"], ["Player 199"])
    assert r["unit"] == "win%" and r["win_after"] > r["win"] and r["their_win_after"] < r["their_win"]
    r = lg.trade(["Player 198"], ["Player 151", "Player 155"])
    assert len(r["you_drop"]) == 1 and len(r["they_add"]) == 1
    # breakdown: both sides per category, every opponent, both rosters with moves marked, flags
    assert set(r["cats_detail"]) == set(model.CATS) and 30 < r["cats_detail"]["FG%"]["you"]["total"][0] < 70
    assert set(r["vs"]) == {"Them"} and set(r["standings"]) == {"Me", "Them"}
    # Head-to-head by category: one opponent, so it's the league-wide breakdown, and its average is the row's odds
    assert r["vs_cats"]["Them"] == {c: {"odds": d["you"]["odds"], "them": d["them"]["total"]} for c, d in r["cats_detail"].items()}
    assert all(abs(np.mean([d["odds"][i] for d in r["vs_cats"]["Them"].values()]) - r["vs"]["Them"][i]) < 0.11 for i in (0, 1))
    moves = {p["name"]: p["move"] for p in r["roster_after"]["you"]}
    assert moves[r["you_drop"][0]] == "drop" and "Player 198" not in moves
    assert {p["name"] for p in r["roster_after"]["them"] if p["move"] == "add"} == set(r["they_add"])
    assert any("only 5 games" in f for f in r["flags"])  # synthetic season is 5 games old
    bad = lg.trade(["Player 198"], ["Player 151"])
    assert bad["standings"]["Them"]["rival"] and any("trade partner" in f for f in bad["flags"])

    # injuries: an "INJ" tag lowers a player's expected weekly contribution
    lg.meta["player 199"] = {**lg.meta["player 199"], "status": "INJ"}
    assert lg._availability(base, cur)[1]["player 199"] < lg.avail["player 199"]
    # ...if he sat his team's last game. Played it: the tag cuts nothing (M5, backtest.py availability)
    day = lambda d, *ks: pd.DataFrame({"key": list(ks), "TEAM_ABBREVIATION": "XXX", "GAME_DATE": pd.Timestamp(d)})
    lg.logs = pd.concat([day("2026-10-26", "player 199"), day("2026-10-27", "player 198")])
    assert lg._availability(base, cur)[1]["player 199"] < lg.avail["player 199"]
    lg.logs = day("2026-10-27", "player 199")
    tagged = lg._availability(base, cur)
    lg.meta["player 199"]["status"] = ""
    assert tagged[1]["player 199"] == lg._availability(base, cur)[1]["player 199"]
    lg.meta["player 199"]["status"] = "INJ"
    # ... of his team's games in the box scores, not the most anyone has played (Oct 30: PHX had 3 when others had
    # 6), and this week, having played his team's last game, his next game plays at the late-news chain (M27:
    # fresh_plays(), 1 - HAZARD x his missing share); a player who sat it keeps his rest-of-season rate
    rate, _, _, week, fresh = tagged
    assert rate["player 199"] == model.availability(base.GP[["player 199"]], cur.GP[["player 199"]], 1)["player 199"]
    assert abs(week["player 199"] - (1 - model.HAZARD * model.B2B[1] * (1 - rate["player 199"]))) < 1e-12 and week["player 198"] == rate["player 198"]
    assert "player 199" in fresh and "player 198" not in fresh
    lg.logs = None
    # availability (N9): one lost season isn't fragility (the baseline keeps his better season: 58, not 5), a repeat
    # absentee (41 at best) stays below him, this season's games count, and a rookie starts from 85%
    kess = model.baseline(*(model.keyed(pd.DataFrame([line("Kess", 100, gp=n)])) for n in (5, 58)))
    a = model.availability(pd.Series([kess.GP["kess"], 41, np.nan]), pd.Series([3, 3, 3]), 3)
    assert kess.GP["kess"] == 58 and a[0] > a[1] and a[2] == (3 + model.AVAIL_K * 0.85) / (3 + model.AVAIL_K)
    assert model.availability(pd.Series([82]), pd.Series([20]), 20)[0] > model.availability(pd.Series([82]), pd.Series([10]), 20)[0]
    # one long absence that's behind him doesn't count (Dec 31, Ingram): out 15, then 12 played. Still counted: back 5
    # games only, the same misses spread out; and a traded player's new team's earlier games aren't an absence
    d = list(pd.date_range("2026-10-20", periods=27))
    gl = lambda k, days, t="XXX": pd.DataFrame({"key": k, "TEAM_ABBREVIATION": t, "GAME_DATE": days})
    h = model.healed(pd.concat([gl("iron", d), gl("iron y", d, "YYY"), gl("healed", d[15:]), gl("just back", d[:7] + d[22:]), gl("often", d[::2]),
                                gl("traded", d[:12]), gl("traded", d[12:], "YYY"), gl("mid", d[:5] + d[16:])]))
    assert h.to_dict() == {"healed": 15, "mid": 11}
    # a player no expert projects (M26) has the fringe line's part of his baseline at BENCH_MIN minutes, his rates kept
    # (Felix Okpara, 1 game at 1 minute, projected 22 minutes off the fringe line's 26); a projected one keeps his; and
    # a rookie with no line starts at BENCH_MIN minutes on the fringe line's rates
    two = model.keyed(pd.DataFrame([line("Deep", 100, MIN=4.0, gp=3), line("Known", 100, MIN=4.0, gp=3)]))
    deep = model.baseline(pd.concat([base, two]), pd.concat([base, two]))  # the fringe line: 141st-200th in minutes (13.7 here)
    pj0 = model.experts({}, {"Known": {"MIN": 4.0, "PTS": 1.0}}, deep, deep.index)
    pre0 = model.prior(deep, pj0)
    assert model.BENCH_MIN
    want = deep.at["deep", "MIN"] - deep.at["deep", "PULL_MIN"] + deep.at["deep", "PULL"] * model.BENCH_MIN
    assert np.isclose(pre0.at["deep", "MIN"], want) and not np.isclose(want, deep.at["deep", "MIN"])
    assert np.isclose(pre0.at["deep", "PTS"] / pre0.at["deep", "MIN"], deep.at["deep", "PTS"] / deep.at["deep", "MIN"])
    assert np.isclose(pre0.at["known", "MIN"], (1 - model.PROJ_W) * deep.at["known", "MIN"] + model.PROJ_W * 4.0)
    rk = model.ros(base, cur.loc[["rookie guy"]].assign(GP=0)).loc["rookie guy"]  # before his first game
    fr = base.nlargest(200, "MIN").tail(60)
    assert np.isclose(rk.MIN, model.BENCH_MIN) and np.isclose(rk.PTS / rk.MIN, fr.PTS.mean() / fr.MIN.mean())

    # finder honours its own rules
    for idea in lg.ideas("fair"):
        d = idea["market"]["diff_pct"]
        assert idea["net"] >= lg.s - 0.05 and abs(d) <= 15
    for idea in lg.ideas("finesse"):
        assert idea["net"] >= 1.5 * lg.s - 0.05 and idea["market"]["diff_pct"] <= model.EVEN

    # tiers: your gain, theirs (win %) and the market gap (% you gain on market). Fair is the market within 15% either
    # way; hard (you win on market) also takes a gap up to 30% your way when both teams gain (Martin, Oct 26; in fair,
    # both ways, until Oct 28). No tier overpays over 30%; max_overpay only tightens
    s = lg.s
    assert lg._tier("fair", 2 * s, -5 * s, -14) and not lg._tier("fair", 2 * s, -5 * s, -20)
    assert not lg._tier("fair", 2 * s, 0.1, 25) and not lg._tier("fair", 2 * s, 0.1, -25)
    assert lg._tier("hard", 2 * s, 0.1, 25) and not lg._tier("hard", 2 * s, -0.1, 25) and not lg._tier("hard", 2 * s, 0.1, 35)
    assert not lg._tier("hard", 0.5 * s, 0.1, 25) and lg._tier("easy", 2 * s, 0.1, -25)
    assert not lg._tier("fair", 2 * s, 0.1, -12, max_overpay=10) and lg._tier("fair", 2 * s, 0.1, -8, max_overpay=10)
    assert lg._tier("easy", s, 0, -20) and not lg._tier("easy", s, 0, 0)  # easy: they win on market
    assert lg._tier("hard", 4 * s, -5 * s, 60) and not lg._tier("hard", 4 * s, 0, 0)  # hard: you do
    assert lg._tier("finesse", 2 * s, -2 * s, 0) and not lg._tier("finesse", 2 * s, -2 * s, 10)
    assert not any(lg._tier(t, 9, 9, -31) for t in model.TIERS)
    assert model.accept(-10, 0) == "Likely yes" and model.accept(25, 0.1) == "Maybe" and model.accept(25, -0.1) == "Long shot"
    assert model.priced(100, 65)["verdict"] == "you overpay 35%" and model.priced(65, 100)["diff_pct"] == 35
    assert model.priced(50, 52)["verdict"] == "even" and model.priced(0, 0)["diff_pct"] == 0

    # market: Yahoo's preseason rank blended with its current one by GP / (GP + CHASE) (5 games: a fifth) as a geometric
    # mean, re-ranked; players Yahoo didn't rank take the model's. Value = 100 x MARKET^(rank - 1). Oct 28's real case:
    # a cold-starting Brunson (Pre 27, Cur 217) stays ahead of a hot Paul George (Pre 75, Cur 23): 41 vs 59. Averaging
    # ranks at HYPE's weight put him behind (90 vs 58)
    rk = lambda ps, name, pre, now: [{**p, "rank": {"pre": pre, "cur": now}} if p["name"] == name else p for p in ps]
    mk = model.League({**lg.snap, "teams": {"Me": rk(lg.snap["teams"]["Me"], "Player 170", 27, 217),
                                            "Them": rk(lg.snap["teams"]["Them"], "Player 171", 75, 23)}}, base, cur)
    m = mk.market
    assert m.at["player 170", "yahoo"] and not m.at["player 174", "yahoo"] and mk.player("player 174")["mkt_model"]
    assert m.at["player 170", "rank"] < m.at["player 171", "rank"]
    assert sorted(m["rank"]) == list(range(1, len(m) + 1)) and np.allclose(m.value, 100 * model.MARKET ** (m["rank"] - 1))
    # ... and a player outside the league (no game this season, no injury listing, not in the snapshot) ranks after
    # everyone in it, however good his line: Jokić here (Oct 30: Westbrook #170 and Chris Paul #164 pushed Yahoo's down)
    assert m.at["nikola jokic", "rank"] == len(m) and "nikola jokic" not in mk.here
    # with the league's draft (an API pull) the starting price is the pick, not Yahoo's preseason rank (Edwards: 5th
    # vs 79); a drafted player Yahoo doesn't rank still gets a league price (yahoo True). An undrafted pickup's form takes
    # over at HOT_CHASE's pace (Anthony Black, Nov 23): a hot undrafted George climbs past where no draft had him
    dr = model.League({**mk.snap, "draft": {"Player 170": 80, "Player 174": 3}}, base, cur).market
    assert dr.at["player 171", "rank"] < dr.at["player 170", "rank"] and dr.at["player 174", "yahoo"]
    assert dr.at["player 174", "rank"] < m.at["player 174", "rank"] and dr.at["player 171", "rank"] < m.at["player 171", "rank"]
    # rest of season (Nov 24, LaMelo): ESPN projecting a drafted player like the league's best moves his price up;
    # an undrafted one (George) keeps his form, whatever ESPN says
    top = cur.loc[cur.PTS.idxmax(), ["MIN", *model.RAW]].to_dict()
    pj = {**{cur.at[k, "PLAYER_NAME"]: cur.loc[k, ["MIN", *model.RAW]].to_dict() for k in cur.index}, "Player 170": top, "Player 171": top}
    ros_lg = lambda: model.League({**mk.snap, "draft": {"Player 170": 80, "Player 174": 3}}, base, cur, proj=pj).market
    old_rw, model.ROS_WEIGHT = model.ROS_WEIGHT, 0.5
    try:
        ro = ros_lg()
    finally:
        model.ROS_WEIGHT = old_rw
    assert ro.at["player 170", "rank"] < dr.at["player 170", "rank"] and ro.at["player 171", "rank"] <= dr.at["player 171", "rank"] + 1
    # off as shipped (Nov 25: ESPN's file is preseason, Boozer at #72): ESPN's projection moves nobody's price
    assert model.ROS_WEIGHT == 0 and ros_lg().at["player 170", "rank"] == dr.at["player 170", "rank"]
    # A9c (Nov 25, Ingram drafted 97th while out): a drafted player who missed his team's first OUT_START games and is
    # back starts from his ESPN rank, not his pick; 4 games missed, or still on the injury list, keeps the pick
    bk = model.League({**mk.snap, "draft": {"Player 170": 80, "Player 174": 3}}, base, cur, proj=pj)
    t, dd = bk.nba["player 170"], pd.date_range("2026-10-21", periods=8)
    games = lambda missed: pd.DataFrame({"key": ["player 175"] * 8 + ["player 170"] * (8 - missed), "TEAM_ABBREVIATION": t,
                                         "GAME_DATE": [*dd, *dd[missed:]]})
    bk.logs = games(model.OUT_START)
    assert bk.back_from_draft() >= {"player 170"} and "player 175" not in bk.back_from_draft()
    bk.__dict__.pop("market")  # cached at load (League.spot)
    assert bk.market.at["player 170", "rank"] < ro.at["player 170", "rank"]
    bk.logs = games(model.OUT_START - 1)
    assert "player 170" not in bk.back_from_draft()
    bk.logs, bk.inj = games(model.OUT_START), {"player 170": {"status": "O"}}
    assert "player 170" not in bk.back_from_draft()
    # out with a return date: the price drops by OUT_DISCOUNT x the share of his team's games he misses (Martin, Nov 23,
    # Edwards out to late January at #4), so out longer costs more and back tomorrow next to nothing
    days = [str(model.date(2026, 10, 26) + model.timedelta(3 * i)) for i in range(55)]
    nba = mk.nba["player 170"]
    out = lambda back: model.League(mk.snap, base, cur, today=model.date(2026, 10, 26), sched={nba: days},
                                    inj={"Player 170": {"status": "O", "note": "", "return": back}}).market.at["player 170", "rank"]
    assert out("2027-02-25") > out("2026-12-01") > m.at["player 170", "rank"] - 1 and out("2026-10-27") <= m.at["player 170", "rank"] + 1
    # drop cost: the side taking more players gives up its drops' market value; the other's open spot is worth the
    # waiver level (spot), whoever fills it: a free agent is free. Players traded together count as a package
    r = lg.trade(["Player 198"], ["Player 151", "Player 155"])
    mv = lambda ns: sum(lg.market.at[lg.find(n), "value"] for n in ns)
    pk = lambda ns: model.package(lg.market.at[lg.find(n), "value"] for n in ns)
    assert abs(r["market"]["get"] - (pk(["Player 151", "Player 155"]) - mv(r["you_drop"]))) < 0.1
    assert r["they_add"] and abs(r["market"]["give"] - (mv(["Player 198"]) + lg.spot)) < 0.1
    # consolidation (Martin, Oct 30): a package counts its best player in full and each next one at PACKAGE times the
    # one before, whatever order it comes in, so three players for one cost more than their market sum, a 1-for-1 is
    # priced as before, and the side sending more players looks worse on the market than on the plain sum
    assert model.package([10, 40, 20]) == 40 + 20 * model.PACKAGE + 10 * model.PACKAGE ** 2 and model.package([7]) == 7
    three = (["Player 198", "Player 194", "Player 190"], ["Player 199"])
    r = lg.trade(*three)
    assert abs(r["market"]["give"] - (pk(three[0]) - mv(r["they_drop"]))) < 0.1
    assert any(f.startswith("3-for-1: the market counts the 3 players you send as") for f in r["flags"])
    model.PACKAGE, package = 1.0, model.PACKAGE
    plain = lg.trade(*three)["market"]
    model.PACKAGE = package
    assert plain["give"] > r["market"]["give"] and plain["diff_pct"] < r["market"]["diff_pct"]
    # ... and the plain sums ride along as "sum" (Martin, Oct 31: see both), the package still what acceptance reads
    assert r["market"]["sum"] == {k: v for k, v in plain.items() if k != "sum"}
    assert abs(lg.trade(["Player 198"], ["Player 199"])["market"]["give"] - mv(["Player 198"])) < 0.06
    assert abs(lg.spot - lg.market["value"].reindex(lg._waiver_level(lg.value())).mean()) < 1e-9
    assert any(f.startswith("You overpay on the market") for f in lg.trade(["Player 198"], ["Player 151"])["flags"])
    # a player named twice counts once (AI tool input comes through _check)
    assert lg.trade(["Player 198", "player 198"], ["Player 151"])["market"] == lg.trade(["Player 198"], ["Player 151"])["market"]
    assert any(f.startswith("Lowball") for f in lg.trade(["Player 150"], ["Player 199"])["flags"])
    # after_trade: the league as trade() scores it, the drop back on waivers and the pickup off them
    deal = (["Player 198"], ["Player 151", "Player 155"])
    r, at = lg.trade(*deal, free=False), lg.after_trade(*deal)
    assert round(100 * at.outlook("Me")["win"], 1) == r["win_after"] and at.trades[0]["market"] == r["market"]
    assert round(100 * at.outlook("Them")["win"], 1) == r["their_win_after"] and lg.trades == []
    assert lg.find(r["you_drop"][0]) in at.fa and lg.find(r["they_add"][0]) in at.rosters["Them"]
    assert lg.find(r["they_add"][0]) not in at.fa and "player 198" in at.rosters["Them"]
    assert lg.names(at.trades[0]["drop"]) == r["you_drop"] and at.trades[0]["add"] == []

    # search: this 2-team league is zero-sum with z-scores spread +-46, so the real tiers find little; the mechanics
    # (pins always in, locks never in, 3-player sides, filters) run on a loose test-only tier
    model.TIERS["hard"], hard = (0.5, -20, -np.inf, np.inf), model.TIERS["hard"]
    hits = lg.search(get=["Player 199"], lock=["Player 198"], tier="hard", limit=20000)
    assert hits and all("Player 199" in x["get"] and "Player 198" not in x["give"] for x in hits)
    assert any(len(x["give"]) == 3 for x in hits)
    # role players only (Q14): nobody in the market's top 10 on either side, except a pinned player; with everyone
    # on your side locked there's nothing to search
    top = set(lg.names(lg.market.index[lg.market["rank"] <= 10]))
    role = lg.search(get=["Player 199"], tier="hard", limit=200, outside=10)
    assert lg.search(get=["Player 199"], tier="hard", outside=60) == []
    assert "Player 199" in top and role and all(not (set(x["give"]) | set(x["get"]) - {"Player 199"}) & top for x in role)
    assert any(top & set(x["give"]) for x in hits)  # without it, top players are offered
    # search prices a deal like trade() does (same drops and pickups), 3-for-1s included
    for x in [h for h in hits if len(h["give"]) == 3][:3] + hits[:3]:
        assert lg.trade(x["give"], x["get"])["market"] == x["market"], x
    shop = lg.search(give=["Player 150"], get=["Player 199"], tier="hard")
    assert shop and all("Player 150" in x["give"] for x in shop)
    cons = lg.search(get=["Player 199"], tier="hard", shape="consolidate")
    assert cons and all(len(x["give"]) > len(x["get"]) for x in cons)
    assert all(x["score"] > 0 for x in lg.search(get=["Player 199"], goal="cats", goal_cats=["STL"], tier="hard"))
    # B6: a cats or team goal ranks the deals; the tier is on win %, as trade()'s tiers, so every one it returns lists
    # that tier in the builder (the goal's score used to pass it with win % down)
    for kw in ({"goal": "cats", "goal_cats": ["STL"]}, {"goal": "cats", "goal_cats": ["STL", "TOV"]}, {"goal": "team", "goal_team": "Them"}):
        gs = lg.search(tier="hard", size=2, limit=5000, free=False, team="Them", **kw)
        assert gs and min(x["net"] for x in gs) >= model.TIERS["hard"][0] * lg.s - 0.05, kw  # STL alone: -0.3 before
        assert all("hard" in lg.trade(x["give"], x["get"], free=False)["tiers"] for x in gs[::max(len(gs) // 8, 1)])
    # a punted goal category is measured on real odds, like an unpunted one (its conceded 0% read +30 for every deal)
    goal = lambda p: [x["score"] for x in lg.search(["Player 198"], ["Player 199"], size=1, goal="cats", goal_cats=["STL"],
                                                    punt=p, tier="hard", free=False)]
    model.TIERS["hard"] = (-99, -99, -np.inf, np.inf)  # every deal
    assert goal([]) and goal(["STL"]) == goal([])
    model.TIERS["hard"] = (0.5, -20, -np.inf, np.inf)
    for bad in ({"get": ["Player 150"]}, {"get": ["Player 199"], "team": "Me"}, {"tier": "nope"}, {"goal": "team"}):
        try:
            lg.search(**bad)
            raise AssertionError(f"accepted bad search {bad}")
        except KeyError:
            pass
    model.TIERS["hard"] = hard

    # "looks to them": nobody looks worse than the waiver level, and taking back extra players costs a team the
    # perceived value of its own weakest (the ones it would drop), not a free agent's
    cv, pv = lg.perceived()
    assert abs(pv.min() - cv) < 1e-9 and (pv >= cv - 1e-9).all()
    them_low = pv.reindex(lg.rosters["Them"]).nsmallest(2).sum()
    r = lg.trade(["Player 198", "Player 194", "Player 190"], ["Player 199"])  # Them takes back 2 extra players
    expect = pv[["player 198", "player 194", "player 190"]].sum() - pv["player 199"] - them_low
    assert abs(r["their_view"] - expect) < 0.01, (r["their_view"], expect)

    # uneven trades drop whoever costs the least win %, two at a time if needed
    r = lg.trade(["Player 198"], ["Player 151", "Player 155", "Player 159"])
    keys = [k for k in lg.rosters["Me"] if k != "player 198"] + ["player 151", "player 155", "player 159"]
    c = lg._contrib("Me", keys)
    assert r["you_drop"] == lg.names(sorted(keys, key=c.get)[:2])

    # free moves: trades are scored on top of them. A 2-for-1 whose only gain is the open spot (Twin Y = Player 170,
    # Scrub A = Scrub B) scores 0 once the star free agent is already in (the free move drops Scrub B, who comes back
    # for the open spot), not the star's worth. Search never offers the pickup; a short roster gets a plain add
    extra = [line("Star FA", 195), line("Twin Y", 170), line("Scrub A", 145), line("Scrub B", 145)]
    as_pl = lambda n: {"name": n, "pos": "", "status": ""}
    fl = model.League({**lg.snap, "teams": {"Me": lg.snap["teams"]["Me"] + [as_pl("Scrub A"), as_pl("Scrub B")],
                                            "Them": lg.snap["teams"]["Them"] + [as_pl("Twin Y")]},
                       "free_agents": lg.snap["free_agents"] + [as_pl("Star FA")]},
                      pd.concat([base, model.keyed(pd.DataFrame(extra))]),
                      pd.concat([cur, model.keyed(pd.DataFrame([{**x, "GP": 5} for x in extra]))]))
    deal = (["Player 170", "Scrub A"], ["Twin Y"])
    r0, r = fl.trade(*deal, free=False), fl.trade(*deal)
    assert r0["you_add"] == ["Star FA"] and r0["net"] > 1
    assert r["free"] == [{"add": "Star FA", "drop": "Scrub B", "gain": r0["net"]}] and r["you_add"] == ["Scrub B"]
    assert abs(r["net"]) < 0.05 and fl.waivers()["free"][0]["add"] == "Star FA"
    assert not any("Star FA" in x["give"] for x in fl.search(tier="hard", limit=200))
    # M3: a free move never drops a trade chip (market rank in the first CHIP rounds); Waivers' Suggested moves keep
    # him too and say to sell him instead
    model.CHIP, chip = fl.market.at["scrub a", "rank"] / len(fl.rosters), model.CHIP  # scrub a ranks just above b
    assert {"scrub a", "player 154"} <= fl.chips(fl.rosters["Me"]) and "scrub b" not in fl.chips(fl.rosters["Me"])
    model.CHIP = chip
    assert [d for _, d, _ in fl.free_moves()] == ["scrub a"]  # Scrub A = Scrub B, A first
    fl.chips = lambda keys: {"scrub a"} & set(keys)
    assert [d for _, d, _ in fl.free_moves()] == ["scrub b"]
    m = fl.waivers()["moves"][0]
    assert (m["add"], m["drop"], m["sell"]) == ("Star FA", "Scrub B", "Scrub A")
    del fl.chips
    # Waivers' Healthy only: injured, he's off waivers on that copy (so no free move), still on the league's
    fl.meta["star fa"] = {**fl.meta["star fa"], "status": "O"}
    assert "star fa" in fl.fa and all(m["add"] != "Star FA" for m in fl.healthy_fa().waivers()["free"])
    fl.meta["star fa"]["status"] = ""
    # Q32: Waivers' Play for with every category is Waivers; with one, rows rank on its odds, the full number beside
    full, every = fl.waivers(), fl.waivers(cats=fl.cats)
    assert [(x["name"], x["fit"]) for x in every["free_agents"]] == [(x["name"], x["fit"]) for x in full["free_agents"]]
    assert all(abs(x["goal_fit"] - x["fit"]) < 0.051 for x in every["free_agents"]) and every["moves"] == full["moves"]
    blk = fl.waivers(cats=["blk", "PTS"], punt=["PTS"])
    assert blk["goal"] == ["BLK"] and blk["free_agents"] == sorted(blk["free_agents"], key=lambda x: -x["goal_fit"])
    try:
        fl.waivers(cats=["XYZ"])
        assert False
    except KeyError:
        pass
    # the watchlist: a watched free agent's gain is Try a move's for the same drop; changes are since the last
    # snapshot (`at`), shown for as long as that one is loaded; a name the league doesn't know is kept, marked missing
    saved = {"Star FA": {"since": "2026-11-01"}, "Nobody Atall": {"since": "2026-11-01"}}
    rows, dirty = fl.watchlist(saved, at="s1")
    assert dirty and rows[0]["changes"] == [] and rows[1] == {"name": "Nobody Atall", "missing": True, "since": "2026-11-01"}
    assert abs(rows[0]["gain"] - fl.add_drop("Star FA", rows[0]["drop"])["net"]) < 0.051 and rows[0]["worth"]
    took = fl._copy({"Them": fl.rosters["Them"] + ["star fa"]}, [k for k in fl.fa if k != "star fa"])
    assert took.watchlist(saved, at="s2")[0][0]["changes"] == ["picked up by Them"] and saved["Star FA"]["prev"]["team"] == "FA"
    again, dirty = took.watchlist(saved, at="s2")
    assert not dirty and again[0]["changes"] == ["picked up by Them"] and "gain" not in again[0]
    # an NA free agent isn't part of the waiver level (replacement, FILL)
    na = model.League({**lg.snap, "free_agents": [{**f, "status": "NA" if f["name"] == "Player 139" else ""}
                                                  for f in lg.snap["free_agents"]]}, base, cur)
    assert "player 139" in lg._waiver_level(lg.value()) and "player 139" not in na._waiver_level(na.value())
    assert na.replacement()[0] < lg.replacement()[0]
    short = model.League({**lg.snap, "settings": {**lg.snap["settings"], "roster": 14}}, base, cur)
    assert [d for _, d, _ in short.free_moves()] == [None] and short.waivers()["moves"][0]["drop"] is None
    # another team's open spot already counts a waiver-level week (vec(): its manager fills it), yours stays open; so
    # with their_free it only takes a free agent who beats that level by MOVE, and none here does
    assert np.allclose(short.vecs["Them"], short.vec(short.rosters["Them"]) + short.level)
    assert np.allclose(short.vecs[short.me], short.vec(short.rosters[short.me]))
    assert short.trade(["Player 198"], ["Player 151"])["their_free"] == []
    assert short.trade(["Player 198"], ["Player 151"], their_free=True)["their_free"] == []
    them = short._gains("Them", short.rosters["Them"], short.fa[:3], [None], ())  # an add into their open spot: vs the level
    assert np.allclose(them, [[100 * (short.outlook("Them", {"Them": short.vec(short.rosters["Them"] + [k])})["win"]
                                      - short.outlooks["Them"]["win"])] for k in short.fa[:3]])
    assert short.search(tier="hard", their_free=True, limit=200) == short.search(team="Them", tier="hard",
                                                                                 their_free=True, limit=200, depth=10)[:3]
    # one team picked: both whole rosters, not each side's top 10 (Martin, Nov 1)
    wide = short.search(team="Them", tier="hard", free=False, limit=5000)
    assert {g for x in wide for g in x["give"]} - set(short.names(short.value(short.rosters["Me"]).nlargest(10).index))

    # an open active spot takes an extra player without a drop (Birds had one on Oct 27, when they took Chet Holmgren +
    # Paul Reed for Tatum); a spot the trade opens gets a pickup, one it already had stays open; search agrees
    op = model.League({**lg.snap, "teams": {**lg.snap["teams"], "Them": lg.snap["teams"]["Them"][:-1]}}, base, cur)
    assert op._room("Them") == 1 and op._room("Me") == 0
    r = op.trade(["Player 194", "Player 190"], ["Player 151"], free=False)
    assert r["they_drop"] == [] and r["they_add"] == [] and len(r["you_add"]) == 1
    r1 = op.trade(["Player 194"], ["Player 195", "Player 191"], free=False)
    assert len(r1["you_drop"]) == 1 and len(r1["they_add"]) == 1  # they had one open, the trade opens another
    model.TIERS["hard"] = (-99, -99, -np.inf, np.inf)  # every deal
    for r, deal in ((r, (["Player 194", "Player 190"], ["Player 151"])), (r1, (["Player 194"], ["Player 195", "Player 191"]))):
        x = [y for y in op.search(*deal, size=2, tier="hard", free=False, limit=500)
             if sorted(y["give"]) == sorted(deal[0]) and sorted(y["get"]) == sorted(deal[1])]
        assert [(x[0]["net"], x[0]["their_net"], x[0]["market"])] == [(r["net"], r["their_net"], r["market"])], (x, r)
    # with a punt, a spot your trade opens gets your build's best free agent (as free_moves() picks), and search agrees
    blk = model.keyed(pd.DataFrame([line("Block Guy", 130, BLK=3.0)]))  # the best free agent, until BLK is punted
    bl = model.League({**lg.snap, "free_agents": lg.snap["free_agents"] + [{"name": "Block Guy", "pos": "", "status": ""}]},
                      pd.concat([base, blk]), pd.concat([cur, blk.assign(GP=5)]))
    P, deal = ["BLK"], (["Player 194", "Player 190"], ["Player 151"])
    assert bl.names(bl.best_fa(1)) == ["Block Guy"] != bl.names(bl.best_fa(1, punt=P))
    r = bl.trade(*deal, punt=P, free=False)
    assert r["you_add"] == bl.names(bl.best_fa(1, punt=P)) and bl.trade(*deal, free=False)["you_add"] == ["Block Guy"]
    x = [y for y in bl.search(*deal, size=2, tier="hard", punt=P, free=False, limit=500)
         if sorted(y["give"]) == sorted(deal[0]) and y["get"] == deal[1]]
    assert (x[0]["net"], x[0]["their_net"], x[0]["market"]) == (r["net"], r["their_net"], r["market"]), (x, r)
    # a deal never has a player the side taking him would cut on arrival: it's the same deal without him, plus a
    # roster spot for the side sending him. trade() says so
    xs = lg.search(get=["Player 195"], size=3, tier="hard", free=False, limit=5000)
    assert any(len(x["get"]) > len(x["give"]) for x in xs) and any(len(x["get"]) < len(x["give"]) for x in xs)
    for x in xs[:40] + [x for x in xs if len(x["get"]) != len(x["give"])][:40]:
        r = lg.trade(x["give"], x["get"], free=False)
        assert not set(r["you_drop"]) & set(x["get"]) and not set(r["they_drop"]) & set(x["give"]), x
    junk = (["Player 150"], ["Player 151", "Player 155"])  # Them's two worst: you'd cut one at once
    found = lg.search(*junk, tier="hard", free=False, limit=500)
    assert found and not [x for x in found if x["give"] == junk[0] and sorted(x["get"]) == junk[1]]
    r = lg.trade(*junk, free=False)
    assert set(r["you_drop"]) & set(junk[1]) and any(f.startswith("You'd drop Player 151") for f in r["flags"])
    # M24: a trade's forced drop is never a trade chip while someone else can go (Yahoo has the manager pick, and
    # nobody cuts one; free_moves()' rule): with the cheapest drop of a 1-for-3 a chip, the next two go, and search
    # scores the deal the same. Everyone a chip: the deal only fits by cutting one, trade() says so and search leaves
    # it out
    deal = (["Player 198"], ["Player 187", "Player 191", "Player 195"])
    keys = [k for k in lg.rosters["Me"] if k != "player 198"] + ["player 187", "player 191", "player 195"]
    c = lg._contrib("Me", keys)
    first = sorted(keys, key=c.get)[0]
    found = lambda: [x for x in lg.search(*deal, size=3, tier="hard", free=False, limit=5000)
                     if x["give"] == deal[0] and sorted(x["get"]) == deal[1]]
    assert first in lg.rosters["Me"] and not set(sorted(keys, key=c.get)[:3]) & {"player 187", "player 191", "player 195"}
    lg.chips = lambda ks: {first} & set(ks)
    r = lg.trade(*deal, free=False)
    assert r["you_drop"] == lg.names(sorted(set(keys) - {first}, key=c.get)[:2]) and not any("trade chip" in f for f in r["flags"])
    assert [(x["net"], x["their_net"], x["market"]) for x in found()] == [(r["net"], r["their_net"], r["market"])]
    lg.chips = lambda ks: set(ks)
    r = lg.trade(*deal, free=False)
    assert r["you_drop"] == lg.names(sorted(keys, key=c.get)[:2]) and not set(r["you_drop"]) & set(deal[1])
    assert any(f.startswith("To fit this you'd have to drop") for f in r["flags"]) and found() == []
    del lg.chips
    model.TIERS["hard"] = hard

    # IL slots (N5): a parked player holds no active spot and nobody covers his missed games, so he counts for less
    # than an active one. Sending him frees no spot (the player coming back costs a drop), an injured player coming in
    # parks in a free slot (an open spot: a pickup), and search scores both deals like trade()
    hurt = model.keyed(pd.DataFrame([line("Hurt Guy", 196), line("Sore Guy", 193)]))
    ill = model.League({**lg.snap, "settings": {**lg.snap["settings"], "il": 2}, "teams": {
        "Me": lg.snap["teams"]["Me"] + [{"name": "Hurt Guy", "pos": "", "status": "O", "slot": "IL"}],
        "Them": lg.snap["teams"]["Them"] + [{"name": "Sore Guy", "pos": "", "status": "O", "slot": "BN"}]}},
        pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    pts = model.RAW.index("PTS")
    assert ill.il == {"Me": {"hurt guy"}, "Them": set()}
    assert ill.vecs["Me"][pts] < ill.vec(ill.rosters["Me"], il=())[pts]
    # another team's open spot holds a waiver-level week until a player back from its IL slots takes it (Shanghai,
    # Nov 2: Murray, Sarr and Johnson back Nov 4 for two open spots): he takes it, nobody's pushed out
    sh = model.League({**ill.snap, "settings": {**ill.snap["settings"], "roster": 14}, "teams": {**ill.snap["teams"], "Them": [
        {**p, "slot": "IL"} if p["name"] == "Sore Guy" else p for p in ill.snap["teams"]["Them"]]}},
        pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    s, act = sh.find("Sore Guy"), sh._playing(sh.rosters["Them"])
    assert sh.il["Them"] == {s} and sh._room("Them") == 1 and sh.back[s] > 0
    assert np.allclose(sh.vecs["Them"], sh.week.loc[act, model.RAW].sum().to_numpy() + sh.level
                       + sh._cr[sh._ix[s]] - sh.back[s] * sh.level)
    # il_plan(): who to cut once your IL player is back, every way tried on your win %: here one of 14 for 13 spots
    plan, hg, act = ill.il_plan(), ill.find("Hurt Guy"), ill._playing(ill.rosters["Me"])
    hw = lambda k: ill._cr[ill._ix[k]] / ill.back[k] if k == hg else ill.rows[k]
    w = {c: 100 * ill.outlook("Me", {"Me": sum(hw(k) for k in act + [hg] if k != c)})["win"] for c in act + [hg]}
    assert plan["back"] == [{"name": "Hurt Guy", "return": None}] and plan["cut"] == ill.names([max(w, key=w.get)])
    assert plan["gain"] >= 0 and len(plan["rule"]) == 1 and lg.il_plan() is None  # nobody parked: nothing to plan
    # from his return he takes the spot of the active player worth least to the team in win % (_cut_values(); by
    # effective value until Dec 15), whoever that is: here better than the waiver level (a waiver-level drop flattered
    # him), on Martin's league worse (Nov 1). A parked player who wouldn't beat him adds nothing (he'd be the one cut);
    # the best one back pushes out the weakest
    on = ill._playing(ill.rosters["Me"])
    weak = sorted(on, key=lambda k: ill._cutv()[0][ill._ix[k]])
    assert ill.effective()[weak[0]] > ill.effective()[ill._waiver_level(ill.value())].mean()
    assert np.allclose(ill.vecs["Me"], ill.week.loc[on].sum() + ill.week_il.loc["hurt guy"] - ill.week.loc[weak[0]])
    assert np.allclose(ill.vec([*on, "player 100"], ["player 100"]), ill.week.loc[on].sum())  # a scrub: cut on return
    two = ill.vec([*on, "hurt guy", "sore guy"], ["hurt guy", "sore guy"]) - ill.week.loc[on].sum()
    assert np.allclose(two, ill.week_il.loc[["hurt guy", "sore guy"]].sum() - ill.week.loc[weak[:2]].sum())
    # Q29: a healthy player (no tag, ESPN doesn't list him) left in an IL slot is flagged; with the roster full,
    # activating him means a drop. An O-tagged one there is fine, and so is a legal roster
    ok = ill.roster_check()
    assert not [p for p in ok["problems"] if p["kind"] in ("il", "drop")] and (ok["active"], ok["il"]) == (len(on), 1)
    stuck = model.League({**ill.snap, "matchup": {"opponent": "Them", "week_end": ill.week_end}, "teams": {**ill.snap["teams"], "Me": [
        {**p, "status": ""} if p["name"] == "Hurt Guy" else p for p in ill.snap["teams"]["Me"]]}},
        pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    chk = stuck.roster_check()
    assert [p["kind"] for p in chk["problems"]][:2] == ["il", "drop"] and chk["problems"][0]["players"] == ["Hurt Guy"]
    assert stuck._stuck() == ["hurt guy"] and [p["kind"] for p in lg.roster_check()["problems"]] == ["open"] * (lg._room("Me") > 0)
    # Nov 24 (Martin: in mchc only Out sits in an IL slot): Yahoo's own flag decides (`il`: "IL" among his eligible
    # positions on the API), else a tag other than O, so a Q / GTD one is stuck too (before, only untagged players were)
    il_as = lambda **f: model.League({**ill.snap, "teams": {**ill.snap["teams"], "Me": [
        {**p, **f} if p["name"] == "Hurt Guy" else p for p in ill.snap["teams"]["Me"]]}}, pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    assert il_as(status="GTD")._stuck() == ["hurt guy"] and il_as(status="GTD", il=True)._stuck() == [] and ill._stuck() == []
    assert il_as(status="O", il=False)._stuck() == ["hurt guy"] and il_as(status="GTD").roster_check()["problems"][0]["kind"] == "il"
    # Dec 14 (AI GM note, LaMelo): a what-if "healthy" on one O in his IL slot makes him stuck (his tag gone), and
    # This week activates him even with nobody to park (it returned the league as is: an open spot, a no-drop add)
    one = next(p["name"] for p in ill.snap["teams"]["Me"] if p.get("slot") not in ("IL", "IL+") and p["name"] != "Hurt Guy")
    hw = lambda drop=None: model.League({**ill.snap, "teams": {**ill.snap["teams"], "Me": [
        {**p, "status": "O", "il": True} if p["name"] == "Hurt Guy" else p for p in ill.snap["teams"]["Me"] if p["name"] != drop]}},
        pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]), what={"Hurt Guy": {"health": "healthy"}})
    assert hw()._stuck() == ["hurt guy"] and [x["kind"] for x in hw().roster_check()["problems"]][:2] == ["il", "drop"]
    h1 = hw(one)
    assert h1._stuck() == ["hurt guy"] and "hurt guy" not in h1._leaning().il["Me"] and "open" not in {
        x["kind"] for x in h1.roster_check()["problems"]} and None not in h1._leaning()._drops(h1._leaning().rosters["Me"])
    # Dec 14: one Yahoo won't take in an IL slot (il False) but tagged O, activated on This week's copy, isn't parked
    # back there (it was, then stuck again: a RecursionError on Nov 29's Kuzma with Boozer set healthy)
    sx = model.League({**ill.snap, "teams": {**ill.snap["teams"], "Me": [{**p, "status": "O", "il": False} if p["name"] == "Hurt Guy" else p
                                                                     for p in ill.snap["teams"]["Me"] if p["name"] != one]}},
                      pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    lx = sx._leaning()
    assert sx._stuck() == ["hurt guy"] and lx is not sx and lx._leaning() is lx and "hurt guy" not in lx.il["Me"]
    # drops(): each row's season number is outlook() on that roster built by hand (him gone, Hurt Guy active), its week
    # number add_drop() with no add (a drop alone activates him); the overall pick follows the rule
    # Nov 30 (Kuzma): an out player in a pending offer still parks (cancel, move, resend: the park fix says so), using
    # the stuck player's slot too, so no drop is asked for
    o = stuck.snap["teams"]["Me"][0]["name"]
    os_ = {**stuck.snap, "teams": {**stuck.snap["teams"], "Me": [{**p, "status": "O"} if p["name"] == o else p for p in stuck.snap["teams"]["Me"]]}}
    held = model.League({**os_, "trades": [{"status": "proposed", "from": "Me", "to": "Them", "give": [o], "get": []}]},
                        pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    hp = {p["kind"]: p for p in held.roster_check()["problems"]}
    assert "drop" not in hp and hp["park"]["fix"].startswith(f"Cancel your trade offers with {o}") and "send the offers again" in hp["park"]["fix"]
    free = model.League(os_, pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    assert free._parkable(1) and not free.roster_check()["problems"][-1]["fix"].startswith("Cancel")
    d = stuck.drops()
    assert d["need"] == 1 and d["activate"] == ["Hurt Guy"] and {r["name"] for r in d["rows"]} == set(stuck.names(on)) | {"Hurt Guy"}
    for r in d["rows"][:3] + d["rows"][-1:]:
        k = stuck.find(r["name"])
        hand = 100 * stuck.outlook("Me", {"Me": stuck.vec([x for x in stuck.rosters["Me"] if x != k], il=())})["win"]
        assert abs(r["season"] - hand) < 0.006, (r, hand)
        mv = stuck.add_drop(None, r["name"])
        assert mv["add"] is None and mv["drop"][0]["name"] == r["name"] and mv["week"]["win"][1] == r["week"]
        assert mv.get("activate", []) == ([] if r.get("stuck") else ["Hurt Guy"]) and mv["open"] == 0
    top = max(d["rows"], key=lambda r: r["season"])
    close = [r for r in d["rows"] if r["season"] >= top["season"] - 0.1]
    assert d["picks"]["overall"] == max(close, key=lambda r: (r["week"], r["season"]))["name"]
    assert d["picks"]["season"] == top["name"] and d["picks"]["week"] == max(d["rows"], key=lambda r: (r["week"], r["season"]))["name"]
    # S4: "trade chip" only where it changes the call (a pick, or within MOVE of the best season row)
    assert all(r["name"] in d["picks"].values() or r["season"] >= top["season"] - model.MOVE * stuck.s - 0.006 for r in d["rows"] if r.get("chip"))
    # Q30: until you pick, This week counts Who to drop's overall pick as gone, so the panel and This week agree
    row, pick = {r["name"]: r for r in d["rows"]}, d["picks"]["overall"]
    tw = stuck.this_week()
    assert tw["win"] == row[pick]["week"] and tw["assumes"] == [{"in": "Hurt Guy", "for": pick, "from": stuck.today}]
    assert stuck.drops() is d and ill._drop_pick() is None and lg._drop_pick() is None  # cached; nobody stuck: no pick
    # plan picks (Q30): moved() puts a saved pick on the snapshot before the league is built. Picked dropping the
    # pick and activating Hurt Guy: the alert goes, and the season and This week numbers are that row's
    mv = {**stuck.made(drop=pick, activate="Hurt Guy"), "id": "a", "at": "2026-11-16T10:00:00"}
    assert mv == {"me": "Me", "drop": [pick], "activate": ["Hurt Guy"], "plan": True, "id": "a", "at": "2026-11-16T10:00:00"}
    snap2, notes, shown = model.moved(stuck.snap, [mv])
    done = model.League(snap2, pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    assert shown == [] and [(n["text"], n["state"]) for n in notes] == [(f"Drop {pick}, activate Hurt Guy", "plan")]
    assert not done.roster_check()["problems"] and not done._stuck() and done.find(pick) in done.fa
    # (the season number within 0.05: the league is rebuilt with him among the free agents, which moves the waiver level
    # a missed game is filled at; here he's far better than any free agent, on the real league it matched to 0.01)
    assert abs(100 * done.outlook("Me")["win"] - row[pick]["season"]) < 0.05 and done.this_week()["win"] == row[pick]["week"]
    assert done.this_week()["assumes"] == [] and any(p["name"] == pick for p in stuck.snap["teams"]["Me"])  # the snapshot itself is untouched
    assert snap2["transactions"][0] == {"when": "Nov 16 10:00am", "team": "Me", "type": "drop", "player": pick}
    # a pull that shows it (made on Yahoo) or where it can't be made any more: nothing applied, its id comes back
    # (load() drops it from the file), whenever the pull was
    assert model.moved(snap2, [mv]) == (snap2, [], ["a"]) and model.moved({**snap2, "pulled": "2026-11-15T09:00:00"}, [mv])[1:] == ([], ["a"])
    gone = {**stuck.snap, "teams": {**stuck.snap["teams"], "Me": [p for p in stuck.snap["teams"]["Me"] if p["name"] != pick]}}
    g_snap, g_notes, g_ids = model.moved(gone, [mv])
    assert g_snap["teams"] == gone["teams"] and (g_notes, g_ids) == ([], ["a"])
    # an add counts against the week's adds (the snapshot's own count while the pick is in its week, and the log)
    wk = {**stuck.snap, "matchup": {"opponent": "Them", "week_start": "2026-11-16", "week_end": "2026-11-22"},
          "pulled": "2026-11-16T08:00:00", "adds": {"Me": 1}, "settings": {**stuck.snap["settings"], "max_adds": 4}}
    swap = {"me": "Me", "add": ["Player 139"], "drop": ["Player 150"], "plan": True, "id": "b", "at": "2026-11-16T10:00:00"}
    s5, n5, _ = model.moved(wk, [mv, swap])
    mk = lambda sn: model.League(sn, pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]), today=model.date(2026, 11, 16))
    was, now = mk(wk), mk(s5)
    assert (was.adds()["used"], now.adds()["used"], now.adds()["counted"]) == (1, 2, 1) and n5[1]["text"] == "Add Player 139, drop Player 150"
    # Dec 21: a pull after the week ended, before Yahoo rolled over, still lists last week's count: not this week's
    late = {**wk, "matchup": {**wk["matchup"], "week_start": "2026-11-09", "week_end": "2026-11-15"}, "pulled": "2026-11-16T00:43:00", "adds": {"Me": 4}}
    assert mk(late).rolled and mk(late).adds()["used"] == 0
    assert "player 139" in now.rosters["Me"] and "player 150" in now.fa and "player 139" not in now.fa and not now.roster_check()["problems"]
    assert s5["transactions"][0] == {"when": "Nov 16 10:00am", "team": "Me", "type": "add", "player": "Player 139", "dropped": "Player 150"}
    for bad in (dict(add="Player 195"), dict(drop="Player 195"), dict(activate="Player 154"), dict(park="Hurt Guy"), dict()):
        try:
            stuck.made(**bad)
            assert False, bad
        except KeyError:
            pass
    sent, got = ill.trade(["Hurt Guy"], ["Player 195"], free=False), ill.trade(["Player 150"], ["Sore Guy"], free=False)
    assert len(sent["you_drop"]) == 1 and sent["you_drop"] != ["Player 195"] and sent["you_add"] == [] and len(sent["they_add"]) == 1
    assert got["you_drop"] == [] and len(got["you_add"]) == 1
    model.TIERS["hard"] = (-99, -99, -np.inf, np.inf)  # every deal, as above
    for r in (sent, got):
        x = ill.search([p["name"] for p in r["give"]], [p["name"] for p in r["get"]], size=1, tier="hard", free=False)
        assert [(x[0]["net"], x[0]["their_net"], x[0]["market"], x[0]["their_view"])] == [
            (r["net"], r["their_net"], r["market"], r["their_view"])], (x, r)
    # ... and when the deal moves who Hurt Guy would push out (Player 154, your weakest): sent, dropped for an extra
    # player, or a weaker one coming in
    for deal in ((["Player 154"], ["Player 195"]), (["Player 194"], ["Player 195", "Player 191"]),
                 (["Player 194", "Player 154"], ["Player 195"]), (["Player 194"], ["Player 151"])):
        r = ill.trade(*deal, free=False)
        x = [y for y in ill.search(*deal, size=2, tier="hard", free=False, limit=500)
             if sorted(y["give"]) == sorted(deal[0]) and sorted(y["get"]) == sorted(deal[1])]
        assert [(x[0]["net"], x[0]["their_net"], x[0]["market"])] == [(r["net"], r["their_net"], r["market"])], (deal, x, r)
    # both sides open a spot (each parks the injured player it gets): one free agent can't fill both, so you pick
    # first and they take the next (Oct 30: both got Tobias Harris, and after_trade put him on two rosters)
    both = model.League({**ill.snap, "teams": {**ill.snap["teams"], "Me": lg.snap["teams"]["Me"] + [
        {"name": "Hurt Guy", "pos": "", "status": "O", "slot": "BN"}]}}, pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))
    r = both.trade(["Hurt Guy"], ["Sore Guy"], free=False)
    assert len(r["you_add"]) == len(r["they_add"]) == 1 and r["you_add"] != r["they_add"]
    x = both.search(["Hurt Guy"], ["Sore Guy"], size=1, tier="hard", free=False)
    assert [(x[0]["net"], x[0]["their_net"], x[0]["market"])] == [(r["net"], r["their_net"], r["market"])], (x, r)
    at = both.after_trade(["Hurt Guy"], ["Sore Guy"])
    assert not set(at.rosters["Me"]) & set(at.rosters["Them"]) and not set(at.fa) & set(at.rosters["Them"])
    # B13: a full IL (one slot, Hurt Guy in it, a shot-blocker): trade() scores your side before and after on the best
    # cut once he's back (_il_cut's gain over _return()'s rule), and search() re-scores the deals it shows the same way
    hurt2 = model.keyed(pd.DataFrame([line("Hurt Guy", 196, BLK=3.0, REB=12, PTS=8), line("Sore Guy", 193)]))
    full = model.League({**ill.snap, "settings": {**ill.snap["settings"], "il": 1}}, pd.concat([base, hurt2]),
                        pd.concat([cur, hurt2.assign(GP=5)]))
    assert full._copy({}, full.fa)._il_cut()[2] < 0.01  # Dec 15: on what each is worth in win % (_cut_values()) the rule finds the best cut
    full._cuts = {}  # ...so the re-scoring is tested on the old rule (effective value), which misses it here
    g0 = full._il_cut()[2]
    assert full.il["Me"] == {"hurt guy"} and g0 > 0.05  # the rule cuts Player 150, the best cut Player 154
    rescored = []
    for deal in ((["Player 154"], ["Player 195"]), (["Player 194", "Player 154"], ["Player 195"]),
                 (["Player 194"], ["Player 195", "Player 191"]), (["Hurt Guy"], ["Player 195"])):
        r = full.trade(*deal, free=False)
        mk, _, ma, mil = full._after("Me", *map(lambda ns: [full.find(n) for n in ns], deal))
        tk, _, _, til = full._after("Them", [full.find(n) for n in deal[1]], [full.find(n) for n in deal[0]], skip=ma)
        c1 = full._copy({"Me": mk, "Them": tk}, full.fa, {"Me": set(mil), "Them": set(til)})._il_cut()
        ov = {"Me": full.vec(mk, mil), "Them": full.vec(tk, til, "Them")}
        raw = 100 * (full.outlook("Me", ov)["win"] - full.outlooks["Me"]["win"])
        assert r["net"] == round(raw + (c1[2] if c1 else 0) - g0, 1) and r["il_cut"]["now"] == ["Player 154"], (deal, r)
        x = [y for y in full.search(*deal, size=2, tier="hard", free=False, limit=500)
             if sorted(y["give"]) == sorted(deal[0]) and sorted(y["get"]) == sorted(deal[1])]
        assert [(x[0]["net"], x[0]["their_net"], x[0]["market"])] == [(r["net"], r["their_net"], r["market"])], (deal, x, r)
        # your standings row is on the best cut too, as the headline (Nov 7: "+1.0" next to a flag's "+1.2%")
        assert all(abs(s - w) < 0.06 for s, w in zip(r["standings"]["Me"]["win"], (r["win"], r["win_after"]))), r
        rescored.append((deal, raw, raw + (c1[2] if c1 else 0) - g0))
    rp = full.trade(["Player 154"], ["Player 195"], ["FT%"], free=False)  # a punt: real-odds standings stay on the rule
    assert abs(rp["standings"]["Me"]["win"][0] - 100 * full.outlooks["Me"]["win"]) < 0.06
    # ... and Find trades tiers a deal again on its re-scored net, as the builder does (Nov 7: 5 of the 20 default
    # deals sat just under Fair there): a Fair line between a deal's quick-rule gain and its re-scored one keeps it out
    deal, raw, net = next(x for x in rescored if x[2] < x[1] - 0.02)
    model.TIERS["fair"], fair = ((raw + net) / 2 / full.s, -99, -np.inf, np.inf), model.TIERS["fair"]
    try:
        shown = full.search(*deal, size=2, tier="fair", free=False, limit=500)
        assert shown and all("fair" in full.trade(y["give"], y["get"], free=False)["tiers"] for y in shown)
        assert (sorted(deal[0]), sorted(deal[1])) not in [(sorted(y["give"]), sorted(y["get"])) for y in shown]
    finally:
        model.TIERS["fair"] = fair
    assert lg.trade(["Player 154"], ["Player 195"], free=False)["il_cut"] is None  # nobody parked: no line, no change
    # B5: an injured free agent parks in a free IL slot (mchc allows the add straight to IL): no drop, nothing filled
    # for his missed games, from his return he takes an open spot, else the weakest (_return). free_moves(), Waivers,
    # after_free() and add_drop() make the same move, search() and trade() score on top of it alike; a full IL slot or
    # Healthy only leaves him out. Before, he cost a drop and his missed games were half-filled
    stash_snap = {**ill.snap, "teams": {**ill.snap["teams"], "Them": lg.snap["teams"]["Them"]},
                  "free_agents": ill.snap["free_agents"] + [{"name": "Sore Guy", "pos": "", "status": "O"}]}
    st = model.League(stash_snap, pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]))  # 2 IL slots: you 1 free
    sg = st.find("Sore Guy")
    fm = st.free_moves()
    assert (sg, model.PARK) in [(a, d) for a, d, _ in fm]
    ad = st.add_drop("Sore Guy")
    assert ad["add"]["parks"] and ad["drop"] == [] and ad["open"] == 0
    assert abs(next(g for a, d, g in fm if a == sg) - ad["net"]) < 0.06  # Try a move's season number
    assert {"add": "Sore Guy", "drop": None, "gain": ad["net"], "park": True, "unit": "win%"} in st.waivers()["moves"]
    af = st.after_free()
    assert af.il["Me"] >= {"hurt guy", sg} and sg in af.rosters["Me"] and sg not in af.fa and sg not in af._playing(af.rosters["Me"])
    assert all(a != sg for a, _, _ in st.healthy_fa().free_moves())  # Healthy only: not on waivers
    assert st._stash(sg, ["hurt guy"]) and not st._stash(sg, ["hurt guy", "x"]) and not st._stash("player 100", [])
    full = model.League({**stash_snap, "settings": {**stash_snap["settings"], "il": 1}}, pd.concat([base, hurt]),
                        pd.concat([cur, hurt.assign(GP=5)]))
    assert all(d != model.PARK for _, d, _ in full.free_moves()) and not full.add_drop("Sore Guy")["add"]["parks"]
    # ... and the deals on top of it: yours (free) and theirs (their_free, Them has two free IL slots)
    assert any(d == model.PARK for _, d, _ in st.free_moves(team="Them"))
    for deal in ((["Player 154"], ["Player 195"]), (["Player 194"], ["Player 195", "Player 191"]), (["Hurt Guy"], ["Player 195"])):
        for kw in ({"free": True}, {"free": False, "their_free": True}, {"free": True, "their_free": True}):
            r = st.trade(*deal, **kw)
            x = [y for y in st.search(*deal, size=2, tier="hard", limit=500, **kw)
                 if sorted(y["give"]) == sorted(deal[0]) and sorted(y["get"]) == sorted(deal[1])]
            assert [(x[0]["net"], x[0]["their_net"], x[0]["market"])] == [(r["net"], r["their_net"], r["market"])], (deal, kw, x, r)
        assert {"add": "Sore Guy", "drop": None, "gain": ad["net"], "park": True} in st.trade(*deal)["free"]
    # ... and Strategy's steps (_step: a trade, then its free moves): a stash's drop is no player (Nov 4: KeyError)
    stp = st._step({"give": ["Player 150"], "get": ["Player 155"]})  # st's own free moves aren't made: the step makes them
    assert stp["add"] == ["Sore Guy"] and stp["drop"] == [] and stp["free"][0]["park"] and stp["free"][0]["drop"] is None
    model.TIERS["hard"] = hard

    # compare (Q3): 2 to 4 different players; each one's card plus your win % with him in one of your roster spots.
    # Your compared players all leave, so "keep A or B" is your roster with A (or B) and the best free agent outside
    # the comparison in the other spot; an outsider who'd be your worst player is cut and leaves it as it is
    for bad in (["Player 150"], ["Player 150", "player 150"], [f"Player {i}" for i in range(150, 170, 4)]):
        try:
            lg.compare(bad)
            raise AssertionError(f"compared {bad}")
        except KeyError:
            pass
    w0, me = lg.outlook("Me")["win"], lg.vecs["Me"]
    c = lg.compare(["Player 150", "Player 198", "Player 139", "Player 101"])
    keep, star, fa, scrub = (x["slot"] for x in c["players"])
    assert c["win"] == round(100 * w0, 1) and [x["team"] for x in c["players"]] == ["Me", "Me", "FA", "FA"]
    assert star["win"] > keep["win"] and c["best"]["slot"] == c["best"]["value"] == ["Player 198"]
    assert keep["add"] == star["add"] == fa["add"] and not {"Player 139", "Player 101"} & set(keep["add"])
    fill = lg.find(keep["add"][0])
    swap = lambda inn: 100 * lg.outlook("Me", {"Me": me - lg.rows["player 150"] - lg.rows["player 198"]
                                                     + lg.rows[fill] + lg.rows[inn]})["win"]
    assert abs(keep["win"] - swap("player 150")) < 0.06 and abs(fa["win"] - swap("player 139")) < 0.06
    assert scrub["cut"] is False  # two of your spots open up: he makes the roster
    out = lg.compare(["Player 199", "Player 101"])["players"]
    assert out[1]["slot"]["cut"] and out[1]["slot"]["win"] == round(100 * w0, 1) and out[0]["slot"]["drop"]
    assert "news" not in out[0] and set(out[0]["lines"]) == {"ros", "season"}
    # parked in an IL slot, he goes back there: the active spot he'd hold is filled from waivers
    h = ill.compare(["Hurt Guy", "Player 150"])["players"][0]["slot"]
    assert h["add"] and not h["cut"]

    # player search (Q6, Trades / Compare / top bar): rostered players (IL-parked too), plus free agents with fa; every
    # name it lists opens that player's card, owned by the team it lists
    for g, fa in ((lg, False), (lg, True), (ill, True)):
        pl = g.pool(fa)
        assert len(pl) == sum(map(len, g.rosters.values())) + fa * len(g.fa) and pl == sorted(pl, key=lambda p: p["name"])
        assert all((c := g.card(p["name"]))["name"] == p["name"] and c["team"] == p["team"] for p in pl)
    assert {"name": "Hurt Guy", "team": "Me"} in [{k: p[k] for k in ("name", "team")} for p in ill.pool()] and all("pos" in p for p in ill.pool()) and "FA" not in {p["team"] for p in lg.pool()}
    assert "Nikola Jokić" not in {p["name"] for p in lg.pool(True)}  # in the stats, but on no roster or FA list

    # add/drop evaluator (Q7): any free agent for any of your players, scored on today's roster like the Waivers
    # table (not on top of the free moves). The best suggested move scores what Waivers says; no drop on a full roster
    # drops whoever you'd miss least (never the add); an open spot takes a plain add; a parked drop frees no spot; an
    # injured add parks in a free IL slot and a spot the move opens stays open. Only free agents in, only yours out
    top = fl.waivers()["moves"][0]
    mv = fl.add_drop(top["add"], top["drop"])
    assert mv["net"] == top["gain"] and mv["add"]["name"] == "Star FA" and [x["name"] for x in mv["drop"]] == [top["drop"]]
    a, d = fl.find(top["add"]), fl.find(top["drop"])
    assert abs(mv["win_after"] - 100 * fl.outlook("Me", {"Me": fl.vecs["Me"] - fl.rows[d] + fl.rows[a]})["win"]) < 0.06
    assert mv["verdict"] == "accept" and mv["week"] is None and mv["open"] == 0 and not mv["add"]["parks"]
    auto = lg.add_drop("Player 139")
    c = lg._contrib("Me", lg.rosters["Me"])
    assert [(x["name"], x["auto"]) for x in auto["drop"]] == [(lg.names([min(c, key=c.get)])[0], True)]
    assert auto["net"] < 0 and auto["verdict"] == "decline" and set(auto["cats"]) == set(model.CATS)
    plain = short.add_drop("Player 139")
    assert plain["drop"] == [] and plain["open"] == 0 and plain["net"] == short.waivers()["moves"][0]["gain"] > 0
    assert short.add_drop("Player 139", "Player 198")["open"] == 1  # a spot it opens stays open: filling it is an add
    for bad in (("Player 151", None), ("Player 139", "Player 151"), ("Nikola Jokic", None), ("Player 139", "Player 101")):
        try:
            lg.add_drop(*bad)
            raise AssertionError(f"evaluated {bad}")
        except KeyError:
            pass
    sore = model.keyed(pd.DataFrame([line("Sore FA", 190)]))
    ilf = model.League({**ill.snap, "free_agents": ill.snap["free_agents"] + [{"name": "Sore FA", "pos": "", "status": "O"}]},
                       pd.concat([base, hurt, sore]), pd.concat([cur, hurt.assign(GP=5), sore.assign(GP=5)]))
    freed = ilf.add_drop("Player 139", "Hurt Guy")
    assert [(x["name"], x["auto"], x["parked"]) for x in freed["drop"]][0] == ("Hurt Guy", False, True)
    assert len(freed["drop"]) == 2 and freed["drop"][1]["auto"] and not freed["drop"][1]["parked"]
    park = ilf.add_drop("Sore FA")
    assert park["add"]["parks"] and park["drop"] == [] and park["open"] == 0
    assert abs(park["win_after"] - 100 * ilf.outlook("Me", {"Me": ilf.vec([*ilf.rosters["Me"], "sore fa"], [*ilf.il["Me"], "sore fa"])})["win"]) < 0.06
    # dropping Player 150 too leaves an open spot: Sore FA takes it on his return instead of pushing out the weakest
    # (Player 154, a bit worse than 150), so it's a hair worse than parking him alone, no longer a wasted spot
    both = ilf.add_drop("Sore FA", "Player 150")
    after = [k for k in ilf.rosters["Me"] if k != "player 150"] + ["sore fa"]
    assert both["open"] == 1 and both["net"] <= park["net"]
    assert abs(both["win_after"] - 100 * ilf.outlook("Me", {"Me": ilf.vec(after, [*ilf.il["Me"], "sore fa"])})["win"]) < 0.06
    assert np.allclose(ilf._return(np.r_[ilf._ids([k for k in after if k not in ilf.il["Me"] | {"sore fa"}]),
                                         ilf._open(None, 1)].astype(int), ilf._ids(["sore fa"])),
                       ilf._cr[ilf._ix["sore fa"]])  # back into the open spot: his whole return, nobody pushed out
    pl = model.League({**lg.snap, "settings": {**lg.snap["settings"], "mode": "points"}}, base, cur).add_drop("Player 139", "Player 150")
    assert pl["unit"] == "value" and pl["week"] is None and pl["net"] < 0

    # schedule: identical twins, one with 4 games left this week and one with 2; a return date wipes this week
    # and cuts rest-of-season availability to the share of games after it
    twins = model.keyed(pd.DataFrame([line(f"Twin {x}", 180) for x in "ABCDEF"]))
    week = ["2026-10-26", "2026-10-28", "2026-10-30", "2026-11-01", "2026-11-03", "2026-11-05"]
    snap = {**lg.snap, "teams": {**lg.snap["teams"], "Me": lg.snap["teams"]["Me"] + [
        {"name": "Twin A", "nba": "AAA"}, {"name": "Twin B", "nba": "BBB"}, {"name": "Twin C", "nba": "AAA"}]},
        "free_agents": lg.snap["free_agents"] + [{"name": "Twin D", "nba": "AAA"}, {"name": "Twin E", "nba": "BBB"},
                                                 {"name": "Twin F", "nba": "AAA", "waiver": "Nov 1"}]}
    sl = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                      sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week},
                      inj={"Twin C": {"status": "O", "note": "Ankle.", "return": "2026-11-03"}})
    assert sl.games_week["twin a"] == 4 and sl.games_week["twin b"] == 2 and sl.games_week["twin c"] == 0
    # B5: Try a move parks an injured free agent in a free IL slot and he plays this week from his return, as a player
    # already in one does (_week_roster): Twin D, back Thursday, has Friday's and Sunday's games (he used to sit it all)
    pk = model.League({**snap, "settings": {**snap["settings"], "il": 1}, "free_agents": [
        {**f, "status": "O"} if f["name"] == "Twin D" else f for f in snap["free_agents"]]},
        pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26), sched=sl.sched,
        inj={"Twin C": sl.inj["twin c"], "Twin D": {"status": "O", "note": "Knee.", "return": "2026-10-29"}})
    pkw = pk.add_drop("Twin D", opp="Them")
    assert pkw["add"]["parks"] and pkw["drop"] == [] and pkw["week"]["games"]["add"] == 2 and pkw["week"]["net"] > 0
    # a game-day listing (M16): "questionable for Wednesday's game" counts that game at GAMEDAY's rate, his later games
    # a little under his usual one (LISTED_LATE); ESPN's note time (UTC) dates it, so the Wednesday is Oct 28
    q = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26), sched=sl.sched,
                     inj={"Twin A": {"status": "DTD", "note": "Twin is listed as questionable for Wednesday's game in Boston.",
                                     "return": "2026-10-28", "date": "2026-10-26T20:00Z"}})
    rw, Q = float(q.rate_week["twin a"]), model.GAMEDAY["questionable"]
    assert q.gameday == {"twin a": ("2026-10-28", Q, "questionable")} and q._plays("twin a", "2026-10-30", q.rate_week) == rw
    # Dec 15 (LISTED_LATE): his games after the listed one count at his rate x (1 - q^m), m = 1, 2: below his usual one
    r, L = float(q.rate["twin a"]), model.LISTED_LATE["questionable"]
    assert np.isclose(q.week_vec(["twin a"])[model.RAW.index("PTS")], (Q + r * (1 - L) + r * (1 - L ** 2)) * q.p_week.at["twin a", "PTS"])
    assert [round(q._plays("twin a", d), 6) for d in q.game_days("twin a", q.week_end)[1:]] == [round(r * (1 - L), 6), round(r * (1 - L ** 2), 6)] < [rw, rw]
    assert q.player("twin a")["listed"] == {"as": "questionable", "day": "2026-10-28", "plays": round(100 * Q)}
    # ESPN's other wordings name the same game (Nov 12); "the rest of Sunday's game" and a plain injury note don't
    day = lambda n: (m := model.LISTED.search(n)) and (m[1].lower(), m[2].lower())
    assert [day(f"Twin (back) is {n}") for n in ("questionable for Wednesday against the Bucks.", "probable to play Wednesday.",
            "questionable to face the Knicks on Wednesday.", "doubtful for Wednesdays' game.", "out for Wednesday's game.")] == [
        ("questionable", "wednesday"), ("probable", "wednesday"), ("questionable", "wednesday"), ("doubtful", "wednesday"), None]
    # the designation nearest the day wins (Nov 21 AI GM note: Washington's downgrade read as questionable)
    assert day("Twin has been downgraded from questionable to doubtful ahead of Saturday's game.") == ("doubtful", "saturday")
    assert day("Twin has been upgraded from doubtful to questionable for Friday's game.") == ("questionable", "friday")
    # this week (M27): one who played his team's last game (before any games: untagged) plays his next game at
    # 1 - HAZARD x his missing share and each later one a little less (late news, fresh_plays()), not one flat
    # whole-week chance; This week's line is the sum. Twin C, out, isn't on the chain
    ra, ch = sl.rate["twin a"], [sl._plays("twin a", d) for d in week[:4]]
    assert np.allclose(ch, [model.fresh_plays(ra, j) for j in (1, 2, 3, 4)]) and ch[0] > ch[1] > ch[2] > ch[3]
    hz = model.HAZARD * (1 - ra)
    assert np.isclose(ch[0], 1 - hz * model.B2B[1]) and np.isclose(ch[1], ch[0] * (1 - hz * (1 - model.ONE_GAME)))
    assert np.isclose(sl.week_vec(["twin a"])[model.RAW.index("PTS")], sum(ch) * sl.p_week.at["twin a", "PTS"])
    # M28: the night after another of his team's games he sits more: that game's own hazard x B2B[0], the rest of the
    # chain as it was (Oct 26, 27, 28: the 27th follows a game, the 28th too)
    bb = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                      sched={**sl.sched, "AAA": ["2026-10-26", "2026-10-27", "2026-10-28"]})
    cb = [bb._plays("twin a", d) for d in bb.sched["AAA"]]
    assert np.allclose(cb, [model.fresh_plays(ra, 1), model.fresh_plays(ra, 2, True), model.fresh_plays(ra, 3, True)])
    assert np.isclose(cb[1], (1 - hz * model.B2B[0]) * (1 - hz * (1 - model.ONE_GAME))) and cb[1] < ch[1] and cb[0] == ch[0]
    assert "twin a" in sl.fresh and "twin c" not in sl.fresh and sl._plays("twin c", week[4]) == sl.rate_week["twin c"]
    # an ESPN return date of today cuts nothing (Oct 30: 14 of 20 players back that day were still cut, Sengun 0.75 -> 0.70)
    sl.meta["twin b"]["status"], sl.inj["twin b"] = "O", {"status": "O", "note": "", "return": sl.today}
    assert sl._availability(pd.concat([base, twins]), pd.concat([cur, twins]))[0]["twin b"] == sl.rate["twin b"]
    sl.meta["twin b"]["status"] = ""
    del sl.inj["twin b"]
    assert sl.week_vec(["twin a"])[model.RAW.index("PTS")] > sl.week_vec(["twin b"])[model.RAW.index("PTS")]
    assert abs(sl.avail["twin c"] / sl.rate["twin c"] - 2 / 6) < 1e-9 and sl.player("twin c")["injury"] == "Ankle."
    # only the best `lineup` players with a game count each day: a third twin adds nothing on days two better ones play
    sl.lineup = 2
    assert sl.starts(["player 198", "twin a", "twin d"]) == {"player 198": 4, "twin a": 4}
    # ... and a bench player fills in on a light day: twin a (a claim) only plays from Oct 30, so twin b starts Monday
    assert sl.starts(["player 198", "twin a", "twin b"], {"twin a": "2026-10-30"}) == {"player 198": 4, "twin a": 2,
                                                                                         "twin b": 1}
    # positions (the snapshot's slots): starters fill the slots best first, moving one between slots to fit another in;
    # a player with no listed position fits anywhere. Twin A is a C behind a better C, so the PG Twin D starts over him
    assert model.lineup(["PG", "G"], [{"PG", "SG"}, {"PG"}]) == {0: 1, 1: 0}
    assert sorted(model.lineup(["PG", "C", "Util"], [{"C"}, {"C"}, {"C"}, {"PG"}]).values()) == [0, 1, 3]
    assert sorted(model.lineup(["F", "C"], [{"PG"}, set(), {"PF"}]).values()) == [1, 2]
    old = dict(sl.meta)
    sl.slots, sl._lineups = ["PG", "C"], {}
    for k, x in (("player 198", "C"), ("twin a", "C"), ("twin d", "PG")):
        sl.meta[k] = {**sl.meta[k], "pos": x}
    assert sl.starts(["player 198", "twin a", "twin d"]) == {"player 198": 4, "twin d": 4}
    assert sl._fill(["player 198"]) == ["PG"] and sl._fill(["player 198", "twin d"]) == []
    # a bench player fills in for a starter who sits (M19): the C behind Player 198 starts when he sits, the PG
    # can't take his slot (here both C's are playing at 50% and 80%, the PG at 90%)
    assert np.allclose(sl._subs(["player 198", "twin d", "twin a"], [0.5, 0.9, 0.8]), [0.5, 0.9, 0.8 * 0.5])
    # ... and the expected starts are exact: every way the day's players could sit, against _lineup() of who plays
    rng, sl.slots, sl.lineup, sl._lineups = np.random.default_rng(19), ["PG", "G", "F", "C", "Util"], 5, {}
    for t in range(20):
        ks = [f"m19 {t} {i}" for i in range(8)]
        for k in ks:
            sl.meta[k] = {"pos": ",".join(rng.choice(["PG", "SG", "SF", "PF", "C"], rng.integers(1, 3), replace=False))}
        p = list(rng.choice([0.0, 0.3, 0.6, 0.9, 1.0], 8))
        want = np.zeros(8)
        for m in range(256):
            on = [k for i, k in enumerate(ks) if m >> i & 1]
            pr = np.prod([p[i] if m >> i & 1 else 1 - p[i] for i in range(8)])
            want[[ks.index(k) for k in sl._lineup(on)]] += pr
        assert np.allclose(sl._subs(ks, p), want), (t, sl._subs(ks, p), want)
    sl.slots, sl.meta, sl._lineups = [], old, {}
    # no positions: the best `lineup` who play start; a bench player fills in when enough above him sit
    sl.lineup = 2
    # (d: at most one of a, b, c plays, 0.01 + 0.04 + 0.01 + 0.09)
    assert np.allclose(sl._subs(["a", "b", "c", "d"], [0.8, 0.5, 0.9, 1.0]), [0.8, 0.5, 0.9 * 0.6, 0.15])
    sl.lineup = 10
    # a trade that leaves a slot nobody active fits is flagged; one that keeps a C isn't
    ps = league()[0]
    ps.slots, ps.lineup = ["C", "Util"], 2
    for k in ps.rosters["Me"] + ps.rosters["Them"]:
        ps.meta[k] = {**ps.meta[k], "pos": "C" if k == "player 198" else "PG"}
    assert "Leaves 1 of your 2 starting slots with nobody to fill it: you'd need a C." in ps.trade(["Player 198"], ["Player 199"], free=False)["flags"]
    assert not any("starting slots" in f for f in ps.trade(["Player 194"], ["Player 195"], free=False)["flags"])
    # player card: games this matchup week and the next three (Monday-Sunday without a season schedule), after his
    # return date; without box scores, this season's stats line
    c = sl.card("Twin C")
    assert [w["games"] for w in c["weeks"]] == [0, 2, 0, 0] and c["weeks"][1]["start"] == "2026-11-02"
    assert set(c["lines"]) == {"ros", "season"} and c["lines"]["season"]["gp"] == 60 and c["lines"]["ros"]["gp"] is None
    assert c["fit_rank"] >= 1 and c["mkt_rank"] >= 1 and c["team"] == "Me"
    # compare: twin A's 4 games this week beat twin B's 2; level numbers (2 games each next week) name nobody
    b = sl.compare(["Twin A", "Twin B"])["best"]
    assert b["week0"] == ["Twin A"] and "week1" not in b
    # schedule planner (Q4): 15 of your 16 play Monday (Twin C is out until Nov 3), so 5 sit, your worst 5; the
    # week's starts are This week's starts()
    pl = sl.planner()
    w0, play = pl["weeks"][0], sl._playing(sl.rosters["Me"])
    mon = w0["days"][0]
    assert mon["date"] == "2026-10-26" and len(mon["players"]) == 10 and mon["open"] == 0
    assert set(mon["sit"]) == set(sl.names([k for k in sorted(play, key=sl._value.get) if k != "twin c"][:5]))
    assert w0["starts"] == sum(sl.starts(play).values()) and w0["sit"] == w0["games"] - w0["starts"]
    assert [w["start"] for w in pl["weeks"]] == ["2026-10-26", "2026-11-02", "2026-11-09", "2026-11-16"]
    tc = next(r for r in pl["roster"] if r["name"] == "Twin C")
    assert [x["games"] for x in tc["sched"]] == [0, 2, 0, 0]
    # a 15-man lineup: Wednesday and Friday have one open slot (only XXX and AAA play), Tuesday has no NBA games at all.
    # So an AAA streamer starts 2 games this week and a BBB one none, though BBB plays twice too
    sl.lineup = 15
    pl = sl.planner()
    assert [(d["nba"], d["open"]) for d in pl["weeks"][0]["days"]][:5] == [(3, 0), (0, 0), (2, 1), (0, 0), (2, 1)]
    assert pl["weeks"][0]["open"] == 2 and pl["weeks"][0]["sit"] == 0
    t = {x["nba"]: x for x in pl["teams"]}
    assert t["AAA"]["weeks"][:2] == [4, 2] and t["AAA"]["open"][0] == 2 and t["BBB"]["weeks"][0] == 2 and t["BBB"]["open"][0] == 0
    assert t["AAA"]["fa"]["name"] == "Twin D" and set(t["AAA"]["mine"]) == {"Twin A", "Twin C"}
    sl.lineup = 10
    # playoff weeks: the schedule's weeks with no pairings after the last with some, unless settings name them; a
    # player parked in an IL slot sits out the planner, listed with his return date
    po = [{"week": 2, "start": "2026-10-26", "end": "2026-11-01", "matchups": [["Me", "Them"]]},
          {"week": 3, "start": "2026-11-02", "end": "2026-11-08", "matchups": []}]
    teams = {**snap["teams"], "Me": [{**x, "slot": "IL"} if x["name"] == "Twin C" else x for x in snap["teams"]["Me"]]}
    pw = model.League({**snap, "schedule": po, "teams": teams}, pd.concat([base, twins]), pd.concat([cur, twins]),
                      today=model.date(2026, 10, 26), sched=sl.sched, inj={"Twin C": sl.inj["twin c"]})
    pp = pw.planner()
    assert pp["playoffs"] == [{"week": 3, "start": "2026-11-02", "end": "2026-11-08"}] and pp["weeks"][0]["week"] == 2
    assert next(x for x in pp["teams"] if x["nba"] == "AAA")["playoffs"] == [2]
    assert pp["il"] == [{"name": "Twin C", "return": "2026-11-03"}] and "Twin C" not in {r["name"] for r in pp["roster"]}
    # B4: the week's Starts and Sit are the sums of the player rows: a player back from an IL slot this week (Twin C,
    # Thursday) is a row and not in the "not counted" list, and a game under way counts on neither
    rows = lambda pl, i=0: [r["sched"][i] for r in pl["roster"] if r["sched"][i]]
    bk = model.League({**snap, "schedule": po, "teams": teams}, pd.concat([base, twins]), pd.concat([cur, twins]),
                      today=model.date(2026, 10, 26), sched=sl.sched, inj={"Twin C": {**sl.inj["twin c"], "status": "DTD", "return": "2026-10-29"}})
    bp = bk.planner()
    tcb = next(r for r in bp["roster"] if r["name"] == "Twin C")
    assert bp["il"] == [] and tcb["il"] and tcb["sched"][0]["games"] > 0 and tcb["sched"][1] is None
    assert bp["weeks"][0]["starts"] == sum(x["starts"] for x in rows(bp)) and bp["weeks"][0]["sit"] == sum(x["games"] - x["starts"] for x in rows(bp))
    assert bp["weeks"][0]["starts"] == sum(bk.starts(*bk._week_roster("Me")[:2]).values())  # This week's games left
    for i in (1, 2):
        assert bp["weeks"][i]["starts"] == sum(x["starts"] for x in rows(bp, i)) and bp["weeks"][i]["sit"] == sum(x["games"] - x["starts"] for x in rows(bp, i))
    tk = model.League(bk.snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26), sched=sl.sched,
                      inj={"Twin C": {**sl.inj["twin c"], "status": "DTD", "return": "2026-10-29"}})
    tk.tipped = {"AAA"}  # Monday's AAA game tips off: its starters hold their slots (_tipoff) and aren't a game left
    tp, n0 = tk.planner(), bp["weeks"][0]
    bt, held = tp["weeks"][0], len(tk._held(tk._playing(tk.rosters["Me"])))
    assert held and bt["starts"] == n0["starts"] - held and bt["starts"] == sum(x["starts"] for x in rows(tp))
    assert bt["sit"] == sum(x["games"] - x["starts"] for x in rows(tp)) and bt["sit"] == n0["sit"]
    assert model.League({**pw.snap, "settings": {**pw.snap["settings"], "playoff_weeks": []}}, pd.concat([base, twins]),
                        pd.concat([cur, twins]), today=model.date(2026, 10, 26), sched=sl.sched).planner()["playoffs"] == []
    assert lg.planner()["weeks"] == []  # no NBA schedule: nothing to plan
    # with box scores: this season, last 14 and last 7 days (Oct 26: since Oct 12 and Oct 19)
    box = pd.DataFrame([{**line("Twin A", 180, PTS=p), "GAME_DATE": pd.Timestamp(d)}
                        for p, d in ((30, "2026-10-24"), (20, "2026-10-20"), (10, "2026-10-15"), (40, "2026-10-01"))])
    sl.logs = box.assign(key=box.PLAYER_NAME.map(model.norm))
    c = sl.card("Twin A")["lines"]
    assert [(w, c[w]["gp"], c[w]["PTS"]) for w in ("season", "last14", "last7")] == [
        ("season", 4, 25), ("last14", 3, 20), ("last7", 2, 25)]
    sl.logs = sl.logs[sl.logs.GAME_DATE > "2026-10-16"]  # the same 2 games in every window: shown once
    assert set(sl.card("Twin A")["lines"]) == {"ros", "season"}
    cl = sl.compare(["Twin A", "Twin B"])["players"]  # ... but compare keeps every window with games, to line them up
    assert set(cl[0]["lines"]) == {"ros", "season", "last30", "last14", "last7"} and set(cl[1]["lines"]) == {"ros"}
    sl.logs = None

    # news (N8): My team's panel asks news() about your players and their NBA teammates (Twin D and E are free agents
    # on AAA and BBB) since the snapshot or two days back, whichever is earlier; newest first, new = after the
    # snapshot. The card shows a player's news; a League without news() (offline) has none.
    now = model.datetime.now(model.timezone.utc)
    iso = lambda h: (now - model.timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ")
    asked = []
    def fake(keys, since=""):
        asked.append((set(keys), since))
        return {k: [{"date": iso(h), "headline": k, "story": ""}] for k, h in (("twin a", 3), ("twin d", 0.5)) if k in keys}
    nw = model.League({**snap, "pulled": (now - model.timedelta(hours=1)).isoformat()}, pd.concat([base, twins]),
                      pd.concat([cur, twins]), news=fake)
    assert [(x["name"], x["mine"], x["new"], x["team"]) for x in nw.roster_news()] == [
        ("Twin D", False, True, "FA"), ("Twin A", True, False, "Me")]
    keys, since = asked[0]
    assert {"twin a", "twin b", "twin d", "twin e", "player 150"} <= keys and iso(48.01) < since < iso(47.99)
    # the CLI's copy for the AI GM chat (brief()): your players' items whole, a teammate's latest headline, under 27 KB
    item = lambda n, mine, h: {"name": n, "mine": mine, "date": iso(h), "headline": "h", "story": "s" * 600}
    got = model.brief("news", [item("Mate", False, 1), item("Mine", True, 2), item("Mate", False, 3), item("Mine", True, 4)])
    assert [(x["name"], "story" in x) for x in got] == [("Mate", False), ("Mine", True), ("Mine", True)]
    long = model.brief("news", [item(f"Mate {i}", False, i) for i in range(300)] + [item("Mine", True, 400)])
    assert len(model.json.dumps(long)) <= 27000 and long[-1]["name"] == "Mine" and long[0]["name"] == "Mate 0"
    assert len(model.json.dumps(model.brief("news", [item("Mine", True, i) for i in range(100)]))) <= 27000
    assert nw.card("Twin A")["news"][0]["headline"] == "twin a" and "news" not in sl.card("Twin A")
    # news() itself: ESPN's names land on stats keys, a player is fetched again only when the index shows newer news,
    # and only news since `since` comes back (network and data/ swapped out)
    import io, json, tempfile, urllib.request
    from pathlib import Path
    ix, hits, old = {"Twin Á": [7, "2026-10-27T10:00:00Z"], "Nobody": [8, None]}, [], (model.news_index, urllib.request.urlopen, model.NEWS)
    feed = {"feed": [{"type": "Rotowire", "published": "2026-10-27T10:00:00Z", "headline": "Out", "story": "Knee."},
                     {"type": "Rotowire", "published": "2026-10-20T10:00:00Z", "headline": "Old", "story": ""},
                     {"type": "Media", "published": "2026-10-27T11:00:00Z", "headline": "Highlights"}]}
    model.news_index, model.NEWS = lambda: ix, Path(tempfile.mkdtemp()) / "news.json"
    urllib.request.urlopen = lambda url, timeout: hits.append(url) or io.BytesIO(json.dumps(feed).encode())
    try:
        assert model.news(["twin a"], "2026-10-26") == {"twin a": [{"date": "2026-10-27T10:00:00Z", "headline": "Out", "story": "Knee."}]}
        assert len(model.news(["twin a"])["twin a"]) == 2 and len(hits) == 1  # cached
        ix["Twin Á"][1] = "2026-10-28T00:00:00Z"
        assert model.news(["twin a"], "2026-10-28") == {"twin a": []} and len(hits) == 2  # newer news: fetched again
        assert model.news(["twin a"], "2026-10-29") == {} and len(hits) == 2  # nothing that recent: not even asked
    finally:
        model.news_index, urllib.request.urlopen, model.NEWS = old

    # teammates' injuries (N7): while a regular (REGULAR+ minutes) sits, SHARE of his minutes go to NBA teammates in
    # the rotation (10+), by room under ROOM and more to similar roles, at their own rates. USAGE of the shots, points,
    # assists and turnovers those minutes don't replace go to the same players by output, even one with no room
    rates = lambda big: ({"REB": 0.3, "BLK": 0.06, "AST": 0.03, "FG3M": 0.005} if big
                         else {"REB": 0.1, "BLK": 0.005, "AST": 0.2, "FG3M": 0.07})
    mate = lambda n, mins, big=False, t="AAA": line(n, 150, MIN=mins, TEAM_ABBREVIATION=t,
                                                    **{c: r * mins for c, r in rates(big).items()})
    ml = model.keyed(pd.DataFrame([mate("Star", 34), mate("Guard", 20), mate("Big", 20, True), mate("Iron", 41),
                                   mate("Deep", 8), mate("Sixth", 24, True), mate("Other", 20, t="BBB")]))
    team = ml.TEAM_ABBREVIATION.to_dict()
    lf = model.lifts(ml, team, [[k] for k in ml.index]).droplevel("set")  # each one sitting alone
    assert set(lf.index.get_level_values("by")) == {"star", "iron"}  # Sixth (24 min) isn't a regular, Other has no mates
    s = lf.xs("star", level="by")
    assert set(s.index) == {"guard", "big", "iron", "sixth"}  # same team, 10+ minutes
    assert abs(s.MIN.sum() - model.SHARE * 34) < 1e-9 and s.at["guard", "MIN"] > s.at["big", "MIN"]
    assert s.at["iron", "MIN"] == 0 < s.at["iron", "PTS"]
    own = ml.loc[s.index, model.RAW].div(ml.loc[s.index, "MIN"], axis=0).mul(s.MIN, axis=0)  # his minutes, their rates
    assert np.allclose(s.REB, own.REB) and np.allclose(s.STL, own.STL)
    assert abs((s.PTS - own.PTS).sum() - model.USAGE * (ml.at["star", "PTS"] - own.PTS.sum())) < 1e-9
    # sitting together (M4): Star and Iron out at once hand out SHARE of both their minutes to the players left (Iron
    # takes none of Star's, nor his usage), most minutes first, and nobody passes ROOM with both
    both = model.lifts(ml, team, [["star", "iron"]]).droplevel("set")
    got = both.groupby(level="key").sum()
    assert set(got.index) == {"guard", "big", "sixth"} and abs(got.MIN.sum() - model.SHARE * (34 + 41)) < 1e-9
    assert (ml.MIN[got.index] + got.MIN <= model.ROOM + 1e-9).all()
    bs = both.xs("star", level="by")  # Star's unreplaced shots go to the players left, Iron (out too) takes none
    own2 = ml.loc[bs.index, model.RAW].div(ml.loc[bs.index, "MIN"], axis=0).mul(bs.MIN, axis=0)
    assert abs((bs.PTS - own2.PTS).sum() - model.USAGE * (ml.at["star", "PTS"] - own2.PTS.sum())) < 1e-9
    # ROOM is a cap: a lone sitter with more to give than the rotation has room fills it, the rest goes to the bench
    big = model.lifts(ml.assign(MIN=ml.MIN.where(ml.index != "star", 120.0)), team, [["star"]]).droplevel("set")
    room = model.ROOM - ml.MIN[big.index.get_level_values("key")].to_numpy()
    assert np.allclose(big.MIN.to_numpy()[room > 0], room[room > 0]) and big.MIN.sum() < model.SHARE * 120
    # M25's measuring switches (python backtest.py minor; measured Nov 4, off): with REGULAR at 15, Sixth (24 min, under
    # FULL) hands out SHARE_LOW of his minutes; CAP_GIVE holds what one sitter hands out, his team's own split
    # included, to his own minutes. Off (as shipped), Sixth hands out nothing and the split isn't capped
    old = model.REGULAR, model.CAP_GIVE
    try:
        model.REGULAR = 15
        six = model.lifts(ml, team, [["sixth"]]).droplevel("set").xs("sixth", level="by")
        assert abs(six.MIN.sum() - model.SHARE_LOW * 24) < 1e-9
        model.REGULAR = old[0]
        lots = pd.Series({("guard", "star"): 15.0, ("big", "star"): 15.0, ("sixth", "star"): 15.0}).rename_axis(["key", "by"])
        free = model.lifts(ml, team, [["star"]], lots).MIN.sum()
        model.CAP_GIVE = True
        assert free > 34 and np.isclose(model.lifts(ml, team, [["star"]], lots).MIN.sum(), 34)
    finally:
        model.REGULAR, model.CAP_GIVE = old
    # stretches between returns, per team: who's still out in each
    sp = model.stretches({"a": "2026-11-03", "b": "2026-11-10", "c": "2026-11-03"}, {"a": "AAA", "b": "AAA", "c": "BBB"},
                         "2026-10-28")
    assert sorted(sp, key=lambda x: (sorted(x[2]), x[0])) == [
        ("2026-10-28", "2026-11-03", frozenset({"a", "b"})), ("2026-11-03", "2026-11-10", frozenset({"b"})),
        ("2026-10-28", "2026-11-03", frozenset({"c"}))]
    # priced_in(): a sitter out since before the season (no games in it) was in the preseason projection, so a player
    # with an expert line keeps 1 - PROJ_W x MIN_SHRINK / (GP + MIN_SHRINK) of his lift; Iron has played, no cut
    pi = model.priced_in(lf, ["iron"], {"guard": 4}, ["guard"])
    keep = 1 - model.PROJ_W * model.MIN_SHRINK / (4 + model.MIN_SHRINK)
    assert np.allclose(pi.loc[("guard", "star")], keep * lf.loc[("guard", "star")])
    assert np.allclose(pi.loc[("big", "star")], lf.loc[("big", "star")]) and np.allclose(pi.xs("iron", level="by"), lf.xs("iron", level="by"))
    # ...a rookie's expert line is ROOKIE_W of his prior (A2), so he keeps 1 - ROOKIE_W x ... of his
    pr = model.priced_in(lf, ["iron"], {"guard": 4}, ["guard"], ["guard"])
    assert np.allclose(pr.loc[("guard", "star")], (1 - model.ROOKIE_W * model.MIN_SHRINK / (4 + model.MIN_SHRINK)) * lf.loc[("guard", "star")])
    # had(): the lift a player had per game in the box scores. Star joined in game 1 and sat games 3 and 4, so Guard
    # (5 games) had 2/5 of it; game 0 came before Star's first and doesn't count
    box = pd.DataFrame([{"key": k, "TEAM_ABBREVIATION": "AAA", "GAME_ID": g, "GAME_DATE": pd.Timestamp(2026, 10, 20 + g)}
                        for g in range(5) for k in ("guard", "star") if k == "guard" or g in (1, 2)])
    h = model.had(box, team, ml, ["star"])
    assert list(h.index) == ["guard"] and np.allclose(h.loc["guard"], 2 / 5 * s.loc["guard"])
    # ... and a game two regulars sat counts their lifts together: Iron played games 0-3 and sat game 4 with Star
    box2 = pd.concat([box, pd.DataFrame([{"key": "iron", "TEAM_ABBREVIATION": "AAA", "GAME_ID": g,
                                          "GAME_DATE": pd.Timestamp(2026, 10, 20 + g)} for g in range(4)])])
    h2 = model.had(box2, team, ml, ["star", "iron"])
    assert np.allclose(h2.loc["guard"], (s.loc["guard"] + got.loc["guard"]) / 5)
    # each team's own split (onoff(), M13): Guard played 20 min with Star and 40 in the 2 games Star sat, Big 20 either
    # way. With his minutes with Star in free (2 games each side: worth 1 game), the rule's minutes p move to
    # (20 + K p) / (1 + K) for Guard and K p / (1 + K) for Big, and lifts() and had() hand out the moved minutes
    bx = pd.DataFrame([{"key": k, "TEAM_ABBREVIATION": "AAA", "GAME_ID": g, "GAME_DATE": pd.Timestamp(2026, 10, 20 + g),
                        "MIN": 34.0 if k == "star" else 40.0 if k == "guard" and g >= 3 else 20.0}
                       for g in range(1, 5) for k in ("guard", "big", "star") if k != "star" or g < 3])
    adj, K, p = model.onoff(bx, team, ml, ["star"]), model.ONOFF_K, s.MIN
    assert np.isclose(adj[("guard", "star")], (20 + K * p["guard"]) / (1 + K) - p["guard"]) and adj[("guard", "star")] > 0
    assert np.isclose(adj[("big", "star")], K * p["big"] / (1 + K) - p["big"]) and len(adj) == 2  # nobody else played
    sa = model.lifts(ml, team, [["star"]], adj).droplevel("set").xs("star", level="by")
    assert np.isclose(sa.at["guard", "MIN"], p["guard"] + adj[("guard", "star")]) and np.isclose(sa.at["iron", "MIN"], 0)
    assert np.allclose(model.had(bx, team, ml, ["star"], adj=adj).loc["guard"], 2 / 4 * sa.loc["guard"])
    # in the league: Twin C (AAA, out until Nov 3) lifts Twins A, D and F (AAA) for their games before then: every
    # game this week (p_week, which week_vec uses), 4 of the 6 left (p, rest of season). BBB's Twin B gets nothing
    no = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                      sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week})
    up = sl.lift.xs(("twin a", "twin c"), level=("key", "by")).iloc[0]
    gap = lambda a, b, k: (a.loc[k, model.RAW] - b.loc[k, model.RAW]).astype(float).to_numpy()
    assert up.MIN > 0.5 and not len(no.lift)
    assert np.allclose(gap(sl.p, no.p, "twin a"), 4 / 6 * up[model.RAW]) and np.allclose(gap(sl.p_week, no.p_week, "twin a"), up[model.RAW])
    assert not gap(sl.p_week, no.p_week, "twin b").any() and sl.value(["twin a"]).iloc[0] > no.value(["twin a"]).iloc[0]
    assert sl.week_vec(["twin a"])[model.RAW.index("PTS")] > no.week_vec(["twin a"])[model.RAW.index("PTS")]
    assert sl.player("twin a")["lift"] == [{"by": "Twin C", "return": "2026-11-03", "games": 4, "days": 8, "term": "medium",
                                           **{c: round(float(up[c]), 1) for c in ["MIN"] + model.COUNTING}}]
    assert "lift" not in no.player("twin a") and "lift" not in sl.player("twin c") and "lift" in sl.card("Twin D")
    # no games before his return (Twin C back Oct 27, no AAA game on the 26th): no stretch lift. Dec 14: from his date
    # on he may still sit (his own line: RETURN_LATE^j), so each of those games lifts Twin A by that chance, no more
    gone = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                        sched={"AAA": week[1:], "BBB": week, "XXX": week},
                        inj={"Twin C": {"status": "O", "note": "Ankle.", "return": "2026-10-27"}})
    tail = gone.lift.xs(("twin a", "twin c"), level=("key", "by"))
    tail = tail[tail.index.get_level_values("from") >= "2026-10-27"]  # the stretch before his date: nothing to play
    q = model.still_out(model.RETURN_LATE["O"], np.arange(1, len(tail) + 1))
    assert list(tail.index.get_level_values("from")) == gone.game_days("twin c", gone.week_end) and np.allclose(tail.MIN, up.MIN * q)
    g_a = gap(gone.p_week, no.p_week, "twin a")[model.RAW.index("PTS")]
    assert 0 < g_a < up.PTS and np.isclose(g_a, up.PTS * q.sum() / len(gone.game_days("twin a", gone.week_end)))
    # B23 (AI GM note, Nov 25): a what-if out lifts his teammates exactly as ESPN listing him to that date does (season
    # line, This week, the card's list), and a what-if healthy takes ESPN's lift away
    wl = lambda **k: model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26), sched=sl.sched, **k)
    wo, wh = wl(what={"Twin C": {"health": "out", "until": "2026-11-03"}}), wl(inj=sl.inj, what={"Twin C": {"health": "healthy"}})
    assert wo.lift.equals(sl.lift) and wo.p[model.RAW].equals(sl.p[model.RAW]) and wo.p_week[model.RAW].equals(sl.p_week[model.RAW])
    assert wo.lifted == sl.lifted and len(wl(inj=sl.inj).lift) and not len(wh.lift) and not gap(wh.p_week, no.p_week, "twin a").any()
    # two out at once: Twin D (AAA) is out until Oct 30 too, so until then Twin C's and Twin D's minutes go to the
    # AAA players left, and from Oct 30 Twin D takes his share of Twin C's. The twins play 31.6, so Twin C (first of
    # two equal) fills Twin A's room both times and Twin D's minutes go to the bench, but his unreplaced shots still
    # come Twin A's way. Twin A's week (Oct 26, 28, 30, Nov 1) is half of each stretch. At ROOM 36 (A9d #7 raised it to
    # 40, where Twin C's share no longer fills the room)
    old_room, model.ROOM = model.ROOM, 36
    try:
        two = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                           sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week},
                           inj={"Twin C": {"status": "O", "note": "Ankle.", "return": "2026-11-03"},
                                "Twin D": {"status": "O", "note": "Knee.", "return": "2026-10-30"}})
    finally:
        model.ROOM = old_room
    rows = two.lift.xs("twin a", level="key")  # Dec 14: a one-day row is a game Twin D may still sit after his date
    day1 = (pd.to_datetime(rows.index.get_level_values("until")) - pd.to_datetime(rows.index.get_level_values("from"))).days == 1
    ta, tl = rows[~day1].groupby(level="from").sum(), rows[day1]
    assert list(ta.index) == ["2026-10-26", "2026-10-30"] and np.allclose(ta.MIN, 36 - no.p_week.at["twin a", "MIN"])
    assert ta.PTS.iloc[0] > ta.PTS.iloc[1] > 0 and set(tl.index.get_level_values("by")) == {"twin d"} and (tl.MIN == 0).all()
    assert np.allclose(gap(two.p_week, no.p_week, "twin a"), (ta[model.RAW].iloc[0] + ta[model.RAW].iloc[1]) / 2 + tl[model.RAW].sum() / 4)
    assert [(x["by"], x["games"]) for x in two.player("twin a")["lift"]] == [("Twin C", 4)]  # Twin D's: no minutes
    assert "twin d" not in two.lift.xs("2026-10-26", level="from").index.get_level_values("key")  # out: takes nothing
    # ... and Start / sit plays each game on its own day's lift, not the week's average: Twin A's Oct 26 game gets the
    # first stretch's, his Oct 30 game the second's, and his four games together are This week's line. On Oct 26 the
    # lineup lists both teammates (Twin D's shots without minutes count too)
    wp, r = two._week_plan("Them"), [two._plays("twin a", d) for d in week[:4]]
    one, flat = [wp["one"][d, "twin a"] for d in week[:4]], no.p_week.loc["twin a", model.RAW].to_numpy(float)
    assert np.allclose(one[0], r[0] * (flat + ta[model.RAW].iloc[0])) and np.allclose(one[2], r[2] * (flat + ta[model.RAW].iloc[1] + tl.xs("2026-10-30", level="from")[model.RAW].sum()))
    assert np.allclose(sum(x / p for x, p in zip(one, r)) / 4, two.p_week.loc["twin a", model.RAW].to_numpy(float))
    mon = next(o for o in two.start_sit("Them")["days"][0]["options"] if o["name"] == "Twin A")
    assert sorted((x["name"], x["term"]) for x in mon["lift"]["out"]) == [("Twin C", "medium"), ("Twin D", "short")] and mon["lift"]["MIN"] > 0.5 and 0 < mon["plays"] <= 100
    # ... and the box scores are read net of the lifts players had: Twin C sat 2 of Twin A's 4 games, so Twin A's line
    # drops (back to what it'd be with everyone playing); Twin D, with no games, keeps his
    bx = pd.DataFrame([{**line(f"Twin {t}", 180), "TEAM_ABBREVIATION": "AAA", "GAME_ID": g,
                        "GAME_DATE": pd.Timestamp(2026, 10, 20 + g)} for g in range(4) for t in "AC" if t == "A" or g < 2])
    wl = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                      sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week}, logs=bx.assign(key=bx.PLAYER_NAME.map(model.norm)))
    assert wl.p.at["twin a", "MIN"] < no.p.at["twin a", "MIN"] and wl.p.at["twin d", "MIN"] == no.p.at["twin d", "MIN"]
    assert wl.p_week.at["twin a", "MIN"] < no.p_week.at["twin a", "MIN"]
    # D1: each game this week counts the NBA opponent's factor per stat (opp_factors(): what that team allowed per game
    # ÷ the league's, shrunk by OPP_K of its games). AAA scored Twin A + Twin C against BBB, Twin A alone at CCC, so
    # BBB allowed more than the league and CCC less; all of AAA's games this week at BBB scale This week's line and
    # Start / sit's game by BBB's factor, and with no opponents nothing moves
    bo = bx.assign(key=bx.PLAYER_NAME.map(model.norm), MATCHUP=["AAA vs. BBB" if g < 2 else "AAA @ CCC" for g in bx.GAME_ID])
    tot, f = bo.groupby("GAME_ID")[model.RAW].sum(), model.opp_factors(bo)
    assert np.allclose(f["BBB"], (2 * tot.iloc[:2].mean() / tot.mean() + model.OPP_K) / (2 + model.OPP_K))
    assert (f["BBB"] > 1).all() and (f["CCC"] < 1).all() and np.allclose((f["BBB"] - 1) / (1 - f["CCC"]), 1)
    off, on = (model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                            sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week}, logs=bo, opps=o)
               for o in ({}, {"AAA": dict.fromkeys(week, "BBB")}))
    assert np.allclose(off.week_vec(["twin a"]), wl.week_vec(["twin a"]))
    assert np.allclose(on.week_vec(["twin a"]), off.week_vec(["twin a"]) * f["BBB"])
    d0, old_k = week[0], model.OPP_K
    assert np.allclose(on._week_plan("Them")["one"][d0, "twin a"], off._week_plan("Them")["one"][d0, "twin a"] * f["BBB"])
    # A9d #5: a later week (_sched_week: playoffs, weeks ahead, the season sim) counts it too; nobody else's moves
    i, F = on._ix["twin a"], on._opp_week(week[0], week[-1])
    assert np.allclose(F[i], f["BBB"]) and np.allclose(np.delete(F, [on._ix[k] for k in on._ix if on.nba.get(k) == "AAA"], 0), 1)
    w_on, w_off = on._sched_week(week[0], week[-1])[0][i], off._sched_week(week[0], week[-1])[0][i]
    assert (w_on > w_off).all()
    try:
        model.OPP_K = None  # off
        assert model.opp_factors(bo) == {}
    finally:
        model.OPP_K = old_k
    # A6/A7: the season line (p) nets NET_SEASON of had() with MIN_SHRINK_SEASON games of minutes, This week (p_week)
    # all of it at MIN_SHRINK. One line when the knobs agree; This week never moves with them; half netted is the
    # midpoint (minutes are linear in it); 6 games keep (GP + 3) / (GP + 6) of what 3 do of Twin A's gap from his prior
    old = model.MIN_SHRINK_SEASON, model.NET_SEASON
    try:
        def at(k, s):
            model.MIN_SHRINK_SEASON, model.NET_SEASON = k, s
            return model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                                sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week}, logs=bx.assign(key=bx.PLAYER_NAME.map(model.norm)))
        one = at(model.MIN_SHRINK, 1.0)
        # WEEK_MIN: one line for the season's best teams x roster; outside it only the minutes move, his rates kept
        mv = ~np.isclose(one.p.MIN.astype(float), one.p_week.MIN.astype(float))
        assert mv.any() and (one.z.sum(axis=1).rank(ascending=False)[mv] > one.teams_n * one.roster_n).all()
        rt = [q[model.RAW].astype(float).div(q.MIN.astype(float).clip(lower=1e-9), axis=0).to_numpy() for q in (one.p, one.p_week)]
        assert np.allclose(one.p[model.RAW].to_numpy(float)[~mv], one.p_week[model.RAW].to_numpy(float)[~mv]) and np.allclose(rt[0][mv], rt[1][mv])
        assert np.allclose(one.p_week[model.RAW].to_numpy(float), wl.p_week[model.RAW].to_numpy(float))
        m = {s: at(model.MIN_SHRINK, s).p.at["twin a", "MIN"] for s in (0.0, 0.5)}
        assert m[0.0] > m[0.5] > one.p.at["twin a", "MIN"] and np.isclose(m[0.5], (m[0.0] + one.p.at["twin a", "MIN"]) / 2)
        prior, six = at(1e9, 1.0).p.at["twin a", "MIN"], at(6, 1.0).p.at["twin a", "MIN"]
        gp = one.cur.GP["twin a"]  # this season's (60: the box scores' 4 games don't match it, so fetch()'s line)
        assert abs(one.p.at["twin a", "MIN"] - prior) > 3 and np.isclose(six - prior, (gp + model.MIN_SHRINK) / (gp + 6) * (one.p.at["twin a", "MIN"] - prior))
    finally:
        model.MIN_SHRINK_SEASON, model.NET_SEASON = old
    # B11: back from missing games, a player's first games run short. Twin C sat AAA's last 2: RAMP's first row for his
    # games Monday and Wednesday, in This week's totals (week_vec) but not his games count; Twin A played them all; no
    # box scores, no ramp
    assert wl._ramp == {("twin c", "2026-10-26"): 0.96, ("twin c", "2026-10-28"): 0.98} and no._ramp == {}
    low = copy.copy(wl)  # Dec 23: a fringe line ramps the same (a 15-minute cutoff made his game jump when he crossed it)
    low.p_week = wl.p_week.assign(MIN=8.0)
    low.__dict__.pop("_ramp", None)
    assert low._ramp == wl._ramp
    pc = wl.p_week.at["twin c", "PTS"] * sum(wl._plays("twin c", d) * wl._ramp.get(("twin c", d), 1) for d in week[:4])
    assert np.isclose(wl.week_vec(["twin c"])[model.RAW.index("PTS")], pc) and wl.starts(["twin c"])["twin c"] == 4
    # Dec 14 (Tobias Harris, 15 min in his first game back): one already back picks up his ramp where he is. Twin C
    # missed AAA's first 3 and played the 4th: his next games are the 2nd-4th of the 3-5 row, not a full line
    b3 = pd.DataFrame([{**line(f"Twin {t}", 180), "TEAM_ABBREVIATION": "AAA", "GAME_ID": g,
                        "GAME_DATE": pd.Timestamp(2026, 10, 20 + g)} for g in range(4) for t in "AC" if t == "A" or g == 3])
    w3 = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                      sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week}, logs=b3.assign(key=b3.PLAYER_NAME.map(model.norm)))
    assert [w3._ramp[("twin c", d)] for d in week[:3]] == list(model.RAMP[1][1][1:4]) and ("twin c", week[3]) not in w3._ramp
    assert not any(k == "twin a" for k, _ in w3._ramp)
    # ... but a regular with no game this season and no injury listing isn't sitting out: he's left the league (Oct 30:
    # Westbrook and Rozier took up to 9 minutes a game off their old teammates' lines). Twin C in no box score: played
    # this season, he's a sitter and Twin A's shots in those games come off his line (his minutes are capped at ROOM
    # by Twins D and F already); never, he isn't
    solo = bx[bx.PLAYER_NAME == "Twin A"].assign(key="twin a")
    at = lambda c: model.League(snap, pd.concat([base, twins]), pd.concat([cur, c]), today=model.date(2026, 10, 26), logs=solo)
    phantom, sat = at(twins.drop("twin c")), at(twins)
    assert "twin c" not in phantom.here and "twin c" in sat.here and phantom.p.at["twin a", "PTS"] > sat.p.at["twin a", "PTS"]
    # hurt with no game this season and team games before his first one here: the longest row (Nov 9: StopIteration,
    # the sentinel plus those games ran past RAMP's last bound)
    gone = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26), logs=solo,
                        inj={"Twin C": {"status": "O", "note": "Ankle.", "return": "2026-10-30"}},
                        sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week})
    assert {f for (k, _), f in gone._ramp.items() if k == "twin c"} <= set(model.RAMP[-1][1]) and any(k == "twin c" for k, _ in gone._ramp)
    # healthy but benched (Jan 2): off the injury list, no tag, sat his team's last 1, 2, 3 games: capped at BENCHED this
    # week, the season's rate as it was; on ESPN's list, or just traded there, he isn't benched
    tri = pd.concat([pd.concat([solo.iloc[:1]] * 4).assign(GAME_DATE=pd.to_datetime(["2026-10-21", "2026-10-22", "2026-10-23", "2026-10-24"])),
                     solo.iloc[:1].assign(PLAYER_NAME="Twin C", key="twin c", GAME_DATE=pd.Timestamp("2026-10-21"))])
    sat_for = lambda n, lg=tri, **m: model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                                                  logs=lg[lg.GAME_DATE <= pd.Timestamp(f"2026-10-{21 + n}")], **m)
    for n, p in ((1, model.BENCHED[1]), (2, model.BENCHED[2]), (3, model.BENCHED[4])):
        b = sat_for(n); assert b.rate_week["twin c"] == min(p, b.rate["twin c"]) < b.rate["twin c"] and "twin c" not in b.fresh
    assert sat_for(3).rate["twin c"] == sat_for(3, tri.assign(TEAM_ABBREVIATION=["AAA"] * 4 + ["ZZZ"])).rate_week["twin c"]  # just traded
    hurt = sat_for(3, inj={"Twin C": {"status": "DTD", "note": "Ankle."}}); assert hurt.rate_week["twin c"] == hurt.rate["twin c"]
    # opening week: a team yet to play while others have isn't sitting its players (Jan 2), the injured ones apart
    opening = lambda **m: model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26), logs=solo,
                                       sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week}, **m)
    op = opening(); yet = [k for k in op.p.index if op.nba.get(k) in ("BBB", "XXX")]
    assert yet and set(yet) <= op.fresh and "twin c" not in op.fresh  # his own team (AAA) has played without him
    assert yet[0] not in opening(inj={yet[0]: {"status": "O", "note": "Ankle.", "return": "2026-10-30"}}).fresh
    # recent form: the last FORM_DAYS of box scores, for players with FORM_GP+ games in them (Twin C played 2)
    assert wl.player("twin a")["form_gp"] == 4 and "form" not in wl.player("twin c")
    late = model.League(snap, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 11, 5),
                        logs=bx.assign(key=bx.PLAYER_NAME.map(model.norm)))
    assert "form" not in late.player("twin a") and late.movers()["window"] == "the last 14 days"  # 2 games since Oct 22

    # this week: no opponent until one is known; streams score more games higher, a waiver claim plays from the day
    # it clears; banked totals decide a category, a punt doesn't concede it (real odds: Yahoo scores it), last week's
    # matchup is ignored
    assert sl.this_week()["opponent"] is None
    wk = sl.this_week("Them")
    gain = {s["name"]: s["gain"] for s in wk["streams"]}
    assert "Twin D" in gain and gain["Twin D"] > gain.get("Twin E", -99) and gain["Twin D"] > gain.get("Twin F", -99)
    assert next(s for s in wk["streams"] if s["name"] == "Twin D")["games"] == 4
    assert sl.this_week("Them", limit=50)["streams"][-1]["gain"] >= 0.1 and wk["games"]["you"] > 0
    # Q32: what each stream gives, category by category: its changes average to its gain (a categories league, no
    # lean), and the plan's to the plan's; Play for every category is no goal, Play for one keeps the real numbers
    for x in wk["streams"]:
        assert abs(np.mean([b - a for a, b in x["cats"].values()]) - x["gain"]) < 0.11 and 0 <= x["win"] <= 100
    if wk["plan"] and wk["plan"]["moves"]:
        assert abs(np.mean([b - a for a, b in wk["plan"]["cats"].values()]) - wk["plan"]["gain"]) < 0.11 * len(wk["plan"]["moves"])
    every = sl.this_week("Them", cats=sl.cats)
    assert every.pop("goal") == sl.cats and every == wk
    pw1 = sl.this_week("Them", cats=["pts"])
    assert pw1["goal"] == ["PTS"] and pw1["weights"] == {c: 0.0 for c in sl.cats if c != "PTS"}
    assert (pw1["win"], pw1["score"], pw1["cats"]) == (wk["win"], wk["score"], wk["cats"])
    # Q34 (Martin, Nov 17: "i should be able to pick if i think i have a chance"): category weights. _leaning() is a
    # copy whose _wscore() counts each category that many times (the rest once), so every pick This week makes leans
    # that way, while the league itself and the real odds it reports are untouched; a weight of 1 everywhere is no lean
    lz, q = sl._leaning({"pts": 2, "TO": 0}), np.linspace(0.1, 0.9, 9)
    assert lz is not sl and lz._leaning() is lz and sl._leaning({}) is sl and sl._leaning({"PTS": 1}) is sl and sl.lean is None
    assert abs(float(lz._wscore(q)) - (q.sum() + q[sl.cats.index("PTS")] - q[sl.cats.index("TOV")]) / 9) < 1e-12
    assert float(sl._wscore(q)) == q.mean() and model.weights("PTS=2, to=0.5") == {"PTS": "2", "to": "0.5"} and model.weights("") is None
    lw = sl.this_week("Them", weights={"PTS": 2})
    assert lw["weights"] == {"PTS": 2.0} and "weights" not in wk and (lw["win"], lw["score"], lw["cats"]) == (wk["win"], wk["score"], wk["cats"])
    lp = sl._leaning({"PTS": 2})
    assert sl.start_sit("Them", weights={"PTS": 2}) == lw["lineups"] and sl.this_week("Them") == wk
    for bad in ({"XYZ": 2}, {"PTS": 6}, {"PTS": -1}, {"PTS": "a"}):
        try:
            sl._leaning(bad)
            assert False, bad
        except KeyError:
            pass
    # the daily lineup limit in a later week (_capped, Nov 13): 16 players on the same four nights against 10 slots
    # lose games and totals; five players all start, so nothing changes
    ks, P = sl.rosters["Me"], model.RAW.index("PTS")
    un, (cp, st) = sl.vec(ks, team="Me", wk=sl._sched_week(week[0], week[3])), sl._capped(ks, "Me", week[0], week[3])
    assert st == sl.lineup * 4 and (cp <= un + 1e-9).all() and cp[P] < un[P]  # 10 of the 15 healthy ones a night
    assert np.allclose(sl._capped(ks[:5], "Me", week[0], week[3])[0], sl.vec(ks[:5], team="Me", wk=sl._sched_week(week[0], week[3])))
    # a trade's drop, your pick over the model's (Nov 13): he's the one cut; a player in the deal or not yours is refused
    deal = (["Player 198"], ["Player 199", "Player 195"])
    cut = lambda r: [x["name"] for x in r["roster_after"]["you"] if x["move"] == "drop"]
    auto = lg.trade(*deal, free=False)
    keep = next(x["name"] for x in auto["roster_after"]["you"] if not x["move"] and x["name"] not in cut(auto))
    assert len(cut(auto)) == 1 and cut(lg.trade(*deal, free=False, drop=[keep])) == [keep] == cut(lg.trade(*deal, drop=[keep]))
    for bad in (["Player 198"], ["Player 199"], ["Player 151"]):
        try:
            lg.trade(*deal, drop=bad)
            assert False
        except KeyError:
            pass
    # the week's paths (Nov 13): no move first, then plans by adds used; the plan is the best one found from every
    # opening, so no path beats it by more than rounding, and it's the one marked
    ps = wk["paths"]
    assert ps[0]["adds"] == 0 and not ps[0]["moves"] and ps[0]["win"] == wk["win"] and ps[0]["score"] == wk["score"]
    assert [x for x in ps if x.get("pick")] == [next(x for x in ps if {(m["add"], m["drop"], m["day"]) for m in x["moves"]}
                                                                 == {(m["add"], m["drop"], m["day"]) for m in wk["plan"]["moves"]})]
    assert max(x["gain"] for x in ps) <= wk["plan"]["gain"] + 0.11 and all(x["adds"] == len(x["moves"]) for x in ps)
    assert all(x["games"] >= ps[0]["games"] for x in ps if x["gain"] > 0 and x["adds"] == 1)
    assert all(s["drop"] != "Twin C" for s in sl.this_week("Them", limit=50)["streams"])  # injured: never dropped
    assert wk["cats"]["FG%"]["you"][0] is None and 0 < wk["cats"]["PTS"]["you"][1] and not wk["live"]
    up = model.League({**snap, "matchup": {"opponent": "Them", "week_end": "2026-11-01",
                                           "totals": {"Me": {"PTS": 900, "FGM": 40, "FGA": 80}, "Them": {"PTS": 100}},
                                           "games": {"Me": {"played": 7, "left": 32}, "Them": {"played": 10, "left": 27}}}},
                      pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                      sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week})
    w2 = up.this_week()
    assert w2["opponent"] == "Them" and w2["live"] and w2["cats"]["PTS"]["call"] == "safe" and w2["win"] > wk["win"]
    assert w2["cats"]["PTS"]["you"][0] == 900 and w2["cats"]["FG%"]["you"][0] == 50.0
    assert w2["yahoo_games"]["them"] == {"played": 10, "left": 27} and "yahoo_games" not in wk
    pw = up.this_week(punt=["PTS"])
    assert pw["cats"]["PTS"] == {**w2["cats"]["PTS"], "call": "punt"} and pw["win"] == w2["win"] and pw["score"] == w2["score"]
    # the week so far comes from every pairing in the snapshot, so an opponent picked in the app has his too (Oct 30:
    # one without read 100%, your week against his nothing); a side with none zeroes both, as on a Monday
    at = lambda **m: model.League({**snap, **m}, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                                  sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week},
                                  inj={"Twin C": {"status": "O", "note": "Ankle.", "return": "2026-11-03"}}).this_week()
    w5 = at(matchup={"opponent": "Them", "week_end": "2026-11-01"},
            matchups=[{"teams": ["Me", "Them"], "totals": {"Me": {"PTS": 900}, "Them": {"PTS": 100}}}])
    assert w5["live"] and w5["cats"]["PTS"]["you"][0] == 900 and w5["cats"]["PTS"]["them"][0] == 100
    w6 = at(matchup={"opponent": "Them", "week_end": "2026-11-01", "totals": {"Me": {"PTS": 900}}})
    assert not w6["live"] and w6["cats"]["PTS"]["you"][0] == 0 and w6["win"] == wk["win"]
    stale = model.League({**snap, "matchup": {"opponent": "Them", "week_end": "2026-10-25"}}, pd.concat([base, twins]),
                         pd.concat([cur, twins]), today=model.date(2026, 10, 26))
    assert stale.this_week()["opponent"] is None and stale.week_end == "2026-11-01" and stale.rolled
    # ... unless the season schedule names the next one: a 14-day week, no score yet
    sched = [{"week": 1, "start": "2026-10-20", "end": "2026-10-25", "matchups": [["Them", "Me"]]},
             {"week": 2, "start": "2026-10-26", "end": "2026-11-08", "matchups": [["Them", "Me"]]}]
    nxt = model.League({**stale.snap, "schedule": sched}, pd.concat([base, twins]), pd.concat([cur, twins]),
                       today=model.date(2026, 10, 26))
    assert nxt.week_end == "2026-11-08" and nxt.this_week()["opponent"] == "Them" and not nxt.this_week()["live"]
    # totals pulled after Monday's games already hold them: the rest of the week counts from Tuesday
    late = model.League({**snap, "matchup": {"opponent": "Them", "week_end": "2026-11-01", "from": "2026-10-27"}},
                        pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                        sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week})
    assert late.games_week["twin a"] == 3 and late.games_week["twin b"] == 1
    # ... and a snapshot from an earlier day: the days since its `from` come from the box scores (Twin A's Monday 30
    # points), not lost, and the rest of the week still starts today (Oct 31: an Oct 30 snapshot dropped 18 games)
    box = pd.DataFrame([{**line("Twin A", 180, PTS=30), "TEAM_ABBREVIATION": "AAA", "GAME_ID": 1,
                         "GAME_DATE": pd.Timestamp(2026, 10, 26)}]).assign(key="twin a")
    gap = model.League({**snap, "matchup": {"opponent": "Them", "week_end": "2026-11-01", "from": "2026-10-26",
                                            "totals": {"Me": {"PTS": 100}, "Them": {"PTS": 50}}}},
                       pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 27),
                       sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week}, logs=box)
    assert gap._so_far()["Me"]["PTS"] == 130 and gap._so_far()["Them"]["PTS"] == 50 and gap.games_week["twin a"] == 3
    # B1: switching teams (/api/me) keeps the week's `from`, dates and Yahoo games; the opponent, the old team's, comes
    # from the schedule. Before, the matchup was cleared: `from` fell to today and Monday's 30 points were lost
    gsched = [{"week": 2, "start": "2026-10-26", "end": "2026-11-01", "matchups": [["Them", "Me"]]}]
    m0 = {**gap.snap["matchup"], "week_start": "2026-10-26",
          "games": {"Me": {"played": 3, "left": 20}, "Them": {"played": 2, "left": 22}}}
    s0 = {**gap.snap, "schedule": gsched, "matchup": m0}
    sw = model.switched(s0, "Them")
    assert sw == {**m0, "opponent": "Me"}  # `from`, the dates, Yahoo's games and the totals stay
    them = model.League({**s0, "me": "Them", "matchup": sw}, pd.concat([base, twins]), pd.concat([cur, twins]),
                        today=model.date(2026, 10, 27), sched={"AAA": week, "BBB": week[:1] + week[3:], "XXX": week}, logs=box)
    assert them.matchup["opponent"] == "Me" and them.this_week()["today"] == "2026-10-27"
    assert them._so_far()["Me"]["PTS"] == 130 and them.games_week["twin a"] == 3  # Monday in the score, the rest from today
    back = model.switched({**s0, "me": "Them", "matchup": {**sw, "opponent": "Me"}}, "Me")  # an opponent picked, then back
    assert back == m0  # switching back: the file's matchup again
    # a "Jan 2" claim read on Dec 30 clears next year: Twin F gets 2 of the 4 games left, not all 4
    ny = ["2026-12-30", "2027-01-01", "2027-01-02", "2027-01-03"]
    nl = model.League({**snap, "free_agents": [f for f in snap["free_agents"] if f["name"] != "Twin F"]
                       + [{"name": "Twin F", "nba": "AAA", "waiver": "Jan 2"}]}, pd.concat([base, twins]),
                      pd.concat([cur, twins]), today=model.date(2026, 12, 30), sched={"AAA": ny, "XXX": ny})
    assert next(s for s in nl.this_week("Them", limit=50)["streams"] if s["name"] == "Twin F")["games"] == 2
    # ... and the add/drop evaluator scores a stream's move the same way: this week's gain, the season's, his games
    # (a claim from the day it clears), nothing for this week without an opponent, a punt concedes the category for
    # the season only (this week's odds are real)
    for st in sl.this_week("Them", limit=50)["streams"]:
        r = sl.add_drop(st["name"], st["drop"], opp="Them")
        assert abs(r["week"]["net"] - st["gain"]) < 0.06 and abs(r["net"] - st["season"]) < 0.06
        assert r["week"]["games"]["add"] == st["games"]
    f = sl.add_drop("Twin F", "Player 150", opp="Them")["week"]
    assert f["claim"] == "2026-11-01" and f["games"]["add"] == 1 and sl.add_drop("Twin D", "Player 150")["week"] is None
    pp = up.add_drop("Twin D", "Player 150", punt=["PTS"])
    assert pp["week"]["opponent"] == "Them" and pp["cats"]["PTS"]["season"] == [0, 0] and pp["cats"]["PTS"]["week"][0] > 50
    assert pp["week"] == up.add_drop("Twin D", "Player 150")["week"]
    # start/sit (Oct 30): on a full day the players who add most to this week's matchup start, not the best per-game
    # values. Player 150, your worst, blocks 6 a game this week only: he starts over a better player every day and
    # BLK and the week go up, with BLK punted too (Nov 6: this week's odds are real, Yahoo scores every category)
    # Start / sit's days count the bench filling in for a starter who sits (M19), as This week's numbers do: 15 play
    # most days for 10 slots and 26% of the starters sit, so the week is more than the starters' games alone
    r0, pts = sl._week_plan("Them"), model.RAW.index("PTS")
    assert np.allclose(r0["v0"], sl._matchup("Them")[1]["Me"])
    assert r0["v0"][pts] > 1.05 * sum(r0["one"][d, k][pts] for d, on in r0["base"].items() for k in on)
    ss = sl.start_sit("Them")
    assert len(ss["days"]) == 4 and all(len(d["start"]) <= 10 for d in ss["days"]) and ss["gain"] >= 0
    sl.p_week.at["player 150", "BLK"] = 6
    sl.__dict__.pop("_pw", None)  # week_vec()'s copy of p_week, fixed at load
    ss = sl.start_sit("Them")
    assert all(d["in"] == ["Player 150"] and len(d["out"]) == 1 for d in ss["days"]) and ss["gain"] > 0
    assert ss["cats"]["BLK"][1] > ss["cats"]["BLK"][0] and all(d["why"]["BLK"] > 0 for d in ss["days"])
    assert [d["in"] for d in sl.start_sit("Them", punt=["BLK"])["days"]] == [d["in"] for d in ss["days"]]
    tw = sl.this_week("Them")  # This week's lineups are Start / sit's
    assert tw["lineups"] == sl.start_sit("Them") and sl.start_sit() is None  # no opponent saved
    # every starting slot comes back in Yahoo's order, None where nobody with a game fits (Nov 2: no SF while George
    # and Black rested)
    old = {k: dict(m) for k, m in sl.meta.items()}
    for k in sl.p.index:
        sl.meta.setdefault(k, {})["pos"] = "C"
    sl.slots, sl._lineups = ["C", "SF"], {}
    assert all(d["slots"][0][0] == "C" and d["slots"][1] == ["SF", None] for d in sl.start_sit("Them")["days"])
    sl.slots, sl.meta, sl._lineups = [], old, {}
    # ... at the best plan no one change helps (options: what flipping each player's call does), and playing for AST
    # alone can only raise AST's odds over playing for every category
    assert all(o["flip"] <= 0 for d in ss["days"] for o in d["options"] if "flip" in o)
    ast = sl.start_sit("Them", cats=["AST"])
    assert ast["goal"] == ["AST"] and ast["goal_gain"] >= 0 and sl.start_sit("Them", cats=["BLK"], punt=["BLK"]) == sl.start_sit("Them", punt=["BLK"])
    sl.p_week.at["player 150", "BLK"] = sl.p.at["player 150", "BLK"]
    sl.__dict__.pop("_pw", None)
    # ... and a player who only turns it over sits even with a slot open (a 15-man lineup): he's on the bench every day
    sl.lineup, tov = 15, sl.p_week.loc["player 150"].copy()
    sl.p_week.loc["player 150", model.RAW] = 0.0
    sl.p_week.at["player 150", "TOV"] = 10
    sl.__dict__.pop("_pw", None)
    assert all(d["bench"] == ["Player 150"] for d in sl.start_sit("Them")["days"] if "Player 150" in d["sit"] + d["start"])
    for d in sl.start_sit("Them")["days"]:  # Q30: Benched says why: sat on purpose with a slot open, or no slot left
        assert [b["name"] for b in d["benched"]] == d["sit"]
        assert all(("on purpose" in b["why"]) == (b["name"] in d["bench"]) and (b["name"] in d["bench"] or "slot" in b["why"]) for b in d["benched"])
    sl.lineup, sl.p_week.loc["player 150"] = 10, tov
    sl.__dict__.pop("_pw", None)

    # IL players back this week (M21; before, they sat all week): a parked player starts from his first game after his
    # return (a game-day listing's chance for it, M16) in place of who his team cuts then, the cut playing until the day
    # before. Yours: il_plan()'s cut; another team's: _return()'s rule (its weakest active player by effective value,
    # while he beats him). An open spot takes him with nobody cut; one back after the week sits it out. B11: ESPN's
    # date is a guess (Twin C, "Ankle."), so he plays his j-th game from it at 1 - RETURN_LATE^j of his rate and his cut
    # stays until he's likelier back than not, his 2nd game (Nov 1); a game-day listing (Twin G, probable) is M16's
    tw = pd.concat([twins, model.keyed(pd.DataFrame([line("Twin G", 180)]))])
    mk = lambda s, i: model.League(s, pd.concat([base, tw]), pd.concat([cur, tw]), today=model.date(2026, 10, 26),
                                   sched=sl.sched, inj=i)
    isnap = {**snap, "teams": {**snap["teams"], "Me": [{**x, "slot": "IL", "status": "O"} if x["name"] == "Twin C" else x for x in snap["teams"]["Me"]],
                               "Them": snap["teams"]["Them"] + [{"name": "Twin G", "nba": "AAA", "slot": "IL", "status": "O"}]}}
    iinj = {"Twin C": {"status": "O", "note": "Ankle.", "return": "2026-10-30"},
            "Twin G": {"status": "O", "note": "Twin is listed as probable for Wednesday's game.", "return": "2026-10-28",
                       "date": "2026-10-26T20:00Z"}}
    r_late, model.RETURN_LATE = model.RETURN_LATE, {**model.RETURN_LATE, "O": (0.62, 0.62)}  # fixed, so a refit leaves these examples be
    ml, pts = mk(isnap, iinj), model.RAW.index("PTS")
    (keys, until), c = ml._week_roster("Me"), ml._il_cut()[1]
    assert "twin c" in keys and c != ["twin c"] and until == {c[0]: "2026-10-31"}
    assert ml._back_day("twin c") == "2026-11-01" and ml._back_day("twin g") == "2026-10-28"
    assert [ml._plays("twin c", d) for d in ("2026-10-30", "2026-11-01")] == [
        ml._rw["twin c"] * (1 - model.still_out(model.RETURN_LATE["O"], j)) for j in (1, 2)] and ml._plays("twin g", "2026-10-28") == 0.92
    # B15: ESPN's Day-To-Day is back sooner than its Out (his own rate, and his spot from his 1st game); a rest day's
    # date isn't a guess at all, also on the day he's due back (the REST tag is gone by then: it read as Out's 38%)
    dd = mk(isnap, {**iinj, "Twin C": {**iinj["Twin C"], "status": "DTD"}})
    assert dd._plays("twin c", "2026-10-30") == dd._rw["twin c"] * (1 - model.RETURN_LATE["DTD"][0]) > ml._plays("twin c", "2026-10-30")
    assert dd._back_day("twin c") == "2026-10-30"
    rs = mk(isnap, {**iinj, "Twin C": {"status": "DTD", "note": "Twin (rest) won't play Sunday.", "return": "2026-10-26"}})
    assert rs.meta["twin c"]["status"] == "" and rs._late("twin c") is None and rs._plays("twin c", "2026-10-26") == rs._rw["twin c"]
    day = ml._days(keys, ml.week_end, until=until)
    assert [d for d, ks in day.items() if "twin c" in ks] == ["2026-10-30", "2026-11-01"]
    assert max(d for d, ks in day.items() if c[0] in ks) == "2026-10-30"
    (them, tu), act = ml._week_roster("Them"), ml._playing(ml.rosters["Them"])
    weak = min(act, key=lambda k: ml._ev[ml._ix[k]])
    assert ml._hv[ml._ix["twin g"]] > ml._ev[ml._ix[weak]] and "twin g" in them and tu == {weak: "2026-10-27"}
    _, left, odds = ml._matchup("Them")
    assert np.allclose(left["Me"], ml.week_vec(keys, until=until)) and np.allclose(left["Them"], ml.week_vec(them, until=tu))
    assert left["Them"][pts] > ml.week_vec(act)[pts]  # Twin G, probable (92%), for their weakest from Wednesday
    w = ml.this_week("Them")
    assert w["back"] == {"you": {"in": [{"name": "Twin C", "day": "2026-10-30"}], "cut": [{"name": ml.names(c)[0], "last": "2026-10-31"}], "stream": []},
                         "them": {"in": [{"name": "Twin G", "day": "2026-10-28"}], "cut": [{"name": ml.names([weak])[0], "last": "2026-10-27"}], "stream": []}}
    assert all(("Twin C" in d["start"] + d["sit"]) == (d["date"] >= "2026-10-30") for d in ml.start_sit("Them")["days"])
    # a stream that drops the player cut for him is cut in his place: it keeps his last day (_handoff)
    *_, un = ml._timed(keys, "twin e", [c[0]], odds, float(ml._score(odds(left["Me"]))), None, until, until)
    assert un["twin e"] == "2026-10-31" and un[c[0]] <= "2026-10-31"
    assert model.League._handoff({"x": "2026-10-29"}, {"x": "2026-10-29"}, ["x"], "a", "2026-10-28") == {"x": "2026-10-27", "a": "2026-10-29"}
    op = mk({**isnap, "teams": {**isnap["teams"], "Them": isnap["teams"]["Them"][1:]}}, iinj)
    assert op._room("Them") == 1 and op._week_roster("Them") == (op._playing(op.rosters["Them"]) + ["twin g"], {})
    late = mk(isnap, {**iinj, "Twin C": {**iinj["Twin C"], "return": "2026-11-03"}})
    assert late._week_roster("Me") == (late._playing(late.rosters["Me"]), {})
    sun = mk(isnap, {**iinj, "Twin C": {**iinj["Twin C"], "return": "2026-11-01"}})  # one game: nobody cut this week
    assert sun._back_day("twin c") is None and sun._week_roster("Me") == (sun._playing(sun.rosters["Me"]) + ["twin c"], {})
    # B17 (Martin, Nov 16: "i can leave brandon ingram in the IR slot even when hes back"): with an opponent to score
    # against, activating one of yours back from an IL slot is a choice: each of his game days from _back_day() on (he
    # plays from that day, no game before it; the cut plays until the day before) or parked through the week, the best
    # on _wscore. Here Twin C comes in Sunday (his 2nd game) for the plan's cut, and the numbers are the roster built by
    # hand; another team's week is M21's, as before. With no opponent (ml) nothing is weighed
    bsn = {**isnap, "matchup": {"opponent": "Them", "week_end": "2026-11-01"}}
    bm, b_act = mk(bsn, iinj), ml._playing(ml.rosters["Me"])
    b_w, b_odds = bm._week_mine(), bm._their_week("Them")[2]
    b_win = lambda g, *a: round(100 * float(model.match_prob(g._their_week("Them")[2](g.week_vec(*a)), g.cats, model.WEEK_LOAD)), 1)
    (b_h,), b_on = b_w["held"], b_act + ["twin c"]
    assert (b_h["player"], b_h["day"], b_h["cut"], b_h["parked"], b_h["back"]) == ("twin c", "2026-11-01", c[0], False, "2026-10-30")
    assert b_w["start"] == {"twin c": "2026-11-01"} and b_w["until"] == {c[0]: "2026-10-31"} and b_w["by"] is None
    assert bm._week_side("Me") == (b_on, b_w["start"], b_w["until"]) and bm._week_roster("Me") == (b_on, b_w["until"])
    assert b_h["win"] == [b_win(bm, b_on, b_w["start"], b_w["until"]), b_win(bm, b_act)] and bm.this_week()["win"] == b_h["win"][0]
    assert bm._wscore(b_odds(bm.week_vec(b_on, b_w["start"], b_w["until"]))) >= bm._wscore(b_odds(bm.week_vec(b_act)))
    assert [d for d, ks in bm._days(b_on, bm.week_end, b_w["start"], b_w["until"]).items() if "twin c" in ks] == ["2026-11-01"]
    assert all(("Twin C" in d["start"] + d["sit"]) == (d["date"] == "2026-11-01") for d in bm.start_sit()["days"])
    assert bm.this_week()["back"]["you"]["in"] == [{"name": "Twin C", "day": "2026-11-01"}]
    assert bm._week_roster("Them") == ml._week_roster("Them") and np.allclose(bm.week_vec(*bm._week_side("Them")), ml.week_vec(*ml._week_side("Them")))
    assert ml._week_mine()["held"] == [] and ml.roster_check()["notes"] == [] and "activate him Sunday" in bm.roster_check()["notes"][0]["text"]
    # AI GM note, Nov 18: Try a move's own drop is never the player already cut for him (dropping that one changes
    # nothing this week, and the add got the cut's last day: P.J. Washington read 0 games, net 0.0)
    assert all(x["name"] != bm.names(c)[0] for x in bm.add_drop("Twin E", opp="Them")["drop"])
    # AI GM note, Nov 19: a what-if date is yours, not ESPN's guess: he's back for his first game from it (B11's slip is
    # ESPN's), so his game is weighed (Ingram "out until Nov 21", his one game Saturday, read parked with nothing weighed)
    wi = model.League(bsn, pd.concat([base, tw]), pd.concat([cur, tw]), today=model.date(2026, 10, 26), sched=sl.sched,
                      inj=iinj, what={"Twin C": {"health": "out", "until": "2026-10-30"}})
    assert wi._late("twin c") is None and wi._back_day("twin c") == "2026-10-30" and wi._week_mine()["held"]
    # ... and he stays parked when the cut's games are worth more (his line this week zeroed): nobody's cut, This week
    # is the active roster alone and says so, the alert's note says to leave him, and the plan's adds stop the day
    # before his tag is expected to drop (_back_day): Yahoo blocks adds while a healthy player sits in an IL slot
    pk = mk(bsn, iinj)
    pk.p_week.loc["twin c", model.RAW] = 0.0
    pk.__dict__.pop("_pw", None)
    b_w, b_tw = pk._week_mine(), pk.this_week()
    (b_h,) = b_w["held"]
    assert b_h["parked"] and b_w["keys"] == b_act and not b_w["start"] and not b_w["until"] and b_w["by"] == {"day": "2026-10-31", "player": "twin c"}
    assert b_tw["win"] == b_h["win"][0] == b_win(pk, b_act) and b_h["win"][1] == b_win(pk, b_on, {"twin c": "2026-11-01"}, {c[0]: "2026-10-31"})
    assert b_tw["held"] == [{"name": "Twin C", "parked": True, "day": "2026-11-01", "for": pk.names(c)[0], "back": "2026-10-30",
                           "win": b_h["win"], "games": [1, 1], "plays": b_h["plays"]}] and b_tw["add_by"] == {"day": "2026-10-31", "player": "Twin C"}
    assert b_tw["back"]["you"] == {"in": [], "cut": [], "stream": []} and pk._week_side("Me") == (b_act, {}, {})
    # Q35: only a claim clearing in the block goes on a day in it (Yahoo checks it when it's put in), carrying the last
    # day it can go in; every other add stays before the block
    b_late = [m for x in [*b_tw["paths"], b_tw["plan"] or {"moves": []}] for m in x["moves"] if m["day"] > "2026-10-31"]
    assert all(pk._clears(pk.find(m["add"])).get(pk.find(m["add"])) == m["day"] for m in b_late)
    assert all(m["claim"] == "2026-11-01" and m["submit_by"] == "2026-10-31" for m in (b_tw["plan"] or {"moves": []})["moves"] if m in b_late)
    assert not any("Twin C" in d["start"] + d["sit"] for d in pk.start_sit()["days"]) and "Twin C" in [x["name"] for x in pk.planner()["il"]]
    b_note, b_po, b_s0 = pk.roster_check()["notes"][0], pk._their_week("Them")[2], float(pk._wscore(pk._their_week("Them")[2](pk.week_vec(b_act))))
    assert b_note["kind"] == "back" and "Leave him in his IL slot" in b_note["text"] and "adds by Saturday" in b_note["fix"]
    assert pk._timed(b_act, "twin e", [c[0]], b_po, b_s0, block=set(model.span("2026-10-26", "2026-11-01")))[0] == float("-inf")  # no day left to add on
    assert pk._timed(b_act, "twin e", [c[0]], b_po, b_s0, block=set(model.span("2026-10-29", "2026-11-01")))[1] <= "2026-10-28" < "2026-10-31"
    assert b_w["block"] == {"2026-11-01"} and b_tw["blocked"] == [{"player": "Twin C", "from": "2026-11-01", "to": "2026-11-01", "parked": True}]
    # A9d #10: never today. He's still O on the snapshot (else he's stuck, Q30), so an add made now goes through: due
    # back today and left parked, he blocks adds from tomorrow (here past the week's end), and the last add day is today
    pt = model.League(bsn, pd.concat([base, tw]), pd.concat([cur, tw]), today=model.date(2026, 11, 1), sched=sl.sched, inj=iinj)
    pt.p_week.loc["twin c", model.RAW] = 0.0
    pt.__dict__.pop("_pw", None)
    pt_w = pt._week_mine()
    assert pt_w["held"][0]["parked"] and pt_w["block"] == frozenset() and pt_w["by"] == {"day": "2026-11-01", "player": "twin c"}
    assert pt._back_day("twin c") == "2026-11-01" and pt._tag_off("twin c") == "2026-11-02" and pk._tag_off("twin c") == "2026-11-01"
    # B20 (Yahoo SLN6863): healthy in his IL slot he blocks every add until he's moved, also while he waits to be
    # counted in on a later day. Twin C is back Friday (a what-if date) but counted in Sunday (5% to play Friday), so
    # Friday and Saturday take no add: no plan or path uses them, an add whose game is then goes in Thursday
    # (_can_add), and the deep search's bases (_bases) can activate him sooner: Friday leaves no block at all
    gw = model.League(bsn, pd.concat([base, tw]), pd.concat([cur, tw]), today=model.date(2026, 10, 26), sched=sl.sched,
                      inj=iinj, what={"Twin C": {"health": "out", "until": "2026-10-30"}})
    gw.gameday["twin c"], gw.DEEP = ("2026-10-30", 0.05), 60
    g_mw, g_w = gw._week_mine(), gw.this_week()
    assert g_mw["held"][0]["day"] == "2026-11-01" and g_mw["block"] == {"2026-10-30", "2026-10-31"}
    assert g_w["blocked"] == [{"player": "Twin C", "from": "2026-10-30", "to": "2026-10-31", "parked": False}] and g_w["add_by"] is None
    assert all(m["day"] not in g_mw["block"] for x in [*g_w["paths"], g_w["plan"]] for m in x["moves"])
    assert model.League._can_add(["2026-10-28", "2026-10-30", "2026-11-01"], "2026-10-26", g_mw["block"]) == ["2026-10-28", "2026-10-29", "2026-11-01"]
    assert model.League._can_add(["2026-10-30"], "2026-10-30", g_mw["block"]) == []  # nothing open from his claim on
    g_b = {(b[4] or {}).get("day", "parked" if b[4] else None): b for b in gw._bases()}
    assert set(g_b) == {None, "parked", "2026-10-30", "2026-10-31"} and g_b[None][:4] == (*gw._week_side("Me"), g_mw["block"])
    assert g_b["2026-10-30"][3] == frozenset() and g_b["2026-10-31"][3] == {"2026-10-30"} and g_b["parked"][3] == set(model.span("2026-10-30", "2026-11-01"))
    assert g_b["2026-10-30"][1]["twin c"] == "2026-10-30" and g_b["2026-10-30"][2][c[0]] == "2026-10-29" and "twin c" not in g_b["parked"][0]
    g_dw = gw.this_week(deep=True)  # each deep path keeps out of its own base's block; some activate him sooner to add Saturday
    for x_ in g_dw["paths"]:  # Dec 21: a combo picked from the deep search is replayed from its key, without the search again
        q_ = next(y for y in gw.this_week(choose=x_["key"])["paths"] if y.get("pick"))
        assert (q_["key"], q_["win"], q_["moves"], q_.get("activate")) == (x_["key"], x_["win"], x_["moves"], x_.get("activate"))
    for x in g_dw["paths"]:
        a = x.get("activate")
        assert all(m["day"] not in g_b[(a or {}).get("day", "parked" if a else None)][3] for m in x["moves"])
        assert x["key"].endswith("" if not a else "park Twin C" if a.get("parked") else f"activate {a['day']} Twin C>{a['for']}")
    assert any(x.get("activate") for x in g_dw["paths"]) and g_dw["deep"] >= 0
    g_a = next(x["activate"] for x in g_dw["paths"] if x.get("activate"))  # Start / sit builds on the plan's base
    assert gw._plan_side({"activate": g_a}) == tuple(g_b[g_a.get("day", "parked")][:3])
    r_pin, model.RETURN_LATE = model.RETURN_LATE, r_late
    # Jan 2: a note that he'll be re-evaluated isn't a date he's back: later than Out's, never for a day-to-day player
    rv, ro = mk(isnap, {**iinj, "Twin C": {**iinj["Twin C"], "note": "Twin (ankle) will be re-evaluated in two weeks."}}), mk(isnap, iinj)
    assert rv._late("twin c") == r_late["re-evaluated"] and rv._plays("twin c", "2026-11-01") < ro._plays("twin c", "2026-11-01")
    assert all(model.still_out(q, j) > model.still_out(q, j + 1) > 0 for q in r_late.values() for j in range(1, 9))
    model.RETURN_LATE = r_pin
    # Q35 (Martin, Nov 24): Yahoo checks a claim when it's put in, not when it clears, so a claim clearing Friday (in the
    # block) goes through when it's in by Thursday: _timed, the deep search and Try a move take that day, and the plan
    # says when to put it in. Any other add on a blocked day still gives way to the last open day before it
    q_sn = {**bsn, "free_agents": [{**x, "waiver": "Oct 30"} if x["name"] == "Player 120" else x for x in bsn["free_agents"]]}
    qw = model.League(q_sn, pd.concat([base, tw]), pd.concat([cur, tw]), today=model.date(2026, 10, 26), sched=sl.sched,
                      inj=iinj, what={"Twin C": {"health": "out", "until": "2026-10-30"}})
    qw.gameday["twin c"], qw.DEEP = ("2026-10-30", 0.05), 60
    q_bl, q_a = qw._week_mine()["block"], "player 120"
    assert q_bl == {"2026-10-30", "2026-10-31"} and qw._clears(q_a) == {q_a: "2026-10-30"}
    assert qw._submit_by("2026-10-30", q_bl) == qw._submit_by("2026-10-31", q_bl) == "2026-10-29"
    assert qw._submit_by("2026-10-30", q_bl, "2026-10-30") is None and qw._claim_block(q_a, q_bl, "2026-10-30") == q_bl
    assert qw._claim_block(q_a, q_bl) == {"2026-10-31"} and qw._claim_block("twin e", q_bl) == q_bl
    q_all = frozenset(model.span("2026-10-26", "2026-10-29"))  # no day to put the claim in: the day it clears is shut too
    assert qw._claim_block(q_a, q_all) == q_all | {"2026-10-30"} and qw._submit_by("2026-10-30", q_all) is None
    assert qw._claim_note(q_a, q_bl) == {"claim": "2026-10-30", "submit_by": "2026-10-29"} and qw._claim_note("twin e", q_bl) == {}
    # A9d #10: any add on waivers is a claim (a team ahead in the waiver order can take him first), block or not
    assert qw._claim_note(q_a, frozenset()) == {"claim": "2026-10-30"}
    q_po = qw._their_week("Them")[2]
    q_k, q_s, q_u = qw._week_side("Me")
    q_g = qw._timed(q_k, q_a, ["player 150"], q_po, float(qw._wscore(q_po(qw.week_vec(q_k, q_s, q_u)))), q_s, q_u, q_u, q_bl)
    assert q_g[0] > float("-inf") and "2026-10-30" in qw.game_days(q_a, qw.week_end)
    q_d = qw.game_days(q_a, qw.week_end, "2026-10-30")  # his games from his claim: Friday is open to the claim alone
    assert model.League._can_add(q_d, "2026-10-30", qw._claim_block(q_a, q_bl)) == ["2026-10-30", "2026-11-01"]
    assert model.League._can_add(q_d, "2026-10-30", q_bl) == ["2026-11-01"]
    assert qw._timed(q_k, "twin e", ["player 150"], q_po, 0.0, q_s, q_u, q_u, q_bl)[1] not in q_bl
    assert qw.add_drop("Player 120", qw.names(c)[0], opp="Them", day="2026-10-30")["week"]["day"] == "2026-10-30"
    # Q35 + Dec 13: a pending claim (yahoo.py's `claims`) leaves the roster as Yahoo has it; This week alone (_claimed's
    # copy) plays Player 120 from the day it clears and Player 150 until the day before, the same week as that move timed
    # by hand; one that can't go through is left out
    c_sn = {**snap, "matchup": {"opponent": "Them", "week_end": "2026-11-01"}, "settings": {**snap["settings"], "max_adds": 4},
            "free_agents": [{**x, "waiver": "Oct 30"} if x["name"] == "Player 120" else x for x in snap["free_agents"]]}
    c_ap = {**c_sn, "claims": [{"add": "Player 120", "drop": "Player 150", "clears": "2026-10-30"},
                               {"add": "Twin E", "drop": "Nobody Here", "clears": "2026-10-30"}]}
    c0, c1 = mk(c_sn, {}), mk(c_ap, {})
    assert c1._claims == {"player 120": ("player 150", "2026-10-30")} and c0._claimed is c0
    assert "player 150" in c1.rosters["Me"] and "player 120" in c1.fa and c1.rosters == c0.rosters  # nothing moves yet
    cc = c1._claimed
    assert "player 120" in cc.rosters["Me"] and "player 150" in cc.fa and "player 150" in cc._dropped() and cc._claimed is cc
    # Nov 25: one Out with no drop goes into a free IL slot on the copy, not the bench as an extra active player (Morant)
    c_il = lambda s: "player 120" in mk({**s, "claims": [{"add": "Player 120", "drop": None, "clears": "2026-10-30"}]}, {})._claimed.il["Me"]
    c_o = {**c_sn, "settings": {**c_sn["settings"], "il": 1}, "free_agents": [{**x, "status": "O"} if x["name"] == "Player 120" else x for x in c_sn["free_agents"]]}
    assert (c_il(c_o), c_il(c_sn)) == (True, False)
    assert c1.adds()["used"] == c0.adds()["used"] + 1 and (c0.adds()["claims"], c1.adds()["claims"]) == (0, 1)
    c_w, (k0, s0, u0) = cc._week_mine(), c0._week_side("Me")
    assert c_w["start"]["player 120"] == "2026-10-30" and c_w["until"]["player 150"] == "2026-10-29" and "player 150" in c_w["keys"]
    assert np.allclose(cc.week_vec(*cc._week_side("Me")), c0.week_vec(k0 + ["player 120"], {**s0, "player 120": "2026-10-30"},
                                                                       {**u0, "player 150": "2026-10-29"}))
    assert np.allclose(c1.week_vec(*c1._week_side("Me")), c0.week_vec(k0, s0, u0))  # on self the claim isn't in yet
    c_tw = c1.this_week()
    assert all(x["name"] != "Player 150" for x in c_tw["streams"]) and c_tw["adds"]["left"] == c0.this_week()["adds"]["left"] - 1
    # Jan 2 (the fuzz): a claim clearing after this week still needs its drop, so no stream takes him; and the one
    # claimed, out, isn't yours to park before it clears
    c_z = mk({**c_sn, "claims": [{"add": "Player 120", "drop": "Player 150", "clears": "2026-11-02"}]}, {})
    assert c_z._going() == {"player 150"} and "Player 150" not in {*c_z.this_week()["drops"], *(m["drop"] for m in (c_z.this_week()["plan"] or {"moves": ()})["moves"])}
    c_y = mk({**c_o, "claims": [{"add": "Player 120", "drop": "Player 150", "clears": "2026-10-30"}]}, {})._claimed
    assert "player 120" in c_y.rosters["Me"] and "player 120" not in c_y._parkable()
    # Q38: the claim holding your last add gives no streams; ignoring it (withdrawn today) frees the add from now, Player
    # 120 back on waivers and Player 150 kept; with no claim there's nothing to ignore
    c_cap = mk({**c_ap, "settings": {**c_ap["settings"], "max_adds": c1.adds()["used"]}}, {})
    c_tf, c_nc = c_cap.this_week(), c_cap._no_claims()
    assert c_cap.adds()["left"] == 0 and not c_tf["streams"] and c_nc.adds()["left"] == 1 and not c_nc._claims
    assert "player 120" in c_nc.fa and "player 120" not in c_nc.rosters["Me"] and "player 150" in c_nc.rosters["Me"] and "player 150" not in c_nc.fa
    c_ig = c_cap.this_week(claims=False)
    assert c_ig["claims_ignored"] == [{"add": "Player 120", "clears": "2026-10-30"}] and c_ig["adds"]["left"] == 1
    assert c_ig["streams"] == c_nc.this_week()["streams"] and c0._no_claims() is None and "claims_ignored" not in c0.this_week(claims=False)
    # B21: a drop costs the season his worth over the best healthy free agent, every matchup week left (none without a
    # schedule); streams, the quick plan, the deep search and late news pick net of it, and the pool is who costs least.
    # pool = your own pick of who may go: all of them, charged nothing, everyone else kept
    s_sn = {**c_sn, "schedule": [{"week": i, "start": model.shift("2026-11-02", 7 * i), "end": model.shift("2026-11-08", 7 * i)}
                                 for i in range(10)]}
    s0l = mk(c_sn, {})
    s_ev = s0l.effective()  # only free agents below every one of yours, so each costs something to drop
    s_sn["free_agents"] = [x for x in c_sn["free_agents"] if float(s_ev.get(s0l.find(x["name"], strict=False), 0)) <
                           min(float(s_ev[k]) for k in s0l._playing(s0l.rosters["Me"]))]
    s1l = mk(s_sn, {})
    assert s_sn["free_agents"]
    s_act = s1l._playing(s1l.rosters["Me"])
    s_pen = s1l._surplus(s_act)
    assert s0l._surplus(s_act) == {k: 0.0 for k in s_act} and all(v >= 0 for v in s_pen.values())
    s_top = max(s_act, key=lambda k: float(s1l.effective().get(k, -99)))
    assert s_pen[s_top] > 0 and s_pen[s_top] == max(s_pen.values())  # the best player costs most
    s_w = s1l.this_week()
    assert set(s_w["drop_cost"]) == set(s_w["drops"]) and sorted(s_w["drop_cost"].values()) == sorted(round(s_pen[s1l.find(n)], 1) for n in s_w["drops"])
    assert all(s_pen[s1l.find(n)] <= min(v for k, v in s_pen.items() if s1l.p.at[k, "PLAYER_NAME"] not in s_w["drops"] and k in s1l._contrib("Me", s_act)) + 0.05
               for n in s_w["drops"])
    # one drop the plan makes (good free agents, nothing charged) made to cost more than any stream gains: no stream,
    # quick or deep plan drops him then
    s_base = mk(c_sn, {}).this_week()
    d_n = s_base["plan"]["moves"][0]["drop"]
    assert s_base["streams"] and any(st["drop"] == d_n for st in s_base["streams"])
    big = model.League._surplus
    model.League._surplus = lambda self, keys, punt=(): {k: (99.0 if self.p.at[k, "PLAYER_NAME"] == d_n else 0.0) for k in keys}
    try:
        s2l = mk(c_sn, {})
        for x in (s2l.this_week(), s2l.this_week(deep=True)):
            assert x["drop_cost"].get(d_n, 99.0) == 99.0 and x["streams"]
            assert all(st["drop"] != d_n for st in x["streams"])
            assert all(m["drop"] != d_n for m in (x["plan"] or {"moves": []})["moves"])
    finally:
        model.League._surplus = big
    s_p = s1l.this_week(pool=[s_w["drops"][0], s1l.p.at[s_top, "PLAYER_NAME"]])
    assert s_p["picked"] and set(s_p["drops"]) == {s_w["drops"][0], s1l.p.at[s_top, "PLAYER_NAME"]} and set(s_p["drop_cost"].values()) == {0.0}
    assert set(s_p["keep"]) == {s1l.p.at[k, "PLAYER_NAME"] for k in s_act} - set(s_p["drops"])
    s_n = s1l.this_week(pool=[])  # nobody may go: no swap at all
    assert s_n["picked"] and s_n["drops"] == [] and all(st["drop"] is None for st in s_n["streams"])
    q_dw = qw.this_week(deep=True)
    for x in [*q_dw["paths"], q_dw["plan"] or {"moves": []}]:
        a = x.get("activate")
        bl = g_b[(a or {}).get("day", "parked" if a else None)][3]
        assert all(m["day"] not in bl or (m["add"], m["day"]) == ("Player 120", "2026-10-30") for m in x["moves"])
    # each plan move's Gives chains: its odds before are the last one's after, and the last one's after are the plan's
    for g_pl in (g_w["plan"], g_dw["plan"]):  # the quick plan's and the deep one's
        g_ms = g_pl["moves"]
        assert all(g_ms[i]["cats"][q][0] == g_ms[i - 1]["cats"][q][1] for i in range(1, len(g_ms)) for q in gw.cats)
        assert all(g_ms[-1]["cats"][q][1] == g_pl["cats"][q][1] for q in gw.cats) and abs(sum(m["gain"] for m in g_ms) - g_pl["gain"]) < 0.15
    # _plan_side (Start / sit, the Gives column): a claim plays from the day it clears, its drop until then, whatever day
    # the move says; and a stream in the spot cut for a player back hands that cut on down the chain (Nov 23: one with
    # no `end`, the held late-news add, played past it: 14 active on Sunday)
    wsn = {**bsn, "free_agents": [{**x, "waiver": "Oct 29"} if x["name"] == "Player 120" else x for x in bsn["free_agents"]]}
    w_k, w_s, w_u = mk(wsn, iinj)._plan_side({"moves": [{"day": "2026-10-27", "add": "Player 120", "drop": "Player 150"}]})
    assert w_s["player 120"] == "2026-10-29" and w_u["player 150"] == "2026-10-28"
    _, ch_s, ch_u = bm._plan_side({"moves": [{"day": "2026-10-27", "add": "Twin E", "drop": bm.names(c)[0]},
                                             {"day": "2026-10-29", "add": "Player 120", "drop": "Twin E"}]})
    assert ch_u[c[0]] == "2026-10-26" and ch_u["twin e"] == "2026-10-28" and ch_u["player 120"] == "2026-10-31" == bm._week_mine()["until"][c[0]]
    # _reserve: the late-news add parked in for a player ruled out (no drop, a free IL slot) holds his spot only as long
    # as he would have (one leaving later in the plan hands it on), and he's out from the news day whatever the add's
    r_k, r_calls = sl._playing(sl.rosters["Me"]), []
    r_lg = sl._copy({}, sl.fa)
    r_lg.il_n, r_out = 1, r_k[0]
    r_lg.week_vec = lambda keys, start=None, until=None, by=None: (r_calls.append((list(keys), dict(start or {}), dict(until or {}))),
                                                                    model.League.week_vec(r_lg, keys, start, until, by))[1]
    r_odds = r_lg._their_week("Them")[2]
    assert r_lg._reserve(r_k, ["player 120"], [], r_odds, {}, {r_out: "2026-10-29"}, {}) >= 0
    r_add = [(s, u) for k, s, u in r_calls if "player 120" in k and u[r_out] < "2026-10-29"]  # news on him
    assert r_add and all(u["player 120"] == "2026-10-29" and u[r_out] < s["player 120"] for s, u in r_add)
    # a player you drop goes to waivers: This week never offers him back (Nov 23: Larsson, dropped in a planned move)
    d_snap, d_notes, _ = model.moved(bsn, [{"id": "x", "me": "Me", "drop": ["Player 150"], "plan": True, "at": "2026-10-26T09:00:00"}])
    dl = mk(d_snap, iinj)
    dl.moves = d_notes
    assert "player 150" in dl.fa and dl._dropped() == {"player 150"}
    d_w = dl.this_week()
    assert all(x["name"] != "Player 150" for x in d_w["streams"]) and all(m["add"] != "Player 150" for x in d_w["paths"] for m in x["moves"])
    assert all(f["a"] != "player 150" for f in dl._fills(dl._their_week("Them")[2]))
    # B18 (Martin, Nov 17: "walker kessler js got injured short term ... i needa pick up smo short term"): with an
    # open active spot (bm's 15 active cut to 12) the streams list adds into it with no drop and the plan opens with the
    # best one, each scored on the league after it. There the spot isn't Twin C's any more, so he's B17's choice (in
    # for a cut, or parked) and the add and he never share it. Try a move is the same number; the alert names him
    osn = {**bsn, "teams": {**bsn["teams"], "Me": [x for x in bsn["teams"]["Me"] if x["name"] not in ("Player 150", "Player 154", "Player 158")]}}
    om = mk(osn, iinj)
    ow, o_f = om.this_week(), om._fills(om._their_week("Them")[2])
    o_top, o_lc = om.names([o_f[0]["a"]])[0], o_f[0]["lc"]
    assert om._room("Me") == 1 and o_lc._room("Me") == 0 and bm._fills(b_odds) == []  # no open spot: nothing to fill
    assert om._week_mine()["held"] == [] and [h["player"] for h in o_lc._week_mine()["held"]] == ["twin c"]
    assert [x["back"] for x in o_f[0]["then"]] == ["Twin C"] and o_f[0]["gain"] >= o_f[-1]["gain"]
    o_st = [s for s in ow["streams"] if s["drop"] is None]
    assert ow["streams"][0]["name"] == o_top and o_st[0]["then"] == o_f[0]["then"] and o_st[0]["kept"] == 0
    for s in o_st:
        r = om.add_drop(s["name"])["week"]
        assert (r["net"], r["day"]) == (s["gain"], s["day"]) and r["win"][0] == ow["win"]
    o_mv = next(m for m in ow["plan"]["moves"] if m["order"] == 0)
    assert (o_mv["add"], o_mv["drop"], o_mv["day"], o_mv["gain"]) == (o_top, None, o_f[0]["day"], round(o_f[0]["gain"], 1))
    assert ow["paths"][0]["moves"] == [] and ow["paths"][1]["moves"] == [{"day": o_f[0]["day"], "add": o_top, "drop": None}]
    assert ow["paths"][1]["win"] == o_f[0]["win"] == om.add_drop(o_top)["week"]["win"][1] and ow["plan"]["gain"] >= o_mv["gain"]
    assert all(p["moves"][0] == ow["paths"][1]["moves"][0] and p["adds"] == len(p["moves"]) for p in ow["paths"][1:])
    assert sum(1 for p in ow["paths"] if p.get("pick")) == 1
    # Dec 28 (Martin: "why does it only let me check between 0 adn 1 adds??"): an open-spot week's paths can be picked too,
    # by key (a deep one replayed) or by number of adds, and the pick is the plan
    for x_ in [*ow["paths"], *om.this_week(deep=True)["paths"]]:
        o_c = om.this_week(choose=x_["key"])
        o_p = next(p for p in o_c["paths"] if p.get("pick"))
        assert o_c["chosen"] and (o_p["key"], o_p["win"], o_p["moves"]) == (x_["key"], x_["win"], x_["moves"])
        assert [m["add"] for m in (o_c["plan"] or {"moves": []})["moves"]] == [m["add"] for m in x_["moves"]]
    for n_ in {p["adds"] for p in ow["paths"]}:
        o_c = om.this_week(adds=n_)
        assert o_c["chosen"] and next(p["adds"] for p in o_c["paths"] if p.get("pick")) == n_
    o_q = om._copy({}, om.fa)
    o_q.quit = lambda: True  # the app's way to stop a search nobody waits for any more
    try:
        o_q.this_week(deep=True)
        raise AssertionError("a search told to quit should stop")
    except InterruptedError:
        pass
    # ... and a player stuck in an IL slot takes the open spot first: no add without a drop
    o_s = mk({**osn, "teams": {**osn["teams"], "Me": [{**x, "status": "GTD", "il": False} if x["name"] == "Twin C" else x for x in osn["teams"]["Me"]]}}, {})
    o_sw = o_s.this_week()
    assert o_s._stuck() == ["twin c"] and o_s._room("Me") == 1 and o_s._fills(o_s._their_week("Them")[2]) == []
    assert all(m["drop"] for p in o_sw["paths"] for m in p["moves"]) and all(s["drop"] for s in o_sw["streams"])
    # ... and with no spot open, the one counted out for him is nobody a stream can drop (Hayes for Collins)
    o_s = mk({**bsn, "teams": {**bsn["teams"], "Me": [{**x, "status": "GTD", "il": False} if x["name"] == "Twin C" else x for x in bsn["teams"]["Me"]]}}, {})
    o_x, o_sw = o_s.names(o_s._drop_pick()[1]), o_s.this_week()
    assert o_sw["assumes"][0]["for"] in o_x and not set(o_x) & {*o_sw["drops"], *o_sw["roster"]} and len(o_sw["drops"]) == 3
    # Jan 1 (the guard: Kessler and Collins stuck, Edgecombe out in an active spot): two stuck and one out is one drop, and
    # the out one is counted in the slot they free, not active on top (14 for 13)
    o_on = [x["name"] for x in bsn["teams"]["Me"] if x["name"] != "Twin C"]
    o_best = bm.names([bm.value([bm.find(x) for x in o_on[:14]]).idxmax()])[0]  # one worth keeping
    o_two, o_out, o_cut = o_on[-1], o_best, o_on[14:-1]  # 13 active, one of them out, and two stuck
    o_me = [{**x, "status": "GTD", "il": False, "slot": "IL"} if x["name"] in ("Twin C", o_two) else {**x, "status": "O", "il": True}
            if x["name"] == o_out else x for x in bsn["teams"]["Me"] if x["name"] not in o_cut]
    o_me = [x for x in o_me if x["name"] in ("Twin C", o_two)] + [x for x in o_me if x["name"] not in ("Twin C", o_two)][:13]
    o_s = mk({**bsn, "teams": {**bsn["teams"], "Me": o_me}}, {o_out: {"status": "O", "note": "", "return": "2026-11-02"}})
    assert len(o_s._playing(o_s.rosters["Me"])) == o_s.roster_n
    assert len(o_s._stuck()) == 2 and o_s.names(o_s._parkable(2)) == [o_out] and len(o_s._drop_pick()[1]) == 1
    o_w = o_s._week_mine()
    assert o_s.find(o_out) not in o_w["keys"] and len(set(o_w["keys"]) - set(o_w["until"])) == o_s.roster_n
    assert o_s.this_week()["parks"] == [o_out]
    # Jan 2 (the fuzz): one stuck and one out is no drop at all, the out one takes the slot (drops() still said "Drop
    # Barlow"); and an open spot with someone stuck is his, not a free add's
    o_1 = [x for x in o_me if x["name"] != o_two]
    o_n = mk({**bsn, "teams": {**bsn["teams"], "Me": o_1}}, {o_out: {"status": "O", "note": "", "return": "2026-11-02"}})
    assert o_n._stuck() == ["twin c"] and o_n.drops()["need"] == 0 and o_n._drop_pick() is None
    o_v = mk({**bsn, "teams": {**bsn["teams"], "Me": [x for x in o_1 if x["name"] != o_out]}}, {})
    assert len(o_v._playing(o_v.rosters["Me"])) == o_v.roster_n - 1 and None not in o_v._drops(o_v.rosters["Me"], team="Me")
    # Jan 2: one of the two stuck best activated today, the other in two days: it said to wait for the later day
    o_days = lambda *ds: {**o_w, "swaps": dict(zip(o_s._stuck(), ds))}
    for o_ds, o_on_ in ((("2026-10-26", "2026-10-28"), None), (("2026-10-29", "2026-10-28"), "2026-10-28")):
        o_s._week_mine = lambda punt=(), w=o_days(*o_ds): w
        assert {p.get("day") for p in o_s.roster_check()["problems"] if p["kind"] in ("il", "drop")} == {o_on_}
    del o_s._week_mine
    # Dec 14 (AI GM note): Start / sit's roster for the fill is the fill's own (Twin C as it has him), not today's
    # with Twin C back on top of the add (14 active for 13)
    o_ps, o_fs = om._plan_side({"moves": [{"day": o_f[0]["day"], "add": o_top, "drop": None}]}), o_f[0]["side"]
    assert sorted(o_ps[0]) == sorted(o_fs[0]) and o_ps[1:] == o_fs[1:]
    assert f"Add {o_top}" in next(x for x in om.roster_check()["problems"] if x["kind"] == "open")["fix"]
    # B19 (the AI GM's note, Nov 17: week --keep "Robert Williams III" still said to cut him for Kessler): the
    # never-drop list also rules who's cut for a player back from an IL slot. On the league after the fill, Twin C
    # comes in for o_cut; with o_cut kept he's nobody's cut any more (another goes, or Twin C stays parked)
    (o_then,) = o_f[0]["then"]
    o_cut = o_then.get("cut")
    if o_cut:
        o_k = om.this_week(keep=[o_cut])
        assert o_k["keep"] == [o_cut] and all(t.get("cut") != o_cut for s in o_k["streams"] for t in s.get("then", ()))
        assert all(t.get("cut") != o_cut for m in o_k["plan"]["moves"] for t in m.get("then", ())) and om.kept == frozenset()
    kc = bm._copy({}, bm.fa)
    kc.kept = frozenset(c[:1])
    assert bm._il_cut()[1] == c[:1] and c[0] not in kc._il_cut()[1] and len(kc._il_cut()[1]) == 1 and kc._il_cut()[2] <= 1e-9
    # Nov 20 (Martin: Boozer ruled out after the snapshot, "it still assumes i have him used rn"): one of yours out in
    # an active spot with an IL slot free is counted moved there, so This week is the snapshot with him parked to the
    # key (streams into his spot with no drop, the plan, the paths, the odds), `parks` says so, the roster check says
    # to move him and its open-spot fix is the parked one's, and Try a move adds with no drop. ESPN's news counts
    psn = {**bsn, "settings": {**bsn["settings"], "il": 2},
           "teams": {**bsn["teams"], "Me": [x for x in bsn["teams"]["Me"] if x["name"] not in ("Player 150", "Player 154")]}}
    pinj = {**iinj, "Twin A": {"status": "O", "note": "Ankle.", "return": "2026-11-03"}}
    pm = mk(psn, pinj)
    p_hand = mk({**psn, "teams": {**psn["teams"], "Me": [{**x, "slot": "IL", "status": "O"} if x["name"] == "Twin A" else x
                                                          for x in psn["teams"]["Me"]]}}, pinj)
    pw, hw = pm.this_week(), p_hand.this_week()
    assert pm._room("Me") == 0 and pm._parkable() == ["twin a"] and pm.parks == () and p_hand._parkable() == []
    assert pw["parks"] == ["Twin A"] and {k: v for k, v in pw.items() if k != "parks"} == hw
    p_top = next(s["name"] for s in pw["streams"] if s["drop"] is None)
    pc, hc = pm.roster_check()["problems"], p_hand.roster_check()["problems"]
    assert [p["kind"] for p in pc] == ["park", "open"] and "since your snapshot" in pc[0]["fix"] and pc[1:] == hc
    p_try = pm.add_drop(p_top)
    assert p_try["parks"] == ["Twin A"] and p_try["drop"] == [] and p_try["week"] == p_hand.add_drop(p_top)["week"]
    assert "parks" not in pm.add_drop(p_top, "Twin A")  # dropping him frees the spot on its own
    # Nov 25 (LaMelo hurt in tonight's game): one whose game today has tipped off is still parked, from tomorrow, so the
    # add into his spot waits for tomorrow (Yahoo locks him for the day)
    pl = mk(psn, pinj)
    pl.tipped = {pl.nba["twin a"]}
    pl_w = pl.this_week()
    assert pl._parkable() == ["twin a"] and pl_w["parks"] == ["Twin A"]
    assert all(s["day"] > pl.today for s in pl_w["streams"] if s["drop"] is None) and any(s["drop"] is None for s in pl_w["streams"])
    # a park picked, not made: Yahoo hasn't tagged him, so with nothing on ESPN he reads as healthy, stuck in his IL slot
    p_plan = model.moved(psn, [{"me": "Me", "park": ["Twin A"], "plan": True, "id": "p", "at": "2026-10-26T10:00:00"}])[0]
    assert mk(p_plan, iinj)._stuck() == ["twin a"]
    # never drop (Martin, Nov 16: "i dont rlly wanna drop john collins"): a kept player is no stream's or plan's drop,
    # the next cheapest takes his place among the three, and a name that isn't a player is an error (the AI GM's input)
    kw0 = bm.this_week()
    kw1 = bm.this_week(keep=kw0["drops"][:1])
    moved_out = lambda x: {m["drop"] for p in [*x["paths"], x["plan"] or {"moves": []}] for m in p["moves"]} | {s["drop"] for s in x["streams"]}
    assert kw0["keep"] == [] and kw1["keep"] == kw0["drops"][:1] and len(kw1["drops"]) == 3 and kw0["drops"][0] not in kw1["drops"]
    assert kw0["drops"][0] not in moved_out(kw1) and set(kw0["drops"][1:]) < set(kw1["drops"]) and kw1["win"] == kw0["win"]
    # taken (Martin, Nov 19: "what if the guy i want gets picked up"): a skipped free agent is in no stream or plan
    if kw0["streams"]:
        top = kw0["streams"][0]["name"]
        ks = bm.without([top]).this_week()
        added = lambda x: {m["add"] for p in [*x["paths"], x["plan"] or {"moves": []}] for m in p["moves"]} | {s["name"] for s in x["streams"]}
        assert top not in added(ks) and ks["win"] == kw0["win"] and bm.without([]) is bm
    try:
        bm.this_week(keep=["Nobody McFake"])
        raise AssertionError("an unknown kept player should be an error")
    except KeyError:
        pass
    # one whose likelier-back game isn't this week stays parked with nothing weighed (M21 counted his one game for free)
    sb = mk(bsn, {**iinj, "Twin C": {**iinj["Twin C"], "return": "2026-11-01"}})
    assert sb._back_day("twin c") is None and sb._week_side("Me") == (b_act, {}, {}) and sb._week_mine()["held"] == []
    # ... and one due back Monday with four games is activated: from Wednesday, his 2nd game, for the cut
    mo = mk(bsn, {**iinj, "Twin C": {**iinj["Twin C"], "return": "2026-10-26"}})
    b_w = mo._week_mine()
    assert b_w["start"] == {"twin c": "2026-10-28"} and b_w["until"] == {c[0]: "2026-10-27"} and not b_w["held"][0]["parked"] and b_w["by"] is None
    # an open active spot this week (M20): another team's is streamed from tomorrow by the waiver level's free agent
    # with the most games left (until a player back from its IL slots takes it: the day before his first game); yours
    # stays empty, as season-long
    osn = {**isnap, "teams": {"Me": isnap["teams"]["Me"][3:], "Them": isnap["teams"]["Them"][1:]}}
    o = mk(osn, {**iinj, "Twin G": {"status": "O", "note": "Ankle.", "return": "2026-11-03"}})
    (k, st, un), act = o._week_side("Them"), o._playing(o.rosters["Them"])
    a = next(iter(st), None)
    assert st == {a: "2026-10-27"} and a in o.level_keys and a in o.fa and un == {} and k == act + [a]
    assert o._matchup("Them")[1]["Them"][pts] > o.week_vec(act)[pts] and o._room("Me") and o._week_side("Me")[1] == {}
    assert o.this_week("Them")["back"]["them"]["stream"] == [{"name": o.names([a])[0], "from": "2026-10-27", "until": None}]
    o = mk(osn, {**iinj, "Twin G": {"status": "O", "note": "Ankle.", "return": "2026-10-30"}})
    k, st, un = o._week_side("Them")
    assert st == {a: "2026-10-27"} and un == {a: "2026-10-31"} and "twin g" in k  # his 2nd game from ESPN's date (B11)
    # Nov 24: a team stuck (Twin G tagged GTD in its IL slot, not IL-eligible) can't add, so its open spot isn't streamed
    o = mk({**osn, "teams": {**osn["teams"], "Them": [{**x, "status": "GTD"} if x["name"] == "Twin G" else x for x in osn["teams"]["Them"]]}}, iinj)
    assert o._stuck("Them") == ["twin g"] and o._week_side("Them")[1] == {} and o._room("Them")

    # games under way (M18). Monday 9pm ET: BBB @ AAA tipped off at 7 (Twin A 30 points so far, Twin B sat it: DND),
    # XXX's game tips at 10. Twin A is locked: his game is no longer one left (games, starts), his live line is in the
    # score so far as a starter (the rule for a finished day), Start / sit can't move him, and a move dropping him waits
    # for Tuesday; Twin B banks nothing. Before tip-off nothing changes
    z = dict.fromkeys(model.RAW, 0)
    lv = lambda st, tip="2026-10-26T23:00:00Z": {"games": {
        "0022600001": {"date": "2026-10-26", "tip": tip, "status": st, "teams": ["BBB", "AAA"], "period": 3, "clock": "PT06M00.00S", "players": {
            "Twin A": {"team": "AAA", "played": True, "sat": False, **z, "PTS": 30, "FGM": 12, "FGA": 20},
            "Twin B": {"team": "BBB", "played": False, "sat": True, **z}} if st > 1 else {}},
        "0022600002": {"date": "2026-10-26", "tip": "2026-10-27T02:00:00Z", "status": 1, "teams": ["XXX", "YYY"]}}}
    m0 = {"opponent": "Them", "week_end": "2026-11-01", "from": "2026-10-26",
          "totals": {"Me": {"PTS": 100, "FGM": 40, "FGA": 80}, "Them": {"PTS": 90}}}
    at = lambda live, now="2026-10-27T01:00:00+00:00", today=model.date(2026, 10, 26), logs=None, **m: model.League(
        {**snap, "matchup": {**m0, **m}}, pd.concat([base, twins]), pd.concat([cur, twins]), today=today, sched=sl.sched,
        inj={"Twin C": {"status": "O", "note": "Ankle.", "return": "2026-11-03"}}, logs=logs, live=live,
        now=model.datetime.fromisoformat(now))
    pre, on, mine = at(None), at(lv(2)), sl._playing(sl.rosters["Me"])
    # Dec 21: tonight with each undecided player in or out. At 5pm ET, one listed questionable in the 10pm game: both
    # mixes, nothing saved, the 7pm players locked by then, no add tipping before his news, and Try a move's numbers
    lv0 = lv(1)
    late_ = next(k for k in mine if pre.nba[k] in ("XXX", "YYY"))
    mk_t = lambda w: model.League({**snap, "matchup": m0}, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                                  sched=sl.sched, live=lv0, now=model.datetime.fromisoformat("2026-10-26T21:00:00+00:00"), what=w)
    tn = model.if_tonight(mk_t, opp="Them", names=pre.names([late_]))
    nm = pre.names([late_])
    assert [c["in"] for c in tn["cases"]] == [nm, []] and [c["out"] for c in tn["cases"]] == [[], nm] and sum(c["chance"] for c in tn["cases"]) == 100
    early = set(pre.names([k for k in mine if pre.nba[k] in ("AAA", "BBB")]))
    assert early and {x["name"] for x in tn["locks"]} == early
    # ... and with open spots, adds that start tonight
    short = {**snap, "teams": {**snap["teams"], "Me": snap["teams"]["Me"][8:]}, "matchup": m0}
    mk_f = mk_t
    mk_t = lambda w: model.League(short, pd.concat([base, twins]), pd.concat([cur, twins]), today=model.date(2026, 10, 26),
                                  sched=sl.sched, live=lv0, now=model.datetime.fromisoformat("2026-10-26T21:00:00+00:00"), what=w)
    nm = [short["teams"]["Me"][0]["name"]]
    tn = model.if_tonight(mk_t, opp="Them", names=nm)
    assert tn["cases"][1]["adds"]
    out_ = mk_t({nm[0]: {"health": "sit"}})
    for a_ in tn["cases"][1]["adds"]:
        assert a_["drop"] not in early and out_.nba[out_.find(a_["name"])] in ("XXX", "YYY")
        assert out_.add_drop(a_["name"], a_["drop"], opp="Them", day="2026-10-26")["week"]["win"][1] == a_["win"]
    # Dec 21: the browsable stream list: This week's best streams head it with the same day, drop, gain and win; news
    # you're waiting for (10pm) keeps today's adds and drops to players who haven't tipped by then
    fl_ = mk_f({})
    bd, tw_ = fl_.stream_board("Them"), fl_.this_week("Them")
    by_ = {r["name"]: r for r in bd["rows"]}
    assert len(by_) == len(bd["rows"]) >= len(tw_["streams"]) > 0 and bd["win"] == tw_["win"]
    for x in tw_["streams"]:
        o_ = by_[x["name"]]["opts"][0]
        assert (o_["day"], o_["drop"], o_["gain"], o_["win"]) == (x["day"], x["drop"], x["gain"], x["win"]), (x["name"], o_)
    for r_ in fl_.stream_board("Them", unsure=pre.names([late_]))["rows"]:
        for o_ in r_["opts"]:
            assert o_["day"] > "2026-10-26" or (o_["drop"] not in early and r_["nba"] in ("XXX", "YYY"))
    try:
        model.if_tonight(mk_t, opp="Them", names=["Nobody McFake"])
        raise AssertionError("an unknown player should be an error")
    except KeyError:
        pass
    assert on.tipped == {"AAA", "BBB"} and on._held(mine) == ["twin a"] and pre._held(mine) == []
    assert on.games_week["twin a"] == pre.games_week["twin a"] - 1 == 3 and on.games_week["twin d"] == 3
    # Dec 6: the part of his game still to play counts (3rd quarter, 6:00 left: 37.5%); none once it's final, and
    # none for a player who sat it
    assert np.isclose(on.starts(mine, live=True)["twin a"], pre.starts(mine)["twin a"] - 1 + 0.375) and on._left("twin b") == 0
    assert at(lv(3)).starts(mine, live=True)["twin a"] == pre.starts(mine)["twin a"] - 1
    assert on.starts(mine)["twin a"] == pre.starts(mine)["twin a"] - 1  # games left stay a whole count, by default
    assert all(float(v).is_integer() for v in on.this_week("Them")["games"].values())
    # ... everywhere a count is shown: Game day's table by day read 8.6873958...-4.0012847 (Dec 6)
    assert all(float(g).is_integer() for d in on.game_night("Them")["days"] for g in d["games"])
    assert on.week_vec(mine)[pts] > at(lv(3)).week_vec(mine)[pts]
    assert on._so_far()["Me"] == {"PTS": 130.0, "FGM": 52.0, "FGA": 100.0, **{s: 0.0 for s in model.RAW if s not in ("PTS", "FGM", "FGA")}}
    assert on._so_far()["Them"]["PTS"] == 90
    # a Yahoo API pull at 9pm (Nov 23): its totals already hold the tipped game (held), so Twin A is locked, even with
    # no live scoreboard, and his 30 points aren't added again, tonight or from the box scores next morning; XXX's
    # later game still plays. Without `held` the next morning banks the game on top of the totals
    hd = {"held": {"day": "2026-10-26", "teams": ["AAA", "BBB"]}}
    api = at(lv(2), **hd)
    # Dec 6: a live box fetched before the pull (nba.com's box answered empty, the old copy kept) is behind Yahoo, and so
    # are the live numbers on it: the totals check still fails, and says which game's box is late. Twin C
    # (AAA, out, not in the box) is benched, so Me's held starters are Twin A (30 PTS) and Twin B (sat)
    def tot(fetched):
        live = lv(2)
        live["games"]["0022600001"]["at"] = fetched
        lg_ = at(live, **hd)
        raw = {**lg_.snap, "pulled": "2026-10-27T00:30:00+00:00",
               "teams": {t: [{**p, "slot": "BN" if p["name"] == "Twin C" else "Util"} for p in ps] for t, ps in lg_.snap["teams"].items()},
               "matchups": [{"teams": ["Me", "Them"], "totals": {"Me": {"PTS": 60}}}]}
        return {c["check"]: c for c in lg_.checks(raw, {})}["totals"]
    fresh_, old_ = tot("2026-10-27T00:45:00+00:00"), tot("2026-10-27T00:15:00+00:00")
    assert fresh_["ok"] is False and "older than" not in fresh_["text"]
    assert old_["ok"] is False and "live box for BBB-AAA is older than Yahoo's pull" in old_["text"]  # still a failure: live numbers lag
    assert api._locked("twin a") and api.games_week["twin a"] == on.games_week["twin a"] and api._so_far()["Me"]["PTS"] == 100
    assert at(None, **hd)._locked("twin a") and at(None, **hd).games_week["twin a"] == 3
    # Dec 6: the rest of a held game counts from where it stood at the pull (Yahoo's totals stop there), not the clock
    # now (lv(2): 37.5% left), so the minutes in between aren't lost; no share recorded: the clock now, as before
    assert at(lv(2), held={**hd["held"], "left": {"AAA": 0.8, "BBB": 0.8}})._left("twin a") == 0.8 and api._left("twin a") == 0.375
    box = pd.DataFrame([{"key": "twin a", "GAME_ID": 22600001, "GAME_DATE": pd.Timestamp("2026-10-26"), **z, "PTS": 30, "MIN": 34, "PLAYER_NAME": "Twin A", "TEAM_ABBREVIATION": "AAA",
                         "FGM": 12, "FGA": 20}])
    tue = dict(now="2026-10-27T15:00:00+00:00", today=model.date(2026, 10, 27), logs=box)
    assert at(None, **tue, **hd)._so_far()["Me"]["PTS"] == 100 and at(None, **tue)._so_far()["Me"]["PTS"] == 130
    # Who to drop keeps a locked player as a row (Nov 22: hiding them left Ingram as the pick over Larsson), marked tomorrow
    dr = {r["name"]: r for r in on.drops()["rows"]}
    assert dr["Twin A"].get("tomorrow") and not any(r.get("tomorrow") for r in pre.drops()["rows"])
    w = on.this_week()
    _, lft, odd = on._matchup("Them")  # M9: This week's win with the categories moving together, not independent
    assert w["win"] == round(100 * float(model.match_prob(odd(lft["Me"]), on.cats, model.WEEK_LOAD)), 1) != round(100 * float(model.match_prob(odd(lft["Me"]))), 1)
    assert w["cats"]["PTS"]["you"][0] == 130 and w["tonight"] == {"on": 1, "final": 0, "to_come": 1, "lineups": False, "fetched": None}
    mon = next(d for d in w["lineups"]["days"] if d["date"] == "2026-10-26")
    a = next(o for o in mon["options"] if o["name"] == "Twin A")
    assert a["locked"] and a["start"] and "flip" not in a and "Twin B" not in mon["start"] + mon["sit"]
    assert not any(o.get("locked") for d in w["lineups"]["days"] for o in d["options"] if o["name"] != "Twin A" or d is not mon)
    # game day (Q31): the lineup is Start / sit's for today, Twin A locked with his live line (in tonight's totals),
    # never a move today's plan drops or a call to decide; the day table's last row is This week's headline
    n = on.game_night(week=w)
    ta = next(r for r in n["you"] if r["name"] == "Twin A")
    assert ta["locked"] and ta["line"]["PTS"] == 30 and n["night"]["PTS"]["you"][0] == 30 and ta["vs"] == "vs BBB"
    assert [r["name"] for r in n["you"] if r["slot"] != "BN"] == mon["start"] and not any(m["drop"] == "Twin A" for m in n["moves"])
    assert n["lock"]["at"] and n["lock"]["next"]["tip"] == "2026-10-27T02:00:00Z" and [g["status"] for g in n["games"]] == [2, 1]
    assert "Twin A" not in [x["name"] for x in n["decide"]] and n["days"][-1]["win"] == w["win"] and n["days"][-1]["score"] == w["score"]
    assert on.game_night() == n  # computing This week itself gives the same
    # Dec 22: your side of each day is Start / sit's lineup for it
    for d in n["days"]:
        x = next((x for x in w["lineups"]["days"] if x["date"] == d["date"]), None)
        assert d["mine"] is None if x is None else {m["name"] for m in d["mine"] if m["start"]} == set(x["start"])
    # past midnight the scoreboard feed is still on last night: today's games come from the schedule, with no tip times
    late, late.live = copy.copy(on), {}
    late.opps = {"AAA": {late.today: "BBB"}, "BBB": {late.today: "AAA"}}
    late.sched = {**late.sched, "AAA": {*late.sched.get("AAA", ()), late.today}, "BBB": {*late.sched.get("BBB", ()), late.today}}
    g = late.game_night(week=w)["games"]
    assert [x["teams"] for x in g] == [["AAA", "BBB"]] and all(x["tip"] is None and x["status"] == 1 for x in g)
    # Y5: another team's lineup habit (habits()) scales its rest of This week, so the odds, the score and the day table
    # with it; yours never (This week plans it); a league with none is the shipped week (w)
    hb = on._copy({}, on.fa)
    hb.habit = {"Them": {"f": 0.9, "eff": 0.86, "league": 0.955, "days": 30}, "Me": {"f": 2.0, "eff": 1.0, "league": 0.955, "days": 30}}
    assert np.allclose(hb._their_week("Them")[1], 0.9 * on._their_week("Them")[1]) and np.allclose(hb._rest("Me"), on._rest("Me"))
    hw = hb.this_week()
    assert hw["win"] > w["win"] and "habit" not in w and hw["habit"] == {"factor": 0.9, "banked": 86.0, "league": 95.5, "days": 30}
    assert hb.game_night(week=hw)["days"][-1]["win"] == hw["win"] and hw["cats"]["PTS"]["them"][1] < w["cats"]["PTS"]["them"][1]
    e = at(lv(2))  # an empty starting slot is named: nobody of yours plays PG
    e.slots, e.lineup = ["PG", "Util"], 2
    for k in e.rosters["Me"] + e.fa:  # free agents too: today's plan would add one for the slot (its lineups follow the plan)
        e.meta[k]["pos"] = "SG"
    assert e.game_night()["empty"] == ["PG"]
    assert on._move_day(["twin a"]) == "2026-10-27" and on._move_day(["player 150"]) == "2026-10-26"
    assert on.add_drop("Twin E", "Twin A", opp="Them", day="2026-10-26")["week"]["day"] == "2026-10-27"
    assert on.add_drop("Twin E", "Twin A", opp="Them")["week"]["day"] >= "2026-10-27"
    for st in on.this_week("Them", limit=50)["streams"]:  # streams and Try a move still agree
        r = on.add_drop(st["name"], st["drop"], opp="Them")
        assert abs(r["week"]["net"] - st["gain"]) < 0.06 and r["week"]["games"]["add"] == st["games"]
    # a locked starter holds his slot: Monday's 15 with a game fill 10 slots on per-game value, Twin A among them, so
    # XXX's 10pm game starts 9 (Twin B, who sat, frees his); the week's starts left drop by Twin A's played part alone
    assert on._days(mine, on.week_end)["2026-10-26"][0] == "twin a" and "twin b" in pre._lineup(pre._days(mine, pre.week_end)["2026-10-26"])
    assert len(on._lineup(on._days(mine, on.week_end)["2026-10-26"])) == 10
    assert np.isclose(sum(on.starts(mine, live=True).values()), sum(pre.starts(mine).values()) - 1 + 0.375)
    # ... and nobody fills in for him (M19): with 3 slots, Players 198 and 194 (10pm) and the locked Twin A start
    # Monday, so Player 190 fills in only if 198 or 194 sits; before tip-off, if any of the three does
    pre2, on2, mon = at(None), at(lv(2)), dict.fromkeys(mine, "2026-10-26")
    pre2.lineup = on2.lineup = 3
    r = on2._rw
    assert on2._held(mine) == ["twin a"] and np.isclose(on2.starts(mine, until=mon, plays=True, live=True)["twin a"], 0.375)
    assert np.isclose(on2.starts(mine, until=mon, plays=True, live=True)["player 190"],
                      r["player 190"] * (1 - r["player 198"] * r["player 194"]))
    assert np.isclose(pre2.starts(mine, until=mon, plays=True)["player 190"],
                      r["player 190"] * (1 - r["player 198"] * r["player 194"] * r["twin a"]))
    # ... and one who'd sit on per-game value that day stays benched however the rest of the day goes (the score
    # doesn't change when the day ends): with one slot a day, Player 198 (XXX, 10pm) had it at tip-off, so Twin A banks nothing
    one = at(lv(2))
    one.lineup = 1
    assert one._tipoff == set() and one._so_far()["Me"]["PTS"] == 100 and "twin a" not in one._days(mine, one.week_end)["2026-10-26"]
    # B8: on the day the snapshot was pulled its lineup counts, not the guess (Yahoo scores starting slots only, no
    # auto-subs), at 9pm and the next morning alike. Twin A on your bench banks nothing (the guess started him: 130);
    # in your one starting slot over Player 198 he banks his 30 (the guess: Player 198, 100); a slot empty at the pull
    # goes to the best bench player who played (Tuesday: Twin A, the only one). A Sunday pull is stale on Monday: the
    # guess. Them, with no slots read, keeps the guess
    tue_logs = pd.DataFrame([{**line("Twin A", 180, PTS=30, FGM=12, FGA=20), "TEAM_ABBREVIATION": "AAA", "GAME_ID": 22600001,
                              "GAME_DATE": pd.Timestamp(2026, 10, 26), "key": "twin a"}])
    def lined(slots, n=10, now="2026-10-27T01:00:00+00:00", today=model.date(2026, 10, 26), logs=None,
              pulled="2026-10-26T10:00:00-07:00"):
        x = model.League({**snap, "pulled": pulled, "matchup": m0, "teams": {**snap["teams"], "Me": [
            {**p, "slot": slots.get(p["name"], "BN")} for p in snap["teams"]["Me"]]}}, pd.concat([base, twins]),
            pd.concat([cur, twins]), today=today, sched=sl.sched, inj={"Twin C": {"status": "O", "note": "Ankle.", "return": "2026-11-03"}},
            logs=logs, live=lv(2) if today.day == 26 else lv(3), now=model.datetime.fromisoformat(now))
        x.lineup = n
        return x
    tue = dict(now="2026-10-27T15:00:00+00:00", today=model.date(2026, 10, 27), logs=tue_logs)
    benched = {f"Player {i}": "Util" for i in range(162, 200, 4)}  # 10 starters, Twin A on the bench
    b9, b_tue = lined(benched), lined(benched, **tue)
    assert b9.slot_day == "2026-10-26" and b9._held(mine) == [] and b9._so_far()["Me"]["PTS"] == 100 == b_tue._so_far()["Me"]["PTS"]
    assert b9._so_far()["Them"] == on._so_far()["Them"] and "twin a" not in b9._days(mine, b9.week_end).get("2026-10-26", [])
    # Dec 14: the plan starting today's add (a free agent) isn't a Yahoo lineup change: "benches Bones Hyland" read
    # as if he were on the roster
    w9, fa9 = b9.this_week(), b9.p.at[b9.fa[0], "PLAYER_NAME"]
    next(d for d in w9["lineups"]["days"] if d["date"] == "2026-10-26")["start"].append(fa9)
    assert fa9 not in b9.game_night(week=w9)["change"]["start"]
    assert b9.this_week()["tonight"]["lineups"] and not b_tue.this_week().get("tonight", {}).get("lineups")
    s9, s_tue = lined({"Twin A": "Util"}, 1), lined({"Twin A": "Util"}, 1, **tue)
    assert s9._held(mine) == ["twin a"] and s9._so_far()["Me"]["PTS"] == 130 == s_tue._so_far()["Me"]["PTS"]
    assert lined({"Player 198": "Util"}, 1, **tue)._so_far()["Me"]["PTS"] == 100  # he didn't play: nobody fills in
    assert lined({"Player 198": "Util"}, 2, **tue)._so_far()["Me"]["PTS"] == 130  # an empty slot: the best bench player who played
    assert lined({"Player 198": "Util"}, 2, **tue, pulled="2026-10-26T23:59:00-07:00")._so_far()["Me"]["PTS"] == 100  # still benched after his tip: left empty on purpose
    tw_ = model.datetime.fromisoformat(next(g["tip"] for g in lined({}, **tue).live.values() if "AAA" in g["teams"]))
    near = lambda m: lined({"Player 198": "Util"}, 2, **tue, pulled=(tw_ - model.timedelta(minutes=m)).astimezone().isoformat())._so_far()["Me"]["PTS"]
    assert near(4) == 100 and near(model.SET_MIN + 30) == 130  # benched minutes before his tip: he sat; an hour before, the slot may still be filled
    assert lined({}, 1, **tue)._so_far()["Me"]["PTS"] == 100  # B14: no starter set at all, the lineup wasn't set: nothing counts
    # Dec 23 (Martin: "im not sitting podz??"): today's Start / sit is the lineup set on Yahoo, each in the slot he's in,
    # until a change gains SIT_MIN; what's changed is then measured against it
    assert model.lineup(["PG", "G", "Util"], [{"PG"}, {"PG"}, {"PG", "SG"}], {2: 0, 0: 2}) == {2: 0, 0: 2, 1: 1}
    assert model.lineup(["PG", "Util"], [{"PG", "SG"}, {"C"}], {1: 0}) == {0: 0, 1: 1}  # he moves only to fit another in
    ys, floor = lined(benched), model.SIT_MIN
    ys.slots, ys._lineups, ys.live, ys.tipped = ["Util"] * 10, {}, {}, set()
    mine_y = [n for n in benched if ys.find(n) in ys._days(mine, ys.today).get(ys.today, [])]
    try:
        model.SIT_MIN = 1.0
        d9 = ys.start_sit("Them")["days"][0]
        assert d9["yahoo"] and mine_y and set(mine_y) <= set(d9["start"]) and not d9["out"]
        assert [n for _, n in d9["slots"] if n in mine_y] == [ys.p.at[k, "PLAYER_NAME"] for k in ys.slotted["Me"] if ys.p.at[k, "PLAYER_NAME"] in mine_y]
        model.SIT_MIN = 1e-6
        d9 = ys.start_sit("Them")["days"][0]
        assert d9["in"] and set(d9["in"]).isdisjoint(mine_y) and set(d9["out"]) <= set(mine_y)
        # Dec 27 (Martin: "shouldnt i be only focused on fg rn"): an empty slot is filled when that helps, left empty when
        # it doesn't, and the roster check says the same
        model.SIT_MIN = 1.0
        few = dict(list(benched.items())[:1])
        es = lined(few)
        es.slots, es._lineups, es.live, es.tipped = ["Util"] * 10, {}, {}, set()
        assert es.start_sit("Them")["days"][0]["in"] and "lineup" in [p["kind"] for p in es.roster_check()["problems"]]
        es._wscore = lambda p: -p.mean(-1)  # every start hurts
        d9 = es.start_sit("Them")["days"][0]
        assert not d9["in"] and not d9["out"] and d9["bench"] and "lineup" not in [p["kind"] for p in es.roster_check()["problems"]]
        assert all(o["with"] is None for o in d9["options"] if o["name"] in d9["bench"])  # a slot is open: nobody to swap out
        assert any(o.get("cats") for o in d9["options"] if not o["start"]) and not any("cats" in o for o in d9["options"] if o["start"])
    finally:
        model.SIT_MIN = floor
    # Dec 27: Start / sit's picker. Its best option is Start / sit's own lineup; a tap flips one call and is scored as that
    # tap said it would be, tapping back undoes it; a full lineup makes room; what doesn't fit or has tipped is refused
    tl = ys.try_lineup(opp="Them", key="best")
    ss0 = ys.start_sit("Them")["days"][0]
    assert tl["pick"]["start"] == ss0["start"] and tl["options"][0]["key"] == "yours" and sum(o["key"] == tl["pick"]["key"] for o in tl["options"]) == 1
    # it opens on your Yahoo lineup; with every day on per-game value's lineup, its odds and projected final are the headline's
    assert ys.try_lineup(opp="Them")["pick"]["key"] == "yours"
    tw, dd = ys.this_week("Them"), [x["date"] for x in ys.start_sit("Them")["days"]]
    fu = ys.try_lineup(opp="Them", key="full", held=dict.fromkeys(dd, "full"))["pick"]
    assert all(abs(fu["cats"][c] - x["odds"]) < 0.2 and abs(fu["proj"][c] - x["you"][1]) < 0.2 and fu["calls"][c] == x["call"] for c, x in tw["cats"].items()), (fu, tw["cats"])
    # another day's pick counts here too, one that can't be played is let go
    if later := next((x for x in ys.start_sit("Them")["days"][1:] if len(x["start"]) > 1), None):
        few = ys.try_lineup(opp="Them", key="best", held={later["date"]: later["start"][1:]})["pick"]
        assert few["proj"]["PTS"] < tl["pick"]["proj"]["PTS"]
        assert ys.try_lineup(opp="Them", key="best", held={later["date"]: "yours", "2020-01-01": ["nobody at all"]})["pick"]["proj"] == tl["pick"]["proj"]
    pl = next(p for p in tl["pick"]["players"] if p["start"] and p.get("tap"))
    t1 = ys.try_lineup(opp="Them", on=tl["pick"]["start"], tap=pl["name"])["pick"]
    assert pl["name"] in t1["sit"] and t1["change"]["sit"] and all(
        abs(t1["cats"][c] - tl["pick"]["cats"][c] - pl["tap"]["cats"].get(c, 0)) < 0.5 for c in ys.cats)
    assert set(ys.try_lineup(opp="Them", on=t1["start"], tap=pl["name"])["pick"]["start"]) == set(tl["pick"]["start"])
    if bn := next((p for p in tl["pick"]["players"] if not p["start"] and p.get("tap", {}).get("with")), None):
        t2 = ys.try_lineup(opp="Them", on=tl["pick"]["start"], tap=bn["name"])["pick"]
        assert t2["out"] == bn["tap"]["with"] and bn["name"] in t2["start"] and len(t2["start"]) == len(tl["pick"]["start"])
    for bad in (dict(tap="Player 199"), dict(tap="nobody at all"), dict(on=[ys.p.at[k, "PLAYER_NAME"] for k in ys._days(mine, ys.today)[ys.today]])):
        try:
            ys.try_lineup(opp="Them", **bad)
            assert len(ys._days(mine, ys.today)[ys.today]) <= 10 and "on" in bad, bad
        except KeyError:
            pass
    ad = [(ys.p.at[k, "PLAYER_NAME"], ys.p.at[ys.find(tl["pick"]["sit"][0]), "PLAYER_NAME"]) for k in ys.fa[:12]] if tl["pick"]["sit"] else []
    ta = ys.try_lineup(opp="Them", adds=ad)
    for o in ta["options"]:
        if o["key"].startswith("add:"):
            assert o["add"] in o["start"] + o["sit"] and o["drop"] not in o["start"] + o["sit"] and ys.try_lineup(opp="Them", adds=ad, key=o["key"])["pick"]["key"] == o["key"]
    stale = lined(benched, **tue, pulled="2026-10-25T10:00:00-07:00")
    assert stale.slot_day == "2026-10-25" and stale._so_far()["Me"]["PTS"] == 130
    # not tipped off yet: as before; past its tip-off but not yet marked under way: locked, nothing to bank yet
    soon = at(lv(1, "2026-10-27T03:00:00Z"))
    assert not soon.tipped and soon.this_week()["win"] == pre.this_week()["win"]
    late = at(lv(1))
    assert late.tipped == {"AAA", "BBB"} and late.games_week["twin a"] == 3 and late._so_far()["Me"]["PTS"] == 100
    # a snapshot pulled mid-game already holds today in its totals (from Tuesday): nothing goes on, and This week
    # doesn't list tonight's games; with no score for this week (none for you) nothing locks: tonight counts as to play
    mid = at(lv(2), **{"from": "2026-10-27"})
    assert mid._so_far()["Me"]["PTS"] == 100 and "tonight" not in mid.this_week()
    bare = at(lv(2), totals={})
    assert not bare.tipped and bare.games_week["twin a"] == pre.games_week["twin a"]
    # the next morning: last night's game comes from the live box score until the box scores have it, never twice
    fin = lv(3)
    tue = at(fin, now="2026-10-27T15:00:00+00:00", today=model.date(2026, 10, 27))
    assert not tue.tipped and tue._so_far()["Me"]["PTS"] == 130
    logs = pd.DataFrame([{**line("Twin A", 180, PTS=30, FGM=12, FGA=20), "TEAM_ABBREVIATION": "AAA", "GAME_ID": 22600001,
                          "GAME_DATE": pd.Timestamp(2026, 10, 26), "key": "twin a"}])
    assert at(fin, now="2026-10-27T15:00:00+00:00", today=model.date(2026, 10, 27), logs=logs)._so_far()["Me"]["PTS"] == 130

    # weekly add limit (Q11). No cap in the settings: nothing counted, and the plan chains streams (a later one can
    # replace an earlier streamer) in day order (Q13: gains recounted in that order); its first pick is the top
    # stream (here also first by day, so the same gain), and each stream's day is his best one. (M19: with 15 of
    # yours playing most days and 26% of them sitting, the bench fills in, so only Twin D's 4 games still pay)
    wk = sl.this_week("Them")
    assert wk["adds"] is None and sl.adds() is None and sl.planner()["adds"] is None and wk["today"] == "2026-10-26"
    mv, top = wk["plan"]["moves"], wk["streams"][0]
    assert (mv[0]["add"], mv[0]["drop"], mv[0]["day"], mv[0]["gain"], mv[0]["games"]) == (top["name"], top["drop"], top["day"], top["gain"], top["games"])
    assert [x["day"] for x in mv] == sorted(x["day"] for x in mv)
    assert 0 < len(mv) <= 5 and all(x["gain"] >= 0.1 for x in mv) and len({x["add"] for x in mv}) == len(mv)
    assert abs(wk["plan"]["gain"] - sum(x["gain"] for x in mv)) <= 0.05 * len(mv) + 0.01 and wk["plan"]["keep"]
    assert wk["plan"]["news"] is None  # no weekly cap: no add is kept for late news (M17)
    # Use this (Nov 17): a path picked by its key is the plan, as that row scored it; "none" empties it; an unknown
    # key is the model's pick
    alt = next(p for p in wk["paths"] if not p.get("pick") and p["adds"])
    ch = sl.this_week("Them", choose=alt["key"])
    row = next(p for p in ch["paths"] if p.get("pick"))
    assert ch["chosen"] and row["key"] == alt["key"] and row["win"] == alt["win"] and abs(ch["plan"]["gain"] - alt["gain"]) <= 0.05 * alt["adds"] + 0.01
    assert [(m["day"], m["add"], m["drop"]) for m in ch["plan"]["moves"]] == [(m["day"], m["add"], m["drop"]) for m in alt["moves"]]
    # the plan's roster (each add from his day, each drop until the day before) reads the picked path's odds exactly;
    # Start / sit never runs on it (Dec 27, Martin: "why does it keep telling me to sit jaxson hayes when i dont have
    # him"): your players only, a suggested add or drop changes nothing there until it's made
    side = sl._plan_side(ch["plan"])
    _, _, odd = sl._matchup("Them")
    assert [round(100 * float(x), 1) for x in odd(sl.week_vec(*side))] == row["odds"]
    for m in ch["plan"]["moves"]:
        for d in ch["lineups"]["days"]:
            assert m["add"] not in d["start"] + d["sit"] + [o.get("with") for o in d["options"]]
    assert ch["plan"]["moves"] and ch["lineups"] == wk["lineups"]
    none = sl.this_week("Them", choose="none")
    assert none["chosen"] and none["plan"] is None and none["paths"][0].get("pick")
    assert "chosen" not in sl.this_week("Them", choose="junk") and sl.this_week("Them", choose="junk")["plan"] == wk["plan"]
    # B20 (Martin, Nov 23: "selecting how many adds I can use"): adds=n makes the plan the best path with n adds (the
    # most there are if fewer), 0 no move, as choosing its key does
    for n_ in (0, 1, 2, 9):
        an = sl.this_week("Them", adds=n_)
        best_n = next(x for x in an["paths"] if x["adds"] == min(n_, max(y["adds"] for y in an["paths"])))
        assert an["chosen"] and best_n.get("pick") and len((an["plan"] or {"moves": []})["moves"]) == best_n["adds"]
        assert an["plan"] == sl.this_week("Them", choose=best_n["key"])["plan"]
    # the deep search never ends below the quick plan (it's seeded with it), and on a small week it's exact: every plan
    # of up to 2 adds from 3 free agents for 2 drops, built move by move and scored with week_vec, has the same best
    # share per number of adds as _deep()
    sl.DEEP = 60
    dw, fb, db = sl.this_week("Them", deep=True), {}, {}
    for x in wk["paths"]:
        fb.setdefault(x["adds"], x["gain"])
    for x in dw["paths"]:
        db.setdefault(x["adds"], x["gain"])
    assert all(db[k] >= fb[k] for k in fb) and dw["deep"] >= 0 and "deep" not in wk
    del sl.DEEP
    s_odds, s_base = sl._their_week("Them")[2], sl._bases()[:1]
    s_dr, s_fa, s_end = [sl.find(n) for n in wk["drops"][:2]], ["twin d", "twin e", "twin f"], sl.week_end
    s_got, s_best = sl._deep(s_base, s_dr, s_fa, s_odds, 2, width=10 ** 6), {}

    def every(keys, st, un, frm, mv):  # brute force: each move any add, any drop left, any day from his claim with a game from then
        s_best[len(mv)] = max(s_best.get(len(mv), -9), float(sl._wscore(s_odds(sl.week_vec(keys, st, un)))))
        if len(mv) == 2:
            return
        out = {x[2] for x in mv}
        for d in [x for x in [*s_dr, *(x[1] for x in mv)] if x not in out]:
            to = min(un.get(d, s_end), s_end)
            for a in (a for a in s_fa if a not in keys):
                for s in model.span(max(sl.today, sl._clears(a).get(a, ""), sl._move_day([d]), model.shift(frm[d]) if d in frm else sl.today), to):
                    if any(s <= g <= to for g in sl.game_days(a, s_end)):
                        every([*keys, a], {**st, a: s}, {**un, d: model.shift(s, -1), **({a: to} if to < s_end else {})}, {**frm, a: s}, [*mv, (s, a, d)])
    every(list(s_base[0][0]), dict(s_base[0][1]), dict(s_base[0][2]), {}, [])
    assert all(abs(s_got[k][0][0] - s_best[k]) < 1e-12 for k in (0, 1, 2)) and s_best[2] > s_best[1] > s_best[0]
    # S5 (Martin, Dec 22: drop one of yours, stream his spot, claim him back once he clears): exact too, against every
    # plan of up to 3 adds with him back, each player's days on the roster listed and the week added up a day at a time
    sl.WAIVE, s_all = 1, model.span(sl.today, s_end)
    s_back, s_best = sl._deep(s_base, s_dr, s_fa, s_odds, 3, width=10 ** 6), {}

    def by_day(on):  # on: {player: the days he's on the roster}
        return sum(sl.week_vec(ks, {k: d for k in ks}, {k: d for k in ks}) for d in s_all if (ks := [k for k in on if d in on[k]]))

    def every3(on, mv):
        s_best[len(mv)] = max(s_best.get(len(mv), -9), float(sl._wscore(s_odds(by_day(on)))))
        if len(mv) == 3:
            return
        out, came = {d: s for s, _, d in mv}, {a: s for s, a, _ in mv}
        for d in [x for x in [*s_dr, *came] if x not in out]:
            for a in [x for x in [*s_fa, *(y for y in out if y in s_dr)] if x not in came]:
                lo = max(sl.today, sl._clears(a).get(a, ""), sl._move_day([d]), model.shift(came[d]) if d in came else "", model.shift(out[a]) if a in out else "")
                for s in model.span(lo, s_end):
                    if any(g >= s for g in sl.game_days(a, s_end)):
                        every3({**on, d: {x for x in on[d] if x < s}, a: on.get(a, set()) | {x for x in s_all if x >= s}}, [*mv, (s, a, d)])
    s_keys, s_st, s_un = s_base[0][:3]
    every3({k: {x for x in s_all if s_st.get(k, "") <= x <= s_un.get(k, s_end)} for k in s_keys}, [])
    assert all(abs(s_back[k][0][0] - s_best[k]) < 1e-12 for k in range(4)), (s_back[3][0][0], s_best)
    s_ret = next(P for _, _, P, *_ in s_back[2] if any(m[1] in s_dr for m in P))  # and a plan with him back, end to end
    s_key = "; ".join(sorted(f"{d} {sl.p.at[a, 'PLAYER_NAME']}>{sl.p.at[y, 'PLAYER_NAME']}" for d, a, y in s_ret))
    s_pl = sl.this_week("Them", choose=s_key)
    s_mv, s_pk = s_pl["plan"]["moves"], next(x for x in s_pl["paths"] if x.get("pick"))
    assert s_pl["chosen"] and s_mv[1]["back"] and s_mv[1]["add"] == s_mv[0]["drop"] and s_mv[1]["claim"] == model.shift(s_mv[0]["day"], 1)
    s_v = sl.week_vec(*sl._plan_side(s_pl["plan"]))  # the plan's roster: him in both stretches and not between
    assert abs(float(sl._wscore(s_odds(s_v))) - next(x for x, _, P, *_ in s_back[2] if P == s_ret)) < 1e-9 and s_pk["adds"] == 2
    s_ks, s_a, s_b = sl._plan_side(s_pl["plan"])
    s_in = {d for d, ks in sl._days(s_ks, sl.week_end, s_a, s_b).items() if sl.find(s_mv[1]["add"]) in ks}
    assert not any(s_mv[0]["day"] <= x < s_mv[1]["day"] for x in s_in)
    del sl.WAIVE
    # one day per split of the games (the earliest): two days giving the add the same games and the drop the same games
    # before it are one week (verifier, Nov 23: the split was read relative to each day, so every open day was a child
    # and the beam held copies of the same week)
    s_sig = [(a, d, tuple(g for g in sl.game_days(a, s_end) if g >= s), sum(g < s for g in sl.game_days(d, s_end)))
             for _, _, ((s, a, d),), _, _ in s_got[1]]
    assert len(s_sig) == len(set(s_sig))
    for st in wk["streams"]:  # the best day beats adding him on any other of his game days
        k = sl.find(st["name"])
        assert st["day"] in sl.game_days(k, sl.week_end, sl._clears(k).get(k))
        for d in sl.game_days(k, sl.week_end):
            assert sl.add_drop(st["name"], st["drop"], opp="Them", day=d)["week"]["net"] <= st["gain"] + 0.06
    # ... a drop plays until the day before: swapping Twin A (AAA: Mon, Wed, Fri, Sun) for Twin E (BBB: Mon, Sun) is
    # best on Sunday, keeping Twin A's first three games; on Monday it costs him all four
    sun, mon = sl.add_drop("Twin E", "Twin A", opp="Them"), sl.add_drop("Twin E", "Twin A", opp="Them", day="2026-10-26")
    assert sun["week"]["day"] == "2026-11-01" and sun["week"]["games"] == {"add": 1, "drop": 1, "kept": 3, "you": [40, 40]}
    assert mon["week"]["games"]["drop"] == 4 and mon["week"]["net"] < sun["week"]["net"] and sun["net"] == mon["net"]
    assert sl.starts(["twin a", "twin e"], {"twin e": "2026-11-01"}, {"twin a": "2026-10-31"}) == {"twin a": 3, "twin e": 1}
    # ... and when none of the add's own days pays, the move waits for the day after the drop's last game this week,
    # costing nothing this week (Oct 30: Portis for Achiuwa read -1.5 on Portis's only game day)
    sched, sl.sched = sl.sched, {**sl.sched, "AAA": week[:3], "BBB": week[:1]}  # Twin A: Mon, Wed, Fri; Twin E: Mon
    sat = sl.add_drop("Twin E", "Twin A", opp="Them")
    assert sat["week"]["day"] == "2026-10-31" and sat["week"]["net"] == 0 and sat["week"]["games"]["kept"] == 3
    assert sl.add_drop("Twin E", "Twin A", opp="Them", day="2026-10-26")["week"]["net"] < 0
    sl.sched = sched
    for bad in ("2026-11-02", "Friday"):  # after this matchup week, or not a date
        try:
            sl.add_drop("Twin E", "Twin A", opp="Them", day=bad)
            raise AssertionError(f"took day {bad}")
        except KeyError:
            pass
    # ... with an open lineup spot most days, a stream for a player who plays Mon-Sat is best on Sunday (limit=50: the
    # 10 candidates a default call times are the best to add today, and adding Twin E today costs his drop 4 games)
    sl.lineup = 15
    e = next(s for s in sl.this_week("Them", limit=50)["streams"] if s["name"] == "Twin E")
    assert e["day"] == "2026-11-01" and e["games"] == 1 and e["kept"] == 3
    assert sl.add_drop("Twin E", e["drop"], opp="Them", day="2026-10-26")["week"]["net"] < e["gain"]
    sl.lineup = 10
    # 4 adds a week: used = the higher of the snapshot's count (only while it was pulled this week) and the log's adds
    # and claims dated this week (trades, drops, last week's and other teams' moves don't count)
    tx = [{"when": "Oct 27 3:02am", "team": "Me", "type": "waiver claim", "player": "Player 100"},
          {"when": "Oct 26 7:00pm", "team": "Me", "type": "add", "player": "Player 101", "dropped": "Player 150"},
          {"when": "Oct 26 3:02am", "team": "Me", "type": "trade", "player": "sent Player 154 to Them (received Player 151)"},
          {"when": "Oct 26 1:00am", "team": "Me", "type": "drop", "player": "Player 158"},
          {"when": "Oct 26 1:00am", "team": "Them", "type": "add", "player": "Player 102"},
          {"when": "Oct 25 5:00pm", "team": "Me", "type": "add", "player": "Player 103"}]
    capped = lambda **x: model.League({**snap, "settings": {**snap["settings"], "max_adds": 4}, "transactions": tx,
                                       "matchup": {"opponent": "Them", "week_start": "2026-10-26", "week_end": "2026-11-01"},
                                       "pulled": "2026-10-27T09:30:00-07:00", **x}, pd.concat([base, twins]),
                                      pd.concat([cur, twins]), today=model.date(2026, 10, 27), sched=sl.sched, inj={"Twin C": sl.inj["twin c"]})
    c2 = capped(adds={"Me": 1})
    assert c2.adds() == {"used": 2, "max": 4, "left": 2, "counted": 2, "listed": 1, "claims": 0, "week_start": "2026-10-26",
                         "resets": "2026-11-02", "priority": None}
    # A9d #10: your place in the waiver order (a claim goes to the team highest on it), for the claim labels
    assert capped(adds={"Me": 1}, waiver_order=["Them", "Me"]).adds()["priority"] == 2
    assert c2.adds("Them")["used"] == 1 and c2.state()["adds"]["left"] == 2 and c2.planner()["adds"]["left"] == 2
    assert len(c2.this_week()["plan"]["moves"]) <= 2
    assert capped(adds={"Me": 3}, pulled="2026-10-25T23:00:00-07:00").adds()["used"] == 2  # last week's count
    c2.today = "2027-01-02"
    assert c2._txday("Dec 30 1:00pm") == "2026-12-30" and c2._txday("Jan 2 1:00am") == "2027-01-02"
    # ... one left: the plan is the single best stream on its best day; none left: no streams, and a move waits for
    # next week (the season number still counts)
    c3, c4 = capped(adds={"Me": 3}), capped(adds={"Me": 4})
    w3, w4 = c3.this_week(), c4.this_week()
    assert w4["adds"]["left"] == 0 and w4["streams"] == [] and w4["plan"] is None
    # ... late news (M17): the last add goes on its move only when that beats keeping it for a player ruled out later in
    # the week (_reserve()). Nobody ever ruled out (HAZARD 0): keeping it is worth nothing and the move is made (the
    # single best stream on its best day); ruled out more often than the 0.33 measured, it's worth more than the move,
    # so the add is kept and the plan says so. At 0.33 it's kept here (M19: 26% of yours sit, and the fill-ins already
    # cover a sitter, so the move gains less) exactly when it's worth more than the move. This week's chances to play
    # (fresh_plays(), M27) stay on the measured hazard: only the reserve's changes
    hz, fp = model.HAZARD, model.fresh_plays
    try:
        model.HAZARD = 0
        model.fresh_plays = lambda rate, j, b2b=False, late=None, habit=0: ((1 - hz * (1 - rate) * np.where(b2b, *model.B2B))
                                                        * (1 - hz * (1 - rate) * (1 - model.ONE_GAME)) ** (j - 1))
        n0 = capped(adds={"Me": 3}).this_week()["plan"]
        model.HAZARD = 1
        n1 = capped(adds={"Me": 3}).this_week()["plan"]
    finally:
        model.HAZARD, model.fresh_plays = hz, fp
    x = n0["moves"][0]
    assert w3["adds"]["left"] == 1 and len(n0["moves"]) == 1 and x["add"] == w3["streams"][0]["name"]
    assert x["day"] == w3["streams"][0]["day"] and x["gain"] == w3["streams"][0]["gain"]
    assert n0["news"] == {"worth": 0, "kept": False, "move": {k: x[k] for k in ("day", "add", "drop", "gain")}}
    assert n1["moves"] == [] and n1["news"]["kept"] and n1["gain"] == 0
    assert {k: v for k, v in n1["news"]["move"].items() if k != "cats"} == n0["news"]["move"]
    # each move's category odds (Nov 23) chain from no move to the plan's, and the held add's start from the plan's end
    assert all(v[1] == x["cats"][c][1] for c, v in n0["cats"].items()) and "cats" not in n0["news"]["move"]
    assert all(v[0] == n1["cats"][c][0] if n1.get("cats") else True for c, v in n1["news"]["move"]["cats"].items())
    nw = w3["plan"]["news"]
    assert 0 < nw["worth"] < n1["news"]["worth"] and nw["kept"] == (nw["worth"] > x["gain"])
    assert w3["plan"]["moves"] == ([] if nw["kept"] else n0["moves"])
    m3, m4 = c3.add_drop("Twin D", "Player 150"), c4.add_drop("Twin D", "Player 150")
    assert not m3["capped"] and m3["week"] and m3["adds"]["left"] == 1
    assert m4["capped"] and m4["week"] is None and m4["net"] == m3["net"] and m4["cats"]["PTS"]["week"] is None

    # banked totals add no noise: with the same final totals, a week that's over is surer than one just starting
    A, B = lg.vecs["Me"], lg.vecs["Them"]
    p_now, p_done = model.cat_probs(A, B, model.CATS), model.cat_probs(A * 1e-6, B * 1e-6, model.CATS, A, B)
    assert all(abs(d - 0.5) >= abs(n - 0.5) - 1e-9 for n, d in zip(p_now, p_done))
    assert np.isfinite(model.cat_probs(A * 0, B, model.CATS)).all()  # Sunday night, no games left, nothing banked
    # ties: counting stats can land level (more often the fewer there are), percentages never; level and nothing
    # left to play is a sure tie, so a win is p - tie / 2
    _, tie = model.cat_probs(A, A, model.CATS, ties=True)
    c = model.CATS.index
    assert tie[c("FG%")] == 0 and tie[c("STL")] > tie[c("PTS")] > 0
    _, tie = model.cat_probs(A * 0, A * 0, model.CATS, A, A, ties=True)
    assert np.allclose(tie[2:], 1)

    # playoff odds (season_sim): no noise, sure categories. Team 0 sweeps everyone, team 3 loses to everyone, and
    # 1 vs 2 is a 4.5-4.5 tie (8 coin flips that always split, one tied category): the higher seed goes through
    p = np.full((4, 4, 9), 0.5)
    p[0, 1:], p[1:, 0], p[:3, 3], p[3, :3] = 1, 0, 1, 0
    tie = np.zeros((4, 4, 9))
    p[1, 2] = p[2, 1] = [1, 0] * 4 + [0.5]
    tie[1, 2, 8] = tie[2, 1, 8] = 1
    made, champ, final = model.season_sim([30, 20, 10, 0], [], [(p, tie)], 4, 50, sd=(0, 0))
    assert (made == 1).all() and champ[0] == 1 and list(final) == [30, 20, 10, 0]
    made, champ, _ = model.season_sim([0, 30, 20, 10], [], [(p, tie)], 4, 50, sd=(0, 0))  # team 0 is the 4th seed
    assert champ[0] == 1
    made, champ, _ = model.season_sim([0, 30, 20, 10], [], [(p, tie)], 2, 50, sd=(0, 0))  # top 2 only: 1 vs 2, tied
    assert list(made) == [0, 1, 1, 0] and champ[1] == 1
    # a week left: 0 sweeps 3, 1 and 2 split 4.5-4.5 (a tie counts half), so 3 drops out of the top 3
    I, J = np.array([0, 1]), np.array([3, 2])
    made, _, final = model.season_sim([25, 30, 20, 10], [(I, J, p[I, J], tie[I, J])], [(p, tie)], 3, 50, sd=(0, 0))
    assert list(final) == [34, 34.5, 24.5, 10] and list(made) == [1, 1, 1, 0]
    # 3 seats: the top seed sits out round 1. Rock-paper-scissors (0 beats 1, 1 beats 2, 2 beats 0), so each bye
    # gives a different champion: 0's bye, 1 beats 2, then 0 beats 1
    q = np.full((3, 3, 9), 0.5)
    q[0, 1], q[1, 0], q[1, 2], q[2, 1], q[2, 0], q[0, 2] = 1, 0, 1, 0, 1, 0
    assert model.season_sim([30, 20, 10], [], [(q, np.zeros_like(q))], 3, 50, sd=(0, 0))[1][0] == 1
    # with noise the favourite still wins most often, the odds add up, and the same seed gives the same answer
    made, champ, _ = model.season_sim([30, 20, 10, 0], [], [(np.where(p == 1, 0.8, np.where(p == 0, 0.2, p)), tie)], 2)
    assert abs(made.sum() - 2) < 1e-9 and abs(champ.sum() - 1) < 1e-9 and champ.argmax() == 0
    assert (model.season_sim([30, 20, 10, 0], [], [(p * 0.9, tie)], 2)[1] == model.season_sim([30, 20, 10, 0], [], [(p * 0.9, tie)], 2)[1]).all()

    # League.playoffs: records so far + the schedule's weeks left. None without a schedule. Level records, 4 weeks
    # left and 1 seat: the stronger roster (Them, against Me's 13 from players 100-148) is favoured, and 1 seat makes
    # the title the same odds. 27-0 with 1 week left can't be caught (9 categories a week)
    assert lg.playoffs is None
    day = lambda n: (model.date(2026, 11, 2) + model.timedelta(n)).isoformat()
    wk = lambda i, m=True: {"week": i, "start": day(7 * i), "end": day(7 * i + 6), "matchups": [["Me", "Them"]] if m else []}
    sn = {**lg.snap, "schedule": [wk(i) for i in range(4)] + [wk(4, False)],
          "settings": {**lg.snap["settings"], "playoff_teams": 1},
          "teams": {**lg.snap["teams"], "Me": [{"name": f"Player {i}"} for i in range(100, 150, 4)]}}
    po = model.League(sn, base, cur, today=model.date(2026, 11, 1)).playoffs
    assert po["seats"] == 1 and po["weeks_left"] == 4
    # Dec 29 (DeRozan, waived): another team's player tagged NA with no return date holds no spot, so the team rates as if
    # he were dropped (an open spot at the waiver level), never below it; on your roster he still holds his
    out = lambda t: {**sn, "teams": {**sn["teams"], t: [{**p, "status": "NA"} if i == 0 else p for i, p in enumerate(sn["teams"][t])]}}
    na, ok = (model.League(x, base, cur, today=model.date(2026, 11, 1)) for x in (out("Them"), sn))
    k = na.rosters["Them"][0]
    na.nba, na.sched = {k: "A"}, {"A": [day(1)]}
    assert na.game_days(k) == [] and na.gone == {k}
    assert na._room("Them") == ok._room("Them") + 1 and k in na.rosters["Them"] and na.back[k] == 0
    assert np.allclose(na.vec(na.rosters["Them"], team="Them"), na.vec(na.rosters["Them"][1:], team="Them"))
    assert (mine := model.League(out("Me"), base, cur, today=model.date(2026, 11, 1)))._room("Me") == ok._room("Me") and not mine.il["Me"]
    # weeks ahead (Nov 13): a schedule week's all-play ranking, its real matchups and yours by category; four weeks
    # sum each matchup's categories; a drop next week shows before and after; a move this week belongs to add_drop()
    al = model.League(sn, base, cur, today=model.date(2026, 11, 1))
    a1, a4 = al.weeks_ahead(1), al.weeks_ahead(0, 4)
    assert (a1["from"], a1["to"]) == (day(7), day(13)) and (a4["from"], a4["to"]) == (day(0), day(27)) and len(a4["you"]) == 4
    assert [t["rank"] for t in a1["teams"]] == list(range(1, len(al.rosters) + 1)) and a1["teams"][0]["win"] >= a1["teams"][-1]["win"]
    y = a1["you"][0]
    assert y["opponent"] == "Them" and a1["weeks"][0]["matchups"] == [{"a": "Me", "b": "Them", "score": y["score"], "win": y["win"]}]
    assert al.state()["weeks"][1]["opponent"] == "Them" and {v["call"] for v in y["cats"].values()} <= {"safe", "chase", "close", "lost"}
    assert np.isclose(sum(y["score"]), 9) and set(y["cats"]) == set(al.cats) and y["win"] < 50  # Them is the stronger roster
    assert np.isclose(next(t for t in a4["teams"] if t["team"] == "Me")["cats"][0], sum(x["score"][0] for x in a4["you"]), atol=0.21)
    best = max(al.rosters["Me"], key=lambda k: al.value([k]).iloc[0])
    mv = al.weeks_ahead(1, drop=[al.p.at[best, "PLAYER_NAME"]])
    assert mv["before"][0]["score"] == y["score"] and mv["you"][0]["score"][0] < y["score"][0] and mv["drop"] == [al.p.at[best, "PLAYER_NAME"]]
    # Dec 29: that week in full: the days end on the week's own odds, each day's starters fit the lineup, a player's games
    # are his team's, nobody plays before his return; a stubbed schedule of games makes it a real one
    hurt = al.rosters["Me"][0]
    sc = model.League(sn, base, cur, today=model.date(2026, 11, 1))
    sc.nba = {k: "ABC"[i % 3] for i, k in enumerate(sc.p.index)}
    sc.sched = {"A": [day(7), day(9), day(13)], "B": [day(8), day(9)], "C": [day(9), day(12)]}
    sc.opps, sc._weeks = {"A": {day(7): "B"}}, {}
    sc.inj = {**sc.inj, hurt: {"return": day(9), "status": "O"}}
    wd = sc.week_days(1)
    row = sc.weeks_ahead(1)["you"][0]
    assert {k: wd[k] for k in row} == row and len(wd["days"]) == 7
    assert (wd["days"][-1]["win"], wd["days"][-1]["score"]) == (wd["win"], wd["score"])
    assert [sum(d["games"][i] for d in wd["days"]) for i in (0, 1)] == [wd["starts"], wd["them"]["starts"]]
    assert all(d["games"][i] == sum(p["start"] for p in d["players"][i]) for d in wd["days"] for i in (0, 1))
    h = next(p for p in wd["players"][0] if p["name"] == sc.p.at[hurt, "PLAYER_NAME"])
    assert h["games"] and h["games"][0]["date"] == day(9) and len(wd["players"][0]) == len(sc.rosters["Me"])
    for bad in (lambda: al.weeks_ahead(9), lambda: al.week_days(0), lambda: lg.weeks_ahead(1), lambda: al.weeks_ahead(1, drop=["Player 1"])):
        try:
            bad()
            assert False
        except KeyError:
            pass
    # what if (Q27): a line swapped (+50% production: more value, a better week), minutes scale the line, a rest of
    # season out takes him to no games, "sit" is one rest day, and the card and state say so; nothing set, nothing moves
    star = al.p.at[best, "PLAYER_NAME"]
    wf = lambda w: model.League(sn, base, cur, today=model.date(2026, 11, 1), what={star: w})
    up, mn, gone = wf({"pct": 50}), wf({"min": 20}), wf({"health": "out"})
    assert np.isclose(up.p.at[best, "PTS"], 1.5 * al.p.at[best, "PTS"]) and up.value([best]).iloc[0] > al.value([best]).iloc[0]
    assert up.outlook("Me")["win"] > al.outlook("Me")["win"] and up.outlook("Them")["win"] < al.outlook("Them")["win"]
    assert mn.p.at[best, "MIN"] == 20 and np.isclose(mn.p.at[best, "PTS"] / 20, al.p.at[best, "PTS"] / al.p.at[best, "MIN"])
    assert gone.meta[best]["status"] == "O" and gone.avail[best] < al.avail[best] and gone.outlook("Me")["win"] < al.outlook("Me")["win"]
    assert up.player(best)["what"] == "+50% production" and up.state()["what"] == [{"name": star, "text": "+50% production", "pct": 50}]
    assert "what" not in al.player(best) and al.state()["what"] == []
    assert model.what_text({"line": "form", "min": 32, "health": "out", "until": "2026-12-01"}) == "keeps up his last 14 days, 32 minutes a game, out until Dec 1"
    import tempfile
    old_what = model.WHATIF
    with tempfile.TemporaryDirectory() as tmp:
        model.WHATIF = model.Path(tmp) / "whatif.json"
        try:
            assert model.whatif() == {} and model.whatif("A", pct=20, line="") == {"A": {"pct": 20.0}}
            assert model.whatif("B", health="out", until="2026-12-01") == {"A": {"pct": 20.0}, "B": {"health": "out", "until": "2026-12-01"}}
            assert model.whatif("A") == {"B": {"health": "out", "until": "2026-12-01"}} and model.whatif(clear=True) == {} == model.whatif()
            # Q30: plan picks live in the same file under "moves"; neither kind touches the other
            assert model.moves() == [] and len(m1 := model.moves(new={"me": "Me", "drop": ["A"], "plan": True})) == 1
            assert m1[0]["plan"] and m1[0]["id"] and m1[0]["at"] and model.whatif("A", pct=20) == {"A": {"pct": 20.0}} and model.moves() == m1
            assert model.whatif(clear=True) == {} and model.moves() == m1
            assert len(model.moves(new={"me": "Me", "add": ["B"], "plan": True})) == 2 and [m["add"] for m in model.moves(undo=[m1[0]["id"]])] == [["B"]]
            assert model.moves(undo="all") == [] == model.moves() and model.whatif() == {}
            # Y3: a move recorded as made on Yahoo (before Nov 24) is left out, and gone at the next write; what-ifs stay
            model.WHATIF.write_text(model.json.dumps({"X": {"pct": 10}, "moves": [{"id": "old", "drop": ["A"]}, m1[0]]}))
            assert model.moves() == m1 and model.whatif() == {"X": {"pct": 10}}
            assert model.moves(undo="nope") == m1 and model.json.loads(model.WHATIF.read_text()) == {"X": {"pct": 10}, "moves": m1}
            model.WHATIF.unlink()
            for bad in ({"line": "hot"}, {"pct": 900}, {"min": 60}, {"health": "out", "until": "soon"}, {"games": 3}):
                try:
                    model.whatif("A", **bad)
                    assert False
                except KeyError:
                    pass
        finally:
            model.WHATIF = old_what
    assert model.League({**sn, "settings": {**sn["settings"], "scoring": "one_win"}}, base, cur).playoffs is None
    po = po["teams"]
    assert po["Them"]["playoffs"] > 0.8 and abs(po["Me"]["playoffs"] + po["Them"]["playoffs"] - 1) < 1e-9
    assert po["Me"]["playoffs"] == po["Me"]["title"] and sum(po["Me"]["proj"]) == 36
    po = model.League({**sn, "records": {"Me": {"w": 27, "l": 0, "t": 0}, "Them": {"w": 0, "l": 27, "t": 0}}}, base, cur,
                      today=model.date(2026, 11, 1)).playoffs["teams"]
    assert po["Me"]["playoffs"] == 1 and po["Me"]["w"] == 27 and 27 < po["Me"]["proj"][0] < 31.5
    # M2: each later week from the real NBA schedule. Both make it (2 seats), so the playoff week (week 4) decides the
    # title: Me's players (AAA) with 4 games in it and Them's (BBB) with 1 win it more often than the other way round,
    # though the regular weeks are alike (3 games each). Without a schedule both are an average week
    gd = lambda i, n: [day(7 * i + j) for j in range(n)]
    two = {**sn, "settings": {**sn["settings"], "playoff_teams": 2},
           "teams": {t: [{**x, "nba": "AAA" if t == "Me" else "BBB"} for x in sn["teams"][t]] for t in ("Me", "Them")}}
    two["free_agents"] = [f for f in sn["free_agents"] if f["name"] not in {x["name"] for ts in two["teams"].values() for x in ts}]
    title = lambda me, them: model.League(two, base, cur, today=model.date(2026, 11, 1), sched={
        "AAA": [d for i in range(4) for d in gd(i, 3)] + gd(4, me),
        "BBB": [d for i in range(4) for d in gd(i, 3)] + gd(4, them)}).playoffs["teams"]["Me"]["title"]
    assert title(4, 1) > title(1, 4) + 0.2
    # ... and a player out with an ESPN date counts only from it: back on the week's 2nd day, 2 of AAA's 3 games at his
    # rate, the rest half-covered at the waiver level
    out = model.League(two, base, cur, today=model.date(2026, 11, 1), sched={"AAA": gd(2, 3), "BBB": gd(2, 3), "ZZZ": gd(20, 1)},
                       inj={"Player 100": {"status": "O", "note": "", "return": day(15)}})
    wk2, bk2, *_ = out._sched_week(day(14), day(20))
    i = out._ix["player 100"]
    assert np.isclose(bk2[i], 2 / 3) and out._sched_week(day(14), day(20))[1] is bk2  # cached
    assert bk2[out._ix["player 104"]] == 1 and np.allclose(wk2[i], 2 * out.rate["player 100"] * out.p.loc["player 100", model.RAW].to_numpy(float)
                                                          + (3 - 2 * out.rate["player 100"]) * model.FILL * out._fill_line)
    # A9d #9: a week's games count at LATE x his rate by weeks from the NBA season's end (teams rest and shut players down
    # late; Dec 29: the NBA's weeks, not the fantasy playoffs', which the league can move), an earlier week's at his rate;
    # the playoffs' totals (_po_wk) and weeks ahead (_capped) read the same week
    lw = model.League(two, base, cur, today=model.date(2026, 11, 1), sched={t: gd(3, 3) + gd(4, 3) for t in ("AAA", "BBB")})
    j, r = lw._ix["player 104"], lw.rate["player 104"]
    ln = lw.p.loc["player 104", model.RAW].to_numpy(float)
    wk = lambda x: x * r * ln + (3 - x * r) * model.FILL * lw._fill_line
    assert max(model.LATE) < 1 and [lw._late_season(day(7 * i)) for i in (4, 3, 0)] == [*model.LATE[:2], 1]
    assert np.allclose(lw._sched_week(day(21), day(27))[0][j], wk(3 * model.LATE[1])) and np.allclose(lw._sched_week(day(28), day(34))[0][j], wk(3 * model.LATE[0]))
    assert lw._po_wk(0)[0] is lw._sched_week(day(28), day(34))[0]
    few = lw.rosters["Me"][:5]
    assert np.allclose(lw._capped(few, "Me", day(28), day(34))[0], lw.vec(few, team="Me", wk=lw._sched_week(day(28), day(34))))
    # the live week: its totals so far count (Me 900 PTS up by Tuesday), only once its dates match the snapshot's
    live = {"matchup": {"opponent": "Them", "week_start": "2026-11-02", "week_end": "2026-11-08"},
            "matchups": [{"teams": ["Me", "Them"], "totals": {"Me": {"PTS": 900}, "Them": {"PTS": 100}}}]}
    tue = lambda extra: model.League({**sn, **extra}, base, cur, today=model.date(2026, 11, 3)).playoffs["teams"]["Me"]["proj"][0]
    assert tue(live) > tue({}) + 0.3
    # a trade's playoff odds, before -> after for both sides: after_trade()'s rosters, None without a schedule
    pl, deal = model.League(sn, base, cur, today=model.date(2026, 11, 1)), (["Player 148"], ["Player 199"])
    pct = lambda po, t: round(100 * po["teams"][t]["playoffs"], 1)
    tr, at = pl.trade(*deal, free=False), pl.after_trade(*deal).playoffs
    r = tr["playoffs"]
    assert r == {"you": [pct(pl.playoffs, "Me"), pct(at, "Me")], "them": [pct(pl.playoffs, "Them"), pct(at, "Them")]}
    assert r["you"][1] > r["you"][0] and r["them"][1] < r["them"][0]
    assert tr["title"]["you"] == [round(100 * x["teams"]["Me"]["title"], 1) for x in (pl.playoffs, at)]
    assert lg.trade(["Player 150"], ["Player 199"])["playoffs"] is None
    # the finder's title goal (Nov 7 note): each deal carries trade()'s title and playoff odds, scored and ranked on
    # the title's change; no schedule, no title goal
    ft = pl.search(goal="title", free=False, size=1, tier="hard")
    assert ft and [x["score"] for x in ft] == sorted((x["score"] for x in ft), reverse=True)
    for x in ft[:3]:
        tr = pl.trade(x["give"], x["get"], free=False)
        assert x["title"] == tr["title"]["you"] and x["playoffs"] == tr["playoffs"]["you"] and x["net"] == tr["net"]
        assert abs(x["score"] - (x["title"][1] - x["title"][0])) <= 0.1
    try:
        lg.search(goal="title")
        assert False, "title goal without a schedule"
    except KeyError:
        pass
    # Strategy: each build's playoff and title odds after its plan (Nov 7 note: the playoffs are won on 5 of 9), today's
    # on top; title_pick is the most title odds when 2+ ahead of the pick's build
    sp = pl.strategy(size=1)
    ttl = lambda b: round(100 * pl.after_free(b).playoffs["teams"]["Me"]["title"], 1)
    assert sp["title"] == round(100 * pl.playoffs["teams"]["Me"]["title"], 1) and sp["playoffs"] == pct(pl.playoffs, "Me")
    assert all(b["title"] == ttl(b["punt"]) for b in sp["builds"] if len(b["steps"]) == 1)
    tb = max(sp["builds"], key=lambda b: b["title"])
    assert sp["title_edge"] == round(tb["title"] - next(b["title"] for b in sp["builds"] if b["punt"] == sp["pick"]), 1)
    assert sp["title_pick"] == (tb["punt"] if sp["title_edge"] >= 2 else None)
    # M30, Aim for the title: the same builds, ranked on title odds; a punt is picked only TITLE_BAR points ahead of
    # staying balanced, and season_pick names the win-% best when VERDICT ahead of it
    sa = pl.strategy(size=1, aim="title")
    assert sa["aim"] == "title" and [b["title"] for b in sa["builds"]] == sorted((b["title"] for b in sa["builds"]), reverse=True)
    flat = next(b for b in sa["builds"] if not b["punt"])
    assert sa["edge"] == round(sa["builds"][0]["title"] - flat["title"], 1)
    assert sa["pick"] == (sa["builds"][0]["punt"] if sa["edge"] >= model.TITLE_BAR else [])
    pk, wb = next(b for b in sa["builds"] if b["punt"] == sa["pick"]), max(sa["builds"], key=lambda b: b["win"])
    assert sa["season_pick"] == (wb["punt"] if round(wb["win"] - pk["win"], 1) > model.VERDICT * pl.s else None)
    try:
        pl.strategy(size=1, aim="titel")
        assert False, "a bad aim"
    except KeyError:
        pass
    # ... a trade's verdict on the title (2 points either way), the win %'s kept as season_verdict; one seat has no
    # playoff round, so no playoff-week score
    tt = pl.trade(*deal, free=False, aim="title")
    dt = tt["title"]["you"][1] - tt["title"]["you"][0]
    assert tt["season_verdict"] == pl.trade(*deal, free=False)["verdict"] and tt["po_score"] is None
    assert tt["verdict"] == ("decline" if dt <= -model.TITLE_BAR or tt["playoffs"]["you"][1] < min(tt["playoffs"]["you"][0], 90)
                             else "accept" if dt >= model.TITLE_BAR else "toss-up")
    # ... and a waiver move carries its playoff and title odds after it (the league after the move, real odds)
    fa1 = pl.fa[0]
    mv = pl.add_drop(pl.p.at[fa1, "PLAYER_NAME"], "Player 148", aim="title")
    lm = pl._copy({"Me": [k for k in pl.rosters["Me"] if k != "player 148"] + [fa1]}, [k for k in pl.fa if k != fa1] + ["player 148"],
                  {"Me": set(pl.il["Me"])})
    assert mv["title"] == [round(100 * x["teams"]["Me"]["title"], 1) for x in (pl.playoffs, lm.playoffs)] and mv["aim"] == "title"
    assert "season_verdict" in mv and "aim" not in pl.add_drop(pl.p.at[fa1, "PLAYER_NAME"], "Player 148")
    # M30: two seats, so one playoff round (week 4) on the real NBA schedule. The playoff-week score is your chance to
    # win it against who you'd meet (Them, every time); the title finder searches on it and its score is trade()'s
    sch = {"AAA": [d for i in range(5) for d in gd(i, 3)], "BBB": [d for i in range(5) for d in gd(i, 3)]}
    p2 = model.League(two, base, cur, today=model.date(2026, 11, 1), sched=sch)
    assert np.allclose(p2._po_q, [[0, 1]] if list(p2.rosters).index("Me") == 0 else [[1, 0]])
    b2 = p2._po_run[1]
    assert np.isclose(p2._po_score(p2._po_vec(p2.rosters["Me"], team="Me")),
                      model.match_prob(model.cat_probs(b2["weeks"][0][b2["teams"].index("Me")], b2["weeks"][0][b2["teams"].index("Them")], p2.cats)))
    f2 = p2.search(goal="title", free=False, size=1, tier="hard")
    assert f2 and all(x["po_score"] > 0 for x in f2)
    for x in f2[:3]:
        tr = p2.trade(x["give"], x["get"], free=False)
        assert x["title"] == tr["title"]["you"] and x["net"] == tr["net"] and abs(x["po_score"] - (tr["po_score"][1] - tr["po_score"][0])) <= 0.11
    # ... each player's games in each fantasy playoff week, from his return date (the card, every player table)
    k0 = p2.rosters["Me"][0]
    assert p2.player(k0)["playoff_games"] == [3] and p2.playoff_games(k0) == [len([d for d in sch["AAA"] if day(28) <= d <= day(34)])]
    p3 = model.League(two, base, cur, today=model.date(2026, 11, 1), sched=sch, inj={p2.p.at[k0, "PLAYER_NAME"]: {"status": "O", "note": "", "return": day(29)}})
    assert p3.playoff_games(k0) == [2] and "playoff_games" not in pl.player(k0)  # no NBA schedule, no count
    # ... a roster's playoff-week games count only the roster_n best who play then (Nov 25: a trade's IL-slot pickup)
    big = [k for t in p2.rosters.values() for k in t if sum(p2.playoff_games(k))]
    assert len(big) > p2.roster_n and p2.po_games(big) == sum(sorted((sum(p2.playoff_games(k)) for k in sorted(
        big, key=lambda k: -p2.value()[k])[:p2.roster_n]))) < sum(sum(p2.playoff_games(k)) for k in big)
    # ... the Playoffs view: one round, Them the only opponent (100%), the round's odds are theirs, thin = under 50%
    pv = p2.playoff_view()
    r1 = pv["rounds"][0]
    assert len(pv["rounds"]) == 1 and r1["week"] == 4 and [o["team"] for o in r1["opponents"]] == ["Them"] and r1["opponents"][0]["meet"] == 100
    assert r1["cats"] == r1["opponents"][0]["cats"] and r1["thin"] == sorted((c for c in p2.cats if r1["cats"][c] < 50), key=lambda c: r1["cats"][c])
    assert r1["reach"] == 100 and r1["games"] == sum(len(p2.game_days(k, day(34), day(28))) for k in p2._playing(p2.rosters["Me"]))
    assert lg.playoff_view() is None
    # ... season_sim's meet: off the same draws (the odds don't move), each round's pairs met once per sim
    m0 = model.season_sim([30, 20, 10, 0], [], [(p * 0.9, tie)], 4)
    m1 = model.season_sim([30, 20, 10, 0], [], [(p * 0.9, tie)], 4, meet=True)
    assert all((a == b).all() for a, b in zip(m0, m1[:3])) and m1[3].shape == (2, 4, 4)
    assert np.allclose(m1[3][0].sum(1), 1) and np.allclose(m1[3][1].sum(), 2) and (m1[3] == m1[3].transpose(0, 2, 1)).all()
    # ... key dates: the deadline (kept once past: trade_closed), the long weeks, the last regular week, playoff rounds
    kd = lambda today, extra={}: model.League({**sn, "settings": {**sn["settings"], "trade_end": day(10), **extra}}, base, cur, today=today).dates()
    d1 = kd(model.date(2026, 11, 1))
    assert d1["items"][0] == {"what": "Trade deadline", "start": day(10), "end": day(10), "days": 11} and not d1["trade_closed"]
    assert [x["what"] for x in d1["items"]][-2:] == ["Last regular-season week (week 3)", "Playoffs round 1 (week 4)"]
    d2 = kd(model.date(2026, 11, 20))
    assert d2["trade_closed"] and d2["items"][0]["days"] == -8 and "Last regular-season week (week 3)" in [x["what"] for x in d2["items"]]
    assert "trade_end" not in sn["settings"] and model.League(sn, base, cur).dates()["trade_end"] is None
    assert pl.state()["dates"] == pl.dates()

    # league text import: a trimmed Instinct snapshot (settings, rosters with ranks and "Empty slot" rows, injured
    # list skipped, free agents across three lists, matchups, transactions, projections, adds, schedule), sections it
    # doesn't know skipped (PART 9, NOTES), invisible glyphs, and a hand-typed "## Team" list
    got = yahoo.parse_text("""MCHC FANTASY BASKETBALL - FULL LEAGUE SNAPSHOT
Yahoo league "mchc fantasy" (ID 231900) - 12 teams, head-to-head
Pulled Monday, October 26, 2026, 11:37 PM MST (America/Creston, UTC-7) from Yahoo Fantasy. All NBA games of Oct 26 were final at pull time.
Week 2: Mon Oct 26 - Sun Nov 1
My team: fatty zhou
=====
LEAGUE SETTINGS
=====
Scoring type:     Head-to-Head Categories, 9 cats (FG%, FT%, 3PTM, PTS, REB, AST, ST, BLK, TO)
Roster slots:     PG, SG, G, SF, PF, F, C, C, Util, Util (10 starters) + 3 BN + 3 IL = 16
Max adds/week:    4 (no season limit on adds or trades)
Trade deadline:   March 4, 2027 (Yahoo "Trade End Date"). Trade review: league votes, 2-day reject time
Playoffs:         8 teams, Weeks 21, 22 and 23 (Mon Mar 22 - Sun Apr 11, 2027). Reseeding: yes. Tiebreaker: higher seed wins
=====
PART 1 - ALL 12 TEAM ROSTERS
=====
5. fatty zhou  (5-4-0, 5th place)
---------------
   C     Nikola Jokić                DEN - C                     Pre 1    Cur 8    Ros 100%
   BN    VJ Edgecombe                PHI - PG,SG  [Q: Questionable]  Pre 88   Cur 58   Ros 91%
   IL    Empty slot
10. Big Tuo Plumbing Inc.  (0-9-0, 12th place)
   SF    Empty slot
   Util  Kel'el Ware                 MIL - C                     Pre 69   Cur 170  Ros 88%
   Note: Yahoo shows 4 bench players here; league limit is 3 BN (sf is empty).
PART 2 - INJURED PLAYERS ON ROSTERS (all 12 teams)
Questionable  VJ Edgecombe                PHI - PG,SG         (fatty zhou, BN)
PART 3 - TOP 100 FREE AGENTS (blended rank: average of preseason + current)
#   Blend  Pre   Cur   Player                         Team - Pos        Inj  %Ros
1   125    135   115   Daniel Gafford                 DAL - C                34%
PART 4 - EVERYTHING 15%+ ROSTERED, SORTED BY ROSTER % (your 15% cutoff)
#   %Ros  Player                         Team - Pos        Inj  Status    Blend  In T100
1   63%   Keegan Murray                  SAC - SF,PF       O    W Oct 28  182    no (waivers)
9   34%   Daniel Gafford                 DAL - C                FA        125    YES
PART 5 - FULL WAIVER WIRE (all 11 players, can't add directly; claim by date)
Clears   %Ros  Blend  Pre   Cur   Player                         Team - Pos        Inj
Oct 28   63%   182    108   256   Keegan Murray                  SAC - SF,PF       O
PART 6 - THIS WEEK'S MATCHUPS (week 2, Oct 26 - Nov 1)
Category totals so far this week (as of ~11:37 PM MST, all of Oct 26's games final).
fatty zhou vs Big Tuo Plumbing Inc.
  fatty zhou             FGM/FGA 36/91   FTM/FTA 15/19   3PTM 13   PTS 100   REB 37   AST 37   ST 5   BLK 5   TO 16
                         Games played 7   Games remaining 32   (week total 39)
  Big Tuo Plumbing Inc.  FGM/FGA 68/147   FTM/FTA 47/61   3PTM 14   PTS 197   REB 81   AST 37   ST 11   BLK 18   TO 22
PART 7 - RECENT TRANSACTIONS (last 30, newest first)
  Oct 26 3:08am   fatty zhou            waiver claim  Brandin Podziemski (dropped Jeremiah Fears)
  Oct 26 3:02am   Big Tuo Plumbing Inc. trade         sent Joan Beringer to fatty zhou (received Kris Dunn)
  Oct 25 12:22pm  Big Tuo Plumbing Inc. add           Joan Beringer
PART 8 - YAHOO PROJECTIONS (rest of season, per game)
fatty zhou:
  Player                      Team - Pos        MIN   FGM   FGA   FTM   FTA   3PTM  PTS   REB   AST   ST    BLK   TO
  Nikola Jokić                DEN - C           -     10.0  17.9  5.1   6.2   1.9   27.0  12.5  9.9   1.6   0.7   3.0
  VJ Edgecombe                PHI - PG,SG       no projection shown by Yahoo
PART 9 - LAST SEASON'S WEEKLY RESULTS
   PG    Ghost Player                DET - PG                    Pre 5    Cur 41   Ros 100%
=====
ADDS USED THIS WEEK AND WAIVER PRIORITY
=====
  fatty zhou            1/4
  1   Big Tuo Plumbing Inc.
  2   fatty zhou
=====
SEASON SCHEDULE (weeks 1-23)
=====
Week 10: Mon Dec 28 - Sun Jan 3
  fatty zhou vs Big Tuo Plumbing Inc.
Week 21: Mon Mar 22 - Sun Mar 28
  Playoffs - pairings not set yet (8 teams, seeded after Week 20; Yahoo lists none)
=====
NOTES
=====
   BN    Ghost Player                DET - PG                    Pre 5    Cur 41   Ros 100%
## Sharks
Chet Holmgren (Q)
Sharks has an open SF slot.""")
    assert got["name"] == "mchc fantasy" and got["me"] == "fatty zhou"
    assert list(got["teams"]) == ["fatty zhou", "Big Tuo Plumbing Inc.", "Sharks"]
    assert got["pulled"] == "2026-10-26T23:37:00-07:00" and got["from"] == "2026-10-27"  # Oct 26's games are banked
    assert got["week"] == {"week": 2, "start": "2026-10-26", "end": "2026-11-01"}
    assert got["settings"] == {"roster": 13, "starters": 10, "il": 3, "scoring": "categories", "max_adds": 4,
                               "slots": ["PG", "SG", "G", "SF", "PF", "F", "C", "C", "Util", "Util"],
                               "playoff_teams": 8, "playoff_weeks": [21, 22, 23], "trade_end": "2027-03-04"}  # M30's key dates
    fz = got["teams"]["fatty zhou"]
    assert fz[0] == {"name": "Nikola Jokić", "nba": "DEN", "pos": "C", "status": "", "slot": "C",
                     "rank": {"pre": 1, "cur": 8}, "owned": 100}
    assert [p["name"] for p in fz] == ["Nikola Jokić", "VJ Edgecombe"] and fz[1]["status"] == "GTD"
    assert [p["name"] for p in got["teams"]["Big Tuo Plumbing Inc."]] == ["Kel'el Ware"]
    assert got["records"]["fatty zhou"] == {"w": 5, "l": 4, "t": 0, "rank": 5}
    fa = {p["name"]: p for p in got["free_agents"]}
    assert fa["Daniel Gafford"] == {"name": "Daniel Gafford", "nba": "DAL", "pos": "C", "status": "",
                                    "rank": {"pre": 135, "cur": 115}, "owned": 34}
    assert fa["Keegan Murray"] == {"name": "Keegan Murray", "nba": "SAC", "pos": "SF,PF", "status": "O", "owned": 63,
                                   "waiver": "Oct 28", "rank": {"pre": 108, "cur": 256}}
    assert got["matchups"] == [{"teams": ["fatty zhou", "Big Tuo Plumbing Inc."], "totals": {
        "fatty zhou": {"FGM": 36, "FGA": 91, "FTM": 15, "FTA": 19, "FG3M": 13, "PTS": 100, "REB": 37, "AST": 37,
                       "STL": 5, "BLK": 5, "TOV": 16},
        "Big Tuo Plumbing Inc.": {"FGM": 68, "FGA": 147, "FTM": 47, "FTA": 61, "FG3M": 14, "PTS": 197, "REB": 81,
                                  "AST": 37, "STL": 11, "BLK": 18, "TOV": 22}},
        "games": {"fatty zhou": {"played": 7, "left": 32}}}]
    assert got["transactions"] == [
        {"when": "Oct 26 3:08am", "team": "fatty zhou", "type": "waiver claim", "player": "Brandin Podziemski",
         "dropped": "Jeremiah Fears"},
        {"when": "Oct 26 3:02am", "team": "Big Tuo Plumbing Inc.", "type": "trade",  # one line per team; no add (Q11)
         "player": "sent Joan Beringer to fatty zhou (received Kris Dunn)"},
        {"when": "Oct 25 12:22pm", "team": "Big Tuo Plumbing Inc.", "type": "add", "player": "Joan Beringer"}]
    assert got["projections"] == {"Nikola Jokić": {"FGM": 10.0, "FGA": 17.9, "FTM": 5.1, "FTA": 6.2, "FG3M": 1.9,
                                                   "PTS": 27.0, "REB": 12.5, "AST": 9.9, "STL": 1.6, "BLK": 0.7, "TOV": 3.0}}
    assert got["adds"] == {"fatty zhou": 1} and got["waiver_order"] == ["Big Tuo Plumbing Inc.", "fatty zhou"]
    assert got["schedule"] == [
        {"week": 10, "start": "2026-12-28", "end": "2027-01-03", "matchups": [["fatty zhou", "Big Tuo Plumbing Inc."]]},
        {"week": 21, "start": "2027-03-22", "end": "2027-03-28", "matchups": []}]
    assert got["teams"]["Sharks"] == [{"name": "Chet Holmgren", "pos": "", "nba": "", "status": "GTD"}]
    # pulled mid-games: the rest of the week starts tomorrow; pulled before tip-off: today still counts
    assert yahoo.parse_text("Pulled Monday, October 26, 2026, ~8:30 PM MST (UTC-7)")["from"] == "2026-10-27"
    assert yahoo.parse_text("Pulled Saturday, October 31, 2026, 10:00 AM MST (UTC-7)")["from"] == "2026-10-31"
    assert yahoo.parse_text("Pulled Tuesday, October 27, 2026, 12:55 PM MST (UTC-7) from Yahoo Fantasy. No Oct 27 games "
                            "had started at pull time; all earlier games were final.")["from"] == "2026-10-27"
    assert yahoo.parse_text("Pulled Sunday, November 1, 2026, 9:34 AM MST (America/Creston, UTC-7) from Yahoo Fantasy. No "
                            "games were in progress at pull time (morning pull; the first Nov 1 game tips off 11:30 AM "
                            "MST). All Oct 31 games were final.")["from"] == "2026-11-01"  # Oct 31's final, not today's
    # a schedule with a team twice in a week (Nov 1's: your pairing 6 times) or a team not in the league isn't kept
    two = {"A": [], "B": [], "C": [], "D": []}
    assert yahoo.schedule_ok([{"matchups": [["A", "B"], ["C", "D"]]}, {"matchups": []}], two)
    assert not yahoo.schedule_ok([{"matchups": [["A", "B"], ["A", "B"]]}], two)
    assert not yahoo.schedule_ok([{"matchups": [["A", "B"], ["C", "Old name"]]}], two)
    assert yahoo.parse_text("Pulled Sunday, November 1, 2026, 2:00 PM MST (UTC-7). Nov 1 early games in progress.")["from"] \
        == "2026-11-02"
    # in progress, but the totals stop before today's first tip-off (Nov 2's 5:31 PM file): today still counts
    assert yahoo.parse_text("Pulled Monday, November 2, 2026, 5:31 PM MST (America/Creston, UTC-7) from Yahoo Fantasy. "
                            "A game was in progress at pull time, so Part 6 matchup totals are frozen at the pre-game "
                            "baseline (this morning, before the first Nov 2 tip-off).")["from"] == "2026-11-02"

    # punt planner: each build's free moves and best fair trades, re-scored on true odds. Bricks (stars everywhere but
    # 1 for 12 at the line) sink FT% from 50% to nothing, more than the first one adds, so staying balanced never takes
    # one; with FT% punted all three pay, and the punt clearly wins on true odds
    bricks = [line(f"Brick {j}", 260, FTM=1, FTA=12) for j in "ABC"]
    bl = model.League({**lg.snap, "free_agents": lg.snap["free_agents"] + [as_pl(f"Brick {j}") for j in "ABC"]},
                      pd.concat([base, model.keyed(pd.DataFrame(bricks))]),
                      pd.concat([cur, model.keyed(pd.DataFrame([{**x, "GP": 5} for x in bricks]))]))
    plan = bl.strategy(size=1)
    assert plan["pick"] == ["FT%"] and plan["edge"] > 2
    assert next(b for b in plan["builds"] if not b["punt"])["steps"][0]["free"] == []
    assert {m["add"] for m in plan["builds"][0]["steps"][0]["free"]} == {"Brick A", "Brick B", "Brick C"}
    assert plan["builds"][0]["win"] == round(100 * bl.after_free(["FT%"]).outlook("Me")["win"], 1)  # nothing conceded
    # trades in a row: bricks on three other teams. The first one sinks FT% and lowers your true odds, so one trade per
    # build stays balanced; three pay off and the FT% punt wins. The market prices bricks on all 9 categories (Yahoo
    # rank 40), so each trade clears fair on its own, against the rosters at that point
    brick = lambda j: {**as_pl(f"Brick {j}"), "rank": {"pre": 40, "cur": 40}}
    bricks = [line(f"Brick {j}", 300, FTM=1, FTA=12) for j in "ABC"]
    teams = {"Me": lg.snap["teams"]["Me"], "Them": lg.snap["teams"]["Them"] + [brick("C")],
             "Third": [as_pl(f"Player {i}") for i in range(152, 200, 4)] + [brick("A")],
             "Fourth": [as_pl(f"Player {i}") for i in range(153, 200, 4)] + [brick("B")]}
    tl = model.League({**lg.snap, "teams": teams, "settings": {**lg.snap["settings"], "teams": 4}},
                      pd.concat([base, model.keyed(pd.DataFrame(bricks))]),
                      pd.concat([cur, model.keyed(pd.DataFrame([{**x, "GP": 5} for x in bricks]))]))
    plan = tl.strategy(size=1)
    ft, flat = plan["builds"][0], next(b for b in plan["builds"] if not b["punt"])
    wins = [s["win"] for s in ft["steps"]]
    assert plan["pick"] == ["FT%"] and plan["edge"] > 2 and len(flat["steps"]) == 1 and tl.strategy(size=1, steps=1)["pick"] == []
    assert len(wins) == 4 and wins[1] < wins[0] < wins[3] and {g for s in ft["steps"][1:] for g in s["trade"]["get"]} == {
        "Brick A", "Brick B", "Brick C"} and not any(s["trade"]["later"] for s in ft["steps"][1:])
    for s in ft["steps"][1:]:
        d = s["trade"]["market"]["diff_pct"]
        assert abs(d) <= 15
    assert {p["name"] for p in ft["buy"][:3]} == {"Brick A", "Brick B", "Brick C"}  # far below their worth to FT%
    # sell list, its mirror: your players the market prices 5+ above their worth to the build, biggest gap first, with
    # why. Yahoo ranks Player 154 (about #46 to us) #1, Player 158 runs hot (Cur 1, Pre 30), and a free-throw
    # specialist is only overpriced once FT% is punted
    shooter = line("Shooter", 190, FTM=12, FTA=12.5)
    me = rk(rk(lg.snap["teams"]["Me"], "Player 154", 1, 1), "Player 158", 30, 1) + [as_pl("Shooter")]
    sl = model.League({**lg.snap, "teams": {**lg.snap["teams"], "Me": me}}, pd.concat([base, model.keyed(pd.DataFrame([shooter]))]),
                      pd.concat([cur, model.keyed(pd.DataFrame([{**shooter, "GP": 5}]))]))
    flat, ft = sl.sell(), sl.sell(["FT%"])
    assert [p["name"] for p in flat[:2]] == ["Player 154", "Player 158"] and "Shooter" not in {p["name"] for p in flat}
    assert all(p["team"] == "Me" and p["gap"] >= 5 for p in flat + ft) and [p["gap"] for p in flat] == sorted(
        (p["gap"] for p in flat), reverse=True)
    assert flat[0]["why"].startswith("Yahoo projects him #1, we have him #4") and flat[1]["why"].startswith(
        "Hot start: Yahoo #1 this season, #30 projected")
    assert next(p for p in ft if p["name"] == "Shooter")["why"].startswith("His value is in FT% (+")
    # balanced tries every build's deals and replays every chain while each trade lifts true odds, so a build that
    # never lowers them and makes no waiver moves can't beat it
    plan = lg.strategy(size=2)
    flat = plan["builds"][0]
    assert plan["pick"] == [] and not flat["punt"] and len(plan["builds"]) == 1 + len(model.CATS) + len(model.PAIRS)
    steady = lambda b: all(x["win"] <= y["win"] for x, y in zip(b["steps"], b["steps"][1:]))
    assert all(b["win"] <= flat["win"] for b in plan["builds"] if steady(b) and not any(s["free"] for s in b["steps"]))
    t = flat["steps"][1]["trade"]
    assert flat["steps"][1]["win"] == lg.trade(t["give"], t["get"])["win_after"] > flat["steps"][0]["win"]
    # the CLI's copy for the AI GM chat (brief()): plans for the best 8 builds and balanced, short buy / sell rows
    short = model.brief("strategy", model.json.loads(model.json.dumps(plan)))["builds"]
    assert ["steps" in b for b in short] == [True] * 8 + [False] * (len(short) - 8) and short[0]["steps"] == flat["steps"]
    assert all(set(x) <= {"name", "team", "fit_rank", "mkt_rank", "gap", "why"} for b in short[:8] for x in b["buy"] + b["sell"])
    # each trade's waiver moves (its drops and open-spot pickups, then the free moves it opens up) keep your roster size
    assert all(len(s["trade"]["get"]) - len(s["trade"]["give"]) + len(s["add"]) - len(s["drop"]) == 0
               for b in plan["builds"] for s in b["steps"][1:])
    # star fit: your top 5 players' weak spots in the categories a build concedes
    assert all(s["cat"] in b["punt"] and s["z"] <= -1 for b in plan["builds"] for s in b["stars"]) and not flat["stars"]
    assert [s["name"] for s in next(b for b in plan["builds"] if b["punt"] == ["TOV"])["stars"]] == ["Player 198"]
    # cheapest categories: one more player-z helps in every category, most where it moves the odds most
    cheap = lg.cheapest()
    assert {x["cat"] for x in cheap} == set(model.CATS) and all(x["per_z"] > 0 for x in cheap)
    assert [x["per_z"] for x in cheap] == sorted((x["per_z"] for x in cheap), reverse=True)

    w = lg.waivers()
    assert all(m["gain"] >= model.MOVE * lg.s for m in w["moves"])
    # recently dropped: only players nobody has picked up since, newest first, each once
    tx = [{"when": "Oct 27 1:20pm", "team": "Them", "type": "add", "player": "Player 101", "dropped": "Player 103"},
          {"when": "Oct 26 7:00pm", "team": "Me", "type": "drop", "player": "Player 102"},
          {"when": "Oct 25 7:00pm", "team": "Them", "type": "drop", "player": "Player 151"},  # back on a roster
          {"when": "Oct 24 7:00pm", "team": "Them", "type": "drop", "player": "Player 103"}]
    dr = model.League({**lg.snap, "transactions": tx}, base, cur).dropped()
    assert [(p["name"], p["by"]) for p in dr] == [("Player 103", "Them"), ("Player 102", "Me")]
    assert set(lg.profile()["odds"]) == set(model.CATS)

    # expert projections (N4): ESPN's where it has him, else Yahoo's (the snapshot's; B22), blended into the pre-season
    # line at PROJ_W. Yahoo's minutes are the baseline's scaled by output, a spelling variant lands on the player it means,
    # and a rookie with no games yet gets a row: his projection blended with the fringe line. Nobody else moves.
    stat = lambda i, x=1.0, cols=model.RAW: {c: line("", i)[c] * x for c in cols}
    full = ["MIN"] + model.RAW
    ex = model.League({**lg.snap, "projections": {"Player 150": stat(150, 2), "Player 151": stat(151, 2), "Zed Unknown": stat(150)}}, base, cur,
                      proj={"Player 150": stat(150, cols=full),
                            "Player 152": {c: v for c, v in stat(152, 1.5, full).items() if c != "FG3M"},  # ESPN drops 0s
                            "Nikola Jokich": stat(199, 0.5, full), "New Rookie": stat(190, cols=full)})
    pj = ex.proj
    assert pj.at["player 150", "src"] == "ESPN" and pj.at["player 151", "src"] == "Yahoo" and pj.at["player 152", "src"] == "ESPN"
    assert pj.at["player 152", "FG3M"] == 0 and not ex.z.isna().any().any()  # a missing stat is 0, never NaN
    assert abs(pj.at["player 151", "MIN"] - 2 * base.at["player 151", "MIN"]) < 1e-9  # twice the output: twice the minutes
    assert "nikola jokic" in pj.index and "zed unknown" not in pj.index  # Yahoo-only, no minutes to go on: left out
    pre = model.prior(base, pj)
    assert abs(pre.at["player 152", "PTS"] - (1 - model.PROJ_W + 1.5 * model.PROJ_W) * base.at["player 152", "PTS"]) < 1e-9
    fringe = base.nlargest(200, "MIN").tail(60).PTS.mean()
    assert abs(pre.at["new rookie", "PTS"] - ((1 - model.ROOKIE_W) * fringe + model.ROOKIE_W * line("", 190)["PTS"])) < 1e-9
    # a rookie (audit #3, Nov 4): his expert line weighs ROOKIE_W 0.75, not PROJ_W 0.6, and his production per minute
    # leans on this season at ROOKIE_K 10 games of his minutes, not SHRINK 20; a veteran's still at SHRINK
    assert model.ROOKIE_W == 0.75 and model.ROOKIE_K == 10 and pre.at["new rookie", "GP"] == 0
    hot = model.keyed(pd.DataFrame([line("New Rookie", 190, gp=5, REB=12), line("Player 152", 152, gp=5, REB=12)]))
    after = model.ros(pre, hot)
    assert model.RATE_K.get("REB", model.SHRINK) == model.SHRINK  # rebounds at SHRINK (A4): a rookie leans faster
    for k, kk in (("new rookie", model.ROOKIE_K), ("player 152", model.SHRINK)):
        gp, cm, bm = 5, hot.at[k, "MIN"], pre.at[k, "MIN"]
        mins, w = (gp * cm + model.MIN_SHRINK * bm) / (gp + model.MIN_SHRINK), gp * cm / (gp * cm + kk * bm)
        assert abs(after.at[k, "REB"] - mins * (w * 12 / cm + (1 - w) * pre.at[k, "REB"] / bm)) < 1e-9, k
    # an expert row with no numbers at all is no projection (ESPN's 2023-24 file: 43 of that season's rookies), not 0s
    assert "player 153" not in model.experts({}, {"Player 153": {}, "Player 154": {"MIN": 0.0}}, base, base.index).index
    assert ex.find("New Rookie") == "new rookie" and ex.find("Zed Unknown", strict=False) is None
    assert ex.p.at["player 151", "PTS"] > lg.p.at["player 151", "PTS"] and ex.p.at["player 152", "PTS"] > lg.p.at["player 152", "PTS"]
    assert np.allclose(ex.p.loc["player 160", model.RAW].astype(float), lg.p.loc["player 160", model.RAW].astype(float))
    assert ex.player("player 151")["proj"] == "Yahoo" and "proj" not in lg.player("player 151")
    yc = ex.card("Player 151")["lines"]["yahoo"]
    assert yc["MIN"] is None and yc["PTS"] == round(2 * line("", 151)["PTS"], 1) and "espn" in ex.card("Player 150")["lines"]

    test_freshness(lg)
    model.RETURN_LATE = r_late


def quiet(f):
    """S4: the cache tests fail refreshes on purpose (OSError "403 blocked", an empty reply) and the model warns on
    stderr as it should; that goes to a buffer so the self-check prints only "ok". Nothing here touches the network
    (Nov 19: every socket connect patched to raise, none was tried). A failed assert still prints its traceback."""
    @functools.wraps(f)
    def run(*a, **k):
        with contextlib.redirect_stderr(io.StringIO()):
            return f(*a, **k)
    return run


@quiet
def test_freshness(lg):
    """Q9: freshness() reads each cache's file time against its window; a failed refresh keeps the old copy and says
    so, a good one clears it; a League built directly (no caches) has no sources."""
    import os, tempfile, time
    from pathlib import Path
    assert lg.sources() == [] and lg.state()["sources"] == []
    now, old_data, old_failed = time.time(), model.DATA, dict(model.FAILED)
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        model.DATA = d
        try:
            model.FAILED.clear()
            name = {k: f for k, _, f, _, _ in model.SOURCES}
            for k, hours_ago in {"stats": 2, "logs": 13, "schedule": 23, "injuries": 1}.items():
                (d / name[k]).write_text("{}")
                os.utime(d / name[k], (now - hours_ago * 3600,) * 2)
            got = {x["key"]: x for x in model.freshness(now)}
            assert list(got) == ["stats", "logs", "schedule", "opponents", "injuries", "projections", "fantasypros", "news", "live"]
            assert {k: x["status"] for k, x in got.items()} == {"stats": "ok", "logs": "stale", "schedule": "ok", "opponents": "missing",
                                                                "injuries": "ok", "projections": "missing", "fantasypros": "missing",
                                                                "news": "missing", "live": "missing"}
            assert got["logs"]["age"] == 13 and got["projections"]["fetched"] == "" and got["projections"]["lost"]
            assert got["stats"]["fetched"].endswith("Z") and got["stats"]["hours"] == 12
            # a refresh that fails keeps the old copy, flagged "failed" with the reason; the next good one clears it
            inj = d / name["injuries"]
            inj.write_text('{"A": 1}')
            os.utime(inj, (now - 4 * 3600,) * 2)
            def down():
                raise OSError("403 blocked")
            assert model._cached(inj, 3, down) == {"A": 1}
            x = next(x for x in model.freshness() if x["key"] == "injuries")
            assert x["status"] == "failed" and "403" in x["error"] and 3.9 < x["age"] < 4.1
            assert model._cached(inj, 3, lambda: {"B": 2}, force=True) == {"B": 2}  # Refresh's refetch
            assert model._cached(inj, 3, lambda: {"C": 3}) == {"B": 2}  # inside its window: not refetched
            x = next(x for x in model.freshness() if x["key"] == "injuries")
            assert x["status"] == "ok" and x["error"] == "" and x["age"] < 0.1
            # an empty reply is a failed refresh too (ESPN answers {} when something's wrong: no injuries at all read
            # every injured player as healthy), and a table that came back empty or short keeps the old copy; nothing
            # is ever half written (a copy swapped in)
            assert model._cached(inj, 3, dict, force=True) == {"B": 2} and "empty" in model.FAILED.pop(inj.name)
            big = pd.DataFrame([line(f"Player {i}", i) for i in range(10)])
            model._save_csv(big.iloc[:0], d / "t.csv")  # before opening night: an empty table with nothing saved is fine
            model._save_csv(big, d / "t.csv")
            for bad in (big.iloc[:0], big.iloc[:5]):
                try:
                    model._save_csv(bad, d / "t.csv")
                    assert False, "an empty or short table must not replace the saved copy"
                except ValueError:
                    pass
            assert len(pd.read_csv(d / "t.csv")) == 10 and not list(d.glob("*.tmp"))
            assert model._cached(d / name["projections"], 24, down) == {}  # nothing to fall back on
            assert next(x for x in model.freshness() if x["key"] == "projections")["status"] == "missing"
            # this season's stats past their window, network down: the old copy, flagged; none at all still raises
            from nba_api.stats.endpoints import leaguedashplayerstats as lds
            real, lds.LeagueDashPlayerStats = lds.LeagueDashPlayerStats, lambda **kw: down()
            try:
                pd.DataFrame([line("Player 1", 1)]).to_csv(d / name["stats"], index=False)
                os.utime(d / name["stats"], (now - 13 * 3600,) * 2)
                assert list(model.fetch(model.CUR, max_age_hours=12).index) == ["player 1"]
                assert next(x for x in model.freshness() if x["key"] == "stats")["status"] == "failed"
                try:
                    model.fetch(model.LAST)
                    assert False, "no stats and no network must raise"
                except OSError:
                    pass
            finally:
                lds.LeagueDashPlayerStats = real
            # a League keeps the file times it was built from: a later refetch elsewhere doesn't show as its own
            lg.loaded = {name["stats"]: now - 3600, name["logs"]: None}
            got = {x["key"]: x for x in lg.state()["sources"]}
            assert got["stats"]["status"] == "failed" and 0.9 < got["stats"]["age"] < 1.1  # the failure is live
            assert got["logs"]["status"] == "missing" and got["injuries"]["status"] == "ok"  # not in loaded: the file
        finally:
            model.DATA, lg.loaded = old_data, None
            model.FAILED.clear()
            model.FAILED.update(old_failed)


# M18: a live box score as nba_api's BoxScore(...).get_dict()["game"] returns it, trimmed from the real one of Nov 2's
# ATL @ IND (0022600160, fetched Nov 3): a starter each side, a DNP-CD (Oubre) and a rest day (Siakam, DND_REST)
STATS = ["fieldGoalsMade", "fieldGoalsAttempted", "freeThrowsMade", "freeThrowsAttempted", "threePointersMade", "points",
         "reboundsTotal", "assists", "steals", "blocks", "turnovers"]
bp = lambda name, played, why, *s: {"name": name, "status": "ACTIVE", "played": played, "notPlayingReason": why,
                                    "statistics": dict(zip(STATS, s or [0] * 11), minutes="PT00M00.00S")}
BOX = {"gameId": "0022600160", "gameStatus": 3, "gameStatusText": "Final", "gameEt": "2026-11-02T19:30:00-05:00",
       "gameTimeUTC": "2026-11-03T00:30:00Z",
       "homeTeam": {"teamTricode": "IND", "players": [bp("Jarace Walker", "1", None, 6, 15, 2, 3, 1, 15, 7, 3, 1, 1, 1),
                                                      bp("Kelly Oubre Jr.", "0", None), bp("Pascal Siakam", "0", "DND_REST")]},
       "awayTeam": {"teamTricode": "ATL", "players": [bp("Dyson Daniels", "1", None, 3, 10, 0, 0, 0, 6, 9, 4, 3, 1, 2)]}}


@quiet
def test_live():
    """M18: the live box score parsed (_box), scores()' cache (a final box fetched once, under way every LIVE_POLL
    minutes, last two days kept, fails soft) and live()'s poll interval (next_poll), on fake nba_api endpoints."""
    import tempfile
    from datetime import datetime, timedelta, timezone
    from pathlib import Path
    from nba_api.live.nba.endpoints import boxscore, scoreboard
    b = model._box(BOX)
    assert b["Jarace Walker"] == {"team": "IND", "played": True, "sat": False, "FGM": 6, "FGA": 15, "FTM": 2, "FTA": 3,
                                  "FG3M": 1, "PTS": 15, "REB": 7, "AST": 3, "STL": 1, "BLK": 1, "TOV": 1}
    assert not b["Kelly Oubre Jr."]["played"] and not b["Kelly Oubre Jr."]["sat"]  # active, didn't get in
    assert b["Pascal Siakam"]["sat"] and b["Dyson Daniels"]["team"] == "ATL"
    # scores(): the scoreboard's games, a box score for each under way or final; a final one isn't fetched again
    now = datetime.now(timezone.utc)
    iso = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
    today = model.date.today().isoformat()
    game = lambda i, st, tip: {"gameId": i, "gameStatus": st, "gameEt": today + "T19:00:00-05:00", "gameTimeUTC": iso(tip),
                               "homeTeam": {"teamTricode": "IND"}, "awayTeam": {"teamTricode": "ATL"}}
    board, asked, down = [], [], set()

    class Board:
        def __init__(self, timeout=30):
            if "board" in down:
                raise OSError("403 blocked")

        def get_dict(self):
            return {"scoreboard": {"gameDate": today, "games": board}}

    class Box:
        def __init__(self, i, timeout=30):
            asked.append(i)
            if i in down:
                raise OSError("403 blocked")
            self.i = i

        def get_dict(self):
            return {"game": {**BOX, "gameId": self.i, "gameStatus": next(g["gameStatus"] for g in board if g["gameId"] == self.i)}}
    old_data, old_failed, real = model.DATA, dict(model.FAILED), (scoreboard.ScoreBoard, boxscore.BoxScore)
    with tempfile.TemporaryDirectory() as d:
        model.DATA, scoreboard.ScoreBoard, boxscore.BoxScore = Path(d), Board, Box
        try:
            model.FAILED.clear()
            board[:] = [game("0022600200", 3, now - timedelta(hours=3)), game("0022600201", 1, now + timedelta(hours=2))]
            got = model.scores()["games"]
            assert asked == ["0022600200"] and got["0022600201"] == {"date": today, "tip": iso(now + timedelta(hours=2)),
                                                                   "status": 1, "teams": ["ATL", "IND"]}
            assert got["0022600200"]["players"]["Jarace Walker"]["PTS"] == 15 and got["0022600200"]["box"] == 3
            assert not model.live_on(got) and model.scores() == {"games": got}  # nothing on: the half-hour window
            # under way: its box every LIVE_POLL minutes, the final one never again
            board[1] = game("0022600201", 2, now - timedelta(minutes=10))
            asked.clear()
            got = model.scores(force=True)["games"]
            assert asked == ["0022600201"] and model.live_on(got) and got["0022600201"]["status"] == 2
            assert model.next_poll(got, 1800, now) == model.LIVE_POLL * 60
            # a box score that can't be read keeps that game's last one; a scoreboard that can't keeps the whole copy
            down.add("0022600201")
            got2 = model.scores(force=True)["games"]
            assert got2["0022600201"]["players"] == got["0022600201"]["players"] and "live.json" not in model.FAILED
            down.add("board")
            assert model.scores(force=True)["games"] == got2 and "403" in model.FAILED["live.json"]
            assert next(x for x in model.freshness() if x["key"] == "live")["status"] == "failed"
            # games from the last two days stay when the scoreboard moves on (last night's late games), older ones go
            down.clear()
            board[:] = []
            (Path(d) / "live.json").write_text(model.json.dumps({"games": {
                "a": {**got["0022600200"], "date": (model.date.today() - model.timedelta(2)).isoformat()},
                "b": {**got["0022600200"], "date": (model.date.today() - model.timedelta(3)).isoformat()}}}))
            assert list(model.scores(force=True)["games"]) == ["a"] and "live.json" not in model.FAILED
            # live()'s next poll: a minute after the next tip-off when it comes before `idle`, else idle
            soon = {"x": {"status": 1, "tip": iso(now + timedelta(minutes=20))}}
            assert abs(model.next_poll(soon, 1800, now) - 21 * 60) < 1 and model.next_poll({}, 1800, now) == 1800
            assert model.next_poll({"x": {"status": 3, "tip": iso(now - timedelta(hours=1))}}, 1800, now) == 1800
            # past its tip-off and not yet marked: on, for 3 hours (a postponed game never starts)
            assert model.live_on({"x": {"status": 1, "tip": iso(now - timedelta(minutes=5))}}, now)
            assert not model.live_on({"x": {"status": 1, "tip": iso(now - timedelta(hours=4))}}, now)
        finally:
            model.DATA, (scoreboard.ScoreBoard, boxscore.BoxScore) = old_data, real
            model.FAILED.clear()
            model.FAILED.update(old_failed)


def test_json():
    """model._json(): ESPN's feeds are asked for gzipped (the injury feed is 1.2 MB plain) and read either way."""
    import gzip, io, urllib.request
    old, asked = urllib.request.urlopen, []
    try:
        for raw in (b'{"a": [1]}', gzip.compress(b'{"a": [1]}')):
            urllib.request.urlopen = lambda req, timeout: asked.append(req.get_header("Accept-encoding")) or io.BytesIO(raw)
            assert model._json("https://example.invalid/x") == {"a": [1]}
        assert asked == ["gzip", "gzip"]
    finally:
        urllib.request.urlopen = old


def test_notes():
    """model.note(): the AI GM's notes for Claude Code go to a file as open items; no text lists the open ones."""
    import tempfile
    old = model.NOTES
    with tempfile.TemporaryDirectory() as d:
        model.NOTES = model.Path(d) / "notes.md"
        try:
            assert model.note() == {"open": []}  # no file yet
            got = model.note("  Bey sat as my only SF,\n Nov 2 ")
            assert got["saved"] == "Bey sat as my only SF, Nov 2" and got["open"][0].endswith(" Bey sat as my only SF, Nov 2")
            model.NOTES.write_text(model.NOTES.read_text().replace("- [ ]", "- [x]") + "- [ ] 2026-11-03 10:00 two\n")
            assert model.note() == {"open": ["2026-11-03 10:00 two"]}  # ticked ones aren't open
            # close (Nov 17): the AI GM ticks a note it wrote on a misunderstanding, with the reason; nothing is deleted
            model.note("three")
            assert model.note("my misreading", close=1)["open"] == [model.note()["open"][0]] and "three" in model.note()["open"][0]
            assert "two — closed by the AI GM" in model.NOTES.read_text() and model.NOTES.read_text().count("\n") == 3
            for bad in (("", 1), ("why", 2), ("why", 0)):
                try:
                    model.note(*bad)
                    assert False, bad
                except KeyError:
                    pass
        finally:
            model.NOTES = old

def test_yahoo_api():
    """yahoo.pull() on canned XML in the shape of Yahoo's docs (not a real response yet: access pending, Nov 23):
    the same dict parse_text gives, so build() treats an API pull and a snapshot file alike."""
    from xml.etree import ElementTree
    ns = 'xmlns="http://fantasysports.yahooapis.com/fantasy/v2/base.rng"'
    pl = lambda key, name, nba, pos, extra="": (f"<player><player_key>{key}</player_key><name><full>{name}</full></name>"
                                                f"<editorial_team_abbr>{nba}</editorial_team_abbr><display_position>{pos}"
                                                f"</display_position>{extra}</player>")
    team = lambda name, me, adds, prio, players: (
        f"<team><team_key>466.l.1.t.{2 - me}</team_key><name>{name}</name><is_owned_by_current_login>{me}</is_owned_by_current_login><waiver_priority>{prio}"
        f"</waiver_priority><roster_adds><coverage_type>week</coverage_type><value>{adds}</value></roster_adds>"
        f"<roster><players>{players}</players></roster></team>")
    side = lambda name, fg, pts, done, left: (
        f"<team><team_key>466.l.1.t.{1 + (name != 'Me')}</team_key><name>{name}</name><team_stats><stats><stat><stat_id>9004003</stat_id><value>{fg}</value></stat>"
        f"<stat><stat_id>5</stat_id><value>.450</value></stat><stat><stat_id>12</stat_id><value>{pts}</value></stat>"
        f"</stats></team_stats><team_remaining_games><total><remaining_games>{left}</remaining_games><live_games>1"
        f"</live_games><completed_games>{done}</completed_games></total></team_remaining_games></team>")
    win = lambda i, t: f"<stat_winner><stat_id>{i}</stat_id>" + ("<is_tied>1</is_tied>" if t is None else
                                                                 f"<winner_team_key>466.l.1.t.{t}</winner_team_key>") + "</stat_winner>"
    board = lambda w, a, b, status="midevent": (
        f"<league><scoreboard><matchups><matchup><week>{w}</week><week_start>{a}</week_start><week_end>{b}</week_end>"
        f"<status>{status}</status><stat_winners>{win(5, 1)}{win(12, 1)}{win(19, None)}{win(17, 2)}</stat_winners>"
        f"<teams>{side('Me', '36/91', 120, 7, 30)}{side('Rival', '-/-', '', 0, 33)}</teams></matchup></matchups></scoreboard></league>")
    tx = lambda ts, typ, status, players: (f"<transaction><type>{typ}</type><status>{status}</status><timestamp>{ts}"
                                          f"</timestamp><players>{players}</players></transaction>")
    td = lambda name, typ, **k: f"<player><name><full>{name}</full></name><transaction_data><type>{typ}</type>" + "".join(
        f"<{a}>{v}</{a}>" for a, v in k.items()) + "</transaction_data></player>"
    stat = lambda i, d, only="0": f"<stat><stat_id>{i}</stat_id><enabled>1</enabled><display_name>{d}</display_name>" \
                                  f"<is_only_display_stat>{only}</is_only_display_stat></stat>"
    rp = lambda p, c: f"<roster_position><position>{p}</position><count>{c}</count></roster_position>"
    L = "league/466.l.1"
    xml = {
        "game/nba": "<game><game_key>466</game_key></game>",
        f"{L}/settings": "<league><name>mchc fantasy</name><start_week>1</start_week><current_week>2</current_week><end_week>3</end_week><settings>"
                         "<scoring_type>head</scoring_type><max_weekly_adds>4</max_weekly_adds><trade_end_date>2027-03-04</trade_end_date><uses_playoff>1</uses_playoff>"
                         "<playoff_start_week>3</playoff_start_week><num_playoff_teams>2</num_playoff_teams><roster_positions>"
                         + rp("PG", 1) + rp("C", 2) + rp("Util", 1) + rp("BN", 2) + rp("IL", 1) + rp("IL+", 1) + rp("NA", 1)
                         + "</roster_positions><stat_categories><stats>" + stat(9004003, "FGM/A", "1") + stat(5, "FG%")
                         + stat(12, "PTS") + stat(19, "ST") + stat(17, "TO") + "</stats></stat_categories></settings></league>",
        f"{L}/players;sort=AR;sort_type=average_season;start=0;count=25;out=percent_owned,percent_started,ownership,ranks": "<league><players>"
            + pl("466.p.1", "Ivica Zubac", "IND", "C", "<percent_owned><coverage_type>week</coverage_type><week>6</week>"
                 "<value>94</value><delta>-3</delta></percent_owned><percent_started><coverage_type>date</coverage_type>"
                 "<date>2026-11-23</date><value>89</value><delta>11</delta></percent_started>"
                 "<ownership><ownership_type>team</ownership_type></ownership>")
            + pl("466.p.2", "Kris Dunn", "LAC", "PG,SG", "<percent_owned><value>26</value></percent_owned>"
                 "<player_ranks><player_rank><rank_type>OR</rank_type><rank_value>140</rank_value></player_rank>"
                 "<player_rank><rank_type>S</rank_type><rank_value>9</rank_value></player_rank></player_ranks>"
                 "<ownership><ownership_type>freeagents</ownership_type></ownership>")
            + pl("466.p.3", "Sam Hauser", "BOS", "SF", "<percent_owned><value>12</value></percent_owned>"
                 "<ownership><ownership_type>waivers</ownership_type><waiver_date>2026-11-25</waiver_date></ownership>")
            + pl("466.p.4", "Cut Guy", "MIA", "SF,PF", "<percent_owned><value>30</value></percent_owned>"
                 "<ownership><ownership_type>team</ownership_type></ownership>")  # dropped since the (hour-old) page
            + "</players></league>",
        f"{L}/teams/roster": "<league><teams>"
            + team("Me", 1, 2, 3, pl("466.p.1", "Ivica Zubac", "IND", "C", "<status>O</status><selected_position>"
                                     "<position>IL</position></selected_position><eligible_positions><position>C</position>"
                                     "<position>Util</position><position>IL</position></eligible_positions>"))
            + team("Rival", 0, 0, 1, pl("466.p.9", "Deep Bench", "GS", "PF", "<status>GTD</status><selected_position>"
                                        "<position>BN</position></selected_position>"))
            + "</teams></league>",
        f"{L}/standings": "<league><standings><teams><team><name>Me</name><team_standings><rank>1</rank><outcome_totals>"
                          "<wins>20</wins><losses>15</losses><ties>1</ties></outcome_totals></team_standings></team><team>"
                          "<name>Rival</name><team_standings><rank/><outcome_totals><wins>0</wins><losses>0</losses><ties>0"
                          "</ties></outcome_totals></team_standings></team></teams></standings></league>",
        f"{L}/scoreboard": board(2, "2026-11-30", "2026-12-13"),
        f"{L}/scoreboard;week=1": board(1, "2026-11-23", "2026-11-29", "postevent"),
        f"{L}/scoreboard;week=2": board(2, "2026-11-30", "2026-12-13"),
        "game/466/game_weeks": "<game><game_weeks><game_week><week>1</week><start>2026-11-23</start><end>2026-11-29</end>"
                               "</game_week><game_week><week>3</week><start>2026-12-14</start><end>2026-12-20</end></game_week>"
                               "</game_weeks></game>",
        f"{L}/transactions;count=50": "<league><transactions>"
            + tx(1763851800, "add/drop", "successful", td("Obi Toppin", "add", source_type="freeagents",
                 destination_team_name="Rival") + td("Jordan Goodwin", "drop", source_team_name="Rival"))
            + tx(1763851700, "add", "successful", td("Sam Hauser", "add", source_type="waivers", destination_team_name="Me"))
            + tx(1763851600, "drop", "successful", td("Keegan Murray", "drop", source_team_name="Me"))
            + tx(1763851500, "trade", "vetoed", td("A", "trade", source_team_name="Me", destination_team_name="Rival"))
            + tx(1763851400, "trade", "successful", td("Chet Holmgren", "trade", source_team_name="Me", destination_team_name="Rival")
                 + td("Paul Reed", "trade", source_team_name="Me", destination_team_name="Rival")
                 + td("Jayson Tatum", "trade", source_team_name="Rival", destination_team_name="Me"))
            + "</transactions></league>",
        f"{L}/transactions;types=trade": "<league><transactions><transaction><transaction_key>466.l.1.tr.7</transaction_key>"
            "<type>trade</type><status>vetoed</status><timestamp>1763851500</timestamp><trader_team_name>Me"
            "</trader_team_name><tradee_team_name>Rival</tradee_team_name><players>"
            + td("A", "trade", source_team_name="Me", destination_team_name="Rival")
            + td("B", "trade", source_team_name="Rival", destination_team_name="Me") + "</players></transaction></transactions></league>",
        f"{L}/transactions;types=pending_trade;team_key=466.l.1.t.1": "<league><transactions><transaction><transaction_key>"
            "466.l.1.pt.9</transaction_key><type>pending_trade</type><status>proposed</status><trader_team_name>Rival"
            "</trader_team_name><tradee_team_name>Me</tradee_team_name><trade_proposed_time>1763851900</trade_proposed_time>"
            "<players>" + td("Deep Bench", "pending_trade", source_team_name="Rival", destination_team_name="Me")
            + td("Ivica Zubac", "pending_trade", source_team_name="Me", destination_team_name="Rival")
            + "</players></transaction></transactions></league>",
        # Q35: your claims still pending: the day it clears on the claim, or else his own on the free-agent list
        f"{L}/transactions;types=waiver;team_key=466.l.1.t.1": "<league><transactions><transaction><type>add/drop</type>"
            "<status>pending</status><waiver_date>2026-11-25</waiver_date><waiver_priority>2</waiver_priority><players>"
            + td("Sam Hauser", "add", source_type="waivers", destination_team_key="466.l.1.t.1")
            + td("Ivica Zubac", "drop", source_team_key="466.l.1.t.1") + "</players></transaction>"
            + tx(1763851950, "add", "pending", td("Sam Hauser", "add", source_type="waivers")) + "</transactions></league>",
        f"{L}/draftresults/players": "<league><draft_results><draft_result><pick>1</pick><round>1</round><players>"
            "<player><name><full>Ivica Zubac</full></name></player></players></draft_result><draft_result><pick>2</pick>"
            "</draft_result></draft_results></league>"}
    calls = []

    def get(path):  # called from pull()'s threads (Y2)
        calls.append(path)
        empty = "<league><players></players></league>" if ";sort=AR;" in path else None  # past the last ranked player
        root = ElementTree.fromstring(f"<fantasy_content {ns}>{xml.get(path, empty) if empty else xml[path]}</fantasy_content>")
        for e in root.iter():
            e.tag = e.tag.rpartition("}")[2]
        return root
    import tempfile
    old = yahoo._last_snapshot, yahoo._tipped, yahoo.OUT, yahoo.RANKS
    yahoo._last_snapshot = lambda: {"players": [{"name": "Ivica Zubac", "rank": {"pre": 53, "cur": 189}}],
                                    "projections": {"Ivica Zubac": {"PTS": 15.0}}}
    tmp = tempfile.TemporaryDirectory()
    yahoo._tipped, yahoo.OUT, yahoo.RANKS = lambda now: {}, model.Path("/nonexistent/league.json"), model.Path(tmp.name) / "ranks.json"
    ranks = lambda: sum(";sort=AR;" in c for c in calls)
    try:
        got = yahoo.pull("1", get=get)
        assert ranks() == 20 and yahoo.TOOK[1] == len(calls) == len(set(calls)), calls  # each path once
        assert f"{L}/scoreboard;week=1" in calls and f"{L}/scoreboard;week=3" not in calls  # playoffs: no pairs yet
        # Y2: within the hour the rank pages come from RANKS (the same players), with last week's results and the
        # season's pairings kept from league.json: 11 calls in place of 34 (Q35's pending claims one of them); fresh (the Refresh button) asks Yahoo again
        yahoo.OUT = model.Path(tmp.name) / "league.json"
        yahoo.OUT.write_text(model.json.dumps({k: got[k] for k in ("schedule", "results")}))
        calls.clear()
        again = yahoo.pull("1", get=get)
        assert ranks() == 0 and len(calls) == 11 and again["free_agents"] == got["free_agents"] and again["results"] == got["results"], calls
        assert again["teams"] == got["teams"] and again["schedule"] == got["schedule"]
        calls.clear()
        yahoo.pull("1", get=get, fresh=True)
        assert ranks() == 20 and f"{L}/scoreboard;week=1" not in calls and f"{L}/scoreboard;week=2" in calls
        # Dec 29: the playoffs moved up a week, so week 3's saved pairings go; the day's first pull asks for the weeks
        # still to play again (a commissioner can redo them), and a new setting or pairing alone is news
        moved_po = [{**w, "matchups": [["Me", "Rival"]]} for w in got["schedule"]]
        yahoo.OUT.write_text(model.json.dumps({"schedule": moved_po, "results": got["results"]}))
        calls.clear()
        assert yahoo.pull("1", get=get)["schedule"][2]["matchups"] == [] and f"{L}/scoreboard;week=2" not in calls  # same day
        import os
        os.utime(yahoo.OUT, (0, 0))
        calls.clear()
        assert yahoo.pull("1", get=get)["schedule"] == got["schedule"] and got["schedule"][2]["matchups"] == []
        assert f"{L}/scoreboard;week=2" in calls and f"{L}/scoreboard;week=1" not in calls
        assert yahoo.NEWS({**got, "schedule": moved_po}) != yahoo.NEWS(got) != yahoo.NEWS({**got, "settings": {}})
        # Y4: a cache saved before percent_started was asked for is asked again, not read as missing it
        c = model.json.loads(yahoo.RANKS.read_text())
        yahoo.RANKS.write_text(model.json.dumps({**c, "out": "percent_owned,ownership,ranks"}))
        calls.clear()
        yahoo.pull("1", get=get)
        assert ranks() == 20
    finally:
        yahoo._last_snapshot, yahoo._tipped, yahoo.OUT, yahoo.RANKS = old
        tmp.cleanup()
    # last week's final (Q33's results): categories each team won by Yahoo's stat_winners, a tie nobody's
    assert got["results"] == [{"week": 1, "teams": ["Me", "Rival"], "score": [2, 1],
                               "totals": {"Me": {"FGM": 36.0, "FGA": 91.0, "PTS": 120.0}, "Rival": {"FGM": 0.0, "FGA": 0.0, "PTS": 0.0}}}], got["results"]
    assert got["settings"] == {"roster": 6, "starters": 4, "slots": ["PG", "C", "C", "Util"], "il": 2, "mode": "9cat",
                               "cats": ["FG%", "PTS", "STL", "TOV"], "points": None, "scoring": "categories", "max_adds": 4,
                               "playoff_teams": 2, "playoff_weeks": [3], "trade_end": "2027-03-04"}, got["settings"]
    assert got["me"] == "Me" and got["name"] == "mchc fantasy" and got["waiver_order"] == ["Rival", "Me"]
    assert got["teams"]["Me"] == [{"name": "Ivica Zubac", "nba": "IND", "pos": "C", "status": "O", "slot": "IL", "il": True,
                                   "rank": {"pre": 53, "cur": 1}, "owned": 94, "owned_delta": -3, "started": 89,
                                   "started_delta": 11}], got["teams"]["Me"]
    assert got["teams"]["Rival"] == [{"name": "Deep Bench", "nba": "GS", "pos": "PF", "status": "GTD", "slot": "BN", "il": False}]
    assert got["adds"] == {"Me": 2, "Rival": 0} and got["records"]["Me"] == {"w": 20, "l": 15, "t": 1, "rank": 1}
    assert got["trades"] == [  # the season's trades, then the offers to or from you still waiting
        {"key": "466.l.1.tr.7", "status": "vetoed", "from": "Me", "to": "Rival", "give": ["A"], "get": ["B"], "ts": 1763851500},
        {"key": "466.l.1.pt.9", "status": "proposed", "from": "Rival", "to": "Me", "give": ["Deep Bench"],
         "get": ["Ivica Zubac"], "ts": 1763851900}], got["trades"]
    assert got["draft"] == {"Ivica Zubac": 1}, got["draft"]
    assert got["claims"] == [{"add": "Sam Hauser", "drop": "Ivica Zubac", "clears": "2026-11-25", "priority": 2},
                             {"add": "Sam Hauser", "drop": None, "clears": "2026-11-25"}], got["claims"]
    # a close spelling keeps its first letter: Dane Goodwin isn't Jordan Goodwin (Nov 23), Jaylen still finds Jalen
    assert model.match("Dane Goodwin", ["jordan goodwin"]) is None and model.match("Jaylen Brunson", ["jalen brunson"]) == "jalen brunson"  # a pick with no player (not made yet) is left out
    # this week's matchup (week_of): always Yahoo's opponent (Dec 28: one picked in the app stayed all week)
    pair = lambda a, b, x, y: {"teams": [a, b], "totals": {a: {"PTS": x}, b: {"PTS": y}}, "games": {a: {"played": 1, "left": 2}, b: {"played": 3, "left": 4}}}
    g = {"teams": {"Me": [], "Rival": [], "C": [], "D": []}, "week": {"week": 2, "start": "2026-11-30", "end": "2026-12-06"},
         "matchups": [pair("Me", "Rival", 10, 20), pair("C", "D", 30, 40)], "from": "2026-12-01"}
    sched = [{"week": 2, "start": "2026-11-30", "end": "2026-12-13", "matchups": []}]  # a 14-day week
    w = yahoo.week_of(g, sched, "Me")
    assert w == {"opponent": "Rival", "week_start": "2026-11-30", "week_end": "2026-12-13", "from": "2026-12-01",
                 "totals": {"Me": {"PTS": 10}, "Rival": {"PTS": 20}},
                 "games": {"Me": {"played": 1, "left": 2}, "Rival": {"played": 3, "left": 4}}}, w
    assert yahoo.week_of(g, sched, "C")["opponent"] == "D"
    # the history reads an API pull's day file (Nov 23: it read text snapshots only, so the record stopped): its week
    # from the matchup's dates on the season schedule, `from` from the matchup
    with tempfile.TemporaryDirectory() as d:
        f = model.Path(d) / "yahoo-2026-12-01.json"
        f.write_text(model.json.dumps({"pulled": "2026-12-01T09:00", "teams": {}, "schedule": sched,
                                 "matchup": {**yahoo.week_of(g, sched, "Me")}}))
        s = model.read_snap(f)
        assert s["week"] == {"week": 2, "start": "2026-11-30", "end": "2026-12-13"} and s["from"] == "2026-12-01" and s["results"] == []
    # app.live()'s 15-minute pulls rebuild only on news: roster % and rank move all day and aren't news, a slot is
    moved = lambda **k: {**got, "teams": {**got["teams"], "Me": [{**got["teams"]["Me"][0], **k}]}}
    assert yahoo.NEWS(moved(owned=60, started=5, started_delta=-80, rank={"pre": 53, "cur": 9})) == yahoo.NEWS(got) != yahoo.NEWS(moved(slot="C"))
    # Y4: Yahoo-wide roster and start % reach every player row (Waivers, Hot & cold) as they came, nothing more
    lg, _, _ = league()
    k = lg.fa[0]
    lg.meta.setdefault(k, {}).update(owned=40, owned_delta=12, started=30, started_delta=-5)
    assert {f: lg.player(k).get(f) for f in model.YAHOO_PCT} == {"owned": 40, "owned_delta": 12, "started": 30, "started_delta": -5}
    assert got["records"]["Rival"]["rank"] == 0  # no rank yet
    # a player the last snapshot never listed still gets Yahoo's preseason rank: its OR rank, not the season's S
    assert got["free_agents"][0]["rank"] == {"pre": 140, "cur": 2}, got["free_agents"][0]
    assert [(p["name"], p.get("waiver"), p["owned"]) for p in got["free_agents"]] == [("Kris Dunn", None, 26),
                                                                                      ("Sam Hauser", "Nov 25", 12), ("Cut Guy", None, 30)]
    assert got["free_agents"][-1]["pos"] == "SF,PF"  # Y3: one dropped since the page keeps Yahoo's positions
    assert got["week"] == {"week": 2, "start": "2026-11-30", "end": "2026-12-13"}
    m = got["matchups"][0]
    assert m["totals"]["Me"] == {"FGM": 36.0, "FGA": 91.0, "PTS": 120.0} and m["totals"]["Rival"] == {"FGM": 0.0, "FGA": 0.0, "PTS": 0.0}
    assert m["games"]["Me"] == {"played": 8, "left": 30}
    assert [(w["week"], w["start"], w["end"], w["matchups"]) for w in got["schedule"]] == [
        (1, "2026-11-23", "2026-11-29", [["Me", "Rival"]]), (2, "2026-11-30", "2026-12-13", [["Me", "Rival"]]),
        (3, "2026-12-14", "2026-12-20", [])]
    assert yahoo.schedule_ok(got["schedule"], got["teams"])
    assert [(t["team"], t["type"], t["player"], t.get("dropped")) for t in got["transactions"]] == [
        ("Rival", "add", "Obi Toppin", "Jordan Goodwin"), ("Me", "waiver claim", "Sam Hauser", None),
        ("Me", "drop", "Keegan Murray", None),
        ("Me", "trade", "sent Chet Holmgren + Paul Reed to Rival (received Jayson Tatum)", None),
        ("Rival", "trade", "sent Jayson Tatum to Me (received Chet Holmgren + Paul Reed)", None)]
    assert model.re.fullmatch(r"[A-Z][a-z]{2} \d+ \d+:\d\d[ap]m", got["transactions"][0]["when"])  # what _txday reads
    assert got["projections"] == {"Ivica Zubac": {"PTS": 15.0}}
    today = model.date.today().isoformat()  # today still counts, its tipped games held (none tipped here)
    assert got["from"] == today and got["held"] == {"day": today, "teams": [], "left": {}}, (got["from"], got.get("held"))
    assert set(got) >= set(yahoo.parse_text("")) - {"rules"}  # every key a snapshot file gives, but its settings lines


def test_recap():
    """Q33: recap() and the season record on a synthetic two-week history: week 1 won 6-3 at a 70% call (Yahoo's score
    listed, the same), week 2 lost 4-5 at 40% against the same team renamed, with an add and box scores; and
    parse_text() reading the snapshot's final scores."""
    lg, _, _ = league()
    tot = lambda **k: {**dict(FGM=100, FGA=200, FTM=40, FTA=50, FG3M=30, PTS=300, REB=150, AST=80, STL=20, BLK=10, TOV=40), **k}
    me, them = [f"Player {i}" for i in range(150, 200, 4)], [f"Player {i}" for i in range(151, 200, 4)]
    proj = {"Player 150": {"g": 3, **{c: 10.0 for c in model.RAW}}, "Player 154": {"g": 3, **{c: 10.0 for c in model.RAW}}}
    row = lambda day, wk, start, end, teams, rosters, win, **k: {
        "day": day, "file": f"s-{day}.txt", "pulled": day + "T09:30:00-07:00", "from": day, "week": wk, "start": start, "end": end,
        "me": "Me", "opponent": teams[0], "season": 55.0 + wk, "rank": 2, "playoffs": 80.0 + wk, "title": 10.0 + wk, "adds": 0,
        "pairs": [{"teams": teams, "win": win, "odds": {c: 60.0 for c in model.CATS}}],
        "players": proj, "rosters": rosters, "results": [], "moves": [], **k}
    rows = [row("2026-11-02", 1, "2026-11-02", "2026-11-08", ["Me", "Them"], {"Me": me, "Them": them}, 70.0),
            {"final": 1, "start": "2026-11-02", "end": "2026-11-08", "file": "s-2026-11-02.txt",
             "totals": {"Me": tot(), "Them": tot(FGM=90, FTM=35, FG3M=25, PTS=280, REB=160, AST=70, STL=25, BLK=15, TOV=50)}},
            row("2026-11-09", 2, "2026-11-09", "2026-11-15", ["Rivals", "Me"], {"Me": me, "Rivals": them}, 60.0,
                results=[{"week": 1, "teams": ["Me", "Rivals"], "score": [6, 3]}],
                moves=[{"day": "2026-11-10", "late": False, "team": "Me", "type": "add", "player": "Player 120", "dropped": "Player 154"}]),
            {"final": 2, "start": "2026-11-09", "end": "2026-11-15", "file": "s-2026-11-09.txt",
             "totals": {"Me": tot(), "Rivals": tot(FGM=110, FTM=45, FG3M=35, PTS=320, REB=140, AST=90, STL=15, BLK=5, TOV=45)}}]
    box = lambda n, d, pts: {"key": model.norm(n), "GAME_DATE": model.pd.Timestamp(d), **{c: 10.0 for c in model.RAW}, "PTS": pts}
    lg.logs = model.pd.DataFrame([box("Player 150", d, 20.0) for d in ("2026-11-03", "2026-11-05", "2026-11-07")]
                                 + [box("Player 154", "2026-11-04", 0.0)]
                                 + [box("Player 154", "2026-11-09", 10.0), box("Player 154", "2026-11-11", 10.0)]  # after his drop
                                 + [box("Player 120", d, 15.0) for d in ("2026-11-10", "2026-11-12")])
    r = lg.recap(1, rows)
    assert r["text"] == "Called 70%, won 6–3" and r["score"] == [6, 3, 0] and r["yahoo"] and r["checked"]
    assert r["call"] == {"day": "2026-11-02", "from": "2026-11-02", "win": 70.0, "score": [5.4, 3.6]}
    assert [x["cat"] for x in r["cats"] if x["result"] == "lost"] == r["upsets"] == ["REB", "STL", "BLK"]  # all called 60%
    assert next(x for x in r["cats"] if x["cat"] == "FG%")["you"] == 50.0 and r["opponent"] == "Them"
    # his three 20-point games against 10 called: +10 of the team's 20 PTS, the rest as called; the other one 1 game of 3
    p150, p154 = r["players"]
    assert p150["name"] == "Player 150" and p150["games"] == [3, 3.0] and p150["line"]["PTS"] == [60.0, 10.0]
    assert p150["net"] > 0 > p154["net"] and r["carried"] == ["Player 150"] and r["let_down"] == ["Player 154"]
    # week 2 (the last one): the same team under its new name, no Yahoo score, the add's games while he was yours
    w = lg.recap(rows=rows)
    assert w["week"] == 2 and w["opponent"] == "Rivals" and w["text"] == "Called 40%, lost 4–5" and not w["yahoo"]
    assert w["adds"] == [{"name": "Player 120", "day": "2026-11-10", "dropped": "Player 154", "until": None, "games": 2,
                          "line": {"FG3M": 20.0, "PTS": 30.0, "REB": 20.0, "AST": 20.0, "STL": 20.0, "BLK": 20.0, "TOV": 20.0},
                          "FG%": 100.0, "FT%": 100.0}]
    assert next(x for x in w["players"] if x["name"] == "Player 154")["games"][0] == 1  # dropped the 10th: his 9th only
    assert [x["text"] for x in w["weeks"]] == ["Called 70%, won 6–3", "Called 40%, lost 4–5"]
    # the record: both favourites won (Me at 70%, Rivals at 60%); 18 category calls, each 60% for the first team
    m, c = w["record"]["matchups"], w["record"]["cats"]
    assert (m["n"], m["won"], [b["bin"] for b in m["bins"]]) == (2, 2.0, ["60–70%", "70–80%"])
    assert (c["n"], c["won"], c["expected"]) == (18, 11.0, 10.8)
    assert [t["playoffs"] for t in w["trend"]] == [81.0, 82.0]
    for bad in (3, 0):
        try:
            lg.recap(bad, rows)
            assert False, bad
        except KeyError:
            pass
    assert lg.recap(rows=[])["week"] is None
    # the snapshot's "WEEK N FINAL RESULTS" block (Part 6)
    txt = ("PART 1 - ALL 12 TEAM ROSTERS\n1. Me  (6-3-0, 1st place)\n2. Them  (3-6-0, 2nd place)\n"
           "PART 6 - THIS WEEK'S MATCHUPS (week 2, Nov 9 - Nov 15)\nWEEK 1 FINAL RESULTS (Nov 2 - Nov 8, all games complete):\n"
           "  Me 6 - them 3\n\nMe vs Them\n")
    assert yahoo.parse_text(txt)["results"] == [{"week": 1, "teams": ["Me", "them"], "score": [6, 3]}]


def test_habits():
    """Y5: model.habits() on two days of lineups and box scores (a team's banked / best lineup starts, shrunk toward
    the league's, over it; an unset day left out; the league's names by roster), and yahoo.lineups() on canned XML
    (one call a day for every team, only days not in the file asked again, the add / drop log)."""
    days = {"2026-11-01": {"Lazy": [["A B", "X", "PG", "BN"], ["C D", "X", "C", "C"], ["G H", "X", "PG", "PG"], ["I J", "X", "SF", "IL"]],
                           "Sharp": [["E F", "Y", "PG", "PG"], ["K L", "Y", "C", "BN"]]},
            "2026-11-02": {"Lazy": [["A B", "X", "PG", "BN"], ["C D", "X", "C", "BN"]],  # unset: nobody starts
                           "Sharp": [["E F", "Y", "PG", "PG"], ["K L", "Y", "C", "C"]]},
            "2026-11-03": {"Lazy": [["A B", "X", "PG", "PG"]], "Sharp": [["E F", "Y", "PG", "PG"]]}}  # no games: out
    logs = pd.DataFrame({"GAME_DATE": pd.to_datetime(["2026-11-01"] * 4 + ["2026-11-02"] * 4),
                         "key": ["a b", "c d", "e f", "i j", "a b", "c d", "e f", "k l"]})
    slots = ["PG", "C"]
    h = model.habits(days, logs, slots, k=0)
    # Lazy, Nov 1: A B played on the bench while G H (who didn't) held PG: 1 banked of 2 (I J is in an IL slot);
    # Nov 2 unset. Sharp: 1 of 1, then 2 of 2. League 4 of 5
    assert h["Lazy"] == {"f": 0.5 / 0.8, "eff": 0.5, "league": 0.8, "days": 1} and h["Sharp"]["f"] == 1 / 0.8 and h["Sharp"]["days"] == 2
    s = model.habits(days, logs, slots, k=5)["Lazy"]["f"]
    assert abs(s - (1 + 5 * 0.8) / (2 + 5) / 0.8) < 1e-12 and 0.5 / 0.8 < s < 1  # shrunk toward the league
    assert model.habits(days, logs, slots, until="2026-11-01", k=0)["Sharp"]["days"] == 1  # until: the last day counted
    assert model.habits(days, logs, slots, {"My lazy": ["a b", "g h"], "Other": ["e f"]}, k=0) == {"My lazy": h["Lazy"], "Other": h["Sharp"]}
    assert model.habits({}, logs, slots) == {} and model.habits(days, None, slots) == {}
    # yahoo.lineups() on canned XML
    from xml.etree import ElementTree
    import tempfile
    L = "league/466.l.1"
    pl = lambda n, slot: (f"<player><name><full>{n}</full></name><editorial_team_abbr>bos</editorial_team_abbr>"
                          f"<display_position>PG,SG</display_position><selected_position><position>{slot}</position>"
                          "</selected_position></player>")
    td = lambda n, typ, **k: f"<player><name><full>{n}</full></name><transaction_data><type>{typ}</type>" + "".join(
        f"<{a}>{v}</{a}>" for a, v in k.items()) + "</transaction_data></player>"
    tx = lambda ts, status, ps: f"<transaction><status>{status}</status><timestamp>{ts}</timestamp><players>{ps}</players></transaction>"
    xml = {"game/nba": "<game><game_key>466</game_key></game>",
           "league/466.l.1": "<league><league_key>466.l.1</league_key><start_date>2026-11-01</start_date></league>",
           f"{L}/transactions;types=add,drop;start=0;count=100": "<league><transactions>"
           + tx(1793000000, "successful", td("Obi Toppin", "add", source_type="waivers", destination_team_name="Me")
                + td("Al Horford", "drop", source_team_name="Me"))
           + tx(1792900000, "successful", td("Cut Guy", "drop", source_team_name="Rival"))
           + tx(1792800000, "failed", td("Nope", "add", destination_team_name="Me")) + "</transactions></league>"}
    for d in ("2026-11-01", "2026-11-02", "2026-11-03"):
        xml[f"{L}/teams/roster;date={d}"] = (f"<league><teams><team><name>Me</name><roster><players>{pl('A B', 'PG')}{pl('C D', 'BN')}"
                                             f"</players></roster></team><team><name>Rival</name><roster><players>{pl('E F', 'IL')}"
                                             "</players></roster></team></teams></league>")
    calls = []

    def get(path):
        calls.append(path)
        root = ElementTree.fromstring(f"<fantasy_content>{xml[path]}</fantasy_content>")
        return root
    old, tmp = yahoo.LINEUPS, tempfile.TemporaryDirectory()
    yahoo.LINEUPS = model.Path(tmp.name) / "lineups.json"
    try:
        c = yahoo.lineups("1", get=get, until=model.date(2026, 11, 2))
        assert sorted(c["days"]) == ["2026-11-01", "2026-11-02"] and sum("teams/roster" in x for x in calls) == 2
        assert c["days"]["2026-11-01"] == {"Me": [["A B", "BOS", "PG,SG", "PG"], ["C D", "BOS", "PG,SG", "BN"]],
                                           "Rival": [["E F", "BOS", "PG,SG", "IL"]]}
        assert c["moves"] == [{"ts": 1793000000, "add": "Obi Toppin", "drop": "Al Horford", "team": "Me", "waiver": True},
                              {"ts": 1792900000, "add": None, "drop": "Cut Guy", "team": "Rival", "waiver": False}], c["moves"]
        calls.clear()
        c = yahoo.lineups("1", get=get, until=model.date(2026, 11, 3))  # a day later: only the new day
        assert [x for x in calls if "teams/roster" in x] == [f"{L}/teams/roster;date=2026-11-03"] and len(c["days"]) == 3
        assert model.json.loads(yahoo.LINEUPS.read_text())["days"] == c["days"]
    finally:
        yahoo.LINEUPS = old
        tmp.cleanup()


def test_checks():
    """A9a: the load checks pass on the synthetic league and each one fails when its rule breaks (Nov 25: a pending
    claim made a 14th active player on 13 spots and nothing flagged it)."""
    lg, base, cur = league()
    got = lambda l, *a: {c["check"]: c["ok"] for c in l.checks(*a)}
    assert set(got(lg).values()) <= {True, None} and not [p for p in lg.roster_check()["problems"] if p["kind"] == "data"]
    s, day = lg.snap, model.date(2026, 11, 25)
    me = [{**p, "slot": "BN"} for p in s["teams"]["Me"]]
    bad = model.League({**s, "teams": {**s["teams"], "Me": me + [{"name": "Player 140", "slot": "BN"}]}}, base, cur)
    assert got(bad) == {**got(lg), "roster": False}
    assert any("14 active players for 13" in p["text"] for p in bad.roster_check()["problems"] if p["kind"] == "data")
    assert got(model.League({**s, "teams": {**s["teams"], "Me": me[:12] + [{"name": "Player 151"}]}}, base, cur))["owners"] is False
    assert got(model.League({**s, "teams": {**s["teams"], "Me": me + [{"name": "Nobody Atall"}]}}, base, cur))["found"] is False
    tx = [{"when": "Nov 24 3:55am", "team": "Them", "type": "add", "player": f"Player {i}"} for i in (100, 101)]
    adds = lambda n: got(model.League({**s, "transactions": tx, "settings": {**s["settings"], "max_adds": n}}, base, cur, today=day))
    assert adds(2)["adds"] and adds(1)["adds"] is False
    wk = lambda a, b: {"start": a, "end": b, "matchups": [["Me", "Them"]]}
    rec = lambda w: got(model.League({**s, "schedule": [wk("2026-11-16", "2026-11-22"), wk("2026-11-23", "2026-11-29")],
                                      "records": {"Me": {"w": w, "l": 3, "t": 0}, "Them": {"w": 3, "l": 6, "t": 0}}}, base, cur, today=day))
    assert rec(6)["records"] and rec(5)["records"] is False
    # games and totals, on a pull made Wednesday: Me's 13 play Tuesday (10 of them start, Yahoo's lineups), Thursday
    # and Friday; Them's 13 too. Yahoo's games left: 10 a day for both
    ks = [lg.find(p["name"]) for p in s["teams"]["Me"]]
    logs = pd.DataFrame([{"key": k, "PLAYER_NAME": lg.p.at[k, "PLAYER_NAME"], "TEAM_ABBREVIATION": "XXX", "GAME_ID": 1,
                          "GAME_DATE": pd.Timestamp("2026-11-24"), "MIN": 30, **dict.fromkeys(model.RAW, 2.0)} for k in ks])
    days = {"2026-11-23": {"Me": [], "Them": []},
            "2026-11-24": {"Me": [[p["name"], "XXX", "", "Util" if i < 10 else "BN"] for i, p in enumerate(s["teams"]["Me"])], "Them": []}}
    def live(me_left=20, pts=20.0):
        tot = {"Me": {**dict.fromkeys(model.RAW, 20.0), "PTS": pts}, "Them": dict.fromkeys(model.RAW, 0.0)}
        snap = {**s, "matchup": {"opponent": "Them", "week_start": "2026-11-23", "week_end": "2026-11-29", "from": day.isoformat(), "totals": tot},
                "matchups": [{"teams": ["Me", "Them"], "totals": tot, "games": {"Me": {"played": 10, "left": me_left}, "Them": {"played": 0, "left": 20}}}]}
        return got(model.League(snap, base, cur, sched={"XXX": ["2026-11-24", "2026-11-26", "2026-11-27"]}, logs=logs, today=day), snap, days)
    assert live() == {**live(), "games": True, "totals": True} and live(19)["games"]  # Yahoo's lineup can count fewer
    assert live(21)["games"] is False and live(pts=23.0)["totals"] and live(pts=24.0)["totals"] is False  # PTS: within 3


def test_covers():
    """M31: model.covers() on three days of lineups and box scores (a missed game covered by an IL move with the
    active spots full or by a full lineup anyway; one who hadn't played yet left out; shrunk toward FILL; the league's
    names by roster), and each team's season numbers at its own rate: a team at FILL is today's league exactly, a
    team's totals move by its rate over FILL x its active players' missed games at the waiver line (average week and
    schedule week), and trade() and search() still agree, IL slots and open spots included."""
    teams = {"Parker": [["A B", "X", "PG", "PG"], ["C D", "X", "C", "C"], ["E F", "X", "C", "IL"]],
             "Lax": [["G H", "Y", "PG", "PG"], ["I J", "Y", "C", "C"], ["K L", "Y", "C", "BN"], ["M N", "Y", "PG", "BN"]]}
    days = dict.fromkeys(("2026-11-01", "2026-11-02", "2026-11-03"), teams)
    who = {"2026-11-01": "ab cd ef gh ij kl", "2026-11-02": "ab cd ij kl", "2026-11-03": "cd kl"}  # who played (M N never)
    logs = pd.DataFrame([{"GAME_DATE": pd.Timestamp(d), "key": f"{p[0]} {p[1]}", "TEAM_ABBREVIATION": "X" if p < "g" else "Y"}
                         for d, ps in who.items() for p in ps.split()])
    st = {"roster": 2, "slots": ["PG", "C"]}
    m = model.missed(days, logs, st)
    # Nov 2: E F parked with both active spots playing (covered), G H out on a day I J and K L fill the lineup
    # (covered); Nov 3: A B out with only C D playing, E F parked again (his 2nd straight), G H and I J out with only K L
    assert len(m) == 6 and m.covered.sum() == 3 and m.il.sum() == 2 and m.full.sum() == 1 and m.run.max() == 2
    c = model.covers(days, logs, st, k=0)
    assert c == {"Parker": {"f": 2 / 3, "covered": 2, "games": 3}, "Lax": {"f": 1 / 3, "covered": 1, "games": 3}}
    assert model.covers(days, logs, st)["Lax"]["f"] == (1 + model.COVER_K * model.FILL) / (3 + model.COVER_K)
    assert model.covers(days, logs, st, until="2026-11-02", k=0)["Lax"] == {"f": 1.0, "covered": 1, "games": 1}
    assert model.covers(days, logs, st, {"Mine": ["a b", "e f"], "Other": ["i j"]}, k=0) == {"Mine": c["Parker"], "Other": c["Lax"]}
    assert model.covers({}, logs, st) == {} and model.covers(days, None, st) == {}

    lg, base, cur = league()
    hurt = model.keyed(pd.DataFrame([line("Hurt Guy", 196), line("Sore Guy", 193)]))
    snap = {**lg.snap, "settings": {**lg.snap["settings"], "il": 2}, "teams": {
        "Me": lg.snap["teams"]["Me"] + [{"name": "Hurt Guy", "pos": "", "status": "O", "slot": "IL"}],
        "Them": lg.snap["teams"]["Them"][:-1] + [{"name": "Sore Guy", "pos": "", "status": "O", "slot": "BN"}]}}
    sched = {"XXX": ["2026-11-03", "2026-11-05", "2026-11-07"], "ZZZ": ["2027-04-11"]}  # ZZZ: the season runs on, so no week here is a late one (LATE)
    mk = lambda cover: model.League(snap, pd.concat([base, hurt]), pd.concat([cur, hurt.assign(GP=5)]),
                                    today=model.date(2026, 11, 2), sched=sched, cover=cover)
    lg0, half, lg = mk(None), mk({"Me": {"f": model.FILL}, "Them": {"f": model.FILL}}), mk({"Me": {"f": 0.9, "covered": 9, "games": 10}, "Them": {"f": 0.1, "covered": 0, "games": 5}})
    deals = [(["Player 194"], ["Player 195"]), (["Player 150"], ["Sore Guy"]), (["Hurt Guy"], ["Player 195"]),
             (["Player 194"], ["Player 195", "Player 191"]), (["Player 194", "Player 190"], ["Player 151"])]
    assert all((half.vecs[t] == lg0.vecs[t]).all() for t in lg0.rosters)  # at FILL: today's numbers exactly
    assert all(half.trade(*d, free=False) == lg0.trade(*d, free=False) for d in deals)
    # Them at 0.1: its totals lose 0.4 of its active players' missed games at the waiver line, each week
    act = lg._playing(lg.rosters["Them"])
    miss = sum(1 - lg.avail[k] for k in act) * model.GAMES_WEEK * lg._fill_line
    assert np.allclose(lg.vecs["Them"] - lg0.vecs["Them"], -0.4 * miss) and (lg.vecs["Me"] > lg0.vecs["Me"]).all()
    assert lg.profile()["cover"]["Them"] == {"rate": 0.1, "covered": 0, "games": 5} and lg0.profile()["cover"] == {}
    sw, sw0 = lg._sched_week("2026-11-02", "2026-11-08"), lg0._sched_week("2026-11-02", "2026-11-08")
    games = sum(3 - 3 * lg.rate[k] for k in act) * lg._fill_line
    assert np.allclose(lg.vec(act, team="Them", wk=sw) - lg0.vec(act, team="Them", wk=sw0), -0.4 * games)
    # a player who misses games is worth more to the team that covers them: his week on your roster less on theirs
    # is 0.8 of his missed games at the waiver line, more for Sore Guy (out) than for a healthier Player 150
    gap = lambda k: lg._rows("Me")[k] - lg._rows("Them")[k]
    assert np.allclose(gap("sore guy"), 0.8 * (1 - lg.avail["sore guy"]) * model.GAMES_WEEK * lg._fill_line)
    assert (gap("sore guy") > gap("player 150")).all() and lg._rows(None) is lg._rows("Me") and lg0._rows("Them") is lg0.rows
    tiers = dict(model.TIERS)
    model.TIERS["hard"] = (-99, -99, -np.inf, np.inf)  # every deal
    try:
        for deal in deals:  # search() scores each deal at both sides' own rates, as trade() does
            r = lg.trade(*deal, free=False)
            x = [y for y in lg.search(*deal, size=2, tier="hard", free=False, limit=500)
                 if sorted(y["give"]) == sorted(deal[0]) and sorted(y["get"]) == sorted(deal[1])]
            assert [(x[0]["net"], x[0]["their_net"], x[0]["market"])] == [(r["net"], r["their_net"], r["market"])], (deal, x, r)
    finally:
        model.TIERS.update(tiers)


@quiet
def test_fantasypros():
    """P1: fp_table() reads FantasyPros' page (totals, GP = games left, its player id), fp_line() makes per-game lines
    (makes = its % x the model's attempts), fp_w() shrinks its weight with this season's games, and a League blends it
    into p and p_week for the players it projects only, never MIN, before the what-ifs. fantasypros() goes page ->
    API -> the old copy (in FAILED) or none, says when the copy came from the API (freshness()'s `backup`), and tries
    the API once a day, 10 ids a call, FP_CALLS calls at most, keeping what came before a failed call. No network:
    urlopen is stubbed."""
    import json, os, tempfile, time, urllib.error, urllib.request
    from pathlib import Path
    cells = lambda pts, gp: (f"{pts:,}", 200, 100, 20, 30, ".500", ".800", 60, gp, "1,500", 80)
    row = lambda i, name, pts=1250, gp=50: (
        f'<tr class="mpb-player-{i}"><td class="player-label"><a href="/nba/players/x.php" class="player-name '
        f'fp-player-link fp-id-{i}" fp-player-name="{name}">{name}</a> <small>(XXX - PG)</small></td>'
        + "".join(f'<td class="center">{v}</td>' for v in cells(pts, gp)) + "</tr>")
    head = "".join(f"<th>{h}</th>" for h in ("Player", "PTS", "REB", "AST", "BLK", "STL", "FG%", "FT%", "3PM", "GP", "MIN", "TO"))
    page = lambda rows: f'<div><table id="data"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
    tab = model.fp_table(page([row(150, "Player 150"), row(9, "Rookie Guy", 500), row(8, "Nobody Here", 100, 10),
                               row(7, "Gone Guy", 0, 0)]))
    assert tab["Player 150"] == {"PTS": 1250, "REB": 200, "AST": 100, "BLK": 20, "STL": 30, "FG%": 0.5, "FT%": 0.8,
                                 "3PM": 60, "GP": 50, "MIN": 1500, "TO": 80, "fpid": 150} and len(tab) == 4
    assert model.fp_w(0) == 0.3 and model.fp_w(20) == 0.15 and np.allclose(model.fp_w([5, 40]), [0.24, 0.1])
    m, f = np.array([[1.0, 2.0], [3.0, 4.0]]), np.array([[5.0, 6.0], [7.0, 8.0]])
    assert (model.fp_blend(m, f, 0) == m).all() and np.allclose(model.fp_blend(m, f, [0.5, 0.25]), [[3, 4], [4, 5]])

    lg0, base, cur = league()
    lg = model.League(lg0.snap, base, cur, fpros=tab)
    k, w = "player 150", 0.3 * 20 / (20 + 5)  # 5 games this season
    for a, b in ((lg.p, lg0.p), (lg.p_week, lg0.p_week)):
        x, y = a.loc[k], b.loc[k]
        assert np.isclose(x.PTS, (1 - w) * y.PTS + w * 1250 / 50) and np.isclose(x.TOV, (1 - w) * y.TOV + w * 80 / 50)
        assert np.isclose(x.FG3M, (1 - w) * y.FG3M + w * 60 / 50) and x.FGA == y.FGA and x.MIN == y.MIN
        assert np.isclose(x.FGM, (1 - w) * y.FGM + w * 0.5 * y.FGA)  # its FG% on the model's attempts
        assert np.isclose(a.at["rookie guy", "PTS"], (1 - 0.3 * 20 / 23) * b.at["rookie guy", "PTS"] + 0.3 * 20 / 23 * 10)
        rest = a.index.difference(["player 150", "rookie guy"])  # unprojected (and the unmatched / 0-game rows): as before
        assert a.loc[rest].equals(b.loc[rest])
    assert (lg.z.loc[k] != lg0.z.loc[k]).any() and model.League(lg0.snap, base, cur, fpros={}).p.equals(lg0.p)
    wf = model.League(lg0.snap, base, cur, fpros=tab, what={"Player 150": {"line": "season"}})  # a what-if wins
    assert np.allclose(wf.p.loc[k, ["MIN"] + model.RAW].to_numpy(float), cur.loc[k, ["MIN"] + model.RAW].to_numpy(float))

    # page -> API -> old copy / none
    class Reply(io.BytesIO):
        def __enter__(self):
            return self
        def __exit__(self, *a):
            self.close()
    asked, html = [], {"now": page([row(i, f"Player {i}") for i in range(150, 162)])}
    html["page"] = html["now"]
    def urlopen(req, timeout=None):
        url = req.full_url
        asked.append("page" if url == model.FP_PAGE else "api")
        if url == model.FP_PAGE:
            if html["now"] is None:
                raise urllib.error.URLError("page down")
            return Reply(html["now"].encode())
        assert req.get_header("X-api-key") == "test-key" and "/nba/2026/projections?type=ros" in url
        if html.get("api") == "429" or html.get("api") == "429 later" and asked.count("api") > 1:
            raise urllib.error.HTTPError(url, 429, "Too Many Requests", {}, None)
        ids = url.split("fpIds=")[1].split(",")
        assert len(ids) <= 10  # the free tier's cap
        return Reply(json.dumps({"player": [{"fpid": int(i), "name": f"Player {i}", "points": 25.0, "rebounds": 4.0,
                                             "assists": 2.0, "blocks": 0.4, "steals": 0.6, "field_goals_pct": 0.5,
                                             "free_throws_pct": 0.8, "three_points_made": 1.2, "games_played": 50,
                                             "minutes": 30.0, "turnovers": 1.6, "field_goals_att": 99} for i in ids]}).encode())
    old = (model.DATA, dict(model.FAILED), model.FP_MIN, os.environ.get("FANTASYPROS_API_KEY"), urllib.request.urlopen,
           time.sleep, model.FP_CALLS)
    with tempfile.TemporaryDirectory() as d:
        model.DATA, model.FP_MIN, urllib.request.urlopen, time.sleep = Path(d), 5, urlopen, lambda s: None
        os.environ["FANTASYPROS_API_KEY"] = "test-key"
        try:
            model.FAILED.clear()
            fp_row = lambda: next(x for x in model.freshness() if x["key"] == "fantasypros")
            assert fp_row()["status"] == "missing"
            got = model.fantasypros()
            assert got["source"] == "page" and len(got["players"]) == 12 and asked == ["page"] and "backup" not in fp_row()
            assert (Path(d) / f"fp_ros_{model.date.today()}.json").exists()  # the day's copy kept
            html["now"] = page([row(150, "Player 150")])  # under FP_MIN players: a bad copy, so the API
            got = model.fantasypros(force=True)
            assert got["source"] == "api" and "listed 1 players" in got["error"] and asked == ["page", "page", "api", "api"]
            assert got["players"]["Player 150"] == {"PTS": 1250, "REB": 200, "AST": 100, "BLK": 20, "STL": 30, "FG%": 0.5,
                                                    "FT%": 0.8, "3PM": 60, "GP": 50, "MIN": 1500, "TO": 80, "fpid": 150}
            assert np.allclose(model.fp_line(got["players"], lg.p).loc[k], model.fp_line(tab, lg.p).loc[k])  # same line
            x = fp_row()
            assert x["status"] == "ok" and "listed 1 players" in x["backup"]  # the sidebar's alert
            assert json.loads((Path(d) / "fp_api.json").read_text()) == {"day": str(model.date.today()), "calls": 2}
            html["now"], n = None, len(asked)  # page down again the same day: no second API try, the old copy
            assert model.fantasypros(force=True)["source"] == "api" and asked[n:] == ["page"]
            assert "already today" in model.FAILED["fp_ros.json"] and fp_row()["status"] == "failed"
            (Path(d) / "fp_api.json").write_text('{"day": "2026-01-01", "calls": 2}')  # a new day, the API down too
            html["api"], n = "429", len(asked)
            assert model.fantasypros(force=True)["source"] == "api" and asked[n:] == ["page", "api"]  # one call, no retry
            assert "page down" in model.FAILED["fp_ros.json"] and "429" in model.FAILED["fp_ros.json"]
            (Path(d) / "fp_ros.json").write_text(json.dumps({"source": "page", "players": model.fp_table(html["page"])}))
            (Path(d) / "fp_api.json").write_text('{"day": "2026-01-01", "calls": 1}')  # its 2nd call fails: keep the 1st's
            html["api"], asked[:] = "429 later", []
            got = model.fantasypros(force=True)
            assert sorted(got["players"]) == [f"Player {i}" for i in range(150, 160)] and asked == ["page", "api", "api"]
            assert "stopped at 10 of 12 players (call 2: HTTP Error 429" in got["error"] and "fp_ros.json" not in model.FAILED
            model.FP_CALLS, asked[:] = 1, []  # at most FP_CALLS calls: the first 10 ids
            (Path(d) / "fp_api.json").write_text('{"day": "2026-01-01", "calls": 2}')
            html["api"] = None
            assert len(model.fantasypros(force=True)["players"]) == 10 and asked == ["page", "api"]
            for f in Path(d).glob("fp_ros*.json"):
                f.unlink()
            assert model.fantasypros(force=True) == {} and fp_row()["status"] == "missing"  # nothing: the model alone
        finally:
            model.DATA, model.FP_MIN, urllib.request.urlopen, time.sleep, model.FP_CALLS = old[0], old[2], old[4], old[5], old[6]
            model.FAILED.clear()
            model.FAILED.update(old[1])
            if old[3] is None:
                os.environ.pop("FANTASYPROS_API_KEY", None)
            else:
                os.environ["FANTASYPROS_API_KEY"] = old[3]


def test_traded_sat():
    """Dec 2 (Green PHX → NOP): a traded player yet to play for his new team sat none of its games; one yet to play at
    all sat every game; one who has played for his team sat its games from his first."""
    logs = pd.DataFrame([("a", "PHX", "g1", "2026-11-01"), ("x", "NOP", "n1", "2026-11-01"), ("x", "NOP", "n2", "2026-11-05"),
                         ("x", "NOP", "n3", "2026-12-04"), ("b", "NOP", "n2", "2026-11-05")],
                        columns=["key", "TEAM_ABBREVIATION", "GAME_ID", "GAME_DATE"])
    s = model.sat(logs, {"a": "NOP", "c": "NOP", "b": "NOP"}, ["a", "c", "b"])
    got = {j: sorted(s[s.by == j].GAME_ID) for j in "acb"}
    assert got == {"a": [], "c": ["n1", "n2", "n3"], "b": ["n3"]}, got


def test_pickup_line():
    """W1: a free agent with PICK_GP games in the last FORM_DAYS gets PICK_MIN of his minutes change at his per-minute
    rates; a rostered player with the same games, and a free agent with fewer, keep their line."""
    lg, base, cur = league()
    today = model.date(2026, 10, 26)
    # Player 120's 3 games: a top player's stats at 30 minutes (a hot run); the others at their own level
    rows = [{**line(n, 199 if n == "Player 120" else i), "PLAYER_NAME": n, "MIN": 30, "FG3A": 1.0, "GAME_ID": 10 * j + g,
             "GAME_DATE": pd.Timestamp(2026, 10, 20 + g)}
            for j, (n, i, games) in enumerate((("Player 120", 120, 3), ("Player 150", 150, 3), ("Player 121", 121, 2)))
            for g in range(games)]
    bx = pd.DataFrame(rows).assign(key=lambda d: d.PLAYER_NAME.map(model.norm))
    on = model.League(lg.snap, base, cur, today=today, logs=bx)
    w, model.PICK_MIN = model.PICK_MIN, 0
    try:
        off = model.League(lg.snap, base, cur, today=today, logs=bx)
    finally:
        model.PICK_MIN = w
    assert list(on.pick_min.index) == ["player 120"] and off.pick_min.empty
    m0 = off.p.at["player 120", "MIN"]
    assert np.isclose(on.p.at["player 120", "MIN"], m0 + w * (30 - m0))
    assert np.isclose(on.p.at["player 120", "PTS"] / on.p.at["player 120", "MIN"], off.p.at["player 120", "PTS"] / m0)
    for k in ("player 150", "player 121"):  # rostered; only 2 games
        assert np.allclose(on.p.loc[k, model.RAW].to_numpy(float), off.p.loc[k, model.RAW].to_numpy(float))
    assert on.value(["player 120"]).iloc[0] > off.value(["player 120"]).iloc[0]  # 30 min > his line: worth more
    # why (W1 4b): only the hot free agent, its parts adding up to the gap, the minutes his own, counted = the term's
    why = on.player("player 120")["why"]
    assert set(on._why) == {"player 120"} and "why" not in on.player("player 150")
    assert why["gap"] > 0 and abs(why["minutes"] + why["shooting"] + why["other"] - why["gap"]) <= 0.15
    assert np.isclose(why["min"], 30 - m0, atol=0.06) and np.isclose(why["counted"], w * (30 - m0), atol=0.06)


def test_cut_rule():
    """Dec 15 (Scoot for Coulibaly 24.2% title, the better Caruso 21.6%): who's cut for a player back from an IL slot is
    ranked on what he's worth to the team in win %, as the result is scored, not on z-scores: the better pickup (a
    strictly better line) never leaves you worse off. On effective() Better Guy stayed and Spec Guy, an assist
    specialist a shade under him on z but worth more here, was cut: -0.19."""
    lg, base, cur = league()
    spec = line("Spec Guy", 125)
    ex = model.keyed(pd.DataFrame([line("Hurt Guy", 196), {**spec, "AST": 2 * spec["AST"]}, line("Plain Guy", 144), line("Better Guy", 148)]))
    pl = lambda n, **k: {"name": n, "pos": "", "status": "", **k}
    x = model.League({**lg.snap, "settings": {**lg.snap["settings"], "il": 1}, "free_agents": [pl("Plain Guy"), pl("Better Guy")],
                      "teams": {**lg.snap["teams"], "Me": [pl("Spec Guy") if p["name"] == "Player 150" else p for p in lg.snap["teams"]["Me"]]
                                + [pl("Hurt Guy", status="O", slot="IL")]}}, pd.concat([base, ex]), pd.concat([cur, ex.assign(GP=5)]))
    win = lambda a: 100 * x.outlook("Me", {"Me": x.vec([k for k in x.rosters["Me"] if k != "player 154"] + [a], x.il["Me"])})["win"]
    assert win("better guy") >= win("plain guy") - 1e-9, (win("plain guy"), win("better guy"))
    # ...for this week's opponent too: the same ranking, on his own odds
    assert set(x._cuts) == set(x.rosters) and x._copy({}, x.fa)._cuts is x._cuts
    # of two back, the first one back takes the open spot, though the later one is better (Nov 30: 59.2% for 59.8%)
    S, Q = np.r_[x._ids(x.rosters["Me"][:12]), x._open("Me", 1)].astype(int), x._ids(["player 198", "player 194"])
    W, B, C = (np.array(a, dtype=float) for a in x._arrs("Me"))
    for q, b in zip(Q, (0.2, 0.8)):
        B[q], C[q] = b, b * W[q]
    x._arrs = lambda *a: (W, B, C)
    ev, hv = x._cutv("Me")
    weak = min(S[:-1], key=lambda k: ev[k])
    assert hv[Q[0]] > hv[Q[1]] > ev[weak]
    assert np.allclose(x._return(S, Q, team="Me"), C[Q].sum(0) - 0.8 * W[S[-1]] - 0.2 * W[weak])


def test_stuck():
    """Dec 15: healthy players in IL slots with the roster full never leave more active players than spots, whoever Who
    to drop picks: the stuck player himself (Nov 14: Try a move's "before" had 14 active, title 43.5% for 30.2%) or, for
    two back at once, one drop each (This week counted 14: 97.7% for 95.5% with Boozer and Lillard both healthy)."""
    lg, base, cur = league()
    pl = lambda n, **k: {"name": n, "pos": "", "status": "", "slot": "BN", **k}
    ds = [f"2026-10-{d}" for d in range(26, 32)]
    for back in ([("Back A", 60)], [("Back A", 197)], [("Back A", 197), ("Back B", 196)], [("Back A", 60), ("Back B", 196)]):
        ex = model.keyed(pd.DataFrame([line(n, i) for n, i in back]))
        x = model.League({**lg.snap, "matchup": {"opponent": "Them", "week_start": ds[0], "week_end": "2026-11-01"}, "teams": {
            **lg.snap["teams"], "Me": lg.snap["teams"]["Me"] + [pl(n, slot="IL", il=False) for n, _ in back]}}, pd.concat([base, ex]),
            pd.concat([cur, ex.assign(GP=5)]), sched={"XXX": ds}, today=model.date(2026, 10, 26))
        assert len(x._stuck()) == len(back) and len(x._playing(x.rosters["Me"])) == 13
        L = x._leaning()
        keys, start, until = L._week_side("Me")
        assert len(L._playing(L.rosters["Me"])) == 13, (back, "Try a move's before")
        assert all(sum(start.get(k, "") <= d <= until.get(k, "9") for k in keys if k not in L.il["Me"] or k in start) <= 13 for d in ds)
        assert sum(until.get(k, "9") >= ds[0] for k in keys) <= 13 + sum(k in L.il["Me"] and k not in L._stuck() for k in keys), (back, "This week")
        mv = x.add_drop(None, "Player 154")
        assert abs(mv["win"] - 100 * x.outlooks["Me"]["win"]) < 0.06, (back, mv["win"])


def test_swap_day():
    """Dec 30 (Martin: "i can literally let obi toppin play his game tomorrow first"): the player dropped for one stuck in an
    IL slot plays until the swap is worth making. Everyone plays Tuesday, the stuck player not until Saturday: the drop is
    after Tuesday's game, not today, and Who to drop, This week, the roster check and Try a move all say the same day."""
    lg, base, cur = league()
    ex = model.keyed(pd.DataFrame([{**line("Back A", 197), "TEAM_ABBREVIATION": "YYY"}]))
    x = model.League({**lg.snap, "matchup": {"opponent": "Them", "week_start": "2026-10-26", "week_end": "2026-11-01"}, "teams": {
        **lg.snap["teams"], "Me": lg.snap["teams"]["Me"] + [{"name": "Back A", "pos": "", "status": "", "slot": "IL", "il": False}]}},
        pd.concat([base, ex]), pd.concat([cur, ex.assign(GP=5)]), sched={"XXX": ["2026-10-27"], "YYY": ["2026-10-31"]},
        today=model.date(2026, 10, 26))
    d = x.drops()
    r = next(r for r in d["rows"] if r["name"] == d["picks"]["overall"])
    assert r["swap"] == {"day": "2026-10-28", "in": "Back A", "first": "2026-10-31", "last": "2026-10-27", "now": r["swap"]["now"]}, r
    assert r["week"] > r["swap"]["now"]
    w, k = x.this_week(), x.find(r["name"])
    assert w["win"] == r["week"] and w["assumes"] == [{"in": "Back A", "for": r["name"], "from": "2026-10-28"}]
    assert w["blocked"] == [{"player": "Back A", "from": "2026-10-26", "to": "2026-10-27", "parked": False}]
    assert x._week_side("Me")[2][k] == "2026-10-27"
    assert {p["day"] for p in x.roster_check()["problems"] if p["kind"] in ("il", "drop")} == {"2026-10-28"}
    mv = x.add_drop(None, r["name"])["week"]
    assert mv["day"] == "2026-10-28" and mv["win"][1] == r["week"]
    assert [b[4]["day"] for b in x._bases()[1:]] == [f"2026-10-{n}" for n in (26, 27, 29, 30, 31)] + ["2026-11-01"]  # the deep search tries the rest


def test_names():
    """A feed's name never lands on a near namesake (Jan 2: Jović hurt, Jokić out); typing stays forgiving."""
    ks = ["nikola jokic", "shai gilgeousalexander", "nicolas claxton", "tyshon alexander"]
    got = lambda n, **k: model.match(n, ks, **k)
    assert got("Nikola Jović", data=True) is None and got("Trey Alexander", data=True) is None
    assert got("Nikola Jokić", data=True) == ks[0] and got("S. Gilgeous-Alexander", data=True) == ks[1]
    assert got("Nikola Jokich", data=True) == ks[0]
    assert got("Nikola Jokc") == ks[0] and got("Jokic") == ks[0]


def test_cleared():
    """Dec 30 (Martin: "it has jaylen brown at 71% but he literally got taken off the injury report"): out last game and off
    ESPN's feed since, he plays like one who played it, and near-certain once tonight's reports are in; one who sat with no
    listing (a coach's DNP) counts at BENCHED (Jan 2; the season's share before); second nights are likelier missed soon after an absence."""
    lg, base, cur = league()
    et = lambda h: model.datetime(2026, 11, 10, h, tzinfo=model.ZoneInfo("America/New_York")).timestamp()
    days = [f"2026-11-{n:02d}" for n in (1, 3, 5, 7, 9)]
    sat = {"player 150": {"2026-11-09"}, "player 154": {"2026-11-09"}, "player 158": {"2026-11-05"}}
    logs = pd.DataFrame([{"key": k, "PLAYER_NAME": k, "TEAM_ABBREVIATION": "XXX", "GAME_ID": i, "GAME_DATE": pd.Timestamp(d),
                          "MATCHUP": "XXX vs. YYY", **{c: float(cur.at[k, c]) for c in ["MIN"] + model.RAW}}
                         for k in cur.index for i, d in enumerate(days) if d not in sat.get(k, ())])
    def at(hour, sched=("2026-11-10", "2026-11-12", "2026-11-13"), inj=None, **kw):
        return model.League(lg.snap, base, cur, today=model.date(2026, 11, 10), logs=logs, sched={"XXX": [*days, *sched]},
                            inj=inj or {"Player 199": {"status": "O", "note": "", "return": "2026-12-01"}}, inj_at=et(hour),
                            listed={"Player 150": "2026-11-09", "Player 158": "2026-11-05"}, **kw)
    sure = lambda x, k: 1 - model.REPORTED * (1 - x.rate[k])
    am, pm = at(12), at(18)
    assert am.cleared == {"player 150"} and "player 154" not in am.fresh and am._plays("player 154", am.today) == min(am.rate["player 154"], model.BENCHED[1])
    p = am._plays("player 150", am.today)  # Nov 10 follows Nov 9: a second night, before the reports
    assert np.isclose(p, model.fresh_plays(am.rate["player 150"], 1, True, True)) and p > am.rate["player 150"] * 0.9
    assert np.isclose(pm._plays("player 150", pm.today), sure(pm, "player 150")) and pm._plays("player 150", pm.today) > 0.95
    assert not at(15)._clear("player 150", am.today) and at(15, inj={"Player 150": {"status": "DTD", "note": "", "return": am.today}}).cleared == set()
    # his next game starts the chain over, one just cleared stays a step down it; a second night is worse after an absence
    r = pm.rate["player 162"]
    assert np.isclose(pm._plays("player 162", "2026-11-12"), model.fresh_plays(r, 1, False, False))
    assert np.isclose(pm._plays("player 150", "2026-11-12"), model.fresh_plays(pm.rate["player 150"], 2, False, True))
    assert pm._recent >= {"player 150", "player 154", "player 158"} and "player 162" not in pm._recent
    assert model.fresh_plays(r, 1, True, True) < model.fresh_plays(r, 1, True, None) < model.fresh_plays(r, 1, True, False)
    # his own back-to-backs (Jan 1, George): who sat one of each so far is likelier to sit the next second night, who
    # played them all less; other nights don't move, and with no record he's the league's
    bb = logs.assign(GAME_DATE=logs.GAME_DATE.map({pd.Timestamp(d): pd.Timestamp(e) for d, e in zip(
        days, ("2026-11-01", "2026-11-02", "2026-11-04", "2026-11-05", "2026-11-08"))}))
    bb = bb[~((bb.key == "player 166") & bb.GAME_DATE.isin(pd.to_datetime(["2026-11-02", "2026-11-05"])))]
    n = model.b2b_pairs(bb)
    assert n["player 166", "XXX"] == (2, 2) and n["player 162", "XXX"] == (2, 0)
    rests, plays = model.b2b_habit(2, 2), model.b2b_habit(2, 0)
    assert rests > 0 > plays and model.b2b_habit(0, 0) == 0 and model.b2b_habit(7, 5) > rests
    assert model.fresh_plays(r, 1, True, False, rests) < model.fresh_plays(r, 1, True, False) < model.fresh_plays(r, 1, True, False, plays)
    assert np.isclose(model.fresh_plays(r, 1, False, False, rests), model.fresh_plays(r, 1, False, False))
    lb = model.League(lg.snap, base, cur, today=model.date(2026, 11, 9), logs=bb, sched={"XXX": ["2026-11-01", "2026-11-02",
        "2026-11-04", "2026-11-05", "2026-11-08", "2026-11-09"]}, inj_at=et(1) - 86400)
    assert np.isclose(lb._plays("player 166", "2026-11-09"), model.fresh_plays(lb.rate["player 166"], 1, True, True, rests))
    # your own "healthy" what-if says so without the reports, whatever the reason he sat (Lillard, 66%)
    w = at(9, what={"Player 154": {"health": "healthy"}})
    assert "player 154" in w.cleared and np.isclose(w._plays("player 154", w.today), sure(w, "player 154"))


def test_next_week():
    """Dec 31 (Martin: "is that the best for this week adn next week?", "im tryna go 7-2"): with_next() picks streams and the
    plan on both weeks, each path's next week being weeks_ahead()'s for the roster it leaves; without it, and in the
    season's last week, nothing changes. Now Guy has more games this week and none next, Both Guy one fewer and four next."""
    p = np.array([.7, .16, .53, .99, .96, .9, .8, .86, .02])
    d = model.won_dist(p)
    brute = sum(np.prod([p[i] if m >> i & 1 else 1 - p[i] for i in range(9)]) for m in range(512) if m.bit_count() >= model.SWEEP)
    assert np.isclose(d.sum(), 1) and np.isclose((d * np.arange(10)).sum(), p.sum()) and np.isclose(model.sweep_prob(p), brute)
    assert np.isclose((model.won_dist(p, model.CATS, model.WEEK_LOAD) * np.arange(10)).sum(), p.sum(), atol=1e-4)
    lg, base, cur = league()
    ex = model.keyed(pd.DataFrame([{**line("Now Guy", 196), "TEAM_ABBREVIATION": "YYY"}, {**line("Both Guy", 195), "TEAM_ABBREVIATION": "ZZZ"}]))
    pl = lambda n: {"name": n, "pos": "", "status": ""}
    wk = lambda i, a, b: {"week": i, "start": a, "end": b, "matchups": [["Me", "Them"]]}
    ds = [f"2026-10-{n}" for n in range(26, 32)]
    def mk(weeks, il=()):
        return model.League({**lg.snap, "settings": {**lg.snap["settings"], "max_adds": 4}, "schedule": weeks,
                             "matchup": {"opponent": "Them", "week_start": ds[0], "week_end": "2026-11-01"},
                             "free_agents": [pl("Now Guy"), pl("Both Guy"), *lg.snap["free_agents"][:6]]},
                            pd.concat([base, ex]), pd.concat([cur, ex.assign(GP=5)]), today=model.date(2026, 10, 26),
                            sched={"XXX": [ds[1], ds[4], "2026-11-03", "2026-11-05"], "YYY": ds[:4],
                                   "ZZZ": [ds[2], ds[3], ds[5], *(f"2026-11-{n:02d}" for n in (2, 4, 6, 8))]})
    two = [wk(1, ds[0], "2026-11-01"), wk(2, "2026-11-02", "2026-11-08")]
    x = mk(two)
    b, name = x.with_next(), lambda ms: [m["add"] for m in ms]
    alone, w, deep = x.this_week(), b.this_week(), b.this_week(deep=True)
    assert "next" not in alone and all("next" not in r for r in [*alone["paths"], *alone["streams"]]) and not x.both
    assert alone["streams"][0]["name"] == "Now Guy" and w["streams"][0]["name"] == "Both Guy" and w["win"] == alone["win"]
    y = x.weeks_ahead(1)["you"][0]
    assert (w["next"]["opponent"], w["next"]["start"], w["next"]["win"]) == ("Them", "2026-11-02", y["win"])
    for r in (w, deep):
        assert "Both Guy" in r["plan"]["keep"] and r["plan"]["next"]["win"] > w["next"]["win"]
        for q in r["paths"]:  # who's left at the end: a streamer dropped again on neither side
            a, dr = {m["add"] for m in q["moves"]}, {m["drop"] for m in q["moves"]}
            z = x.weeks_ahead(1, 1, sorted(a - dr), sorted(dr - a))["you"][0] if a - dr or dr - a else y
            assert q["next"]["win"] == z["win"], q
            assert abs(q["won"] - sum(q["odds"]) / 100) < 0.01 and 0 <= q["seven"] <= 100
    net = lambda r: max(q["net"] for q in r["paths"])
    assert net(deep) >= net(w) - 0.01  # the search starts from every quick plan
    top = b.stream_board()["rows"][0]
    assert (top["name"], top["opts"][0]["day"], top["opts"][0]["drop"]) == tuple(w["streams"][0][k] for k in ("name", "day", "drop"))
    # next week's odds are the real ones, whatever you play for this week
    assert b.this_week(cats=["BLK"])["next"] == w["next"]
    last = mk(two[:1])  # the season's last week: this week alone
    assert last.with_next().this_week()["plan"] == last.this_week()["plan"]


if __name__ == "__main__":
    test_next_week()
    test_cleared()
    test_names()
    test_swap_day()
    test_stuck()
    test_cut_rule()
    test_traded_sat()
    test_fantasypros()
    test_checks()
    test_all()
    test_habits()
    test_covers()
    test_live()
    test_json()
    test_notes()
    test_yahoo_api()
    test_recap()
    test_pickup_line()
    print("ok")
