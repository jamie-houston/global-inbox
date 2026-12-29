"""The lock on the old repo (tools/lock-pushes.py), on made-up repos: what it refuses, that it stays when the folders change names, and
what it can't stop."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()

TOOL = f"{ROOT}/tools/lock-pushes.py"


class Lock(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = os.path.realpath(d.name)
        self.old, self.second, self.away = f"{self.root}/code", f"{self.root}/code-second", f"{self.root}/away.git"
        self.env = {**os.environ, "HOME": self.root, "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": f"{self.root}/gitconfig",
                    "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t.example", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t.example"}
        self.git(self.root, "init", "-q", "--bare", self.away)
        self.git(self.root, "init", "-q", "-b", "main", self.old)
        self.git(self.old, "commit", "-q", "--allow-empty", "-m", "first")
        self.git(self.old, "remote", "add", "origin", self.away)
        self.git(self.root, "init", "-q", "--bare", f"{self.root}/full.git")
        self.git(self.old, "push", "-q", f"{self.root}/full.git", "main")
        self.git(self.old, "branch", "side")
        self.git(self.old, "tag", "one")
        self.git(self.old, "worktree", "add", "-q", self.second, "side")
        os.makedirs(f"{self.old}/.githooks")
        self.git(self.old, "config", "core.hooksPath", f"{self.old}/.githooks")  # as `check-private --on` leaves it

    def git(self, folder, *args, code=0):
        r = subprocess.run(["git", "-C", folder, *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, code, f"git {args}: {r.stdout}{r.stderr}")
        return r.stdout + r.stderr

    def tool(self, *args, code=0):
        r = subprocess.run([sys.executable, TOOL, *args], capture_output=True, text=True, env=self.env)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def refused(self, folder):
        for args in (["origin", "main"], ["origin", "side:new"], ["--tags", "origin"], ["--force", "origin", "main"], ["--all", "origin"],
                     ["--mirror", self.away], [self.away, "HEAD:refs/heads/typed"], ["--delete", f"{self.root}/full.git", "main"]):
            self.assertIn("push lock", self.git(folder, "push", *args, code=1), args)
        self.assertEqual(self.git(self.away, "for-each-ref"), "")
        self.assertIn("refs/heads/main", self.git(f"{self.root}/full.git", "for-each-ref"))

    def test_every_push_is_refused_in_every_folder(self):
        self.tool("check", self.old, code=1)
        self.assertIn("Locked", self.tool("on", self.old))
        self.refused(self.old)
        self.refused(self.second)

    def test_the_lock_stays_when_the_folder_is_renamed_and_another_takes_its_name(self):
        self.tool("on", self.second)  # from any working folder
        archive = f"{self.root}/code-archive"
        os.rename(self.old, archive)
        shutil.copytree(self.away, f"{self.old}/.git")
        self.assertIn("worktree repair", self.tool("check", archive, code=1))
        self.git(archive, "worktree", "repair")
        self.tool("check", archive)
        self.refused(archive)
        self.refused(self.second)
        self.assertFalse(os.path.exists(f"{self.old}/.git/hooks/pre-push"))  # the folder of the old name is free

    def test_check_names_a_folder_whose_hooks_are_elsewhere(self):
        self.tool("on", self.old)
        self.git(self.old, "config", "extensions.worktreeConfig", "true")
        self.git(self.second, "config", "--worktree", "core.hooksPath", f"{self.root}/elsewhere")
        out = self.tool("check", self.old, code=1)
        self.assertIn(self.second, out)
        self.assertIn("1 working folder", out)

    def test_another_hook_is_left_alone(self):
        hook = f"{self.old}/.git/hooks/pre-push"
        with open(hook, "w") as f:
            f.write("#!/bin/sh\n")
        self.assertIn("isn't this lock", self.tool("on", self.old, code=1))
        self.assertIn("isn't on", self.tool("off", self.old, code=1))
        self.assertEqual(self.git(self.old, "config", "core.hooksPath").strip(), f"{self.old}/.githooks")

    def test_off_puts_back_what_was(self):
        self.tool("on", self.old)
        self.tool("on", self.old)  # twice does no harm
        self.tool("off", self.old)
        self.assertEqual(self.git(self.old, "config", "core.hooksPath").strip(), f"{self.old}/.githooks")
        self.git(self.second, "push", "-q", "origin", "side")

    def test_the_private_check_switched_on_in_the_wrong_folder_does_not_open_it(self):
        self.tool("on", self.old)
        for folder in (self.old, self.second):
            r = subprocess.run([sys.executable, f"{ROOT}/tools/check-private.py", "--on"], cwd=folder, capture_output=True, text=True, env=self.env)
            self.assertEqual(r.returncode, 2, r.stdout)
            self.assertIn("push lock", r.stderr)
        self.tool("check", self.old)
        self.refused(self.old)

    def test_what_it_cannot_stop(self):
        self.tool("on", self.old)
        self.git(self.old, "push", "-q", "--no-verify", self.away, "main")
        self.git(self.root, "clone", "-q", self.old, "copy")
        self.git(f"{self.root}/copy", "push", "-q", self.away, "HEAD:refs/heads/from-a-clone")


if __name__ == "__main__":
    unittest.main()
