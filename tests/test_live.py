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

# the pass that a whole run would have written, by the made repo's own code
PASS = """import runpy, shutil, subprocess, sys, tempfile
g = runpy.run_path(sys.argv[1] + "/bin/global-inbox")
with tempfile.TemporaryDirectory() as tried:
    archive = subprocess.run(["git", "-C", sys.argv[1], "archive", sys.argv[2]], capture_output=True, check=True).stdout
    subprocess.run(["tar", "-x", "-C", tried], input=archive, check=True)
    g["one_run"].give_git(sys.argv[1], tried, sys.argv[2])
    g["one_run"].write_passed(g["one_run"].fingerprint(tried, shutil.which("node")), tried, sys.argv[1], 1, 1)
"""


class Live(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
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
        self.write(f"{self.repo}/bin/task-session", "#!/usr/bin/env python3\nimport os, sys\nopen(os.environ['HOME'] + '/said', 'a').write(sys.argv[2] + '\\n')\n")
        self.write(f"{self.home}/.local/bin/global-inbox", '#!/bin/sh\necho "$1 $2" >> "$HOME/did"\n'
                   'if [ -f "$HOME/broken-$2" ]; then echo "mac-2 is live"; echo "check: BROKEN: a made-up field"; echo "global-inbox: check found 1 problem(s)."; exit 1; fi\n')
        self.write(f"{self.home}/stand-ins/hc", '#!/bin/sh\necho "hc $1 $2" >> "$HOME/did"\n')
        self.write(f"{self.home}/hooks/pre-push", '#!/bin/sh\necho "push" >> "$HOME/did"\ntest ! -f "$HOME/refuse"\n')
        self.env = {"HOME": self.home, "PATH": f"{self.home}/stand-ins:{os.environ['PATH']}", "TMPDIR": os.environ["TMPDIR"],
                    "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_SYSTEM": "/dev/null", "TZ": self.zone(12), practice_lock.MARK: "1"}
        subprocess.run(["git", "init", "-q", "--bare", f"{self.home}/public.git"], check=True)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        for name, value in (("user.name", "t"), ("user.email", "t@t"), ("core.hookspath", f"{self.home}/hooks"), ("remote.origin.url", f"{self.home}/public.git")):
            self.git("config", name, value)
        self.write(f"{self.repo}/.gitignore", "__pycache__/\n")
        self.first = self.commit("first")
        self.git("push", "-q", "--no-verify", "origin", "main")  # a made-up repo, before the test's own pushes
        self.git("worktree", "add", "-q", "-b", "join-made-up", self.join)
        self.head = self.add_to_join("one")
        self.addCleanup(self.tool, "live", "--off", code=None)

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
        r = subprocess.run([sys.executable, "-c", PASS, self.repo, self.head], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def tool(self, *args, code=0):
        r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", *args], env=self.env, cwd=self.home, capture_output=True, text=True)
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
        self.assertEqual(self.read("did").split("\n")[:4], ["install hermes", "install mac", "push", "hc kill w1"])
        self.assertEqual((self.git("rev-parse", "main"), self.public()), (self.head, self.head))
        self.assertFalse(os.path.exists(self.join))
        self.assertEqual(self.git("branch", "--list", "join-made-up"), "")

    def test_a_check_that_says_broken_stops_it_and_everything_stays(self):
        self.passes()
        self.write(f"{self.home}/broken-mac", "")
        self.live("--close", "w1")
        said = self.said()
        self.assertIn("STOPPED at install mac. Done: main merged, Hermes installed. Not done: the Mac installed, pushed, w1 closed.", said)
        self.assertIn("check: BROKEN: a made-up field", said)
        self.assertEqual(self.read("did"), "install hermes\ninstall mac\n")  # nothing undone, pushed or closed
        self.assertEqual((self.git("rev-parse", "main"), self.public()), (self.head, self.first))
        self.assertTrue(os.path.exists(self.join))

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
        self.head = self.add_to_join("two\n\nBy-hand: paste a line on the server", "b")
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
