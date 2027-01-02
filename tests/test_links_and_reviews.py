"""A link and a review for topics. What the phone is sent of a topic's links, and a topic made for a review
(`topic new --kind review`): its one step is Review, so Start opens a review session and never a build. On a made-up vault and clock."""
import json
import os
import unittest
from unittest import mock

import test_page_buttons as base
from paths import stand_in
import test_start_to_desk as desk
from test_steps import A, ts


class Review(base.Buttons):
    to_desk, waiting = desk.HandOver.to_desk, desk.HandOver.waiting

    def press(self):
        self.later(1)
        return ts.topic_start("audit")

    def row(self):
        ts.look()
        return next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == "audit")

    def setUp(self):
        super().setUp()
        self.desk, self.open = [], True
        patch = mock.patch.object(ts, "to_front_desk", self.to_desk)
        patch.start()
        self.addCleanup(patch.stop)

    def made(self):
        self.later(1)
        ts.topic_new("audit: look over the change", self.label, "review")

    def test_its_one_step_is_review(self):
        self.made()
        self.assertEqual([s["name"] for s in self.row()["steps"]], ["Review"])
        # what holds its step is no note: nothing offers it to be read
        self.assertNotIn("kind:review", json.dumps([ts.overview(), ts.shown_there(set(), 99)[0]], default=str) + ts.topic_text("audit"))

    def test_the_desk_is_told_to_start_a_review_and_not_to_plan_or_build(self):
        self.made()
        self.press()
        (got,) = self.desk
        for words in ("for step review", "launch review", "without a tab"):
            self.assertIn(words, got)
        self.assertNotIn("plan first", got)

    def test_by_itself_a_review_session_begins_and_is_told_nothing_of_a_plan(self):
        self.made()
        began = []
        with mock.patch.object(ts, "ALONE", True), mock.patch.object(ts.app, "start_hidden", lambda name, folder, argv: began.append(argv) or "t9"):
            self.press()
        (argv,) = began
        self.assertEqual((argv[1], argv[argv.index("--step") + 1], self.opened), ("review", "review", []))
        self.assertNotIn("approved plan", argv[-1])

    def test_a_review_session_takes_the_handover_and_the_step(self):
        self.made()
        self.press()
        self.begins(A, kind="review", topic="audit")
        self.assertEqual(self.waiting(), [])
        self.assertEqual(self.row()["state"], "works")

    def test_from_the_command_line_and_no_other_kind(self):
        self.later(1)
        self.assertEqual(ts.main(["topic", "--project", self.label, "--kind", "review", "--", "new", "audit: look over it"]), 0)
        self.assertEqual([s["name"] for s in self.row()["steps"]], ["Review"])
        with self.assertRaisesRegex(ts.Stop, "review"):
            ts.topic_new("shelves: put some up", self.label, "build")


class Links(base.Buttons):
    def to_phone(self):
        ts.look()
        return json.dumps(ts.shown_there(set(), 99)[0], default=str)

    def test_the_phone_gets_an_ordinary_link_and_never_a_private_one(self):
        self.later(1)
        ts.topic_new("audit: look over the change", self.label)
        ts.topic_log("item", "audit", ref="github:owner/open#1")
        ts.topic_log("item", "audit", ref="github:owner/hidden#2", hidden=True)
        self.later(1)
        with mock.patch.object(ts, "private_caller", lambda: True):
            ts.topic_new("hush: a private one", self.label)
        ts.topic_log("item", "hush", ref="github:owner/secret#3")
        got = self.to_phone()
        self.assertIn('{"ref": "github:owner/open#1", "url": "https://github.com/owner/open/issues/1"}', got)
        for ref in ("owner/hidden", "owner/secret"):
            self.assertNotIn(ref, got)

    def test_one_that_a_session_hung_goes_when_that_session_turns_private(self):
        self.later(1)
        ts.topic_new("audit: look over the change", self.label)
        with stand_in(ts, "cmd_projects", "own_id", lambda: A):
            ts.topic_log("item", "audit", ref="github:owner/turned#4")
        ts.topic_log("item", "audit", ref="github:owner/open#1")
        self.assertIn("owner/turned#4", self.to_phone())
        with stand_in(ts, "cmd_projects", "labelled", lambda: {A: {"private": True}}):
            got = self.to_phone()
        self.assertNotIn("owner/turned", got)
        self.assertIn("github:owner/open#1", got)

    def test_a_review_topic_is_done_once_its_review_leaves_nothing(self):
        self.later(1)
        ts.topic_new("audit: look over the change", self.label, "review")
        state = lambda: next(t["state"] for p in ts.glance()["projects"] for t in p["topics"] if t["name"] == "audit")
        for left, then in (("one thing", False), ("nothing", True)):
            self.begins(A, kind="review", topic="audit")
            self.later(1)
            with stand_in(ts, "cmd_projects", "own_id", lambda: A):
                os.environ["CLAUDE_CODE_SESSION_ID"] = A
                try:
                    ts.report("looked", result="It was looked over", left=left)
                finally:
                    del os.environ["CLAUDE_CODE_SESSION_ID"]
            self.ends()
            self.later(1)
            ts.look()
            self.assertEqual(state() == "done", then, state())


if __name__ == "__main__":
    unittest.main()
