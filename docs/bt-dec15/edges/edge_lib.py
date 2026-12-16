"""Offline access to the league for the edge-case tests: no network, fixed clock. live(what) = the app's load() on the
Dec 15 data (no files written, no refetch), rep(day) = model.replay() of a stored snapshot."""
import contextlib, functools, io, json, os, sys, urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd


def _blocked(*a, **k):
    raise OSError("network blocked by edge_lib")


urllib.request.urlopen = _blocked
sys.path.insert(0, os.environ.get("EDGE_MODEL") or str(Path(__file__).resolve().parent))  # EDGE_MODEL=fix: the patched copy
import model  # noqa: E402

D = model.DATA
TODAY = date(2026, 12, 15)
NOW = datetime(2026, 12, 15, 17, 54, tzinfo=timezone.utc)  # 12:54 ET, when the caches were copied, before any tip


def js(name):
    return json.loads((D / name).read_text(encoding="utf-8"))


model.fetch = functools.lru_cache(None)(lambda season, max_age_hours=None, _f=model.fetch: _f(season))
_logs = functools.lru_cache(None)(lambda: _quiet(model.gamelogs, model.CUR, None))


def _quiet(f, *a, **k):
    with contextlib.redirect_stderr(io.StringIO()):
        return f(*a, **k)


def _before_scoot(s):
    """league.json as it stood before Martin's 12:58 PM add (the 12:54 copy was lost in the restart; this one was pulled
    at 1:24 PM): Scoot Henderson back on waivers, Bilal Coulibaly back on the roster, the add not used. Injuries and
    percent-rostered are the 1:24 PM pull's."""
    me = s["me"]; R, F = s["teams"][me], s["free_agents"]
    a = next((p for p in R if p["name"] == "Scoot Henderson"), None)
    if a is None: return s
    d = next(p for p in F if p["name"] == "Bilal Coulibaly")
    R.remove(a); F.remove(d); d = {**d, "slot": "BN", "il": False}; d.pop("waiver", None); R.append(d)
    F.append({k: v for k, v in a.items() if k not in ("slot", "il")})
    s["transactions"] = [t for t in s["transactions"] if not (t["team"] == me and t["player"] == "Scoot Henderson")]
    s["adds"][me] -= 1
    return s


@functools.lru_cache(None)
def _parts():
    logs = _logs()
    raw = model.positions(js("league.json") if os.environ.get("AFTER_SCOOT") else _before_scoot(js("league.json")))
    days = model.lineup_days()
    keys = model._keys_of(raw)
    yest = (TODAY - timedelta(1)).isoformat()
    return dict(raw=raw, logs=logs, cur=model.fetch(model.CUR), base=model.baseline(model.fetch(model.LAST), model.fetch(model.OLDER)),
                sched=js(f"schedule_{model.CUR}.json"), opps=js(f"opponents_{model.CUR}.json"), inj=js("injuries.json"),
                proj=js(f"projections_{model.CUR}.json"), live=js("live.json"), fpros=js("fp_ros.json").get("players"),
                habit=model.habits(days, logs, raw["settings"].get("slots"), keys, yest),
                cover=model.covers(days, logs, raw["settings"], keys, yest))


def live(what=None, now=NOW, today=TODAY, **over):
    """The Dec 15 league as load() builds it. what: what-ifs {name: {...}}; over: any League input replaced."""
    import copy
    x = {**_parts(), **over}
    raw = copy.deepcopy(x["raw"])
    return model.League(raw, x["base"], x["cur"], x["sched"], x["inj"], today=today, logs=x["logs"], proj=x["proj"],
                        live=x["live"], now=now, inj_at=datetime(2026, 12, 15, 19, 40, tzinfo=timezone.utc).timestamp(),
                        what=what, habit=x["habit"], opps=x["opps"], cover=x["cover"], fpros=x["fpros"])


def snaps():
    return sorted(model.SNAPS.glob("mchc*.txt")) + sorted(model.SNAPS.glob("yahoo-*.json"))


def rep(path):
    return _quiet(model.replay, path)
