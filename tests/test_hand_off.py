"""Hand off and Go on: the press types into the one idle session, its note closes it, and Go on starts a fresh one with the note.
On a made-up vault and clock, with made-up terminals: nothing is started."""
import json
import os
import unittest
from unittest import mock

import test_page_buttons as base
from test_steps import A, B, MIN, ts
from core import buttons, road


class HandOff(base.Buttons):
    def setUp(self):
        super().setUp()
        self.typed, self.hidden, self.shut, self.state, self.extra = [], [], [], {1: "idle"}, []
        self.status = {}
        fakes = {"terminals": lambda wait=None: [*(self.term(p) for p in self.state if p not in self.shut), *self.extra], "state_of": lambda t: t["status"]["state"],
                 "send": lambda address, text: self.typed.append((address, text)), "close_tab": lambda address: self.shut.append(int(address[1:])),
                 "start_hidden": lambda name, folder, argv: self.hidden.append((folder, argv)) or "h1"}
        for patch in (mock.patch.object(ts, "ALONE", True), *(mock.patch.object(ts.app, n, f) for n, f in fakes.items())):
            patch.start()
            self.addCleanup(patch.stop)

    def term(self, pid):
        return {"address": f"t{pid}", "foreground": {"pid": pid}, "status": {"state": self.state[pid]}, "labels": {}, "created_ms": 0}

    def working(self, sid=A):
        """One session open on the topic, on step 1, idle."""
        self.planned()
        self.begins(sid, step="1")
        self.be(sid)
        os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def row(self):
        ts.look()
        return next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == "search")

    def ids(self):
        return [b["id"] for half in ("show", "more") for b in self.row()["buttons"][half]]

    def said(self):
        return self.row()["buttons"]["say"]

    def press(self):
        self.later(1)
        return ts.topic_hand_off("search")

    def note(self, text="Built half. Left: the tests.", held=None, sid=A):
        self.later(1)
        self.be(sid)
        try:
            return ts.handed_off(text, held)
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def ended(self, pid=1):
        self.closed(pid)
        self.state.pop(pid, None)

    def go_on(self):
        self.later(1)
        return ts.topic_start("search")

    def test_press_note_closed_go_on(self):
        self.working()
        self.assertIn("hand-off", self.ids())
        self.assertIn("handing off", self.press())
        ((address, words),) = self.typed
        self.assertEqual(address, "t1")
        for part in ("start nothing new", "push and send nothing", "handed-off", "--held", "no yes"):
            self.assertIn(part, words)
        self.assertEqual((self.said(), "hand-off" in self.ids()), ("Handing off…", False))
        self.assertEqual(self.press(), "handing off already")
        self.assertEqual(len(self.typed), 1)
        ts.look()
        self.assertEqual(self.shut, [])  # no note yet
        self.state[1] = "working"
        self.note()
        ts.look()
        self.assertEqual(self.shut, [])  # noted, and not yet idle
        self.state[1] = "idle"
        ts.look()
        self.assertEqual(self.shut, [1])
        self.ended()
        self.assertEqual(self.stands(), ("stopped", "Handed off: it waits for Go on"))
        self.assertEqual(self.ticks(), "x...")  # the step was never ticked
        self.assertEqual(next(b["label"] for b in self.row()["buttons"]["show"]), "Go on")
        self.assertIn("without a tab", self.go_on())
        ((folder, argv),) = self.hidden
        self.assertEqual((folder, argv[1], self.option(argv, "--step")), (ts.VAULT, "impl", "1"))
        self.assertIn("Built half. Left: the tests.", argv[-1])
        line = ts.session_lines()[self.option(argv, "--session-id")]
        self.assertTrue(line["note"])
        with self.assertRaises(ts.Stop):  # two presses at once start one
            ts.topic_start("search")
        self.assertEqual(len(self.hidden), 1)

    def test_held_nothing_closes_and_the_page_says_why(self):
        self.working()
        self.press()
        self.note(None, held="a migration is half run")
        ts.look()
        self.assertEqual((self.shut, self.said()), ([], "Not handed off: a migration is half run"))
        self.assertIn("hand-off", self.ids())  # it may be pressed again
        self.press()
        self.assertEqual(self.said(), "Handing off…")

    def test_idle_without_a_word(self):
        self.working()
        self.press()
        self.later(10 * MIN)
        self.assertEqual(self.said(), "No note came. It is still open.")
        self.assertIn("hand-off", self.ids())
        self.assertEqual(self.shut, [])

    def test_with_a_card_open_the_desk_a_private_session_or_a_dialog_it_is_refused(self):
        self.working()
        self.state[1] = "blocked"
        with self.assertRaisesRegex(ts.Stop, "question"):
            self.press()
        self.state[1] = "working"
        with self.assertRaisesRegex(ts.Stop, "at work"):
            self.press()
        self.state[1] = "idle"
        with mock.patch.object(ts, "why_private", lambda *a: "it read one"), self.assertRaisesRegex(ts.Stop, "private"):
            self.press()
        self.be(A)
        ts.ask("proj", "Which colour?", topic="search")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        with self.assertRaisesRegex(ts.Stop, "card"):
            self.press()
        self.assertNotIn("hand-off", self.ids())
        self.assertEqual(self.typed, [])

    def test_no_close_while_a_session_it_started_runs_or_a_card_is_open(self):
        self.working()
        self.press()
        self.note()
        self.extra.append({"address": "t7", "parent": "t1", "die_with_parent": True, "status": {"state": "working"}})
        ts.look()
        self.assertEqual(self.shut, [])
        self.extra.clear()
        self.be(A)
        ts.ask("proj", "Which colour?", topic="search")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        ts.look()
        self.assertEqual(self.shut, [])

    def test_a_session_presses_neither(self):
        self.working()
        self.be(B)
        for call in (lambda: ts.topic_hand_off("search"), lambda: ts.topic_start("search")):
            with self.assertRaisesRegex(ts.Stop, "only"):
                call()
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertEqual((self.typed, self.hidden), ([], []))

    def test_a_note_without_a_press_is_not_saved(self):
        self.working()
        with self.assertRaisesRegex(ts.Stop, "nobody pressed"):
            self.note()
        self.press()
        with self.assertRaisesRegex(ts.Stop, "nobody pressed"):
            self.note(sid=B)
        with self.assertRaisesRegex(ts.Stop, "say one"):
            self.note(None)
        with self.assertRaisesRegex(ts.Stop, "under"):
            self.note("x" * 4001)  # it goes whole into the next session's first message

    def test_a_start_that_failed_leaves_the_note_waiting(self):
        self.working()
        self.press()
        self.note()
        ts.look()
        self.ended()
        with mock.patch.object(ts.app, "start_hidden", side_effect=ts.Stop("hc failed")), self.assertRaises(ts.Stop):
            self.go_on()
        self.assertEqual(next(b["label"] for b in self.row()["buttons"]["show"]), "Go on")
        self.go_on()
        self.assertEqual(len(self.hidden), 1)

    def went_on(self, seconds):
        """The session's words go on this long after now."""
        when = ts.local_time(ts.datetime.datetime.fromtimestamp(ts.time.time() + seconds, ts.datetime.timezone.utc).isoformat())
        return mock.patch.object(ts, "session_facts", lambda: {A: {"cwd": ts.VAULT, "last": when}})

    def test_work_after_the_note_is_not_closed_away(self):
        self.working()
        self.press()
        self.note()
        with self.went_on(10 * MIN):
            ts.look()
            self.assertEqual(self.shut, [])
            self.assertIn("went on after its note", self.said())
            self.assertIn("hand-off", self.ids())
            self.later(1)
            self.press()  # a new note is asked for
            self.assertEqual(len(self.typed), 2)
            ts.look()
            self.assertEqual(self.shut, [])
        self.note("All of it now.")
        ts.look()
        self.assertEqual(self.shut, [1])

    def test_no_close_while_an_answer_waits_for_it(self):
        self.working()
        self.press()
        self.note()
        with mock.patch.object(ts, "held_for_asker", lambda sid, mid: [{"id": "m1"}]):
            ts.look()
        self.assertEqual(self.shut, [])

    def test_a_session_turned_private_hands_nothing_on(self):
        self.working()
        self.press()
        with mock.patch.object(ts, "why_private", lambda *a: "it read one"):
            with self.assertRaisesRegex(ts.Stop, "private"):
                self.note("A made-up secret")
            self.note(None, held="a made-up secret")
        held = [e for e in ts.topic_lines() if e.get("is") == "held"]
        self.assertEqual([(e.get("private"), e.get("by")) for e in held], [(True, A)])
        self.assertFalse([m for m in ts.book().log() if m.get("handoff")])

    def test_a_note_whose_session_turned_private_later_reaches_no_other(self):
        self.working()
        self.press()
        self.note()
        ts.look()
        self.ended()
        with mock.patch.object(ts, "why_private", lambda *a: "it read one"), self.assertRaisesRegex(ts.Stop, "private"):
            self.go_on()
        self.assertEqual(self.hidden, [])

    def test_the_desk_hears_that_it_is_a_hand_off(self):
        self.working()
        self.press()
        told = []
        with mock.patch.object(ts, "ALONE", False), mock.patch.object(ts, "to_front_desk", lambda mid, text, own=None: told.append(text)):
            self.note()
        self.assertRegex(told[0], "Handed off.*Go on.*Built half")
        self.assertEqual(next(m["text"] for m in ts.book().log() if m.get("handoff")), "Built half. Left: the tests.")

    def test_the_fresh_session_keeps_hold_of_the_note(self):
        """It counts as private until its first words are read, and what its own first command writes of it has only the open half of its line."""
        self.working()
        self.press()
        self.note()
        ts.look()
        self.ended()
        with mock.patch.object(ts, "why_private", lambda sid, at: None if sid == A else "nobody can tell yet"):
            self.go_on()
            new = self.option(self.hidden[0][1], "--session-id")
            with mock.patch.object(ts, "HIDE", True):
                self.later(1)
                ts.put_session(new, pid=9)
        self.assertEqual(ts.session_lines()[new]["pid"], 9)
        self.assertIsNone(ts.topics_work()["search"]["note"])

    def test_a_later_report_on_the_step_ends_the_wait(self):
        self.working()
        self.press()
        self.note()
        ts.look()
        self.ended()
        self.begins(B, step="1", pid=2)
        self.says(B, "Built", left="nothing")
        self.ended(2)
        self.assertNotIn("Go on", [b.get("label") for b in self.row()["buttons"]["show"]])

    def test_a_gone_folder_starts_nothing(self):
        self.working()
        self.press()
        with mock.patch.object(ts, "session_facts", lambda: {A: {"cwd": f"{ts.VAULT}/gone"}}):
            self.note()
        self.ended()
        with self.assertRaisesRegex(ts.Stop, "gone"):
            self.go_on()
        self.assertEqual(self.hidden, [])

    def test_with_a_front_desk_go_on_opens_a_tab_and_the_desk_is_not_asked(self):
        self.working()
        self.press()
        self.note()
        ts.look()
        self.ended()
        with mock.patch.object(ts, "ALONE", False), mock.patch.object(ts, "hand_over", side_effect=AssertionError):
            self.go_on()
        self.assertEqual((len(self.opened), self.hidden), (1, []))
        self.assertNotIn("--dispatched", self.opened[0])

    def test_from_the_phone(self):
        self.working()
        row = next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"] if t["name"] == "search")
        self.assertIn("hand-off", buttons.pressable({**row, "project": "proj"}))
        self.assertIn("hand-off", road.ON_TOPIC)
        self.assertIn("hand-off", road.SINCE[12])


if __name__ == "__main__":
    unittest.main()
