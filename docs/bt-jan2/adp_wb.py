import json, time, urllib.request
def get(u):
    for i in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
        except Exception as e: print("retry", e, flush=True); time.sleep(15 * (i + 1))
for y, want in ((2021, "20211018"), (2022, "20221017"), (2023, "20231022"), (2024, "20241020"), (2025, "20251019")):
    c = json.loads(get(f"https://archive.org/wayback/available?url=fantasypros.com/nba/adp/overall.php&timestamp={want}"))["archived_snapshots"].get("closest")
    print(y, c and c["timestamp"], flush=True); time.sleep(4)
    if c:
        b = get(f"https://web.archive.org/web/{c['timestamp']}id_/https://www.fantasypros.com/nba/adp/overall.php"); time.sleep(4)
        if b: open(f".worktrees/bt/adp/{y}_{c['timestamp']}.html", "wb").write(b); print("  ", len(b), flush=True)
