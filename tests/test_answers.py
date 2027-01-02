"""Who hears an answer: the session that asked, a task's own, or the front desk; what waits, what is told again
after a crash, and the way back to held answers in state.json. Made-up sessions in throwaway folders."""
import contextlib
import io
import datetime
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import unittest.mock

from paths import PARTS, own, ROOT
import practice_lock

practice_lock.require()
from test_said import Cut, load

WORKER, OTHER, OWN, DESK, OLD_DESK = (f"{str(n) * 8}-1111-1111-1111-111111111111" for n in range(1, 6))
NAMES = {WORKER: "worker", OTHER: "other", OWN: "own", DESK: "desk", OLD_DESK: "olddesk"}
SECRET = "zebrasecret"


class Scene(unittest.TestCase):
    def setUp(self):
        self.top = os.path.realpath(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.top)
        was = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(was)))
        for k in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "GI_JOB", "GI_STATE", "GI_PRIVATE", "HC_TERMINAL_ID"):
            os.environ.pop(k, None)
        self.vault = f"{self.top}/vault"
        self.put(f"{self.vault}/areas/home/paint/paint.md", "---\ntype: project\narea: home\nstatus: active\ntodoist-label: paint\n---\n")
        self.put(f"{self.vault}/areas/home/paint/paint inbox.md", own("## FOR JORDY\n\n## FROM JORDY\n"))
        self.put(f"{self.vault}/areas/home/paint/07-x.md", "The plan\n" + PARTS)
        self.tasks = [{"id": f"t{n}", "title": f"Task {n}", "description": "Note", "topics": [], "folder": None, "project": None} for n in (11, 12, 13)]
        self.tasks[0]["description"] = f"Continue: mac {OWN} /x"
        self.sent, self.tabs, self.up, self.trouble = [], [], {}, None
        self.ts = self.ready(load("answers_new", ROOT))
        self.ts.save({"main": DESK, "in_main": ["t13"]})
        started = {"guard": True, "started": "2026-01-01T00:00:00+0000"}
        self.put(f"{self.top}/state/sessions.json", json.dumps({**{s: {**started, "role": "impl"} for s in (WORKER, OTHER, OWN)}, **{s: {**started, "role": "desk"} for s in (DESK, OLD_DESK)}}))
        self.ts.save_cache({**self.ts.load_cache(), "tasks": {"at": time.time(), "columns": {"todo": self.tasks, "done": []}}})  # Overview reads the list once a minute
        self.open(DESK)

    def put(self, path, text):
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(text)
        os.utime(path, (time.time() - 600,) * 2)

    def ready(self, m):
        """A version of `task-session` that knows only this scene."""
        app = getattr(m, "app", m)  # An older version has all of it in one file
        m.VAULT, m.STATE, app.SESSIONS, app.PROJECTS, m.STARTING = self.vault, f"{self.top}/state", f"{self.top}/sessions", f"{self.top}/projects", 0
        m.HELD.clear()
        m.BOOKS.clear()
        m.tell_beside = lambda ids: None  # no process of its own: it would look at another state, and Python warns of one that is still running
        app.run, app.alive, m.hermes, app.show = self.run_, lambda pid: True, self.hermes, lambda terminal: None
        app.terminals = lambda wait=None: [{"address": NAMES[s], "foreground": {"pid": list(NAMES).index(s)}, "status": {"state": state}, "labels": {}, "argv": [], "created_ms": 0} for s, state in self.up.items()]
        app.new_tab = lambda name, folder, argv, focus=True: self.tabs.append(argv[-1]) or "new"
        return m

    def run_(self, argv, timeout=60):
        if argv[:2] == ["hc", "send"]:
            if self.trouble == "before":
                raise Cut
            if self.trouble == "typed line":
                raise self.ts.Stop("hc: there is an unsent line in it")
            self.sent.append(tuple(argv[2:4]))
            if self.trouble == "after":
                raise Cut
        return ""

    def hermes(self, script, *args, **_):
        if script == "what-now.py":
            return json.dumps({"columns": {"todo": self.tasks, "done": []}})
        t = next(t for t in self.tasks if t["id"] == args[1])
        if "--append" in args:
            t["description"] += f"\n\n{args[3]}"
        return ""

    def open(self, sid, state="idle"):
        self.up[sid] = state
        self.put(f"{self.top}/sessions/{sid}.json", json.dumps({"pid": list(NAMES).index(sid), "sessionId": sid}))

    def close(self, sid):
        self.up.pop(sid, None)
        with contextlib.suppress(FileNotFoundError):
            os.remove(f"{self.top}/sessions/{sid}.json")

    def cmd(self, *args, by=None, ok=True):
        """A command as it is typed, in the session `by` or by Jordy."""
        out, err = io.StringIO(), io.StringIO()
        with unittest.mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": by} if by else {}), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.ts.main(list(args))
        if ok:
            self.assertEqual((code, err.getvalue()), (0, ""), args)
        return out.getvalue() + err.getvalue()

    def ask(self, by, where="paint", words="Red?", *more):
        return self.cmd("ask", where, words, *(() if "--looked" in more else ("--looked", "the notes")), *more, by=by).split(" as ")[1].split(";")[0]

    def cut(self, when, *args):
        self.trouble = when
        with self.assertRaises(Cut):
            self.cmd(*args)
        self.trouble = None
        self.ts.HELD.clear()
        self.ts.BOOKS.clear()

    def said_after(self, sid, words):
        """Its transcript: what was typed last, and what it said then."""
        rows = ({"type": "user", "message": {"content": "Begin"}}, {"type": "user", "message": {"content": self.sent[-1][1]}}, {"type": "assistant", "message": {"stop_reason": "end_turn", "content": [{"type": "text", "text": words}]}})
        self.put(f"{self.top}/projects/p/{sid}.jsonl", "".join(json.dumps(r) + "\n" for r in rows))

    def desk_hears(self):
        return self.cmd("answers", by=DESK)

    def ids(self):
        return self.cmd("answers", "--ids", by=DESK).split()


class WhoHears(Scene):
    def test_the_session_that_asked_about_a_project_carries_on(self):
        self.open(WORKER)
        self.open(OTHER)
        self.assertIn("Sent to the session that asked", self.cmd("answer", self.ask(WORKER), "dark red"))
        (to, words), = self.sent
        self.assertEqual((to, words), ("worker", own("Jordy answered:\nQ: Red?\nA: dark red\nCarry on.")))
        self.assertEqual(self.ids(), [])
        self.assertNotIn("dark red", self.cmd("answers", "paint"))
        m, = self.ts.messages()["messages"]
        self.assertEqual(m["session"]["id"], WORKER)

    def test_the_desk_hears_of_an_answer_pressed_on_a_screen_that_another_session_has(self):
        self.open(WORKER)
        self.cmd("answer", self.ask(WORKER), "dark red")  # Overview or the phone: no session
        self.cmd("answer", self.ask(WORKER, "paint", "Blue?"), "no", by=DESK)  # the desk saved it from its chat: it knows
        self.cmd("answer", self.ask(DESK, "paint", "Green?"), "yes")  # the desk's own waits for it, as before
        passed = self.cmd("answers", "--passed", by=DESK).splitlines()
        self.assertEqual([line.split("\t")[1] for line in passed], ['"Red?" → dark red'])
        self.assertEqual(len(self.ids()), 1)

    def test_it_also_hears_of_a_task_that_has_no_session(self):
        self.open(WORKER)
        self.cmd("answer", self.ask(WORKER, "t12"), "dark red")
        self.assertEqual([to for to, _ in self.sent], ["worker"])

    def test_a_tasks_own_session_hears_it_whoever_asked(self):
        self.open(WORKER)
        self.open(OWN)
        self.cmd("answer", self.ask(WORKER, "t11"), "dark red")
        self.assertEqual([to for to, _ in self.sent], ["own"])

    def test_nobody_is_told_of_a_plan_by_itself(self):
        self.open(WORKER)
        for words in ("Approved", "Change: smaller"):
            key = self.ask(WORKER, "paint", "Plan 7", "--plan", "--summary", "One", "--file", "07-x")
            self.cmd("answer", key, words)
            self.assertIn(f"→ {words}", self.desk_hears())
            self.assertIn(f"→ {words}", self.cmd("answers", "paint"))
            self.assertRegex(self.cmd("answers", "paint"), r"- .*, asked \w{3} \d+, \d+:\d\d, answered \w{3} \d+, \d+:\d\d\n")
        self.assertEqual((self.sent, len(self.ids())), ([], 2))

    def test_the_desks_own_card_waits_for_it_and_nothing_is_typed(self):
        """The desk was open and idle, and nobody told it."""
        for state in ("idle", "working"):
            self.open(DESK, state)
            key = self.ask(DESK)
            self.assertIn("front desk", self.cmd("answer", key, "It works"))
            self.assertEqual((self.sent, self.tabs, len(self.ids())), ([], [], 1))
            self.assertIn("→ It works", self.desk_hears())
            self.assertIn("1 dealt with", self.cmd("took", key, "--nothing-decided", by=DESK))
            self.assertEqual(self.ids(), [])

    def test_a_desk_that_was_replaced_since_is_not_told_the_new_one_is(self):
        for still_open in (False, True):  # `handover` leaves the old one open if it is busy
            key = self.ask(OLD_DESK, "paint", f"Red {still_open}?")
            if still_open:
                self.open(OLD_DESK)
            self.cmd("answer", key, "It works")
            self.assertEqual(self.sent, [])
            self.assertIn(f"Red {still_open}?", self.desk_hears())

    def test_a_task_the_desk_has_waits_for_it_and_go_to_session_hands_it_over(self):
        self.assertIn("Go to session", self.cmd("answer", self.ask(WORKER, "t13"), "dark red"))
        self.assertEqual((self.sent, len(self.ids())), ([], 1))
        self.cmd("continue", "t13")
        self.assertEqual([(to, words.count("A: dark red")) for to, words in self.sent], [("desk", 1)])
        self.assertEqual(self.ids(), [])
        self.cmd("continue", "t13")
        self.assertEqual(len(self.sent), 1)

    def test_what_the_desk_took_isnt_handed_over_as_well(self):
        key = self.ask(WORKER, "t13")
        self.cmd("answer", key, "dark red")
        self.cmd("took", key, "--nothing-decided", by=DESK)
        self.cmd("continue", "t13")
        self.assertEqual(self.sent, [])

    def test_a_closed_one_a_dialog_and_a_half_typed_line_get_nothing(self):
        for n, how in enumerate(("closed", "blocked", "typed line")):
            for where, sid in (("paint", WORKER), ("t11", OWN)):
                with self.subTest(how, where=where):
                    self.sent.clear()
                    self.open(sid, "blocked" if how == "blocked" else "idle")
                    key = self.ask(WORKER, where, f"Red {n}?")
                    if how == "closed":
                        self.close(sid)
                    self.trouble = how if how == "typed line" else None
                    self.cmd("answer", key, f"dark {where} {n}")
                    self.trouble = None
                    self.assertEqual(self.sent, [])
                    self.assertEqual(self.desk_hears().count(f"→ dark {where} {n}"), 1 if where == "paint" else 0)  # A task's own session gets it with `continue`
        self.close(OWN)
        self.cmd("continue", "t11")
        self.assertEqual([self.tabs[-1].count(f"A: dark t11 {n}") for n in range(3)], [1, 1, 1])
        self.cmd("continue", "t11")
        self.assertNotIn("A: dark", self.tabs[-1])

    def test_the_next_answer_takes_along_what_couldnt_be_typed(self):
        self.open(WORKER, "blocked")
        first, second = self.ask(WORKER, "paint", "Red?"), self.ask(WORKER, "paint", "Big?")
        plan, others = self.ask(WORKER, "paint", "Plan 7", "--plan", "--summary", "One", "--file", "07-x"), self.ask(OTHER, "paint", "Door?")
        for key, words in ((first, "dark red"), (plan, "Approved"), (others, "blue")):
            self.cmd("answer", key, words)
        self.open(WORKER)
        self.cmd("answer", second, "very big")
        (to, words), = self.sent
        self.assertEqual((to, words), ("worker", own("Jordy answered:\nQ: Red?\nA: dark red\nQ: Big?\nA: very big\nCarry on.")))
        self.assertEqual(len(self.ids()), 2)

    def test_a_session_that_saves_the_answer_to_its_own_card_isnt_told_it(self):
        self.open(WORKER, "working")
        self.cmd("answer", self.ask(WORKER), "dark red", by=WORKER)
        self.assertEqual((self.sent, len(self.ids())), ([], 1))

    def test_a_task_session_that_saves_the_answer_to_its_own_card_is_typed_nothing(self):
        for sid, task in ((OWN, "t11"), (DESK, "t13")):
            with self.subTest(task):
                self.open(sid)
                key = self.ask(sid, task, f"Red {task}?")
                self.assertIn(f"task-session took {key}", self.cmd("answer", key, f"dark {task}", by=sid))
                self.cmd("continue", task)
                self.assertEqual([w for _, w in self.sent if f"dark {task}" in w], [])
                self.assertIn(f"→ dark {task}", self.ts.task_text(next(t for t in self.tasks if t["id"] == task)))

    def test_the_desk_saving_what_jordy_said_in_its_chat_tells_the_session_that_asked(self):
        self.open(WORKER)
        self.assertIn("Sent to the session that asked", self.cmd("answer", self.ask(WORKER), "dark red", by=DESK))
        self.assertEqual([to for to, _ in self.sent], ["worker"])

    def test_one_answered_in_overview_first_refuses_the_chats_answer(self):
        self.open(WORKER)
        key = self.ask(WORKER)
        self.cmd("answer", key, "dark red")
        for again in (("answer", key, "blue"), ("settle", key, "moot")):
            self.assertIn(f"already answered: {key}", self.cmd(*again, by=WORKER, ok=False))
        self.assertEqual(len(self.sent), 1)
        self.assertEqual([m["text"] for m in self.ts.said_log() if m["kind"] == "answer"], ["dark red"])

    def test_one_that_was_told_and_ended_without_a_word_leaves_it_to_the_desk(self):
        self.open(WORKER)
        self.put(f"{self.top}/projects/p/{WORKER}.jsonl", "")
        self.ts.topic_new("Hall: paint it")
        waits = lambda: [m["waits"] for t in self.ts.topics()["topics"] for m in t["said"]]
        self.cmd("answer", self.ask(WORKER, "paint", "Red?", "--topic", "hall"), "dark red")
        self.assertEqual((self.ids(), waits()), ([], [False]))
        self.close(WORKER)
        self.assertEqual((len(self.ids()), waits()), (1, [True]))
        self.assertIn("→ dark red", self.cmd("answers", "paint"))
        self.assertIn("nothing to do", self.cmd("again", self.ts.said_log()[-1]["id"], ok=False))  # no task to send it to
        self.said_after(WORKER, "Painted.")
        self.assertEqual(self.ids(), [])  # it had said something after all

    def test_hc_that_doesnt_answer_stops_no_answer(self):
        self.open(WORKER)
        key = self.ask(WORKER)
        with unittest.mock.patch.object(self.ts.app, "terminals", side_effect=self.ts.Stop("hc: no server")):
            self.assertIn("saved", self.cmd("answer", key, "dark red"))
        self.assertIn("→ dark red", self.desk_hears())

    def test_with_hermes_away_a_tasks_answer_is_held_all_the_same(self):
        key = self.ask(WORKER, "t11")
        with unittest.mock.patch.object(self.ts, "open_tasks", side_effect=self.ts.Stop("Hermes is away")):
            self.assertIn("not told: Hermes is away", self.cmd("answer", key, "dark red"))
        self.cmd("continue", "t11")
        self.assertIn("A: dark red", self.tabs[-1])


class StillOpen(Scene):
    """An answer came in the chat and many cards stayed open. `ask` names the session's other open ones."""

    def out(self, by, where="paint", words="Big?"):
        return self.cmd("ask", where, words, "--looked", "the notes", by=by)

    def test_ask_names_the_sessions_other_open_cards_and_closes_none(self):
        first = self.ask(WORKER, "paint", own("Which colour\nfor the hall, given that the old one is peeling and Jordy dislikes beige?"), )
        done, others = self.ask(WORKER, "paint", "Door?"), self.ask(OTHER, "paint", "Window?")
        self.cmd("answer", done, "yes")
        out = self.out(WORKER)
        self.assertTrue(out.startswith("asked as "), out)
        self.assertIn(f"- {first}: Which colour for the hall", out)
        self.assertNotIn("beige", out)  # first words only
        for word in (others, "Window?", done, "Door?", "Big?"):
            self.assertNotIn(word, out)
        self.assertIn('task-session answer KEY', out)
        self.assertIn('task-session settle KEY', out)
        asked = json.loads(self.cmd("questions"))
        self.assertEqual(len(asked), 3)
        self.assertTrue(all(datetime.datetime.fromisoformat(q["at"]) for q in asked))

    def test_only_the_same_task_or_project_and_nothing_when_there_are_none(self):
        self.assertEqual(self.out(WORKER).count("\n"), 2)  # that it was asked, and its link
        task = self.ask(WORKER, "t13", "Task one?")
        self.assertNotIn("Big?", self.out(WORKER, "t11", "Other task?"))
        self.assertIn(f"- {task}: Task one?", self.out(WORKER, "t13", "Task two?"))

    def test_a_private_one_is_named_by_its_id_and_shows_no_word(self):
        with unittest.mock.patch.object(self.ts, "why_private", lambda sid, at: "private"):
            key = self.ask(WORKER, "paint", "Secret colour?", "--slug", "secret-colour")
            out = self.out(WORKER)
        self.assertNotIn("Secret", out)
        self.assertNotIn(key, out)
        self.assertIn(self.ts.HIDDEN, out)

    def test_a_session_is_told_what_to_do_with_an_answer_given_in_the_chat(self):
        line = self.ts.ask_line("t11")
        for words in ('task-session answer <key>', 'task-session settle <key>', 'task-session took <key>'):
            self.assertIn(words, line)


class ToldAgain(Scene):
    def test_cut_off_a_task_hears_it_with_the_same_words(self):
        self.open(OWN)
        for when, times in (("before", 1), ("after", 2)):
            with self.subTest(when):
                self.sent.clear()
                self.cut(when, "answer", self.ask(OWN, "t11", f"Red {when}?"), f"dark {when}")
                self.cmd("continue", "t11")
                self.assertEqual(self.sent, [("own", own(f"Jordy answered:\nQ: Red {when}?\nA: dark {when}\nCarry on."))] * times)
                self.cmd("continue", "t11")
                self.assertEqual(len(self.sent), times)

    def test_cut_off_an_asker_hears_it_with_the_next_one_and_the_desk_has_it_until_then(self):
        self.open(WORKER)
        for when, times in (("before", 1), ("after", 2)):
            with self.subTest(when):
                self.sent.clear()
                first, second = self.ask(WORKER, "paint", f"Red {when}?"), self.ask(WORKER, "paint", "Big?")
                self.cut(when, "answer", first, f"dark {when}")
                self.assertIn(f"→ dark {when}", self.desk_hears())
                self.cmd("answer", second, "very big")
                self.assertEqual("".join(words for _, words in self.sent).count(f"Q: Red {when}?\nA: dark {when}\n"), times)
                self.assertEqual(self.ids(), [])

    def test_the_card_closes_and_the_answer_is_held_in_one_write(self):
        key = self.ask(OWN, "t11")
        writes, real = [], self.ts.book().record.add
        with unittest.mock.patch.object(self.ts.book().record, "add", side_effect=lambda *lines: writes.append([e["ev"] for e in lines]) or real(*lines)):
            self.cmd("answer", key, "dark red")
        self.assertEqual(writes[0], ["said", "passed", "card_end"])

    def test_sent_again_and_cut_off_it_isnt_lost(self):
        self.cmd("answer", self.ask(OWN, "t11"), "dark red")
        self.cmd("continue", "t11")
        with unittest.mock.patch.object(self.ts, "go", side_effect=Cut), self.assertRaises(Cut):
            self.cmd("again", self.ts.said_log()[-1]["id"])
        self.ts.HELD.clear()
        self.cmd("continue", "t11")
        self.assertIn("Q: Red?\nA: dark red", self.tabs[-1])


class Private(Scene):
    def setUp(self):
        super().setUp()
        path = f"{self.top}/state/sessions.json"
        with open(path) as f:
            records = json.load(f)
        records[WORKER].update(private=True, private_since="2026-01-01T00:00:00+0000")
        self.put(path, json.dumps(records))

    def test_a_private_answer_goes_to_the_one_that_asked_and_no_other_can_read_it(self):
        self.open(WORKER)
        self.open(OTHER)
        self.cmd("answer", self.ask(WORKER, "paint", f"{SECRET} red?"), f"{SECRET} dark")
        self.assertEqual(self.sent, [("worker", own(f"Jordy answered:\nQ: {SECRET} red?\nA: {SECRET} dark\nCarry on."))])
        self.said_after(WORKER, "Painted.")
        self.close(WORKER)
        self.cmd("answer", self.ask(WORKER, "paint", f"{SECRET} big?"), f"{SECRET} very")
        self.assertEqual(len(self.sent), 1)
        for sid in (OTHER, DESK, WORKER):
            for args in (["answers"], ["answers", "--ids"], ["answers", "paint"], ["messages"], ["topics"]):
                self.assertNotIn(SECRET, self.cmd(*args, by=sid), args)
        self.assertEqual(self.cmd("answers").count(SECRET), 2)  # Jordy's own terminal
        for name in ("gi/record.jsonl", "state.json"):
            with open(f"{self.top}/state/{name}") as f:
                self.assertNotIn(SECRET, f.read(), name)
        ident, = self.ids()
        self.assertIn(ident, self.desk_hears())
        self.assertIn("you can't read", self.cmd("took", ident, by=DESK, ok=False))  # nobody who hasn't read it says it is dealt with
        self.assertEqual(self.ids(), [ident])
        self.cmd("took", ident)
        self.assertEqual(self.ids(), [])

    def test_an_ordinary_question_answered_to_a_private_session_is_private(self):
        self.open(WORKER)
        self.put(f"{self.top}/state/sessions.json", json.dumps({WORKER: {"guard": True, "started": "2026-01-01T00:00:00+0000"}}))
        key = self.ask(WORKER, "paint", "Red?")
        self.put(f"{self.top}/state/sessions.json", json.dumps({WORKER: {"guard": True, "started": "2026-01-01T00:00:00+0000", "private": True, "private_since": "2026-01-02T00:00:00+0000"}}))
        self.cmd("answer", key, f"{SECRET} dark")
        self.assertIn(SECRET, self.sent[0][1])
        with open(f"{self.top}/state/gi/record.jsonl") as f:
            self.assertNotIn(SECRET, f.read())


class FromAndToOlderOnes(Scene):
    """`answers` in state.json: what is in it at the install, and the way back."""

    def hand_over(self, m, tid="t11"):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(m.main(["continue", tid]), 0)
        return self.tabs[-1]

    def test_taken_in_twice_after_a_cut_nothing_is_there_twice(self):
        self.ts.save({"main": DESK, "in_main": [], "answers": {"t11": ["Q: a\nA: yes", "Q: b\nA: yes"], "t12": []}})
        with unittest.mock.patch.object(self.ts, "save", side_effect=Cut), self.assertRaises(Cut):
            self.cmd("questions")
        self.ts.HELD.clear()
        self.cmd("questions")
        self.assertEqual((len(self.ts.said_log()), self.ts.state().get("answers")), (2, None))
        self.assertEqual(self.hand_over(self.ts).count("A: yes"), 2)

    def test_two_held_answers_of_the_same_words_are_two(self):
        self.cmd("answer", self.ask(OWN, "t11"), "yes")
        self.ts.save({**self.ts.state(), "answers": {"t11": ["Q: Red?\nA: yes", "Q: Big?\nA: yes"]}})  # only one has its message
        self.cmd("questions")
        self.assertEqual([m["about"] for m in self.ts.held_for("t11")], ["Red?", "Big?"])

    def test_no_answer_is_taken_while_an_older_version_has_them(self):
        """It would be held in the record only, where the older one doesn't look."""
        key = self.ask(OWN, "t11")
        self.cmd("back", "held")
        self.assertIn("once more in a minute", self.cmd("answer", key, "dark red", ok=False))
        os.remove(f"{self.top}/state/held.back")
        self.cmd("answer", key, "dark red")

    def test_back_can_be_done_twice(self):
        self.cmd("answer", self.ask(OWN, "t11"), "dark red")
        for _ in range(2):
            self.cmd("back", "held")
            self.assertEqual(self.ts.state()["answers"], {"t11": ["Q: Red?\nA: dark red"]})
        self.cmd("questions")
        self.assertIn("answers", self.ts.state())  # the older one's now


if __name__ == "__main__":
    unittest.main()
