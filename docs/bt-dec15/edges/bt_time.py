"""Run times, best of 3, of the calls the page makes. EDGE_MODEL picks the engine."""
from edge_lib import *
import time
W = {"Damian Lillard": {"health": "out", "until": "2026-12-21"}}
live(W)
def best(f, n=3):
    out = []
    for _ in range(n):
        lg = live(W); t = time.perf_counter(); f(lg); out.append(time.perf_counter() - t)
    return min(out)
def build(n=3):
    out = []
    for _ in range(n):
        t = time.perf_counter(); live(W); out.append(time.perf_counter() - t)
    return min(out)
print(f"build {build():.2f}", *(f"{n} {best(f):.2f}" for n, f in (
    ("this_week", lambda l: l.this_week()), ("waivers", lambda l: l.waivers()), ("drops", lambda l: l.drops()),
    ("add_drop", lambda l: l.add_drop("Alex Caruso", "Bilal Coulibaly", day="2026-12-15")))), sep="  ")
