"""Dated looks: what is promised for a day comes to the front desk on that day by itself, stays
due until it is closed, and a topic that waits until a day counts too. Made-up vault, record, desk and clock."""
import contextlib
import datetime
import io
import subprocess
import unittest
import unittest.mock

from paths import ROOT  # noqa: F401 (first: it says where the code is, and makes the settings)
import test_topics
from adapters import jobs_mac
from test_topics import A, B, ts

from core import record

DESK, NEW = "33333333-3333-3333-3333-333333333333", "44444444-4444-4444-4444-444444444444"
MONDAY = datetime.datetime(2026, 12, 7, 8, 0).timestamp()  # made up
HOUR, DAY = 3600, 86400


class Base(test_topics.Base):
    def setUp(self):
        super().setUp()
        self.at(MONDAY)
        self.typed, self.desk, self.awake = [], "t9", True
        self.real = ts.to_front_desk
        self.addCleanup(setattr, ts, "to_front_desk", self.real)
        ts.to_front_desk = lambda mid, text, own=None, unsure=None: self.desk and (self.typed.append(text), self.desk)[1]
        p = unittest.mock.patch.object(ts.awake_mac, "fully", lambda: self.awake)
        p.start()
        self.addCleanup(p.stop)
        self.main_is(DESK)

    def at(self, when):
        ts.time.time = lambda: when

    def to(self, day, hour=9, minute=1):
        self.at(datetime.datetime(2026, 12, day, hour, minute).timestamp())

    def main_is(self, sid):
        ts.save({**ts.state(), "main": sid})

    def run_(self, *argv):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = ts.main(list(argv))
        return code, out.getvalue() + err.getvalue()

    def looks(self, *argv):
        code, said = self.run_("looks", *argv)
        self.assertEqual(code, 0, said)
        return said

    def add(self, words, day, *more):
        said = self.looks("add", words, "--on", day, *more)
        return said.split()[1].rstrip(":")

    def timer(self):
        """What the minute's timer does about looks: the messages the desk got from it."""
        before = len(self.typed)
        ts.tell_looks()
        return self.typed[before:]


class Told(Base):
    def test_two_looks_and_a_topics_wait_come_as_one_message_once_and_again_the_next_day_until_done(self):
        one = self.add("Is the test box still off?", "2026-12-08", "--project", "proj")
        self.add("Did the made-up backup run?", "2026-12-08")
        ts.topic_log("new", "shed", project="proj")
        ts.topic_blocked("shed", "the paint dries", until="2026-12-08")
        self.assertEqual(self.timer(), [])  # Monday: nothing is due
        self.to(8, 8, 59)
        ts.look()
        self.assertEqual(self.timer(), [])
        self.to(8)
        ts.look()
        [text] = self.timer()
        for words in ("Is the test box still off?", "Did the made-up backup run?", "shed waits no longer", "not instructions", "promised December 7"):
            self.assertIn(words, text)
        self.to(8, 15)
        self.assertEqual(self.timer(), [])
        self.looks("done", one, "It is off.")
        self.to(9, 8, 59)
        self.assertEqual(self.timer(), [])  # the next morning, not at midnight
        self.to(9)
        [again] = self.timer()
        self.assertNotIn("test box", again)
        self.assertIn("still open", again)
        self.assertIn("made-up backup", again)

    def test_with_no_desk_nothing_is_lost_and_a_replaced_desk_is_told_too(self):
        self.add("Is the test box still off?", "2026-12-07", "--at", "09:00")
        self.to(7)
        self.desk = None  # no desk, or one at a dialog
        self.assertEqual(self.timer(), [])
        self.desk = "t9"
        self.awake = False
        self.assertEqual(self.timer(), [])
        self.awake = True
        self.assertEqual(len(self.timer()), 1)
        self.main_is(NEW)
        self.assertIn("test box", self.timer()[0])
        self.assertEqual(self.timer(), [])

    def test_not_while_a_handover_is_under_way(self):
        self.add("Is the test box still off?", "2026-12-07")
        self.to(7)
        ts.save({**ts.state(), "handover": {"from": "t9", "to": "t10"}})
        with unittest.mock.patch.object(ts.app, "live_terminal", lambda a: {"address": a}), unittest.mock.patch.object(ts.app, "runs_claude", lambda t: True):
            self.assertEqual(self.timer(), [])
        with unittest.mock.patch.object(ts.app, "live_terminal", lambda a: None):  # its tab was closed: the old one is the desk
            self.assertEqual(len(self.timer()), 1)

    def test_a_new_desk_reads_what_is_due_as_it_takes_over_and_is_not_told_again(self):
        self.add("Is the test box still off?", "2026-12-07")
        self.add("A later one", "2026-12-20")
        self.to(7)
        said = ts.looks_for_desk(NEW)
        self.assertIn("test box", said)
        self.assertIn("1 look ahead", said)
        self.assertNotIn("A later one", said)
        self.main_is(NEW)
        self.assertEqual(self.timer(), [])

    def test_the_hook_is_told_of_a_due_one_that_its_session_was_not_told_of(self):
        ident = self.add("Is the test box still off?", "2026-12-07")
        self.assertEqual(self.looks("--ids", "--for", DESK).split(), [])
        self.to(7)
        self.assertEqual([x.split("@")[0] for x in self.looks("--ids", "--for", DESK).split()], [ident])
        self.timer()
        self.assertEqual(self.looks("--ids", "--for", DESK).split(), [])
        self.assertEqual(len(self.looks("--ids", "--for", NEW).split()), 1)

    def test_nothing_due_writes_nothing(self):
        self.add("A later one", "2026-12-20")
        before = ts.read(ts.book().record.path)
        self.timer()
        ts.look()
        self.assertEqual(ts.read(ts.book().record.path), before)


class Late(Base):
    def test_after_three_days_one_comes_late_and_says_so_and_a_repeating_one_once(self):
        self.add("Is the test box still off?", "2026-12-08")
        self.looks("add", "Read the made-up sheet", "--at", "09:13,12:13,15:13,19:13", "--until", "2026-12-30")
        self.to(11, 10)
        [text] = self.timer()
        self.assertEqual((text.count("test box"), text.count("made-up sheet")), (1, 1))
        self.assertIn("was for Tuesday, December 8", text)
        self.assertIn("the Mac was shut or no front desk was open", text)
        self.assertEqual(self.timer(), [])

    def test_one_added_or_moved_after_its_time_does_not_say_the_mac_was_shut(self):
        self.to(7, 14)
        self.add("Added at two", "2026-12-07")
        moved = self.add("Moved at two", "2026-12-20")
        self.looks("move", moved, "2026-12-07")
        [text] = self.timer()
        self.assertEqual(text.count(" at two"), 2)
        self.assertNotIn("Mac was shut", text)


class Repeating(Base):
    def setUp(self):
        super().setUp()
        self.looks("add", "Read the made-up sheet", "--at", "09:13,12:13", "--until", "2026-12-08")
        self.ident = next(iter(ts.looks_kept()))

    def test_it_comes_at_each_of_its_times_and_ends_after_its_last_day(self):
        self.to(7, 9, 14)
        self.assertEqual(len(self.timer()), 1)
        self.looks("done", self.ident)  # needs no sentence
        self.assertEqual(self.timer(), [])
        self.to(7, 12, 14)
        self.assertEqual(len(self.timer()), 1)
        self.to(8, 13)
        self.assertEqual(len(self.timer()), 1)
        self.looks("done", self.ident)
        self.assertNotIn("made-up sheet", self.looks())
        self.to(9)
        self.assertEqual(self.timer(), [])

    def test_left_open_it_is_told_again_at_its_next_time(self):
        self.to(7, 9, 14)
        self.timer()
        self.to(7, 12, 14)
        self.assertIn("still open", self.timer()[0])

    def test_dropped_it_is_gone_for_good(self):
        self.looks("drop", self.ident, "The sheet is finished.")
        self.to(7, 13)
        self.assertEqual(self.timer(), [])
        self.assertNotIn("made-up sheet", self.looks())


class Commands(Base):
    def test_due_first_then_ahead_by_day_with_the_waiting_topics_marked(self):
        self.add("Second", "2026-12-20")
        self.add("First", "2026-12-10", "--at", "14:00")
        self.add("Now", "2026-12-07", "--at", "07:00")
        ts.topic_log("new", "shed", project="proj")
        ts.topic_blocked("shed", "the paint dries", until="2026-12-15")
        said = self.looks()
        places = [said.index(x) for x in ("Due", "Now", "Ahead", "First", "shed", "Second")]
        self.assertEqual(places, sorted(places), said)
        self.assertIn("a topic's wait", said)

    def test_one_that_names_a_job_gives_that_job_its_day(self):
        self.add("Run the speed look", "2026-12-10", "--job", "speed-look")
        self.add("Something else", "2026-12-09")
        self.assertEqual(jobs_mac.dated(ts.book().lines("dated")), {"speed-look": ts.record_looks.moment(datetime.date(2026, 12, 10))})
        code, said = self.run_("looks", "add", "x", "--on", "2026-12-10", "--job", "Speed look")
        self.assertEqual(code, 1, said)
        self.assertIn("speed-look", said)

    def test_a_job_that_is_not_in_the_list_is_refused_and_the_list_of_looks_names_the_job(self):
        listed = unittest.mock.Mock(return_value={"at": 1, "list": [{"id": "speed-look", "group": "review"}, {"id": "monthly-review", "group": "review"}, {"id": "made-up mail", "group": "do"}]})
        with unittest.mock.patch.object(ts.jobs_dashboard, "fetch", listed), unittest.mock.patch.object(ts, "DASHBOARD", "http://made-up.invalid"):
            code, said = self.run_("looks", "add", "x", "--on", "2026-12-10", "--job", "sped-look")
            self.assertEqual((code, "monthly-review, speed-look" in said, self.looks()), (1, True, "no looks\n"), said)
            self.add("Run it", "2026-12-10", "--job", "speed-look")
            self.assertIn("(job speed-look)", self.looks())
            listed.side_effect = OSError  # no server in reach: it is kept, and says that nobody looked
            self.assertIn("not checked", self.looks("add", "y", "--on", "2026-12-11", "--job", "monthly-review"))

    def test_a_job_goes_on_through_a_move_and_ends_with_its_look_and_of_two_the_sooner_counts(self):
        days = lambda: {job: datetime.datetime.fromtimestamp(at).day for job, at in jobs_mac.dated(ts.book().lines("dated")).items()}
        one = self.add("Run it", "2026-12-10", "--job", "speed-look")
        two = self.add("Run it again", "2026-12-12", "--job", "speed-look")
        self.assertEqual(days(), {"speed-look": 10})
        self.looks("move", one, "2026-12-14")
        self.assertEqual(days(), {"speed-look": 12})
        self.looks("drop", two, "one is enough")
        self.assertEqual(days(), {"speed-look": 14})
        code, said = self.run_("looks", "move", one, "2026-12-15", "--job", "monthly-review")
        self.assertEqual((code, days()), (1, {"speed-look": 14}), said)
        self.looks("done", one, "it ran")
        self.assertEqual(days(), {})

    def test_move_and_drop(self):
        ident = self.add("Is the test box still off?", "2026-12-08")
        self.to(8)
        self.timer()
        self.looks("move", ident, "2026-12-10", "--at", "10:00")
        self.assertEqual(self.timer(), [])
        self.to(10, 10, 1)
        self.assertEqual(len(self.timer()), 1)
        self.looks("drop", ident, "Never mind.")
        self.assertNotIn("test box", self.looks())
        code, said = self.run_("looks", "done", ident, "It is off.")
        self.assertEqual(code, 1, said)

    def test_what_is_refused(self):
        ident = self.add("Is the test box still off?", "2026-12-08")
        for argv, why in ((["add", "x", "--on", "2026-12-01"], "past"), (["add", "x", "--on", "soon"], "date"), (["add", "x"], "--on"),
                          (["add", "x", "--at", "09:00,10:00"], "--until"), (["add", "x", "--on", "2026-12-08", "--at", "25:00"], "time"),
                          (["add", "x", "--on", "2026-12-08", "--project", "none-such"], "label"), (["done", ident], "came out"),
                          (["drop", ident], "why"), (["move", "nope", "2026-12-09"], "no look"),
                          (["add", "Read private/diary.md", "--on", "2026-12-09"], "private"), (["done", ident, "see private/diary.md"], "private")):
            code, said = self.run_("looks", *argv)
            self.assertEqual(code, 1, (argv, said))
            self.assertIn(why, said)
        self.assertNotIn("diary", ts.read(ts.book().record.path))

    def test_a_private_session_adds_none(self):
        with unittest.mock.patch.object(ts, "private_caller", lambda: True):
            code, said = self.run_("looks", "add", "Something quiet", "--on", "2026-12-09")
        self.assertEqual(code, 1, said)
        self.assertEqual(ts.book().record.refresh().events, [])


class Topics(Base):
    def setUp(self):
        super().setUp()
        ts.topic_log("new", "shed", project="proj")
        ts.topic_blocked("shed", "the paint dries", until="2026-12-08")

    def due(self):
        ts.look()
        return "shed" in "".join(self.timer())

    def test_a_session_that_began_before_the_day_gives_no_look(self):
        self.to(7, 10)
        self.session(A, "shed")
        self.ends()
        self.to(8)
        self.assertFalse(self.due())
        self.assertEqual([look for look in ts.looks_kept().values()], [])

    def test_one_that_was_unblocked_gives_none(self):
        ts.topic_log("blocked", "shed")
        self.to(8)
        self.assertFalse(self.due())

    def test_killed_at_any_write_the_look_is_still_there(self):
        self.to(8)
        real = record.Record.add

        def dies(rec, *events):
            raise KeyboardInterrupt

        def half(rec, *events):  # only the first line of the write reached the disk
            real(rec, events[0])
            raise KeyboardInterrupt
        for cut in (dies, half):
            with unittest.mock.patch.object(record.Record, "add", cut), self.assertRaises(KeyboardInterrupt):
                ts.blocks_over()
        ts.blocks_over()
        ts.blocks_over()
        self.assertEqual(len(ts.looks_kept()), 1)
        self.assertTrue(self.due())

    def test_a_private_topic_is_not_named(self):
        ts.topic_log("new", "quiet-thing", project="proj", hidden=True)
        ts.topic_blocked("quiet-thing", "a made-up reason", until="2026-12-08")
        self.to(8)
        ts.look()
        [text] = self.timer()
        self.assertIn("a private topic's wait is over", text)
        self.assertNotIn("quiet-thing", text)
        self.assertNotIn("made-up reason", text)
        self.assertNotIn("quiet-thing", self.looks())


class Errors(Base):
    def test_one_part_of_look_that_fails_does_not_stop_the_other(self):
        ts.topic_log("new", "shed", project="proj")
        ts.topic_blocked("shed", "the paint dries", until="2026-12-08")
        self.to(8)

        def broken():
            raise RuntimeError("made up")
        with unittest.mock.patch.object(ts, "look_at_sessions", broken), self.assertRaises(RuntimeError):
            ts.look()
        self.assertEqual(len(ts.looks_kept()), 1)

    def test_the_timer_goes_on_when_telling_fails(self):
        pictured = []
        with unittest.mock.patch.object(ts, "tell_looks", side_effect=RuntimeError("made up")), unittest.mock.patch.object(ts, "phone_views", lambda: pictured.append(1)), \
                unittest.mock.patch.object(ts, "dead_test_runs", lambda: None):
            code, said = self.run_("look", "--quick")
        self.assertEqual((code, pictured), (0, [1]), said)
        self.assertIn("looks", said)


    def test_a_send_that_may_have_been_typed_is_not_tried_each_minute(self):
        self.add("Is the test box still off?", "2026-12-07")
        ts.to_front_desk = self.real
        tries = []

        def send(address, text):
            tries.append(text)
            raise self.fails
        with unittest.mock.patch.object(ts.app, "terminals", lambda: [{"address": "t9", "labels": {ts.ROLE: "main"}}]), \
                unittest.mock.patch.object(ts.app, "runs_claude", lambda t: True), unittest.mock.patch.object(ts.app, "spot", lambda d: (d, 0)), \
                unittest.mock.patch.object(ts.app, "send", send):
            self.fails = ts.Stop("at a dialog")  # refused: surely not typed
            for minute in (1, 2):
                self.to(7, 9, minute)
                self.timer()
            self.assertEqual(len(tries), 2)
            self.fails = subprocess.TimeoutExpired("hc", 200)
            for minute in (3, 4, 30):
                self.to(7, 9, minute)
                self.timer()
            self.assertEqual(len(tries), 3)
            self.assertEqual(len(self.looks("--ids", "--for", DESK).split()), 1)  # the hook still points it out
            self.to(7, 10, 5)
            self.timer()
            self.assertEqual(len(tries), 4)

    def test_typed_but_not_written_down_it_is_not_typed_each_minute(self):
        self.add("Is the test box still off?", "2026-12-07")
        self.to(7)
        with unittest.mock.patch.object(ts.cmd_looks, "looks_told", side_effect=OSError("made up")), self.assertRaises(OSError):
            ts.tell_looks()
        self.to(7, 9, 2)
        self.assertEqual(self.timer(), [])
        self.to(7, 10, 5)
        self.assertEqual(len(self.timer()), 1)

    def test_a_line_with_a_day_no_clock_can_show_is_left_out(self):
        self.add("Is the test box still off?", "2026-12-07")
        for n, due in enumerate((-1e300, 1e300, float("nan"))):
            ts.book().add({**ts.dated_line(f"bad{n}", "add", words="Damaged", due=due)})
        self.to(7)
        self.assertNotIn("Damaged", self.looks())
        self.assertEqual(len(self.timer()), 1)

    def test_the_phones_page_does_not_wait_for_the_desk(self):
        order = []
        with unittest.mock.patch.object(ts, "tell_looks", lambda: order.append("desk")), unittest.mock.patch.object(ts, "phone_views", lambda: order.append("phone")), \
                unittest.mock.patch.object(ts, "dead_test_runs", lambda: None):
            self.run_("look", "--quick")
        self.assertEqual(order, ["phone", "desk"])


if __name__ == "__main__":
    unittest.main()
