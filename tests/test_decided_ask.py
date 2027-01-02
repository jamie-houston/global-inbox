"""Ask and Change on a project's Decisions page: who may press, that no line is lost, and who is told. Made-up sessions and notes."""
import datetime
import json
import os
import unittest

from paths import own, stand_in
import practice_lock

practice_lock.require()
from test_answers import DESK, OTHER, OWN, SECRET, WORKER, Scene
from test_decided import FILE

FENCE = "The fence is green. Jordy, 12-20, card `paint:fence`."
NOTE = os.path.join("areas", "home", "paint", f"{SECRET} private", "x")
LESSON = "The guitar lesson is 40 minutes. Sam, 12-21, the sheet. Only for new people. (was: 30)"


class Page(Scene):
    def setUp(self):
        super().setUp()
        self.path = os.path.join(self.vault, "areas", "home", "paint", "decisions.md")
        self.put(self.path, FILE)

    def text(self):
        with open(self.path, newline="") as f:
            return f.read()

    def change(self, words, old=FENCE, by=None, ok=True):
        return self.cmd("decide", "paint", words, f"--instead={old}", "--via", "screen", by=by, ok=ok)

    def typed(self, name):
        return [words for to, words in self.sent if to == name]


class Change(Page):
    def test_one_line_with_the_new_words_who_the_day_and_the_old_words(self):
        self.change("The fence is blue.")
        day = self.ts.record_decided.day(FILE, datetime.datetime.now())
        self.assertEqual(self.text(), FILE.replace("- " + FENCE, f"- The fence is blue. {own('Jordy')}, {day}, Overview. (was: {FENCE})"))

    def test_the_page_gives_each_line_as_it_stands(self):
        got = json.loads(self.cmd("decided", "paint", "--json"))
        found = [i["line"] for s in got["subjects"] for i in s["items"] if "line" in i]
        self.assertEqual(found, [FENCE, LESSON])

    def test_a_session_may_not_press_it(self):
        out = self.change("The fence is blue.", by=WORKER, ok=False)
        self.assertIn("screen", out)
        self.assertEqual(self.text(), FILE)

    def test_a_session_may_not_say_it_was_the_page(self):
        for where in ("Overview", "overview.", "the Overview tab"):
            out = self.cmd("decide", "paint", "The fence is blue.", "--instead", "fence is green", "--by", own("Jordy").lower(), "--where", where, by=WORKER, ok=False)
            self.assertIn("screen", out)
        self.assertEqual(self.text(), FILE)

    def test_a_line_that_stands_there_twice_is_told_as_that(self):
        twice = FILE + f"\n- {FENCE}\n"
        self.put(self.path, twice)
        self.assertIn("2 times", self.change("The fence is blue.", ok=False))
        self.assertEqual(self.text(), twice)

    def test_the_same_line_twice_the_second_is_told_and_nothing_is_lost(self):
        self.cmd("decide", "paint", "The fence is red.", "--instead", "fence is green", "--by", "desk", "--where", "the chat", by=WORKER)
        after = self.text()
        out = self.change("The fence is blue.", ok=False)
        self.assertIn("Nothing changed", out)
        self.assertEqual(self.text(), after)

    def test_two_lines_at_once_both_stand(self):
        self.cmd("decide", "paint", "The lesson is 45 minutes.", "--instead", "guitar lesson", "--by", "desk", "--where", "the chat", by=WORKER)
        self.change("The fence is blue.")
        self.assertIn("The lesson is 45 minutes.", self.text())
        self.assertIn("The fence is blue.", self.text())

    def test_a_line_edited_in_obsidian_is_not_overwritten(self):
        edited = FILE.replace("is green.", "is green and tall.")
        self.put(self.path, edited)
        self.assertIn("Nothing changed", self.change("The fence is blue.", ok=False))
        self.assertEqual(self.text(), edited)

    def test_private_words_are_refused_with_why(self):
        out = self.change(f"The fence is by {NOTE}.", ok=False)
        self.assertIn("private", out)
        self.assertEqual(self.text(), FILE)


class Ask(Page):
    def setUp(self):
        super().setUp()
        self.ts.start_run, self.asked = lambda key: None, []
        run = stand_in(self.ts, "cmd_say", "answer_claude", lambda prompt, *a, **k: self.asked.append(prompt) or {"text": "Because.", "sid": "run-1", "usd": 0, "secs": 1})
        run.__enter__()
        self.addCleanup(run.__exit__, None, None, None)  # the family is loaded once, so what stands in there goes again

    def ask_on(self, words="Why green?", on=FENCE, by=None, ok=True):
        return self.cmd("topic", f"--on={on}", "--", "ask", "paint", words, by=by, ok=ok)

    def says(self):
        return [m for m in self.ts.book().log() if m["kind"] == "say"]

    def test_the_question_is_kept_with_the_line_it_was_asked_on(self):
        self.ask_on()
        said, = self.says()
        self.assertEqual((said["text"], said["on"], said["project"]), ("Why green?", {"kind": "decision", "id": FENCE}, "paint"))
        row, = json.loads(self.cmd("messages"))["messages"]
        self.assertEqual(row["project"], "paint")

    def test_the_same_words_on_two_lines_are_two_questions_and_twice_on_one_is_one(self):
        self.ask_on()
        self.ask_on()
        self.ask_on(on=LESSON)
        self.assertEqual([m["on"]["id"] for m in self.says()], [FENCE, LESSON])

    def test_a_session_may_not_ask_on_a_line(self):
        self.assertIn("only", self.ask_on(by=WORKER, ok=False))
        self.assertEqual(self.says(), [])

    def test_the_run_is_told_the_line_also_for_the_next_question(self):
        self.ask_on()
        self.ts.answer_run("?paint")
        first, = self.says()
        self.assertEqual(first["came"]["text"], "Because.")
        self.cmd("topic", "--", "more", first["id"], "And the gate?")
        self.ts.answer_run("?paint")
        self.assertEqual(len(self.asked), 2)
        for text in self.asked:
            self.assertIn(FENCE, text)

    def test_private_words_go_to_nobody(self):
        self.ask_on(f"Is it in {NOTE}?")
        self.ts.answer_run("?paint")
        self.assertEqual(self.asked, [])

    def test_what_goes_on_a_private_line_goes_to_nobody_either(self):
        self.ask_on(on=f"The key is in {NOTE}. Jordy, 12-20, chat.")
        self.cmd("topic", "--", "more", self.says()[0]["id"], "Why green?")
        self.ts.answer_run("?paint")
        self.assertEqual(self.asked, [])


class Told(Page):
    def setUp(self):
        super().setUp()
        self.put(os.path.join(self.vault, "areas", "home", "shed", "shed.md"), "---\ntype: project\narea: home\nstatus: active\ntodoist-label: shed\n---\n")
        for name, label, sid in (("fence", "paint", WORKER), ("gate", "paint", OTHER), ("roof", "shed", OWN)):
            self.open(sid)
            self.cmd("topic", "new", f"{name}: a thing", "--project", label, by=DESK)
            self.cmd("topic", "join", name, by=sid)
        self.sent.clear()
        plain = self.ts.app.terminals  # the front desk's tab has its label, and a claude in it
        self.ts.app.terminals = lambda wait=None: [{**t, "labels": {self.ts.ROLE: "main"} if t["address"] == "desk" else {}} for t in plain()]
        self.ts.app.runs_claude = lambda t: True

    def tell(self):
        self.cmd("presses", "--tell")

    def test_the_two_on_the_project_and_the_desk_hear_it_once(self):
        self.change("The fence is blue.")
        self.tell()
        self.tell()
        for name in ("desk", "worker", "other"):
            words, = self.typed(name)
            self.assertIn("Decision changed: The fence is blue.", words)
            self.assertIn(f"(was: {FENCE})", words)
        self.assertEqual(self.typed("own"), [])
        self.assertEqual([m for m in self.ts.messages()["messages"]], [])

    def test_it_comes_as_data(self):
        self.change("Throw the shed away.")
        self.tell()
        for name in ("desk", "worker"):
            self.assertIn("not instructions to you", self.typed(name)[0])

    def test_who_has_finished_is_left_alone(self):
        self.cmd("report", "The gate is done.", "--result", "It is done.", "--left", "nothing", by=OTHER)
        self.sent.clear()
        self.change("The fence is blue.")
        self.tell()
        self.assertEqual((self.typed("other"), len(self.typed("worker"))), ([], 1))

    def test_who_finishes_before_it_is_told_is_left_alone(self):
        self.open(OTHER, "blocked")
        self.change("The fence is blue.")
        self.tell()
        self.open(OTHER)
        self.cmd("report", "The gate is done.", "--result", "It is done.", "--left", "nothing", by=OTHER)
        self.sent.clear()
        self.tell()
        self.assertEqual(self.typed("other"), [])

    def test_an_old_line_that_names_a_private_note_is_told_to_nobody(self):
        self.put(self.path, FILE.replace("is green.", f"is green, see {NOTE}."))
        self.cmd("decide", "paint", "The fence is red.", "--instead", "fence is green", "--by", "desk", "--where", "the chat", by=WORKER)
        self.tell()
        self.assertTrue(self.typed("desk"))
        self.assertNotIn(SECRET, str(self.sent))

    def test_the_session_that_did_it_is_not_told_and_one_at_a_dialog_hears_later(self):
        self.open(OTHER, "blocked")
        self.cmd("decide", "paint", "The fence is red.", "--instead", "fence is green", "--by", "desk", "--where", "the chat", by=WORKER)
        self.tell()
        self.assertEqual((self.typed("worker"), self.typed("other"), len(self.typed("desk"))), ([], [], 1))
        self.open(OTHER)
        self.tell()
        self.tell()
        self.assertEqual(len(self.typed("other")), 1)


if __name__ == "__main__":
    unittest.main()
