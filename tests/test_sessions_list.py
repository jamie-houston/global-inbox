"""The sessions the Mac's list of all live ones gets from the record: `glance(running=…)`. Made-up data only."""
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from core import topics  # noqa: E402


def line(sid, **more):
    return {"sid": sid, "name": f"name {sid}", "state": "idle", "role": "impl", "project": "demo", "at": 100.0, "started": 50.0, "last": 90.0, **more}


class Running(unittest.TestCase):
    def glance(self, lines, running):
        cover = lambda e, text: "covered" if e.get("private") else text
        return topics.glance(time.time(), [], lines, {}, [], cover=cover, running=running)

    def test_every_running_one_with_its_name_covered(self):
        lines = [line("a"), line("b", private=True), line("c", role="desk", project="none"), line("d", state="ended"), line("e", state="works")]
        got = {e["id"]: e for e in self.glance(lines, {"a", "b", "c", "e"})["running"]}
        self.assertEqual(sorted(got), ["a", "b", "c", "e"])
        self.assertEqual((got["a"]["name"], got["b"]["name"], got["b"]["private"]), ("name a", "a private session", True))
        self.assertEqual((got["c"]["project"], got["c"]["role"]), ("", "desk"))
        self.assertEqual((got["a"]["since"], got["e"]["since"]), (90.0, 100.0))

    def test_not_asked_for_it_is_not_there(self):
        self.assertNotIn("running", topics.glance(time.time(), [], [line("a")], {}, []))


if __name__ == "__main__":
    unittest.main()
