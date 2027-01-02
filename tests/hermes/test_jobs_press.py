"""Run now, Turn off, Turn on and how often, on made-up jobs and a stand-in for `hermes` that keeps them in a file.

    python3 -m unittest test_jobs_press      (from this folder)
"""
import json, os, stat, subprocess, sys, tempfile, time, unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parents[2] / "hermes"
sys.path.insert(0, str(HERE))
import jobslist  # noqa: E402
from test_jobs import NOW, job  # noqa: E402

STAND_IN = f"""#!{sys.executable}
import json, sys, time
from pathlib import Path
here = Path(__file__).parent
do, ident = sys.argv[2], sys.argv[3]
with open(here / "calls", "a") as f: f.write(do + " " + ident + "\\n")
data = json.loads((here / "jobs.json").read_text())
j = next(j for j in data["jobs"] if j["id"] == ident)
how = (here / "how").read_text() if (here / "how").exists() else ""
if how == "refuses":
    print("Failed to " + do + " job: a secret-looking thing"); sys.exit(1)
if do == "run":
    if how in ("slow", "silent"):
        if how == "slow":
            j["fire_claim"] = {{"at": "2030-03-10T12:00:00+00:00"}}
            (here / "jobs.json").write_text(json.dumps(data))
        (here / ("waits-" + ident)).touch()
        for _ in range(600):  # until the test is over
            if (here / "over").exists(): break
            time.sleep(.1)
    print("Triggered job: x")
    print("  " + {{"": "Ran now: succeeded.", "slow": "Ran now: succeeded.", "silent": "Ran now: succeeded.", "bad": "Ran now: failed.",
                   "busy": "Job is already running (a scheduler tick or another manual run is executing it); not started again.",
                   "later": "It will run on the next scheduler tick."}}[how])
    sys.exit(1 if how == "bad" else 0)
if do == "edit":  # as Hermes: a new time to run is worked out only for a job that is on
    assert sys.argv[4] == "--schedule" and len(sys.argv) == 6, sys.argv
    if how != "deaf": j["schedule"]["expr"] = j["schedule_display"] = sys.argv[5]
    if j["enabled"] and how != "stuck": j["next_run_at"] = "2030-03-11T19:00:00+00:00"
    (here / "jobs.json").write_text(json.dumps(data))
elif how != "deaf":
    j.update(enabled=do == "resume", state="paused" if do == "pause" else "scheduled")
    (here / "jobs.json").write_text(json.dumps(data))
"""

WAITS = subprocess.Popen.wait
WORDS = {"digest": {"press": ["run", "pause"]}, "sorter": {"press": ["run"]}, "asker": {"press": ["pause"]}, "keeper": {}}


class Press(unittest.TestCase):
    def wait(self, going, timeout=None):
        """`WAIT` counts from when the stand-in has ended or waits itself: on a busy Mac it took longer than that only to start."""
        if timeout and going.args[2] == "run":
            self.assertEqual(timeout, jobslist.WAIT)  # the stand-in waits much longer than that, so a longer wait wouldn't show
        end = time.monotonic() + 60
        while timeout and going.poll() is None and not (self.at / f"waits-{going.args[-1]}").exists() and time.monotonic() < end:
            time.sleep(.01)
        return WAITS(going, timeout)

    def over(self):
        (self.at / "over").touch()
        for going in jobslist.RUNNING.values():
            going.wait()

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.at = Path(folder.name)
        hermes = self.at / "hermes"
        hermes.write_text(STAND_IN)
        hermes.chmod(hermes.stat().st_mode | stat.S_IXUSR)
        self.jobs(job("digest"), job("sorter"), job("asker"), job("keeper"), job("other"))
        for name, value in (("CRON", self.at), ("HERMES", str(hermes)), ("WAIT", 0.5), ("words", lambda: WORDS), ("PRESSED", {}), ("YOURS", {}), ("RUNNING", {})):
            patch = mock.patch.object(jobslist, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch.object(subprocess.Popen, "wait", lambda going, timeout=None: self.wait(going, timeout))
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.over)

    def jobs(self, *jobs):
        (self.at / "jobs.json").write_text(json.dumps({"jobs": list(jobs)}))

    def how(self, words):
        (self.at / "how").write_text(words)

    def calls(self):
        return (self.at / "calls").read_text().splitlines() if (self.at / "calls").exists() else []

    def test_run_now_says_what_hermes_said(self):
        self.assertEqual(jobslist.press("digest", "run"), (200, "It ran, and Hermes says it went well."))
        self.assertEqual(self.calls(), ["run id-digest"])

    def test_every_other_job_or_word_is_refused_and_hermes_not_asked(self):
        for name, do in (("keeper", "run"), ("keeper", "pause"), ("other", "run"), ("nobody", "run"), ("sorter", "pause"), ("sorter", "resume"),
                         ("asker", "run"), ("digest", "remove"), ("digest", "edit"), ("digest", ""), ("id-digest", "run"), (None, "run"),
                         (["digest"], "run"), ("digest", ["run"])):
            code, said = jobslist.press(name, do)
            self.assertEqual((code, said), (403, jobslist.NOT_A_BUTTON), (name, do))
        self.assertEqual(self.calls(), [])

    def test_pressed_twice_runs_once_and_says_the_same(self):
        first, second = jobslist.press("digest", "run"), jobslist.press("digest", "run")
        self.assertEqual(first, second)
        self.assertEqual(self.calls(), ["run id-digest"])

    def test_two_at_the_same_moment_run_once(self):
        import threading
        self.how("slow")
        got = []
        both = [threading.Thread(target=lambda: got.append(jobslist.press("digest", "run"))) for _ in range(2)]
        [t.start() for t in both]
        [t.join() for t in both]
        self.assertEqual(self.calls(), ["run id-digest"])
        self.assertEqual(len(set(got)), 1)

    def test_one_that_takes_long_is_said_as_started_only_when_hermes_says_so(self):
        self.how("slow")
        before = time.time()
        self.assertEqual(jobslist.press("digest", "run"), (200, "Hermes has started it. Its last run will say how it ends."))
        self.assertTrue(before <= jobslist.YOURS["digest"] <= time.time() - 0.5)  # when it was pressed, not when Hermes answered
        self.how("silent")
        self.assertEqual(jobslist.press("sorter", "run"), (200, "Hermes hasn't said yet that it started. Look at its last run in a minute."))

    def test_still_running_after_a_minute_isnt_started_again(self):
        self.how("slow")
        jobslist.press("digest", "run")
        jobslist.PRESSED.clear()  # as after the minute a press is remembered
        self.assertEqual(jobslist.press("digest", "run"), (409, "It is still running, so it wasn't started again."))
        self.assertEqual(len(self.calls()), 1)

    def test_what_didnt_go_well_is_not_called_done(self):
        for how, code, said in (("bad", 200, "It ran, and Hermes says it failed."),
                                ("busy", 409, "It is already running, so it wasn't started again."),
                                ("later", 200, "Hermes will start it within a minute."),
                                ("refuses", 502, "Not done. Hermes didn't take it.")):
            jobslist.PRESSED.clear()
            self.how(how)
            self.assertEqual(jobslist.press("digest", "run"), (code, said), how)

    def test_pause_and_on_again(self):
        self.assertEqual(jobslist.press("asker", "pause"), (200, "Off."))
        self.assertEqual(jobslist.press("asker", "pause"), (200, "Off."))
        self.assertEqual(self.calls(), ["pause id-asker"])
        code, said = jobslist.press("asker", "resume")
        self.assertEqual(code, 200)
        self.assertTrue(said.startswith("On again."), said)
        self.assertEqual(jobslist.press("asker", "resume")[0], 200)
        self.assertEqual(self.calls(), ["pause id-asker", "resume id-asker"])

    def test_on_again_after_a_missed_run_waits_for_the_next_one(self):
        """Hermes would make up for the missed run at once: the dinner question at two in the afternoon."""
        missed = job("asker", enabled=False, state="paused", next_run_at="2020-01-01T08:00:00+00:00", schedule={"kind": "cron", "expr": "0 19 * * *"})
        self.jobs(missed)
        code, said = jobslist.press("asker", "resume")
        self.assertEqual((code, said), (200, "On again. Its next run is Monday, Mar 11 at 7:00 pm."))
        self.assertEqual(self.calls(), ["resume id-asker", "edit id-asker"])
        self.jobs(missed)
        self.how("stuck")
        self.assertEqual(jobslist.press("asker", "resume"), (200, "On again. A run was missed while it was off, so Hermes may run it once now."))

    def test_a_paused_one_is_not_run_as_that_would_turn_it_on(self):
        self.jobs(job("digest", enabled=False, state="paused"))
        self.assertEqual(jobslist.press("digest", "run"), (409, "It is off. Turn it on first."))
        self.assertEqual(self.calls(), [])

    def test_hermes_that_says_nothing_happened_or_changes_nothing(self):
        self.how("deaf")
        self.assertEqual(jobslist.press("asker", "pause"), (502, "Not done. Hermes didn't take it."))

    def test_no_hermes_to_ask(self):
        with mock.patch.object(jobslist, "HERMES", str(self.at / "gone")):
            self.assertEqual(jobslist.press("digest", "run"), (502, "Not done. Hermes couldn't be asked."))


class Buttons(unittest.TestCase):
    """What the list says may be pressed now."""

    def pressable(self, *jobs):
        return {j["id"]: j["press"] for j in jobslist.listing(list(jobs), {**WORDS, "off": {"press": ["run"]}}, [], {}, [], NOW)}

    def test_by_the_words_and_whether_it_is_on(self):
        self.assertEqual(self.pressable(job("digest"), job("sorter"), job("asker"), job("keeper")),
                         {"digest": ["run", "pause"], "sorter": ["run"], "asker": ["pause"], "keeper": []})
        self.assertEqual(self.pressable(job("digest", enabled=False), job("asker", enabled=False), job("off", enabled=False)),
                         {"digest": ["resume"], "asker": ["resume"], "off": []})

    def test_the_words_file_gives_what_was_decided(self):
        words = json.loads((HERE / "jobs.about.json").read_text())
        self.assertLessEqual({"calendar-enrich", "gmail-triage", "sunday-dinners", "weekly-checkin"},  # An install adds the private jobs
                             {n for n, w in words.items() if "run" in w.get("press", [])})
        guards = {"alert-runner", "ha-heartbeat", "speed-look", "monthly-review", "stale-look"}
        jobs_ = {n for n in words if n != "_reviews"}
        self.assertEqual({n for n, w in words.items() if "pause" in w.get("press", [])}, jobs_ - guards)
        self.assertEqual({n for n in guards if n in words and words[n].get("often")}, set())
        self.assertNotIn("often", words["now-push"])  # a second push of a day, or one after two nudges, is not sent, and its held lines are cleared
        for name, w in words.items():
            if w.get("often") and name not in jobslist.TIMERS:  # a timer's usual time is read from systemd
                usual = jobslist.often.read(w["usual"])
                self.assertTrue(usual and jobslist.often.allowed(usual, w, w["usual"]), name)
                self.assertEqual(jobslist.often.line(usual), w["usual"], name)


class HowOften(unittest.TestCase):
    """Another time for a job: only a choice its words allow, made into a cron line here, and only against the time that was shown."""

    wait, over, jobs, how, calls = Press.wait, Press.over, Press.jobs, Press.how, Press.calls

    def setUp(self):
        Press.setUp(self)
        self.jobs(job("digest", schedule={"expr": "0 8 * * *"}), job("sorter"))
        about = {**WORDS, "digest": {"press": ["run", "pause"], "usual": "0 8 * * *", "often": ["hour", "day", "week"]}}
        patch = mock.patch.object(jobslist, "words", lambda: about)
        patch.start()
        self.addCleanup(patch.stop)

    def held(self):
        return next(j for j in json.loads((self.at / "jobs.json").read_text())["jobs"] if j["name"] == "digest")

    def test_a_time_is_given_to_hermes_and_read_back_and_nothing_else_differs(self):
        before = self.held()
        code, said = jobslist.press("digest", "often", {"kind": "day", "hours": [7, 19], "minute": 30}, before["schedule_display"])
        self.assertEqual((code, said), (200, "Saved. Its next run is Monday, Mar 11 at 7:00 pm."))
        after = self.held()
        self.assertEqual(after["schedule"]["expr"], "30 7,19 * * *")
        differ = {k for k in before if before[k] != after[k]}
        self.assertEqual(differ, {"schedule", "schedule_display", "next_run_at"})
        self.assertEqual(self.calls(), ["edit id-digest"])

    def test_a_time_saved_already_is_said_so(self):
        shown, day = self.held()["schedule_display"], {"kind": "day", "hours": [7], "minute": 30}
        jobslist.press("digest", "often", day, shown)
        self.assertEqual(jobslist.press("digest", "often", day, shown), (200, jobslist.ALREADY))  # the screen didn't get the first answer
        self.assertEqual(self.calls(), ["edit id-digest"])

    def test_one_that_is_off_is_saved_and_stays_off(self):
        self.jobs(job("digest", enabled=False, schedule={"expr": "0 8 * * *"}))
        self.assertEqual(jobslist.press("digest", "often", {"kind": "hour", "minute": 0}, self.held()["schedule_display"]),
                         (200, "Saved. It is off, so it starts once you turn it on."))
        self.assertFalse(self.held()["enabled"])

    def test_refused_and_hermes_not_asked(self):
        shown = self.held()["schedule_display"]
        day = {"kind": "day", "hours": [9], "minute": 0}
        self.assertEqual(jobslist.press("digest", "often", day, "5 5 * * *"), (409, jobslist.CHANGED))
        for name, choice, was in (("digest", {"kind": "min", "every": 2}, shown), ("digest", {"kind": "day", "hours": [9], "minute": 7}, shown),
                                  ("digest", "*/1 * * * *", shown), ("digest", {"kind": "day", "hours": ["9; reboot"], "minute": 0}, shown),
                                  ("digest", day, None), ("sorter", day, shown)):
            self.assertEqual(jobslist.press(name, "often", choice, was), (403, jobslist.NOT_A_BUTTON), (name, choice, was))
        self.assertEqual(self.calls(), [])

    def test_a_time_hermes_did_not_take_is_said(self):
        self.how("deaf")
        self.assertEqual(jobslist.press("digest", "often", {"kind": "hour", "minute": 0}, self.held()["schedule_display"]), (502, jobslist.NOT_DONE))


class Timers(unittest.TestCase):
    """Another time, off and on for the two systemd timers, with a stand-in for `systemctl` that reads the drop-in as systemd would."""
    WORDS = {"hermes-backup": {"press": ["pause"], "often": ["day", "week"]}}

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.units, self.on, self.asked, self.deaf = Path(folder.name), True, [], False
        self.stopped, self.due, self.last = False, False, ""
        self.file = self.units / "hermes-backup.timer.d" / "often.conf"
        for name, value in (("UNITS", self.units), ("systemctl", self.systemctl), ("words", lambda: self.WORDS)):
            patch = mock.patch.object(jobslist, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def systemctl(self, *args):
        self.asked.append(args[0])
        if args[0] in ("enable", "disable") and not self.deaf:
            self.on = args[0] == "enable"
        line = "Sun *-*-* 03:30:00"
        if self.file.exists() and not self.deaf:
            line = self.file.read_text().rsplit("OnCalendar=", 1)[1].strip()
        if args[0] == "restart" and self.due:
            self.last = time.strftime("%Y-%m-%d %H:%M:%S")
        out = (f"Id=hermes-backup.timer\nActiveState={'active' if self.on and not self.stopped else 'inactive'}\n"
               f"UnitFileState={'enabled' if self.on else 'disabled'}\nLastTriggerUSec={self.last}\n"
               f"TimersCalendar={{ OnCalendar={line} ; next_elapse=n/a }}\n")
        return subprocess.CompletedProcess(args, 0, out if args[0] == "show" else "", "")

    def now(self):
        return jobslist.timers_now(["hermes-backup"])[0]

    def test_another_time_in_a_drop_in_and_back(self):
        twice = {"kind": "day", "hours": [7, 12], "minute": 15}
        self.assertEqual(jobslist.press("hermes-backup", "often", twice, "30 3 * * 0"), (200, "Saved."))
        self.assertIn("OnCalendar=\nOnCalendar=*-*-* 07,12:15:00\n", self.file.read_text())
        self.assertEqual((self.now()["when"], self.now()["came"]), ("15 7,12 * * *", "30 3 * * 0"))
        self.assertIn("restart", self.asked)
        self.assertEqual(jobslist.press("hermes-backup", "often", {"kind": "week", "day": 0, "hours": [3], "minute": 30}, "15 7,12 * * *")[0], 200)
        self.assertFalse(self.file.exists())

    def test_a_time_saved_already_is_said_so(self):
        day = {"kind": "day", "hours": [5], "minute": 0}
        jobslist.press("hermes-backup", "often", day, "30 3 * * 0")
        self.asked.clear()
        self.assertEqual(jobslist.press("hermes-backup", "often", day, "30 3 * * 0"), (200, jobslist.ALREADY))
        self.assertNotIn("restart", self.asked)

    def test_off_is_kept_apart_from_stopped_and_not_restarted_by_a_new_time(self):
        self.assertEqual(jobslist.press("hermes-backup", "pause"), (200, "Off."))
        self.assertTrue(self.now()["off"])
        self.asked.clear()
        self.assertEqual(jobslist.press("hermes-backup", "often", {"kind": "day", "hours": [5], "minute": 0}, "30 3 * * 0"),
                         (200, "Saved. It is off, so it starts once you turn it on."))
        self.assertNotIn("restart", self.asked)
        self.assertEqual(jobslist.press("hermes-backup", "resume"), (200, "On again."))
        self.assertNotIn("off", self.now())

    def test_an_old_mark_doesn_t_pass_a_stopped_timer_off_as_turned_off(self):
        jobslist.press("hermes-backup", "pause")
        self.on, self.stopped = True, True  # turned on by hand since, and then it stopped
        self.assertNotIn("off", self.now())
        self.assertFalse(self.now()["on"])

    def test_a_run_that_a_new_time_sets_off_at_once_is_said(self):
        self.due = True
        self.assertEqual(jobslist.press("hermes-backup", "often", {"kind": "day", "hours": [5], "minute": 0}, "30 3 * * 0"),
                         (200, "Saved. A run was due already, so it started once now."))

    def test_systemd_not_doing_it_leaves_all_as_it_was(self):
        self.deaf = True
        self.assertEqual(jobslist.press("hermes-backup", "often", {"kind": "day", "hours": [5], "minute": 0}, "30 3 * * 0"), (502, jobslist.NOT_DONE))
        self.assertEqual(jobslist.press("hermes-backup", "pause"), (502, jobslist.NOT_DONE))
        self.assertEqual(list(self.units.rglob("*.*")) and [p.name for p in self.units.rglob("*") if p.is_file()], [])

    def test_a_time_changed_meanwhile_or_not_of_its_kinds_saves_nothing(self):
        self.assertEqual(jobslist.press("hermes-backup", "often", {"kind": "day", "hours": [5], "minute": 0}, "0 1 * * *"), (409, jobslist.CHANGED))
        self.assertEqual(jobslist.press("hermes-backup", "often", {"kind": "min", "every": 5}, "30 3 * * 0"), (403, jobslist.NOT_A_BUTTON))
        self.assertFalse(self.file.exists())


if __name__ == "__main__":
    unittest.main()
