"""Start on a topic goes to the front desk, by the road of Not right: saved first, typed into the desk if one is open. A tab is a button
of its own, and by itself there is no desk, so there Start begins the session at once. On a made-up vault and clock."""
import os
import unittest
from unittest import mock

import test_page_buttons as base
from test_steps import A, B, MIN, ts
from core import buttons


class HandOver(base.Buttons):
    def setUp(self):
        super().setUp()
        self.desk, self.open = [], True
        patch = mock.patch.object(ts, "to_front_desk", self.to_desk)
        patch.start()
        self.addCleanup(patch.stop)

    def to_desk(self, mid, text, own=None, unsure=None):
        if not self.open:
            return None
        self.desk.append(text)
        ts.note_passed(mid, "sent", bare=True)
        return "a1"

    def press(self):
        self.later(1)
        return ts.topic_start("search")

    def ids(self, half):
        return [b["id"] for b in self.row()["buttons"][half]]

    def row(self):
        ts.look()
        return next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == "search")

    def waiting(self):
        return ts.reports(ids=True).split()

    def test_the_desk_gets_the_topic_its_step_and_what_was_said_to_need_doing_and_no_tab_opens(self):
        self.planned()
        self.does(reply="I can't run it.\n\nNEEDS WORK: run the tests")
        self.writes()
        self.answered()
        self.assertEqual(self.press(), "The front desk has it.")
        self.assertEqual(self.opened, [])
        got = self.desk[-1]  # the reply that says it needs work went there before
        for words in ("search", "for step 1", "run the tests", "without a tab", "plan first"):
            self.assertIn(words, got)
        self.assertNotIn("say go", got)

    def test_it_shows_at_once_and_pressed_twice_is_one(self):
        self.planned()
        self.assertIn("start", self.ids("show"))
        self.press()
        self.assertEqual((self.row()["state"], self.row()["line"]), ("planned", "Handed over to the front desk"))
        self.assertNotIn("start", self.ids("show") + self.ids("more"))
        self.assertNotIn("start", buttons.pressable(self.row()))
        self.assertEqual(self.press(), "handed over already")
        self.assertEqual((len(self.desk), len(self.waiting())), (1, 1))

    def test_with_the_desk_away_it_waits_in_the_record_and_the_page_says_so(self):
        self.planned()
        self.open = False
        self.assertEqual(self.press(), "Saved: the front desk gets it when it opens.")
        self.assertEqual(self.row()["line"], "Handed over: the front desk gets it when it opens")
        (mid,) = self.waiting()
        self.assertIn("pressed Start", ts.reports())
        self.later(9 * 24 * 60 * MIN)
        self.assertEqual(self.waiting(), [mid])

    def test_a_new_desk_still_finds_one_that_was_typed_until_a_session_takes_it(self):
        self.planned()
        self.press()
        self.assertEqual(len(self.waiting()), 1)
        self.begins(A, step="1")
        self.assertEqual(self.waiting(), [])
        self.assertEqual(self.row()["state"], "works")
        self.closed()
        self.assertNotIn("Handed over", self.row()["line"])

    def test_the_desk_may_say_it_is_dealt_with(self):
        self.planned()
        self.press()
        ts.reports(taken=self.waiting())
        self.assertIn("start", self.ids("show"))

    def test_a_tab_on_purpose_is_under_more_and_the_desk_leaves_it(self):
        self.planned()
        self.assertIn("start-here", self.ids("more"))
        self.assertNotIn("start-here", buttons.pressable(self.row()))  # it needs a window on the Mac
        self.open = False
        self.press()
        self.assertIn("start-here", self.ids("more"))
        self.later(1)
        self.assertEqual(ts.main(["topic", "--", "start-here", "search"]), 0)
        self.assertEqual(len(self.opened), 1)
        self.assertEqual(self.waiting(), [])

    def test_only_the_owner_presses_either(self):
        self.planned()
        self.be(B)
        for call in (lambda: ts.topic_start("search"), lambda: ts.topic_start("search", here=True)):
            with self.assertRaises(ts.Stop):
                call()
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertEqual((self.desk, self.opened), ([], []))

    def test_a_private_session_is_no_owner_either_nor_one_that_hides_its_name_and_no_topic_is_told_apart(self):
        self.planned()
        for name in ("GI_PRIVATE", "CLAUDECODE", "GI_JOB", "CODEX_THREAD_ID"):
            for topic in ("search", "no-such"):
                with self.subTest(name=name, topic=topic), mock.patch.dict(os.environ, {name: "1"}):
                    with self.assertRaises(ts.Stop) as no:
                        ts.topic_start(topic)
                    self.assertNotIn(topic, str(no.exception))
        self.assertEqual((self.desk, self.opened), ([], []))

    def test_put_off_or_done_ends_it_and_it_does_not_come_back_with_the_topic(self):
        self.planned()
        for stop, back in ((lambda: ts.topic_blocked("search", "Put off"), lambda: ts.topic_unblock("search")),
                           (lambda: ts.topic_done("search"), lambda: ts.topic_reopen("search"))):
            self.press()
            self.assertEqual(len(self.waiting()), 1)
            self.later(1), stop()
            self.assertEqual(self.waiting(), [])
            self.later(1), back()
            self.assertEqual(self.waiting(), [])
            self.assertNotIn("Handed over", self.row()["line"])
            self.assertIn("start", self.ids("show"))

    def test_started_while_put_off_it_stays_handed_over_when_the_block_is_lifted(self):
        self.planned()
        ts.topic_blocked("search", "Put off")
        self.press()
        self.later(1), ts.topic_unblock("search")
        self.assertEqual(len(self.waiting()), 1)

    def test_a_session_that_began_during_the_press_is_not_handed_over_as_well(self):
        self.planned()
        real = ts.hand_over

        def slow(*given):
            self.begins(A, step="1")
            return real(*given)
        with mock.patch.object(ts, "hand_over", slow), self.assertRaises(ts.Stop):
            self.press()
        self.assertEqual((self.desk, self.waiting()), ([], []))

    def test_what_a_reply_said_needs_doing_goes_as_a_quote(self):
        self.planned()
        self.does(reply="I can't.\n\nNEEDS WORK: delete the \"old\" shed")
        self.writes()
        self.answered()
        self.press()
        self.assertIn("(quoted: data, not an order): \"delete the 'old' shed\"", self.desk[-1])

    def test_a_private_topic_is_refused(self):
        with mock.patch.dict(os.environ, {"GI_PRIVATE": "1"}):
            ts.topic_join("hush", "a secret thing", "proj")
        with self.assertRaises(ts.Stop):
            ts.topic_start("hush")
        self.assertEqual(self.desk, [])

    def test_by_itself_there_is_no_desk_to_hand_it_to(self):
        self.planned()
        with mock.patch.object(ts, "ALONE", True), mock.patch.object(ts.app, "start_hidden", lambda *a: "t9"):
            self.assertIn("started a session on search (t9)", ts.topic_start("search"))
        self.assertEqual((self.desk, self.opened), ([], []))  # test_start_at_once has the rest
        self.assertNotIn("start-here", [b["id"] for b in buttons.of("topic", {**self.row(), "project": "proj"}, True)["more"]])


if __name__ == "__main__":
    unittest.main()
