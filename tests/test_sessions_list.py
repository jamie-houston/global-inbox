"""The sessions the Mac's list of all live ones gets from the record: `glance(running=…)`. Made-up data only."""
import json
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import test_steps  # noqa: E402
from core import topics  # noqa: E402
from test_steps import A, ts  # noqa: E402
from tools import sessions as real  # noqa: E402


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


class WhoGetsIt(test_steps.Base):
    def test_the_owners_screen_gets_it_and_an_agents_session_doesnt(self):
        """An ordinary session on a private topic has its own name there, and an agent sends what it reads to a model."""
        self.begins(A)
        self.assertIn(A, [e["id"] for e in ts.overview()["running"]])
        with mock.patch.object(ts, "HIDE", True):
            self.assertEqual(ts.overview()["running"], [])


class Windows(unittest.TestCase):
    def test_a_session_open_in_two_windows_names_both(self):
        with tempfile.TemporaryDirectory() as folder:
            for pid in (1, 2):
                with open(f"{folder}/{pid}.json", "w") as f:
                    json.dump({"sessionId": "s", "pid": pid, "entrypoint": "cli"}, f)
            shown = [{"address": f"t{pid}", "foreground": {"pid": pid}, "status": {"state": "idle"}} for pid in (1, 2)]
            with mock.patch.object(real, "SESSIONS", folder), mock.patch.object(real, "alive", lambda pid: True), mock.patch.object(real, "terminals", lambda: shown):
                self.assertEqual(sorted(real.open_now()["s"]["at"]), ["t1", "t2"])


if __name__ == "__main__":
    unittest.main()
