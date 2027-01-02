"""Written shapes: each hand-over is made from made-up data in practice and must
match its saved example in shapes/; readers are tested on the saved example. A failure names the shape and the field.
`global-inbox practice run python3 tests/test_shapes.py print NAME` prints what the writer gives now (to remake an example)."""
import atexit
import datetime
import json
import os
import re
import socket
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

from paths import ROOT, made_up_settings, task_session
import clean_up
import practice_hermes as ph
import practice_lock
import ready
import shapes
from core import buttons

practice_lock.require()

HERE = ROOT
TASKS = [
    {"id": "9101", "content": "Call the plumber", "labels": ["phone", "m.10", "bandroom-remodel"], "priority": 4,
     "due": {"date": "2000-01-01", "string": "Jan 1", "is_recurring": False, "timezone": None}},
    {"id": "9102", "content": "Order the paint", "labels": ["computer", "m.30", "doing"], "priority": 3,
     "description": "Continue: mac 11111111-2222-3333-4444-555555555555 /tmp/x\nLeft off: picked the colour\nQuestion: Which colour? [choose: red | blue]\nQuestion: Is the quote enough? [yes/no]"},
    {"id": "9103", "content": "Wait for the quote", "labels": ["waiting"], "priority": 1,
     "due": {"date": "2000-01-02", "string": "Jan 2", "is_recurring": True, "timezone": None}},
    {"id": "9104", "content": "Someday: reseal the deck", "labels": ["backlog"], "priority": 1},
    {"id": "9105", "content": "Paint the shed", "labels": ["errands"], "priority": 2, "project_id": ph.MADE_SETTINGS["todoist_areas"]["work"],
     "deadline": {"date": "2000-02-01"}},
    {"id": "9106", "content": "Finished already", "labels": ["home"], "priority": 1, "checked": True,
     "completed_at": "2030-01-01T12:00:00.000000Z"},
]


def own(**how):
    """A temporary folder that goes when this run ends."""
    folder = tempfile.mkdtemp(**how)
    atexit.register(shutil.rmtree, folder, True)
    return folder


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Made:
    """Hermes in practice with TASKS, and a Mac-side `ssh` that runs there."""

    def __init__(self, case):
        self.root = own(prefix="shapes-try-", dir=os.environ["HOME"]) + "/h"
        self.port, self.dash = free_port(), free_port()
        ph.build(self.root, self.port, self.dash, TASKS)
        self.home = f"{self.root}-home"
        os.makedirs(f"{self.home}/.local/bin")
        ph.stand_in_ssh(f"{self.home}/.local/bin/ssh", self.root)
        made_up_settings(self.home)
        self.server = subprocess.Popen([sys.executable, f"{HERE}/tools/practice_hermes.py", "serve", self.root, str(self.port)])
        if case:
            case.addCleanup(self.stop)
        ready.answers(self.port, self.server)
        self.env = {**os.environ, "HOME": self.home, "TMPDIR": os.environ["TMPDIR"],
                    "PATH": f"{self.home}/.local/bin:{os.environ['HOME']}/.local/bin:{os.path.dirname(sys.executable)}:/usr/bin:/bin"}

    def stop(self):
        self.server.terminate()
        self.server.wait()

    def run(self, argv, cwd=None, **kw):
        return subprocess.run(argv, capture_output=True, text=True, env=self.env, cwd=cwd or self.root, timeout=60, **kw)

    def json(self, argv):
        r = self.run(argv)
        if r.returncode:
            raise AssertionError(f"{' '.join(argv)} failed: {r.stderr}{r.stdout}")
        return json.loads(r.stdout)


# name -> how to get what the writer gives, from a Made
WRITERS = {
    "what-now-board": lambda m: m.json([sys.executable, f"{m.root}/.hermes/scripts/what-now.py", "board"]),
    "calendar-ahead": lambda m: made_calendar(m),
    "task-session-board": lambda m: m.json([sys.executable, f"{HERE}/bin/task-session", "board"]),
    "task-session-questions": lambda m: m.json([sys.executable, f"{HERE}/bin/task-session", "questions"]),
    "task-session-projects": lambda m: m.json([sys.executable, f"{HERE}/bin/task-session", "projects"]),
    "task-session-cards": lambda m: cards_of_every_kind(m),
}


def made_calendar(m):
    with open(f"{m.root}/calendar.json", "w") as f:
        json.dump([{"id": "e1", "summary": "Pottery", "location": "Clay Hall", "description": "Bring clay.", "start": {"dateTime": "2000-01-05T10:00:00+00:00"},
                    "end": {"dateTime": "2000-01-05T11:00:00+00:00"}}], f)
    return m.json([sys.executable, f"{m.root}/.hermes/scripts/calendar-ahead.py"])


def plan_cards(m):
    """`task-session cards` with made-up plans: one a session asked, one with nobody to go to, and a question and a plan put off."""
    folder = own(prefix="shapes-plans-", dir=os.environ["HOME"])
    out, _ = ts_run(m, f"""
import os
ts.STATE, ts.app.PROJECTS, ts.app.SESSIONS = {folder!r}, {folder + "/projects"!r}, {folder + "/sessions"!r}
os.makedirs(ts.app.PROJECTS + "/p"); os.makedirs(ts.app.SESSIONS)
sid = "11111111-2222-3333-4444-555555555555"
open(ts.app.PROJECTS + "/p/" + sid + ".jsonl", "w").close()
shed = {{"id": "t9105", "title": "Paint the shed", "topics": ["made-up"], "under": "made-up", "asleep": None, "description": "", "due": None}}
def hermes(script, *a, **k):
    if a[:1] == ("snooze",):
        shed["asleep"] = int(a[2])  # Hermes keeps it, and its list says so
    return json.dumps({{"columns": {{"todo": [shed], "done": []}}}})
ts.hermes = hermes
ts.write(ts.VAULT + "/areas/work/demo/demo.md", "---\\ntype: project\\nstatus: active\\ntodoist-label: demo-label\\n---\\n")
for name in ("07-asked", "08-nobody", "09-later"):
    ts.write(ts.VAULT + "/areas/work/demo/stories/" + name + ".md", "Build " + name)
    os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
    if name == "07-asked":
        os.environ["CLAUDE_CODE_SESSION_ID"] = sid
    ts.ask_plan("demo-label", "Build " + name + "?", ["One thing"], name, slug=name[3:])
os.environ.pop("CLAUDE_CODE_SESSION_ID", None)
ts.ask("demo-label", "Paint it later?", kind="yesno", slug="paint")
for item in ("q:demo:later", "q:demo:paint", "t:t9105"):
    ts.snooze(item, "day")
print(json.dumps(ts.cards()))""")
    return json.loads(out)


def cards_of_every_kind(m):
    """The practice board's cards, and the plans and put-off ones beside them: they are kept apart, so no other writer meets them."""
    found, plans = m.json([sys.executable, f"{HERE}/bin/task-session", "cards"]), plan_cards(m)
    return {**found, "items": found["items"] + plans["items"], "snoozed": found["snoozed"] + plans["snoozed"]}


def state_after_some_use(m):
    """task-session's own file after a question was put off and one was answered, in a state folder of its own."""
    folder = f"{m.root}-state"
    env = {**m.env, "TASK_SESSION_STATE": folder}
    keys = [q["key"] for q in m.json([sys.executable, f"{HERE}/bin/task-session", "questions"])]
    shutil.copytree(f"{m.home}/.local/state/gi", f"{folder}/gi", dirs_exist_ok=True)  # the cards are in the record
    for argv in (["snooze", "t:t9101", "day"], ["answer", keys[1], "yes"], ["back", "held"]):
        r = subprocess.run([sys.executable, f"{HERE}/bin/task-session", *argv], capture_output=True, text=True, env=env, cwd=m.root, timeout=60)
        if r.returncode:
            raise AssertionError(f"task-session {' '.join(argv)} failed: {r.stderr}{r.stdout}")
    with open(f"{folder}/state.json") as f:
        return json.load(f)


WRITERS["task-session-state"] = state_after_some_use


# Asked in the box on Messages, on a project its words name: one that needs work done, one with no answer, one the front
# desk was asked to do, and one made a topic
BOXED = """ts.note_passed(ts.note_said("say", "Can the gate be mended?", project="{label}", private=False, box=True), "came", text="It can.\\nNEEDS WORK: mend the gate")
ts.note_passed(ts.note_said("say", "Is the gate shut?", project="{label}", private=False, box=True), "failed", why="The run broke off.")
mended = ts.note_said("say", "Can the latch be oiled?", project="{label}", private=False, box=True)
ts.note_passed(mended, "came", text="It can.\\nNEEDS WORK: oil the latch")
ts.note_passed(mended, "did-asked")
made_topic = ts.note_said("say", "Is the hedge cut?", project="{label}", private=False, box=True)
ts.note_passed(made_topic, "came", text="Not yet.")
ts.topic_log("new", "hedge", title="Hedge", about="A hedge", project="{label}")
ts.topic_log("put", "hedge", report=made_topic)
ts.note_passed(mended, "did-started-" + ts.topics_work()["hedge"]["id"], topic=ts.topics_work()["hedge"]["id"])"""


def messages_of_every_kind(m, more=""):
    """`task-session messages` after an answer a session answered, one nobody has, a report, and what was written on a plan, a topic and a project: with a
    reply, on its way, and with none."""
    folder = own(prefix="shapes-said-", dir=os.environ["HOME"])
    out, _ = ts_run(m, f"""
ts.STATE, ts.app.PROJECTS, ts.app.SESSIONS, ts.VAULT = {folder!r}, {folder + "/projects"!r}, {folder + "/sessions"!r}, {folder!r}
sid = "11111111-2222-3333-4444-555555555555"
ts.os.makedirs(ts.app.PROJECTS + "/p")
mid = ts.note_said("answer", "red", key="t1:abc", task="t1", project="made-up", about="Which colour?", mark="A: red")
ts.handed(mid, sid, (sid, 0))
with open(ts.app.PROJECTS + "/p/" + sid + ".jsonl", "w") as f:
    for r in ({{"type": "user", "message": {{"content": "A: red"}}}}, {{"type": "assistant", "message": {{"stop_reason": "end_turn", "content": [{{"type": "text", "text": "Painted."}}]}}}}):
        f.write(json.dumps(r) + "\\n")
ts.note_said("answer", "yes", key="made-up:a", project="made-up", about="Ship it?", mark="A: yes")
done = ts.note_said("report", "It is done.", by=sid, project="made-up", result="Done", left="nothing")
no = ts.note_said("discuss", "Not right: it leaks", project="made-up", mark="it leaks", private=False, on_report=done)
ts.note_passed(no, "came", text="It gets a new seal.")
ts.topic_log("new", "shed", title="Shed", about="A shed", project="made-up")
on = dict(ask="plan", text="Is this plan right?", choices=[], summary=[], topic="shed", project="made-up", key="made-up:plan")
ts.book().add({{"ev": "card", "id": "c1", "at": ts.time.time(), **on}})
for words, more in (("On the plan?", dict(topic="shed", key="made-up:plan", card="c1", about="Is this plan right?")), ("On the topic?", dict(topic="shed")), ("On the project?", {{}})):
    ts.note_passed(ts.note_said("say", words, project="made-up", private=False, **more), "came", text="Yes.")
ts.note_said("say", "Is it dry?", project="made-up", private=False, topic="shed")
ts.note_passed(ts.note_said("say", "Is it red?", project="made-up", private=False), "failed", why="The run broke off.")
{BOXED.format(label="made-up")}
{more}
print(json.dumps(ts.messages()))""")
    return json.loads(out)


WRITERS["task-session-messages"] = messages_of_every_kind


def linked_card(m):
    """`task-session linked` of a card that was answered."""
    folder = own(prefix="shapes-linked-", dir=os.environ["HOME"])
    out, _ = ts_run(m, f"""
ts.STATE, ts.app.PROJECTS, ts.app.SESSIONS = {folder!r}, {folder + "/projects"!r}, {folder + "/sessions"!r}
ts.hermes = lambda *a, **k: json.dumps({{"columns": {{"todo": [], "done": []}}}})
ts.write(ts.VAULT + "/areas/work/demo/demo.md", "---\\ntype: project\\nstatus: active\\ntodoist-label: demo-label\\n---\\n")
ts.write(ts.VAULT + "/areas/work/demo/demo inbox.md", "## FOR JORDY\\n\\n## FROM JORDY\\n")
ts.ask("demo-label", "Which colour?", slug="colour")
ts.answer("demo:colour", "blue")
print(ts.linked("demo:colour"))""")
    return json.loads(out)


WRITERS["task-session-linked"] = linked_card


def topics_of_every_turn(m, printed="ts.topics()", more=""):
    """`task-session topics` with one topic for Jordy, one at work, one stopped, one with a result, one not started, and a loose answer."""
    folder = own(prefix="shapes-topics-", dir=os.environ["HOME"])
    out, _ = ts_run(m, f"""
import os, time
ts.STATE, ts.app.PROJECTS, ts.app.SESSIONS = {folder!r}, {folder + "/projects"!r}, {folder + "/sessions"!r}
os.makedirs(ts.app.PROJECTS + "/p"); os.makedirs(ts.app.SESSIONS)
sids = [c * 8 + "-1111-1111-1111-111111111111" for c in "1234"]
board = {{"columns": {{"todo": [{{"id": "t9105", "title": "Paint the shed", "topics": [], "description": "", "due": None}}], "done": []}}}}
ts.hermes = lambda *a, **k: json.dumps(board)
ts.app.terminals = lambda wait=None: [{{"address": "t1", "foreground": {{"pid": os.getpid()}}, "status": {{"state": "working"}}}}]
ts.write(ts.VAULT + "/areas/work/demo/demo.md", "---\\ntype: project\\nstatus: active\\ntodoist-label: demo-label\\n---\\n")
for name in ("Phone page", "Worker repairs", "Broken one", "Video review", "Old dashboard"):
    ts.topic_new(name + ": What it is", "demo-label")
at = time.strftime("%Y-%m-%dT%H:%M:%S%z")
names = ("phone-page", "worker-repairs", "broken-one", "video-review")
open(ts.STATE + "/sessions.json", "w").write(json.dumps({{s: {{"project": "demo", "role": "impl", "started": at, "from": "launch", "topic": n}} for s, n in zip(sids, names)}}))
open(ts.app.SESSIONS + "/1.json", "w").write(json.dumps({{"pid": os.getpid(), "sessionId": sids[1]}}))
ts.write(ts.VAULT + "/areas/work/demo/demo inbox.md", "## FOR JORDY\\n\\n### [try]\\nTry it on the phone.\\nTopic: phone-page\\nKind: todo\\n\\n**Answer:**\\n\\n### [loose]\\nLeave it?\\n\\n**Answer:**\\n")
os.utime(ts.VAULT + "/areas/work/demo/demo inbox.md", (0, 0))
ts.take_cards()
for sid in (sids[0], sids[3]):
    os.environ["CLAUDE_CODE_SESSION_ID"] = sid
    ts.report("build: done", "The page is on.", "A test with a trick page.")
ts.topic_log("add", "phone-page", task="t9105")
ts.topic_log("add", "phone-page", note="49-answers")
clock = time.time
time.time = lambda: clock() - 3600
ts.answer("demo:loose", "yes")
time.time = clock
ts.note_said("answer", "The left one", key="demo:which", project="demo", about="Which one?", topic="phone-page")
{more}
print(json.dumps({printed}))""")
    return json.loads(out)


WRITERS["task-session-topics"] = topics_of_every_turn


def glance_of_every_turn(m, more=""):
    """`task-session projects-at-a-glance --json`: the same, with steps, a task made for Jordy, a card and a session on no topic."""
    return topics_of_every_turn(m, "ts.overview()", r"""
ts.write(ts.VAULT + "/areas/work/demo/70-phone.md", "## Chunk 1: The page\n\n## Chunk 2: Try it\n")
ts.topic_steps("phone-page", "70-phone")
ts.topic_log("made", "phone-page", todo="t9105")
ts.topic_describe("phone-page", "A page for the phone. You will see your topics on it.")
said = ts.note_said("say", "Is it on?", topic="phone-page", private=False)
ts.note_passed(said, "sent", bare=True, run=True)
ts.note_passed(said, "came", text="Yes, since today.", run="made-up")
ts.ask("demo-label", "Which door?", slug="door", looked="the notes")
ts.write(ts.VAULT + "/areas/work/demo/decisions.md", "- The door is red. Jordy, 12-20, chat.\n")
ts.take_topics()
open(ts.app.PROJECTS + "/p/" + "5" * 8 + "-1111-1111-1111-111111111111.jsonl", "w").write(json.dumps({"type": "user", "cwd": ts.VAULT, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "message": {"content": "hello"}}) + "\n")
ts.put_session("5" * 8 + "-1111-1111-1111-111111111111", project="demo-label", tab=True, state="ended")
os.utime(ts.app.PROJECTS + "/p")
board["columns"]["todo"].append({"id": "t9106", "title": "Sweep the path", "topics": [], "description": "", "due": None})
board["columns"]["todo"].append({"id": "t9107", "title": "Mend the chair", "topics": [], "description": "Continue: mac " + "6" * 8 + "-1111-1111-1111-111111111111 /x", "due": None})
board["columns"]["todo"].append({"id": "t9108", "title": "Oil the hinge", "topics": [], "description": "Continue: mac " + "7" * 8 + "-1111-1111-1111-111111111111 /x", "due": None})
open(ts.app.PROJECTS + "/p/" + "7" * 8 + "-1111-1111-1111-111111111111.jsonl", "w").write(json.dumps({"type": "user", "cwd": ts.VAULT, "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "message": {"content": "hinge"}}) + "\n")
os.utime(ts.app.PROJECTS + "/p")
ts.topic_new("Path: What it is", "demo-label")
ts.topic_log("for", "path", todo="t9106")
ts.topic_done("path")
ts.note_said("answer", "Yes", key="demo-label:latch", project="demo-label", about="Keep the latch?")
ts.note_said("report", "Counted the hinges.", project="demo-label")
ts.topic_log("seen", "phone-page")
ts.topic_new("Gift: What it is", "demo-label")
ts.topic_blocked("gift", "Somebody has to agree", needs_me="70-phone")
ts.topic_new("Shed: What it is", "demo-label")
ts.topic_log("room", "shed", **{"is": "waits"})
ts.topic_new("Hose: What it is", "demo-label")
ts.topic_blocked("hose", "It hangs in there", on="shed")
ts.topic_new("Rope: What it is", "demo-label")
rope = ts.topics_work()["rope"]["id"]
ts.note_said("discuss", "Start it", project="demo-label", private=False, topic="rope", on_topic=rope, on_report=rope, handed=rope)  # a Start nothing has taken yet
ts.topic_new("Rake: What it is", "demo-label")
ts.topic_blocked("rake", "The shop is shut", until="2999-01-02")
ts.topic_new("Tap: What it is", "demo-label")
ts.ask_plan("demo-label", "Plan for the tap", ["one"], "70-phone", slug="tap-plan", topic="tap")
ts.answer("demo:tap-plan", "Approved")
ts.topic_done("tap")
ts.topic_result("tap", "The tap is mended.", see="Turn it on")
ts.topic_log("picture", "tap", words="The tap as drawn", file="kept-0123456789ab.html", there=True)
ts.topic_new("Door: What it is", "demo-label")
ts.ask_plan("demo-label", "Plan for the door", ["one"], "70-phone", slug="door-plan", topic="door")
card = next(c for c in ts.all_cards().values() if c["key"] == "demo:door-plan")
ts.note_passed(ts.note_said("say", "Why oak?", topic="door", project="demo-label", private=False, key=card["key"], card=card["id"], about=card["text"]), "failed", why="The run failed.")
ts.note_passed(ts.note_said("say", "How many doors?", project="demo-label", private=False), "came", text="Two.")
""" + BOXED.format(label="demo-label") + r"""
report = next(m["id"] for m in ts.book().log() if m["kind"] == "report" and m.get("by") == sids[0])
ts.note_passed(ts.note_said("discuss", "Not right: it is off", project="demo-label", mark="it is off", private=False, on_report=report), "came", text="It is on again.")
""" + more)


WRITERS["task-session-glance"] = glance_of_every_turn


def decisions_of_a_project(m):
    """`task-session decided PROJECT --json`: a made-up file with every kind of thing the page draws, and Syncthing's second copy beside it."""
    out, _ = ts_run(m, r"""
demo = ts.VAULT + "/areas/work/demo/"
ts.write(demo + "demo.md", "---\ntype: project\nstatus: active\ntodoist-label: demo-label\n---\n")
ts.write(demo + "decisions.md", "# Decisions: demo\n\nDates are 2026 unless said.\n\n## Paint\n\n### Outside\n\n- The door is red. Jordy, 12-20, chat. (was: blue)\n\n| What | Now |\n|---|---|\n| Paint | $40 |\n")
ts.write(demo + "decisions.sync-conflict-20261227-120000-MADEUP.md", "x\n")
print(json.dumps(ts.decisions_page("demo-label")))""")
    return json.loads(out)


WRITERS["task-session-decided"] = decisions_of_a_project


def state_with_a_main(m):
    """state.json once a session was made the main one (`make_main`, with `hc` answered from a script): `main` is then text."""
    folder = own(prefix="shapes-state-", dir=os.environ["HOME"])
    out, _ = ts_run(m, f"""
ts.STATE = {folder!r}
ts.app.run = lambda argv, timeout=60: json.dumps({{"terminals": []}} if argv[:2] == ["hc", "ls"] else {{"labels": {{}}, "address": "t1"}})
ts.make_main("11111111-2222-3333-4444-555555555555", "t1")
print(open({folder + "/state.json"!r}).read())""")
    return json.loads(out)


WRITERS["task-session-state-main"] = state_with_a_main


REVIEW_ITEMS = [  # what gmail-triage hands reviewlib.add: three emails, two from one sender, one dated
    {"id": "m1", "title": "Your receipt from the hardware store", "link": "https://mail.google.com/mail/u/0/#all/th1", "group": "archived",
     "detail": "Hardware store", "meta": {"sender": "Hardware store", "addr": "orders@hardware.example", "sent": "2000-01-01T10:00:00+00:00",
                                          "rec": "archive", "item": "", "area": "home", "ctx": "errands", "deadline": None,
                                          "summary": "A receipt.", "why": "Nothing to do.", "level": "routine", "type": "receipt"}},
    {"id": "m2", "title": "Your other receipt", "link": "https://mail.google.com/mail/u/0/#all/th2", "group": "archived",
     "detail": "Hardware store", "meta": {"sender": "Hardware store", "addr": "orders@hardware.example", "sent": "2000-01-02T10:00:00+00:00",
                                          "rec": "archive", "item": "", "area": "home", "ctx": "errands", "deadline": None,
                                          "summary": "Another receipt.", "why": "Nothing to do.", "level": "routine", "type": "receipt"}},
    {"id": "m3", "title": "Pay the invoice by 2000-02-01", "link": "https://mail.google.com/mail/u/0/#all/th3", "group": "followup",
     "detail": "The plumber · invoice", "meta": {"sender": "The plumber", "addr": "plumber@example.test", "sent": "2000-01-03T10:00:00+00:00",
                                                 "rec": "task", "item": "invoice", "area": "home", "ctx": "computer", "deadline": "2000-02-01",
                                                 "summary": "An invoice.", "why": "It has a date.", "level": "now", "type": "bill"}},
    {"id": "dated:m3", "title": "Pay the invoice by 2000-02-01", "link": "https://mail.google.com/mail/u/0/#all/th3", "group": "dated",
     "detail": "The plumber · due 2000-01-29, by 2000-02-01", "meta": {"sender": "The plumber", "addr": "plumber@example.test",
                                                                       "sent": "2000-01-03T10:00:00+00:00", "rec": "made", "made_task": "9103",
                                                                       "item": "invoice", "area": "home", "ctx": "computer",
                                                                       "deadline": "2000-02-01", "summary": "An invoice.",
                                                                       "why": "It has a date.", "level": "now", "type": "bill"}},
]
UNSUBS = [{"id": "hardware.example", "title": "Hardware store", "link": "https://hardware.example/u/1", "group": "sender", "detail": "hardware.example"}]
GMAIL = {"labels": [{"id": "INBOX", "name": "INBOX", "type": "system"}, {"id": "L1", "name": "Receipts", "type": "user"},
                    {"id": "L2", "name": "taxes/shop expenses", "type": "user"}, {"id": "L3", "name": "Triaged", "type": "user"}],
         "messages": {"m1": {"labelIds": ["INBOX", "L1"], "headers": [{"name": "List-Unsubscribe", "value": "<https://hardware.example/u/1>"},
                                                                       {"name": "List-Unsubscribe-Post", "value": "List-Unsubscribe=One-Click"}]},
                      "m2": {"labelIds": ["INBOX", "L1"], "headers": []},
                      "m3": {"labelIds": ["INBOX"], "headers": [{"name": "List-Unsubscribe", "value": "<mailto:stop@plumber.example>"}]}}}


def seeded(m):
    """Hermes's Review with REVIEW_ITEMS in it, added by reviewlib itself against the made-up Gmail (once per Made)."""
    if getattr(m, "reviewed", False):
        return
    with open(f"{m.root}/gmail.json", "w") as f:
        json.dump(GMAIL, f)
    code = "import json, reviewlib; d = json.load(open(%r)); print(reviewlib.add('email', d['email']), reviewlib.add('unsub', d['unsub']))" % f"{m.root}-items.json"
    with open(f"{m.root}-items.json", "w") as f:
        json.dump({"email": REVIEW_ITEMS, "unsub": UNSUBS}, f)
    r = m.run([sys.executable, "-c", code], cwd=f"{m.root}/.hermes/scripts")
    if r.returncode or r.stdout.strip() != "4 1":
        raise AssertionError(f"reviewlib.add failed: {r.stderr}{r.stdout}")
    m.reviewed = True


def dashboard_answer(path, before=None):
    """What Hermes's dashboard server answers to a GET, with its own made-up Todoist (and Gmail, after `before`)."""
    def get(m):
        if before:
            before(m)
        server = subprocess.Popen([sys.executable, f"{m.root}/.hermes/scripts/dashboard-server.py"], env=m.env, cwd=m.root,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            ready.answers(m.dash, server)
            import urllib.request
            with urllib.request.urlopen(f"http://127.0.0.1:{m.dash}{path}", timeout=30) as r:
                return json.load(r)
        finally:
            server.terminate()
            server.wait()
    return get


def mail_aside(m):
    """`task-session mail` with one card's emails snoozed and a triage log for today."""
    out, _ = ts_run(m, f"""
import os, time
ts.STATE = {own(prefix="shapes-state-", dir=os.environ["HOME"])!r}
ts.snooze("e:dated:m3,m3", "day")
os.makedirs(ts.VAULT + "/_hermes/logs")
open(ts.VAULT + "/" + ts.cmd_mail.TRIAGE_LOG, "w").write(time.strftime("%Y-%m-%d") + " 08:00 | archive | haiku | m1 | Hardware store | Your receipt\\n")
print(json.dumps(ts.mail()))""")
    return json.loads(out)


WRITERS["task-session-mail"] = mail_aside
WRITERS["dashboard-capture"] = dashboard_answer("/api/capture?id=9101")
WRITERS["dashboard-review-email"] = dashboard_answer("/api/review?kind=email", seeded)
WRITERS["dashboard-review-unsub"] = dashboard_answer("/api/review?kind=unsub", seeded)
WRITERS["dashboard-labels"] = dashboard_answer("/api/labels?ids=m1,m2", seeded)
WRITERS["dashboard-rules-from-sender"] = dashboard_answer("/api/rules?id=m1", seeded)


def reviews_state(m):
    """Hermes's own file behind the Review: reviews.json after the emails and an unsubscribe sender were added."""
    seeded(m)
    with open(f"{m.root}/.hermes/state/reviews.json") as f:
        return json.load(f)


WRITERS["reviews-state"] = reviews_state


def rank_state(m):
    """todoist-ops.py's own file behind pin and deadline: rank.json after one of each, in the made-up Todoist."""
    ops = f"{m.root}/.hermes/scripts/todoist-ops.py"
    for argv in (["pin", "t9101"], ["deadline", "t9105", "2030-03-01"]):
        r = m.run([sys.executable, ops, *argv, "--via", "claude"])
        if r.returncode:
            raise AssertionError(f"todoist-ops {' '.join(argv)} failed: {r.stderr}{r.stdout}")
    with open(f"{m.root}/.hermes/state/rank.json") as f:
        return json.load(f)


WRITERS["rank-state"] = rank_state


TS_LOAD = """
import importlib.machinery, importlib.util, json, sys
loader = importlib.machinery.SourceFileLoader("ts", %r)
spec = importlib.util.spec_from_loader("ts", loader)
ts = importlib.util.module_from_spec(spec)
loader.exec_module(ts)
ts.VAULT = %r
ts.task = lambda tid: {"folder": "areas/work/demo", "area": "work"}
ts.hermes = lambda *a, **k: ""
"""
INBOX = "areas/work/demo/demo inbox.md"


def ts_run(m, body):
    """Run `body` with task-session loaded as a module on a new made-up vault."""
    vault = own(prefix="shapes-vault-", dir=os.environ["HOME"])  # not the practice home's own vault: other tests read that
    os.makedirs(f"{vault}/areas/work/demo/stories", exist_ok=True)
    open(f"{vault}/areas/work/demo/stories/README.md", "w").close()
    r = subprocess.run([sys.executable, "-c", TS_LOAD % (f"{HERE}/bin/task-session", vault) + body], capture_output=True, text=True,
                       env=m.env, cwd=m.root, timeout=60)
    if r.returncode:
        raise AssertionError(f"task-session in practice failed: {r.stderr}{r.stdout}")
    return r.stdout, vault


# --- What the seams hand over -------------------------------

OPS = [  # (name in the shape, arguments) in an order that works on one new task, `T`; `S` is its sub-task
    ("create", ["create", "--title", "Paint the gate", "--area", "home", "--context", "errands", "--minutes", "30"]),
    ("step", ["step", "T", "--title", "Buy a brush"]),
    ("file", ["file", "T", "--title", "Paint the gate", "--area", "home", "--context", "errands", "--minutes", "30",
              "--due", "tomorrow at 3pm", "--reminder"]),
    ("reminder", ["reminder", "T"]),
    ("area", ["area", "T", "work"]),
    ("due", ["due", "T", "2030-02-01"]),
    ("priority", ["priority", "T", "1"]),
    ("edit", ["edit", "T", "--append", "Blue."]),
    ("label", ["label", "T", "--add", "fence"]),
    ("label-dry-run", ["label", "T", "--add", "gate", "--dry-run"]),
    ("move", ["move", "T", "doing"]),
    ("deadline", ["deadline", "T", "2030-03-01"]),
    ("pin", ["pin", "T"]),
    ("unpin", ["unpin", "T"]),
    ("demote", ["demote", "T"]),
    ("promote", ["promote", "T", "--priority", "2"]),
    ("close", ["close", "S"]),
    ("reopen", ["reopen", "S"]),
    ("as-family", ["label", "T", "--add", "via-family", "--add", "needs-triage"]),
    ("request", ["request", "T", "do-it"]),
    ("snooze", ["snooze", "T", "4102444800000"]),
    ("labels", ["labels"]),
    ("error", ["due", "t0", "2030-02-01"]),
]


def every_op(m):
    """What `todoist-ops.py` prints for each of its commands, on a task of its own, and for one that fails."""
    out, ids = {}, {"T": "", "S": ""}
    for name, argv in OPS:
        via = [] if argv == ["labels"] else ["--via", "claude"]
        r = m.run([sys.executable, f"{m.root}/.hermes/scripts/todoist-ops.py", *[ids.get(a, a) for a in argv], *via])
        if r.returncode != (name == "error"):
            raise AssertionError(f"todoist-ops {name} failed: {r.stderr}{r.stdout}")
        got = json.loads(r.stdout)
        if name in ("create", "step"):
            ids["T" if name == "create" else "S"] = f"t{got['task_id']}"
        if name != "as-family":
            out[name] = got
    return out


WRITERS["todoist-ops"] = every_op


def only(example, actual):
    """`actual` with just the fields the example has: `hc` gives many more, and new ones must not matter."""
    if isinstance(example, dict) and isinstance(actual, dict):
        return {k: only(example[k], v) for k, v in actual.items() if k in example}
    if isinstance(example, list) and isinstance(actual, list) and example and isinstance(example[0], dict):
        fields = {k: v for item in example for k, v in item.items()}
        return [only(fields, x) for x in actual]
    return actual


def from_hc(name, *args):
    """The fields we read of what the real `hc` answers, about a made-up terminal in the practice session. None where `hc` is a stand-in."""
    def get(m):
        def hc(*argv):
            return subprocess.run(["hc", *argv], capture_output=True, text=True, timeout=60)
        if os.environ.get("HC_SESSION") != "p" or hc("--version").returncode:
            return None
        clean_up.starts_hc()
        for _ in range(3):  # inside the lock the first terminal of a server just started takes ten seconds, on a busy Mac more than the fifteen `hc` waits; the ones after it none
            began = hc("run", "--bg", "--no-parent", "--no-notify", "--label", "role=main", "--json", "sleep", "60")
            if not began.returncode:
                break
        else:
            raise AssertionError(f"the practice `hc` starts no terminal: {began.stderr}")
        terminal = json.loads(began.stdout)["address"]
        try:
            for _ in range(100):  # what runs in it is known a moment after it starts
                if json.loads(hc("get", terminal, "--json").stdout).get("foreground"):
                    break
                time.sleep(0.05)
            return only(shapes.load(name), json.loads(hc(*[terminal if a == "T" else a for a in args], "--json").stdout))
        finally:
            hc("kill", terminal)
            hc("rm", terminal)
            if not json.loads(hc("ls", "--json").stdout)["terminals"]:
                hc("server", "stop")  # the practice session's own, never the real one
    return get


WRITERS["hc-ls"] = from_hc("hc-ls", "ls")
WRITERS["hc-get"] = from_hc("hc-get", "get", "T")

KEEP_ARGS = f"""#!{sys.executable}
import json, os, sys
with open(os.environ["KEPT"], "a") as f:
    f.write(json.dumps(sys.argv[1:] if os.path.basename(sys.argv[0]) == "ha-push" else json.load(sys.stdin)) + "\\n")
"""


def phone_pushes(m):
    """`calls`: the arguments each script that pushes hands to ha-push. `sent`: what the real ha-push makes of the alert's."""
    work = own(prefix="shapes-push-", dir=os.environ["HOME"])
    os.makedirs(f"{work}/.hermes")
    with open(f"{HERE}/hermes/ha-push") as f:
        real = re.sub(r"http://[\d.]+:\d+", "http://ha.example", f.read().replace("/home/hermes", work))
    with open(f"{work}/.hermes/.env", "w") as f:
        f.write("HA_PUSH_WEBHOOK=made-up\n")
    os.makedirs(f"{work}/.hermes/scripts")  # where the real one finds Home Assistant's address
    os.makedirs(f"{work}/.hermes/state")
    with open(f"{HERE}/hermes/private_settings.py") as f, open(f"{work}/.hermes/scripts/private_settings.py", "w") as to:
        to.write(f.read().replace("/home/hermes", work))
    with open(f"{work}/.hermes/state/private.json", "w") as f:
        json.dump({"home_assistant_url": "http://ha.example"}, f)
    for name, text in (("curl", KEEP_ARGS), ("push", real)):
        with open(f"{work}/{name}", "w") as f:
            f.write(text)
        os.chmod(f.name, 0o755)
    push = f"{m.root}/.local/bin/ha-push"
    with open(push) as f:
        stand_in = f.read()

    def kept(argv, name, **kw):
        env = {**m.env, "KEPT": f"{work}/{name}", "PATH": f"{work}:{m.env['PATH']}"}
        r = subprocess.run(argv, capture_output=True, text=True, env=env, timeout=60, **kw)
        if r.returncode:
            raise AssertionError(f"{name}: {r.stderr}{r.stdout}")
        with open(f"{work}/{name}") as f:
            return json.loads(f.read())

    calls = {}
    try:
        with open(push, "w") as f:
            f.write(KEEP_ARGS)
        for name, folder, file, call in (
                ("alert", ".hermes/alerts", "alertlib.py", "m._phone('A check failed', 'The made-up check.')"),
                ("answer", ".hermes/scripts", "answer-question.py",
                 "real = m.subprocess.run; m.http = lambda *a: {'content': '? Is it on?', 'labels': []}; m.ask = lambda q, *_: 'It is on.'; "
                 "m.subprocess.run = lambda argv, **k: 'ha-push' in argv[0] and real(argv, **k); sys.argv[1:] = ['100']; m.main()")):
            code = ("import importlib.util, sys; sys.path.insert(0, '.'); spec = importlib.util.spec_from_file_location('m', %r); "
                    "m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); %s") % (file, call)
            calls[name] = kept([sys.executable, "-c", code], name, cwd=f"{m.root}/{folder}")
    finally:
        with open(push, "w") as f:
            f.write(stand_in)
    calls = json.loads(json.dumps(calls).replace(f"127.0.0.1:{m.dash}", "hermes.example").replace(f"127.0.0.1:{m.port}", "todoist.example"))
    return {"calls": calls, "sent": kept([f"{work}/push", *calls["alert"]], "sent")}


WRITERS["ha-push"] = phone_pushes


class Shapes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.made = Made(None)
        cls.addClassCleanup(cls.made.stop)

    def test_each_writer_gives_its_saved_example(self):
        for name, write in WRITERS.items():
            with self.subTest(shape=name):
                shapes.check(name, write(self.made))

    def test_overview_with_a_task_under_no_project_and_one_left_open_has_the_saved_shape(self):
        """`global-inbox check` says BROKEN on a field the saved example doesn't know, so it must know both."""
        got = glance_of_every_turn(self.made)
        rows = [x for p in got["projects"] for x in p.get("loners", [])]
        self.assertEqual({"button" in x for x in rows}, {True, False})  # one with a way to its session, one that says why not
        self.assertTrue([t for p in got["projects"] for t in p["topics"] if t.get("close")])
        shapes.check("task-session-glance", got)

    def test_what_was_decided_on_is_in_the_saved_shape(self):
        """An example with no row in it lets any row through."""
        rows = lambda got: {d["kind"]: sorted(d) for p in got["projects"] for t in p["topics"] for d in t["decided"]}
        self.assertEqual(sorted(rows(shapes.load("task-session-glance"))), ["picture", "plan"])
        self.assertEqual(rows(shapes.load("task-session-glance")), rows(glance_of_every_turn(self.made)))

    def test_a_plan_card_says_who_asked_and_a_put_off_one_has_its_words(self):
        """The shape lets a field be missing from some cards, so what a plan's card must have is said here."""
        got = plan_cards(self.made)
        items = {i["key"]: i for i in got["items"] if i["kind"] == "plan"}
        self.assertEqual(sorted(items), ["demo:asked", "demo:nobody"])
        for i in items.values():
            self.assertTrue(i["record"] and i["file"] and i["summary"], i["key"])
        self.assertEqual(items["demo:asked"]["asked_by"], "11111111-2222-3333-4444-555555555555")
        self.assertNotIn("asked_by", items["demo:nobody"])
        off = {x["kind"]: x for x in got["snoozed"]}
        self.assertEqual(sorted(off), ["plan", "question", "task"])
        self.assertEqual(off["task"]["under"], "made-up")  # A label with no note: said on a put-off line too
        self.assertTrue(off["plan"]["record"] and off["plan"]["summary"] and off["plan"]["text"] and off["question"]["text"])
        saved = shapes.load("task-session-cards")
        for found, examples in ((got["items"], saved["items"]), (got["snoozed"], saved["snoozed"])):
            self.assertEqual({k for x in found for k in x} - {k for x in examples for k in x} - {"topic"}, set())

    def test_a_family_request_among_the_cards_doesnt_stop_an_install(self):
        """An install holds today's cards against the shapes, and most days have no request."""
        for name in ("task-session-cards", "task-session-glance"):
            got = shapes.load(name)
            next(i for i in got.get("cards", got)["items"] if i["kind"] == "task")["request"] = "Pip"
            shapes.check(name, got)

    def test_a_talk_that_was_read_doesnt_stop_an_install(self):
        """Messages say whether a talk was read only once the owner has opened one: read to its end, or with a reply after it."""
        opened = "ts.talk_seen(next(m['id'] for m in ts.messages()['messages'] if m['text'] == 'On the topic?')%s)"
        for name, until in (("read", ""), ("a reply after it", ", 1")):
            with self.subTest(name):
                got = messages_of_every_kind(self.made, opened % until)
                self.assertTrue([x for x in got["messages"] if x.get("read")])
                shapes.check("task-session-messages", got)

    def test_asking_on_a_thing_doesnt_stop_an_install(self):
        """As above: words on a result, a job, an area and a decision, and the ones that go on there."""
        ask = """
for kind in ("result", "job", "area", "decision"):
    asked = ts.note_said("say", "How so?", project=%r, private=False, on={"kind": kind, "id": kind + "-1", "said": "It stands."}, **more)
    ts.note_passed(asked, "came", text="It does.")
    ts.note_said("say", "And then?", project=%r, private=False, after=asked, **more)
"""
        got = messages_of_every_kind(self.made, "more = {}" + ask % ("made-up", "made-up"))
        self.assertEqual(sum(m["text"] == "How so?" for m in got["messages"]), 4)
        shapes.check("task-session-messages", got)
        for on in ('{"topic": "door"}', "{}"):  # on a topic's page, and on the project's
            with self.subTest(on):
                got = glance_of_every_turn(self.made, f"more = {on}" + ask % ("demo-label", "demo-label"))
                self.assertIn('"thing": ', json.dumps(got))
                shapes.check("task-session-glance", got)

    def test_what_the_owner_did_doesnt_stop_an_install(self):
        """As above, each done with the code itself: a report put on a topic, words on a plan with no reply yet, a plan changed, and answers from the guest's page."""
        did = {"put": 'ts.topic_put(ts.note_said("report", "Oiled it.", project="demo-label"), "phone-page")',
               "slow": """
time.time = lambda: clock() - 3600
ts.handed(ts.note_said("say", "Why so?", topic="door", project="demo-label", private=False, key=card["key"], card=card["id"], about=card["text"]), sids[1], (None, 0))
time.time = clock""",
               "ref": 'ts.topic_log("item", "phone-page", ref="demo:1")',  # an issue on a topic
               "took": 'ts.answer("demo:door-plan", "Change: use oak")',
               "theirs": """
from core import guest
came = {"id": "h1", "open": 0, "project": "demo-label", "answers": [{"q": "q1", "title": "Which hinge?", "choice": "Brass", "words": "", "pics": []}]}
ts.book().add({"ev": "card", "id": "h1", "at": time.time(), "key": "demo-label:answers-h1", "heard": "h1", "answers": came["answers"], **guest.card(came, "Pip")})"""}
        for field, code in did.items():
            with self.subTest(field):
                got = glance_of_every_turn(self.made, code)
                self.assertIn(f'"{field}": ', json.dumps(got))
                shapes.check("task-session-glance", got)
                got["cards"]["items"] = [i for i in got["cards"]["items"] if i["kind"] != "waits"]  # only the glance adds these
                shapes.check("task-session-cards", got["cards"])

    def test_a_put_off_card_or_one_closed_today_doesnt_stop_an_install(self):
        """As above: most days have none, so the saved examples lack them."""
        got = shapes.load("task-session-cards")
        del got["items"][-1]["buttons"]  # one closed today has none
        shapes.check("task-session-cards", got)
        got = shapes.load("task-session-topics")
        got["topics"][0]["cards"][0]["until"] = 1782000000
        shapes.check("task-session-topics", got)
        got = shapes.load("task-session-glance")
        topic = next(t for p in got["projects"] for t in p["topics"] if t["cards"])
        topic["card_off"] = topic["quiet"] = topic["taking"] = True
        topic["cards"][0]["until"] = 1782000000
        got["cards"]["items"][0]["done"] = "2026-12-25T15:00:00-06:00"
        del got["cards"]["items"][-1]["buttons"]  # one closed today has none
        shapes.check("task-session-glance", got)

    def test_the_buttons_of_no_state_stop_an_install(self):
        """As above: on most days no topic, card or message is in some of the states of `core/buttons.py`, so each row is held against the shapes here."""
        thing = {"steps": [], "choices": ["Yes", "No"], "recommended": 0, "sessions": [{"state": state, "args": ["resume", "x"]} for state in ("idle", "ended")]}
        places = {"topic": [("task-session-glance", lambda d: next(t for p in d["projects"] for t in p["topics"]))],
                  "card": [("task-session-cards", lambda d: next(i for i in d["items"] if "buttons" in i)), ("task-session-glance", lambda d: next(i for i in d["cards"]["items"] if "buttons" in i))],
                  "queue": [("gi-questions", lambda d: d[0])], "message": [("task-session-messages", lambda d: d["messages"][0]), ("task-session-messages", lambda d: d["finished"][0])],
                  "project": [("task-session-glance", lambda d: next(x for x in d["lines"] if x.get("buttons")))],
                  "task": [("task-session-board", lambda d: d["columns"]["todo"][0]), ("task-session-cards", lambda d: next(i for i in d["items"] if i["kind"] == "task"))]}
        for (kind, state), row in buttons.TABLE.items():
            show, more = ([b for word in buttons.words(half) for b in buttons.made(kind, state, word, thing)] for half in row.split("|"))
            for name, find in places.get("queue" if state.startswith("queue") else kind, ()):  # A session's button isn't sent as `buttons`
                with self.subTest(state, kind=kind, shape=name):
                    got = shapes.load(name)
                    find(got)["buttons"] = {"show": show, "more": more, "say": ""}
                    shapes.check(name, got)

    def test_the_checker_names_the_shape_and_the_field(self):
        board = shapes.load("what-now-board")
        board["columns"]["todo"][0].pop("priority")
        board["columns"]["todo"][0]["prio"] = 1
        with self.assertRaises(AssertionError) as e:
            shapes.check("what-now-board", board)
        self.assertIn("shape what-now-board", str(e.exception))
        self.assertIn("columns.todo[0].priority: missing", str(e.exception))
        self.assertIn("columns.todo[0].prio: not in the shape", str(e.exception))

    def test_hermes_reads_the_saved_review_and_rank_files(self):
        """Hermes's own files, replaced by the saved examples (a key `*` becomes a real one): what reads them must still work."""
        m = self.made
        with open(f"{m.root}-saved-reviews.json", "w") as f:
            json.dump({"email": shapes.load("reviews-state")["*"]}, f)
        with open(f"{m.root}-saved-rank.json", "w") as f:
            json.dump({"9101": shapes.load("rank-state")["*"]}, f)
        code = ("import importlib.util, json, reviewlib; spec = importlib.util.spec_from_file_location('wn', 'what-now.py'); "
                "wn = importlib.util.module_from_spec(spec); spec.loader.exec_module(wn); "
                "print(json.dumps([[i['id'] for g in reviewlib.payload('email')['email']['groups'] for i in g['items']], wn.pins()]))")
        env = {**m.env, "REVIEWLIB_STATE": f"{m.root}-saved-reviews.json", "RANK_STATE": f"{m.root}-saved-rank.json"}
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=f"{m.root}/.hermes/scripts", timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        ids, pins = json.loads(r.stdout)
        self.assertEqual(sorted(ids), ["dated:m3", "m1", "m2", "m3"])
        self.assertEqual(pins, {"9101": shapes.load("rank-state")["*"]["pin_until"]})

    def test_each_push_keeps_its_arguments_in_place(self):
        """ha-push takes its arguments by position, which a shape can't see: a caller that drops or swaps one is caught here."""
        saved, now = shapes.load("ha-push"), phone_pushes(self.made)
        self.assertEqual(now, saved)
        self.assertEqual(list(saved["sent"].values()), saved["calls"]["alert"])

    def test_what_asks_hc_reads_the_saved_answers(self):
        """`hc` replaced by one that prints the saved examples: task-session, the front-desk hook and `check` must still read them."""
        fake = f"{self.made.home}/.local/bin/hc"
        with open(fake, "w") as f:
            f.write(f'#!/bin/sh\ncase "$1" in ls) cat "{shapes.FOLDER}/hc-ls.json";; get) cat "{shapes.FOLDER}/hc-get.json";; *) exit 1;; esac\n')
        os.chmod(fake, 0o755)
        self.addCleanup(os.remove, fake)
        saved = shapes.load("hc-get")
        sessions = own(prefix="shapes-sessions-", dir=os.environ["HOME"])
        with open(f"{sessions}/1.json", "w") as f:
            json.dump({"sessionId": "s1", "pid": saved["foreground"]["pid"]}, f)
        out, _ = ts_run(self.made, f"""
ts.app.SESSIONS, ts.app.alive = {sessions!r}, lambda pid: True
up, term = ts.app.running("s1")
print(json.dumps([up, term["address"], ts.app.state_of(term)]))""")
        self.assertEqual(json.loads(out), [True, saved["address"], saved["status"]["state"]])
        load = ("import importlib.machinery, importlib.util, json, sys; sys.path[:0] = [%r]; l = importlib.machinery.SourceFileLoader('m', %r); "
                "m = importlib.util.module_from_spec(importlib.util.spec_from_loader('m', l)); l.exec_module(m); ")
        r = self.made.run([sys.executable, "-c", load % (f"{HERE}/tools", f"{HERE}/bin/front-desk-hook") + "print(json.dumps(m.difference({'gone'}, m.live())))"])
        self.assertEqual((r.returncode, r.stdout.strip()), (0, json.dumps([[saved["name"]], ["gone"]])), r.stderr)
        r = self.made.run([sys.executable, "-c", load % (f"{HERE}/tools", f"{HERE}/bin/global-inbox") + "m.check_terminals()"])
        self.assertEqual((r.returncode, r.stdout), (0, ""), r.stderr)  # it could look, and the saved terminal has its labels

    def test_the_way_back_writes_the_saved_for_jordy_item(self):
        """A card of the record on its way back to an empty inbox: the file is then the saved example, byte for byte."""
        _, vault = ts_run(self.made, """
ts.STATE = ts.VAULT + "/state"
dest = ts.VAULT + "/areas/work/demo/demo inbox.md"
ts.write(dest, ts.open_inbox(dest, "work"))
ts.ask("t9102", "Which colour?", slug="q-t9102-1", choices=["red", "blue (recommended)"])
with ts.locked():
    ts.back_cards()""")
        with open(f"{vault}/{INBOX}") as f, open(f"{shapes.FOLDER}/for-jordy-item.md") as saved:
            self.assertEqual(f.read(), saved.read(), "shape for-jordy-item (shapes/for-jordy-item.md)")

    def test_task_session_reads_the_saved_for_jordy_item(self):
        out, _ = ts_run(self.made, f"""
import shutil, os
dest = os.path.join(ts.VAULT, {INBOX!r})
ts.STATE = ts.VAULT + "/state"
shutil.copyfile({shapes.FOLDER + "/for-jordy-item.md"!r}, dest)
os.utime(dest, (0, 0))
ts.take_cards()
print(json.dumps([q for q in ts.open_questions() if q["key"].startswith("demo:")]))""")
        [q] = json.loads(out)
        self.assertEqual((q["key"], q["task"], q["kind"], q["choices"], q["recommended"], q["project"]),
                         ("demo:q-t9102-1", "t9102", "choose", ["red", "blue"], 1, "demo"))
        self.assertEqual(q["text"], "Which colour?")

    def test_every_script_still_uses_the_labels_written_down(self):
        """shapes/label-names.json: label -> the scripts that use it. A rename in one script fails here, naming both."""
        for label, files in shapes.load("label-names").items():
            for name in files:
                with open(f"{HERE}/{name}", encoding="utf-8") as f:
                    text = f.read()
                self.assertRegex(text, r"""["'`]%s["'`]|@%s\b""" % (re.escape(label), re.escape(label)),
                                 f"label-names: {name} no longer uses label {label!r}")

    def test_labels_missing_from_the_account(self):
        names = shapes.load("label-names")
        self.assertEqual(shapes.labels_missing(list(names)), [])
        self.assertEqual(shapes.labels_missing([n for n in names if n != "pin"]), ["pin"])

    def test_task_session_reads_the_saved_state_with_a_main(self):
        folder = own(prefix="shapes-state-", dir=os.environ["HOME"])
        shutil.copy(f"{shapes.FOLDER}/task-session-state-main.json", f"{folder}/state.json")
        out, _ = ts_run(self.made, f"ts.STATE = {folder!r}\nprint(json.dumps(ts.state()))")
        self.assertEqual(json.loads(out)["main"], shapes.load("task-session-state-main")["main"])

    def test_task_session_reads_the_saved_what_now_board(self):
        """Hermes's answer replaced by the saved example: `task-session board` must still read it."""
        ssh = f"{self.made.home}/.local/bin/ssh"
        saved = f"{shapes.FOLDER}/what-now-board.json"
        with open(ssh) as f:
            real = f.read()
        try:
            with open(ssh, "w") as f:
                f.write(f'#!/bin/sh\ncase "$*" in *"what-now.py"*"board"*) cat "{saved}";; *) echo "[]";; esac\n')
            out = self.made.json([sys.executable, f"{HERE}/bin/task-session", "board"])
        finally:
            with open(ssh, "w") as f:
                f.write(real)
        self.assertEqual(out["columns"]["todo"][0]["id"], shapes.load("what-now-board")["columns"]["todo"][0]["id"])



class StateKeys(unittest.TestCase):
    def test_every_top_level_key_task_session_writes_is_in_the_state_shape(self):
        # seen twice (handover, snoozed): a new key in state.json made `global-inbox check` say BROKEN
        import re
        source = task_session()
        written = set(re.findall(r'\bs\["(\w+)"\]\s*=[^=]', source)) | set(re.findall(r'\bs\.setdefault\("(\w+)"', source))
        written |= {k for line in re.findall(r'\bs\["\w+"\](?:, s\["\w+"\])+ =', source) for k in re.findall(r'"(\w+)"', line)}
        written -= {"cwd", "edited", "empty", "private", "scheduled", "sid", "task", "title", "last"}  # A session's facts, not state.json
        with open(f"{shapes.FOLDER}/task-session-state.json") as f:
            listed = set(json.load(f))
        self.assertGreater(len(written), 5, written)  # the scan itself still finds the keys
        self.assertEqual(sorted(written - listed), [], "task-session writes these to state.json; add them to shapes/task-session-state.json")

if __name__ == "__main__":
    if sys.argv[1:2] == ["print"]:
        made = Made(None)
        try:
            print(json.dumps(WRITERS[sys.argv[2]](made), indent=1))
        finally:
            made.stop()
    else:
        unittest.main()
