"""`gi buttons`: the buttons at the left of Overview, kept in `buttons.json` beside the views. Made-up data only."""
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor

import paths  # noqa: F401 (the folders)
import practice_lock

practice_lock.require()

START = ["topics", "sessions", "tasks", "messages", "mail", "jobs"]


class Buttons(unittest.TestCase):
    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="gi-buttons-")
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)
        os.makedirs(f"{self.home}/config")
        self.path = f"{self.home}/config/buttons.json"
        self.env = {"HOME": self.home, "PATH": os.environ["PATH"], "TMPDIR": os.environ.get("TMPDIR", "/tmp"), "GI_STATE": f"{self.home}/state",
                    "GI_CONFIG": f"{self.home}/config", "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
        self.settings(server="http://127.0.0.1:1")
        self.gi("view", "Work", "what=work")

    def settings(self, **more):
        with open(f"{self.home}/config/settings.json", "w") as f:
            json.dump({"me": "robin", "machine": "mac", **more}, f)

    def gi(self, *args, code=0):
        r = subprocess.run([sys.executable, f"{paths.ROOT}/bin/gi", *args], env=self.env, capture_output=True, text=True)
        self.assertEqual(r.returncode, code, f"{args}: {r.stdout}{r.stderr}")
        return r.stdout + r.stderr

    def row(self):
        return json.loads(self.gi("buttons", "--json"))["row"]

    def file(self):
        try:
            with open(self.path, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None

    def lines(self, out):
        """The `gi ...` lines printed as the way back, run."""
        back = [line.strip() for line in out.splitlines() if line.strip().startswith("gi ")]
        back += [line.split(": ", 1)[1] for line in out.splitlines() if ": gi " in line]
        self.assertTrue(back, out)
        for line in back:
            self.gi(*shlex.split(line)[1:])

    def test_without_a_file_the_starting_row_and_what_can_be_added(self):
        self.assertEqual(self.row(), START)
        out = self.gi("buttons")
        self.assertIn("1. Overview", out)
        self.assertIn("3. Tasks", out)
        self.assertIn("Work", out.split("To add")[1])
        self.assertIsNone(self.file(), "looking writes nothing")

    def test_add_move_take_off_and_the_whole_row_each_with_its_way_back(self):
        for args, want in ((["--add", "Work", "--place", "2"], ["topics", "Work", "sessions", "tasks", "messages", "mail", "jobs"]),
                           (["--add", "Due today", "--place", "1"], ["Due today", *START]),
                           (["--add", "Mail", "--place", "2"], ["topics", "mail", "sessions", "tasks", "messages", "jobs"]),
                           (["--take-off", "Messages"], ["topics", "sessions", "tasks", "mail", "jobs"]),
                           (["Overview", "Work", "Due today"], ["topics", "Work", "Due today"])):
            before = self.row()
            out = self.gi("buttons", *args)
            self.assertEqual(self.row(), want, args)
            self.lines(out)
            self.assertEqual(self.row(), before, f"the way back of {args}: {out}")
        self.assertEqual(json.loads(self.file() or json.dumps(START)), START)

    def test_an_unknown_name_changes_nothing_and_says_what_there_is(self):
        self.gi("buttons", "--add", "Work")
        was = self.file()
        self.assertIn("already", self.gi("buttons", "--add", "Work"))
        for args in (["--add", "Nope"], ["--take-off", "Nope"], ["Overview", "Nope"]):
            out = self.gi("buttons", *args, code=1)
            self.assertIn("Nope", out)
            self.assertIn("Due today", out)
            self.assertEqual(self.file(), was, args)

    def test_overview_stays(self):
        for args in (["--take-off", "Overview"], ["Work", "Tasks"], ["Overview", "Work", "Work"]):
            self.gi("buttons", *args, code=1)
        self.assertIsNone(self.file())

    def test_it_holds_names_only(self):
        self.gi("buttons", "--add", "Work")
        self.assertEqual(json.loads(self.file()), [*START, "Work"])

    def test_reset_takes_the_file_away_keeps_every_view_and_can_be_taken_back(self):
        self.gi("buttons", "Overview", "Work", "Due today")
        views = self.gi("view", "--json")
        out = self.gi("buttons", "--reset")
        self.assertEqual(self.row(), START)
        self.assertIsNone(self.file())
        self.assertEqual(self.gi("view", "--json"), views)
        self.lines(out)
        self.assertEqual(self.row(), ["topics", "Work", "Due today"])

    def test_the_starting_row_again_is_no_file_so_a_later_list_shows(self):
        self.gi("buttons", "--add", "Work")
        self.gi("buttons", "--take-off", "Work")
        self.assertEqual(self.row(), START)
        self.assertIsNone(self.file())

    def test_a_view_renamed_or_deleted_goes_with_it(self):
        self.gi("buttons", "--add", "Work", "--place", "2")
        self.gi("view", "Work", "--rename", "All of it")
        self.assertEqual(self.row()[1], "All of it")
        out = self.gi("view", "All of it", "--remove")
        self.assertEqual(self.row(), START)
        self.assertIsNone(self.file(), "not only left out: gone from the file, and the starting row needs none")
        self.lines(out)
        self.assertEqual(self.row()[1], "All of it", out)
        self.gi("view", "Plans", "what=plan")
        self.gi("buttons", "--add", "Plans")
        self.gi("forget", "Plans")
        self.assertNotIn("Plans", json.loads(self.file()))

    def test_an_entry_whose_view_is_gone_anyway_is_not_there(self):
        with open(self.path, "w") as f:
            json.dump(["topics", "Gone view", "Work"], f)
        self.assertEqual(self.row(), ["topics", "Work"])

    def test_a_fixed_list_wins_over_a_view_of_its_name(self):
        self.gi("view", "Messages", "what=message")
        out = self.gi("buttons")
        self.assertIn("rename the view", out)
        self.gi("buttons", "--add", "Work")
        self.gi("view", "Messages", "--remove")
        self.assertIn("messages", self.row(), "the fixed list stays when the view of its name goes")

    def test_a_file_that_does_not_read_is_said_and_not_written_over(self):
        with open(self.path, "w") as f:
            f.write("not json{")
        got = json.loads(self.gi("buttons", "--json"))
        self.assertEqual(got["row"], START)
        self.assertIn("buttons.json", got["why"])
        self.assertIn("buttons.json", self.gi("buttons"))
        self.gi("buttons", "--add", "Work", code=1)
        self.gi("view", "Work", "--rename", "Other")
        self.gi("view", "Other", "--remove")
        self.assertEqual(self.file(), "not json{")
        self.gi("buttons", "--reset")
        self.assertIsNone(self.file())
        with open(f"{self.path}.before", encoding="utf-8") as f:
            self.assertEqual(f.read(), "not json{")

    def test_changes_at_the_same_moment_lose_none(self):
        names = [f"View {n}" for n in range(8)]
        for name in names:
            self.gi("view", name, "what=plan")
        with ThreadPoolExecutor(8) as pool:
            list(pool.map(lambda name: self.gi("buttons", "--add", name), names))
        self.assertEqual(sorted(self.row()), sorted([*START, *names]))

    def test_without_a_server_no_mail_is_offered(self):
        self.settings()
        self.assertNotIn("Mail", self.gi("buttons").split("To add")[1])


if __name__ == "__main__":
    unittest.main()
