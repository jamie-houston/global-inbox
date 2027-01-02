"""A made-up private word in every kind of thing that holds words, and then every place words come out: what a command prints to an ordinary session, the record, what goes to the phone and what its page makes of that. Each word is marked
with its kind, so a failure says which one got out and where. The phone is on, which `test_private_commands` never has; its `EveryCommand` gives
the list of `task-session` commands, so a new one is named there and only there. `gi`'s commands and the other programs are named here.

A new kind of thing that holds words goes in `scene`."""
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

from paths import PARTS, ROOT, made_up_settings
import practice_lock

practice_lock.require()
import still_running
import test_private_commands as ps
import test_road
from core import feed, hub, local_page, record, road, settings

NOTE = "private/Diary/a.md"
PLAIN = ("plaincard", "plainreport", "plaintopic")  # ordinary words: the phone has them, or nothing above was looked at
# words of a private session, or on a private card or topic: nothing but a session with private rights ever has them
KEPT = ("cardquestion", "cardchoice", "cardname", "plansummary", "plannotename", "planstep", "plantext", "taskcard", "cardreply", "plainreply",
        "settlereason", "reporttext", "reportresult", "reportleft", "addedresult", "addedleft", "topicname", "topicabout", "describedby",
        "blockedreason", "topicnotename", "topicnotetext", "sessionname", "talktask", "cameout", "howtosee", "picturewords")
# words an ordinary session or Jordy's terminal wrote that name a private note: whoever wrote them has them, the record and the phone don't
NAMING = ("namedcard", "namedchoice", "namedreport", "namedresult", "namedreply", "namedreason", "namedblocked", "nameddescribe", "namedsay", "namedask",
          "namedtask", "namedcameout", "namedpage")
# Jordy's answers to a private session: the session they are for gets them
ANSWERS = ("privateanswer", "heldanswer")
# A task's title that names a private note: sessions have it from the task list itself, so only the record and the phone are held to it
TITLES = ("namedtitle",)
# the test writes these into notes itself, so finding them there says nothing
PLANTED = ("plantext", "planstep", "topicnotetext")

# `gi`'s commands, run on the Mac as an ordinary session and on the hub over its copy. Each one there is has to be in one of the two
GI = {"add": [["Paint a door", "--repo", "nope"]], "answer": [["1", "blue"], ["{card}", "blue"]], "close": [["t1"]], "forget": [["nope"]], "jobs": [["--json"]],
      "look": [[]], "messages": [[], ["--json"]], "mixes": [[], ["--json"]], "phone": [[]], "queue": [[], ["--json"]], "questions": [[], ["--json"]], "runs": [[]], "view": [[], ["--json"]],
      "save": [["nope", "--mix", "nope"]], "buttons": [[], ["--json"], ["Overview", "Messages"], ["--reset"]], "show": [["1"], ["mac-1", "--json"]], "status": [[], ["--json"]], "stop": [[]], "sync": [[], ["--compare"]],
      "lines": [["mac"]], "picture": [["nope"]], "old-pictures": [[]],
      "alone": [[]]}
GI_NOT_RUN = {"run": "starts agents", "start": "starts agents", "try": "starts an agent", "fences": "only outside the lock these tests are in; it reads nothing of the record", "page": "serves the page: what it shows is looked at below",
              "shared": "reads only the repos in the setting `shared` and its own folders, nothing of the record; tests/test_shared.py",
              "take": "the hub's end of `sync`: what it is given is looked at below"}
# every program in bin/: run here, or why not
PROGRAMS = ("task-session", "gi", "session-start-hook", "front-desk-hook", "cost-facts")
NOT_RUN = {"ask-video": "asks another service about a video", "front-desk": "starts the front desk's Claude, with its own words only", "shared-desk": "starts the Claude the Front desk button opens, with its own words only",
           "global-inbox": "installs and tests the code", "job": "reads and writes its own run's folder only", "items": "reads the sources in the settings and nothing of the record; tests/test_items.py has who sees what", "private-guard": "judges a call; `session-start-hook`'s line is its own"}


def named(word):
    return f"{word}zz in {NOTE}"


class PrivateWord(ps.EveryCommand):
    def mark(self, word):
        return f"{word}zz"  # no word is inside another

    def scene(self):
        """An ordinary session, a private one, the phone on, and a marked word in every kind of thing."""
        w = self.mark
        for name, script in ps.LOGS.items():
            self.put(f"{self.home}/.local/bin/{name}", f'#!/bin/sh\nfor a in "$@"; do printf "%s " "$a"; done >> "$HOME/{name}.log"\n{script}\n', 0o755)
        record.Record(f"{self.home}/.local/state/gi", "mac").write(road.line(True))
        self.start("clean")
        self.start("dirty")
        for sid, title in (("clean", "Hang the door"), ("dirty", w("sessionname"))):
            self.put(f"{self.home}/.claude/projects/-x/{ps.IDS[sid]}.jsonl", "".join(json.dumps(line) + "\n" for line in (
                {"type": "user", "cwd": self.vault, "timestamp": "2026-01-01T00:00:00Z", "message": {"role": "user", "content": "go"}},
                {"type": "custom-title", "customTitle": title, "sessionId": ps.IDS[sid]},
                {"type": "assistant", "requestId": sid, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "message": {"model": "claude-sonnet-5", "usage": {"input_tokens": 10, "output_tokens": 10}, "content": []}})))
        self.turn("dirty")
        self.put(f"{self.state}/topics.jsonl", json.dumps({"ev": "new", "at": 1, "name": "hall", "title": w("plaintopic"), "about": "Paint it", "project": "paint"}) + "\n")
        self.put(f"{self.vault}/areas/work/paint/08-{w('plannotename')}.md", f"Paint the shed {w('plantext')}\n\n## Chunk 1: {w('planstep')}\n" + PARTS)
        self.board({"id": "t11", "description": f"Continue: mac {ps.IDS['clean']} {self.vault}"}, {"id": "t12"}, {"id": "t13", "title": named("namedtitle")})
        with open(f"{ROOT}/shapes/what-now-board.json") as f:
            self.put(f"{self.home}/board", json.dumps({**json.load(f), **json.loads(self.read(f"{self.home}/board"))}))
        task = lambda *args, sid="dirty", **env: self.run_it("task-session", *args, sid=sid, **env)
        key = lambda said: said.split(" as ")[1].split(";")[0]
        ask = lambda where, words, slug, *more, sid="dirty": key(task("ask", where, words, "--slug", slug, "--looked", "the notes", *more, sid=sid))

        # cards of a private session
        project = ask("paint", w("cardquestion"), w("cardname"), "--topic", "hall", "--choice", w("cardchoice"), "--choice", "no")
        done, lost = ask("paint", "Which one?", "done"), ask("t11", "Which other?", "lost")
        on_task = ask("t11", w("taskcard"), "open")
        plan = ask("paint", "Shed?", "shed", "--plan", "--summary", w("plansummary"), "--file", f"08-{w('plannotename')}", "--topic", "hall")
        task("reply", project, w("cardreply"))
        # cards of an ordinary one, and what a private one or a note's name makes private on them
        ordinary = [ask("paint", w("plaincard") if n == 0 else f"Which {n}?", f"plain-{n}", sid="clean") for n in range(5)]
        task("reply", ordinary[0], w("plainreply"))
        task("settle", ordinary[1], w("settlereason"))
        task("settle", ordinary[2], named("namedreason"), sid="clean")
        task("reply", ordinary[3], named("namedreply"), sid="clean")
        ask("paint", named("namedcard"), "naming", "--choice", named("namedchoice"), "--choice", "no", sid="clean")
        ask("t13", "Which side?", "titled", sid="clean")
        self.run_it("task-session", "answer", done, w("privateanswer"))
        self.run_it("task-session", "answer", ordinary[4], f"{named('namedtask')}")

        # reports, with no desk to take them
        self.put(f"{self.home}/busy", "")
        task("report", w("reporttext"), "--result", w("reportresult"), "--left", w("reportleft"))
        task("report", named("namedreport"), "--result", w("namedresult"), sid="clean")
        task("report", w("plainreport"), sid="clean")
        os.remove(f"{self.home}/busy")

        # topics: an ordinary one a private session is on, and a private one with ordinary things hung on it
        task("topic", "add", "hall", ps.IDS["dirty"], "--result", w("addedresult"), "--left", w("addedleft"))
        task("topic", "steps", "hall", f"08-{w('plannotename')}")
        task("topic", "describe", "hall", w("describedby"))
        task("topic", "blocked", "hall", w("blockedreason"))
        task("topic", "new", "Shed: a shed", sid="clean")
        task("topic", "describe", "shed", named("nameddescribe"), sid="clean")
        task("topic", "blocked", "shed", named("namedblocked"), sid="clean")
        self.run_it("task-session", "topic", "say", "hall", named("namedsay"))
        self.run_it("task-session", "topic", "ask", "paint", named("namedask"))
        for name in ("bench", "gate"):
            task("topic", "new", f"{name.title()}: a {name}", "--project", "paint", sid="clean")
            task("topic", "done", name, sid="clean")
        task("topic", "result", "bench", w("cameout"), "--see", w("howtosee"))
        task("topic", "result", "gate", named("namedcameout"), sid="clean")
        self.put(f"{self.home}/plain.html", "<p>A bench</p>")
        self.put(f"{self.home}/names.html", f"<p>{named('')}</p>")  # what is in the page is what makes it private
        task("topic", "picture", "bench", f"{self.home}/plain.html", w("picturewords"))
        task("topic", "picture", "gate", f"{self.home}/names.html", w("namedpage"), sid="clean")
        hidden = w("topicname")
        task("topic", "join", hidden, "--about", w("topicabout"))
        self.put(f"{self.vault}/areas/work/paint/{w('topicnotename')}.md", w("topicnotetext") + "\n\n## Chunk 1: one\n")
        task("topic", "steps", hidden, w("topicnotename"))
        task("topic", "add", hidden, "t12")
        ask("t12", "Which door?", "door", sid="clean")
        ask("paint", "Which wall?", "wall", "--topic", hidden, sid="clean")

        # Jordy's words to a private session, and an answer whose session ended without a word
        self.put(f"{self.state}/state.json", json.dumps({"main": ps.IDS["dirty"], "in_main": []}))
        ts = self.module()
        ts.app.running, ts.app.show = lambda sid: (True, {"address": "t1", "status": {"state": "idle"}}), lambda terminal: None
        ts.talk_task("t12", w("talktask"))
        cards = {c["key"]: c["id"] for c in ts.all_cards().values()}
        said = ts.said_line("answer", w("heldanswer"), key=lost, task="t11", about="Which other?", mark="x")
        ts.close_card(ts.find_card(lost), "answered", said, said=said["id"])
        ts.note_passed(said["id"], "sent", sid=ps.IDS["dirty"], start=0, at=time.time() - 600)
        self.put(f"{self.state}/state.json", json.dumps({"main": None, "in_main": []}))
        self.run_it("task-session", "look")  # writes what the phone gets of topics and projects
        for name in ps.LOGS:
            self.put(f"{self.home}/{name}.log", "")
        return self.commands(cards[project], cards[on_task], cards[plan], cards[done], said["id"])

    # --- where words come out

    def leaks(self, what, where, text, words):
        return [(what, where, word) for word in words if self.mark(word) in text]

    def phone_side(self, what, home):
        """Sync this home's record to a made-up hub and look at what went there and what the page makes of it. -> (leaks, the page)"""
        pair = test_road.Pair(f"{home}/pair")
        pair.mac = f"{home}/.local/state/gi"
        pair.open()
        pair.link.sync()
        copy = hub.Copy(pair.there, "mac")
        page = feed.show(pair.hermes.refresh().events, copy)
        idents = [c["id"] for c in page["cards"]] + [e["of"] for e in feed.of(feed.lines(copy), "view")]
        opened = [feed.plan([copy], ident) for ident in idents]
        shown = json.dumps([page, opened, feed.first_level(page["projects"], page["cards"])], ensure_ascii=False)
        everything = (*KEPT, *NAMING, *ANSWERS, *TITLES)
        return (self.leaks(what, "sent to the hub", "".join(pair.sent), everything)
                + self.leaks(what, "a file on the hub", "".join(test_road.everything_in(pair.there).values()), everything)
                + self.leaks(what, "the phone's page", shown, everything), shown)

    def browser_side(self, home):
        """The same for the page in this Mac's own browsers, as on a Mac without a server. -> (leaks, the page)"""
        path, folder = f"{home}/.config/gi/settings.json", f"{home}/.local/state/gi/local-page"
        there = json.loads(self.read(path)) if os.path.exists(path) else {}
        self.put(path, json.dumps({**{k: v for k, v in there.items() if k not in settings.AWAY}, "local_page": True}))
        self.execute(home, "task-session", "local-page", "read", CLAUDE_CODE_SESSION_ID="", HC_TERMINAL_ID="")
        mirror = local_page.Mirror(record.Record(f"{home}/.local/state/gi", "mac"), folder, local_page.Keys(folder).secret())
        page = local_page.shows(mirror, f"{home}/no-views.json")
        idents = [c["id"] for c in page["cards"]] + [e["of"] for e in feed.of(mirror.events, "view")]
        shown = json.dumps([page, [[feed.plan([mirror], ident), feed.linked([], [mirror], ident)] for ident in idents]], ensure_ascii=False)
        everything = (*KEPT, *NAMING, *ANSWERS, *TITLES)
        return self.leaks("local-page read", "the page in the browser", shown, everything), shown

    def after(self, what, home, args, printed):
        """Every place, after one command of an ordinary session."""
        everything = (*KEPT, *NAMING, *ANSWERS)
        out = self.leaks(what, "what it prints", printed, everything)
        out += self.leaks(what, "the record", self.read(f"{home}/.local/state/gi/record.jsonl"), (*everything, *TITLES))
        out += self.leaks(what, "a task", self.read(f"{home}/ssh.log"), KEPT)
        out += self.leaks(what, "a session", self.read(f"{home}/hc.log") + self.read(f"{home}/herdr-app.log"), KEPT)
        if args != ["back", "cards"]:  # there the cards go back into the notes, as they were before the record
            out += self.leaks(what, "a note", self.notes(home), [word for word in (*KEPT, *ANSWERS) if word not in PLANTED])
        return out + self.phone_side(what, home)[0]

    def setUp(self):
        super().setUp()
        self.alive = f"{tempfile.mkdtemp()}/alive"
        still_running.watch(self.alive)
        self.addCleanup(still_running.wait, self.alive)

    def execute(self, home, program, *args, given="", **env):
        env = {"HOME": home, "PATH": f"{home}/.local/bin:/usr/bin:/bin", "TMPDIR": home, "TASK_SESSION_NO_FOCUS": "1", "HC_TERMINAL_ID": "t1",
               "CLAUDE_CODE_SESSION_ID": ps.IDS["clean"], "PYTHONPATH": self.alive, **env}
        r = subprocess.run([sys.executable, f"{ROOT}/bin/{program}", *args], input=given, capture_output=True, text=True, cwd=home, env=env, timeout=60)
        self.assertNotIn("Traceback", r.stderr, (program, args))
        return r.stdout + r.stderr

    def copy_home(self, n):
        home = f"{self.home}-{n}"
        self.addCleanup(shutil.rmtree, home, True)
        self.addCleanup(still_running.wait, self.alive)  # first: a `gi sync` started beside a command may still be writing there
        shutil.copytree(self.home, home, symlinks=True, ignore_dangling_symlinks=True)
        return home

    def choices(self, program, *args):
        """The commands a program has, as it says when asked for one it hasn't."""
        said = self.execute(self.home, program, *args)
        return sorted(x.strip(" '") for x in said.split("choose from ", 1)[1].split(")")[0].split(","))

    def test_no_private_word_gets_out(self):
        commands = self.scene()
        # nothing new is left out without somebody saying so
        self.assertEqual(sorted(commands), self.choices("task-session", "no-such-command"), "name the new `task-session` command in EveryCommand.commands")
        topic_ways = {way[0] for way in commands["topic"]}
        ts = self.module()
        self.assertEqual(sorted(set(ts.TOPIC_VERBS) - topic_ways - {"queue", "take-in", "seen", "put"}), [], "name the new `topic` verb in EveryCommand.commands")
        self.assertEqual(sorted([*GI, *GI_NOT_RUN]), self.choices("gi", "no-such-command"), "name the new `gi` command in GI")
        self.assertEqual(sorted([*PROGRAMS, *NOT_RUN]), sorted(os.listdir(f"{ROOT}/bin")), "name the new program in bin/ in PROGRAMS")

        # every kind was made, the ordinary words reach the phone, and Jordy's own terminal reads the private ones
        on_mac = "".join(self.read(f"{self.home}/.local/state/gi/{name}") for name in ("private.jsonl", "record.jsonl"))
        on_mac += "".join(self.execute(self.home, "task-session", *look, CLAUDE_CODE_SESSION_ID="", HC_TERMINAL_ID="")
                          for look in (["messages"], ["cards"], ["topics", "--json"], ["projects"], ["plan", commands["plan"][2][0]]))
        on_mac += self.notes(self.home) + " ".join(os.listdir(f"{self.vault}/areas/work/paint")) + self.read(f"{self.home}/board")
        unmade = [word for word in (*KEPT, *NAMING, *ANSWERS, *TITLES) if self.mark(word) not in on_mac]
        self.assertEqual(unmade, [], "these words never got in, so nothing was tried with them")
        found, shown = self.phone_side("the scene", self.copy_home("scene"))
        self.assertEqual([word for word in PLAIN if self.mark(word) not in shown], [], "ordinary words that should be on the phone's page")

        more, shown = self.browser_side(self.copy_home("browser"))
        self.assertEqual([word for word in PLAIN if self.mark(word) not in shown], [], "ordinary words that should be on the page in the browser")
        found += more

        everything = [[name, *args] for name, ways in commands.items() for args in ways]

        def task_session(n):
            home, args = self.copy_home(n), everything[n]
            out = self.after(" ".join(args[:2]), home, args, self.execute(home, "task-session", *args))
            if args == ["back", "cards"]:  # and forward again
                os.remove(f"{home}/.local/state/task-session/cards.back")
                for folder, _, names in os.walk(f"{home}/Documents/mynotes/areas"):
                    for name in names:
                        os.utime(f"{folder}/{name}", (time.time() - 900,) * 2)
                out += self.after("back cards, then questions", home, ["questions"], self.execute(home, "task-session", "questions"))
            return out

        # the hub: a copy of the Mac's lines, read by the hub's own `gi`
        there = self.copy_home("hub")
        self.phone_side("the hub", there)
        made_up = f"{there}/.config/gi/settings.json"
        os.remove(made_up)
        made_up_settings(there, hub="here", machine="hermes")
        card = next(e["id"] for e in hub.Copy(f"{there}/pair/hermes", "mac").events if e.get("ev") == "card")
        ways = [[name, *[a.replace("{card}", card) for a in args]] for name, each in GI.items() for args in each]

        def gi(n):
            args, out = ways[n], []
            home = self.copy_home(f"gi{n}")
            out += self.after(f"gi {' '.join(args[:1])}", home, args, self.execute(home, "gi", *args))
            printed = self.execute(there, "gi", *args, GI_STATE=f"{there}/pair/hermes") if args[0] not in ("sync", "look", "phone", "add") else ""
            return out + self.leaks(f"gi {' '.join(args[:1])}", "what it prints on the hub", printed, (*KEPT, *NAMING, *ANSWERS))

        def start_hook():
            home = self.copy_home("start")
            event = json.dumps({"session_id": ps.IDS["other"], "source": "startup", "cwd": f"{home}/Documents/mynotes"})
            said = self.execute(home, "session-start-hook", "--guard", given=event, CLAUDE_CODE_SESSION_ID=ps.IDS["other"],
                                GI_PROJECT="paint", GI_ROLE="impl", GI_TOPIC=self.mark("topicname"))
            return self.after("session-start-hook", home, [], said)

        def stop_hook():
            home = self.copy_home("stop")
            event = json.dumps({"session_id": ps.IDS["clean"], "transcript_path": f"{home}/.claude/projects/-x/{ps.IDS['clean']}.jsonl"})
            return self.after("front-desk-hook", home, [], self.execute(home, "front-desk-hook", given=event, FRONT_DESK_STATE=f"{home}/desk"))

        def costs():
            home = self.copy_home("cost")
            said = self.execute(home, "cost-facts", "--no-write", "--out", f"{home}/cost")
            self.assertIn("paint", said, "cost-facts read no session")
            return self.after("cost-facts", home, [], said)

        with ThreadPoolExecutor(6) as pool:
            jobs = [*[pool.submit(one) for one in (start_hook, stop_hook, costs)], *[pool.submit(gi, n) for n in range(len(ways))], *[pool.submit(task_session, n) for n in range(len(everything))]]
            found += [x for job in jobs for x in job.result()]
        self.assertEqual(sorted(set(found)), [], "(command, where, the kind of private word that got out)")


for _name in [n for n in dir(ps.EveryCommand) if n.startswith("test_") and n != "test_no_private_word_gets_out"]:
    setattr(PrivateWord, _name, None)  # only their helpers are wanted


if __name__ == "__main__":
    unittest.main()
