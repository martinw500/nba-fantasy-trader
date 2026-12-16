"""Lillard day by day: what the feed said the night before, the model's chance for each game left (next 3), what happened; Scoot's lift."""
import model, json
from bt_inj_panel import asof, LOGS, DONE, shift
fix = dict(model.LISTED_LATE); k = "damian lillard"; s = "scoot henderson"
BOX = {(a, str(d)[:10]): m for a, d, m in zip(LOGS.key, LOGS.GAME_DATE, LOGS.MIN)}
T, slips, prev = "2026-11-27", 0, None
while T <= "2026-12-15":
    L = {}
    for r, v in (("now", {}), ("fix", fix)):
        model.LISTED_LATE = v; L[r] = asof(T); L[r]._week_p; L[r].bd = L[r]._back_day(k)
    a, b = L["now"], L["fix"]; i = a.inj.get(k)
    ret = i and i["return"]
    slips += bool(prev and ret and ret > prev and any(prev <= d < ret for d in a.sched["POR"])); prev = ret or prev
    ds = [d for d in a.sched["POR"] if d >= T][:3]
    days = set(a.game_days(k, a.week_end))
    P = lambda g: " ".join(f"{d[5:]} {100 * (g._plays(k, d) if d in days else 0):.0f}%" for d in ds)
    lift = lambda g: " ".join(f"{sum(x.MIN for (kk, j, f, u), x in g.lift.iterrows() if kk == s and j == k and f <= d < u):.1f}" for d in ds)
    out = " ".join(("played" if (k, d) in BOX else "sat") if d <= DONE else "?" for d in ds)
    print(f"{T} | {(i['note'].split('Lillard (calf) ')[-1][:48] if i else 'not listed')} | back {ret} (slips {slips}) | {P(a)} | {out} | Scoot lift {lift(a)}" + (f" | fix: {P(b)}; lift {lift(b)}; IL spot {a.bd} -> {b.bd}" if P(a) != P(b) else ""))
    T = shift(T, 1)
