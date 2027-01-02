"""The nightly system-check alert module: runs the module with a made-up HOME and reads what it prints.

    python3 -m unittest test_system_check      (from this folder)
"""
import json, os, shutil, subprocess, sys, tempfile, unittest
from datetime import datetime, timedelta
from pathlib import Path

import made_up_private
MODULE = Path(__file__).resolve().parents[2] / "hermes" / "alerts/modules/system-check.py"


class SystemCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        (self.home / ".hermes/scripts").mkdir(parents=True)
        (self.home / ".hermes/state").mkdir()
        (self.home / ".hermes/cron").mkdir()
        shutil.copy(MODULE.parents[2] / "private_settings.py", self.home / ".hermes/scripts")
        self.private = self.home / ".hermes/state/private.json"
        self.private.write_text(json.dumps(made_up_private.SETTINGS))
        self.jobs([])
        self.mac(broken=[])

    def tearDown(self):
        self.tmp.cleanup()

    def jobs(self, scripts):
        jobs = [{"name": s, "script": s, "enabled": True} for s in scripts]
        (self.home / ".hermes/cron/jobs.json").write_text(json.dumps({"jobs": jobs}))

    def mac(self, broken, ago=timedelta(hours=5)):
        ts = (datetime.now().astimezone() - ago).isoformat(timespec="seconds")
        (self.home / ".hermes/state/mac-check.json").write_text(json.dumps({"ts": ts, "n": 3, "broken": broken}))

    def status(self):
        r = subprocess.run([sys.executable, str(MODULE)], capture_output=True, text=True, env={"HOME": str(self.home), "PATH": os.environ["PATH"]})
        return next(l for l in r.stdout.splitlines() if l.startswith("#status"))

    def run_module(self):
        r = subprocess.run([sys.executable, str(MODULE)], capture_output=True, text=True, env={"HOME": str(self.home), "PATH": os.environ["PATH"]})
        self.assertEqual(r.returncode, 0, r.stderr)
        self.held = [l for l in r.stdout.splitlines() if l.startswith("#unsure")]
        return [l for l in r.stdout.splitlines() if not l.startswith("#")]

    def test_a_missing_setting_is_named_and_clears(self):
        """What needs one does nothing without it, also a script no cron job would report."""
        self.private.write_text(json.dumps({**made_up_private.SETTINGS, "timezone": "", "todoist_areas": {}}))
        said = self.run_module()
        self.assertEqual([l.split("\t")[0] for l in said], ["setting-timezone", "setting-todoist_areas"])
        self.assertIn("'timezone' missing", said[0])
        self.private.write_text(json.dumps({**made_up_private.SETTINGS, "pile_day": "2026-13-12", "cost_compare_from": "Dec 14"}))
        self.assertEqual([l.split("\t")[0] for l in self.run_module()], ["setting-pile_day", "setting-cost_compare_from"])  # never a day that matches nothing

    def test_all_well_prints_no_alert(self):
        (self.home / ".hermes/scripts/a.py").write_text("print(1)\n")
        self.jobs(["a.py"])
        self.assertEqual(self.run_module(), [])

    def test_a_missing_or_broken_job_script_is_named_with_the_undo(self):
        (self.home / ".hermes/scripts/b.py").write_text("def (:\n")
        (self.home / ".hermes/scripts/c.sh").write_text("if then\n")
        self.jobs(["a.py", "b.py", "c.sh"])
        said = "\n".join(self.run_module())
        self.assertIn("job-missing-a.py", said)
        self.assertIn("job-compile-b.py", said)
        self.assertIn("job-compile-c.sh", said)
        self.assertIn("global-inbox undo hermes", said)

    def test_a_broken_mac_check_is_one_line_with_a_stable_key_that_clears(self):
        self.mac(["x differs", "y differs"])
        first, = self.run_module()
        self.assertIn("The Mac's check is broken: x differs (+1 more)", first)
        self.assertIn("global-inbox undo mac", first)
        self.assertEqual(first, self.run_module()[0])  # same key on the next night: the cooldown dedupes it
        self.mac([])
        self.assertEqual(self.run_module(), [])  # fixed: nothing reported

    def test_what_it_cannot_see_or_that_is_listed_second_is_held(self):
        self.run_module()
        self.assertEqual(self.held, [])
        self.mac(["x differs"])
        first, = self.run_module()
        own = "#unsure " + first.split("\t")[0]
        self.mac(["y differs", "x differs"])  # another line comes first: the old one still holds
        self.run_module()
        self.assertIn(own, self.held)
        self.mac(["x differs"], ago=timedelta(days=4))  # silent: its last word was "broken"
        self.run_module()
        self.assertIn(own, self.held)
        (self.home / ".hermes/state/mac-check.json").unlink()
        self.run_module()
        self.assertIn("#unsure", self.held)

    def test_a_crash_of_the_macs_check_holds_everything(self):
        crash = "the check itself crashed, so it did not finish: OSError: no disk"
        for broken in ([crash], ["y differs", crash]):
            with self.subTest(len(broken)):
                self.mac(broken)
                self.run_module()
                self.assertIn("#unsure", self.held)  # what it no longer got to isn't gone

    def test_a_mac_silent_for_three_days_is_only_a_log_line(self):
        self.mac([], ago=timedelta(days=4))
        line, = self.run_module()
        self.assertTrue(line.startswith("mac-silent\t") and line.endswith("\tlog"), line)
        (self.home / ".hermes/state/mac-check.json").unlink()
        self.assertTrue(self.run_module()[0].endswith("\tlog"))

    def test_nothing_is_said_while_the_macs_check_is_turned_off(self):
        file = self.home / ".hermes/state/mac-check.json"
        old = (datetime.now().astimezone() - timedelta(days=9)).isoformat(timespec="seconds")
        file.write_text(json.dumps({"ts": old, "broken": [], "off": True}))
        self.assertEqual(self.run_module(), [])
        self.assertIn("Mac check off since", self.status())
        file.write_text(json.dumps({"ts": datetime.now().astimezone().isoformat(timespec="seconds"), "broken": [], "on_again": True}))
        self.assertEqual(self.run_module(), [])
        self.assertNotIn("Mac check ok", self.status())

    def test_an_old_ok_is_never_shown_as_ok(self):
        self.mac([], ago=timedelta(0))
        self.assertIn("Mac check ok,", self.status())
        self.mac([], ago=timedelta(hours=29))  # always before the last 03:00 run, whatever the time now
        self.assertIn("Mac check NOT RUN since", self.status())
        self.assertNotIn("Mac check ok", self.status())
        self.assertEqual(self.run_module(), [])  # asleep for one night is normal: said, no alert
        self.mac(["x differs"], ago=timedelta(days=4))
        self.assertIn("The last one said broken: x differs", self.run_module()[0])
        (self.home / ".hermes/state/mac-check.json").write_text("half a fi")
        self.assertIn("Mac check never reported", self.status())

    def test_a_crash_names_the_log_not_an_undo_that_would_not_help(self):
        self.mac(["the check itself crashed, so it did not finish: PermissionError: x"])
        line, = self.run_module()
        self.assertIn("global-inbox-check.log", line)
        self.assertNotIn("undo", line)


if __name__ == "__main__":
    unittest.main()
