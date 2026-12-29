import importlib.util, tempfile, unittest
from unittest import mock

from paths import ROOT

spec = importlib.util.spec_from_file_location("links", f"{ROOT}/hermes/links.py")
links = importlib.util.module_from_spec(spec)
spec.loader.exec_module(links)


class Links(unittest.TestCase):
    def test_gmail_links_in_both_forms_give_the_same_id_form(self):
        text = "see https://mail.google.com/mail/u/0/#all/1a00000000000001 and https://mail.google.com/mail/?authuser=x#all/thread-f:255"
        self.assertEqual(links.gmail.LINK_RE.findall(text), [("1a00000000000001", ""), ("", "255")])

    def test_a_task_line_and_an_answer_are_told_apart(self):
        self.assertEqual(links.TASK_LINE.search("text\nTask: t6jAbC\n\n**Answer:**")[1], "6jAbC")

    def test_a_project_is_done_only_when_every_note_of_it_is(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes = []
            for status in ("active", "done"):
                notes.append(f"{tmp}/{status}.md")
                with open(notes[-1], "w") as f:
                    f.write(f"---\ntype: project\nstatus: {status}\ntodoist-label: deck\n---\n")
            for order in (notes, notes[::-1]):
                with mock.patch.object(links.glob, "glob", return_value=order):
                    self.assertEqual(links.projects(), {"deck": "active"})

    def test_the_note_counts_each_kind(self):
        data = {"ran": "2026-12-20T10:00:00", "counts": dict(tasks_open=1, cards=1, emails=0, questions=0, projects=1, continues=0),
                "finds": [links.find("card-task-closed", "c:1", "A subject", "why")], "continues": []}
        out = links.note(data)
        self.assertIn("(1)", out)
        self.assertIn("c:1 — A subject — why", out)


if __name__ == "__main__":
    unittest.main()
