"""Topics: whose turn it is, worked out from what happens anyway, on a made-up vault and clock."""
import ast
import importlib.machinery
import json
import inspect
import re
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

from paths import made_up_settings, part, ROOT, stand_in
import practice_lock

practice_lock.require()

ts = importlib.machinery.SourceFileLoader("ts", f"{ROOT}/bin/task-session").load_module()
A, B = "11111111-1111-1111-1111-111111111111", "22222222-2222-2222-2222-222222222222"
MIN, DAY = 60, 86400
PATCHED = ("VAULT", "STATE", "PROJECTS", "SESSIONS", "hermes", "terminals", "running", "run", "to_main", "alive", "SETTLE")


def locked(name):
    with open(os.path.join(ts.STATE, name), "w") as f:
        try:
            ts.fcntl.flock(f, ts.fcntl.LOCK_EX | ts.fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    return False


class Base(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = os.path.realpath(d.name)
        real = {n: getattr(part(ts, n), n) for n in PATCHED}
        self.addCleanup(lambda: [setattr(part(ts, n), n, v) for n, v in real.items()])
        clock = time.time
        self.addCleanup(lambda: setattr(ts.time, "time", clock))
        env = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(env)))
        ts.VAULT, ts.STATE = f"{self.root}/vault", f"{self.root}/state"
        ts.app.PROJECTS, ts.app.SESSIONS = f"{self.root}/projects", f"{self.root}/sessions"
        for path in (f"{ts.VAULT}/areas/x/proj/stories", f"{ts.app.PROJECTS}/p", ts.app.SESSIONS, ts.STATE):
            os.makedirs(path)
        open(f"{ts.VAULT}/areas/x/proj/stories/README.md", "w").close()
        ts.write(f"{ts.VAULT}/areas/x/proj/proj.md", "---\ntype: project\narea: x\nstatus: active\ntodoist-label: proj\n---\n")
        self.inbox = f"{ts.VAULT}/areas/x/proj/proj inbox.md"
        ts.write(self.inbox, "## FOR JORDY\n\n## FROM JORDY\n")
        self.columns, self.status, self.sent = {"todo": [], "doing": [], "done": []}, {}, []
        self.away = False
        ts.hermes = self.hermes
        ts.app.alive = lambda pid: True
        ts.app.terminals = lambda wait=None: [{"address": f"t{pid}", "foreground": {"pid": pid}, "status": {"state": st}} for pid, st in self.status.items()]
        ts.app.run = lambda argv, **kw: self.sent.append(argv)
        ts.to_main = lambda message, focus=True: None
        ts.SETTLE = 0  # works and idle are written at once here; `Looking` has the two minutes

    def hermes(self, script, *args, **_):
        if self.away:
            raise ts.Stop("ssh: connect to host 192.0.2.22 port 22: No route to host")
        if args[:1] == ("board",):
            return json.dumps({"columns": self.columns})
        if script == "calendar-ahead.py":
            return "[]"
        t = next(t for items in self.columns.values() for t in items if t["id"] == args[1])
        t["description"] = args[3] if args[2] == "--description" else f"{t['description']}\n\n{args[3]}"

    def note(self, text):
        """The inbox note as somebody wrote it, a while ago; then a command takes its cards."""
        ts.write(self.inbox, text)
        os.utime(self.inbox, (0, 0))
        ts.take_cards()

    def task(self, tid, title, due=None, folder=None, column="todo"):
        self.columns[column].append({"id": tid, "title": title, "description": "", "folder": folder, "topics": [], "project": None, "area": "x", "due": due, "n": 1})

    def session(self, sid, topic, status="working", pid=1, said="go"):
        """What the hook, Claude and Herdr leave behind when a session starts."""
        self.record(sid, {"project": "proj", "role": "impl", "from": "launch", "topic": topic})
        with open(f"{ts.app.SESSIONS}/{pid}.json", "w") as f:
            json.dump({"pid": pid, "sessionId": sid}, f)
        self.status[pid] = status
        self.speaks(sid, "user", said)
        ts.look()

    def record(self, sid, what):
        started = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(ts.time.time()))
        ts.write(f"{ts.STATE}/sessions.json", json.dumps({**self.saved(), sid: {**what, "started": started}}))
        ts.take_topics()  # what the hook does next: a topic moves from there into the record

    def saved(self):
        try:
            return json.loads(ts.read(f"{ts.STATE}/sessions.json"))
        except FileNotFoundError:
            return {}

    def speaks(self, sid, who, text, entry="cli"):
        at = ts.datetime.datetime.fromtimestamp(ts.time.time(), ts.datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
        with open(f"{ts.app.PROJECTS}/p/{sid}.jsonl", "a") as f:
            f.write(json.dumps({"type": who, "timestamp": at, "entrypoint": entry, "cwd": ts.VAULT, "message": {"content": text}}) + "\n")

    def ends(self, pid=1):
        os.remove(f"{ts.app.SESSIONS}/{pid}.json")
        self.status.pop(pid)

    def later(self, seconds):
        now = ts.time.time() + seconds
        ts.time.time = lambda: now

    def be(self, sid):
        os.environ["CLAUDE_CODE_SESSION_ID"] = sid

    def topic(self, name="phone-page"):
        return next((t for t in ts.topics()["topics"] if t["name"] == name), None)

    def state(self, name="phone-page"):
        return ts.record_topics.group(self.topic(name))  # whose turn: a list's heading


class Turns(Base):
    def test_a_topic_goes_round_by_what_its_session_does_and_no_topic_command(self):
        """Criterion 2: the card, the answer, the report and the closing move it; `join` is what `launch` runs."""
        self.task("t2", "The page", folder="areas/x/proj")
        ts.topic_join("phone-page", "Answer from the phone", "proj")
        self.assertEqual(self.state(), "planned")
        self.session(A, "phone-page")
        t = self.topic()
        self.assertEqual((self.state(), t["title"]), ("runs", "Phone page"))
        self.be(A)
        ts.ask("t2", "Red or blue?", None, ["Red", "Blue"])
        self.assertEqual({q["topic"] for q in ts.open_questions()}, {"phone-page"})
        t = self.topic()
        self.assertEqual((t["state"], t["line"], [c["id"] for c in t["cards"]]), ("needs", "Red or blue?", ["q:proj:q-t2-1"]))
        ts.answer("proj:q-t2-1", "Red")
        t = self.topic()
        self.assertEqual((t["state"], [(x["about"], x["text"]) for x in t["said"]]), ("works", [("Red or blue?", "Red")]))
        ts.report("build: done, 14 files, mac-85", "The page is on.", "A test with a trick page.")
        self.status[1] = "done"
        t = self.topic()
        self.assertEqual((t["turn"], t["line"], t["left"]), ("desk", "Its session has reported and is being checked", ["A test with a trick page."]))
        self.ends()
        t = self.topic()
        self.assertEqual((self.state(), [c["text"] for c in t["came"]]), ("planned", ["The page is on."]))

    def test_a_report_without_plain_words_shows_its_first_line(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.be(A)
        ts.report("First line.\nSecond line.")
        self.ends()
        self.assertEqual(self.topic()["came"][0]["text"], "First line.")

    def test_a_session_killed_before_it_reports_is_stopped_and_says_so(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.ends()
        self.later(5 * MIN)
        t = self.topic()
        self.assertEqual((t["state"], t["turn"]), ("stopped", "desk"))
        self.assertIn("ended without a report", t["line"])

    def test_a_long_cards_line_is_its_first_words_without_the_marks(self):
        ts.topic_join("phone-page", "x")
        item = "### [w]\n**Which ideas should we add?** The work one was compared.\n\n- A `long` list\nTopic: phone-page\n\n**Answer:**\n"
        self.note(f"## FOR JORDY\n\n{item}\n## FROM JORDY\n")
        t = self.topic()
        self.assertEqual(t["line"], "Which ideas should we add?")
        self.assertIn("A `long` list", t["cards"][0]["text"])  # opened, it is all there
        ts.answer("proj:w", "yes")
        self.note(f"## FOR JORDY\n\n{item.replace('**Which ideas should we add?**', 'Is **this** it?')}\n## FROM JORDY\n")
        self.assertEqual(self.topic()["line"], "Is this it?")

    def test_a_question_comes_before_a_task_that_is_due(self):
        self.task("t1", "Aardvark", due=time.strftime("%Y-%m-%d"))
        ts.topic_join("phone-page", "x")
        ts.topic_log("for", "phone-page", todo="t1")
        self.note("## FOR JORDY\n\n### [w]\nRed or blue?\nTopic: phone-page\n\n**Answer:**\n\n## FROM JORDY\n")
        self.assertEqual([c["text"] for c in self.topic()["cards"]], ["Red or blue?", "Aardvark"])

    def test_tidying_a_topic_by_hand_does_not_make_it_newer(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.be(A)
        ts.report("done")
        self.ends()
        at = self.topic()["at"]
        self.later(6 * DAY)
        ts.write(f"{ts.VAULT}/areas/x/proj/49-answers.md", "x")
        ts.topic_add("phone-page", "49-answers")
        ts.topic_add("phone-page", A, "The page is on.")
        self.assertEqual((self.topic()["at"], self.state()), (at, "planned"))

    def test_the_last_session_counts_not_an_older_one_that_never_reported(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.ends()
        self.later(MIN)
        self.session(B, "phone-page", pid=2)
        self.assertEqual(self.state(), "runs")
        self.be(B)
        ts.report("done")
        self.ends(2)
        self.assertEqual(self.state(), "planned")

    def test_thirty_idle_minutes_with_nothing_asked_is_stopped(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", "idle")
        self.later(28 * MIN)
        self.assertEqual((self.state(), self.topic()["line"]), ("waits", "Its session is idle"))
        self.later(4 * MIN)
        self.assertEqual(self.state(), "desk")
        self.assertIn("idle", self.topic()["line"])
        self.status[1] = "working"  # A long command: nothing written for half an hour, but at work
        self.assertEqual(self.state(), "runs")

    def test_a_session_stopped_at_a_permission_question_is_jordys_turn(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", "blocked")
        t = self.topic()
        self.assertEqual((t["turn"], t["cards"]), ("you", []))
        self.assertIn("own window", t["line"])

    def test_an_answer_nobody_has_taken_is_stopped_until_a_session_is_there(self):
        """Criterion 4, for a card in a project's inbox and for one on a task."""
        ts.topic_join("phone-page", "x")
        ts.topic_join("work-comparison", "y")
        self.task("t1", "loose")
        self.session(A, "phone-page")
        self.be(A)
        ts.write(f"{ts.VAULT}/areas/x/proj/stories/50-topics.md", "Topics\n")
        ts.ask_plan("proj", "Plan 50 is ready", ["one"], "50-topics")
        self.assertEqual({q["topic"] for q in ts.open_questions()}, {"phone-page"})
        self.session(B, "work-comparison", pid=2)
        self.be(B)
        ts.ask("t1", "Which day?")  # no project: the task goes on the topic too
        self.assertEqual([self.state(), self.state("work-comparison")], ["you", "you"])
        self.ends(1)
        self.ends(2)
        ts.answer("proj:plan-50-topics", "Approved")
        ts.answer(ts.json.loads(ts.questions())[0]["key"], "Friday")
        for name in ("phone-page", "work-comparison"):
            t = self.topic(name)
            # an approved plan is the desk's to start, and the screens say Planned; the other answer is for it to hand on
            self.assertEqual(ts.record_topics.group(t), {"phone-page": "planned", "work-comparison": "desk"}[name], (t["state"], t["line"]))
        self.later(MIN)
        self.session("33333333-1111-1111-1111-111111111111", "phone-page", pid=3)
        self.assertEqual(self.state(), "runs")
        self.be("33333333-1111-1111-1111-111111111111")
        ts.report("done")  # it left the card where it was: its report says the answer was taken
        self.ends(3)
        self.assertEqual(self.state(), "planned")

    def test_an_answered_card_without_a_topic_shows_too_once_its_project_has_nobody(self):
        self.note("## FOR JORDY\n\n### [scope]\nLeave it?\n\n**Answer:**\n\n### [old]\nBefore the record.\n\n**Answer:** yes\n")
        ts.answer("proj:scope", "yes")
        self.assertEqual(ts.topics()["loose"], [])  # half an hour for somebody to take it
        self.later(31 * MIN)
        self.assertEqual([(x["key"], x["text"], x["about"]) for x in ts.topics()["loose"]], [("proj:scope", "yes", "Leave it?")])
        self.session(A, None)  # A session on that project is there
        self.assertEqual(ts.topics()["loose"], [])

    def test_a_card_put_off_is_not_jordys_turn_and_not_stopped(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.be(A)
        ts.write(f"{ts.VAULT}/areas/x/proj/stories/50-topics.md", "Topics\n")
        ts.ask_plan("proj", "Plan 50 is ready", ["one"], "50-topics")
        self.ends()
        ts.snooze("q:proj:plan-50-topics", "day")
        self.assertEqual(self.state(), "waits")
        ts.unsnooze("q:proj:plan-50-topics")
        ts.later("proj:plan-50-topics", "week")
        self.assertEqual(self.state(), "waits")

    def test_a_claude_p_inside_a_topics_session_is_not_its_session(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.be(A)
        ts.report("done")
        self.ends()
        self.later(MIN)
        self.record(B, self.saved()[A])
        self.speaks(B, "user", "2+2", entry="sdk-cli")
        self.assertEqual(self.state(), "planned")


class Desk(Base):
    """Plan 102, chunk 1: the front desk is told once of what nobody has, and after a day it is the user's turn."""

    def setUp(self):
        super().setUp()
        self.typed = []
        for name, stand_in in (("to_front_desk", lambda mid, text, own=None, unsure=None: self.typed.append(text) or "a-desk"),):
            self.addCleanup(setattr, ts, name, getattr(ts, name))
            setattr(ts, name, stand_in)
        self.addCleanup(setattr, ts.awake_mac, "fully", ts.awake_mac.fully)
        ts.awake_mac.fully = lambda: True
        self.addCleanup(setattr, ts, "HAS_DESK", ts.HAS_DESK)
        ts.HAS_DESK = True
        self.addCleanup(setattr, ts, "why_private", ts.why_private)
        ts.why_private = lambda sid, at: None  # ordinary sessions, so what they ask is no private card

    def told(self):
        self.typed.clear()
        ts.tell_desk_waiting()
        return " ".join(self.typed)

    def answered(self, private=False):
        ts.topic_join("phone-page", "x")
        if private:  # asked by a session that may show no words
            open_, ts.why_private = ts.why_private, lambda *a: "it read a private note"
        ts.ask("proj", "Red or blue?", slug="colour", topic="phone-page")
        if private:
            ts.why_private = open_
        ts.answer("proj:colour", "Red")

    def test_an_untaken_answer_is_told_once_after_ten_minutes_and_is_jordys_after_a_day(self):
        self.answered()
        self.assertEqual(self.told(), "")
        self.later(11 * MIN)
        self.assertIn("proj:colour", self.told())
        self.assertNotIn("Red", self.typed[0])  # which one, never the words
        self.assertEqual(ts.answers(ids=True), "")  # the desk's hook doesn't say it a second time
        self.later(MIN)
        self.assertEqual(self.told(), "")  # once, also after a restart: what was told is on disk
        self.assertEqual(self.topic()["turn"], "desk")
        self.later(DAY)
        self.assertEqual(self.topic()["turn"], "you")

    def test_an_answer_older_than_a_day_is_never_sent(self):
        self.answered()
        self.later(3 * DAY)
        self.assertEqual(self.told(), "")

    def test_a_session_that_stops_without_a_report_is_told_once(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", "idle")
        self.later(20 * MIN)
        self.assertEqual(self.told(), "")
        self.later(11 * MIN)
        self.assertIn("sat idle", self.told())
        self.assertEqual(self.told(), "")

    def test_a_private_topic_sends_nothing_and_is_jordys_turn(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.ends()
        ts.topic_log("hidden", "phone-page", hidden=True)
        self.later(31 * MIN)
        self.assertEqual(self.told(), "")

    def test_a_sleeping_session_is_never_told(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", "idle")
        ts.put_session(A, state="paused", status=None)
        self.ends()
        self.later(31 * MIN)
        self.assertEqual(self.told(), "")

    def test_a_private_answer_stays_jordys_and_sends_nothing(self):
        self.answered(private=True)
        self.later(11 * MIN)
        self.assertEqual(self.told(), "")
        self.assertEqual(self.topic()["turn"], "you")
        self.assertNotIn("read your answer", self.topic()["act"])  # it is their own: they are to bring it to a session

    def test_a_topic_always_has_one_thing_to_say(self):
        ts.topic_new("Shed: Paint it", "proj")
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.assertEqual([t["title"] for p in ts.glance()["projects"] for t in p["topics"] if not (t["act"] and t["since"])], [])

    def test_every_branch_says_whose_turn_it_is(self):
        """A new branch of `stands` can't be added without a turn, a next thing and a since."""
        with open(ts.record_topics.__file__) as f:
            branches = next(n for n in ast.parse(f.read()).body if getattr(n, "name", "") == "_stands")
        returns = []

        def walk(node):
            if isinstance(node, ast.Return):
                returns.append(node.value)
            elif not isinstance(node, (ast.Lambda, ast.FunctionDef)) or node is branches:
                for child in ast.iter_child_nodes(node):
                    walk(child)

        walk(branches)
        self.assertGreater(len(returns), 15)
        for value in returns:
            self.assertEqual(len(getattr(value, "elts", ())), 7, ast.dump(value)[:200])
            turns = [value.elts[3].body, value.elts[3].orelse] if isinstance(value.elts[3], ast.IfExp) else [value.elts[3]]
            self.assertLessEqual({getattr(t, "value", None) for t in turns}, set(ts.record_topics.TURN), ast.unparse(value))
            none = lambda e: isinstance(e, ast.Constant) and e.value in (None, "")
            self.assertFalse(none(value.elts[5]), f"no since: {ast.unparse(value)}")
            self.assertFalse(none(value.elts[4]) and none(value.elts[1]), f"nothing to do and no line that says it: {ast.unparse(value)}")

    def reported(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.be(A)
        ts.report("built", "It is built.", "The install.")
        self.status[1] = "done"
        ts.look()

    def test_a_hold_the_record_knows_of_never_becomes_the_owners_turn(self):
        """A finished session is kept open while its release waits for a day: the desk has nothing to do before it, and the owner neither."""
        self.reported()
        self.later(MIN)
        ts.topic_blocked("phone-page", "The install is on Monday", until=time.strftime("%Y-%m-%d", time.localtime(ts.time.time() + 5 * DAY)))
        self.later(2 * DAY)
        self.assertEqual((self.topic()["state"], self.topic()["turn"]), ("blocked", "waits"))
        self.assertIn("The install is on Monday", self.topic()["line"])
        self.later(3 * DAY + MIN)
        ts.look()
        self.assertEqual(self.topic()["turn"], "desk")  # the day is there: its own day starts now, not at the report
        self.later(DAY + MIN)
        self.assertEqual(self.topic()["turn"], "you")

    def test_a_report_after_the_hold_is_the_desks_for_a_day_and_then_waits(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.later(MIN)
        ts.topic_blocked("phone-page", "The install is on Monday", until=time.strftime("%Y-%m-%d", time.localtime(ts.time.time() + 5 * DAY)))
        self.later(MIN)
        self.be(A)
        ts.report("built", "It is built.", "The install.")
        self.status[1] = "done"
        ts.look()
        self.assertEqual(self.topic()["turn"], "desk")
        self.later(DAY + MIN)
        self.assertEqual(self.topic()["turn"], "waits")

    def test_since_is_when_it_began_to_work_not_when_its_line_was_written_again(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        row = lambda: next(t for p in ts.glance()["projects"] for t in p["topics"])
        began = row()["since"]
        self.later(5 * MIN)
        ts.put_session(A, name="another title")
        self.assertEqual((row()["turn"], row()["since"]), ("runs", began))

    def test_what_a_hook_told_another_desk_is_not_typed_to_the_new_one(self):
        """The new desk's own hook says it at the end of its first turn, so typed too it would be there twice."""
        self.answered()
        self.later(11 * MIN)
        os.environ["FRONT_DESK_STATE"] = f"{self.root}/front-desk"
        os.makedirs(f"{self.root}/front-desk")
        ts.write(f"{self.root}/front-desk/an-older-desk.json", json.dumps({"answers": ts.answers(ids=True).split()}))
        self.assertEqual(self.told(), "")

    def test_a_session_whose_card_is_on_no_topic_waits_and_is_not_told(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", "idle")
        ts.topic_new("Old dashboard: Drop it", "proj")
        self.be(A)
        ts.ask("proj", "Red or blue?", slug="colour", topic="old-dashboard")
        self.later(31 * MIN)
        self.assertEqual(self.told(), "")
        ts.answer("proj:colour", "Red")  # nobody has it: that is what is told, not its session beside it
        ts.put_session(A, state="ended")
        self.ends()
        self.later(31 * MIN)
        self.assertEqual(self.told().count("task-session"), 1)

    def test_a_topic_that_asks_to_be_closed_has_the_button_and_closes_nothing_itself(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.be(A)
        ts.report("done", "The page is live.", "Optional: a second colour.", unfinished=True)
        self.ends()
        ts.look()
        self.later(30 * DAY)
        row = next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"])
        self.assertEqual((row["state"], [b["id"] for b in ts.buttons.of("topic", {**row, "project": "proj"}, False)["show"]]), ("needs", ["done"]))

    def test_with_no_front_desk_no_session_is_said_to_be_the_desks_to_close(self):
        ts.HAS_DESK = False
        self.reported()
        row = next(t for p in ts.glance()["projects"] for t in p["topics"])
        self.assertNotIn("desk", " ".join([row["act"], row["line"], *(e["kept"] for e in row["sessions"])]))

    def test_every_reason_a_session_is_kept_says_whose_turn_it_is(self):
        source = inspect.getsource(ts.record_topics.kept_for)
        said = set(re.findall(r'(?<!")"([A-Z][^"\n]+)"(?!")', source)) | {"Yours, on no topic"}
        self.assertEqual(said, set(ts.record_topics.KEPT_TURN))
        self.assertLessEqual(set(ts.record_topics.KEPT_TURN.values()), set(ts.record_topics.GROUPS))

    def test_a_shut_desk_gets_it_when_it_opens_and_a_session_at_rest_is_not_working_now(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", "idle")
        row = lambda: next(t for p in ts.glance()["projects"] for t in p["topics"])
        self.assertEqual(row()["turn"], "waits")  # "done…" and at rest: not "Working now"
        self.later(31 * MIN)
        self.assertEqual((row()["turn"], row()["act"]), ("desk", "see why its session sits idle, when the front desk opens"))

    def test_an_open_desk_is_known_before_it_ever_asked_or_reported_anything(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", "idle")
        self.record(B, {"project": "none", "role": "desk", "from": "launch"})
        with open(f"{ts.app.SESSIONS}/2.json", "w") as f:
            json.dump({"pid": 2, "sessionId": B}, f)
        self.status[2] = "idle"
        self.later(31 * MIN)
        ts.look()
        row = next(t for p in ts.glance()["projects"] for t in p["topics"])
        self.assertEqual((row["turn"], row["act"]), ("desk", "see why its session sits idle"))

    def test_a_topic_with_only_optional_things_left_asks_whether_to_close_it(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.be(A)
        ts.report("done", "The page is live.", "Optional: a second colour.", unfinished=True)
        self.ends()
        t = self.topic()
        self.assertEqual((t["state"], t["turn"], t["line"]), ("needs", "you", "This looks done. Close it?"))
        ts.topic_done("phone-page")
        self.assertEqual(self.state(), "done")

    def test_with_no_front_desk_nothing_is_with_it(self):
        ts.HAS_DESK = False
        self.answered()
        self.later(11 * MIN)
        self.assertEqual((self.told(), self.topic()["turn"]), ("", "you"))


class Leaving(Base):
    def result(self, name="phone-page"):
        ts.topic_join(name, "x")
        self.session(A, name)
        self.be(A)
        ts.report("done")
        self.ends()

    def test_a_result_stays_until_it_is_marked_done_and_a_stopped_one_becomes_yours_after_a_day(self):
        self.result()
        ts.topic_join("old-dashboard", "y")
        self.session(B, "old-dashboard", pid=2)
        self.ends(2)
        self.later(8 * DAY)
        self.assertEqual((self.state(), self.state("old-dashboard")), ("planned", "you"))

    def test_done_takes_it_off_and_anything_new_brings_it_back(self):
        self.result()
        self.later(MIN)
        ts.topic_done("phone-page")
        self.assertEqual(self.state(), "done")
        self.later(MIN)
        self.session(B, "phone-page", pid=2)
        self.assertEqual(self.state(), "runs")

    def test_done_asks_for_an_open_card_and_a_working_session_first(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        with self.assertRaisesRegex(ts.Stop, "still working"):
            ts.topic_done("phone-page")
        self.be(A)
        ts.write(f"{ts.VAULT}/areas/x/proj/stories/50-topics.md", "Topics\n")
        ts.ask_plan("proj", "Plan 50 is ready", ["one"], "50-topics")
        self.ends()
        for hide in (lambda: None, lambda: ts.snooze("q:proj:plan-50-topics", "day")):
            hide()
            with self.assertRaisesRegex(ts.Stop, "Plan 50 is ready"):
                ts.topic_done("phone-page")

    def test_a_linked_task_neither_stops_done_nor_brings_it_back(self):
        self.task("t7", "Tick me", due="2000-01-01")
        self.result()
        ts.topic_add("phone-page", "t7")
        self.assertEqual([c["text"] for c in self.topic()["cards"] if c["needs"]], ["Tick me"])
        self.later(MIN)
        ts.topic_done("phone-page")
        self.assertEqual(self.state(), "done")

    def test_an_undated_task_is_left_and_not_jordys_turn(self):
        self.task("t7", "Some day")
        self.result()
        ts.topic_add("phone-page", "t7")
        t = self.topic()
        self.assertEqual((ts.record_topics.group(t), t["left"]), ("planned", ["Some day"]))


class Names(Base):
    def test_a_new_name_needs_words_and_a_known_one_joins(self):
        with self.assertRaisesRegex(ts.Stop, "--about"):
            ts.topic_join("phone-page")
        self.assertEqual(ts.topic_join("T3 Code", "Compare it"), "t3-code")
        self.assertEqual(ts.topic_join("t3-code"), "t3-code")
        self.assertEqual((self.topic("t3-code")["title"], self.topic("t3-code")["about"]), ("T3 Code", "Compare it"))
        self.assertRaises(ts.Stop, ts.topic_new, "T3 code: again")
        ts.topic_new("Old dashboard: Check it: then drop it", "proj")
        t = self.topic("old-dashboard")
        self.assertEqual((t["title"], t["about"], t["project"]), ("Old dashboard", "Check it: then drop it", "proj"))
        self.assertRaises(ts.Stop, ts.topic_new, "Typo: x", "porj")
        os.makedirs(f"{ts.VAULT}/private")
        ts.write(f"{ts.VAULT}/private/secret.md", "x")
        ts.topic_new("Path: x")
        self.assertRaises(ts.Stop, ts.topic_add, "path", "../private/secret")  # never looked for there
        for bad in ("", "!!", "new: x", "done: x", "no colon"):
            self.assertRaises(ts.Stop, ts.topic_new, bad)
        for bad in (ts.topic_done, ts.topic_reopen, lambda n: ts.topic_add(n, "t1")):
            self.assertRaises(ts.Stop, bad, "no-such")

    def test_a_new_title_is_read_and_the_name_stays(self):
        ts.topic_join("shed-roof", "Find out")
        ts.topic_rename("shed-roof", "The  shed roof")
        t = self.topic("shed-roof")
        self.assertEqual((t["title"], t["about"]), ("The shed roof", "Find out"))
        self.assertRaises(ts.Stop, ts.topic_rename, "shed-roof", "  ")
        os.environ["GI_PRIVATE"] = "1"
        self.assertRaisesRegex(ts.Stop, "private", ts.topic_rename, "shed-roof", "Other words")
        self.assertEqual(self.topic("shed-roof")["title"], "The shed roof")

    def test_a_private_topic_keeps_its_new_title_out_of_the_record(self):
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("quiet-one", "Made up")
        ts.topic_rename("quiet-one", "Marmalade plans")
        self.assertEqual(self.topic("quiet-one")["title"], "Marmalade plans")
        kept = {name: ts.read(os.path.join(folder, name)) for folder, _, files in os.walk(ts.STATE) for name in files}
        self.assertEqual([name for name, text in kept.items() if "Marmalade plans" in text], ["private.jsonl"])
        del os.environ["GI_PRIVATE"]
        self.assertEqual([ts.may_go([words]) for words in ("Paint", "the marmalade plans")], ["yes", "there is a private word in it"])

    def test_a_note_and_a_session_from_before_hang_on_it(self):
        ts.topic_join("video-review", "Ask about a video")
        ts.write(f"{ts.VAULT}/areas/x/proj/taxes.md", "x")
        ts.topic_add("video-review", "taxes")  # looks like a task id; there is a note of that name
        os.makedirs(f"{ts.VAULT}/private")
        ts.write(f"{ts.VAULT}/private/secret note.md", "x")
        self.assertRaises(ts.Stop, ts.topic_add, "video-review", "secret note")
        self.session(A, None)
        self.be(A)
        ts.report("ask-video LINK is live (mac-86)")
        self.ends()
        ts.topic_add("video-review", A, "Asking about a video works.", "Nothing.")
        t = self.topic("video-review")
        self.assertEqual((self.state("video-review"), t["came"][0]["text"], t["notes"], t["left"]), ("desk", "Asking about a video works.", ["taxes"], ["Nothing."]))  # it reported before it was put on the topic
        self.assertEqual(self.saved()[A]["role"], "impl")
        ts.put_record(A, "none", "put-in")  # Put in… keeps the topic
        self.assertEqual(ts.record_topics.on_topics(ts.session_lines(), ts.topics_kept()[0])[A], "video-review")
        self.assertRaises(ts.Stop, ts.topic_add, "video-review", B)

    def test_a_broken_line_in_the_old_file_stops_nothing_and_it_is_set_aside(self):
        with open(f"{ts.STATE}/topics.jsonl", "w") as f:
            f.write('{"ev": "new", "at": 1, "name": "phone-page", "title": "Phone page", "about": "x"}\n{"ev": "done", "name"\n{"ev": "done"}\n[1]\n')
        ts.take_topics()
        self.assertEqual((self.state(), self.topic()["title"]), ("planned", "Phone page"))
        self.assertFalse(os.path.exists(f"{ts.STATE}/topics.jsonl"))
        self.assertEqual(len(os.listdir(f"{ts.STATE}/aside")), 1)

    def test_the_list_opens_with_hermes_away_and_says_how_old_todoist_is(self):
        """Criterion 6: with a list read before, and with none ever."""
        ts.topic_join("work-comparison", "Learn from it")
        self.away = True
        data = ts.topics()
        self.assertEqual((data["tasks_as_of"], [t["state"] for t in data["topics"]]), ("never", ["idea"]))
        self.away = False
        self.task("t7", "Tick me", due="2000-01-01")
        ts.topic_add("work-comparison", "t7")
        ts.topics()
        self.away = True
        data = ts.topics()
        self.assertRegex(data["tasks_as_of"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d$")
        self.assertEqual([c["text"] for c in data["topics"][0]["cards"]], ["Tick me"])
        self.assertIn("Todoist", ts.topics_text(data).split("\n")[0])
        self.assertRaises(ts.Stop, ts.cards)  # the number on Needs you still refuses to come from an old list

    def test_topics_change_no_number_and_the_cards_carry_the_name(self):
        """Criterion 5's half that a test can hold: the same cards count, with and without a topic."""
        self.task("t2", "The page", folder="areas/x/proj", due="2000-01-01")
        ts.ask("t2", "Ship it?", "yesno")
        before = ts.cards()
        ts.topic_join("phone-page", "x")
        ts.topic_add("phone-page", "t2")
        after = ts.cards()
        self.assertEqual(after["front_desk"], before["front_desk"])
        self.assertEqual([i.get("topic") for i in before["items"]], [None, None])
        self.assertEqual([i.get("topic") for i in after["items"]], ["phone-page", "phone-page"])

    def test_typed_it_prints_the_list_and_one_topic(self):
        self.task("t7", "Tick me", due="2000-01-01")
        ts.topic_new("Phone page: Answer from the phone", "proj")
        ts.topic_add("phone-page", "t7")
        ts.topic_new("Old dashboard: Drop it")
        text = ts.topics_text(ts.topics())
        self.assertRegex(text, r"PLANNED\n(.*\n)*.*Old dashboard +Drop it")
        self.assertRegex(ts.topic_text("Phone page"), r"(?s)^Phone page +Planned · proj\nAnswer from the phone\n.*NEEDS YOU\n  Tick me")


class Home(Base):
    """A made-up home with the real `launch`, hook and command in it; `claude` and `hc` are stand-ins."""

    def setUp(self):
        super().setUp()
        home = self.home = f"{self.root}/home"
        os.makedirs(f"{home}/.local/bin")
        os.makedirs(f"{home}/.claude/sessions")
        os.makedirs(f"{home}/Documents/mynotes/areas/x")
        ts.write(f"{home}/Documents/mynotes/areas/x/proj.md", "---\ntype: project\nstatus: active\ntodoist-label: proj\n---\n")
        made_up_settings(home)
        for name in ("task-session", "session-start-hook"):
            os.symlink(f"{ROOT}/bin/{name}", f"{home}/.local/bin/{name}")
        claude = f"""#!{sys.executable}
import json, os, subprocess, sys, time
sid = {A!r}
with open(os.path.expanduser("~/.claude/sessions/1.json"), "w") as f:
    json.dump({{"pid": os.getpid(), "sessionId": sid}}, f)
subprocess.run([os.path.expanduser("~/.local/bin/session-start-hook")], input=json.dumps({{"session_id": sid, "source": "startup", "cwd": "/"}}), text=True)
with open(os.path.expanduser("~/argv.new"), "w") as f:
    json.dump(sys.argv[1:], f)
os.replace(os.path.expanduser("~/argv.new"), os.path.expanduser("~/argv"))
time.sleep(60)
"""
        for name, text in (("claude", claude), ("hc", "#!/bin/sh\necho '{\"terminals\": [], \"labels\": {}}'\n"), ("ssh", "#!/bin/sh\nexit 255\n")):
            with open(f"{home}/.local/bin/{name}", "w") as f:
                f.write(text)
            os.chmod(f.name, 0o755)
        self.env = {"HOME": home, "PATH": f"{home}/.local/bin:{os.path.dirname(sys.executable)}:/usr/bin:/bin", "TMPDIR": self.root}

    def launched(self, topic, *more, wait=False):
        """`launch impl` on this topic: left running, or with `wait` until it gives up."""
        argv = [sys.executable, f"{ROOT}/skills/project/bin/launch", "impl", "--project", "proj", "--dispatched", "--topic", topic, *more, "go"]
        if wait:
            r = subprocess.run(argv, env=self.env, capture_output=True, text=True, timeout=30)
            self.assertNotEqual(r.returncode, 0)
            self.assertFalse(os.path.exists(f"{self.home}/argv"))
            return r
        p = subprocess.Popen(argv, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.addCleanup(lambda: (p.poll() is None and p.send_signal(signal.SIGKILL), p.wait()))

    def until(self, look, fits):
        began, found = time.time(), None
        while time.time() - began < 15 and not (found and fits(found)):
            time.sleep(0.2)
            found = look()
        return found


class Start(Home):
    def test_a_session_started_with_a_new_topic_is_their_turn_with_nothing_else_typed(self):
        """Criterion 1."""
        home, env = self.home, self.env
        self.assertIn("--about", self.launched("phone-page", wait=True).stderr)  # A new name says what it is, or nothing starts

        def look():
            out = subprocess.run([f"{home}/.local/bin/task-session", "topics", "--json"], env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(out.returncode, 0, out.stderr)
            return next(iter(json.loads(out.stdout)["topics"]), None)

        self.launched("phone-page", "--about", "Answer from the phone")
        found = self.until(look, lambda t: t["state"] == "works")
        self.assertEqual((found["name"], found["state"], found["project"]), ("phone-page", "works", "proj"))
        # the topic is the hook's, which `claude` runs first: what it was started with is written after it
        self.assertTrue(self.until(lambda: os.path.exists(f"{home}/argv"), bool))
        with open(f"{home}/argv") as f:
            argv = json.load(f)
        self.assertEqual((argv[-1], [a for a in argv if "topic" in a or "about" in a]), ("go", []))


class PrivateStart(Base):
    def test_a_private_launch_with_a_new_topic_leaves_no_word(self):
        home = f"{self.root}/home"
        for folder in (".local/bin", ".local/state/task-session", "Documents/mynotes/areas/x"):
            os.makedirs(f"{home}/{folder}")
        ts.write(f"{home}/Documents/mynotes/areas/x/proj.md", "---\ntype: project\nstatus: active\ntodoist-label: proj\n---\n")
        made_up_settings(home)
        desk = {"role": "desk", "project": "none", "from": "launch", "started": "2026-12-20T10:00:00+0000", "guard": True}
        ts.write(f"{home}/.local/state/task-session/sessions.json", json.dumps({B: desk}))
        os.symlink(f"{ROOT}/bin/task-session", f"{home}/.local/bin/task-session")
        for name, text in (("claude", "#!/bin/sh\nexit 0\n"), ("hc", "#!/bin/sh\necho '{\"terminals\": []}'\n"), ("ssh", "#!/bin/sh\nexit 255\n")):
            with open(f"{home}/.local/bin/{name}", "w") as f:
                f.write(text)
            os.chmod(f.name, 0o755)
        env = {"HOME": home, "PATH": f"{home}/.local/bin:{os.path.dirname(sys.executable)}:/usr/bin:/bin", "TMPDIR": self.root}
        for name, more in (("zanzibar plan", {}), ("kakapo plan", {"CLAUDE_CODE_SESSION_ID": B})):  # from a terminal, and from a guarded desk
            argv = [sys.executable, f"{ROOT}/skills/project/bin/launch", "impl", "--private", "--project", "proj", "--dispatched", "--topic", name, "--about", "quokka matters", "go"]
            r = subprocess.run(argv, env={**env, **more}, capture_output=True, text=True, timeout=30)
            self.assertEqual(r.returncode, 0, r.stderr)
        record = f"{home}/.local/state/gi/record.jsonl"
        self.assertEqual(words_in(record, "zanzibar", "Zanzibar", "kakapo", "Kakapo", "quokka"), [])
        self.assertEqual(words_in(f"{home}/.local/state/gi/private.jsonl", "zanzibar-plan", "kakapo-plan"), ["zanzibar-plan", "kakapo-plan"])


class Locked(Base):
    def test_the_topic_commands_check_and_add_under_one_lock(self):
        real = ts.topics_kept, ts.topic_line_of
        self.addCleanup(lambda: (setattr(ts, "topics_kept", real[0]), setattr(ts, "topic_line_of", real[1])))
        seen = []
        ts.topics_kept = lambda: (seen.append(("check", locked("topics.lock"))), real[0]())[1]
        ts.topic_line_of = lambda ident, do, **more: (seen.append((do, locked("topics.lock"))), real[1](ident, do, **more))[1]
        self.task("t1", "A thing")
        for argv in (["new", "One: first"], ["join", "two", "--about", "second"], ["add", "one", "t1"], ["done", "one"], ["reopen", "one"]):
            seen.clear()
            self.assertEqual(ts.main(["topic", *argv]), 0, argv)
            event = {"join": "new", "add": "for"}.get(argv[0], argv[0])
            self.assertIn((event, True), seen, argv)
            self.assertEqual(seen[0], ("check", True), argv)

class PutOff(Base):
    """A topic whose only wait is a card that was put off isn't under Needs you."""

    def shown(self, name="sheet"):
        return next(t for p in ts.glance(paged=True)["projects"] for t in p["topics"] if t["name"] == name)

    def test_a_wait_whose_card_is_put_off_is_blocked_until_then_and_back_when_brought_back(self):
        ts.topic_new("sheet: lists change in one Sheet", "proj")
        ts.topic_blocked("sheet", "you: share the sheet", needs_me="")
        self.later(MIN)
        ts.ask("proj", "Share the sheet?", slug="share", topic="sheet")
        ts.put_off("proj:share", ts.time.time() + 5 * DAY)
        t = self.shown()
        self.assertEqual(t["state"], "blocked")
        self.assertRegex(t["line"], r"^Put off · until \d{4}-\d\d-\d\d$")
        self.assertNotIn("wait", t)
        self.assertIn("share the sheet", t["page"]["waits"])  # what is waited for stays readable: the card may be about something else
        self.assertNotIn("unblock", ts.buttons.pressable({**t, "project": "proj"}))  # the card has its own way back
        ts.unsnooze("q:proj:share")
        self.assertEqual(self.shown()["state"], "needs")

    def test_a_put_off_card_says_when_it_was_made_as_the_count_of_new_things_does(self):
        ts.topic_new("sheet: lists change in one Sheet", "proj")
        ts.ask("proj", "Share the sheet?", slug="share", topic="sheet")
        ts.put_off("proj:share", ts.time.time() + 5 * DAY)
        t = next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == "sheet")
        self.assertEqual([c.get("at") for c in t["cards"]], t["page"]["asked"])
        self.assertTrue(t["cards"][0]["at"])

    def test_a_card_put_off_before_the_wait_began_does_not_hide_it(self):
        ts.topic_new("sheet: lists change in one Sheet", "proj")
        ts.ask("proj", "Renew the name?", slug="renew", topic="sheet")
        ts.put_off("proj:renew", ts.time.time() + 5 * DAY)
        self.later(MIN)
        ts.topic_blocked("sheet", "you: share the sheet", needs_me="")
        self.assertEqual(self.shown()["state"], "needs")


def words_in(path, *words):
    with open(path) as f:
        text = f.read()
    return [w for w in words if w in text]


class Looking(Base):
    """What the look writes, and what it leaves out."""

    def lines(self, sid=A):
        return [e for e in ts.book().lines("session") if e["sid"] == sid]

    def test_works_and_idle_wait_two_minutes_and_a_question_and_an_end_do_not(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        ts.SETTLE = 2 * MIN
        state = lambda: self.lines()[-1]["state"]
        self.status[1] = "done"
        ts.look()
        self.later(MIN)
        ts.look()
        self.assertEqual(state(), "works")
        self.status[1] = "working"  # back at it within the two minutes: nothing to write
        ts.look()
        self.status[1] = "done"
        self.later(MIN)
        ts.look()
        self.assertEqual(state(), "works")
        self.later(2 * MIN)
        ts.look()
        self.assertEqual(state(), "idle")
        written = len(self.lines())
        ts.look()
        ts.look()
        self.assertEqual(len(self.lines()), written)  # on a change only
        self.status[1] = "blocked"
        ts.look()
        self.assertEqual(state(), "waits")
        self.ends()
        ts.look()
        self.assertEqual(state(), "ended")

    def test_an_idle_session_that_went_on_gets_a_newer_line(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", status="done")
        self.later(20 * MIN)
        self.speaks(A, "assistant", "one more thing")
        ts.look()
        self.later(25 * MIN)
        self.assertEqual((self.state(), self.topic()["line"]), ("waits", "Its session is idle"))  # 25 minutes after it last spoke, not 45
        self.later(10 * MIN)
        self.assertEqual(self.state(), "desk")

    def test_herdr_away_changes_no_state_but_an_end_is_still_seen(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        ts.app.terminals = lambda wait=None: (_ for _ in ()).throw(ts.Stop("hc is away"))
        ts.look()
        self.assertEqual(self.lines()[-1]["state"], "works")
        os.remove(f"{ts.app.SESSIONS}/1.json")
        self.later(2 * MIN)
        ts.look()
        self.assertEqual(self.lines()[-1]["state"], "ended")

    def test_a_session_file_that_cannot_be_read_ends_nobody(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        for text in ("", '{"pid": 1, "sess'):  # Claude rewrites it in place
            ts.write(f"{ts.app.SESSIONS}/1.json", text)
            ts.look()
            self.assertEqual(self.lines()[-1]["state"], "works", repr(text))
        os.remove(f"{ts.app.SESSIONS}/1.json")
        ts.write(f"{ts.app.SESSIONS}/999.json", "")  # left by a process that is gone: it says nothing of the others
        ts.app.alive = lambda pid: pid != 999
        ts.look()
        self.assertEqual(self.lines()[-1]["state"], "ended")

    def test_an_idle_session_that_spoke_again_is_not_stopped_early(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", status="done")
        self.later(9 * MIN)
        self.speaks(A, "assistant", "one more thing")
        ts.look()
        self.later(25 * MIN)  # 34 minutes after its first words, 25 after its last
        self.assertEqual(self.state(), "waits")

    def test_a_short_list_from_herdr_writes_nothing_for_two_minutes(self):
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page", status="blocked")
        ts.SETTLE = 2 * MIN
        full, written = ts.app.terminals, len(self.lines())
        for _ in range(3):
            ts.app.terminals = lambda wait=None: []
            ts.look()
            self.later(MIN)
            ts.app.terminals = full
            ts.look()
        self.assertEqual((len(self.lines()), self.lines()[-1]["state"]), (written, "waits"))
        ts.app.terminals = lambda wait=None: []  # it stays away: then it counts
        ts.look()
        self.later(2 * MIN)
        ts.look()
        self.assertEqual(self.lines()[-1]["state"], "idle")

    def test_each_is_listed_once_and_a_helper_or_an_unfiled_one_not_at_all(self):
        """Criterion 5."""
        helper, stray = "44444444-4444-4444-4444-444444444444", "55555555-5555-5555-5555-555555555555"
        ts.topic_join("phone-page", "x")
        self.session(A, "phone-page")
        self.session(B, None, pid=2)
        for sid, pid, project, entry in ((helper, 3, "proj", "sdk-cli"), (stray, 4, "none", "cli")):
            self.record(sid, {"project": project, "role": "hand", "from": "launch"})
            with open(f"{ts.app.SESSIONS}/{pid}.json", "w") as f:
                json.dump({"pid": pid, "sessionId": sid}, f)
            self.status[pid] = "working"
            self.speaks(sid, "user", "look this up", entry=entry)
        ts.look()
        self.assertEqual(sorted(ts.session_lines()), [A, B])
        self.assertEqual([e["id"] for e in self.topic()["sessions"]], [A])
        kept = ts.topics_kept()[0]
        off = lambda later=0: {p: [e["sid"] for e in rows] for p, rows in ts.record_topics.off_topic(ts.session_lines(), kept, ts.time.time() + later).items()}
        self.assertEqual(off(), {"proj": [B]})
        self.ends(2)
        ts.look()
        self.assertEqual((off(), off(8 * DAY)), ({"proj": [B]}, {}))

    def test_a_session_line_holds_no_tasks_id(self):
        self.task("t7", "Tick me")
        ts.topic_join("phone-page", "x")
        ts.topic_add("phone-page", "t7")
        self.columns["todo"][0]["description"] = f"Continue: mac {A} /tmp"
        ts.cards(old_ok=True)
        self.session(A, "phone-page")
        self.assertNotIn("t7", [str(v) for e in self.lines() for v in e.values()])


class Private(Base):
    def test_a_private_topic_and_a_private_sessions_name_leave_no_word_in_the_record(self):
        """Criterion 4."""
        ts.topic_join("open-one", "Out in the open")
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("zanzibar-plan", "Quokka matters")
        ts.write(f"{ts.VAULT}/areas/x/proj/wombat.md", "x")
        ts.topic_add("zanzibar-plan", "wombat")
        os.environ.pop("GI_PRIVATE")
        self.record(A, {"project": "proj", "role": "impl", "from": "launch", "topic": "zanzibar-plan", "private": True, "private_since": "2000-01-01T00:00:00+0000"})
        with open(f"{ts.app.SESSIONS}/1.json", "w") as f:
            json.dump({"pid": 1, "sessionId": A}, f)
        self.status[1] = "working"
        self.speaks(A, "user", "Platypus business")
        with open(f"{ts.app.PROJECTS}/p/{A}.jsonl", "a") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": "Echidna talk"}) + "\n")
        ts.take_topics()
        ts.look()
        self.be(A)
        ts.report("Numbat done")
        record = f"{ts.STATE}/gi/record.jsonl"
        self.assertEqual(words_in(record, "zanzibar", "Zanzibar", "Quokka", "wombat", "Echidna", "Platypus", "Numbat"), [])
        self.assertEqual(words_in(record, "Out in the open"), ["Out in the open"])
        t = self.topic("zanzibar-plan")  # here, outside a session, all of it shows
        self.assertEqual((t["about"], t["notes"], [e["name"] for e in t["sessions"]]), ("Quokka matters", ["wombat"], ["Echidna talk"]))
        ts.HIDE = True  # and to a session that may not read it, none
        self.addCleanup(setattr, ts, "HIDE", False)
        shown = json.dumps(ts.topics())
        self.assertEqual([w for w in ("zanzibar", "Zanzibar", "Quokka", "wombat", "Echidna", "Numbat") if w in shown], [])

    def old_file(self, *events):
        with open(f"{ts.STATE}/topics.jsonl", "a") as f:
            f.write("".join(json.dumps(e) + "\n" for e in events))
        ts.take_topics()

    def assert_unsaid(self, *words):
        self.assertEqual(words_in(f"{ts.STATE}/gi/record.jsonl", *words), [])

    def test_the_move_keeps_a_private_reports_plain_words_out_of_the_record(self):
        told = ts.note_said("report", "Numbat done", by=A, private=True, topic="hall")
        older = ts.note_said("report", "Dingo done", by=A, private=True, moved=True)
        self.old_file({"ev": "new", "at": 1, "name": "hall", "title": "Hall", "about": "Paint it"},
                      *({"ev": "words", "at": 2, "name": "hall", "report": mid, "result": f"{w} result", "left": f"{w} left"} for mid, w in ((told, "Quokka"), (older, "Echidna"), ("gone", "Platypus"))))
        self.assert_unsaid("Quokka", "Echidna", "Platypus")
        self.assertIn("Quokka result", [m["text"] for m in self.topic("hall")["came"]])  # here they still show

    def test_plain_words_for_a_private_report_or_from_a_private_session_stay_out(self):
        ts.topic_join("hall", "Paint it")
        self.record(A, {"project": "proj", "role": "impl", "from": "launch"})
        ts.note_said("report", "Numbat done", by=A, private=True, moved=True)
        ts.topic_add("hall", A, result="Quokka result")
        self.record(B, {"project": "proj", "role": "impl", "from": "launch"})
        ts.note_said("report", "All done", by=B, private=False)
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_add("hall", B, left="Echidna left")
        self.assert_unsaid("Numbat", "Quokka", "Echidna")

    def test_a_topic_the_older_version_made_for_a_private_launch_is_private(self):
        launched = time.strftime("%Y-%m-%dT%H:%M:%S%z")
        private = {"project": "proj", "role": "impl", "from": "launch", "private": True, "private_since": launched, "started": launched}
        ts.write(f"{ts.STATE}/sessions.json", json.dumps({A: {**private, "topic": "zanzibar-plan"}, B: {**private, "topic": "kakapo-plan"}}))
        self.old_file({"ev": "new", "at": time.time() - 1, "name": "zanzibar-plan", "title": "Zanzibar plan", "about": "Quokka matters"})  # none for the other
        self.assert_unsaid("zanzibar", "Zanzibar", "Quokka", "kakapo")
        self.assertEqual(self.topic("zanzibar-plan")["about"], "Quokka matters")

    def test_what_an_older_version_hung_on_a_private_topic_stays_out(self):
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("zanzibar-plan", "Quokka matters")
        os.environ.pop("GI_PRIVATE")
        ts.back_topics()
        os.remove(f"{ts.STATE}/topics.back")
        self.old_file({"ev": "add", "at": 9, "name": "zanzibar-plan", "note": "wombat"})
        self.assert_unsaid("zanzibar", "Quokka", "wombat")
        self.assertEqual(self.topic("zanzibar-plan")["notes"], ["wombat"])

    def test_a_session_on_a_private_topic_hides_its_name(self):
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("zanzibar-plan", "x")
        os.environ.pop("GI_PRIVATE")
        with open(f"{ts.app.PROJECTS}/p/{B}.jsonl", "a") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": "Kakapo talk"}) + "\n")
        ts.write(f"{ts.app.SESSIONS}/1.json", json.dumps({"pid": 1, "sessionId": B}))
        self.status[1] = "working"
        self.speaks(B, "user", "go")
        self.record(B, {"project": "proj", "role": "impl", "from": "launch", "guard": True, "topic": "zanzibar-plan"})
        ts.look()
        self.assert_unsaid("zanzibar", "Kakapo")
        self.assertEqual([e["name"] for e in self.topic("zanzibar-plan")["sessions"]], ["Kakapo talk"])

    def test_the_older_version_adding_a_task_after_an_undo_does_not_change_the_one_it_is_for(self):
        self.task("t1", "A thing")
        ts.topic_join("hall", "Paint it")
        ts.topic_add("hall", "t1")
        ts.back_topics()
        os.remove(f"{ts.STATE}/topics.back")
        self.old_file({"ev": "add", "at": 9, "name": "hall", "task": "t2"})
        self.assertEqual((ts.topics_kept()[0]["hall"]["for"], ts.topics_kept()[0]["hall"]["tasks"]), ("t1", ["t1", "t2"]))

    def test_the_phone_gets_20000_characters_of_a_long_note(self):
        """Not the 4000 that a hand-off note may have."""
        ts.topic_join("hall", "Paint it")
        t = ts.topics_kept()[0]["hall"]
        ts.write(f"{ts.STATE}/long.md", "word " * 5000)
        with mock.patch.object(ts, "topics_kept", lambda: ({"hall": {**t, "notes": ["long"]}}, None)), stand_in(ts, "cmd_cards", "plan_path", lambda note: f"{ts.STATE}/long.md"):
            view, = ts.cmd_views.note_views({t["id"]}).values()
        self.assertEqual(view["text"], ("word " * 4000) + "\n\nThe rest is on the Mac.")

    def test_put_in_sets_a_damaged_list_of_sessions_aside(self):
        ts.write(f"{ts.STATE}/sessions.json", '{"damaged')
        ts.put_record(A)
        kept = [f for f in os.listdir(ts.STATE) if f.startswith("sessions.json.broken-")]
        self.assertEqual([ts.read(f"{ts.STATE}/{f}") for f in kept], ['{"damaged'])
        self.assertEqual(list(ts.labelled()), [A])

    def test_back_sets_a_damaged_list_of_sessions_aside(self):
        ts.topic_join("hall", "Paint it")
        self.session(A, "hall")
        ts.write(f"{ts.STATE}/sessions.json", '{"damaged')
        ts.back_topics()
        kept = [f for f in os.listdir(ts.STATE) if f.startswith("sessions.json.broken-")]
        self.assertEqual([ts.read(f"{ts.STATE}/{f}") for f in kept], ['{"damaged'])


class Move(unittest.TestCase):
    """The move out of `topics.jsonl`, on a made-up home with the files as they were before it."""

    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.home = os.path.realpath(d.name)
        self.state = f"{self.home}/.local/state/task-session"
        made_up_settings(self.home)
        for folder in (self.state, f"{self.home}/.local/bin", f"{self.home}/.claude/sessions", f"{self.home}/.claude/projects/p", f"{self.home}/Documents/mynotes/areas"):
            os.makedirs(folder)
        one = {"address": "t1", "state": "live", "foreground": {"pid": os.getpid()}, "status": {"state": "working"}}
        hc = f"#!/bin/sh\nif [ \"$1\" = ls ]; then echo '{json.dumps({'terminals': [one]})}'; else echo '{json.dumps(one)}'; fi\n"
        for name, text in (("hc", hc), ("ssh", "#!/bin/sh\nexit 255\n")):
            self.put(f"{self.home}/.local/bin/{name}", text)
            os.chmod(f"{self.home}/.local/bin/{name}", 0o755)
        self.put(f"{self.state}/topics.jsonl", "".join(json.dumps(e) + "\n" for e in [
            {"ev": "new", "at": 100, "name": "hall", "title": "Hall", "about": "Paint it", "project": "paint"},
            {"ev": "new", "at": 101, "name": "roof", "title": "Roof", "about": "Fix it", "project": None},
            {"ev": "add", "at": 102, "name": "hall", "task": "t111"}, {"ev": "add", "at": 103, "name": "hall", "task": "t222"},
            {"ev": "add", "at": 104, "name": "hall", "note": "colours"}, {"ev": "done", "at": 105, "name": "roof"}]))
        self.put(f"{self.state}/sessions.json", json.dumps({
            A: {"project": "paint", "role": "impl", "from": "launch", "started": "2026-12-20T10:00:00+0000", "topic": "hall"},
            B: {"project": "paint", "role": "plan", "from": "launch", "started": "2026-12-19T10:00:00+0000", "topic": "attic"}}))
        self.put(f"{self.home}/.claude/sessions/1.json", json.dumps({"pid": os.getpid(), "sessionId": A}))
        for sid, stamp in ((A, "2026-12-20T10:05:00.000Z"), (B, "2026-12-19T10:05:00.000Z")):
            self.put(f"{self.home}/.claude/projects/p/{sid}.jsonl", json.dumps({"type": "user", "timestamp": stamp, "entrypoint": "cli", "cwd": self.home, "message": {"content": f"go {sid[0]}"}}) + "\n")

    def put(self, path, text):
        with open(path, "w") as f:
            f.write(text)

    def run_as(self, *args):
        env = {"HOME": self.home, "PATH": f"{self.home}/.local/bin:/usr/bin:/bin", "TMPDIR": self.home}
        r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", *args], env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""), args)
        return r.stdout

    def listed(self):
        data = json.loads(self.run_as("topics", "--json"))
        return [{k: v for k, v in t.items() if k != "at"} for t in data["topics"]]  # ages

    def record(self, *kinds):
        with open(f"{self.home}/.local/state/gi/record.jsonl") as f:
            return [e for e in map(json.loads, f) if e["ev"] in kinds]

    def test_a_damaged_list_of_sessions_stops_the_move_so_no_private_topic_goes_in_as_ordinary(self):
        """Only that list says that `launch --private` made `roof`."""
        private = {"project": "paint", "role": "impl", "from": "launch", "private": True, "topic": "roof",
                   "started": "1970-01-01T00:02:00+0000", "private_since": "1970-01-01T00:02:00+0000"}
        for damaged in ('{"damaged "topic"', "[]", f'{{"{B}": "topic"}}'):
            self.put(f"{self.state}/sessions.json", damaged)
            env = {"HOME": self.home, "PATH": f"{self.home}/.local/bin:/usr/bin:/bin", "TMPDIR": self.home}
            r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", "topics"], env=env, capture_output=True, text=True, timeout=60)
            self.assertIn("sessions.json is damaged", r.stderr, damaged)
            self.assertTrue(os.path.exists(f"{self.state}/topics.jsonl"), damaged)
            ordinary = f"{self.home}/.local/state/gi/record.jsonl"
            if os.path.exists(ordinary):
                self.assertEqual(words_in(ordinary, "Roof", "Fix it"), [], damaged)
        # and when a new session has written a fresh list since: the damaged one lies beside it
        r = subprocess.run([sys.executable, f"{ROOT}/bin/session-start-hook"], env=env, input=json.dumps({"session_id": A, "source": "startup", "cwd": "/"}), capture_output=True, text=True, timeout=60)
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        aside, = [f for f in os.listdir(self.state) if f.startswith("sessions.json.broken-")]
        r = subprocess.run([sys.executable, f"{ROOT}/bin/task-session", "topics"], env=env, capture_output=True, text=True, timeout=60)
        self.assertIn(f"{aside} is damaged", r.stderr)
        self.assertTrue(os.path.exists(f"{self.state}/topics.jsonl"))
        if os.path.exists(ordinary):
            self.assertEqual(words_in(ordinary, "Roof", "Fix it"), [])
        os.remove(f"{self.state}/{aside}")
        self.put(f"{self.state}/sessions.json", json.dumps({B: private}))  # put right: it goes in, and as private
        self.run_as("topics")
        self.assertEqual(words_in(f"{self.home}/.local/state/gi/record.jsonl", "Roof", "Fix it"), [])
        self.assertTrue(words_in(f"{self.home}/.local/state/gi/private.jsonl", "Roof"))

    def test_the_move_keeps_the_list_and_what_the_way_back_wrote_comes_in_again(self):
        before = self.listed()
        self.assertEqual(sorted(t["name"] for t in before), ["attic", "hall", "roof"])
        self.assertEqual({e["todo"]: e["do"] for e in self.record("topic") if e.get("todo")}, {"t111": "made", "t222": "for"})  # the newest is the one it is for
        self.assertFalse(os.path.exists(f"{self.state}/topics.jsonl"))
        with open(f"{self.state}/sessions.json") as f:
            self.assertNotIn('"topic"', f.read())
        self.run_as("topic", "new", "Shed: Build it")
        after = self.listed()
        self.run_as("back", "topics")
        self.run_as("back", "topics")  # twice is once
        with open(f"{self.state}/topics.jsonl", "a") as f:  # as an older number would go on
            f.write(json.dumps({"ev": "done", "at": time.time(), "name": "shed"}) + "\n")
        os.remove(f"{self.state}/topics.back")
        there = {t["name"]: t for t in self.listed()}
        self.assertEqual({n: t for n, t in there.items() if n != "shed"}, {t["name"]: t for t in after if t["name"] != "shed"})
        self.assertNotEqual(there["shed"], next(t for t in after if t["name"] == "shed"))
        self.assertEqual(sorted(e["name"] for e in self.record("topic") if e["do"] == "new"), ["attic", "hall", "roof", "shed"])

    def test_an_hc_that_hangs_holds_a_command_up_for_seconds_only(self):
        self.put(f"{self.home}/.local/bin/hc", "#!/bin/sh\nexec sleep 90\n")
        began = time.time()
        self.run_as("look")
        self.assertLess(time.time() - began, 20)

    def test_a_move_cut_off_halfway_and_run_again_makes_nothing_twice(self):
        with open(f"{self.state}/topics.jsonl") as f:
            old = f.read()
        with open(f"{self.state}/sessions.json") as f:
            sessions = f.read()
        self.run_as("look")
        made = lambda: sorted((e["ev"], e.get("do") or "", e.get("sid") or "", e.get("topic") or "") for e in self.record("topic", "session"))
        once = made()
        self.put(f"{self.state}/topics.jsonl", old)  # as if it stopped after the record was written
        self.put(f"{self.state}/sessions.json", sessions)
        self.run_as("look")
        self.assertEqual(made(), once)


if __name__ == "__main__":
    unittest.main()
