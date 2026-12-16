# the self-test with the rule on: the one assertion that states the old rule reads the new chance instead
import model
s = open("test_model.py", encoding="utf-8").read()
a = 'assert np.isclose(q.week_vec(["twin a"])[model.RAW.index("PTS")], (Q + 2 * rw) * q.p_week.at["twin a", "PTS"])'
assert s.count(a) == 1
s = s.replace(a, 'assert np.isclose(q.week_vec(["twin a"])[model.RAW.index("PTS")], (Q + sum(q._plays("twin a", d) for d in q.game_days("twin a", q.week_end)[1:])) * q.p_week.at["twin a", "PTS"])')
exec(compile(s, "test_model.py", "exec"), {"__name__": "__main__", "__file__": "test_model.py"})
