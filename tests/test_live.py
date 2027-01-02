"""`global-inbox live`: a made repo with a join of one branch, a folder for the public repo, and stand-ins for the installed
`global-inbox`, `hc` and `task-session`, which write down what they were asked. Nothing live is touched."""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()

# the pass that a whole run would have written, by the made repo's own code, of the copy such a run makes
PASS = """import runpy, shutil, subprocess, sys, tempfile
g = runpy.run_path(sys.argv[1] + "/bin/global-inbox")
with tempfile.TemporaryDirectory() as tried:
    g["one_run"].copy_of(sys.argv[3], tried + "/copy")
    g["one_run"].write_passed(g["one_run"].fingerprint(tried + "/copy", shutil.which("node")), tried + "/copy", sys.argv[1], 1, 1)
"""


class Live(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.command = f"{self.home}/repo/bin/global-inbox"
        self.repo, self.join = f"{self.home}/repo", f"{self.home}/repo-wt/join-made-up"
        os.makedirs(f"{self.repo}/core")
        os.makedirs(f"{self.repo}/bin")
        os.makedirs(f"{self.repo}/tools")
        shutil.copy(f"{ROOT}/bin/global-inbox", f"{self.repo}/bin/global-inbox")
        shutil.copy(f"{ROOT}/core/settings.py", f"{self.repo}/core/settings.py")
        for name in ("practice_lock.py", "shapes.py", "practice_hermes.py", "one_run.py", "github_run.py", "rehearse.py", "at_home.py"):
            shutil.copy(f"{ROOT}/tools/{name}", f"{self.repo}/tools/{name}")
        if os.path.exists(f"{ROOT}/tools/at_home.json"):
            shutil.copy(f"{ROOT}/tools/at_home.json", f"{self.repo}/tools/at_home.json")
        self.write(f"{self.home}/.config/gi/settings.json", json.dumps({"repo": self.repo, "server": {"hosts": ["made-up"]}}))
        self.write(f"{self.repo}/bin/task-session", "#!/usr/bin/env python3\nimport os, sys\nhome = os.environ['HOME']\n"
                   "if sys.argv[1] == 'main':\n    sys.exit(print(open(home + '/desk').read()))\nopen(home + '/said', 'a').write(sys.argv[2] + '\\n')\n")
        self.write(f"{self.home}/desk", "the front desk is t1 (this session)")
        # `then-mac`: what the stand-in does at `install mac` before it says anything; `code`: what it ends with when its check is broken
        self.write(f"{self.home}/.local/bin/global-inbox", '#!/bin/sh\necho "$1 $2" >> "$HOME/did"\n[ ! -f "$HOME/then-$2" ] || . "$HOME/then-$2"\n'
                   '[ "$2" = mac ] && echo "mac-2 is live (made up)." || echo "2 is live on Hermes (was 1); 1 file(s) changed."\n'
                   'if [ -f "$HOME/broken-$2" ]; then cat "$HOME/broken-$2"; exit $(cat "$HOME/code"); fi\n[ "$2" = mac ] && echo "check: ok." || echo "check: Hermes ok."\n')
        self.write(f"{self.home}/code", "1")
        self.write(f"{self.home}/stand-ins/hc", '#!/bin/sh\nif [ "$1" = ls ]; then cat "$HOME/terminals"; else echo "hc $1 $2" >> "$HOME/did"; fi\n')
        self.terminals()
        self.write(f"{self.home}/hooks/pre-push", '#!/bin/sh\necho "push" >> "$HOME/did"\ntest ! -f "$HOME/refuse"\n')
        self.env = {"HOME": self.home, "PATH": f"{self.home}/stand-ins:{os.environ['PATH']}", "TMPDIR": os.environ["TMPDIR"],
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "TZ": self.zone(12), practice_lock.MARK: "1"}
        subprocess.run(["git", "init", "-q", "--bare", f"{self.home}/public.git"], check=True)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        for name, value in (("user.name", "t"), ("user.email", "t@t"), ("core.hookspath", f"{self.home}/hooks"), ("remote.origin.url", f"{self.home}/public.git")):
            self.git("config", name, value)
        self.write(f"{self.repo}/.gitignore", "__pycache__/\n")
        os.symlink("../core/settings.py", f"{self.repo}/tools/linked.py")  # as `screens/` has links: a run's copy holds the file
        self.first = self.commit("first")
        self.git("push", "-q", "--no-verify", "origin", "main")  # a made-up repo, before the test's own pushes
        self.git("worktree", "add", "-q", "-b", "join-made-up", self.join)
        self.head = self.add_to_join("one")
        self.addCleanup(self.tool, "live", "--off", code=None)

    def terminals(self, w1="done"):
        self.write(f"{self.home}/terminals", json.dumps({"terminals": [
            {"address": "t1", "name": "desk", "parent": "t0", "status": "working"}, {"address": "t2", "status": "done"},
            {"address": "t3", "name": "w1", "parent": "t1", "status": w1}]}))

    def changed_tool(self, old, new):
        """The command from a folder of its own, with one line of it changed for a test."""
        shutil.copytree(self.repo, f"{self.home}/tool", ignore=shutil.ignore_patterns(".git"))
        with open(f"{self.home}/tool/bin/global-inbox") as f:
            text = f.read()
        self.assertEqual(text.count(old), 1)
        self.write(f"{self.home}/tool/bin/global-inbox", text.replace(old, new))
        self.command = f"{self.home}/tool/bin/global-inbox"

    def zone(self, hour):
        """A time zone in which it is `hour` o'clock now."""
        return f"XXX{time.gmtime().tm_hour - hour:+d}"

    def write(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, 0o755)

    def read(self, name):
        if not os.path.exists(f"{self.home}/{name}"):
            return ""
        with open(f"{self.home}/{name}") as f:
            return f.read()

    def git(self, *args, at=None):
        return subprocess.run(["git", "-C", at or self.repo, *args], check=True, capture_output=True, text=True, env=self.env).stdout.strip()

    def commit(self, message, at=None):
        self.git("add", "-A", at=at)
        self.git("commit", "-qm", message, at=at)
        return self.git("rev-parse", "HEAD", at=at)

    def add_to_join(self, message, name="a"):
        self.write(f"{self.join}/{name}", f"{message}\n")
        return self.commit(message, at=self.join)

    def passes(self):
        r = subprocess.run([sys.executable, "-c", PASS, self.repo, self.head, self.join], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def tool(self, *args, code=0):
        r = subprocess.run([sys.executable, self.command, *args], env=self.env, cwd=self.home, capture_output=True, text=True)
        if code is not None:
            self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def live(self, *more, code=0):
        return self.tool("live", f"join-made-up={self.head[:7]}", *more, code=code)

    def said(self):
        end = time.monotonic() + 60
        while not self.read("said"):
            self.assertLess(time.monotonic(), end, "nothing was said")
            time.sleep(0.2)
        return self.read("said").strip()

    def public(self):
        return self.git("ls-remote", "origin", "refs/heads/main").split()[0]

    def still_waits(self):
        time.sleep(5)  # two looks and more
        self.assertEqual((self.read("said"), self.read("did"), self.git("rev-parse", "main")), ("", "", self.first))

    def a_run_of_the_head(self):
        """The note of a `test --tell` that is at it, locked as its watcher holds it."""
        path = f"{self.home}/.local/state/task-session/test-waits/made-up.json"
        self.write(path, json.dumps({"head": self.head}))
        f = open(path)
        fcntl.flock(f, fcntl.LOCK_EX)
        self.addCleanup(f.close)
        return path, f

    def test_a_passed_commit_goes_live_in_the_desks_order_and_one_line_says_it(self):
        self.passes()
        self.live("--close", "w1")
        said = self.said()
        self.assertIn(f"join-made-up ({self.head[:7]}) is LIVE: main merged, Hermes installed, the Mac installed, pushed, w1 closed, the join removed.", said)
        self.assertNotIn("\n", said)
        self.assertEqual(self.read("did").split("\n")[:4], ["install hermes", "install mac", "push", "hc kill t3"])
        self.assertEqual((self.git("rev-parse", "main"), self.public()), (self.head, self.head))
        self.assertFalse(os.path.exists(self.join))
        self.assertEqual(self.git("branch", "--list", "join-made-up"), "")

    def test_a_check_that_says_broken_stops_it_and_everything_stays(self):
        self.passes()
        self.write(f"{self.home}/broken-mac", "check: BROKEN: a made-up field\nglobal-inbox: check found 1 problem(s).\n")
        self.live("--close", "w1")
        said = self.said()
        self.assertIn("STOPPED at install mac. Done: main merged, Hermes installed, the Mac installed but not all right. Not done: pushed, w1 closed.", said)
        self.assertIn("check: BROKEN: a made-up field", said)
        self.assertEqual(self.read("did"), "install hermes\ninstall mac\n")  # nothing undone, pushed or closed
        self.assertEqual((self.git("rev-parse", "main"), self.public()), (self.head, self.first))
        self.assertTrue(os.path.exists(self.join))

    def test_a_check_that_isnt_ok_stops_it_also_when_the_exit_code_is_0(self):
        self.passes()
        self.write(f"{self.home}/code", "0")
        self.write(f"{self.home}/broken-hermes", "check: couldn't look at Hermes (made up).\n")
        self.live()
        said = self.said()
        self.assertIn("STOPPED at install hermes. Done: main merged, Hermes installed but not all right. Not done: the Mac installed, pushed.", said)
        self.assertIn("couldn't look at Hermes", said)
        self.assertEqual(self.read("did"), "install hermes\n")

    def test_a_broken_check_with_exit_code_0_stops_it(self):
        self.passes()
        self.write(f"{self.home}/code", "0")
        self.write(f"{self.home}/broken-mac", "check: BROKEN: a made-up field\ncheck: ok.\n")
        self.live()
        self.assertIn("STOPPED at install mac.", self.said())
        self.assertEqual(self.public(), self.first)

    def test_an_install_that_hangs_is_told_and_not_killed(self):
        self.changed_tool("STEP_LIMIT = 45 * 60", "STEP_LIMIT = 2")
        self.passes()
        self.write(f"{self.home}/then-mac", 'sleep 8\necho on > "$HOME/went-on"\n')
        self.live()
        said = self.said()
        self.assertIn("STOPPED at install mac. Done: main merged, Hermes installed. Not done: the Mac installed, pushed.", said)
        self.assertIn("still runs", said)
        self.assertEqual(self.public(), self.first)
        end = time.monotonic() + 30
        while not self.read("went-on"):
            self.assertLess(time.monotonic(), end, "the install was cut off")
            time.sleep(0.2)

    def test_a_wait_between_two_steps_ends(self):
        self.changed_tool("WAIT_LIMIT = 45 * 60", "WAIT_LIMIT = 2")
        self.passes()
        folder = f"{self.home}/.local/state/global-inbox"
        self.write(f"{self.home}/hold.py", "import fcntl, sys, time\nf = open(sys.argv[1], 'a')\nfcntl.flock(f, fcntl.LOCK_EX)\nprint('held', flush=True)\ntime.sleep(15)\n")
        self.write(f"{self.home}/then-hermes", f'{sys.executable} "$HOME/hold.py" {folder}/test-turn > "$HOME/held" 2>&1 &\nwhile [ ! -s "$HOME/held" ]; do sleep 0.1; done\n')
        self.live()
        said = self.said()
        self.assertIn("STOPPED at the wait before install mac. Done: main merged, Hermes installed. Not done: the Mac installed, pushed.", said)

    def test_it_takes_no_step_once_it_is_night(self):
        self.changed_tool("    return time.localtime().tm_hour\n", "    return 23 if os.path.exists(HOME + '/night') else 12\n")
        self.passes()
        self.write(f"{self.home}/then-hermes", 'touch "$HOME/night"\n')
        self.live()
        self.assertIn("STOPPED at the look before install mac. Done: main merged, Hermes installed. Not done: the Mac installed, pushed. it is night", self.said())

    def test_a_commit_that_comes_in_on_main_meanwhile_is_neither_installed_nor_pushed(self):
        self.passes()
        self.write(f"{self.home}/then-hermes", f'git -C {self.repo} commit -q --allow-empty -m "a loose one"\n')
        self.live()
        self.assertIn("STOPPED at the look before install mac.", self.said())
        self.assertEqual((self.read("did"), self.public()), ("install hermes\n", self.first))

    def test_a_restart_part_way_leaves_a_line_that_is_true(self):
        self.passes()
        self.write(f"{self.home}/then-mac", 'kill -9 $PPID\nsleep 1\n')
        self.live()
        end = time.monotonic() + 60
        while "install mac" not in self.read("did"):
            self.assertLess(time.monotonic(), end)
            time.sleep(0.2)
        folder = f"{self.home}/.local/state/task-session/test-waits"
        note = json.loads(self.read(os.path.relpath(f"{folder}/{next(n for n in os.listdir(folder) if n.endswith('.json'))}", self.home)))
        self.assertIn("broke off at install mac (the Mac restarted?), which may be half done. Done before it: main merged, Hermes installed.", note["say"])

    def test_it_closes_only_a_named_worker_that_is_still_there_and_idle(self):
        self.passes()
        for name, words in (("desk", "is the front desk"), ("t2", "the owner started it"), ("w9", "0 open terminals")):
            self.assertIn(words, self.live("--close", name, code=1))
        self.write(f"{self.home}/then-mac", 'sed -i "" "s/w1\\(.*\\)done/w1\\1working/" "$HOME/terminals"\n')
        self.live("--close", "w1")
        self.assertIn("pushed, w1 left open, as it is at work", self.said())
        self.assertNotIn("hc kill", self.read("did"))

    def test_only_the_desks_own_session_can_type_it(self):
        self.passes()
        self.write(f"{self.home}/desk", "the front desk is t1")
        self.assertIn("only the front desk", self.live(code=1))
        self.assertEqual(self.read("did"), "")

    def test_a_pass_that_is_old_or_of_another_runner_doesnt_count(self):
        folder = f"{self.home}/.local/state/global-inbox/passed"
        for change in ("record['at'] -= 25 * 3600", "record['runner'] = 'another'"):
            self.passes()
            path = f"{folder}/{os.listdir(folder)[0]}"
            code = ("import json, runpy, sys\ng = runpy.run_path(sys.argv[1] + '/tools/one_run.py')\nrecord = json.load(open(sys.argv[2]))\nrecord.pop('seal')\n"
                    f"{change}\njson.dump({{**record, 'seal': g['_seal'](record)}}, open(sys.argv[2], 'w'))\n")
            subprocess.run([sys.executable, "-c", code, self.repo, path], env={**self.env, "PYTHONPATH": f"{self.repo}/tools"}, check=True)
            self.assertIn("no whole run", self.live(code=1))

    def test_a_pass_of_another_commit_doesnt_count_whatever_the_file_that_differs_is_called(self):
        self.passes()
        os.makedirs(f"{self.join}/.saved")
        self.head = self.add_to_join("two", ".saved/b")
        self.assertIn("no whole run", self.live(code=1))

    def test_a_push_the_guard_refuses_stops_it_before_anything_is_closed(self):
        self.passes()
        self.write(f"{self.home}/refuse", "")
        self.live("--close", "w1")
        self.assertIn("STOPPED at the push. Done: main merged, Hermes installed, the Mac installed.", self.said())
        self.assertNotIn("hc kill", self.read("did"))
        self.assertEqual(self.public(), self.first)

    def test_it_does_nothing_without_a_pass_or_the_commit_or_with_a_step_by_hand(self):
        def refused(words, *args):
            out = self.tool("live", *(args or [f"join-made-up={self.head[:7]}"]), code=1)
            self.assertIn(words, out)
            self.assertIn("Nothing was done.", out)
            self.assertEqual((self.read("did"), self.git("rev-parse", "main")), ("", self.git("rev-parse", "main")))

        refused("no whole run")
        self.passes()
        refused("not on what was typed", "join-made-up=0000000")
        self.write(f"{self.repo}/loose", "x\n")
        refused("uncommitted changes")
        os.remove(f"{self.repo}/loose")
        self.git("config", "--unset", "core.hookspath")
        refused("private check at push is off")
        self.git("config", "core.hookspath", f"{self.home}/hooks")
        self.add_to_join("two\n\n- **By hand:** paste a line on the server", "b")
        self.git("checkout", "-q", "-b", "another", self.first, at=self.join)
        self.add_to_join("three", "c")
        self.git("checkout", "-q", "join-made-up", at=self.join)
        self.git("merge", "-q", "--no-edit", "another", at=self.join)
        self.head = self.add_to_join("four", "d")  # the line is in an older commit, before a join
        self.passes()
        refused("needs a step by hand, so it is never put live by itself (paste a line on the server)")
        self.head = self.git("rev-parse", "join-made-up")
        self.git("commit", "-qm", "a loose one", "--allow-empty")
        refused("main has moved")

    def test_it_waits_for_the_run_one_at_a_time_and_can_be_withdrawn(self):
        self.a_run_of_the_head()
        self.live()
        self.assertIn("one at a time: join-made-up", self.live(code=1))
        self.still_waits()
        self.assertIn("withdrawn", self.tool("live", "--off"))
        time.sleep(3)
        self.assertIn("nothing waits", self.tool("live", "--off"))
        self.assertEqual(self.read("said"), "")

    def test_it_starts_by_itself_after_the_pass_and_waits_for_an_install(self):
        path, run = self.a_run_of_the_head()
        folder = f"{self.home}/.local/state/global-inbox"
        os.makedirs(folder, exist_ok=True)
        with open(f"{folder}/test-one-install", "a") as other:
            fcntl.flock(other, fcntl.LOCK_EX)
            self.live()
            self.passes()
            os.remove(path)
            run.close()
            self.still_waits()
        self.assertIn("is LIVE", self.said())

    def test_a_run_that_failed_puts_nothing_live(self):
        path, run = self.a_run_of_the_head()
        self.live()
        os.remove(path)
        run.close()
        self.assertIn("is NOT put live: its whole run didn't pass. Nothing was done.", self.said())
        self.assertEqual(self.read("did"), "")

    def test_at_night_it_waits_for_the_morning(self):
        self.env["TZ"] = self.zone(3)
        self.passes()
        self.live()
        self.still_waits()


if __name__ == "__main__":
    unittest.main()
