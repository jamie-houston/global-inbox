"""A question that goes on: talks, their replies and what they reach. Made-up vault and clock."""
import os
import unittest

import test_say
from core import feed, road, said, talks
from test_steps import A, MIN, ts

DAY = 24 * 60 * MIN


class Base(test_say.Talk):
    def asks(self, words="Which colour is it?"):
        self.later(1)
        ts.topic_ask("proj", words)
        return ts.book().log()[-1]["id"]

    def more(self, mid, words):
        self.later(1)
        return ts.topic_more(mid, words)

    def quick(self):
        ts.look()
        return next(p for p in ts.glance(paged=True)["projects"] if p["project"] == "proj").get("quick", [])

    def prompts(self):
        return [c["argv"][-1] for c in self.calls()]


class GoesOn(Base):
    def test_a_reply_after_a_minute_goes_on_in_the_same_run(self):
        first = self.asks()
        self.answered()
        self.later(MIN)
        self.more(first, "And the lid of it?")
        self.answered()
        second = self.calls()[1]["argv"]
        self.assertEqual((second[second.index("--resume") + 1], second[-1]), ("run-1", "And the lid of it?"))
        self.assertEqual([x["talk"] for x in self.quick()], [first, first])

    def test_after_a_day_the_run_is_told_what_was_said(self):
        first = self.asks()
        self.answered()
        self.later(DAY)
        self.more(first, "And the lid of it?")
        self.answered()
        self.assertNotIn("--resume", self.calls()[1]["argv"])
        for words in ("Which colour is it?", "It is blue.", "And the lid of it?"):
            self.assertIn(words, self.prompts()[1])

    def test_two_questions_stay_two_talks_and_only_a_reply_goes_on(self):
        one = self.asks("Which colour is it?")
        two = self.asks("Who has the key?")
        self.answered()
        self.assertEqual([("--resume" in c["argv"]) for c in self.calls()], [False, False])
        self.more(one, "And the lid?")
        self.more(two, "Since when?")
        self.answered()
        self.assertEqual([x["talk"] for x in self.quick()], [one, two, one, two])
        third, fourth = self.prompts()[2:]
        self.assertNotIn("Who has the key?", third)
        self.assertNotIn("Which colour", fourth)

    def test_a_reply_can_name_any_line_of_the_talk(self):
        first = self.asks()
        self.more(first, "And the lid?")
        self.more(ts.book().log()[-1]["id"], "And the handle?")
        self.assertEqual({x["talk"] for x in self.quick()}, {first})

    def test_a_talk_on_a_topic_goes_on_too(self):
        self.writes()
        self.answered()
        first = ts.book().log()[-1]["id"]
        self.later(MIN)
        self.more(first, "And the lid?")
        self.answered()
        self.assertEqual([x["talk"] for x in self.talk()], [first, first])
        self.assertIn("--resume", self.calls()[1]["argv"])
        self.later(MIN)
        self.writes("The handle?")
        self.answered()
        self.assertNotIn("--resume", self.calls()[2]["argv"])

    def test_the_command_goes_on_without_waiting_for_its_own_lock(self):
        first = self.asks()
        self.later(1)
        self.assertEqual(ts.main(["topic", "--", "more", first, "And the lid?"]), 0)
        self.assertEqual([x["talk"] for x in self.quick()], [first, first])

    def test_a_private_word_in_a_reply_reaches_no_run(self):
        first = self.asks()
        self.answered()
        self.more(first, "See private/lighthouse.md")
        self.answered()
        self.assertEqual(len(self.calls()), 1)
        self.assertEqual(self.quick()[-1]["talk"], first)


class Desk(Base):
    def setUp(self):
        super().setUp()
        self.desk, self.open = [], True
        real = ts.to_front_desk
        self.addCleanup(setattr, ts, "to_front_desk", real)
        ts.to_front_desk = lambda mid, text, own=None: self.open and (self.desk.append(text) or "t1")
        self.does(reply="I can't run it.\n\nNEEDS WORK: run the tests")

    def test_needs_work_reaches_the_desk_once_and_the_talk_says_so(self):
        first = self.asks()
        self.answered()
        self.answered()
        (words,) = self.desk
        self.assertIn("run the tests", words)
        self.assertIn("Which colour is it?", words)
        self.assertEqual((self.quick()[0]["needs"], self.quick()[0]["desk"]), ("run the tests", True))
        self.assertIn(first, ts.reports(ids=True))  # until the desk says there what it does with it

    def test_with_no_desk_open_it_waits_there(self):
        self.open = False
        first = self.asks()
        self.answered()
        self.assertEqual(self.quick()[0]["desk"], False)
        self.assertIn(first, ts.reports(ids=True))
        self.assertIn("run the tests", ts.reports())
        with self.assertRaises(ts.Stop):  # A talk has to say what became of it
            ts.reports(taken=[first])
        ts.told([f"say:{first}"], batch=True)
        self.assertNotIn(first, ts.reports(ids=True))
        self.assertEqual(self.quick()[0]["desk"], True)


    def test_a_private_one_shows_no_word_to_a_desk_and_promises_none(self):
        self.open = False
        first = self.asks("See private/lighthouse.md")
        ts.note_reply(first, "It is the keeper's.\n\nNEEDS WORK: move the lamp", private=True)
        self.assertNotIn("lighthouse", ts.reports())
        self.assertNotIn("lamp", ts.reports())
        self.assertNotIn("desk", self.quick()[0])


class Kept(Base):
    def test_the_same_words_in_another_talk_hide_no_question(self):
        one = self.asks("Why?")
        two = self.asks("Which colour is it?")
        self.later(ts.record_topics.ANSWER_WAIT + MIN)
        self.more(two, "Why?")
        self.assertEqual([x["talk"] for x in self.quick()], [one, two, two])

    def test_every_line_of_a_talk_made_a_topic_leads_there_from_messages(self):
        first = self.asks()
        self.more(first, "And the lid?")
        ts.topic_make(first)
        rows = ts.written({"name": "me", "kind": "person"}, lambda sid: {"name": "x", "kind": "agent"})
        self.assertEqual([bool(r["asked"]["topic"]) for r in rows], [True, True])


    def test_a_run_that_missed_a_session_s_reply_is_told_it(self):
        self.writes()
        self.answered()
        first = ts.book().log()[-1]["id"]
        self.more(first, "And the lid?")
        self.spawned.clear()
        ts.note_reply(ts.book().log()[-1]["id"], "The lid is green.", sid=A)
        self.more(first, "And the handle?")
        self.answered()
        self.assertIn("The lid is green.", self.prompts()[-1])


class Slow(Base):
    def test_a_session_that_ended_without_a_reply_says_none_came(self):
        self.planned()
        self.begins(A)
        self.writes()
        self.later(ts.record_topics.ANSWER_WAIT + MIN)
        self.assertEqual(self.talk()[-1]["state"], "slow")
        os.remove(f"{ts.app.SESSIONS}/1.json")
        ts.look()
        self.later(MIN)
        ts.look()
        self.assertEqual(self.talk()[-1]["state"], "none")

    def test_a_slow_session_has_the_words_and_no_reply_yet(self):
        self.planned()
        self.begins(A)
        self.writes()
        self.later(ts.record_topics.ANSWER_WAIT + MIN)
        self.assertEqual(self.talk()[-1]["state"], "slow")
        self.later(DAY)
        self.assertEqual(self.talk()[-1]["state"], "none")


class NoLimit(Base):
    """No talk drops out by age or number."""

    def lines(self, n):
        for i in range(n):
            self.later(1)
            ts.book().add(ts.said_line("say", f"Question {i}", project="proj", mid=f"q{i:03}", private=False))

    def test_a_talk_of_31_days_ago_is_still_in_messages(self):
        first = self.asks()
        self.answered()
        self.later(31 * DAY)
        self.assertIn(first, [m["id"] for m in ts.messages()["messages"]])

    def test_every_talk_of_a_project_reaches_its_page(self):
        self.lines(120)
        self.assertEqual(len({x["talk"] for x in self.quick()}), 120)
        self.assertEqual(len([m for m in ts.messages()["messages"] if m["kind"] == "say"]), 120)

    def test_an_answer_from_the_older_files_is_not_said_to_wait(self):
        for words, more in (("Old words", {}), ("Of a card", {"key": "red"})):
            ts.book().put({**ts.said_line("answer", words, **more), "moved": True})
        states = {m["text"]: (m["state"], bool(m["says"])) for m in ts.messages()["messages"]}
        self.assertEqual((states["Old words"], states["Of a card"]), (("", False), ("saved", True)))

    def test_an_answer_that_ended_long_ago_makes_no_new_card(self):
        old = {"from": {"kind": "person"}, "kind": "answer", "state": "ended", "task": "t1", "key": "k1", "id": "a"}
        now = ts.time.time()
        self.assertEqual(ts.lost([{**old, "at": ts.record_topics.iso(now - 31 * DAY)}]), (set(), {}))
        self.assertEqual(ts.lost([{**old, "at": ts.record_topics.iso(now - DAY)}])[0], {"k1"})


class OneReader(Base):
    """Core/talks.py says which talk every line is of, and up to when the user has read it."""

    def rows(self):
        return [m for m in ts.messages()["messages"] if m["kind"] in ("say", "discuss", "reply")]

    def test_a_card_s_thread_is_one_talk_and_a_report_s_another(self):
        line = lambda i, kind, **more: {"id": f"m{i}", "at": i, "kind": kind, **more}
        log = [line(1, "discuss", key="k"), line(2, "reply", key="k"), line(3, "discuss", on_report="r"), line(4, "discuss", key="k"),
               line(5, "answer", key="k"), line(6, "say"), line(7, "say", after="m6"), line(8, "discuss", task="t"), line(9, "reply", task="t")]
        self.assertEqual(list(talks.ids(log).values()), ["m1", "m1", "m3", "m1", "m5", "m6", "m6", "m8", "m8"])

    def test_messages_says_which_talk_each_line_is_of(self):
        first = self.asks()
        self.answered()
        self.more(first, "And the lid?")
        self.assertEqual([m["talk"] for m in self.rows()], [first, first])

    def test_a_talk_read_is_read_up_to_then(self):
        first = self.asks()
        self.answered()
        self.assertNotIn("read", self.quick()[0])  # nothing was opened yet: the page's own look counts
        self.later(MIN)
        ts.topic_seen(f"talk:{first}")
        at = self.quick()[0]["read"]
        self.assertGreater(at, self.quick()[0]["reply_at"])
        self.more(first, "And the lid?")
        self.answered()
        self.assertGreater(self.quick()[-1]["reply_at"], self.quick()[-1]["read"])
        self.assertEqual({m["read"] for m in self.rows()}, {at})

    def test_a_talk_never_opened_stays_new_from_the_first_one_that_was(self):
        first = self.asks()
        self.later(MIN)
        ts.topic_seen(f"talk:{first}")
        second = self.asks("Who has the key?")
        self.answered()
        ts.seen_on_project("?proj")
        rows = {x["talk"]: x for x in self.quick()}
        self.assertGreater(rows[second]["reply_at"], rows[second]["read"])

    def test_a_talk_read_is_no_first_look_at_a_topic(self):
        first = self.asks()
        ts.topic_seen(f"talk:{first}")
        self.assertIsNone(ts.record_topics.looked(ts.topic_lines())[1])


class CardThread(unittest.TestCase):
    """A card's thread keeps every message, and says what a topic says of a slow session."""

    def line(self, i, **more):
        return {"ev": "said", "id": f"m{i}", "at": 1000 + i, "kind": "discuss", "key": "c", "text": f"words {i}", "private": False, **more}

    def test_all_twelve_messages_stay(self):
        log = said.fold([self.line(i) for i in range(12)])
        self.assertEqual(len(said.talk(log, 2000)["c"]), 12)

    def test_a_slow_session_has_the_words(self):
        log = said.fold([self.line(0, kind="say"), {"ev": "passed", "said": "m0", "how": "sent", "at": 1001, "sid": "s"}])
        now = 1000 + said.ANSWER_WAIT + 60
        (m,) = said.talk(log, now)["c"]
        self.assertEqual(("none" in m, m.get("slow")), (False, True))
        (m,) = said.talk(log, now, lambda sid: True)["c"]  # the session ended
        self.assertEqual(m["none"], "")
        (m,) = said.talk(log, now + said.OWED)["c"]
        self.assertIn("none", m)


class Phone(Base):
    def setUp(self):
        super().setUp()
        ts.book().record.write(road.line(True))
        self.switch = road.on(ts.book().record.refresh().events)

    def presses(self, do, mid, words="", press="a" * 24):
        self.later(1)
        ts.page_press({"id": press, "do": do, "text": words, "card": road.changed(self.switch["secret"], mid), "at": ts.time.time()}, False, {"runs": [], "typed": []})

    def test_written_on_the_phone_it_goes_on_in_the_same_talk(self):
        first = self.asks()
        self.answered()
        self.presses("more", first, "And the lid?")
        self.assertEqual([x["talk"] for x in self.quick()], [first, first])

    def test_make_it_a_topic_once(self):
        first = self.asks()
        self.answered()
        self.presses("make", first)
        self.presses("make", first, press="b" * 24)
        ts.look()
        topics = [t for p in ts.glance(paged=True)["projects"] for t in p["topics"]]
        (made,) = [t for t in topics if t["title"] == "Which colour is it"]
        self.more(first, "And the lid?")
        self.assertEqual([x["talk"] for x in topics_talk(made["name"])], [first, first])

    def picture(self):
        ts.look()
        seen = ts.glance(paged=True)
        return next(v for v in ts.record_topics.views(seen, ["proj"]).values() if v["kind"] == "project")["quick"]

    def test_every_talk_goes_to_the_phone_the_older_ones_cut_short(self):
        for i in range(25):
            self.later(1)
            ts.book().add(ts.said_line("say", f"Question {i} " + "x" * 900, project="proj", mid=f"q{i:03}", private=False))
        rows = self.picture()
        self.assertEqual(len(rows), 25)
        self.assertTrue(rows[0]["text"].startswith("Question 0 ") and rows[0]["text"].endswith(talks.CUT))
        self.assertLess(len(rows[0]["text"]), talks.OLD_LETTERS + 40)
        self.assertGreater(len(rows[-1]["text"]), 900)

    def test_opened_on_the_phone_it_is_read_on_the_mac(self):
        first = self.asks()
        self.answered()
        self.later(1)
        ts.take_press({"id": "c" * 24, "do": "seen", "card": road.changed(self.switch["secret"], first), "text": ts.record_topics.iso(ts.time.time()), "at": ts.time.time()})
        self.assertIn("read", self.quick()[0])

    def test_an_old_talk_opened_on_the_phone_makes_no_other_old_one_new(self):
        first, second = self.asks(), self.asks("Who has the key?")
        self.answered()
        shown = self.quick()[0]["reply_at"]
        self.later(DAY)
        third = self.asks("Where is the lid?")
        self.answered()
        self.later(DAY)
        ts.take_press({"id": "c" * 24, "do": "seen", "card": road.changed(self.switch["secret"], first), "text": shown, "at": ts.time.time()})
        rows = {x["talk"]: x for x in self.quick()}
        for old in (second, third):
            self.assertGreater(rows[old]["read"], rows[old]["reply_at"])

    def test_the_page_gets_the_talk_of_each_line_and_no_private_word(self):
        first = self.asks()
        self.more(first, "See private/lighthouse.md")
        ts.look()
        seen = ts.glance(lambda e, text: ts.HIDDEN if ts.unreadable(e) else text, paged=True)
        (line,) = [v for v in ts.record_topics.views(seen, ["proj"]).values() if v["kind"] == "project"]
        self.assertEqual([x["of"] for x in line["quick"]], [first, first])
        self.assertNotIn("lighthouse", str(line))


def topics_talk(name):
    ts.look()
    return next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"] if t["name"] == name)["page"]["talk"]


if __name__ == "__main__":
    unittest.main()
