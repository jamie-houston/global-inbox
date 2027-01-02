"""What was pressed on the phone's page, taken in on the Mac: it counts once, the first answer counts, and Discuss is
told at least once, wherever the Mac goes off. The page writes no press yet, so these tests write them on a made-up Hermes, as an earlier part fixed them
(`id`, `at`, `card`, `do`, `text`). The attacks are those on the road before this one. Everything that may never get to Hermes has SECRET in it."""
import contextlib
import json
import os
import re
import shutil
import subprocess
import time
import unittest
import unittest.mock
import uuid

from paths import PARTS, own, ROOT, stand_in
import practice_lock

practice_lock.require()
import test_answers
import test_private_sessions
from test_answers import DESK, OTHER, OWN, SECRET, WORKER
from test_road import Pair, everything_in
from test_said import Cut
from core import hub, record, road


class Presses(test_answers.Scene):
    def setUp(self):
        super().setUp()
        self.put(f"{self.top}/config/settings.json", json.dumps({"machine": "mac"}))
        os.environ["GI_CONFIG"] = f"{self.top}/config"
        self.p = Pair(self.top)
        self.p.mac = f"{self.top}/state/gi"
        self.p.open()
        self.began = []  # what a command starts beside itself: (the answers to tell)
        self.ts.tell_beside = self.began.append
        self.switch(True)

    # --- both ends

    def switch(self, on):
        self.p.switch(on)
        self.sync()

    def sync(self):
        self.p.link.sync()

    def page(self):
        """{its words: the card}, of the cards the page would show as open."""
        lines = self.p.copy()
        ended = {e["card"] for e in lines if e["ev"] == "card_end"}
        return {e.get("text"): e for e in lines if e["ev"] == "card" and e["id"] not in ended}

    def press(self, words, text, do="answer", ident=None, sync=True):
        """Press on the card with these words (or on that id), and let it get to the Mac's copy."""
        self.sync()
        card = ident or self.page()[words]["id"]
        name = uuid.uuid4().hex[:12]
        self.p.hermes.write({"ev": "press", "id": name, "at": time.time(), "card": card, "do": do, "text": text})
        if sync:
            self.sync()
        return name

    def look(self, ok=True):
        """What Overview does once a minute, and what that starts beside it."""
        out = self.cmd("presses")
        return out + self.tell(ok)

    def tell(self, ok=True):
        out = ""
        for ids in self.began[:]:
            self.began.remove(ids)
            out += self.cmd("presses", "--tell", *ids, ok=ok)
        return out

    def lines(self, ev):
        return [e for e in record.Record(self.p.mac, "mac").refresh().events if e["ev"] == ev]

    def became(self, name):
        """What the page hears of this press: (how, why)."""
        self.sync()
        e, = [e for e in self.p.copy() if e["ev"] == "taken" and e["press"] == name]
        return e["how"], e.get("why")

    def answers(self):
        """Every answer that counts: a closed card's."""
        log = {m["id"]: m["text"] for m in self.ts.book().log()}
        return [log[c["said"]] for c in self.ts.all_cards().values() if c["said"]]

    def plan(self, words="Plan 7", file="07-x", by=WORKER):
        return self.ask(by, "paint", words, "--plan", "--summary", "One", "--file", file)


class Taken(Presses):
    def test_an_answer_reaches_the_session_that_asked_and_the_card_is_gone_in_both_places(self):
        self.open(WORKER)
        self.ask(WORKER)
        name = self.press("Red?", "dark red")
        self.assertEqual((self.answers(), self.sent), ([], []))  # the Mac hasn't looked yet: asleep, it waits
        self.look()
        self.assertEqual(self.sent, [("worker", own("Jordy answered:\nQ: Red?\nA: dark red\nCarry on."))])
        self.assertEqual((self.answers(), self.became(name), self.page()), (["dark red"], ("taken", None), {}))
        m, = self.ts.said_log()
        self.assertEqual((m["kind"], m["by"], bool(m["sent"])), ("answer", None, True))
        self.look()
        self.assertEqual((len(self.sent), len(self.lines("taken"))), (1, 1))

    def test_answer_its_cards_end_and_taken_go_in_with_one_write(self):
        self.open(WORKER)
        self.ask(WORKER)
        self.press("Red?", "dark red")
        writes, real = [], self.ts.book().record.add
        with unittest.mock.patch.object(self.ts.book().record, "add", side_effect=lambda *lines: writes.append([e["ev"] for e in lines]) or real(*lines)):
            self.cmd("questions")
        self.assertEqual([w for w in writes if set(w) != {"session"}], [["said", "passed", "card_end", "taken"]])  # what the look wrote is its own

    def test_who_hears_it_is_57s_table(self):
        self.open(WORKER)
        self.open(OWN)
        self.plan()
        for by, where, words in ((WORKER, "t11", "Own?"), (DESK, "paint", "Desk?"), (WORKER, "t13", "In main?")):
            self.ask(by, where, words)
        for words in ("Plan 7", "Own?", "Desk?", "In main?"):
            self.press(words, "Approved" if words == "Plan 7" else f"to {words}")
        self.look()
        self.assertEqual(self.sent, [("own", own("Jordy answered:\nQ: Own?\nA: to Own?\nCarry on."))])
        for words in ("Approved", "to Desk?", "to In main?"):
            self.assertIn(f"→ {words}", self.desk_hears())
        self.assertEqual(self.tabs, [])

    def test_any_command_that_reads_cards_takes_it_in_and_waits_for_no_session(self):
        self.open(WORKER)
        for n, args in enumerate((["questions"], ["answers", "--ids"], ["cards"], ["topics"])):
            with self.subTest(args):
                key = self.ask(WORKER, "paint", f"Red {n}?")
                self.press(f"Red {n}?", f"dark {n}")
                self.cmd(*args, by=DESK)
                self.assertIn(f"dark {n}", self.answers())
                self.assertEqual(self.sent, [])  # typing can take minutes: that goes beside it
                self.assertEqual(len(self.began), 1)
                self.tell()
                self.assertEqual(self.sent.pop()[1].count(f"A: dark {n}"), 1)
                self.assertIn("already answered", self.cmd("answer", key, "no", ok=False))

    def test_the_session_whose_command_took_it_in_hears_it_too(self):
        """An answer that session saves itself isn't told it. This one is Jordy's, whoever's command it came in with."""
        self.open(WORKER, "working")
        self.ask(WORKER)
        self.press("Red?", "dark red")
        self.cmd("questions", by=WORKER)
        self.tell()
        self.assertEqual([to for to, _ in self.sent], ["worker"])

    def test_nothing_waits_and_nothing_is_started(self):
        self.ask(WORKER)
        self.sync()
        with unittest.mock.patch.object(hub.Copy, "state", side_effect=AssertionError("worked out for nothing")):
            self.look()
        self.assertEqual((self.began, self.lines("taken")), ([], []))

    def test_words_that_steer_a_terminal_are_cleaned(self):
        self.open(WORKER)
        self.ask(WORKER)
        self.press("Red?", "dark\x1b[2J\u202e red\r\nrm")
        self.look()
        self.assertEqual(self.sent[0][1], own("Jordy answered:\nQ: Red?\nA: dark[2J red rm\nCarry on."))

    def test_a_full_number_is_cut_out_as_everywhere(self):
        self.ask(WORKER)
        number = "80417" + "26395"
        with unittest.mock.patch.object(record.unsaved, "cut", lambda e: e):  # A Hermes that didn't look
            self.press("Red?", f"account {number}")
        self.look()
        self.assertNotIn(number, json.dumps(self.lines("said")))
        self.assertNotIn(number, "".join(w for _, w in self.sent))

    def test_a_put_off_card_can_be_answered(self):
        key = self.ask(WORKER)
        self.cmd("later", key, "week")
        name = self.press("Red?", "dark red")
        self.look()
        self.assertEqual((self.became(name), self.answers()), (("taken", None), ["dark red"]))


class Snooze(Presses):
    """Snooze on a card, pressed on the phone, is the Mac's own snooze."""

    def until(self):
        card, = [c for c in self.ts.all_cards().values() if not c["end"]]
        return card["until"]

    def test_the_mac_puts_the_card_off_from_when_it_was_pressed_and_tells_nobody(self):
        self.open(WORKER)
        self.ask(WORKER)
        name = self.press("Red?", "hour", "snooze")
        pressed = time.time()
        time.sleep(1.1)  # the Mac was shut: the hour counts from the press
        self.look()
        self.assertEqual((self.became(name), self.answers(), self.sent, list(self.page())), (("taken", None), [], [], ["Red?"]))
        self.assertAlmostEqual(self.until(), pressed + 3600, delta=1)
        self.look()
        self.assertEqual(len(self.lines("taken")), 1)

    def test_a_newer_snooze_from_the_mac_stands_and_two_from_the_phone_keep_their_order(self):
        self.ask(WORKER)
        name = self.press("Red?", "hour", "snooze")  # not fetched yet
        card, = self.ts.all_cards().values()
        time.sleep(0.02)
        self.ts.record_cards.snooze(self.ts.book(), card["id"], time.time() + 30 * 86400)
        self.look()
        self.assertEqual(self.became(name), ("taken", None))
        self.assertAlmostEqual(self.until(), time.time() + 30 * 86400, delta=60)
        first = self.press("Red?", "month", "snooze")
        time.sleep(0.02)
        second = self.press("Red?", "week", "snooze")
        self.look()
        self.assertEqual((self.became(first), self.became(second)), (("taken", None), ("taken", None)))
        self.assertAlmostEqual(self.until(), time.time() + 7 * 86400, delta=60)

    def test_every_time_is_the_macs_own_and_the_line_and_taken_go_in_with_one_write(self):
        self.ask(WORKER)
        for when in ("day", "week", "month"):
            with self.subTest(when):
                self.press("Red?", when, "snooze")
                writes, real = [], self.ts.book().record.add
                with unittest.mock.patch.object(self.ts.book().record, "add", side_effect=lambda *lines: writes.append([e["ev"] for e in lines]) or real(*lines)):
                    self.cmd("presses")
                self.assertEqual([w for w in writes if set(w) != {"session"}], [["snooze", "taken"]])
                self.assertAlmostEqual(self.until(), self.ts.record_cards.snooze_end(when), delta=60)

    def test_bring_it_back_ends_a_put_off_once_and_a_newer_one_from_the_mac_stands(self):
        self.ask(WORKER)
        self.press("Red?", "week", "snooze")
        time.sleep(0.02)
        name = self.press("Red?", "", "back")
        self.look()
        self.assertEqual((self.became(name), self.until(), self.answers(), self.sent), (("taken", None), 0, [], []))
        self.look()
        self.assertEqual(len([e for e in self.lines("taken") if e["press"] == name]), 1)
        self.press("Red?", "week", "snooze")
        self.look()
        name = self.press("Red?", "", "back")  # fetched, and not taken yet
        card, = self.ts.all_cards().values()
        time.sleep(0.02)
        self.ts.record_cards.snooze(self.ts.book(), card["id"], time.time() + 30 * 86400)
        self.look()
        self.assertEqual(self.became(name), ("taken", None))
        self.assertAlmostEqual(self.until(), time.time() + 30 * 86400, delta=60)

    def test_a_word_that_is_no_time_and_a_card_that_closed_are_not_used(self):
        key = self.ask(WORKER)
        name = self.press("Red?", "blue", "snooze")
        self.look()
        self.assertEqual((self.became(name), self.answers(), self.until()), (("unused", "empty"), [], 0))
        self.sync()
        card = self.page()["Red?"]["id"]
        self.cmd("answer", key, "red", by=DESK)
        name = self.press("Red?", "hour", "snooze", ident=card)
        self.look()
        self.assertEqual(self.became(name), ("unused", "answered"))


class Discuss(Presses):
    def test_it_goes_to_the_main_session_and_the_reply_comes_back(self):
        key = self.ask(WORKER)
        name = self.press("Red?", "Why red?", "discuss")
        self.look()
        (to, words), = self.sent
        self.assertEqual(to, "desk")
        for part in (own("Jordy says: Why red?"), "<question-data>\nRed?\n</question-data>", f'task-session reply {key} "', "never answer yes, for them"):
            self.assertIn(part, words)
        self.assertEqual((self.became(name), self.answers(), list(self.page())), (("taken", None), [], ["Red?"]))
        self.look()
        self.assertEqual(len(self.sent), 1)
        self.cmd("reply", key, "It dries fastest", by=WORKER)
        self.sync()
        reply, = [e for e in self.p.copy() if e.get("kind") == "reply"]
        self.assertEqual((reply["text"], reply["card"]), ("It dries fastest", self.page()["Red?"]["id"]))

    def test_the_words_are_the_same_as_from_overview(self):
        self.open(OWN)
        for where in ("paint", "t11"):
            for text in ("Why?", ""):
                with self.subTest(where, text=text):
                    self.sent.clear()
                    key = self.ask(WORKER, where, f"{where} {text}")
                    self.press(f"{where} {text}".strip(), text, "discuss")
                    self.look()
                    self.cmd("talk", key, text)
                    self.assertEqual(self.sent[0], self.sent[1])
                    one, two = self.ts.book().log()[-2:]
                    self.assertEqual(*({k: m.get(k) for k in ("kind", "text", "key", "todo", "project", "about", "look", "topic", "private")} for m in (one, two)))

    def test_a_private_sessions_reply_stays_here(self):
        key = self.ask(WORKER)
        self.press("Red?", "Why?", "discuss")
        self.look()
        self.cmd("reply", key, f"{SECRET} says the diary")  # nobody knows who: private
        self.sync()
        self.assertNotIn(SECRET, "".join(everything_in(self.p.there).values()))

    def test_two_are_both_told_in_order_and_then_the_answer_counts(self):
        self.open(WORKER)
        self.ask(WORKER)
        names = [self.press("Red?", text, "discuss", sync=False) for text in ("Why?", "And blue?")] + [self.press("Red?", "dark red")]
        self.look()
        told = [w for to, w in self.sent if to == "desk"]
        self.assertEqual([next(t for t in ("Why?", "And blue?") if f"says: {t}" in w) for w in told], ["Why?", "And blue?"])
        for w in told:  # it was answered before they were told, so nobody is asked to keep it open
            self.assertIn("closed since", w)
            self.assertNotIn("task-session reply", w)
        self.assertEqual([self.became(n) for n in names], [("taken", None)] * 3)
        self.assertEqual(self.answers(), ["dark red"])

    def test_it_waits_while_nobody_can_be_told_and_the_card_stays_in_sight(self):
        self.ask(WORKER)
        self.press("Red?", "Why?", "discuss")
        self.trouble = "typed line"
        self.assertIn("not told yet", self.look(ok=False))
        self.assertEqual(self.sent, [])
        q, = json.loads(self.cmd("questions"))
        self.assertEqual(q["thread"], [])  # in the thread it would hide the card for a day, as if someone were on it
        self.trouble = None
        self.look()
        self.assertEqual([to for to, _ in self.sent], ["desk"])
        q, = json.loads(self.cmd("questions"))
        self.assertEqual([m["text"] for m in q["thread"]], ["Why?"])

    def test_who_gets_it_cant_be_told_so_its_words_stay_here(self):
        self.ask(WORKER)
        self.press("Red?", "Why?", "discuss")
        with unittest.mock.patch.object(self.ts, "discussing", side_effect=[self.ts.Stop("no task list"), (None, None, None, {"key": "red"})]):
            self.cmd("presses")
        self.assertNotIn("Why?", json.dumps(self.ts.book().record.refresh().events))

    def test_its_card_closed_that_very_moment(self):
        self.ask(WORKER)
        name, cards = self.press("Red?", "Why?", "discuss"), self.ts.all_cards()
        self.ts.record_cards.close(self.ts.book(), next(iter(cards)), "settled")
        with stand_in(self.ts, "cmd_cards", "all_cards", lambda *a: cards):
            self.cmd("presses")
        self.assertEqual(self.ts.book().log(), [])
        self.look()
        self.assertEqual(self.became(name), ("unused", "closed"))

    def test_one_from_the_older_files_is_never_typed_again(self):
        line = self.ts.said_line("discuss", "Old words", key="red")
        self.ts.book().put({**line, "moved": True}, {**self.ts.passed_line(line["id"], "held"), "moved": True})
        self.look()
        self.assertEqual(self.sent, [])

    def test_one_that_cant_be_told_holds_up_no_other(self):
        self.ask(WORKER, "paint", "First?")
        self.ask(WORKER, "paint", "Second?")
        self.press("First?", "One", "discuss")
        self.press("Second?", "Two", "discuss")
        real, calls = self.ts.hand_words, []

        def breaks(*a):
            calls.append(a)
            if len(calls) == 1:
                raise ValueError("what a terminal gave back can't be read")
            return real(*a)

        with unittest.mock.patch.object(self.ts, "hand_words", breaks):
            self.assertIn("not told yet: ValueError", self.look(ok=False))
        self.assertEqual([("One" in w, "Two" in w) for _, w in self.sent], [(False, True)])
        self.look()
        self.assertEqual(sum(own("Jordy says: One") in w for _, w in self.sent), 1)

    def test_two_at_once_tell_it_once(self):
        self.ask(WORKER)
        self.press("Red?", "Why?", "discuss")
        self.cmd("presses")
        real = self.ts.type_into

        def meanwhile(*a):
            with unittest.mock.patch.object(self.ts, "type_into", real):
                env = {"TASK_SESSION_STATE": self.ts.STATE, "GI_CONFIG": os.environ["GI_CONFIG"]}
                code = "import fcntl,sys\nf=open(sys.argv[1],'a')\ntry: fcntl.lockf(f,fcntl.LOCK_EX|fcntl.LOCK_NB,1,int(sys.argv[2]))\nexcept OSError: print('at it')"
                mid = next(m["id"] for m in self.ts.said_log())
                r = subprocess.run(["python3", "-c", code, f"{self.ts.STATE}/doing", str(self.ts.byte_of(f"tell {mid}"))], capture_output=True, text=True, env={**os.environ, **env})
                self.assertEqual(r.stdout.strip(), "at it")
            return real(*a)

        with unittest.mock.patch.object(self.ts, "type_into", meanwhile):
            self.tell()
        self.assertEqual(len(self.sent), 1)


class NotUsed(Presses):
    """The first answer counts, and the page hears why another didn't."""

    def nothing_counted(self, name, why):
        self.look()
        self.assertEqual((self.became(name), self.answers(), self.sent), (("unused", why), [], []))

    def test_answered_first_at_the_mac(self):
        self.open(WORKER)
        key = self.ask(WORKER)
        self.sync()
        card = self.page()["Red?"]["id"]
        self.cmd("answer", key, "blue")
        name = self.press(None, "red", ident=card)
        self.look()
        self.assertEqual((self.became(name), self.answers(), len(self.sent)), (("unused", "answered"), ["blue"], 1))
        late = self.press(None, "Why?", "discuss", ident=card)
        self.look()
        self.assertEqual((self.became(late), len(self.sent)), (("unused", "answered"), 1))

    def test_answered_first_on_the_phone(self):
        self.open(WORKER)
        key = self.ask(WORKER)
        name = self.press("Red?", "red")
        self.assertIn("already answered", self.cmd("answer", key, "blue", ok=False))  # it is on this Mac already, so it was first
        self.tell()
        self.assertEqual((self.became(name), self.answers(), len(self.sent)), (("taken", None), ["red"], 1))

    def test_two_answers_from_the_phone(self):
        self.open(WORKER)
        self.ask(WORKER)
        first, second = self.press("Red?", "red", sync=False), self.press("Red?", "blue")
        self.look()
        self.assertEqual((self.became(first), self.became(second), self.answers(), len(self.sent)), (("taken", None), ("unused", "answered"), ["red"], 1))

    def test_settled_or_made_again_with_a_changed_plan(self):
        for ask, words, close, why in ((lambda: self.ask(WORKER), "Red?", ["settle", "moot"], "closed"), (self.plan, "Plan 7", ["answer", "Approved"], "changed")):
            with self.subTest(why):
                self.put(f"{self.vault}/areas/home/paint/07-x.md", "The plan\n" + PARTS)
                key = ask()
                name = self.press(words, "Approved")
                self.put(f"{self.vault}/areas/home/paint/07-x.md", "Sell the house\n")
                with unittest.mock.patch.object(self.ts, "take_presses", lambda: []):  # it closed before this press got here
                    self.cmd(close[0], key, close[1], ok=False)
                self.nothing_counted(name, why)

    def test_a_yes_to_a_plan_whose_note_changed_and_then_to_the_new_one(self):
        self.plan()
        name = self.press("Plan 7", "Approved")
        self.put(f"{self.vault}/areas/home/paint/07-x.md", "Sell the house\n")
        self.nothing_counted(name, "changed")
        self.sync()
        self.assertEqual(self.page()["Plan 7"]["plan"], "Sell the house")
        name = self.press("Plan 7", "Approved")
        self.look()
        self.assertEqual((self.became(name), self.answers()), (("taken", None), ["Approved"]))

    def test_a_change_to_a_plan_whose_note_changed_still_counts(self):
        self.plan()
        name = self.press("Plan 7", "Change: smaller")
        self.put(f"{self.vault}/areas/home/paint/07-x.md", "Sell the house\n")
        self.look()
        self.assertEqual((self.became(name), self.answers()), (("taken", None), ["Change: smaller"]))

    def test_what_was_pressed_on_a_plans_card_before_it_was_made_again_counts_if_it_is_no_yes(self):
        self.plan()
        names = [self.press("Plan 7", words) for words in ("Approved", "Change: smaller")]
        note = f"{self.vault}/areas/home/paint/07-x.md"
        for words in ("Sell the house\n", "Sell the boat\n"):
            self.put(note, words)
            os.utime(note, (time.time() - 600,) * 2)
            self.ts.plans_again()
        self.look()
        self.assertEqual(([self.became(n) for n in names], self.answers()), ([("unused", "changed"), ("taken", None)], ["Change: smaller"]))

    def test_a_plan_whose_note_is_gone_stays_open(self):
        self.plan()
        name = self.press("Plan 7", "Approved")
        os.remove(f"{self.vault}/areas/home/paint/07-x.md")
        self.nothing_counted(name, "note")
        self.assertEqual(list(self.page()), ["Plan 7"])

    def test_no_words(self):
        self.ask(WORKER)
        self.nothing_counted(self.press("Red?", " \n"), "empty")
        self.assertEqual(list(self.page()), ["Red?"])

    def test_a_private_card_is_answered_on_the_mac(self):
        self.cmd("ask", "paint", f"{SECRET}?")  # nobody knows who asks
        self.nothing_counted(self.press(None, "Approved"), "private")
        self.sync()
        self.nothing_counted(self.press(None, "Why?", "discuss"), "private")
        self.assertNotIn(SECRET, "".join([*everything_in(self.p.there).values(), *self.p.sent]))

    def test_a_card_nobody_knows(self):
        self.ask(WORKER)
        self.nothing_counted(self.press(None, "yes", ident="0123456789abcdef"), "old")
        key = next(iter(self.ts.all_cards().values()))
        for ident in (key["id"], key["key"]):  # its real names mean nothing on this road
            self.nothing_counted(self.press(None, "yes", ident=ident), "old")

    def test_pressed_before_the_last_on(self):
        self.ask(WORKER)
        for away in (False, True):  # the second time Hermes couldn't be told of the `off`
            with self.subTest(away=away):
                name = self.press("Red?", "red", sync=False)
                self.p.switch(False)
                if not away:
                    self.sync()
                self.p.switch(True)
                self.sync()
                self.nothing_counted(name, "old")
                self.assertEqual(list(self.page()), ["Red?"])

    def test_pressed_before_an_off_and_taken_while_off(self):
        self.ask(WORKER)
        name = self.press("Red?", "red")
        self.p.switch(False)
        self.look()
        self.sync()
        self.assertEqual((self.answers(), self.page()), ([], {}))
        self.p.switch(True)
        self.assertEqual(self.became(name), ("unused", "old"))

    def test_a_press_in_the_macs_own_half_or_that_doesnt_fit_is_none(self):
        self.ask(WORKER)
        self.sync()
        card = self.page()["Red?"]["id"]
        self.p.book.record.write({"ev": "press", "id": "own", "at": 1.0, "card": card, "do": "answer", "text": "yes"})
        for bad in ({"do": "settle"}, {"do": "answer", "text": None}, {"do": "answer", "at": "now"}, {"do": "answer", "id": 7}, {"do": "answer", "card": None}):
            self.p.hermes.write({"ev": "press", "id": "bad", "at": 1.0, "card": card, "text": "yes", **bad})
        self.sync()
        self.look()
        self.assertEqual((self.answers(), self.lines("taken")), ([], []))

    def test_nothing_is_taken_while_an_older_version_has_the_answers(self):
        self.ask(WORKER)
        name = self.press("Red?", "red")
        for flag in ("held", "cards"):
            with self.subTest(flag):
                with unittest.mock.patch.object(self.ts, "take_presses", lambda: []):
                    self.cmd("back", flag)
                self.look()
                self.assertEqual((self.answers(), self.lines("taken")), ([], []))
                os.remove(f"{self.ts.STATE}/{flag}.back")
                self.ts.BOOKS.clear()
        self.cmd("questions")  # takes the card in again, as after going forward
        self.look()
        self.assertEqual(len(self.lines("taken")), 1)

    def test_hermes_away_holds_up_no_answer(self):
        self.ask(WORKER, "t11")
        name = self.press("Red?", "red")
        with unittest.mock.patch.object(self.ts, "hermes", side_effect=self.ts.Stop("ssh failed")):
            self.look(ok=False)
        self.assertEqual((self.became(name), self.answers()), (("taken", None), ["red"]))
        self.cmd("continue", "t11")
        self.assertIn("A: red", self.tabs[-1])

    def test_one_that_breaks_stops_no_other_and_no_command(self):
        for n in range(3):
            self.ask(WORKER, "paint", f"Red {n}?")
        names = [self.press(f"Red {n}?", f"dark {n}") for n in range(3)]
        real = self.ts.save_answer

        def breaks(card, text, *a, **k):
            if card["text"] == "Red 1?":
                raise ValueError(f"{SECRET} {text}")
            return real(card, text, *a, **k)

        with stand_in(self.ts, "cmd_cards", "save_answer", breaks):
            out = self.cmd("questions", ok=False)
        self.assertIn("Red 1?", out)
        self.assertIn("ValueError", out)
        self.assertNotIn(SECRET, out)
        self.assertEqual(self.answers(), ["dark 0", "dark 2"])
        self.look()
        self.assertEqual([self.became(n) for n in names], [("taken", None)] * 3)


class CutOff(Presses):
    """The Mac goes off at every write, and in the middle of one. Each answer counts once, each Discuss is told at least once."""

    def steps(self, do, place, torn):
        """Look, and go off at the `place`-th write: before it, or with only its first `torn` lines on the disk. Was there one?"""
        left = [place]
        said, rec = self.ts.record_said.Said, self.ts.record_said.Record
        hide, add = said.hide, rec.add

        def cut(real, path):
            def step(book, *a, **k):
                left[0] -= 1
                if left[0]:
                    return real(book, *a, **k)
                before = os.path.getsize(path(book)) if os.path.exists(path(book)) else 0
                if torn and a[0]:  # A `hide` of nothing writes nothing
                    real(book, *a, **k)
                    with open(path(book), "rb") as f:
                        lines = f.read()[before:].splitlines(keepends=True)
                    os.truncate(path(book), before + sum(map(len, lines[:torn])))
                raise Cut
            return step

        with unittest.mock.patch.object(said, "hide", cut(hide, lambda b: b.path)), unittest.mock.patch.object(rec, "add", cut(add, lambda b: b.path)):
            try:
                do()
                return False
            except Cut:
                return True
            finally:
                self.ts.HELD.clear()
                self.ts.BOOKS.clear()

    def everywhere(self, prepare, check):
        """Each scene from the start, cut off at each write in turn, until none is left."""
        cuts = 0
        for torn in range(5):
            for place in range(1, 30):
                self.began.clear()
                self.sent.clear()
                shutil.rmtree(f"{self.top}/state/gi")
                shutil.rmtree(self.p.there, ignore_errors=True)
                self.ts.BOOKS.clear()
                self.p.open()
                self.switch(True)
                names = prepare()
                was_cut = self.steps(self.look, place, torn)
                with self.subTest(torn=torn, place=place):
                    self.look()
                    self.look()
                    self.p.open()
                    check(names)
                    lines = [self.ts.record_said.name(e) for e in self.ts.book().record.refresh().events if e["ev"] in ("said", "card", "card_end", "taken")]
                    self.assertEqual(len(lines), len(set(lines)))  # what was there already isn't written again
                if not was_cut:
                    break
                cuts += 1
            else:
                self.fail("never done")
        self.assertGreater(cuts, 4)

    def test_an_answer_to_a_task_counts_once_and_is_not_lost(self):
        self.open(OWN)

        def prepare():
            self.ask(WORKER, "t11")
            return self.press("Red?", "dark red")

        def check(name):
            self.assertEqual((self.answers(), self.became(name)), (["dark red"], ("taken", None)))
            self.assertEqual(len([m for m in self.ts.book().log() if m["kind"] == "answer"]), 1)
            self.cmd("continue", "t11")
            self.assertGreaterEqual("".join(w for _, w in self.sent).count("A: dark red"), 1)

        self.everywhere(prepare, check)

    def test_an_answer_on_a_project_is_told_or_waits_for_the_desk(self):
        self.open(WORKER)

        def check(name):
            self.assertEqual((self.answers(), self.became(name)), (["dark red"], ("taken", None)))
            self.assertTrue(any("A: dark red" in w for _, w in self.sent) or "→ dark red" in self.desk_hears())

        self.everywhere(lambda: self.ask(WORKER) and self.press("Red?", "dark red"), check)

    def test_an_answer_heard_by_a_private_session(self):
        self.open(WORKER)
        self.put(f"{self.top}/state/sessions.json", json.dumps({WORKER: {"guard": True, "started": "2026-01-01T00:00:00+0000"}}))
        sessions = lambda **more: self.put(f"{self.top}/state/sessions.json", json.dumps({WORKER: {"guard": True, "started": "2026-01-01T00:00:00+0000", **more}}))

        def prepare():
            sessions()
            self.ask(WORKER)
            name = self.press("Red?", "dark red")
            sessions(private=True, private_since="2026-01-02T00:00:00+0000")
            return name

        def check(name):
            self.assertEqual((self.answers(), self.became(name)), (["dark red"], ("taken", None)))

        self.everywhere(prepare, check)

    def test_a_plan_whose_note_changed(self):
        def prepare():
            self.put(f"{self.vault}/areas/home/paint/07-x.md", "The plan\n" + PARTS)
            self.plan()
            name = self.press("Plan 7", "Approved")
            self.put(f"{self.vault}/areas/home/paint/07-x.md", "Sell the house\n")
            return name

        def check(name):
            self.assertEqual((self.answers(), self.became(name)), ([], ("unused", "changed")))
            self.assertEqual(self.page()["Plan 7"]["plan"], "Sell the house")
            self.assertEqual(len(self.lines("card")), 2)

        self.everywhere(prepare, check)

    def test_a_discuss_is_told_at_least_once_and_saved_once(self):
        def check(name):
            self.assertEqual(self.became(name), ("taken", None))
            self.assertIn(sum(own("Jordy says: Why?") in w for _, w in self.sent), (1, 2))
            self.assertEqual([m["text"] for m in self.ts.book().log()], ["Why?"])

        self.everywhere(lambda: self.ask(WORKER) and self.press("Red?", "Why?", "discuss"), check)

    def test_a_discuss_cut_off_while_it_is_typed_is_told_again(self):
        for when, times in (("before", 1), ("after", 2)):
            with self.subTest(when):
                self.sent.clear()
                self.ask(WORKER, "paint", f"Red {when}?")
                name = self.press(f"Red {when}?", "Why?", "discuss")
                self.trouble = when
                with self.assertRaises(Cut):
                    self.look()
                self.trouble = None
                self.ts.HELD.clear()
                self.ts.BOOKS.clear()
                self.began.clear()
                self.assertEqual(self.became(name), ("taken", None))
                self.look()
                self.look()
                self.assertEqual([to for to, _ in self.sent], ["desk"] * times)
                self.assertEqual(self.sent[0], self.sent[-1])

    def test_an_answer_whose_teller_never_ran_waits_by_57s_rule(self):
        self.open(WORKER)
        self.ask(WORKER)
        self.press("Red?", "dark red")
        self.cmd("questions")
        self.began.clear()
        self.look()
        self.assertEqual(self.sent, [])
        self.assertIn("→ dark red", self.desk_hears())

    def test_a_reply_that_got_lost_repeats_nothing(self):
        self.open(WORKER)
        self.ask(WORKER)
        name = self.press("Red?", "dark red")
        self.look()
        self.p.lose = lambda: "coming"
        with contextlib.suppress(hub.Unsure):
            self.sync()
        self.p.lose = lambda: None
        self.look()
        self.assertEqual((self.became(name), len(self.sent), self.answers()), (("taken", None), 1, ["dark red"]))

    def test_the_mac_put_back_from_a_backup_takes_it_once_more_as_its_card_is_open_again(self):
        self.ask(WORKER)
        name = self.press("Red?", "dark red")
        shutil.copytree(self.p.mac, f"{self.top}/backup")
        self.look()
        shutil.rmtree(self.p.mac)
        shutil.copytree(f"{self.top}/backup", self.p.mac)
        self.ts.BOOKS.clear()
        self.p.open()
        self.look()
        self.assertEqual((self.became(name), self.answers()), (("taken", None), ["dark red"]))

    def test_hermes_put_back_from_a_backup_changes_nothing_here(self):
        self.ask(WORKER)
        self.sync()
        shutil.copytree(self.p.there, f"{self.top}/backup")
        name = self.press("Red?", "dark red")
        self.look()
        self.sync()
        shutil.rmtree(self.p.there)
        shutil.copytree(f"{self.top}/backup", self.p.there)
        self.p.open()
        self.ask(WORKER, "paint", "Blue?")
        new = self.press("Blue?", "light blue")
        self.look()
        self.assertEqual((self.answers(), self.became(new)[0]), (["dark red", "light blue"], "taken"))


class ByHand(test_private_sessions.Sessions):
    """49b's findings 1 to 4 on this road: cards written into a note by hand, by sessions of which one read private notes. No word of one leaves the Mac."""

    def setUp(self):
        super().setUp()
        for sid in ("clean", "dirty"):
            self.start(sid)
        self.turn("dirty")
        self.change("dirty", "private_since", 500)

    def edit(self, sid, old, new):
        """An edit of the inbox, and the line of it in that session's transcript."""
        body = self.read(self.inbox)
        self.assertIn(old, body)
        self.put(self.inbox, body.replace(old, new, 1))
        path = f"{self.home}/.claude/projects/-x/{test_private_sessions.IDS[sid]}.jsonl"
        line = {"cwd": self.vault, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - 100)), "type": "assistant",
                "message": {"content": [{"type": "tool_use", "name": "Edit", "input": {"file_path": self.inbox, "old_string": old, "new_string": new}}]}}
        self.put(path, self.read(path) + json.dumps(line) + "\n")

    def item(self, sid, slug, text):
        self.edit(sid, "## FROM JORDY", f"### [{slug}]\n{text}\n\n**Answer:**\n\n## FROM JORDY")

    def sent(self):
        """What Hermes gets of the cards once the phone is on: their words, or None."""
        os.utime(self.inbox, (time.time() - 600,) * 2)
        self.run_it("task-session", "questions")
        p = Pair(self.home)
        p.mac = f"{self.home}/.local/state/gi"
        p.open()
        p.switch(True)
        p.link.sync()
        self.assertNotIn(SECRET, "".join([*everything_in(p.there).values(), *p.sent]))
        self.assertNotIn(SECRET, self.read(f"{p.mac}/record.jsonl"))
        return [e.get("text") for e in p.copy() if e["ev"] == "card"]

    def test_an_ordinary_one_goes_and_one_nobody_wrote_doesnt(self):
        self.item("clean", "colour", "Which colour?")
        self.put(self.inbox, self.read(self.inbox).replace("## FROM JORDY", f"### [who]\n{SECRET} by nobody known\n\n**Answer:**\n\n## FROM JORDY"))
        self.assertEqual(self.sent(), ["Which colour?", None])

    def test_words_a_private_session_adds_to_another_ones_card(self):
        first = "Which colour should the hall be, now that the paint shop has both of them in stock?"
        self.item("clean", "long", first)
        self.edit("dirty", first, f"{first} {SECRET} says the diary")
        self.item("clean", "choices", "Which colour?\n1. red\n2. blue\nKind: choose")
        self.edit("dirty", "2. blue", f"2. {SECRET}")
        self.item("clean", "plan", "Plan 9 is ready\n- Paint first\nPlan: [[07-paint]]\nKind: plan")
        self.edit("dirty", "- Paint first", f"- {SECRET} first")
        self.assertEqual(self.sent(), [None] * 3)

    def test_two_items_under_one_heading(self):
        self.item("dirty", "colour", f"{SECRET} from the diary")
        self.item("clean", "colour", "Which colour?")
        self.assertIn(None, self.sent())

    def test_a_topics_name_stays_here(self):
        self.item("clean", "colour", f"Which colour?\nTopic: {SECRET}")
        os.utime(self.inbox, (time.time() - 600,) * 2)
        self.run_it("task-session", "questions")
        p = Pair(self.home)
        p.mac = f"{self.home}/.local/state/gi"
        p.open()
        p.switch(True)
        p.link.sync()
        self.assertNotIn(SECRET, "".join([*everything_in(p.there).values(), *p.sent]))

    def test_what_a_session_read_after_it_asked_doesnt_count(self):
        self.plan("dirty", f"{SECRET} later", "1-paint")
        self.change("dirty", "private_since", -5)
        self.plan("dirty", "Before it", "2-paint")
        self.assertEqual(self.sent(), [None, "Before it"])


class Beside(test_private_sessions.Sessions):
    """The programs as they are run: a command that took an answer in starts the telling and doesn't wait for it."""

    def test_the_answer_is_told_by_a_command_of_its_own(self):
        self.put(f"{self.home}/.local/bin/hc", """#!/bin/sh
case "$1" in
  ls) echo '{"terminals": [{"address": "t1", "state": "live", "foreground": {"pid": PID}, "status": {"state": "idle"}, "labels": {}, "argv": []}]}' ;;
  get) echo '{"address": "t1", "foreground": {"pid": PID}, "status": {"state": "idle"}, "labels": {}, "argv": []}' ;;
  send) for i in $(seq 300); do [ -e "$HOME/go" ] && break; sleep .1; done; echo "$3" >> "$HOME/sent" ;;
esac
""".replace("PID", str(os.getpid())), 0o755)
        self.start("clean")
        sid = test_private_sessions.IDS["clean"]
        self.put(f"{self.home}/.claude/sessions/{sid}.json", json.dumps({"pid": os.getpid(), "sessionId": sid}))
        self.ask("paint", "Red?", "clean")
        p = Pair(self.home)
        p.mac = f"{self.home}/.local/state/gi"
        p.open()
        p.switch(True)
        p.link.sync()
        card = next(e["id"] for e in p.copy() if e["ev"] == "card")
        p.hermes.write({"ev": "press", "id": "x1", "at": time.time(), "card": card, "do": "answer", "text": "dark red"})
        p.link.sync()
        p.book.record.write(road.line(False))  # else the command starts a sync, which has no settings here
        p.book.record.write({"ev": "phone", "on": True, "secret": next(e["secret"] for e in p.book.record.events if e.get("secret"))})
        # the send waits for `go`: had the command waited for the send, it would be in `sent` by now. No limit in seconds, which a busy Mac broke
        self.assertEqual(self.run_it("task-session", "questions", sid="clean").strip(), "[]")
        self.assertFalse(os.path.exists(f"{self.home}/sent"))
        self.put(f"{self.home}/go", "")
        end = time.monotonic() + 15
        while time.monotonic() < end and '"how": "sent"' not in self.read(p.book.record.path):  # the last thing it does
            time.sleep(.1)
        time.sleep(.3)
        self.assertEqual(self.read(f"{self.home}/sent").count("A: dark red"), 1)


class OldRoad(unittest.TestCase):
    def test_nothing_names_it(self):
        gone = re.compile(r"task-session phone|gi cards|\bphone\.json|card_ident|\bphone_(?:cards?|swap|given|kept|keep)\b|PHONE_WAITS|\bread_private\b|\bline_private\b|\basks_private\b|core/phone\.py|core import[^\n]*\bphone\b")
        found = []
        for top in ("adapters", "bin", "commands", "core", "docs", "hermes", "screens", "shapes", "skills", "tests", "tools", "README.md"):
            for at, _, names in os.walk(f"{ROOT}/{top}") if os.path.isdir(f"{ROOT}/{top}") else [(ROOT, None, [top])]:
                for name in names:
                    path = f"{at}/{name}"
                    if name.endswith((".pyc", ".d.ts")) or os.path.islink(path) or os.path.realpath(path) == os.path.realpath(__file__):
                        continue
                    with open(path, encoding="utf-8", errors="replace") as f:
                        found += [f"{os.path.relpath(path, ROOT)}: {m[0]}" for m in gone.finditer(f.read())]
        self.assertEqual(found, [])
        self.assertFalse(os.path.exists(f"{ROOT}/core/phone.py"))


for _class in (ByHand, Beside):
    for _name in [n for n in dir(_class) if n.startswith("test_") and n not in vars(_class)]:
        setattr(_class, _name, None)

if __name__ == "__main__":
    unittest.main()
