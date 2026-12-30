"""Devin beside Claude: what is read of its sessions, who counts as a session, and how one is started. A made-up home and database: no Devin."""
import importlib.machinery
import importlib.util
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from paths import ROOT
import practice_lock

practice_lock.require()
sys.path[1:1] = [ROOT, f"{ROOT}/tools"]
import sessions  # noqa: E402
from adapters import person  # noqa: E402

HOOK = f"{ROOT}/bin/session-start-hook"
CLAUDE_SID = "11111111-1111-4111-8111-111111111111"


def load(name, path):
    loader = importlib.machinery.SourceFileLoader(name, path)
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(name, loader))
    loader.exec_module(module)
    return module


launch = load("launch_devin", f"{ROOT}/skills/project/bin/launch")


class Home(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        env = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(env)))
        for name in [k for k in os.environ if k.startswith(("CLAUDE", "DEVIN", "CHISEL", "AI_AGENT", "GI_"))]:
            del os.environ[name]
        os.environ.update(HOME=self.home, XDG_DATA_HOME=f"{self.home}/data", GI_CONFIG=f"{self.home}/config")
        os.makedirs(f"{self.home}/config")
        os.makedirs(f"{self.home}/data/devin/cli/session_locks")
        self.settings()

    def settings(self, **what):
        with open(f"{self.home}/config/settings.json", "w") as f:
            json.dump(what, f)


class Words(Home):
    def database(self, messages, chain, sid="copper-college"):
        db = sqlite3.connect(f"{self.home}/data/devin/cli/sessions.db")
        with db:
            db.execute("CREATE TABLE sessions (id TEXT, working_directory TEXT, title TEXT, hidden INTEGER, last_activity_at INTEGER, main_chain_id INTEGER)")
            db.execute("CREATE TABLE message_nodes (row_id INTEGER PRIMARY KEY, session_id TEXT, node_id INTEGER, parent_node_id INTEGER, chat_message TEXT, created_at INTEGER)")
            db.execute("INSERT INTO sessions VALUES (?, '/work', 'A title', 0, 1800000000, ?)", (sid, chain))
            for node, parent, message in messages:
                db.execute("INSERT INTO message_nodes (session_id, node_id, parent_node_id, chat_message, created_at) VALUES (?, ?, ?, ?, 1800000000)",
                           (sid, node, parent, json.dumps(message)))
        db.close()
        return f"devin:{sid}"

    def talk(self):
        typed = lambda text: {"role": "user", "content": text, "metadata": {"is_user_input": True}}
        answer = lambda text, why="stop": {"role": "assistant", "content": text, "metadata": {"finish_reason": why}}
        edit = {"role": "assistant", "content": "", "tool_calls": [{"name": "edit", "arguments": {"file_path": "/notes/areas/a.md", "new_string": "[slug]"}}]}
        return self.database([(0, None, {"role": "system", "content": "rules"}), (1, 0, typed("paint the gate")), (2, 1, edit),
                              (3, 2, answer("Painted.")), (4, 1, answer("A branch that was dropped."))], chain=3)

    def test_the_conversation_is_read_back_from_its_last_message(self):
        path = self.talk()
        self.assertEqual(sessions.history("copper-college"), path)
        facts = sessions.read_session(path, "/notes", "me")
        self.assertEqual((facts["sid"], facts["cwd"], facts["title"], facts["typed"], facts["edited"], facts["empty"]),
                         ("copper-college", "/work", "A title", ["own"], ["areas/a.md"], False))
        self.assertEqual(sessions.heard(path, 0, "paint the gate")[:2], (True, "Painted."))
        self.assertEqual(sessions.heard(path, sessions.spot("copper-college")[1], "paint the gate"), (False, None, None))
        self.assertEqual([given["file_path"] for given, _ in sessions.edits(path, {"[slug]"})], ["/notes/areas/a.md"])

    def test_a_database_that_cant_be_read_is_said_and_stops_nothing(self):
        self.assertIsNone(sessions.trouble())  # none at all: somebody without Devin
        with open(f"{self.home}/data/devin/cli/sessions.db", "w") as f:
            f.write("not a database" * 100)
        self.assertIn("can't be read", sessions.trouble())
        self.assertEqual((sessions.devin.histories(), sessions.history("copper-college")), ([], None))

    def test_a_lock_file_left_behind_is_not_a_session(self):
        with open(f"{self.home}/data/devin/cli/session_locks/copper-college.lock", "w") as f:
            f.write(str(os.getpid()))  # alive, and not a devin
        self.assertEqual(sessions.devin.processes(sessions.alive), [])
        with mock.patch.object(sessions.devin, "process", return_value=(1, "/opt/homebrew/bin/devin")):
            self.assertEqual(sessions.devin.processes(sessions.alive), [("copper-college", os.getpid(), None)])
        two = {os.getpid(): (7, "/x/devin"), 7: (1, "/x/devin")}  # with a window: the lock's holder is a second one
        with mock.patch.object(sessions.devin, "process", two.get):
            self.assertEqual(sessions.devin.processes(sessions.alive), [("copper-college", 7, None)])

    def test_the_count_of_refused_calls_leaves_devins_sessions_out(self):
        self.talk()
        os.environ["TASK_SESSION_STATE"] = f"{self.home}/state"
        self.assertEqual(list(load("count_refused_devin", f"{ROOT}/tools/count_refused.py").calls()), [])

    def test_what_counts_as_an_id(self):
        self.assertTrue(sessions.is_id("copper-college") and sessions.is_id(CLAUDE_SID))
        self.assertFalse(sessions.is_id("../x") or sessions.is_id("Copper College"))


class Person(Home):
    def test_a_devin_session_is_never_the_person(self):
        with mock.patch("sys.stdin.isatty", return_value=True):
            self.assertTrue(person.typed() and person.alone())
            for name, value in (("AI_AGENT", "devin_1_agent"), ("CHISEL_SESSION_DB", "x"), ("DEVIN_TRACEPARENT", "x"), ("DEVIN_PROJECT_DIR", "x")):
                with mock.patch.dict(os.environ, {name: value}):
                    self.assertEqual((person.typed(), person.alone(), person.place(), person.devin()), (False, False, "session", True), name)

    def test_claude_started_from_devin_is_claude(self):
        os.environ.update(DEVIN_TRACEPARENT="x", CLAUDECODE="1", AI_AGENT="claude-code_2_agent")
        self.assertEqual((person.devin(), person.inside()), (False, True))


    def test_a_devin_session_presses_no_job(self):
        press = lambda **env: subprocess.run([sys.executable, f"{ROOT}/bin/gi", "jobs", "--json", "--press", "sorting", "run"], text=True, capture_output=True,
                                             env={**os.environ, "GI_STATE": f"{self.home}/gi", **env}).stdout
        self.assertNotIn("Only you", press())
        self.assertIn("Only you", press(DEVIN_TRACEPARENT="x"))

    def test_a_press_from_the_phone_is_the_persons_also_when_devins_command_takes_it_in(self):
        asks = """import runpy, sys
ts = runpy.run_path(sys.argv[1], run_name="ts")
before = ts["any_session"]()
with ts["as_owner"]():
    print(before, ts["any_session"](), end=" ")
print(ts["any_session"]())"""
        r = subprocess.run([sys.executable, "-c", asks, f"{ROOT}/bin/task-session"], text=True, capture_output=True,
                           env={**os.environ, "AI_AGENT": "devin_1_agent", "CHISEL_SESSION_DB": "x", "TASK_SESSION_STATE": f"{self.home}/state"})
        self.assertEqual(r.stdout.split(), ["True", "False", "True"], r.stderr)


class Start(Home):
    def start(self, kind, *args, env=None):
        with mock.patch("os.execvpe") as run, mock.patch.object(launch, "labels", return_value=set()):
            with mock.patch.dict(os.environ, env or {}):
                launch.main([kind, *args])
        _, argv, given = run.call_args[0]
        return argv, given

    def test_without_the_setting_it_is_claude(self):
        self.assertEqual(self.start("task", "--session-id", CLAUDE_SID, "--", "go")[0][0], "claude")

    def test_with_devin_set_only_the_message_goes(self):
        self.settings(session_agent="devin")
        argv, env = self.start("impl", "--session-id", CLAUDE_SID, "--permission-mode", "auto", "--", "go",
                               env={"CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": CLAUDE_SID, "AI_AGENT": "claude-code"})
        self.assertEqual(argv, ["devin", "--", "go"])
        self.assertEqual([k for k in env if k.startswith(("CLAUDE", "AI_AGENT"))], [])
        self.assertEqual((env["GI_ROLE"], env["GI_PROJECT"]), ("impl", "none"))

    def test_a_reopened_session_keeps_its_ai(self):
        self.assertEqual(self.start("task", "--resume", "copper-college", "--", "news")[0], ["devin", "--resume", "copper-college", "--", "news"])
        self.settings(session_agent="devin")
        self.assertEqual(self.start("task", "--resume", CLAUDE_SID)[0][0], "claude")

    def test_what_stays_claude(self):
        self.settings(session_agent="devin")
        for args in (("desk",), ("unattended",), ("task", "--agent", "claude")):
            self.assertEqual(self.start(*args)[0][0], "claude", args)

    def test_no_devin_session_is_started_that_may_open_private_notes(self):
        for args in (("--agent", "devin"), ("--resume", "copper-college")):
            with self.assertRaisesRegex(SystemExit, "--agent claude"):
                self.start("task", "--private", *args)
        self.settings(session_agent="devin")
        with self.assertRaisesRegex(SystemExit, "--agent claude"):
            self.start("task", "--private")
        self.assertEqual(self.start("task", "--private", "--agent", "claude")[1]["GI_PRIVATE"], "1")

    def test_a_misspelt_setting_starts_nothing(self):
        self.settings(session_agent="devon")
        with self.assertRaisesRegex(SystemExit, "session_agent"):
            self.start("task")


class Hook(Home):
    def fire(self, sid, env):
        r = subprocess.run([sys.executable, HOOK, "--guard"], input=json.dumps({"session_id": sid, "source": "startup"}), text=True,
                           capture_output=True, env={**os.environ, "TASK_SESSION_STATE": f"{self.home}/state", "GI_PROJECT": "alpha", **env})
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(f"{self.home}/state/sessions.json") as f:
            return r.stdout, json.load(f)[sid]

    def test_devin_gets_its_words_as_json_and_is_never_guarded(self):
        out, record = self.fire("copper-college", {"DEVIN_PROJECT_DIR": self.home, "GI_PRIVATE": "1"})
        self.assertIn("private/", json.loads(out)["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn("guard", record)
        os.makedirs(f"{self.home}/.local/bin")
        with open(f"{self.home}/.local/bin/private-guard", "w") as f:
            f.write("#!/bin/sh\n")
        os.chmod(f"{self.home}/.local/bin/private-guard", 0o755)
        self.assertNotIn("guard", self.fire("south-walker", {"DEVIN_PROJECT_DIR": self.home})[1])
        self.assertIs(self.fire(CLAUDE_SID, {})[1].get("guard"), True)  # as before for Claude


if __name__ == "__main__":
    unittest.main()
