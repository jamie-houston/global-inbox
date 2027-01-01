"""The desk's line-up in Queue: what runs now and what the desk does next. Made-up data only."""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
from core import pace, topics

NOW = 1_800_000_000
N = {"build": 28, "review": 16, "build_long": 40, "review_long": 20, "builds": 20, "days": 3, "tests": 14}
COUNTS = {"all": N, "own": {}, "pace": 3}


def row(ident="a", state="works", live=(), built=False):
    return {"id": ident, "project": "p", "state": state, "place": 1, "built": built, "live": list(live),
            "steps": [{"kind": "build", "done": False}, {"kind": "review", "done": False}]}


class Times(unittest.TestCase):
    def test_tests_middle_is_of_the_last_ten(self):
        self.assertEqual(pace.tests_middle([6000] * 5 + [840] * 10), 14)
        self.assertEqual(pace.tests_middle([]), 0)

    def test_nothing_runs(self):
        mine = pace.times([row(state="planned")], COUNTS, NOW)["a"]
        self.assertEqual(mine["mins"], 28 + 16 + 14 + 15 + 15)
        self.assertNotIn("due", mine)

    def test_a_running_step_says_when_it_is_ready_and_what_is_behind_it(self):
        mine = pace.times([row(live=[("impl", NOW - 600)])], COUNTS, NOW)["a"]
        self.assertEqual((mine["due"], mine["after"]), (NOW - 600 + 73 * 60, 15))

    def test_built_has_only_tests_and_going_live_left(self):
        self.assertEqual(pace.times([row(state="stopped", built=True)], COUNTS, NOW)["a"]["mins"], 29)


def topic(reports, steps_done=False):
    steps = [{"id": "s1", "n": 1, "done": steps_done}, {"id": "r", "n": 0, "done": steps_done, "closing": "review"}]
    return {"steps": steps, "reports": reports, "sessions": [{"sid": "i", "step": "s1", "role": "impl"}, {"sid": "v", "step": "r", "role": "review"}]}


class Built(unittest.TestCase):
    def test_built_and_reviewed(self):
        closing, topics.closing_of = topics.closing_of, lambda s: s.get("closing")
        self.addCleanup(setattr, topics, "closing_of", closing)
        self.assertTrue(topics.built_and_reviewed(topic([{"by": "i"}, {"by": "v"}])))
        self.assertTrue(topics.built_and_reviewed(topic([], steps_done=True)))
        self.assertFalse(topics.built_and_reviewed(topic([{"by": "i"}])))
        self.assertFalse(topics.built_and_reviewed(topic([{"by": "i"}, {"by": "v", "unfinished": True}])))


if __name__ == "__main__":
    unittest.main()
