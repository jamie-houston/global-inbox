"""Start waits its turn on a Mac without a server: who begins when, and what the others wait for. On made-up topics, notes and a made-up clock, with a stand-in
for Herdr and `claude`."""
import json
import os
import threading
import unittest
from unittest import mock

import test_start_at_once as base
from core import settings, starts
from test_steps import A, MIN, ts

PLAN = "# The story\n\n## Chunk 1: Build it\n\nDo it.\n"
# as in the mock-up: the topic, its project, what it waits for, has it a plan already?
FIVE = (("hours", "garden-shop", None, True), ("find", "garden-shop", None, True), ("print", "recipe-box", None, True), ("load", "reading-list", None, True),
        ("share", "recipe-box", "print", True))


class Turns(base.Alone):
    """The stand-ins of `Alone`, with five topics in three projects that each have their own code."""
    def setUp(self):
        super().setUp()
        self.code = {p: os.path.join(ts.VAULT, "code", p) for p in ("garden-shop", "recipe-box", "reading-list")}
        for p, code in self.code.items():
            os.makedirs(code)
            os.makedirs(f"{ts.VAULT}/areas/x/{p}/stories")
            ts.write(f"{ts.VAULT}/areas/x/{p}/{p}.md", f"---\ntype: project\narea: x\nstatus: active\ntodoist-label: {p}\n---\n")
        real = ts.topic_folders
        self.patch(ts, "topic_folders", lambda p: (f"{ts.VAULT}/areas/x/{p}", self.code[p]) if p in self.code else real(p))
        for name, project, on, planned in FIVE:
            self.make(name, project, planned)
            if on:
                ts.topic_blocked(name, "", on=on)
        ts.look(begins=True)

    def patch(self, *what):
        p = mock.patch.object(*what)
        p.start()
        self.addCleanup(p.stop)

    def make(self, name, project, planned=True):
        self.later(1)
        ts.topic_new(f"{name}: what it is", project)
        if planned:
            ts.write(f"{ts.VAULT}/areas/x/{project}/stories/1-{name}.md", PLAN)
            ts.topic_steps(name, f"1-{name}")
            ts.topic_step(name, "plan", "done")

    def press(self, *names):
        said = []
        for name in names:
            self.later(1)
            said.append(ts.topic_start(name))
        return said[-1]

    def begun(self):
        """The topics a session was started on, in order."""
        return [self.option(t["argv"], "--topic") for _, t in sorted(self.all.items())]

    def starts(self, name, folder, argv):
        self.all = getattr(self, "all", {})
        n = len(self.all) + 1
        self.all[n] = self.hidden[n] = {"address": f"h{n}", "argv": argv, "labels": {ts.app.STARTED: name}, "foreground": {"pid": n}, "status": {"state": "working"},
                                        "created_ms": ts.time.time() * 1000}
        return f"h{n}"

    def runs(self, name):
        """What Claude and the hook write once the session on it really runs; its id."""
        n = next(n for n, t in self.hidden.items() if self.option(t["argv"], "--topic") == name)
        argv, t = self.hidden[n]["argv"], ts.topics_work()[name]
        step = next((s["id"] for s in t["steps"] if not s["done"]), None)
        sid = self.option(argv, "--session-id")
        self.record(sid, {"project": t["project"], "role": argv[1], "from": "launch", "guard": True, "topic": name, **({"step": step} if step else {})})
        ts.write(f"{ts.app.SESSIONS}/{n}.json", json.dumps({"pid": n, "sessionId": sid, "cwd": "/"}))
        self.speaks(sid, "user", "go")
        return sid, n

    def over(self, name, left="nothing", **more):
        """Its session reports and sits idle; then a minute goes by, with a look."""
        sid, n = self.runs(name)
        self.says(sid, "Built", left=left, **more)
        self.is_now("idle", n)
        self.minute()
        return sid, n

    def minute(self, n=1):
        for _ in range(n):
            self.later(MIN)
            ts.look(begins=True)

    def line(self, name):
        t = self.at(name)
        return t["line"] if t.get("begins") else t["state"]

    def lines(self, *names):
        return [self.line(n) for n in names]


for _name in dir(base.Alone):  # those run in their own file
    if _name.startswith("test"):
        setattr(Turns, _name, None)


class Mockup(Turns):
    def test_five_pressed_two_work_and_the_rest_begin_by_themselves(self):
        """Done when 1."""
        self.press("hours", "find", "print", "load", "share")
        self.assertEqual(self.begun(), ["hours", "print"])
        self.assertEqual(self.lines("hours", "print"), ["works", "works"])
        self.assertEqual(self.line("load"), "when there is room: 2 work now")
        self.assertRegex(self.line("find"), r"^after .*: both change garden-shop$")
        self.assertRegex(self.line("share"), r"^after ")
        self.over("hours")
        self.assertEqual(self.begun(), ["hours", "print", "find"])
        self.over("print")
        self.assertEqual(self.begun(), ["hours", "print", "find", "load"])
        self.over("load")
        self.assertEqual(self.begun(), ["hours", "print", "find", "load", "share"])
        self.over("find"), self.over("share")
        self.assertEqual([self.at(n).get("begins") for n, *_ in FIVE], [None] * 5)
        self.assertEqual(len(self.all), 5)


class Page(Turns):
    def test_the_page_in_the_browser_gets_when_it_was_pressed_and_why_it_waits_and_no_button(self):
        self.press("hours", "find")
        ts.look(begins=True)
        rows = ts.record_topics.views(ts.glance(paged=True))
        row = next(r for r in rows.values() if r.get("title", "").startswith("Find"))
        self.assertTrue(row["begins"])
        self.assertRegex(row["line"], "both change garden-shop$")
        self.assertNotIn("start-off", json.dumps(row))


class Code(Turns):
    """Done when 2: two in one code never at work together."""
    def setUp(self):
        super().setUp()
        self.press("hours", "find")
        self.assertEqual(self.begun(), ["hours"])

    def test_while_the_first_asks_its_place_is_free_and_its_code_is_not(self):
        self.press("print", "load")
        self.assertEqual(self.line("load"), "when there is room: 2 work now")
        sid, n = self.runs("hours")
        self.be(sid)
        ts.ask("garden-shop", "Which colour?", topic="hours")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.is_now("idle", n)
        self.minute(3)
        self.assertEqual(self.begun(), ["hours", "print", "load"])
        self.assertRegex(self.line("find"), r"both change garden-shop\. That one waits for your answer$")

    def test_when_the_first_stops_with_something_left(self):
        self.over("hours", left="the other half", unfinished=True)
        self.minute(3)
        self.assertEqual(self.begun(), ["hours"])
        self.assertRegex(self.line("find"), r"\. That one stopped with something left$")

    def test_when_the_first_is_handed_off_until_it_goes_on_and_is_done(self):
        sid, n = self.runs("hours")
        self.is_now("idle", n)
        self.later(MIN), ts.look(begins=True)
        with mock.patch.object(ts.app, "send", lambda *a: None), mock.patch.object(ts.app, "state_of", lambda t: t["status"]["state"]):
            ts.topic_hand_off("hours")
        self.later(1)
        self.be(sid)
        ts.handed_off("Half is done, the other half is next.", None)
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.minute(3)
        self.assertEqual(self.begun(), ["hours"])
        self.assertRegex(self.line("find"), r"\. That one waits for Go on$")
        self.press("hours")  # Go on: at once
        self.assertEqual(self.begun(), ["hours", "hours"])
        self.minute()
        self.assertEqual(self.begun(), ["hours", "hours"])

    def test_the_same_folder_under_two_names(self):
        link = os.path.join(ts.VAULT, "code", "other-name")
        os.symlink(self.code["garden-shop"], link)
        self.code["reading-list"] = link
        self.press("load")
        self.assertEqual(self.begun(), ["hours"])
        self.assertRegex(self.line("load"), "both change garden-shop$")

    def test_one_that_makes_a_plan_changes_no_code(self):
        self.make("fence", "garden-shop", planned=False)
        self.press("fence")
        self.assertEqual(self.begun(), ["hours", "fence"])

    def test_one_that_cannot_go_holds_up_nobody_behind_it(self):
        self.press("print")
        self.assertEqual(self.begun(), ["hours", "print"])


class Once(Turns):
    """Done when 3: one session, however often and by whom it is pressed or looked at."""
    def test_pressed_twice_while_it_waits_it_keeps_its_first_place(self):
        self.press("hours", "find")
        first = self.at("find")["begins"]
        self.press("find")
        self.assertEqual((self.at("find")["begins"], self.begun()), (first, ["hours"]))
        self.over("hours")
        self.assertEqual(self.begun(), ["hours", "find"])

    def test_two_overviews_look_at_the_same_time(self):
        self.press("hours", "find")
        sid, n = self.runs("hours")
        self.says(sid, "Built", left="nothing")
        self.is_now("idle", n)
        self.later(MIN)
        seen, real = [], ts.its_turn

        def other(ident=None):  # the other one looks between this one's look and its start
            found = real(ident)
            if ident is None and not seen:
                seen.append(1)
                ts.begin_waiting()
            return found
        with mock.patch.object(ts, "its_turn", other):
            ts.look(begins=True)
        ts.look(begins=True)
        self.assertEqual((self.begun(), seen), (["hours", "find"], [1]))
        self.assertEqual(self.line("find"), "works")

    def test_two_at_the_very_same_moment(self):
        self.press("hours", "find", "print", "load")
        sid, n = self.runs("hours")
        self.says(sid, "Built", left="nothing")
        self.is_now("idle", n)
        with mock.patch.object(ts, "begin_waiting", lambda: None):
            self.minute()
        real, gate = self.starts, threading.Barrier(2)

        def slow(*a):
            threading.Event().wait(0.1)
            return real(*a)

        def look():
            gate.wait()
            ts.begin_waiting()
        with mock.patch.object(ts.app, "start_hidden", slow):
            both = [threading.Thread(target=look) for _ in range(2)]
            [t.start() for t in both], [t.join() for t in both]
        self.assertEqual(self.begun(), ["hours", "print", "find"])  # one place was free, and one took it
        self.assertEqual(self.line("load"), "when there is room: 2 work now")
        self.assertEqual(self.line("find"), "works")

    def test_a_press_while_the_look_starts_it(self):
        self.press("hours", "find")
        sid, n = self.runs("hours")
        self.says(sid, "Built", left="nothing")
        self.is_now("idle", n)
        self.later(MIN)
        pressed = ts.record_starts.waits(ts.topics_work()["find"])["id"]
        with mock.patch.object(ts, "begin_waiting", lambda: None):
            ts.look(begins=True)
        self.press("find")
        self.assertEqual(self.begun(), ["hours", "find"])
        with self.assertRaises(ts.Stop):
            ts.topic_start("find", waited=pressed)
        self.assertEqual(self.begun(), ["hours", "find"])


class Back(Turns):
    def test_taken_back_it_does_not_begin_and_waits_as_before(self):
        """Done when 4."""
        self.press("hours", "find", "print", "share")
        self.assertEqual(ts.main(["topic", "--off", "--", "start", "find"]), 0)
        self.assertEqual(ts.main(["topic", "--off", "--", "start", "share"]), 0)
        self.assertEqual(self.lines("find", "share"), ["planned", "blocked"])
        self.assertIsNone(self.at("find").get("begins"))
        self.over("hours")
        self.minute(3)
        self.assertEqual(self.begun(), ["hours", "print"])
        with self.assertRaises(ts.Stop):
            ts.topic_start_off("find")

    def test_a_session_takes_none_back(self):
        self.press("hours", "find")
        self.be(A)
        self.addCleanup(os.environ.pop, "CLAUDE_CODE_SESSION_ID", None)
        with self.assertRaises(ts.Stop):
            ts.topic_start_off("find")

    def test_done_ends_it(self):
        self.press("hours", "find")
        self.later(1)
        ts.topic_done("find")
        self.over("hours")
        self.assertEqual((self.begun(), self.line("find")), (["hours"], "done"))

    def test_finished_by_its_last_tick_it_does_not_begin(self):
        self.press("hours", "find")
        self.later(1)
        ts.topic_step("find", "1", "done")
        self.over("hours")
        self.assertEqual((self.begun(), self.line("find")), (["hours"], "done"))

    def test_put_off_ends_it_and_a_press_ends_that(self):
        self.press("hours", "find")
        self.later(1)
        ts.topic_blocked("find", "Put off", until="2099-01-01")
        self.assertEqual(self.line("find"), "blocked")
        self.press("find")
        self.assertRegex(self.line("find"), "both change garden-shop$")


class Shut(Turns):
    def test_nothing_begins_while_overview_is_shut_and_within_a_minute_after(self):
        """Done when 5: what a session's own command runs is no look of the person's."""
        self.press("hours", "find")
        sid, n = self.runs("hours")
        self.says(sid, "Built", left="nothing")
        self.is_now("idle", n)
        self.later(60 * MIN)
        self.be(A)
        ts.look(begins=True)
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertEqual(self.begun(), ["hours"])
        self.minute()
        self.assertEqual(self.begun(), ["hours", "find"])


    def test_only_overviews_own_minute_begins_one(self):
        """Not what the page in the browser reads, nor another command of the person's: "Not any more" would begin what it takes back."""
        self.press("hours", "find", "load")
        sid, n = self.runs("hours")
        self.says(sid, "Built", left="nothing")
        self.is_now("idle", n)
        self.later(10 * MIN)
        ts.look()
        ts.overview()
        self.assertEqual(ts.main(["projects-at-a-glance"]), 0)
        self.assertEqual(ts.main(["topic", "--off", "--", "start", "find"]), 0)
        self.assertEqual((self.begun(), self.line("find")), (["hours", "load"], "planned"))
        self.press("find")
        self.assertEqual(self.begun(), ["hours", "load", "find"])

    def test_overviews_minute_is_the_command_presses(self):
        self.press("hours", "find")
        sid, n = self.runs("hours")
        self.says(sid, "Built", left="nothing")
        self.is_now("idle", n)
        self.later(10 * MIN)
        self.assertEqual(ts.main(["presses"]), 0)
        self.assertEqual(self.begun(), ["hours", "find"])


class Server(Turns):
    def to_desk(self, mid, text, own=None, unsure=None):
        ts.note_passed(mid, "sent", bare=True)
        return "a1"

    def test_with_a_server_nothing_waits_and_nothing_is_written(self):
        """Done when 6."""
        with mock.patch.object(ts, "ALONE", False), mock.patch.object(ts, "to_front_desk", self.to_desk):
            before = json.dumps(ts.glance()["projects"], sort_keys=True)
            self.assertNotIn('"begins"', before)
            self.press("hours", "find")
            ts.look(begins=True)
            now = ts.glance()["projects"]
            self.assertEqual([t["line"] for p in now for t in p["topics"] if t["name"] in ("hours", "find")], ["Handed over to the front desk"] * 2)
            self.assertNotIn('"begins"', json.dumps(now))
        self.assertEqual(self.hidden, {})
        self.assertFalse([e for e in ts.topic_lines() if e["do"] == "start"])


    def test_one_that_waited_before_there_was_a_server_is_planned_again(self):
        self.press("hours", "find")
        self.assertTrue(self.at("find")["begins"])
        with mock.patch.object(ts, "ALONE", False):
            self.assertEqual((self.at("find").get("begins"), self.at("find")["state"]), (None, "planned"))


class Failed(Turns):
    def test_an_error_of_another_kind_is_said_once_too_and_holds_up_nobody(self):
        self.press("hours", "find", "print", "load")
        real = ts.topic_start

        def start(name, **k):
            if name == "find":
                raise OSError("words of its own")
            return real(name, **k)
        with mock.patch.object(ts, "topic_start", start):
            self.over("hours")
            self.minute(2)
        self.assertEqual(self.begun(), ["hours", "print", "load"])
        self.assertEqual(self.at("find")["line"], "It didn't begin: an error (OSError)")

    def test_a_time_out_does_not_show_the_message_that_was_sent(self):
        self.press("hours", "find")
        with mock.patch.object(ts.app, "start_hidden", side_effect=ts.subprocess.TimeoutExpired(["hc", "run", "the whole message"], 60)):
            self.over("hours")
        self.assertEqual(self.at("find")["line"], "It didn't begin: hc gave no answer in 60 seconds")

    def test_one_that_fails_needs_you_and_is_not_tried_again(self):
        self.press("hours", "find")
        with mock.patch.object(ts.app, "start_hidden", side_effect=ts.Stop("no terminal")) as tried:
            self.over("hours")
            self.minute(3)
        self.assertEqual(tried.call_count, 1)
        t = self.at("find")
        self.assertEqual((t["state"], t["line"]), ("needs", "It didn't begin: no terminal"))
        self.assertTrue(t["failed"])
        self.press("find")
        self.assertEqual(self.begun(), ["hours", "find"])

    def test_private_since_the_press(self):
        self.press("hours", "find")
        real = ts.topics_work

        def work(*a, **k):
            kept = real(*a, **k)
            kept["find"]["private"] = True
            return kept
        with mock.patch.object(ts, "topics_work", work):
            self.over("hours")
        self.minute()
        self.assertEqual(self.begun(), ["hours"])
        self.assertRegex(self.at("find")["line"], "^It didn't begin: this topic is private")


class Number(Turns):
    def sets(self, n):
        self.patch(settings, "at_once", lambda usual: n)

    def test_one_at_a_time(self):
        self.sets(1)
        self.press("hours", "print")
        self.assertEqual((self.begun(), self.line("print")), (["hours"], "when there is room: 1 works now"))

    def test_at_nine_only_the_code_counts(self):
        self.sets(starts.NO_LIMIT)
        self.press("hours", "find", "print", "load")
        self.assertEqual(self.begun(), ["hours", "print", "load"])


class Devin(Turns):
    def setUp(self):
        super().setUp()
        real = settings.get
        self.patch(settings, "get", lambda name, *a: "devin" if name == "session_agent" else real(name, *a))

    def test_its_start_holds_place_and_code_for_five_minutes(self):
        self.press("hours", "find")
        self.assertEqual((len(self.opened), self.line("hours")), (1, "works"))
        with self.assertRaises(ts.Stop):
            ts.topic_start("hours")
        self.minute(4)
        self.assertEqual(len(self.opened), 1)
        self.minute(2)
        self.assertEqual(len(self.opened), 2)


class GoesOn(Turns):
    """A plan's own session that goes on to its one chunk after the yes."""
    def setUp(self):
        super().setUp()
        self.make("fence", "garden-shop", planned=False)
        self.press("fence")
        self.sid, self.n = self.runs("fence")
        ts.write(f"{ts.VAULT}/areas/x/garden-shop/stories/1-fence.md", PLAN)
        self.later(1)
        self.be(self.sid)
        self.key = ts.ask_plan("garden-shop", "Plan is ready", ["one"], "1-fence")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def joins(self):
        self.later(1)
        self.be(self.sid)
        try:
            return ts.topic_enter("fence", step="1")
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def yes(self):
        self.later(1)
        self.answers()

    def test_it_goes_on_when_the_code_is_free(self):
        self.yes()
        self.assertNotIn("not yet", self.joins())
        self.press("hours")
        self.assertEqual(self.begun(), ["fence"])
        self.assertRegex(self.line("hours"), "both change garden-shop")

    def test_else_its_chunk_begins_by_itself_later(self):
        self.press("hours")
        self.yes()
        self.assertIn("not yet", self.joins())
        self.says(self.sid, "The plan", left="nothing")
        self.is_now("idle", self.n)
        self.minute(2)
        self.assertRegex(self.line("fence"), "both change garden-shop$")
        self.over("hours")
        self.minute()
        self.assertEqual(self.begun(), ["fence", "hours", "fence"])
        self.assertEqual(self.all[3]["argv"][1], "impl")

    def test_of_a_plan_with_more_chunks_none_begins_by_itself(self):
        self.press("hours")
        self.yes()
        ts.write(f"{ts.VAULT}/areas/x/garden-shop/stories/1-fence.md", PLAN + "\n## Chunk 2: Paint it\n\nDo it.\n")
        ts.topic_steps("fence", "1-fence")
        with self.assertRaises(ts.Stop):
            self.joins()
        self.assertIsNone(self.at("fence").get("begins"))

    def test_a_start_in_the_same_code_waits_for_the_look_and_the_line(self):
        self.yes()
        real, held = ts.goes_on, []

        def looks(*a):
            with ts.lock_file("topics.lock") as f:
                try:
                    ts.fcntl.flock(f, ts.fcntl.LOCK_EX | ts.fcntl.LOCK_NB)
                except BlockingIOError:
                    held.append(True)
            return real(*a)
        with mock.patch.object(ts, "goes_on", looks):
            self.joins()
        self.assertEqual(held, [True])

    def test_without_the_yes_it_is_refused(self):
        self.press("hours")
        with self.assertRaises(ts.Stop):
            self.joins()
        self.assertIsNone(self.at("fence").get("begins"))


if __name__ == "__main__":
    unittest.main()
