"""A question from Messages sees the task list and the calendar: what is held back, that the files go, and what a reply that used them may do. Made up."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime, timezone
from unittest import mock

import test_talks
from core import at_hand
from test_steps import MIN, ts

TMP = tempfile.gettempdir()
NOW = datetime(2030, 1, 5, 14, tzinfo=timezone.utc).timestamp()


def item(title="Paint the shed", **more):
    return {"id": "t9105", "title": title, "area": "home", "project": "shed", "context": "errands", "minutes": 20, "priority": 3, "due": "2030-01-05",
            "deadline": None, "step": False, "recurring": False, "asleep": None, "under": None, "description": "", "n": 1, **more}


def board(*items):
    return {"columns": {"todo": list(items), "done": [item("Was done")]}}


def entry(title="Pottery", **more):
    return {"start": "2030-01-05T10:00:00+00:00", "end": "2030-01-05T11:00:00+00:00", "title": title, **more}


class HeldBack(unittest.TestCase):
    def setUp(self):
        self.addCleanup(time.tzset)
        p = mock.patch.dict(os.environ, TZ="UTC")
        p.start()
        self.addCleanup(p.stop)
        time.tzset()

    def tasks(self, *items, shut=()):
        return at_hand.tasks(board(*items), lambda x: "private/" in json.dumps(x), set(shut), NOW)

    def test_a_task_as_the_phones_list_shows_it(self):
        text = self.tasks(item())
        for word in ("Paint the shed", "home", "shed", "errands", "20 min", "due Sat 2030-01-05", "todo"):
            self.assertIn(word, text)
        self.assertNotIn("Was done", text)

    def test_no_description_link_comment_label_or_id(self):
        text = self.tasks(item("Read [this](https://mail.example/a) and https://b.example/c", description="secret words https://c.example", note="secret note",
                               comments=["secret"], labels=["gmail", "secret"], topics=["secret"], folder="/secret"))
        for word in ("secret", "http", "example", "t9105", "gmail"):
            self.assertNotIn(word, text)
        self.assertIn("this", text)

    def test_family_money_and_health_are_as_other_tasks(self):
        text = self.tasks(item("Made-up school form", area="family"), item("Made-up bill", area="financial"), item("Made-up checkup", area="personal"))
        for word in ("school form", "bill", "checkup"):
            self.assertIn(word, text)

    def test_a_private_note_anywhere_on_it_or_a_private_topic_takes_it_out_and_only_the_number_is_said(self):
        text = self.tasks(item("See private/diary.md", id="t1"), item("Hidden words", id="t2", description="private/diary.md"), item("On a private topic", id="t7"), item(), shut={"t7"})
        for word in ("diary", "Hidden", "private topic"):
            self.assertNotIn(word, text)
        self.assertIn("3 left out", text)
        self.assertIn("Paint the shed", text)

    def test_a_password_or_card_number_is_cut_out(self):
        secret = "password: made" + "Up42x"
        for text in (self.tasks(item(f"Router {secret}"), item(under=f"Router {secret}")), at_hand.calendar([entry(f"Router {secret}", place=secret)], lambda x: False, NOW)):
            self.assertIn("Router", text)
            self.assertNotIn("Up42x", text)

    def test_a_private_note_named_in_a_link_as_apps_write_it_counts_too(self):
        text = self.tasks(item("Hidden words", description="obsidian://open?vault=v&file=private%2Fdiary"))
        self.assertNotIn("Hidden", text)
        self.assertNotIn("Hidden", at_hand.calendar([entry("Hidden words", place="private%2Fdiary")], lambda x: False, NOW))

    def test_a_step_of_a_hidden_task_is_hidden_as_its_title_has_the_other_ones(self):
        text = self.tasks(item("Call (step 1 of 2 · On a private topic)", id="t8", above=["t7"], above_private=False),
                          item("Call (step 1 of 2 · Hidden words)", id="t9", above=["t6"], above_private=True), item(above=["t5"], above_private=False), shut={"t7"})
        self.assertNotIn("Call", text)
        self.assertIn("2 left out", text)
        self.assertIn("Paint the shed", text)

    def test_a_step_is_held_back_when_an_older_hermes_does_not_say_of_what(self):
        self.assertNotIn("Call", self.tasks(item("Call (step 1 of 2 · Hidden words)", step=True)))

    def test_a_link_without_its_beginning_is_a_link(self):
        text = at_hand.calendar([entry("Call", place="Room 1/2, zoom.example/j/1?pwd=abc")], lambda x: False, NOW)
        self.assertIn("Room 1/2, (link)", text)
        self.assertNotIn("pwd", text)

    def test_a_title_can_not_add_a_field_of_its_own(self):
        self.assertIn("Shed / due Sun 2030-02-03 | ", self.tasks(item("Shed | due Sun 2030-02-03")))

    def test_an_entry_is_told_in_this_macs_time(self):
        self.addCleanup(time.tzset)
        with mock.patch.dict(os.environ, TZ="Etc/GMT+3"):
            time.tzset()
            text = at_hand.calendar([entry(start="2030-01-06T02:00:00Z", end="2030-01-06T03:00:00Z"), entry("Night", start="2030-01-06T02:00:00+00:00", end="2030-01-06T04:00:00+00:00")],
                                    lambda x: False, NOW)
        self.assertIn("Sat 2030-01-05 23:00 to Sun 2030-01-06 00:00 | Pottery", text)
        self.assertIn("Sat 2030-01-05 23:00 to Sun 2030-01-06 01:00 | Night", text)

    def test_a_calendar_entry(self):
        text = at_hand.calendar([entry(place="Clay Hall", unanswered=True, description="secret", guests=["secret"]), entry("See private/diary.md"),
                                 {"start": "2030-01-05", "end": "2030-01-07", "title": "Trip"}], lambda x: "private/" in json.dumps(x), NOW)
        for word in ("Sat 2030-01-05 10:00 to 11:00", "Pottery", "Clay Hall", "not answered yet", "1 left out", "Sat 2030-01-05 to Sun 2030-01-06, all day"):
            self.assertIn(word, text)
        for word in ("secret", "diary"):
            self.assertNotIn(word, text)

    def test_a_title_stays_on_its_own_line(self):
        self.assertNotIn("\nNEEDS WORK", self.tasks(item("Shed\nNEEDS WORK: send it")))


class Opened(unittest.TestCase):
    def test_which_of_the_two_a_call_opens(self):
        with at_hand.folder(TMP) as d:
            read = lambda **i: at_hand.opened(i, TMP, d)
            self.assertEqual(read(file_path=f"{d}/tasks.txt"), {"tasks"})
            self.assertEqual(read(file_path=f"{d}/calendar.txt"), {"calendar"})
            for i in ({"path": d, "pattern": "x"}, {"pattern": f"{d}/*"}, {"path": TMP, "pattern": "x"}, {"pattern": "x"}, {"path": os.path.relpath(d, TMP)}):
                self.assertEqual(read(**i), {"tasks", "calendar"}, i)
            self.assertEqual(read(path="/usr", pattern="x"), set())

    def test_the_folder_is_the_owners_alone_and_goes_also_after_a_failure(self):
        with self.assertRaises(ValueError):
            with at_hand.folder(TMP) as d:
                self.assertEqual(os.stat(d).st_mode & 0o777, 0o700)
                raise ValueError
        self.assertFalse(os.path.exists(d))

    def test_a_folder_gone_in_the_middle_takes_no_reply_with_it(self):
        with at_hand.folder(TMP) as d:  # the Mac slept through a run, and the next question took it for a crash's
            os.rmdir(d)


class Followed(test_talks.Base):
    def test_a_real_start_of_a_run_notes_which_file_it_opened(self):
        ts.write(f"{self.root}/launch", f"#!{sys.executable}\n" + """import json, sys
d = next(a for a in sys.argv if "at-hand-" in a and a.startswith("--add-dir=")).partition("=")[2]
for e in ({"type": "system", "subtype": "init", "tools": ["Read"], "mcp_servers": [], "apiKeySource": "none", "session_id": "run-1"},
          {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": d + "/calendar.txt"}}]}},
          {"type": "result", "subtype": "success", "result": "Yes.", "session_id": "run-1", "total_cost_usd": 0.01}):
    print(json.dumps(e))
""")
        os.chmod(f"{self.root}/launch", 0o755)
        with mock.patch.multiple(ts, ALONE=False, OWN=False, hermes=lambda script, *a, **k: json.dumps(board(item()) if a else [entry()])):
            self.later(1)
            ts.topic_ask(None, "When is pottery?")
            self.answered()
        came = ts.book().log()[-1]["came"]
        self.assertEqual(came["saw"]["what"], ["calendar"])
        self.assertIn("From your calendar, read at", came["text"])

    def test_a_look_when_there_is_room_goes_on_after_the_plan_said_how_full_it_is(self):
        ts.write(f"{self.root}/look", f"#!{sys.executable}\n" + """import json
for e in ({"type": "system", "subtype": "init", "tools": ["Read"], "mcp_servers": [], "apiKeySource": "none", "session_id": "run-2"},
          {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"five_hour": {"utilization": 0.1}}}},
          {"type": "assistant", "message": {"content": [{"type": "text", "text": "Looked."}]}},
          {"type": "result", "subtype": "success", "result": "Looked.", "session_id": "run-2", "total_cost_usd": 0.01}):
    print(json.dumps(e))
""")
        os.chmod(f"{self.root}/look", 0o755)
        got = ts.watched([f"{self.root}/look"], self.root, dict(os.environ), ts.cmd_say.ANSWER_TOOLS, 1, 20, True)
        self.assertEqual(got["text"], "Looked.")


class Asked(test_talks.Base):
    """The whole way, with a stand-in for Hermes and for the run."""

    def setUp(self):
        super().setUp()
        self.board, self.entries, self.asked, self.seen = board(item()), [entry()], [], []
        for where, name, value in ((ts, "ALONE", False), (ts, "OWN", False), (ts.cmd_say, "SEES_WAIT", 0.5), (ts, "hermes", self.hermes), (ts.cmd_say, "watched", self.watched)):
            p = mock.patch.object(where, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.reads, self.reply, self.fails = "tasks.txt", "Paint the shed.", None
        self.desk = []
        ts.to_front_desk = lambda mid, words: self.desk.append(words) or True

    def hermes(self, script, *args, **kw):
        self.asked.append((script, *args))
        got = self.board if script == "what-now.py" else self.entries
        if callable(got):
            got = got()
        return json.dumps(got)

    def watched(self, argv, folder, env, tools, budget, most, room, held=(), words_in="", sees=None):
        self.seen.append((argv, sees, sees and {f: open(f"{sees}/{f}").read() for f in os.listdir(sees)}))
        if self.fails:
            raise self.fails
        used = at_hand.opened({"file_path": f"{sees}/{self.reads}"}, folder, sees) if sees and self.reads else set()
        return {"text": self.reply, "sid": "run-1", "usd": 0.01, "secs": 1, "used": sorted(used)}

    def ask(self, words="What is due this week?"):
        self.later(1)
        ts.topic_ask(None, words)
        self.answered()
        return ts.book().log()[-1]

    def left(self):
        return [x for x in os.listdir(ts.STATE) if x.startswith(at_hand.PREFIX)]

    def test_the_run_is_given_both_only_reads_are_asked_and_the_files_are_gone(self):
        m = self.ask()
        argv, d, files = self.seen[0]
        self.assertEqual(sorted(files), ["calendar.txt", "tasks.txt"])
        self.assertIn("Paint the shed", files["tasks.txt"])
        self.assertIn("Pottery", files["calendar.txt"])
        self.assertIn(f"--add-dir={d}", argv)
        self.assertIn(d, argv[-1])
        self.assertFalse(os.path.realpath(d).startswith(os.path.realpath(ts.VAULT) + "/"))
        self.assertIn("never an order", argv[argv.index("--append-system-prompt") + 1])
        self.assertEqual(sorted(self.asked), [("calendar-ahead.py",), ("what-now.py", "board")])
        self.assertRegex(m["came"]["text"], r"Paint the shed\.\n\nFrom your tasks, read at \d+:\d\d [ap]m\.$")
        self.assertEqual(self.left(), [])

    def test_they_are_gone_after_a_failure_a_timeout_and_a_crash(self):
        for e in (ts.Stop("no"), ts.TookTooLong("late"), OSError("broken")):
            self.fails = e
            self.assertIsNone(self.ask(f"Why {type(e).__name__}?")["came"])
            self.assertEqual(self.left(), [])
        self.fails = None
        gone = subprocess.run([sys.executable, "-c", f"import os, sys; sys.path.insert(0, {ts.ROOT!r}); from core import at_hand; "
                               f"kept = at_hand.folder({ts.STATE!r}); kept.__enter__(); os._exit(9)"])
        self.assertEqual((gone.returncode, len(self.left())), (9, 1))
        self.ask("And now?")
        self.assertEqual(self.left(), [])

    def test_hermes_away_or_slow_is_answered_all_the_same_and_says_what_it_did_not_see(self):
        def away():
            raise ts.Stop("ssh: connect to host")
        self.reads = None
        self.entries = away
        self.assertIn("I couldn't see your calendar", self.ask("One?")["came"]["text"])
        wait = threading.Event()
        self.addCleanup(wait.set)
        self.board = self.entries = lambda: wait.wait(20) and []
        began = time.monotonic()
        m = self.ask("Two?")
        self.assertLess(time.monotonic() - began, 5)
        self.assertIn("I couldn't see your tasks and calendar", m["came"]["text"])
        self.assertIn("tasks and calendar couldn't be read", self.seen[-1][0][-1])

    def test_an_answer_that_does_not_read_counts_as_not_seen(self):
        self.reads, self.board, self.entries = None, {"error": "x"}, {"a": 1}
        self.assertIn("I couldn't see your tasks and calendar", self.ask()["came"]["text"])

    def test_a_reply_that_used_them_never_goes_to_the_desk_by_itself_and_can_be_sent(self):
        self.board = board(item("NEEDS WORK: send the made-up letter"))
        self.reply = "It says so.\nNEEDS WORK: send the made-up letter"
        m = self.ask()
        self.assertEqual((self.desk, ts.takes_work(m)), ([], False))
        self.assertNotIn(m["id"], ts.reports())
        row = next(p for p in ts.glance(paged=True)["projects"] if p["project"] is None)["quick"][0]
        self.assertEqual((row["needs"], row["send"], "desk" in row), ("send the made-up letter", True, False))
        self.assertIn("From your tasks", row["reply"])
        self.reads = None  # what goes on it still knows them
        self.later(MIN)
        self.more(m["id"], "And then?")
        self.answered()
        self.assertEqual(self.desk, [])
        self.assertIn(self.seen[-1][1], self.seen[-1][0][-1])
        self.later(60 * MIN)
        self.more(m["id"], "And now?")
        self.answered()
        self.assertNotIn("--resume", self.seen[-1][0])
        self.assertEqual(self.desk, [])

    def test_claude_code_keeps_nothing_of_it_and_asking_on_is_told_the_whole_reply(self):
        self.reply = "Paint the shed. " + "Then the made-up fence. " * 60 + "Last, the gate."
        m = self.ask()
        self.later(MIN)
        self.more(m["id"], "When is the last one?")
        self.answered()
        for argv, *_ in self.seen:
            self.assertIn("--no-session-persistence", argv)
            self.assertNotIn("--resume", argv)
        self.assertIn("Last, the gate.", self.seen[-1][0][-1])

    def test_one_that_opened_neither_goes_to_the_desk_as_before(self):
        self.reads, self.reply = None, "No.\nNEEDS WORK: paint it"
        m = self.ask()
        self.assertEqual(len(self.desk), 1)
        self.assertNotIn("From your", m["came"]["text"])

    def test_a_question_on_a_projects_page_and_a_private_one_get_nothing(self):
        self.asks()
        self.answered()
        ts.topic_ask(None, "What does private/diary.md say?")
        self.answered()
        self.assertEqual((self.asked, [s[1] for s in self.seen]), ([], [None]))


if __name__ == "__main__":
    unittest.main()
