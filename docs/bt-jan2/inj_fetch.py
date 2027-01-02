"""The NBA's official 5 PM ET injury report for every game day, 2021-22 to 2025-26: pdf -> text, kept. One at a time."""
import os, subprocess, sys, time, urllib.request, urllib.error
sys.path.insert(0, os.getcwd())
import model
D = ".worktrees/bt/nbainj"
miss = []
for s in ("2024-25", "2023-24", "2022-23", "2025-26", "2021-22"):
    for d in sorted({str(x.date()) for x in model.gamelogs(s).GAME_DATE}):
        out = f"{D}/{d}.txt"
        if os.path.exists(out):
            continue
        for h in ("05PM", "05_00PM", "06PM", "04PM"):
            try:
                b = urllib.request.urlopen(f"https://ak-static.cms.nba.com/referee/injury/Injury-Report_{d}_{h}.pdf", timeout=30).read()
                open(f"{D}/t.pdf", "wb").write(b)
                subprocess.run(["pdftotext", "-layout", f"{D}/t.pdf", out], check=True)
                break
            except urllib.error.HTTPError:
                pass
            except Exception as e:
                print(d, h, e, flush=True)
            time.sleep(0.4)
        else:
            miss.append(d)
        time.sleep(0.4)
    print(s, "done, missing so far", miss, flush=True)
