"""backtest.py league (the real league's category odds) with the listing rule off, on, and on + GAMEDAY refitted."""
import contextlib, io, re, sys
import model, backtest
F, G = dict(model.LISTED_LATE), dict(model.GAMEDAY)
for lab, l, g in (("shipped", {}, G), ("LISTED_LATE", F, G), ("LISTED_LATE + GAMEDAY 0.54 / 0.06", F, {**G, "questionable": .54, "doubtful": .06})):
    model.LISTED_LATE, model.GAMEDAY = l, g
    b = io.StringIO()
    with contextlib.redirect_stdout(b):
        backtest.league()
    t = b.getvalue()
    print("==", lab); print("\n".join(x[:260] for x in t.splitlines() if re.search("category odds|rest of week, actual|team-days from|favourites|matchups", x)), flush=True)
