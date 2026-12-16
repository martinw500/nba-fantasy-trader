"""Reviewer's shared setup: RV=<engine folder> picks the code; the network is blocked."""
import os, sys, socket, urllib.request, itertools
from pathlib import Path
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H / os.environ.get("RV", ".")))
def _no(*a, **k): raise OSError("network blocked")
urllib.request.urlopen = _no; socket.socket.connect = _no
import numpy as np, pandas as pd
import model as M
def cur(what=None): return M.load(what=what, made=[])
def nm(lg, k): return "-" if k is None else lg.p.at[k, "PLAYER_NAME"]
