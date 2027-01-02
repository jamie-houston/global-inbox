"""Start where there is no front desk: the session begins without a tab, gets one when it is stuck, and is closed once it is over.
On a made-up vault and clock, with made-up terminals: nothing is started."""
import json
import os
import subprocess
import unittest
from unittest import mock

import test_page_buttons as base
from test_steps import A, MIN, ts
from core import settings


class Alone(base.Buttons):
    def setUp(self):
        super().setUp()
        self.hidden, self.tabs, self.shut = {}, [], []
        fakes = {"start_hidden": self.starts, "terminals": lambda wait=None: list(self.hidden.values()), "in_sight": self.tabs.append, "close_tab": self.closes,
                 "tab_of": lambda address: {"id": address, "active": address in self.front} if address in self.tabs else None}
        self.front = []
        for patch in (mock.patch.object(ts, "ALONE", True), *(mock.patch.object(ts.app, n, f) for n, f in fakes.items())):
            patch.start()
            self.addCleanup(patch.stop)

    def starts(self, name, folder, argv):
        n = len(self.hidden) + 1
        self.hidden[n] = {"address": f"h{n}", "argv": argv, "labels": {ts.app.STARTED: name}, "foreground": {"pid": n}, "status": {"state": "working"}, "created_ms": ts.time.time() * 1000}
        return f"h{n}"

    def closes(self, address):
        self.shut.append(address)
        n = int(address[1:])
        self.hidden.pop(n)
        os.remove(f"{ts.app.SESSIONS}/{n}.json")

    def press(self):
        self.planned()
        self.later(1)
        return ts.topic_start("search")

    def sid(self, n=1):
        return self.option(self.hidden[n]["argv"], "--session-id")

    def registers(self, n=1):
        """What Claude and the hook write once it really runs."""
        sid = self.sid(n)
        self.record(sid, {"project": "proj", "role": "impl", "from": "launch", "topic": "search", "step": next(s["id"] for s in self.at()["steps"] if s["n"] == 1)})
        ts.write(f"{ts.app.SESSIONS}/{n}.json", json.dumps({"pid": n, "sessionId": sid, "cwd": "/"}))
        self.speaks(sid, "user", "go")
        ts.look()
        return sid

    def is_now(self, state, n=1):
        self.hidden[n]["status"]["state"] = state

    def test_it_begins_without_a_tab_and_is_told_to_ask_on_cards(self):
        self.assertIn("without a tab", self.press())
        self.assertEqual(self.opened, [])
        argv = self.hidden[1]["argv"]
        self.assertEqual((argv[1], self.option(argv, "--topic"), self.option(argv, "--step")), ("impl", "search", "1"))
        self.assertIn("--dispatched", argv)
        self.assertNotIn("--permission-mode", argv)
        self.assertNotIn("say go", argv[-1])
        for words in ("goes on a card", "begin now", "If it has no approved plan"):
            self.assertIn(words, argv[-1])
        self.assertNotIn("skill `overview`", argv[-1])  # it isn't installed here

    def test_the_skill_is_named_where_it_is(self):
        with mock.patch.object(ts, "OVERVIEW_SKILL", __file__):  # any file that is there
            self.press()
        self.assertIn("skill `overview` says how you ask", self.hidden[1]["argv"][-1])

    def test_the_topic_shows_it_at_once_and_a_second_press_starts_nothing(self):
        self.press()
        self.assertEqual(self.stands(), ("works", "The box"))
        with self.assertRaises(ts.Stop):
            ts.topic_start("search")
        self.assertEqual(len(self.hidden), 1)

    def test_a_press_that_failed_leaves_the_topic_as_it_was(self):
        for wrong in (ts.Stop("hc failed"), subprocess.TimeoutExpired(["hc"], 60)):
            with self.subTest(wrong), mock.patch.object(ts.app, "start_hidden", side_effect=wrong), self.assertRaises(type(wrong)):
                self.press()
            self.assertNotEqual(self.stands()[0], "works")

    def test_at_trust_this_folder_it_is_the_persons_turn_and_it_gets_a_tab_once(self):
        self.press()
        self.is_now("blocked")  # and Claude has written nothing of it yet
        self.later(5 * MIN)
        for _ in range(3):
            ts.look()
        self.assertEqual((self.tabs, self.stands()[0]), (["h1"], "needs"))

    def test_one_that_never_got_going_gets_a_tab(self):
        self.press()
        ts.look()
        self.assertEqual(self.tabs, [])
        self.later(ts.STARTING + 1)
        ts.look()
        self.assertEqual(self.tabs, ["h1"])

    def test_one_that_is_over_is_closed_and_its_step_is_ticked(self):
        self.press()
        sid = self.registers()
        self.says(sid, "Built", left="nothing")
        self.later(1)
        ts.look()
        self.assertEqual(self.shut, [])  # still at work: its last words come after the report
        self.is_now("idle")
        ts.look()
        self.assertEqual((self.ticks(), self.shut), ("xx..", ["h1"]))

    def over(self, **more):
        self.press()
        sid = self.registers()
        self.says(sid, "Built", **more)
        self.is_now("idle")
        return sid

    def test_unfinished_it_stays(self):
        self.over(unfinished=True)
        self.later(MIN), ts.look()
        self.assertEqual(self.shut, [])

    def test_with_a_card_of_its_own_open_it_stays(self):
        sid = self.over()
        self.be(sid)
        ts.ask("proj", "Which colour?", topic="search")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.later(MIN), ts.look()
        self.assertEqual(self.shut, [])

    def test_opened_by_the_person_or_with_its_tab_in_front_it_stays(self):
        self.over()
        self.hidden[1]["labels"][ts.app.OPENED] = "1"
        self.later(MIN), ts.look()
        self.assertEqual(self.shut, [])
        del self.hidden[1]["labels"][ts.app.OPENED]
        self.tabs.append("h1"), self.front.append("h1")
        ts.look()
        self.assertEqual(self.shut, [])

    def test_one_that_start_did_not_begin_is_never_touched(self):
        self.over()
        self.hidden[1]["labels"].clear()
        self.later(MIN), ts.look()
        self.is_now("blocked"), ts.look()
        self.assertEqual((self.shut, self.tabs), ([], []))

    def test_no_session_gives_a_tab_or_closes_one(self):
        self.over()
        self.later(MIN)
        self.be(A)
        ts.look()
        self.assertEqual(self.shut, [])

    def test_a_devin_session_keeps_its_tab(self):
        real = settings.get
        with mock.patch.object(settings, "get", lambda name, *a: "devin" if name == "session_agent" else real(name, *a)):
            self.press()
        self.assertEqual((self.hidden, len(self.opened)), ({}, 1))
        self.assertNotIn("--dispatched", self.opened[0])

    def test_with_a_front_desk_a_session_that_is_gone_ends_also_while_herdr_is_away(self):
        self.press()
        self.later(ts.STARTING + 1)
        with mock.patch.object(ts, "ALONE", False), mock.patch.object(ts.app, "terminals", side_effect=ts.Stop("away")), \
                mock.patch.object(ts.app, "running_now", lambda: ({A: [99]}, False)):
            ts.look()
        self.assertEqual(ts.session_lines()[self.sid()]["state"], "ended")

    def test_with_a_front_desk_nothing_is_started_closed_or_given_a_tab(self):
        self.over()
        self.later(MIN)
        with mock.patch.object(ts, "ALONE", False):
            ts.look()
        self.assertEqual((self.shut, self.tabs), ([], []))


if __name__ == "__main__":
    unittest.main()
