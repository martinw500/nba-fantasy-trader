import json, time, urllib.request
def get(u):
    for i in range(3):
        try: return urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0"}), timeout=60).read()
        except Exception as e: print("retry", e, flush=True); time.sleep(15 * (i + 1))
for src, want in (("hashtagbasketball.com/fantasy-basketball-adp", "20241020"), ("hashtagbasketball.com/fantasy-basketball-adp", "20251019"), ("fantasypros.com/nba/adp/overall.php", "20241025")):
    r = get(f"https://archive.org/wayback/available?url={src}&timestamp={want}"); time.sleep(4)
    c = json.loads(r)["archived_snapshots"].get("closest") if r else None
    print(src, want, c and c["timestamp"], flush=True)
    if c:
        b = get(f"https://web.archive.org/web/{c['timestamp']}id_/https://{src}"); time.sleep(4)
        if b: open(f".worktrees/bt/adp/{src[:5]}_{c['timestamp']}.html", "wb").write(b); print("  ", len(b), flush=True)
