"""The phone's page shows another machine's cards, finished work and messages, and takes presses on them.
Made-up words in throwaway folders: a Mac and a Hermes with the real code between them, and once the real `gi page`. The lock is `test_gi_page.py`'s."""
import json
import tempfile
import time
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401 (first: it says where the code is, and makes the settings)
import practice_lock

practice_lock.require()
import test_gi_hub
import test_gi_page
import test_gi_store
from test_road import NUMBER, Pair, from_before
from core import feed, hub, road, said

DAY = 86400


def card(ident, ask="choose", text="Which colour?", **more):
    return {"ev": "card", "id": ident, "at": time.time(), "key": f"p:{ident}", "ask": ask, "text": text, "choices": ["red", "blue"] if ask == "choose" else [],
            "project": "paint", **more}


class Feed(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.p = Pair(d.name)
        self.p.switch(True)

    def add(self, *lines):
        self.p.book.add(*lines)
        self.p.link.sync()

    def copies(self):
        return [hub.Copy(self.p.there, "mac")]

    def show(self, now=None):
        self.p.hermes.refresh()
        return feed.show(self.p.hermes.events, self.copies()[0], now)

    def press(self, ident, words, do="answer"):
        return feed.press(self.p.hermes, self.copies, ident, do, words)

    def presses(self):
        return feed.pressed(self.p.hermes.refresh().events)

    def the_card(self, text):
        return next(c for c in self.show()["cards"] if c.get("text") == text)

    def taken(self, how="taken", why=None, press=None):
        self.add({"ev": "taken", "press": press or self.presses()[-1]["id"], "at": time.time(), "how": how, **({"why": why} if why else {})})

    def test_snooze_puts_a_card_off_at_once_and_only_by_a_time_in_the_list(self):
        """A press like an answer; the Mac runs its own snooze, this only shows it at once."""
        self.add(card("a"), card("p", private=True, text="SECRET words"))
        ident = self.the_card("Which colour?")["id"]
        private = next(c["id"] for c in self.show()["cards"] if c["private"])
        for words in ("", "year", "3600", "Approved"):
            self.assertEqual(self.press(ident, words, "snooze"), (True, "That isn't a time to snooze for."), words)
        self.assertIn("private", self.press(private, "hour", "snooze")[1])
        self.assertEqual(self.press("nothing", "hour", "snooze"), (False, None))
        self.assertEqual(self.presses(), [])
        self.assertEqual(self.press(ident, "week", "snooze"), (True, None))
        self.assertEqual(self.press(ident, "week", "snooze"), (True, None))  # pressed again: once
        self.assertEqual(len(self.presses()), 1)
        out = self.show()
        row = next(c for c in out["cards"] if not c["private"])
        self.assertAlmostEqual(row["until"], time.time() + 7 * DAY, delta=60)
        self.assertEqual((out["pressed"][0]["do"], out["pressed"][0]["state"]), ("snooze", "waiting"))
        with mock.patch("time.time", return_value=time.time() + 8 * DAY):  # the Mac was shut all that time, and the week has run out
            self.assertEqual(self.press(ident, "week", "snooze"), (True, None))
        self.assertEqual(len(self.presses()), 2)
        self.assertEqual(self.press(ident, "red"), (True, None))  # A put-off card can still be answered
        self.assertNotIn("Which colour?", [c.get("text") for c in self.show()["cards"]])

    def test_a_card_of_each_kind_with_the_recommended_one(self):
        self.add(card("a", recommended=1, title="The hall", note="SECRET", topic="SECRET"), card("b", "yesno", "Dry?"), card("c", "write", "What else?"),
                 card("d", "plan", "Plan 7 is ready", summary=["Paint it"], plan="# Plan", note="SECRET"), card("e", private=True, text="SECRET words"))
        cards = self.show()["cards"]
        self.assertNotIn("SECRET", json.dumps(cards))
        self.assertEqual([c.get("kind") for c in cards], ["choose", "yesno", "write", "plan", None])
        self.assertEqual((cards[0]["recommended"], cards[0]["title"], cards[0]["project"], cards[0]["choices"]), (1, "The hall", "paint", ["red", "blue"]))
        self.assertEqual((cards[3]["plan"], "Plan" in json.dumps(cards[3]["summary"]), "# Plan" in json.dumps(cards)), (True, False, False))  # the text comes when opened
        self.assertEqual(feed.plan(self.copies(), cards[3]["id"]), "# Plan")
        self.assertEqual(set(cards[4]), {"id", "rec", "private", "machine", "at", "until"})
        for ident in (cards[4]["id"], cards[0]["id"], "nothing"):
            self.assertIsNone(feed.plan(self.copies(), ident))

    def test_an_answer_waits_and_a_second_one_is_refused_but_discuss_is_not(self):
        self.add(card("a"))
        ident = self.the_card("Which colour?")["id"]
        self.assertEqual(self.press(ident, "why these two?", "discuss"), (True, None))
        self.assertEqual(self.press(ident, "", "discuss"), (True, None))
        self.assertEqual(len(self.show()["cards"]), 1)  # Discuss leaves it open
        self.assertEqual(self.press(ident, "red"), (True, None))
        theirs, why = self.press(ident, "blue")
        self.assertIn("already answered here: red", why)
        out = self.show()
        self.assertEqual((out["cards"], [p["state"] for p in out["pressed"]], out["pressed"][0]["title"]), ([], ["waiting"] * 3, "Which colour?"))
        self.assertEqual(len({p["id"] for p in self.presses()}), 3)

    def test_taken_and_not_used_and_for_how_long(self):
        self.add(card("a"), card("b", text="And the door?"))
        first, second = [c["id"] for c in self.show()["cards"]]
        self.press(first, "red")
        self.taken()
        self.add({"ev": "card_end", "card": "a", "at": time.time(), "how": "answered", "said": "m"})
        self.press(second, "blue")
        self.taken("unused", "note")
        out = self.show()
        self.assertEqual([(p["state"], p["why"]) for p in out["pressed"]], [("unused", "note"), ("taken", None)])
        self.assertEqual([c["id"] for c in out["cards"]], [second])  # not used, so it is back
        self.assertEqual(self.press(second, "red"), (True, None))  # and may be answered again
        self.assertEqual(self.press(first, "red"), (True, "It was already answered, or closed."))
        self.assertEqual([p["state"] for p in self.show(time.time() + DAY + 60)["pressed"]], ["waiting"])  # that one shows until the Mac says

    def test_a_discuss_that_waits_is_not_saved_twice(self):
        self.add(card("a"))
        ident = self.the_card("Which colour?")["id"]
        self.assertEqual(self.press(ident, "why?", "discuss"), (True, None))
        theirs, why = self.press(ident, "why?", "discuss")  # the reply was lost, so it was pressed again
        self.assertTrue(theirs)
        self.assertIn("here already", why)
        self.assertEqual(len(self.presses()), 1)
        self.assertEqual(self.press(ident, "and why not green?", "discuss"), (True, None))
        self.taken(press=self.presses()[0]["id"])
        self.assertEqual(self.press(ident, "why?", "discuss"), (True, None))  # the Mac has the first: saying it again is meant

    def test_off_brings_no_old_answer_back(self):
        self.add(card("a"), card("b", text="And the door?"), card("c", text="The stairs?"))
        first, second, third = [c["id"] for c in self.show()["cards"]]
        self.press(first, "red")
        self.taken()
        self.add({"ev": "card_end", "card": "a", "at": time.time(), "how": "answered", "said": "m"})
        self.press(second, "blue")
        self.taken("unused", "note")
        self.press(third, "green")  # still waiting when it is switched off
        self.p.switch(False)
        self.p.link.sync()
        for now in (None, time.time() + 30 * DAY):
            self.assertEqual(self.show(now)["pressed"], [])
        self.assertEqual([p["text"] for p in self.presses()], ["red", "blue", "green"])  # the hub's own record keeps them

    def test_what_is_refused_writes_nothing(self):
        self.add(card("a"), card("d", "plan", "Plan 7 is ready"), card("e", private=True))
        cards = self.show()["cards"]
        plain, unread, private = [c["id"] for c in cards]
        for ident, words, said_why in ((private, "red", "private card"), (plain, "  ", "no words"), (unread, "Approved", "Read this one on the Mac"),
                                       (plain, f"from account {NUMBER}", "account number")):
            theirs, why = self.press(ident, words)
            self.assertTrue(theirs)
            self.assertIn(said_why, why)
            self.assertNotIn(NUMBER, why)
        self.assertEqual(self.press("nothing", "red"), (False, None))
        self.assertEqual(self.presses(), [])
        self.assertEqual(self.press(unread, "Change: smaller"), (True, None))  # it may still be sent back

    def test_finished_work_of_a_week_and_every_message(self):
        now = time.time()
        line = lambda ident, kind, text, days=0, **more: {"ev": "said", "id": ident, "at": now - days * DAY, "kind": kind, "text": text, "project": "paint", **more}
        self.add(card("a"))
        self.add(line("1", "report", "# Painted\nall of it", result="The hall is red", left="Let it dry"), line("2", "report", "SECRET words", private=True),
                 line("3", "answer", "red"), line("4", "discuss", "why?", key="p:a"), line("5", "reply", "because", key="p:a"), line("6", "discuss", "and the door?"),
                 line("7", "report", "old work", 6.5))
        self.add({"ev": "passed", "said": "3", "how": "came", "at": now, "text": "Done, red it is"})
        out = self.show()
        self.assertNotIn("SECRET", json.dumps(out))
        self.assertEqual({(f["private"], f.get("title"), f.get("left")) for f in out["fin"]},
                         {(False, "old work", None), (True, None, None), (False, "The hall is red", "Let it dry")})
        self.assertEqual({m.get("came") for m in out["msgs"] if not m["private"]}, {None, "Done, red it is", "because"})
        by_words = {m["text"]: m for m in out["msgs"] if not m["private"]}
        self.assertIsNone(by_words["and the door?"]["came"])  # A reply answers its own card's words, not all that has none
        self.assertEqual(by_words["why?"]["about"], "Which colour?")
        self.assertEqual([(t["you"], t["text"]) for t in out["cards"][0]["thread"]], [(True, "why?"), (False, "because")])
        talk = {m["text"]: m.get("talk") for m in out["msgs"] if not m["private"]}  # A card's thread is one talk, as on the Mac
        self.assertTrue(talk["why?"])
        self.assertEqual((talk["because"], talk["and the door?"] != talk["why?"]), (talk["why?"], True))
        later = self.show(now + 40 * DAY)
        self.assertEqual((later["fin"], sorted(m.get("text") for m in later["msgs"] if not m["private"])),
                         ([], sorted(["# Painted\nall of it", "old work", "red", "why?", "because", "and the door?"])))  # results end after a week, what was said stays
        self.assertNotIn("SECRET", json.dumps(later))

    def test_one_put_off_says_until_when(self):
        self.add(card("a", until=time.time() + DAY))
        self.assertGreater(self.show()["cards"][0]["until"], time.time())

    def test_off_nothing_is_there_to_show_or_press(self):
        self.add(card("a"))
        ident = self.the_card("Which colour?")["id"]
        self.p.switch(False)
        self.p.link.sync()
        out = self.show()
        self.assertEqual((out["cards"], out["fin"], out["msgs"]), ([], [], []))
        self.assertEqual(self.press(ident, "red"), (False, None))


class Page(unittest.TestCase):
    """The same through the real `gi page`, as the phone reaches it."""
    for name in ("write", "git", "agent", "call", "gi", "json", "add", "worker", "end_workers", "until", "task"):
        locals()[name] = getattr(test_gi_hub.Hub, name)
    for name in ("todoist", "put", "there", "ssh", "set", "on_hermes", "lines", "mac", "answers", "ask", "settle"):
        locals()[name] = getattr(test_gi_hub.Hub, name)
    for name in ("setUp", "settings", "start", "answers_at_all", "off", "send", "by_proxy", "by_page", "waiting"):
        locals()[name] = getattr(test_gi_page.Page, name)

    def press(self, ident, words, do="answer", **headers):
        code, _, text = self.send("POST", "/answer", self.by_page(**headers), json.dumps({"id": ident, "words": words, "do": do}).encode())
        return code, text

    def test_typed_words_from_an_older_page_answer_nothing(self):
        """A page left open from before draws "Send feedback" and still posts it as an answer: it is never one (`core/feed.py`)."""
        book = said.Said(f"{self.home}/state", "mac")
        book.record.write(road.line(True))
        book.add(card("a"), card("w", ask="words", text="What name?"), card("y", ask="yesno", text="Now?"), card("t", ask="todo", text="Try it"), card("c", text="Which door?"), card("h", text="These dinners?", typed=True))
        self.gi("sync")
        self.start()
        ids = {c["text"]: c["id"] for c in self.waiting()["cards"]}
        for text, words in (("Which colour?", "why these two?"), ("What name?", "what for?"), ("Now?", "Change: later"), ("Try it", "it works"), ("Which door?", "blue"), ("These dinners?", "Tue rice")):
            self.assertEqual(self.press(ids[text], words)[0], 200, words)
        self.gi("sync")
        got = [(e["do"], e["text"]) for e in road.pressed(book.record.refresh().events, hub.copies(book.record))]
        self.assertEqual(got, [("discuss", "why these two?"), ("discuss", "what for?"), ("answer", "Change: later"), ("answer", "it works"), ("answer", "blue"), ("answer", "Tue rice")])

    def test_a_card_of_the_mac_is_shown_read_and_answered(self):
        book = said.Said(f"{self.home}/state", "mac")
        book.record.write(road.line(True))
        book.add(card("a", recommended=0), card("d", "plan", "Plan 7 is ready", plan="## Parts\n\n### One\n\ntext"))
        self.gi("sync")
        self.start()
        one, two = self.waiting()["cards"]
        self.assertEqual((one["recommended"], two["plan"]), (0, True))
        code, _, text = self.send("GET", f"/plan/{two['id']}", self.by_proxy())
        self.assertEqual((code, json.loads(text)["plan"]), (200, "## Parts\n\n### One\n\ntext"))
        for path in (f"/plan/{one['id']}", "/plan/nothing", "/plan/../record.jsonl", "/plan/"):
            self.assertEqual(self.send("GET", path, self.by_proxy())[0], 404, path)
        self.assertEqual(self.send("GET", f"/plan/{two['id']}", self.by_proxy(test_gi_page.MAC))[0], 403)
        self.assertEqual(self.press(one["id"], "red", **{"X-Forwarded-For": test_gi_page.MAC})[0], 403)
        self.assertEqual(self.press(one["id"], "red", "delete")[0], 400)
        self.assertEqual(self.press(one["id"], "why?", "discuss")[0], 200)
        self.assertEqual(self.press(one["id"], "red")[0], 200)
        self.assertEqual(self.press(one["id"], "blue")[0], 409)
        now = self.waiting()
        self.assertEqual(([c["id"] for c in now["cards"]], now["machines"][0]["saved"]), ([two["id"]], 2))
        self.gi("sync")  # the Mac fetches them
        self.assertEqual([(e["do"], e["text"]) for e in road.pressed(book.record.refresh().events, hub.copies(book.record))], [("discuss", "why?"), ("answer", "red")])


if __name__ == "__main__":
    unittest.main()
