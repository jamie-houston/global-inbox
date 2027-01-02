"""What a session is shown of private words, and what the Overview is: the made-up home of `test_private_sessions.py`."""
import json
import os
import time
import unittest

import paths  # noqa: F401 (first: where the repo is)
import practice_lock

practice_lock.require()
import shapes
import test_private_sessions as ps
from test_private_sessions import IDS, PRIVATE_REPORT, SECRET


class Shown(ps.Sessions):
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
        for look in (["topic", "hall"], ["answers", "paint"], ["answers"]):  # nor since when: a line of its own words has its date, a covered one none
            lines = self.run_it("task-session", *look, sid="clean").split("\n")
            for n, line in enumerate(lines):
                if "(private: read it on the Mac)" in line:
                    self.assertNotRegex(line, r"\w{3} \d+, \d+:\d\d", look)
                    self.assertNotRegex(lines[n - 1] if lines[n - 1].startswith("- ") else "", r"(asked|answered) \w{3} \d+", look)
        self.assertTrue(all(SECRET in out for what, out in self.looks("launched", GI_PRIVATE="1").items() if what != "topics"))  # the guard lets this one open the words themselves

    def test_a_private_card_has_no_date_for_a_session_and_an_install_it_starts_takes_that(self):
        self.three()
        self.plan("clean", "Paint the hall")
        self.plan("dirty", f"{SECRET} plan", "08-door")
        for sid, dated in (("clean", [False, True]), (None, [True, True])):
            asked = json.loads(self.run_it("task-session", "questions", sid=sid))
            self.assertEqual(sorted("at" in q for q in asked), dated, sid)
            shapes.check("task-session-questions", asked)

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


for _name in [n for n in dir(ps.Sessions) if n.startswith("test_")]:
    setattr(Shown, _name, None)  # only its helpers are wanted


if __name__ == "__main__":
    unittest.main()
