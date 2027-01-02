"""On, off and how often for the Mac's own jobs, pressed on the phone: the press is saved on the server and the Mac does it when it next
looks. Made-up launchd agents under a made-up home, and a stand-in for `launchctl`; the server's half is a folder beside the Mac's."""
import json
import os
import plistlib
import types
import unittest
from unittest import mock

from paths import ROOT  # noqa: F401
import test_phone_press
from test_steps import ts
from adapters import jobs_mac
from core import feed, hub, road

LABEL = "com.global-inbox.cost-facts"


class Phone(test_phone_press.Base):
    def setUp(self):
        super().setUp()
        home = mock.patch.dict(os.environ, {"HOME": self.root})
        home.start()
        self.addCleanup(home.stop)
        self.folder = f"{self.root}/Library/LaunchAgents"
        os.makedirs(self.folder, exist_ok=True)
        self.loaded, self.going = {LABEL, "com.example.theirs"}, set()
        self.agent(LABEL, StartCalendarInterval={"Weekday": 0, "Hour": 3, "Minute": 0})
        self.agent("com.example.theirs", StartCalendarInterval={"Hour": 4, "Minute": 0})
        for name in ("from_phone", "runs"):
            stand_in = mock.patch.object(jobs_mac, name, lambda *a, real=getattr(jobs_mac, name): real(*a, run=self.launchctl))
            stand_in.start()
            self.addCleanup(stand_in.stop)
        named = {"com.example.theirs": {"name": "Theirs", "press": ["pause", "run"]}}
        self.link.jobs = lambda: jobs_mac.listing(run=self.launchctl, named=named, buttons="phone")
        self.carry()
        self.machine = ts.book().record.machine
        self.ident = f"{self.machine}:mac-cost-facts"

    def agent(self, label, **more):
        with open(f"{self.folder}/{label}.plist", "wb") as f:
            plistlib.dump({"Label": label, **more}, f)

    def launchctl(self, argv, **_):
        do, label, code = argv[1], argv[-1].rsplit("/", 1)[-1], 0
        if do == "print":
            code = 0 if label in self.loaded else 113
        elif do == "bootout":
            self.loaded.discard(label)
        elif do == "bootstrap":
            self.loaded.add(os.path.basename(argv[-1]).removesuffix(".plist"))
        said = f"\tstate = {'running' if label in self.going else 'not running'}\n\tlast exit code = 0\n"
        return types.SimpleNamespace(returncode=code, stdout=said)

    def copies(self):
        return [hub.Copy(self.there, "here")]

    def row(self, job="mac-cost-facts"):
        return next(j for j in self.copies()[0].heard["jobs"] if j["id"] == job)

    def phone_press(self, do, ident=None, choice=None, was=None):
        self.later(1)
        words = json.dumps({"often": choice, "was": was}) if do == "job-often" else ""
        return feed.act(self.on_there(), self.copies, ident or self.ident, do, words, self.fresh_name())

    def asked(self):
        return feed.asked_jobs(self.on_there().refresh().events, self.copies(), ts.time.time()).get(self.ident)

    def when(self):
        return jobs_mac.listing(run=self.launchctl)[0]["when"]

    def weekly(self, hour):
        return {"kind": "week", "day": 0, "hours": [hour], "minute": 0}

    def test_the_server_hears_what_may_be_pressed_on_ours_alone(self):
        self.assertEqual(self.row()["phone"], ["pause", "often"])
        self.assertEqual(self.row()["often"]["now"], self.weekly(3))
        self.assertFalse(any("press" in j for j in self.copies()[0].heard["jobs"]))  # an old server draws no button
        theirs = self.row("mac-com.example.theirs")
        self.assertFalse({"phone", "often", "press"} & set(theirs))

    def test_a_job_the_settings_name_is_never_saved_or_done(self):
        ident = f"{self.machine}:mac-com.example.theirs"
        self.assertEqual(self.phone_press("job-off", ident), "That job has no such button now. Nothing was done.")
        self.assertEqual(self.presses(), [])
        self.forged(card=ident, do="job-off", text="")  # one no page would have written
        self.assertEqual(self.minute(), 1)
        self.assertEqual((self.became(), "com.example.theirs" in self.loaded), ([("unused", "failed")], True))

    def test_another_time_waits_while_the_mac_sleeps_and_is_done_when_it_wakes(self):
        self.assertIsNone(self.phone_press("job-often", choice=self.weekly(5), was="0 3 * * 0"))
        self.assertEqual(self.asked(), {"state": "waiting", "often": self.weekly(5)})
        self.later(8 * 3600)
        self.assertEqual(self.when(), "0 3 * * 0")
        self.assertEqual(self.minute(), 1)
        self.assertEqual((self.when(), self.row()["when"], self.became(), self.asked()), ("0 5 * * 0", "0 5 * * 0", [("taken", None)], None))

    def test_off_and_back_on_and_the_newest_counts(self):
        self.phone_press("job-off")
        self.assertEqual(self.asked(), {"state": "waiting", "on": "pause"})
        self.assertIsNone(self.phone_press("job-on"))  # taken back before the Mac saw it
        self.assertEqual(self.asked()["on"], "resume")
        self.assertEqual(self.minute(), 2)
        self.assertEqual((self.became(), LABEL in self.loaded), ([("unused", "newer"), ("taken", None)], True))
        self.phone_press("job-off")
        self.minute()
        self.assertEqual((self.row()["status"], self.row()["phone"], LABEL in self.loaded), ("off", ["resume", "often"], False))

    def test_the_same_press_twice_is_one_and_a_time_and_an_off_are_two(self):
        for _ in range(2):
            self.phone_press("job-often", choice=self.weekly(5), was="0 3 * * 0")
        self.phone_press("job-off")
        self.assertEqual(len(self.presses()), 2)
        self.assertEqual(self.minute(), 2)
        self.assertEqual((self.became(), self.when()), ([("taken", None)] * 2, "0 5 * * 0"))

    def test_one_made_on_an_older_time_is_refused_and_said(self):
        self.assertEqual(self.phone_press("job-often", choice=self.weekly(5), was="0 2 * * 0"), "It was changed meanwhile. Nothing was saved.")
        self.phone_press("job-often", choice=self.weekly(5), was="0 3 * * 0")
        self.agent(LABEL, StartCalendarInterval={"Weekday": 0, "Hour": 7, "Minute": 0})  # changed on the Mac before the press got there
        self.minute()
        self.assertEqual((self.became(), self.asked(), self.when()), ([("unused", "changed")], {"state": "unused", "why": "changed"}, "0 7 * * 0"))

    def test_one_on_a_job_that_runs_waits_for_the_end_of_that_run(self):  # as after a wake, when launchd starts what was missed
        self.phone_press("job-off")
        self.going.add(LABEL)
        self.assertEqual((self.minute(), self.became(), LABEL in self.loaded, self.asked()), (0, [], True, {"state": "waiting", "on": "pause"}))
        self.going.clear()
        self.assertEqual((self.minute(), self.became(), LABEL in self.loaded), (1, [("taken", None)], False))

    def test_one_that_starts_running_at_that_very_moment_is_left(self):
        self.phone_press("job-off")
        self.going.add(LABEL)
        with mock.patch.object(jobs_mac, "runs", lambda *a: False):
            self.minute()
        self.assertEqual((self.became(), LABEL in self.loaded), ([("unused", "running")], True))

    def test_one_that_was_cut_off_does_not_undo_a_newer_one(self):
        self.phone_press("job-off")
        with mock.patch.object(ts, "page_press", side_effect=KeyboardInterrupt), self.assertRaises(KeyboardInterrupt):
            self.minute()
        self.phone_press("job-on")
        self.assertEqual(self.minute(), 1)  # the first is still claimed
        self.later(road.CLAIM + 60)
        self.minute()
        self.assertEqual((self.became(), LABEL in self.loaded), ([("taken", None), ("unused", "newer")], True))

    def test_only_the_same_choices_as_on_the_mac(self):
        for choice in ({"kind": "min", "every": 7}, {"kind": "soon"}, "*/1 * * * *"):
            with self.subTest(choice=choice):
                self.phone_press("job-often", choice=choice, was="0 3 * * 0")
                self.minute()
                self.assertEqual(self.when(), "0 3 * * 0")

    def test_another_computers_job_is_left_for_that_one(self):
        self.forged(card="elsewhere:mac-cost-facts", do="job-off", text="")
        self.assertEqual((self.minute(), self.became(), LABEL in self.loaded), (0, [], True))

    def test_an_older_mac_is_not_sent_a_word_it_would_take_for_a_cards(self):
        with mock.patch.object(road, "VERSION", 12):
            self.carry()
        self.assertEqual(self.phone_press("job-off"), "A Mac has an older version that can't take this yet.")

    def test_no_session_can_take_one(self):
        self.phone_press("job-off")
        with mock.patch.dict(os.environ, {"CLAUDECODE": "1"}):
            self.assertEqual(self.minute(), 0)
        self.assertIn(LABEL, self.loaded)


if __name__ == "__main__":
    unittest.main()
