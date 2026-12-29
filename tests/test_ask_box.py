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

    def test_two_at_once_are_both_answered_each_under_its_own_words_and_one_with_a_project_becomes_a_topic(self):
        first, second = self.box("Which colour for proj?")["id"], self.box("How many cups in a liter?")["id"]
        self.answered()
        rows = {m["text"]: m for m in ts.messages()["messages"] if m["kind"] == "say"}
        self.assertEqual({(x["state"], bool(x["came"])) for x in rows.values()}, {("answered", True)})
        self.assertEqual(len(rows), 2)
        self.assertTrue(ts.topic_make(first).startswith("a topic now: "))
        self.assertEqual([t["project"] for t in ts.topics_kept()[0].values()].count("proj"), 2)

    def test_the_command_takes_a_dash_and_a_projects_page_asks_as_before(self):
        self.asks()
        self.assertNotIn("box", ts.book().log()[-1])
        self.assertNotIn("task list, calendar", " ".join(self.run_argv()))

    def test_a_question_that_names_a_private_note_reaches_no_run(self):
        self.box("What does private/diary.md say?")
        self.assertEqual(self.spawned, [])
        self.assertIn("launch task --private", self.row()["why"])

    def row(self):
        return next(m for m in ts.messages()["messages"] if m["kind"] == "say")

    def test_its_reply_is_new_until_the_talk_is_opened_and_counts_only_beside_messages(self):
        mid = self.box("How many cups in a liter?")["id"]
        self.assertEqual((self.row()["box"], self.row()["state"]), (True, "way"))
        self.answered()
        row = self.row()
        self.assertLess(row["read"], row["came"]["at"])
        none = next(p for p in ts.glance(paged=True)["projects"] if p["project"] is None)
        self.assertEqual((none["new"], none["quick"][0]["box"]), (0, True))
        self.later(MIN)
        ts.talk_seen(mid)
        row = self.row()
        self.assertGreaterEqual(row["read"], row["came"]["at"])

    def test_a_failed_one_is_read_once_its_talk_was_opened_also_after_an_answer(self):
        mid = self.box("How many cups in a liter?")["id"]
        self.answered()
        self.later(MIN)
        ts.talk_seen(mid)
        self.later(MIN)
        self.more(mid, "And in two?")
        ts.note_passed(ts.book().log()[-1]["id"], "failed", why="It took too long.")
        self.later(MIN)
        ts.talk_seen(mid)
        row = max((m for m in ts.messages()["messages"] if m["kind"] == "say"), key=lambda m: m["at"])
        self.assertGreater(row["read"], row["at"])

    def test_not_this_project_takes_the_talk_and_what_went_on_it_off_its_project(self):
        first = self.box("Which colour for proj?")["id"]
        self.answered()
        self.more(first, "And the lid?")
        self.answered()
        self.assertEqual(ts.topic_unfile(first), "off the project")
        self.assertEqual({m["project"] for m in ts.book().log() if m["kind"] == "say"}, {None})
        self.assertEqual([x["project"] for x in ts.messages()["messages"] if x["kind"] == "say"], [None, None])
        self.more(first, "Still there?")
        self.assertIsNone(ts.book().log()[-1]["project"])
        self.assertEqual(ts.topic_unfile(first), "it has no project")

    def test_only_a_question_from_messages_is_taken_off_its_project(self):
        self.asks()
        with self.assertRaises(ts.Stop):
            ts.topic_unfile(ts.book().log()[-1]["id"])


if __name__ == "__main__":
    unittest.main()
