"""NBA official injury reports (5 PM ET, one per game day 2021-22 to now) -> reports.csv. Run from the repo copy's root."""
import re, subprocess, sys, time, unicodedata, urllib.request, urllib.error
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pandas as pd
D = Path(__file__).parent; SE = ["2021-22","2022-23","2023-24","2024-25","2025-26","2026-27"]
DATA = Path("/private/tmp/claude-501/s/278286460529/scratchpad/bt/league/data")
G = pd.concat([pd.read_csv(DATA/f"gamelogs_{s}.csv", usecols=["PLAYER_ID","PLAYER_NAME","TEAM_ABBREVIATION","TEAM_NAME","GAME_ID","GAME_DATE","MIN"]).assign(season=s) for s in SE])
G["GAME_DATE"] = G.GAME_DATE.str[:10]
def get(d):
    f = D/"pdf"/f"{d}.pdf"
    if f.exists() and f.stat().st_size > 1000: return d, True
    for tag in (("05PM","05_00PM") if d < "2025-12-20" else ("05_00PM","05PM")):
        for t in range(3):
            try:
                b = urllib.request.urlopen(f"https://ak-static.cms.nba.com/referee/injury/Injury-Report_{d}_{tag}.pdf", timeout=30).read()
                f.write_bytes(b); time.sleep(0.2); return d, True
            except urllib.error.HTTPError as e:
                if e.code in (403,404): break
                time.sleep(2)
            except Exception: time.sleep(2)
    return d, False
norm = lambda s: re.sub(r"[^a-z]", "", re.sub(r"\b(jr|sr|ii|iii|iv|v)\b\.?", "", unicodedata.normalize("NFKD", s).encode("ascii","ignore").decode().lower()))
TEAMS = sorted(set(G.TEAM_NAME), key=len, reverse=True); AB = dict(zip(G.TEAM_NAME, G.TEAM_ABBREVIATION))
ST = r"(Out|Doubtful|Questionable|Probable|Available)"
def parse(d):
    f = D/"pdf"/f"{d}.pdf"
    txt = subprocess.run(["pdftotext","-layout",str(f),"-"],capture_output=True,text=True).stdout
    rows, gd, gt, mu, tm, seen, missed, stamp = [], None, None, None, None, 0, 0, None
    for cl in re.split(r"\n\s*\n", txt.replace("\f","\n\n")):
        for ln in cl.split("\n"):
            if m := re.search(r"Injury Report:\s*(\S+ \S+ \S+)", ln): stamp = m[1]
        lines = [l for l in cl.split("\n") if l.strip() and "Injury Report:" not in l and not re.search(r"Game Date\s+Game Time|^\s*Page\s*\d", l)]
        pend = []
        for l in lines:
            if m := re.search(r"(\d\d/\d\d/\d{4})", l): gd = f"{m[1][6:]}-{m[1][:2]}-{m[1][3:5]}"
            if m := re.search(r"(\d\d:\d\d) \(ET\)", l): gt = m[1]
            if m := re.search(r"\b([A-Z]{3}@[A-Z]{3})\b", l): mu = m[1]
            for t in TEAMS:
                if re.search(r"(^|\s)"+re.escape(t)+r"(\s{2,}|$)", l): tm = t; break
            if "NOT YET SUBMITTED" in l: rows.append([d,stamp,gd,gt,mu,AB.get(tm),"","NOT YET SUBMITTED",""]); continue
            m = re.search(r"(?:^|\s{2,})([^\s,][^,]*?(?:,\s*| )\S.*?)\s+"+ST+r"(?:\s+(.*))?$", l) if re.search(r"\s"+ST+r"(\s|$)", l) else None
            if m:
                seen += 1; nm = re.split(r"\s{2,}", m[1].strip())[-1]
                if "," not in nm: missed += 1
                la, _, fi = nm.partition(","); rows.append([d,stamp,gd,gt,mu,AB.get(tm),f"{fi.strip()} {la.strip()}".strip(),m[2]," ".join(pend+[m[3] or ""]).strip()]); pend = []
            else:
                part = re.split(r"\s{2,}", l.strip())[-1]
                if re.search(r"@|\(ET\)|\d\d/\d\d/\d{4}", part) or part in TEAMS: continue
                if rows and rows[-1][0]==d and not pend and any(re.search(r"\s"+ST+r"(\s|$)", x) for x in lines[:lines.index(l)]): rows[-1][8] = (rows[-1][8]+" "+part).strip()
                else: pend.append(part)
    return rows, seen, missed
if __name__ == "__main__":
    days = sorted(set(G.GAME_DATE))
    with ThreadPoolExecutor(4) as ex: got = list(ex.map(get, days))
    bad = [d for d, ok in got if not ok]; print(len(days), "game days,", len(bad), "missing", bad[:20])
    R, seen, missed = [], 0, 0
    with ThreadPoolExecutor(4) as ex:
        for r, s, m in ex.map(parse, [d for d, ok in got if ok]): R += r; seen += s; missed += m
    r = pd.DataFrame(R, columns="report_date stamp game_date tip_et matchup team player status reason".split())
    r["season"] = [next((s for s in SE if f"{s[:4]}-09-01" <= (x or "") <= f"20{s[5:]}-08-31"), None) for x in r.report_date]
    ids = {}
    for s, n, t, i in G[["season","PLAYER_NAME","TEAM_ABBREVIATION","PLAYER_ID"]].drop_duplicates().itertuples(index=False):
        ids[s,t,norm(n)] = i; ids.setdefault((s,norm(n)), i)
    r["PLAYER_ID"] = [ids.get((s,t,norm(p))) or ids.get((s,norm(p))) for s,t,p in zip(r.season,r.team,r.player)]
    pl = G.set_index(["PLAYER_ID","GAME_DATE"]).MIN; pl = pl[~pl.index.duplicated()]
    r["min_played"] = [pl.get((i,g)) if i==i and i is not None else None for i,g in zip(r.PLAYER_ID,r.game_date)]
    r["team_played"] = [x in S for S in [set(zip(G.TEAM_ABBREVIATION,G.GAME_DATE))] for x in zip(r.team,r.game_date)]
    r.to_csv(D/"reports.csv", index=False)
    print(len(r), "rows; status lines", seen, "without a comma", missed)
    q = r[r.status!="NOT YET SUBMITTED"]; same = q[(q.report_date==q.game_date)&q.team_played]
    print("same-day rows by season and share matched to a player id\n", same.groupby("season").PLAYER_ID.agg(["size", lambda x: round(x.notna().mean(),3)]))
    k = same[same.PLAYER_ID.notna()&~same.reason.str.contains("G League",na=False)]
    print("share who played, by listed status\n", k.assign(p=k.min_played.notna()).pivot_table(index="season",columns="status",values="p",aggfunc="mean").round(3)); print(k.status.value_counts())
    print("no reason", round((same.reason.fillna("")=="").mean(),3), "| unmatched examples", same[same.PLAYER_ID.isna()].player.value_counts().head(12).to_dict())
