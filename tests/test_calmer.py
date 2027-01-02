"""A question's line and its size, and what a waiting topic waits for, on made-up cards and a made-up clock."""
import datetime
import json
import os
import unittest
from unittest import mock

from paths import stand_in
from test_steps import Base, ts
from core import cards, feed, topics, views

DAY = 86400


class Line(unittest.TestCase):
    def test_the_short_line(self):
        for text, line in {
            "**Which door?** The left one sticks.": "Which door?",
            "Which one stays? And why?": "Which one stays?",
            "The lamp is up. Which one stays?": "The lamp is up.",  # not the first sentence with a "?": alone that said nothing
            "\n\n  Is **this** it? More.\nA second line.": "Is this it?",
            "**Try it:** open the page. Then press.": "Try it: open the page.",
            "Try the page. 1. Open it. 2. Press.": "Try the page.",
            "1. Open the page": "Open the page",
            "Is version 2.5 of node.js fine? Yes.": "Is version 2.5 of node.js fine?",
            "No end at all": "No end at all",
            "**Not** urgent: delete the old one? It is full.": "Not urgent: delete the old one?",  # "Not" alone turned it round
            "**Which door?** the left one sticks.": "Which door?",
            "Ask Dr. Vole about it? It is due.": "Ask Dr. Vole about it?",
            "Use one shop, e.g. Acorn, for all? Or two?": "Use one shop, e.g. Acorn, for all?",
            "At 3 p.m. Tuesday? Or later.": "At 3 p.m. Tuesday?",
            "": "",
            None: "",
        }.items():
            with self.subTest(text):
                self.assertEqual(cards.gist(text), line)

    def test_it_is_never_longer_than_ninety_letters_and_has_no_marks(self):
        for text in ("word " * 60, "x" * 300, "**" + "bold " * 40 + "**", "a, " * 80, "**one** " * 30, "One **two", "é" * 91, "y" * 90):
            line = cards.gist(text)
            self.assertLessEqual(len(line), cards.LINE, text)
            self.assertNotIn("**", line)
            self.assertEqual(line.endswith("…"), not text.startswith(("**one", "One", "y")), text)
        self.assertEqual(cards.gist("word " * 60).replace("word", "").strip(), "…", "cut at a word")

    def test_the_size_of_each_kind(self):
        words = lambda n: "word " * n
        plan = f"## Why\n{words(900)}\n## Parts\n### One\n{words(98)}\n### Two\n{words(98)}\n## Choices\n- Red or blue?\n## Rest\n{words(900)}"
        for card, secs, said in (
            ({"ask": "yesno", "text": "Go?"}, 10, "yes or no, 10 sec"),
            ({"ask": "choose", "text": words(60), "summary": [words(20), words(20)]}, 30, "pick one, 30 sec"),
            ({"ask": "write", "text": words(101)}, 30, "in your words, 30 sec"),
            ({"ask": "write", "text": words(400)}, 120, "in your words, 2 min"),
            ({"ask": "write", "text": words(404)}, 121, "in your words, 3 min"),
            ({"ask": "todo", "text": "Try it.\n1. Open\n2. Press\n3. Look"}, 92, "to try, 3 steps, 2 min"),
            ({"ask": "todo", "text": "Try it. 1. Open"}, 31, "to try, 1 step, 1 min"),
            ({"ask": "todo", "text": "Look at the 7. floor"}, 10, "to try, 10 sec"),
            ({"kind": "plan", "ask": "plan", "text": "Build?", "summary": []}, 10, "plan, 10 sec"),
            ({"ask": None, "text": "Your name?"}, 10, "in your words, 10 sec"),
            ({"ask": "heard", "text": "Read this"}, 10, "10 sec"),
        ):
            with self.subTest(said):
                self.assertEqual(cards.size(card), {"secs": secs, "words": said})
        got = cards.size({"kind": "plan", "ask": "plan", "text": "Build?"}, plan)  # only what is open on screen: its parts and its choices
        self.assertEqual(got["words"], "plan, 2 parts, 2 min")
        self.assertTrue(60 <= got["secs"] <= 64, got)

    def test_the_view_of_two_minutes_can_be_made(self):
        new = {**views.PLAIN, **views.MORE, "name": "x"}
        self.assertEqual(views.changed(new, ["minutes=2"])["minutes"], 2)
        for what in ("asks", "plan", "question", "try", "task"):
            self.assertEqual(views.changed(new, [f"what={what}", "minutes=5"])["minutes"], 5)
        for what in ("topic", "project", "message", "result"):
            self.assertRaisesRegex(ValueError, "minutes", views.changed, new, [f"what={what}", "minutes=5"])

    def test_the_states_and_what_a_page_shows_open_are_said_once(self):
        self.assertEqual(topics.OPEN, ("needs", "stopped", "works"))
        self.assertTrue(set(topics.OPEN) < set(topics.STANDS))
        self.assertLess(list(topics.STANDS).index("planned"), list(topics.STANDS).index("blocked"))
        self.assertEqual(topics.STANDS["blocked"], "Waiting")

    def test_a_private_card_on_the_phone_has_no_line_and_no_size(self):
        row = {"id": "a", "at": 0, "until": 0, "text": "**Secret?** yes", "ask": "yesno"}
        self.assertEqual(feed.card_row(row, "mac", [], 0)["short"], "Secret?")
        self.assertFalse({"short", "size", "text"} & set(feed.card_row({**row, "private": True}, "mac", [], 0)))


class Waits(Base):
    def waiting(self, name="search"):
        t = self.at(name)
        return t["state"], t.get("waiting")

    def test_each_wait_says_why_for_what_and_till_when_and_ends_by_itself(self):
        ts.topic_join("oven", "x", "proj")
        self.later(1)
        day = (datetime.date.fromtimestamp(ts.time.time()) + datetime.timedelta(days=1)).isoformat()
        ts.topic_blocked("search", "Each waits for a dry day")
        self.assertEqual(self.waiting(), ("blocked", {"why": "Each waits for a dry day", "on": None, "until": None}))
        ts.topic_blocked("search", "", until=day)
        self.assertEqual(self.waiting(), ("blocked", {"why": "", "on": None, "until": day}))
        self.later(DAY)
        self.assertEqual((self.waiting()[0] != "blocked", self.waiting()[1]), (True, None), "its date came")
        far = (datetime.date.fromtimestamp(ts.time.time()) + datetime.timedelta(days=9)).isoformat()
        ts.topic_blocked("search", "needs heat", on="oven", until=far)
        self.assertEqual(self.waiting(), ("blocked", {"why": "needs heat", "on": "Oven", "until": far}))
        self.later(1)
        ts.topic_done("oven")
        self.assertEqual((self.waiting()[0] != "blocked", self.waiting()[1]), (True, None), "the other one is done, before the date")

    def test_a_private_topic_says_no_more_than_before(self):
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("kakapo", "Wombat", "proj")
        ts.topic_blocked("kakapo", "Dingo")
        os.environ.pop("GI_PRIVATE")
        ts.topic_blocked("search", "Paint", on="kakapo")
        self.assertEqual(self.waiting()[1]["on"], "Kakapo")
        ts.HIDE = True
        got = {t["title"]: t["waiting"] for p in ts.glance()["projects"] for t in p["topics"]}
        self.assertEqual(got["Search"], {"why": "Paint", "on": "a private topic", "until": None})
        self.assertNotIn("Dingo", json.dumps(got))
        self.assertNotIn("akapo", json.dumps(got))
        sent = ts.record_topics.views(ts.glance(paged=True))  # and what the phone gets of it
        self.assertEqual([v["waiting"] for v in sent.values() if "waiting" in v], [{"why": "Paint", "on": "a private topic", "until": None}])
        self.assertNotIn("Dingo", json.dumps(sent))
        self.assertNotIn("akapo", json.dumps(sent))


class Asked(Base):
    def test_who_files_a_card_hears_that_its_line_is_cut_and_the_card_is_filed(self):
        long = "This is the kind of first sentence that goes on about what was built before it comes to what it wants to know, does it not?"
        said = ts.ask("proj", long, slug="long")
        self.assertIn("Start the next one with one short question in **bold**", said)
        self.assertNotIn("bold", ts.ask("proj", f"**Is it good?** {long}", slug="short"))
        self.assertEqual({q["text"] for q in ts.open_questions()}, {long, f"**Is it good?** {long}"})
        line = {i["id"]: (i["short"], i["size"]["words"]) for i in ts.cards()["items"]}
        self.assertEqual(line["q:proj:short"], ("Is it good?", "in your words, 10 sec"))
        self.assertTrue(line["q:proj:long"][0].endswith("…"))

    def test_a_card_says_whether_it_is_private_put_off_or_not(self):
        ts.ask("proj", "Which door?", slug="door")
        ts.ask("proj", "Which lamp?", slug="lamp")
        ts.snooze("q:proj:lamp", "week")
        both = lambda: {i["id"]: (i["short"], i["private"]) for d in [ts.cards()] for i in d["items"] + d["snoozed"]}
        real = ts.open_questions
        for private in (True, False):
            with stand_in(ts, "cmd_cards", "open_questions", lambda: [{**q, "card": {**q["card"], "private": private}} for q in real()]):
                self.assertEqual(both(), {"q:proj:door": ("Which door?", private), "q:proj:lamp": ("Which lamp?", private)})


if __name__ == "__main__":
    unittest.main()
