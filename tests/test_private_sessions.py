"""Private sessions and the count, and which messages are private, on a made-up home folder with a made-up vault, sessions and records.
The programs run as they do for real: the SessionStart hook writes who a session is, the guard looks at its calls, and `task-session` asks and
reports. Only `ssh` (the task list) and `hc` (the front desk's terminal) are stood in for. What a session is shown of them is in
`test_private_shown.py`, each command there is in `test_private_commands.py`: one file with all of it ran over its time on a busy Mac."""
import atexit
import importlib.machinery
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import types
import unittest

from paths import PARTS, made_up_settings, ROOT
import practice_lock

practice_lock.require()
from core import record, road

SECRET = "zebrasecret"
PRIVATE_REPORT = "reported, and its words are private: Jordy reads them in Overview, under Messages"
IDS = {name: f"{n}{n}{n}{n}{n}{n}{n}{n}-1111-1111-1111-111111111111" for n, name in enumerate(("clean", "dirty", "launched", "old", "copy", "other", "off"), 1)}
HC = """#!/bin/sh
case "$1" in
  ls) echo '{"terminals": [{"address": "t1", "state": "live"}]}' ;;
  get) echo '{"address": "t1", "labels": {"role": "main"}, "foreground": {"pid": 1, "argv": ["claude"]}, "created_ms": 0}' ;;
  send) [ -e "$HOME/busy" ] && exit 1; echo "$3" >> "$HOME/sent" ;;
esac
"""


def compiled_once():
    """The repo's own code compiled once for this test file, as environment for the programs it starts: each did it again, half of its time.
    The run's folder (`one_run.compiled_library`) has only Python's library and can't be written to, so it is linked into one that can."""
    if not sys.pycache_prefix:  # a Python that keeps it beside the code
        return {}
    folder = os.path.realpath(tempfile.mkdtemp())
    atexit.register(shutil.rmtree, folder, ignore_errors=True)
    library = os.environ.get("PYTHONPYCACHEPREFIX")
    for name in os.listdir(library) if library else ():
        os.symlink(f"{library}/{name}", f"{folder}/{name}")
    return {"PYTHONPYCACHEPREFIX": folder}


COMPILED = compiled_once()


class Sessions(unittest.TestCase):
    def setUp(self):
        self.home = os.path.realpath(tempfile.mkdtemp())
        made_up_settings(self.home)
        self.addCleanup(shutil.rmtree, self.home)
        self.vault, self.state = f"{self.home}/Documents/mynotes", f"{self.home}/.local/state/task-session"
        self.inbox = f"{self.vault}/areas/work/paint/paint inbox.md"
        self.put(f"{self.vault}/areas/work/paint/paint.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: paint\n---\n")
        self.put(self.inbox, "## FOR JORDY\n\n## FROM JORDY\n")
        self.put(f"{self.vault}/areas/work/paint/07-paint.md", "Paint the hall\n" + PARTS)
        self.put(f"{self.vault}/private/Diary/a.md", f"{SECRET}\n")
        self.put(f"{self.home}/.local/bin/hc", HC, 0o755)
        self.put(f"{self.home}/.local/bin/ssh", "#!/bin/sh\ncat \"$HOME/board\" 2>/dev/null || echo '{\"columns\": {}}'\n", 0o755)
        for name in ("private-guard", "task-session"):
            os.symlink(f"{ROOT}/bin/{name}", f"{self.home}/.local/bin/{name}")

    def put(self, path, text, mode=0o644):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.chmod(path, mode)

    def read(self, path):
        if not os.path.exists(path):
            return ""
        with open(path) as f:
            return f.read()

    def run_it(self, program, *args, sid=None, given="", **env):
        env = {"HOME": self.home, "PATH": f"{self.home}/.local/bin:/usr/bin:/bin", "TMPDIR": self.home, "TASK_SESSION_NO_FOCUS": "1", **COMPILED,
               **({"CLAUDE_CODE_SESSION_ID": IDS.get(sid, sid)} if sid else {}), **env}
        r = subprocess.run([sys.executable, f"{ROOT}/bin/{program}", *args], input=given, capture_output=True, text=True, env=env, cwd=self.vault)
        self.assertEqual((r.returncode, r.stderr), (0, ""), (program, args))
        return r.stdout

    def start(self, sid, *args, source="startup", ago=600, **env):
        """A session starts, `ago` seconds back."""
        args = args or ("--guard",)
        said = self.run_it("session-start-hook", *args, given=json.dumps({"session_id": IDS[sid], "source": source, "cwd": self.vault}), GI_PROJECT="paint", GI_ROLE="impl", **env)
        if "GI_PRIVATE" in env:
            self.told(said)
        self.change(sid, "started", ago)

    def change(self, sid, field, ago):
        records = json.loads(self.read(f"{self.state}/sessions.json"))
        if IDS[sid] in records and field in records[IDS[sid]]:
            records[IDS[sid]][field] = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(time.time() - ago))
            self.put(f"{self.state}/sessions.json", json.dumps(records))

    def record(self, sid):
        return json.loads(self.read(f"{self.state}/sessions.json")).get(IDS[sid], {})

    def call(self, sid, command, result):
        """A shell call of this session, after it ran."""
        return self.run_it("private-guard", given=json.dumps({"session_id": IDS[sid], "cwd": self.vault, "hook_event_name": "PostToolUse", "tool_name": "Bash",
                                                              "tool_input": {"command": command}, "tool_response": {"stdout": result}}))

    def turn(self, sid):
        told = self.call(sid, "./look", f"private/Diary/a.md:1:{SECRET}")
        self.assertIn("private from now on", told)
        self.told(told)

    def told(self, words):
        """The session hears that a report and a question stay here, and a left-off line doesn't."""
        self.assertIn("stays on the Mac: other sessions don't get its words. A left-off line doesn't stay", words)

    def plan(self, sid, words, file="07-paint", **env):
        self.put(f"{self.vault}/areas/work/paint/{file}.md", "Paint the hall\n" + PARTS)
        return self.run_it("task-session", "ask", "paint", words, "--plan", "--summary", f"{words} first", "--file", file, sid=sid, **env)

    def ask(self, where, words, sid):
        """Its key."""
        return self.run_it("task-session", "ask", where, words, "--looked", "the notes", sid=sid).split(" as ")[1].split(";")[0]

    def module(self):
        """`task-session` itself, looking at the made-up home."""
        was = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(was)))
        for name in ("TASK_SESSION_STATE", "GI_STATE", "CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID"):
            os.environ.pop(name, None)
        os.environ.update(HOME=self.home, PATH=f"{self.home}/.local/bin:/usr/bin:/bin")
        sys.modules.pop("private_rules", None), sys.modules.pop("sessions", None)  # it works out its folders when it is loaded
        self.addCleanup(sys.modules.pop, "private_rules", None), self.addCleanup(sys.modules.pop, "sessions", None)
        ts = importlib.machinery.SourceFileLoader("ts_private", f"{ROOT}/bin/task-session").load_module()
        ts.atexit = types.SimpleNamespace(register=lambda *_: None)  # its `gi sync` at the end would start in the run's own home, while that is removed
        return ts

    def phone(self):
        """The open cards as Hermes would get them with the phone on (`core/road.py`), each with `private` and the last reply on it."""
        self.run_it("task-session", "questions")  # takes in what stands in a note
        events = record.Record(f"{self.home}/.local/state/gi", "mac").refresh().events
        switch = {**road.line(True), "ts": record.now()}
        lines = road.outgoing([switch, *events], {}).values()
        ended = {e["card"] for e in lines if e["ev"] == "card_end"}
        replies = {e.get("card"): e for e in lines if e["ev"] == "said" and e["kind"] == "reply"}
        return [{**e, "private": bool(e.get("private")), "reply": replies.get(e["id"], {}).get("text")} for e in lines if e["ev"] == "card" and e["id"] not in ended]

    # --- criterion 9

    def test_a_private_sessions_card_reply_and_report_leave_no_word(self):
        self.start("dirty")
        self.turn("dirty")
        self.start("launched", GI_PRIVATE="1")
        for n, sid in enumerate(("dirty", "launched")):
            self.plan(sid, f"{SECRET} {n}", f"{SECRET}-{n}")
            for busy in (False, True):  # nobody takes the second one: it is kept, for the next desk to read
                if busy:
                    self.put(f"{self.home}/busy", "")
                said = self.run_it("task-session", "report", f"{SECRET} report", "--result", f"{SECRET} result", "--left", f"{SECRET} left", sid=sid)
                self.assertTrue(said.endswith("its words stay here. Don't send the words another way.\n"), said)
            os.remove(f"{self.home}/busy")
        cards = self.phone()
        self.assertEqual([c["private"] for c in cards], [True, True])
        self.assertNotIn(SECRET, json.dumps(cards))
        self.assertEqual(self.read(f"{self.home}/sent"), f"{PRIVATE_REPORT}\n" * 2)
        for to in ((), ("--session", IDS["clean"])):  # A script's line from such a session stays there too
            self.run_it("task-session", "tell", f"{SECRET} told", *to, sid="dirty")
        self.assertEqual((self.read(f"{self.home}/sent").count("counts as private"), SECRET in self.read(f"{self.home}/sent")), (2, False))
        self.start("clean")
        kept = self.run_it("task-session", "reports", sid="clean")
        self.assertEqual((kept.count(PRIVATE_REPORT), SECRET in kept), (2, False))
        self.assertEqual(self.run_it("task-session", "reports").count(f"{SECRET} report"), 2)  # Jordy's own terminal
        record = f"{self.home}/.local/state/gi"
        self.assertNotIn(SECRET, self.read(f"{record}/record.jsonl"))
        self.assertEqual(self.read(f"{record}/private.jsonl").count(f"{SECRET} report"), 4)  # its words are on the Mac, under Messages

    def test_an_ordinary_sessions_card_and_report_keep_their_words(self):
        self.start("clean")
        self.plan("clean", "Paint the hall")
        self.assertNotIn("private", self.run_it("task-session", "report", "The hall is done", sid="clean"))
        self.assertEqual(self.read(f"{self.home}/sent"), "The hall is done\n")
        card, = self.phone()
        self.assertEqual((card["private"], card["text"]), (False, "Paint the hall"))

    def test_a_private_sessions_reply_on_an_ordinary_card_stays_here(self):
        self.start("clean")
        self.start("dirty")
        self.turn("dirty")
        self.plan("clean", "Paint the hall")
        key = "paint:plan-07-paint"
        self.run_it("task-session", "reply", key, f"{SECRET} says so", sid="dirty")
        card, = self.phone()
        self.assertEqual((card["private"], card["reply"]), (False, None))
        self.run_it("task-session", "reply", key, "It dries fastest", sid="clean")
        self.assertEqual(self.phone()[0]["reply"], "It dries fastest")

    # --- criterion 10

    def test_reading_a_handover_or_a_message_of_a_private_one_changes_nothing(self):
        self.start("clean")
        words = f"See private/Diary/a.md:1. The private notes say {SECRET}.\n- `private/` is off limits"
        for command in ("cat areas/work/paint/handover.md", "task-session messages", "grep -n private areas/work/paint/handover.md"):
            self.assertEqual(self.call("clean", command, words), "")
        # and in its transcript, where such words once made every card of it private
        self.put(f"{self.home}/.claude/projects/-x/{IDS['clean']}.jsonl", "".join(json.dumps({"cwd": self.vault, "timestamp": "2026-01-01T00:00:00Z", **line}) + "\n" for line in (
            {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "grep -n private areas/work/paint/handover.md"}}]}},
            {"type": "user", "message": {"content": [{"type": "tool_result", "content": words}]}},
            {"type": "user", "message": {"content": words}})))
        self.assertEqual((self.record("clean")["guard"], "private" in self.record("clean")), (True, False))
        self.plan("clean", "Paint the hall")
        self.assertEqual([c["private"] for c in self.phone()], [False])

    # --- 56, criterion 1

    def test_what_is_said_on_a_guarded_sessions_card_can_be_read_by_the_desk(self):
        for sid in ("clean", "copy"):
            self.start(sid)
        for n, more in enumerate(((), ("--yesno",), ("--todo",), ("--choice", "red", "--choice", "blue"), ("--plan", "--summary", "One", "--file", "07-paint"))):
            self.run_it("task-session", "ask", "paint", "-", "--slug", f"card-{n}", "--looked", "the notes", *more, sid="clean", given=f"Question {n}\n\n1. Run it:\n```bash\nmake   {n}\n```\n")
        self.assertEqual([c["private"] for c in self.phone()], [False] * 5)
        ts = self.desk("copy")
        ts.to_main = lambda message, focus=True: None
        for n in range(5):
            ts.talk(f"paint:card-{n}", f"wtalk{n}")
            ts.answer(f"paint:card-{n}", f"wanswer{n}")
        seen = self.run_it("task-session", "messages", sid="copy")
        for n in range(5):
            self.assertIn(f"wtalk{n}", seen)
            self.assertIn(f"wanswer{n}", seen)
        self.assertNotIn("(private: read it on the Mac)", seen)

    def test_who_asked_is_noted_and_only_a_guarded_session_makes_an_ordinary_card(self):
        self.start("clean")
        for n, (sid, env) in enumerate((("clean", {}), ("clean", {"CODEX_THREAD_ID": "thread-1"}), (None, {"CODEX_THREAD_ID": "thread-2"}), (None, {}), ("other", {}))):
            self.run_it("task-session", "ask", "paint", f"Question {n}", "--looked", "the notes", sid=sid, **env)
        asked = [c.get("by") for c in self.module().all_cards().values()]
        self.assertEqual(asked, [IDS["clean"], "thread-1", "thread-2", None, IDS["other"]])
        self.assertEqual([c["private"] for c in self.phone()], [False] + [True] * 4)

    # --- criterion 11

    def test_every_session_that_was_not_guarded_from_its_start_is_private(self):
        self.start("old", "--no-guard-line")
        self.start("old", source="resume")  # guarded now, but it wasn't
        self.start("copy", source="compact")  # it was there before, and nobody wrote down that it came
        self.start("clean")
        for n, (sid, env) in enumerate((("old", {}), ("copy", {}), ("other", {}), (None, {}), ("clean", {"CODEX_THREAD_ID": "x"}), ("clean", {}))):
            self.plan(sid, f"Card {n}", f"{n}-paint", **env)
        # the fourth is a plan by no session, Jordy's own: ordinary (review)
        self.assertEqual([c["private"] for c in self.phone()], [True, True, True, False, True, False])
        self.run_it("task-session", "report", SECRET, sid="other")
        self.run_it("task-session", "report", SECRET, sid="clean", CODEX_THREAD_ID="x")
        self.run_it("task-session", "report", SECRET)
        self.assertEqual(self.read(f"{self.home}/sent"), f"{PRIVATE_REPORT}\n" * 3)

    def test_a_session_from_before_the_guard_was_off_is_private(self):
        self.start("off", ago=600)
        self.start("clean", ago=60)
        self.put(f"{self.state}/guard-off", "")
        os.utime(f"{self.state}/guard-off", (time.time() - 300,) * 2)
        self.plan("off", "Card 1", "1-paint")
        self.plan("clean", "Card 2", "2-paint")
        self.assertEqual([c["private"] for c in self.phone()], [True, False])

    def test_the_time_counts_and_what_cannot_be_told_is_private(self):
        ts, now = self.module(), time.time()
        self.start("clean")
        self.start("dirty")
        self.turn("dirty")
        self.change("dirty", "private_since", 300)
        self.assertIsNone(ts.why_private(IDS["dirty"], now - 400))
        self.assertEqual(ts.why_private(IDS["dirty"], now - 200), ts.TURNED)
        self.assertIsNone(ts.why_private(IDS["clean"], now))
        self.assertEqual(ts.why_private(IDS["clean"], now - 700), ts.UNTOLD)  # before it started
        self.start("old", "--no-guard-line")
        self.turn("old")
        self.assertEqual(ts.why_private(IDS["old"], now - 400), ts.NOT_GUARDED)  # turning private later doesn't make it ordinary before
        for sid, at in ((None, now), ("", now), (IDS["clean"], None), (IDS["clean"], "today")):
            self.assertEqual(ts.why_private(sid, at), ts.UNTOLD)
        good = self.record("clean")
        for bad in ({**good, "started": ""}, {**good, "guard": "yes"}, {**good, "guard": False}, {**good, "private": True}, [], None):
            self.put(f"{self.state}/sessions.json", json.dumps({IDS["clean"]: bad}))
            self.assertTrue(ts.why_private(IDS["clean"], now), bad)
        for broken in ('{"half": ', "[]", "null", ""):
            self.put(f"{self.state}/sessions.json", broken)
            self.assertTrue(ts.why_private(IDS["clean"], now), broken)
        os.remove(f"{self.state}/sessions.json")
        self.assertTrue(ts.why_private(IDS["clean"], now))

    def test_a_damaged_record_keeps_the_report_and_makes_it_private(self):
        for broken in ("[]", "null", '{"half": ', '{"x": 1}'):
            self.put(f"{self.state}/sessions.json", broken)
            self.assertIn("its words stay here", self.run_it("task-session", "report", SECRET, sid="clean"))
        self.assertEqual(self.read(f"{self.home}/sent"), f"{PRIVATE_REPORT}\n" * 4)
        self.assertEqual(self.read(f"{self.home}/.local/state/gi/private.jsonl").count(SECRET), 4)

    # --- criterion 12

    def test_the_count(self):
        self.assertIn("nothing to count", self.run_it("task-session", "private"))
        self.start("clean")
        self.start("dirty")
        self.turn("dirty")
        self.plan("clean", f"{SECRET} open", "1-paint")
        self.plan("clean", f"{SECRET} answered", "2-paint")
        self.plan("clean", f"{SECRET} in private/Diary/a.md", "3-paint")
        self.plan("clean", f"{SECRET} was in private/Diary/a.md", "4-paint")
        self.plan("dirty", f"{SECRET} turned", "5-paint")
        self.plan("other", f"{SECRET} unknown", "6-paint")
        self.plan(None, f"{SECRET} typed", "7-paint")
        for n in (2, 4):  # answered and gone, but still counted
            self.run_it("task-session", "answer", f"paint:plan-{n}-paint", "yes")
        with open(f"{self.state}/asked.jsonl", "a") as f:  # from before the guard
            f.write(json.dumps({"ev": "asked", "at": time.time() - 9000, "key": "paint:x", "sid": IDS["other"], "words": "0"}) + "\n")
        self.hand("by-hand", f"{SECRET} by hand")
        out = self.run_it("task-session", "private")
        self.assertRegex(out, r"^7 card\(s\) asked since the guard went live \(.*\), 4 private:\n")
        self.assertEqual([int(line.split()[0]) for line in out.splitlines()[1:5]], [1, 1, 2, 0])  # not guarded, turned, names a note, can't be told; the typed plan is Jordy's own
        self.assertIn("1 card(s) written into a note by hand", out)
        self.assertNotIn(SECRET, out)
        self.assertNotIn("paint", out)
        self.assertEqual(sum(c["private"] for c in self.phone()), 4)  # of the open ones: 3, 5, 6 and the one by hand


    # --- 54, criterion 12: which messages are private. Each: a private one leaves no word in the record, an ordinary one has them there

    def board(self, *tasks):
        self.put(f"{self.home}/board", json.dumps({"columns": {"todo": [{"title": "Paint it", "topics": [], "description": "", "due": None, "area": "home", "project": None, "folder": None,
                                                                         "n": 1, "minutes": 15, **t} for t in tasks], "done": []}}))

    def desk(self, sid, **state):
        """`task-session` itself, with this session as the front desk, open and idle."""
        ts = self.module()
        self.put(f"{self.state}/state.json", json.dumps({"main": IDS[sid], "in_main": [], **state}))
        ts.app.running, ts.app.show = lambda sid: (True, {"address": "t1", "status": {"state": "idle"}}), lambda terminal: None
        return ts

    def hand(self, slug, words, sid=None):
        """A card put into the inbox by hand; with `sid`, its session's edit is in the transcripts."""
        item = f"### [{slug}]\n{words}\n\n**Answer:**\n\n"
        self.put(self.inbox, self.read(self.inbox).replace("## FROM JORDY", item + "## FROM JORDY"))
        os.utime(self.inbox, (time.time() - 90,) * 2)  # nobody is writing in it any more
        if sid:
            self.put(f"{self.home}/.claude/projects/-x/{IDS[sid]}.jsonl", json.dumps({
                "type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "message": {"content": [
                    {"type": "tool_use", "name": "Edit", "input": {"file_path": self.inbox, "old_string": "## FROM JORDY", "new_string": item + "## FROM JORDY"}}]}}) + "\n")

    def kept(self, what, private, *words):
        """Where these words are: in the record, or beside it with only the open fields in the record."""
        folder = f"{self.home}/.local/state/gi"
        record, beside = self.read(f"{folder}/record.jsonl"), self.read(f"{folder}/private.jsonl")
        for word in words:
            line = next((json.loads(x) for x in (beside if private else record).splitlines() if word in x), None)
            self.assertTrue(line, (what, word, "isn't where it should be"))
            self.assertNotIn(word, record if private else beside, what)
            if private:
                bare = next(e for e in map(json.loads, record.splitlines()) if line["id"] in (e.get("id"), e.get("said")) and e.get("private"))
                self.assertLessEqual(set(bare), {"n", "ts", "ev", "mark", "id", "said", "how", "kind", "project", "at", "private", "machine", "moved"}, what)

    def three(self):
        self.start("clean")
        self.start("dirty")
        self.turn("dirty")

    def test_a_report_or_reply_is_private_by_its_session_or_its_own_words(self):
        self.three()
        self.board({"id": "t11"})
        self.plan("clean", "Paint the hall")
        for n, (sid, more, private) in enumerate((("clean", "", False), ("dirty", "", True), ("other", "", True), (None, "", True), ("clean", " in private/Diary/a.md", True),
                                                  ("clean", " in a private room", False))):
            for what in (("report",), ("reply", "paint:plan-07-paint"), ("reply", "t:t11")):
                word = f"w{n}{what[0]}{len(what[-1])}w"
                self.run_it("task-session", *what, word + more, sid=sid)
                self.kept((sid, more, what), private, word)
        self.run_it("task-session", "report", "wplainw", "--result", "see private/Diary/a.md", sid="clean")
        self.kept("a note named in its result", True, "wplainw")

    def test_what_is_said_on_a_private_card_is_private_whoever_says_it(self):
        self.three()
        self.board({"id": "t11"})
        ts = self.desk("clean")
        colour, brush = self.ask("t11", "Which colour?", "clean"), self.ask("t11", "Which brush?", "dirty")
        self.plan("clean", "Paint the hall", "1-paint")
        self.plan("dirty", "Paint the attic", "2-paint")
        self.plan("clean", "As private/Diary/a.md says", "3-paint")
        self.hand("mine", "By an ordinary one", "clean")
        self.hand("theirs", "By a private one", "dirty")
        self.hand("nobodys", "Nobody knows by whom")
        for n, (key, private) in enumerate(((colour, False), (brush, True), ("paint:plan-1-paint", False),
                                            ("paint:plan-2-paint", True), ("paint:plan-3-paint", True), ("paint:mine", False), ("paint:theirs", True), ("paint:nobodys", True))):
            self.run_it("task-session", "reply", key, f"w{n}replyw", sid="clean")
            ts.talk(key, f"w{n}talkw")
            ts.answer(key, f"w{n}answerw")
            self.kept(key, private, f"w{n}replyw", f"w{n}talkw", f"w{n}answerw")

    def test_what_jordy_says_to_a_private_session_is_private(self):
        self.three()
        self.plan("clean", "Paint the hall")
        self.put(f"{self.home}/mail", "")
        for sid, private in (("clean", False), ("dirty", True), ("other", True)):
            task = {"id": "t11", "description": f"Continue: mac {IDS[sid]} /x"}
            self.board(task, {"id": "t12"}, {"id": "t13"})
            ts = self.desk(sid, in_main=["t13"])
            own, held = self.ask("t11", f"Which {sid}?", "clean"), self.ask("t13", f"And {sid}?", "clean")
            ts.talk("paint:plan-07-paint", f"w{sid}cardw")  # its card has no session of its own: the desk gets it
            ts.talk_task("t11", f"w{sid}ownw")
            ts.talk_task("t12", f"w{sid}deskw")
            ts.answer(own, f"w{sid}answerw")
            ts.answer(held, f"w{sid}heldw")
            real, ts.hermes = ts.hermes, lambda *a: json.dumps({"email": {"groups": [{"items": [{"id": "abc", "title": "x"}]}]}}) if a[0] == "reviewlib.py" else real(*a)
            ts.discuss(["abc"], f"w{sid}mailw")
            self.kept(sid, private, *(f"w{sid}{what}w" for what in ("card", "own", "desk", "answer", "held")))
            self.kept(f"{sid}, an email", True, f"w{sid}mailw")  # whoever got it: the phone gets nothing on an email
        self.plan("clean", "Paint the door", "08-paint")
        self.desk("other").answer("paint:plan-08-paint", "wnobodyw")  # An ordinary card nobody is told of: only the card counts
        self.kept("no session", False, "wnobodyw")

    def test_who_gets_an_answer_cannot_be_told(self):
        self.three()
        self.board({"id": "t11"})
        key = self.ask("t11", "Paint the hall?", "clean")
        ts = self.desk("clean")

        def away():
            raise ts.Stop("Hermes is away")

        ts.open_tasks = away
        self.assertIn("not told: Hermes is away", ts.answer(key, "wawayw"))
        self.kept("Hermes away", True, "wawayw")

    def test_a_damaged_list_of_sessions_makes_everything_private(self):
        self.three()
        self.plan("clean", "Paint the hall")
        ts = self.desk("clean")
        self.put(f"{self.state}/sessions.json", '{"half": ')
        ts.talk("paint:plan-07-paint", "wtalkw")
        self.run_it("task-session", "reply", "paint:plan-07-paint", "wreplyw", sid="clean")
        self.kept("damaged", True, "wtalkw", "wreplyw")

    def came(self, sid, words, ago, note="", moment=True):
        """What the desk `sid` answered to Jordy `ago` seconds back: its transcript, read by `messages`."""
        word = f"w{len(note)}{sid}{ago}{moment}w"
        path = f"{self.home}/.claude/projects/-x/{IDS[sid]}.jsonl"
        ts = self.desk(sid)
        with open(path, "a") if os.path.exists(path) else open(self.touch(path), "w") as f:
            f.write("{}\n")
        ts.note_said("discuss", word, mark=word, private=False) and ts.handed(ts.said_log()[-1]["id"], IDS[sid], ts.app.spot(IDS[sid]))
        with open(path, "a") as f:
            for line in ({"type": "user", "message": {"content": word}},
                         {"type": "assistant", **({"timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(time.time() - ago))} if moment else {}),
                          "message": {"stop_reason": "end_turn", "content": [{"type": "text", "text": words + note}]}}):
                f.write(json.dumps(line) + "\n")
        return next(m for m in ts.messages()["messages"] if m["text"] == word)["came"]["text"]

    def touch(self, path):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        return path

    def test_what_came_back_is_private_if_its_session_was_then(self):
        self.three()
        self.change("dirty", "private_since", 300)
        for sid, words, ago, more, private in (("clean", "wcleanw", 5, {}, False), ("dirty", "wbeforew", 400, {}, False), ("dirty", "wafterw", 200, {}, True), ("other", "wotherw", 5, {}, True),
                                               ("clean", "wuntimedw", 5, {"moment": False}, True), ("clean", "wnotew", 5, {"note": " see private/Diary/a.md"}, True)):
            self.assertEqual(self.came(sid, words, ago, **more), words + more.get("note", ""))  # what is shown doesn't change
            self.kept(words, private, words)

    def test_what_came_back_on_a_private_card_is_private(self):
        self.three()
        ts = self.desk("clean")
        path = self.touch(f"{self.home}/.claude/projects/-x/{IDS['clean']}.jsonl")
        self.put(path, "".join(json.dumps(line) + "\n" for line in ({"type": "user", "message": {"content": "Jordy says: hm"}}, {
            "type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime()), "message": {"stop_reason": "end_turn", "content": [{"type": "text", "text": "wbackw"}]}})))
        ts.handed(ts.note_said("discuss", "hm", mark="Jordy says: hm", private=True), IDS["clean"], (IDS["clean"], 0))
        self.assertEqual(ts.messages()["messages"][0]["came"]["text"], "wbackw")
        self.kept("came", True, "wbackw")


if __name__ == "__main__":
    unittest.main()
