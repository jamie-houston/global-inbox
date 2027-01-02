"""When there is room: what is handed over, when its look begins, the run that only reads, how it ends,
and what the topic says. On a made-up vault and clock, with a stand-in for `claude`."""
import datetime
import json
import os
import subprocess
import sys
import time
import unittest
from unittest import mock

from paths import ROOT, task_session, stand_in
import test_say
from test_steps import A, B, C, DAY, MIN, ts

HOUR = 60 * MIN
SAYS = "The desk reads 40 KB at its start, half of it old logs (front-desk.md).\n\nRESULT: Half of what the desk reads is old\nLEFT: choose what goes\nPROPOSE: Move the old logs out. The desk starts in half the time."

# Stands for `launch room -p …`
FAKE = '''#!{python}
import json, os, sys, time
here = os.path.dirname(os.path.abspath(__file__))
with open(here + "/calls.jsonl", "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd(), "env": sorted(os.environ)}}) + "\\n")
how = json.load(open(here + "/how.json"))
print(json.dumps({{"type": "system", "subtype": "init", "session_id": "run-1", "tools": how.get("tools", ["Glob", "Grep", "Read"]), "mcp_servers": [], "apiKeySource": "none"}}), flush=True)
if how.get("limits"):
    print(json.dumps({{"type": "rate_limit_event", "rate_limit_info": how["limits"]}}), flush=True)
for words in how.get("words", []):
    print(json.dumps({{"type": "assistant", "message": {{"content": [{{"type": "text", "text": words}}]}}}}), flush=True)
time.sleep(how.get("sleep", 0))
if how.get("die"):
    sys.exit(1)
end = {{"type": "result", "subtype": how.get("subtype", "success"), "is_error": how.get("error", False), "session_id": "run-1", "total_cost_usd": how.get("usd", 1.25)}}
print(json.dumps({{**end, **({{}} if how.get("error") else {{"result": how.get("reply", {says!r})}})}}))
'''


class Room(test_say.Talk):
    def setUp(self):
        super().setUp()
        # tomorrow at eight, so that hours added in a test don't fall on the next day by chance
        eight = (datetime.datetime.now() + datetime.timedelta(days=1)).replace(hour=8, minute=0, second=0, microsecond=0).timestamp()
        ts.time.time = lambda: eight
        for where, name in ((ts.cmd_room, "LIMITS"), (ts, "ROOM_MOST"), (ts, "ROOM_BUDGET")):
            self.addCleanup(setattr, where, name, getattr(where, name))
        ts.write(ts.LAUNCH, FAKE.format(python=sys.executable, says=SAYS))
        os.chmod(ts.LAUNCH, 0o755)
        ts.cmd_room.LIMITS = f"{self.root}/limits.json"
        self.used(10)
        self.record("run-1", {"project": "none", "role": "room", "from": "launch", "guard": True})
        for name, what in (("fully", lambda: True), ("awake", ts.contextlib.nullcontext)):
            p = mock.patch.object(ts.awake_mac, name, what)
            p.start()
            self.addCleanup(p.stop)
        self.began = []
        before = ts.subprocess.Popen

        def start(argv, **kw):  # the look of its own is noted here and made by `ends_look`, in this process
            if argv[2:3] == ["room-run"]:
                self.began.append(argv[3])
                return mock.Mock(pid=os.getpid())
            return before(argv, **kw)
        p = mock.patch.object(ts.subprocess, "Popen", start)
        p.start()
        self.addCleanup(p.stop)
        ts.topic_new("Desk: Why does the desk start slowly?", "proj")

    def used(self, percent, ends=2 * HOUR, at=0):
        now = ts.time.time()
        ts.write(ts.cmd_room.LIMITS, json.dumps({"fiveHour": {"usedPercentage": percent, "resetsAt": now + ends}, "fetchedAtMs": (now - at) * 1000}))

    def minute(self, seconds=MIN):
        """The minute's check of the Overview tab, with the limit read just now."""
        self.later(seconds)
        self.used(10)
        return ts.room()

    def hands(self, name="desk"):
        self.later(1)
        return ts.main(["topic", "--", "room", name])

    def step_ends(self, step="1", sid=A, pid=1):
        self.begins(sid, step=step, pid=pid)
        self.says(sid, left="nothing")
        self.closed(pid)

    def ends_look(self, **how):
        self.does(**how)
        self.later(1)
        ts.room_run(self.began[-1])

    def at_work(self, sid, pid):
        self.begins(sid, step="2", pid=pid)

    def row(self, name="desk"):
        ts.look()
        return next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"] if t["name"] == name)


class When(Room):
    """Criterion 15, on a made-up clock."""

    def test_nothing_starts_before_a_topic_is_handed_over(self):
        self.planned()
        self.step_ends()
        with mock.patch.object(ts, "look", side_effect=AssertionError("it looked")):
            self.assertEqual(self.minute(10 * DAY), "nothing waits")
        self.assertEqual(self.began, [])

    def test_after_a_planned_step_ended_and_not_beside_one(self):
        self.planned()
        self.at_work(B, 2)
        self.hands()
        self.assertIn("a session is at work", self.minute())
        self.step_ends("1", A, 1)
        self.assertIn("a session is at work", self.minute(10 * MIN))
        self.says(B, left="nothing")
        self.closed(2)
        self.assertIn("no planned step has ended", self.minute())  # who starts the next step is given five minutes to
        self.assertEqual(self.minute(5 * MIN), "a look began: desk")
        self.assertEqual(self.began, ["desk"])

    def test_a_step_that_ended_before_it_was_handed_over_starts_nothing(self):
        self.planned()
        self.step_ends()
        self.hands()
        self.assertIn("no planned step has ended", self.minute(DAY))

    def test_after_seven_days_at_the_first_quiet_quarter_of_an_hour(self):
        self.hands()
        self.assertIn("nothing starts", self.minute(7 * DAY - 5 * MIN))
        self.speaks(C, "user", "hello")  # A session on no topic, at work just now
        self.assertIn("nothing starts", self.minute(10 * MIN))
        self.assertEqual(self.minute(6 * MIN), "a look began: desk")

    def test_never_two_at_once_and_never_a_third_in_a_day(self):
        for name in ("oven", "shelf"):
            ts.topic_new(f"{name}: x", "proj")
        self.planned()
        for name in ("desk", "oven", "shelf"):
            self.hands(name)
        self.step_ends("1")
        self.assertEqual(self.minute(6 * MIN), "a look began: desk")
        self.step_ends("2", B, 2)
        self.assertIn("another look is running", self.minute(6 * MIN))
        self.assertRaises(ts.Stop, ts.topic_room, "oven", now=True)
        self.ends_look(reply="Nothing.\nRESULT: Fine\nLEFT: nothing")
        self.assertEqual(self.minute(), "a look began: oven")
        self.ends_look(reply="Nothing.\nRESULT: Fine\nLEFT: nothing")
        self.step_ends("release", C, 3)
        self.assertIn("2 looks today", self.minute(6 * MIN))
        self.assertRaises(ts.Stop, ts.topic_room, "shelf", now=True)
        self.assertEqual(self.minute(DAY), "a look began: shelf")  # the step that ended still makes room for one
        self.assertEqual(self.began, ["desk", "oven", "shelf"])

    def test_one_step_that_ended_makes_room_for_one_look(self):
        ts.topic_new("oven: x", "proj")
        self.planned()
        self.hands()
        self.hands("oven")
        self.step_ends()
        self.minute(6 * MIN)
        self.ends_look(reply="RESULT: Fine\nLEFT: nothing")
        self.assertIn("no planned step has ended", self.minute(HOUR))

    def ready(self):
        self.planned()
        self.hands()
        self.step_ends()
        self.later(6 * MIN)

    def test_the_five_hour_limit(self):
        self.ready()
        self.used(50)
        self.assertIn("50% of the five-hour limit", ts.room())
        self.assertRaises(ts.Stop, ts.topic_room, "desk", now=True)
        for bad in ("", "{}", '{"fiveHour": {"usedPercentage": "x"}}', '{"fiveHour": null}'):
            ts.write(ts.cmd_room.LIMITS, bad)
            self.assertIn("can't be told", ts.room(), bad)
        self.used(float("nan"))
        self.assertIn("nothing starts", ts.room())
        os.remove(ts.cmd_room.LIMITS)
        self.assertIn("can't be told", ts.room())
        self.used(10, at=HOUR)  # A session in a terminal has worked since that number
        self.assertIn("can't be told", ts.room())
        self.used(90, ends=-MIN)  # that window is over
        self.assertEqual(ts.room(), "a look began: desk")

    def test_not_while_the_mac_is_only_half_awake_nor_with_the_switch_off(self):
        self.ready()
        self.used(10)
        with mock.patch.object(ts.awake_mac, "fully", lambda: False):
            self.assertIn("isn't fully awake", ts.room())
        ts.write(f"{ts.STATE}/{ts.cmd_room.ROOM_OFF}", "")
        self.assertEqual(ts.room(), "looks are switched off")
        self.assertRaises(ts.Stop, ts.topic_room, "desk", now=True)
        os.remove(f"{ts.STATE}/{ts.cmd_room.ROOM_OFF}")
        self.assertEqual(ts.room(), "a look began: desk")

    def test_gi_at_work_is_not_quiet(self):
        self.hands()
        self.later(8 * DAY)
        self.used(10)
        with mock.patch.object(ts, "gi_has", lambda: {"t1"}):
            self.assertIn("nothing starts", ts.room())
        self.assertEqual(ts.room(), "a look began: desk")

    def test_two_reports_unread_for_a_week_hold_the_next_and_the_topic_says_so(self):
        ts.topic_new("oven: x", "proj")
        ts.topic_new("shelf: x", "proj")
        for name in ("desk", "oven"):
            self.hands(name)
            self.assertEqual(self.minute(8 * DAY), f"a look began: {name}")
            self.ends_look(reply="RESULT: Fine\nLEFT: nothing")
        self.hands("shelf")
        self.assertIn("haven't been read", self.minute(8 * DAY))
        self.assertIn("not before you have read the last two reports", self.row("shelf")["line"])
        ts.topic_seen("oven")
        self.assertNotIn("read", self.row("shelf")["line"])
        self.assertEqual(self.minute(), "a look began: shelf")

    def test_a_session_only_hears_what_would_start(self):
        self.ready()
        self.used(10)
        self.be(A)
        self.assertEqual((ts.room(), self.began), ("desk would be looked at", []))
        for args in (["desk"], ["--now", "--", "room", "desk"]):
            self.assertRaises(ts.Stop, ts.topic_room, "desk", now="--now" in args)


    def test_a_session_that_may_open_private_notes_is_not_jordy_either(self):
        self.ready()
        self.used(10)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": C, "GI_PRIVATE": "1"}):
            self.assertEqual((ts.room(), self.began), ("desk would be looked at", []))
            self.assertRaises(ts.Stop, ts.topic_room, "search")
            self.assertRaises(ts.Stop, ts.topic_room, "desk", now=True)

    def test_a_clock_that_goes_back_starts_nothing_and_says_no_odd_number(self):
        self.ready()
        self.later(-3 * DAY)
        self.used(10)
        self.assertIn("nothing starts", ts.room())
        self.assertEqual(self.stands("desk")[1], "Starts by itself when there is room · handed over today")


class Shut(Room):
    def test_with_overview_shut_nothing_starts_and_it_says_how_long_it_waits(self):
        """Criterion 19: only the tab runs `room`. The timer's look, and any other command, starts nothing."""
        self.planned()
        self.hands()
        self.step_ends()
        self.assertEqual(self.stands("desk"), ("planned", "Starts by itself when there is room · handed over today"))
        self.later(DAY)
        for args in (["look"], ["topics"], ["projects-at-a-glance", "--json"], ["presses"]):
            self.assertEqual(ts.main(args), 0)
        self.assertEqual((self.began, self.stands("desk")[1]), ([], "Starts by itself when there is room · waits 1 day"))
        self.later(2 * DAY)
        self.assertEqual(self.stands("desk")[1], "Starts by itself when there is room · waits 3 days")
        self.assertEqual(task_session().count("begin_look("), 3)  # it, Start it now, and `room`


class Look(Room):
    def look(self, **how):
        self.hands()
        self.later(1)
        ts.main(["topic", "--now", "--", "room", "desk"])
        self.ends_look(**how)

    def test_the_run_may_only_read_on_the_plan_with_five_dollars(self):
        """Criterion 17, the flags; what `launch` makes of the settings is in the next one, and a real run is in the story."""
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up"}):
            self.look()
        (call,) = self.calls()
        argv = call["argv"]
        self.assertEqual(argv[0], "room")
        for flag in ("-p", "--tools=Glob,Grep,Read", "--strict-mcp-config", "--disable-slash-commands"):
            self.assertIn(flag, argv)
        self.assertEqual((argv[argv.index("--permission-mode") + 1], argv[argv.index("--max-budget-usd") + 1]), ("dontAsk", "5"))
        self.assertNotIn("ANTHROPIC_API_KEY", call["env"])
        self.assertEqual(call["cwd"], os.path.realpath(f"{ts.VAULT}/areas/x/proj"))
        self.assertIn("Why does the desk start slowly?", argv[-1])

    def test_its_settings_keep_the_guard_and_allow_nothing(self):
        config = f"{self.root}/config"
        rule, hook = "Read(//made-up/mynotes/private/**)", {"PreToolUse": [{"hooks": [{"type": "command", "command": "private-guard"}]}]}
        os.makedirs(config)
        ts.write(f"{config}/settings.json", json.dumps({"permissions": {"allow": ["Bash", "Read(//Users/made-up/**)"], "deny": [rule]}, "hooks": hook}))
        env = {"CLAUDE_CONFIG_DIR": config, "TMPDIR": self.root, "GI_SKILLS_HOME": f"{self.root}/skills-home"}
        argv = self.launch.pin([], env, kind="room")
        got = json.loads(ts.read(argv[argv.index("--settings") + 1]))
        self.assertEqual((got["permissions"], got["hooks"]), ({"deny": [rule, "Read(**/.env)", "Read(**/.env.*)"]}, hook))
        self.assertEqual((argv[argv.index("--setting-sources") + 1], "--add-dir" in argv), ("", False))
        command = self.launch.command("room", ["-p", "--", "x"], {})[0]
        self.assertEqual(command[1:6], ["--disallowedTools=Agent", "--model", "sonnet", "--effort", "medium"])

    def test_one_with_more_than_reading_is_stopped_and_not_started_again(self):
        self.look(tools=["Read", "Bash"], sleep=30)
        self.assertEqual(self.stands("desk"), ("stopped", "The run wasn't shut to reading on the plan's login, so it was stopped."))
        self.assertEqual(self.minute(9 * DAY), "nothing waits")

    def test_what_the_run_itself_says_of_the_limit_stops_it_too(self):
        at = lambda used, **more: {"status": "allowed", "unifiedWindows": {"five_hour": {"utilization": used}}, **more}
        for limits, words in ((at(0.5), "50% of the five-hour limit"), (at(0.1, isUsingOverage=True), "would have cost money"), (at(0.1, status="rejected"), "would have cost money")):
            self.look(limits=limits, sleep=30)
            self.assertEqual(self.stands("desk")[0], "stopped")
            self.assertIn(words, self.stands("desk")[1])
            self.later(DAY)
        self.look(limits=at(0.49))
        self.assertEqual(self.stands("desk")[0], "needs")

    def test_its_last_words_are_the_report_and_what_it_proposes_is_a_question(self):
        self.look()
        came = self.row()["page"]["came"][-1]
        self.assertEqual((came["text"], came["left"]), ("Half of what the desk reads is old", "choose what goes"))
        report = [m for m in ts.book().log() if m["kind"] == "report"][-1]
        self.assertEqual(report["text"], "The desk reads 40 KB at its start, half of it old logs (front-desk.md).")
        (q,) = ts.open_questions()
        self.assertEqual((q["choices"], q["topic"], q["project"]), (["Make a plan", "Leave it"], "desk", "proj"))
        self.assertIn("Move the old logs out", q["text"])
        self.assertFalse(ts.shut(q["card"]))
        self.assertEqual(self.stands("desk")[0], "needs")
        self.assertEqual(ts.waiting_reports(), [])  # the desk isn't woken for it
        self.assertEqual(self.minute(9 * DAY), "nothing waits")

    def test_leave_it_leaves_nothing_to_do_and_make_a_plan_waits_for_the_desk(self):
        for words, waits in (("Leave it", []), ("Make a plan", ["Make a plan"])):
            self.look()
            self.later(1)
            ts.answer(ts.open_questions()[0]["key"], words)
            self.assertEqual([q["answer"] for q in ts.for_the_desk()], waits)
            self.assertEqual(self.stands("desk")[0], "stopped" if waits else "planned")

    def test_nothing_proposed_asks_nothing(self):
        self.look(reply="All is well.\n**RESULT:** It is fast enough\n**LEFT:** nothing")
        self.assertEqual((ts.open_questions(), self.stands("desk")), ([], ("planned", "It was looked at, and nothing is left to do")))

    def test_at_its_limit_it_says_so_keeps_what_it_had_and_is_not_started_again(self):
        """Criterion 16."""
        self.look(subtype="error_max_budget_usd", error=True, usd=5.07, words=["I read the first file.", "The logs are old."])
        self.assertEqual(self.stands("desk"), ("stopped", "Stopped at $5, not finished"))
        self.assertEqual([m["text"] for m in ts.book().log() if m["kind"] == "report"], ["I read the first file.\n\nThe logs are old."])
        self.assertEqual(self.row()["page"]["came"][-1]["text"], "Stopped at $5, not finished")
        self.assertEqual(ts.open_questions(), [])
        self.assertEqual(self.minute(9 * DAY), "nothing waits")
        self.hands()  # Jordy may
        self.assertEqual(self.stands("desk")[0], "planned")

    def test_one_that_takes_too_long_keeps_what_it_had(self):
        ts.ROOM_MOST = 1
        self.look(sleep=30, words=["Half of it."])
        self.assertEqual(self.stands("desk")[0], "stopped")
        self.assertIn("not finished", self.stands("desk")[1])
        self.assertEqual([m["text"] for m in ts.book().log() if m["kind"] == "report"], ["Half of it."])

    def test_one_that_was_killed_says_so_and_holds_nobody_up(self):
        self.hands()
        ts.topic_room("desk", now=True)
        self.assertEqual((self.stands("desk")[0], self.row()["room"]), ("works", "runs"))
        ts.app.alive = lambda pid: False
        self.assertEqual(self.stands("desk"), ("stopped", "The look ended without a report"))
        self.assertEqual(self.minute(9 * DAY), "nothing waits")
        self.hands()
        self.assertIn("a look began", ts.topic_room("desk", now=True))

    def test_one_that_breaks_off_keeps_what_it_had_said_and_its_cost(self):
        self.look(subtype="error_during_execution", error=True, usd=3.2, words=["Half of it."])
        self.assertEqual(self.stands("desk"), ("stopped", "The run ended without an answer (error_during_execution)."))
        self.assertEqual([m["text"] for m in ts.book().log() if m["kind"] == "report"], ["Half of it."])
        self.assertEqual([(e["how"], e["usd"]) for e in ts.topic_lines() if e.get("is") == "over"], [("failed", 3.2)])
        self.later(DAY)
        self.look(limits={"status": "rejected"}, words=["Not reached."])
        self.assertIn("would have cost money", self.stands("desk")[1])
        self.assertEqual(len([m for m in ts.book().log() if m["kind"] == "report"]), 1)  # nothing was said by then

    def test_a_question_that_cannot_be_filed_does_not_lose_the_report(self):
        with stand_in(ts, "cmd_cards", "new_question", side_effect=OSError("made up")):
            self.look()
        (report,) = [m for m in ts.book().log() if m["kind"] == "report"]
        self.assertIn("It proposes: Move the old logs out.", report["text"])
        self.assertEqual(ts.topic_lines()[-1]["how"], "done")

    def test_a_setting_that_is_missing_is_said(self):
        with stand_in(ts, "cmd_say", "answer_claude", side_effect=SystemExit("no `repos_folder` in settings.json")):
            self.look()
        self.assertEqual(self.stands("desk"), ("stopped", "no `repos_folder` in settings.json"))

    def test_while_the_claude_of_a_killed_look_goes_on_no_other_begins(self):
        """Seen in a real run: `claude` reads on to its end when the process that started it is killed."""
        self.hands()
        with ts.lock_file(ts.ROOM_LOCK) as held:
            ts.fcntl.flock(held, ts.fcntl.LOCK_EX)
            claude = subprocess.Popen(["/bin/sleep", "60"], pass_fds=(held.fileno(),))
        self.addCleanup(claude.wait)
        self.addCleanup(claude.kill)
        with self.assertRaisesRegex(ts.Stop, "another look is running"):
            ts.topic_room("desk", now=True)
        self.assertEqual((self.began, self.stands("desk")[0]), ([], "planned"))
        claude.kill()
        claude.wait()
        self.assertEqual(ts.topic_room("desk", now=True), "a look began: desk")

    def test_the_run_holds_the_lock_for_as_long_as_it_lives(self):
        self.does(sleep=1)
        free = []

        def when_started(argv, **kw):
            run = start(argv, **kw)
            if argv[0] == ts.LAUNCH:
                held.close()  # only the run has it now
                with ts.lock_file(ts.ROOM_LOCK) as f:
                    try:
                        ts.fcntl.flock(f, ts.fcntl.LOCK_EX | ts.fcntl.LOCK_NB)
                        free.append(True)
                    except BlockingIOError:
                        free.append(False)
            return run
        start, held = ts.subprocess.Popen, open(f"{ts.STATE}/{ts.ROOM_LOCK}", "a")
        ts.fcntl.flock(held, ts.fcntl.LOCK_EX)
        with mock.patch.object(ts.subprocess, "Popen", when_started):
            ts.answer_claude("x", self.root, None, None, (), "room", (held.fileno(),))
        self.assertEqual(free, [False])

    def test_a_process_number_taken_by_another_program_does_not_keep_it_at_work(self):
        self.hands()
        ts.topic_room("desk", now=True)  # and its number is alive all along
        self.later(2 * DAY)
        self.assertEqual(self.stands("desk"), ("stopped", "The look ended without a report"))
        self.hands()
        self.assertEqual(self.stands("desk")[0], "planned")

    def test_a_session_after_one_that_was_killed_counts(self):
        self.hands()
        ts.topic_room("desk", now=True)
        self.later(2 * DAY)
        self.begins(A, topic="desk")
        self.says(A, left="half")
        self.closed()
        self.assertEqual(self.stands("desk"), ("planned", "half"))

    def test_words_that_name_a_private_note_stay_on_the_mac(self):
        self.look(reply="It is in private/diary.\nRESULT: It is in private/diary\nLEFT: nothing\nPROPOSE: Move private/diary")
        self.assertTrue([m for m in ts.book().log() if m["kind"] == "report"][-1]["private"])
        self.assertTrue(ts.shut(ts.open_questions()[0]["card"]))
        self.assertNotIn("diary", ts.read(f"{ts.book().record.folder}/record.jsonl"))

    def test_its_process_does_nothing_unless_the_record_says_it_is_the_one(self):
        self.hands()
        ts.room_run("desk")
        self.assertEqual(self.calls(), [])


class Hand(Room):
    def test_the_box_makes_a_topic_and_the_page_has_the_two_buttons(self):
        self.assertEqual(ts.main(["topic", "--project", "proj", "--", "room", "Why is the shed cold?: Why is the shed cold?"]), 0)
        row = self.row("why-is-the-shed-cold")
        self.assertEqual((row["room"], row["state"], row["title"]), ("waits", "planned", "Why is the shed cold?"))
        self.assertEqual(ts.main(["topic", "--off", "--", "room", row["name"]]), 0)
        self.assertNotIn("room", self.row(row["name"]))
        self.assertEqual(self.stands(row["name"])[0], "idea")

    def test_the_box_takes_the_name_of_one_that_is_there(self):
        self.assertEqual(ts.main(["topic", "--project", "proj", "--", "room", "Desk: Desk"]), 0)
        self.assertEqual(self.row()["room"], "waits")

    def test_what_is_refused(self):
        ts.topic_log("new", "secret", title="Secret", about="x", project="proj", hidden=True)
        ts.topic_new("Loose: x")
        self.begins(A, topic="desk")
        for name in ("secret", "loose", "desk"):
            self.assertRaises(ts.Stop, ts.topic_room, name)
        self.assertRaises(ts.Stop, ts.topic_room, "search", off=True)
        self.assertRaises(ts.Stop, ts.topic_room, "search", now=True)

    def test_a_session_that_begins_on_it_takes_it_over(self):
        self.hands()
        self.begins(A, topic="desk")
        self.says(A, left="half")
        self.closed()
        self.assertNotIn("room", self.row())
        self.assertEqual(self.minute(9 * DAY), "nothing starts: nothing waits")

    def test_start_it_now_not_beside_a_session_nor_on_one_that_is_done(self):
        self.hands()
        self.begins(A, topic="desk")
        self.assertRaises(ts.Stop, ts.topic_room, "desk", now=True)
        ts.topic_new("oven: x", "proj")
        self.hands("oven")
        self.later(1)
        ts.main(["topic", "--", "done", "oven"])
        self.assertRaises(ts.Stop, ts.topic_room, "oven", now=True)
        self.assertEqual(self.began, [])

    def test_put_off_it_waits_until_then(self):
        self.hands()
        ts.topic_blocked("desk", "Put off")
        self.assertIn("nothing waits", self.minute(9 * DAY))
        ts.topic_unblock("desk")
        self.assertEqual(self.minute(), "a look began: desk")


if __name__ == "__main__":
    unittest.main()
