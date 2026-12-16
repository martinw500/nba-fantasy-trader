import sys
f=sys.argv[1]; s=open(f).read()
a='''if __name__ == "__main__":
'''
b='''def test_stuck():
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


if __name__ == "__main__":
    test_stuck()
'''
assert s.count(a)==1; s=s.replace(a,b); open(f,'w').write(s)
