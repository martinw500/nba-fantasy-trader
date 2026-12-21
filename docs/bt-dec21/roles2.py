"""Dec 21, on roles.py's csv (argv[1]): FG% by the size of the role he really got (bigs / high-FG% apart), and how much of had() to net this week."""
import sys, numpy as np, pandas as pd
d = pd.read_csv(sys.argv[1]); d["p"] = d.pFGM / d.pFGA; d["r"] = d.aFGM - d.p * d.aFGA
def fg(x): return f"{100*x.r.sum()/x.aFGA.sum():+.2f} ±{196*np.sqrt((x.r**2).sum())/x.aFGA.sum():.2f}"
d = d[d.pMIN >= 12]
print("high-FG% players (line 56%+): lift ->", {f"{a}-{b}": (len(x := d[(d.p >= .56) & (d.bMIN >= a) & (d.bMIN < b)]), fg(x)) for a, b in ((0, .01), (.01, 2), (2, 4), (4, 99))})
print("others: lift ->", {f"{a}-{b}": (len(x := d[(d.p < .56) & (d.bMIN >= a) & (d.bMIN < b)]), fg(x)) for a, b in ((0, .01), (.01, 2), (2, 4), (4, 99))})
y = d[(d.bMIN >= 2)]
print("lifted 2+: real minutes against his un-lifted season minutes ->", {f"{a}..{b}": (len(x := y[(y.aMIN - y.rawMIN >= a) & (y.aMIN - y.rawMIN < b)]), fg(x)) for a, b in ((-99, 0), (0, 4), (4, 8), (8, 99))})
f = d[d.full]; un = f.rawMIN - (f.pMIN - f.bMIN)
print("share of had() netted, minutes error next week, full weeks (all; had 1+):")
for s in (1, .75, .5, .25, 0):
    e = (f.aMIN - (f.pMIN + (1 - s) * un)); h = f.had >= 1
    print(f"  {s}: {e.abs().mean():.4f}  {e[h].abs().mean():.4f} bias {e[h].mean():+.2f}  " + " ".join(f"{k[2:4]} {v[h.reindex(v.index)].abs().mean():.3f}" for k, v in e.groupby(f.season)))
