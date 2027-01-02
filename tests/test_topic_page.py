"""The page of a topic: what is next, what it waits for, what was answered, what came out,
and what is new since it was last looked at. On a made-up vault and clock."""
import json
import os
import unittest

from paths import ROOT  # noqa: F401 (first: it says where the code is, and makes the settings)
import test_steps
from test_steps import A, B, C, DAY, MIN, ts

class Page(test_steps.Base):
    def setUp(self):
        super().setUp()
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)

    def page(self, name="search"):
        ts.look()
        return next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"] if t["name"] == name)["page"]

    def seen(self, name="search"):
        self.later(2 * MIN)
        return ts.topic_seen(name)

    def says_something(self, words="Which colour?", answer="Red", topic="search"):
        self.later(1)
        ts.ask("proj", words, topic=topic)
        self.later(1)
        ts.answer(next(q["key"] for q in ts.open_questions() if q["text"] == words), answer)

    def lines(self):
        return len(ts.book().record.refresh().events)


class Next(Page):
    def test_next_is_the_open_step_without_its_number_else_what_is_left_else_no_plan(self):
        self.assertEqual(self.page()["next"], "No plan yet")
        self.planned()
        self.assertEqual(self.page()["next"], "The box")
        self.assertEqual([s["name"] for s in self.at()["steps"]], ["Plan", "The box", "The list", "Release"])
        ts.topic_join("loose", "x", "proj")
        self.begins(A, topic="loose")
        self.says(A, left="order the paint")
        self.closed()
        self.assertEqual(self.page("loose")["next"], "order the paint")

    def test_the_commands_keep_the_numbers(self):
        self.planned()
        self.assertIn("Step 1: The box", ts.topic_text("search"))
        self.assertIn("Step 1: The box", ts.glance_text("proj"))
        self.assertIn("Step 2: The list", ts.topic_step("search", "2", "done"))

    def test_waits_is_the_reason_the_card_or_nothing(self):
        self.planned()
        self.assertEqual(self.page()["waits"], "")
        ts.topic_blocked("search", "no paint")
        self.assertEqual(self.page()["waits"], "no paint")
        ts.topic_unblock("search")
        ts.ask("proj", "Which colour?", topic="search")
        self.assertEqual(self.page()["waits"], "your answer")


class New(Page):
    def test_nothing_is_new_before_any_topic_was_looked_at(self):
        self.planned()
        self.assertEqual(self.page()["new"], 0)
        self.seen()
        self.assertEqual((self.page()["new"], self.page()["since"] is None), (0, False))

    def test_a_step_a_report_an_answer_and_a_card_each_make_it_new_once(self):
        """Criterion 2."""
        self.planned()
        self.seen()

        def once(what):
            self.assertGreaterEqual(self.page()["new"], 1, what)
            self.seen()
            self.assertEqual(self.page()["new"], 0, what)

        self.later(1)
        ts.topic_step("search", "1", "done")
        once("a step")
        self.begins(A, step="2")
        self.says(A, left="half")
        once("a report")
        self.says_something()
        once("an answer")
        self.later(1)
        ts.ask("proj", "And the floor?", topic="search")
        once("a card")

    def test_a_topic_made_after_the_first_look_is_new_and_the_order_is_newest_first(self):
        ts.topic_join("oven", "x", "proj")
        self.seen("oven")
        ts.topic_join("shelf", "x", "proj")
        self.says_something(topic="shelf")
        first = self.page("shelf")
        self.says_something("Which tile?", topic="oven")
        self.assertEqual(first["new"], 1)
        self.assertGreater(self.page("oven")["new_at"], first["new_at"])

    def test_reading_writes_nothing_and_a_look_that_ends_nothing_writes_nothing(self):
        self.planned()
        self.seen()
        before = self.lines()
        self.page()
        ts.topic_text("search")
        self.assertEqual(self.lines(), before)
        self.seen()
        self.assertEqual(self.lines(), before)

    def test_a_session_cannot_say_that_jordy_looked(self):
        self.be(A)
        self.assertRaises(ts.Stop, ts.topic_seen, "search")


class Answers(Page):
    def test_answers_of_any_age_are_there_with_their_topic_and_without(self):
        """Criterion 4, the data."""
        self.says_something("Which colour?", "Red")
        self.says_something("Which tile?", "Grey", topic=None)
        self.later(60 * DAY)
        found = {a["text"]: a for a in ts.overview()["answers"]}
        self.assertEqual((found["Red"]["topic"], found["Red"]["about"], found["Grey"]["topic"], found["Grey"]["project"]),
                         ("search", "Which colour?", None, "proj"))
        self.assertEqual([(a["about"], a["text"]) for a in self.page()["answers"]], [("Which colour?", "Red")])

    def test_put_in_a_topic_shows_it_there_and_changes_nothing_else(self):
        self.says_something("Which tile?", "Grey", topic=None)
        self.begins(A)
        self.says(A, left="half")
        self.closed()
        self.record(B, {"project": "proj", "role": "task", "from": "launch"})
        self.be(B)
        ts.report("Found the manual", result="Found the manual", left="nothing")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        seen = ts.overview()
        answer = next(a for a in seen["answers"] if a["text"] == "Grey")
        report = seen["off"]["proj"]["reports"][0]
        self.assertEqual((report["text"], seen["off"]["proj"]["total"]), ("Found the manual", 1))
        stood = self.stands()
        ts.topic_put(answer["id"], "search")
        ts.topic_put(report["id"], "search")
        after = ts.overview()
        self.assertEqual(next(a for a in after["answers"] if a["text"] == "Grey")["topic"], "search")
        self.assertNotIn("proj", after["off"])
        self.assertEqual([a["text"] for a in self.page()["answers"]], ["Grey"])
        self.assertIn("Found the manual", [c["text"] for c in self.page()["came"]])
        self.assertEqual(self.stands(), stood)  # A report put there finishes nothing
        ts.topic_join("oven", "x", "proj")
        ts.topic_put(answer["id"], "oven")  # moved: the newest counts
        self.assertEqual([a["text"] for a in self.page()["answers"]], [])
        self.assertRaises(ts.Stop, ts.topic_put, "no-such", "search")

    def test_report_and_ask_from_a_session_on_no_topic_say_so(self):
        self.record(A, {"project": "proj", "role": "impl", "from": "launch"})
        self.be(A)
        self.assertIn("no topic", ts.report("Done"))
        self.assertIn("no topic", ts.ask("proj", "Which?"))
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.begins(B, pid=2)
        self.be(B)
        self.assertNotIn("no topic", ts.report("Done"))
        self.assertNotIn("no topic", ts.ask("proj", "Which now?"))


class Jordy(Page):
    """`topic blocked NAME "why" --jordy [NOTE]`: it is Jordy who is waited for."""

    def setUp(self):
        super().setUp()
        self.note_says("# Plan\n\nAsk Robin first.\n\n## Chunk 1: The box\n", "71-gift")
        ts.topic_join("gift", "x", "proj")
        self.later(1)
        ts.topic_blocked("gift", "Robin has to agree", needs_me="71-gift")

    def card(self):
        return next((c for c in (ts.overview()["cards"] or {"items": []})["items"] if c.get("topic") == "gift"), None)

    def test_it_needs_you_and_its_line_carries_nothing_of_the_plan(self):
        self.assertEqual(self.stands("gift"), ("needs", "Plan waits for your yes"))
        self.assertEqual(self.page("gift")["waits"], "your yes to its plan: Robin has to agree")
        card = self.card()
        self.assertEqual((card["kind"], card["title"], card["text"], card["actions"], card["note"], card["needs"]),
                         ("waits", "Gift", "Gift", ["plan"], "71-gift", True))
        phone = json.dumps(ts.record_topics.views(ts.glance(lambda e, text: text)))
        for word in ("Robin", "71-gift"):
            self.assertNotIn(word, phone)
        line = next(x for x in ts.overview()["lines"] if x["project"] == "proj")
        self.assertIn(card["id"], line["ids"])

    def show_me(self, note="71-gift"):
        self.later(1)  # pressed after the wait began
        ts.ask_plan("proj", "Plan for: Gift", ["Read it, then say yes or what to change"], note, topic="gift", mac_only=True)
        return next(c for c in ts.all_cards().values() if c["topic"] == "gift" and not c["end"])

    def reads(self, what):
        """What a session without private rights is printed."""
        self.be(C)
        ts.HIDE = True
        try:
            return what()
        finally:
            ts.HIDE = False
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def phone(self):
        """All that may go off the Mac: the views, and what the hub gets of the record with the phone on."""
        ts.book().record.add(ts.road.line(True))
        ts.cmd_views.write_views()
        events = ts.book().record.refresh().events
        return json.dumps(list(ts.road.outgoing(events, set()).values()))

    def test_what_jordy_types_to_that_card_reaches_the_desk_and_waits_until_it_is_taken(self):
        card = self.show_me()
        self.later(1)
        ts.answer(card["key"], "Change: ask Sam too")
        sent = self.phone()
        for word in ("Sam", "Robin", "71-gift", "The box", "Plan for"):
            self.assertNotIn(word, sent)
        self.assertIn("Change: ask Sam too", self.reads(ts.answers))
        self.assertEqual(self.stands("gift"), ("needs", "Your change to the plan isn't read yet"))
        self.begins(A, topic="gift")  # A session on the topic doesn't have the words by being there
        self.assertEqual(self.stands("gift")[0], "needs")
        self.assertEqual(self.card()["actions"], ["took"])
        self.later(1)
        self.reads(lambda: ts.took([card["id"]]))
        self.assertIsNone(self.card())
        self.assertNotEqual(self.stands("gift")[0], "needs")

    def test_a_change_no_session_may_read_is_not_taken_by_one_and_says_where_it_is_read(self):
        card = self.show_me()
        self.later(1)
        ts.answer(card["key"], "Change: it is like private/journal says")
        desk = self.reads(ts.answers)
        self.assertNotIn("journal", desk)
        self.assertIn("Jordy reads it in Overview", desk)
        self.assertRaises(ts.Stop, self.reads, lambda: ts.took([card["id"]]))
        self.begins(A, topic="gift")
        self.assertEqual(self.stands("gift")[0], "needs")
        line = self.card()
        self.assertEqual((line["actions"], line["took"], line["title"]), (["took"], card["id"], "Gift"))
        ts.took([line["took"]])  # from the tab: Jordy's own
        self.assertIsNone(self.card())

    def test_a_change_counts_as_jordys_only_where_the_desk_may_not_read_it_or_had_a_day(self):
        """The red number counts `needs`."""
        counted = lambda: (self.card()["needs"], self.card()["waits_for_reply"])
        card = self.show_me()
        self.later(1)
        ts.answer(card["key"], "Change: ask Sam too")
        self.assertEqual(counted(), (False, True))
        self.later(DAY)
        self.assertEqual(counted(), (True, False))
        again = self.show_me()
        self.later(1)
        ts.answer(again["key"], "Change: it is like private/journal says")
        self.assertEqual(counted(), (True, False))

    def test_a_yes_is_not_waited_for_and_a_card_a_private_session_files_stays_private(self):
        card = self.show_me()
        self.later(1)
        ts.answer(card["key"], "Approved")
        self.assertNotEqual(self.stands("gift")[0], "needs")
        self.record(A, {"project": "proj", "role": "impl", "from": "launch"})  # no guard: it counts as private
        self.be(A)
        ts.ask_plan("proj", "Plan again", ["one"], "71-gift", topic="gift", mac_only=True)
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        again = next(c for c in ts.all_cards().values() if c["topic"] == "gift" and not c["end"])
        self.assertTrue(ts.shut(again))

    def test_a_private_reason_for_settling_that_card_stays_covered(self):
        card = self.show_me()
        self.later(1)
        ts.settle(card["key"], "dropped, private/journal says why")
        self.assertNotIn("journal", self.reads(lambda: ts.linked(card["id"])))
        other = self.show_me()
        self.begins(B, topic="gift")  # A guarded session: its own words are not private
        self.be(B)
        ts.settle(other["key"], "not needed any more")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertIn("not needed any more", self.reads(lambda: ts.linked(other["id"])))

    def test_the_card_made_again_for_an_edited_plan_can_be_read_like_the_first(self):
        card = self.show_me()
        self.note_says("## Chunk 1: The box\n\n## Chunk 2: Changed\n", "71-gift")
        self.assertRaises(ts.Stop, ts.answer, card["key"], "Approved")
        again = next(c for c in ts.all_cards().values() if c["topic"] == "gift" and not c["end"])
        self.assertEqual((again.get("mac"), again.get("screen"), ts.shut(again)), (True, True, False))
        self.later(1)
        ts.answer(again["key"], "Change: ask Sam too")
        self.assertIn("Change: ask Sam too", self.reads(ts.answers))

    def test_the_session_that_filed_a_private_plan_card_cannot_take_what_it_cannot_read(self):
        self.record(A, {"project": "proj", "role": "impl", "from": "launch"})  # no guard: it counts as private
        self.be(A)
        ts.ask_plan("proj", "Plan is ready", ["one"], "71-gift", topic="gift")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        card = next(c for c in ts.all_cards().values() if c["topic"] == "gift" and not c["end"])
        self.later(1)
        ts.answer(card["key"], "Change: shorter")
        self.be(A)
        ts.HIDE = True
        try:
            self.assertRaises(ts.Stop, ts.took, [card["id"]])
        finally:
            ts.HIDE = False
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def test_a_look_covers_only_what_was_shown(self):
        self.seen("gift")
        self.says_something(topic="gift")
        shown = self.page("gift")["read"]
        self.later(5)
        self.says_something("Which tile?", "Grey", topic="gift")
        ts.topic_seen("gift", str(shown))
        self.assertEqual(self.page("gift")["new"], 1)

    def test_show_me_the_plan_makes_a_card_that_stays_on_the_mac(self):
        ts.ask_plan("proj", "Plan for: Gift", ["Read it, then say yes or what to change"], "71-gift", topic="gift", mac_only=True)
        card = next(c for c in ts.all_cards().values() if c["topic"] == "gift")
        self.assertTrue(card["private"])
        self.assertIsNone(self.card() if self.card() and self.card()["kind"] == "waits" else None)
        self.assertEqual(self.stands("gift")[0], "needs")
        ts.settle(card["key"], "filed by mistake")
        self.assertEqual(self.card()["kind"], "waits")  # it came to nothing: still waiting

    def test_a_session_that_begins_on_it_ends_the_wait_and_so_does_unblock(self):
        self.begins(A, topic="gift")
        self.assertEqual(self.stands("gift")[0], "works")
        self.says(A, unfinished=True)
        self.closed()
        self.assertNotEqual(self.stands("gift")[0], "needs")
        self.later(1)
        ts.topic_blocked("gift", "", needs_me="")
        self.assertEqual((self.stands("gift"), self.card()["actions"]), (("needs", "It waits for you"), []))
        ts.topic_unblock("gift")
        self.assertIsNone(self.card())

    def test_a_note_that_is_not_there_is_refused(self):
        self.assertRaises(ts.Stop, ts.topic_blocked, "gift", "x", needs_me="no-such-note")


if __name__ == "__main__":
    unittest.main()
