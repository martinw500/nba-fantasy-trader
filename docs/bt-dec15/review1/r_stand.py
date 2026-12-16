from rv import *
lg = M.load(what=M.whatif(), made=M.moves()); st = lg.standings(); po = lg.playoffs["teams"]
print(M.__file__.split("/")[-2], " ".join(f"{t[:10]} {100*v['win']:.1f}/{100*po[t]['title']:.1f}" for t, v in st.items()))
print("  range %.1f-%.1f" % (100 * min(v["win"] for v in st.values()), 100 * max(v["win"] for v in st.values())))
w = lg.this_week(); print("  this week", {k: w.get(k) for k in ("win", "parks", "assumes")} if isinstance(w, dict) else None)
