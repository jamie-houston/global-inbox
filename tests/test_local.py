"""Your own tasks in a file on this computer: `sources/local`, and what `items` changes there. All data is made up."""
import contextlib
import datetime
import glob
import json
import os
import re
import shlex
import signal
import stat
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest import mock

from paths import ROOT
import practice_lock
from core import sources
from test_items import Home, item

practice_lock.require()

PROGRAM = f"{ROOT}/sources/local"


class Local(Home):
    def setUp(self):
        super().setUp()
        self.folder = f"{self.home}/.local/state/gi/local"
        self.file = f"{self.folder}/tasks.json"
        self.env["TASK_SESSION_STATE"] = f"{self.home}/sessions"
        os.mkdir(f"{self.home}/sessions")
        self.session()
        self.on()

    def session(self, **more):
        """What is written down of the session that asks: guarded from its start, unless `more` says otherwise."""
        with open(f"{self.home}/sessions/sessions.json", "w") as f:
            json.dump({"s1": {"guard": True, "started": "2026-01-01T00:00:00+0000", **more}}, f)

    def settings(self, **more):
        super().settings(private=True, **more)

    def items(self, *args, who="agent", **k):
        with mock.patch.dict(self.env, {"CLAUDE_CODE_SESSION_ID": "s1"} if who == "session" else {}):
            return super().items(*args, who=who, **k)

    def on(self, **more):
        self.set["local"] = {"run": "sources/local", "level": "personal", "sessions": ["add", "done"], **more}
        self.settings()

    def ask(self, *args, code=0, env=None, given=None):
        """The program itself, as the core starts it."""
        r = subprocess.run([PROGRAM, *args], input=json.dumps(given) if given is not None else "", capture_output=True, text=True, env={**self.env, "SOURCE": "local", **(env or {})}, timeout=60)
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr if code else json.loads(r.stdout)

    def do(self, what, ref=None, value=None, **more):
        return self.ask("change", ref or "local:new", what, given={"value": value, "version": None, "press": None, **more})

    def add(self, title="Order the seeds", **more):
        got = self.do("add", value={"title": title, **more})
        self.assertEqual(got["outcome"], "done", got)
        return got["item"]["ref"]

    def one(self, ref):
        return self.ask("read", ref)[0]

    def person(self, *args, **k):
        return self.items(*args, who="person", **k)

    def bytes(self, path=None):
        with open(path or self.file, "rb") as f:
            return f.read()

    def copies(self):
        return sorted(glob.glob(f"{self.folder}/tasks.*.json"))

    def copy_from(self, days):
        """Today's copy, as if it were made that many days ago."""
        path = f"{self.folder}/tasks.{datetime.date.today() - datetime.timedelta(days)}.json"
        os.rename(self.copies()[-1], path)
        return path


class Calls(Local):
    def test_all_five_calls(self):
        self.assertEqual(self.ask("list"), {"complete": True, "items": []})
        self.assertFalse(os.path.exists(self.folder))  # looking makes nothing
        ref = self.add(text="From the list\nin the shed", due="2030-03-01", url="https://example.com/seeds", about=["garden:9"], minutes=15)
        self.assertRegex(ref, r"^local:[a-z0-9]{8}$")
        listed = self.ask("list")["items"]
        self.assertEqual([i["ref"] for i in listed], [ref])
        self.assertNotIn("text", listed[0])
        self.assertEqual(self.one(ref)["text"], "From the list\nin the shed")
        self.assertEqual([self.ask("ref-of", u) for u in ("https://example.com/seeds", "https://example.com/other")], [ref, None])
        self.assertEqual(self.do("done", ref)["item"]["state"], "done")
        self.assertEqual(self.ask("list")["items"], [])
        self.assertEqual(self.one(ref)["state"], "done")
        self.assertEqual(self.one("local:zzzzzzzz")["state"], "gone")
        self.assertIn("All as it should be", self.person("try", "local"))
        self.ask("change", ref, "merge", code=2, given={})

    def test_a_change_gives_what_undoes_it(self):
        ref = self.add(due="2030-03-01")
        before = self.one(ref)
        for what, value in (("done", None), ("change", {"title": "Order bulbs", "due": None, "area": "home"})):
            undo = self.do(what, ref, value)["undo"]
            self.assertNotEqual(self.one(ref)["version"], before["version"])
            self.assertEqual(self.do(undo["what"], ref, undo["value"], version=undo["version"])["outcome"], "done")
            now = self.one(ref)
            self.assertEqual({k: v for k, v in now.items() if k not in ("changed", "version")}, {k: v for k, v in before.items() if k not in ("changed", "version")})
        self.assertNotIn("Order bulbs", self.bytes().decode())  # no log of old words

    def test_one_that_changed_meanwhile_is_left_alone(self):
        ref = self.add()
        seen = self.one(ref)["version"]
        self.do("change", ref, {"title": "Order bulbs"})
        before = self.bytes()
        for what, value in (("done", None), ("change", {"title": "x"}), ("forget", None)):
            got = self.do(what, ref, value, version=seen)
            self.assertEqual((got["outcome"], got["item"]["title"]), ("changed meanwhile", "Order bulbs"))
        self.assertEqual(self.bytes(), before)

    def test_one_press_sent_twice_is_done_once(self):
        a, b = (self.do("add", value={"title": "Once"}, press="p1") for _ in range(2))
        self.assertEqual((a["item"]["ref"], b["outcome"]), (b["item"]["ref"], "done"))
        self.assertEqual(len(self.ask("list")["items"]), 1)
        self.do("forget", a["item"]["ref"], press="p2")
        for press in ("p1", "p2"):  # nor does it come back
            self.assertEqual(self.do("add", value={"title": "Once"}, press=press)["outcome"], "done")
        self.assertEqual(self.ask("list")["items"], [])

    def test_what_cannot_be_saved_is_refused_and_nothing_is_written(self):
        ref = self.add()
        before = self.bytes()
        for value in ({"title": "password: Hunter2hunter"}, {"text": "a\nthe pin is 48213"}, {"why": "card 4539 5787 6362 1486"}, {"about": ["garden:password=Hunter2hunter"]}, {"title": "password is     Hunter2hunter"},
                      {"text": "password\a\a\a\a: Hunter2hunter"}, {"text": "pass\u200eword\u200e: Hunter2hunter"}, {"title": "password is\n\n\n\n\nHunter2hunter"}, {"minutes": 4539578763621486}, {"priority": 4539578763621486.0},
                      {"title": ""}, {"title": None}, {"title": 7}, {"title": "x" * 501},
                      {"text": "x" * 100_000}, {"due": "tomorrow"}, {"state": "gone"}, {"state": "Zebra"}, {"until": "2030-01-01"}, {"url": "javascript:x"}, {"repeats": {"rule": "x", "day": "2030-01-01"}}, {"order": 1}, {}, [], None, "x"):
            with self.subTest(value=str(value)[:60]):
                got = self.do("change", ref, value)
                self.assertEqual(got["outcome"], "not possible")
                self.assertNotRegex(json.dumps(got), "Hunter2|48213|6362|Zebra")
        self.assertEqual(self.bytes(), before)
        self.assertEqual(self.do("add", value={"text": "no title"})["outcome"], "not possible")
        self.assertEqual(self.do("done", "local:zzzzzzzz")["outcome"], "not possible")

    def test_odd_words_are_kept_or_cleaned_and_the_list_still_reads(self):
        ref = self.add("a\x1b[2J\nb\u202e é 🌱 \ud800 =x", text="1\n\n2\x07")
        self.assertEqual((self.one(ref)["title"], self.one(ref)["text"]), ("a [2J b é 🌱 =x", "1\n\n2 "))
        self.assertEqual(len(self.reading("local").items), 1)
        self.assertIn("é 🌱".encode(), self.bytes())  # plain text, for whoever opens it


class Keeping(Local):
    def test_twenty_writers_at_once_lose_nothing(self):
        with ThreadPoolExecutor(20) as pool:
            refs = list(pool.map(lambda n: self.add(f"Task {n}"), range(20)))
        self.assertEqual(len(set(refs)), 20)
        self.assertEqual({i["title"] for i in self.ask("list")["items"]}, {f"Task {n}" for n in range(20)})
        with ThreadPoolExecutor(20) as pool:
            self.assertEqual({g["outcome"] for g in pool.map(lambda r: self.do("done", r), refs)}, {"done"})
        self.assertEqual(self.ask("list")["items"], [])

    def test_a_write_that_is_killed_leaves_a_whole_file(self):
        """Killed at each step on the way to the disk: the old file is there or the new one, and what was left lying goes with the next write."""
        ref = self.add("Old words")
        kill = "import os, runpy, signal, sys\nn, real = int(sys.argv.pop(1)), {k: getattr(os, k) for k in ('fsync', 'replace')}\ndef at(k):\n def f(*a):\n  global n\n  n -= 1\n  if n == 0: os.kill(os.getpid(), signal.SIGKILL)\n" \
               "  return real[k](*a)\n return f\nfor k in real: setattr(os, k, at(k))\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')"
        found = []
        for step in range(1, 5):  # the file: to the disk, in its place; then the same for today's copy
            title = f"New words {step}"
            r = subprocess.run([sys.executable, "-c", kill, str(step), PROGRAM, "change", ref, "change"], input=json.dumps({"value": {"title": title}}), capture_output=True, text=True, env={**self.env, "SOURCE": "local"}, timeout=60)
            self.assertEqual(r.returncode, -signal.SIGKILL, r.stderr)
            self.assertTrue(glob.glob(f"{self.folder}/*.new"))
            found.append(self.one(ref)["title"] == title)
            for path in [self.file, *self.copies()]:
                self.assertTrue(json.loads(self.bytes(path))["tasks"])
        self.assertEqual(found, [False, False, True, True])
        self.do("done", ref)
        self.assertEqual(glob.glob(f"{self.folder}/*.new"), [])

    def test_nobody_else_can_read_it(self):
        old = os.umask(0)
        self.addCleanup(os.umask, old)
        self.add()
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)
        os.chmod(self.folder, 0o755)
        self.add()
        self.assertEqual(stat.S_IMODE(os.stat(self.folder).st_mode), 0o700)
        for name in os.listdir(self.folder):
            self.assertEqual(stat.S_IMODE(os.stat(f"{self.folder}/{name}").st_mode), 0o600, name)

    def test_a_copy_a_day_for_seven_days(self):
        self.add("One")
        for days in (8, 7, 6, 1):
            self.copy_from(days)
            self.add(f"After {days}")
        ages = [(datetime.date.today() - datetime.date.fromisoformat(re.search(r"\d{4}-\d\d-\d\d", p)[0])).days for p in self.copies()]
        self.assertEqual(ages, [6, 1, 0])  # the newest older one is young enough, so none is kept beyond the seven days
        self.assertEqual(self.bytes(self.copies()[-1]), self.bytes())
        before = [os.stat(p).st_mtime_ns for p in self.copies()]
        self.ask("list")
        self.assertEqual([os.stat(p).st_mtime_ns for p in self.copies()], before)

    def test_the_newest_older_copy_stays_whatever_its_age(self):
        """Else the first change after a quiet week leaves only how it is now."""
        self.add("One")
        oldest = self.copy_from(40)
        self.add("Two")
        self.assertIn(oldest, self.copies())
        old = self.copy_from(20)
        self.add("Three")
        self.assertEqual(self.copies()[:-1], [old])  # one, not all of them
        self.assertNotIn("Three", self.bytes(old).decode())
        self.add("Four")  # nor does a second change on the same day take it away
        self.assertEqual(self.copies()[:-1], [old])
        with open(self.copy_from(9), "w") as f:
            f.write("{")
        self.add("Five")
        self.assertEqual(self.copies()[:-1], [old])  # one that doesn't read is no copy to go back to
        self.copy_from(1)
        self.add("Six")
        self.assertEqual(len(self.copies()), 2)  # yesterday's is the newest older one now
        self.assertNotIn(old, self.copies())

    def test_a_forgotten_task_is_out_of_the_older_copy_too(self):
        self.add("Stays")
        ref = self.add("Zebra")
        old = self.copy_from(30)
        self.add("New")
        self.assertIn("Zebra", self.bytes(old).decode())
        self.assertNotIn("weren't looked in", self.person("forget", ref))
        self.assertNotIn("Zebra", self.files())
        self.assertIn("Stays", self.bytes(old).decode())

    def test_what_was_finished_since(self):
        first, second = self.add("First"), self.add("Second")
        self.do("done", first)
        self.assertEqual([i["ref"] for i in self.ask("finished", "2020-01-01T00:00:00Z")], [first])
        self.assertEqual(self.ask("finished", "2100-01-01T00:00:00Z"), [])
        self.assertNotIn(second, json.dumps(self.ask("finished", "2020-01-01T00:00:00Z")))
        self.ask("finished", "yesterday", code=2)

    def test_a_copy_from_a_day_to_come_is_not_the_newest_for_good(self):
        """The clock was ahead once."""
        self.add("Old")
        ahead = self.copy_from(-400)
        self.add("New")
        self.assertFalse(os.path.exists(ahead))
        os.remove(self.file)
        self.assertIn(self.copies()[-1], self.ask("list", code=5))
        self.assertIn("New", self.bytes(self.copies()[-1]).decode())

    def test_putting_an_older_copy_back_says_that_a_newer_one_goes(self):
        self.add("Old")
        older = self.copy_from(1)
        self.add("New")
        newer = self.copies()[-1]
        os.remove(self.file)
        self.assertRegex(self.person("restore", older), f"Today's copy is newer, and the next change writes over it.*{re.escape(newer)}")
        os.remove(self.file)
        self.assertNotIn("newer", self.person("restore", newer))

    def test_a_file_that_does_not_read_or_is_gone_stops_all_and_names_the_newest_good_copy(self):
        ref = self.add()
        older = self.copy_from(2)
        self.add("Second")
        with open(self.copies()[-1], "w") as f:
            f.write("{")
        whole = json.loads(self.bytes())
        odd = [{**whole, "tasks": {ref[6:]: t}} for t in ({"title": "x"}, {"title": "x", "state": "Zebra", "changed": "2030-01-01T00:00:00Z"}, {**whole["tasks"][ref[6:]], "later": 1}, 3)]
        for text in ("", "{", "[]", "{}", *map(json.dumps, odd), None):
            with self.subTest(text=str(text)[:60]):
                os.remove(self.file) if text is None else None
                if text is not None:
                    with open(self.file, "w") as f:
                        f.write(text)
                files = {n: self.bytes(f"{self.folder}/{n}") for n in os.listdir(self.folder)}
                for args in (("list",), ("read", ref), ("ref-of", "https://example.com"), ("change", ref, "done"), ("change", ref, "forget"), ("change", "local:new", "add")):
                    self.assertIn(older, self.ask(*args, code=5, given={"value": {"title": "x"}}))
                self.assertEqual({n: self.bytes(f"{self.folder}/{n}") for n in os.listdir(self.folder)}, files)
        self.assertIn("what it keeps doesn't read", self.person("list", code=1))
        self.assertIn("Nothing was changed", self.person("add", "x", code=1))

    def test_a_restored_copy_equals_the_original(self):
        self.add(text="a\n b", about=["garden:9"])
        self.do("done", self.add("Second"))
        original, copy = self.bytes(), self.copies()[-1]
        self.assertIn("there are tasks in it", self.person("restore", copy, code=1))
        with open(self.file, "w") as f:
            f.write("{")
        self.assertIn("move", self.person("restore", copy, code=1))
        self.assertEqual(self.bytes(), b"{")
        os.remove(self.file)
        with open(f"{self.home}/no-copy.json", "w") as f:
            f.write("{}")
        self.assertIn("isn't a good copy", self.person("restore", f"{self.home}/no-copy.json", code=1))
        self.assertFalse(os.path.exists(self.file))
        self.assertIn("2 tasks are back", self.person("restore", copy))
        self.assertEqual(self.bytes(), original)
        self.assertEqual(stat.S_IMODE(os.stat(self.file).st_mode), 0o600)

    def test_a_forgotten_task_is_in_no_file(self):
        self.on(keep=True)
        ref = self.add("Zebra", text="Zebra stripes")
        self.copy_from(3)
        self.add("Stays")
        self.person("list")
        source = sources.configured()[0][0]
        sources.hung(source, [ref])
        with open(f"{self.folder}/tasks.json.0000.new", "w") as f:
            f.write("Zebra")
        self.assertEqual(self.files().count("Zebra stripes"), 3)
        self.assertGreater(self.files().count('"title": "Zebra"'), 4)  # in our own two copies as well
        said = self.person("forget", ref)
        self.assertIn("Snapshots of the disk", said)
        self.assertNotIn("weren't looked in", said)
        self.assertNotIn("Zebra", self.files())
        self.assertIn("Stays", self.person("list"))
        self.assertEqual(len(self.copies()), 2)

    def test_one_that_is_only_in_a_copy_can_be_forgotten(self):
        self.add("Stays")
        older = self.copy_from(2)
        ref = self.add("Zebra")
        os.remove(self.file)
        self.person("restore", older)
        self.assertEqual(self.one(ref)["state"], "gone")
        self.assertIn("Zebra", self.files())
        self.assertIn("isn't there", self.person("done", ref, code=1))
        self.assertIn("Forgotten", self.person("forget", ref))
        self.assertNotIn("Zebra", self.files())
        self.assertIn("isn't there", self.person("forget", ref, code=1))
        self.assertIn("Stays", self.person("list"))

    def test_forgetting_says_which_files_it_could_not_look_in(self):
        ref = self.add("Zebra")
        with open(self.copy_from(3), "w") as f:
            f.write("{ Zebra")
        with open(f"{self.folder}/mine.txt", "w") as f:
            f.write("Zebra")
        said = self.person("forget", ref)
        self.assertRegex(said, r"mine\.txt, tasks\.\d{4}-\d\d-\d\d\.json")

    def test_a_full_disk_changes_nothing_and_says_so(self):
        ref = self.add()
        before = self.bytes()
        code = "import os, runpy, sys\ndef no(*a): raise OSError(28, 'full')\nos.fsync = no\nsys.argv = sys.argv[1:]\nrunpy.run_path(sys.argv[0], run_name='__main__')"
        r = subprocess.run([sys.executable, "-c", code, PROGRAM, "change", ref, "done"], input="{}", capture_output=True, text=True, env={**self.env, "SOURCE": "local"}, timeout=60)
        self.assertEqual(json.loads(r.stdout)["outcome"], "not possible", r.stderr)
        self.assertEqual(self.bytes(), before)
        self.assertEqual(glob.glob(f"{self.folder}/*.new"), [])


class Who(Local):
    def test_the_person_can_do_all_of_it(self):
        said = self.person("add", "Order the seeds", "due=2030-03-01", "minutes=15", "about=garden:9,garden:10")
        ref = re.search(r"local:\w{8}", said)[0]
        self.assertIn(f"to undo it: items forget {ref}", said)
        self.assertEqual({k: self.one(ref)[k] for k in ("title", "due", "minutes", "about")}, {"title": "Order the seeds", "due": "2030-03-01", "minutes": 15, "about": ["garden:9", "garden:10"]})
        said = self.person("change", ref, "title=It's bulbs", "due=")
        self.assertNotIn("due", self.one(ref))
        self.assertIn(f"items change {ref} 'title=Order the seeds' due=2030-03-01", said)
        self.assertIn("Finished", self.person("done", ref))
        self.assertIn("done already", self.person("done", ref, code=1))
        self.assertIn("Forgotten", self.person("forget", ref))
        self.assertIn("isn't there", self.person("done", ref, code=1))
        for wrong in (["add", "x", "due"], ["add", "x", "minutes=many"], ["add", "x", "zebra=1"], ["change", "other:1", "title=x"]):
            self.assertIn("Nothing was changed", self.items(*wrong, who="person", code=1, both=True))

    def test_the_undo_it_prints_leaves_newer_words_alone(self):
        ref = self.add()
        undo = [shlex.split(re.search(r"to undo it: items (.*)", self.person("change", ref, f"title={t}"))[1]) for t in ("Second", "Third")]
        self.assertIn("another one by now", self.person(*undo[0], code=1))
        self.assertEqual(self.one(ref)["title"], "Third")
        self.assertIn("Changed", self.person(*undo[1]))
        self.assertEqual(self.one(ref)["title"], "Second")

    def test_a_session_finishes_nothing_that_is_stricter_than_its_source(self):
        gives = {"kinds": ["task"], "can": {"done": None}}
        self.source("garden", read={"garden:1": item(1), "garden:2": item(2, level="private")}, about={"gives": gives}, sessions=["done"])
        for n, code, said in ((2, 1, "isn't shown to you"), (3, 1, "isn't shown to you")):
            self.assertIn(said, self.items("done", f"garden:{n}", who="session", code=code, both=True))
        self.assertEqual(self.asked("change"), [])
        self.items("done", "garden:1", who="session", code=1)  # it is asked, and this source has no answer to it
        self.assertEqual(self.asked("change"), [["change", "garden:1", "done"]])

    def test_a_session_closes_no_issue_whatever_the_setting_says(self):
        gives = {"kinds": ["task", "issue"], "can": {"done": None}}
        self.source("garden", read={"garden:1": item(1, kind="issue")}, about={"gives": gives}, sessions=["add", "done"])
        self.assertIn("The user does this", self.items("done", "garden:1", who="session", code=1, both=True))
        self.assertEqual(self.asked("change"), [])

    def test_a_session_adds_and_finishes_where_the_setting_says_so_and_nothing_else(self):
        ref = self.add("Mine")
        said = self.items("add", "Call on Friday", who="session")
        self.assertIn("Call on Friday", said)
        new = re.search(r"local:\w{8}", said)[0]
        self.assertIn("Finished", self.items("done", new, who="session"))
        for allowed, tries in ((["add", "done"], (["change", ref, "title=x"], ["change", ref, "state=done"], ["forget", ref], ["restore", self.copies()[-1]])), (["add"], (["done", ref],)), (["done"], (["add", "x"],)),
                               ([], (["add", "x"], ["done", ref])), (None, (["add", "x"], ["done", ref]))):
            self.on(sessions=allowed)
            before = self.bytes()
            for args in tries:
                with self.subTest(allowed=allowed, args=args[0]):
                    self.assertIn("The user does this", self.items(*args, who="session", code=1, both=True))
                    self.assertEqual(self.bytes(), before)

    def test_no_other_agent_changes_anything(self):
        ref = self.add("Mine")
        self.on(level="open")
        before = self.bytes()
        for who in ("agent", "other", "worker", "cursor", "antigravity", "caught"):
            for args in (["add", "x"], ["done", ref], ["forget", ref]):
                with self.subTest(who=who, args=args[0]):
                    self.assertIn("Nothing was changed", self.items(*args, who=who, code=1, both=True))
        self.env["GI_PRIVATE"] = "1"  # what it knows may be in no list that others read
        self.items("add", "x", who="session", code=1)
        self.assertEqual(self.bytes(), before)

    def test_a_session_that_turned_private_after_its_start_changes_nothing(self):
        ref = self.add("Mine")
        before = self.bytes()
        for more in ({"private": True, "private_since": "2026-01-02T00:00:00+0000"}, {"guard": False}):
            self.session(**more)
            for args in (["add", "x"], ["done", ref]):
                with self.subTest(more=more, args=args[0]):
                    self.assertIn("The user does this", self.items(*args, who="session", code=1, both=True))
        self.assertEqual(self.bytes(), before)
        self.assertIn("Mine", self.items("list", who="session"))
        self.session()
        self.items("done", ref, who="session")

    def test_a_session_is_refused_by_the_program_itself_too(self):
        ref = self.add()
        for name in ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "GI_JOB"):
            self.assertIn("only through `items`", self.ask("change", ref, "done", code=2, env={name: "1"}, given={}))
        self.assertEqual(self.one(ref)["state"], "open")

    def test_a_private_source_is_not_there_for_a_session(self):
        ref = self.add("Mine")
        self.on(level="private")
        said = {self.items(*args, who="session", code=1, both=True) for args in (["done", ref], ["done", "nothing:1"], ["add", "x"])}
        self.assertEqual(len(said), 1)

    def test_the_setting_can_name_nothing_else(self):
        for sessions in (["forget"], ["add", "change"], "add", [1], {"add": 1}):
            self.on(sessions=sessions)
            self.assertIn("`sessions` is a list", sources.configured()[1][0], sessions)


class Core(Local):
    """What the core makes of a change, whichever source it is."""

    def change(self, what="done", ref="garden:1", **says):
        """Of a source that answers this to `change`."""
        self.source("garden", [item(1)], about={"gives": {"kinds": ["task"], "can": {"done": None}}})
        with open(f"{self.home}/garden/says.json") as f:
            all_ = json.load(f)
        with open(f"{self.home}/garden/says.json", "w") as f:
            json.dump({**all_, **({"change": says} if says else {})}, f)
        source = next(s for s in sources.configured()[0] if s.name == "garden")
        return sources.change(source, sources.about(source), ref, what)

    def test_the_five_outcomes(self):
        done = {"outcome": "done", "item": item(1, state="done"), "undo": {"what": "done", "value": None}}
        outcome, why, got, undo = self.change(gives=done)
        self.assertEqual((outcome, why, got.state, undo["what"]), ("done", None, "done", "done"))
        self.assertEqual(self.change("merge")[0], "not possible")
        self.assertFalse(self.asked("change")[1:])
        for says, want in (({}, "surely not sent"), ({"code": 3}, "surely not sent"), ({"code": 4}, "surely not sent"), ({"code": 5}, "surely not sent"), ({"code": 1}, "unsure"), ({"raw": "x"}, "unsure"), ({"gives": {"outcome": "unsure"}}, "unsure"),
                           ({"gives": {"outcome": "changed meanwhile"}}, "changed meanwhile"), ({"gives": {**done, "item": {"ref": "other:1"}}}, "unsure"), ({"gives": {**done, "undo": {"what": "merge"}}}, "unsure")):
            with self.subTest(says=says):
                self.assertEqual(self.change(**says)[0], want)
        with mock.patch.object(sources, "PATIENCE", 1):
            self.assertEqual(self.change(sleep=5, gives=done)[0], "unsure")

    def test_after_unsure_it_is_looked_at_and_not_sent_again(self):
        self.change(code=1)
        self.assertIn("It isn't known", self.person("done", "garden:1", code=1))
        self.assertEqual((len(self.asked("change")), len(self.asked("read"))), (2, 1))  # one of `change` above

    def test_a_kept_copy_is_read_again_after_a_change(self):
        self.on(keep=True, every=60)
        ref = self.add()
        self.person("list")
        source = next(s for s in sources.configured()[0] if s.name == "local")
        sources.hung(source, [ref])
        self.person("done", ref)
        self.assertIn("nothing", self.person("list"))
        self.assertEqual(sources.hung(source, [ref])[2][ref][0].state, "done")

    def test_which_source_is_meant(self):
        self.set["second"] = {"run": "sources/local", "level": "personal"}
        self.settings()
        self.assertIn("--in NAME", self.items("add", "x", who="person", code=1, both=True))
        self.assertIn("second:", self.person("add", "x", "--in", "second"))

    def test_without_it_nothing_is_made_and_nothing_can_be_added(self):
        for given in ({}, {"garden": {}}):
            self.set = {}
            self.settings()
            if given:
                self.source("garden", [item(1)])
            for who in ("person", "session"):
                self.assertIn("Nothing was changed", self.items("add", "x", who=who, code=1, both=True))
                self.items("list", who=who)
        self.assertFalse(os.path.exists(f"{self.home}/.local"))


if __name__ == "__main__":
    unittest.main()
