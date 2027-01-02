"""One test command and the rehearsal before an install: `global-inbox` in a made-up home."""
import fcntl
import json
import os
import shutil
import signal
import subprocess
import sys
import sysconfig
import tempfile
import time
import unittest
from unittest import mock

from paths import ROOT
import practice_lock

practice_lock.require()

sys.path.insert(1, f"{ROOT}/core")  # as `global-inbox` has it
import one_run  # noqa: E402
import rehearse  # noqa: E402
import test_global_inbox as made  # noqa: E402: its scene is borrowed, not its tests
import test_github_run as github  # noqa: E402: its stand-in for `gh`

SECRET = "zebrasecret"
# the end of a made-up test file: one test, so that it ran something
ONE = "\nimport unittest\nclass T(unittest.TestCase):\n    def test_it(self): pass\nunittest.main()\n"


class Scene(unittest.TestCase):
    setUp, write, read, git, commit = (made.Install.setUp, made.Install.write, made.Install.read, made.Install.git, made.Install.commit)
    run_tool, live, change = made.Install.run_tool, made.Install.live, made.Install.change
    ME, VAULT, REPO_AT = made.Install.ME, made.Install.VAULT, made.Install.REPO_AT

    def env(self):
        os.makedirs(f"{self.home}/tmp", exist_ok=True)  # A run that is killed can't tidy up: what it made goes with this scene
        return {"HOME": self.home, "PATH": f"{self.home}/stand-ins:{os.environ['PATH']}", "TMPDIR": f"{self.home}/tmp", practice_lock.MARK: "1"}

    def begin(self, *args, cwd=None):
        """The tool started and left running; what it prints goes to a file."""
        d = tempfile.NamedTemporaryFile("w", dir=self.home, delete=False)
        p = subprocess.Popen([sys.executable, f"{self.repo}/bin/global-inbox", *args], cwd=cwd or self.home, env=self.env(), stdout=d, stderr=subprocess.STDOUT)
        d.close()
        p.said = lambda: self.read(d.name)
        self.addCleanup(lambda: (p.kill(), p.wait()))
        return p

    def until(self, what, seconds=60):
        end = time.monotonic() + seconds
        while not what():
            self.assertLess(time.monotonic(), end, "waited too long")
            time.sleep(0.05)

    def log(self):
        return self.read(f"{self.home}/log").split("\n")[:-1] if os.path.exists(f"{self.home}/log") else []

    def slow_test(self, name):
        """A test that notes its start and its end, and ends once `go` is there."""
        return ("import os, time\n"
                f"def note(w):\n    with open({self.home + '/log'!r}, 'a') as f: f.write(w + '\\n')\n"
                f"with open({self.home + '/pid-' + name!r}, 'w') as f: f.write(str(os.getpid()))\n"
                f"note('{name} start')\n"
                "end = time.time() + 40\n"
                f"while not os.path.exists({self.home + '/go'!r}) and time.time() < end: time.sleep(0.05)\n"
                f"note('{name} end')\n" + ONE)

    def folder(self, name, test):
        """A working folder that isn't a repo, with one test."""
        at = f"{self.home}/work/{name}"
        os.makedirs(f"{at}/bin")
        shutil.copy(f"{self.repo}/bin/global-inbox", f"{at}/bin/global-inbox")
        self.write(f"{at}/tests/test_{name.lower()}.py", test)
        return at


class OneRun(Scene):
    def test_a_failing_file_gives_a_wrong_exit_code_stops_an_install_and_every_file_still_runs(self):
        self.write(f"{self.repo}/tests/test_a_bad.py", "raise SystemExit('the kettle is cold')\n")
        self.write(f"{self.repo}/tests/test_b_good.py", f"open({self.home + '/ran'!r}, 'a').write('b')\n" + ONE)
        self.commit("one bad, one good")
        for args, cwd in ((("test",), self.repo), (("install", "mac"), self.home)):
            with self.subTest(args=args):
                r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", *args], cwd=cwd, env=self.env(), capture_output=True, text=True)
                out = r.stdout + r.stderr
                self.assertEqual(r.returncode, 1, out)
                self.assertRegex(out, r"(?m)^FAIL +\d+\.\ds  tests/test_a_bad\.py$")
                self.assertRegex(out, r"(?m)^ok +\d+\.\ds  tests/test_b_good\.py$")
                self.assertIn("the kettle is cold", out)
                self.assertIn("A test failed: tests/test_a_bad.py.", out.splitlines()[-1])
        self.assertEqual(self.read(f"{self.home}/ran"), "bb")
        self.assertEqual(self.live(), ["one\n", "one\n", "one\n"])

    def test_a_new_home_takes_pythons_library_already_compiled(self):
        with mock.patch.dict(os.environ):
            os.environ.pop("PYTHONPYCACHEPREFIX", None)
            with one_run.compiled_library() as given:
                if not sys.pycache_prefix:  # a Python that keeps what it compiled beside its library
                    self.assertEqual(given, {})
                    return
                env = {"HOME": self.home, "PYTHONDONTWRITEBYTECODE": "1", **given}
                at = subprocess.run([sys.executable, "-c", "import json; print(json.__cached__)"], env=env, capture_output=True, text=True, check=True).stdout.strip()
                self.assertTrue(at.startswith(given["PYTHONPYCACHEPREFIX"] + "/"), at)
                self.assertTrue(os.path.isfile(at), at)

    def test_only_pythons_own_library_is_compiled_whatever_lies_around(self):
        self.write(f"{self.home}/here/struct.py", f"open({self.home + '/ran'!r}, 'w')\n")  # a file by a library's name where the run was started
        self.write(f"{self.home}/theirs/kept", "")
        code = (f"import os, sys\nsys.path.insert(0, {ROOT + '/tools'!r})\nimport one_run\nos.chdir({self.home + '/here'!r})\n"
                "with one_run.compiled_library() as given:\n    at = given.get('PYTHONPYCACHEPREFIX', '')\n"
                "    print(at, *sorted({f'/{os.path.relpath(d, at)}' for d, _, files in os.walk(at) if files}), sep='\\n')")
        env = {**self.env(), "PYTHONPYCACHEPREFIX": f"{self.home}/theirs"}  # set by whoever started the run: a folder with their own code in it
        env.pop(practice_lock.MARK)
        at, *folders = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertNotEqual(at, f"{self.home}/theirs")
        self.assertFalse(os.path.exists(f"{self.home}/ran"))
        library = os.path.realpath(sysconfig.get_paths()["stdlib"])
        self.assertTrue(folders)
        self.assertEqual([f for f in folders if not f"{os.path.realpath(f)}/".startswith(library + "/")], [])
        self.assertFalse(os.path.exists(at))

    def test_six_side_by_side_only_where_there_are_the_cores_for_it(self):
        for cores, github, side in ((10, "", 6), (16, "", 6), (8, "", 4), (None, "", 4), (10, "true", 4)):
            with self.subTest(cores=cores, github=github):
                code = f"import os, sys\nos.cpu_count = lambda: {cores}\nsys.path.insert(0, {ROOT + '/tools'!r})\nimport one_run\nprint(one_run.SIDE)"
                r = subprocess.run([sys.executable, "-c", code], env={**self.env(), "GITHUB_ACTIONS": github}, capture_output=True, text=True, check=True)
                self.assertEqual(r.stdout.strip(), str(side))

    def test_a_run_split_over_machines_runs_every_file_once_and_those_alone_stay_alone(self):
        names = [f"test_{c}.py" for c in "abcdefg"] + ["hermes/test_h.py", *one_run.ALONE]
        seconds = {n: 40 for n in names} | {"test_a.py": 400}
        seconds.pop("test_b.py")  # a file nobody has timed
        parts = [one_run.part(names, seconds, i, 3) for i in (1, 2, 3)]
        self.assertEqual(sorted(sum(parts, [])), sorted(names))
        self.assertEqual([one_run.part(names, seconds, i, 3) for i in (1, 2, 3)], parts)  # each machine works it out alike
        load = [sum(seconds.get(n, 40) / (one_run.ALONE_SIDE if n in one_run.ALONE else one_run.SIDE) for n in p) for p in parts]
        self.assertLess(max(load) - min(load), 60, load)

    def test_one_part_runs_only_its_files_and_counts_for_no_install(self):
        for name in "ab":
            self.write(f"{self.repo}/tests/test_{name}.py", f"open({self.home + '/ran'!r}, 'a').write({name!r})\n" + ONE)
        self.commit("two")
        for i in (1, 2):
            p = self.begin("test", "--part", f"{i}/2", cwd=self.repo)
            self.assertEqual(p.wait(60), 0, p.said())
        self.assertEqual(sorted(self.read(f"{self.home}/ran")), ["a", "b"])
        self.assertFalse(os.path.exists(f"{self.home}/.local/state/global-inbox/passed"))
        self.assertEqual(self.begin("test", "--part", "3/2", cwd=self.repo).wait(60), 2)

    def test_a_file_in_which_no_test_ran_fails(self):
        start = "import unittest\nclass T(unittest.TestCase):\n"
        self.write(f"{self.repo}/tests/test_empty.py", "")
        self.write(f"{self.repo}/tests/test_no_test.py", "import unittest\nunittest.main()\n")
        self.write(f"{self.repo}/tests/test_all_skipped.py", start + "    @unittest.skip('no')\n    def test_it(self): pass\nunittest.main()\n")
        self.write(f"{self.repo}/tests/test_class_skipped.py", start + "    @classmethod\n    def setUpClass(cls): raise unittest.SkipTest('no')\n"
                                                             "    def test_it(self): pass\nunittest.main()\n")
        self.write(f"{self.repo}/tests/test_one_of_two.py", start + "    def test_a(self): pass\n    @unittest.skip('no')\n    def test_b(self): pass\nunittest.main()\n")
        self.commit("files that run nothing, and one that does")
        r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "test"], cwd=self.repo, env=self.env(), capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("A test failed: tests/test_all_skipped.py, tests/test_class_skipped.py, tests/test_empty.py, tests/test_no_test.py.", r.stderr)
        self.assertIn("tests/test_empty.py ran no test.", r.stderr)
        self.assertRegex(r.stdout, r"(?m)^ok +\d+\.\ds  tests/test_one_of_two\.py  \(1 skipped\)$")

    def test_a_file_that_runs_its_tests_in_processes_of_their_own_says_what_ran_and_what_was_skipped(self):
        self.write(f"{self.repo}/tests/paths.py", self.read(f"{ROOT}/tests/paths.py"))
        self.write(f"{self.repo}/tests/test_parts.py",
                   "import os, subprocess, sys, unittest\n"
                   "from paths import summary\n"
                   "class T(unittest.TestCase):\n"
                   "    def test_a(self): pass\n"
                   "    @unittest.skip('no')\n"
                   "    def test_b(self): pass\n"
                   "if sys.argv[1:]:\n"
                   "    unittest.main()\n"
                   "summary([subprocess.run([sys.executable, __file__, n], capture_output=True, text=True) for n in ('T.test_a', 'T.test_b')])\n")
        self.commit("in parts")
        r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "test"], cwd=self.repo, env=self.env(), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"(?m)^ok +\d+\.\ds  tests/test_parts\.py  \(1 skipped\)$")

    def test_what_node_prints_when_no_test_ran(self):
        """An install's tests have no node, so its two reporters' output is given here."""
        end = "# tests {}\n# suites 0\n# skipped {}\n"
        for out, none in (("ok 1 - tests/test_a.mjs\n" + end.format(1, 0), True), ("ok 1 - /x/y/test_a.mjs\n" + end.format(1, 0), True),
                          ("✔ tests/test_a.mjs (3.1ms)\nℹ tests 1\nℹ skipped 0\n", True), ("ok 1 - a # SKIP\n" + end.format(1, 1), True),
                          (end.format(0, 0), True), ("ok 1 - cards\n" + end.format(1, 0), False), ("ok 1 - cards\n" + end.format(3, 1), False)):
            with self.subTest(out=out):
                self.assertEqual(one_run.ran_none("test_a.mjs", out), none)

    def test_test_runs_hermes_tests_too(self):
        self.write(f"{self.repo}/tests/test_a.py", ONE)
        self.write(f"{self.repo}/tests/hermes/test_b.py", "raise SystemExit('no import of os')\n")
        self.commit("a bad one for Hermes")
        r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "test"], cwd=self.repo, env=self.env(), capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("A test failed: tests/hermes/test_b.py.", r.stderr)

    def test_the_copy_has_a_git_to_read_older_versions_from_and_skips_are_said(self):
        self.write(f"{self.repo}/kept.txt", "as it was\n")
        self.commit("old")
        self.git("tag", "was")
        self.write(f"{self.repo}/kept.txt", "as it is\n")
        self.write(f"{self.repo}/tests/test_old.py",
                   "import os, subprocess, unittest\n"
                   "def git(*a): return subprocess.run(['git', *a], capture_output=True, text=True, check=True).stdout\n"
                   "class T(unittest.TestCase):\n"
                   "    def test_old(self):\n"
                   "        self.assertTrue(os.path.isdir('.git'))\n"
                   "        self.assertEqual((git('show', 'was:kept.txt'), git('remote')), ('as it was\\n', ''))\n"
                   "        self.assertIn(' M kept.txt', git('status', '--porcelain'))\n"
                   "    @unittest.skip('not today')\n"
                   "    def test_later(self): pass\n"
                   "unittest.main()\n")
        self.git("add", "tests")
        self.git("commit", "-qm", "a test of the old one")
        r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "test"], cwd=self.repo, env=self.env(), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertRegex(r.stdout, r"(?m)^ok +\d+\.\ds  tests/test_old\.py  \(1 skipped\)$")
        self.git("checkout", "kept.txt")  # An install's copy is the commit, so nothing shows as changed there
        self.write(f"{self.repo}/tests/test_old.py", self.read(f"{self.repo}/tests/test_old.py").replace("self.assertIn(' M kept.txt', git('status', '--porcelain'))", "pass"))
        self.commit("for an install")
        self.assertRegex(self.run_tool("install", "mac"), r"(?m)tests/test_old\.py  \(1 skipped\)$")

    def test_test_takes_the_worktree_it_is_typed_in_uncommitted_and_without_git(self):
        self.write(f"{self.repo}/tests/test_there.py", ONE)
        self.commit("the main copy passes")
        other = f"{self.home}/other"
        self.git("worktree", "add", "-q", other, "-b", "other")
        self.write(f"{other}/tests/test_there.py", "raise SystemExit('this is the worktree')\n")
        r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "test"], cwd=f"{other}/tests", env=self.env(), capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("this is the worktree", r.stderr)
        self.assertIn(f"testing {other}, with 1 uncommitted change(s).", r.stdout)

    def test_a_run_started_by_git_itself_leaves_the_repo_as_it_was(self):
        other = f"{self.repo}-side"
        self.git("worktree", "add", "-q", other, "-b", "side")
        self.git("remote", "add", "origin", "/nowhere")
        gitdir = subprocess.run(["git", "-C", other, "rev-parse", "--git-dir"], capture_output=True, text=True, check=True).stdout.strip()
        code = f"import sys\nsys.path.insert(0, {ROOT + '/tools'!r})\nimport one_run\none_run.copy_of({other!r}, sys.argv[1])"
        with tempfile.TemporaryDirectory() as work:  # as git starts an alias or `rebase --exec` in a worktree
            subprocess.run([sys.executable, "-c", code, f"{work}/copy"], env={**os.environ, "GIT_DIR": gitdir}, check=True, capture_output=True)
        said = lambda *args: subprocess.run(["git", "-C", other, *args], capture_output=True, text=True).stdout.strip()
        self.assertEqual((said("remote"), said("symbolic-ref", "-q", "HEAD")), ("origin", "refs/heads/side"))

    def test_a_second_run_waits_and_an_install_goes_first(self):
        first = self.begin("test", cwd=self.folder("A", self.slow_test("A")))
        self.until(lambda: "A start" in self.log())
        second = self.begin("test", cwd=self.folder("B", self.slow_test("B")))
        self.until(lambda: "waiting:" in second.said())
        self.write(f"{self.repo}/tests/test_c.py", self.slow_test("C"))
        self.commit("the install's test")
        third = self.begin("install", "mac")
        self.until(lambda: "waiting:" in third.said())
        time.sleep(1.5)  # long enough for either to start, if it would
        self.assertEqual(self.log(), ["A start"])
        self.write(f"{self.home}/go", "")
        for p in (first, second, third):
            self.assertEqual(p.wait(timeout=60), 0, p.said())
        self.assertEqual(self.log(), ["A start", "A end", "C start", "C end", "B start", "B end"])

    def test_the_files_that_run_alone_run_after_the_others_and_as_many_at_a_time_as_is_set(self):
        at = self.folder("A", self.slow_test("A"))
        for name in ("gi", "said"):  # two of `ALONE`
            self.write(f"{at}/tests/test_{name}.py", self.slow_test(name))
        run = self.begin("test", cwd=at)
        self.until(lambda: "A start" in self.log())
        time.sleep(1.5)  # long enough for one of the others to start, if it would
        self.assertEqual(self.log(), ["A start"])
        self.write(f"{self.home}/go", "")
        self.assertEqual(run.wait(timeout=60), 0, run.said())
        os.remove(f"{self.home}/go")
        os.remove(f"{self.home}/log")
        os.remove(f"{at}/tests/test_a.py")
        run = self.begin("test", cwd=at)
        at_once = min(one_run.ALONE_SIDE, 2)  # also right once it is put back to 1
        self.until(lambda: len(self.log()) >= at_once, 20)
        time.sleep(1.5)
        self.assertEqual(sorted(self.log()), ["gi start", "said start"][:at_once])
        self.write(f"{self.home}/go", "")
        self.assertEqual(run.wait(timeout=60), 0, run.said())

    def test_a_killed_run_does_not_leave_the_queue_shut(self):
        first = self.begin("test", cwd=self.folder("A", self.slow_test("A")))
        self.until(lambda: "A start" in self.log())
        first.kill()  # no chance to tidy up
        first.wait()
        self.write(f"{self.home}/go", "")  # what it left running ends by itself
        second = self.begin("test", cwd=self.folder("B", self.slow_test("B")))
        self.assertEqual(second.wait(timeout=60), 0, second.said())
        self.assertNotIn("waiting:", second.said())

    def test_a_stopped_run_takes_its_tests_with_it(self):
        first = self.begin("test", cwd=self.folder("A", self.slow_test("A")))
        self.until(lambda: "A start" in self.log())
        first.terminate()
        first.wait(timeout=30)
        pid = int(self.read(f"{self.home}/pid-A"))

        def gone():
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                return True
            return False
        self.until(gone, 10)


class Kill(unittest.TestCase):
    def test_a_program_that_one_signal_misses_is_killed_too(self):
        """One `killpg` can miss a program that is just starting. Here the first one reaches the leader alone."""
        p = subprocess.Popen(["/bin/sh", "-c", "sleep 30 & echo up; wait"], stdout=subprocess.PIPE, start_new_session=True)
        self.addCleanup(p.stdout.close)
        self.addCleanup(p.wait)
        self.addCleanup(one_run._kill, p)
        p.stdout.readline()
        real, sent = os.killpg, []

        def killpg(group, how):
            sent.append(group)
            if len(sent) == 1:
                return os.kill(group, how)
            real(group, how)

        with mock.patch.object(one_run.os, "killpg", killpg):
            one_run._kill(p)
        p.communicate(timeout=10)  # ends when nothing holds the pipe
        self.assertEqual(set(sent), {p.pid})

    def test_a_number_that_was_given_back_is_left_alone(self):
        p = subprocess.Popen(["/usr/bin/true"], start_new_session=True)
        p.wait()
        with mock.patch.object(one_run.os, "killpg") as killpg:
            one_run._kill(p)
        killpg.assert_not_called()


# A `task-session` that answers each reading command with the saved example beside it, and reads and writes "today's data" on the way
FAKE = """#!/usr/bin/env python3
import json, os, sys, time
here = os.path.dirname(os.path.realpath(__file__))
name = {"projects-at-a-glance": "glance"}.get(sys.argv[1], sys.argv[1])
with open(f"{here}/../shapes/task-session-{name}.json") as f:
    out = json.load(f)
state = os.path.expanduser("~/.local/state/task-session")
if os.path.exists(f"{state}/state.json"):
    with open(f"{state}/state.json") as f:
        today = json.load(f)
    with open(f"{state}/written-by-the-new-copy", "w") as f:
        f.write("x")
"""


class PassedRun(Scene):
    """A whole run that passed counts for exactly the same files (vault: faster building, part 1)."""

    def ran(self):
        return len(self.log())

    def suite(self):
        self.write(f"{self.repo}/tests/test_a.py", f"open({self.home + '/log'!r}, 'a').write('a\\n')\n" + ONE)
        self.commit("one test")

    def tool(self, *args, cwd=None):
        return subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", *args], cwd=cwd or self.home, env=self.env(), capture_output=True, text=True)

    def test_an_install_of_the_same_files_skips_the_tests_and_says_which_run_it_trusts(self):
        self.suite()
        r = self.tool("test", cwd=self.repo)
        self.assertEqual((r.returncode, self.ran()), (0, 1), r.stdout + r.stderr)
        r = self.tool("install", "mac")
        self.assertIn("TESTS SKIPPED", r.stdout, r.stdout + r.stderr)
        self.assertIn(os.path.realpath(self.repo), r.stdout.split("TESTS SKIPPED")[1].split("\n")[0])
        self.assertEqual(self.ran(), 1)

    def test_an_install_that_skips_the_tests_does_not_wait_for_a_run(self):
        self.suite()
        self.assertEqual(self.tool("test", cwd=self.repo).returncode, 0)
        run = self.begin("test", cwd=self.folder("B", self.slow_test("B")))
        self.until(lambda: "B start" in self.log())
        install = self.begin("install", "mac")
        self.assertEqual(install.wait(timeout=30), 0, install.said())
        self.assertIn("TESTS SKIPPED", install.said())
        self.assertNotIn("B end", self.log())
        self.write(f"{self.home}/go", "")
        self.assertEqual(run.wait(timeout=60), 0, run.said())

    def test_an_install_that_skips_the_tests_still_waits_for_another_install(self):
        self.suite()
        self.assertEqual(self.tool("test", cwd=self.repo).returncode, 0)
        os.makedirs(f"{self.home}/.local/state/global-inbox", exist_ok=True)
        with open(f"{self.home}/.local/state/global-inbox/test-one-install", "a") as another:
            fcntl.flock(another, fcntl.LOCK_EX)
            install = self.begin("install", "mac")
            self.until(lambda: "waiting:" in install.said())
            time.sleep(1.5)
            self.assertIsNone(install.poll(), install.said())
        self.assertEqual(install.wait(timeout=60), 0, install.said())

    def test_a_passed_whole_run_keeps_each_files_seconds(self):
        self.suite()
        kept = f"{self.home}/.local/state/global-inbox/whole-runs.jsonl"
        self.assertEqual(self.begin("test", "--part", "1/1", cwd=self.repo).wait(60), 0)
        self.assertFalse(os.path.exists(kept))  # a part is no whole run
        for _ in range(2):
            self.assertEqual(self.tool("test", cwd=self.repo).returncode, 0)
        runs = [json.loads(line) for line in self.read(kept).splitlines()]
        self.assertEqual([sorted(r["files"]) for r in runs], [["test_a.py"]] * 2)
        self.assertLessEqual({"at", "seconds", "sid"}, set(runs[0]))
        self.write(f"{self.repo}/tests/test_b.py", "raise SystemExit('no')\n")
        self.commit("a bad one")
        self.assertEqual(self.tool("test", cwd=self.repo).returncode, 1)
        self.assertEqual(len(self.read(kept).splitlines()), 2)

    def test_one_byte_more_and_the_install_runs_everything(self):
        self.suite()
        self.assertEqual(self.tool("test", cwd=self.repo).returncode, 0)
        self.write(f"{self.repo}/notes.txt", "x")
        self.commit("a new file")
        r = self.tool("install", "mac")
        self.assertNotIn("TESTS SKIPPED", r.stdout)
        self.assertEqual(self.ran(), 2, r.stdout + r.stderr)

    def test_a_run_that_skipped_a_test_passes_but_does_not_count(self):
        """What it skipped for want of a browser, or behind a fence, the install may be able to run."""
        self.write(f"{self.repo}/tests/test_a.py", f"open({self.home + '/log'!r}, 'a').write('a\\n')\n" + ONE)
        self.write(f"{self.repo}/tests/test_b.py", "import unittest\nclass B(unittest.TestCase):\n    def test_b(self): pass\n"
                   "    def test_c(self): self.skipTest('no browser')\nunittest.main()\n")
        self.commit("one is skipped")
        r = self.tool("test", cwd=self.repo)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("doesn't count for an install", r.stdout)
        self.assertNotIn("TESTS SKIPPED", self.tool("install", "mac").stdout)
        self.assertEqual(self.ran(), 2)

    def test_what_makes_a_passed_run_stop_counting(self):
        copy, node = f"{self.home}/copy", shutil.which("node")
        for name in ("bin/global-inbox", "tools/one_run.py", "tools/practice_lock.py", "tests/test_a.py"):
            os.makedirs(os.path.dirname(f"{copy}/{name}"), exist_ok=True)
            self.write(f"{copy}/{name}", name)
        os.makedirs(f"{copy}/.git")
        with mock.patch.dict(os.environ, HOME=self.home):
            key = one_run.fingerprint(copy, node)
            trusted = lambda: one_run.trusted(one_run.fingerprint(copy, node), copy)[0]
            self.assertIsNone(trusted())
            one_run.write_passed(key, copy, "/somewhere", 3, 60)
            self.assertEqual(trusted()["root"], "/somewhere")
            self.write(f"{copy}/.git/HEAD", "history isn't a file that was tested")
            self.assertTrue(trusted())
            for what, change, back in (
                    ("one byte", lambda: self.write(f"{copy}/tests/test_a.py", "tests/test_a.pz"), lambda: self.write(f"{copy}/tests/test_a.py", "tests/test_a.py")),
                    ("a new file", lambda: self.write(f"{copy}/new", ""), lambda: os.remove(f"{copy}/new")),
                    ("a missing file", lambda: os.rename(f"{copy}/tests/test_a.py", f"{self.home}/aside"), lambda: os.rename(f"{self.home}/aside", f"{copy}/tests/test_a.py")),
                    ("made runnable", lambda: os.chmod(f"{copy}/tests/test_a.py", 0o755), lambda: os.chmod(f"{copy}/tests/test_a.py", 0o644))):
                with self.subTest(what):
                    change()
                    self.assertIsNone(trusted())
                    back()
                    self.assertTrue(trusted())
            with self.subTest("another Python"), mock.patch.object(sys, "version", "3.0.0"):
                self.assertIsNone(trusted())
            with self.subTest("another node"), mock.patch.object(one_run, "version_of", lambda _: "v0.0.1"):
                self.assertIsNone(trusted())
            with self.subTest("another macOS"), mock.patch.object(one_run.platform, "platform", lambda: "macOS-1"):
                self.assertIsNone(trusted())
            with self.subTest("another language"), mock.patch.dict(os.environ, LANG="xx_XX.UTF-8"):
                self.assertIsNone(trusted())
            with self.subTest("24 hours"), mock.patch.object(time, "time", lambda now=time.time(): now + 24 * 3600 + 1):
                self.assertIsNone(trusted())
            with self.subTest("a clock put back"), mock.patch.object(time, "time", lambda now=time.time(): now - 3600):
                self.assertIsNone(trusted())
            with self.subTest("another runner than the install's"):
                other = f"{self.home}/other"
                shutil.copytree(copy, other)
                self.write(f"{other}/tools/one_run.py", "another")
                self.assertIsNone(one_run.trusted(key, other)[0])
            record = f"{self.home}/.local/state/global-inbox/passed/{key}.json"
            for what, words in (("by hand", json.dumps({"at": time.time(), "root": "/x", "files": 3, "seconds": 1})),
                                ("a real one, changed", self.read(record).replace("/somewhere", "/elsewhere")), ("not JSON", "passed")):
                with self.subTest(what):
                    self.write(record, words)
                    found, why = one_run.trusted(key, copy)
                    self.assertIsNone(found)
                    self.assertIn("wasn't written by a run", why)

    def test_a_later_run_that_fails_or_is_cut_off_takes_the_pass_back(self):
        flag = f"{self.home}/fail"
        self.write(f"{self.repo}/tests/test_a.py", f"import os\nassert not os.path.exists({flag!r})\n" + ONE)
        self.commit("fails when told")
        passed = f"{self.home}/.local/state/global-inbox/passed"
        self.assertEqual(self.tool("test", cwd=self.repo).returncode, 0)
        self.assertEqual(len(os.listdir(passed)), 1)
        self.write(flag, "")
        self.assertEqual(self.tool("test", cwd=self.repo).returncode, 1)
        self.assertEqual(os.listdir(passed), [])
        os.remove(flag)
        self.assertEqual(self.tool("test", cwd=self.repo).returncode, 0)
        self.write(f"{self.repo}/tests/test_a.py", self.slow_test("B"))
        self.write(f"{self.home}/go", "")
        self.assertEqual(self.tool("test", cwd=self.repo).returncode, 0)
        before = sorted(os.listdir(passed))
        self.assertEqual(len(before), 2)  # the first files' pass is still theirs
        os.remove(f"{self.home}/go")
        os.remove(f"{self.home}/log")
        p = self.begin("test", cwd=self.repo)
        self.until(lambda: "B start" in self.log())
        p.kill()
        p.wait()
        self.assertEqual(len(os.listdir(passed)), 1, "the same files' earlier pass went when the run that was cut off began")
        self.write(f"{self.home}/go", "")


class NobodyWaits(Scene):
    """`test --tell`: the whole run goes on by itself and says how it ended (vault: faster building, part 2)."""

    SID = "11111111-1111-1111-1111-111111111111"

    def env(self):
        return {**super().env(), "CLAUDE_CODE_SESSION_ID": self.SID}

    def suite(self, test):
        self.write(f"{self.repo}/tests/test_a.py", test)
        self.write(f"{self.repo}/bin/task-session", "import json, sys\n"  # A stand-in: what was told, to whom
                   f"open({self.home + '/told'!r}, 'a').write(json.dumps(sys.argv[1:]) + '\\n')\n")
        self.commit("one test")

    def told(self):
        path = f"{self.home}/told"
        return [json.loads(line) for line in self.read(path).splitlines()] if os.path.exists(path) else []

    def waits(self):
        folder = f"{self.home}/.local/state/task-session/test-waits"
        return sorted(f for f in os.listdir(folder) if f.endswith(".json")) if os.path.isdir(folder) else []

    def start(self, command=None):
        r = subprocess.run([sys.executable, f"{command or self.repo}/bin/global-inbox", "test", "--tell"], cwd=self.repo, env=self.env(),
                           capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        return r.stdout

    def test_it_comes_back_at_once_and_after_a_pass_only_the_desk_has_one_line(self):
        self.suite(self.slow_test("A"))
        self.assertIn("safe if the whole run passes", self.start())
        self.until(lambda: "A start" in self.log())
        self.assertEqual((self.told(), len(self.waits())), ([], 1))
        with open(f"{self.home}/.local/state/task-session/test-waits/{self.waits()[0]}") as f:
            self.assertFalse(one_run._take(f), "a run under way holds its note, or `look` calls it dead")
        self.write(f"{self.home}/go", "")
        self.until(lambda: self.told() and not self.waits())
        (command, text), = self.told()  # no --session: nobody was woken
        self.assertEqual(command, "tell")
        self.assertIn("PASSED", text)
        self.assertIn("main", text)
        self.assertEqual(len(os.listdir(f"{self.home}/.local/state/global-inbox/passed")), 1)

    def test_a_pass_with_a_skipped_test_says_it_does_not_count(self):
        self.suite("import unittest\nclass A(unittest.TestCase):\n    def test_a(self): pass\n    @unittest.skip('no')\n    def test_b(self): pass\nunittest.main()\n")
        self.start()
        self.until(lambda: self.told() and not self.waits())
        self.assertIn("PASSED", self.told()[0][1])
        self.assertIn("1 test(s) were skipped (or there is no git), so it doesn't count for an install", self.told()[0][1])

    def two_branches(self, a, b):
        """`main` with a test, and two branches cut from it, each with one more file."""
        self.suite(ONE)
        self.git("branch", "-M", "main")
        for name, (path, text) in (("one", a), ("two", b)):
            self.git("switch", "-q", "-c", name, "main")
            self.write(f"{self.repo}/{path}", text)
            self.commit(name)
        self.git("switch", "-q", "main")
        self.git("config", "user.name", "t")  # the command merges by itself
        self.git("config", "user.email", "t@t")

    def state(self):
        """What must stay: every branch but a joined one, and what the folder stands on."""
        r = subprocess.run(["git", "-C", self.repo, "for-each-ref", "--format=%(refname) %(objectname)", "refs/heads"], capture_output=True, text=True)
        head = subprocess.run(["git", "-C", self.repo, "status", "--porcelain", "--branch"], capture_output=True, text=True).stdout
        return [line for line in r.stdout.splitlines() if "/join-" not in line], head

    def head(self, branch):
        return subprocess.run(["git", "-C", self.repo, "rev-parse", "-q", "--verify", f"refs/heads/{branch}"], capture_output=True, text=True).stdout.strip()

    def join(self, *branches):
        """Each with the commit it is on, unless the test names one."""
        names = [b if "=" in b else f"{b}={self.head(b)[:7] or '0000000'}" for b in branches]
        return subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "test", "--tell", "--join", *names], cwd=self.repo,
                              env=self.env(), capture_output=True, text=True, timeout=30)

    def joined(self):
        return sorted(os.listdir(f"{self.repo}-wt")) if os.path.isdir(f"{self.repo}-wt") else []

    def test_joined_branches_get_one_run_and_the_line_names_them(self):
        self.two_branches(("tests/test_b.py", ONE), ("tests/test_c.py", ONE))
        before = self.state()
        r = self.join("one", "two")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.until(lambda: self.told() and not self.waits())
        (_, text), = self.told()
        self.assertRegex(text, r"join-\S+ .*holding one \(\w{7}\) and two \(\w{7}\), PASSED: 3 files")
        self.assertEqual(self.state(), before)

    def test_a_failure_names_the_test_and_the_branches(self):
        self.two_branches(("tests/test_b.py", ONE.replace("pass", "self.fail()")), ("tests/test_c.py", ONE))
        before = self.state()
        self.assertEqual(self.join("one", "two").returncode, 0)
        self.until(lambda: self.told() and not self.waits())
        text = self.told()[-1][1]
        self.assertRegex(text, r"holding one \(\w{7}\) and two \(\w{7}\), FAILED: tests/test_b\.py\.")
        self.assertEqual(self.state(), before)

    def test_a_conflict_is_named_and_nothing_is_run_or_kept(self):
        self.two_branches(("same.txt", "one\n"), ("same.txt", "two\n"))
        before = self.state()
        r = self.join("one", "two")
        self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
        self.assertIn("two doesn't merge onto main + one, in same.txt.", r.stderr)
        self.assertEqual((self.state(), self.joined(), self.told(), self.waits()), (before, [], [], []))
        branches = subprocess.run(["git", "-C", self.repo, "branch"], capture_output=True, text=True).stdout
        self.assertNotIn("join-", branches)

    def test_a_name_that_is_no_branch_or_nothing_new_makes_nothing(self):
        self.two_branches(("tests/test_b.py", ONE), ("tests/test_c.py", ONE))
        for name in ("three", "main"):
            r = self.join("one", name)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn(name, r.stderr)
        self.assertEqual((self.joined(), self.waits()), ([], []))

    def test_only_the_commit_a_review_ended_with_is_joined(self):
        self.two_branches(("tests/test_b.py", ONE), ("tests/test_c.py", ONE))
        reviewed = self.head("two")[:7]
        self.git("switch", "-q", "two")
        self.write(f"{self.repo}/late.txt", "after the review\n")
        self.commit("late")
        self.git("switch", "-q", "main")
        for name in (f"two={reviewed}", "two=", "two=two", "two=HEAD"):
            r = self.join("one", name)
            self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
            self.assertIn(f"two is on {self.head('two')[:7]}", r.stderr)
        self.assertEqual((self.joined(), self.waits(), self.told()), ([], [], []))

    def test_what_goes_in_is_said_before_the_run_starts(self):
        self.two_branches(("tests/test_b.py", ONE), ("tests/test_c.py", ONE))
        out = self.join("one", "two").stdout
        self.until(lambda: self.told() and not self.waits())
        for name in ("one", "two"):
            self.assertIn(f"{name} ({self.head(name)[:7]}): 1 commit(s) that main hasn't", out.split("The whole run of")[0])

    def test_a_join_stopped_halfway_leaves_nothing(self):
        self.two_branches(("tests/test_b.py", ONE), ("tests/test_c.py", ONE))
        self.write(f"{self.home}/hooks/commit-msg", f"#!/bin/sh\nkill -INT $(cat {self.home}/pid)\nsleep 1\n", 0o755)  # Ctrl-C during the second merge
        self.git("config", "core.hookspath", f"{self.home}/hooks")
        before = self.state()
        def ready():  # a run in the background has Ctrl-C ignored in every child
            signal.signal(signal.SIGINT, signal.SIG_DFL)
            self.write(f"{self.home}/pid", str(os.getpid()))
        p = subprocess.Popen([sys.executable, f"{self.repo}/bin/global-inbox", "test", "--tell", "--join", f"one={self.head('one')}", f"two={self.head('two')}"],
                             cwd=self.repo, env=self.env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, preexec_fn=ready)
        out = p.communicate(timeout=30)[0]
        self.assertNotEqual(p.returncode, 0, out)
        branches = subprocess.run(["git", "-C", self.repo, "branch"], capture_output=True, text=True).stdout
        self.assertNotIn("join-", branches)
        self.assertEqual((self.state(), self.joined(), self.waits()), (before, [], []))

    def on_github(self, say, command="repo"):
        """The made-up repo as the public clone: GitHub is a repo in a folder, `gh` a stand-in that answers `say`."""
        self.suite(f"open({self.home + '/log'!r}, 'a').write('a\\n')\n" + ONE)
        self.write(f"{self.home}/stand-ins/gh", github.GH.format(python=sys.executable, home=self.home), 0o755)
        self.write(f"{self.home}/hooks/pre-push", "#!/bin/sh\nexit 0\n", 0o755)
        subprocess.run(["git", "init", "-q", "--bare", f"{self.home}/github.git"], check=True)
        self.git("branch", "-M", "main")
        for name, value in (("remote.origin.url", "https://github.com/made-up/repo.git"), ("remote.origin.pushurl", f"{self.home}/github.git"),
                            ("core.hookspath", f"{self.home}/hooks"), ("globalinbox.public", "true")):
            self.git("config", name, value)
        self.write(f"{self.home}/say", say)
        self.write(f"{self.home}/sha", subprocess.run(["git", "-C", self.repo, "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
        self.assertIn("on GitHub's Macs", self.start(f"{self.home}/{command}" if command != "repo" else None))
        self.until(lambda: self.told() and not self.waits())
        return self.told()[-1][1]

    def test_a_pass_on_githubs_macs_runs_nothing_here_and_an_install_takes_it(self):
        self.assertRegex(self.on_github("passed"), r"PASSED: 1 files in \d+ seconds, on GitHub's Macs\.")
        self.assertEqual(self.log(), [])
        r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "install", "mac"], cwd=self.home, env=self.env(), capture_output=True, text=True)
        self.assertIn("1 test files on GitHub's Macs at", r.stdout, r.stdout + r.stderr)
        self.assertNotIn("with this Python", r.stdout)  # GitHub's are its own
        self.assertEqual(self.log(), [])

    def test_a_pass_there_is_noted_for_the_runner_that_ran_there(self):
        """The command typed may be an older one than the commit's, which is what GitHub runs: at an install that one's pass isn't its own."""
        self.suite(ONE)  # the stand-in for `task-session` too
        for folder in ("bin", "tools", "core"):
            shutil.copytree(f"{self.repo}/{folder}", f"{self.home}/older/{folder}", symlinks=True)
        with open(f"{self.home}/older/tools/one_run.py", "a") as f:
            f.write("# older\n")
        self.assertIn("on GitHub's Macs.", self.on_github("passed", "older"))
        folder = f"{self.home}/.local/state/global-inbox/passed"
        record = json.loads(self.read(f"{folder}/{os.listdir(folder)[0]}"))
        self.assertEqual(record["runner"], one_run._runner(self.repo))

    def test_a_failure_on_githubs_macs_runs_the_tests_here_and_says_so(self):
        said = self.on_github("failed")
        self.assertIn("It ran here, not on GitHub: it didn't pass on GitHub (tests (3): failure).", said)
        self.assertIn("PASSED", said)
        self.assertEqual(self.log(), ["a"])

    def test_started_with_ctrl_c_ignored_the_run_has_it_back(self):
        """As under `nohup … &`: every child would ignore it too, and a test that sends it to a worker waits for nothing."""
        self.suite("import signal\nassert signal.getsignal(signal.SIGINT) is signal.default_int_handler, 'Ctrl-C is ignored'\n" + ONE)
        subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "test", "--tell"], cwd=self.repo, env=self.env(), capture_output=True,
                       timeout=30, check=True, preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_IGN))
        self.until(lambda: self.told() and not self.waits())
        self.assertIn("PASSED", self.told()[-1][1])

    def test_after_a_failure_the_session_has_the_failed_files_and_the_desk_one_line(self):
        self.suite("raise SystemExit('the kettle is cold')\n")
        self.start()
        self.until(lambda: len(self.told()) == 2 and not self.waits())
        session, desk = sorted(self.told(), key=lambda a: "--session" not in a)
        self.assertEqual(session[2:], ["--session", self.SID])
        self.assertIn("tests/test_a.py", session[1])
        self.assertIn("the kettle is cold", session[1])
        self.assertEqual(len(desk), 2)
        self.assertIn("FAILED", desk[1])
        self.assertNotIn("the kettle", desk[1])

    def test_output_that_tell_refuses_still_leaves_the_session_the_failed_files(self):
        self.suite("raise SystemExit('NOTKEPT')\n")
        with open(f"{self.repo}/bin/task-session", "a") as f:
            f.write("sys.exit(1 if 'NOTKEPT' in sys.argv[2] else 0)\n")  # as of words that aren't saved
        self.commit("it refuses some words")
        self.start()
        self.until(lambda: len(self.told()) == 3 and not self.waits())
        kept, = [a for a in self.told() if "--session" in a and "NOTKEPT" not in a[1]]
        self.assertIn("tests/test_a.py", kept[1])

    def test_a_run_that_dies_is_said_and_one_whose_watcher_dies_is_left_to_be_found(self):
        self.suite(self.slow_test("A"))
        self.start()
        self.until(lambda: "A start" in self.log())
        note = json.loads(self.read(f"{self.home}/.local/state/task-session/test-waits/{self.waits()[0]}"))
        os.kill(note["run"], signal.SIGKILL)
        self.until(lambda: self.told() and not self.waits())
        (_, text), = self.told()
        self.assertIn("did not pass", text)
        os.remove(f"{self.home}/told")
        os.remove(f"{self.home}/log")
        self.start()
        self.until(lambda: "A start" in self.log())
        note = json.loads(self.read(f"{self.home}/.local/state/task-session/test-waits/{self.waits()[0]}"))
        os.killpg(note["watcher"], signal.SIGKILL)  # as a restart of the Mac would
        with open(f"{self.home}/.local/state/task-session/test-waits/{self.waits()[0]}") as f:
            self.until(lambda: one_run._take(f))  # its lock is free: `task-session look` says it
        self.assertEqual(self.told(), [])
        self.write(f"{self.home}/go", "")

    def test_uncommitted_changes_are_refused(self):
        self.suite(ONE)
        self.write(f"{self.repo}/new", "x")
        r = subprocess.run([sys.executable, f"{self.repo}/bin/global-inbox", "test", "--tell"], cwd=self.repo, env=self.env(), capture_output=True, text=True)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("uncommitted", r.stderr)


class Rehearsal(Scene):
    def setUp(self):
        super().setUp()
        shutil.copytree(f"{ROOT}/shapes", f"{self.repo}/shapes")
        self.fake("print(json.dumps(out))\n")
        self.commit("answers as the shapes say")
        self.run_tool("install", "mac")
        self.state = f"{self.home}/.local/state/task-session"
        self.vault = f"{self.home}/Documents/mynotes"
        self.write(f"{self.state}/state.json", json.dumps({"main": None, "in_main": []}))
        self.write(f"{self.vault}/areas/work/paint/paint.md", f"{SECRET}\n")
        self.write(f"{self.vault}/private/Diary/a.md", f"{SECRET}\n")
        self.write(f"{self.vault}/areas/private/b.md", f"{SECRET}\n")
        self.write(f"{self.home}/.local/state/gi/private.jsonl", json.dumps({"id": "s1", "how": None, "words": {"text": SECRET}}) + "\n")
        self.work = f"{self.home}/.local/state/global-inbox/rehearsal"

    def fake(self, end):
        self.write(f"{self.repo}/bin/task-session", FAKE + end, 0o755)

    def data(self):
        out = {}
        for top in (self.state, self.vault):
            for at, _, names in os.walk(top):
                for n in names:
                    out[f"{at}/{n}"] = self.read(f"{at}/{n}")
        return out

    def stopped(self, out):
        self.assertIn("Nothing changed", out)
        self.assertNotIn(SECRET, out)
        self.assertFalse(os.path.exists(self.work))
        self.assertFalse(os.path.exists(f"{self.home}/.local/share/global-inbox/versions/2"))
        self.assertNotIn("mac-2", subprocess.run(["git", "-C", self.repo, "tag"], capture_output=True, text=True).stdout)
        self.assertEqual(os.readlink(f"{self.bin}/task-session"), f"{self.home}/.local/share/global-inbox/versions/1/bin/task-session")

    def test_a_shape_that_does_not_match_stops_the_install_and_prints_no_word_of_the_data(self):
        self.fake(f"if sys.argv[1] == 'board':\n    out['columns']['todo'][0].pop('priority')\n    out['columns'][sys.argv[0][:0] + 'zebra' + 'secret'] = []\n"
                  "print(json.dumps(out))\n")
        self.commit("a field gone")
        before = self.data()
        out = self.run_tool("install", "mac", code=1)
        self.assertIn("rehearsal: `task-session board`: $.columns.todo[].priority: missing", out)
        self.assertIn("(a name of its own)", out)
        self.stopped(out)
        self.assertEqual(self.data(), before)

    def test_it_runs_on_a_copy_that_has_the_data_and_nothing_private(self):
        notes = 'os.path.expanduser("~/Documents/mynotes")'
        self.fake(f"""v = {notes}
if os.path.exists(f"{{state}}/state.json") and os.path.basename(os.path.expanduser("~")) == "new":
    ok = os.path.exists(f"{{v}}/areas/work/paint/paint.md") and not os.path.exists(f"{{v}}/private") and not os.path.exists(f"{{v}}/areas/private")
    if not ok:
        sys.exit("ValueError: the copy is wrong")
print(json.dumps(out))
""")
        self.commit("looks at its copy")
        before = self.data()
        out = self.run_tool("install", "mac")
        self.assertIn("rehearsal: 8 reading command(s) of the new copy gave their shapes", out)
        self.assertFalse(os.path.exists(self.work))
        self.assertFalse(os.path.exists(f"{self.state}/written-by-the-new-copy.rehearsed"))
        after = self.data()
        after.pop(f"{self.state}/written-by-the-new-copy", None)  # the check after the switch runs the live one for real
        self.assertEqual(after, before)

    def test_a_command_that_fails_only_in_the_new_copy_stops_the_install(self):
        self.fake(f"if sys.argv[1] == 'cards':\n    raise KeyError('{SECRET}')\nprint(json.dumps(out))\n")
        self.commit("cards breaks")
        out = self.run_tool("install", "mac", code=1)
        self.assertIn("`task-session cards` fails on today's data (KeyError); the live one doesn't", out)
        self.stopped(out)

    def test_the_copy_is_removed_after_a_stop_and_what_a_kill_left_goes_next_time(self):
        self.fake(f"if os.path.basename(os.path.expanduser('~')) == 'new':\n    open({self.home + '/reading'!r}, 'w').close()\n    time.sleep(30)\n"
                  "print(json.dumps(out))\n")
        self.commit("slow to read")
        p = self.begin("install", "mac")
        self.until(lambda: os.path.exists(f"{self.home}/reading"))
        self.assertTrue(os.path.isdir(self.work))
        p.terminate()
        p.wait(timeout=60)
        self.assertFalse(os.path.exists(self.work))
        self.write(f"{self.work}/new/left-by-a-kill", SECRET)
        os.remove(f"{self.home}/reading")
        p = self.begin("install", "mac")
        self.until(lambda: os.path.exists(f"{self.home}/reading"))
        self.assertFalse(os.path.exists(f"{self.work}/new/left-by-a-kill"))
        p.terminate()
        p.wait(timeout=60)

    def test_a_stop_during_the_removal_leaves_no_copy(self):
        """Ctrl-C twice, or a closed window and then a kill; and a first stop that comes while the copy is being removed."""
        real = shutil.rmtree

        def stopped_meanwhile(path, **more):
            os.kill(os.getpid(), signal.SIGTERM)
            os.kill(os.getpid(), signal.SIGINT)
            real(path, **more)

        for first in (True, False):
            with self.subTest(stopped_before=first):
                self.write(f"{self.work}/new/copy", SECRET)
                with self.assertRaises(KeyboardInterrupt), rehearse._stoppable():
                    try:
                        if first:
                            os.kill(os.getpid(), signal.SIGHUP)
                            time.sleep(5)
                    finally:
                        with mock.patch.object(shutil, "rmtree", stopped_meanwhile):
                            rehearse._remove(self.work)
                self.assertFalse(os.path.exists(self.work))

    def test_the_commands_of_the_copy_run_locked_to_it(self):
        """Inside a test the outer lock stands in; from a terminal each command gets the practice lock, writing only in the copy."""
        with mock.patch.object(practice_lock, "locked", return_value=False), mock.patch.object(subprocess, "run") as ran:
            rehearse._read("/copy", "/made", "task-session", ("board",))
        command = ran.call_args[0][0]
        self.assertEqual(command[:2], [practice_lock.SANDBOX, "-p"])
        self.assertIn('(allow file-write* (subpath "/made")', command[2])
        self.assertIn("(deny network*)", command[2])
        self.assertEqual(ran.call_args[1]["env"]["HOME"], "/made")


if __name__ == "__main__":
    unittest.main()
