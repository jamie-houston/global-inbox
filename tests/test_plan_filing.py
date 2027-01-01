"""What filing a plan asks of its note, and what it does to the session that files it, on the made-up vault of test_steps."""
import contextlib
import io
import os
import unittest

from test_steps import A, B, Base, PLAN, ts

PARTS = "# Search\n\n## Parts\n\n### The box\n\nx\n\n## Chunk 1: The box\n\nx\n"


class Filing(Base):
    def asks(self, name="70-search"):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ts.main(["ask", "proj", "Plan is ready", "--plan", "--summary", "one", "--file", name, "--topic", "search"])
        return code, out.getvalue() + err.getvalue()

    def plans(self):
        return [q for q in ts.open_questions() if q["kind"] == "plan"]

    def test_a_note_without_parts_is_refused_and_told_what_is_missing(self):
        for text, missing in ((PLAN, "## Parts"), ("# S\n\n```\n## Parts\n### A\n```\n", "## Parts"), ("# S\n\n## Parts\n\nJust words.\n\n## Other\n\n### A\n", "###")):
            self.note_says(text)
            code, said = self.asks()
            self.assertNotEqual(code, 0, said)
            self.assertIn("not filed", said)
            self.assertIn(missing, said)
            self.assertEqual(self.plans(), [])

    def test_a_note_with_parts_is_filed(self):
        self.note_says(PARTS)
        code, said = self.asks()
        self.assertEqual((code, len(self.plans())), (0, 1), said)

    def test_two_notes_of_one_name_are_refused(self):
        self.note_says(PARTS)
        os.makedirs(f"{ts.VAULT}/areas/x/proj/old")
        ts.write(f"{ts.VAULT}/areas/x/proj/old/70-search.md", PARTS)
        code, said = self.asks()
        self.assertNotEqual(code, 0, said)
        self.assertIn("areas/x/proj/old/70-search.md", said)
        self.assertIn("areas/x/proj/stories/70-search.md", said)
        self.assertEqual(self.plans(), [])

    def test_one_in_an_archive_folder_is_not_in_the_way_and_never_taken_for_the_plan(self):
        self.note_says(PARTS)
        os.makedirs(f"{ts.VAULT}/areas/x/proj/archive")
        ts.write(f"{ts.VAULT}/areas/x/proj/archive/70-search.md", "# The old one\n")
        code, said = self.asks()
        self.assertEqual((code, len(self.plans())), (0, 1), said)
        self.assertIn("The box", ts.plan_text("70-search"))
        os.remove(f"{ts.VAULT}/areas/x/proj/stories/70-search.md")
        self.assertEqual(ts.plan_text("70-search"), "# The old one")  # alone, it is found as before

    def test_a_note_that_has_had_a_card_can_be_shown_again_as_it_is(self):
        self.note_says(PLAN)
        self.files()
        self.answers()
        code, said = self.asks()
        self.assertEqual((code, len(self.plans())), (0, 1), said)


class Feedback(Base):
    """Send feedback on a plan: it is never a yes, the session that wrote the card gets it, and a new version takes the card's place."""

    def setUp(self):
        super().setUp()
        self.note_says(PARTS)
        self.files()
        self.card = next(q for q in ts.open_questions() if q["kind"] == "plan")
        self.sent = []
        ts.to_main = lambda message, focus=True: self.sent.append(message)

    def plans(self):
        return [q for q in ts.open_questions() if q["kind"] == "plan"]

    def says(self, words):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ts.main(["talk", self.card["key"], words]), 0)

    def test_it_is_never_a_yes_and_says_so_to_the_session(self):
        self.says("Looks good, go")
        self.assertEqual(len(self.plans()), 1)
        self.assertEqual(len(self.sent), 1)
        for words in ("It is not a yes", "A change", "A question", "task-session reply", "task-session ask"):
            self.assertIn(words, self.sent[0])
        self.assertFalse([m for m in ts.book().log() if m["kind"] == "answer"])

    def test_filed_again_it_takes_the_open_cards_place_and_needs_the_user_again(self):
        self.says("Make the box blue")
        self.later(5)
        self.note_says(PARTS.replace("\nx\n", "\nblue\n"))
        self.files()
        self.assertEqual([q["key"] for q in self.plans()], [self.card["key"]])
        now = next(c for c in ts.all_cards().values() if not c["end"])
        self.assertIn("blue", now["plan"])
        self.assertFalse(ts.record_said.owed(ts.record_said.talk(ts.book().log(), ts.time.time()).get(now["key"]), ts.time.time(), now["at"]))


class OnThisMacOnly(Base):
    def test_filed_again_after_feedback_it_stays_on_this_mac(self):
        """What feedback tells the session to run has no `--mac-only`: the new version keeps what the card had."""
        self.note_says(PARTS)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ts.main(["ask", "proj", "Plan is ready", "--plan", "--summary", "one", "--file", "70-search", "--topic", "search", "--mac-only"]), 0)
        ts.to_main = lambda message, focus=True: None
        card = next(c for c in ts.all_cards().values() if not c["end"])
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(ts.main(["talk", card["key"], "Make the box blue"]), 0)
        self.later(5)
        self.files()
        now = next(c for c in ts.all_cards().values() if not c["end"])
        self.assertEqual((now["key"], bool(now.get("mac"))), (card["key"], True))


class OnPlan(Base):
    def test_the_session_that_files_a_plan_is_on_step_plan(self):
        self.begins(A, kind="deploy")
        self.assertIsNone(ts.session_lines()[A].get("step"))
        self.files(A)
        plan = ts.topics_kept()[0]["search"]["plans"][None][0]["id"]
        self.assertEqual(ts.session_lines()[A].get("step"), plan)

    def test_a_second_plan_moves_only_its_own_session_and_a_yes_ticks_plan_again(self):
        self.planned()
        self.begins(B, pid=2)
        self.begins(A, kind="deploy")
        theirs, ticks = ts.session_lines()[B]["step"], self.ticks()
        self.note_says("# More\n\n## Chunk 1: More\n", "71-more")
        self.files(A, "71-more")
        lines, plans = ts.session_lines(), ts.topics_kept()[0]["search"]["plans"]
        self.assertEqual((lines[A]["step"], lines[B]["step"]), (plans[None][0]["id"], theirs))
        self.answers()
        self.assertEqual(self.ticks()[:len(ticks)], ticks)

    def test_a_note_without_steps_and_a_topic_that_had_only_steps(self):
        for text in ("# Bare\n", PLAN):
            self.note_says(text)
            self.begins(A, kind="deploy")
            self.files(A)
            self.assertEqual(ts.session_lines()[A]["step"], ts.topics_kept()[0]["search"]["plans"][None][0]["id"])


if __name__ == "__main__":
    unittest.main()
