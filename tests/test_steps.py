"""Steps, order, blocked and where a topic stands, kept up by the work, on a made-up vault and clock."""
import fcntl
import importlib.machinery
import json
import os
import re
import shlex
import subprocess
import sys
import threading
import unittest

from paths import ROOT, part
import test_topics
from test_topics import A, B, DAY, MIN, words_in

ts = test_topics.ts
C = "33333333-3333-3333-3333-333333333333"
PLAN = "# Search\n\n## Chunk 1: The box\n\nx\n\n## Chunk 2: The list\n\n```\n## Chunk 9: in a listing\n```\n\n## Release\n\n## Session log\n\n## Chunk 7: not a step\n"


class Base(test_topics.Base):
    def setUp(self):
        super().setUp()
        ts.HIDE = False
        self.addCleanup(setattr, ts, "HIDE", False)  # `main` sets it
        self.launch = importlib.machinery.SourceFileLoader("launch", f"{ROOT}/skills/project/bin/launch").load_module()
        ts.topic_join("search", "Find a recipe", "proj")
        self.note_says(PLAN)

    def note_says(self, text, name="70-search"):
        ts.write(f"{ts.VAULT}/areas/x/proj/stories/{name}.md", text)

    def begins(self, sid, kind="impl", topic="search", step=None, pid=1, guard=True):
        """What `launch KIND --topic NAME [--step N]`, the hook and Herdr leave behind."""
        self.later(1)
        name, _, ident = ts.topic_enter(topic, "x", "proj", step, starting=kind).partition(" ")
        self.record(sid, {"project": "proj", "role": kind, "from": "launch", **({"guard": True} if guard else {}), "topic": name, **({"step": ident} if ident else {})})
        ts.write(f"{ts.app.SESSIONS}/{pid}.json", json.dumps({"pid": pid, "sessionId": sid, "cwd": "/"}))
        self.status[pid] = "working"
        self.speaks(sid, "user", "go")
        ts.look()

    def says(self, sid, words="Done", **more):
        self.later(1)
        self.be(sid)
        try:
            return ts.report(words, **more)
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def closed(self, pid=1):
        self.later(1)
        self.ends(pid)
        ts.look()

    def files(self, sid=None, name="70-search"):
        self.later(1)
        if sid:
            self.be(sid)
        try:
            return ts.ask_plan("proj", "Plan is ready", ["one"], name, topic=None if sid else "search")
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID", None)

    def answers(self, words="Approved"):
        self.later(1)
        ts.answer(next(q["key"] for q in ts.open_questions() if q["kind"] == "plan"), words)

    def at(self, name="search"):
        ts.look()
        return next(t for p in ts.glance()["projects"] for t in p["topics"] if t["name"] == name)

    def stands(self, name="search"):
        t = self.at(name)
        return t["state"], t["line"]

    def ticks(self, name="search"):
        return "".join("x" if s["done"] else "." for s in self.at(name)["steps"])

    def planned(self):
        """A topic with its plan approved: Plan ticked, two chunks and Release ahead."""
        self.files()
        self.answers()


class Life(Base):
    def test_from_plan_to_done_and_nobody_types_a_status(self):
        """Criterion 7."""
        self.assertEqual(self.stands(), ("idea", ""))
        self.begins(A, "plan")
        self.assertEqual((self.stands(), self.ticks()), (("works", "Plan"), "."))
        said = self.files(A)
        self.assertIn("3 steps found", said)
        self.assertEqual([s["name"] for s in self.at()["steps"]], ["Plan", "The box", "The list", "Release"])
        self.assertEqual((self.stands(), self.ticks()), (("needs", "Plan waits for your yes"), "...."))
        self.says(A)
        self.closed()
        self.assertEqual((self.stands()[0], self.ticks()), ("needs", "...."))  # reported and closed, but no yes yet
        self.answers()
        self.assertEqual((self.stands(), self.ticks()), (("planned", "The box"), "x..."))
        self.begins(B, pid=2)
        self.assertEqual(self.stands(), ("works", "The box"))
        self.assertIn("Step 1 is ticked once this session is closed", self.says(B, "Box built", result="The box is there", left="nothing"))
        self.status[2] = "done"
        self.assertEqual((self.stands(), self.ticks()), (("works", "Its session has reported and is being checked"), "x..."))  # the desk hasn't closed it, and one chunk of two isn't built
        self.closed(2)
        self.assertEqual((self.stands(), self.ticks()), (("planned", "The list"), "xx.."))
        self.begins(C, pid=3)
        self.says(C, unfinished=True)
        self.status[3] = "done"
        self.assertEqual((self.stands(), self.ticks()), (("works", "Its session has reported and is being checked"), "xx.."))
        self.says(C)
        self.assertEqual((self.stands(), self.ticks()), (("works", "Built, waits for the install"), "xx.."))
        self.closed(3)
        self.assertEqual((self.stands(), self.ticks()), (("planned", "Release"), "xxx."))
        fourth = "44444444-4444-4444-4444-444444444444"
        self.begins(fourth, "deploy", pid=4)
        self.assertEqual(self.stands(), ("works", "Release"))
        self.assertIn(", on Release (deploy)", ts.glance_text("proj"))
        self.says(fourth, "Live", result="You can search by ingredient", left="Jordy tries it")
        self.closed(4)
        self.assertEqual((self.stands(), self.ticks()), (("done", "You can search by ingredient"), "xxxx"))

    def test_a_topic_without_steps_is_done_by_a_report_that_leaves_nothing(self):
        for n, (left, state) in enumerate((("nothing", "done"), ("Nothing.", "done"), ("Nothing is left", "done"), ("Nothing for you; the desk installs it", "planned"))):
            sid = f"{n}{A[1:]}"
            name = f"small-{state}-{len(left or '')}"
            ts.topic_join(name, "x", "proj")
            self.begins(sid, "impl", name)
            self.says(sid, left=left)
            self.status[1] = "done"
            self.closed()
            self.assertEqual(self.stands(name), (state, "Done" if state == "done" else left), left)
        self.begins(B, "impl", "small-done-7")
        self.says(B, left="nothing", unfinished=True)
        self.closed()
        self.assertEqual(self.stands("small-done-7")[0], "planned")

    def test_a_plan_without_headings_is_planned_and_never_done(self):
        self.note_says("# Search\n\nWords only.\n")
        self.assertIn("no steps found", self.files())
        self.answers()
        self.assertEqual((self.stands()[0], self.ticks()), ("planned", "x"))

    def test_closed_by_hand_and_opened_again(self):
        self.planned()
        self.later(1)
        ts.topic_done("search")
        self.assertEqual(self.stands()[0], "done")
        self.later(1)
        ts.topic_reopen("search")
        self.assertEqual(self.stands()[0], "planned")
        self.later(1)
        ts.topic_done("search")
        self.begins(A)
        self.assertEqual(self.stands(), ("works", "The box"))


class Ticks(Base):
    def setUp(self):
        super().setUp()
        self.planned()

    def test_no_tick_without_a_report_or_an_end_or_when_it_says_unfinished(self):
        self.begins(A)
        self.closed()
        self.assertEqual((self.stands()[0], self.ticks()), ("stopped", "x..."))  # killed
        self.begins(B, pid=2)
        self.assertIn("stays open", self.says(B, unfinished=True))
        self.closed(2)
        self.assertEqual((self.stands(), self.ticks()), (("planned", "The box"), "x..."))
        self.begins(C, pid=3)
        self.says(C)
        self.says(C, "Not so: a test fails", unfinished=True)  # the newest report counts
        self.closed(3)
        self.assertEqual(self.ticks(), "x...")

    def test_a_correction_holds_until_something_newer(self):
        self.begins(A)
        self.says(A)
        self.closed()
        self.assertEqual(self.ticks(), "xx..")
        self.later(1)
        ts.topic_step("search", "1", "open")
        self.assertEqual((self.ticks(), self.stands()), ("x...", ("planned", "The box")))
        self.begins(B, pid=2)
        self.says(B)
        self.closed(2)
        self.assertEqual(self.ticks(), "xx..")
        self.later(1)
        ts.topic_step("search", "release", "done")
        self.assertEqual(self.ticks(), "xx.x")
        self.assertRaises(ts.Stop, ts.topic_step, "search", "8", "done")

    def test_a_correction_between_the_report_and_the_end_is_not_undone_by_the_end(self):
        self.begins(A)
        self.says(A)
        self.later(1)
        ts.topic_step("search", "1", "open")
        self.closed()
        self.assertEqual(self.ticks(), "x...")

    def test_of_several_at_work_the_line_is_the_step_of_the_last_to_begin(self):
        self.begins(A)
        self.begins(B, step="2", pid=2)
        self.begins(C, "review", pid=3)
        self.assertEqual(self.stands(), ("works", "The list"))

    def test_a_session_file_that_cannot_be_read_ticks_nothing(self):
        self.begins(A)
        self.says(A)
        self.later(5 * MIN)
        for text in ("", '{"pid": 1, "sess'):
            ts.write(f"{ts.app.SESSIONS}/1.json", text)
            self.assertEqual(self.ticks(), "x...", repr(text))
        os.remove(f"{ts.app.SESSIONS}/1.json")  # gone for one look, and back as the same process: that was no end
        ts.look()
        self.later(MIN)
        ts.write(f"{ts.app.SESSIONS}/1.json", json.dumps({"pid": 1, "sessionId": A}))
        self.assertEqual(self.ticks(), "x...")
        self.closed()
        self.assertEqual(self.ticks(), "xx..")

    def test_reopening_a_session_changes_nothing_until_it_reports(self):
        self.begins(A)
        self.says(A)
        self.closed()
        self.later(DAY)
        for pid, state in ((7, "working"), (7, "done")):  # another process
            ts.write(f"{ts.app.SESSIONS}/7.json", json.dumps({"pid": pid, "sessionId": A}))
            self.status[7] = state
            self.assertEqual((self.ticks(), self.stands()), ("xx..", ("planned", "The list")))
        self.says(A, "It was wrong", unfinished=True)
        self.assertEqual(self.ticks(), "x...")

    def test_a_review_carries_no_step_and_a_fix_opens_the_step_it_is_started_on(self):
        self.begins(A)
        self.says(A)
        self.closed()
        self.begins(B, "review", pid=2)
        self.assertEqual(self.at()["sessions"][0]["step"], None)
        self.says(B)
        self.closed(2)
        self.assertEqual(self.ticks(), "xx..")
        self.begins(C, step="1", pid=3)
        self.assertEqual((self.ticks(), self.stands()), ("x...", ("works", "The box")))
        self.says(C)
        self.closed(3)
        self.assertEqual(self.ticks(), "xx..")

    def test_a_plan_session_that_ends_without_a_plan_does_not_tick_plan(self):
        ts.topic_join("other", "x", "proj")
        self.begins(A, "plan", "other")
        self.says(A, "It needs a decision first", left="Pick one")
        self.closed()
        self.assertEqual((self.stands("other"), self.ticks("other")), (("idea", "Pick one"), "."))

    def test_a_claude_p_inside_a_session_neither_opens_nor_ticks_its_step(self):
        self.begins(A)
        self.says(A)
        self.closed()
        step = self.at()["steps"][1]["id"]
        self.record(B, {"project": "proj", "role": "impl", "from": "launch", "topic": "search", "step": step})
        self.speaks(B, "user", "2+2", entry="sdk-cli")
        ts.put_session(B)
        ts.look()
        self.assertEqual(self.ticks(), "xx..")


class Filed(Base):
    def test_a_plan_filed_again_keeps_its_ticks_and_has_no_step_twice(self):
        """Criterion 9."""
        self.planned()
        self.begins(A)
        self.says(A)
        self.closed()
        ids = [s["id"] for s in self.at()["steps"]]
        self.note_says("## Chunk 1: The box\n\n## Chunk 2: Another list\n\n## Chunk 3: The list\n\n## Release\n")
        self.files()
        self.assertEqual(self.ticks(), ".x...")  # Plan is open until the yes to the new one
        self.answers("Change: shorter")
        self.assertEqual((self.stands()[0], self.ticks()), ("needs", ".x..."))  # A private card: nobody has read the change
        self.files()
        self.answers()
        now = self.at()["steps"]
        self.assertEqual((self.ticks(), [s["name"] for s in now]), ("xx...", ["Plan", "The box", "Another list", "The list", "Release"]))
        self.assertEqual([now[i]["id"] for i in (0, 1, 3, 4)], ids)

    def test_a_note_changed_before_the_yes_brings_its_new_steps(self):
        self.files()
        self.note_says("## Chunk 1: The box\n\n## Chunk 2: Changed\n")
        with self.assertRaises(ts.Stop):
            self.answers()
        self.assertEqual([s["name"] for s in self.at()["steps"]], ["Plan", "The box", "Changed"])
        self.assertEqual(self.ticks(), "...")
        self.answers()
        self.assertEqual(self.ticks(), "x..")

    def test_two_plans_on_one_topic_have_their_own_numbers(self):
        self.planned()
        self.note_says("## Chunk 1: The box\n", "71-more")
        self.files(name="71-more")
        self.assertEqual([s["n"] for s in self.at()["steps"]], [0, 1, 2, 3, 4])
        self.assertEqual(len({s["id"] for s in self.at()["steps"]}), 5)

    def test_a_plan_on_no_topic_says_so_and_a_story_from_before_gets_its_steps(self):
        self.assertIn("it is on no topic", ts.ask_plan("proj", "Plan is ready", ["one"], "70-search"))
        self.assertEqual(ts.topic_steps("search", "70-search"), "search: 3 steps found: 1, 2, release")
        self.later(1)
        ts.topic_step("search", "plan", "done")
        self.assertEqual((self.stands(), self.ticks()), (("planned", "The box"), "x..."))
        self.assertRaises(ts.Stop, ts.topic_steps, "search", "no-such-note")


    def test_an_approval_from_before_the_card_was_in_the_record_is_not_waiting_for_a_session(self):
        def old(words):  # as the move from the old files left it: no card says this is its answer, and it was never marked over
            self.later(1)
            m = ts.said_line("answer", words, key="proj:plan-1", about="Plan is ready", topic="search", private=False)
            ts.book().add(m, ts.passed_line(m["id"], "held"))

        old("Approved")
        ts.topic_steps("search", "70-search")
        self.assertEqual(self.stands()[0], "stopped")  # Plan is still open
        self.later(1)
        ts.topic_step("search", "plan", "done")
        self.assertEqual(self.stands(), ("planned", "The box"))
        old("Approved")  # said after the tick: not the approval that ticked it
        self.assertEqual(self.stands()[0], "stopped")

    def test_other_words_from_before_still_wait_for_a_session(self):
        self.later(1)
        m = ts.said_line("answer", "Use the blue one", key="proj:colour", topic="search", private=False)
        ts.book().add(m)
        ts.topic_steps("search", "70-search")
        self.later(1)
        ts.topic_step("search", "plan", "done")
        self.assertEqual(self.stands()[0], "stopped")


class Waiting(Base):
    def test_blocked_ends_by_itself(self):
        """Criterion 8."""
        self.planned()
        ts.topic_join("oven", "x", "proj")
        self.later(1)
        ts.topic_blocked("search", "needs heat", on="oven")
        self.assertEqual(self.stands(), ("blocked", "needs heat · waits for Oven"))
        self.begins(A, "impl", "oven")
        self.says(A, left="nothing")
        self.closed()
        self.assertEqual((self.stands("oven")[0], self.stands()[0]), ("done", "planned"))
        tomorrow = ts.datetime.date.fromtimestamp(ts.time.time() + DAY).isoformat()
        ts.topic_blocked("search", "", until=tomorrow)
        self.assertEqual(self.stands(), ("blocked", f"until {tomorrow}"))
        self.later(DAY)
        self.assertEqual(self.stands()[0], "planned")
        ts.topic_blocked("search", "no paint")
        self.assertEqual(self.stands(), ("blocked", "no paint"))
        self.begins(B, pid=2)
        self.assertEqual(self.stands()[0], "works")
        self.says(B, unfinished=True)
        self.closed(2)
        self.assertEqual(self.stands()[0], "planned")
        ts.topic_blocked("search", "again")
        ts.topic_unblock("search")
        self.assertEqual(self.stands()[0], "planned")
        for bad in (("search", ""), ("search", "x", "search"), ("search", "x", "no-such"), ("search", "x", None, "soon"), ("search", "x", None, "2000-01-01")):
            self.assertRaises(ts.Stop, ts.topic_blocked, *bad)

    def test_a_session_that_was_closed_after_it_said_so_leaves_it_blocked(self):
        self.planned()
        self.begins(A)
        self.later(1)
        ts.topic_blocked("search", "no key")
        self.assertEqual(self.stands()[0], "works")  # it is still at it
        self.closed()
        self.assertEqual(self.stands(), ("blocked", "no key"))

    def test_the_order_is_the_one_said_and_a_new_topic_goes_to_the_bottom(self):
        for name in ("one", "two", "three"):
            self.later(1)
            ts.topic_join(name, "x", "proj")
        listed = lambda: [t["name"] for p in ts.glance()["projects"] for t in p["topics"]]
        self.assertEqual(listed(), ["search", "one", "two", "three"])
        ts.topic_order(["three", "one"])
        self.assertEqual(listed(), ["three", "one", "search", "two"])
        ts.topic_order(["two"])
        self.later(1)
        ts.topic_join("four", "x", "proj")
        self.assertEqual(listed(), ["two", "three", "one", "search", "four"])
        self.assertRaises(ts.Stop, ts.topic_order, ["one", "no-such"])

    def test_paused_is_planned_at_its_step_and_going_on_is_in_progress(self):
        self.planned()
        self.task("t7", "Search")
        ts.topic_add("search", "t7")
        self.begins(A)
        self.columns["todo"][0]["description"] = f"Continue: mac {A} /tmp"
        ts.task = lambda tid: self.columns["todo"][0]
        ts.app.running = lambda sid: (False, None)
        self.addCleanup(setattr, ts, "task", REAL_TASK)
        ts.app.new_tab, real = lambda *a, **kw: "t9", ts.app.new_tab
        self.addCleanup(setattr, ts.app, "new_tab", real)
        self.ends()
        ts.pause("t7")
        self.assertEqual(self.stands(), ("planned", "The box"))
        self.later(DAY)
        ts.go("t7")
        self.assertEqual(self.stands(), ("works", "The box"))


REAL_TASK = ts.task


class Tasks(Base):
    """A session on a task is on the task's topic."""

    def setUp(self):
        super().setUp()
        self.task("t1", "Fix the: gate!", folder="areas/x/proj")
        self.columns["todo"][0]["project"] = "proj"
        real = {n: getattr(part(ts, n), n) for n in ("task", "new_tab")}
        self.addCleanup(lambda: [setattr(part(ts, n), n, v) for n, v in real.items()])
        ts.task = lambda tid: next(t for items in self.columns.values() for t in items if t["id"] == tid)
        ts.app.new_tab = lambda name, folder, argv, focus=True: self.tabs.append(argv) or "t9"
        ts.app.running = lambda sid: (False, None)
        self.tabs, self.moves = [], []
        real_hermes = self.hermes
        ts.hermes = lambda script, *args: self.moves.append(args) if args[0] in ("move", "demote", "promote") else real_hermes(script, *args)

    def sid(self):
        return next(sid for sid in ts.session_lines() if sid not in (A, B, C))

    def test_open_makes_one_with_the_tasks_title_and_the_report_closes_it(self):
        ts.open_session("t1")
        t = self.at("fix-the-gate")
        self.assertEqual((t["title"], t["for"], t["state"], t["steps"]), ("Fix the: gate!", "t1", "works", []))
        self.assertEqual(ts.topics_kept()[0]["fix-the-gate"]["project"], "proj")
        self.assertIn("task-session report", self.tabs[0][-1])
        self.assertEqual(self.moves, [])  # the Doing mark is Jordy's
        sid = self.sid()
        ts.write(f"{ts.app.SESSIONS}/5.json", json.dumps({"pid": 5, "sessionId": sid}))
        self.status[5] = "working"
        ts.look()
        self.says(sid, "Gate fixed", left="nothing")
        self.closed(5)
        self.assertEqual(self.stands("fix-the-gate"), ("done", "Gate fixed"))
        self.columns["todo"][0]["description"] = ""  # another session on it: the topic is opened again, not made twice
        self.later(1)
        ts.unattended("t1")
        self.assertEqual((self.stands("fix-the-gate")[0], len(self.at("fix-the-gate")["sessions"])), ("works", 2))
        self.assertEqual([n for n in ts.topics_kept()[0] if "gate" in n], ["fix-the-gate"])

    def test_the_open_one_is_joined_of_several_the_most_pressing(self):
        for name in ("gate-a", "gate-b"):
            self.later(1)
            ts.topic_join(name, "x", "proj")
            ts.topic_add(name, "t1")
        ts.topic_order(["gate-b"])
        self.assertEqual(ts.topic_links().get("t1"), None)  # which of the two, nobody can tell
        ts.open_session("t1")
        self.assertEqual((self.stands("gate-b")[0], self.stands("gate-a")[0]), ("works", "idea"))
        self.later(1)
        ts.topic_done("gate-a")
        self.assertEqual(ts.topic_links()["t1"], "gate-b")

    def test_two_tasks_of_one_title_have_two_topics_and_a_title_with_no_name_in_it_works(self):
        self.task("t2", "Fix the gate")
        self.task("t3", "修理")
        self.task("t4", "Done")
        for tid in ("t1", "t2", "t3", "t4"):
            ts.open_session(tid)
        self.assertEqual({n: t["for"] for n, t in ts.topics_kept()[0].items() if t["for"]}, {"fix-the-gate": "t1", "fix-the-gate-2": "t2", "task-t3": "t3", "task-t4": "t4"})

    def test_link_puts_this_session_on_it_and_one_with_a_topic_stays_there(self):
        self.record(A, {"project": "proj", "role": "hand", "from": "folder", "guard": True})
        self.be(A)
        ts.link("t1")
        self.assertEqual(ts.own_topic(), "fix-the-gate")
        self.begins(B, pid=2)
        self.task("t2", "Another")
        self.be(B)
        ts.link("t2")
        self.assertEqual((ts.own_topic(), ts.topics_kept()[0]["search"]["for"]), ("search", "t2"))
        self.assertNotIn("another", ts.topics_kept()[0])

    def test_a_session_that_cannot_be_put_on_a_topic_opens_all_the_same(self):
        real = ts.topics_work
        self.addCleanup(setattr, ts, "topics_work", real)
        ts.topics_work = lambda: 1 / 0
        ts.open_session("t1")
        self.assertEqual(len(self.tabs), 1)

    def test_a_second_task_is_refused_and_made_is_another_link(self):
        self.task("t2", "Try it")
        ts.topic_add("search", "t1")
        with self.assertRaisesRegex(ts.Stop, "for the task t1 already.*--made"):
            ts.topic_add("search", "t2")
        ts.topic_add("search", "t2", made=True)
        self.assertRaises(ts.Stop, ts.topic_add, "search", "t1", made=True)
        self.assertEqual((self.at()["for"], self.at()["made"]), ("t1", ["t2"]))

    def test_a_private_session_makes_a_private_topic_of_a_task(self):
        os.environ["GI_PRIVATE"] = "1"
        ts.open_session("t1")
        self.assertEqual(words_in(f"{ts.STATE}/gi/record.jsonl", "gate", "Fix the"), [])


class AtWork(Tasks):
    """Item 7: who is in progress, and that a session and `gi` never both have a task."""

    def board(self):
        return json.loads(ts.board({}))["columns"]

    def gi_runs(self, tid="t1"):
        """A worker of `gi`, on this task: its run in the record and its lock held."""
        record = ts.book().record
        with record.alone():
            record.add({"ev": "message", "id": "m1", "kind": "task", "task": "t1", "text": "x", "from": {"name": "Todoist", "kind": "job"},
                        "to": {"name": "worker", "kind": "job"}, "attrs": {"project": "proj", "ref": tid}},
                       {"ev": "started", "task": "t1", "run": "t1-1", "agent": "pretend", "folder": f"{ts.STATE}/run", "with": [],
                        **{k: "x" for k in ("branch", "base", "repo", "work", "gitdir")}})
        self.assertTrue(record.state().tasks["t1"]["running"])
        held = ts.lock(record.folder)
        self.addCleanup(held.close)
        return held

    def mark_of(self, tid="t1"):
        return [m for m in self.moves if m[1] == tid]

    def test_open_unattended_and_pause_leave_doing_as_it_was(self):
        """Criterion 25."""
        ts.open_session("t1")
        self.later(1)
        self.columns["todo"][0]["description"] = ""
        ts.unattended("t1")
        self.assertEqual(self.moves, [])
        self.columns["todo"][0]["topics"] = ["doing"]
        self.columns["todo"][0]["description"] = f"Continue: mac {self.sid()} /x"
        ts.pause("t1")
        self.assertEqual(self.moves, [])

    def test_it_is_in_progress_while_its_topic_is_worked_on_and_says_why(self):
        """Criterion 25."""
        self.assertEqual([t["id"] for t in self.board()["doing"]], [])
        ts.open_session("t1")
        cols = self.board()
        self.assertEqual([(t["id"], t["why"]) for t in cols["doing"]], [("t1", "the topic “Fix the: gate!”")])
        self.assertEqual(cols["todo"], [])
        card = next(i for i in ts.cards()["items"] if i["id"] == "t:t1")
        self.assertEqual((card["group"], "backlog" in card["actions"]), ("running", False))
        sid = self.sid()
        ts.put_session(sid, state="ended", status=None)
        self.assertEqual([t["id"] for t in self.board()["doing"]], [])
        self.columns["todo"][0]["topics"] = ["doing"]
        self.columns["doing"], self.columns["todo"] = self.columns["todo"], []
        self.assertEqual([t["why"] for t in self.board()["doing"]], ["you're on it"])

    def test_a_backlog_task_that_is_opened_leaves_the_backlog_and_not_now_refuses(self):
        """Criterion 26."""
        self.columns["todo"][0]["source"] = "backlog"
        ts.open_session("t1")
        self.assertEqual(self.moves, [("promote", "t1", "--via", "claude")])  # `move` would take off a mark set since the read
        with self.assertRaisesRegex(ts.Stop, "in progress"):
            ts.not_now("t1")
        self.assertEqual(len(self.moves), 1)

    def test_a_task_that_left_the_backlog_meanwhile_is_opened_all_the_same(self):
        self.columns["todo"][0]["source"] = "backlog"
        real = ts.hermes

        def gone(script, *args):
            if args[0] == "promote":
                raise ts.Stop("ValueError: t1: not a backlog task (no `backlog` label)")
            return real(script, *args)

        ts.hermes = gone
        ts.open_session("t1")
        ts.hermes = lambda script, *args: (_ for _ in ()).throw(ts.Stop("Hermes is down")) if args[0] == "promote" else real(script, *args)
        self.columns["todo"][0]["source"] = "backlog"
        self.assertRaisesRegex(ts.Stop, "Hermes is down", ts.out_of_backlog, self.columns["todo"][0])

    def test_no_session_takes_what_gi_is_on(self):
        self.gi_runs()
        self.assertEqual(ts.gi_has(), {"t1"})
        for press in (ts.open_session, ts.start, ts.unattended):
            with self.assertRaisesRegex(ts.Stop, "gi is working on that task"):
                press("t1")
        self.assertEqual((self.tabs, self.moves, ts.state()["in_main"]), ([], [], []))
        with self.assertRaisesRegex(ts.Stop, "in progress"):
            ts.not_now("t1")
        self.assertEqual([t["why"] for t in self.board()["doing"]], ["gi is on it"])

    def test_gi_beginning_between_the_two_looks_stops_the_session(self):
        real, seen = ts.on_its_topic, []
        self.addCleanup(setattr, ts, "on_its_topic", real)

        def then_gi(*a, **k):
            real(*a, **k)
            seen.append(self.gi_runs())
        ts.on_its_topic = then_gi
        with self.assertRaisesRegex(ts.Stop, "gi is working on that task"):
            ts.open_session("t1")
        self.assertEqual(self.tabs, [])
        self.assertEqual([e["state"] for e in ts.session_lines().values()], ["ended"])

    def test_a_run_whose_worker_and_agent_are_gone_holds_nothing(self):
        self.gi_runs().close()
        self.assertEqual(ts.gi_has(), set())
        os.makedirs(f"{ts.STATE}/run")
        with open(f"{ts.STATE}/run/pid", "w") as agent:  # the agent outlived its worker
            ts.fcntl.flock(agent, ts.fcntl.LOCK_EX)
            self.assertEqual(ts.gi_has(), {"t1"})

    def test_gi_is_told_even_when_the_session_cannot_be_put_on_a_topic(self):
        real = ts.topics_work
        self.addCleanup(setattr, ts, "topics_work", real)
        ts.topics_work = lambda: 1 / 0
        ts.open_session("t1")
        sid = ts.noted()["t1"][0]
        ts.write(f"{ts.app.SESSIONS}/7.json", json.dumps({"pid": os.getpid(), "sessionId": sid}))
        self.assertIn("t1", ts.sessions_have())
        self.assertEqual(self.gi_is_told(), ["t1"])

    def gi_is_told(self):
        return json.loads(ts.read(f"{ts.book().record.folder}/held.json"))

    def test_what_gi_is_told_is_written_with_the_record_locked(self):
        """`gi` looks and writes its line under that lock: a write here lands before its look or after its line."""
        ts.save({**ts.state(), "in_main": ["t1"]})
        path = f"{ts.book().record.folder}/held.json"
        with open(f"{ts.book().record.folder}/record.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            telling = threading.Thread(target=ts.tell_gi)
            telling.start()
            telling.join(0.3)
            self.assertEqual((telling.is_alive(), os.path.exists(path)), (True, False))
        telling.join(10)
        self.assertEqual(self.gi_is_told(), ["t1"])

    def test_a_session_file_caught_half_written_drops_no_task(self):
        self.columns["todo"][0]["description"] = f"Continue: mac {C} /x"  # its own session, on no topic
        ts.save_cache({**ts.load_cache(), "tasks": {"at": "2026-01-01T00:00", "columns": self.columns}})
        ts.write(f"{ts.app.SESSIONS}/7.json", json.dumps({"pid": os.getpid(), "sessionId": C}))
        ts.tell_gi()
        ts.write(f"{ts.app.SESSIONS}/7.json", '{"pid": 1')
        ts.tell_gi()
        self.assertEqual(self.gi_is_told(), ["t1"])
        old = os.path.getmtime(f"{ts.app.SESSIONS}/7.json") - 600
        os.utime(f"{ts.app.SESSIONS}/7.json", (old, old))  # it stays like that: not one that is being written
        ts.tell_gi()
        self.assertEqual(self.gi_is_told(), [])

    def test_gi_is_told_what_sessions_have_and_when_they_let_go(self):
        self.task("t2", "For the front desk")
        ts.start("t2")
        self.assertEqual(self.gi_is_told(), ["t2"])
        ts.forget("t2")
        ts.tell_gi()
        self.assertEqual(self.gi_is_told(), [])
        self.columns["todo"][0]["description"] = f"Continue: mac {C} /x"  # its own session, from before topics: on none
        ts.save_cache({**ts.load_cache(), "tasks": {"at": "2026-01-01T00:00", "columns": self.columns}})
        ts.write(f"{ts.app.SESSIONS}/7.json", json.dumps({"pid": os.getpid(), "sessionId": C}))
        ts.tell_gi()
        self.assertEqual(self.gi_is_told(), ["t1"])
        os.remove(f"{ts.app.SESSIONS}/7.json")
        ts.tell_gi()
        self.assertEqual(self.gi_is_told(), [])

    def test_done_is_offered_when_every_topic_of_the_task_is_done(self):
        """Criterion 27."""
        for name in ("gate-a", "gate-b"):
            self.later(1)
            ts.topic_join(name, "x", "proj")
            ts.topic_add(name, "t1")
        ts.topic_done("gate-a")
        card = lambda: next(i for i in ts.cards()["items"] if i["id"] == "t:t1")
        topic = lambda: next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == "gate-a")
        needs = ts.cards()["front_desk"]["needs"]
        self.assertEqual((card()["text"], "close" in topic()), (None, False))
        ts.topic_done("gate-b")
        self.assertEqual(card()["text"], ts.cmd_projects.ALL_DONE)
        self.assertIn("done", card()["actions"])
        self.assertEqual(topic()["close"], {"words": "Its task is still open: Fix the: gate!", "button": "Done", "args": ["done", "t1"]})
        self.assertEqual(ts.cards()["front_desk"]["needs"], needs)

    def test_done_is_not_offered_for_a_task_that_recurs(self):
        """A press leaves it open, for its next date: a second one would close that too."""
        self.later(1)
        ts.topic_join("gate-a", "x", "proj")
        ts.topic_add("gate-a", "t1")
        ts.topic_done("gate-a")
        self.columns["todo"][0]["recurring"] = True
        ts.save_cache({**ts.load_cache(), "tasks": {"at": "2026-01-01T00:00", "columns": self.columns}})
        card = next(i for i in ts.cards()["items"] if i["id"] == "t:t1")
        topic = next(t for p in ts.overview()["projects"] for t in p["topics"] if t["name"] == "gate-a")
        self.assertEqual((card["text"], "close" in topic), (None, False))

    def test_a_task_with_no_project_note_stands_under_no_project_once(self):
        """Criterion 28."""
        self.task("t9", "Mend the chair")
        self.columns["todo"][-1]["description"] = f"Continue: mac {C} /x"
        data = ts.overview()
        self.assertEqual([p["project"] for p in data["projects"]].count(None), 1)
        none = data["projects"][-1]
        self.assertEqual(([x["title"] for x in none["loners"]], none["topics"]), (["Mend the chair"], []))
        self.assertNotIn("Mend the chair", [r["name"] for r in ts.cmd_projects.project_list()["rows"]])
        ts.write(f"{ts.app.SESSIONS}/8.json", json.dumps({"pid": os.getpid(), "sessionId": C, "cwd": "/x"}))
        self.record(C, {"project": None, "role": "task", "from": "launch"})
        ts.look()
        none = ts.overview()["projects"][-1]
        self.assertEqual(([x["title"] for x in none["loners"]], [e["id"] for e in none["sessions"]]), (["Mend the chair"], []))
        ts.topic_join("chair", "x", "none")
        ts.topic_add("chair", "t9")
        data = ts.overview()
        none = data["projects"][-1]
        self.assertEqual((none["project"], none.get("loners", []), [t["name"] for t in none["topics"]]), (None, [], ["chair"]))


class Going(Base):
    """`topic join` from inside a session."""

    def join(self, sid, *args):
        self.be(sid)
        try:
            return ts.main(["topic", "join", *args])
        finally:
            os.environ.pop("CLAUDE_CODE_SESSION_ID")

    def test_a_hand_session_claims_a_step_and_what_it_said_before_stays_where_it_was(self):
        self.planned()
        ts.topic_join("errand", "x", "proj")
        self.record(A, {"project": "proj", "role": "hand", "from": "folder", "guard": True})
        ts.write(f"{ts.app.SESSIONS}/1.json", json.dumps({"pid": 1, "sessionId": A}))
        self.status[1] = "working"
        self.assertEqual(self.join(A, "errand"), 0)
        self.says(A, "Errand done", left="nothing")
        self.later(1)
        self.assertEqual(self.join(A, "search", "--step", "1"), 0)
        ts.HIDE = False
        self.assertEqual((self.stands("errand"), self.stands(), self.ticks()), (("done", "Errand done"), ("works", "The box"), "x..."))
        self.closed()
        self.assertEqual((self.stands()[0], self.ticks()), ("stopped", "x..."))  # its report was on the errand

    def test_joining_says_who_is_there_and_a_wrong_step_changes_nothing(self):
        self.planned()
        self.begins(A)
        self.record(B, {"project": "proj", "role": "impl", "from": "launch", "guard": True})
        self.be(B)
        self.assertIn("Another session is on it", ts.topic_enter("search", step="1"))
        self.assertRaisesRegex(ts.Stop, "it has: plan, 1, 2, release", ts.topic_enter, "search", step="5")
        self.assertEqual(ts.topic_enter("search").split("\n")[0], "on search, Step 1: The box")  # it is there already
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertRaises(ts.Stop, ts.topic_enter, "search", step="1")
        self.assertEqual(ts.topic_enter("search"), "search")

    def test_launch_asks_for_the_step_and_for_nobody_that_runs_it(self):
        self.planned()
        steps = {s["name"]: s["id"] for s in self.at()["steps"]}
        self.be(A)  # the front desk
        for kind, step, name in (("impl", None, "The box"), ("impl", "2", "The list"), ("deploy", None, None), ("deploy", "release", "Release"), ("plan", None, "Plan"), ("review", None, None), ("docs", None, None)):
            self.assertEqual(ts.topic_enter("search", step=step, starting=kind), " ".join(["search", *([steps[name]] if name else [])]), kind)
        self.assertNotIn(A, ts.session_lines())
        for n in ("1", "2"):
            self.later(1)
            ts.topic_step("search", n, "done")
        self.assertEqual(ts.topic_enter("search", starting="impl"), "search")  # Release is never taken by a build
        self.assertEqual(ts.topic_enter("search", starting="deploy"), f"search {steps['Release']}")
        for argv in (["impl", "--dispatched", "go"], ["impl", "--step", "2", "go"]):
            with self.assertRaisesRegex(SystemExit, "--topic"):
                self.launch.main(argv)


class Started(test_topics.Home):
    def test_a_step_goes_from_launch_through_the_hook_into_the_record(self):
        run = lambda *args, **env: subprocess.run([f"{self.home}/.local/bin/task-session", *args], env={**self.env, **env}, capture_output=True, text=True, timeout=30)
        ts.write(f"{self.home}/Documents/mynotes/areas/x/70-search.md", PLAN)
        self.assertEqual(run("topic", "new", "Search: Find a recipe", "--project", "proj").returncode, 0)
        self.assertEqual(run("topic", "steps", "search", "70-search").stdout, "search: 3 steps found: 1, 2, release\n")
        self.assertIn("no step '7' there", self.launched("search", "--step", "7", wait=True).stderr)
        self.assertRegex(self.launched("search", wait=True).stderr, "launch: .*say which step it does.*1 The box · 2 The list · release")
        index = f"{self.home}/Documents/mynotes/areas/x/proj/stories/README.md"
        os.makedirs(os.path.dirname(index))
        ts.write(index, "## Lanes in flight\n\n## Stories\n\n| # | Story | Status |\n|---|---|---|\n| 1 | [[01-a]] | `planned` |\n")
        route = lambda: subprocess.run([sys.executable, f"{ROOT}/skills/project/bin/route", "proj"], env=self.env, capture_output=True, text=True, timeout=60).stdout
        self.assertRegex(route(), r"(?s)## Topics.*project's index.*## Lanes in flight\nnone.*\[\[01-a\]\]")
        self.assertEqual(run("topic", "queue", "proj").returncode, 0)
        shown = route()
        self.assertIn("## Topics", shown)
        self.assertNotIn("## Lanes in flight", shown)
        self.launched("search", "--step", "2")
        shown = self.until(lambda: run("projects-at-a-glance", "proj").stdout, lambda out: "on step 2" in out)
        self.assertRegex(shown, r"WORKING NOW\n  - Search +0 of 4 steps\n     Step 2: The list\n")
        r = run("report", "Half of it", "--unfinished", CLAUDE_CODE_SESSION_ID=A)
        self.assertIn("Step 2 stays open", r.stdout, r.stderr)
        self.assertTrue(self.until(lambda: os.path.exists(f"{self.home}/argv"), bool))  # written once the hook is through
        with open(f"{self.home}/argv") as f:
            self.assertEqual([a for a in json.load(f) if "step" in a], [])


class Glance(Base):
    def test_a_project_and_all_of_them_as_text(self):
        """Criterion 17's half for the Mac's command, too."""
        self.planned()
        ts.topic_join("roof", "Fix it", "shed")
        self.begins(A)
        text = ts.glance_text("proj")
        self.assertRegex(text, r"(?s)^proj: 0 of 1 done\n[^\n]*project's index[^\n]*\nWORKING NOW\n  - Search +1 of 4 steps\n     Step 1: The box\n     .* works, on step 1 \(impl\)$")
        ts.ask("proj", "Red or blue?")
        self.assertRegex(ts.glance_text("proj"), r"NEEDS YOU\n  Red or blue\?  \(on no topic: ")
        self.assertRegex(ts.glance_text(), r"^proj +0 of 1 done\n  Needs you: Red or blue\?\nshed +0 of 1 done\n  Planned: Roof$")  # the lists' word, also with no plan yet
        self.assertRegex(ts.glance_text("shed"), r"PLANNED\n  - Roof\n     No plan yet$")
        self.assertRaises(ts.Stop, ts.glance_text, "nowhere")
        self.assertRegex(ts.topic_text("search"), r"(?s)WHERE IT STANDS\n  Working now · Step 1: The box  \(since \w{3} \d+, \d+:\d\d\)\n\nSTEPS\n  ✓ Plan\n  ○ Step 1: The box")

    def test_a_project_is_found_by_its_label_note_or_folder_also_with_two_notes_in_the_folder(self):
        self.planned()
        os.makedirs(f"{ts.VAULT}/areas/y/finder")
        for note, label in (("Another note", ""), ("Search things", "proj")):
            ts.write(f"{ts.VAULT}/areas/y/finder/{note}.md", f"---\ntype: project\nstatus: active\ntodoist-label: {label}\n---\n")
        for name in ("proj", "Search things", "finder"):
            self.assertRegex(ts.glance_text(name), "^proj: ", name)
        self.assertRaises(ts.Stop, ts.glance_text, "Another note")

    def test_it_needs_no_todoist_and_no_herdr(self):
        self.planned()
        self.away = True
        ts.app.terminals = lambda wait=None: 1 / 0
        self.assertEqual(ts.glance()["projects"][0]["state"], "planned")

    def test_an_answer_nobody_took_and_a_long_silence_are_stopped_and_a_card_put_off_is_not(self):
        self.begins(A)
        self.status[1] = "done"
        self.later(29 * MIN)
        self.assertEqual(self.stands(), ("works", "Its session is idle"))
        self.assertTrue(ts.glance()["projects"][0]["topics"][0]["quiet"])
        self.later(3 * MIN)
        self.assertEqual(self.stands()[0], "stopped")
        self.assertNotIn("quiet", ts.glance()["projects"][0]["topics"][0])
        self.status[1] = "blocked"
        self.assertEqual(self.stands()[0], "needs")
        self.says(A, left="A colour")
        self.closed()
        self.be(A)
        ts.ask("proj", "Red?", slug="red")
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertEqual(self.stands(), ("needs", "Red?"))
        ts.later("proj:red", "week")
        self.assertEqual(self.stands(), ("planned", "A colour"))
        ts.answer("proj:red", "yes")
        self.assertEqual(self.stands()[0], "stopped")

    def test_a_done_topic_with_a_card_is_not_done(self):
        self.begins(A)
        self.says(A, left="nothing")
        self.closed()
        self.assertEqual(self.stands()[0], "done")
        ts.ask("proj", "Really?", topic="search")
        self.assertEqual(self.stands()[0], "needs")


class Private(Base):
    def test_a_private_plans_steps_and_reasons_leave_no_word_and_show_none(self):
        self.note_says("## Chunk 1: Zanzibar\n\n## Chunk 2: The list\n")
        self.begins(A, "plan", guard=False)
        os.environ["GI_PRIVATE"] = "1"
        self.files(A)
        ts.topic_blocked("search", "Quokka first")
        ts.topic_join("kakapo", "Wombat", "proj")
        ts.topic_steps("kakapo", "70-search")
        os.environ.pop("GI_PRIVATE")
        ts.topic_steps("kakapo", "70-search")  # by an ordinary one: the topic is private all the same
        ts.topic_blocked("kakapo", "Dingo", on="search")
        self.assertEqual(words_in(f"{ts.STATE}/gi/record.jsonl", "Zanzibar", "Quokka", "akapo", "Wombat", "Dingo"), [])
        shown = ts.glance_text("proj") + ts.topic_text("search")
        self.assertIn("Zanzibar", shown)
        self.assertIn("Kakapo", shown)
        self.assertNotRegex(ts.topic_text("kakapo"), r"\w{3} \d+, \d+:\d\d")  # a private topic has no date, for nobody
        ts.HIDE = True
        self.addCleanup(setattr, ts, "HIDE", False)
        shown = ts.glance_text() + ts.glance_text("proj") + ts.topic_text("search") + json.dumps(ts.glance())
        self.assertEqual([w for w in ("Zanzibar", "Quokka", "akapo", "Wombat", "Dingo") if w in shown], [])
        states = [t["state"] for t in ts.glance()["projects"][0]["topics"]]
        ts.HIDE = False
        self.assertEqual([t["state"] for t in ts.glance()["projects"][0]["topics"]], states)  # who reads it changes no state

    def test_a_private_reports_left_counts_for_a_session_that_may_not_read_it(self):
        self.begins(A, guard=False)
        self.says(A, "Zanzibar", left="nothing")
        self.closed()
        ts.HIDE = True
        self.addCleanup(setattr, ts, "HIDE", False)
        self.assertEqual(self.stands(), ("done", ts.HIDDEN))


class Reviewed(Base):
    """The faults the review found, by their numbers there."""

    def topic(self, name="errand"):
        ts.topic_join(name, "x", "proj")
        return name

    def run_text(self, text, **words):
        """The `task-session topic` commands a skill's text gives, in order, as a session types them."""
        out = []
        for command in re.findall(r"`task-session (topic [^`]+)`", text):
            for old, new in words.items():
                command = command.replace(old, new)
            out.append(ts.main(shlex.split(command)))
        return out

    def test_1_a_session_claims_a_story_with_no_topic_by_the_skills_own_commands(self):
        with open(f"{ROOT}/skills/project/SKILL.md") as f:
            text = f.read().partition("A story with no topic yet")[2].partition("**Shared vault files")[0]
        self.record(A, {"project": "none", "role": "impl", "from": "launch", "guard": True})
        ts.write(f"{ts.app.SESSIONS}/1.json", json.dumps({"pid": 1, "sessionId": A}))
        self.status[1] = "working"
        self.be(A)
        self.assertEqual(set(self.run_text(text, NAME="Pantry", NOTE="70-search", LABEL="proj", **{"--step N": "--step 1"})), {0})
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        self.assertEqual((self.stands("pantry"), self.ticks("pantry")), (("works", "The box"), "x..."))
        self.says(A)
        self.closed()
        self.assertEqual(self.ticks("pantry"), "xx..")
        self.assertIn("Pantry", ts.glance_text("proj"))

    def test_1_a_step_of_a_new_topic_is_refused_before_anything_is_made(self):
        for how in ({}, {"starting": "impl"}):
            with self.assertRaisesRegex(ts.Stop, "topic steps"):
                ts.topic_enter("pantry", "x", "proj", "1", **how)
        self.assertNotIn("pantry", ts.topics_kept()[0])
        self.assertRegex(ts.topic_enter("pantry", "x", "proj", "plan", starting="plan"), "^pantry .")

    def test_2_only_the_mark_takes_the_queue_from_the_index(self):
        self.topic()
        self.begins(A, "impl", "errand")
        self.says(A, left="nothing")
        self.closed()
        self.planned()
        text = ts.glance_text("proj")
        self.assertIn("project's index", text)
        self.assertNotIn("IN THIS ORDER", text)
        self.assertFalse(ts.glance()["projects"][0]["queue"])
        self.assertRaises(ts.Stop, ts.topic_queue, "no-such")
        ts.topic_queue("proj")
        text = ts.glance_text("proj")
        self.assertNotIn("project's index", text)
        self.assertIn("PLANNED, IN THIS ORDER\n  1. Search", text)

    def test_3_a_private_sessions_name_is_shown_to_no_other_session(self):
        self.planned()
        with open(f"{ts.app.PROJECTS}/p/{A}.jsonl", "w") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": "Zanzibar letter", "sessionId": A}) + "\n")
        self.begins(A, step="1", guard=False)
        with open(f"{ts.app.PROJECTS}/p/{B}.jsonl", "w") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": "Zanzibar stamp", "sessionId": B}) + "\n")
        self.record(B, {"project": "proj", "role": "hand", "from": "folder"})
        ts.write(f"{ts.app.SESSIONS}/2.json", json.dumps({"pid": 2, "sessionId": B}))
        self.status[2] = "working"
        self.speaks(B, "user", "go")
        ts.look()
        self.assertEqual(ts.glance_text("proj").count("Zanzibar"), 2)  # Jordy sees both
        ts.HIDE = True
        self.record(C, {"project": "proj", "role": "impl", "from": "launch", "guard": True})
        self.be(C)
        self.says(A, "Written", left="Post it")
        self.be(C)
        shown = ts.glance_text("proj") + json.dumps(ts.glance()) + ts.topic_text("search") + ts.topic_text("search", True) + ts.topic_enter("search", step="1")
        self.assertNotIn("Zanzibar", shown)
        self.assertIn("a private session", shown)

    def test_4_only_a_building_session_finishes_a_topic_without_steps_and_no_left_is_not_nothing(self):
        for n, (kind, left, state) in enumerate((("impl", None, "planned"), ("review", "nothing", "planned"), ("docs", "nothing", "planned"), ("hand", "nothing", "done"), ("publish", "nothing", "done"))):
            name, sid = self.topic(f"errand-{n}"), f"{n}9{A[2:]}"
            self.begins(sid, kind, name)
            self.says(sid, left=left)
            self.closed()
            self.assertEqual(self.stands(name)[0], state, (kind, left))
        self.topic()
        self.begins(A, "impl", "errand")
        self.says(A, left="chunk 2")
        self.closed()
        self.begins(B, "review", "errand", pid=2)
        self.says(B, left="nothing")
        self.closed(2)
        self.assertEqual(self.stands("errand"), ("planned", "chunk 2"))
        self.begins(C, "impl", "errand", pid=3)
        self.says(C, left="nothing")
        self.closed(3)
        self.begins(B, "review", "errand", pid=2)
        self.says(B)
        self.closed(2)
        self.assertEqual(self.stands("errand")[0], "done")  # A review with nothing to say leaves it finished
        self.begins(B, "review", "errand", pid=2)
        self.says(B, left="Two faults")
        self.closed(2)
        self.assertEqual(self.stands("errand"), ("planned", "Two faults"))

    def test_5_a_dispatched_build_must_say_its_step(self):
        self.planned()
        self.later(1)
        ts.topic_step("search", "1", "done")
        with self.assertRaisesRegex(ts.Stop, r"--step N.*1 The box \(done\) · 2 The list · release$"):
            ts.topic_enter("search", starting="impl", dispatched=True)
        self.assertRegex(ts.topic_enter("search", step="1", starting="impl", dispatched=True), "^search .")
        for kind, name in (("review", "search"), ("impl", self.topic())):
            self.assertEqual(ts.topic_enter(name, starting=kind, dispatched=True), name)

    def test_6_a_deploy_takes_release_by_itself_only_with_every_chunk_done(self):
        self.planned()
        for n in (1, 2):
            self.later(1)
            ts.topic_step("search", str(n), "done")
            self.begins(f"{n}{A[1:]}", "deploy", pid=n)
            self.says(f"{n}{A[1:]}")
            self.closed(n)
            self.assertEqual(self.ticks(), ("xx..", "xxxx")[n - 1])

    def test_7_a_topic_put_in_the_order_keeps_its_place_without_a_plan(self):
        self.planned()
        self.topic()
        self.assertEqual(self.stands("errand")[0], "idea")
        ts.topic_order(["errand", "search"])
        ts.topic_queue("proj")
        self.assertEqual(self.stands("errand"), ("planned", "No plan yet"))
        self.assertRegex(ts.glance_text("proj"), r"(?s)IN THIS ORDER\n  1\. Errand\n     No plan yet\n  2\. Search")

    def test_8_a_fix_that_moves_on_without_a_report_leaves_the_step_open(self):
        self.planned()
        self.begins(A)
        self.says(A)
        self.closed()
        self.begins(B, step="1", pid=2)
        self.be(B)
        self.later(1)
        ts.topic_enter("search", step="2")
        self.assertEqual(self.ticks(), "x...")
        self.says(B)
        self.closed(2)
        self.assertEqual(self.ticks(), "x.x.")

    def test_9_a_step_is_not_done_while_another_session_is_on_it(self):
        self.planned()
        self.begins(A, step="1")
        self.begins(B, step="1", pid=2)
        self.says(A)
        self.closed()
        self.assertEqual((self.ticks(), self.stands()[0]), ("x...", "works"))
        self.says(B)
        self.closed(2)
        self.assertEqual(self.ticks(), "xx..")
        ts.write(f"{ts.app.SESSIONS}/7.json", json.dumps({"pid": 7, "sessionId": A}))  # only reopened to look: it holds nothing up
        self.status[7] = "done"
        self.assertEqual(self.ticks(), "xx..")

    def test_9_nor_a_topic_without_steps(self):
        self.topic()
        self.begins(A, "impl", "errand")
        self.begins(B, "impl", "errand", pid=2)
        self.says(B, left="nothing")
        self.closed(2)
        self.status[1] = "done"
        self.assertEqual(self.stands("errand"), ("works", "Its session is idle"))
        self.later(40 * MIN)
        self.assertEqual(self.stands("errand")[0], "stopped")
        self.closed()
        self.assertEqual(self.stands("errand"), ("stopped", "Its session ended without a report"))
        self.begins(C, "impl", "errand", pid=3)
        self.says(C, left="nothing")
        self.closed(3)
        self.assertEqual(self.stands("errand")[0], "done")

    def oven(self):
        """A second topic with two steps, and `search` waiting for its first."""
        self.planned()
        self.topic("oven")
        ts.topic_join("oven", "x", "proj")
        self.note_says("## Chunk 1: Wire it\n\n## Chunk 2: Heat it\n", "72-oven")
        ts.topic_steps("oven", "72-oven")
        self.later(1)
        ts.topic_blocked("search", "", on="oven", step="1")

    def test_a_wait_for_one_step_ends_when_that_step_is_ticked_and_stays_ended(self):
        self.oven()
        self.assertEqual(self.stands(), ("blocked", "waits for Oven, step 1"))
        self.assertEqual(self.at()["waiting"]["on"], "Oven, step 1")
        self.later(1)
        ts.topic_step("oven", "2", "done")  # another step ends nothing
        self.assertEqual(self.stands()[0], "blocked")
        self.later(1)
        ts.topic_step("oven", "2", "open")
        self.begins(A, topic="oven", step="1")
        self.says(A)
        self.closed()
        self.assertEqual((self.ticks("oven")[1], self.stands()[0]), ("x", "planned"))
        self.later(1)
        ts.topic_step("oven", "1", "open")
        self.assertEqual(self.stands()[0], "planned")

    def test_a_wait_for_one_step_ends_when_the_topic_is_done(self):
        self.oven()
        self.later(1)
        ts.topic_done("oven")
        self.assertEqual(self.stands()[0], "planned")

    def test_a_step_a_new_plan_dropped_leaves_the_wait_for_the_whole_topic(self):
        self.oven()
        self.note_says("## Chunk 1: Plumb it\n\n## Chunk 2: Heat it\n", "72-oven")
        self.later(1)
        ts.topic_steps("oven", "72-oven")
        self.assertEqual(self.stands(), ("blocked", "waits for Oven"))
        self.later(1)
        ts.topic_step("oven", "1", "done")
        self.assertEqual(self.stands()[0], "blocked")
        self.later(1)
        ts.topic_done("oven")
        self.assertEqual(self.stands()[0], "planned")

    def test_a_step_that_is_done_or_not_there_is_not_waited_for(self):
        self.oven()
        ts.topic_step("oven", "2", "done")
        for step, on, words in (("2", "oven", "is done"), ("9", "oven", "no step '9'"), ("1", None, "--on")):
            with self.assertRaisesRegex(ts.Stop, words):
                ts.topic_blocked("search", "x", on=on, step=step)

    def test_the_command_takes_the_step_of_a_wait(self):
        self.oven()
        ts.topic_unblock("search")
        self.later(1)
        ts.main(["topic", "blocked", "search", "--on", "oven", "--step", "2"])
        self.assertEqual(self.stands(), ("blocked", "waits for Oven, step 2"))

    def test_10_an_end_of_blocked_holds(self):
        self.planned()
        self.topic("oven")
        self.later(1)
        ts.topic_blocked("search", "", on="oven")
        for bad in (("oven", "", "search"),):
            self.assertRaises(ts.Stop, ts.topic_blocked, *bad)  # neither would ever start
        self.later(1)
        ts.topic_done("oven")
        self.assertEqual(self.stands()[0], "planned")
        self.later(1)
        ts.topic_reopen("oven")
        self.assertEqual((self.stands("oven")[0], self.stands()[0]), ("idea", "planned"))
        ts.topic_done("oven")
        with self.assertRaisesRegex(ts.Stop, "is done"):
            ts.topic_blocked("search", "", on="oven")
        ts.topic_blocked("search", "no paint")  # said again it counts again
        self.assertEqual(self.stands()[0], "blocked")
        self.begins(A, step="1")
        self.be(A)
        self.later(1)
        ts.topic_enter("oven")  # and one that a session ended holds when that session goes elsewhere
        self.assertNotEqual(self.stands()[0], "blocked")

    def test_10_an_ended_block_leaves_a_closed_topic_open(self):
        self.planned()
        self.topic("oven")
        self.later(1)
        ts.topic_done("search")
        self.later(1)
        ts.topic_blocked("search", "", on="oven")
        self.later(1)
        ts.topic_done("oven")
        self.assertEqual(self.stands()[0], "planned")

    def test_11_a_second_plan_says_its_numbers_on_the_topic(self):
        self.planned()
        self.note_says("## Chunk 1: The shelf\n\n## Release\n", "71-more")
        self.assertIn("2 steps found: 4, release", self.files(name="71-more"))

    def test_12_a_plan_that_came_to_nothing_leaves_plan_as_it_was(self):
        self.planned()
        self.files()
        self.assertEqual(self.ticks(), "....")
        self.later(1)
        ts.settle(next(q["key"] for q in ts.open_questions() if q["kind"] == "plan"), "not needed")
        self.assertEqual(self.ticks(), "x...")
        self.begins(A, "plan")
        self.assertEqual((self.stands(), self.ticks()), (("works", "Plan"), "...."))
        self.says(A, left="nothing")
        self.closed()
        self.assertEqual((self.stands(), self.ticks()), (("planned", "The box"), "x..."))
        self.begins(B, "plan", pid=2)
        self.closed(2)
        self.assertEqual((self.stands()[0], self.ticks()), ("stopped", "...."))  # killed: nobody knows what came of it

    def test_13_a_finished_topic_opened_again_finishes_by_a_report(self):
        self.planned()
        for n in ("1", "2", "release"):
            self.later(1)
            ts.topic_step("search", n, "done")
        self.assertEqual(self.stands()[0], "done")
        self.later(1)
        ts.topic_reopen("search")
        self.begins(A)
        self.says(A, left="One more thing")
        self.closed()
        self.assertEqual(self.stands(), ("planned", "One more thing"))
        self.begins(B, pid=2)
        self.says(B, left="nothing")
        self.closed(2)
        self.assertEqual(self.stands()[0], "done")

    def test_14_stuck_or_something_missing_is_not_done(self):
        self.planned()
        for n, (text, more) in enumerate((("Stuck: I need the key", {}), ("Half", {"left": "Waiting for the key"}), ("Half", {"result": "Stuck on the key"}), ("Half", {"left": "missing: the key"}))):
            sid = f"{n}{A[1:]}"
            self.begins(sid, step="1", pid=n + 1)
            self.assertIn("stays open", self.says(sid, text, **more))
            self.closed(n + 1)
            self.assertEqual(self.ticks(), "x...", text)
        self.begins(B, step="1", pid=9)
        self.assertIn("is ticked once", self.says(B, "Unstuck", left="Chunk 2, which needs the key"))
        self.closed(9)
        self.assertEqual(self.ticks(), "xx..")

    def test_14_blocked_on_something_is_not_done(self):
        """The fixes' review, 5."""
        self.planned()
        self.begins(A, step="1")
        self.assertIn("stays open", self.says(A, "Blocked on 59"))
        self.closed()
        self.assertEqual(self.ticks(), "x...")
        self.begins(B, step="1", pid=2)
        self.assertIn("is ticked once", self.says(B, "Blocked topics now say what they wait for", left="nothing"))

    def test_14_both_skills_say_it_in_the_same_words(self):
        said = []
        for path in ("orchestrator/SKILL.md", "project/references/finishing.md"):
            with open(f"{ROOT}/skills/{path}") as f:
                said += re.findall(r"A step isn't done if.*?\.", " ".join(f.read().split()))
        self.assertEqual((len(said), len(set(said))), (2, 1))
        self.assertIn("--unfinished", said[0])

    def test_15_what_a_review_leaves_opens_a_topic_with_every_step_done(self):
        self.planned()
        for n in ("1", "2", "release"):
            self.later(1)
            ts.topic_step("search", n, "done")
        self.begins(A, "review")
        self.says(A, left="Fix two faults that lose data")
        self.closed()
        self.assertEqual(self.stands(), ("planned", "Fix two faults that lose data"))
        self.begins(B, step="2", pid=2)
        self.says(B, left="nothing")
        self.closed(2)
        self.assertEqual(self.stands()[0], "done")

    def test_a_session_live_across_both_installs_still_counts_as_working(self):
        """The fixes' review, 1: the move writes every session as ended, and the look right after it says it works."""
        ts.write(f"{ts.STATE}/topics.jsonl", json.dumps({"ev": "new", "at": 1, "name": "errand", "title": "Errand", "about": "x", "project": "proj"}) + "\n")
        ts.write(f"{ts.STATE}/sessions.json", json.dumps({A: {"project": "proj", "role": "impl", "from": "launch", "guard": True, "topic": "errand"}}))
        ts.write(f"{ts.app.SESSIONS}/1.json", json.dumps({"pid": 1, "sessionId": A}))
        self.status[1] = "working"
        self.speaks(A, "user", "go")
        ts.take_topics()
        self.later(1)
        ts.look()
        self.assertEqual(self.stands("errand")[0], "works")

    def test_a_private_sessions_name_stays_out_when_it_leaves_its_private_topic(self):
        """The fixes' review, 2."""
        os.environ["GI_PRIVATE"] = "1"
        ts.topic_join("zanzibar-plan", "x", "proj")
        os.environ.pop("GI_PRIVATE")
        self.topic()
        with open(f"{ts.app.PROJECTS}/p/{A}.jsonl", "w") as f:
            f.write(json.dumps({"type": "custom-title", "customTitle": "Kakapo talk", "sessionId": A}) + "\n")
        self.begins(A, topic="zanzibar-plan")
        self.be(A)
        ts.main(["topic", "join", "errand"])
        ts.HIDE = False  # `main` set it: back to what Jordy sees
        os.environ.pop("CLAUDE_CODE_SESSION_ID")
        ts.look()
        self.assertEqual([e["name"] for e in self.at("errand")["sessions"]], ["Kakapo talk"])  # Jordy sees it
        self.assertEqual(words_in(f"{ts.STATE}/gi/record.jsonl", "Kakapo"), [])

    def test_16_the_approve_buttons_choices_tick_plan(self):
        self.note_says(PLAN.replace("## Release", "## Choices\n\n### Which?\n\n- Red (recommended)\n- Blue\n\n## Release"))
        self.files()
        self.answers("Approved. Which? Blue")
        self.assertEqual(self.ticks(), "x...")

    def test_16_only_a_clear_yes_is_one(self):
        plan = "## Choices\n\n### Which?\n\n- Red (recommended)\n- Blue\n\n### How many?\n\n- One\n- Two\n"
        for text in ("Approved", "yes", "OK.", "Yes, go ahead", "ok, thanks!", "Approved. Which? Red. How many? Two", "Approved. Which? Blue. How many? One"):
            self.assertTrue(ts.record_topics.is_yes(text, plan), text)
        for text in ("", "OK, what does chunk 2 cost?", "Yes, but drop chunk 2 and show me again", "Approved, except chunk 2", "Approved. What does it cost?",
                     "Approved. But drop chunk 2", "Change: x", "Okay-ish", "Approved. But why chunk 2? Drop it", "Approved. Which? Red. How many? Two. Drop chunk 2"):
            self.assertFalse(ts.record_topics.is_yes(text, plan), text)
        for no_choices in (None, PLAN):
            self.assertFalse(ts.record_topics.is_yes("Approved. Which? Red. How many? Two", no_choices))
        self.files()
        self.answers("Yes, but drop chunk 2")
        self.assertEqual((self.stands()[0], self.ticks()), ("needs", "...."))  # A private card: nobody has read the words

    def test_approve_with_questions_on_it_is_still_a_yes(self):
        choices = "## Choices\n\n### Which?\n\n- Red (recommended)\n- Blue\n"
        self.assertTrue(ts.record_topics.is_yes("Approved. Questions: part 2, ask: why tiles?"))
        self.assertTrue(ts.record_topics.is_yes("Approved. Which? Blue. Questions: part 1, ask: how long?; part 2, ask: why?", choices))
        for text in ("Approved. Questions?", "Approved. Drop part 2. Questions: part 1, ask: why?", "Change: part 1, ask: why?"):
            self.assertFalse(ts.record_topics.is_yes(text), text)
        self.note_says(PLAN)
        self.files()
        self.answers("Approved. Questions: part 2, ask: why tiles?")
        self.assertEqual(self.ticks(), "x...")

    def test_approve_with_my_changes_is_a_yes_that_still_reaches_the_front_desk(self):
        choices = "## Choices\n\n### Which?\n\n- Red (recommended)\n- Blue\n"
        self.assertTrue(ts.record_topics.is_yes("Approved. Changes: part 3, change: smaller. And blue."))
        self.assertTrue(ts.record_topics.is_yes("Approved. Which? Blue. Changes: part 1, change: two days. Questions: part 2, ask: why?", choices))
        for text in ("Approved. Changes?", "Approved. Drop part 2. Changes: part 1, change: x", "Change: part 1, change: x"):
            self.assertFalse(ts.record_topics.is_yes(text), text)
        self.note_says(PLAN)
        self.files()
        self.answers("Approved. Changes: part 2, change: smaller")
        self.assertEqual(self.ticks(), "x...")
        self.assertEqual(self.stands(), ("stopped", "You answered, and no session has taken it"))  # the changes are still somebody's to take

    def test_18_link_from_a_topic_with_steps_does_not_make_it_the_tasks(self):
        self.planned()
        self.task("t2", "An errand")
        real = ts.task
        self.addCleanup(setattr, ts, "task", real)
        ts.task = lambda tid: self.columns["todo"][0]
        self.begins(A)
        self.be(A)
        ts.link("t2")
        self.assertEqual((ts.own_topic(), self.at()["for"]), ("search", None))

    def test_19_the_work_grows_with_the_messages_and_not_with_their_square(self):
        reads = []

        class Counted(dict):
            def get(self, *a):
                reads.append(1)
                return dict.get(self, *a)

            def __getitem__(self, k):
                reads.append(1)
                return dict.__getitem__(self, k)

        def cost(n):
            sid = lambda i: f"s{i}"
            topics = [{"ev": "topic", "id": f"n{i}", "topic": f"t{i}", "do": "new", "at": i, "name": f"t{i}"} for i in range(n)]
            lines = [{"ev": "session", "id": f"l{i}", "sid": sid(i), "at": i, "state": "ended", "topic": f"t{i}", "role": "impl", "started": i} for i in range(n)]
            log = [Counted(id=f"m{i}", kind="report", by=sid(i), at=i, text="x", left="nothing", result=None, topic=f"t{i}") for i in range(n)]
            reads.clear()
            ts.record_topics.work(topics, lines, {}, log)
            return len(reads)
        self.assertLess(cost(400), 5 * cost(100))


class Closing(Base):
    """Review, Release and Check are steps."""

    def proj(self, after=""):
        ts.write(f"{ts.VAULT}/areas/x/proj/proj.md", f"---\ntype: project\narea: x\nstatus: active\ntodoist-label: proj\n{after}---\n")

    def names(self, topic="search"):
        return [s["name"] for s in self.at(topic)["steps"]]

    def runs(self, n, kind="impl", step=None, **report):
        sid = f"{n:08d}-0000-0000-0000-000000000000"
        self.begins(sid, kind, step=step, pid=n)
        on = next(e for e in self.at()["sessions"] if e["id"] == sid)["step"]
        said = self.says(sid, **report)
        self.closed(n)
        return on, said

    def test_7_from_plan_to_done_through_a_review_with_a_find_a_fix_a_release_and_a_check(self):
        self.proj("after-build: review, release, check\n")
        self.note_says("## Chunk 1: The box\n")
        self.begins(A, "plan")
        self.assertIn("4 steps found: 1, review, release, check", self.files(A))
        self.says(A)
        self.closed()
        self.answers()
        self.assertEqual(self.names(), ["Plan", "The box", "Review", "Release", "Check"])
        self.assertEqual((self.stands(), self.ticks()), (("planned", "The box"), "x...."))
        self.assertEqual(self.runs(2, "review", left="nothing")[0], None)  # nothing built yet
        self.assertEqual(self.runs(3, left="nothing")[0], 1)
        self.assertEqual((self.stands(), self.ticks()), (("planned", "Review"), "xx..."))
        on, said = self.runs(4, "review", left="The box takes no accents")
        self.assertEqual(on, 2)
        self.assertIn("Review stays open", said)
        self.assertEqual((self.stands(), self.ticks()), (("planned", "Review"), "xx..."))
        self.runs(5, step="1", left="nothing")  # the fix
        self.assertEqual((self.stands(), self.ticks()), (("planned", "Review"), "xx..."))
        self.assertIn("a review is ticked only by", self.runs(6, "review")[1])  # no --left says nothing about it
        self.assertEqual(self.ticks(), "xx...")
        self.assertIn("Review is ticked", self.runs(7, "review", left="nothing")[1])
        self.assertEqual((self.stands(), self.ticks()), (("planned", "Release"), "xxx.."))
        ts.topic_step("search", "release", "done")  # A promote of another topic's batch takes this one along
        self.assertEqual((self.stands(), self.ticks()), (("planned", "Check"), "xxxx."))
        self.runs(8, step="check", result="It works", left="nothing")
        self.assertEqual((self.stands(), self.ticks()), (("done", "It works"), "xxxxx"))

    def test_a_second_review_without_a_step_after_a_clean_one_keeps_its_find(self):
        self.proj("after-build: review, release\n")
        ts.topic_steps("search", "70-search")
        ts.topic_step("search", "plan", "done")
        self.runs(1, left="nothing")
        self.runs(2, left="nothing")
        self.runs(3, "review", left="nothing")
        self.runs(4, step="1", left="nothing")  # A fix after the clean review
        self.assertEqual(self.runs(5, "review", left="A bad find")[0], 3)
        self.assertEqual((self.ticks(), self.stands()), ("xxx..", ("planned", "Review")))

    def test_a_check_that_leaves_something_does_not_tick_check(self):
        self.proj("after-build: release, check\n")
        ts.topic_steps("search", "70-search")
        ts.topic_step("search", "plan", "done")
        self.runs(1, left="nothing")
        self.runs(2, left="nothing")
        self.runs(3, "deploy", left="nothing")
        said = self.runs(4, step="check", left="The button is dead")[1]
        self.assertIn("Check stays open: a check is ticked only", said)
        self.assertEqual((self.ticks(), self.stands()), ("xxxx.", ("planned", "Check")))
        self.assertIn("Check is ticked", self.runs(5, step="check")[1])  # no --left still counts for a check
        self.assertEqual(self.ticks(), "xxxxx")

    def test_a_deploy_takes_release_with_the_review_open_and_a_later_find_opens_review(self):
        self.proj("after-build: review, release\n")
        ts.topic_steps("search", "70-search")
        self.runs(1, left="nothing")
        self.runs(2, left="nothing")
        self.runs(3, "review", left="nothing")
        self.assertEqual(self.ticks(), ".xxx.")  # nobody said yes to a plan here
        self.runs(4, "review", step="review", left="One more find")
        self.assertEqual(self.ticks(), ".xx..")
        self.assertEqual(self.runs(5, "deploy", left="nothing")[0], 4)

    def test_the_note_of_the_project_says_which_and_a_project_that_says_nothing_has_what_its_headings_say(self):
        ts.topic_steps("search", "70-search")
        self.assertEqual(self.names(), ["Plan", "The box", "The list", "Release"])
        ids = [s["id"] for s in self.at()["steps"]]
        self.proj("after-build: release, check  # no review here\n")
        ts.topic_steps("search", "70-search")
        self.assertEqual(self.names(), ["Plan", "The box", "The list", "Release", "Check"])
        self.assertEqual([s["id"] for s in self.at()["steps"]][:4], ids)

    def test_headed_in_any_order_they_come_last_in_their_own(self):
        self.note_says("## Check\n\n## Release: the live one\n\n## Chunk 1: The box\n\n## Review\n\n## Review points\n")
        ts.topic_steps("search", "70-search")
        self.assertEqual(self.names(), ["Plan", "The box", "Review", "Release", "Check"])

    def test_a_note_without_chunk_headings_gives_build_and_never_takes_chunks_away(self):
        self.note_says("Just do it.\n")
        self.assertIn("its one chunk is Build", ts.topic_steps("search", "70-search"))
        self.assertEqual(self.names(), ["Plan", "Build"])
        ids = [s["id"] for s in self.at()["steps"]]
        ts.topic_steps("search", "70-search")
        self.assertEqual([s["id"] for s in self.at()["steps"]], ids)
        self.note_says(PLAN)
        ts.topic_steps("search", "70-search")
        self.note_says("Just do it.\n")
        with self.assertRaisesRegex(ts.Stop, "they stay"):
            ts.topic_steps("search", "70-search")


for _name in ("Turns", "Leaving"):
    assert hasattr(test_topics, _name)  # today's list stays as it is until an earlier part: its own tests hold it

if __name__ == "__main__":
    unittest.main()
