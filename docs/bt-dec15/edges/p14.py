"""Apply the 14-active fix to a model.py (argv 1)."""
import sys
f=sys.argv[1]; s=open(f).read()
def rep(a,b):
    global s
    assert s.count(a)==1,(s.count(a),a[:80]); s=s.replace(a,b)
rep('''            lg, cut, stuck = pk
            w = lg._week_mine(punt)
            out = {**w, "pairs": {**w["pairs"], **{q: cut for q in stuck}},
                   **({"keys": w["keys"] + [cut], "until": {**w["until"], cut: prev(self.today)}} if self.sched else {})}
''','''            lg, cuts, stuck = pk
            w, cuts = lg._week_mine(punt), [c for c in cuts if c not in self.il[me]]  # one picked in his IL slot never played
            out = {**w, "pairs": {**w["pairs"], **dict(zip(stuck, cuts))},
                   **({"keys": w["keys"] + cuts, "until": {**w["until"], **{c: prev(self.today) for c in cuts}}} if self.sched else {})}
''')
a=s.index('''        """(the league with Who to drop's overall pick gone'''); b=s.index('''        return self._dropc[key]

    def _week_side(self''')
s=s[:a]+'''        """(the league with Who to drop's overall pick gone and the players stuck in IL slots activated today, the
        picks, the players activated) while a player stuck in an IL slot means a drop (Q30); else None. drops() is the
        one place a pick is made (cached by punt, against the snapshot's opponent, as the panel shows it).
        Dec 15: as many picks as drops are needed, each on the league after the one before (two back the same day left
        14 active), and a pick can be a stuck player himself (he's gone, nobody's activated for him: it returned None,
        so _leaning() activated him as a 14th active player: Nov 14, title 30.2 -> 43.5% before any move)."""
        key = ("pick", tuple(punt))
        if key not in self._dropc:
            self._dropc[key] = None  # drops() scores copies with nobody stuck; this guards a loop all the same
            me, lg, cuts, stuck = self.me, self, [], self._stuck() if self.mode != "points" else []
            # Nov 30 (Kuzma): no drop while out players can park, his slot freed once he's moved (roster_check's count)
            while stuck and len(lg._playing(lg.rosters[me])) + len(stuck) - len(lg._parkable(len(stuck))) > self.roster_n and (
                    name := lg.drops(punt)["picks"].get("overall")):
                k = self.find(name)
                cuts, stuck = cuts + [k], [x for x in stuck if x != k]
                lg = lg._copy({me: [x for x in lg.rosters[me] if x != k]}, [*lg.fa, k], {me: lg.il[me] - {k}})
            if cuts:
                self._dropc[key] = lg._copy({}, lg.fa, {me: lg.il[me] - set(stuck)}), cuts, stuck
'''+s[b:]
rep('''for q in stuck if q in mine],''','''for q in stuck if q in mine and ends.get(q, "9") >= self.today],''')
open(f,'w').write(s)
