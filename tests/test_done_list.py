"""Signing off what is done: OK, Not right and what came out, with the real `task-session` on a made-up vault,
and the phone's presses over the real road."""
import json
import os
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401 (first: it says where the code is, and makes the settings)
import shapes
import test_phone_press
from test_steps import A, MIN, ts
from core import buttons, road, topics

class Base(test_phone_press.Base):
    def setUp(self):
        super().setUp()
        ts.topic_steps("shed", "70-search")
        ts.topic_step("shed", "plan", "done")
        self.later(1)

    def done(self, name="shed", said="It stands.", see="Look out of the window"):
        self.later(1)
        ts.topic_done(name)
        self.later(1)
        if said:
            ts.topic_result(name, said, see)
        self.later(1)

    def another(self, name, said="It is there.", **more):
        ts.topic_new(f"{name}: {name.capitalize()}", "proj")
        self.done(name, said, **more)

    def row(self, name="shed"):
        ts.look()
        return next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == name)

    def signed(self, *names):
        return [bool(self.row(n)["signed"]) for n in names or ("shed",)]

    def ids(self, row):
        return [b["id"] for half in ("show", "more") for b in row["buttons"][half]]

    def told(self):
        return [m for m in ts.book().log() if m.get("on_topic")]


class SignsOff(Base):
    def test_a_result_without_how_to_see_it_says_so(self):
        ts.topic_done("shed")
        self.assertIn("--see is missing", ts.topic_result("shed", "It stands."))
        self.assertNotIn("--see", ts.topic_result("shed", "It stands.", "Look out of the window"))

    def test_ok_take_back_and_the_numbers_stay(self):
        before = self.row()
        self.assertFalse({"ended", "signed", "came_out"} & set(before))
        self.done()
        row, side = self.row(), lambda: ([(p["project"], p["done"], p["state"], p["first"]) for p in ts.overview()["projects"]], ts.overview()["lines"])
        self.assertEqual((bool(row["signed"]), row["came_out"]["text"], row["came_out"]["see"], self.ids(row)), (False, "It stands.", "Look out of the window", ["ok", "not-right"]))
        numbers = side()
        ts.topic_ok("shed")
        row = self.row()
        self.assertEqual((row["state"], bool(row["signed"]), self.ids(row), side()), ("done", True, ["ok-off"], numbers))
        lines = len(ts.topic_lines())
        ts.topic_ok("shed")  # so already
        self.assertEqual(len(ts.topic_lines()), lines)
        ts.topic_ok("shed", off=True)
        self.assertEqual((self.signed(), side()), ([False], numbers))

    def test_reopened_and_done_again_it_is_on_the_list_again_with_nothing_said_yet(self):
        self.done()
        ts.topic_ok("shed")
        self.later(1)
        ts.topic_reopen("shed")
        self.assertRaises(ts.Stop, ts.topic_ok, "shed")
        self.done(said=None)
        row = self.row()
        self.assertEqual((bool(row["signed"]), row["came_out"]), (False, None))

    def test_built_on_once_more_its_sentence_is_old_but_a_look_changes_nothing(self):
        self.done()
        ts.topic_ok("shed")
        self.begins(A, kind="review", topic="shed")
        self.says(A, "Looked", left="nothing")
        self.closed()
        self.assertEqual((self.signed(), self.row()["came_out"]["text"]), ([True], "It stands."))
        self.later(MIN)
        self.begins(A, topic="shed", step="1")
        self.says(A, "Built", left="nothing")
        self.closed()
        self.done(said=None) if self.row()["state"] != "done" else None
        row = self.row()
        self.assertEqual((row["state"], bool(row["signed"]), row["came_out"]), ("done", False, None))

    def test_ok_to_all_signs_what_was_on_the_screen_and_leaves_the_rest(self):
        self.done()
        self.another("gate")
        self.another("bare", None)
        with mock.patch.object(ts, "private_caller", lambda: True):
            ts.topic_new("secret: Secret", "proj")
        self.done("secret")
        shown = max(max(self.row(n)["ended"], self.row(n)["came_out"]["at"]) for n in ("shed", "gate"))
        self.later(5)
        self.another("late")  # while the list was open
        self.later(5)
        ts.topic_result("bare", "Now it is said.")  # and this one's sentence nobody has read
        everyone = [self.row(n)["id"] for n in ("shed", "gate", "bare", "late", "secret")]
        got = ts.topic_ok_all("proj", str(shown), everyone)
        self.assertIn("signed off: 2. Not signed: 3", got)
        self.assertEqual(self.signed("shed", "gate", "bare", "late", "secret"), [True, True, False, False, False])
        self.assertRaises(ts.Stop, ts.topic_ok_all, "proj", "soon", everyone)

    def test_ok_to_all_leaves_one_that_was_finished_before_but_is_done_only_now(self):
        """Its report and its sentence are older than the newest on the screen; it is done since its session was closed, a moment ago."""
        ts.topic_new("tap: Tap", "proj")
        self.begins(A, topic="tap")
        self.says(A, "Built", left="nothing")
        self.later(1)
        ts.topic_result("tap", "It is mended.")
        self.another("gate")
        self.another("fence")
        ts.look()
        there = [t for p in ts.overview()["projects"] for t in p["topics"] if t["state"] == "done"]
        self.assertEqual({t["name"] for t in there}, {"gate", "fence"})
        until = max(max(t["ended"], t["came_out"]["at"]) for t in there)
        self.closed()
        row = self.row("tap")
        self.assertEqual((row["state"], max(row["ended"], row["came_out"]["at"]) < until), ("done", True))
        self.assertIn("signed off: 2. Not signed: 1", ts.topic_ok_all("proj", str(until), [t["id"] for t in there]))
        self.assertEqual(self.signed("tap", "gate", "fence"), [False, True, True])

    def test_every_state_of_it_fits_the_saved_shape(self):
        self.done()
        self.another("bare", None)
        self.another("signed")
        ts.topic_ok("signed")
        self.another("wrong", see=None)
        with mock.patch.object(ts, "to_front_desk", lambda *a, **k: None):
            ts.topic_not_right("wrong", "It leans")
        with mock.patch.object(ts, "private_caller", lambda: True):
            ts.topic_new("secret: Secret", "proj")
        self.done("secret")
        ts.look()
        shapes.check("task-session-glance", json.loads(json.dumps(ts.overview())))
        shapes.check("task-session-messages", json.loads(json.dumps(ts.messages())))

    def test_with_no_front_desk_it_can_still_be_put_back(self):
        self.done()
        row = {**self.row(), "project": "proj"}
        self.assertEqual([b["id"] for b in buttons.of("topic", row, True)["show"]], ["ok", "reopen"])
        self.assertEqual([b["id"] for b in buttons.of("topic", row)["show"]], ["ok", "not-right"])

    def test_a_session_is_refused_and_nothing_is_written(self):
        self.done()
        lines = len(ts.topic_lines())
        for env in ({"CLAUDE_CODE_SESSION_ID": A}, {"CLAUDE_CODE_SESSION_ID": A, "GI_PRIVATE": "1"}, {"CODEX_THREAD_ID": "x"}, {"GI_JOB": "x"}):
            with mock.patch.dict(os.environ, env):
                for do in (lambda: ts.topic_ok("shed"), lambda: ts.topic_ok("shed", off=True), lambda: ts.topic_ok_all("proj", str(ts.time.time()), [self.row()["id"]]), lambda: ts.topic_not_right("shed", "No")):
                    self.assertRaises(ts.Stop, do)
        self.assertEqual((len(ts.topic_lines()), self.told()), (lines, []))

class NotRight(Base):
    def desk(self, there):
        typed = []
        patch = mock.patch.object(ts, "to_front_desk", lambda mid, text, own=None: typed.append((mid, text)) or (ts.note_passed(mid, "sent", bare=True) or "a1" if there else None))
        patch.start()
        self.addCleanup(patch.stop)
        return typed

    def test_with_the_desk_open_and_closed_the_words_arrive_once_and_it_is_planned_first(self):
        self.another("first")
        ts.topic_reopen("first")
        ts.topic_order(["first"])
        for there in (True, False):
            with self.subTest(desk=there):
                typed = self.desk(there)
                self.done()
                before = len(self.told())
                self.assertIn("has your words" if there else "No front desk", ts.topic_not_right("shed", "It leans  to the left"))
                self.assertEqual((len(typed), len(self.told())), (1, before + 1))
                self.assertIn("It leans to the left", typed[0][1])
                waiting = [m["id"] for m in ts.waiting_reports()]
                self.assertEqual(typed[0][0] in waiting, not there)
                planned = [t["name"] for p in ts.glance()["projects"] for t in p["topics"] if t["state"] == "planned"]
                self.assertEqual((self.stands("shed"), planned[0]), (("planned", "Not right: It leans to the left"), "shed"))
                self.assertEqual(self.row()["page"]["came"][-1]["text"], "It leans to the left")
                self.assertRaises(ts.Stop, ts.topic_not_right, "shed", "Again")
        self.assertIn("It leans to the left", ts.reports())
        ts.reports(taken=[self.told()[-1]["id"]])
        self.assertEqual(ts.waiting_reports(), [])

    def test_the_line_goes_when_a_session_begins_or_it_is_put_off(self):
        self.desk(False)
        self.done()
        ts.topic_not_right("shed", "It leans")
        self.later(1)
        day = (ts.datetime.date.fromtimestamp(ts.time.time()) + ts.datetime.timedelta(days=7)).isoformat()
        ts.topic_blocked("shed", "Put off", until=day)
        self.assertEqual(self.stands("shed")[0], "blocked")
        ts.topic_unblock("shed")
        self.assertEqual(self.stands("shed"), ("planned", "Not right: It leans"))
        self.begins(A, topic="shed", step="1")
        self.assertEqual(self.stands("shed")[0], "works")
        self.says(A, "Straight now", left="nothing")
        self.closed()
        self.assertNotIn("Not right", self.stands("shed")[1])

    def test_private_words_go_nowhere_and_a_private_topic_isnt_named(self):
        typed = self.desk(False)
        self.done()
        self.assertRaises(ts.Stop, ts.topic_not_right, "shed", "See private/Diary.md")
        self.assertRaises(ts.Stop, ts.topic_not_right, "shed", "  ")
        with mock.patch.object(ts, "private_caller", lambda: True):
            ts.topic_new("secret: Secret plans", "proj")
        self.done("secret")
        ts.topic_not_right("secret", "It leans")
        self.assertNotIn("ecret", typed[0][1])
        with open(ts.book().record.path) as f:
            self.assertNotIn("It leans", f.read())


class OnThePhone(Base):
    def project(self):
        return next(p for p in self.phone()["projects"] if p["project"] == "proj")

    def test_ok_take_back_and_not_right_from_the_phone(self):
        self.done()
        self.carry()
        there = self.the_topic("Shed")
        self.assertEqual((bool(there["signed"]), there["came_out"]["text"], self.ids(there), there["do"]), (False, "It stands.", ["ok", "not-right"], ["say", "ok", "not-right"]))
        self.assertIsNone(self.does_press("ok"))
        self.assertEqual(self.states(), [("ok", "waiting", None)])
        self.assertEqual((self.minute(), self.signed(), bool(self.the_topic("Shed")["signed"])), (1, [True], True))
        self.assertIsNotNone(self.does_press("ok"))
        self.assertIsNone(self.does_press("ok-off"))
        self.assertEqual((self.minute(), self.signed(), bool(self.the_topic("Shed")["signed"])), (1, [False], False))
        self.assertIsNotNone(self.does_press("not-right", ""))
        self.assertIsNotNone(self.does_press("not-right", "pin: 884422"))
        name = self.fresh_name()
        for _ in range(2):
            self.assertIsNone(self.does_press("not-right", "It leans", name=name))
        self.assertEqual((self.minute(), self.became()[-1]), (1, ("taken", None)))
        self.assertEqual((self.minute(), len(self.told()), self.stands("shed")), (0, 1, ("planned", "Not right: It leans")))
        self.assertEqual((self.the_topic("Shed")["state"], self.the_topic("Shed")["line"]), ("planned", "Not right: It leans"))
        self.assertNotIn("884422", self.on_hermes())

    def test_cut_off_after_the_words_were_saved_they_arrive_once(self):
        self.done()
        self.carry()
        self.assertIsNone(self.does_press("not-right", "It leans"))
        self.later(1)
        self.link.sync()
        put = ts.book().record.write
        with mock.patch.object(type(ts.book().record), "write", lambda rec, e: put(e) if e["ev"] != "taken" else (_ for _ in ()).throw(OSError("cut off"))):
            ts.take_page_presses()
        self.assertEqual((len(self.told()), self.stands("shed")[0]), (1, "planned"))
        self.later(road.CLAIM + 1)
        self.minute()
        self.assertEqual((len(self.told()), len(ts.waiting_reports()), self.became()[-1]), (1, 1, ("taken", None)))

    def test_ok_to_all_from_the_phone(self):
        self.done()
        self.another("gate")
        self.another("bare", None)
        self.carry()
        project = self.project()
        until = max(max(t["ended"], t["came_out"]["at"]) for t in project["topics"] if t["state"] == "done" and t["came_out"])
        self.later(1)
        self.another("late")
        until = " ".join([str(until), *(t["id"] for t in project["topics"])])
        for bad in ("", "soon", "1e9", "-1", "5.5", f"{until} shed"):
            self.assertIsNotNone(self.does_press("ok", bad, title=None, ident=project["id"]), bad)
        self.assertIsNone(self.does_press("ok", until, title=None, ident=project["id"]))
        self.assertEqual([(p["do"], p["state"]) for p in self.project()["pressed"]], [("ok", "waiting")])
        self.assertEqual((self.minute(), self.signed("shed", "gate", "bare", "late")), (1, [True, True, False, False]))
        self.assertEqual(self.project()["pressed"], [])

    def test_an_ok_that_comes_late_doesnt_sign_what_was_finished_since(self):
        self.done()
        self.carry()
        self.assertIsNone(self.does_press("ok"))  # Hermes or the Mac is away now
        self.later(60)
        ts.topic_reopen("shed")
        self.done()
        self.assertEqual((self.minute(), self.became()[-1], self.signed()), (1, ("unused", "moved"), [False]))

    def test_a_private_topic_has_nothing_there_and_a_press_on_it_is_refused(self):
        with mock.patch.object(ts, "private_caller", lambda: True):
            ts.topic_new("secret: Secret", "proj")
        self.done("secret", "Bilby matters")
        self.carry()
        there = next(t for p in self.phone()["projects"] for t in p["topics"] if t.get("private"))
        self.assertFalse({"ended", "signed", "came_out", "buttons", "do"} & set(there))
        for do in ("ok", "not-right"):
            self.assertIsNotNone(self.does_press(do, "No" if do == "not-right" else "", ident=there["id"]))
            self.forged(card=there["id"], do=do, text="No" if do == "not-right" else "")
        self.minute()
        self.assertEqual((self.became(), self.signed("secret"), self.told()), ([("unused", "private")] * 2, [False], []))
        self.assertNotIn("ilby", self.on_hermes())

    def test_neither_side_is_offered_a_word_it_doesnt_know(self):
        self.done()
        for c in ts.hub.copies(ts.book().record):
            c.hear(road=4)
        ts.cmd_views.write_views()
        self.link.sync()
        there = self.the_topic("Shed")
        self.assertEqual((self.ids(there), there["do"]), ([], ["say"]))
        self.assertEqual(self.signed(), [False])
        self.link.sync()
        ts.cmd_views.write_views()
        self.link.sync()
        self.assertEqual(self.ids(self.the_topic("Shed")), ["ok", "not-right"])
        for c in ts.hub.copies(self.on_there()):
            c.hear(road=4)
        self.assertIn("older version", self.does_press("ok", "5.5 0123456789abcdef", title=None, ident=self.project()["id"]))


class TheRule(unittest.TestCase):
    def test_every_new_word_is_on_the_list_and_withheld_from_an_older_side(self):
        self.assertEqual(road.unknown(road.VERSION), ())
        self.assertEqual(set(road.unknown(0)) - set(road.ON_TOPIC), set())
        self.assertEqual(max(road.SINCE), road.VERSION)
        self.assertEqual(topics.STANDS["done"], "Done")


if __name__ == "__main__":
    unittest.main()
