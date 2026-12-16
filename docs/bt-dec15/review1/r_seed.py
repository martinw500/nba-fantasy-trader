"""Turner stash: title after - before on the engine's own cuts, 10 seeds x 20k and 3 seeds x 100k (same seed both sides)."""
from rv import *
lg = M.load(what=M.whatif(), made=M.moves()); me = lg.me; k = lg.find("Myles Turner")
R, IL = list(lg.rosters[me]), set(lg.il[me])
B = lg._copy({me: R}, lg.fa, {me: IL}); A = lg._copy({me: R + [k]}, [x for x in lg.fa if x != k], {me: IL | {k}})
for sims, seeds in ((20000, range(10)), (100000, range(3))):
    d = [100 * (A.season(seed=s, sims=sims)["teams"][me]["title"] - B.season(seed=s, sims=sims)["teams"][me]["title"]) for s in seeds]
    print(M.__file__.split("/")[-2], f"{sims} sims: title gain by seed", [round(x, 2) for x in d], "mean %.2f sd %.2f" % (np.mean(d), np.std(d)))
