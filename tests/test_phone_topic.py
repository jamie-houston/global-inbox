"""The page of a topic on the phone: the real `task-session` on a made-up vault writes what the page
gets of each topic, the real road and hub take it to a made-up Hermes, `core/feed.py` reads it there, and a press comes back. Made-up words only."""
import json
import os
import unittest

from paths import ROOT  # noqa: F401
import test_phone_projects as phone_projects
from test_steps import A, B
from core import feed, hub, record

ts = phone_projects.ts
C, E = phone_projects.C, phone_projects.E
NOTE = "73-shed-note"


class Base(phone_projects.Base):
    def setUp(self):
        super().setUp()
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        ts.topic_join("shed", "Build the shed", "proj")
        self.switch()

    def mac(self, name="shed"):
        ts.look()
        return next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"] if t["name"] == name)

    def shown(self, title="Shed"):
        self.carry()
        return self.the_topic(title)

    def answered(self, words, answer, topic="shed"):
        """A question of a guarded session, answered by Jordy."""
        self.later(1)
        self.as_guarded(E, lambda: ts.ask("proj", words, topic=topic))
        self.later(1)
        ts.answer(next(q["key"] for q in ts.open_questions() if q["text"] == words), answer)

    def said(self, words, kind="say", private=False, topic="shed"):
        self.later(1)
        ts.note_said(kind, words, project="proj", private=private, topic=topic)

    def noted(self, text, name=NOTE, topic="shed"):
        self.note_says(text, name)
        ts.topic_add(topic, name)

    def press(self, ident, words, do="seen"):
        return feed.press(record.Record(self.there, "hermes"), lambda: [hub.Copy(self.there, "here")], ident, do, words)

    def taken(self):
        """What the Mac does with what was pressed there."""
        self.link.sync()  # it fetches the press
        ts.take_presses()
        self.carry()


class Same(Base):
    def test_25_next_waits_answers_and_the_count_are_the_same_on_both(self):
        ts.topic_steps("shed", "70-search")
        ts.topic_describe("shed", "A dry place for the bikes")
        self.answered("Which roof?", "A flat one")
        self.said("Order the wood too?")
        self.later(1)
        ts.topic_step("shed", "plan", "done")
        self.begins(A, topic="shed", step="1")
        self.later(1)
        self.be(A)
        ts.report("The floor is in", result="The floor is in", left="the roof")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        ts.topic_blocked("shed", "Waits for the paint")
        mac, there = self.mac(), self.shown()
        for key in ("next", "waits", "since", "new", "new_at", "asked"):
            self.assertEqual(there["page"][key], mac["page"][key], key)
        for key in ("answers", "came", "talk"):  # the messages' own ids don't go
            self.assertEqual([{f: v for f, v in x.items() if f != "of"} for x in there["page"][key]], [{f: v for f, v in x.items() if f not in ("id", "of", "talk")} for x in mac["page"][key]], key)
        self.assertEqual([a["text"] for a in there["page"]["answers"]], ["A flat one"])
        self.assertEqual(([s["name"] for s in there["steps"]], there["description"]), ([s["name"] for s in mac["steps"]], mac["description"]))

    def test_25_the_last_twenty_answers_go_and_the_others_are_counted(self):
        for n in range(23):
            self.answered(f"Board number {n}?", f"Yes {n}")
        page = self.shown()["page"]
        self.assertEqual((len(page["answers"]), page["older_answers"], page["answers"][-1]["text"]), (20, 3, "Yes 22"))
        self.assertEqual(len(self.mac()["page"]["answers"]), 23)

    def test_25_a_note_opens_there_and_is_written_only_when_it_changes(self):
        self.noted("---\ntype: x\n---\n# What to buy\n\nTen boards.\n")
        t = self.shown()
        self.assertEqual([n["name"] for n in t["notes"]], [NOTE])
        copies = [hub.Copy(self.there, "here")]
        self.assertEqual(feed.plan(copies, t["notes"][0]["id"]), "# What to buy\n\nTen boards.")
        noted = lambda: len([e for e in self.views() if e.get("what", {}).get("kind") == "note"])
        before = noted()
        self.later(60)
        self.said("And nails?")
        self.carry()
        self.assertEqual(noted(), before)
        self.note_says("# What to buy\n\nTwelve boards.\n", NOTE)
        self.carry()
        self.assertEqual(feed.plan([hub.Copy(self.there, "here")], t["notes"][0]["id"]), "# What to buy\n\nTwelve boards.")

    def test_when_a_private_thing_came_stays_on_the_mac(self):
        """An ordinary topic says on the phone whose turn it is, and not since when, if that moment is a private session's or a private question's."""
        def private_question():
            self.begins(A, topic="shed")
            self.be(A)
            real, ts.why_private = ts.why_private, lambda *a: "it read a private note"
            ts.ask("proj", "Red or blue?", slug="colour", topic="shed")
            ts.why_private = real
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

        def private_session(state):
            self.titled(B, "Wombat letter")
            self.begins(B, topic="shed", pid=2, guard=False)
            self.status[2] = state
            self.speaks(B, "user", "go")

        def reported():
            private_session("done")
            self.be(B)
            ts.report("Okapi", result="Okapi result", left="Okapi left")
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

        def ended():
            private_session("working")
            self.later(600)
            self.closed(2)

        for what, turn in ((private_question, "you"), (lambda: private_session("blocked"), "you"), (reported, "desk"), (ended, "desk")):
            self.tearDown()
            self.doCleanups()
            self.setUp()
            what()
            self.later(60)
            mac, there = self.mac(), self.shown()
            with self.subTest(act=mac["act"]):
                self.assertEqual((there["turn"], there["since"]), (turn, None))
                self.assertTrue(mac["since"])

    def test_a_plan_that_waits_without_a_card_says_only_that_it_does(self):
        self.note_says("# Plan\n\nAsk Robin first.\n\n## Chunk 1: The box\n", "71-gift")
        ts.topic_blocked("shed", "Robin has to agree", needs_me="71-gift")
        t = self.shown()
        self.assertIs(t["wait"], True)
        for word in ("Ask Robin first", "71-gift"):
            self.assertNotIn(word, self.on_hermes())


class Seen(Base):
    def new(self):
        return self.shown()["page"]["new"]

    def test_26_seen_on_the_phone_is_seen_on_the_mac(self):
        ts.topic_seen("shed")
        self.answered("Which roof?", "A flat one")
        t = self.shown()
        self.assertGreaterEqual(t["page"]["new"], 1)
        self.assertEqual(self.press(t["id"], t["page"]["new_at"]), (True, None))
        self.link.sync()
        self.assertEqual(self.the_topic("Shed")["page"]["new"], 0)  # there at once, before the Mac has it
        self.later(30)
        self.taken()
        self.assertEqual((self.mac()["page"]["new"], self.the_topic("Shed")["page"]["new"]), (0, 0))
        self.assertEqual(self.phone()["pressed"], [])  # it is nothing that was answered

    def test_26_what_came_after_the_list_that_was_shown_stays_new(self):
        ts.topic_seen("shed")
        self.answered("Which roof?", "A flat one")
        t = self.shown()
        self.later(5)
        self.answered("Which door?", "A green one")
        self.press(t["id"], t["page"]["new_at"])
        self.later(30)
        self.taken()
        self.assertEqual(self.mac()["page"]["new"], 1)

    def test_26_seen_on_the_mac_is_seen_on_the_phone(self):
        ts.topic_seen("shed")
        self.answered("Which roof?", "A flat one")
        self.assertGreaterEqual(self.new(), 1)
        self.later(5)
        ts.topic_seen("shed")
        self.assertEqual(self.new(), 0)

    def test_26_a_first_look_counts_too_and_a_press_twice_is_one(self):
        t = self.shown()
        self.assertIsNone(t["page"]["since"])
        self.press(t["id"], "")
        self.press(t["id"], "")
        self.assertEqual(len([e for e in feed.pressed(record.Record(self.there, "hermes").refresh().events) if e["do"] == "seen"]), 1)
        self.later(30)
        self.taken()
        self.assertIsNotNone(self.mac()["page"]["since"])

    def test_a_press_for_a_topic_that_is_not_there_is_refused(self):
        self.carry()
        self.assertEqual(self.press("0123456789abcdef", "")[1], "That topic isn't there any more.")


class ShowMeThePlan(Base):
    """The button under a plan that waits with no card: the command `lib.command("plan-card")` gives, run by no session."""

    def show_me(self, body="Ten boards.", summary="Read it, then say yes or what to change", topic="shed", note="71-gift"):
        self.note_says(f"# Plan\n\n{body}\n\n## Chunk 1: The box\n", note)
        ts.topic_blocked(topic, "Your yes", needs_me=note)
        self.later(1)
        ts.ask_plan("proj", "Plan for: Shed", [summary], note, topic=topic)
        return next(c for c in ts.all_cards().values() if c["topic"] == topic and not c["end"])

    def desk(self):
        """What an ordinary session is printed of Jordy's answers."""
        self.record(C, {"project": "proj", "role": "impl", "from": "launch", "guard": True})
        self.be(C)
        ts.HIDE = True
        try:
            return ts.answers()
        finally:
            ts.HIDE = False
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def test_the_plan_is_on_the_phone_with_its_text_and_the_desk_reads_the_change(self):
        card = self.show_me()
        self.carry()
        self.assertFalse(ts.shut(card))
        there = next(c for c in self.phone()["cards"] if c["kind"] == "plan")
        self.assertIn("Ten boards.", feed.plan([hub.Copy(self.there, "here")], there["id"]))
        self.assertIn("The box", self.on_hermes())  # the steps it filed aren't covered
        self.later(1)
        ts.answer(card["key"], "Change: ask Sam too")
        self.assertIn("Change: ask Sam too", self.desk())
        self.assertEqual(self.mac()["state"], "needs")  # no session has it yet

    def stays_private(self, card, *words):
        self.carry()
        self.assertTrue(card["private"])
        self.later(1)
        ts.answer(card["key"], "Change: ask Sam too")
        self.carry()
        for word in (*words, "Ten boards", "Sam too", "71-gift"):
            self.assertNotIn(word, self.on_hermes())

    def test_on_a_private_topic_no_word_goes(self):
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("numbat", "Bilby matters", "proj")
        os.environ.pop("GI_PRIVATE")
        card = self.show_me(topic="numbat")
        self.assertTrue(ts.shut(card))
        self.stays_private(card, "Plan for", "Bilby")

    def test_a_note_that_names_a_private_one_sends_no_word(self):
        self.stays_private(self.show_me("Ten boards. See private/journal/Walrus.md"), "Plan for", "Walrus")

    def test_words_that_name_a_private_note_send_none(self):
        card = self.show_me(summary="As private/journal/Walrus.md says")
        self.assertTrue(ts.shut(card))
        self.stays_private(card, "Plan for", "Walrus")


class Private(Base):
    KEPT = ("Zanzibar", "Quokka", "Kakapo", "Wombat", "Dingo", "Numbat", "Bilby", "Tapir", "Okapi", "Walrus", "Lemur", "Gecko")

    def test_27_no_private_word_leaves_the_mac_and_the_ordinary_ones_do(self):
        ts.topic_steps("shed", "70-search")
        self.answered("Which roof?", "A flat one")
        self.noted("# Boards\n\nTen boards.\n")
        self.noted("The diary says more: private/journal/Walrus.md\n", "74-points")
        os.makedirs(f"{ts.VAULT}/private", exist_ok=True)
        ts.write(f"{ts.VAULT}/private/Lemur-diary.md", "Lemur")
        os.symlink(f"{ts.VAULT}/private/Lemur-diary.md", f"{ts.VAULT}/areas/x/proj/stories/75-link.md")
        ts.topic_add("shed", "75-link")
        # private messages of every kind the page draws, on an ordinary topic
        self.said("Zanzibar question", private=True)
        self.said("Quokka answer", kind="answer", private=True)
        self.said("Kakapo report", kind="report", private=True)
        self.said("Wombat talk", kind="discuss", private=True)
        self.said("Dingo names private/journal.md")
        # A private topic with all a topic can have
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("numbat", "Bilby matters", "proj")
        ts.topic_describe("numbat", "Tapir description")
        os.environ.pop("GI_PRIVATE")
        self.noted("Okapi note\n", "76-hidden", "numbat")
        self.answered("Gecko question?", "Gecko answer", "numbat")
        # numbers and passwords never go, from a note either
        self.noted("The card is 4539 1488 0343 6467 and password: Hunter" + "22\n", "77-numbers")
        self.carry()
        sent = self.on_hermes()
        for word in ("A flat one", "Which roof?", "Ten boards", "The box"):
            self.assertIn(word, sent)
        for word in (*self.KEPT, "4539 1488", "Hunter22", "76-hidden", "75-link"):
            self.assertNotIn(word, sent)
        t = self.the_topic("Shed")
        self.assertIn(ts.HIDDEN, [a["text"] for a in t["page"]["answers"]])
        copies = [hub.Copy(self.there, "here")]
        self.assertEqual(feed.plan(copies, next(n["id"] for n in t["notes"] if n["name"] == "74-points")), ts.HIDDEN)
        self.assertEqual(sorted(n["name"] for n in t["notes"]), [NOTE, "74-points", "77-numbers"])
        private = next(t for p in self.projects() for t in p["topics"] if t.get("private"))
        self.assertEqual((private.get("page"), private.get("notes"), private.get("description")), (None, None, None))

    def test_a_note_that_is_gone_from_the_page_takes_its_words_along(self):
        self.noted("Ten boards.\n")
        note = self.shown()["notes"][0]["id"]
        os.remove(f"{ts.VAULT}/areas/x/proj/stories/{NOTE}.md")
        self.carry()
        self.assertNotIn("notes", self.the_topic("Shed"))
        self.assertIsNone(feed.plan([hub.Copy(self.there, "here")], note))


if __name__ == "__main__":
    unittest.main()
