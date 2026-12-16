"""Two back at once: active players by day (bt_edges.spots), and who plays until / from when."""
from bt_edges import *
lg = live({"Damian Lillard": {"health": "healthy"}, "Cameron Boozer": {"health": "healthy"}})
L = lg._claimed._leaning(); side = L._week_side(L.me); pk = lg._drop_pick()
print("picks", pk[1], "activated", pk[2], "| leaning: in IL", L.il[L.me], "start", side[1], "until", side[2])
for d, k in spots(L, *side).items(): print(d, len(k))
