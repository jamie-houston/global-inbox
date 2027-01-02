"""Run now on the speed look and the monthly review: a press on the Mac or the phone reaches the front desk once, as the
user's message, saved before it is sent. The real `task-session` on a made-up vault; nothing is reviewed."""
import fcntl
import json
import os
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401
import test_phone_press
from test_steps import ts
from core import feed, hub, reviews, road

OLD = "The Mac has an older version that can't take this yet."


class Runs(test_phone_press.Base):
    def setUp(self):
        super().setUp()
        os.environ["HOME"] = self.root  # where the review's locks and its stamp are
        os.makedirs(f"{self.root}/.local/state")
        self.typed_in = []
        desk = mock.patch.object(ts, "to_front_desk", lambda mid, text, *more, **kw: self.typed_in.append(text))
        desk.start()
        self.addCleanup(desk.stop)
        self.link.record, self.jobs_there = self.link.record, True
        self.link.jobs = lambda: [{"id": "mac-x", "group": "mac"}]
        self.carry()

    def phone_press(self, ident, do, name=None):
        self.later(1)
        return feed.act(self.on_there(), lambda: [hub.Copy(self.there, "here")], ident, do, "", name or self.fresh_name())

    def messages(self):
        return [m for m in ts.book().log() if m.get("review")]

    def waiting(self):
        return [m["id"] for m in ts.waiting_reports() if m.get("review")]

    def acts(self, ident="speed-look"):
        """What `monthly-review` leaves when it starts or plans one."""
        self.later(1)
        with open(reviews.path(ident, "asked"), "w") as f:
            f.write(str(ts.time.time()))

    def holds(self, ident, end):
        f = open(reviews.path(ident, end), "a")
        fcntl.flock(f, fcntl.LOCK_EX)
        self.addCleanup(f.close)
        return f

    def test_a_press_on_the_mac_is_saved_and_waits_with_the_desk_closed(self):
        with mock.patch.object(ts, "to_front_desk", lambda *a, **k: self.assertTrue(self.messages(), "saved before it is sent")):
            said = ts.review_run("speed-look", "now")
        self.assertIn("No front desk is open", said)
        m, = self.messages()
        self.assertIn("monthly-review speed now", m["text"])
        self.assertFalse(m.get("private"))
        self.assertEqual(self.waiting(), [m["id"]])
        self.assertEqual(reviews.state("speed-look", ts.said_log()), {"desk": "sent"})

    def handed_to_the_desk(self):
        """The press's words typed into a session that has a transcript, with its answer after them."""
        sid, m = "11111111-2222-3333-4444-555555555555", self.messages()[-1]
        os.makedirs(f"{self.root}/transcripts/p", exist_ok=True)
        with open(f"{self.root}/transcripts/p/{sid}.jsonl", "w") as f:
            for row in ({"type": "user", "message": {"content": m["text"]}},
                        {"type": "assistant", "message": {"stop_reason": "end_turn", "content": [{"type": "text", "text": "It runs."}]}}):
                f.write(json.dumps(row) + "\n")
        ts.handed(m["id"], sid, (sid, 0))
        there = mock.patch.object(ts.app, "PROJECTS", f"{self.root}/transcripts")
        there.start()
        self.addCleanup(there.stop)

    def test_once_a_session_has_it_the_screens_still_read_and_its_answer_is_found(self):
        ts.review_run("monthly-review", "tonight")
        self.handed_to_the_desk()
        row, = (r for r in ts.messages()["messages"] if r["kind"] == "discuss")
        self.assertEqual(row["came"]["text"], "It runs.")
        ts.cards()

    def test_words_kept_without_a_mark_are_not_seen_arriving_and_break_no_screen(self):
        """As a version before this one saved a press, and no mark, which is in every line, is never taken for one."""
        for mark in (None, "", "  "):
            ts.book().add(ts.said_line("discuss", "Run it.", mark=mark, private=False, review="monthly-review"))
            self.handed_to_the_desk()
            rows = [r for r in ts.messages()["messages"] if r["kind"] == "discuss"]
            self.assertEqual({r["came"] for r in rows}, {None})
            ts.cards()

    def test_the_words_say_which_review_and_when(self):
        ts.review_run("monthly-review", "tonight")
        self.assertIn("monthly-review tonight", self.typed_in[0])
        self.assertIn("Run tonight", self.typed_in[0])

    def test_the_command_carries_when_it_was_pressed(self):
        """So a desk that gets it late, or a second desk, starts no other run."""
        self.phone_press("monthly-review", "review-tonight")
        at = int(self.presses()[0]["at"])
        self.later(3600)
        self.minute()
        self.assertIn(f"monthly-review tonight --pressed {at}`", self.typed_in[0])

    def test_a_second_press_is_refused_until_the_desk_has_acted(self):
        ts.review_run("speed-look", "now")
        for when in ("now", "now"):
            self.assertRaises(ts.Stop, ts.review_run, "speed-look", when)
        ts.review_run("monthly-review", "now")  # each has its own
        self.assertEqual(len(self.messages()), 2)
        self.acts()
        self.assertEqual(reviews.state("speed-look", ts.said_log()), {})
        self.assertNotIn(self.messages()[0]["id"], self.waiting())
        ts.review_run("speed-look", "now")  # it started and ended: a new one may be asked

    def test_it_is_refused_while_one_runs_or_is_planned_and_a_dead_one_doesnt_stay(self):
        for end, said in (("lock", "runs"), ("planned", "tonight")):
            held = self.holds("monthly-review", end)
            self.assertEqual(reviews.state("monthly-review", [])["desk"], said)
            self.assertRaises(ts.Stop, ts.review_run, "monthly-review", "now")
            held.close()  # it died or ended: the lock goes with the process, the file stays
            self.assertEqual(reviews.state("monthly-review", []), {})
        self.assertEqual(self.messages(), [])

    def test_no_session_can_press_it(self):
        for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "GI_JOB", "GI_PRIVATE"):
            with self.subTest(name), mock.patch.dict(os.environ, {name: "1"}):
                self.assertRaises(ts.Stop, ts.review_run, "speed-look", "now")
        self.assertEqual((self.messages(), self.typed_in), ([], []))

    def test_off_and_on_are_a_switch_that_needs_no_desk(self):
        self.assertIn("Turned off", ts.review_run("stale-look", "off"))
        self.assertTrue(reviews.off("stale-look"))
        self.assertEqual(reviews.marked([], []), [{"id": "stale-look", "group": "look", "next": None, "off": True}])
        self.assertIn("by itself", ts.review_run("stale-look", "on"))
        self.assertFalse(reviews.off("stale-look"))
        self.assertIsNone(self.phone_press("stale-look", "review-off"))
        self.minute()
        self.assertTrue(reviews.off("stale-look"))
        self.assertEqual((self.messages(), self.typed_in), ([], []))

    def test_only_the_buttons_there_are(self):
        for ident, when in (("speed-look", "tonight"), ("weekly-checkin", "now"), ("monthly-review", "soon")):
            self.assertRaises(ts.Stop, ts.review_run, ident, when)
        self.assertEqual(self.phone_press("speed-look", "review-tonight"), "That isn't a button.")
        self.assertEqual(self.phone_press("nope", "review"), "That isn't a button.")
        self.assertEqual(self.presses(), [])

    def test_a_press_on_the_phone_reaches_the_desk_once(self):
        name = self.fresh_name()
        self.assertEqual([self.phone_press("speed-look", "review", name), self.phone_press("speed-look", "review", name), self.phone_press("speed-look", "review")], [None] * 3)
        self.assertEqual(len(self.presses()), 1)
        self.assertEqual(self.messages(), [])  # the Mac sleeps: it waits
        self.assertEqual(self.minute(), 1)
        self.assertEqual(self.minute(), 0)
        self.assertEqual((len(self.messages()), len(self.typed_in), self.became()), (1, 1, [("taken", None)]))

    def test_now_and_tonight_while_one_waits_are_one(self):
        self.assertIsNone(self.phone_press("monthly-review", "review-tonight"))
        self.assertEqual(self.phone_press("monthly-review", "review"), "One press waits for the Mac already.")
        self.assertEqual(len(self.presses()), 1)

    def test_pressed_on_both_it_is_sent_once(self):
        self.phone_press("speed-look", "review")
        self.later(1)
        ts.review_run("speed-look", "now")  # the Mac, before the phone's came over
        self.minute()
        self.assertEqual((len(self.messages()), self.became()), (1, [("unused", "busy")]))

    def test_one_that_comes_late_starts_no_second_run(self):
        self.phone_press("speed-look", "review")
        self.acts()  # run by hand, or from the Mac, and over by now
        self.later(3600)
        self.minute()
        self.assertEqual((self.messages(), self.became()), ([], [("unused", "ran")]))

    def test_cut_off_after_its_words_were_saved_it_is_not_saved_twice(self):
        self.phone_press("speed-look", "review")
        press = self.presses()[0]
        for _ in range(2):
            self.link.sync()
            ts.page_press(press, False, {"typed": []})
        self.assertEqual(len(self.messages()), 1)

    def test_an_older_mac_is_not_given_the_word(self):
        with mock.patch.object(road, "VERSION", 10):
            self.carry()
        self.assertEqual(self.phone_press("speed-look", "review"), OLD)
        self.assertEqual(self.presses(), [])


if __name__ == "__main__":
    unittest.main()
