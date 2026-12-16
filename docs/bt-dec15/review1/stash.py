import sys; sys.path.insert(0,sys.argv[1])
import model as M; print(M.__file__)
for lab,w in [("Lillard sits next",M.whatif()),("Lillard out to Dec 21",{"Damian Lillard":{"health":"out","until":"2026-12-21"}})]:
    lg=M.load(what=w,made=M.moves())
    for n in ("Myles Turner","Jalen Williams"):
        k=lg.find(n); o=lg.owner(k)
        if o!="FA": print(n,"now on",o); continue
        d=lg.add_drop(k,None); print(lab,"|",n,"season",d["win"],"->",d["win_after"],"title",d["title"],"playoffs",d["playoffs"],"parks",d["add"].get("parks"))
