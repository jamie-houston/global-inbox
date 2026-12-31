"""Questions and plans in the record: the move out of the notes, and what is done with a card after. Made-up words in throwaway folders.
Run without arguments, the random runs go in parts side by side; `test_cards.py random FIRST HOW_MANY` does one part."""
import contextlib
import importlib
import io
import json
import os
import random
import re
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
import unittest.mock
from concurrent.futures import ThreadPoolExecutor

from paths import own, THEIRS, made_up_settings, ROOT, summary
import practice_lock

practice_lock.require()
if THEIRS and os.path.exists(os.path.expanduser("~/.config/gi/settings.json")):
    os.remove(os.path.expanduser("~/.config/gi/settings.json"))  # written again with the owner's values: `own` puts those in the words
    made_up_settings(os.path.expanduser("~"), **THEIRS)
from test_said import SIDS, Cut, cut_at, load, modules_of

RUNS, PARTS = 1000, 8
DAY = 86400
NOTE = own("---\ntype: inbox\n---\n\n## FOR JORDY\n\n## FROM JORDY\n- buy paint\n\n## PARKED\n### [old]\nnot a question\n\n**Answer:**\n")
TAILS = ("", "\nTwo lines\nand code:\n```bash\nls   -la\n```\nend", "\n### [x] nor this\n**Answer:** nor that", "\nKind: todo\nTask: t12\n1. one\n- dash")


class Runs:
    """The record's cards, on one made-up vault and state folder after the other."""

    def __init__(self, case, folder):
        self.case, self.folder = case, folder
        self.new = load("cardsnew", ROOT)
        for k in ("CLAUDE_CODE_SESSION_ID", "CODEX_THREAD_ID", "GI_JOB", "GI_STATE", "HC_TERMINAL_ID"):
            os.environ.pop(k, None)

    def begin(self, top):
        self.vault, self.state, self.away = f"{top}/vault", f"{top}/state", False
        os.makedirs(self.state)
        self.tasks = [{"id": f"t{n}", "title": f"Task {n}", "description": "Note", "topics": [], "folder": None, "project": None} for n in (11, 12)]
        self.tasks.append({"id": "t13", "title": "Task 13", "description": "Note", "topics": [], "folder": "areas/home/paint", "project": "paint"})
        self.paths = {}
        for p in ("paint", "roof"):
            self.paths[p] = f"{self.vault}/areas/home/{p}/{p} inbox.md"
            os.makedirs(f"{self.vault}/areas/home/{p}/stories")
            self.put(self.paths[p], NOTE)
            for name in (f"{p}.md", "stories/README.md"):
                self.put(f"{self.vault}/areas/home/{p}/{name}", f"---\ntype: project\narea: home\nstatus: active\ntodoist-label: {p}\n---\n" if name[0] == p[0] else "")
        self.put(f"{self.vault}/areas/home/paint/stories/07-x.md", "The plan\n")  # A yes to a plan needs its note
        for m in (self.new,):
            app = m.app
            m.STATE, m.VAULT, app.PROJECTS, app.SESSIONS = self.state, self.vault, f"{top}/none", f"{top}/none"
            m.HELD.clear()
            m.BOOKS.clear()
            m.hermes, m.to_main = (lambda *a, m=m: self.hermes(m, *a)), lambda *a, **k: None
            m.run = app.run = lambda *a, **k: self.case.fail("it reached out")
            app.terminals = lambda wait=None: []  # looked at only: is the one that asked open?
        self.put(f"{self.state}/sessions.json", json.dumps({SIDS[0]: {"guard": True, "started": "2026-01-01T00:00:00+0000"}}))

    def hermes(self, m, script, *args):
        if self.away:
            raise m.Stop("ssh failed: away")
        if script == "what-now.py":
            return json.dumps({"columns": {"todo": self.tasks, "done": []}})
        t = next(t for t in self.tasks if t["id"] == args[1])
        t["description"] = f"{t['description']}\n\n{args[3]}" if args[2] == "--append" else args[3]
        return ""

    def put(self, path, text, ago=600):
        with open(path, "w") as f:
            f.write(text)
        os.utime(path, (time.time() - ago,) * 2)

    def read(self, path):
        with open(path) as f:
            return f.read()

    def notes(self):
        return self.new.inbox_notes()

    def add_by_hand(self, project, item):
        path = self.paths[project]
        self.put(path, self.read(path).replace(own("## FROM JORDY"), item + own("## FROM JORDY")))

    def path_of(self, key):
        return next(p for p in self.notes() if self.new.inbox_name(p) == key.partition(":")[0])

    def lines(self):
        with contextlib.suppress(FileNotFoundError), open(f"{self.state}/gi/record.jsonl") as f:
            return [json.loads(l) for l in f if l.strip().endswith("}")]
        return []

    def take(self):
        for path in self.notes():
            os.utime(path, (time.time() - 600,) * 2)
        self.new.take_cards()
        self.new.take_lines({"todo": self.tasks, "done": []})

    def cards(self):
        return self.new.record_cards.all_of(self.new.book())

    # what is shown, by the number in the words: a card may change its key

    def shown(self):
        now, out, m = time.time(), {}, self.new
        for q, until in [(m.as_question(c), c["until"] if c["until"] > now else 0) for c in self.cards().values() if not c["end"]]:
            n = re.search(r"#\d+", q["text"])[0]
            self.case.assertNotIn(n, out, "it is there twice")
            out[n] = {**m.card_words(q), "until": int(until)}
        return out

    def answered(self):
        log = {x["id"]: x for x in self.new.said_log()}
        found = [(c["text"], log[c["said"]]["text"]) for c in self.cards().values() if c["end"] and c["end"]["how"] == "answered" and not log[c["said"]]["over"]]
        out = {re.search(r"#\d+", text)[0]: " ".join(words.split()) for text, words in found}
        self.case.assertEqual(len(out), len(found), "an answer is there twice")
        return out

    def cut(self, r, f, times):
        """Do it, stopped `times` times before it may end. The next command always starts it again."""
        for _ in range(times):
            log, hermes = self.new.log, self.new.hermes
            with contextlib.suppress(Cut), cut_at(self.new, r, r.randrange(1, 25)), \
                    unittest.mock.patch.object(self.new, "log", lambda *a, **k: (log(*a, **k), self.new.save(self.new.state()))), \
                    unittest.mock.patch.object(self.new, "hermes", lambda *a: (hermes(*a), self.new.save(self.new.state()))[0]):  # so that it can stop right after these too
                f()
            self.new.HELD.clear()
            self.new.BOOKS.clear()  # each command is a program of its own
        f()

    def back(self):
        with self.new.locked():
            self.new.back_cards()

    def one(self, seed, steps=24):
        r, new, same = random.Random(seed), self.new, self.case.assertEqual
        self.begin(f"{self.folder}/run-{seed}")
        model, done, n = {}, {}, 0
        moved = {}  # notes as they were right before a move: a phone may send one again

        def forward():
            for p in self.paths:
                moved.setdefault(p, []).append(self.read(self.paths[p]))
            self.cut(r, self.take, r.choice([0, 0, 1, 2]))

        for step in range(steps):
            op = r.choice(["hand", "hand", "ask", "ask", "answer", "typed", "settle", "later", "snooze", "wake", "took", "stale", "phone", "away"])
            p = r.choice(list(self.paths))
            pick = r.choice(sorted(model)) if model else None
            card = pick and next(c for c in self.cards().values() if not c["end"] and f"{pick}\n" in c["text"] + "\n")
            if op == "hand":
                n += 1
                kind = r.choice([None, "choose", "todo", "yesno"])
                choices = ("Red", "Blue (recommended)") if kind == "choose" else ()
                text = f"Which? #{n}{r.choice(TAILS[:2])}"
                item = f"### [h{n if r.random() < .6 else 'same'}]\n{text}\n" + "".join(f"{i}. {c}\n" for i, c in enumerate(choices, 1)) + (f"Kind: {kind}\n" if kind else "")
                self.add_by_hand(p, f"{item}\n**Answer:**\n\n")
                if any(c["key"] == f"{p}:hsame" and not c["end"] for c in self.cards().values()) and "[hsame]" in item:
                    gone = next(c for c in self.cards().values() if c["key"] == f"{p}:hsame" and not c["end"])
                    del model[re.search(r"#\d+", gone["text"])[0]]  # the same name with other words takes its place
                model[f"#{n}"] = {**new.card_words({**new.shape(text, kind, list(choices)), "task": None}), "until": 0}
                forward()
            elif op == "ask":
                n += 1
                tid = r.choice([None, "t11", "t13"])
                kind = r.choice([None, "choose", "yesno"])
                choices = ("Red", "Blue (recommended)") if kind == "choose" else ()
                text = f"Which? #{n}{r.choice(TAILS)}"
                with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=r.choice(SIDS[:2])):
                    new.ask(tid or p, text, kind, choices, f"n{n}")
                model[f"#{n}"] = {**new.card_words({**new.shape(text, kind, list(choices)), "task": tid}), "until": 0}
            elif op in ("answer", "typed") and pick:
                new.answer(card["key"], f"yes to {pick}")
                del model[pick]
                done[pick] = f"yes to {pick}"
            elif op == "settle" and pick:
                new.settle(card["key"], "no need")
                del model[pick]
            elif op in ("later", "snooze", "wake") and pick:
                if op == "later":
                    until = new.midnight((new.datetime.date.today() + new.datetime.timedelta(days=7)).isoformat())
                    new.later(card["key"], "week")
                elif op == "snooze":
                    until = int(new.record_cards.snooze_end("day"))
                    new.snooze(f"q:{card['key']}", "day")
                else:
                    until = 0
                    new.unsnooze(f"q:{card['key']}")
                model[pick]["until"] = int(until)
            elif op == "took" and done:
                pick = r.choice(sorted(done))
                new.took([next(c["id"] for c in self.cards().values() if c["end"] and c["end"]["how"] == "answered" and f"{pick}\n" in c["text"] + "\n")])
                del done[pick]
            elif op in ("stale", "phone") and moved.get(p):  # A phone that was away sends the note as it was before a move
                text = r.choice(moved[p])
                last = {re.search(r"#\d+", c["text"])[0]: (c["end"] or {}).get("how") for c in self.cards().values()}
                there = [re.search(r"#\d+", q["text"])[0] for _, _, q, _ in new.note_items(text)]
                if not there or any(last.get(x) == "back" for x in there) or len(set(new.inbox_items(text)[i][0] for i in range(len(there)))) < len(there):
                    continue
                if op == "phone" and there[0] in model:  # and Jordy had typed an answer there
                    start, end = new.inbox_items(text)[0][1:]
                    text = text[:start] + new.with_answer(text[start:end], f"typed {there[0]}") + text[end:]
                    if not next(new.note_items(self.read(self.paths[p])), None):
                        del model[there[0]]
                        done[there[0]] = f"typed {there[0]}"
                self.put(self.paths[p], text)
                self.cut(r, self.take, r.choice([0, 1]))
            elif op == "away":
                self.away = True
                self.tasks[0]["description"] += f"\n\nQuestion: From an old one #{n + 1}"
                n += 1
                with contextlib.suppress(new.Stop):
                    self.take()
                self.away = False
                self.take()
                model[f"#{n}"] = {**new.card_words({**new.parse_line(f"From an old one #{n}"), "task": "t11"}), "until": 0}

            where = (step, op)
            same(self.shown(), model, where)
            same(self.answered(), done, where)
            for path in self.paths.values():
                text = self.read(path)
                self.case.assertIn("- buy paint", text)
                self.case.assertIn("### [old]\nnot a question", text)
            same([list(new.note_items(self.read(x))) for x in self.notes() if list(new.note_items(self.read(x)))], [], where)
            same([t["id"] for t in self.tasks if "Question:" in t["description"]], [], where)
            lines = self.lines()
            same([e["n"] for e in lines], list(range(1, len(lines) + 1)))
            names = [new.record_said.name(e) for e in lines]
            same(len(names), len(set(names)), where)
            same(new.book().record.state().skipped, [], where)
            answers = [m["text"] for m in new.said_log() if m["kind"] == "answer"]
            same(len(answers), len(set(answers)), (where, "an answer was written twice"))
            same([e for e in lines if e["ev"] in ("card", "said") and e.get("private") and "text" in e], [])


class Cards(unittest.TestCase):
    """The commands on cards in the record, in one made-up vault."""

    @classmethod
    def setUpClass(cls):
        cls.maxDiff = 4000
        folder = tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"])
        cls.addClassCleanup(folder.cleanup)
        cls.top, cls.runs = folder.name, Runs(cls("setUp"), folder.name)

    def setUp(self):
        if hasattr(self, "runs"):
            self.runs.case = self
            self.runs.begin(f"{self.top}/{self._testMethodName}")
            self.runs.new.HIDE = False  # A command run as a session leaves it on
            self.new, self.state, self.note = self.runs.new, self.runs.state, self.runs.paths["paint"]

    def be(self, sid):
        p = unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=sid)
        p.start()
        self.addCleanup(p.stop)

    def said(self, *args):
        """The command as it is typed."""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = self.new.main(list(args))
        return code or 0, out.getvalue() + err.getvalue()

    def card(self, key):
        return self.new.record_cards.find(self.runs.cards(), key)

    def plan(self, words):
        self.runs.put(f"{self.runs.vault}/areas/home/paint/stories/07-x.md", words)

    def test_ask_keeps_the_lines_of_every_kind_of_card_and_warns_of_one_long_paragraph(self):
        self.be(SIDS[0])
        for n, flag in enumerate((["--yesno"], ["--todo"], [], ["--choice", "a", "--choice", "b"])):
            code, out = self.said("ask", "paint", "Which one?  \n\n**Why:** so.\n1. this", "--slug", f"lines-{n}", "--looked", "the notes", *flag)
            self.assertEqual(code, 0, out)
            self.assertEqual(self.card(f"paint:lines-{n}")["text"], "Which one?\n\n**Why:** so.\n1. this")
            self.assertNotIn("long paragraph", out)
        code, out = self.said("ask", "paint", "May it go? " + "and more words " * 20, "--slug", "wall", "--yesno", "--looked", "the notes")
        self.assertEqual(code, 0, out)
        self.assertIn("asked as paint:wall", out)
        self.assertIn("one long paragraph", out)

    # --- criterion 5

    # --- criterion 7 is in test_global_inbox.py too

    def test_an_item_nobody_touched_goes_back_to_the_letter(self):
        item = "### [h]\nWhich?\n  two spaces\n1. Red\n2. Blue (recommended)\nLater: 2999-01-01\nKind: choose\n\n**Answer:**\n\n"
        self.runs.add_by_hand("paint", item)
        before = self.runs.read(self.note)
        self.runs.take()
        self.assertNotIn("[h]", self.runs.read(self.note))
        self.runs.back()
        self.assertEqual(self.runs.read(self.note), before)

    # --- criterion 9

    def test_no_word_of_a_card_reaches_hermes_a_note_or_a_task_and_a_private_one_not_the_record(self):
        self.new.STATE = self.state
        self.runs.put(f"{self.state}/sessions.json", json.dumps({SIDS[0]: {"guard": True, "started": "2026-01-01T00:00:00+0000"}}))
        self.plan("SECRET plan")
        for sid, word in ((SIDS[0], "SECRET"), (SIDS[1], "SECRET-PRIVATE")):  # nobody knows the second
            with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=sid):
                self.new.ask("paint", f"{word} words", "choose", [f"{word} a", f"{word} b"], f"{word}-slug")
                self.new.ask("t11", f"{word} on a task")
                self.new.ask_plan("paint", f"{word} plan", [f"{word} one"], "07-x")
        for card in list(self.runs.cards().values()):
            self.new.snooze(f"q:{card['key']}", "day")
            self.new.answer(card["key"], "SECRET-PRIVATE yes" if card.get("private") else "SECRET yes") if card.get("ask") != "plan" else self.new.settle(card["key"], "SECRET no need" if not card.get("private") else "no need")
        record = self.new.book().record
        text = self.runs.read(record.path)
        self.assertIn("SECRET words", text)
        self.assertNotIn("SECRET-PRIVATE", text)
        self.assertEqual([t["description"] for t in self.runs.tasks], ["Note"] * 3)
        self.assertNotIn("SECRET", "".join(map(self.runs.read, self.runs.paths.values())))

        with modules_of(f"{self.top}/103"):
            there_hub, there_record = importlib.import_module("core.hub"), importlib.import_module("core.record")
        with modules_of(ROOT):
            hub, routes, mine = importlib.import_module("core.hub"), importlib.import_module("core.routes"), importlib.import_module("core.record")
        there, sent = there_record.Record(f"{self.state}/there", "hermes"), []

        class Adapter:
            name = "hermes"

            def swap(self, batch):
                sent.append(json.dumps(batch))
                return there_hub.take(there, json.loads(sent[-1]))

        mac = mine.Record(record.folder, "mac")
        mac.write({"ev": "card", "id": "bad", "text": "SECRET"}, {"ev": "card_end", "card": "nope", "how": "SECRET", "why": "SECRET"}, {"ev": "snooze", "card": 7, "until": "SECRET"})
        hub.Hub(mac, Adapter(), routes.Routes(None, self.state), lambda text: None).sync()
        self.assertNotIn("SECRET", "".join(sent))
        for folder, _, files in os.walk(there.folder):
            for name in files:
                self.assertNotIn("SECRET", self.runs.read(f"{folder}/{name}"), name)
        copy, = there_hub.copies(there)
        self.assertEqual([e["n"] for e in copy.events], [e["n"] for e in mac.refresh().events])

    # --- criterion 10

    def programs(self, *argvs):
        """These commands at the same time, each a program of its own: their exit codes and what they said."""
        code = (f"import importlib.machinery, json, sys\nts = importlib.machinery.SourceFileLoader('ts', {ROOT + '/bin/task-session'!r}).load_module()\n"
                f"ts.VAULT = {self.runs.vault!r}\nts.hermes = lambda *a: json.dumps({{'columns': {{'todo': [], 'done': []}}}})\nsys.exit(ts.main(sys.argv[1:]))")
        env = {"HOME": f"{self.state}/home", "PATH": "/usr/bin:/bin", "TASK_SESSION_STATE": self.state}
        ps = [subprocess.Popen([sys.executable, "-c", code, *argv], env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for argv in argvs]
        return [(p.wait(), out) for p in ps for out in [p.communicate()[0]]]

    def test_the_first_of_many_answers_at_once_counts_and_no_question_is_lost(self):
        self.new.ask("paint", "Which?", slug="which")
        got = self.programs(*(["answer", "paint:which", f"number {n}"] for n in range(5)), *(["ask", "paint", f"Another {n}?"] for n in range(3)))
        answers = [m for m in self.new.said_log() if m["kind"] == "answer"]
        self.assertEqual((sorted(code for code, _ in got), len(answers)), ([0] * 4 + [1] * 4, 1), got)
        self.assertEqual({"already answered" in out for code, out in got if code}, {True})
        self.assertEqual(sorted(q["text"] for q in self.new.open_questions()), [f"Another {n}?" for n in range(3)])
        self.assertEqual([e["n"] for e in self.runs.lines()], list(range(1, len(self.runs.lines()) + 1)))

    def test_an_answer_given_while_another_is_on_its_way_in_is_told_so(self):
        self.new.ask("paint", "Which?", slug="which")
        real = self.new.said_line

        def slow(*a, **k):  # the card was still open when this one looked
            self.new.said_line = real
            self.new.answer("paint:which", "the first")
            return real(*a, **k)

        with unittest.mock.patch.object(self.new, "said_line", slow):
            self.assertRaisesRegex(self.new.Gone, "already answered", self.new.answer, "paint:which", "the second")
        self.assertEqual([m["text"] for m in self.new.said_log()], ["the first"])

    def test_a_yes_fits_only_the_plan_that_was_shown(self):
        self.plan("---\nstatus: x\n---\nPaint the hall\n\n## Session log\n- one\n")
        self.new.ask_plan("paint", "Plan 7 is ready", ["One"], "07-x")
        self.plan("---\nstatus: y\n---\nPaint the hall\n\n## Session log\n- one\n- two\n")
        self.assertEqual(self.said("answer", "paint:plan-07-x", "Approved")[0], 0)  # only its log grew

        self.new.ask_plan("paint", "Plan 7 again", ["One"], "07-x", "second")
        self.plan("Sell the house\n")
        code, said = self.said("answer", "paint:second", "Approved")
        self.assertEqual((code, "the plan changed" in said), (1, True), said)
        again, = self.new.open_questions()
        self.assertEqual((again["key"], again["card"]["plan"]), ("paint:second", "Sell the house"))
        self.assertEqual(self.said("answer", "paint:second", "Approved")[0], 0)

        self.new.ask_plan("paint", "Plan 7 once more", ["One"], "07-x", "third")
        self.plan("Something else\n")
        self.assertEqual(self.said("answer", "paint:third", "Change: not this")[0], 0)  # that needs no look

    def changed(self, words, ago=600):
        self.runs.put(f"{self.runs.vault}/areas/home/paint/stories/07-x.md", words, ago)
        self.new.look()
        card, = self.new.open_questions()
        return card["card"]

    def test_a_plans_card_follows_its_note_once_that_is_left_alone(self):
        self.plan("Paint the hall\n")
        self.new.ask_plan("paint", "Plan 7", ["One"], "07-x")
        first = self.changed("Paint the hall\n")
        self.assertEqual(self.changed("Paint the st", ago=90)["id"], first["id"])  # somebody is typing
        second = self.changed("Paint the stairs\n")
        self.assertEqual((second["plan"], second["first"], second["key"]), ("Paint the stairs", first["id"], first["key"]))
        self.assertEqual(self.changed("Paint the stairs\n")["id"], second["id"])
        third = self.changed("Paint the roof\n")
        self.assertEqual(third["first"], first["id"])  # so the phone isn't told of it again
        code, said = self.said("answer", second["id"], "Approved")
        self.assertEqual((code, "the plan changed" in said), (1, True), said)
        self.assertEqual(self.said("answer", third["id"], "Approved")[0], 0)

    def test_a_plan_whose_note_is_gone_keeps_its_card(self):
        self.plan("Paint the hall\n")
        self.new.ask_plan("paint", "Plan 7", ["One"], "07-x")
        first = self.changed("Paint the hall\n")
        os.remove(f"{self.runs.vault}/areas/home/paint/stories/07-x.md")
        self.new.look()
        self.assertEqual(self.new.open_questions()[0]["card"]["id"], first["id"])

    def test_what_may_not_be_saved_is_not_taken_from_a_note_that_changed(self):
        self.plan("## Chunk 1: Paint the hall\n")
        self.new.ask_plan("paint", "Plan 7", ["One"], "07-x")
        first = self.changed("## Chunk 1: Paint the hall\n")
        value = "pass" + "word: " + "Tr0ub4dor" + "&3x"
        self.assertTrue(self.new.unsaved.told(value))
        second = self.changed(f"## Chunk 1: Paint the hall\n\n{value}\n")
        self.assertEqual((second["first"], "plan" in second), (first["id"], False))  # the Mac's screen reads the note itself
        code, said = self.said("answer", first["id"], "Approved")
        self.assertEqual((code, "the plan changed" in said), (1, True), said)

    def test_a_second_note_of_the_same_name_does_not_take_the_card_over(self):
        self.plan("Paint the hall\n")
        self.new.ask_plan("paint", "Plan 7", ["One"], "07-x")
        os.makedirs(f"{self.runs.vault}/areas/other/boat/stories")
        self.runs.put(f"{self.runs.vault}/areas/other/boat/stories/07-x.md", "Sell the boat\n", 600)
        self.assertEqual(self.changed("Paint the hall\n")["plan"], "Paint the hall")

    def test_a_plan_put_off_stays_put_off_when_its_note_changes(self):
        self.plan("Paint the hall\n")
        self.new.ask_plan("paint", "Plan 7", ["One"], "07-x")
        until = time.time() + 86400
        self.new.put_off("paint:plan-07-x", until)
        self.plan("Paint the stairs\n")
        self.new.look()
        self.assertEqual((self.card("paint:plan-07-x")["plan"], self.card("paint:plan-07-x")["until"]), ("Paint the stairs", until))

    def test_a_yes_given_just_before_the_note_changed_stays(self):
        self.plan("Paint the hall\n")
        self.new.ask_plan("paint", "Plan 7", ["One"], "07-x")
        self.assertEqual(self.said("answer", "paint:plan-07-x", "Approved")[0], 0)
        self.plan("Paint the stairs\n")
        self.new.look()
        self.assertEqual((self.new.open_questions(), len(self.new.answered_questions())), ([], 1))

    def test_a_long_answer_on_a_plan_is_saved_and_printed_whole(self):
        self.plan("Paint the hall\n")
        self.new.ask_plan("paint", "Plan 7", ["One"], "07-x", "first")
        words = "Change: " + "word " * 1500 + "END"  # over the 4,000 the phone takes: the Mac has no such limit
        self.assertEqual(self.said("answer", "paint:first", words)[0], 0)
        self.assertEqual([q["answer"] for q in self.new.answered_questions()], [words])
        self.assertIn(words, self.said("answers", "paint")[1])

    # --- A plan's text for the Mac's tab

    def test_a_plans_text_and_the_version_before_it(self):
        self.plan("---\nstatus: x\n---\nPaint the hall\n\n## Session log\n- one\n")
        self.new.ask_plan("paint", "Plan 7 is ready", ["One"], "07-x", "first")
        code, said = self.said("plan", "paint:first")
        self.assertEqual((code, said.strip()), (0, "Paint the hall"))
        self.assertEqual(json.loads(self.said("plan", "paint:first", "--json")[1]), {"plan": "Paint the hall", "before": None})
        self.plan("Paint the whole hall\n")
        self.assertEqual(self.said("answer", "paint:first", "Approved")[0], 1)  # the card is made again
        card, = self.new.open_questions()
        self.assertEqual(json.loads(self.said("plan", card["card"]["id"], "--json")[1]), {"plan": "Paint the whole hall", "before": "Paint the hall"})
        self.assertEqual(self.said("answer", "paint:first", "Change: less")[0], 0)
        self.assertEqual(self.said("plan", "paint:first")[0], 1)  # nothing open by that name
        self.plan("Paint the stairs\n")
        self.new.ask_plan("paint", "Plan 7 again", ["One"], "07-x", "second")
        self.assertEqual(json.loads(self.said("plan", "paint:second", "--json")[1])["before"], "Paint the whole hall")

    def test_a_plan_the_card_kept_no_text_of_comes_from_its_note_and_never_to_a_session(self):
        self.plan("Paint it, as private/diary.md says\n")
        self.new.ask_plan("paint", "Plan 7 is ready", ["One"], "07-x")
        card, = self.new.open_questions()
        self.assertNotIn("plan", card["card"])
        self.assertIn("as private/diary.md says", self.said("plan", card["key"])[1])  # Jordy's own terminal or the Overview tab
        with unittest.mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ID": SIDS[0]}):
            code, said = self.said("plan", card["card"]["id"])
        self.assertEqual(code, 1, said)
        self.assertNotIn("diary", said)

    # --- criterion 11

    def test_an_item_written_by_hand_waits_a_minute_and_the_desk_hears_who(self):
        item = "### [mine]\nWhich one?\n\n**Answer:**\n\n"
        self.new.app.PROJECTS = f"{self.state}/projects"
        self.addCleanup(setattr, self.new.app, "PROJECTS", f"{self.top}/none")
        os.makedirs(f"{self.new.app.PROJECTS}/p")
        self.runs.add_by_hand("paint", item)
        self.runs.put(f"{self.new.app.PROJECTS}/p/{SIDS[0]}.jsonl", json.dumps({"type": "assistant", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "message": {"content": [
            {"type": "tool_use", "name": "Edit", "input": {"file_path": self.note, "old_string": own("## FROM JORDY"), "new_string": item + own("## FROM JORDY")}}]}}) + "\n", 0)
        os.utime(self.note)
        self.new.take_cards()
        self.assertEqual((self.new.open_questions(), "[mine]" in self.runs.read(self.note)), ([], True))
        os.utime(self.note, (time.time() - 61,) * 2)
        self.new.take_cards()
        q, = self.new.open_questions()
        self.assertEqual((q["key"], q["card"]["by"], bool(q["card"].get("private")), "[mine]" in self.runs.read(self.note)), ("paint:mine", SIDS[0], False, False))
        told, = [m for m in self.new.said_log() if m["kind"] == "report"]
        self.assertIn(f"paint:mine, by session {SIDS[0]}: written by hand in paint's inbox", told["text"])
        self.assertTrue(told["held"])
        self.new.take_cards()
        self.assertEqual(len(self.new.said_log()), 1)  # once

    # --- criterion 12

    def test_a_session_sees_no_word_of_a_private_card_and_can_still_name_it(self):
        self.runs.add_by_hand("paint", "### [nobodys]\nWritten by nobody known\n\n**Answer:**\n\n")
        self.runs.take()
        with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=SIDS[1]):  # nothing is known of it, so it counts as private
            self.new.ask("paint", "zebra words", slug="zebra-slug")
        self.new.ask("paint", "typed by hand", slug="typed")
        with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=SIDS[0]):
            self.new.ask("paint", "An ordinary one")
            shown = self.said("answers", "paint")[1] + self.said("questions")[1]
            self.assertNotIn("zebra", shown)
            self.assertIn("An ordinary one", shown)
            self.assertIn("Written by nobody known", shown)  # it stood in a note every session reads
            ident = self.card("paint:zebra-slug")["id"]
            self.assertIn(ident, shown)
            code, said = self.said("settle", ident, "asked again")
            self.assertEqual((code, "zebra" in said), (0, False), said)
        self.assertEqual(self.card("paint:zebra-slug")["end"]["how"], "settled")
        self.assertIn("typed by hand", self.said("answers", "paint")[1])  # Jordy's own terminal

    # --- what else is new

    def test_answers_are_listed_until_somebody_took_them(self):
        for slug in ("one", "two"):
            self.new.ask("paint", f"The {slug}?", slug=slug)
            self.new.answer(f"paint:{slug}", f"yes {slug}")
        out = self.said("answers", "paint")[1]
        self.assertIn("No open card.", out)
        self.assertIn("→ yes one", out)
        self.assertEqual(self.said("took", "paint:one", "paint:nope")[0], 1)
        self.assertIn("yes one", self.said("answers", "paint")[1])  # all or nothing
        self.assertEqual(self.said("took", "paint:one"), (0, "1 dealt with\n"))
        self.said("took", "paint:one")
        out = self.said("answers", "paint")[1]
        self.assertEqual(("yes one" in out, "yes two" in out), (False, True))
        self.assertEqual(self.said("answers", "nothing")[0], 1)

    def test_a_closed_task_takes_its_cards_along_and_one_that_is_only_missing_does_not(self):
        self.new.ask("t11", "On eleven?")
        self.new.ask("t12", "On twelve?")
        first, second, third = self.runs.tasks
        self.new.take_lines({"todo": [third], "done": []})
        self.assertEqual(len(self.new.open_questions()), 2)
        self.new.take_lines({"todo": [first, third], "done": [first, second]})  # A repeating one is among both
        self.assertEqual([q["text"] for q in self.new.open_questions()], ["On eleven?"])
        end = next(c["end"] for c in self.runs.cards().values() if c["text"] == "On twelve?")
        self.assertEqual((end["how"], end["why"]), ("settled", "its task is closed"))

    # --- what the review found

    def record(self):
        return self.runs.read(f"{self.state}/gi/record.jsonl")

    def again_from_notes(self):
        """Back into the notes, and forward again."""
        self.runs.back()
        os.remove(f"{self.state}/cards.back")
        self.runs.take()

    def test_a_private_answer_typed_in_an_old_copy_of_an_open_card(self):
        with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=SIDS[0]):
            self.new.ask("paint", "Which colour?", slug="c")
        item, _ = self.new.note_item(self.card("paint:c"), "c", "zebra, see private/journal/a.md")
        self.runs.add_by_hand("paint", item)
        for move in (self.runs.take, self.again_from_notes):
            move()
            self.assertNotIn("zebra", self.record())
            self.assertIn("→ zebra, see", self.said("answers", "paint")[1])

    def test_a_message_that_timed_out_isnt_printed(self):
        self.new.ask("paint", "zebra?", slug="c")
        late = subprocess.TimeoutExpired(["hc", "send", "t1", "about zebra"], 200)
        self.be(SIDS[0])
        with unittest.mock.patch.object(self.new, "send_words", side_effect=late):
            self.assertEqual(self.said("talk", self.card("paint:c")["id"], "Hm"), (1, "task-session: hc gave no answer in 200 seconds\n"))
        with unittest.mock.patch.object(self.new, "deliver", side_effect=late):
            self.assertEqual(self.said("answer", self.card("paint:c")["id"], "Yes"), (0, "saved. Its session was not told: hc gave no answer in 200 seconds\n"))

    def test_a_name_or_a_line_that_names_a_private_note_makes_the_card_private(self):
        for n, item in enumerate(("### [private/journal/zebra.md]\nWhich?\n", "### [b]\nWhich?\nLater: private/journal/zebra.md\n")):
            self.runs.add_by_hand("paint", item + "\n**Answer:**\n\n")
            slug, _, q, _ = next(self.new.note_items(self.runs.read(self.note)))
            self.new.log("asked", "asked.jsonl", key=f"paint:{slug}", sid=SIDS[0], words=self.new.card_mark(q))
            self.runs.take()
            self.assertNotIn("zebra", self.record(), n)

    def test_why_a_private_session_settled_an_ordinary_card_stays_out_of_the_record(self):
        for slug, sid in (("a", SIDS[0]), ("b", SIDS[1])):
            with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=SIDS[0]):
                self.new.ask("paint", "Which?", slug=slug)
            with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=sid):
                self.assertEqual(self.said("settle", f"paint:{slug}", f"because {slug}")[0], 0)
        self.assertEqual(("because a" in self.record(), "because b" in self.record()), (True, False))
        self.assertEqual(self.card("paint:b")["end"]["why"], "because b")

    def test_the_desk_is_told_of_a_hand_written_card_without_its_name_in_the_record(self):
        self.runs.add_by_hand("paint", "### [zebra-key]\nzebra words\n\n**Answer:**\n\n")
        before = self.runs.read(self.note)
        self.runs.take()
        self.runs.put(self.note, before)
        self.new.settle("paint:zebra-key", "no need")
        self.runs.take()
        self.assertNotIn("zebra", self.record())
        self.be(SIDS[0])
        told = self.said("reports")[1]
        self.assertEqual((told.count("paint:zebra-key"), "written by hand" in told, "an old copy" in told), (2, True, True), told)

    def test_an_answer_in_an_old_copy_of_a_closed_card_is_told_to_the_desk(self):
        self.new.ask("paint", "zebra?", slug="hers")  # typed in a terminal: private
        with unittest.mock.patch.dict(os.environ, CLAUDE_CODE_SESSION_ID=SIDS[0]):
            for slug in ("open", "named", "same", "heard"):
                self.new.ask("paint", f"Which {slug}?", slug=slug)
        self.new.note_said("answer", "zebra heard", private=True)  # these words were private once, whatever their card is
        copy = NOTE
        for slug, words in (("hers", "zebra yes"), ("open", "the green one"), ("named", "zebra in private/journal/a.md"), ("same", "I said so"), ("heard", "zebra heard")):
            card = self.card(f"paint:{slug}")
            item, _ = self.new.note_item(card, slug, words)
            copy = self.new.at_the_end(copy, item)
            self.new.answer(f"paint:{slug}", words) if slug == "same" else self.new.settle(f"paint:{slug}", "not needed")
        for _ in range(2):  # the same copy twice is told once
            self.runs.put(self.note, copy)
            self.runs.take()
            self.assertNotIn("### [open]", self.runs.read(self.note))
        self.assertNotIn("zebra", self.record())
        mine = self.said("reports")[1]
        self.assertEqual([mine.count(w) for w in ("zebra yes", "the green one", "zebra in private", "zebra heard", "I said so")], [1, 1, 1, 1, 0], mine)
        self.be(SIDS[0])
        desk = self.said("reports")[1]
        self.assertEqual(("the green one" in desk, "paint:open" in desk, "zebra" in desk, "hers" in desk), (True, True, False, False), desk)

    def test_nothing_is_asked_while_an_older_version_has_the_cards(self):
        self.new.ask("paint", "First?", slug="first")
        self.runs.back()
        before = self.record()
        code, said = self.said("ask", "paint", "Late?")
        self.assertEqual((code, "older" in said, self.record()), (1, True, before), said)
        self.runs.tasks[0]["description"] += "\n\nQuestion: From an old one?"
        self.new.lines_off()  # it looked before the cards went back, and got the lock after
        self.assertEqual((self.record(), "Question:" in self.runs.tasks[0]["description"]), (before, True))

    def test_two_answered_cards_of_one_name_can_both_be_taken(self):
        for n in ("one", "two"):
            self.runs.add_by_hand("paint", f"### [same]\nWhich {n}?\n\n**Answer:** yes {n}\n\n")
            self.runs.take()
        self.new.ask("paint", "Alone?", slug="alone")
        self.new.answer("paint:alone", "yes alone")
        out = self.said("answers", "paint")[1]
        first, second = (next(c["id"] for c in self.runs.cards().values() if c["text"] == f"Which {n}?") for n in ("one", "two"))
        self.assertEqual((first in out, second in out, out.count("task-session took")), (True, True, 1), out)
        self.assertNotIn(self.card("paint:alone")["id"], out)
        self.assertEqual(self.said("took", first), (0, "1 dealt with\n"))
        out = self.said("answers", "paint")[1]
        self.assertEqual(("yes one" in out, "yes two" in out, second in out), (False, True, False), out)
        self.runs.add_by_hand("paint", "### [same]\nWhich three?\n\n**Answer:** yes three\n\n")
        self.runs.take()
        for left in (1, 0):  # by name: one that is still there each time
            self.said("took", "paint:same")
            self.assertEqual(self.said("answers", "paint")[1].count("→ yes t"), left)

    def test_a_yes_to_a_plan_whose_note_is_gone_is_never_saved(self):
        self.plan("Paint the hall\n")
        self.new.ask_plan("paint", "Plan 7 is ready", ["One"], "07-x")
        os.remove(f"{self.runs.vault}/areas/home/paint/stories/07-x.md")
        for _ in range(2):
            code, said = self.said("answer", "paint:plan-07-x", "Approved")
            self.assertEqual((code, "can't be found" in said), (1, True), said)
        self.plan("Paint the hall\n")
        self.assertEqual(self.said("answer", "paint:plan-07-x", "Approved")[0], 0)  # it is there again, as it was


def part(first, many):
    with tempfile.TemporaryDirectory(dir=os.environ["TMPDIR"]) as folder:
        case = unittest.TestCase()
        case.maxDiff = 3000
        try:
            runs = Runs(case, folder)
        except unittest.SkipTest as e:
            return print(e)
        bad = 0
        for seed in range(first, first + many):
            try:
                runs.one(seed)
            except Exception as e:
                bad += 1
                if bad == 1:
                    first_bad = f"run {seed}: {type(e).__name__}: {e}\n{traceback.format_exc()[-1500:]}"
        if bad:
            sys.exit(f"{bad} of {many} failed. {first_bad}")


def main():
    me, many = [sys.executable, os.path.realpath(__file__)], RUNS // PARTS
    with ThreadPoolExecutor(PARTS) as pool:
        done = list(pool.map(lambda n: subprocess.run([*me, "random", str(n * many), str(many)], capture_output=True, text=True), range(PARTS)))
    failed = [r.stdout + r.stderr for r in done if r.returncode]
    tests = subprocess.run([*me, "Cards"], capture_output=True, text=True)
    failed += [tests.stdout + tests.stderr] if tests.returncode else []
    if failed:
        sys.exit("\n".join(failed))
    print(f"{RUNS} random runs and the tests passed")
    summary([tests])


if __name__ == "__main__":
    if sys.argv[1:2] == ["random"]:
        part(int(sys.argv[2]), int(sys.argv[3]))
    elif sys.argv[1:]:
        unittest.main()
    else:
        main()
