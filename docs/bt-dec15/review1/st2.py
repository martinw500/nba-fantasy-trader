"""Turner into the open IL slot, no drop: the app's own numbers (add_drop), shipped vs fixed. RV=t for fixed."""
from rv import *
for lab, w in [("app what-ifs", M.whatif()), ("no what-ifs", None)]:
    lg = M.load(what=w, made=M.moves())
    k = lg.find("Myles Turner")
    d = lg.add_drop(k, None)
    print(M.__file__.split("/")[-2], "|", lab, "| season", d["win"], "->", d["win_after"], "title", d["title"], "playoffs", d["playoffs"], "parks", d["add"].get("parks"))
