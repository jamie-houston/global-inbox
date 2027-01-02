"""The whole run on GitHub's Macs (tools/github_run.py), with a stand-in for `gh`, and for GitHub a repo in a folder
that `origin` pushes to. Nothing leaves this Mac."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from paths import ROOT
import practice_lock

practice_lock.require()
sys.path.insert(0, f"{ROOT}/tools")
import github_run

# `gh api PATH`: answers as the file `say` asks, about the branch and commit of the call that listed the runs
GH = """#!{python}
import json, os, re, sys
home = {home!r}
say, path = open(home + "/say").read(), sys.argv[2]
open(home + "/asked", "a").write(" ".join(sys.argv[2:]) + "\\n")
if say == "unreached":
    sys.exit(1)
sha = open(home + "/sha").read()
if "/workflows/" in path:
    branch = re.search(r"branch=([^&]+)", path)[1]
    open(home + "/branch", "w").write(branch)
    open(home + "/up", "a").write(os.popen("git -C %s/github.git branch --list 'check/*'" % home).read())
    run = {{"id": 7, "head_sha": sha, "head_branch": branch, "event": "push", "run_attempt": 2 if say == "a rerun" else 1, "path": ".github/workflows/check.yml",
           "head_repository": {{"full_name": "made-up/repo"}},
           "status": "in_progress" if say in ("silent", "no machine") else "completed", "conclusion": "failure" if say == "failed" else "success"}}
    if say == "another commit":
        run["head_sha"] = "0" * 40
    if say == "a fork":
        run["head_repository"] = {{"full_name": "stranger/repo"}}
    if say == "a pull request":
        run["event"] = "pull_request"
    print(json.dumps({{"workflow_runs": [run]}}))
elif path.endswith("/cancel"):
    if os.path.exists(home + "/lost"):  # this call doesn't arrive, the next one does
        os.remove(home + "/lost")
        sys.exit(1)
    print("{{}}")
elif "/jobs" in path:
    jobs = [{{"name": "tests (%d)" % n, "head_sha": sha, "status": "completed", "conclusion": "success"}} for n in range(1, 6)]
    if say == "failed":
        jobs[2]["conclusion"] = "failure"
    if say == "no machine":
        jobs[4].update(status="queued", conclusion=None)
    if say == "silent":
        jobs[4].update(status="in_progress", conclusion=None)
    if say == "four parts":
        jobs.pop()
    print(json.dumps({{"jobs": jobs}}))
else:
    print("{{}}")
"""


class GitHub(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.repo = f"{self.home}/repo"
        self.write(f"{self.home}/bin/gh", GH.format(python=sys.executable, home=self.home))
        self.write(f"{self.home}/hooks/pre-push", "#!/bin/sh\nexit 0\n")
        self.write(f"{self.repo}/.github/workflows/check.yml", "name: check\n")
        self.write(f"{self.repo}/a", "one\n")
        for name in ("GIT_CONFIG_GLOBAL", "GIT_CONFIG_SYSTEM"):
            self.patch(mock.patch.dict(os.environ, {name: "/dev/null"}))
        self.patch(mock.patch.dict(os.environ, {"HOME": self.home, "PATH": f"{self.home}/bin:{os.environ['PATH']}"}))
        self.patch(mock.patch.object(github_run, "LIMIT", 3))
        self.patch(mock.patch.object(github_run, "EVERY", 0.2))
        subprocess.run(["git", "init", "-q", "--bare", f"{self.home}/github.git"], check=True)
        subprocess.run(["git", "init", "-q", self.repo], check=True)
        self.git("symbolic-ref", "HEAD", "refs/heads/main")
        for name, value in (("user.name", "t"), ("user.email", "t@t"), ("remote.origin.url", "https://github.com/made-up/repo.git"),
                            ("remote.origin.pushurl", f"{self.home}/github.git"), ("core.hookspath", f"{self.home}/hooks"),
                            ("globalinbox.public", "true")):
            self.git("config", name, value)
        self.commit()
        self.git("checkout", "-qb", "work")
        self.write(f"{self.repo}/a", "two\n")
        self.head = self.commit()

    def patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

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

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, text=True).stdout.strip()

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "made up")
        return self.git("rev-parse", "HEAD")

    def answer(self, say):
        self.write(f"{self.home}/say", say)
        self.write(f"{self.home}/sha", self.head)
        return github_run.run(self.repo, self.head)

    def left_up(self):
        return subprocess.run(["git", "-C", f"{self.home}/github.git", "branch", "--list"], capture_output=True, text=True).stdout.strip()

    def test_a_pass_of_all_five_and_the_branch_is_gone_again(self):
        seconds, why = self.answer("passed")
        self.assertEqual(why, "")
        self.assertIsNotNone(seconds)
        self.assertIn(f"check/{self.head[:12]}-", self.read("up"))  # it was up while GitHub was asked
        self.assertEqual(self.left_up(), "")

    def test_anything_but_a_clean_pass_runs_here_and_leaves_no_branch(self):
        for say, words in (("failed", "tests (3): failure"), ("four parts", "didn't have the 5 parts"), ("no machine", "no machine"),
                           ("silent", "no answer"), ("another commit", "no answer"), ("a fork", "no answer"), ("a pull request", "no answer"),
                           ("a rerun", "no answer"),
                           ("unreached", "wasn't reached")):
            with self.subTest(say):
                seconds, why = self.answer(say)
                self.assertIsNone(seconds)
                self.assertIn(words, why)
                self.assertEqual(self.left_up(), "")

    def test_a_run_that_is_given_up_is_cancelled(self):
        self.answer("silent")
        self.assertIn("repos/made-up/repo/actions/runs/7/cancel -X POST", self.read("asked"))

    def test_a_cancel_that_does_not_arrive_is_sent_again(self):
        self.write(f"{self.home}/lost", "")
        self.answer("silent")
        self.assertEqual(self.read("asked").count("/cancel -X POST"), 2)

    def test_a_part_still_queued_ends_the_try_long_before_the_limit(self):
        self.patch(mock.patch.object(github_run, "LIMIT", 40))
        self.patch(mock.patch.object(github_run, "QUEUED", 1, create=True))
        began = time.monotonic()
        seconds, why = self.answer("no machine")
        self.assertLess(time.monotonic() - began, 30)
        self.assertIsNone(seconds)
        self.assertIn("no machine", why)
        self.assertIn("repos/made-up/repo/actions/runs/7/cancel -X POST", self.read("asked"))
        self.assertEqual(self.left_up(), "")

    def test_what_judges_the_run_has_to_be_as_on_main_and_then_nothing_goes_up(self):
        for name in (".github/workflows/check.yml", ".github/workflows/more.yml", "tools/test_seconds.json", "tools/github_run.py",
                     "bin/global-inbox", "tools/one_run.py", "tools/practice_lock.py", "tools/at_home.py", "tools/practice_hermes.py",
                     "tools/rehearse.py", "tools/shapes.py", "core/settings.py"):
            with self.subTest(name):
                self.git("reset", "-q", "--hard", "main")
                self.write(f"{self.repo}/{name}", "changed\n")
                self.head = self.commit()
                seconds, why = self.answer("passed")
                self.assertIsNone(seconds)
                self.assertIn(name, why)
                self.assertEqual(self.read("asked"), "")

    def test_a_refused_push_and_no_private_check_run_here(self):
        self.write(f"{self.home}/hooks/pre-push", "#!/bin/sh\necho no >&2\nexit 1\n")
        self.assertIn("refused", self.answer("passed")[1])
        self.git("config", "--unset", "core.hookspath")
        self.assertIn("private check", self.answer("passed")[1])
        self.assertEqual(self.left_up(), "")

    def test_a_delete_that_hangs_is_said_and_the_pass_stands(self):
        real = github_run.git

        def git(root, *args, timeout=60):
            if args[0] == "push" and args[-1].startswith(":"):
                raise subprocess.TimeoutExpired("git", timeout)
            return real(root, *args, timeout=timeout)

        self.patch(mock.patch.object(github_run, "git", git))
        self.patch(mock.patch.object(github_run, "LEFT", []))
        self.assertEqual(self.answer("passed")[1], "")
        self.assertEqual(github_run.LEFT, [self.left_up().strip()])

    def test_one_run_at_a_time_there(self):
        with github_run.turn():
            self.assertIn("another run", self.answer("passed")[1])

    def test_one_setting_turns_it_off_and_it_is_only_for_the_public_clone(self):
        self.assertTrue(github_run.on(self.repo))
        for off in ("false", "no", "off", "0"):  # as git itself reads them
            self.git("config", "globalinbox.githubchecks", off)
            self.assertFalse(github_run.on(self.repo), off)
        self.git("config", "--unset", "globalinbox.githubchecks")
        self.git("config", "--unset", "globalinbox.public")
        self.assertFalse(github_run.on(self.repo))

    def test_each_run_that_was_to_go_there_is_counted(self):
        github_run.count("a" * 40, True, "", 600)
        github_run.count("b" * 40, False, "no answer in 20 minutes", 900)
        lines = [json.loads(line) for line in self.read(".local/state/global-inbox/github-runs.jsonl").splitlines()]
        self.assertEqual([(r["where"], r["passed"]) for r in lines], [("github", True), ("here", False)])


if __name__ == "__main__":
    unittest.main()
