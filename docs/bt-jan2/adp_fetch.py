"""ESPN's average draft position and draft rank per past season -> data/adp_<season>.json {name: [adp, rank]}. All players."""
import json, time, urllib.request
for yr in (2022, 2023, 2024, 2025, 2026):
    only = {"players": {"limit": 2000, "sortPercOwned": {"sortPriority": 1, "sortAsc": False}}}
    req = urllib.request.Request(f"https://lm-api-reads.fantasy.espn.com/apis/v3/games/fba/seasons/{yr}/segments/0/leaguedefaults/3?view=kona_player_info", headers={"X-Fantasy-Filter": json.dumps(only)})
    ps = json.load(urllib.request.urlopen(req, timeout=60))["players"]
    out = {}
    for p in ps:
        p = p["player"]
        a = (p.get("ownership") or {}).get("averageDraftPosition") or 0
        r = ((p.get("draftRanksByRankType") or {}).get("ROTO") or {}).get("rank") or 0
        if 0 < a < 139.5 or r:
            out[p["fullName"]] = [round(a, 1) if 0 < a < 139.9 else None, r or None]
    s = f"{yr-1}-{yr%100:02d}"
    json.dump(out, open(f"data/adp_{s}.json", "w"), ensure_ascii=False)
    print(s, len(ps), "with adp", sum(v[0] is not None for v in out.values()), "ranks<=200", sum((v[1] or 999) <= 200 for v in out.values()))
    time.sleep(3)
