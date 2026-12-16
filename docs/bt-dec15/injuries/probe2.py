import time, model, json
t=time.time(); lg=model.replay('snapshots/yahoo-2026-12-15.json'); print('load',round(time.time()-t,1)); t=time.time()
w=lg.this_week(); print('this_week',round(time.time()-t,1)); print(w.keys())
print(json.dumps(w['streams'][:4],default=str)[:1800]); print(json.dumps(w['plan'],default=str)[:900])
