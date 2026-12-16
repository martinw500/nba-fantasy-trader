"""The engine's own season win % against its own best cut, every snapshot, Martin's team: _il_cut()'s gap on each engine."""
from edge_lib import *
import numpy as np
g = []
for p in snaps():
    c = rep(p)._il_cut(); g.append((p.stem[-10:], round(c[2], 3) if c else 0.0))
v = np.array([x[1] for x in g]); print(len(v), "days mean %.3f 90th %.3f max %.3f over 0.1: %d" % (v.mean(), np.percentile(v, 90), v.max(), (v > .1).sum()), [x for x in g if x[1] > .1])
