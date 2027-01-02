"""The weekly look's list (`core/stale.py`, `task-session stale`) and how a find nobody marked moves along once. Made-up sessions and notes."""
import datetime
import json
import os
import time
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

    def test_put_off_and_told_lately_are_marked(self):
        one, two, three = look(project(card("1", "Which brush?", until=NOW + DAY, talk=(NOW - 60, "Is this still needed?", "Yes, on Friday.")),
                                       card("2", "Which roller?", until=NOW - 60), card("3", "Which tape?", at=NOW - 9 * DAY, talk=(NOW - 8 * DAY, "Now?", "Yes."))))["projects"][0]["cards"]
        self.assertEqual((one["put_off_until"], one["owner_was_told"]), ("2027-03-11 12:00", "2027-03-10 11:59: Is this still needed? -> Yes, on Friday."))
        self.assertFalse({"put_off_until", "owner_was_told"} & {*two, *three})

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
        self.assertEqual((self.titles(third), rest), (["Close D", "Close C (second time)"], ["1", "2"]))
        self.assertEqual(look(project(card("1", "Which brush?"), card("2", "Which roller?")), before={"rest": rest})["projects"], [], "what rests is not listed again")

    def test_a_find_about_what_is_closed_by_now_is_left_behind(self):
        got, rest = stale.moved_along(note(("Close A", "card 1, 2"), ("Close B", "card 3"), ("Rename it", "topic The fence")), note(), {"1", "2"})
        self.assertEqual((self.titles(got), rest), (["Close B (second time)", "Rename it (second time)"], []))

    def test_found_again_with_a_card_more_is_still_the_second_time(self):
        got, _ = stale.moved_along(note(("Close A", "card 1, 2")), note(("Close A and C", "cards 2 and 1, 3"), ("Put right", "topic The fence"), ("Rename", "topic The fence")))
        self.assertEqual(self.titles(got), ["Close A and C (second time)", "Put right", "Rename"])

    def test_a_topic_that_rests_is_not_listed(self):
        topic = {"title": "The fence", "about": "", "stands": "Planned", "at": NOW - DAY}
        self.assertTrue(look(project(topics=[topic]))["projects"])
        self.assertEqual(look(project(topics=[topic]), before={"rest": ["topic the fence"]})["projects"], [])

    def test_no_quote_no_find(self):
        text = note(("Close A", "card 1")).replace("Why.", 'What overtakes it: "No green paint." (Jan 1)') + "### Close B\nIt is old.\nAbout: card 2\n\n### Close C\n\"It is over now\"\n"
        self.assertEqual(stale.unquoted(text), ["Close B", "Close C"])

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

    def test_what_was_asked_on_a_card_and_told_is_on_it_and_a_private_word_isnt(self):
        self.ask(WORKER, "paint", "Which door?", "--looked", "the notes; the order goes by it", "--slug", "door")
        card_, = self.ts.all_cards().values()
        for kind, text, private in (("discuss", "Still needed?", False), ("reply", "Yes, on Friday.", False), ("discuss", SECRET, True), ("reply", SECRET, True)):
            self.ts.note_said(kind, text, key=card_["key"], project="paint", private=private)
        out = self.cmd("stale", "paint")
        self.assertIn("Still needed? -> Yes, on Friday.", json.loads(out)["projects"][0]["cards"][0]["owner_was_told"])
        self.assertNotIn(SECRET, out)

    def test_a_card_and_a_report_on_a_private_topic_are_not_given(self):
        self.ask(WORKER, "paint", "Which colour?", "--looked", "the notes; the order goes by it")
        card_, = self.ts.all_cards().values()
        add = self.ts.book().add
        add({"ev": "topic", "id": "l1", "topic": "hush1", "do": "new", "at": 1, "name": "hush", "title": SECRET, "project": card_["project"], "private": True})
        add({"ev": "card", "id": "onprivate", "key": "hid", "at": 2, "text": f"{SECRET}?", "project": card_["project"], "topic": "hush"})
        self.ts.note_said("report", SECRET, project=card_["project"], topic="hush", private=False)
        self.assertNotIn(SECRET, self.cmd("stale"))

    def test_only_private_news_is_no_news(self):
        self.ask(WORKER, "paint", "Which colour?", "--looked", "the notes; the order goes by it")
        card_, = self.ts.all_cards().values()
        later = time.time() + 60
        os.makedirs(os.path.dirname(stale.reviews.path("stale-look", "json")), exist_ok=True)  # a whole run's home has none yet
        self.addCleanup(os.remove, stale.reviews.path("stale-look", "json"))
        stale.keep(lambda kept: kept.update(looked={"paint": later}))
        self.ts.book().add({"ev": "card", "id": "hidden1", "key": "hid", "at": later + 60, "text": f"{SECRET}?", "project": card_["project"], "private": True})
        self.assertEqual(self.stale("paint")["projects"], [])
        self.ts.note_said("report", "The fence is up.", project="paint", private=False)
        stale.keep(lambda kept: kept.update(looked={"paint": card_["at"]}))
        self.assertTrue(self.stale("paint")["projects"])


if __name__ == "__main__":
    unittest.main()
