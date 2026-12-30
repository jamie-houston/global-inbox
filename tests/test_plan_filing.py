"""What filing a plan asks of its note, and what it does to the session that files it, on the made-up vault of test_steps."""
import contextlib
import io
import os
import unittest

from test_steps import A, Base, PLAN, ts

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

    def test_a_note_that_has_had_a_card_can_be_shown_again_as_it_is(self):
        self.note_says(PLAN)
        self.files()
        self.answers()
        code, said = self.asks()
        self.assertEqual((code, len(self.plans())), (0, 1), said)


class OnPlan(Base):
    def test_the_session_that_files_a_plan_is_on_step_plan(self):
        self.begins(A, kind="deploy")
        self.assertIsNone(ts.session_lines()[A].get("step"))
        self.files(A)
        plan = ts.topics_kept()[0]["search"]["plans"][None][0]["id"]
        self.assertEqual(ts.session_lines()[A].get("step"), plan)


if __name__ == "__main__":
    unittest.main()
