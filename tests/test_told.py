"""What the front desk did with a talk stands in that talk. Made-up vault and clock."""
import contextlib
import io
import unittest
import unittest.mock

import test_talks
from paths import stand_in
from core import road, talks
from test_steps import ts


class Base(test_talks.Base):
    def needs(self, words="Look over the jobs.", topic=None):
        """A question whose reply says it takes work: its id."""
        self.later(1)
        ts.topic_ask("proj", words)
        mid = ts.book().log()[-1]["id"]
        self.later(1)
        ts.note_reply(mid, "That is more than reading.\nNEEDS WORK: review the jobs", sid="a-run")
        return mid

    def topic(self, name="job-review", title="Job review"):
        ts.topic_join(title, "looking over the jobs", "proj")
        return name

    def row(self, mid):
        self.later(1)
        return next(x for x in self.quick() if x["of" if "of" in x else "talk"] == mid)

    def words(self, row):
        return [d["words"] for d in row.get("did", ())]

    def done(self, name):
        self.later(1)
        ts.topic_done(name)


class Told(Base):
    def setUp(self):
        super().setUp()
        desk = unittest.mock.patch.object(ts, "to_front_desk", return_value=None)  # no desk is open
        desk.start()
        self.addCleanup(desk.stop)

    def test_what_the_desk_was_told_is_one_talk_on_the_topic(self):
        name = self.topic()
        ts.told([name, "Put it on the list.", "It is on the list."])
        ts.told([name, "Put it on the list.", "It is on the list."])  # said twice, written once
        says = [m for m in ts.book().log() if m["kind"] == "say"]
        self.assertEqual([(m["topic"], m["text"], m["came"]["text"]) for m in says], [(name, "Put it on the list.", "It is on the list.")])
        self.assertEqual(ts.waiting_reports(), [])

    def test_a_talk_the_desk_started_says_so_and_then_what_came_out(self):
        mid, name = self.needs(), self.topic()
        ts.told([f"say:{mid}"], started=name)
        self.begins("a" * 8 + "-1111-1111-1111-111111111111", topic=name)
        row = self.row(mid)
        self.assertEqual((self.words(row), row["did"][0]["topic"], row["did"][0]["title"], row["nothing"]), (["Started:"], name, "Job review", talks.NOTHING))
        self.assertNotIn("send", row)
        self.closed()
        self.done(name)
        self.assertEqual(self.words(self.row(mid)), ["Started:", f"Done: {talks.UNSAID}"])
        ts.topic_result(name, "Two jobs can go.")
        self.assertEqual(self.words(self.row(mid)), ["Started:", "Done: Two jobs can go."])

    def test_the_batch_and_not_needed_with_why(self):
        one, two = self.needs("One thing."), self.needs("Another thing.")
        ts.told([f"say:{one}"], batch=True)
        ts.told([f"say:{two}"], not_needed="it was done on Monday")
        self.assertEqual(self.words(self.row(one)), [talks.BATCH])
        self.assertEqual(self.words(self.row(two)), ["Not needed: it was done on Monday"])
        self.assertEqual(ts.waiting_reports(), [])

    def test_a_waiting_talk_is_not_cleared_without_saying_what_became_of_it(self):
        mid = self.needs()
        self.assertIn(f"told say:{mid}", ts.reports())
        with self.assertRaises(ts.Stop):
            ts.reports(taken=[mid])
        self.assertEqual(len(ts.waiting_reports()), 1)

    def test_a_launch_on_the_talks_topic_writes_the_line_by_itself(self):
        name = self.topic()
        ts.told([name, "Look over the jobs.", "I will."])
        self.later(1)
        ts.topic_say(name, "And the old ones?")
        mid = ts.book().log()[-1]["id"]
        ts.note_reply(mid, "That takes work.\nNEEDS WORK: the old ones")
        ts.topic_enter(name, starting="impl", dispatched=True)
        rows = {m["id"]: [e["how"] for e in m.get("did", ())] for m in ts.book().log() if m["kind"] == "say"}
        self.assertEqual(rows[mid], [f"did-started-{ts.topics_kept()[0][name]['id']}"])
        self.assertEqual([v for k, v in rows.items() if k != mid], [[]])

    def test_a_talk_that_needs_nothing_says_so_and_one_that_asks_back_does_not(self):
        first = self.asks()
        self.answered()
        self.assertEqual(self.row(first)["nothing"], talks.NOTHING)
        self.later(1)
        ts.topic_ask("proj", "And that one?")
        mid = ts.book().log()[-1]["id"]
        ts.note_reply(mid, "Which one do you mean?")
        self.assertNotIn("nothing", self.row(mid))

    def test_send_to_the_front_desk_waits_for_a_desk_and_is_sent_once(self):
        first = self.asks()
        self.answered()
        self.assertTrue(self.row(first)["send"])
        ts.talk_to_desk(first)
        self.assertEqual(ts.talk_to_desk(first), "the front desk was sent it already")
        row = self.row(first)
        self.assertNotIn("send", row)
        self.assertTrue(row["did"][0]["words"].startswith("Sent to the front desk."))
        self.assertEqual(len(ts.waiting_reports()), 1)
        ts.told([f"say:{first}"], batch=True)
        self.assertEqual(ts.waiting_reports(), [])

    def shown(self, mid):
        return self.words(self.row(mid)), "nothing" in self.row(mid)

    def test_started_says_what_became_of_it_from_where_the_topic_stands(self):
        mid, name = self.needs(), self.topic()
        ts.told([f"say:{mid}"], started=name)
        self.assertEqual(self.shown(mid), (["Started:", talks.NOBODY], False))  # the launch failed: no session is on it
        self.begins("a" * 8 + "-1111-1111-1111-111111111111", topic=name)
        self.assertEqual(self.shown(mid), (["Started:"], True))
        self.closed()
        self.assertEqual(self.shown(mid), (["Started:", talks.STOPPED], False))  # closed without a report
        self.done(name)
        self.assertEqual(self.shown(mid)[1], True)
        self.later(1)
        ts.topic_reopen(name)
        self.assertEqual(self.shown(mid), (["Started:", talks.NOBODY], False))

    def test_a_card_or_a_try_on_the_topic_waits_for_the_user_also_when_its_work_is_done(self):
        mid, name = self.needs(), self.topic()
        ts.told([f"say:{mid}"], started=name)
        self.done(name)
        self.later(1)
        ts.ask("proj", "Does the new list work?", ["Yes", "No"], topic=name)
        self.assertEqual(self.shown(mid), (["Started:", talks.YOURS], False))

    def test_waiting_for_another_topic_is_not_waiting_for_the_user(self):
        mid, name = self.needs(), self.topic()
        ts.told([f"say:{mid}"], started=name)
        self.later(1)
        ts.topic_blocked(name, "The paint has to dry")
        self.assertEqual(self.shown(mid), (["Started:", talks.LATER], True))

    def test_a_question_anywhere_in_the_reply_is_one(self):
        ts.topic_ask("proj", "Which one?")
        mid = ts.book().log()[-1]["id"]
        ts.note_reply(mid, "Do you mean the blue one? Tell me and I look.")
        self.assertNotIn("nothing", self.row(mid))

    def test_the_last_word_of_the_desk_counts(self):
        mid, name = self.needs(), self.topic()
        ts.told([f"say:{mid}"], started=name)
        self.later(1)
        ts.told([f"say:{mid}"], batch=True)
        self.assertEqual(self.words(self.row(mid)), [talks.BATCH])
        self.later(1)
        ts.told([f"say:{mid}"], started=name)
        self.assertEqual(self.words(self.row(mid))[0], "Started:")

    def test_a_launch_for_something_else_on_the_topic_does_not_clear_a_waiting_talk(self):
        name = self.topic()
        ts.topic_say(name, "And the old ones?")
        mid = ts.book().log()[-1]["id"]
        ts.note_reply(mid, "That takes work.\nNEEDS WORK: the old ones", sid="a-run")
        ts.topic_enter(name, starting="impl", dispatched=True)
        self.assertEqual([m["id"] for m in ts.waiting_reports()], [mid])
        ts.told([f"say:{mid}"], started=name)
        self.assertEqual(ts.waiting_reports(), [])

    def test_the_desk_hears_whose_words_are_whose_and_how_the_talk_began(self):
        first = self.asks("Which colour is the shed?")
        self.answered()
        self.more(first, "Yes, do that.")
        self.answered()
        ts.talk_to_desk(first)
        words = ts.reports()
        self.assertIn("Which colour is the shed?", words)
        self.assertIn("not " + ts.OWNER + "'s words", words)

    def test_a_desk_that_heard_of_a_talk_and_says_nothing_there_is_reminded(self):
        with unittest.mock.patch.object(ts, "to_front_desk", return_value="t1"):
            mid, first = self.needs(), self.asks()
            self.answered()
            ts.talk_to_desk(first)
        self.assertEqual({m["id"] for m in ts.waiting_reports()}, {mid, first})  # also what a new desk finds after a handover
        ts.told([f"say:{first}"], batch=True)
        ts.told([f"say:{mid}"], not_needed="it was done on Monday")
        self.assertEqual(ts.waiting_reports(), [])
        with unittest.mock.patch.object(ts, "to_front_desk", return_value="t1"):
            self.needs("Another one.")
        self.later(8 * 24 * 60 * test_talks.MIN)
        self.assertEqual(ts.waiting_reports(), [])  # one from long before nags nobody

    def test_a_private_talk_is_not_sent(self):
        mid = ts.note_said("say", "A secret.", project="proj", private=True)
        with self.assertRaises(ts.Stop):
            ts.talk_to_desk(mid)

class AsACommand(Base):
    def test_the_command_runs(self):
        name = self.topic()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(ts.main(["told", name, "Put it on the list.", "It is on the list.", "--batch"]), 0)
        self.assertIn("say:", out.getvalue())


class Phone(Base):
    def setUp(self):
        super().setUp()
        desk = unittest.mock.patch.object(ts, "to_front_desk", return_value=None)
        desk.start()
        self.addCleanup(desk.stop)
        ts.book().record.write(road.line(True))
        self.switch = road.on(ts.book().record.refresh().events)

    presses = test_talks.Phone.presses

    def test_send_to_the_front_desk_pressed_on_the_phone(self):
        first = self.asks()
        self.answered()
        self.presses("desk", first)
        self.presses("desk", first, press="b" * 24)
        self.assertEqual([e["how"] for m in ts.book().log() for e in m.get("did", ())], ["did-asked"])

    def picture(self):
        ts.look()
        seen = ts.glance(lambda e, text: "(private)" if e.get("private") or "turned" in (e.get("by"), e.get("sid")) else text, paged=True)
        views = ts.record_topics.views(seen, ["proj"])
        return road.renamed(next(v for v in views.values() if v["kind"] == "project"), self.switch["secret"])["quick"][-1]

    def test_the_line_leads_to_the_topic_there_and_carries_no_name_of_the_macs(self):
        mid, name = self.needs(), self.topic()
        ts.told([f"say:{mid}"], started=name)
        d = self.picture()["did"][0]
        self.assertEqual((d["title"], d["id"]), ("Job review", road.changed(self.switch["secret"], ts.topics_kept()[0][name]["id"])))
        self.assertNotIn("topic", d)

    def test_a_private_why_stays_on_the_mac(self):
        mid = self.needs()
        ts.book().add(ts.passed_line(mid, "did-no", text="a secret why", private=True))
        self.assertNotIn("secret", str(self.picture()))

    def test_a_why_of_a_session_that_turned_private_stays_on_the_mac(self):
        mid = self.needs()
        with stand_in(ts, "cmd_projects", "own_id", return_value="turned"), unittest.mock.patch.object(ts, "is_desk", return_value=True):
            ts.told([f"say:{mid}"], not_needed="a secret why")
        self.assertNotIn("secret", str(self.picture()))

    def test_a_private_talk_has_no_line_and_no_button(self):
        mid = ts.note_said("say", "A secret thing.", project="proj", private=True)
        ts.note_passed(mid, "came", text="Kept.", private=True)
        line = ts.passed_line(mid, "did-no", text="secret why", private=True)
        ts.book().add(line)
        cover = lambda e, text: "(private)" if e.get("private") else text
        (row,) = talks.talked([m for m in ts.book().log() if m["id"] == mid], cover, ts.time.time(), lambda pid: False)
        self.assertNotIn("did", row)
        self.assertNotIn("send", row)
        self.presses("desk", mid)
        self.assertEqual([e["how"] for m in ts.book().log() for e in m.get("did", ())], ["did-no"])


if __name__ == "__main__":
    unittest.main()
