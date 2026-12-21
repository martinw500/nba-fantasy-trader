"""Dec 21: how much of had() (the minutes a player got while a regular sat) to take out of next week's line: the
teammates backtest (lifts on) at NET shares, full weeks and all, every stat. PYTHONPATH=. .venv/bin/python docs/bt-dec21/net.py"""
import sys
import numpy as np, pandas as pd
from concurrent.futures import ProcessPoolExecutor
SH = (1, .75, .6, .5, .4, .25, 0)
def one(s):
    sys.argv = sys.argv[:1]
    import backtest as bt, model
    C = ["MIN"] + model.RAW; bt.use(s); net0 = model.net; rows = []
    for w, m in enumerate(bt.mondays(), 1):
        act = bt.per_game(m["nxt"]); act = act[act.index.isin(m["line"].index)]
        games = m["team"].reindex(act.index).map(m["nxt"].groupby("TEAM_ABBREVIATION").GAME_ID.nunique())
        a = act[C].to_numpy(float)
        x = {"season": s, "week": w, "full": (act.GP >= games.fillna(np.inf)).to_numpy(), "gp": act.GP.to_numpy()}
        for sh in SH:
            model.net = lambda cur, h, share=1.0, sh=sh: net0(cur, h, sh)
            line, boost = bt.lifted(m)
            p = (line.loc[act.index, C].astype(float) + boost.reindex(act.index)[C].fillna(0)).to_numpy()
            e = np.abs(p - a); x[f"m{sh}"], x[f"b{sh}"] = e[:, 0], a[:, 0] - p[:, 0]
            for i, c in enumerate(model.RAW, 1): x[f"{c}{sh}"] = e[:, i]
            if sh == 1: one_ = p[:, 0]
        x["had"] = p[:, 0] - one_; x["lift"] = boost.MIN.reindex(act.index).fillna(0).to_numpy(); x["proj"] = one_
        for i, c in enumerate(model.RAW, 1): x["a" + c] = a[:, i]
        x["aMIN"] = a[:, 0]
        rows.append(pd.DataFrame(x, index=act.index))
    model.net = net0
    return pd.concat(rows)
if __name__ == "__main__":
    import model
    seasons = ("2022-23", "2023-24", "2024-25", "2025-26")
    with ProcessPoolExecutor(4) as ex: d = pd.concat(ex.map(one, seasons))
    if len(sys.argv) > 1: d.to_csv(sys.argv[1])
    def show(lab, x):
        print(f"\n{lab} (n {len(x)})")
        st = {sh: np.mean([x[f"{c}{sh}"].mean() / x["a" + c].mean() for c in model.RAW]) for sh in SH}
        for sh in SH:
            by = " ".join(f"{s[2:4]} {y[f'm{sh}'].mean() - y['m1'].mean():+.3f}/{100*(np.mean([y[f'{c}{sh}'].mean() / y['a'+c].mean() for c in model.RAW]) / np.mean([y[f'{c}1'].mean() / y['a'+c].mean() for c in model.RAW]) - 1):+.2f}%" for s, y in x.groupby("season"))
            print(f"  net {sh:<4} MIN err {x[f'm{sh}'].mean():.3f} bias {x[f'b{sh}'].mean():+.2f}  stats {st[sh]:.4f} ({100*(st[sh]/st[1]-1):+.2f}%)   MIN/stats vs all of it: {by}")
    f = d[d.full]
    show("full weeks", f); show("all weeks", d); show("full, had 1+", f[f.had >= 1]); show("all weeks, had 1+", d[d.had >= 1])
    show("all weeks, had 1+, no lift now (teammate back)", d[(d.had >= 1) & (d.lift < .1)]); show("all weeks, had 1+, lift 1+ now", d[(d.had >= 1) & (d.lift >= 1)])
    show("all weeks, line 20+", d[d.proj >= 20]); show("all weeks, line 12-24 (streamers)", d[(d.proj >= 12) & (d.proj < 24)])
