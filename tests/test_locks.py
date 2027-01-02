"""What holds STATE/lock and for how long: real `task-session` runs side by side, with an `hc send`
that waits until the test lets it go."""
import importlib.machinery
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest

from paths import ROOT
import practice_lock

practice_lock.require()

ts = importlib.machinery.SourceFileLoader("ts", f"{ROOT}/bin/task-session").load_module()
A, MAIN = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
TASKS = [{"id": "t1", "title": "own session", "folder": None, "topics": [],
          "description": f"Continue: mac {A} /a\n\nQuestion: Which colour?\n\nQuestion: Which day?"},
         {"id": "t2", "title": "for the main one", "folder": None, "topics": [], "description": ""}]
# task-session with everything outside this Mac's STATE folder made up; a send waits for the file `go`
DRIVER = f"""
import importlib.machinery, json, os, sys, time
ts = importlib.machinery.SourceFileLoader("ts", {f"{ROOT}/bin/task-session"!r}).load_module()
d = os.environ["MADE_UP"]
def run(argv, timeout=60):
    if argv[:2] == ["hc", "send"]:
        with open(d + "/sent", "a") as f:
            f.write(json.dumps(argv[2:4]) + "\\n")
        end = time.time() + 20
        while not os.path.exists(d + "/go") and time.time() < end:
            time.sleep(0.02)
        if os.path.exists(d + "/fail"):
            raise ts.Stop("send failed")
    return ""
TASKS = {TASKS!r}
ts.VAULT, ts.app.run = d + "/vault", run
ts.task = lambda tid: next(t for t in TASKS if t["id"] == tid)
ts.open_tasks = lambda every=False: TASKS
ts.app.running = lambda sid: (True, {{"address": "main" if sid == {MAIN!r} else "own", "status": {{"state": "working"}}}})
ts.app.show = lambda terminal: None
ts.app.terminals = lambda wait=None: []
ts.hermes = lambda *a: None
for where in (ts, ts.cmd_projects): where.project_notes = lambda: []
def new_tab(name, folder, argv, focus=True):
    with open(d + "/tabs", "a") as f:
        f.write(json.dumps(argv[-1]) + "\\n")
    return "new"
ts.app.new_tab, ts.folder_for = new_tab, lambda t: d
sys.exit(ts.main(sys.argv[1:]))
"""


class Sends(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.d = d.name
        os.makedirs(f"{self.d}/vault")
        self.env = {**os.environ, "MADE_UP": self.d, "TASK_SESSION_STATE": f"{self.d}/state", "PYTHONPATH": f"{ROOT}/tests"}
        self.env.pop("CLAUDE_CODE_SESSION_ID", None)
        self.procs = []
        self.addCleanup(lambda: [p.kill() for p in self.procs if p.poll() is None])
        self.save({"main": MAIN, "in_main": [], "answers": {"t1": ["Q: first\nA: one"]}})

    def save(self, state):
        os.makedirs(f"{self.d}/state", exist_ok=True)
        with open(f"{self.d}/state/state.json", "w") as f:
            json.dump(state, f)

    def state(self):
        with open(f"{self.d}/state/state.json") as f:
            return json.load(f)

    def start(self, *argv):
        p = subprocess.Popen([sys.executable, "-c", DRIVER, *argv], env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.procs.append(p)
        return p

    def end(self, p, seconds=8):
        out, err = p.communicate(timeout=seconds)
        return p.returncode, out + err

    def sent(self):
        try:
            with open(f"{self.d}/sent") as f:
                return [json.loads(line) for line in f]
        except FileNotFoundError:
            return []

    def until(self, what, seconds=8):
        end = time.time() + seconds
        while not what():
            self.assertLess(time.time(), end, "never happened")
            time.sleep(0.02)

    def go(self):
        open(f"{self.d}/go", "w").close()

    def held(self):
        """What still waits for the task's session. An old `answers` counts until a command took it in."""
        ts.STATE = f"{self.d}/state"
        ts.BOOKS.clear()
        return self.state().get("answers", {}).get("t1") or [f"Q: {m['about']}\nA: {m['text']}" for m in ts.held_for("t1")]

    def test_a_send_in_progress_holds_up_no_other_button(self):
        first = self.start("continue", "t1")
        self.until(self.sent)
        code, said = self.end(self.start("snooze", "e:m2", "day"), 5)
        self.assertEqual(code, 0, said)
        self.go()
        self.assertEqual(self.end(first)[0], 0)
        self.assertIn("e:m2", self.state()["snoozed"])  # and the send didn't write the old state back over it
        self.assertEqual(self.held(), [])

    def test_a_double_click_sends_a_held_answer_once(self):
        first = self.start("continue", "t1")
        self.until(self.sent)
        second = self.start("continue", "t1")
        code, said = self.end(second, 5)
        self.assertEqual((code, "already" in said), (0, True), said)
        self.go()
        self.end(first)
        self.assertEqual((len(self.sent()), self.held()), (1, []))

    def test_an_answer_given_while_one_is_being_sent_is_neither_lost_nor_sent_twice(self):
        code, said = self.end(self.start("ask", "t1", "Which day?"))
        self.assertEqual(code, 0, said)
        key = said.split("asked as ")[1].split(";")[0]
        first = self.start("continue", "t1")
        self.until(self.sent)
        second = self.start("answer", key, "Friday")
        self.until(lambda: any("Friday" in a for a in self.held()))
        self.go()
        self.assertEqual((self.end(first)[0], self.end(second)[0]), (0, 0))
        words = "".join(text for _, text in self.sent())
        self.assertEqual((words.count("A: one"), words.count("A: Friday"), self.held()), (1, 1, []))

    def test_an_answer_whose_send_fails_stays_held(self):
        open(f"{self.d}/fail", "w").close()
        self.go()
        self.assertEqual(self.end(self.start("continue", "t1"))[0], 1)
        self.assertEqual(self.held(), ["Q: first\nA: one"])

    def test_a_task_opened_while_its_answer_is_typed_into_the_main_session_does_not_get_it_too(self):
        for command in ("open", "unattended"):
            with self.subTest(command):
                for name in ("sent", "tabs", "go"):
                    if os.path.exists(f"{self.d}/{name}"):
                        os.remove(f"{self.d}/{name}")
                self.save({"main": MAIN, "in_main": ["t2"], "answers": {"t2": ["Q: first\nA: one"]}})
                first = self.start("continue", "t2")
                self.until(self.sent)
                second = self.start(command, "t2")
                time.sleep(1)
                self.go()
                self.assertEqual(self.end(first)[0], 0)
                code, said = self.end(second)
                self.assertEqual(code, 0, said)
                with open(f"{self.d}/tabs") as f:
                    opened = f.read()
                self.assertEqual(("".join(text for _, text in self.sent()).count("A: one"), opened.count("A: one")), (1, 0))
                self.assertEqual(self.state()["in_main"], [])

    def test_a_double_click_on_start_sends_the_task_once(self):
        first = self.start("start", "t2")
        self.until(self.sent)
        second = self.start("start", "t2")
        self.assertIn("already at it", self.end(second)[1])  # it doesn't wait for the first, which is still sending
        self.go()
        self.end(first)
        self.assertEqual((len(self.sent()), self.state()["in_main"]), (1, ["t2"]))

    def test_two_things_said_to_one_session_go_one_after_the_other_and_the_same_thing_once(self):
        first = self.start("talk-task", "t1", "why?")
        self.until(self.sent)
        again, other = self.start("talk-task", "t1", "why?"), self.start("talk-task", "t1", "when?")
        code, said = self.end(again, 5)
        self.assertEqual((code, "already" in said), (0, True), said)
        time.sleep(0.5)
        self.assertEqual(len(self.sent()), 1)  # "when?" waits its turn: two sends at once would mix in the terminal
        self.go()
        self.assertEqual((self.end(first)[0], self.end(other)[0]), (0, 0))
        self.assertEqual(len(self.sent()), 2)


if __name__ == "__main__":
    unittest.main()
