#!/usr/bin/env python3
"""One list of what is put off, on Hermes: the real `task-session` against the real `todoist-ops.py` and
`what-now.py` on a made-up Todoist. The phone's press is the dashboard's own command."""
import json
import os
import shutil
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import test_shapes  # noqa: E402

ROOT = test_shapes.ROOT
HOUR = 3600000


class PutOff(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        m = cls.made = test_shapes.Made(None)
        cls.ssh = f"{m.home}/.local/bin/ssh"
        cls.scripts = f"{m.root}/.hermes/scripts"
        shutil.copy(cls.ssh, f"{cls.ssh}.here")
        for name in ("todoist-ops.py", "what-now.py"):
            shutil.copy(f"{cls.scripts}/{name}", f"{cls.scripts}/{name}.here")

    @classmethod
    def tearDownClass(cls):
        cls.made.stop()

    def setUp(self):
        self.reachable()
        self.newer()
        for path in (self.state_path(), f"{self.made.home}/.local/state/task-session/put-off.json", f"{self.made.home}/.local/state/task-session/projects-cache.json",
                     f"{self.made.root}/.hermes/state/snooze.json", f"{self.made.root}/.hermes/state/snooze-said.json"):
            if os.path.exists(path):
                os.remove(path)
        columns = self.made.json([sys.executable, f"{self.scripts}/what-now.py", "board"])["columns"]
        self.a, self.b = (t["id"] for t in columns["todo"][:2])  # the ones a card lists

    # --- the two machines ---

    def state_path(self):
        return f"{self.made.home}/.local/state/task-session/state.json"

    def state(self):
        try:
            with open(self.state_path(), encoding="utf-8") as f:
                return json.load(f)
        except FileNotFoundError:
            return {"main": None, "in_main": []}

    def write_state(self, s):
        os.makedirs(os.path.dirname(self.state_path()), exist_ok=True)
        with open(self.state_path(), "w", encoding="utf-8") as f:
            json.dump(s, f)

    def away(self):
        with open(self.ssh, "w", encoding="utf-8") as f:
            f.write("#!/bin/sh\necho 'ssh: connect to host hermes port 22: No route to host' >&2\nexit 255\n")

    def reachable(self):
        shutil.copy(f"{self.ssh}.here", self.ssh)

    def older(self):
        """A Hermes from before this: it has `snooze`, and no `snoozes` and no list beside the board."""
        for name, old, new in (("todoist-ops.py", 'add_parser("snoozes")', 'add_parser("not-there-yet")'),
                               ("what-now.py", 'out["put_off"]', 'out["unused"]')):
            with open(f"{self.scripts}/{name}", encoding="utf-8") as f:
                text = f.read()
            self.assertIn(old, text)
            with open(f"{self.scripts}/{name}", "w", encoding="utf-8") as f:
                f.write(text.replace(old, new))

    def newer(self):
        for name in ("todoist-ops.py", "what-now.py"):
            shutil.copy(f"{self.scripts}/{name}.here", f"{self.scripts}/{name}")

    def mac(self, *args):
        r = self.made.run([sys.executable, f"{ROOT}/bin/task-session", *args])
        self.assertEqual(r.returncode, 0, f"{args}: {r.stdout}{r.stderr}")
        return r.stdout.strip()

    def hidden(self):
        """{task id: until} of what the Mac's list puts off."""
        return {h["id"][2:]: h["until"] for h in json.loads(self.mac("cards"))["snoozed"] if h["kind"] == "task"}

    def phone(self, *args):
        r = self.made.run([sys.executable, f"{self.scripts}/todoist-ops.py", *args, "--via", "dashboard"])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def hermes(self):
        """Hermes's list, {task id or e:<mail>: until}, what still runs."""
        try:
            with open(f"{self.made.root}/.hermes/state/snooze.json", encoding="utf-8") as f:
                kept = json.load(f)
        except FileNotFoundError:
            return {}
        return {k if ":" in k else "t" + k.removeprefix("t"): v for k, v in kept.items() if v > time.time() * 1000}

    def later(self, hours):
        return int(time.time() * 1000) + hours * HOUR

    # --- Hermes away ---

    def test_put_off_with_hermes_away_holds_here_and_reaches_it_later(self):
        self.away()
        self.assertIn("this Mac only", self.mac("snooze", f"t:{self.a}", "week"))
        self.assertIn("this Mac only", self.mac("snooze", "e:m1,m2", "week"))
        self.assertEqual(self.hermes(), {})
        self.reachable()
        self.mac("look", "--quick")  # the once-a-minute timer
        self.assertEqual(sorted(self.hermes()), sorted([self.a, "e:m1", "e:m2"]))
        self.assertIn(self.a, self.hidden())
        self.assertEqual(sorted(json.loads(self.mac("mail"))["snoozed"]), ["m1", "m2"])

    def test_woken_with_hermes_away_stays_awake(self):
        self.mac("snooze", f"t:{self.a}", "week")
        self.assertIn(self.a, self.hidden())  # the list this Mac last read says it sleeps
        self.away()
        self.assertIn("this Mac only", self.mac("unsnooze", f"t:{self.a}"))
        self.reachable()
        self.assertNotIn(self.a, self.hidden())
        self.assertEqual(self.hermes(), {})

    # --- the phone, with the Mac asleep or not ---

    def test_what_the_phone_says_the_mac_follows(self):
        self.mac("snooze", f"t:{self.a}", "week")
        self.phone("back", self.a)
        self.assertNotIn(self.a, self.hidden())
        until = self.later(5)
        self.phone("snooze", self.a, str(until))
        self.assertEqual(self.hidden()[self.a], until)

    def test_both_hold_each_for_its_own_task(self):
        self.away()
        self.mac("snooze", f"t:{self.a}", "week")
        self.phone("snooze", self.b, str(self.later(30)))  # the phone's page is on Hermes: a Mac that can't reach it doesn't matter
        self.reachable()
        self.assertEqual(sorted(self.hidden()), sorted([self.a, self.b]))
        self.assertEqual(sorted(self.hermes()), sorted([self.a, self.b]))

    def test_of_two_presses_on_one_task_the_later_counts(self):
        self.away()
        self.mac("snooze", f"t:{self.a}", "week")
        until = self.later(30)
        self.phone("snooze", self.a, str(until))
        self.reachable()
        self.assertEqual(self.hidden(), {self.a: until})
        self.phone("snooze", self.b, str(self.later(30)))
        self.away()
        self.mac("snooze", f"t:{self.b}", "week")
        self.reachable()
        self.assertGreater(self.hidden()[self.b], self.later(100))
        self.assertGreater(self.hermes()[self.b], self.later(100))

    # --- the move, older sides, undos ---

    def test_what_the_mac_had_before_goes_over_and_only_makes_longer(self):
        long, short, mail = self.later(200), self.later(2), self.later(50)
        self.phone("snooze", self.b, str(long))
        self.write_state({"main": None, "in_main": [], "snoozed": {self.a: long, self.b: short, "e:m1": mail, "a:x": mail},
                          "panel_snoozed": [self.a]})
        self.assertEqual(self.hidden(), {self.a: long, self.b: long})
        self.assertEqual(self.hermes(), {self.a: long, self.b: long, "e:m1": mail})  # `a:` is an answer of this Mac's, not a task or mail
        self.assertEqual(self.state()["snoozed"]["a:x"], mail)

    def test_an_older_hermes_takes_tasks_as_before_and_mail_waits_here(self):
        self.older()
        phones = self.later(200)
        self.phone("snooze", self.b, str(phones))
        self.write_state({"main": None, "in_main": [], "snoozed": {self.b: self.later(2)}})  # from before: it must not shorten the phone's
        self.mac("snooze", f"t:{self.a}", "week")
        self.assertIn("this Mac only", self.mac("snooze", "e:m1", "week"))
        self.assertEqual(sorted(self.hermes()), sorted([self.a, self.b]))
        self.assertEqual(self.hidden()[self.b], phones)
        self.phone("back", self.a)
        self.assertNotIn(self.a, self.hidden())
        self.newer()
        self.hidden()
        self.assertEqual(sorted(self.hermes()), sorted([self.b, "e:m1"]))
        self.assertEqual(self.hermes()[self.b], phones)

    def test_an_older_hermes_again_wakes_nothing(self):
        self.mac("snooze", f"t:{self.a}", "week")
        self.mac("snooze", "e:m1", "week")
        self.older()
        self.assertIn(self.a, self.hidden())
        self.assertIn("m1", json.loads(self.mac("mail"))["snoozed"])
        self.newer()
        self.assertIn(self.a, self.hidden())
        self.assertEqual(sorted(self.hermes()), sorted([self.a, "e:m1"]))

    def test_an_older_mac_in_between_wakes_nothing(self):
        self.mac("snooze", f"t:{self.a}", "week")
        s = self.state()
        self.assertIn(self.a, s["snoozed"])  # A copy an older Mac hides by, also with Hermes away
        del s["snoozed"][self.a]  # An older Mac dropped its own once Hermes had it
        s["snoozed"]["e:m9"] = week = self.later(160)  # and put off a mail, on itself only
        self.write_state(s)
        self.assertIn(self.a, self.hidden())
        self.assertEqual(self.hermes()["e:m9"], week)
        self.assertIn(self.a, self.hermes())

    def test_the_old_panels_list_sent_again_does_not_undo_the_phone(self):
        sent = json.dumps({self.a: self.later(100)})
        self.mac("snoozes", sent)
        self.assertIn(self.a, self.hermes())
        self.phone("back", self.a)
        self.assertNotIn(self.a, self.hidden())
        self.mac("snoozes", sent)
        self.assertNotIn(self.a, self.hidden())
        self.mac("snoozes", "{}")
        self.assertEqual(self.hermes(), {})

    # --- the review's: each failed before its mend ---

    def test_a_phone_wake_after_the_move_holds_against_the_old_panel(self):
        sent = {self.a: self.later(100)}
        self.write_state({"main": None, "in_main": [], "snoozed": dict(sent), "panel_snoozed": [self.a]})  # as it is on the day of the install
        self.hidden()
        self.assertIn(self.a, self.hermes())
        self.phone("back", self.a)
        self.assertNotIn(self.a, self.hidden())
        self.mac("snoozes", json.dumps(sent))  # the panel's own list still has it
        self.assertNotIn(self.a, self.hidden())
        self.assertEqual(self.hermes(), {})

    def test_a_mail_woken_on_an_older_mac_stays_awake(self):
        self.mac("snooze", "e:m1,m2", "week")
        s = self.state()
        del s["snoozed"]["e:m1"]  # An older Mac's "bring back", which it tells nobody
        self.write_state(s)
        self.hidden()
        self.assertEqual(list(json.loads(self.mac("mail"))["snoozed"]), ["m2"])
        self.assertEqual(list(self.hermes()), ["e:m2"])
        os.remove(self.state_path())  # A list that is gone says nothing of a wake
        self.hidden()
        self.assertEqual(list(self.hermes()), ["e:m2"])

    def test_stopped_between_its_two_files_the_mac_undoes_nothing(self):
        self.mac("snooze", f"t:{self.a}", "week")
        self.phone("back", self.a)
        os.mkdir(self.state_path() + ".tmp")  # state.json can't be written
        try:
            self.made.run([sys.executable, f"{ROOT}/bin/task-session", "cards"])
        finally:
            os.rmdir(self.state_path() + ".tmp")
        self.assertNotIn(self.a, self.hidden())
        self.assertEqual(self.hermes(), {})

    def test_what_waits_does_not_double_the_wait_for_a_hermes_that_is_away(self):
        calls = f"{self.made.home}/ssh-calls"
        self.hidden()
        self.away()
        with open(self.ssh, encoding="utf-8") as f:
            text = f.read()
        with open(self.ssh, "w", encoding="utf-8") as f:
            f.write(text.replace("\n", f"\necho x >> '{calls}'\n", 1))
        self.addCleanup(lambda: os.path.exists(calls) and os.remove(calls))

        def tries():
            if os.path.exists(calls):
                os.remove(calls)
            self.made.run([sys.executable, f"{ROOT}/bin/task-session", "cards"])
            with open(calls, encoding="utf-8") as f:
                return len(f.readlines())
        nothing_waits = tries()
        self.mac("snooze", f"t:{self.a}", "week")
        self.assertEqual(tries(), nothing_waits)

    def test_the_lists_say_what_waits_until_it_is_sent(self):
        self.away()
        self.mac("snooze", "e:m1", "week")
        self.assertEqual(json.loads(self.mac("mail"))["unsent"], 1)
        self.reachable()
        self.assertEqual(json.loads(self.mac("cards"))["unsent"], 0)
        self.assertEqual(json.loads(self.mac("mail"))["unsent"], 0)

    def test_the_rehearsal_before_an_install_reads_the_board_with_a_put_off_hermes_has_not_had(self):
        # seen: its made-up Hermes refused the put-off in the words of one that can't be reached, so `install mac` stopped
        self.away()
        self.mac("snooze", f"t:{self.a}", "week")
        self.reachable()
        code = f"""import os, sys
sys.path[:0] = [{ROOT + '/tools'!r}, {ROOT!r}, {ROOT + '/core'!r}]
import rehearse
rehearse.READS = tuple(r for r in rehearse.READS if r[2] in (("board",), ("questions",), ("cards",)))
home = os.path.expanduser("~")
print(rehearse.run({ROOT!r}, {ROOT!r}, home, home + "/.local/state/task-session", "hermes"))"""
        r = self.made.run([sys.executable, "-c", code])
        self.assertEqual((r.returncode, r.stdout.splitlines()[-1:]), (0, ["[]"]), r.stdout + r.stderr)
        self.assertNotIn("couldn't try", r.stdout)
        self.assertEqual(self.hermes(), {})  # nothing left the made-up home


if __name__ == "__main__":
    unittest.main()
