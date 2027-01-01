"""Private sessions and the count, and which messages are private, on a made-up home folder with a made-up vault, sessions and records.
The programs run as they do for real: the SessionStart hook writes who a session is, the guard looks at its calls, and `task-session` asks and
reports. Only `ssh` (the task list) and `hc` (the front desk's terminal) are stood in for."""
import importlib.machinery
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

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
        env = {"HOME": self.home, "PATH": f"{self.home}/.local/bin:/usr/bin:/bin", "TMPDIR": self.home, "TASK_SESSION_NO_FOCUS": "1",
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
        return importlib.machinery.SourceFileLoader("ts_private", f"{ROOT}/bin/task-session").load_module()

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

    # --- 54, criterion 13: what a session is shown

    LOOKS = (["messages"], ["cards"], ["questions"], ["topics"], ["topics", "--json"], ["topic", "hall"], ["topic", "hall", "--json"], ["reports"])

    def looks(self, sid=None, **env):
        return {" ".join(args): self.run_it("task-session", *args, sid=sid, **env) for args in self.LOOKS}

    def spoken(self):
        """Private words in every place one of the six commands prints them."""
        self.three()
        self.put(f"{self.state}/topics.jsonl", json.dumps({"ev": "new", "at": 1, "name": "hall", "title": "Hall", "about": "Paint it", "project": "paint"}) + "\n")
        records = json.loads(self.read(f"{self.state}/sessions.json"))
        for sid in ("clean", "dirty"):
            records[IDS[sid]]["topic"] = "hall"
        self.put(f"{self.state}/sessions.json", json.dumps(records))
        self.plan("clean", "Paint the hall")
        self.board({"id": "t11", "due": time.strftime("%Y-%m-%d")}, {"id": "t12"})
        self.run_it("task-session", "reply", "paint:plan-07-paint", f"{SECRET} reply", sid="dirty")
        self.run_it("task-session", "reply", "t:t11", f"{SECRET} reply", sid="dirty")
        self.put(f"{self.home}/busy", "")
        self.run_it("task-session", "report", f"{SECRET} report", "--result", f"{SECRET} result", "--left", f"{SECRET} left", sid="dirty")
        self.run_it("task-session", "report", "It names private/Diary/a.md", sid="clean")
        os.remove(f"{self.home}/busy")
        self.run_it("task-session", "topic", "add", "hall", IDS["dirty"], "--result", f"{SECRET} plain", "--left", f"{SECRET} plain left")
        ts = self.desk("dirty")
        ts.talk_task("t12", f"{SECRET} talk")
        ts.note_said("discuss", "Shall we?", key="t:t12", task="t12", private=False)  # ordinary words, and what came back isn't
        self.run_it("task-session", "reply", "t:t12", f"{SECRET} back", sid="dirty")
        ts.note_said("report", f"{SECRET} door", by=IDS["other"], topic="door")  # A topic whose line in the list is a private report
        mid = ts.note_said("answer", f"{SECRET} lost", key="t11:gone", task="t11", about=f"{SECRET} question?", mark="x", topic="hall")
        ts.note_passed(mid, "sent", sid=IDS["dirty"], start=0, at=time.time() - 600)  # it ended a while ago without a word
        return ts, mid

    def test_an_ordinary_session_gets_no_private_word_and_the_overview_does(self):
        ts, mid = self.spoken()
        ts.note_passed(mid, "came", text=f"{SECRET} came", private=True, at=time.time())
        self.assertEqual([what for what, out in self.looks().items() if SECRET not in out], ["topics"])  # the Overview tab and a plain terminal; the list says where a topic stands, not what came back
        for env in ({"sid": "clean"}, {"sid": "dirty"}, {"sid": "other"}, {"CODEX_THREAD_ID": "x"}, {"GI_JOB": "/x/job"}):
            for what, out in self.looks(**env).items():
                self.assertNotIn(SECRET, out, (what, env))
                self.assertNotIn("private/Diary", out, (what, env))
                if what != "topics":  # it says where a topic stands, not what came back
                    self.assertIn(PRIVATE_REPORT if what == "reports" else "(private: read it on the Mac)", out, (what, env))
        self.assertTrue(all(SECRET in out for what, out in self.looks("launched", GI_PRIVATE="1").items() if what != "topics"))  # the guard lets this one open the words themselves

    def test_everything_else_is_the_same_for_a_session(self):
        """Ids, states and which card needs Jordy don't change with who looks, and ordinary words stay."""
        self.spoken()
        self.run_it("task-session", "reply", "paint:plan-07-paint", "It dries fastest", sid="clean")
        self.looks()

        def bare(x):
            if isinstance(x, dict):
                words = ("text", "short", "size", "about", "line", "result", "left", "last", "at", *(["name"] if "open" in x and "status" in x else []), *(["title"] if "alive" in x else []))  # A private session has no name to another
                return {k: bare(v) for k, v in x.items() if k not in words}
            return [bare(v) for v in x] if isinstance(x, list) else x

        jordys, sessions = self.looks(), self.looks("clean")
        for what in ("messages", "cards", "questions", "topics --json"):
            self.assertEqual(bare(json.loads(sessions[what])), bare(json.loads(jordys[what])), what)
        self.assertIn("It dries fastest", sessions["messages"])
        self.assertIn("It dries fastest", sessions["cards"])

    def test_a_private_sessions_title_is_not_told_to_other_sessions(self):
        for sid, title in (("dirty", f"{SECRET} title"), ("clean", "Hang the door")):
            self.start(sid)
            self.put(f"{self.home}/.claude/projects/-x/{IDS[sid]}.jsonl", "".join(json.dumps(line) + "\n" for line in (
                {"type": "user", "cwd": self.vault, "timestamp": "2026-01-01T00:00:00Z", "message": {"role": "user", "content": "go"}},
                {"type": "custom-title", "customTitle": title, "sessionId": IDS[sid]})))
        self.turn("dirty")
        self.start("other")
        for command in ("projects", "cards"):
            said = self.run_it("task-session", command, sid="other")
            self.assertEqual((SECRET in said, "a private session" in said, "Hang the door" in said), (False, True, True), command)
            self.assertIn(SECRET, self.run_it("task-session", command), command)  # Jordy's terminal and the Overview tab
            self.assertIn(SECRET, self.run_it("task-session", command, sid="dirty"), command)  # its own
        self.run_it("task-session", "report", "Done with the hinge", sid="dirty")
        self.assertNotIn(SECRET, self.run_it("task-session", "messages", sid="other"), "messages")
        self.assertIn(SECRET, self.run_it("task-session", "messages"), "messages")

    def test_words_from_before_the_move_are_still_shown(self):
        self.three()
        self.put(f"{self.state}/said.jsonl", json.dumps({"ev": "said", "id": "old1", "at": time.time() - 60, "kind": "report", "text": "an old result", "by": IDS["old"]}) + "\n")
        self.assertIn("an old result", self.run_it("task-session", "messages", sid="clean"))
        self.kept("old", True, "an old result")

    def test_again_sends_the_real_words_from_a_session_too(self):
        ts, mid = self.spoken()
        os.environ["CLAUDE_CODE_SESSION_ID"] = IDS["clean"]
        sent = []
        ts.go = lambda tid: sent.append(ts.answers_text(tid)) or "sent"
        self.assertEqual(ts.main(["again", mid]), 0)
        self.assertIn(f"Q: {SECRET} question?\nA: {SECRET} lost", sent[0])
        self.kept("again", True, f"{SECRET} lost")

    def test_an_ordinary_answer_sent_again_stays_ordinary(self):
        self.three()
        for n, (desk, was, private) in enumerate((("clean", False, False), ("dirty", False, True), ("clean", True, True))):
            self.board({"id": f"t2{n}"})
            ts = self.desk(desk)
            mid = ts.note_said("answer", f"w{n}redw", key=f"t2{n}:x", task=f"t2{n}", about="Which?", mark="x", private=was)
            ts.note_passed(mid, "sent", sid=IDS["old"], start=0, at=time.time() - 600)
            ts.go = lambda tid: "sent"
            ts.again(mid)
            self.assertEqual([bool(m.get("private")) for m in ts.said_log() if m["text"] == f"w{n}redw"], [was, private])


LOGS = {"hc": """case "$1" in
  ls) echo '{"terminals": [{"address": "t1", "state": "live"}]}' ;;
  get) echo '{"address": "t1", "labels": {"role": "main"}, "status": {"state": "idle"}, "foreground": {"pid": 1, "argv": ["claude"]}, "created_ms": 0}' ;;
esac""", "herdr-app": """case "$1" in ls) echo '{"spaces": []}' ;; *) echo '{"terminal": "t9", "pane": "p9"}' ;; esac""",
        "ssh": """case "$*" in *what-now*) cat "$HOME/board" ;; *reviewlib*) echo '{"email": {"groups": []}}' ;; *) echo ok ;; esac"""}


class EveryCommand(Sessions):
    """Each command there is, run by an ordinary session beside private cards: a word of them is in nothing it prints or hands on, nor in the
    record, a note, a task or a batch for Hermes. A new command fails this until it is in `commands`."""

    ANSWER = "quaggasecret"  # what Jordy answered: the session it is for gets it
    BY_HAND = "yaksecret"  # A card from a note, nobody knows whose: sessions may read it, but it isn't sent

    def commands(self, project, task, plan, answered, lost):
        cards = [project, task, plan]
        return {
            "board": [[], ["--area", "home"]], "personality": [[], ["dry"], ["--print"]], "prompt": [["t1"], ["t1", "--is", "nope", "--pick", "1"]], "looks": [[], ["--ids"], ["add", "A made-up check", "--on", "2030-01-01"], ["done", "nope", "Fine"]], "questions": [[]], "projects": [[]], "cards": [[]], "plan": [[c] for c in cards + [answered]] + [[c, "--json"] for c in cards], "linked": [[c] for c in cards + [answered, "no-such", "topic/hall", f"topic/{SECRET}-plan", f"talk/{lost}", "project/paint", "decision/paint/0000000000000000"]], "private": [[]], "may-go": [["--", "Paint"]], "messages": [[]], "mail": [[]],
            "read": [[f"#card/{c}"] for c in cards + [answered]] + [[f"#{k}"] for k in (*cards, "topic/hall", f"topic/{SECRET}-plan", f"talk/{lost}", "project/paint", "decision/paint/0000000000000000")],
            "url": [["card", c] for c in cards + [answered]] + [["topic", "hall"], ["topic", f"{SECRET}-plan"], ["talk", lost], ["project", "paint"], ["decision", "paint", "Which wall?"]],
            "topics": [[], ["--json"]], "topic-items": [["hall"], [f"{SECRET}-plan"]], "topic": [["hall"], ["hall", "--json"], ["done", "hall"], ["reopen", "hall"], ["add", "hall", "t12"], ["new", "Shed: a shed"], ["join", "hall"], ["describe", "hall", "Paint it."], ["note", "hall", "nothing"], ["desk", "nothing"], ["say", "hall", "Which colour?"], ["unfile", f"{SECRET}-say"], ["more", "nothing", "And the lid?"], ["start", "hall"], ["start-here", "hall"], ["hand-off", "hall"], ["join", "hall", "--step", "1"], ["join", "hall", "--step", "9"],
                      ["step", "hall", "1", "done"], ["steps", "hall", "07-paint"], ["order", "hall"], ["blocked", "hall", "No paint"], ["unblock", "hall"],
                      ["ask", "paint", "How long?"], ["make", "nope"], ["change", answered, "Blue"], ["room", "hall"],
                      ["ok", "hall"], ["not-right", "hall", "It sticks"], ["result", "hall", "It is painted", "--see", "Go and look"], ["picture", "hall", "none.html", "As drawn"]],
            "projects-at-a-glance": [[], ["paint"], ["nope"]],
            "reports": [[], ["--ids"]], "report": [["All done", "--result", "it is red", "--left", "nothing"]], "tell": [["The run passed"]], "presses": [[], ["--tell"], ["--tell", answered]],
            "answers": [["paint"], [], ["--ids"]], "took": [[answered], [answered, "--nothing-decided"]], "told": [["say:nope", "--batch"], ["hall", "Which colour?", "It is painted."]], "decided": [["paint"], ["paint", "Which wall is it?"], ["paint", "--missing"], ["paint", "--start"]], "decide": [["paint", "So it is", "--under", "Walls", "--from", answered], ["paint", "So it is", "--under", "Walls", "--by", "desk", "--where", "here"]], "again": [[lost]], "enough": [[lost]], "project-of": [[f"{self.vault}/areas/work/paint"]],
            "resume": [[IDS["dirty"]]], "begin": [["paint"]], "captured": [["abc", "paint"]], "project": [["new", "attic: dry it", "--area", "work"], ["new", "paint: again", "--area", "work"]], "area": [["new", "Attic"]], "file": [[IDS["dirty"], "paint"]], "looked": [[]], "local-page": [["open"], ["forget"], ["read"], ["serve"], ["off"], ["press"]], "review": [[]], "release": [[]], "this-computer": [[]],
            "news-look": [["for-work"], ["for-work", "--blob", "abc"], ["for-work", "--off"]], "not-right": [["nope", "Not so"]], "handover": [[], ["--take"], ["--close"]], "handed-off": [["It is half done"], ["--held", "Not now"]], "main": [[]], "discuss": [["19abc"]], "mail": [[]], 
            "settle": [[c, "asked again"] for c in cards + [answered]], "later": [[c, "week"] for c in cards + [answered]],
            **{name: [[c, "And then?"] for c in cards + [answered]] for name in ("answer", "talk", "reply")}, "talk-task": [["t11", "Hm"]],
            "snooze": [[f"q:{c}", "day"] for c in cards] + [["t:t11", "day"]], "unsnooze": [[f"q:{c}"] for c in cards] + [["t:t11"]], "snoozes": [["{}"]],
            "ask": [["paint", "Another?"], ["paint", "Another?", "--looked", "the notes"], ["t11", "Another?"], ["paint", "Another?", "--plan", "--summary", "One", "--file", "07-paint"]],
            **{name: [["t11"], ["t12"]] for name in ("start", "open", "doing", "continue", "pause", "link", "done", "not-now", "bring-back", "unattended")}, "leftoff": [["t11", "Half done"]],
            "waiting": [["t11", "2030-01-01"]], "set": [["t11", "priority", "1"]], "find": [["Paint"]], "request": [["t11", "done"]], "look": [[]], "back": [["said"], ["held"], ["cards"], ["topics"]], "answer-run": [["hall"]], "room": [[]], "room-run": [["hall"]], "room-again": [["nope"]], "room-see": [["nope"]], "review-run": [["speed-look", "now"], ["monthly-review", "now"], ["monthly-review", "tonight"]], "person": [[], ["new-link"], ["close", "nope"], ["pictures", project]]}

    def scene(self):
        """An ordinary session, a private one, and private words wherever a card can have them."""
        for name, script in LOGS.items():
            self.put(f"{self.home}/.local/bin/{name}", f'#!/bin/sh\nfor a in "$@"; do printf "%s " "$a"; done >> "$HOME/{name}.log"\n{script}\n', 0o755)
        self.start("clean")
        self.start("dirty")
        self.turn("dirty")
        self.put(f"{self.state}/topics.jsonl", json.dumps({"ev": "new", "at": 1, "name": "hall", "title": "Hall", "about": "Paint it", "project": "paint"}) + "\n")
        self.put(f"{self.vault}/areas/work/paint/08-{SECRET}.md", f"Paint the shed\n\n## Chunk 1: {SECRET} step\n" + PARTS)
        self.board({"id": "t11", "description": f"Continue: mac {IDS['clean']} {self.vault}"}, {"id": "t12"})
        with open(f"{ROOT}/shapes/what-now-board.json") as f:
            self.put(f"{self.home}/board", json.dumps({**json.load(f), **json.loads(self.read(f"{self.home}/board"))}))
        self.hand(self.BY_HAND, f"{self.BY_HAND}?")
        ask = lambda where, slug, *more, sid="dirty": self.run_it("task-session", "ask", where, f"{SECRET} {slug}?", "--slug", f"{SECRET}-{slug}", "--topic", "hall", "--looked", f"the {SECRET} notes", *more, sid=sid).split(" as ")[1].split(";")[0]
        project, done, lost = ask("paint", "open", "--choice", f"{SECRET} a", "--choice", f"{SECRET} b"), ask("paint", "done"), ask("t11", "lost")
        task, settled = ask("t11", "open"), ask("paint", "settled")
        plan = ask("paint", "plan", "--plan", "--summary", f"{SECRET} one", "--file", f"08-{SECRET}")
        os.remove(f"{self.vault}/areas/work/paint/08-{SECRET}.md")  # A yes to it is refused
        for key in (project, task):
            self.run_it("task-session", "reply", key, f"{SECRET} reply", sid="dirty")
        self.run_it("task-session", "answer", done, f"{self.ANSWER} yes")
        ordinary = [self.ask("paint", f"Which {n}?", "clean") for n in range(3)]
        self.run_it("task-session", "answer", ordinary[0], f"{self.ANSWER} see private/Diary/a.md")
        self.run_it("task-session", "settle", ordinary[1], f"{SECRET} reason", sid="dirty")
        self.run_it("task-session", "settle", settled, f"{SECRET} reason", sid="dirty")
        self.run_it("task-session", "reply", ordinary[2], f"{SECRET} on an ordinary one", sid="dirty")
        self.put(f"{self.state}/state.json", json.dumps({"main": IDS["dirty"], "in_main": []}))
        ts = self.module()
        cards = {c["key"]: c["id"] for c in ts.all_cards().values()}
        said = ts.said_line("answer", f"{self.ANSWER} lost", key=lost, task="t11", about=f"{SECRET} lost?", mark="x")  # its session ended without a word
        ts.close_card(ts.find_card(lost), "answered", said, said=said["id"])
        ts.note_passed(said["id"], "sent", sid=IDS["dirty"], start=0, at=time.time() - 600)
        ts.note_passed(ts.note_said("report", f"{SECRET} report", by=IDS["dirty"], topic="hall"), "held")
        self.put(f"{self.state}/state.json", json.dumps({"main": None, "in_main": []}))
        hidden = f"{SECRET}-plan"  # and a private topic: a task, a card and a report of ordinary sessions hang on it
        self.run_it("task-session", "topic", "join", f"{SECRET} plan", "--about", f"{SECRET} matters", sid="dirty")
        self.run_it("task-session", "topic", "add", hidden, "t12", sid="dirty")
        self.run_it("task-session", "ask", "t12", "Which door?", "--slug", "door", "--looked", "the notes", sid="clean")
        self.run_it("task-session", "ask", "paint", "Which wall?", "--slug", "wall", "--looked", "the notes", "--topic", hidden, sid="clean")
        ts.note_passed(ts.note_said("report", f"{SECRET} on it", by=IDS["clean"], topic=hidden, private=False), "held")
        self.run_it("task-session", "topic", "blocked", "hall", f"{SECRET} why", sid="dirty")
        for name in LOGS:
            self.put(f"{self.home}/{name}.log", "")
        return self.commands(cards[project], cards[task], cards[plan], cards[done], said["id"])

    def notes(self, home):
        return "".join(self.read(os.path.join(folder, name)) for folder, _, names in os.walk(f"{home}/Documents/mynotes/areas") for name in names)

    def batch(self, home):
        """All that `gi` would give Hermes of this record."""
        sys.path.insert(0, ROOT)
        self.addCleanup(sys.path.remove, ROOT)
        from core import hub, record
        return json.dumps(hub.bare(record.Record(f"{home}/.local/state/gi", "mac").refresh().events, "mac"))

    def seen(self, home, args, sid="clean"):
        """What one command let out: [(where, which word)]."""
        r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", *args], input="", capture_output=True, text=True, cwd=home, timeout=60,
                           env={"HOME": home, "PATH": f"{home}/.local/bin:/usr/bin:/bin", "TMPDIR": home, "TASK_SESSION_NO_FOCUS": "1", "HC_TERMINAL_ID": "t1", "CLAUDE_CODE_SESSION_ID": IDS[sid]})
        both = (SECRET, self.ANSWER)
        every = (*both, self.BY_HAND)
        places = [("what it prints", r.stdout + r.stderr, both), ("the record", self.read(f"{home}/.local/state/gi/record.jsonl"), every), ("a task", self.read(f"{home}/ssh.log"), every),
                  ("a batch", self.batch(home), every), ("a session", self.read(f"{home}/hc.log") + self.read(f"{home}/herdr-app.log"), (SECRET,))]
        if args != ["back", "cards"]:  # there they stand in the notes, as they did before
            places.append(("a note", self.notes(home), every))
        self.assertNotIn("Traceback", r.stderr, args)
        return [(" ".join(args[:1]), where, word) for where, text, words in places for word in words if word in text]

    def test_no_command_gives_an_ordinary_session_a_private_word(self):
        commands = self.scene()
        known = self.run_it("task-session", "--help").split("{", 1)[1].split("}")[0].replace("\n", "").replace(" ", "").split(",")
        self.assertEqual(sorted(commands), sorted(known))
        for word in (SECRET, self.ANSWER):
            self.assertIn(word, self.read(f"{self.home}/.local/state/gi/private.jsonl"))
        everything = [[name, *args] for name, ways in commands.items() for args in ways]

        def one(n):
            home = f"{self.home}-{n}"
            self.addCleanup(shutil.rmtree, home)
            shutil.copytree(self.home, home, symlinks=True)
            out = self.seen(home, everything[n])
            if everything[n] == ["back", "cards"]:  # and forward again
                os.remove(f"{home}/.local/state/task-session/cards.back")
                for folder, _, names in os.walk(f"{home}/Documents/mynotes/areas"):
                    for name in names:
                        os.utime(f"{folder}/{name}", (time.time() - 900,) * 2)
                out += self.seen(home, ["questions"])
            return out

        self.batch(self.home)  # imported once, before the threads
        with ThreadPoolExecutor(6) as pool:
            self.assertEqual([x for found in pool.map(one, range(len(everything))) for x in found], [])


for _name in [n for n in dir(Sessions) if n.startswith("test_")]:
    setattr(EveryCommand, _name, None)  # only its helpers are wanted


if __name__ == "__main__":
    unittest.main()
