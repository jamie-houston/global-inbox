"""`task-session` on a session app that isn't Herdr: a copy of the code in which only `tools/sessions.py` is
another file, `stand_in_sessions.py`. `hc`, `herdr-app` and `claude` are there and fail, and write down that they were called."""
import ast
import glob
import importlib.machinery
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from paths import made_up_settings, ROOT, task_session
import practice_lock

practice_lock.require()
HERE = os.path.dirname(os.path.realpath(__file__))
DESK = "11111111-1111-4111-8111-111111111111"


def used():
    """What `task-session` asks of the session app: {name}."""
    tree = ast.parse(task_session())
    return {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and "app" in (getattr(n.value, "id", ""), getattr(n.value, "attr", ""))} | {
        a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module == "sessions" for a in n.names}


def module(path):
    return importlib.machinery.SourceFileLoader(f"part_{os.path.basename(path)[:-3]}", path).load_module()


class Swap(unittest.TestCase):
    def setUp(self):
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        self.home, self.code = f"{os.path.realpath(top.name)}/home", f"{os.path.realpath(top.name)}/code"
        for folder in ("bin", "commands", "core", "adapters", "tools", "skills/project/bin"):
            shutil.copytree(f"{ROOT}/{folder}", f"{self.code}/{folder}", ignore=shutil.ignore_patterns("__pycache__"))
        shutil.copy(f"{HERE}/stand_in_sessions.py", f"{self.code}/tools/sessions.py")
        made_up_settings(self.home)
        self.vault = f"{self.home}/Documents/mynotes"
        self.put(f"{self.vault}/areas/home/shed/shed.md", "---\ntype: project\narea: home\nstatus: active\ntodoist-label: shed\n---\n")
        self.put(f"{self.vault}/areas/home/shed/shed inbox.md", "## FOR JORDY\n\n## FROM JORDY\n")
        with open(f"{ROOT}/shapes/task-session-board.json") as f:
            like = {k: v for k, v in json.load(f)["columns"]["todo"][0].items() if k != "buttons"}
        self.task = {**like, "id": "t11", "title": "Paint the shed", "description": "", "topics": [], "labels": [], "folder": "areas/home/shed", "project": "shed", "under": "shed"}
        self.put(f"{self.home}/task.json", json.dumps(self.task))
        # the server: the list, and a line added to the task's description
        self.program("ssh", f"""#!{sys.executable}
import json, os, shlex, sys
at = os.path.expanduser("~/task.json"); t = json.load(open(at)); words = shlex.split(sys.argv[-1])[2:]
if words[:1] == ["edit"]:
    t["description"] += "\\n\\n" + words[3]
    json.dump(t, open(at, "w"))
print(json.dumps({{"columns": {{"backlog": [], "todo": [t], "doing": [], "waiting": [], "done": []}}, "facets": {{n: [] for n in ("areas", "projects", "topics", "contexts")}}, "today": "2026-12-26", "notes": {{}}, "areas": {{}}}}))
""")
        for name in ("hc", "herdr", "herdr-app", "claude", "ps"):
            self.program(name, f'#!/bin/sh\necho "{name} $*" >> "$HOME/called"\nexit 1\n')
        os.environ["HOME"], was = self.home, os.environ["HOME"]
        self.addCleanup(os.environ.__setitem__, "HOME", was)
        self.deck = module(f"{HERE}/stand_in_sessions.py")
        self.put(f"{self.home}/.local/state/task-session/state.json", json.dumps({"main": DESK, "in_main": []}))
        self.deck.new_tab("main", self.vault, ["launch", "desk", "--session-id", DESK, "--", "You are the desk"])
        self.ts("main", by=DESK)

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.utime(path, (0, 0))

    def program(self, name, text):
        self.put(f"{self.home}/.local/bin/{name}", text)
        os.chmod(f"{self.home}/.local/bin/{name}", 0o755)

    def ts(self, *args, by=None):
        """A command, as the user or as this session does it."""
        env = {"HOME": self.home, "PATH": f"{self.home}/.local/bin:/usr/bin:/bin", "TMPDIR": os.environ.get("TMPDIR", "/tmp"), "PYTHONDONTWRITEBYTECODE": "1", practice_lock.MARK: "1"}
        if by:
            env.update(CLAUDECODE="1", CLAUDE_CODE_SESSION_ID=by, DECK_SEAT=self.seat(by)["address"])
        r = subprocess.run([sys.executable, f"{self.code}/bin/task-session", *args], input="", capture_output=True, text=True, env=env, cwd=self.home, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""), args)
        return r.stdout

    def ask(self, sid, *words):
        said = self.ts("ask", "t11", *words, "--looked", "the notes", by=sid)
        return re.match(r"asked as ([^\s,.;]+)", said)[1]

    def seat(self, sid):
        return self.deck.running(sid)[1]

    def said(self, sid):
        return [t["words"] for t in self.deck._turns(self.deck.history(sid)) if t["who"] == "person"]

    def last(self):
        m = json.loads(self.ts("messages"))["messages"][0]
        return m["state"], m["came"] and m["came"]["text"]

    def opened(self):
        self.assertIn("opened a session for t11", self.ts("open", "t11"))
        sid, = self.deck.running_ids() - {DESK}
        # what the hook writes of a session that is kept out of private notes: without it, its words stay with the user
        self.put(f"{self.home}/.local/state/task-session/sessions.json", json.dumps({sid: {"guard": True, "started": "2026-01-01T00:00:00+0000", "project": "shed", "role": "task"}}))
        return sid

    def tearDown(self):
        self.assertFalse(os.path.exists(f"{self.home}/called"), "it went round its session app")
        self.assertFalse(os.path.exists(f"{self.home}/.claude"), "it wrote in Claude's folder")

    def test_a_task_is_opened_its_question_answered_and_the_reply_is_in_messages(self):
        sid = self.opened()
        self.assertEqual((self.seat(sid)["labels"], self.seat(sid)["folder"]), ({"todoist": "t11"}, f"{self.vault}/areas/home/shed"))
        self.assertIn("Title: Paint the shed", self.said(sid)[0])
        key = self.ask(sid, "Which colour?", "--choice", "Red", "--choice", "Blue")
        self.assertIn("Sent to its session.", self.ts("answer", key, "Blue"))
        self.assertIn("Q: Which colour?\nA: Blue", self.said(sid)[-1])
        self.assertEqual(self.last(), ("arrived", None))
        self.deck.turn(sid, "agent", "Blue it is.")
        self.assertEqual(self.last(), ("answered", "Blue it is."))
        self.assertIn("Go to session", json.dumps(json.loads(self.ts("projects-at-a-glance", "--json"))))
        self.assertIn(self.seat(DESK)["address"], self.ts("report", "Painted.", "--result", "It is blue.", "--left", "nothing", by=sid))
        self.assertEqual(self.said(DESK)[-1], "Painted.")

    def test_one_that_is_closed_gets_the_answer_when_it_is_opened_again(self):
        sid = self.opened()
        key = self.ask(sid, "Now?", "--yesno")
        self.deck.leave(sid)
        self.ts("answer", key, "yes")
        self.assertEqual(self.last(), ("held", None))
        self.assertIn("reopened the session", self.ts("continue", "t11"))
        self.assertIn("A: yes", self.said(sid)[-1])
        self.assertIn("showing the session", self.ts("continue", "t11"))  # not a second one
        self.assertEqual(self.deck.running_ids(), {DESK, sid})

    def test_it_has_what_task_session_asks_for(self):
        """A function the real part gets and this one lacks, or takes otherwise, fails here and not in the middle of a command."""
        real = module(f"{ROOT}/tools/sessions.py")
        self.assertGreater(len(used()), 30)
        for name in sorted(used()):
            with self.subTest(name):
                a, b = getattr(real, name), getattr(self.deck, name)
                if inspect.isfunction(a):
                    self.assertEqual([(p.kind, p.default) for p in inspect.signature(a).parameters.values()], [(p.kind, p.default) for p in inspect.signature(b).parameters.values()])

    def test_no_test_puts_a_stand_in_where_nothing_looks(self):
        """On `ts` itself, `running` was in its place before it moved. Now nothing calls it: the test would use the real one, or leave its stand-in to the next."""
        with open(f"{ROOT}/tools/sessions.py", encoding="utf-8") as f:
            names = {n.name for n in ast.parse(f.read()).body if isinstance(n, ast.FunctionDef)} | {"PROJECTS", "SESSIONS", "FOCUS"}
        name = "|".join(sorted(names - {"run", "records", "local_time"}))  # `task-session` has these under its own name too
        lost = re.compile(rf"""\bts\.(?:{name})\b(?=[^=\n(]*=[^=])|(?:setattr[(,]|\.object\()\s*(?:self\.)?ts, *"(?:{name})\"""")
        for file in sorted(os.listdir(HERE)):
            if file.endswith(".py"):
                with open(f"{HERE}/{file}", encoding="utf-8") as f:
                    self.assertEqual([line.strip() for line in f if lost.search(line)], [], file)

    def test_nor_on_a_command_that_moved(self):
        """A family in `commands/` calls its own functions by name, so a stand-in for one of them goes on the family (`ts.cmd_looks`), not on `ts`.
        One that `task-session` calls too is looked up in both places: there it goes on both (`paths.stand_in`)."""
        names, others = set(), set()
        for path in glob.glob(f"{ROOT}/commands/cmd_*.py"):
            with open(path, encoding="utf-8") as f:
                body = ast.parse(f.read())
            own, seen = {n.name for n in body.body if isinstance(n, ast.FunctionDef)}, [n for n in ast.walk(body) if isinstance(n, ast.Name)]
            inside = own & {n.id for n in seen} - {n.id for n in seen if isinstance(n.ctx, ast.Store)}  # `mail` is also the name of a list in `discuss`
            names |= inside
            others |= own - inside
        # who else calls: `task-session` by the name it imported, and anyone by `ts.NAME`
        trees = [ast.parse(task_session())]
        with open(f"{ROOT}/bin/task-session", encoding="utf-8") as f:
            main = ast.parse(f.read())
        outside = {n.attr for t in trees for n in ast.walk(t) if isinstance(n, ast.Attribute) and getattr(n.value, "id", "") == "ts"} | {
            n.id for n in ast.walk(main) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        both = names & outside
        others |= both  # so a stand-in on the family alone is missed too
        lost = re.compile(rf"""\bts\.(?:{"|".join(sorted(names))}) *=[^=]|(?:setattr[(,]|\.object\()\s*(?:self\.)?ts, *"(?:{"|".join(sorted(names))})\"""")
        self.assertTrue(lost.search('mock.patch.object(ts, "looks_told")'))
        self.assertTrue(lost.search('mock.patch.object(ts, "press_on_talk")'))
        # and the other way round: what a family doesn't call itself is looked up on `ts` by whoever does (`discuss`, by a press on the phone,
        # `commands/cmd_press.py`), so there the stand-in goes on `ts`
        name = "|".join(sorted(others))
        unseen = re.compile(rf"""\bcmd_\w+\.(?:{name}) *=[^=]|(?:setattr[(,]|\.object\()\s*(?:self\.)?ts\.cmd_\w+, *"(?:{name})\"""")
        self.assertTrue(unseen.search('mock.patch.object(ts.cmd_mail, "discuss")'))
        self.assertTrue(unseen.search('mock.patch.object(ts.cmd_say, "answer_claude", run)'))  # the family calls it, and `task-session` too
        for file in sorted(os.listdir(HERE)):
            if file.endswith(".py") and file != os.path.basename(__file__):
                with open(f"{HERE}/{file}", encoding="utf-8") as f:
                    self.assertEqual([line.strip() for line in f if lost.search(line) or unseen.search(line)], [], file)


if __name__ == "__main__":
    unittest.main()
