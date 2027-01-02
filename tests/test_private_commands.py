"""Every command of `task-session`, run beside private cards, on the made-up home of `test_private_sessions.py`."""
import json
import os
import shutil
import subprocess
import sys
import time
import unittest
from concurrent.futures import ThreadPoolExecutor

from paths import PARTS, ROOT
import practice_lock

practice_lock.require()
import test_private_sessions as ps
from test_private_sessions import COMPILED, IDS, SECRET


LOGS = {"hc": """case "$1" in
  ls) echo '{"terminals": [{"address": "t1", "state": "live"}]}' ;;
  get) echo '{"address": "t1", "labels": {"role": "main"}, "status": {"state": "idle"}, "foreground": {"pid": 1, "argv": ["claude"]}, "created_ms": 0}' ;;
esac""", "herdr-app": """case "$1" in ls) echo '{"spaces": []}' ;; *) echo '{"terminal": "t9", "pane": "p9"}' ;; esac""",
        "ssh": """case "$*" in *what-now*) cat "$HOME/board" ;; *reviewlib*) echo '{"email": {"groups": []}}' ;; *) echo ok ;; esac"""}


class EveryCommand(ps.Sessions):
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
            "topics": [[], ["--json"]], "topic-items": [["hall"], [f"{SECRET}-plan"]], "topic": [["hall"], ["hall", "--json"], ["done", "hall"], ["reopen", "hall"], ["add", "hall", "t12"], ["new", "Shed: a shed"], ["join", "hall"], ["describe", "hall", "Paint it."], ["rename", "hall", "The hall"], ["note", "hall", "nothing"], ["desk", "nothing"], ["say", "hall", "Which colour?"], ["unfile", f"{SECRET}-say"], ["more", "nothing", "And the lid?"], ["start", "hall"], ["start-here", "hall"], ["hand-off", "hall"], ["join", "hall", "--step", "1"], ["join", "hall", "--step", "9"],
                      ["step", "hall", "1", "done"], ["steps", "hall", "07-paint"], ["order", "hall"], ["blocked", "hall", "No paint"], ["unblock", "hall"],
                      ["ask", "paint", "How long?"], ["make", "nope"], ["change", answered, "Blue"], ["room", "hall"],
                      ["ok", "hall"], ["not-right", "hall", "It sticks"], ["result", "hall", "It is painted", "--see", "Go and look"], ["picture", "hall", "none.html", "As drawn"]],
            "projects-at-a-glance": [[], ["paint"], ["nope"]],
            "reports": [[], ["--ids"]], "report": [["All done", "--result", "it is red", "--left", "nothing"]], "tell": [["The run passed"]], "presses": [[], ["--tell"], ["--tell", answered]],
            "answers": [["paint"], [], ["--ids"]], "took": [[answered], [answered, "--nothing-decided"]], "told": [["say:nope", "--batch"], ["hall", "Which colour?", "It is painted."]], "decided": [["paint"], ["paint", "Which wall is it?"], ["paint", "--missing"], ["paint", "--start"]], "decide": [["paint", "So it is", "--under", "Walls", "--from", answered], ["paint", "So it is", "--under", "Walls", "--by", "desk", "--where", "here"]], "again": [[lost]], "enough": [[lost]], "project-of": [[f"{self.vault}/areas/work/paint"]],
            "resume": [[IDS["dirty"]]], "begin": [["paint"]], "captured": [["abc", "paint"]], "project": [["new", "attic: dry it", "--area", "work"], ["new", "paint: again", "--area", "work"]], "area": [["new", "Attic"]], "file": [[IDS["dirty"], "paint"]], "looked": [[]], "local-page": [["open"], ["forget"], ["read"], ["serve"], ["off"], ["press"]], "review": [[]], "release": [[]], "this-computer": [[]], "walk": [["1"], ["done"]], "front-desk": [[]], "setting": [[], ["vault"], ["local_page", "on"]],
            "news-look": [["for-work"], ["for-work", "--blob", "abc"], ["for-work", "--off"]], "not-right": [["nope", "Not so"]], "handover": [[], ["--take"], ["--close"]], "handed-off": [["It is half done"], ["--held", "Not now"]], "main": [[]], "discuss": [["19abc"]], "mail": [[]], 
            "settle": [[c, "asked again"] for c in cards + [answered]], "later": [[c, "week"] for c in cards + [answered]],
            **{name: [[c, "And then?"] for c in cards + [answered]] for name in ("answer", "talk", "reply")}, "talk-task": [["t11", "Hm"]],
            "snooze": [[f"q:{c}", "day"] for c in cards] + [["t:t11", "day"]], "unsnooze": [[f"q:{c}"] for c in cards] + [["t:t11"]], "snoozes": [["{}"]],
            "ask": [["paint", "Another?"], ["paint", "Another?", "--looked", "the notes"], ["t11", "Another?"], ["paint", "Another?", "--plan", "--summary", "One", "--file", "07-paint"]],
            **{name: [["t11"], ["t12"]] for name in ("start", "open", "doing", "continue", "pause", "link", "done", "not-now", "bring-back", "unattended")}, "leftoff": [["t11", "Half done"]],
            "waiting": [["t11", "2030-01-01"]], "set": [["t11", "priority", "1"]], "find": [["Paint"]], "request": [["t11", "done"]], "look": [[]], "back": [["said"], ["held"], ["cards"], ["topics"]], "answer-run": [["hall"]], "room": [[]], "room-run": [["hall"]], "room-again": [["nope"]], "room-see": [["nope"]], "stale": [[], ["paint"], ["nope"]], "review-run": [["stale-look", "off"], ["stale-look", "now"], ["speed-look", "now"], ["monthly-review", "now"], ["monthly-review", "tonight"]], "person": [[], ["new-link"], ["close", "nope"], ["pictures", project]]}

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
                           env={"HOME": home, "PATH": f"{home}/.local/bin:/usr/bin:/bin", "TMPDIR": home, "TASK_SESSION_NO_FOCUS": "1", "HC_TERMINAL_ID": "t1", "CLAUDE_CODE_SESSION_ID": IDS[sid], **COMPILED})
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


for _name in [n for n in dir(ps.Sessions) if n.startswith("test_")]:
    setattr(EveryCommand, _name, None)  # only its helpers are wanted


if __name__ == "__main__":
    unittest.main()
