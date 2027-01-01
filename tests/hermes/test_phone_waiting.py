"""The push that opens the phone's page: the module `phone-waiting` on a made-up list, a made-up clock and a stand-in
for `ha-push`.

    python3 -m unittest test_phone_waiting      (from this folder)
"""
import getpass, json, os, runpy, unittest
from datetime import timedelta
from unittest import mock

import test_reaching
from test_reaching import HERE, alertlib

MODULE = str(HERE / "alerts/modules/phone-waiting.py")
URL = "https://box.invalid:8444"


class Waiting(test_reaching.Base):
    def setUp(self):
        super().setUp()
        self.file, self.urls = self.tmp / "waits.json", []
        sent = alertlib._phone

        def phone(title, message, channel="Hermes", priority="normal", url=""):
            self.urls.append(url)
            return sent(title, message, channel, priority, url)

        for p in (mock.patch.object(alertlib, "_phone", phone),
                  mock.patch.dict(os.environ, {"ALERT_STATE": str(self.tmp), "GI_WAITS": str(self.file), "GI_WAITS_OWNER": getpass.getuser()})):
            p.start()
            self.addCleanup(p.stop)

    def t(self, minutes_ago):
        return int((self.clock - timedelta(minutes=minutes_ago)).timestamp())

    def listed(self, *cards, touched=20, age=0):
        """`cards`: (id, minutes waited, put off for minutes). `touched`: minutes since the Mac was used; None: it never said."""
        self.file.write_text(json.dumps({"url": URL, "cards": [[i, self.t(ago), self.t(-off) if off else 0] for i, ago, off in cards],
                                         "touched": None if touched is None else self.t(touched)}))
        os.utime(self.file, (self.t(age), self.t(age)))

    def look(self):
        with mock.patch("builtins.print"):
            runpy.run_path(MODULE, run_name="__main__")
        return [(title, body) for title, body, _, _ in self.pushes]

    def test_one_push_covers_everything_and_opens_the_page(self):
        self.listed(("a", 6, 0), ("b", 60, 0))
        self.assertEqual(self.look(), [("2 questions wait", "Tap to answer.")])
        self.assertEqual(self.urls, [URL])
        self.assertEqual(self.state()["count"], 1)
        self.assertEqual(len(self.look()), 1)  # the same ones are not told twice
        self.clock += timedelta(days=1)
        self.listed(("a", 1500, 0), ("b", 1500, 0))
        self.assertEqual(len(self.look()), 1)  # nor the next day

    def test_a_new_one_is_told_and_counts_the_old(self):
        self.listed(("a", 6, 0))
        self.look()
        self.clock += timedelta(days=1)
        self.listed(("a", 1446, 0), ("c", 6, 0))
        self.assertEqual(self.look(), [("1 question waits", "Tap to answer."), ("2 questions wait", "Tap to answer.")])

    def test_none_while_at_the_mac_or_when_nobody_said(self):
        for touched in (0, 4, None):
            self.listed(("a", 60, 0), touched=touched)
            self.assertEqual(self.look(), [], touched)

    def test_not_at_once_and_not_while_put_off(self):
        self.listed(("a", 4, 0), ("b", 60, 90))
        self.assertEqual(self.look(), [])

    def test_at_most_one_a_day_so_the_other_nudge_keeps_its_place(self):
        self.listed(("a", 60, 0))
        self.look()
        self.clock += timedelta(hours=2)
        self.listed(("a", 180, 0), ("b", 6, 0))
        self.assertEqual(len(self.look()), 1)
        self.assertEqual(alertlib.nudge("low", "Low balance", "m"), "phone")
        self.clock += timedelta(days=1)
        self.listed(("a", 1620, 0), ("b", 1446, 0))
        self.assertEqual(self.look()[-1], ("2 questions wait", "Tap to answer."))  # "b" wasn't lost

    def test_a_push_that_couldnt_be_noted_or_two_runs_at_once_is_still_one(self):
        self.listed(("a", 60, 0))
        self.look()
        (self.tmp / "told.json").unlink()  # as if it was stopped before it noted the push
        self.listed(("a", 60, 0), ("b", 6, 0))
        self.assertEqual(len(self.look()), 1)
        self.assertEqual(self.state()["count"], 1)
        self.clock += timedelta(days=1)
        self.listed(("a", 1500, 0), ("b", 1446, 0))
        self.assertEqual(len(self.look()), 2)  # what may not have been told is told the next day

    def test_none_after_nine_in_the_evening(self):
        self.clock = self.clock.replace(hour=21, minute=0)
        self.listed(("a", 60, 0))
        self.assertEqual(self.look(), [])
        self.assertFalse((self.tmp / "nudges.json").exists())
        self.clock = self.clock.replace(hour=20, minute=59) + timedelta(days=1)
        self.listed(("a", 1500, 0))
        self.assertEqual(len(self.look()), 1)

    def test_two_a_day_with_the_other_nudges(self):
        alertlib.nudge("x", "x", "m")
        alertlib.nudge("y", "y", "m")
        self.listed(("a", 60, 0))
        self.assertEqual(len(self.look()), 2)  # only those two
        self.assertEqual((self.state()["held"], self.state()["morning"]), ([], []))
        self.clock += timedelta(days=1)
        self.listed(("a", 60, 0))
        self.assertEqual(self.look()[-1], ("1 question waits", "Tap to answer."))

    def test_nothing_before_eight_and_nothing_queued(self):
        self.clock = self.clock.replace(hour=7, minute=30)
        self.listed(("a", 60, 0))
        self.assertEqual(self.look(), [])
        self.assertFalse((self.tmp / "nudges.json").exists() and self.state()["morning"])
        self.clock += timedelta(hours=1)
        self.listed(("a", 120, 0))
        self.assertEqual(len(self.look()), 1)

    def test_a_push_that_failed_is_tried_again_and_not_held(self):
        self.phone_up = False
        self.listed(("a", 60, 0))
        self.assertEqual(self.look(), [])
        self.assertEqual(self.state()["held"], [])
        self.phone_up = True
        self.clock += timedelta(minutes=61)
        self.listed(("a", 121, 0))
        self.assertEqual(len(self.look()), 1)

    def test_a_push_that_says_it_failed_but_arrived_doesnt_come_at_every_look(self):
        tried = []
        with mock.patch.object(alertlib, "_phone", lambda *a, **k: tried.append(1)):  # as `ha-push` when it gets no answer in time
            for _ in range(23):  # nearly two hours
                self.listed(("a", 60, 0))
                self.look()
                self.clock += timedelta(minutes=5)
        self.assertEqual(len(tried), 2)

    def test_no_push_where_it_cant_be_noted(self):
        self.listed(("a", 60, 0))
        with mock.patch.object(alertlib, "save_json", side_effect=OSError), self.assertRaises(OSError):
            self.look()
        self.assertEqual(self.pushes, [])

    def test_one_that_was_put_off_is_not_new_when_it_is_back(self):
        self.listed(("a", 60, 0))
        self.look()
        self.clock += timedelta(days=1)
        self.listed(("a", 1500, 60), ("b", 6, 0))
        self.assertEqual(len(self.look()), 2)
        self.clock += timedelta(days=1)
        self.listed(("a", 2940, 0), ("b", 1446, 0))
        self.assertEqual(len(self.look()), 2)

    def test_the_wait_until_eight_is_no_failed_push(self):
        self.clock = self.clock.replace(hour=7, minute=58)
        self.listed(("a", 60, 0))
        self.look()
        self.clock += timedelta(minutes=5)
        self.listed(("a", 65, 0))
        self.assertEqual(len(self.look()), 1)

    def test_a_list_that_is_old_missing_linked_or_someone_elses_is_not_read(self):
        self.assertEqual(self.look(), [])
        self.listed(("a", 60, 0), age=11)
        self.assertEqual(self.look(), [])
        self.listed(("a", 60, 0))
        with mock.patch.dict(os.environ, {"GI_WAITS_OWNER": "root"}):
            self.assertEqual(self.look(), [])
        real = self.tmp / "real.json"
        self.file.rename(real)
        self.file.symlink_to(real)
        self.assertEqual(self.look(), [])
        self.assertEqual(self.created, [])

    def test_the_pages_address_is_given_only_while_it_is_on(self):
        self.assertEqual(alertlib.phone_page(), "")
        self.listed()
        self.assertEqual(alertlib.phone_page(), URL)
        self.listed(age=11)
        self.assertEqual(alertlib.phone_page(), "")

    def test_the_runner_reads_its_header(self):
        meta = alertlib.read_header(HERE / "alerts/modules/phone-waiting.py")
        self.assertEqual((meta["every"], meta["tier"], meta["closes"]), ("5m", "nudge", ""))


if __name__ == "__main__":
    unittest.main()
