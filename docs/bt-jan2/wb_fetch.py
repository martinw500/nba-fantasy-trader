"""Archived copies of ESPN's NBA injury page, about every 9 days in season, one slow request at a time."""
import json, os, time, urllib.request, datetime as dt
D = ".worktrees/bt/espninj"
def get(u):
    for i in range(3):
        try:
            return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
        except Exception as e:
            print("  retry", e, flush=True); time.sleep(25 * (i + 1))
seen = {f[:8] for f in os.listdir(D)}
for y in (2023, 2024, 2022, 2021, 2025):
    d = dt.date(y, 11, 1)
    while d < dt.date(y + 1, 3, 20):
        want, d = d.strftime("%Y%m%d"), d + dt.timedelta(9)
        r = get(f"https://archive.org/wayback/available?url=espn.com/nba/injuries&timestamp={want}")
        time.sleep(3)
        try:
            c = json.loads(r)["archived_snapshots"]["closest"]
        except Exception:
            print(want, "none", flush=True); continue
        ts = c["timestamp"]
        if ts[:8] in seen or abs((dt.datetime.strptime(ts[:8], "%Y%m%d") - dt.datetime.strptime(want, "%Y%m%d")).days) > 8:
            print(want, "nearest", ts, "skipped", flush=True); continue
        b = get(f"https://web.archive.org/web/{ts}id_/{c['url'].split('/', 5)[-1]}")
        time.sleep(4)
        if b:
            seen.add(ts[:8]); open(f"{D}/{ts}.html", "wb").write(b); print(want, ts, len(b), flush=True)
