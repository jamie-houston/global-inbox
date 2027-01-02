"""Writing and pressing on the phone, on a topic's page and in a project's box: `core/feed.py` writes the press on
a made-up Hermes, the real road takes it to the real `task-session` on a made-up vault, and what came of it goes back. A stand-in for `claude`."""
import json
import os
import subprocess
import unittest
from unittest import mock

from paths import ROOT, stand_in  # noqa: F401 (first: it says where the code is, and makes the settings)
import test_phone_topic
import test_say
from test_phone_topic import E
from test_steps import A, B, DAY, MIN, ts
from core import feed, hub, record, road

class Base(test_phone_topic.Base, test_say.Talk):
    def setUp(self):
        super().setUp()
        for name in ("CLAUDECODE", "GI_PRIVATE", "HC_TERMINAL_ID"):
            os.environ.pop(name, None)
        self.opened, self.n = [], 0
        for name in ("new_tab", "start_hidden"):
            begins = mock.patch.object(ts.app, name, lambda name, folder, argv, focus=True: self.opened.append(argv) or "t9")
            begins.start()
            self.addCleanup(begins.stop)
        self.carry()

    def on_there(self):
        return record.Record(self.there, "hermes")

    def fresh_name(self):
        self.n += 1
        return f"{self.n:024x}"

    def does_press(self, do, words="", title="Shed", name=None, ident=None):
        """What the page's server does with a press. -> why it isn't saved, or None."""
        self.later(1)
        ident = ident or (self.the_topic(title)["id"] if title else self.box()["id"])
        return feed.act(self.on_there(), lambda: [hub.Copy(self.there, "here")], ident, do, words, name or self.fresh_name())

    def box(self, project="proj"):
        return next(b for b in self.phone()["boxes"] if b["project"] == project)

    def forged(self, **more):
        """A press line that no page would have written."""
        self.on_there().write({"ev": "press", "id": self.fresh_name(), "at": ts.time.time(), "card": "x", "do": "say", "text": "x", **more})

    def minute(self):
        """What Overview's minute does, less its runs."""
        self.later(1)
        self.link.sync()
        n = ts.take_page_presses()
        self.link.sync()
        return n

    def runs(self):
        test_say.Talk.answered(self)

    def became(self):
        return [(e["how"], e.get("why")) for e in ts.book().record.refresh().events if e["ev"] == "taken"]

    def presses(self):
        return [e for e in self.on_there().refresh().events if e["ev"] == "press"]

    def states(self, title="Shed"):
        return [(p["do"], p["state"], p["why"]) for p in self.the_topic(title)["pressed"]]


class Asks(Base):
    def test_a_question_gets_its_reply_on_the_phone(self):
        self.assertIsNone(self.does_press("say", "Which colour?"))
        self.assertEqual(self.states(), [("say", "waiting", None)])
        self.assertEqual((self.minute(), self.spawned), (1, ["shed"]))
        self.assertEqual((self.states(), self.the_topic("Shed")["page"]["talk"][-1]["state"]), ([], "way"))
        self.runs()
        self.link.sync()  # and no look in between
        self.assertEqual([(x["text"], x["reply"]) for x in self.the_topic("Shed")["page"]["talk"]], [("Which colour?", "It is blue.")])

    def test_30_three_written_while_it_slept_are_one_run_in_order_and_each_once(self):
        for words in ("One?", "Two?", "Three?"):
            self.assertIsNone(self.does_press("say", words))
        self.later(3 * 3600)
        self.assertEqual((self.minute(), self.spawned), (3, ["shed"]))
        self.assertEqual(self.minute(), 0)
        self.runs()
        self.assertEqual([c["argv"][-1].splitlines()[-1].replace(f"{ts.Owner} writes now: ", "") for c in self.calls()], ["One?", "Two?", "Three?"])
        self.assertEqual(["--resume" in c["argv"] for c in self.calls()], [False, False, False])  # each is a question of its own: only a reply goes on
        self.carry()
        self.assertEqual([(x["text"], x["state"]) for x in self.the_topic("Shed")["page"]["talk"]], [("One?", "done"), ("Two?", "done"), ("Three?", "done")])

    def test_a_press_sent_twice_counts_once(self):
        name = self.fresh_name()
        self.assertEqual([self.does_press("say", "Which?", name=name), self.does_press("say", "Which?", name=name)], [None, None])
        self.assertIsNone(self.does_press("say", "Which?"))  # A second tap, with a name of its own, while the first waits
        self.assertEqual(len(self.presses()), 1)
        self.minute()
        self.assertIsNone(self.does_press("say", "Which?", name=name))
        self.minute()
        self.assertEqual((len(self.presses()), len([m for m in ts.book().log() if m["kind"] == "say"])), (1, 1))

    def test_a_project_box(self):
        self.assertIsNone(self.does_press("ask", "How many boards?", title=None))
        self.assertIsNone(self.does_press("new", "Paint: a coat on the door", title=None))
        self.assertIsNone(self.does_press("room", "Why does it leak", title=None))
        self.assertEqual((self.minute(), self.spawned), (3, ["?proj"]))
        self.runs()
        self.carry()
        self.assertEqual([(x["text"], x["reply"]) for x in self.box()["quick"]], [("How many boards?", "It is blue.")])
        self.assertIn("paint", ts.topics_kept()[0])
        self.assertEqual(ts.topics_work()["why-does-it-leak"]["room"]["is"], "waits")

    def test_words_typed_into_a_session_are_never_a_command_there(self):
        self.begins(A, topic="shed")
        self.carry()
        for words in ("/clear", "!rm -rf x", "yes\n/exit"):
            self.assertIsNone(self.does_press("say", words))
        self.assertEqual((self.minute(), self.spawned), (3, []))
        typed = [a[-1] for a in self.typed()]
        self.assertEqual(len(typed), 3)
        for words in typed:
            self.assertTrue(words.startswith(f'{ts.Owner} wrote in the topic "Shed"'))
            self.assertEqual([x.split(": ")[0] for x in words.splitlines()[1:]], [f"{ts.Owner} says"])


class Older(Base):
    """A page that was opened before the buttons came from `core/buttons.py`, and a Mac that doesn't send them yet."""
    def test_a_press_from_an_older_page_is_done_or_refused_with_words(self):
        """It draws by `do`, which is still sent; what the table took away in this state is refused, and nothing is written down."""
        self.begins(A, topic="shed")
        self.carry()
        self.assertEqual(self.the_topic("Shed")["do"], ["say"])  # A session is on it: the older page offered Done, First and Put off too
        for do, words in (("done", ""), ("first", ""), ("off", "7"), ("room", "")):
            self.assertEqual(self.does_press(do, words), "That can't be done there now. Look again.")
        self.assertEqual(self.presses(), [])
        self.closed()
        self.carry()
        self.assertIsNone(self.does_press("off", "7"))
        self.assertEqual((self.minute(), self.became()[-1]), (1, ("taken", None)))

    def test_the_line_of_an_older_mac_gets_its_buttons_from_what_may_be_pressed(self):
        what = {"kind": "topic", "project": "proj", "title": "Shed", "state": "planned", "since": None, "place": 1, "line": "", "cards": [], "sessions": [],
                "steps": [{"n": 1, "name": "The roof", "done": False}], "do": ["say", "start", "done", "first", "room", "off"]}
        row = feed.projects([{"ev": "view", "of": "x", "at": 1, "what": what}], {}, set(), 2)[0]["topics"][0]
        said = lambda half: [(b["label"], bool(b.get("main"))) for b in row["buttons"][half]]
        self.assertEqual(said("show"), [("Start: The roof", True)])
        self.assertEqual(said("more"), [("When there is room", False), ("First", False), ("Put off", False), ("Done", False)])
        self.assertEqual(row["do"], what["do"])
        # A done topic has `start` there only for a last reply that needs work, and its button stands under that
        done = {**what, "state": "done", "steps": [{"n": 1, "name": "The roof", "done": True}], "do": ["say", "start", "reopen"]}
        row = feed.projects([{"ev": "view", "of": "x", "at": 1, "what": done}], {}, set(), 2)[0]["topics"][0]
        self.assertEqual((said("show"), said("more")), ([("Put it back on the list", False)], []))


class Presses(Base):
    def test_each_button_runs_the_macs_own_command(self):
        for do, words, was in (("room", "", lambda t: t["room"]["is"] == "waits"), ("room-off", "", lambda t: not t["room"] or t["room"]["is"] == "off"),
                               ("off", "7", lambda t: t["blocked"]["until"] and t["blocked"]["why"] == "Put off"), ("unblock", "", lambda t: not t["blocked"]),
                               ("first", "", lambda t: True), ("done", "", lambda t: t["finished"]), ("ok", "", lambda t: t["ok"] >= t["finished"]), ("ok-off", "", lambda t: not t["ok"]),
                               ("not-right", "It leans", lambda t: not t["finished"])):
            with self.subTest(do):
                self.assertIsNone(self.does_press(do, words))
                self.assertEqual((self.minute(), self.became()[-1]), (1, ("taken", None)))
                self.assertTrue(was(ts.topics_work()["shed"]))
                self.carry()

    @mock.patch.object(ts, "ALONE", True)  # with a front desk Start begins no session (test_start_to_desk)
    def test_start_opens_one_session_and_only_one(self):
        self.assertIn("start", self.the_topic("Shed")["do"])
        self.assertIsNone(self.does_press("start"))
        self.assertEqual((self.minute(), len(self.opened)), (1, 1))
        self.assertNotIn("start", self.the_topic("Shed")["do"])  # its line is in the record before it runs
        self.assertIsNotNone(self.does_press("start"))
        self.minute()
        self.assertEqual(len(self.opened), 1)

    @mock.patch.object(ts, "ALONE", True)
    def test_two_presses_that_were_on_their_way_at_once_open_one(self):
        self.assertIsNone(self.does_press("start"))
        self.assertIsNone(self.does_press("start"))
        self.minute(), self.minute()
        self.assertEqual((len(self.opened), self.became()), (1, [("taken", None)]))

    def test_with_a_front_desk_start_hands_the_topic_to_it_once(self):
        desk = []
        with mock.patch.object(ts, "to_front_desk", lambda mid, message: desk.append(message) or "desk"):
            for _ in range(2):
                self.does_press("start")
                self.minute()
        self.assertEqual((len(desk), self.opened), (1, []), desk)
        self.assertIn('pressed Start on the topic "Shed"', desk[0])


class NewWords(Base):
    """Show me the plan, Bring it back on a card, and Not right on what came out."""
    def waits(self):
        self.note_says("# Plan\n\nTen boards.\n\n## Chunk 1: The box\n", test_phone_topic.NOTE)
        ts.topic_blocked("shed", "Your yes", needs_me=test_phone_topic.NOTE)
        self.carry()

    def older(self, here=None, there=None):
        """`here`: what the hub is said to know; `there`: what this Mac is."""
        for at, road_ in ((ts.book().record.folder, here), (self.there, there)):
            if road_ is not None:
                for c in [c for c in hub.copies(record.Record(at, "x"))]:
                    c.hear(road=road_)

    def came_out(self, words="The bed is planted.", private=False):
        if private:
            self.later(1)
            ts.note_said("report", words, by=E, project="proj", private=True)
        else:
            self.as_guarded(E, lambda: ts.report(words))
        self.carry()
        return next(f for f in self.phone()["fin"] if f["private"] == private)

    def plans(self):
        return [c for c in ts.all_cards().values() if c.get("ask") == "plan" and not c["end"]]

    def test_show_me_the_plan_puts_it_there_once_and_waits_while_the_mac_sleeps(self):
        self.waits()
        there = self.the_topic("Shed")
        self.assertIn("show-plan", there["do"])
        self.assertIsNone(self.does_press("show-plan"))
        self.assertEqual((self.states(), self.plans()), ([("show-plan", "waiting", None)], []))  # the Mac has not been there
        self.assertEqual((self.minute(), self.became(), len(self.plans())), (1, [("taken", None)], 1))
        self.assertEqual(self.minute(), 0)
        self.carry()
        self.assertIn("Ten boards.", feed.plan([hub.Copy(self.there, "here")], next(c for c in self.phone()["cards"] if c["kind"] == "plan")["id"]))
        self.assertNotIn("show-plan", self.the_topic("Shed")["do"])
        self.assertIsNotNone(self.does_press("show-plan"))
        self.forged(card=there["id"], do="show-plan", text="")
        self.minute()
        self.assertEqual((self.became()[-1], len(self.plans())), (("unused", "moved"), 1))

    def test_a_plan_whose_note_is_gone_says_so(self):
        self.waits()
        self.assertIsNone(self.does_press("show-plan"))
        os.remove(next(os.path.join(d, n) for d, _, names in os.walk(self.root) for n in names if n == f"{test_phone_topic.NOTE}.md"))
        self.minute()
        self.assertEqual((self.became(), self.plans()), ([("unused", "note")], []))

    def test_a_hub_that_is_older_is_not_offered_the_word(self):
        self.waits()
        self.older(here=0)
        ts.cmd_views.write_views()
        self.link.sync()
        topic = self.the_topic("Shed")
        self.assertEqual((topic["do"].count("show-plan"), [b["id"] for b in topic["buttons"]["show"]]), (0, []))
        self.link.sync()  # it said by now what it knows
        ts.cmd_views.write_views()
        self.link.sync()
        self.assertIn("show-plan", self.the_topic("Shed")["do"])

    def test_not_right_reaches_the_desk_once_with_its_words(self):
        fin = self.came_out()
        self.assertEqual([b.get("id") for b in fin["buttons"]["show"]][-1], "not-right")
        self.assertIsNotNone(self.does_press("not-right", "", ident=fin["id"]))
        self.assertIsNotNone(self.does_press("not-right", "pin: 884422", ident=fin["id"]))
        name = self.fresh_name()
        for _ in range(2):
            self.assertIsNone(self.does_press("not-right", "The bed is empty", ident=fin["id"], name=name))
        self.assertEqual([(p["do"], p["text"], p["state"]) for p in self.phone()["fin"][0]["pressed"]], [("not-right", "The bed is empty", "waiting")])
        self.assertEqual((self.minute(), self.became()), (1, [("taken", None)]))
        self.assertEqual(self.minute(), 0)
        said = [m for m in ts.book().log() if m["kind"] == "discuss"]
        self.assertEqual((len(said), "The bed is empty" in said[0]["text"]), (1, True))
        self.assertNotIn("884422", self.on_hermes())

    def test_not_right_on_a_private_or_a_made_up_one_changes_nothing(self):
        fin = self.came_out("Bilby matters", private=True)
        self.assertNotIn("buttons", fin)
        self.assertIsNotNone(self.does_press("not-right", "No", ident=fin["id"]))
        self.assertIsNotNone(self.does_press("not-right", "No"))  # A topic that isn't done
        self.assertEqual(self.presses(), [])
        for ident in (fin["id"], "made-up", self.the_topic("Shed")["id"]):
            self.forged(card=ident, do="not-right", text="No")
        self.minute()
        self.assertEqual(self.became(), [("unused", "private"), ("unused", "old"), ("unused", "moved")])
        self.assertEqual([m for m in ts.book().log() if m["kind"] == "discuss"], [])

    def test_words_that_name_a_private_note_are_not_told_to_the_desk(self):
        fin = self.came_out()
        self.assertIsNone(self.does_press("not-right", "See private/Diary.md", ident=fin["id"]))
        self.minute()
        self.assertEqual((self.became(), [m for m in ts.book().log() if m["kind"] == "discuss"]), ([("unused", "private")], []))

    def test_a_mac_that_is_older_is_offered_neither_and_a_press_says_so(self):
        """It would leave such a line unread, and the page would say for ever that it is on its way."""
        fin = self.came_out()
        ts.record_cards.snooze(ts.book(), self.asked(), ts.time.time() + 9 * DAY)
        self.carry()
        card = next(c for c in self.phone()["cards"] if c["text"] == "Which door?")
        self.assertEqual([b["id"] for b in card["buttons"]["show"]], ["back"])
        self.older(there=0)
        page = self.phone()
        self.assertNotIn("buttons", page["fin"][0])
        self.assertNotIn("back", [b.get("id") for b in next(c for c in page["cards"] if c["id"] == card["id"])["buttons"]["show"]])
        self.assertIn("older version", self.does_press("not-right", "No", ident=fin["id"]))
        self.assertIn("older version", self.press(card["id"], "", "back")[1])
        self.assertEqual(self.presses(), [])

    def asked(self):
        self.later(1)
        self.as_guarded(E, lambda: ts.ask("proj", "Which door?", topic="shed"))
        return next(c["id"] for c in ts.all_cards().values() if c["text"] == "Which door?")

    def test_bring_it_back_on_a_card_shows_at_once_and_goes_once(self):
        card = self.asked()
        ts.record_cards.snooze(ts.book(), card, ts.time.time() + 9 * DAY)
        self.carry()
        there = next(c["id"] for c in self.phone()["cards"] if c["text"] == "Which door?")
        self.assertIsNone(self.press(there, "", "back")[1])
        self.assertIsNone(self.press(there, "", "back")[1])
        shown = next(c for c in self.phone()["cards"] if c["id"] == there)
        self.assertEqual((shown["until"], len(self.presses())), (0, 1))
        self.assertNotIn("back", [b.get("id") for b in shown["buttons"]["show"]])
        self.assertEqual(self.press(there, "x", "back")[1], "That isn't a button.")
        self.taken()
        self.assertEqual(next(c["until"] for c in ts.all_cards().values() if c["id"] == card), 0)


class Refused(Base):
    def test_31_what_is_not_on_the_list_changes_nothing(self):
        before = self.on_hermes(), len(ts.book().record.refresh().events)
        shed = self.the_topic("Shed")["id"]
        for do, words, ident in (("delete", "", shed), ("answer", "yes", shed), ("say", "Hello", "nothing-here"), ("say", "", shed), ("ask", "Hello", shed), ("off", "365", shed), ("off", "", shed),
                                 ("done", "and more", shed), ("reopen", "", shed), ("say", "Hello", self.box()["id"]), ("done", "", self.box()["id"]), ("say", "pin: 884422", shed),
                                 ("say", "Hello", next(iter(self.phone()["cards"]), {"id": "k"})["id"])):
            with self.subTest(do=do, words=words):
                self.assertIsNotNone(self.does_press(do, words, ident=ident))
        self.assertIsNotNone(self.does_press("say", "Hello", name="../x"))
        self.assertNotIn("884422", self.on_hermes())
        self.assertEqual((self.presses(), self.minute(), len(ts.book().record.refresh().events)), ([], 0, before[1]))

    def test_31_a_line_the_page_never_wrote_starts_nothing(self):
        shed, box = self.the_topic("Shed")["id"], self.box()["id"]
        self.forged(card=shed, do="run", text="rm")  # not a line at all to the Mac
        self.forged(card="made-up", do="start", text="")
        self.forged(card=shed, do="ask", text="Hello")
        self.forged(card=box, do="start", text="")
        self.forged(card=shed, do="off", text="400")
        self.forged(card=shed, do="reopen", text="")
        self.assertEqual(self.minute(), 5)
        self.assertEqual((self.became(), self.opened, self.spawned), ([("unused", "old"), ("unused", "moved"), ("unused", "moved"), ("unused", "empty"), ("unused", "moved")], [], []))

    def test_a_private_topic_has_no_button_and_takes_none(self):
        with mock.patch.dict(os.environ, {"GI_PRIVATE": "1"}):
            ts.topic_join("numbat", "Bilby matters", "proj")
        self.carry()
        there = self.the_topic("A private topic")
        self.assertNotIn("do", there)
        self.assertIsNotNone(self.does_press("say", "Hello", ident=there["id"]))
        self.assertEqual(self.presses(), [])
        self.forged(card=there["id"], do="start", text="")
        self.forged(card=there["id"], do="say", text="Hello")
        self.minute()
        self.assertEqual((self.became(), self.opened, self.spawned), ([("unused", "private")] * 2, [], []))

    def test_words_that_name_a_private_note_go_no_further(self):
        self.assertIsNone(self.does_press("say", "See private/Diary.md"))
        self.minute()
        self.assertEqual((self.became(), self.spawned, [m for m in ts.book().log() if m["kind"] == "say"]), ([("unused", "private")], [], []))
        self.assertEqual(self.states(), [("say", "unused", "private")])

    def test_a_topic_that_moved_on_takes_no_old_press(self):
        self.assertIsNone(self.does_press("start"))
        self.begins(A, topic="shed")
        self.minute()
        self.assertEqual((self.became(), self.opened), ([("unused", "moved")], []))

    def test_put_off_counts_from_the_press_and_is_nothing_once_that_day_is_there(self):
        self.assertIsNone(self.does_press("off", "1"))
        self.later(3 * DAY)
        self.minute()
        self.assertEqual((self.became(), ts.topics_work()["shed"]["blocked"]), ([("unused", "late")], None))

    @mock.patch.object(ts, "ALONE", True)  # with a front desk Start begins no session (test_start_to_desk)
    def test_only_overviews_minute_takes_one_in_never_a_session(self):
        self.assertIsNone(self.does_press("start"))
        for name in ("CLAUDECODE", "GI_PRIVATE", "CLAUDE_CODE_SESSION_ID"):
            with self.subTest(name), mock.patch.dict(os.environ, {name: "1" if name != "CLAUDE_CODE_SESSION_ID" else A}):
                self.assertEqual(self.minute(), 0)
        ts.take_presses()  # what any command that uses cards does
        self.assertEqual((self.became(), self.opened), ([], []))
        self.assertEqual((self.minute(), len(self.opened)), (1, 1))


    def test_the_command_overview_runs_each_minute_takes_both_kinds_in(self):
        self.assertIsNone(self.does_press("say", "Which?"))
        self.link.sync()
        self.assertEqual((ts.main(["presses"]), self.spawned), (0, ["shed"]))
        self.assertEqual(ts.main(["look"]), 0)
        self.assertEqual(len(self.became()), 1)


class Claims(Base):
    def claim(self, ident, ends):
        self.on_there().write({"ev": "claim", "press": ident, "at": ts.time.time(), "until": ts.time.time() + ends})

    def test_one_that_another_machine_is_at_is_left_until_its_ten_minutes_are_over(self):
        self.assertIsNone(self.does_press("say", "Which?"))
        self.claim(self.presses()[0]["id"], road.CLAIM)
        self.assertEqual(self.states(), [("say", "claimed", None)])  # said by the claim, whether the Mac is awake or not
        self.assertEqual((self.minute(), self.spawned), (0, []))
        self.later(road.CLAIM)
        self.assertEqual((self.minute(), self.spawned), (1, ["shed"]))

    def test_one_that_another_machine_answered_is_not_answered_again(self):
        self.assertIsNone(self.does_press("say", "Which?"))
        self.on_there().write({"ev": "taken", "press": self.presses()[0]["id"], "at": ts.time.time(), "how": "taken"})
        self.assertEqual((self.minute(), self.spawned), (0, []))

    def test_a_start_cut_off_halfway_is_not_tried_again_and_a_question_is(self):
        self.assertIsNone(self.does_press("start"))
        self.assertIsNone(self.does_press("say", "Which?"))
        self.link.sync()
        for p in self.presses():
            ts.book().record.write({"ev": "claim", "press": p["id"], "at": ts.time.time(), "until": ts.time.time() + road.CLAIM})
        self.assertEqual(self.minute(), 0)
        self.later(road.CLAIM)
        self.assertEqual((self.minute(), self.became(), self.opened, self.spawned), (2, [("unused", "broke"), ("taken", None)], [], ["shed"]))


class Reviewed(Base):
    """What the review tried."""
    @mock.patch.object(ts, "ALONE", True)  # with a front desk Start begins no session (test_start_to_desk)
    def test_a_start_that_gave_no_answer_is_not_said_to_be_moved_and_opens_no_second(self):
        def slow(*_, **__):
            self.opened.append("slow")
            raise subprocess.TimeoutExpired(["herdr-app"], 60)
        with mock.patch.object(ts.app, "start_hidden", slow):
            self.assertIsNone(self.does_press("start"))
            self.minute()
            self.assertEqual(self.became(), [("unused", "broke")])
            self.carry()
            self.does_press("start")
            self.minute()
        self.assertEqual(len(self.opened), 1)

    @mock.patch.object(ts, "ALONE", True)  # with a front desk Start begins no session (test_start_to_desk)
    def test_a_start_while_the_screen_is_away_says_it_went_wrong(self):
        def away(*_, **__):
            raise ts.Stop("herdr-app failed: not running")
        with mock.patch.object(ts.app, "start_hidden", away):
            self.assertIsNone(self.does_press("start"))
            self.minute()
        self.assertEqual(self.became(), [("unused", "failed")])

    def test_start_it_now_begins_one_look_however_often_it_is_pressed(self):
        began = []
        self.does_press("room")
        self.minute()
        self.carry()
        self.assertIn("room-now", self.the_topic("Shed")["do"])
        for _ in range(3):
            self.does_press("room-now")
        with mock.patch.object(ts, "begin_look", began.append):
            self.minute()
        self.assertEqual((began, self.became()[-1]), (["shed"], ("taken", None)))

    def test_signs_that_steer_a_terminal_are_gone_and_long_words_stay_one_line(self):
        self.begins(A, topic="shed")
        self.carry()
        for words in ("a\x1b[2Jb", "x\u2028/clear", "\u202eabc", "\x9b31m", '" and `more` $(id)', "x" * 4000):
            self.assertIsNone(self.does_press("say", words))
        self.minute()
        typed = [a[-1] for a in self.typed()]
        self.assertEqual(len(typed), 6)
        for words in typed:
            self.assertEqual(words.count("\n"), 1)
            self.assertTrue(all(c == "\n" or c.isprintable() for c in words), words)

    def test_the_same_question_again_while_its_run_works_is_no_second_run(self):
        self.does_press("say", "Which?")
        self.minute()
        for _ in range(3):
            self.assertIsNone(self.does_press("say", "Which?"))
            self.minute()
        self.assertEqual((self.spawned, len([m for m in ts.book().log() if m["kind"] == "say"])), (["shed"], 1))

    def test_one_that_cannot_be_typed_does_not_hold_up_the_next(self):
        self.begins(A, topic="shed")
        self.carry()
        for words in ("One?", "Two?"):
            self.does_press("say", words)
        tried = []

        def typed(terminal, words):
            tried.append(words())
            if len(tried) == 1:
                raise ValueError("odd")
        with mock.patch.object(ts, "type_into", typed):
            self.minute()
        self.assertEqual([x.splitlines()[-1] for x in tried], [f"{ts.Owner} says: One?", f"{ts.Owner} says: Two?"])

    def test_a_broken_file_of_projects_is_written_anew(self):
        self.carry()
        ts.write(f"{ts.STATE}/{ts.cmd_views.PHONE_PROJECTS}", "{")
        self.assertTrue(ts.cmd_views.phone_projects()[2])
        self.assertIn("proj", json.loads(ts.read(f"{ts.STATE}/{ts.cmd_views.PHONE_PROJECTS}"))["boxes"])


class Around(Base):
    def test_a_look_that_cannot_read_the_vault_takes_nothing_from_the_phone(self):
        """The minute's timer: macOS shows it no notes."""
        self.noted("# Boards\n\nTen.")
        self.carry()
        lines = len(self.views())
        with stand_in(ts, "cmd_projects", "project_notes", lambda: []):
            self.carry()
        self.assertEqual((len(self.views()), self.box()["project"], [n["name"] for n in self.the_topic("Shed")["notes"]]), (lines, "proj", [test_phone_topic.NOTE]))

class QueueOrder(Base):
    """Save of the queue's Move: one message with the whole order, and never written over one that changed meanwhile."""

    def setUp(self):
        super().setUp()
        for name in ("Roof", "Gate"):
            ts.main(["topic", "new", f"{name}: made up", "--project", "proj"])
        ts.main(["topic", "order", "shed", "roof", "gate"])
        self.carry()

    def order(self):
        rows = [t for p in ts.glance(lambda e, text: text, paged=True)["projects"] for t in p["topics"] if t["state"] == "planned"]
        return [t["name"] for t in sorted(rows, key=lambda t: t["place"])]

    def saves(self, *titles, was=("Shed", "Roof", "Gate")):
        """The page's words: the ids as it wants them, and where each stood."""
        ids = {t: self.the_topic(t)["id"] for t in was}
        return self.does_press("order", " ".join(ids[t] for t in titles) + " / " + " ".join(str(was.index(t)) for t in titles), title=was[0])

    def test_the_phone_saves_the_whole_order(self):
        self.assertEqual(self.order(), ["shed", "roof", "gate"])
        self.assertIsNone(self.saves("Gate", "Shed", "Roof"))
        self.assertEqual((self.minute(), self.became()[-1]), (1, ("taken", None)))
        self.assertEqual(self.order(), ["gate", "shed", "roof"])

    def test_of_two_saved_at_the_same_time_the_second_is_refused_and_said(self):
        self.assertIsNone(self.saves("Gate", "Shed", "Roof"))
        ts.main(["topic", "order", "roof", "shed", "gate"])  # the Mac, a moment before the phone's is taken in
        self.assertEqual((self.minute(), self.became()[-1]), (1, ("unused", "moved")))
        self.assertEqual(self.order(), ["roof", "shed", "gate"])

    def test_the_mac_says_what_it_was_and_is_refused_when_it_changed(self):
        ids = {t: ts.topics_kept()[0][t]["id"] for t in ("shed", "roof", "gate")}
        was = ",".join(ids[t] for t in ("shed", "roof", "gate"))
        ts.main(["topic", "order", ids["gate"], ids["shed"], ids["roof"], "--was", was])
        self.assertEqual(self.order(), ["gate", "shed", "roof"])
        with self.assertRaisesRegex(ts.Stop, "changed meanwhile"):
            ts.queue_save(was.split(","), [ids["shed"], ids["gate"], ids["roof"]])
        self.assertEqual(self.order(), ["gate", "shed", "roof"])

    def test_a_private_one_keeps_its_place_and_the_page_does_not_name_it(self):
        ts.book().add(ts.topic_line_of("t-quiet", "new", name="quiet", title="Quiet", about="made up", project="proj", private=True))
        ts.main(["topic", "order", "shed", "quiet", "roof", "gate"])
        self.carry()
        self.assertIsNone(self.saves("Gate", "Shed", "Roof"))
        self.minute()
        self.assertEqual(self.order()[1], "quiet")
        self.assertEqual([x for x in self.order() if x != "quiet"], ["gate", "shed", "roof"])

    def test_words_that_are_no_order_are_not_a_button(self):
        self.assertEqual(self.does_press("order", "abc / 0", title="Shed"), "That isn't a button.")

    def test_the_same_save_twice_and_one_cut_off_after_it_was_saved_count_as_saved(self):
        self.assertIsNone(self.saves("Gate", "Shed", "Roof"))
        self.assertEqual(self.minute(), 1)
        ids = {t: self.the_topic(t)["id"] for t in ("Shed", "Roof", "Gate")}
        self.forged(card=ids["Shed"], do="order", text=f"{ids['Gate']} {ids['Shed']} {ids['Roof']} / 2 0 1")  # its reply was lost, and it was sent once more
        self.assertEqual((self.minute(), self.became()), (1, [("taken", None), ("taken", None)]))
        self.assertEqual(self.order(), ["gate", "shed", "roof"])

    def test_a_topic_that_is_not_planned_any_more_or_unknown_or_missing_moves_nothing(self):
        ids = {t: self.the_topic(t)["id"] for t in ("Shed", "Roof", "Gate")}
        for text in (f"{ids['Gate']} {ids['Shed']} / 1 0", f"{ids['Gate']} {ids['Shed']} {'f' * 16} / 2 0 1", "x", ""):
            self.forged(card=ids["Shed"], do="order", text=text)
            self.assertEqual((self.minute(), self.became()[-1]), (1, ("unused", "moved")), text)
        for ends in (["done", "roof"], ["blocked", "roof", "the paint"]):
            with self.subTest(ends[0]):
                self.assertIsNone(self.saves("Gate", "Shed", "Roof"))
                ts.main(["topic", *ends])
                self.assertEqual((self.minute(), self.became()[-1]), (1, ("unused", "moved")))
                self.assertEqual(self.order(), ["shed", "gate"])
                ts.main(["topic", "reopen" if ends[0] == "done" else "unblock", "roof"])
                ts.main(["topic", "order", "shed", "roof", "gate"])
                self.carry()


if __name__ == "__main__":
    unittest.main()
