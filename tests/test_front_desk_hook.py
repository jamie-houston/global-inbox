import importlib.machinery
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock

from paths import PARTS, ROOT, made_up_settings
import practice_lock

practice_lock.require()

HOOK = f"{ROOT}/bin/front-desk-hook"
fd = importlib.machinery.SourceFileLoader("fd", HOOK).load_module()

TABLE = """## Sessions it manages
| Name | Where | Doing | When it reports |
|---|---|---|---|
| `gi-a` | x | y | z |

## Queue
| `not-a-session` |
"""

# the one page the orchestrator skill describes: three headings, rows only for sessions that are there
ONE_PAGE = """## Now
- `gi-old` was looked at; nothing is under way.

## Sessions it manages

| Name | When it reports |
|---|---|
| `gi-a` | read the plan |

The owner's own: `talk-1`.

## Start again at a takeover
- one wait each: `bash watch.sh NAME`
"""


def call(tokens, **extra):
    return json.dumps({"type": "assistant", "message": {"usage": {
        "input_tokens": 2, "cache_creation_input_tokens": 1000, "cache_read_input_tokens": tokens - 1002}},
        **extra}, separators=(",", ":"))


def term(name, front=False):
    return {"address": "t1" + name, "name": name, "labels": {"desk": "front"} if front else {}}


class Hook(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, d, ignore_errors=True)
        self.transcript, self.file = os.path.join(d, "t.jsonl"), os.path.join(d, "front-desk.md")
        real = fd.FILE, fd.STATE, fd.live, fd.MARK, fd.reports
        self.addCleanup(setattr, fd, "passed", fd.passed)
        self.real_passed, fd.passed = fd.passed, lambda: {}
        self.addCleanup(setattr, fd, "answers", fd.answers)
        self.real_answers, fd.answers = fd.answers, lambda: []
        self.addCleanup(setattr, fd, "reports", real[4])
        self.real_reports, fd.reports = fd.reports, lambda: []
        self.addCleanup(lambda: (setattr(fd, "FILE", real[0]), setattr(fd, "STATE", real[1]),
                                 setattr(fd, "live", real[2]), setattr(fd, "MARK", real[3])))
        fd.FILE, fd.STATE, fd.MARK = self.file, os.path.join(d, "state"), 200_000
        fd.live = lambda: [term("gi-a")]
        with open(self.file, "w") as f:
            f.write(TABLE)

    def turn(self, tokens):
        with open(self.transcript, "a") as f:
            f.write(call(tokens) + "\n" + call(900_000, isSidechain=True) + "\n")
        return fd.check({"session_id": "s1", "transcript_path": self.transcript})

    def test_warns_once_per_mark_and_again_after_a_summary(self):
        told = lambda tokens: self.turn(tokens).get("hookSpecificOutput", {}).get("additionalContext", "")
        self.assertEqual(self.turn(150_000), {})
        self.assertIn("203K", told(203_000))
        self.assertEqual(self.turn(240_000), {})
        self.assertIn("251K", told(251_000))
        self.assertEqual(self.turn(90_000), {})
        self.assertIn("201K", told(201_000))

    def test_the_large_context_notice_is_for_the_desk_not_for_jordy(self):
        out = self.turn(303_000)
        self.assertNotIn("systemMessage", out)  # nothing is put in front of Jordy by the hook
        told = out["hookSpecificOutput"]["additionalContext"]
        self.assertIn("Tell Jordy in one line", told)
        self.assertIn("hand over at a quiet moment", told)
        self.assertNotIn("until Jordy says", told)

    def test_table_names(self):
        self.assertEqual(fd.listed(TABLE), {"gi-a"})
        self.assertIsNone(fd.listed("no table"))

    def test_a_closed_row_is_reported_until_it_is_taken_out(self):
        rows = ["(`gi-b`, closed 01-02)", "(`gi-c`, `gi-d`, closed)", "(`gi-e` and its review, closed 01-02: LIVE in `mac-1`)",
                "(the other computer; `gi-f` closed)", "~~`gi-g`~~ (closed)"]
        with open(self.file, "w") as f:
            f.write(TABLE.replace("| `gi-a` | x | y | z |\n", "".join(f"| {r} | x | y | z |\n" for r in ["`gi-a`", "(same)", "none", *rows])))
        told = self.turn(1000)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("(listed but not running: gi-b, gi-c, gi-d, gi-e, gi-f, gi-g)", told)

    def test_a_name_with_words_beside_it_is_read(self):
        rows = "| `gi-a` (its review) | x |\n| `gi-b`, `gi-c` | x |\n| gi-d | x |\n| (no session here) | x |\n"
        self.assertEqual(fd.listed("## Sessions it manages\n| Name | When it reports |\n|---|---|\n" + rows), {"gi-a", "gi-b", "gi-c", "gi-d"})

    def test_the_one_page_note_is_left_in_peace(self):
        with open(self.file, "w") as f:
            f.write(ONE_PAGE)
        self.assertEqual(self.turn(1000), {})

    def test_a_difference_is_told_once(self):
        fd.live = lambda: [term("gi-b", front=True), term("jordys-own")]
        told = self.turn(1000)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("running but not listed: gi-b;", told)
        self.assertIn("listed but not running: gi-a", told)
        self.assertNotIn("jordys-own", told)
        self.assertEqual(self.turn(1000), {})

    def test_saved_reports_are_pointed_out_once(self):
        """With the real `task-session`, on a home folder of its own: a report nobody took, a second one, and both dealt with."""
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        os.makedirs(f"{home}/.local/bin")
        with open(f"{home}/.local/bin/hc", "w", opener=lambda p, flags: os.open(p, flags, 0o755)) as f:
            f.write("#!/bin/sh\nexit 1\n")  # so no desk either
        made_up_settings(home)
        env = {"HOME": home, "PATH": "/usr/bin:/bin"}
        run = lambda *args: subprocess.run([sys.executable, fd.TASK_SESSION, *args], capture_output=True, text=True, env=env, check=True).stdout
        fd.reports = lambda: run("reports", "--ids").split()
        self.assertEqual(self.turn(1000), {})
        for words in ("done", "done too"):
            run("report", words)
            self.assertIn("`task-session reports`", self.turn(1000)["hookSpecificOutput"]["additionalContext"])
            self.assertEqual(self.turn(1000), {})
        run("reports", "--taken", *fd.reports())
        self.assertEqual((run("reports"), self.turn(1000)), ("no report is waiting\n", {}))

    def test_an_answer_that_waits_for_the_desk_is_pointed_out_once_and_to_the_next_desk_too(self):
        """With the real `task-session`: the desk's own card and a plan, answered while it was idle; then a new desk takes over."""
        home = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        note = f"{home}/Documents/mynotes/areas/work/paint"
        os.makedirs(f"{home}/.local/bin")
        os.makedirs(note)
        for path, text, mode in ((f"{home}/.local/bin/hc", "#!/bin/sh\necho '{\"terminals\": []}'\n", 0o755), (f"{note}/paint inbox.md", "## FOR JORDY\n", 0o644), (f"{note}/07-x.md", "The plan\n" + PARTS, 0o644),
                                 (f"{note}/paint.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: paint\n---\n", 0o644)):
            with open(path, "w", opener=lambda p, flags: os.open(p, flags, mode)) as f:
                f.write(text)
        made_up_settings(home)
        env = {"HOME": home, "PATH": f"{home}/.local/bin:/usr/bin:/bin"}
        run = lambda *args, **more: subprocess.run([sys.executable, fd.TASK_SESSION, *args], capture_output=True, text=True, env={**env, **more}, check=True).stdout
        fd.answers = lambda: run("answers", "--ids", CLAUDE_CODE_SESSION_ID="s1").split()
        run("ask", "paint", "Try it?", "--todo", "--slug", "try", CLAUDE_CODE_SESSION_ID="s1")
        run("ask", "paint", "Plan 7", "--plan", "--summary", "One", "--file", "07-x", "--slug", "plan-7", CLAUDE_CODE_SESSION_ID="s2")
        self.assertEqual(self.turn(1000), {})
        for key, words in (("paint:try", "It works"), ("paint:plan-7", "Approved")):
            run("answer", key, words)
            self.assertIn("`task-session answers`", self.turn(1000)["hookSpecificOutput"]["additionalContext"])
            self.assertEqual(self.turn(1000), {})
            self.assertIn(f"→ {words}", run("answers"))
        new = lambda: fd.check({"session_id": "s3", "transcript_path": self.transcript})
        self.assertIn("`task-session answers`", new()["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(new(), {})
        run("took", "paint:try", "paint:plan-7")
        self.assertEqual((run("answers"), self.turn(1000)), ("No answer is waiting.\n", {}))

    def test_an_answer_another_session_has_is_told_once(self):
        with unittest.mock.patch.object(fd.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, 'm1\t"Red?" → dark red\n')) as ran:
            self.assertEqual(self.real_passed(), {"m1": '"Red?" → dark red'})
        self.assertEqual(ran.call_args.args[0][1:], [f"{ROOT}/bin/task-session", "answers", "--passed"])
        self.assertEqual(self.turn(1000), {})  # the desk's first look, with nothing pressed yet
        fd.passed = lambda: {"m1": '"Red?" → dark red'}
        self.assertIn('- "Red?" → dark red', self.turn(1000)["hookSpecificOutput"]["additionalContext"])
        self.assertEqual(self.turn(1000), {})

    def test_a_new_desk_is_not_told_what_was_pressed_before_it(self):
        fd.passed = lambda: {"m1": '"Red?" → dark red'}
        self.assertEqual(self.turn(1000), {})
        fd.passed = lambda: {"m1": '"Red?" → dark red', "m2": '"Blue?" → navy'}
        told = self.turn(1000)["hookSpecificOutput"]["additionalContext"]
        self.assertIn("navy", told)
        self.assertNotIn("dark red", told)

    def test_the_hook_asks_the_task_session_beside_it(self):
        with unittest.mock.patch.object(fd.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "a1\nb2\n")) as ran:
            self.assertEqual(self.real_reports(), ["a1", "b2"])
        self.assertEqual(ran.call_args.args[0][1:], [f"{ROOT}/bin/task-session", "reports", "--ids"])
        with unittest.mock.patch.object(fd.subprocess, "run", return_value=subprocess.CompletedProcess([], 0, "a1\n")) as ran:
            self.assertEqual(self.real_answers(), ["a1"])
        self.assertEqual(ran.call_args.args[0][1:], [f"{ROOT}/bin/task-session", "answers", "--ids"])

    def test_a_broken_check_says_nothing_and_exits_0(self):
        for given in ("not json", json.dumps({"session_id": "s", "transcript_path": "/nowhere"})):
            r = subprocess.run([sys.executable, HOOK], input=given, capture_output=True, text=True,
                               env={"PATH": "/usr/bin:/bin", "HOME": "/nowhere", "FRONT_DESK_STATE": "/dev/null/x"})
            self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "", ""))


if __name__ == "__main__":
    unittest.main()
