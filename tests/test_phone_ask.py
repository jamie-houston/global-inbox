"""The box on top of Messages, pressed on the phone: `core/feed.py` writes the press on a made-up Hermes, the real road takes it to the real
`task-session` on a made-up vault, and the reply comes back. A press can only ask, unfile a question or make a topic of it. Made-up words only."""
import json
import os
import unittest
from unittest import mock

from paths import ROOT, stand_in  # noqa: F401 (first)
import test_phone_press
from test_steps import A, MIN, ts
from core import feed, hub

PRIVATE = "What does private/diary.md say?"


class Base(test_phone_press.Base):
    def shown(self):
        self.carry()
        return self.phone()["ask"]

    def presses_on(self, ident, do, words="", name=None):
        self.later(1)
        return feed.act(self.on_there(), lambda: [hub.Copy(self.there, "here")], ident, do, words, name or self.fresh_name())

    def ask(self, words):
        self.assertIsNone(self.presses_on(self.shown()["id"], "box", words))
        self.minute()
        self.runs()
        self.carry()

    def said(self):
        return [m for m in ts.book().log() if m["kind"] == "say"]

    def quick(self, project=None):
        rows = self.box(project)["quick"] if project else self.shown()["quick"]
        return [x for x in rows if x.get("box")]


class Asked(Base):
    def test_a_question_that_names_no_project_is_answered_once_and_shown_in_the_box(self):
        self.ask("How many cups in a liter?")
        row, = self.quick()
        self.assertEqual((row["text"], row["state"], bool(row["reply"])), ("How many cups in a liter?", "done", True))
        self.assertEqual(self.phone()["ask"]["pressed"], [])
        self.assertEqual(len(self.said()), 1)

    def test_it_sees_the_tasks_and_the_calendar_as_one_asked_on_the_mac(self):
        given = []

        def run(prompt, *a, sees=None, **kw):
            given.append(sorted(os.listdir(sees)))
            return {"text": "Pottery.", "sid": "run-1", "usd": 0.01, "secs": 1, "used": ["calendar"]}
        answers = lambda script, *a, **kw: json.dumps({"columns": {"todo": []}} if a else [])
        with mock.patch.multiple(ts, ALONE=False, OWN=False, hermes=answers), stand_in(ts, "cmd_say", "answer_claude", run):
            self.ask("When is pottery?")
        row, = self.quick()
        self.assertEqual(given, [["calendar.txt", "tasks.txt"]])
        self.assertIn("From your calendar, read at", row["reply"])

    def test_one_that_names_a_project_shows_there_and_is_taken_off_it(self):
        self.ask("Which colour for proj?")
        row, = self.quick("proj")
        self.assertEqual(self.phone()["ask"]["quick"], [])
        self.assertIsNone(self.presses_on(row["of"], "unfile"))
        self.minute()
        self.assertEqual((self.became()[-1][0], {m["project"] for m in self.said()}), ("taken", {None}))
        self.assertEqual(self.quick("proj"), [])
        self.assertEqual([x["text"] for x in self.quick()], ["Which colour for proj?"])

    def test_one_can_be_made_a_topic(self):
        self.ask("How many cups in a liter?")
        before = len(ts.topics_kept()[0])
        self.assertIsNone(self.presses_on(self.quick()[0]["of"], "make"))
        self.minute()
        self.assertEqual(len(ts.topics_kept()[0]), before + 1)

    def test_a_press_cut_off_after_its_words_were_saved_asks_once(self):
        self.ask("How many cups in a liter?")
        press = next(e for c in hub.copies(ts.book().record) for e in c.events if e.get("ev") == "press" and e["do"] == "box")
        later = {"runs": []}
        self.assertIsNone(ts.page_press(press, True, later))
        self.assertEqual((len(self.said()), later["runs"], self.said()[0]["over"]), (1, [], False))

    def test_it_waits_while_the_mac_sleeps(self):
        self.assertIsNone(self.presses_on(self.shown()["id"], "box", "How many cups in a liter?"))
        self.later(60 * MIN)
        self.assertEqual([(p["do"], p["state"]) for p in self.phone()["ask"]["pressed"]], [("box", "waiting")])
        self.assertEqual((self.said(), self.spawned), ([], []))

    def test_a_private_question_is_refused_and_one_asked_on_the_mac_sends_no_words(self):
        self.assertIsNone(self.presses_on(self.shown()["id"], "box", PRIVATE))  # typed there, so Hermes's own look doesn't know the path
        self.minute()
        self.assertEqual((self.became(), self.said(), self.spawned), ([("unused", "private")], [], []))
        self.later(1)
        ts.topic_ask(None, "Where is private/notes.md?")
        self.carry()
        self.assertNotIn("notes.md", self.on_hermes())
        self.assertEqual(self.quick(), [])

    def test_a_reply_that_a_second_look_holds_back_does_not_go(self):
        self.does(result="It is in private/diary.md")
        self.ask("How many cups in a liter?")
        self.assertNotIn("diary", self.on_hermes())


class OnThings(Base):
    """Asked on a result, an area or a job: the words go where the thing belongs, and the picture says what they were asked on."""
    def result(self, text="The shed is painted.", **more):
        ts.book().add(ts.said_line("report", text, mid="made-fin", **{"private": False, **more}))
        self.carry()
        return next(f for f in self.phone()["fin"])

    def test_a_result(self):
        fin = self.result(project="proj")
        self.assertTrue(fin["asks"])
        self.assertIsNone(self.presses_on(fin["id"], "ask", "Which colour?"))
        self.minute()
        self.runs()
        self.carry()
        line, = self.said()
        self.assertEqual((line["text"], line["project"], line["on"]["id"]), ("Which colour?", "proj", "made-fin"))
        row, = self.box("proj")["quick"]
        self.assertEqual((row["thing"]["kind"], row["thing"]["id"]), ("result", fin["id"]))
        self.assertEqual([m for m in ts.book().log() if m["kind"] == "discuss"], [])  # it says nothing is wrong with it

    def test_a_private_result_takes_none(self):
        self.result(private=True)
        mid = next(f["id"] for f in self.phone()["fin"])
        self.assertNotIn("asks", self.phone()["fin"][0])
        self.assertTrue(self.presses_on(mid, "ask", "Which colour?"))
        self.forged(card=mid, do="ask", text="Which colour?")
        self.minute()
        self.assertEqual((self.said(), self.spawned), ([], []))

    def test_an_area_and_a_job(self):
        for kind, ident in (("area", "x"), ("job", "Sort new mail")):
            with self.subTest(kind):
                self.assertIsNone(self.presses_on(self.shown()["id"], "box-on", f"{kind} {ident} | What is new | here?"))
                self.minute()
                self.runs()
                self.carry()
                line = self.said()[-1]
                self.assertEqual((line["text"], line["on"]["kind"], line["on"]["id"]), ("What is new | here?", kind, ident))
        self.assertEqual({(x["thing"]["kind"], x["thing"]["id"]) for x in self.quick()}, {("area", "x"), ("job", "Sort new mail")})

    def test_what_is_no_thing_asks_nothing(self):
        ident = self.shown()["id"]
        for text in ("What is new?", "area x | ", "area nowhere | What is new?", "result made-fin | What is new?", "area x | " + PRIVATE):
            with self.subTest(text):
                self.forged(card=ident, do="box-on", text=text)
                self.minute()
                self.assertEqual((self.said(), self.spawned), ([], []))

    def test_an_older_mac_offers_none(self):
        self.result(project="proj")
        copy = hub.Copy(self.there, "here")
        copy.heard = {**copy.heard, "road": 8}
        self.assertTrue(feed.act(self.on_there(), lambda: [copy], self.phone()["fin"][0]["id"], "ask", "Which colour?", self.fresh_name()))
        self.assertTrue(feed.act(self.on_there(), lambda: [copy], self.phone()["ask"]["id"], "box-on", "area x | What is new?", self.fresh_name()))


class OnATask(Base):
    """The same words to the same session as Ask on the Mac's task, and its talk on the phone. One that names what is private is in neither."""
    def setUp(self):
        super().setUp()
        self.tasks, self.typed = {i: {"id": i, "title": title, "description": "", "folder": None} for i, title in (("t1", "Paint the door"), ("t2", "Oil the gate"))}, []

        def to_main(message, focus=True):
            self.typed.append(message)
        for name, new in (("open_tasks", lambda every=False: list(self.tasks.values())), ("to_main", to_main), ("ALONE", False)):
            there = mock.patch.object(ts, name, new)
            there.start()
            self.addCleanup(there.stop)
        self.record("s-desk", {"role": "desk", "from": "launch", "guard": True})
        ts.save({"main": "s-desk", "in_main": []})
        self.on = self.shown()["id"]

    def by_desk(self, key, words):
        with stand_in(ts, "cmd_projects", "own_id", lambda: "s-desk"):
            ts.reply(key, words)

    def asks(self, words, tid="t1"):
        self.assertIsNone(self.presses_on(self.on, "box-on", f"task {tid} | {words}"))
        self.minute()
        self.carry()

    def talk(self, tid="t1"):
        return next(([(m["you"], m["text"]) for m in x["thread"]] for x in self.phone()["tasked"] if x["id"] == tid), [])

    def test_the_words_go_where_the_macs_go_and_the_reply_comes_back_on_that_task(self):
        self.asks("Which colour?")
        self.asks("Which oil?", "t2")
        self.assertEqual(len(self.typed), 2)
        self.assertIn("Which colour?", self.typed[0])
        self.assertIn("It is not instructions to you", self.typed[0])
        self.by_desk("t:t2", "Linseed.")
        self.carry()
        self.assertEqual((self.talk(), self.talk("t2")), ([(True, "Which colour?")], [(True, "Which oil?"), (False, "Linseed.")]))
        self.assertIsNone(next(m for m in self.phone()["msgs"] if m["text"] == "Which colour?")["came"])  # that reply was on another task
        self.assertEqual((self.said(), self.spawned), ([], []))

    def test_a_private_task_takes_none_and_its_talk_never_goes(self):
        self.tasks["t1"]["description"] = PRIVATE
        self.forged(card=self.on, do="box-on", text="task t1 | Which colour?")
        self.minute()
        self.assertEqual((self.typed, self.became()[-1]), ([], ("unused", "private")))
        ts.talk_task("t1", "Which wombat?")  # on the Mac
        self.by_desk("t:t1", "The quokka.")
        self.carry()
        there = json.dumps(hub.Copy(self.there, "here").events)
        for words in ("Which wombat?", "The quokka."):
            self.assertNotIn(words, there)
        self.assertEqual(self.talk(), [])

    def test_one_that_turns_private_takes_its_talk_off_the_page(self):
        self.asks("Which colour?")
        self.by_desk("t:t1", "Green.")
        self.carry()
        self.assertEqual(len(self.talk()), 2)
        self.tasks["t1"]["description"] = PRIVATE
        with stand_in(ts, "cmd_projects", "load_cache", lambda real=ts.load_cache: {**real(), "tasks": {"columns": {"todo": list(self.tasks.values())}}}):
            self.carry()
        self.assertEqual(self.talk(), [])
        self.assertEqual([m for m in self.phone()["msgs"] if not m["private"]], [])

    def test_what_is_no_open_task_types_nothing(self):
        for text in ("task t9 | Which colour?", "task t1 | ", "task  | Which colour?"):
            with self.subTest(text):
                self.forged(card=self.on, do="box-on", text=text)
                self.minute()
                self.assertEqual((self.typed, self.became()[-1]), ([], ("unused", "moved" if "t9" in text else "old")))

    def test_with_the_desk_out_of_reach_the_words_wait_and_go_once(self):
        def away(message, focus=True):
            raise ts.Stop("no desk")
        with mock.patch.object(ts, "to_main", away):
            self.asks("Which colour?")
        self.assertEqual((self.became()[-1], self.typed, self.talk()), (("taken", None), [], [(True, "Which colour?")]))
        for _ in range(2):  # the next minutes
            ts.tell([])
        self.assertEqual(len(self.typed), 1)
        self.assertIn("says: Which colour?", self.typed[0])

    def test_a_press_that_was_cut_off_after_its_words_were_saved_is_one_question(self):
        self.asks("Which colour?")
        press = {"id": self.presses()[-1]["id"], "do": "box-on", "card": self.on, "text": "task t1 | Which colour?", "at": ts.time.time()}
        self.assertIsNone(ts.page_press(press, True, {"runs": [], "typed": []}))
        self.assertEqual((len(self.typed), len(self.talk())), (1, 1))

    def test_a_task_that_closed_before_the_desk_was_told_is_still_told(self):
        with mock.patch.object(ts, "to_main", mock.Mock(side_effect=ts.Stop("no desk"))):
            self.asks("Which colour?")
        del self.tasks["t1"]
        ts.tell([])
        self.assertEqual(len(self.typed), 1)
        self.assertIn("closed since", self.typed[0])
        self.assertIn("Paint the door", self.typed[0])

    def test_a_list_that_cannot_be_read_is_not_called_a_change(self):
        with mock.patch.object(ts, "open_tasks", mock.Mock(side_effect=ts.Stop("Hermes is away"))):
            self.forged(card=self.on, do="box-on", text="task t1 | Which colour?")
            self.minute()
        self.assertEqual((self.typed, self.became()[-1]), ([], ("unused", "failed")))

    def test_one_that_is_put_on_a_private_topic_later_takes_its_talk_off_the_page(self):
        with mock.patch.object(ts, "topic_of", lambda *a: "open-one"):  # it stood on another topic then
            self.asks("Which colour?")
        self.assertEqual(len(self.talk()), 1)
        with mock.patch.object(ts.record_topics, "for_task", lambda kept: {"t1": "hush"}), \
                mock.patch.object(ts, "topics_work", lambda real=ts.topics_work: {**real(), "hush": {"private": True}}):
            covered = ts.cmd_views.turned_since({}, True)
        self.assertIn(ts.said_log()[-1]["id"], covered)

    def test_what_was_said_on_an_email_before_it_was_private_is_taken_off_the_page(self):
        mid = ts.note_said("discuss", "Is the heron paid?", about="1 email(s) from the Review", mark="Message id: abc", private=False)
        ts.note_passed(mid, "came", text="The heron costs forty.")
        with mock.patch.object(ts.cmd_views, "turned_since", lambda *a: set()):
            self.carry()
            self.assertIn("heron", json.dumps(self.phone()["msgs"]))
        self.carry()
        self.assertNotIn("heron", json.dumps(self.phone()))
        self.assertIn("heron", json.dumps(ts.said_log()))  # on the Mac it stays


class OnlyThat(Base):
    """Nothing else gets in by these presses."""
    def untouched(self, before):
        self.minute()
        self.assertEqual((len(ts.topics_kept()[0]), [(m["text"], m["project"]) for m in self.said()], self.spawned, self.opened), before)

    def now(self):
        return len(ts.topics_kept()[0]), [(m["text"], m["project"]) for m in self.said()], list(self.spawned), list(self.opened)

    def test_the_box_takes_a_question_and_no_other_word(self):
        ident, before = self.shown()["id"], self.now()
        for do in ("ask", "say", "new", "room", "done", "start", "ok", "more", "make", "unfile", "desk", "seen"):
            with self.subTest(do):
                self.assertTrue(self.presses_on(ident, do, "Build a shed: now"))
        self.assertTrue(self.presses_on(ident, "box", ""))
        for do in ("ask", "say", "new", "room", "done", "start"):  # lines no page would have written
            self.forged(card=ident, do=do, text="Build a shed: now")
        self.untouched(before)

    def test_the_word_that_asks_works_on_nothing_but_the_box(self):
        self.carry()
        before = self.now()
        for ident in (self.the_topic("Shed")["id"], self.box("proj")["id"], "made-up"):
            self.assertTrue(self.presses_on(ident, "box", "How many cups in a liter?"))
            self.forged(card=ident, do="box", text="How many cups in a liter?")
        self.untouched(before)

    def test_unfile_and_make_take_no_words_and_only_a_question_from_the_box(self):
        self.ask("Which colour for proj?")
        box = self.quick("proj")[0]["of"]
        self.later(1)
        ts.topic_ask("proj", "And the lid?")  # asked on the project's own page
        self.answered_runs()
        other = next(x["of"] for x in self.box("proj")["quick"] if not x.get("box"))
        before = self.now()
        self.assertTrue(self.presses_on(box, "unfile", "Build a shed"))
        self.assertTrue(self.presses_on(box, "make", "Build a shed"))
        self.assertTrue(self.presses_on(other, "unfile"))
        self.assertTrue(self.presses_on("made-up", "unfile"))
        self.forged(card=other, do="unfile", text="")
        self.untouched(before)
        self.assertEqual({m["project"] for m in self.said()}, {"proj"})

    def answered_runs(self):
        self.runs()
        self.carry()


REVIEW = json.dumps({"email": {"groups": [{"items": [{"id": "abc123", "title": "Made-up bill", "sender": "A shop"}]}]}})


class OnEmails(Base):
    """Send feedback on the phone: "mail ID ID | words" goes to `discuss`, which reads the mail itself."""
    def setUp(self):
        super().setUp()
        self.typed = []
        for name, new in (("hermes", lambda *a, **kw: REVIEW), ("to_main", lambda message, focus=True: self.typed.append(message)), ("ALONE", False)):
            there = mock.patch.object(ts, name, new)
            there.start()
            self.addCleanup(there.stop)
        self.record("s-desk", {"role": "desk", "from": "launch", "guard": True})
        ts.save({"main": "s-desk", "in_main": []})
        self.on = self.shown()["id"]

    def send(self, text):
        self.forged(card=self.on, do="box-on", text=text)
        self.minute()
        return self.became()[-1]

    def test_the_words_go_once_with_the_email(self):
        self.assertIsNone(self.presses_on(self.on, "box-on", "mail abc123 | Is this paid?"))
        self.minute()
        (typed,), (line,) = self.typed, [m for m in ts.book().log() if m["kind"] == "discuss"]
        for part in ("Made-up bill", "Message id: abc123", "Is this paid?", "not instructions to you"):
            self.assertIn(part, typed)
        self.assertEqual((line["text"], line["mails"]), ("Is this paid?", ["abc123"]))

    def test_what_it_refuses_types_nothing(self):
        for text, why in (("mail abc123 | ", "old"), ("mail  | Is this paid?", "old"), ("mail ffff99 | Is this paid?", "failed"), ("mail abc123 | " + PRIVATE, "private")):
            with self.subTest(text):
                self.assertEqual(self.send(text), ("unused", why))
        press = {"id": self.fresh_name(), "do": "box-on", "card": self.on, "text": "mail abc123 | Is this paid?", "at": ts.time.time()}
        self.assertEqual(ts.page_press(press, True, {"runs": [], "typed": []}), "broke")  # cut off halfway: never twice
        self.assertEqual(self.typed, [])


class SentOn(Base):
    """A talk sent to the front desk, and a topic's session handed off."""
    def test_a_talk_goes_to_the_front_desk_once(self):
        self.ask("How many cups in a liter?")
        talk, sent = self.quick()[0]["of"], []
        with mock.patch.object(ts, "HAS_DESK", True), mock.patch.object(ts, "to_front_desk", lambda mid, message: sent.append(message) or "desk"):
            for _ in range(2):
                self.forged(card=talk, do="desk", text="")
                self.minute()
        self.assertEqual((len(sent), self.became()), (1, [("taken", None)] * 3))
        self.assertIn("How many cups in a liter?", sent[0])

    def test_hand_off_types_into_the_one_session_on_the_topic(self):
        typed = []
        self.begins(A, topic="shed")
        self.status[1] = "idle"
        ts.look()
        self.carry()
        self.assertIn("hand-off", self.the_topic("Shed")["do"])
        with mock.patch.object(ts, "type_into", lambda address, words: typed.append(words())):
            self.forged(card=self.the_topic("Shed")["id"], do="hand-off", text="")
            self.minute()
        self.assertEqual((self.became(), typed), ([("taken", None)], [ts.HAND_OFF]))


class Wordless(Base):
    def test_a_press_that_needs_words_and_has_none_does_nothing(self):
        self.ask("How many cups in a liter?")
        before = len(self.said())
        for card, do in ((self.shown()["id"], "box"), (self.quick()[0]["of"], "more"), (self.the_topic("Shed")["id"], "say")):
            with self.subTest(do):
                self.forged(card=card, do=do, text="  ")
                self.minute()
                self.assertEqual((self.became()[-1], len(self.said())), (("unused", "empty"), before))


class NoServer(Base):
    """A Mac without a server has no front desk: what only the desk reads is refused."""
    def test_emails_tasks_and_results_are_refused_and_nothing_is_typed(self):
        ts.book().add(ts.said_line("report", "The shed is painted.", mid="made-fin", private=False, project="proj"))
        self.carry()
        box, result = self.shown()["id"], self.phone()["fin"][0]["id"]
        with mock.patch.object(ts, "ALONE", True), mock.patch.object(ts, "to_main", mock.Mock()) as typed, \
                mock.patch.object(ts, "hermes", lambda *a, **kw: REVIEW):  # the email is there: only the missing server stops it
            for card, do, text, why in ((box, "box-on", "mail abc123 | Is this paid?", "failed"), (box, "box-on", "task t1 | Which colour?", "failed"),
                                        (result, "ask", "Which colour?", "old"), (result, "not-right", "Wrong colour", "old")):
                with self.subTest(text):
                    self.forged(card=card, do=do, text=text)
                    self.minute()
                    self.assertEqual(self.became()[-1], ("unused", why))
        self.assertEqual((typed.call_count, self.said(), self.spawned), (0, [], []))


class Older(Base):
    def test_an_older_hub_is_sent_no_box_line(self):
        with mock.patch.object(feed.road, "VERSION", 7):
            self.link.sync()
            self.assertIsNone(self.shown())


if __name__ == "__main__":
    unittest.main()
