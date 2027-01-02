"""The weekly look's list (`core/stale.py`, `task-session stale`) and how a find nobody marked moves along once. Made-up sessions and notes."""
import datetime
import json
import os
import unittest

from paths import own  # noqa: F401
import practice_lock

practice_lock.require()
from core import stale
from test_answers import SECRET, WORKER, Scene

DAY = 86400
NOW = datetime.datetime(2027, 3, 10, 12).timestamp()


def card(ident, text, at=NOW - 2 * DAY, **more):
    return {"id": ident, "key": f"k{ident}", "text": text, "summary": "", "topic": "", "at": at, "done": False, **more}


def project(*cards, **more):
    return {"project": "paint", "cards": list(cards), "topics": [], "lines": [], "read": [], "changed": NOW - DAY, "private": 0, **more}


def look(*projects, before=None):
    return stale.look(list(projects), NOW, before)


class Marks(unittest.TestCase):
    def test_a_date_gone_by_with_and_without_a_year(self):
        today = datetime.date(2027, 1, 2)
        self.assertEqual(stale.gone_by("by Dec 31, or 31 December; 2026-12-30; not Jan 5, not Feb 30, not 2027-01-02", today), ["Dec 31", "31 December", "2026-12-30"])

    def test_old_done_alike_and_newer_are_marked(self):
        got = look(project(card("1", "Buy the green paint for the fence", done=True), card("2", "Buy green paint for the fence today?"),
                           card("3", "Which brush?", at=NOW - 60),
                           lines=[(NOW - DAY, "decisions.md:4", "The fence stays unpainted, so no green paint."),
                                  (NOW - 5 * DAY, "report", "Green paint and a fence were talked of before the card.")]))
        one, two, three = got["projects"][0]["cards"]
        self.assertEqual((one["days_old"], one["done_but_listed"], one["like"], two["like"]), (2, True, ["2"], ["1"]))
        self.assertEqual(len(one["newer"]), 1)
        self.assertIn("decisions.md:4: The fence stays unpainted", one["newer"][0])
        self.assertEqual(sorted(three), ["id", "key", "made", "text"])  # no mark, and still listed

    def test_nothing_new_since_the_last_look_skips_the_project(self):
        before = {"looked": {"paint": NOW - DAY / 2}}
        self.assertEqual(look(project(card("1", "Which brush?")), before=before), {"today": "2027-03-10", "projects": [], "nothing_new": ["paint"]})
        self.assertTrue(look(project(card("1", "Which brush?"), changed=NOW - 60), before=before)["projects"])
        self.assertTrue(look(project(card("1", "Buy it by Mar 9", at=NOW - 5 * DAY), changed=0), before={"looked": {"paint": NOW - 2 * DAY}})["projects"],
                        "a day that went by is news")

    def test_what_rests_is_not_listed_again(self):
        got = look(project(card("1", "Which brush?"), card("2", "Which roller?")), before={"rest": ["1"]})
        self.assertEqual([c["id"] for c in got["projects"][0]["cards"]], ["2"])


def note(*parts):
    return "# A look\n\n## Parts\n\n" + "".join(f"### {title}\nWhy.\nAbout: {about}\n\n" for title, about in parts)


class Carry(unittest.TestCase):
    def titles(self, text):
        return [m[0] for m in stale.PART.findall(text)]

    def test_unmarked_finds_move_along_once_and_then_rest(self):
        second, rest = stale.moved_along(note(("Close A", "card 1"), ("Close B", "card 2")), note(("Put away B", "card 2"), ("Close C", "card 3")))
        self.assertEqual((self.titles(second), rest), (["Put away B (second time)", "Close C", "Close A (second time)"], []))
        third, rest = stale.moved_along(second, note(("Close A", "card 1"), ("Close D", "card 4")))
        self.assertEqual((self.titles(third), rest), (["Close D", "Close C (second time)"], ["card 2", "card 1"]))

    def test_a_new_note_with_nothing_found_takes_the_old_ones(self):
        got, _ = stale.moved_along(note(("Close A", "card 1")), "# A look\n")
        self.assertEqual(self.titles(got), ["Close A (second time)"])


class Command(Scene):
    def stale(self, *args):
        return json.loads(self.cmd("stale", *args))

    def test_it_lists_open_cards_and_only_counts_the_private_ones(self):
        self.ask(WORKER, "paint", "Which colour for the shed?", "--looked", "the notes; the order goes by it")
        self.ask(WORKER, "paint", f"{SECRET} which door?", "--looked", "the notes; the order goes by it", "--slug", "door")
        before = self.ts.book().record.events[:]
        got, = self.stale("paint")["projects"]
        self.assertIn("Which colour for the shed?", [c["text"] for c in got["cards"]])
        self.assertTrue(any(path.endswith(".md") for path in got["read"]))
        self.assertEqual(self.ts.book().record.refresh().events, before)  # it only reads
        self.assertFalse(os.path.exists(stale.reviews.path("stale-look", "json")))

    def test_a_private_card_is_a_count(self):
        self.ask(WORKER, "paint", "Which door?", "--looked", "the notes; the order goes by it")
        card_, = self.ts.all_cards().values()
        self.ts.book().add({"ev": "card", "id": "made-up-private", "key": "hid", "at": 1, "text": f"{SECRET}?", "project": card_["project"], "private": True})
        out = self.cmd("stale")
        self.assertNotIn(SECRET, out)
        self.assertEqual(json.loads(out)["projects"][0]["private_left_out"], 1)


if __name__ == "__main__":
    unittest.main()
