# the project's self-test with the new rule on, the two questionable-game assertions read at the new chance
import re, model
s = open("test_model.py", encoding="utf-8").read()
L = model.LISTED_LATE
import runpy, sys
which = sys.argv[1]
if which == "off":
    model.LISTED_LATE = {}
src = compile(s, "test_model.py", "exec"); g = {"__name__": "__main__", "__file__": "test_model.py"}
exec(src, g)
