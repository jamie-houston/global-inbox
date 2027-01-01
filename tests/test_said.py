"""What was said, in the record: what is listed, and what Hermes gets.
Made-up words in throwaway folders."""
import contextlib
import importlib
import importlib.machinery
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

from paths import own, THEIRS, made_up_settings, ROOT
import practice_lock

practice_lock.require()
if THEIRS and os.path.exists(os.path.expanduser("~/.config/gi/settings.json")):
    made_up_settings(os.path.expanduser("~"), over=True, **THEIRS)  # with the owner's values: `own` puts those in the words
SIDS = [f"{n:08d}-1111-1111-1111-111111111111" for n in range(4)]
OLD_FILES = ("said.jsonl", "reports.md")
DAY = 86400


@contextlib.contextmanager
def modules_of(root):
    """Import from this version, whatever another one left behind."""
    kept = {k: sys.modules.pop(k) for k in list(sys.modules) if k.split(".")[0] in ("core", "private_rules", "sessions")}
    sys.path[1:1] = [f"{root}/tools", root]
    try:
        yield
    finally:
        del sys.path[1:3]
        for k in [k for k in sys.modules if k.split(".")[0] in ("core", "private_rules", "sessions")]:
            del sys.modules[k]
        sys.modules.update(kept)


def load(name, root):
    with modules_of(root):
        path = list(sys.path)
        module = importlib.machinery.SourceFileLoader(name, f"{root}/bin/task-session").load_module()
        sys.path[:] = path
        return module


class Cut(BaseException):
    """The Mac goes off here."""


@contextlib.contextmanager
def cut_at(new, r, place):
    """Stop at the `place`-th step: before, inside or after each write of the move."""
    left = [place]

    def stop(torn=None):
        left[0] -= 1
        if left[0] == 0:
            if torn:
                torn()
            raise Cut

    def wrap(real, path=None):
        def step(*a, **k):
            stop()
            file = path and path(a[0])
            before = os.path.getsize(file) if file and os.path.exists(file) else 0
            out = real(*a, **k)
            if file and os.path.exists(file) and os.path.getsize(file) > before:
                size = os.path.getsize(file)
                stop(lambda: os.truncate(file, r.choice([size - 1, r.randrange(before, size)])))
            stop()
            return out
        return step

    said, record = new.record_said.Said, new.record_said.Record
    with unittest.mock.patch.object(said, "hide", wrap(said.hide, lambda b: b.path)), unittest.mock.patch.object(record, "add", wrap(record.add, lambda b: b.path)), \
            unittest.mock.patch.object(new, "save", wrap(new.save)), unittest.mock.patch.object(os, "replace", wrap(os.replace)), \
            unittest.mock.patch.object(new, "compare", wrap(new.compare)):
        yield


class Runs:
    """The program, on one made-up state folder after the other."""

    def __init__(self, case, folder):
        self.case, self.folder = case, folder
        self.new = load("new", ROOT)
        os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
        os.environ.pop("GI_STATE", None)

    def begin(self, state):
        os.makedirs(state)
        for m in (self.new,):
            app = m.app
            m.STATE, app.PROJECTS, app.SESSIONS = state, f"{state}/none", f"{state}/none"
        self.new.BOOKS.clear()
        self.state = state

    def there(self, *names):
        return [n for n in names if os.path.exists(f"{self.state}/{n}")]

    def record(self):
        path = f"{self.state}/gi/record.jsonl"
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [json.loads(l) for l in f if l.strip().endswith("}")]

class Said(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.top = tempfile.mkdtemp(dir=os.environ["TMPDIR"])
        cls.addClassCleanup(shutil.rmtree, cls.top, ignore_errors=True)
        cls.runs = Runs(None, cls.top)

    def setUp(self):
        self.runs.case, self.new = self, self.runs.new
        self.runs.begin(f"{self.top}/{self.id().rpartition('.')[2]}")
        self.state = self.runs.state

    def main(self, *args, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(self.new.main(list(args)), code, err.getvalue())
        return out.getvalue(), err.getvalue()

    # --- what an old file left behind

    def test_a_broken_character_in_reports_md_does_not_stop_the_move(self):
        with open(f"{self.state}/reports.md", "wb") as f:
            f.write(b"## 2026-12-21 10:00 from t1\nhalf \xe2\x82\n\n")
        self.assertEqual(self.main("messages")[1], "")
        self.assertEqual((self.runs.there(*OLD_FILES), [m["text"] for m in self.new.waiting_reports() if "inbox" not in m["text"]]), ([], ["half \ufffd"]))  # the desk also hears of a card in a note

    def test_every_report_of_a_week_is_given_however_many_messages_came_after(self):
        now = time.time()
        for hours, n in ((24 * 8, 3), (24 * 6, 250), (1, 210)):  # too old; more than the list holds; and what pushes them out of it
            with unittest.mock.patch.object(time, "time", lambda: now - hours * 3600):
                for i in range(n):
                    self.new.note_said("report" if hours > 1 else "reply", f"{hours} {i}", by=SIDS[0], project="demo", result=f"Result {i}")
        got = self.new.messages()
        self.assertEqual((len(got["messages"]), {m["kind"] for m in got["messages"]}), (463, {"reply", "report"}))  # all that was said stays; `finished` is still a week
        self.assertEqual([m["text"] for m in got["finished"]], [f"{24 * 6} {i}" for i in reversed(range(250))])
        self.assertEqual((got["finished"][0]["result"], got["finished"][0]["left"]), ("Result 249", None))

    def test_a_tasks_thread_starts_again_after_thirty_quiet_days(self):
        at = time.time()
        for ago, text in ((70, "long ago"), (31, "a month ago"), (1, "now")):
            with unittest.mock.patch.object(time, "time", lambda: at - ago * DAY):
                for key in ("t:t11", "p:q-1"):
                    self.new.note_said("discuss", text, key=key)
        self.assertEqual({k: len(t) for k, t in self.new.said_threads().items()}, {"t:t11": 2, "p:q-1": 3})

    # --- the record

    def test_no_word_of_any_message_reaches_hermes(self):
        """Messages with their words in the record, private ones, a damaged one, a Mac put back from a backup."""
        with modules_of(ROOT):
            there_hub, there_record = importlib.import_module("core.hub"), importlib.import_module("core.record")
            hub, routes = importlib.import_module("core.hub"), importlib.import_module("core.routes")
            said = importlib.import_module("core.said").Said(f"{self.state}/gi", "mac")
        there, sent = there_record.Record(f"{self.state}/there", "hermes"), []

        class Adapter:
            name = "hermes"

            def swap(self, batch):
                sent.append(json.dumps(batch))
                return there_hub.take(there, json.loads(sent[-1]))

        mac = said.record
        sync = hub.Hub(mac, Adapter(), routes.Routes(None, self.state), lambda text: None).sync
        mac.write(mac.message("task", ("me", "person"), ("worker", "job"), "Paint it", "t1", attrs={"project": "p"}))

        def talk(n):
            for i in range(n):
                mid, at = f"m{len(mac.refresh().events)}", time.time()
                said.add({"ev": "said", "id": mid, "at": at, "kind": "report", "text": "SECRET", "by": "SECRET", "key": "p:SECRET", "todo": "t9105", "project": "p", "look": "SECRET",
                          "about": "SECRET", "topic": "SECRET", "result": "SECRET", "left": "SECRET", **({"private": True} if i % 2 else {})},
                         {"ev": "passed", "said": mid, "how": "sent", "at": at, "sid": "SECRET", "start": 1}, {"ev": "passed", "said": mid, "how": "came", "at": at, "text": "SECRET"})

        talk(4)
        sync()
        with open(mac.path, "rb") as f:
            backup = f.read()
        talk(3)
        mac.write({"ev": "said", "id": "bad", "kind": "report", "text": "SECRET"}, {"ev": "passed", "said": 7, "how": "SECRET"}, {"ev": "said", "id": "odd", "at": 1e300, "kind": "SECRET", "text": "SECRET"})
        sync()
        with open(mac.path, "wb") as f:
            f.write(backup)
        mac.__init__(mac.folder, "mac")
        talk(3)
        sync()
        self.assertIn("SECRET", open(mac.path).read())
        self.assertNotIn("SECRET", "".join(sent))
        for folder, _, files in os.walk(there.folder):
            for name in files:
                with open(f"{folder}/{name}") as f:
                    self.assertNotIn("SECRET", f.read(), name)
        copy, = there_hub.copies(there)
        self.assertEqual([e["n"] for e in copy.events], [e["n"] for e in mac.refresh().events])
        state = mac.state()
        self.assertEqual((state.new_name(), state.tasks["t1"]["held"]), ("t2", False))  # A message holds no task and takes no task's name

    def test_status_does_not_count_messages_as_waiting_to_go(self):
        env = {"HOME": self.state, "PATH": "/usr/bin:/bin", "GI_STATE": f"{self.state}/gi", "GI_CONFIG": f"{self.state}/config"}
        os.makedirs(f"{self.state}/config")
        with open(f"{self.state}/config/settings.json", "w") as f:
            json.dump({"me": own("jordy"), "machine": "mac", "hub": {"kind": "ssh", "name": "hermes", "hosts": ["h@one"]}}, f)
        self.new.note_said("report", "one")
        status = lambda: json.loads(subprocess.run([sys.executable, f"{ROOT}/bin/gi", "status", "--json"], capture_output=True, text=True, env=env, check=True).stdout)["hub"][0]["unsent"]
        self.assertEqual(status(), 0)
        self.new.book().record.write({"ev": "stop"})
        self.assertEqual(status(), 1)
        with modules_of(ROOT):  # and once it has some of ours
            hub, record = importlib.import_module("core.hub"), self.new.book().record
            hub.Copy(record.folder, "hermes").keep("x", [], ours=hub.ident(record.refresh().events), have=2)
        self.new.note_said("report", "two")
        self.assertEqual(status(), 0)
        record.write({"ev": "stop"})
        self.assertEqual(status(), 1)

    def test_forty_thousand_lines_in_little_more_than_it_takes_to_read_them(self):
        book, at, rows = self.new.book(), time.time() - DAY, []
        for i in range(20000):
            rows += [{"ev": "said", "id": f"i{i}", "at": at + i, "kind": "report" if i % 9 else "discuss", "text": "word " * 60, "key": None if i % 9 else f"k{i % 50}", "private": i % 2 == 0},
                     {"ev": "passed", "said": f"i{i}", "how": "sent", "at": at + i + .5, "sid": "s", "start": 1}]
        book.add(*rows)
        files = book.record.path, book.path
        del rows, book

        def read():
            """Processor seconds of only reading the same lines."""
            start = time.process_time()
            for path in files:
                with open(path, "rb") as f:
                    there = [{**json.loads(line)} for line in f]
            return time.process_time() - start

        took, reads = 0, [read()]
        for _ in range(3):  # held against the reading beside it, not against a number of seconds: a busy or a slow Mac is as much slower at both
            self.new.BOOKS.clear()
            start = time.process_time()
            self.assertEqual(len(self.new.book().log()), 20000)
            took += time.process_time() - start
            reads.append(read())
        self.assertLess(took / sum(reads) * 4 / 3, 3)  # 2.0 to 2.4 as it is, also with 30 busy programs beside it; over 4 when it does all of it twice

    def test_eight_programs_at_once_lose_nothing(self):
        env = {"HOME": self.state, "PATH": "/usr/bin:/bin", "TASK_SESSION_STATE": self.state}
        code = (f"import importlib.machinery\nts = importlib.machinery.SourceFileLoader('ts', {ROOT + '/bin/task-session'!r}).load_module()\n"
                "for i in range(15): ts.note_passed(ts.note_said('report', 'w' * 3000), 'held')")
        for p in [subprocess.Popen([sys.executable, "-c", code], env=env) for _ in range(8)]:
            self.assertEqual(p.wait(), 0)
        log = self.new.said_log()
        self.assertEqual((len(log), sum(m["held"] for m in log), {len(m["text"]) for m in log}), (120, 120, {3000}))
        self.assertEqual([e["n"] for e in self.runs.record()], list(range(1, 241)))

    def test_a_state_folder_of_its_own_leaves_the_usual_record_alone(self):
        home = f"{self.state}/home"
        os.makedirs(home)
        for own in (True, False):
            env = {"HOME": home, "PATH": "/usr/bin:/bin", **({"TASK_SESSION_STATE": f"{self.state}/own"} if own else {})}
            r = subprocess.run([sys.executable, "-c", f"import importlib.machinery\nimportlib.machinery.SourceFileLoader('ts', {ROOT + '/bin/task-session'!r}).load_module().note_said('report', 'x')"],
                               env=env, capture_output=True, text=True)
            self.assertEqual((r.returncode, r.stderr), (0, ""))
            self.assertEqual((os.path.exists(f"{self.state}/own/gi/record.jsonl"), os.path.exists(f"{home}/.local/state/gi/record.jsonl")), (True, not own))


if __name__ == "__main__":
    unittest.main()
