"""A question a session only wrote in its chat (core/chats.py, `task-session prompt`): made-up transcripts in a folder of their own, and a stand-in for `hc`."""
import contextlib
import io
import json
import os
import sys
import tempfile
import time
import unittest
import uuid
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import test_steps  # noqa: E402
from core import chats  # noqa: E402
from test_steps import ts  # noqa: E402
from tools import sessions  # noqa: E402

BIRD, SID = "zebrafinch", str(uuid.UUID(int=9))
SESSION = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "GI_PRIVATE", "CODEX_THREAD_ID", "GI_JOB")


class Rule(unittest.TestCase):
    def test_what_is_a_question(self):
        for text, asks in {
            "The bench is painted.\n\n**Shall I paint the chair too?**": "Shall I paint the chair too?",
            "Which one: the red or the blue?\nBoth dry in an hour.": "the red or the blue?",
            "Shall I go on?\n\n---\n> **Session: not done**: waits for an answer, or is it?": "Shall I go on?",
            "Done. Do you want the list?\n\n**Front desk, open**": "Do you want the list?",
            "Is it wet?\nI looked.\nIt is dry.": None,
            "It is at http://garden.example/?bench=1 now.": None,
            "All painted.": None, "": None, "Session: done": None,
        }.items():
            self.assertEqual(chats.question(text), asks, text)

    def test_the_same_question_again(self):
        self.assertTrue(chats.same("Shall I paint the chair too?", "Still open: shall I paint the **chair** too?"))
        self.assertFalse(chats.same("Shall I paint the chair too?", "Shall I paint the bench too?"))
        self.assertFalse(chats.same("Ok?", "Is it ok?"))


class Chat(test_steps.Base):
    def setUp(self):
        super().setUp()
        top = tempfile.TemporaryDirectory()
        self.addCleanup(top.cleanup)
        self.top = os.path.realpath(top.name)
        os.makedirs(f"{self.top}/p/garden")
        os.makedirs(f"{self.top}/s")
        with open(f"{self.top}/s/77.json", "w") as f:
            json.dump({"sessionId": SID, "pid": 77}, f)
        self.path, self.n, self.sent, self.cards = f"{self.top}/p/garden/{SID}.jsonl", 0, [], []
        self.term = {"address": "t9", "state": "live", "turn": 4, "created_ms": 5, "status_ms": (time.time() - 600) * 1000, "status": {"app": "claude-code", "state": "done"},
                     "labels": {}, "name": "bench", "foreground": {"pid": 77, "argv": ["claude"]}}
        self.meanwhile = lambda: None
        for what in (mock.patch.dict(os.environ), mock.patch.object(ts.typist, "panel", lambda: True), mock.patch.object(sessions, "SESSIONS", f"{self.top}/s"),
                     mock.patch.object(sessions, "PROJECTS", f"{self.top}/p"), mock.patch.object(ts, "open_questions", lambda: self.cards), mock.patch.object(ts, "app", self)):
            what.start()
            self.addCleanup(what.stop)
        for k in SESSION:
            os.environ.pop(k, None)

    # --- `hc`
    Stop = ts.app.Stop
    runs_claude = staticmethod(sessions.runs_claude)
    ending = staticmethod(sessions.ending)

    def terminal(self, address, wait=60):
        return json.loads(json.dumps(self.term))

    def screen(self, address):
        return "at rest"

    def quiet(self, address):
        self.meanwhile()

    def send_if(self, state, address, words):
        assert state == self.term["status"]["state"]
        self.sent.append((address, words))

    # --- its transcript
    def put(self, *records, end="\n"):
        with open(self.path, "a") as f:
            for r in records:
                self.n += 1
                f.write(json.dumps({"uuid": f"u{self.n}", **r}) + end)

    def says(self, text, stop="end_turn", **more):
        self.put({"type": "assistant", "message": {"id": f"m{self.n}", "stop_reason": stop, "content": [{"type": "text", "text": text}]}, **more})

    def told(self, text, **more):
        self.put({"type": "user", "message": {"content": text}, **more})

    def run_it(self, *words):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = ts.main(["prompt", "t9", *words])
            except (SystemExit, ts.Stop, self.Stop) as e:
                code = e
        return out.getvalue().strip() if code in (0, None) else f"{code} {err.getvalue()}"

    def seen(self):
        return json.loads(self.run_it())

    def test_a_question_is_a_card_with_a_line_to_type_and_no_answer_needed(self):
        self.told("Paint it")
        self.says("Painted.\n\nShall I paint the chair too?")
        got = self.seen()
        self.assertEqual((got["kind"], got["title"]), ("chat", "Shall I paint the chair too?"))
        self.assertEqual([b.get("id") for b in got["buttons"]["show"]], [None, "feedback", "enough", "go"])

    def test_not_before_two_minutes(self):
        self.says("Shall I?")
        self.term["status_ms"] = (time.time() - 30) * 1000
        got = self.seen()
        self.assertEqual(got["kind"], "later")
        self.assertTrue(85 <= got["in"] <= 91)

    def test_nothing_where_nothing_is_asked_or_the_turn_is_not_over(self):
        self.assertIsNone(self.seen())  # no transcript
        self.says("Shall I?", stop="tool_use")
        self.assertIsNone(self.seen())
        self.says("Shall I?")
        self.told([{"type": "tool_result", "content": "x"}])
        self.assertIsNone(self.seen())
        self.says("All dry.")
        self.assertIsNone(self.seen())

    def test_a_worker_asks_who_started_it(self):
        self.says("Shall I?")
        self.term["parent"] = "t1"
        self.assertIsNone(self.seen())
        self.term["labels"] = {ts.ROLE: "main"}
        self.assertEqual(self.seen()["kind"], "chat")

    def test_none_while_it_has_a_card(self):
        self.says("Shall I?")
        self.cards = [{"task": None, "card": {"by": SID}}]
        self.assertIsNone(self.seen())
        self.cards = [{"task": "x1", "card": {}}]
        self.assertEqual(self.seen()["kind"], "chat")
        self.term["labels"] = {"todoist": "x1"}
        self.assertIsNone(self.seen())

    def test_it_comes_back_only_if_the_owner_wrote_nothing_since(self):
        self.says("Shall I paint the chair too?")
        first = self.seen()
        self.told('<hc from="t3 bench" reach="hc send t3">The bench is dry</hc>')
        self.says("Noted. Still open: shall I paint the chair too?")
        self.term["turn"] = 5
        again = self.seen()
        self.assertNotEqual(again["is"], first["is"])
        self.assertIn(first["asked"][-1], again["asked"])  # put away once, it stays away
        self.told("Is the paint dry?")
        self.says("It is.\n\nShall I paint the chair too?")
        self.assertIsNone(self.seen())
        self.told("ok")
        self.says("Shall I water the roses instead?")
        self.assertEqual(self.seen()["title"], "Shall I water the roses instead?")

    def test_long_half_written_or_broken(self):
        with open(self.path, "w") as f:
            f.write(json.dumps({"type": "user", "message": {"content": "x" * 40_000_000}}) + "\n")
        self.says("Shall I?")
        with open(self.path, "a") as f:
            f.write('[1]\n{"type": "assistant", "message": 3}\n{"type": "user", "message": {"content": 7}}\n')
        began = time.monotonic()
        self.assertIsNotNone(sessions.ending(self.term))
        self.assertLess(time.monotonic() - began, 1)
        os.remove(self.path)
        self.says("Shall I?")
        with open(self.path, "a") as f:
            f.write('{"type": "system", "te')
        self.assertEqual(self.seen()["kind"], "chat")
        for broken in ("{", "[]", "{}", '{"sessionId": 4}'):
            with open(f"{self.top}/s/77.json", "w") as f:
                f.write(broken)
            self.assertIsNone(self.seen(), broken)

    def test_words_go_to_that_turn_only(self):
        self.says("Shall I?")
        known = self.seen()["is"]
        self.assertEqual(self.run_it("--is", known, "--text=-- yes, do"), "sent")
        self.assertEqual(self.sent, [("t9", "-- yes, do")])
        self.sent.clear()
        for change in (lambda: self.term.update(turn=5), lambda: self.term["status"].update(state="working"), lambda: self.term["status"].update(state="blocked"),
                       lambda: self.term.update(created_ms=6), lambda: self.says("Or shall I not?"), lambda: self.term["foreground"].update(argv=["zsh"]), lambda: self.term.update(state="finished")):
            was, size = json.dumps(self.term), os.path.getsize(self.path)
            self.meanwhile = change
            self.assertIn("nothing was sent", self.run_it("--is", known, "--text=yes"))
            self.meanwhile, self.term = lambda: None, json.loads(was)
            os.truncate(self.path, size)
        self.assertEqual(self.sent, [])

    def test_a_session_may_not(self):
        self.says("Shall I?")
        known = self.seen()["is"]
        with mock.patch.object(ts.typist, "panel", lambda: False):
            self.assertNotIn("Shall", self.run_it())
            self.run_it("--is", known, "--text=yes")
        self.assertEqual(self.sent, [])

    def test_an_error_gives_continue_at_once(self):
        self.told("Paint it")
        self.says("The line dropped.", stop="stop_sequence", isApiErrorMessage=True)
        self.assertIsNone(self.seen())  # idle after one: nothing is asked
        self.term.update(status={"app": "claude-code", "state": "error", "msg": "api"}, status_ms=time.time() * 1000)
        got = self.seen()
        self.assertEqual((got["kind"], got["text"], got["buttons"]["show"][0]["label"]), ("error", "The line dropped.", "Continue"))
        self.assertEqual(self.run_it("--is", got["is"], "--pick", "1"), "sent")
        self.assertEqual(self.sent, [("t9", "continue")])

    def test_no_word_of_it_is_kept_or_said(self):
        self.says(f"Shall I feed the {BIRD}?")
        known = self.seen()

        def refuses(state, address, words):
            raise self.Stop(f"hc failed: {words}")
        said = self.run_it("--is", known["is"], f"--text=no {BIRD}")
        with mock.patch.object(self, "send_if", refuses):
            said += self.run_it("--is", known["is"], f"--text=no {BIRD}")
        self.assertNotIn(BIRD, said + known["is"] + "".join(known["asked"]))
        for d, _, files in os.walk(ts.STATE):
            for f in files:
                with open(os.path.join(d, f), "rb") as h:
                    self.assertNotIn(BIRD.encode(), h.read(), f)


class Send(unittest.TestCase):
    def test_hc_is_given_only_the_states_it_knows(self):
        with mock.patch.object(sessions, "run") as run:
            for state in ("idle", "done", "error"):
                sessions.send_if(state, "t9", "yes")
        self.assertEqual([c.args[0] for c in run.call_args_list], [["hc", "send", "--if", "idle", "t9", "yes"], ["hc", "send", "t9", "yes"], ["hc", "send", "t9", "yes"]])


del test_steps.Base  # its own tests run in their own file

if __name__ == "__main__":
    unittest.main()
