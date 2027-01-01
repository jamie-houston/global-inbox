"""A card's link on the phone, and what was written on a topic or a project in Messages and the search: the real
`task-session` on a made-up vault, the real road and hub, and `core/feed.py` at the other end. Made-up words only."""
import hashlib
import json
import os
import time
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401
import test_phone_topic
from core import feed, hub, record, road

ts = test_phone_topic.ts
E = test_phone_topic.E


class Base(test_phone_topic.Base):
    def link_of(self, key):
        """What the phone's page makes of the address `task-session ask` prints."""
        copies = [hub.Copy(self.there, "here")]
        return feed.linked(record.Record(self.there, "hermes").refresh().events, copies, hashlib.sha256(key.encode()).hexdigest()[:16])

    def asked(self, words, topic="shed", **more):
        self.as_guarded(E, lambda: ts.ask("proj", words, topic=topic, **more))
        return next(q["key"] for q in ts.open_questions() if q["text"] == words)

    def wrote(self, words, reply=None, topic="shed", private=False, **more):
        self.later(1)
        mid = ts.note_said("say", words, project="proj", private=private, **({"topic": topic} if topic else {}), **more)
        if reply:
            self.later(1)
            ts.note_passed(mid, "came", text=reply, **({"private": True} if private else {}))
        return mid


class Link(Base):
    def test_an_open_one_is_told_by_the_id_the_page_has(self):
        key = self.asked("Which roof?")
        self.carry()
        got = self.link_of(key)
        self.assertEqual((got["state"], got["id"]), ("open", next(c["id"] for c in self.phone()["cards"] if c["text"] == "Which roof?")))

    def test_one_that_is_put_off_is_open_and_its_row_says_until_when(self):
        key = self.asked("Which roof?")
        ts.snooze(f"q:{key}", "week")
        self.carry()
        got = self.link_of(key)
        row = next(c for c in self.phone()["cards"] if c["id"] == got["id"])
        self.assertEqual((got["state"], row["until"] > time.time()), ("open", True))

    def test_an_answered_one_has_the_answer_and_its_topic(self):
        key = self.asked("Which roof?")
        self.carry()
        self.later(1)
        ts.answer(key, "A flat one")
        shed = self.shown()
        got = self.link_of(key)
        self.assertEqual((got["state"], got["answer"], got["waits"], got["text"], got["topic"]), ("answered", "A flat one", False, "Which roof?", {"id": shed["id"], "title": "Shed"}))

    def test_one_answered_on_the_phone_says_so_before_the_mac_has_it_and_after(self):
        key = self.asked("Which roof?")
        shed = self.shown()
        self.assertEqual(self.press(self.link_of(key)["id"], "Change: A flat one", "answer"), (True, None))  # typed words from the phone answer nothing
        got = self.link_of(key)
        self.assertEqual((got["state"], got["answer"], got["waits"], got["topic"]["id"]), ("answered", "Change: A flat one", True, shed["id"]))
        self.later(1)
        self.taken()
        got = self.link_of(key)
        self.assertEqual((got["state"], got["answer"], got["waits"], got["topic"]["id"]), ("answered", "Change: A flat one", False, shed["id"]))

    def test_one_closed_without_an_answer(self):
        key = self.asked("Which roof?")
        self.carry()
        ts.settle(key, "found it in the notes")
        self.carry()
        self.assertEqual((self.link_of(key)["state"], self.link_of(key)["answer"]), ("closed", None))
        self.assertNotIn("found it in the notes", self.on_hermes())

    def test_a_plan_that_changed_after_it_was_asked_opens_the_new_card(self):
        self.note_says("# Plan\n\nTen boards.\n\n## Chunk 1: The box\n", "71-box")
        self.as_guarded(E, lambda: ts.ask_plan("proj", "The plan is ready", ["one"], "71-box", topic="shed"))
        key = next(q["key"] for q in ts.open_questions())
        self.carry()
        old = self.link_of(key)["id"]
        self.note_says("# Plan\n\nTwelve boards.\n\n## Chunk 1: The box\n", "71-box")
        self.later(1)
        with self.assertRaises(ts.Unused):
            ts.answer(key, "Approved")
        self.carry()
        got = self.link_of(key)
        self.assertEqual((got["state"], got["id"] != old, [c["id"] for c in self.phone()["cards"]]), ("open", True, [got["id"]]))

    def test_a_private_one_and_an_unknown_one_are_the_same_and_nothing_of_it_is_there(self):
        self.asked("Which roof?")
        ts.topic_join("gift", "x", "proj")
        ts.new_question({**ts.shape("SECRET words?", None, []), "topic": "gift"}, "proj", None, iter(["hush"]))
        self.carry()
        private = next(c for c in ts.all_cards().values() if c["text"] == "SECRET words?")
        self.assertTrue(private["private"])
        self.assertEqual(self.link_of(private["key"]), {"state": "gone"})
        self.assertEqual(self.link_of("proj:nothing"), {"state": "gone"})
        for word in ("SECRET", private["key"], road.called(private["key"])):
            self.assertNotIn(word, self.on_hermes())

    def test_no_name_goes_and_a_mac_of_before_says_nothing_so_the_page_does_as_it_did(self):
        key = self.asked("Which roof?")
        with mock.patch.object(road, "called", lambda key: None):  # the field is there with no value, as good as none
            self.carry()
        self.assertIsNone(self.link_of(key))
        self.assertNotIn(key, self.on_hermes())


class Written(Base):
    def rows(self, of="phone"):
        self.carry()
        rows = self.phone()["msgs"] if of == "phone" else ts.messages()["messages"]
        return [m for m in rows if m.get("asked")]

    def test_what_was_written_on_a_topic_and_a_project_is_in_messages_on_both(self):
        self.wrote("Order the wood too?", "Yes, ten boards.")
        self.wrote("How many nails?", "Forty.", topic=None)
        shed = self.shown()["id"]
        mac = [(m["text"], m["came"]["text"], m["asked"], m["project"], m["state"]) for m in self.rows("mac")]
        quick = mac[0][2].pop("talk")  # A quick question has no other place: a press opens its talk
        self.assertEqual(mac, [("How many nails?", "Forty.", {"card": None, "topic": None}, "proj", "answered"), ("Order the wood too?", "Yes, ten boards.", {"card": None, "topic": "shed"}, "proj", "answered")])
        phone = [(m["text"], m["came"], m["asked"], m["project"], m["kind"]) for m in self.rows()]
        self.assertEqual(phone[-1], ("Order the wood too?", "Yes, ten boards.", {"card": None, "topic": shed}, "proj", "discuss"))
        self.assertRegex(phone[0][2].pop("talk"), "^[0-9a-f]{16}$")  # its talk, by the id the page has of it
        self.assertTrue(quick)
        self.assertEqual(phone[0][:4], ("How many nails?", "Forty.", {"card": None, "topic": None}, "proj"))
        times = [m["at"] for m in self.phone()["msgs"]]
        self.assertEqual(times, sorted(times, reverse=True))

    def test_one_written_on_a_plan_leads_to_its_card_while_that_is_open(self):
        self.note_says("# Plan\n\nTen boards.\n\n## Chunk 1: The box\n", "71-box")
        self.as_guarded(E, lambda: ts.ask_plan("proj", "The plan is ready", ["one"], "71-box", topic="shed"))
        card = next(c for c in ts.all_cards().values() if c.get("ask") == "plan")
        self.wrote("Why ten?", "It is a big box.", key=card["key"], card=card["id"], about=card["text"])
        self.carry()
        there = next(c["id"] for c in self.phone()["cards"] if c["kind"] == "plan")
        self.assertEqual((self.rows("mac")[0]["asked"], self.rows()[0]["asked"]["card"]), ({"card": card["key"], "topic": "shed"}, there))
        self.later(1)
        ts.answer(card["key"], "Approved")
        self.assertEqual((self.rows("mac")[0]["asked"], self.rows()[0]["asked"]["card"]), ({"card": None, "topic": "shed"}, None))

    def test_one_that_waits_and_one_with_no_answer_say_so_and_make_no_card_need_the_user(self):
        self.wrote("Is it dry?")
        self.assertEqual((self.rows("mac")[0]["state"], self.rows("mac")[0]["says"]), ("way", "On its way."))
        self.later(3600)
        self.assertEqual((self.rows("mac")[0]["state"], self.rows("mac")[0]["says"]), ("none", "No answer came."))
        self.assertEqual(ts.lost(ts.messages()["messages"]), (set(), {}))

    def test_many_of_them_push_no_answer_out_of_the_list(self):
        self.answered("Which roof?", "A flat one")
        for n in range(105):
            self.wrote(f"Number {n}?", "Yes.")
        got = ts.messages()["messages"]
        self.assertEqual((len([m for m in got if m["kind"] == "say"]), [m["text"] for m in got if m["kind"] == "answer"]), (105, ["A flat one"]))

    def test_private_ones_stay_covered(self):
        self.wrote("SECRET question?", "SECRET reply", private=True)
        self.record(E, {"project": "proj", "role": "impl", "from": "launch", "guard": True})
        ts.HIDE = True
        try:
            self.assertNotIn("SECRET", json.dumps(ts.messages()))
        finally:
            ts.HIDE = False
        self.assertIn("SECRET question?", json.dumps(ts.messages()))
        self.rows()
        self.assertNotIn("SECRET", self.on_hermes())
        self.assertNotIn("SECRET", json.dumps(self.phone()))

    def test_of_a_private_topic_nothing_goes_and_a_session_is_not_told_its_name(self):
        with mock.patch.dict(os.environ, {"GI_PRIVATE": "1"}):
            ts.topic_join("zanzibar", "Quokka matters", "proj")
        self.wrote("SECRET wrap?", "SECRET green", topic="zanzibar", private=True)
        self.assertEqual(self.rows(), [])
        self.assertEqual([w for w in ("SECRET", "anzibar") if w in self.on_hermes()], [])
        ts.HIDE = True
        try:
            self.assertEqual([m["asked"] for m in ts.messages()["messages"] if m.get("asked")], [{"card": None, "topic": None}])
        finally:
            ts.HIDE = False


if __name__ == "__main__":
    unittest.main()
