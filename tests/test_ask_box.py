"""A question from Messages, asked with no project: which project its words name, and what its run reads. Made-up vault."""
import os
import unittest

import test_talks
from core import talks
from test_steps import MIN, ts

SHED = {"label": "shed", "name": "Garden shed", "area": "home"}
ROOF = {"label": "shed-roof", "name": "Shed roof", "area": "home"}


class Named(unittest.TestCase):
    def test_by_label_or_note_name_as_whole_words(self):
        for words in ("Paint for the GARDEN SHED?", "Is the garden-shed dry?", "the shed, when?"):
            self.assertEqual(talks.named(words, [SHED]), "shed", words)
        self.assertIsNone(talks.named("Is it polished?", [SHED]))

    def test_the_longest_wins_two_are_none_and_an_area_is_no_name(self):
        other = {"label": "boat", "name": "Boat", "area": "home"}
        self.assertEqual(talks.named("Is the shed roof done?", [SHED, ROOF]), "shed-roof")
        self.assertIsNone(talks.named("The shed or the boat first?", [SHED, other]))
        self.assertIsNone(talks.named("What is left at home?", [SHED, {"label": "home", "name": "Home", "area": "home"}]))


class Box(test_talks.Base):
    def box(self, words):
        self.later(1)
        ts.topic_ask(None, words)
        return ts.book().log()[-1]

    def run_argv(self):
        self.answered()
        return self.calls()[-1]["argv"]

    def test_a_question_that_names_no_project_reads_all_areas_and_is_told_each_folder(self):
        os.makedirs(os.path.join(ts.VAULT, "resources"), exist_ok=True)
        m = self.box("How many cups in a liter?")
        self.assertEqual((m["project"], m["box"]), (None, True))
        argv = self.run_argv()
        areas, resources = (os.path.join(ts.VAULT, x) for x in ("areas", "resources"))
        self.assertEqual(self.calls()[-1]["cwd"], os.path.realpath(areas))
        self.assertIn(f"--add-dir={resources}", argv)
        self.assertNotIn(f"--add-dir={ts.VAULT}", argv)
        self.assertIn(f"{areas}, {resources}. Search each by its own path", argv[-1])
        self.assertIn("task list, calendar, mail or the web", argv[argv.index("--append-system-prompt") + 1])
        self.assertTrue(ts.book().log()[-1]["came"])

    def test_one_that_names_a_project_has_it_and_goes_on_without_being_asked_again_where(self):
        first = self.box("Which colour for proj?")
        self.assertEqual(first["project"], "proj")
        self.assertIn("on the project proj", self.run_argv()[-1])
        self.later(MIN)
        self.more(first["id"], "And the lid?")
        second = ts.book().log()[-1]
        self.assertEqual((second["project"], second["box"], second["after"]), ("proj", True, first["id"]))
        self.assertIn("--resume", self.run_argv())

    def test_one_with_no_project_can_go_on_and_become_a_topic(self):
        first = self.box("How many cups in a liter?")["id"]
        self.answered()
        self.more(first, "And in two?")
        self.assertIsNone(ts.book().log()[-1]["project"])
        self.answered()
        self.assertTrue(ts.topic_make(first).startswith("a topic now: "))
        ts.look()
        ts.glance(paged=True)

    def test_the_command_takes_a_dash_and_a_projects_page_asks_as_before(self):
        self.asks()
        self.assertNotIn("box", ts.book().log()[-1])
        self.assertNotIn("task list, calendar", " ".join(self.run_argv()))

    def test_a_question_that_names_a_private_note_reaches_no_run(self):
        self.box("What does private/diary.md say?")
        self.assertEqual(self.spawned, [])


if __name__ == "__main__":
    unittest.main()
