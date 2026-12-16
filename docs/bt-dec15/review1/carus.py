import sys; sys.path.insert(0,sys.argv[1])
import model as M
lg=M.load(what={"Damian Lillard":{"health":"out","until":"2026-12-21"}},made=M.moves())
for a,b in (("Alex Caruso","Scoot Henderson"),("Alex Caruso","Peyton Watson"),("Myles Turner",None),("Jalen Williams",None)):
    d=lg.add_drop(lg.find(a),lg.find(b) if b else None); print(a,"for",b,"season",d["win"],d["win_after"],"title",d["title"])
