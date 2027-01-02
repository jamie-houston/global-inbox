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

    def press(self, day, hour, minute=0):
        return ("--pressed", str(int(dt.datetime(2099, 1, day, hour, minute).timestamp())))

    def test_a_press_is_run_once_however_often_the_desk_gets_it(self):
        """Typed into one desk and listed for the next: the second finds the first one's run over."""
        pressed = ("--pressed", str(int(time.time()) - 5))
        for when in ("now", "tonight"):
            with self.subTest(when):
                self.assertEqual(self.run_it("now").returncode, 0)
                self.assertTrue(self.gone(RUNNING))
                self.lines("launched")
                os.remove(f"{self.home}/launched")
                r = self.run_it(when, *pressed)
                self.assertNotEqual(r.returncode, 0)
                self.assertIn("done already", r.stderr)
                self.assertFalse(os.path.exists(f"{self.home}/launched"))
                self.assertIsNone(self.alive(PLANNED))

    def test_tonight_is_the_night_it_was_pressed(self):
        self.addCleanup(self.run_it, "off")
        r = self.run_it("tonight", *self.press(5, 14), GI_NOW="2099-01-05T14:01")
        self.assertIn("2099-01-05 22:00", r.stdout)
        self.run_it("off")
        for day, hour, now in ((5, 14, "2099-01-06T09:00"), (5, 23, "2099-01-06T09:00"), (5, 1, "2099-01-05T14:00")):
            r = self.run_it("tonight", *self.press(day, hour), GI_NOW=now)  # the Mac slept, or no desk was open: not another night
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("that night is over", r.stderr)
            self.assertIsNone(self.alive(PLANNED))
        self.assertFalse(os.path.exists(f"{self.home}/launched"))

    def test_tonight_pressed_or_heard_after_its_hour_starts_at_once(self):
        for day, hour, now in ((5, 22, "2099-01-05T22:31"), (5, 14, "2099-01-05T23:10"), (6, 1, "2099-01-06T01:01"), (5, 21, "2099-01-06T02:00")):
            with self.subTest(now=now):
                r = self.run_it("tonight", *self.press(day, hour), GI_NOW=now)
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertIn("started", r.stdout)
                self.lines("launched")
                self.assertIsNone(self.alive(PLANNED))
                self.assertTrue(self.gone(RUNNING))
                os.remove(f"{self.home}/launched")
                os.remove(f"{self.home}/.local/state/global-inbox-monthly-review.asked")  # its stamp is today's, the presses are made up

    def test_a_planned_run_that_starts_late_says_so(self):
        late = dt.datetime.now() - dt.timedelta(hours=3)
        self.assertEqual(self.run_it("run", late.isoformat()).returncode, 0)
        said = self.lines("reported")
        self.assertEqual(said[0], "tell")
        self.assertIn(f"planned for {late:%H:%M}", said[1])
        self.assertIn("slept", said[1])

    def test_a_wrong_word_starts_nothing(self):
        for args in ((), ("soon",), ("tonight", "25:00"), ("now", "--pressed"), ("now", "--pressed", "x"), ("off", "--pressed", "5")):
            self.assertNotEqual(self.run_it(*args).returncode, 0, args)
        self.assertFalse(os.path.exists(f"{self.home}/launched"))
        self.assertIsNone(self.alive(PLANNED))


class WeeklyLook(unittest.TestCase):
    """`monthly-review stale`: the same program, which first asks `task-session stale` whether there is anything to look at."""
    setUp_, put, program, run_it, lines = MonthlyReview.setUp, MonthlyReview.put, MonthlyReview.program, MonthlyReview.run_it, MonthlyReview.lines

    def setUp(self):
        self.setUp_()
        self.program(".local/bin/task-session", 'if [ "$1" = stale ]; then cat "$HOME/list.json"; else echo "$@" >> "$HOME/reported"; fi')
        self.listing("paint")
        self.state = f"{self.home}/.local/state/global-inbox-stale-look"

    def listing(self, *projects):
        self.put("list.json", json.dumps({"projects": [{"project": p} for p in projects]}))

    def kept(self):
        until = time.time() + 5
        while not os.path.exists(f"{self.state}.json") and time.time() < until:
            time.sleep(0.05)
        with open(f"{self.state}.json") as f:
            return json.load(f)

    def test_it_runs_on_sonnet_for_three_dollars_and_keeps_what_it_saw(self):
        r = self.run_it("stale", "now", "paint")
        self.assertEqual(r.returncode, 0, r.stderr)
        said = self.lines("launched")
        for pair in (("--model", "sonnet"), ("--max-budget-usd", "3"), ("--topic", "Weekly look")):
            self.assertEqual(said[said.index(pair[0]) + 1], pair[1])
        self.assertIn("`task-session stale paint`", said[-2])
        self.assertIn(f"{self.folder}/foundation/stale-", said[-2])
        self.assertIn("paint", self.kept()["looked"])

    def test_nothing_new_and_no_ai_starts(self):
        self.listing()
        for args in (("now",), ("sunday",), ("now", "--pressed", "5")):
            os.makedirs(f"{self.home}/.local/state", exist_ok=True)
            with contextlib.suppress(FileNotFoundError):
                os.remove(f"{self.state}.asked")
            r = self.run_it("stale", *args)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("nothing new", r.stdout)
        self.assertFalse(os.path.exists(f"{self.home}/launched"))

    def test_it_may_close_or_settle_nothing(self):
        self.assertEqual(self.run_it("stale", "run").returncode, 0)
        shut = next(line for line in self.lines("launched") if line.startswith("--disallowedTools="))
        for word in ("settle", "took", "decide", "later", "snooze", "ask"):
            self.assertIn(f"Bash(*task-session {word} *)", shut)

    def test_nothing_left_once_it_has_the_lock_and_no_ai_starts(self):
        self.listing()
        self.assertEqual(self.run_it("stale", "run").returncode, 0)
        self.assertFalse(os.path.exists(f"{self.home}/launched"))

    def test_a_find_without_a_quote_gets_no_card(self):
        self.put("stale-bare.md", "## Parts\n\n### Close A\nIt is old.\nAbout: card 1\n")
        r = self.run_it("stale", "card", f"{self.home}/stale-bare.md", "One find")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no quote, no find", r.stderr)
        self.assertFalse(os.path.exists(f"{self.home}/reported"))

    def test_turned_off_sunday_starts_nothing_and_run_now_still_does(self):
        self.put(".local/state/global-inbox-stale-look.off", "")
        self.assertIn("turned off", self.run_it("stale", "sunday").stdout)
        self.assertFalse(os.path.exists(f"{self.home}/launched"))
        self.assertIn("started", self.run_it("stale", "now").stdout)
        self.lines("launched")

    def test_a_run_that_fails_keeps_nothing(self):
        self.assertEqual(self.run_it("stale", "run", CODE="1").returncode, 1)
        self.assertFalse(os.path.exists(f"{self.state}.json"))

    def test_the_card_takes_last_times_unmarked_finds_and_settles_that_card(self):
        note = lambda name, title, about: self.put(f"{name}.md", f"## Parts\n\n### {title}\n\"It is over.\" (Jan 1)\nAbout: {about}\n")
        note("stale-old", "Close A", "card 1")
        note("stale-new", "Close B", "card 2")
        self.put(".local/state/gi/record.jsonl", json.dumps({"ev": "card", "id": "aaa", "key": "old-key", "note": "stale-old", "at": 1}) + "\n")
        r = self.run_it("stale", "card", f"{self.home}/stale-new.md", "One find")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(f"{self.home}/stale-new.md") as f:
            self.assertIn("### Close A (second time)", f.read())
        asked, settled, _ = self.lines("reported")
        self.assertIn("ask global-inbox The weekly look has something for you --plan", asked)
        self.assertIn("settle old-key", settled)


if __name__ == "__main__":
    unittest.main()
