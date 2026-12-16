"""compare_min.py: WEEK_MIN alone: replay_all's #1 minus replay_nomin's #1, both scored on the old rows' real box scores."""
import sys; sys.argv = ["x", "none"]
from compare import *
D = []
for s in PAST + ["2026-27"]:
    c, r = load("picks", s); a = ranked(load("replay_all", s)[1], 1); n = ranked(load("replay_nomin", s)[1], 1)
    m = r.set_index(["case", "key"]); g = lambda q: m.reindex(pd.MultiIndex.from_arrays([q.index, q.key])).droplevel("key")
    A, N = g(a), g(n.reindex(a.index))
    x = A[["rb", "rbm", "cats", "won", "net"]] - N[["rb", "rbm", "cats", "won", "net"]]
    x["chg"] = (a.key != n.key.reindex(a.index)); x["wk"] = c.wk.reindex(a.index); x["season"] = s
    x["near"] = (n.sc.reindex(a.index) - 0) ; D.append(x)
    print(s, f"changes {100*x.chg.mean():.1f}%", "  ".join(f"{k} {x[k].mean():+.4f}" for k in ("rb", "rbm", "cats", "won", "net")))
d = pd.concat(D)
for nm, q in (("past", d[d.season != "2026-27"]), ("2026-27", d[d.season == "2026-27"]), ("all six", d)):
    print(nm, len(q), "  ".join(f"{k} {ci(q[k].to_numpy(), q.wk.to_numpy())}" for k in ("rb", "rbm", "cats", "won", "net")))
