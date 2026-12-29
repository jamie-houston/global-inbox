"""`task-session` on a Mac with no server, beside one that has one: what leaves the Mac, and what is said.
Overview itself is test_alone.mjs."""
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from paths import ROOT, SETTINGS
import practice_lock

practice_lock.require()

BOARD = {"columns": {"backlog": [], "todo": [{"id": "t7", "title": "Oil the gate", "topics": [], "area": "home", "source": "todoist", "description": ""}], "doing": [], "waiting": [], "done": []},
         "facets": {"areas": ["home"], "projects": [], "topics": [], "contexts": []}, "today": "2030-01-01", "notes": {}}
ON_A_TASK = (["start", "t7"], ["open", "t7"], ["continue", "t7"], ["pause", "t7"], ["link", "t7"], ["leftoff", "t7", "half done"], ["find", "gate"], ["doing", "t7"],
             ["done", "t7"], ["not-now", "t7"], ["set", "t7", "priority", "1"], ["waiting", "t7", "2099-01-01"], ["unattended", "t7"], ["request", "t7", "done"],
             ["captured", "7", "paint"], ["talk-task", "t7", "hm"], ["discuss", "abc"])


class Alone(unittest.TestCase):
    def home(self, settings, ssh="exit 255"):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.realpath(d.name)
        self.put(".config/gi/settings.json", settings if isinstance(settings, str) else json.dumps(settings))
        for vault in ("Documents/mynotes", "notes"):
            self.put(f"{vault}/areas/work/paint/paint.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: paint\n---\n")
            self.put(f"{vault}/areas/work/paint/paint inbox.md", "## FOR JORDY\n\n## FROM JORDY\n")
        for name in ("ssh", "curl", "open", "claude", "hc"):
            self.put(f"bin/{name}", f'#!/bin/sh\necho "{name} $*" >> "{self.dir}/calls"\n{ssh if name == "ssh" else "exit 1"}\n')
            os.chmod(f"{self.dir}/bin/{name}", 0o755)
        self.put("board.json", json.dumps(BOARD))

    def put(self, path, text):
        os.makedirs(os.path.dirname(f"{self.dir}/{path}"), exist_ok=True)
        with open(f"{self.dir}/{path}", "w") as f:
            f.write(text)

    def run_it(self, *args):
        env = {"HOME": self.dir, "PATH": f"{self.dir}/bin:/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
        r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", *args], capture_output=True, text=True, env=env, timeout=60, cwd=self.dir, stdin=subprocess.DEVNULL)
        self.assertNotIn("Traceback", r.stderr)
        return r.returncode, r.stdout, r.stderr

    def each(self, commands):
        """[(command, what it gave)], four at a time: they only read, or refuse."""
        with ThreadPoolExecutor(4) as pool:
            return list(zip(commands, pool.map(lambda args: self.run_it(*args), commands)))

    def calls(self):
        if not os.path.exists(f"{self.dir}/calls"):
            return []
        with open(f"{self.dir}/calls") as f:
            return f.read().splitlines()

    def test_what_is_about_a_task_says_there_is_no_list_and_calls_nobody(self):
        self.home({})
        for args, got in self.each(ON_A_TASK):
            with self.subTest(args=args):
                self.assertEqual(got, (1, "", "task-session: no task list on this Mac\n"))
        self.assertEqual(self.calls(), [])

    def test_what_overview_reads_is_empty_and_silent(self):
        for settings in ({}, {"vault": "~/notes", "repos_folder": "~/src"}, {"vault": "~/notes"}):
            self.home(settings)
            for args, (code, out, err) in self.each((["board"], ["board", "--area", "home"], ["cards"], ["questions"], ["topics", "--json"], ["projects"], ["projects-at-a-glance", "--json"], ["projects-at-a-glance"],
                         ["messages"], ["mail"], ["presses"], ["room"], ["looked"], ["answers"])):
                with self.subTest(settings=settings, args=args):
                    self.assertEqual((code, err), (0, ""))
                    self.assertNotRegex(out, r"(?i)hermes|todoist can")
            seen = json.loads(self.run_it("projects-at-a-glance", "--json")[1])
            self.assertEqual((seen["tasks_as_of"], seen["cards_error"], seen["cards"]["front_desk"]["needs"]), (None, None, 0))
            self.assertEqual([c for c in self.calls() if not c.startswith("hc ")], [])

    def test_a_folder_that_is_named_and_cant_be_used_is_still_named(self):
        self.home({"vault": "notes"})
        code, out, err = self.run_it("cards")
        self.assertEqual(code, 1)
        self.assertIn("no `vault` in ", err)

    def test_with_a_server_the_same_goes_to_it_as_before(self):
        self.home(SETTINGS, f'case "$*" in *board*) cat "$HOME/board.json";; esac')
        self.assertEqual([t["id"] for t in json.loads(self.run_it("board")[1])["columns"]["todo"]], ["t7"])
        self.assertEqual(self.run_it("done", "t7")[0], 0)
        self.assertEqual(self.run_it("looked")[0], 0)
        self.assertEqual(self.run_it("set", "t7", "priority", "1")[0], 0)
        self.assertEqual(self.run_it("snooze", "t:t7", "day")[0], 0)
        ran = [c.split("hermes@hub.invalid python3 /home/hermes/.hermes/scripts/")[1] for c in self.calls() if c.startswith("ssh ")]
        self.assertEqual([r for r in ran if r != "what-now.py board"][:3], ["what-now.py done t7", "what-now.py --looked", "todoist-ops.py priority t7 1 --via claude"])
        self.assertRegex(ran[-1], r"""^todoist-ops\.py snoozes '\[\["t7", \d+, \d+\]\]' --via claude$""")
        self.assertIn("what-now.py board", ran)
        self.assertIn("https://box.invalid:8444/#paint:", self.run_it("ask", "paint", "--yesno", "Blue?")[1])

    def test_a_server_that_does_not_answer_or_a_broken_file_is_never_a_quiet_zero(self):
        self.home(SETTINGS)
        code, out, err = self.run_it("board")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("ssh", err)
        seen = json.loads(self.run_it("projects-at-a-glance", "--json")[1])
        self.assertEqual((seen["cards"], seen["cards_error"], seen["tasks_as_of"]), (None, "Todoist can't be reached", "never"))
        for text in ("", "{not json", "[]", '{"page": "https://box.invalid:8444"}', '{"server": {}}', '{"store": null}'):
            with self.subTest(text=text):
                self.home(text)
                code, out, err = self.run_it("board")
                self.assertEqual((code, out), (1, ""))
                self.assertRegex(err, r"no `(vault|server\.hosts)` in ")

    def test_a_launcher_that_cannot_run_is_named_before_anything_starts(self):
        for given, said in (("~/bin/gone", "/bin/gone"), ("bin/mine", "bin/mine"), ("~/bin", "/bin"), ("~/notes/plain", "/notes/plain"), (["x"], "['x']")):
            with self.subTest(given=given):
                self.home({"vault": "~/notes", "launcher": given})
                self.put("bin/mine", "#!/bin/sh\n")
                self.put("notes/plain", "no program")
                code, out, err = self.run_it("begin", "paint")
                self.assertEqual((code, out), (1, ""))
                self.assertRegex(err, r"^task-session: `launcher` in .*settings\.json is .*" + re.escape(said) + ", which can't be run")
                self.assertEqual(self.calls(), [])
        os.chmod(f"{self.dir}/bin/mine", 0o755)
        self.put(".config/gi/settings.json", json.dumps({"vault": "~/notes", "launcher": "~/bin/mine"}))
        self.put("bin/herdr-app", f'#!/bin/sh\necho "$*" >> "{self.dir}/calls"\nexit 1\n')
        os.chmod(f"{self.dir}/bin/herdr-app", 0o755)
        self.assertNotIn("launcher", self.run_it("begin", "paint")[2])
        self.assertIn(f"{self.dir}/bin/mine", " ".join(self.calls()))


class Decisions(Alone):
    def test_looking_writing_down_and_taking_need_no_server(self):
        """For a session with nothing but a vault."""
        self.home({"vault": "~/notes"})
        sid = "11111111-1111-1111-1111-111111111111"
        self.put(".local/state/task-session/sessions.json", json.dumps({sid: {"project": "paint", "guard": True, "started": "2026-01-01T00:00:00+0000"}}))
        plain, self.sid = self.run_it, {"CLAUDE_CODE_SESSION_ID": sid}
        real = subprocess.run
        with mock.patch.object(subprocess, "run", lambda *a, env, **k: real(*a, env={**env, **self.sid}, **k)):
            code, out, err = plain("ask", "paint", "Which colour is the gate?")
            self.assertEqual((code, out), (1, ""))
            self.assertIn("Not asked yet", err)
            code, out, err = plain("ask", "paint", "Which colour is the gate?", "--slug", "gate", "--looked", "the notes")
            self.assertEqual((code, err), (0, ""))
            self.assertEqual(plain("answer", "paint:gate", "blue")[0], 0)
            self.assertIn("isn't written down", plain("took", "paint:gate")[2])
            self.assertEqual(plain("decide", "paint", "The gate is blue", "--under", "Colours", "--from", "paint:gate")[::2], (0, ""))
            self.assertEqual(plain("took", "paint:gate"), (0, "1 dealt with\n", ""))
            m, = json.loads(plain("messages")[1])["messages"]
            self.assertEqual(m["state"], "dealt")
            self.assertIn("The gate is blue", m["says"])
            self.assertIn("notes/areas/work/paint/decisions.md", plain("decided", "paint", "--start")[1])
            self.assertIn("The gate is blue", plain("ask", "paint", "What colour has the gate?")[2])
        self.assertFalse([c for c in self.calls() if c.startswith(("ssh", "curl"))])


class Launch(unittest.TestCase):
    def test_only_without_a_server_a_session_has_the_persons_own_settings_file(self):
        """Elsewhere it gets a copy made now. That goes with a folder of skills, and on a Mac without a server Claude Code asked at each start if that one is trusted."""
        loader = importlib.machinery.SourceFileLoader("launch", f"{ROOT}/skills/project/bin/launch")
        launch = importlib.util.module_from_spec(importlib.util.spec_from_loader("launch", loader))
        loader.exec_module(launch)
        with tempfile.TemporaryDirectory() as d:
            os.makedirs(f"{d}/skills")
            with open(f"{d}/settings.json", "w") as f:
                f.write("{}")
            for name, text in (("one", '{"vault": "~/n", "server": {}}'), ("hub", '{"hub": 1}'), ("broken", '{"vault":'), ("empty", ""), ("none", None), ("alone", '{"vault": "~/n"}')):
                os.makedirs(f"{d}/{name}")
                if text is not None:
                    with open(f"{d}/{name}/settings.json", "w") as f:
                        f.write(text)
                env = {"CLAUDE_CONFIG_DIR": d, "TMPDIR": d, "GI_SKILLS_HOME": f"{d}/skills-home"}
                with self.subTest(name), mock.patch.dict(os.environ, {"GI_CONFIG": f"{d}/{name}"}):
                    for kind in ("plan", "impl", "hand"):
                        given = [a for a in launch.pin([], env, kind=kind) if a.startswith("--")]
                        self.assertEqual(given, [] if name == "alone" else ["--settings", "--setting-sources", "--add-dir"])
                    self.assertIn("--settings", launch.pin([], env, kind="answer"))  # it reads only: always shut in


if __name__ == "__main__":
    unittest.main()
