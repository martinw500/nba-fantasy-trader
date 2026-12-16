"""leak.py: nothing from day D on may move a prediction. Every box score from D on is tripled and shuffled between players; the
league, the gains and what a manager sees must stay identical, and what really happened must change."""
from bt_picks import *
for season, D in (("2023-24", "2024-01-18"), ("2021-22", "2021-12-20"), ("2026-27", "2026-12-03")):
    D, out = pd.Timestamp(D), []
    for bad in (False, True):
        S = Season(season)
        if bad:
            i = S.g.index[S.g.GAME_DATE >= D]
            S.g[RAW + ["MIN"]] = S.g[RAW + ["MIN"]].astype(float)
            S.g.loc[i, RAW + ["MIN"]] = 3 * S.g.loc[np.random.default_rng(0).permutation(i), RAW + ["MIN"]].to_numpy()
        lg, pairs, names = league(S, D, "now", 3)
        Y, M, on = actual(S, lg, D)
        pos, W = np.array([S.pos.get(k, 0) for k in lg._ix]), bt.lin_w(lg.p.drop(columns="GP_CUR"), 156).to_numpy()
        out.append(case(S, lg, D, pairs, names, *pairs[1], Y, M, on, pos, W, W, False))
    (c0, a), (c1, b) = out
    see = ["key", "gain", "gainm", "m_gainm", "pen", "drop", "wait", "pz", "s_gain", "l3", "d7", "d14", "sea", "wk_v", "ros_v", "eff", "lift_min", "rate", "g_left", "missed14"]
    assert c0["win"] == c1["win"] and a[see].equals(b[see]), "a prediction moved"
    assert not np.allclose(a.rb, b.rb) and not np.allclose(a.net, b.net), "the truth didn't"
    print(season, "no leak: the predictions ignore everything from day D on; the truth moves")
