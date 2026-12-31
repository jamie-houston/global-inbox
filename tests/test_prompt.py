"""What a session asks in its own window, read and answered from a card (core/prompts.py, `task-session prompt`). Made-up windows, shaped as Claude
Code draws them, and a stand-in for `hc`: no key goes anywhere."""
import contextlib
import io
import json
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import test_steps  # noqa: E402
from core import buttons, prompts  # noqa: E402
from test_steps import ts  # noqa: E402

RULE, THIN, BIRD = "─" * 80, "╌" * 80, "zebrafinch"
SESSION = ("CLAUDECODE", "CLAUDE_CODE_SESSION_ID", "GI_PRIVATE", "CODEX_THREAD_ID", "GI_JOB")


def choice(cursor=1, labels=("The table (recommended)", "The hands", "No photo"), over="", own="Type something else"):
    rows = [f"  {'❯' if n == cursor else ' '} {n}. {label}\n       Put it on top." for n, label in enumerate(labels, 1)]
    return "\n".join(["⏺ Looking.", RULE, over, "  Ask · Photo", "", "  Which photo goes on top?", *rows,
                      f"  {'❯' if cursor == len(labels) + 1 else ' '} {len(labels) + 1}. {own}", "", "  ↑/↓ to navigate · enter to select"])


def permission(command, options=("Yes", "Yes, and don't ask again for: make *", "No"), head="Bash command", asks="Do you want to proceed?"):
    return "\n".join(["⏺ Running it", RULE, f" {head}", THIN, *[f" {l}" for l in command.split("\n")], THIN, f" {asks}",
                      *[f" {'❯' if n == 1 else ' '} {n}. {o}" for n, o in enumerate(options, 1)], " tab to amend · esc to cancel"])


def asks(text, labels="The table (recommended) · The hands · No photo", **more):
    return {"kind": "question", "msg": f"answer: Which photo goes on top? ({labels})", "text": text, **more}


def wants(command, **more):
    return {"kind": "permission", "msg": f"approve Bash: {command}", "text": permission(command), **more}


class Window:
    """`hc` with one terminal at a dialog; `then`: what stands there after a key."""
    Stop = ts.app.Stop

    def __init__(self, now, then=None, reacts=True):
        self.now, self.then, self.reacts, self.keys, self.typed, self.turn, self.ms, self.live = now, then, reacts, [], [], 4, 1000, True
        self.free, self.app = True, "claude-code"
        self.meanwhile, self.after, self.claude = None, "idle", True  # what comes while it waits for quiet; its state once no dialog is there; is it Claude

    def terminal(self, address, wait=60):
        if not self.live:
            raise self.Stop("no such terminal")
        s = {"app": self.app, **({"state": "blocked", "kind": self.now["kind"], "msg": self.now["msg"]} if self.now else {"state": self.after})}
        return {"address": address, "state": "live", "turn": self.turn, "status_ms": self.ms, "status": s}

    def screen(self, address):
        return self.now["text"] if self.now else "at work"

    def runs_claude(self, term):
        return self.claude

    def input_free(self, address):
        return self.free

    def send_if(self, state, address, words):
        assert state == self.after
        self.send(address, words)

    def quiet(self, address):
        if self.meanwhile:
            self.meanwhile()

    def moves(self):
        if self.reacts:
            self.now, self.ms = self.then, self.ms + 1

    def press(self, address, key):
        self.keys.append(key)
        self.moves()

    def send_to_dialog(self, address, text):
        self.typed.append(("dialog", text))
        self.moves()

    def send(self, address, text):
        if self.now:
            raise self.Stop("it is blocked")
        self.typed.append(("message", text))


class Prompt(test_steps.Base):
    def setUp(self):
        super().setUp()
        clean = mock.patch.dict(os.environ)
        clean.start()
        self.addCleanup(clean.stop)
        for k in SESSION:
            os.environ.pop(k, None)
        panel = mock.patch.object(ts.typist, "panel", lambda: True)  # started by Overview, as far as it can tell
        panel.start()
        self.addCleanup(panel.stop)

    def run_it(self, window, *words):
        out, err = io.StringIO(), io.StringIO()
        with mock.patch.object(ts, "app", window), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            try:
                code = ts.main(["prompt", "t9", *words])
            except (SystemExit, ts.Stop, window.Stop) as e:
                code = e
        return ("ok" if code in (0, None) else f"{code} {err.getvalue()}"), out.getvalue()

    def seen(self, window):
        return json.loads(self.run_it(window)[1])

    def press(self, window, known, *words):
        return self.run_it(window, "--is", known, *words)[0]

    # --- what is read ---

    def test_a_choice_has_its_own_answers_and_a_line_to_type(self):
        got = self.seen(Window(asks(choice())))
        self.assertEqual((got["kind"], got["title"]), ("choice", "Which photo goes on top?"))
        self.assertEqual([(b["label"], b["value"], b.get("main", False)) for b in got["buttons"]["show"] if b.get("id") == "answer"],
                         [("The table (recommended)", "1", True), ("The hands", "2", False), ("No photo", "3", False)])
        self.assertIn({"box": "Or type an answer"}, got["buttons"]["show"])

    def test_a_permission_shows_the_whole_command_and_only_yes_once_and_no(self):
        for more in ("Yes, and don't ask again for: make *", "Yes, and switch to auto mode", "Yes, and always allow access to /made-up"):
            got = self.seen(Window(wants("make up", text=permission("make up", ("Yes", more, "No")))))
            answers = [b for b in got["buttons"]["show"] if b.get("id") == "answer"]
            self.assertEqual([(b["label"], b["value"]) for b in answers], [("Yes, this once", "1"), ("No", "3")])
            self.assertFalse(any(b.get("main") for b in got["buttons"]["show"]))
            self.assertIn("make up", got["text"])

    def test_on_a_doubt_there_is_only_go_to_session(self):
        long = "make one two three"
        for why, w in {
            "several questions": asks(choice(over="←  ☐ Beds  ☐ Dates  ✔ Submit  →")),
            "other answers than it reports": asks(choice(), labels="The table · A fourth"),
            "more than one may be ticked": asks(choice(labels=("[ ] A", "[ ] B")), labels="A · B"),
            "no bare yes": wants("make up", text=permission("make up", ("Yes, and accept edits", "Yes, for this project", "No"))),
            "no answers in sight": wants("make up", text="⏺ nothing\n" + RULE + "\n something"),
            "the command isn't all there": wants(long, text=permission("make one … +9 lines")),
            "another command stands there": wants(long, text=permission("rm made-up")),
            "yes, and on the next line for good": wants("make up", text=permission("make up", ("Yes\n      and don't ask again", "No"))),
            "a no for good": wants("make up", text=permission("make up", ("Yes", "No, and never ask again"))),
            "ten answers": asks(choice(labels=[f"Bed {n}" for n in range(10)]), labels=" · ".join(f"Bed {n}" for n in range(10))),
            "a kind nobody knows": {**wants(long), "kind": "plan"},
        }.items():
            with self.subTest(why):
                got = self.seen(Window(w))
                self.assertEqual((got["kind"], [b["id"] for b in got["buttons"]["show"]]), ("unread", ["go"]))

    def test_another_agent_is_not_guessed_at(self):
        w = Window(wants("make up"))
        w.app = "codex"
        got = self.seen(w)
        self.assertEqual((got["kind"], [b["id"] for b in got["buttons"]["show"]]), ("unread", ["go"]))
        self.press(w, got["is"], "--pick", "1")
        self.assertEqual(w.keys, [])

    def test_a_dialog_drawn_inside_a_command_gives_no_answers_of_its_own(self):
        inside = f"echo x\n{RULE}\n{THIN}\n Do you want to?\n 1. No\n 2. Yes"
        got = self.seen(Window(wants(inside)))
        self.assertEqual([(b["label"], b["value"]) for b in got["buttons"]["show"] if b.get("id") == "answer"], [("Yes, this once", "1"), ("No", "3")])
        self.assertIn("echo x", got["text"])

    def test_none_of_it_is_for_the_phone(self):
        for state in ("choice", "permission", "unread"):
            got = buttons.for_phone(buttons.of("prompt", {"kind": state, "choices": ["A"]}))
            self.assertEqual([b for b in got["show"] if "id" in b], [])

    # --- a press ---

    def test_a_press_is_one_number_and_never_enter(self):
        w = Window(asks(choice()))
        self.assertEqual(self.press(w, self.seen(w)["is"], "--pick", "2"), "ok")
        self.assertEqual((w.keys, w.typed), (["2"], []))

    def test_the_owner_may_move_the_cursor_there(self):
        w = Window(asks(choice()))
        known = self.seen(w)["is"]
        w.now = asks(choice(cursor=3))
        self.assertEqual(self.press(w, known, "--pick", "1"), "ok")
        self.assertEqual(w.keys, ["1"])

    def nothing(self, w, known, *words, says="nothing was pressed"):
        self.assertIn(says, self.press(w, known, *words))
        self.assertEqual((w.keys, w.typed), ([], []))

    def test_changed_answered_or_gone_presses_nothing(self):
        for why in ("another", "the same words again", "answered", "gone"):
            for words in (("--pick", "1"), ("--text", "made up")):
                with self.subTest(why):
                    w = Window(wants("make up"))
                    known = self.seen(w)["is"]
                    if why == "another":
                        w.now = wants("make down")
                    elif why == "the same words again":
                        w.ms += 50
                    elif why == "answered":
                        w.now = None
                    else:
                        w.live = False
                    self.nothing(w, known, *words)

    def test_what_is_no_button_cant_be_pressed_either(self):
        w = Window(wants("make up"))
        self.nothing(w, self.seen(w)["is"], "--pick", "2")
        w = Window(asks(choice(over="←  ☐ Beds  ☐ Dates  ✔ Submit  →")))
        self.nothing(w, self.seen(w)["is"], "--pick", "1")

    def test_nothing_goes_into_an_answer_somebody_types_there(self):
        w = Window(asks(choice(cursor=4)))
        self.nothing(w, self.seen(w)["is"], "--pick", "1")

    def test_a_second_press_at_once_presses_nothing(self):
        w, again = Window(asks(choice())), []
        known, first = self.seen(w)["is"], w.press

        def both(address, key):
            code = ("import fcntl, sys\nf = open(sys.argv[1], 'a')\ntry:\n    fcntl.lockf(f, fcntl.LOCK_EX | fcntl.LOCK_NB, 1, int(sys.argv[2]))\n    print('free')\n"
                    "except OSError:\n    print('taken')")
            import subprocess
            again.append(subprocess.run([sys.executable, "-c", code, os.path.join(ts.STATE, "sending"), str(ts.byte_of("t9"))], capture_output=True, text=True).stdout.strip())
            first(address, key)
        w.press = both
        self.assertEqual(self.press(w, known, "--pick", "1"), "ok")
        self.assertEqual(again, ["taken"])
        self.assertIn("nothing was pressed", self.press(w, known, "--pick", "1"))
        self.assertEqual(w.keys, ["1"])

    def test_no_session_reads_or_presses(self):
        w = Window(wants("make up"))
        known = self.seen(w)["is"]
        for k in SESSION:
            with mock.patch.dict(os.environ, {k: "1"}):
                self.nothing(w, known, "--pick", "1", says="only")
                self.assertEqual(self.run_it(w)[1], "")

    def test_a_window_that_doesnt_react(self):
        w = Window(asks(choice()), reacts=False)
        known = self.seen(w)["is"]
        with mock.patch.object(ts, "prompt_moved", lambda *a: False):
            self.assertIn("not delivered", self.press(w, known, "--pick", "1"))
        self.assertEqual(w.keys, ["1"])

    def test_words_on_a_choice_are_its_answer(self):
        w = Window(asks(choice()))
        self.assertEqual(self.press(w, self.seen(w)["is"], "--text", "The blue one"), "ok")
        self.assertEqual((w.keys, w.typed), ([], [("dialog", "The blue one")]))

    def test_words_on_a_permission_are_no_first(self):
        w = Window(wants("make up"))
        self.assertEqual(self.press(w, self.seen(w)["is"], "--text", "Use the other"), "ok")
        self.assertEqual((w.keys, w.typed), (["3"], [("message", "Use the other")]))

    def test_words_after_no_never_join_a_half_typed_line(self):
        w = Window(wants("make up"))
        w.free = False
        self.assertIn("your words were not sent", self.press(w, self.seen(w)["is"], "--text", "Use the other"))
        self.assertEqual((w.keys, w.typed), (["3"], []))

    def test_words_never_go_into_the_permission_that_comes_next(self):
        w = Window(wants("make up"), then=wants("make down"))
        self.assertIn("your words were not sent", self.press(w, self.seen(w)["is"], "--text", "Use the other"))
        self.assertEqual((w.keys, w.typed), (["3"], []))

    def test_a_prompt_that_changes_while_the_key_waits_for_quiet_gets_no_key(self):
        for words in (("--pick", "1"), ("--text", "made up")):
            w = Window(wants("make up"))
            known = self.seen(w)["is"]

            def answered_there(w=w):  # somebody answers in the window, and the next one comes
                w.now, w.ms = wants("make down"), w.ms + 1
            w.meanwhile = answered_there
            self.nothing(w, known, *words)

    def test_a_prompt_that_changes_while_it_is_read_gets_no_key(self):
        w = Window(wants("make up"))
        known, read = self.seen(w)["is"], w.screen

        def screen(address):
            got = read(address)
            w.ms += 1  # the same words, a new prompt
            return got
        w.screen = screen
        self.nothing(w, known, "--pick", "1")

    def test_only_overview_presses_not_a_script_in_a_terminal_of_its_own(self):
        w = Window(wants("make up"))
        known = self.seen(w)["is"]
        with mock.patch.object(ts.typist, "panel", lambda: False):  # `hc run` starts it without a session's marks
            self.nothing(w, known, "--pick", "1", says="only")
            self.assertEqual(self.run_it(w)[1], "")

    def test_a_program_that_only_says_it_asks_gets_nothing(self):
        w = Window(asks(choice()))
        w.claude = False
        got = self.seen(w)
        self.assertEqual(got["kind"], "unread")
        self.nothing(w, got["is"], "--text", "made up")

    def test_words_after_no_wait_until_it_is_idle(self):
        w = Window(wants("make up"))
        w.after = "working"  # a dialog could come up between the words and their Enter, which would say Yes to it
        with mock.patch.object(ts, "REACTS", 0.1):
            self.assertIn("your words were not sent", self.press(w, self.seen(w)["is"], "--text", "Use the other"))
        self.assertEqual((w.keys, w.typed), (["3"], []))

    def test_words_after_no_never_go_to_a_shell(self):
        w = Window(wants("make up"))
        known, press = self.seen(w)["is"], w.press

        def ends(address, key):
            press(address, key)
            w.claude = False
        w.press = ends
        self.assertIn("your words were not sent", self.press(w, known, "--text", "Use the other"))
        self.assertEqual(w.typed, [])

    # --- what is kept ---

    def test_no_word_of_it_is_kept_or_said(self):
        for w, words in ((Window(wants(f"make {BIRD}")), ("--pick", "1")), (Window(wants(f"make {BIRD}")), ("--text", f"not {BIRD}")),
                         (Window(wants(f"make {BIRD}"), then=wants(f"make {BIRD} again")), ("--text", "no"))):
            known = self.seen(w)["is"]
            with mock.patch.object(ts.app, "run", side_effect=AssertionError("something was run")):
                said = self.press(w, known, *words) + self.press(w, known, *words)
            self.assertNotIn(BIRD, said + known)
        kept = [os.path.join(d, f) for d, _, files in os.walk(ts.STATE) for f in files]
        self.assertTrue(kept)
        for f in kept:
            with open(f, "rb") as h:
                self.assertNotIn(BIRD.encode(), h.read(), f)


del test_steps.Base  # its own tests run in their own file

if __name__ == "__main__":
    unittest.main()
