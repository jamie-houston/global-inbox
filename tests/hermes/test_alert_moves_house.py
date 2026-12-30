"""The checks of the house and the network, moved so that what is the owner's is in the settings: each still says what
it said before. The expected words are what the program before the move printed on these made-up answers. The checks a
computer keeps to itself are held the same way beside their own sources.

    python3 -m unittest test_alert_moves_house      (from this folder)
"""
import tempfile, unittest
from datetime import timedelta
from pathlib import Path
from unittest import mock

import check_run
import test_alert_clear
from test_reaching import HERE, alertlib

private_settings = alertlib.private_settings


class Check(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.state = Path(tmp.name)

    def run_it(self, name, table=None, **more):
        return check_run.run(name, self.state, table, **more)


class OneCallToHomeAssistant(Check):
    def test_the_address_and_the_token_are_read_at_once(self):
        with mock.patch.object(Path, "read_text", lambda p, *a, **k: "# A=1\nB=x=y\nnot a line\n"):
            self.assertEqual(alertlib.env_file(), {"B": "x=y"})
        with mock.patch.object(alertlib, "env_file", lambda: {}), self.assertRaises(KeyError):
            alertlib.home_assistant()  # before any request: a missing token is a broken check, not a quiet "down"

    def test_it_sends_the_token(self):
        with mock.patch.object(alertlib, "env_file", lambda: {"HA_TOKEN": '"made-up"'}), \
                mock.patch("urllib.request.urlopen") as urlopen:
            alertlib.home_assistant()("states", timeout=15)
        req = urlopen.call_args.args[0]
        self.assertEqual((req.full_url, req.get_header("Authorization"), urlopen.call_args.kwargs),
                         ("http://127.0.0.1:1/ha/api/states", "Bearer made-up", {"timeout": 15}))


class HomeAssistantUnreachable(Check):
    UP = {"/api/": {"message": "API running."}}

    def look(self, table=None, **more):
        return self.run_it("ha-unreachable", table, **more)

    def test_answering(self):
        self.assertEqual(self.look(self.UP), (["#status Home Assistant answering"], 0, ""))

    def test_failing_once_then_twice_then_back(self):
        down = {"/api/": OSError("made-up: refused")}
        self.assertEqual(self.look(down), (["#status HA failed 1 check(s) in a row: made-up: refused", "#unsure"], 0, ""))
        self.assertEqual(self.look(down), (
            ["#status HA failed 2 check(s) in a row: made-up: refused",
             "down\tHome Assistant isn't answering (made-up: refused). Phone pushes and the heartbeat watchdog depend on it — check the HA host."],
            0, ""))
        self.assertEqual(self.look(self.UP), (["#status Home Assistant answering"], 0, ""))
        self.assertEqual((self.state / "fails").read_text(), "0")

    def test_it_asks_the_address_in_the_settings(self):
        asked = []
        self.look(self.UP, asked=asked)
        self.assertEqual(asked, ["http://127.0.0.1:1/ha/api/"])

    def test_no_token_or_address_is_a_broken_check_not_an_alarm(self):
        for _ in range(3):
            self.assertEqual(self.look(self.UP, env="OTHER=1\n")[:2], ([], 1))
        with mock.patch.object(private_settings, "FILE", str(self.state / "none")):
            self.assertEqual(self.look(self.UP)[:2], ([], 1))

    def test_the_header(self):
        header = check_run.header("ha-unreachable")
        self.assertTrue(header.pop("description").startswith("HA stops answering on two checks in a row (~5-10 min)."))
        self.assertEqual(header, {"name": "Home Assistant unreachable", "every": "5m", "tier": "alarm", "cooldown": "4h",
                                  "area": "home", "broken": "", "closes": "yes"})


class TheAlarmWithHomeAssistantOff(test_alert_clear.Base):
    """The real runner and the real check against an address where nothing listens: it still reaches the owner."""

    def put(self, source, to, **swap):
        text = (HERE / source).read_text().replace("/home/hermes", str(self.tmp))
        for old, new in swap.items():
            text = text.replace(old, new)
        (self.tmp / to).write_text(text)

    def test_as_an_alarm(self):
        (self.tmp / ".hermes/scripts").mkdir(parents=True)
        (self.tmp / ".hermes/.env").write_text("HA_TOKEN=made-up\n")
        self.put("private_settings.py", ".hermes/scripts/private_settings.py")
        (self.tmp / ".hermes/state").mkdir()
        (self.tmp / ".hermes/state/private.json").write_text('{"home_assistant_url": "http://127.0.0.1:1"}')
        self.put("alerts/alertlib.py", "alertlib.py")  # the check finds it beside it, as on Hermes
        self.put("alerts/modules/ha-unreachable.py", "modules/ha-unreachable.py")
        self.phone_up = False  # the push goes through Home Assistant
        self.run_checks()
        self.assertEqual(self.created, [])  # one failure is not yet an alarm
        self.run_checks(after=timedelta(minutes=5))
        self.assertEqual(self.created, [("🔴 Home Assistant unreachable", "home", 1)])
        self.assertEqual(self.reminded, ["T1"])
        self.assertEqual(self.discord, ["🔴 Home Assistant unreachable"])


if __name__ == "__main__":
    unittest.main()
