"""`speed-facts`: a week of building, counted beside the week before. Made-up record, transcripts and git."""
import datetime as dt
import json
import os
import subprocess
import sys
import tempfile
import unittest

from paths import ROOT

SCRIPT = f"{ROOT}/skills/orchestrator/bin/speed-facts"
BEFORE, NOW = dt.datetime(2027, 1, 4, 10), dt.datetime(2027, 1, 11, 10)  # A Monday of each week; the week before ends 01-10
END = "2027-01-17"


def iso(t):
    return t.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class SpeedFacts(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.repo = f"{self.home}/repos/global-inbox"
        os.makedirs(self.repo)
        os.makedirs(f"{self.home}/.config/gi")
        with open(f"{self.home}/.config/gi/settings.json", "w") as f:
            json.dump({"vault": f"{self.home}/vault", "repos_folder": f"{self.home}/repos", "unusual_weeks": "none"}, f)
        self.record, self.n = [], 0
        self.git("init", "-q", "-b", "main")

    def git(self, *args, at=None):
        env = dict(os.environ, HOME=self.home, GIT_AUTHOR_NAME="a", GIT_AUTHOR_EMAIL="a@b", GIT_COMMITTER_NAME="a", GIT_COMMITTER_EMAIL="a@b")
        if at:
            env.update(GIT_AUTHOR_DATE=f"{int(at.timestamp())} +0000", GIT_COMMITTER_DATE=f"{int(at.timestamp())} +0000")
        subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, env=env)

    def session(self, role, start, minutes, step="s1", topic="t1", ran=None):
        """A session of this role that reported after `minutes`; `ran`: (test files, seconds, {file: seconds}) a test run it saw."""
        self.n += 1
        sid = f"{self.n:08d}-0000-0000-0000-000000000000"
        at = start.timestamp()
        self.record.append({"ev": "session", "sid": sid, "project": "global-inbox", "role": role, "started": at, "at": at, "step": step, "topic": topic})
        self.record.append({"ev": "said", "kind": "report", "by": sid, "at": at + minutes * 60})
        rows = [{"type": "user", "timestamp": iso(start), "message": {"content": "go"}}]
        if ran:
            files, secs, each = ran
            began = start + dt.timedelta(minutes=1)
            rows.append({"type": "assistant", "timestamp": iso(began), "message": {"id": sid, "usage": {}, "content": [
                {"type": "tool_use", "id": "u1", "name": "Bash", "input": {"command": "global-inbox test"}}]}})
            said = "".join(f"ok   {s}s  tests/{name}\n" for name, s in each.items()) + f"{files} test file(s) in {secs} seconds, 0 failed"
            rows.append({"type": "user", "timestamp": iso(began + dt.timedelta(seconds=secs + 60)),
                         "message": {"content": [{"type": "tool_result", "tool_use_id": "u1", "content": said}]}})
        os.makedirs(f"{self.home}/.claude/projects/global-inbox", exist_ok=True)
        with open(f"{self.home}/.claude/projects/global-inbox/{sid}.jsonl", "w") as f:
            f.write("".join(json.dumps(r, separators=(",", ":")) + "\n" for r in rows))
        os.utime(f.name, (at + 3600, at + 3600))  # A transcript older than the week isn't opened

    def week(self, monday, steps=4, build=30, review=20, run=300, test=40, story=1):
        for i in range(steps):
            day = monday + dt.timedelta(days=i, hours=i)
            self.session("impl", day, build, step=f"{story}-{i}", ran=(70, run + story + i, {"test_slow.py": test, "test_quick.py": 2}))
            self.session("review", day + dt.timedelta(hours=2), review, step=f"{story}-{i}")
            self.session("desk", day + dt.timedelta(hours=4), 5, step=None, ran=(70, run + 7 * story + i, {}))
            self.git("commit", "-q", "--allow-empty", "-m", f"a step (global-inbox {story}, chunk {i + 1})", at=day + dt.timedelta(hours=5))

    def count(self, *args):
        os.makedirs(f"{self.home}/.local/state/gi", exist_ok=True)
        with open(f"{self.home}/.local/state/gi/record.jsonl", "w") as f:
            f.write("".join(json.dumps(e) + "\n" for e in self.record))
        env = dict(os.environ, HOME=self.home)
        env.pop("GI_CONFIG", None)
        r = subprocess.run([sys.executable, SCRIPT, "--end", END, *args], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout

    def slower(self, text):
        return text.split("## Slower or worse")[1].strip().split("\n")

    def test_an_ordinary_week_says_nothing(self):
        self.week(BEFORE)
        self.week(NOW, build=32, review=19, run=310, test=41, story=2)
        text = self.count()
        self.assertEqual(self.slower(text), ["Nothing."])
        self.assertIn("| planned steps done a day | 0.6 | 0.6 |", text)
        self.assertIn("| build, minutes (middle) | 32 | 30 |", text)

    def test_a_week_made_slower_is_named(self):
        self.week(BEFORE)
        self.week(NOW, steps=2, build=70, run=900, test=200, story=2)
        said = "\n".join(self.slower(self.count()))
        for what in ("planned steps done a day", "build, minutes", "install, minutes", "test_slow.py"):
            self.assertIn(what, said)
        self.assertNotIn("review", said)
        self.assertNotIn("test_quick", said)

    def test_a_second_build_of_a_step_is_repair(self):
        self.week(BEFORE)
        self.week(NOW, story=2)
        self.session("impl", NOW + dt.timedelta(days=5), 45, step="2-0")
        text = self.count()
        self.assertIn("| repair, minutes (middle) | 45 | – |", text)
        self.assertIn("| build, minutes (middle) | 30 | 30 |", text)

    def test_a_desk_started_at_the_notes_top_folder_counts(self):
        self.week(NOW)
        day = NOW + dt.timedelta(days=1, hours=12)
        for i in range(9):
            self.session("desk", day + dt.timedelta(hours=i), 5, step=None, ran=(70, 3000 + i, {}))
            self.record = self.record[:-2]  # started by hand: no line in the record
            os.makedirs(f"{self.home}/.claude/projects/-u-vault", exist_ok=True)
            name = f"{self.n:08d}-0000-0000-0000-000000000000.jsonl"
            os.replace(f"{self.home}/.claude/projects/global-inbox/{name}", f"{self.home}/.claude/projects/-u-vault/{name}")
        self.assertIn("| install, minutes (tests and wait) | 51 | – |", self.count())

    def test_a_private_session_is_not_counted_or_opened(self):
        self.week(NOW)
        before = self.count()
        self.session("impl", NOW + dt.timedelta(days=1), 600, step="9-9", ran=(70, 5000, {"test_of_a_secret.py": 999}))
        self.record[-2]["private"] = True
        self.assertEqual(self.count(), before)
        self.record[-2]["project"] = "none"  # one started at the notes' top folder isn't either
        self.assertEqual(self.count(), before)

    def test_it_writes_only_where_it_is_told(self):
        self.week(NOW)
        self.count()
        self.assertFalse(os.path.exists(f"{self.home}/vault"))
        self.count("--out", f"{self.home}/out")
        self.assertEqual(os.listdir(f"{self.home}/out"), [f"speed-{END}.md"])

    def test_cost_facts_writes_it_beside_its_own_week(self):
        self.week(NOW)
        self.count()
        os.makedirs(f"{self.home}/out")
        r = subprocess.run([sys.executable, f"{ROOT}/bin/cost-facts", "--end", END, "--out", f"{self.home}/out", "--projects-dir", f"{self.home}/.claude/projects"],
                           capture_output=True, text=True, env=dict(os.environ, HOME=self.home, TASK_SESSION_STATE=f"{self.home}/state"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn(f"speed-{END}.md", os.listdir(f"{self.home}/out"))


if __name__ == "__main__":
    unittest.main()
