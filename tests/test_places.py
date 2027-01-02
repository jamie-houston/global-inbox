"""Where what comes of a button is found: each button has a row in `places.json` (`here`: on the thing
itself; else where it goes, which leaves a line with a link; test_where.mjs presses them), and what is written on a plan, on
a result or on a project gets its reply there, on the Mac and on the phone. Made-up vault, record and hub; a stand-in for `claude`."""
import json
import os
import unittest
from unittest import mock

from paths import ROOT
import test_phone_press
from test_steps import A, MIN, ts
from core import buttons, feed, hub, said


class Rows(unittest.TestCase):
    def test_each_button_of_each_kind_has_a_row_and_no_row_is_left_over(self):
        there = {}
        for (kind, _), row in buttons.TABLE.items():
            for half in row.split("|"):
                there.setdefault(kind, set()).update({"choices": "answer"}.get(w.lstrip("*"), w.lstrip("*")) for w in buttons.words(half) if not w.startswith("["))
        there["topic"].add("say")
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "places.json")) as f:
            self.assertEqual({kind: set(rows) for kind, rows in json.load(f).items()}, there)


class Base(test_phone_press.Base):
    def setUp(self):
        super().setUp()
        self.note_says("# Plan\n\nTwo shelves.\n\n## Chunk 1: The box\n", "71-shed")
        self.later(1)
        ts.ask_plan("proj", "Plan for the shed", ["Two shelves"], "71-shed", topic="shed")
        self.key = next(c["key"] for c in ts.all_cards().values() if c.get("ask") == "plan")
        self.carry()

    def mac(self):
        return next(i for i in ts.cards()["items"] if i["id"] == "q:" + self.key)

    def there_too(self):
        return next(c for c in self.phone()["cards"] if c["kind"] == "plan")

    def both(self):
        """The talk on the card and in its topic, on the Mac and on the phone."""
        self.carry()
        on_mac = [(m["who"] == ts.ME, m["text"]) for m in self.mac()["thread"]]
        on_phone = [(m["you"], m["text"]) for m in self.there_too()["thread"]]
        talk = [[(x["text"], x["reply"], x["about"]) for x in t["page"]["talk"]] for t in (self.on_mac("shed"), self.the_topic("Shed"))]
        self.assertEqual((on_mac, talk[0]), (on_phone, talk[1]))
        return on_mac, talk[0]

    def on_mac(self, name):
        return next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"] if t["name"] == name)

    def presses_discuss(self, words=""):
        self.later(1)
        self.assertTrue(feed.press(self.on_there(), lambda: [hub.Copy(self.there, "here")], self.there_too()["id"], "discuss", words)[0])
        self.link.sync()
        ts.tell(ts.take_presses())


class OnAPlan(Base):
    """Only where there is no front desk and no session is known to have written the plan: else its words go to that session."""

    def setUp(self):
        for patch in (*(mock.patch.object(where, "own_id", lambda: None) for where in (ts, ts.cmd_projects)), mock.patch.dict(os.environ, {"CODEX_THREAD_ID": ""})):
            patch.start()
            self.addCleanup(patch.stop)
        super().setUp()
        patch = mock.patch.object(ts, "ALONE", True)
        patch.start()
        self.addCleanup(patch.stop)

    def test_from_the_mac_and_from_the_phone_it_is_on_the_card_and_in_its_topic_once(self):
        """Criteria 2 and 3."""
        sent = []
        ts.to_main = lambda message, focus=True: sent.append(message)
        for press in (lambda w: ts.main(["talk", self.key, w]), self.presses_discuss):
            with self.subTest(press):
                before = self.both()
                self.later(1)
                press("Why two shelves?")
                self.assertEqual(self.spawned, ["shed"])
                self.assertEqual(self.both()[0][len(before[0]):], [(True, "Why two shelves?")])
                self.assertEqual([(x["waits_for_reply"], x["replied"]) for x in [self.mac()]] + [(x["waiting"], x["replied"]) for x in [self.there_too()]], [(True, False)] * 2)
                self.runs()
                self.assertEqual([x[len(b):] for x, b in zip(self.both(), before)],
                                 [[(True, "Why two shelves?"), (False, "It is blue.")], [("Why two shelves?", "It is blue.", "Plan for the shed")]])
                self.assertEqual([(x["waits_for_reply"], x["replied"]) for x in [self.mac()]] + [(x["waiting"], x["replied"]) for x in [self.there_too()]], [(False, True)] * 2)
                self.assertRegex(self.calls()[-1]["argv"][-1], '[Oo]n the plan "Plan for the shed": Why')
        self.assertEqual(sent, [])  # the front desk has nothing to do with it
        ts.answer(self.key, "Approved")
        self.assertEqual(ts.said_threads(), {})

    def test_no_words_ask_for_a_summary_and_a_press_twice_is_one(self):
        ts.main(["talk", self.key, ""])
        ts.main(["talk", self.key, ""])
        self.assertEqual(self.both()[0], [(True, ts.PLAN_NO_WORDS)])

    def test_pressed_again_on_the_phone_after_the_mac_took_the_first_is_one(self):
        for words in ("Why?", ""):
            with self.subTest(words):
                before = len(ts.book().log())
                self.presses_discuss(words)
                self.carry()
                self.presses_discuss(words)
                self.assertEqual(len(ts.book().log()), before + 1)
                self.assertEqual(self.phone()["pressed"][0]["why"], None)
                self.runs()

    def test_on_the_phone_the_words_are_never_gone_between_the_press_and_the_topics_picture(self):
        feed.press(self.on_there(), lambda: [hub.Copy(self.there, "here")], self.there_too()["id"], "discuss", "Why?")
        shown = lambda: ([p["text"] for p in self.phone()["pressed"] if p["state"] == "waiting"], [m["text"] for m in self.there_too()["thread"]])
        self.link.sync()
        self.assertEqual(shown(), (["Why?"], []))
        told = ts.take_presses()
        self.link.sync()
        self.assertEqual(shown(), (["Why?"], []))  # the Mac has it, and its picture has not
        typed = []
        with test_phone_press.mock.patch.object(ts, "topic_say", lambda *a, **k: typed.append(self.link.sync() or shown())):  # what is there while it is typed, which can take minutes
            ts.tell(told)
        self.assertEqual((typed, shown()), ([([], ["Why?"])], ([], ["Why?"])))

    def test_replied_goes_when_the_user_writes_again_also_while_the_mac_sleeps(self):
        self.presses_discuss("Why?")
        self.runs()
        self.carry()
        self.assertTrue(self.there_too()["replied"])
        self.later(1)
        feed.press(self.on_there(), lambda: [hub.Copy(self.there, "here")], self.there_too()["id"], "discuss", "And then?")
        self.assertFalse(self.there_too()["replied"])

    def test_when_no_answer_comes_the_card_says_so_and_needs_the_user_again(self):
        self.does(die=True)
        ts.main(["talk", self.key, "Why?"])
        self.runs()
        self.assertEqual((self.mac()["waits_for_reply"], self.mac()["replied"], "none" in self.mac()["thread"][-1]), (False, False, True))
        self.carry()
        self.assertEqual((self.there_too()["waiting"], "none" in self.there_too()["thread"][-1]), (False, True))
        self.does()
        ts.main(["talk", self.key, "And now?"])
        self.later(6 * MIN)
        self.assertEqual((self.mac()["waits_for_reply"], self.mac()["thread"][-1]["none"]), (False, ""))

    def test_words_that_name_a_private_note_go_to_nobody_and_not_to_the_phone(self):
        """Criterion 6."""
        ts.main(["talk", self.key, "As private/journal/Walrus.md says"])
        self.assertEqual((self.spawned, self.mac()["waits_for_reply"]), ([], False))
        self.carry()
        self.assertNotIn("Walrus", self.on_hermes())
        self.presses_discuss("See private/journal/Gecko.md")
        self.carry()
        self.assertEqual(self.spawned, [])
        ts.tell([])
        self.assertEqual(sum(e["ev"] == "passed" and e["how"] == "failed" for e in ts.book().record.refresh().events), 2)  # and it isn't tried for ever

    def test_a_private_plan_goes_the_old_way_and_shows_nothing_there(self):
        self.note_says("# Plan\n\nSee private/journal/Walrus.md\n", "72-other")
        ts.ask_plan("proj", "Plan for the other", ["As private/journal/Walrus.md says"], "72-other", topic="shed")
        card = next(c for c in ts.all_cards().values() if c["key"] != self.key)
        self.assertTrue(ts.shut(card))
        self.assertIsNone(ts.answered_in(card))

    def test_the_record_has_it_as_one_line_of_the_topic(self):
        """So a version before this one, which knows no `key` there, shows it in the topic only."""
        ts.main(["talk", self.key, "Why?"])
        self.runs()
        found = said.fold(ts.book().events())
        self.assertEqual([m["kind"] for m in found if m.get("key") == self.key], ["say"])


class OnAResult(Base):
    def test_the_words_and_the_reply_stand_on_it_and_in_its_topic(self):
        """Criterion 4: nothing of it is in the screen's memory."""
        self.begins(A, topic="shed")
        self.as_guarded(A, lambda: ts.report("All of it", result="The box is there", left="nothing"))
        self.closed()
        mid = next(m["id"] for m in ts.book().log() if m["kind"] == "report")
        self.later(1)
        ts.not_right(mid, "The bed is empty")
        new = next(m["id"] for m in ts.book().log() if m.get("on_report") == mid)
        row = lambda: next(m for m in ts.messages()["finished"] if m["id"] == mid)
        phone = lambda: self.carry() or next(f for f in self.phone()["fin"] if f["title"] == "The box is there")
        came = lambda: next(x for x in self.on_mac("shed")["page"]["came"] if x["id"] == mid)
        self.assertEqual(([m["text"] for m in row()["thread"]], row()["replied"], bool(row()["waits"])), (["The bed is empty"], False, True))
        self.assertEqual(([m["text"] for m in phone()["thread"]], phone()["replied"]), (["The bed is empty"], False))
        self.later(1)
        ts.note_passed(new, "came", text="I'll have it filled")
        for thing in (row(), phone(), came()):
            self.assertEqual([m["text"] for m in thing["thread"]], ["The bed is empty", "I'll have it filled"])
        self.assertTrue(row()["replied"] and phone()["replied"])

    def test_dealt_with_or_after_a_day_it_says_that_no_reply_comes(self):
        self.begins(A, topic="shed")
        self.as_guarded(A, lambda: ts.report("All of it", result="The box is there", left="nothing"))
        self.closed()
        mid = next(m["id"] for m in ts.book().log() if m["kind"] == "report")
        there = lambda: self.carry() or [(x["thread"][-1].get("none"), x.get("waits", "")) for x in (next(m for m in ts.messages()["finished"] if m["id"] == mid), self.phone()["fin"][0])]
        self.later(1)
        ts.not_right(mid, "It leans")
        self.assertEqual([none for none, _ in there()], [None, None])
        self.assertTrue(there()[0][1])  # with no desk open: that it is saved
        self.later(86401)
        self.assertEqual(there(), [("", "")] * 2)
        ts.reports(taken=[next(m["id"] for m in ts.book().log() if m.get("on_report"))])
        self.assertEqual(there(), [("The front desk has dealt with it.", "")] * 2)

    def test_what_was_said_of_one_that_turned_private_later_is_covered_in_its_topic(self):
        self.begins(A, topic="shed")
        self.as_guarded(A, lambda: ts.report("All of it", result="The box is there", left="nothing"))
        self.closed()
        self.later(1)
        ts.not_right(next(m["id"] for m in ts.book().log() if m["kind"] == "report"), "The Quokka is missing")
        self.record(A, {"project": "proj", "role": "impl", "from": "launch", "private": True})
        self.carry()
        came = self.the_topic("Shed")["page"]["came"][0]
        self.assertEqual((came["text"], [m["text"] for m in came["thread"]]), (ts.HIDDEN, [ts.HIDDEN]))

    def test_on_a_done_topic_the_reply_stands_under_the_words(self):
        ts.answer(self.key, "Approved")
        self.later(1)
        ts.topic_done("shed")
        self.later(1)
        ts.topic_not_right("shed", "It leans")
        new = next(m["id"] for m in ts.book().log() if m.get("on_topic"))
        self.later(1)
        ts.note_passed(new, "came", text="It gets a brace")
        self.carry()
        for t in (self.on_mac("shed"), self.the_topic("Shed")):
            self.assertEqual([(x["kind"], x["text"]) for x in t["page"]["came"]][-2:], [("you", "It leans"), ("reply", "It gets a brace")])

    def test_of_a_private_one_nothing_goes_there(self):
        self.begins(A, topic="shed")
        self.later(1)
        self.record(A, {"project": "proj", "role": "impl", "from": "launch", "private": True})
        self.be(A)
        ts.report("Bilby matters", result="Bilby is there")
        ts.os.environ.pop("CLAUDE_CODE_SESSION_ID")
        mid = next(m["id"] for m in ts.book().log() if m["kind"] == "report")
        ts.not_right(mid, "The Quokka is missing")
        self.carry()
        for word in ("Bilby", "Quokka"):
            self.assertNotIn(word, self.on_hermes())


class OnAProject(Base):
    def row(self):
        return next(p for p in ts.glance(paged=True)["projects"] if p["project"] == "proj")

    def there_now(self):
        self.carry()
        return next(p for p in self.phone()["projects"] if p["project"] == "proj")

    def asks(self):
        self.later(1)
        ts.topic_ask("proj", "How many boards?")
        self.runs()
        self.later(1)

    def test_a_reply_is_news_until_its_page_was_open_on_either_screen(self):
        ts.topic_seen("shed")
        self.asks()
        self.assertEqual((self.row()["new"], self.there_now()["new"]), (1, 1))
        self.assertEqual(ts.main(["topic", "--until", str(self.row()["read"]), "--", "seen", "?proj"]), 0)
        self.assertEqual((self.row()["new"], self.there_now()["new"]), (0, 0))
        self.asks()
        p = self.there_now()
        feed.press(self.on_there(), lambda: [hub.Copy(self.there, "here")], p["id"], "seen", p["new_at"])
        self.assertEqual(self.there_now()["new"], 0)
        self.link.sync()
        ts.take_presses()
        self.assertEqual(self.row()["new"], 0)

    def test_a_new_topic_says_where_it_is_until_it_was_opened(self):
        ts.topic_seen("shed")
        self.assertIsNone(self.does_press("new", "Paint", title=None))
        self.minute()
        here = lambda: (self.on_mac("paint")["page"].get("unopened"), self.carry() or self.the_topic("Paint")["page"].get("unopened"))
        self.assertEqual(here(), (True, True))
        self.later(1)
        ts.topic_seen("paint")
        self.assertEqual(here(), (None, None))
        self.assertNotIn("unopened", self.on_mac("shed")["page"])


if __name__ == "__main__":
    unittest.main()
