"""The front desk of a Mac without a server: only with `front_desk` in the settings, and only for what takes work. `hc` is a stand-in."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()

DESK = "11111111-1111-1111-1111-111111111111"
CODE = """import importlib.machinery, importlib.util, sys
loader = importlib.machinery.SourceFileLoader("ts", sys.argv[1])
ts = importlib.util.module_from_spec(importlib.util.spec_from_loader("ts", loader))
loader.exec_module(ts)
mid = ts.note_said("say", sys.argv[2], project="paint", private=False)
ts.note_reply(mid, sys.argv[3], run="a-run", sid="a-run")
print(mid)"""


class Desk(unittest.TestCase):
    def home(self, **settings):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.dir = os.path.realpath(d.name)
        self.put(".config/gi/settings.json", json.dumps({"vault": "~/notes", **settings}))
        self.put("notes/areas/work/paint/paint.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: paint\n---\n")
        self.put(".local/state/task-session/sessions.json", json.dumps({DESK: {"project": "none", "role": "desk", "started": "2026-01-01T00:00:00+0000"}}))
        for name in ("hc", "herdr-app"):
            self.put(f".local/bin/{name}", "")
            shutil.copy(f"{ROOT}/tests/made_up_herdr.py", f"{self.dir}/.local/bin/{name}")
            os.chmod(f"{self.dir}/.local/bin/{name}", 0o755)

    def put(self, path, text):
        os.makedirs(os.path.dirname(f"{self.dir}/{path}"), exist_ok=True)
        with open(f"{self.dir}/{path}", "w") as f:
            f.write(text)

    def desk(self, **labels):
        """A Claude session in a terminal with these labels."""
        self.put("herdr/t1.json", json.dumps({"address": "t1", "pid": os.getpid(), "argv": ["claude"], "created_ms": 1, "labels": labels, "name": "desk"}))
        self.put("herdr/t1.in", "")

    def typed(self):
        with open(f"{self.dir}/herdr/t1.in") as f:
            return [json.loads(line) for line in f]

    def run_it(self, *argv, **env):
        env = {"HOME": self.dir, "PATH": f"{self.dir}/.local/bin:/usr/bin:/bin", "TMPDIR": os.environ["TMPDIR"], "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1", **env}
        r = subprocess.run([sys.executable, *argv], capture_output=True, text=True, env=env, timeout=60, cwd=self.dir, stdin=subprocess.DEVNULL)
        self.assertNotIn("Traceback", r.stderr)
        return r

    def ts(self, *args, **env):
        return self.run_it(f"{ROOT}/bin/task-session", *args, **env)

    def asks(self, words="Look over the jobs.", reply="That is more than reading.\nNEEDS WORK: review the jobs"):
        r = self.run_it("-c", CODE, f"{ROOT}/bin/task-session", words, reply)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split()[-1]

    def test_what_takes_work_is_typed_to_the_desk_once_and_the_desk_says_what_became_of_it(self):
        self.home(front_desk="Desky")
        self.desk(role="boss")
        mid = self.asks()
        words, = self.typed()
        self.assertIn("review the jobs", words)
        self.assertIn(f"told say:{mid} --started TOPIC", words)
        self.asks("What is it?", "A gate.")
        self.assertEqual(len(self.typed()), 1, "a reply that takes no work stays on its page")
        self.assertIn(mid, self.ts("reports").stdout, "until the desk has said what it does with it")
        said = self.ts("told", f"say:{mid}", "--not-needed", "it was done", CLAUDE_CODE_SESSION_ID=DESK, CLAUDECODE="1")
        self.assertEqual((said.returncode, said.stdout), (0, "said in that talk\n"), said.stderr)
        self.assertEqual(self.ts("reports").stdout, "no report is waiting\n")

    def test_with_no_desk_open_it_waits_and_nothing_is_typed_into_another_session(self):
        self.home(front_desk="Desky")
        self.desk(role="hand")
        mid = self.asks()
        self.assertEqual(self.typed(), [])
        self.assertIn(mid, self.ts("reports", "--ids").stdout)

    def test_send_to_the_front_desk(self):
        self.home(front_desk="Desky")
        self.desk(role="boss")
        mid = self.asks("What is it?", "A gate.")
        self.assertEqual(self.ts("topic", "--", "desk", mid).stdout, "the front desk has it\n")
        self.assertIn("What is it?", self.typed()[0])

    def test_without_the_setting_there_is_no_desk(self):
        for given in ({}, {"front_desk": ""}, {"front_desk": True}):
            with self.subTest(given=given):
                self.home(**given)
                self.desk(role="boss")
                mid = self.asks()
                self.assertEqual(self.typed(), [])
                for args in (("told", f"say:{mid}", "--batch"), ("topic", "--", "desk", mid)):
                    self.assertIn("there is no front desk on this Mac", self.ts(*args).stderr)

    def test_a_report_and_the_desks_other_commands_go_as_without_one(self):
        self.home(front_desk="Desky")
        self.desk(role="boss")
        self.assertIn("saved, for Overview", self.ts("report", "The gate is painted.").stdout)
        self.assertEqual(self.typed(), [])
        for args in (["review"], ["main"], ["handover"], ["release"], ["not-right", "x", "y"]):
            self.assertIn("isn't the front desk's", self.ts(*args).stderr)


if __name__ == "__main__":
    unittest.main()
