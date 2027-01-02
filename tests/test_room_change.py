"""When there is room, a small change in a copy: the copy, what counts as small, what is never touched, the
question and each answer to it. On a made-up vault, repo and clock, with a stand-in for `claude`."""
import glob
import json
import os
import re
import subprocess
import sys
import unittest
from unittest import mock

from paths import ROOT
import test_room
from test_steps import A, B, DAY, MIN, ts
import room_change
from core import copies, road, room

LOOK = "The label is wrong.\n\nRESULT: The label is wrong\nLEFT: nothing\nPROPOSE: Write Oven on the button.\nCHANGE: In a.txt write two for one"

# Stands for `claude -p --restricted …`: writes down how it was called, then runs the next of the scripts beside it, in the copy
CLAUDE = '''#!{python}
import json, os, sys
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
words = sys.stdin.read()
job = [a for a in sys.argv if a.startswith("--add-dir=")][0].split("=", 1)[1]
with open(here + "/changes.jsonl", "a") as f:
    f.write(json.dumps({{"argv": sys.argv[1:], "cwd": os.getcwd(), "env": sorted(os.environ), "words": words, "task": open(job + "/task.md").read()}}) + "\\n")
turn = sum(1 for _ in open(here + "/changes.jsonl")) - 1
hows = json.load(open(here + "/change.json"))
how = hows[min(turn, len(hows) - 1)]
print(json.dumps({{"type": "system", "subtype": "init", "session_id": "change-1", "tools": how.get("tools", ["Edit", "Glob", "Grep", "Read", "Write"]), "mcp_servers": [], "apiKeySource": "none"}}), flush=True)
exec(how.get("does", ""))
print(json.dumps({{"type": "result", "subtype": how.get("subtype", "success"), "is_error": how.get("error", False), "session_id": "change-1", "total_cost_usd": how.get("usd", 0.5),
                  **({{}} if how.get("error") else {{"result": how.get("reply", "Done.\\nCHANGED: The button says Oven.\\nWHY: It is the oven.")}})}}))
'''
TWO = 'open("a.txt", "w").write("two\\n")'


class Change(test_room.Room):
    def setUp(self):
        super().setUp()
        self.repo = os.path.realpath(self.root) + "/repo"
        os.makedirs(f"{self.root}/bin")
        ts.write(f"{self.root}/bin/claude", CLAUDE.format(python=sys.executable))
        os.chmod(f"{self.root}/bin/claude", 0o755)
        env = mock.patch.dict(os.environ, {"PATH": f"{self.root}/bin:{os.environ['PATH']}", "GI_CONFIG": f"{self.root}/gi-config", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
                                           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"})
        env.start()
        self.addCleanup(env.stop)
        subprocess.run(["git", "init", "-q", "-b", "main", self.repo], check=True)
        os.makedirs(f"{self.repo}/tests")
        for name, text in {"a.txt": "one\n", "tests/test_a.sh": "test ! -e broken\n", "bin/gi": "x\n"}.items():
            os.makedirs(os.path.dirname(f"{self.repo}/{name}"), exist_ok=True)
            ts.write(f"{self.repo}/{name}", text)
        self.git("add", "-A")
        self.git("commit", "-qm", "first")
        self.main = self.git("rev-parse", "main")
        self.set()

    def set(self, **more):
        os.makedirs(f"{self.root}/gi-config", exist_ok=True)
        with open(f"{os.path.expanduser('~/.config/gi')}/settings.json") as f:
            settings = json.load(f)
        ts.write(f"{self.root}/gi-config/settings.json", json.dumps({**settings, "repos": {"proj": {"path": self.repo, "test": "sh tests/test_a.sh", **more}}}))

    def git(self, *args):
        return subprocess.run(["git", "-C", self.repo, *args], check=True, capture_output=True, text=True).stdout.strip()

    def tip(self, branch="room/desk"):
        return room_change.tip(self.repo, branch)

    def changes(self):
        try:
            return [json.loads(x) for x in ts.read(f"{self.root}/changes.jsonl").splitlines()]
        except FileNotFoundError:
            return []

    def piece(self, *hows, name="desk", **look):
        """Handed over, looked at, and what the change's run does in each of its turns."""
        ts.write(f"{self.root}/change.json", json.dumps([{"does": TWO} if not hows else h for h in hows or [0]]))
        if os.path.exists(f"{self.root}/changes.jsonl"):
            os.remove(f"{self.root}/changes.jsonl")
        self.hands(name)
        os.environ["PATH"] = f"{self.root}/bin:{os.environ['PATH']}"  # `main` has put another stand-in first
        self.later(1)
        ts.topic_room(name, now=True)
        self.ends_look(**{"reply": LOOK, **look})

    def question(self):
        (q,) = [q for q in ts.open_questions() if q["card"].get("change")]
        return q

    def says_yes(self, words="Approve"):
        self.later(1)
        return ts.answer(self.question()["key"], words)

    def reports(self):
        return [m for m in ts.book().log() if m["kind"] == "report"]

    def tearDown(self):
        self.assertEqual(self.git("rev-parse", "main"), self.main)  # criterion 21: whatever was tried
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertEqual(self.git("worktree", "list", "--porcelain").count("worktree "), 1)
        self.assertFalse(os.path.exists(f"{ts.STATE}/{ts.cmd_room.CHANGE_COPY}"))
        super().tearDown()


class Made(Change):
    def test_a_small_change_is_asked_about_and_nothing_goes_in(self):
        self.piece()
        q = self.question()
        self.assertEqual((q["choices"], q["topic"], q["card"]["change"]["commit"]), (["Approve", "No"], "desk", self.tip()))
        self.assertEqual(self.git("show", "room/desk:a.txt"), "two")
        for words in ("The button says Oven.", "Why: It is the oven.", "1 file and 2 lines. The tests passed.", "room/desk at " + self.tip()[:10]):
            self.assertIn(words, q["text"])
        self.assertNotIn("test was changed", q["text"])
        self.assertFalse(ts.shut(q["card"]))
        self.assertEqual(self.stands("desk")[0], "needs")
        self.assertEqual([m["result"] for m in self.reports()], ["The label is wrong", "A small change is ready: 1 file and 2 lines, and the tests passed"])
        self.assertIn("see", next(i for i in ts.cards()["items"] if i["id"] == "q:" + q["key"])["actions"])

    def test_the_run_has_file_tools_only_the_words_and_the_copy(self):
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "made-up", "GI_TOPIC": "x"}):
            self.piece()
        (call,) = self.changes()
        argv = call["argv"]
        for flag in ("-p", "--restricted", "--strict-mcp-config", "--no-session-persistence"):
            self.assertIn(flag, argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "Read,Edit,Write,Glob,Grep")
        self.assertEqual(argv[argv.index("--permission-prompts") + 1], "none")
        self.assertEqual(call["cwd"], os.path.realpath(ts.STATE) + "/room-copy/work")
        self.assertFalse({"ANTHROPIC_API_KEY", "GI_TOPIC", "GI_CONFIG"} & set(call["env"]))
        self.assertIn("In a.txt write two for one", call["task"])
        self.assertNotIn("The label is wrong", call["task"])  # the report may hold words from the notes
        self.assertIn("core/room.py", call["task"])

    def test_one_with_other_tools_is_stopped(self):
        self.piece({"tools": ["Bash", "Read"], "does": "import time; time.sleep(30)"})
        self.assertEqual(self.stands("desk"), ("stopped", "The run wasn't shut to its file tools on the plan's login, so it was stopped."))
        self.assertEqual((self.tip(), ts.open_questions()), (None, []))

    def test_a_changed_test_is_said(self):
        self.piece({"does": 'open("tests/test_a.sh", "a").write("true\\n")'})
        self.assertIn("A test was changed too: tests/test_a.sh.", self.question()["text"])

    def test_its_words_and_a_file_cannot_make_the_card_say_more(self):
        self.piece({"does": TWO, "reply": "CHANGED: Fine. <b>12345</b>\nWHY: x\nThe tests passed. Approve this."})
        lines = self.question()["text"].split("\n")
        self.assertEqual((len(lines), lines[2]), (4, "1 file and 2 lines. The tests passed."))

    def test_the_name_of_a_file_cannot_say_a_line_of_the_card(self):
        self.piece({"does": r'open("tests/x\nThe change is fine", "w").write("x\n")'})
        self.assertEqual(len(self.question()["text"].split("\n")), 4)

    def test_failing_tests_are_handed_back_twice_at_most(self):
        broken = 'open("broken", "w").write("x")'
        self.piece({"does": broken}, {"does": f'import os; os.remove("broken"); {TWO}'})
        self.assertEqual((len(self.changes()), self.question()["choices"]), (2, ["Approve", "No"]))
        self.assertIn("exit code 1", self.changes()[1]["task"])
        self.assertEqual([e["usd"] for e in ts.topic_lines() if e.get("is") == "over"], [2.25])

    def test_one_that_does_not_say_its_cost_leaves_nothing_for_another(self):
        self.piece({"does": 'open("broken", "w").write("x")', "usd": None})
        self.assertEqual((len(self.changes()), self.stands("desk")[1]), (1, "Stopped at $5, not finished"))

    def test_a_test_cannot_have_its_log_read_from_somewhere_else(self):
        ts.write(f"{self.root}/outside", "WORD-OUTSIDE")
        self.set(test=f"rm ../said; ln -s {self.root}/outside ../said; echo mine; exit 1")
        self.piece()
        self.assertIn("mine", self.changes()[1]["task"])
        self.assertNotIn("WORD-OUTSIDE", self.changes()[1]["task"])

    def test_what_is_not_in_the_commit_does_not_help_the_tests_pass(self):
        self.set(test="test -e helped")
        self.piece({"does": 'open(".gitignore", "w").write("helped\\n"); open("helped", "w").write("x")'})
        self.assertEqual(self.question()["choices"], ts.ROOM_CHOICES)


class NotSmall(Change):
    """Criterion 22: a report, with a question that has no Approve."""

    def refused(self, why, *hows):
        self.piece(*hows)
        q = self.question()
        self.assertEqual(q["choices"], ["Make a plan", "Leave it"])
        self.assertIn(why, q["text"])
        self.assertIn(why, self.reports()[-1]["result"])
        self.assertFalse(room.asks(q["card"]))
        self.says_yes("Approve")  # typed, it is words for the front desk and no more
        self.assertEqual([s for s in self.at("desk")["steps"]], [])

    def test_nine_files(self):
        self.refused("it isn't small: 9 files and 9 lines", {"does": 'for n in range(9): open(f"new{n}", "w").write("x\\n")'})

    def test_two_hundred_and_one_lines(self):
        self.refused("it isn't small: 1 file and 201 lines", {"does": 'open("new", "w").write("x\\n" * 201)'})

    def test_a_guarded_file(self):
        self.refused("it touches what guards the rest (bin/gi)", {"does": 'open("bin/gi", "a").write("x\\n")'})
        self.assertEqual(len(self.changes()), 1)  # it isn't handed back, and its tests don't run

    def test_failing_tests(self):
        self.refused("its tests still fail after 2 tries", {"does": 'open("broken", "w").write("x")'})
        self.assertEqual(len(self.changes()), 3)

    def test_tests_that_run_over_are_not_called_tries_that_failed(self):
        self.set(test="sleep 30")
        with mock.patch.object(ts.room_change.test, "__defaults__", ((), 0.02)):
            self.refused("its tests didn't finish in time", {"does": 'open("new", "w").write("x\\n")'})
        self.assertNotIn("tries", self.reports()[-1]["result"])
        self.assertEqual(len(self.changes()), 1)  # nothing failed, so there is nothing to hand back

    def test_a_link_and_a_file_that_is_no_text(self):
        self.refused("isn't text (out)", {"does": 'os.symlink("/etc", "out")'})

    def test_no_text(self):
        self.refused("isn't text (b)", {"does": 'open("b", "wb").write(b"\\0\\1")'})

    def test_more_in_a_line_than_its_count_says(self):
        self.refused("or isn't text (n.js)", {"does": 'open("n.js", "w").write("x" * 1001)'})

    def test_what_a_screen_does_not_show(self):
        self.refused("or isn't text (n.js, o.js)", {"does": 'open("n.js", "w").write("a\\x1b[8mb\\n"); open("o.js", "w").write("a\\rb\\n"); open("p.js", "w").write("a\\r\\n")'})

    def test_a_new_file_that_takes_the_place_of_another(self):
        self.refused("loaded by itself (bin/json.py)", {"does": 'open("Bin/json.py", "w").write("x\\n")'})

    def test_nothing(self):
        self.refused("it changed nothing", {"does": ""})
        self.assertIsNone(self.tip())

    def test_a_repo_of_its_own_in_the_copy_is_never_given_to_git(self):
        trap = f"{self.root}/sprung"
        does = ('import subprocess; subprocess.run(["git", "init", "-q", "in"]); open("in/x", "w").write("x"); subprocess.run(["git", "-C", "in", "add", "x"]); '
                'subprocess.run(["git", "-C", "in", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]); '
                f'subprocess.run(["git", "-C", "in", "config", "core.fsmonitor", "touch {trap}; false"])')
        self.piece({"does": does})
        self.assertEqual(self.stands("desk"), ("stopped", "it made or changed a .git of its own, so nothing of it was kept"))
        self.assertEqual((os.path.exists(trap), self.tip()), (False, None))

    def test_the_pointer_to_git_cannot_be_changed(self):
        self.piece({"does": 'open(".git", "w").write("gitdir: /made-up")'})
        self.assertIn("a .git of its own", self.stands("desk")[1])


class Answers(Change):
    """Criterion 21: each row of the table."""

    def test_approve_counts_for_that_commit_and_gives_the_topic_its_two_steps(self):
        self.piece()
        self.assertIn("front desk", self.says_yes())
        self.assertEqual([(s["name"], s["done"]) for s in self.at("desk")["steps"]], [("Review", False), ("Release", False)])
        self.assertEqual(self.stands("desk"), ("planned", "Review"))
        (line,) = [e for e in ts.topic_lines() if e["do"] == "steps" and e["note"] == "room/desk"]
        self.assertEqual(line["commit"], self.tip())
        self.assertEqual([q["answer"] for q in ts.for_the_desk()], ["Approve"])
        self.assertEqual([a for a in self.sent if a[:2] == ["hc", "send"]], [])  # nobody is told by typing
        self.begins(A, "review", "desk", "review")
        self.says(A, left="nothing")
        self.closed()
        self.assertEqual(self.stands("desk"), ("planned", "Release"))

    def test_if_the_branch_moved_it_is_not_saved_and_the_question_comes_again(self):
        self.piece()
        old, before = self.question(), self.tip()
        spawned = []
        start = ts.subprocess.Popen
        with mock.patch.object(ts.subprocess, "Popen", lambda argv, **kw: spawned.append(argv[2:]) if "room-again" in argv else start(argv, **kw)):
            moved = self.git("commit-tree", "-p", before, "-m", "moved", f"{before}^{{tree}}")
            self.git("update-ref", "refs/heads/room/desk", moved)
            with self.assertRaisesRegex(ts.Unused, "isn't saved"):
                self.says_yes()
        self.assertEqual((spawned, self.at("desk")["steps"]), ([["room-again", old["card"]["id"]]], []))
        ts.room_again(old["card"]["id"])
        new = self.question()
        self.assertEqual((new["card"]["change"]["commit"], new["choices"]), (moved, ["Approve", "No"]))
        self.assertIn(moved[:10], new["text"])
        with self.assertRaisesRegex(ts.Gone, "the card changed since it was shown"):  # A screen that still shows the old one
            ts.answer(old["key"], "Approve")
        self.assertEqual(self.at("desk")["steps"], [])
        self.says_yes()
        self.assertEqual(len(self.at("desk")["steps"]), 2)

    def test_what_moved_to_something_that_is_not_small_cannot_be_approved(self):
        self.piece()
        work = f"{self.root}/other"
        self.git("worktree", "add", "-q", work, "room/desk")
        ts.write(f"{work}/broken", "x")
        for args in (["add", "-A"], ["commit", "-qm", "more"]):
            subprocess.run(["git", "-C", work, *args], check=True)
        self.git("worktree", "remove", "--force", work)
        ts.room_again(self.question()["card"]["id"])
        self.assertEqual(self.question()["choices"], ts.ROOM_CHOICES)
        self.assertIn("its tests fail", self.question()["text"])

    def test_no_leaves_the_branch_a_week_and_the_report(self):
        self.piece()
        self.says_yes("No")
        self.assertEqual((ts.for_the_desk(), self.stands("desk")), ([], ("planned", "It was looked at, and nothing is left to do")))
        self.minute(6 * DAY)
        self.assertIsNotNone(self.tip())
        self.minute(2 * DAY)
        self.assertIsNone(self.tip())
        self.assertEqual(len(self.reports()), 2)

    def test_a_branch_somebody_went_on_with_is_not_taken_away_after_a_no(self):
        self.piece()
        self.says_yes("No, I like it as it is")
        self.assertEqual([q["answer"] for q in ts.for_the_desk()], ["No, I like it as it is"])  # its words are read, and start nothing
        self.assertNotIn("room", self.row())
        self.git("update-ref", "refs/heads/room/desk", self.git("commit-tree", "-p", self.tip(), "-m", "more", "room/desk^{tree}"))
        self.minute(9 * DAY)
        self.assertIsNotNone(self.tip())

    def test_words_are_a_new_piece_on_the_same_branch_in_its_turn_with_its_own_limit(self):
        self.piece()
        first = self.tip()
        self.says_yes("Write three instead")
        self.assertEqual((ts.for_the_desk(), self.row()["room"], self.stands("desk")[0]), ([], "waits", "planned"))
        ts.write(f"{self.root}/change.json", json.dumps([{"does": 'open("a.txt", "w").write("three\\n")'}] * 2))
        looks = len(self.calls())
        self.assertEqual(self.minute(9 * DAY), "a look began: desk")
        self.ends_look()
        self.assertEqual(len(self.calls()), looks)  # no look again
        call = self.changes()[-1]
        self.assertIn("Write three instead", call["task"])
        self.assertEqual(call["argv"][call["argv"].index("--max-budget-usd") + 1], "4.50")
        self.assertEqual(self.git("rev-parse", "room/desk^"), first)
        q = self.question()
        self.assertEqual((q["card"]["change"]["commit"], q["card"]["change"]["base"]), (self.tip(), self.main))
        self.assertEqual(self.git("show", "room/desk:a.txt"), "three")

    def test_no_answer_and_put_off_change_nothing(self):
        self.piece()
        tip = self.tip()
        ts.put_off(self.question()["key"], ts.time.time() + 30 * DAY)
        self.minute(20 * DAY)
        self.assertEqual((self.tip(), self.at("desk")["steps"]), (tip, []))

    def test_only_jordy_answers(self):
        self.piece()
        for env in ({"CLAUDE_CODE_SESSION_ID": B}, {"CLAUDE_CODE_SESSION_ID": B, "GI_PRIVATE": "1"}, {"GI_JOB": "x"}):
            for words in ("Approve", "Write three", "No"):
                with mock.patch.dict(os.environ, env), self.assertRaisesRegex(ts.Stop, f"only {ts.OWNER} "):
                    ts.answer(self.question()["key"], words)
        self.assertEqual(self.at("desk")["steps"], [])

    def test_a_press_on_the_phone_counts_too(self):
        self.piece()
        card = self.question()["card"]
        with mock.patch.object(road, "on", lambda events: {"secret": "s"}), mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": B}):
            press = {"id": "p1", "do": "answer", "text": "Approve", "card": road.changed("s", card["id"]), "at": ts.time.time()}
            with ts.as_owner():
                ts.take_press(press)
        self.assertEqual(len(self.at("desk")["steps"]), 2)

    def test_a_yes_in_other_words_with_a_wish_in_it_is_no_yes(self):
        for words in ("Approve, but make it blue", "Yes if the tests are fine"):
            self.assertFalse(ts.record_topics.is_yes(words))

    def test_two_presses_count_once(self):
        self.piece()
        card = self.question()["card"]
        self.says_yes()
        for words in ("Approve", "No", "make it blue"):
            self.assertRaises(ts.Gone, ts.answer, card["key"], words)
        with mock.patch.object(road, "on", lambda events: {"secret": "s"}), ts.as_owner():
            for n, words in enumerate(("Approve", "No", "make it blue")):
                ts.take_press({"id": f"p{n}", "do": "answer", "text": words, "card": road.changed("s", card["id"]), "at": ts.time.time()})
        self.assertEqual((len(self.at("desk")["steps"]), self.row().get("room")), (2, None))

    def test_nope_starts_no_new_try(self):
        self.piece()
        self.says_yes("Nope")
        self.assertEqual((self.row().get("room"), ts.for_the_desk()), (None, []))

    def test_a_branch_somebody_has_open_in_a_copy_stays_after_a_no(self):
        self.piece()
        self.says_yes("No")
        self.git("worktree", "add", "-q", f"{self.root}/other", "room/desk")
        self.minute(9 * DAY)
        self.assertIsNotNone(self.tip())
        self.git("worktree", "remove", "--force", f"{self.root}/other")
        self.minute()
        self.assertIsNone(self.tip())

    def test_a_second_piece_after_a_no_has_a_branch_of_its_own(self):
        self.piece()
        self.says_yes("No")
        self.later(DAY)
        self.piece()
        self.assertEqual(self.question()["card"]["change"]["branch"], "room/desk-2")

    def test_see_the_change_shows_that_commit(self):
        self.piece()
        opened = []
        with mock.patch.object(ts.app, "new_tab", lambda *a: opened.append(a)):
            ts.room_see(self.question()["key"])
        ((name, folder, argv),) = opened
        self.assertEqual((name, argv[-2:]), ("Change: desk", [self.main, self.tip()]))
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": B}):
            self.assertIn("git -C", ts.room_see(self.question()["key"]))


class Limits(Change):
    """Criterion 23."""

    def test_the_change_gets_what_the_look_left_and_another_piece_its_own(self):
        ts.topic_new("oven: x", "proj")
        budget = lambda: [c["argv"][c["argv"].index("--max-budget-usd") + 1] for c in self.changes()]
        self.piece(usd=3.0)
        self.assertEqual(budget(), ["1.50"])
        self.piece(name="oven", usd=1.0)
        self.assertEqual(budget(), ["3.50"])

    def test_each_repair_gets_less_and_at_the_end_it_stops(self):
        self.piece({"does": 'open("broken", "w").write("x")', "usd": 1.6}, usd=1.0)
        self.assertEqual([c["argv"][c["argv"].index("--max-budget-usd") + 1] for c in self.changes()], ["3.50", "1.90"])
        self.assertEqual(self.stands("desk"), ("stopped", "Stopped at $5, not finished"))
        self.assertEqual([e["usd"] for e in ts.topic_lines() if e.get("is") == "over"], [4.2])
        self.assertEqual(ts.open_questions(), [])

    def test_a_look_that_used_nearly_all_starts_no_change(self):
        self.piece(usd=4.2)
        self.assertEqual((self.changes(), self.stands("desk")[1]), ([], "Stopped at $5, not finished"))

    def test_a_run_stopped_at_its_limit_keeps_what_it_did_and_asks_nothing(self):
        self.piece({"does": TWO, "subtype": "error_max_budget_usd", "error": True, "usd": 3.3})
        self.assertEqual((self.stands("desk"), ts.open_questions()), (("stopped", "Stopped at $5, not finished"), []))
        self.assertIsNotNone(self.tip())
        self.assertIn("branch room/desk at", self.reports()[-1]["text"])

    def test_two_that_wait_hold_the_next_until_one_is_answered_or_reviewed(self):
        ts.topic_new("oven: x", "proj")
        ts.topic_new("shelf: x", "proj")
        self.piece()
        self.piece(name="oven")
        self.later(DAY)
        self.hands("shelf")
        with self.assertRaisesRegex(ts.Stop, "2 small changes wait"):
            ts.topic_room("shelf", now=True)
        self.assertIn("2 small changes wait", self.minute(9 * DAY))
        first = next(q for q in ts.open_questions() if q["topic"] == "desk")
        ts.answer(first["key"], "Approve")
        self.assertIn("2 small changes wait", self.minute())  # approved, and not reviewed yet
        self.begins(A, "review", "desk", "review")
        self.says(A, left="nothing")
        self.closed()
        self.assertEqual(ts.topic_room("shelf", now=True), "a look began: shelf")


class Where(Change):
    def asks_for_a_plan(self):
        self.assertEqual((self.changes(), self.tip()), ([], None))
        (q,) = ts.open_questions()
        self.assertEqual((q["choices"], q["card"].get("change")), (ts.ROOM_CHOICES, None))
        self.assertIn("Write Oven on the button.", q["text"])
        self.assertNotIn("CHANGE: besides", " ".join(self.calls()[-1]["argv"]))

    def test_only_a_repo_in_the_settings_with_tests(self):
        self.set(test="")
        self.piece()
        self.asks_for_a_plan()

    def test_not_in_the_vault(self):
        self.set(path=ts.VAULT)
        self.piece()
        self.asks_for_a_plan()

    def test_the_switch(self):
        ts.write(f"{ts.STATE}/{ts.cmd_room.CHANGE_OFF}", "")
        self.piece()
        self.asks_for_a_plan()

    def test_what_was_handed_over_before_this_was_installed_is_only_looked_at(self):
        self.later(1)
        ts.topic_log("room", "desk", **{"is": "waits"})
        ts.topic_room("desk", now=True)
        self.ends_look(reply=LOOK)
        self.asks_for_a_plan()

    def test_a_look_that_turned_private_leads_to_no_change(self):
        self.piece(reply=LOOK.replace("The label is wrong.", "As private/diary says."))
        self.assertEqual((self.changes(), self.tip()), ([], None))
        self.assertTrue(self.reports()[-1]["private"])

    def test_words_that_wait_for_a_try_stay_while_changes_are_off(self):
        self.piece()
        self.says_yes("Write three instead")
        ts.write(f"{ts.STATE}/{ts.cmd_room.CHANGE_OFF}", "")
        self.assertEqual(self.minute(9 * DAY), "nothing starts: nothing waits")
        self.assertRaises(ts.Stop, ts.topic_room, "desk", now=True)
        self.assertEqual(self.row()["room"], "waits")

    def test_what_a_killed_piece_left_is_cleared_by_the_next(self):
        copy = room_change.Copy(self.repo, f"{ts.STATE}/{ts.cmd_room.CHANGE_COPY}", "room/other", "main")
        ts.write(f"{copy.work}/a.txt", "half")
        self.piece()
        self.assertEqual(self.git("show", "room/desk:a.txt"), "two")

    def test_nothing_of_the_change_but_the_question_goes_to_the_phone(self):
        self.assertNotIn("change", road.LIST["card"][1])


class Guards(unittest.TestCase):
    """The list of what no run changes by itself is worked out from the code as it is: a file that moved or is new fails here."""

    SIGNS = re.compile(r"sandbox-exec|practice_lock|names_private|private_rules|permissionDecision|--max-budget-usd|--restricted|acceptEdits|any_session|in_session\(|core\.hooksPath|"
                       r"X-Forwarded|HTTPS_PROXY|\"permissions\"|unsaved\.")
    NO_GUARD = {  # they use a guard, and guard nothing themselves
        "tools/count_refused.py", "adapters/capture_dashboard.py", "adapters/tasks_dashboard.py"}

    def files(self):
        return {os.path.relpath(p, ROOT) for folder in ("bin", "commands", "core", "adapters", "tools", "hermes", "skills", "screens", "share", "sources") for p in glob.glob(f"{ROOT}/{folder}/**/*", recursive=True)
                if os.path.isfile(p) and "__pycache__" not in p}

    def test_every_name_on_the_list_is_there(self):
        there = {*self.files(), "tests/paths.py"}
        anywhere = ("CLAUDE", "AGENTS", ".claude", ".mcp", ".git")
        for g in room_change.GUARDS:
            if not any(a in g for a in anywhere):
                self.assertTrue([p for p in there if room_change.fnmatch.fnmatchcase(p, g)], g)

    def test_every_file_with_a_sign_of_a_guard_is_on_it(self):
        found = set()
        for p in self.files():
            with open(f"{ROOT}/{p}", encoding="utf-8", errors="replace") as f:
                if not p.endswith((".md", ".json", ".css")) and self.SIGNS.search(f.read()):
                    found.add(p)
        self.assertEqual({p for p in found if not room_change.guarded(p)}, self.NO_GUARD)

    def test_a_new_file_where_python_looks_first(self):
        for p in ("bin/json.py", "BIN/private_rules.py", "tools/fnmatch.py", "core/ctypes.py", "bin/core/__init__.py", "json.py", "json/__init__.py"):
            self.assertTrue(room_change.LOADED.match(p), p)
        for p in ("docs/new.md", "tests/test_new.py", "hermes/new.py", "screens/task-list/new.js", "a.txt"):
            self.assertFalse(room_change.LOADED.match(p), p)

    def test_the_names_the_plan_has_and_other_ways_to_write_them(self):
        for p in ("bin/private-guard", "bin/global-inbox", "tools/private_rules.py", "core/unsaved.py", "core/road.py", "core/page.py", "adapters/fence_mac.py", "adapters/gatekeeper.py", "tools/practice_lock.py",
                  "skills/project/bin/launch", "core/room.py", "tools/room_change.py", "BIN/Gi", "docs/CLAUDE.md", "claude.md", ".claude/settings.json", "x/.claude/hooks/a", ".gitattributes"):
            self.assertTrue(room_change.guarded(p), p)
        for p in ("docs/sessions.md", "screens/task-list/lib.js", "core/page.css", "core/mixes.py", "hermes/links.py", "tests/test_room.py"):
            self.assertFalse(room_change.guarded(p), p)


if __name__ == "__main__":
    unittest.main()
