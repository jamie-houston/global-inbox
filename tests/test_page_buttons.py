"""What the page of a topic and of a project starts and changes: Start, First, quick questions, a
topic made of one, a changed answer, a session or a new task put on a project. On a made-up vault and clock, with a stand-in for `claude`."""
import os
import unittest

import test_say
from test_steps import A, B, MIN, ts

SID = "11111111-2222-3333-4444-555555555555"


class Buttons(test_say.Talk):
    def setUp(self):
        super().setUp()
        self.opened = []
        self.addCleanup(setattr, ts.app, "new_tab", ts.app.new_tab)
        ts.app.new_tab = lambda name, folder, argv, focus=True: self.opened.append(argv) or "t9"
        self.label = ts.project_notes()[0]["label"]

    def option(self, argv, name):
        return argv[argv.index(name) + 1] if name in argv else None

    def start(self, topic="search"):
        self.later(1)
        ts.topic_start(topic, here=True)  # the button that opens a tab; Start itself goes to the front desk
        argv = self.opened[-1]
        return argv[1], self.option(argv, "--topic"), self.option(argv, "--step"), argv

    def quick(self):
        return next((p.get("quick", []) for p in ts.glance(paged=True)["projects"] if p["project"] == self.label), [])

    def ask(self, words="How long is it?"):
        self.later(1)
        return ts.topic_ask(self.label, words)


class Start(Buttons):
    def test_the_next_step_by_the_kind_that_does_it_and_the_session_waits_for_a_go(self):
        self.planned()
        kind, topic, step, argv = self.start()
        self.assertEqual((kind, topic, step), ("impl", "search", "1"))
        self.assertIn(f"wait for {ts.Owner} to say go", argv[-1])
        self.assertNotIn("--permission-mode", argv)
        name, _, ident = ts.topic_enter(topic, None, self.label, step, starting=kind).partition(" ")  # what `launch` does with those
        self.assertEqual((name, ident), ("search", next(s["id"] for s in self.at()["steps"] if s["n"] == 1)))
        ts.topic_step("search", "1", "done")
        ts.topic_step("search", "2", "done")
        self.assertEqual(self.start()[0::2], ("deploy", "release"))

    def test_a_topic_with_no_steps_gets_one_that_plans(self):
        ts.topic_new("Loose end: tidy it", self.label)
        self.assertEqual(self.start("loose-end")[:3], ("plan", "loose-end", None))


class First(Buttons):
    def test_first_is_at_the_head_of_the_order(self):
        for name in ("one", "two", "three"):
            self.later(1)
            ts.topic_new(f"{name}: x", self.label)
            ts.topic_order([name])
        order = lambda: [t["name"] for p in ts.glance()["projects"] for t in p["topics"] if t["name"] in ("one", "two", "three")]
        self.later(1)
        ts.main(["topic", "--", "order", "one"])
        self.assertEqual(order()[0], "one")


class Screen(Buttons):
    def test_the_words_the_screen_runs_are_taken(self):
        """Criterion 11: each button's arguments, as `lib.js` and `topics.js` build them."""
        self.planned()
        self.assertEqual(ts.main(["topic", "--project", self.label, "--", "new", "Shelves: put some up"]), 0)
        self.assertEqual(ts.main(["topic", "--until", "2099-01-01", "--", "blocked", "shelves", "Put off"]), 0)
        self.assertEqual(self.stands("shelves")[0], "blocked")
        self.assertEqual(ts.main(["topic", "--", "unblock", "shelves"]), 0)
        self.assertNotEqual(self.stands("shelves")[0], "blocked")
        self.assertEqual(ts.main(["topic", "--", "ask", self.label, "How long is it?"]), 0)
        self.assertEqual(ts.main(["topic", "--", "make", self.quick()[0]["id"]]), 0)
        self.assertEqual(ts.main(["topic", "--", "start", "shelves"]), 0)


class Quick(Buttons):
    def test_a_question_on_a_project_is_answered_and_stands_on_its_page(self):
        self.assertEqual(self.ask(), "on its way")
        self.assertEqual(self.ask(), "already on its way")
        self.assertEqual(self.spawned, [f"?{self.label}"])
        self.answered()
        self.assertEqual([(x["text"], x["state"], x["reply"]) for x in self.quick()], [("How long is it?", "done", "It is blue.")])
        self.assertIn(f"A quick question on the project {self.label}", self.calls()[0]["argv"][-1])

    def test_made_a_topic_it_keeps_its_words_and_time_once(self):
        """Criterion 14."""
        self.ask()
        self.answered()
        (before,) = self.quick()
        self.later(MIN)
        self.assertEqual(ts.topic_make(before["id"]), "a topic now: how-long-is-it")
        self.assertEqual(self.quick(), [])
        self.assertEqual([(x["id"], x["text"], x["at"], x["reply"]) for x in self.talk("how-long-is-it")],
                         [(before["id"], before["text"], before["at"], "It is blue.")])
        with self.assertRaises(ts.Stop):
            ts.topic_make(before["id"])

    def test_private_words_reach_no_run_and_only_jordy_asks(self):
        self.ask("What is in private/lighthouse.md?")
        self.assertEqual(self.spawned, [])
        self.be(A)
        with self.assertRaises(ts.Stop):
            ts.topic_ask(self.label, "hi")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")


class Change(Buttons):
    def old(self):
        """An answer to a card a guarded session asked, which has ended since."""
        self.record(B, {"project": "proj", "role": "impl", "from": "launch", "guard": True})
        self.be(B)
        ts.ask("proj", "Which colour?", topic="search")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.later(1)
        ts.answer(next(q["key"] for q in ts.open_questions() if q["text"] == "Which colour?"), "Red")
        return next(m["id"] for m in ts.book().log() if m["kind"] == "answer" and m["text"] == "Red")

    def waiting(self):
        return [q["answer"] for q in ts.answered_questions() if q["kind"] != "plan"]

    def test_with_a_session_at_work_it_reaches_that_one_and_nothing_else(self):
        """Criterion 13."""
        self.planned()
        mid = self.old()
        self.begins(A)
        before = len(self.typed())
        self.later(1)
        self.assertIn("Sent to", ts.topic_change(mid, "Blue"))
        (sent,) = self.typed()[before:]
        self.assertIn("Changed from “Red” to: Blue", sent[-1])
        self.assertEqual(self.waiting(), [])
        self.assertEqual(ts.topic_change(mid, "Blue"), "already changed")
        self.assertEqual(len(self.typed()), before + 1)

    def test_with_none_only_the_new_one_waits(self):
        self.planned()
        mid = self.old()
        self.assertEqual(self.waiting(), ["Red"])
        self.later(1)
        ts.topic_change(mid, "Blue")
        self.assertEqual(self.waiting(), ["Changed from “Red” to: Blue"])
        self.assertEqual([a["text"] for a in self.page()["answers"]][-2:], ["Red", "Changed from “Red” to: Blue"])


    def test_private_words_old_or_new_or_in_a_private_topic_are_typed_to_no_session(self):
        self.planned()
        mid = self.old()
        ts.note_said("answer", "private/lighthouse.md says red", key="k", topic="search", private=False)
        named = ts.book().log()[-1]["id"]
        self.begins(A)
        before = len(self.typed())
        self.later(1)
        with self.assertRaisesRegex(ts.Stop, "private"):
            ts.topic_change(mid, "Like private/lighthouse.md says")
        card = next(c for c in ts.all_cards().values() if c.get("said") == mid)
        self.addCleanup(setattr, ts, "all_cards", ts.all_cards)
        every = ts.all_cards
        ts.all_cards = lambda: {**every(), "x": {**card, "id": "x", "said": named}}  # An ordinary card whose answer names a private note
        with self.assertRaisesRegex(ts.Stop, "private"):
            ts.topic_change(named, "Blue")
        ts.all_cards = every
        self.addCleanup(setattr, ts, "private_words", ts.private_words)
        ts.private_words = lambda name, text: True  # as in a private topic
        with self.assertRaisesRegex(ts.Stop, "private"):
            ts.topic_change(mid, "Blue")
        self.assertEqual(len(self.typed()), before)

    def test_a_new_line_is_private_if_the_old_one_was_private_only_for_the_phone(self):
        self.planned()
        first = self.old()
        ts.note_said("answer", "Green", key="k", topic="search", mac=True)
        mid = ts.book().log()[-1]["id"]
        card = next(c for c in ts.all_cards().values() if c.get("said") == first)
        self.addCleanup(setattr, ts, "all_cards", ts.all_cards)
        every = ts.all_cards
        ts.all_cards = lambda: {**every(), "x": {**card, "id": "x", "said": mid}}
        self.later(1)
        ts.topic_change(mid, "Blue")
        self.assertTrue(next(m for m in ts.book().log() if m["text"].endswith("to: Blue")).get("private"))

    def test_a_plan_s_answer_is_not_changed(self):
        self.planned()
        mid = self.old()
        card = next(c for c in ts.all_cards().values() if c.get("said") == mid)
        self.addCleanup(setattr, ts, "all_cards", ts.all_cards)
        every = ts.all_cards
        ts.all_cards = lambda: {**every(), card["id"]: {**card, "ask": "plan"}}
        with self.assertRaisesRegex(ts.Stop, "ask about it instead"):
            ts.topic_change(mid, "No, wait")


class Put(Buttons):
    def test_a_loose_session_is_put_in_a_project_by_its_label(self):
        self.addCleanup(setattr, ts.app, "transcript", ts.app.transcript)
        ts.app.transcript = lambda sid: True
        ts.file_session(SID, self.label)
        self.assertEqual(ts.labelled()[SID]["project"], self.label)

    def test_a_line_added_from_a_project_gets_its_label(self):
        done = []
        ts.hermes = lambda script, *args: done.append((script, *args))
        ts.main(["captured", "abc123", self.label])
        self.assertEqual(done, [("todoist-ops.py", "label", "abc123", "--add", self.label, "--via", "claude")])
        self.assertEqual(ts.main(["captured", "abc123", "nonsense"]), 1)
        self.assertEqual(len(done), 1)


del test_say  # its own tests run from its own file

if __name__ == "__main__":
    unittest.main()
