"""Does the advice replay give the same numbers twice? Run under two PYTHONHASHSEEDs and compare. <n> every nth team-day.
PYTHONHASHSEED=1 .venv/bin/python bt_advice_seed.py 12   (~45 s)"""
import sys; n = int(sys.argv[1]); sys.argv = sys.argv[:1]
import bt_advice as b, pandas as pd
R = pd.DataFrame([r for t in b.tasks()[5::n] for r in b.one(t)[0]])
R.to_pickle(b.OUT.parent / f"seed_{__import__('os').environ.get('PYTHONHASHSEED')}.pkl")
