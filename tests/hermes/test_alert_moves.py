"""An alert that is only settings: the look "limit" and the source its entry names, here a made-up one. What a
computer's own source says is tested beside that source.

    python3 -m unittest test_alert_moves      (from this folder)
"""
import contextlib, io, json, os, runpy, subprocess, sys, unittest
from datetime import timedelta
from unittest import mock

import test_alert_clear
from test_reaching import HERE, alertlib

private_settings = alertlib.private_settings
REAL_DISCORD = alertlib._discord
ENTRY = {
    "name": "Tea shelf running low", "look": "limit", "source": "tea_shelf", "of": "tea_shelf_id",
    "account_name": "Kitchen", "below": 500, "every": "1d@10:00", "tier": "nudge", "cooldown": "20h", "closes": "yes",
    "area": "home", "description": "The tea shelf holds less than {limit:,} bags.",
    "say": "The shelf holds {value:,.2f} bags, below your {limit:,}.",
}
HEADER = {"id": "tea-low", "name": "Tea shelf running low", "every": "1d@10:00", "tier": "nudge",
          "cooldown": "20h", "description": "The tea shelf holds less than 500 bags.", "area": "home",
          "broken": "", "closes": "yes", "enabled": True, "override": False}
SOURCE = """import json
def value(of, entry):
    with open(ANSWER) as f:
        return json.load(f)[of]
"""


def shelf(count):
    return json.dumps({"made-1": count})


class Base(test_alert_clear.Base):
    """The real runner and the real look, in a temp folder: a made-up source and made-up settings."""

    def setUp(self):
        super().setUp()
        self.settings = self.tmp / "private.json"
        for where, name, value in ((alertlib, "LOOKS", self.tmp / "looks"), (private_settings, "FILE", str(self.settings)),
                                  (alertlib, "REVIEW_LOG", self.tmp / "reviews.log"), (alertlib, "REVIEW_NOTE", self.tmp / "reviews.md")):
            p = mock.patch.object(where, name, value)
            p.start()
            self.addCleanup(p.stop)
        (self.tmp / "looks").mkdir()
        text = (HERE / "alerts/looks/limit.py").read_text().replace("/home/hermes", str(self.tmp))
        (self.tmp / "looks/limit.py").write_text(text)
        scripts = self.tmp / ".hermes/scripts"
        scripts.mkdir(parents=True)
        (scripts / "private_settings.py").write_text(
            (HERE / "private_settings.py").read_text().replace("/home/hermes/.hermes/state/private.json", str(self.settings)))
        (self.tmp / "sources").mkdir()
        self.source("tea_shelf", SOURCE.replace("ANSWER", repr(str(self.tmp / "answer"))))
        self.stock(123.45)
        self.clock = self.clock.replace(hour=10, minute=0)
        self.write()

    def source(self, name, text):
        (self.tmp / f"sources/{name}.py").write_text(text)

    def stock(self, count):
        self.answer(shelf(count))

    def answer(self, text):
        (self.tmp / "answer").write_text(text)

    def write(self, entry=ENTRY, **more):
        alerts = {} if entry is None else {"tea-low": entry}
        self.settings.write_text(json.dumps({"tea_shelf_id": "made-1", "alerts": alerts, **more}))

    def module_of(self, mid="tea-low"):
        return next(m for m in alertlib.modules() if m["id"] == mid)

    def look(self):
        return self.look_at(self.module_of())

    def look_at(self, m):
        env = dict(os.environ, ALERT_SETTINGS=json.dumps(m["settings"]))
        r = subprocess.run([sys.executable, m["path"]], capture_output=True, text=True, env=env, timeout=60)
        return r.stdout, r.returncode, (r.stderr.strip().splitlines() or [""])[-1]

    def next_day(self):
        return self.run_checks(after=timedelta(days=1))

    def state_of(self, mid="tea-low"):
        return json.loads((self.tmp / "state.json").read_text())[mid]


class TheSource(Base):
    def test_under_over_and_exactly_at_it(self):
        for count, said in ((123.45, "low\tThe shelf holds 123.45 bags, below your 500.\n"), (900, ""), (500, "")):
            with self.subTest(count):
                self.stock(count)
                self.assertEqual(self.look(), (said, 0, ""))

    def test_a_source_that_fails_is_a_broken_check(self):
        for case, text in (("rubbish", "<html>oops</html>"), ("nothing", ""), ("not there", "{}"), ("not a number", shelf("x"))):
            with self.subTest(case):
                self.answer(text)
                self.assertEqual(self.look()[:2], ("", 1))

    def test_no_source_is_loud(self):
        for case, text, why in (("no file", None, "there is no alerts/sources/tea_shelf.py"),
                                ("no value in it", "answer = 1\n", "has no value() to ask"),
                                ("a slip in it", "def value(of, entry)\n", "SyntaxError"),
                                ("ends when it is read", "import sys\nsys.exit()\n", "ended without an answer"),
                                ("ends when it is asked", "import sys\ndef value(of, entry):\n    sys.exit(0)\n", "ended without an answer")):
            with self.subTest(case):
                (self.tmp / "sources/tea_shelf.py").unlink(missing_ok=True)
                if text is not None:
                    self.source("tea_shelf", text)
                out, code, said = self.look()
                self.assertEqual((out, code), ("", 1))
                self.assertIn(why, said)
                (self.tmp / "state.json").write_text("{}")
                self.run_checks()
                self.assertEqual(self.state_of()["last_status"], "error")

    def test_the_settings_own_id_is_missing(self):
        self.settings.write_text(json.dumps({"alerts": {"tea-low": ENTRY}}))
        out, code, said = self.look()
        self.assertEqual((out, code), ("", 1))
        self.assertIn("private setting 'tea_shelf_id' missing", said)

    def test_the_header(self):
        m = self.module_of()
        self.assertEqual({k: m[k] for k in HEADER}, HEADER)
        self.assertNotIn("problem", m)


class OneAlertFromSettings(Base):
    def test_a_changed_limit_counts_at_the_next_look(self):
        self.stock(700)
        self.run_checks()
        self.assertEqual(self.pushes, [])
        self.write({**ENTRY, "below": 800})
        self.next_day()
        self.assertEqual([p[1] for p in self.pushes], ["The shelf holds 700.00 bags, below your 800."])
        self.assertEqual(self.created, [("🟡 Tea shelf running low", "home", 2)])

    def test_a_second_one_with_settings_only(self):
        second = {**ENTRY, "name": "Too much on it", "above": 100, "say": "{value:,.2f} is over {limit:,}."}
        del second["below"]
        self.settings.write_text(json.dumps({"tea_shelf_id": "made-1",
                                             "alerts": {"tea-low": ENTRY, "tea-high": second}}))
        self.run_checks()
        self.assertEqual(sorted(p[1] for p in self.pushes)[0], "123.45 is over 100.")
        self.assertEqual(self.state_of("tea-high")["active"], {"high": "123.45 is over 100."})

    def test_a_snooze_from_before_the_move_holds(self):
        alertlib.review("tea-low", "low", "old words", "snooze", days=7)
        self.run_checks()
        self.assertEqual((self.pushes, self.created), ([], []))
        self.assertIn("low", self.state_of()["active"])

    def test_an_entry_wins_over_a_file_with_its_id(self):
        self.module("tea-low", out="low\tthe old file\n")
        self.run_checks()
        self.assertEqual([p[1] for p in self.pushes], ["The shelf holds 123.45 bags, below your 500."])

    def test_a_file_check_gets_its_entry_and_may_take_a_header_line_from_it(self):
        self.module("disk")
        (self.tmp / "modules/disk.py").write_text(
            "# alert-name: Disk\n# every: 1d@10:00\nimport json, os\nprint(json.loads(os.environ['ALERT_SETTINGS'])['mine'])\n")
        self.settings.write_text(json.dumps({"alerts": {"disk": {"mine": "made-up words", "area": "work"}}}))
        self.run_checks()
        self.assertEqual(self.created, [("🟡 Disk", "work", 2)])
        self.assertEqual([p[1] for p in self.pushes], ["made-up words"])


class NeverQuietByMistake(Base):
    def setUp(self):
        super().setUp()
        self.module("disk")
        self.run_checks()
        self.pushes.clear(), self.discord.clear()

    def told(self):
        return [p[1] for p in self.pushes if "Alert settings" in p[0]]

    def assert_told_once(self, words):
        before = self.state_of("disk")["last_run"]
        for _ in range(3):
            self.next_day()
        self.assertEqual(len(self.told()), 1, self.pushes)
        self.assertIn(words, self.told()[0])
        self.assertEqual(self.discord, ["🟡 Alert settings"])
        self.assertGreater(self.state_of("disk")["last_run"], before)  # the other alerts run

    def test_broken(self):
        self.settings.write_text("{oops")
        self.assert_told_once("private.json can't be read. Not running: tea-low.")

    def test_missing(self):
        self.settings.unlink()
        self.assert_told_once("private.json is missing. Not running: tea-low.")

    def test_without_the_entry(self):
        self.write(None)
        self.assert_told_once("Not running: tea-low. It ran before")

    def test_again_only_after_it_was_right(self):
        for text in ("{oops", None, "{oops"):
            self.settings.write_text(text) if text else self.write()
            self.next_day()
        self.assertEqual(len(self.told()), 2)

    def test_the_phone_down_too_discord_has_it(self):
        self.phone_up = False
        self.write(None)
        self.next_day()
        self.assertEqual(self.discord, ["🟡 Alert settings"])

    def test_a_check_retired_long_ago_is_not_news(self):
        self.write(None)
        self.run_checks(after=timedelta(days=30))
        self.assertEqual(self.told(), [])

    def test_a_slip_in_one_entry_breaks_that_one_only(self):
        for slip in ({"every": "daily"}, {"every": "1d@25:00"}, {"cooldown": "soon"}, {"look": "nothing"},
                     {"source": "tea_leaves"}, {"say": "{valu}"}, {"above": 1}, {"every": "99999999999d"}, {"cooldown": "99999999999d"},
                     {"look": "../modules/disk"}, {"look": str(self.tmp / "modules/disk")}, {"look": None}, {"below": float("nan")},
                     {"below": True}, {"below": "500"}, {"description": "{limit:c}", "below": 10**9, "say": "{limit:c}"}):
            with self.subTest(slip):
                (self.tmp / "state.json").write_text("{}")
                self.write({**ENTRY, **slip})
                self.next_day()
                self.assertEqual(self.state_of()["last_status"], "error")
                self.assertEqual(self.state_of("disk")["last_status"], "ok")
                self.assertEqual(self.told(), [])

    def test_an_entry_that_makes_no_alert_is_told_once(self):
        for mid, entry in (("new-one", {k: v for k, v in ENTRY.items() if k != "look"}), ("new-one", "oops"), ("../../new", ENTRY)):
            with self.subTest(mid=mid, entry=entry):
                self.pushes.clear()
                (self.tmp / "settings-told.json").unlink(missing_ok=True)
                self.settings.write_text(json.dumps({"tea_shelf_id": "made-1", "alerts": {"tea-low": ENTRY, mid: entry}}))
                for _ in range(3):
                    self.next_day()
                self.assertEqual(self.told(), [f"Not running: {mid}. Its entry in the alert settings can't be used."])

    def test_an_answer_that_is_no_number_is_a_broken_check(self):
        for odd in ("NaN", "null", "true", "-Infinity"):
            with self.subTest(odd):
                self.answer('{"made-1": %s}' % odd)
                self.assertEqual(self.look()[:2], ("", 1))

    def test_words_stay_one_line_of_the_alerts_own_class(self):
        self.write({**ENTRY, "name": "Low\0\ud800one", "say": "low\tnow\nother\talarm"})
        self.next_day()
        self.assertEqual(self.state_of()["active"], {"low": "low now other alarm"})
        self.assertIn(("🟡 Low one", "low now other alarm", "Hermes", "normal"), self.pushes)

    def test_a_discord_that_hangs_is_a_failed_send(self):
        with mock.patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired("hermes", 60)):
            self.assertFalse(REAL_DISCORD("title", "words"))

    def test_an_alarm_nobody_got_is_tried_again_at_the_next_look(self):
        self.module("fire", tier="alarm", out="hot\tIt burns\n")
        self.phone_up = False
        with mock.patch.object(alertlib, "_discord", lambda *a: False), mock.patch.object(alertlib, "remind", lambda tid: False):
            self.run_checks()
        self.phone_up = True
        for _ in range(3):
            self.run_checks()
        self.assertEqual([p[1] for p in self.pushes if p[2] == "Hermes urgent"], ["It burns"])
        self.assertEqual(len([c for c in self.created if "fire" in c[0]]), 1)


class Change(Base):
    def change(self, fields):
        (self.tmp / "fields.json").write_text(fields)
        with contextlib.redirect_stdout(io.StringIO()):
            private_settings.set_alert("tea-low", str(self.tmp / "fields.json"))

    def test_one_field_and_the_rest_stays(self):
        before = self.settings.read_text()
        self.change('{"below": 800}')
        self.assertEqual(json.loads(self.settings.read_text())["alerts"]["tea-low"], {**ENTRY, "below": 800})
        self.assertEqual((self.tmp / "private.json.before").read_text(), before)

    def test_the_files_rights_and_other_keys_stay(self):
        self.settings.chmod(0o600)
        self.change('{"below": 800}')
        for name in ("private.json", "private.json.before"):
            self.assertEqual((self.tmp / name).stat().st_mode & 0o777, 0o600)
        self.assertEqual(json.loads(self.settings.read_text())["tea_shelf_id"], "made-1")
        self.assertFalse((self.tmp / "private.json.new").exists())

    def test_nothing_is_replaced_by_something_wrong(self):
        before = self.settings.read_text()
        for bad, error in (("{oops", ValueError), ('{"above": 1}', SystemExit), ('{"below": "800"}', SystemExit), ('{"below": NaN}', SystemExit),
                           ('{"limit": 800}', SystemExit), ("[]", SystemExit)):
            with self.assertRaises(error):
                self.change(bad)
            self.assertEqual(self.settings.read_text(), before)


if __name__ == "__main__":
    unittest.main()
