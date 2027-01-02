"""Lookups that start by themselves: the timer's turn with a pretend agent and a made-up clock. No launchd: what
`alone_mac` would ask of it is kept in a list."""
import json
import os
import plistlib
import pty
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path[:0] = [HERE, f"{HERE}/tests"]
import paths  # noqa: E402,F401
import practice_lock  # noqa: E402
import test_gi  # noqa: E402
import adapters  # noqa: E402
from adapters import alone_mac  # noqa: E402
from core import alone  # noqa: E402
from core.record import Record  # noqa: E402
from core.routes import Routes  # noqa: E402
from core.worker import Worker  # noqa: E402

practice_lock.require()

FOUND = 'job("end", "done", "Looked it up.")'
CANT = 'job("end", "cant", "Nothing to find.")'


class Turns(unittest.TestCase):
    for name in ("write", "git", "agent", "call", "gi", "json", "task", "end_workers", "set", "setUp"):
        locals()[name] = getattr(test_gi.Loop, name)

    def turn(self, fences=0, tried=(0, "pretend passed."), on=True, build="1", day=None, also="", code=0):
        """One turn of the timer, `gi alone run`, in a process of its own with `gi fences` and `gi try` made up. What they were asked."""
        program = f"""import sys; sys.path.insert(0, {HERE!r}); sys.argv = ['gi', 'alone', 'run']
import core.alone as a, adapters.alone_mac as m, adapters.person as p
def ask(program, *args):
    print('ASKED', args[0])
    return ({fences}, '') if args[0] == 'fences' else {tried!r}
a.ask, m.is_on, p.inside = ask, lambda: {on}, lambda: False
if {day!r}: a.today = lambda: {day!r}
{also}
import importlib.machinery as l, importlib.util as u
g = l.SourceFileLoader('gi', {HERE!r} + '/bin/gi'); g.exec_module(u.module_from_spec(u.spec_from_loader('gi', g)))"""
        r = subprocess.run([sys.executable, "-c", program], capture_output=True, text=True, env=dict(self.env, GI_PRETEND_BUILD=build), timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return [x.split()[1] for x in r.stdout.splitlines() if x.startswith("ASKED ")]

    def look_up(self, text="What is a made-up thing"):
        return self.gi("add", text, "--lookup").split()[0]

    def events(self):
        path = f"{self.home}/state/record.jsonl"
        with open(path) as f:
            return [json.loads(x) for x in f]

    def started(self):
        return [e["task"] for e in self.events() if e["ev"] == "started"]

    def test_a_lookup_comes_back_as_a_card_and_a_code_task_is_never_taken(self):
        self.agent(FOUND)
        self.gi("add", "Change the code", "--repo", "made-up")
        self.look_up()
        self.assertEqual(self.turn(), ["fences", "try"])
        self.assertEqual(self.started(), ["t2"])
        card, = self.json("questions")
        self.assertEqual((card["kind"], card["task"]), ("finished", "t2"))
        self.assertEqual([e["by"] for e in self.events() if e["ev"] == "worker"], ["timer"])

    def test_off_or_with_nothing_ready_it_writes_nothing(self):
        self.agent(FOUND)
        self.gi("add", "Change the code", "--repo", "made-up")
        before = len(self.events())
        self.assertEqual(self.turn(), [])
        self.look_up()
        self.assertEqual(self.turn(on=False), [])
        self.assertEqual(len(self.events()), before + len(self.events()[before:]))
        self.assertEqual(self.started(), [])
        self.assertNotIn("worker", [e["ev"] for e in self.events()])

    def test_a_question_doesnt_hold_the_turn_and_the_answer_goes_on_at_the_next(self):
        self.agent('job("ask", "Which one?") if "Which one" not in task else job("end", "done", "That one.")')
        self.look_up()
        self.turn()  # it would never end if it waited for the answer
        self.gi("answer", "1", "the first")
        self.assertEqual(self.turn(), [])  # the fences were tried today
        self.assertEqual(self.started(), ["t1", "t1"])

    def test_the_sixth_run_of_a_day_doesnt_start_and_the_next_day_it_does(self):
        self.agent(FOUND)
        for i in range(6):
            self.look_up(f"Made-up thing {i}")
        self.turn()  # three a turn, as `gi run`
        self.turn()
        self.turn()
        self.assertEqual(self.started(), ["t1", "t2", "t3", "t4", "t5"])
        self.turn(day=time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400)))
        self.assertEqual(self.started()[-1], "t6")

    def test_a_failed_fence_starts_nothing_and_says_so_once(self):
        self.agent(FOUND)
        self.look_up()
        self.assertEqual(self.turn(fences=1), ["fences"])
        self.assertEqual(self.turn(fences=1), [])
        self.assertEqual(self.started(), [])
        card, = self.json("questions")
        self.assertEqual(card["kind"], "alert")
        self.assertIn("fences", card["text"])
        self.gi("answer", str(card["number"]), "ok")  # any answer closes it, and no agent gets it
        self.assertEqual([t["id"] for t in self.json("queue")], ["t1"])

    def test_claude_is_tried_again_only_after_an_update_and_no_room_says_nothing(self):
        self.agent(FOUND)
        self.look_up()
        self.assertEqual(self.turn(tried=(1, "It can't run now, so this says nothing about it."), build="1"), ["fences", "try"])
        self.assertEqual((self.started(), self.json("questions")), ([], []))
        self.assertEqual(self.turn(build="1"), ["fences", "try"])
        self.look_up("Another")
        self.assertEqual(self.turn(build="1"), [])
        self.look_up("A third")
        self.assertEqual(self.turn(tried=(1, "didn't pass"), build="2"), ["fences", "try"])
        self.assertEqual(self.started(), ["t1", "t2"])

    def test_signed_out_starts_nothing_and_a_card_says_so(self):
        self.agent(FOUND)
        self.look_up()
        self.turn()  # the day's fences were tried: signed out is still asked
        self.look_up("Another")
        out = "import adapters.agent_pretend as ag; ag.signed_out = lambda: True"
        self.assertEqual(self.turn(also=out), [])
        self.assertEqual(self.turn(also=out), [])
        self.assertEqual(self.started(), ["t1"])
        alert, = [c for c in self.json("questions") if c["kind"] == "alert"]
        self.assertIn("signed out", alert["text"])
        tomorrow = time.strftime("%Y-%m-%d", time.localtime(time.time() + 86400))
        self.turn(also=out, day=tomorrow)
        self.assertEqual([c["kind"] for c in self.json("questions")].count("alert"), 1)  # still one
        self.gi("close", "t2")
        self.look_up("A third")
        self.turn(day=time.strftime("%Y-%m-%d", time.localtime(time.time() + 2 * 86400)))  # signed in again
        self.assertNotIn("alert", [c["kind"] for c in self.json("questions")])

    def test_claude_is_signed_out_only_where_it_says_so_itself(self):
        from adapters import agent_claude
        for printed, code, out in (('{"loggedIn": false}', 1, True), ('{"loggedIn": true}', 0, False), ("error: unknown command", 1, False), ("[]", 0, False)):
            with mock.patch.object(agent_claude.subprocess, "run", return_value=subprocess.CompletedProcess([], code, printed, "")):
                self.assertIs(agent_claude.signed_out(), out, printed)
        for failed in (subprocess.TimeoutExpired("claude", 30), FileNotFoundError()):
            with mock.patch.object(agent_claude.subprocess, "run", side_effect=failed):
                self.assertIs(agent_claude.signed_out(), False)

    def test_two_cants_in_a_row_stop_the_day_with_a_card(self):
        self.agent(CANT)
        for i in range(3):
            self.look_up(f"Made-up thing {i}")
        self.turn()
        self.assertEqual(self.started(), ["t1", "t2"])
        self.assertEqual([c["kind"] for c in self.json("questions")], ["cant", "cant", "alert"])
        self.assertEqual(self.turn(), [])
        self.assertEqual(self.started(), ["t1", "t2"])

    def test_a_fence_that_cant_be_made_starts_nothing_and_a_card_says_so(self):
        self.agent(FOUND)
        self.look_up()
        blind = f"sys.path.insert(1, {HERE!r} + '/tools')\nfrom adapters import fence_mac as f\ndef no(): raise f.Blind\nf.check = no"
        self.assertEqual(self.turn(also=blind), [])
        self.assertEqual(self.started(), [])
        card, = self.json("questions")
        self.assertIn("fences", card["text"])

    def test_a_run_that_dies_halfway_counts_and_its_task_goes_back(self):
        self.agent("import os, signal; os.kill(os.getppid(), signal.SIGKILL)")
        self.look_up()
        for _ in range(5):
            self.turn(code=-9)
        self.turn()
        self.assertEqual(self.started(), ["t1"] * 5)
        self.assertEqual(self.json("questions"), [])

    def test_two_turns_at_once_start_it_once(self):
        self.agent("import time; time.sleep(2); " + FOUND)
        self.look_up()
        with ThreadPoolExecutor(2) as pool:
            list(pool.map(lambda _: self.turn(), range(2)))
        self.assertEqual(self.started(), ["t1"])
        self.assertEqual(len(self.json("questions")), 1)

    def test_a_card_still_open_the_next_day_isnt_doubled(self):
        self.agent(FOUND)
        self.look_up()
        self.turn(fences=1)
        self.assertEqual(self.turn(fences=1, day="2099-01-02"), ["fences"])
        self.assertEqual(len(self.json("questions")), 1)
        self.assertEqual(self.started(), [])

    def test_a_turn_beside_a_gi_run_that_just_began_ends_quietly(self):
        self.agent(FOUND)
        self.look_up()
        # free at the first look, taken at the next: the person's own `gi run` began while the turn read the list
        taken = "import core.worker as w\nreal, n = w.lock, []\ndef lock(*a):\n    n.append(1)\n    return real(*a) if len(n) == 1 else None\nw.lock = lock"
        self.assertEqual(self.turn(also=taken), [])
        self.assertEqual(self.started(), [])

    def test_a_list_read_before_a_long_check_is_read_again(self):
        self.agent(FOUND)
        self.look_up()
        record, old = Record(f"{self.home}/state", "mac"), []

        class Slow(Worker):
            waits = False

            def unread(self, task):
                return bool(old)

            def go_on(self, name):
                old.append(name)  # the check took minutes: what was read is too old to start by
                return True

        settings = {"me": "robin", "agent": "pretend", "repos": {}}
        with mock.patch.dict(os.environ, self.env):
            Slow(record, Routes(None, self.home), settings, None, adapters.agent, None, lambda text: None).go()
        self.assertEqual((old, self.started()), (["t1"], []))

    def test_a_card_that_couldnt_be_written_doesnt_stop_the_day_in_silence(self):
        self.look_up()
        record = Record(f"{self.home}/state", "mac")
        with mock.patch.object(record, "add", side_effect=OSError), self.assertRaises(OSError):
            alone.stop(record, Routes(None, self.home), "robin", alone.FENCES)
        self.assertNotIn("stopped", alone.read(record.folder))


class Switch(unittest.TestCase):
    for name in ("write", "git", "agent", "call", "gi", "json", "task", "end_workers", "set", "setUp"):
        locals()[name] = getattr(test_gi.Loop, name)

    def test_a_session_cant_turn_it_on_and_it_is_off_until_someone_does(self):
        self.assertIn("Off", self.gi("alone"))
        self.assertIn("only you turn this on", self.gi("alone", "on", code=1))
        self.env["CLAUDECODE"] = "1"
        self.assertIn("only you turn this on", self.gi("alone", "on", code=1))
        self.assertIn("timer's own command", self.gi("alone", "run", code=1))
        self.assertFalse(os.path.exists(f"{self.home}/Library/LaunchAgents"))

    def test_no_agent_turns_it_on_from_a_terminal_either_and_a_person_does(self):
        os.makedirs(f"{self.home}/bin")
        os.makedirs(f"{self.home}/.local/bin")
        self.write(".local/bin/gi", "")
        self.write("bin/launchctl", '#!/bin/sh\necho "$1" >> "$HOME/asked"\n')
        os.chmod(f"{self.home}/bin/launchctl", 0o755)
        plist = f"{self.home}/Library/LaunchAgents/com.global-inbox.lookups.plist"

        def typed(**marks):
            ours, theirs = pty.openpty()
            try:
                return subprocess.run([sys.executable, f"{HERE}/bin/gi", "alone", "on"], stdin=theirs, capture_output=True, text=True, timeout=60,
                                      env={**self.env, "PATH": f"{self.home}/bin:{self.env['PATH']}", **marks})
            finally:
                os.close(ours)
                os.close(theirs)

        for mark in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "CURSOR_AGENT", "ANTIGRAVITY_CONVERSATION_ID", "GI_JOB", "DEVIN_PROJECT_DIR"):
            with self.subTest(mark):
                self.assertRegex(typed(**{mark: "1"}).stderr, "only you turn this on|this is a person's command")
                self.assertFalse(os.path.exists(plist) or os.path.exists(f"{self.home}/asked"))
        self.assertIn("On. Every 15 minutes", typed().stdout)
        self.assertTrue(os.path.exists(plist))

    def test_the_timer_is_there_only_while_it_is_on(self):
        asked = []
        done = lambda *a: asked.append(a[0]) or subprocess.CompletedProcess(a, 0, "", "")
        os.makedirs(f"{self.home}/.local/bin")
        self.write(".local/bin/gi", "")
        with mock.patch.dict(os.environ, {"HOME": self.home}), mock.patch.object(alone_mac, "launchctl", done):
            alone_mac.on(f"{self.home}/alone.log")
            with open(alone_mac.path(), "rb") as f:
                plist = plistlib.load(f)
            self.assertEqual((plist["StartInterval"], plist["ProgramArguments"][1:]), (900, [f"{self.home}/.local/bin/gi", "alone", "run"]))
            self.assertTrue(alone_mac.is_on())
            alone_mac.off()
            self.assertFalse(alone_mac.is_on())
        self.assertEqual(asked, ["bootout", "enable", "bootstrap", "bootout"])


if __name__ == "__main__":
    unittest.main()
