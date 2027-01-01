"""`monthly-review`, the one command that starts the monthly review now or tonight."""
import contextlib
import datetime as dt
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

from paths import ROOT

SCRIPT = f"{ROOT}/skills/orchestrator/bin/monthly-review"
PLANNED, RUNNING = "global-inbox-monthly-review.planned", "global-inbox-monthly-review.lock"


class MonthlyReview(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.folder = f"{self.home}/vault/areas/work/making/side-efforts/global-inbox"
        os.makedirs(self.folder)
        os.makedirs(f"{self.home}/repos/global-inbox")
        self.put(".config/gi/settings.json", json.dumps({"me": "sam", "vault": f"{self.home}/vault", "repos_folder": f"{self.home}/repos"}))
        self.program(".claude/skills/project/bin/launch", 'printf "%s\\n" "$PWD" "$@" > "$HOME/launched"; env > "$HOME/launched.env"; sleep "${NAP:-0}"; exit "${CODE:-0}"')
        self.program(".local/bin/task-session", 'printf "%s\\n" "$@" > "$HOME/reported"')
        self.env = {"HOME": self.home, "PATH": "/usr/bin:/bin", "CLAUDECODE": "1", "CLAUDE_CODE_SESSION_ID": "of-the-desk"}

    def put(self, name, text):
        os.makedirs(os.path.dirname(f"{self.home}/{name}"), exist_ok=True)
        with open(f"{self.home}/{name}", "w") as f:
            f.write(text)

    def program(self, name, body):
        self.put(name, f"#!/bin/sh\n{body}\n")
        os.chmod(f"{self.home}/{name}", 0o755)

    def run_it(self, *args, **env):
        return subprocess.run([sys.executable, SCRIPT, *args], capture_output=True, text=True, env={**self.env, **env})

    def lines(self, name, wait=10):
        until = time.time() + wait
        while time.time() < until:
            if os.path.exists(f"{self.home}/{name}") and os.path.getsize(f"{self.home}/{name}"):
                time.sleep(0.2)
                with open(f"{self.home}/{name}") as f:
                    return f.read().split("\n")
            time.sleep(0.05)
        self.fail(f"{name} never came")

    def test_now_starts_one_review_with_a_real_limit_and_does_not_wait_for_it(self):
        began = time.time()
        r = self.run_it("now", NAP="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertLess(time.time() - began, 2.5)
        said = self.lines("launched")
        self.assertEqual(said[0], self.folder)
        self.assertEqual(said[1], "docs")  # the kind that takes no step on a topic
        for pair in (("--model", "opus"), ("--effort", "medium"), ("--topic", "Monthly review"), ("--project", "global-inbox"), ("--max-budget-usd", "10")):
            self.assertEqual(said[said.index(pair[0]) + 1], pair[1])
        self.assertIn("--print", said)
        self.assertIn(f"--add-dir={self.home}/repos/global-inbox", said)
        self.assertIn("--dispatched", said)
        env = "\n".join(self.lines("launched.env"))
        self.assertNotIn("CLAUDECODE=", env)
        self.assertNotIn("of-the-desk", env)

    def alive(self, name):
        """The process that holds this lock file, or None."""
        with contextlib.suppress(FileNotFoundError), open(f"{self.home}/.local/state/{name}") as f:
            try:
                fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
            except BlockingIOError:
                return int(f.read())

    def gone(self, name):
        until = time.time() + 5
        while self.alive(name) and time.time() < until:
            time.sleep(0.05)
        return not self.alive(name)

    def test_tonight_is_planned_once_and_off_takes_it_back(self):
        self.addCleanup(self.run_it, "off")
        r = self.run_it("tonight", "23:30", GI_NOW="2099-01-05T14:00")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("2099-01-05 23:30", r.stdout)
        first = self.alive(PLANNED)
        self.assertTrue(first)
        r = self.run_it("tonight", GI_NOW="2099-01-05T14:00")  # again: the one plan moves
        self.assertIn("2099-01-05 22:00", r.stdout)
        self.assertNotIn(self.alive(PLANNED), (first, None))
        with self.assertRaises(ProcessLookupError):
            os.kill(first, 0)
        self.assertEqual(self.run_it("off").returncode, 0)
        self.assertTrue(self.gone(PLANNED))
        self.assertFalse(os.path.exists(f"{self.home}/launched"))
        self.assertFalse(os.path.exists(f"{self.home}/Library/LaunchAgents"))  # no launchd job: macOS keeps those out of the vault

    def test_off_stops_one_that_runs(self):
        self.run_it("now", NAP="30")
        self.lines("launched")
        self.assertTrue(self.alive(RUNNING))
        self.assertIn("stopped", self.run_it("off").stdout)
        self.assertTrue(self.gone(RUNNING))
        self.assertIn("nothing", self.run_it("off").stdout)

    def test_an_hour_that_has_passed_is_tomorrows(self):
        self.addCleanup(self.run_it, "off")
        self.assertIn("2099-02-01 01:00", self.run_it("tonight", "01:00", GI_NOW="2099-01-31T21:00").stdout)

    def test_a_planned_run_waits_for_its_hour_and_leaves_no_plan_behind(self):
        at = dt.datetime.now() + dt.timedelta(seconds=1.5)
        self.assertEqual(self.run_it("run", at.isoformat()).returncode, 0)
        self.assertGreaterEqual(dt.datetime.now(), at)
        self.assertTrue(os.path.exists(f"{self.home}/launched"))
        self.assertIsNone(self.alive(PLANNED))

    def test_now_says_that_one_is_also_planned(self):
        self.addCleanup(self.run_it, "off")
        self.assertNotIn("planned", self.run_it("now").stdout)
        self.run_it("tonight", GI_NOW="2099-01-05T14:00")
        self.assertIn("planned", self.run_it("now").stdout)

    def test_the_review_can_not_push_install_or_start_helpers(self):
        self.assertEqual(self.run_it("run").returncode, 0)
        shut = next(x for x in self.lines("launched") if x.startswith("--disallowedTools="))
        for what in ("Workflow", "git push", "global-inbox install", "global-inbox live", "ssh"):
            self.assertIn(what, shut)

    def test_the_same_note_gives_no_second_card(self):
        self.put("review-2027-01-25.md", "## Parts\n\n### One thing\nWords.\n")
        self.put(".local/state/gi/record.jsonl", json.dumps({"ev": "card", "key": "global-inbox:plan-x", "note": "review-2027-01-25"}) + "\n")
        r = self.run_it("card", f"{self.home}/review-2027-01-25.md", "One thing")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("global-inbox:plan-x", r.stderr)
        self.assertFalse(os.path.exists(f"{self.home}/reported"))

    def test_a_run_that_stops_is_told_to_the_desk(self):
        self.assertEqual(self.run_it("run", CODE="1").returncode, 1)
        said = self.lines("reported")
        self.assertEqual(said[0], "tell")  # `report` without a session counts as private: the desk would not get the words
        self.assertIn("monthly review stopped", said[1])

    def test_one_that_went_through_tells_nobody_twice(self):
        self.assertEqual(self.run_it("run").returncode, 0)
        self.assertFalse(os.path.exists(f"{self.home}/reported"))

    def test_two_never_run_at_once(self):
        self.run_it("now", NAP="3")
        self.lines("launched")
        r = self.run_it("now")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("running", r.stderr)

    def test_a_note_without_parts_gives_no_card(self):
        self.put("note.md", "# A month\n\n## Parts\n\n## Later\n\n### not a part\n")
        r = self.run_it("card", f"{self.home}/note.md", "nothing")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("no card", r.stdout)
        self.assertFalse(os.path.exists(f"{self.home}/reported"))

    def test_a_note_with_parts_gives_one_card(self):
        self.put("note.md", "# A month\n\n## Parts\n\n### One thing\nWords.\n\n### Another\nWords.\n")
        r = self.run_it("card", f"{self.home}/note.md", "Two things to mark")
        self.assertEqual(r.returncode, 0, r.stderr)
        said = self.lines("reported")
        self.assertEqual(said[:3], ["ask", "global-inbox", "The monthly review has something for you"])
        for pair in (("--file", "note"), ("--topic", "Monthly review"), ("--summary", "Two things to mark")):
            self.assertEqual(said[said.index(pair[0]) + 1], pair[1])
        self.assertIn("--plan", said)

    def test_the_speed_look_has_its_own_guide_limit_and_lock(self):
        r = self.run_it("speed", "now", NAP="3")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("5 dollars", r.stdout)
        said = self.lines("launched")
        for pair in (("--max-budget-usd", "5"), ("--topic", "Speed look"), ("--model", "opus")):
            self.assertEqual(said[said.index(pair[0]) + 1], pair[1])
        self.assertIn("references/speed-look.md", said[said.index("--") + 1])
        self.assertIn("--about", said)  # a topic that may not be there yet
        self.assertTrue(self.alive("global-inbox-speed-look.lock"))
        self.assertIsNone(self.alive(RUNNING))
        second = self.run_it("speed", "now")
        self.assertNotEqual(second.returncode, 0)
        self.assertIn("speed look is running", second.stderr)
        self.assertEqual(self.run_it("now", NAP="3").returncode, 0)  # the monthly review beside it

    def test_a_start_and_a_plan_leave_their_time(self):
        """What says that the front desk has acted on a press (core/reviews.py)."""
        self.addCleanup(self.run_it, "off")
        for args, name in ((("speed", "now"), "global-inbox-speed-look.asked"), (("tonight", "23:30"), "global-inbox-monthly-review.asked")):
            before = time.time()
            self.assertEqual(self.run_it(*args).returncode, 0)
            self.assertGreaterEqual(float(self.lines(f".local/state/{name}")[0]), before)

    def test_a_speed_look_that_stops_says_which(self):
        self.assertEqual(self.run_it("speed", "run", CODE="1").returncode, 1)
        self.assertIn("speed look stopped", self.lines("reported")[1])

    def test_a_wrong_word_starts_nothing(self):
        for args in ((), ("soon",), ("tonight", "25:00")):
            self.assertNotEqual(self.run_it(*args).returncode, 0, args)
        self.assertFalse(os.path.exists(f"{self.home}/launched"))
        self.assertIsNone(self.alive(PLANNED))


if __name__ == "__main__":
    unittest.main()
