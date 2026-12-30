"""The box on top of Messages, pressed on the phone: `core/feed.py` writes the press on a made-up Hermes, the real road takes it to the real
`task-session` on a made-up vault, and the reply comes back. A press can only ask, unfile a question or make a topic of it. Made-up words only."""
import json
import os
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401 (first)
import test_phone_press
from test_steps import MIN, ts
from core import feed, hub

PRIVATE = "What does private/diary.md say?"


class Base(test_phone_press.Base):
    def shown(self):
        self.carry()
        return self.phone()["ask"]

    def presses_on(self, ident, do, words="", name=None):
        self.later(1)
        return feed.act(self.on_there(), lambda: [hub.Copy(self.there, "here")], ident, do, words, name or self.fresh_name())

    def ask(self, words):
        self.assertIsNone(self.presses_on(self.shown()["id"], "box", words))
        self.minute()
        self.runs()
        self.carry()

    def said(self):
        return [m for m in ts.book().log() if m["kind"] == "say"]

    def quick(self, project=None):
        rows = self.box(project)["quick"] if project else self.shown()["quick"]
        return [x for x in rows if x.get("box")]


class Asked(Base):
    def test_a_question_that_names_no_project_is_answered_once_and_shown_in_the_box(self):
        self.ask("How many cups in a liter?")
        row, = self.quick()
        self.assertEqual((row["text"], row["state"], bool(row["reply"])), ("How many cups in a liter?", "done", True))
        self.assertEqual(self.phone()["ask"]["pressed"], [])
        self.assertEqual(len(self.said()), 1)

    def test_it_sees_the_tasks_and_the_calendar_as_one_asked_on_the_mac(self):
        given = []

        def run(prompt, *a, sees=None, **kw):
            given.append(sorted(os.listdir(sees)))
            return {"text": "Pottery.", "sid": "run-1", "usd": 0.01, "secs": 1, "used": ["calendar"]}
        answers = lambda script, *a, **kw: json.dumps({"columns": {"todo": []}} if a else [])
        with mock.patch.multiple(ts, ALONE=False, OWN=False, hermes=answers, answer_claude=run):
            self.ask("When is pottery?")
        row, = self.quick()
        self.assertEqual(given, [["calendar.txt", "tasks.txt"]])
        self.assertIn("From your calendar, read at", row["reply"])

    def test_one_that_names_a_project_shows_there_and_is_taken_off_it(self):
        self.ask("Which colour for proj?")
        row, = self.quick("proj")
        self.assertEqual(self.phone()["ask"]["quick"], [])
        self.assertIsNone(self.presses_on(row["of"], "unfile"))
        self.minute()
        self.assertEqual((self.became()[-1][0], {m["project"] for m in self.said()}), ("taken", {None}))
        self.assertEqual(self.quick("proj"), [])
        self.assertEqual([x["text"] for x in self.quick()], ["Which colour for proj?"])

    def test_one_can_be_made_a_topic(self):
        self.ask("How many cups in a liter?")
        before = len(ts.topics_kept()[0])
        self.assertIsNone(self.presses_on(self.quick()[0]["of"], "make"))
        self.minute()
        self.assertEqual(len(ts.topics_kept()[0]), before + 1)

    def test_a_press_cut_off_after_its_words_were_saved_asks_once(self):
        self.ask("How many cups in a liter?")
        press = next(e for c in hub.copies(ts.book().record) for e in c.events if e.get("ev") == "press" and e["do"] == "box")
        later = {"runs": []}
        self.assertIsNone(ts.page_press(press, True, later))
        self.assertEqual((len(self.said()), later["runs"], self.said()[0]["over"]), (1, [], False))

    def test_it_waits_while_the_mac_sleeps(self):
        self.assertIsNone(self.presses_on(self.shown()["id"], "box", "How many cups in a liter?"))
        self.later(60 * MIN)
        self.assertEqual([(p["do"], p["state"]) for p in self.phone()["ask"]["pressed"]], [("box", "waiting")])
        self.assertEqual((self.said(), self.spawned), ([], []))

    def test_a_private_question_is_refused_and_one_asked_on_the_mac_sends_no_words(self):
        self.assertIsNone(self.presses_on(self.shown()["id"], "box", PRIVATE))  # typed there, so Hermes's own look doesn't know the path
        self.minute()
        self.assertEqual((self.became(), self.said(), self.spawned), ([("unused", "private")], [], []))
        self.later(1)
        ts.topic_ask(None, "Where is private/notes.md?")
        self.carry()
        self.assertNotIn("notes.md", self.on_hermes())
        self.assertEqual(self.quick(), [])

    def test_a_reply_that_a_second_look_holds_back_does_not_go(self):
        self.does(result="It is in private/diary.md")
        self.ask("How many cups in a liter?")
        self.assertNotIn("diary", self.on_hermes())


class OnlyThat(Base):
    """Nothing else gets in by these presses."""
    def untouched(self, before):
        self.minute()
        self.assertEqual((len(ts.topics_kept()[0]), [(m["text"], m["project"]) for m in self.said()], self.spawned, self.opened), before)

    def now(self):
        return len(ts.topics_kept()[0]), [(m["text"], m["project"]) for m in self.said()], list(self.spawned), list(self.opened)

    def test_the_box_takes_a_question_and_no_other_word(self):
        ident, before = self.shown()["id"], self.now()
        for do in ("ask", "say", "new", "room", "done", "start", "ok", "more", "make", "unfile", "desk", "seen"):
            with self.subTest(do):
                self.assertTrue(self.presses_on(ident, do, "Build a shed: now"))
        self.assertTrue(self.presses_on(ident, "box", ""))
        for do in ("ask", "say", "new", "room", "done", "start"):  # lines no page would have written
            self.forged(card=ident, do=do, text="Build a shed: now")
        self.untouched(before)

    def test_the_word_that_asks_works_on_nothing_but_the_box(self):
        self.carry()
        before = self.now()
        for ident in (self.the_topic("Shed")["id"], self.box("proj")["id"], "made-up"):
            self.assertTrue(self.presses_on(ident, "box", "How many cups in a liter?"))
            self.forged(card=ident, do="box", text="How many cups in a liter?")
        self.untouched(before)

    def test_unfile_and_make_take_no_words_and_only_a_question_from_the_box(self):
        self.ask("Which colour for proj?")
        box = self.quick("proj")[0]["of"]
        self.later(1)
        ts.topic_ask("proj", "And the lid?")  # asked on the project's own page
        self.answered_runs()
        other = next(x["of"] for x in self.box("proj")["quick"] if not x.get("box"))
        before = self.now()
        self.assertTrue(self.presses_on(box, "unfile", "Build a shed"))
        self.assertTrue(self.presses_on(box, "make", "Build a shed"))
        self.assertTrue(self.presses_on(other, "unfile"))
        self.assertTrue(self.presses_on("made-up", "unfile"))
        self.forged(card=other, do="unfile", text="")
        self.untouched(before)
        self.assertEqual({m["project"] for m in self.said()}, {"proj"})

    def answered_runs(self):
        self.runs()
        self.carry()


class Older(Base):
    def test_an_older_hub_is_sent_no_box_line(self):
        with mock.patch.object(feed.road, "VERSION", 7):
            self.link.sync()
            self.assertIsNone(self.shown())


if __name__ == "__main__":
    unittest.main()
