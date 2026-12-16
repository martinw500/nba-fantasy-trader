# off switch = the original, to the digit; on = only listed players and their teammates move
import model_orig, model, numpy as np, sys
from bt_inj_panel import asof
import bt_inj_panel as bp
for T in ('2026-11-12','2026-11-27','2026-12-05','2026-12-12'):
    bp.model=model_orig; a=asof(T)
    bp.model=model; on=model.LISTED_LATE; model.LISTED_LATE={}; b=asof(T); model.LISTED_LATE=on; c=asof(T)
    same=np.abs(a.p_week[model.RAW].to_numpy(float)-b.p_week[model.RAW].to_numpy(float)).max(); wp=max([abs(a._week_p[x]-b._week_p.get(x,9)) for x in a._week_p] or [0])
    mv=(c.p_week.MIN-a.p_week.MIN); mv=mv[mv.abs()>.05].sort_values()
    print(T,'off vs original',same,wp,len(a._week_p)==len(b._week_p),'| on: teammates moved',len(mv), mv.tail(3).round(2).to_dict(), '| listed', {k:v[2] for k,v in c.gameday.items() if v[2]=='doubtful'})
