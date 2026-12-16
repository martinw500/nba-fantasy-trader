"""The lead: a better pickup that makes the season worse. EDGE_MODEL=$PWD/fixcut runs the patched engine."""
from edge_lib import *

W = {"Damian Lillard": {"health": "out", "until": "2026-12-21"}}
me = None
for label, what in (("Lillard out to Dec 21", W), ("... and Scoot on his hot 14-day line", {**W, "Scoot Henderson": {"line": "form"}})):
    lg = live(what); me = lg.me; print(label)
    for a in ("Scoot Henderson", "Alex Caruso", "Meleek Thomas"):
        r = lg.add_drop(a, "Bilal Coulibaly", day="2026-12-15")
        k, d = lg.find(a), lg.find("Bilal Coulibaly")
        L = lg._copy({me: [x for x in lg.rosters[me] if x != d] + [k]}, [x for x in lg.fa if x != k] + [d])
        c = L._il_cut()
        print(f"  +{a:16s} season {r['win']} -> {r['win_after']}  title {r['title'][0]} -> {r['title'][1]}  week {r['week']['win'][0]} -> {r['week']['win'][1]}"
              f"  season numbers cut {c[3]}; best cut {c[1]} (+{c[2]:.2f})")
