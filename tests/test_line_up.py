"""The desk's line-up in Queue: what runs now and what the desk does next. Made-up data only."""
import fcntl
import importlib.machinery
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import pace, topics

NOW = 1_800_000_000
N = {"build": 28, "review": 16, "build_long": 40, "review_long": 20, "builds": 20, "days": 3, "tests": 14}
COUNTS = {"all": N, "own": {}, "pace": 3}


def row(ident="a", state="works", live=(), built=False, steps=("build", "review"), done=0, reported=False):
    return {"id": ident, "project": "p", "state": state, "place": 1, "built": built, "live": list(live), "reported": reported,
            "steps": [{"kind": kind, "done": i < done} for i, kind in enumerate(steps)]}


class Times(unittest.TestCase):
    def test_tests_middle_is_of_the_last_ten(self):
        self.assertEqual(pace.tests_middle([6000] * 5 + [840] * 10), 14)
        self.assertEqual(pace.tests_middle([]), 0)

    def test_nothing_runs(self):
        mine = pace.times([row(state="planned")], COUNTS, NOW)["a"]
        self.assertEqual(mine["mins"], 28 + 16 + 14 + 15 + 15)
        self.assertNotIn("due", mine)

    def test_a_running_step_says_when_it_is_ready_and_what_is_behind_it(self):
        mine = pace.times([row(live=[("impl", NOW - 600)])], COUNTS, NOW)["a"]
        self.assertEqual((mine["due"], mine["after"]), (NOW - 600 + 28 * 60, 16 + 14 + 15 + 15))

    def test_the_review_of_a_build_has_the_tests_and_the_rest_behind_it(self):
        mine = pace.times([row(live=[("review", NOW - 600)])], COUNTS, NOW)["a"]
        self.assertEqual((mine["due"], mine["after"]), (NOW - 600 + 16 * 60, 14 + 15 + 15))

    def test_no_time_till_it_is_ready_for_a_plan_or_a_session_of_another_kind(self):
        for role in ("plan", "hand", None):
            self.assertNotIn("due", pace.times([row(live=[(role, NOW - 600)])], COUNTS, NOW)["a"])

    def test_a_build_that_was_reported_is_not_counted_again(self):
        self.assertEqual(pace.times([row(state="stopped", reported=True)], COUNTS, NOW)["a"]["mins"], 16 + 14 + 15 + 15)

    def test_built_has_only_tests_and_going_live_left(self):
        self.assertEqual(pace.times([row(state="stopped", built=True)], COUNTS, NOW)["a"]["mins"], 29)

    def test_what_is_live_already_has_no_work_left(self):
        steps = ("build", "review", "release", "check")
        self.assertEqual(pace.times([row(state="stopped", built=True, steps=steps, done=2)], COUNTS, NOW)["a"]["mins"], 29)
        self.assertNotIn("mins", pace.times([row(state="stopped", built=True, steps=steps, done=3)], COUNTS, NOW)["a"])


def said(by, at, left="", **more):
    return {"by": by, "at": at, "left": left, **more}


def topic(reports, steps_done=0, review_step=True):
    steps = [{"id": "s1", "n": 1, "done": steps_done}, *([{"id": "r", "n": 0, "done": steps_done, "review": True}] if review_step else [])]
    return {"steps": steps, "reports": reports, "sessions": [{"sid": "i", "step": "s1", "role": "impl"}, {"sid": "v", "step": "r" if review_step else "s1", "role": "review"}]}


class Built(unittest.TestCase):
    def test_built_and_reviewed(self):
        for review_step in (True, False):
            with self.subTest(review_step=review_step):
                built = lambda *reports: topics.built_and_reviewed(topic(list(reports), review_step=review_step))
                self.assertTrue(built(said("i", 1), said("v", 2)))
                self.assertTrue(built(said("i", 1), said("v", 2, "nothing")))
                self.assertFalse(built(said("i", 1)))
                self.assertFalse(built(said("i", 1), said("v", 2, unfinished=True)))
                self.assertFalse(built(said("i", 1), said("v", 2, "mend the list")))
                self.assertFalse(built(said("i", 1), said("v", 2), said("v", 3, "mend the list")))  # its newest word counts
        self.assertTrue(topics.built_and_reviewed(topic([], steps_done=1)))

    def test_the_review_of_an_earlier_chunk_is_not_one_of_a_later_build(self):
        t = topic([said("i", 1), said("v", 2), said("j", 3)], review_step=False)
        t["steps"].append({"id": "s2", "n": 2, "done": 0})
        t["sessions"].append({"sid": "j", "step": "s2", "role": "impl"})
        self.assertFalse(topics.built_and_reviewed(t))
        t["sessions"].append({"sid": "w", "step": "s2", "role": "review"})
        t["reports"].append(said("w", 4))
        self.assertTrue(topics.built_and_reviewed(t))


def task_session():
    loader = importlib.machinery.SourceFileLoader("line_up_task_session", str(ROOT / "bin" / "task-session"))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


class Runs(unittest.TestCase):
    """The notes of test runs and of going live, as `global-inbox` holds them while they run."""

    def setUp(self):
        self.ts, folder = task_session(), tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.ts.STATE, self.ts.INBOX_STATE = f"{folder.name}/task-session", f"{folder.name}/global-inbox"
        os.makedirs(f"{self.ts.STATE}/{self.ts.TEST_WAITS}")
        os.mkdir(self.ts.INBOX_STATE)

    def turn(self, words):
        f = open(f"{self.ts.INBOX_STATE}/test-turn", "w")
        f.write(f"{words}, process 1\n")
        f.flush()
        fcntl.flock(f, fcntl.LOCK_EX)
        self.addCleanup(f.close)

    def note(self, name, held=True, **more):
        f = open(f"{self.ts.STATE}/{self.ts.TEST_WAITS}/{name}", "w")
        json.dump({"sid": "s", **more}, f)
        f.flush()
        if held:
            fcntl.flock(f, fcntl.LOCK_EX)
            self.addCleanup(f.close)
        else:
            f.close()

    def test_a_run_that_died_halfway_does_not_count(self):
        self.note("20260101-120000-1.json", held=False)
        self.assertEqual(self.ts.going_now(), [])

    def test_tests_waiting_and_going_live(self):
        self.note("20260101-120000-1.json")
        self.note("live-20260101-120000-2.json", live=True)
        self.note("going-live-20260101-120000-3.json", live=True)
        found = self.ts.going_now()
        self.assertEqual(sorted(r["kind"] for r in found), ["live", "tests", "waits"])
        self.assertEqual([bool(r["since"]) for r in sorted(found, key=lambda r: r["kind"])], [False, True, False])

    def test_the_folder_is_the_one_the_runs_are_written_in(self):
        self.assertEqual(task_session().INBOX_STATE, os.path.expanduser("~/.local/state/global-inbox"))  # as `keep_seconds` and `queue` in tools/one_run.py

    def test_a_run_here_is_at_work_only_when_it_has_its_turn(self):
        self.note("20260101-120000-1.json", root="/made/up/a", run=5)
        self.assertEqual([(r["kind"], r["since"]) for r in self.ts.going_now()], [("queued", None)])
        self.turn("the tests of /made/up/ab")
        self.assertEqual(sorted(r["kind"] for r in self.ts.going_now()), ["queued", "tests"])  # another's, which has no note

    def test_a_run_here_counts_from_its_turn_not_from_when_it_was_asked(self):
        self.note("20260101-120000-1.json", root="/made/up/a", run=5)
        self.turn("the tests of /made/up/a")
        (run,) = self.ts.going_now()
        self.assertEqual((run["kind"], run["sid"], run["here"]), ("tests", "s", True))
        self.assertLess(abs(run["since"] - time.time()), 60)

    def test_an_install_by_hand_is_going_live_and_counts_once(self):
        self.turn("`install mac`")
        self.assertEqual([r["kind"] for r in self.ts.going_now()], ["live"])
        self.note("going-live-20260101-120000-3.json", live=True)
        (run,) = self.ts.going_now()
        self.assertEqual((run["kind"], bool(run["since"])), ("live", True))

    def test_a_turn_that_nobody_holds_is_nothing(self):
        with open(f"{self.ts.INBOX_STATE}/test-turn", "w") as f:
            f.write("`install mac`, process 1\n")
        self.assertEqual(self.ts.going_now(), [])

    def test_two_readings_at_once_do_not_take_each_other_for_a_run(self):
        self.note("20260101-120000-1.json", held=False)
        with open(f"{self.ts.INBOX_STATE}/test-turn", "w") as f:
            f.write("`install mac`, process 1\n")
        for path in (f"{self.ts.STATE}/{self.ts.TEST_WAITS}/20260101-120000-1.json", f"{self.ts.INBOX_STATE}/test-turn"):
            other = open(path)
            self.addCleanup(other.close)
            fcntl.flock(other, fcntl.LOCK_SH)  # another reading, looking at the same moment
        self.assertEqual(self.ts.going_now(), [])

    def test_the_time_of_passed_runs_here_and_on_github(self):
        with open(f"{self.ts.INBOX_STATE}/whole-runs.jsonl", "w") as f:
            f.write('{"at": 2, "seconds": 840}\nhalf a li')
        with open(f"{self.ts.INBOX_STATE}/github-runs.jsonl", "w") as f:
            f.write("".join(json.dumps(r) + "\n" for r in [{"at": 1, "where": "github", "passed": True, "seconds": 480}, {"at": 3, "where": "here", "passed": True, "seconds": 840},
                                                           {"at": 4, "where": "github", "passed": False, "seconds": 30}]))
        self.assertEqual(self.ts.tests_took(), [(False, 480), (True, 840)])

    def test_the_small_wishes_are_found_from_any_folder(self):
        with tempfile.TemporaryDirectory() as vault:
            self.ts.VAULT = vault
            os.makedirs(f"{vault}/areas/shed/stories")
            with open(f"{vault}/areas/shed/stories/README.md", "w") as f:
                f.write("### Batch\n\nWords.\n\n7. **A better brush.** More.\n9. **A lamp** (made up)\n\n### After\n\n1. **Not this**\n")
            self.assertEqual(self.ts.small_wishes([{"only": True, "folder": "areas/shed", "label": "shed", "name": "Shed"}]),
                             [{"project": "shed", "n": 7, "title": "A better brush"}, {"project": "shed", "n": 9, "title": "A lamp"}])


class Glance(unittest.TestCase):
    def glance(self, lines, sessions, runs, **more):
        return topics.glance(NOW, lines, sessions, {}, [], runs=runs, tests=14, **more)

    def test_a_private_topic_is_not_named_by_its_run(self):
        made = lambda ident, private: {"ev": "topic", "topic": ident, "do": "new", "at": NOW, "name": f"Made up {ident}", "title": f"Made up {ident}", "project": "p", "private": private}
        on = lambda sid, ident: {"ev": "session", "sid": sid, "at": NOW, "started": NOW, "in_state": NOW, "topic": ident, "state": "idle"}
        seen = self.glance([made("open", False), made("hid", True)], [on("a", "open"), on("b", "hid")],
                           [{"kind": "tests", "sid": "a", "since": NOW}, {"kind": "tests", "sid": "b", "since": NOW}, {"kind": "live", "sid": None, "since": None}])
        self.assertEqual([(r["kind"], len(r["for"]), r["usual"]) for r in seen["runs"]], [("tests", 1, 14), ("tests", 0, 14), ("live", 0, pace.INSTALL)])
        self.assertNotIn("Made up hid", json.dumps(topics.views(seen)))

    def test_the_phone_gets_runs_and_wishes_on_a_project_line(self):
        seen = {"projects": [{"project": "p", "topics": [], "cards": [], "sessions": [{"id": "x", "name": "n", "role": None, "state": "idle", "step": None}], "queue": False}],
                "runs": [{"kind": "live", "for": [], "since": None, "usual": 15}], "wishes": [{"project": "p", "n": 1, "title": "A wish"}, {"project": "p", "n": 2, "title": "Another"}]}
        out = topics.views(seen)
        self.assertEqual((out["project:p"]["runs"], out["project:p"]["wishes"]), (seen["runs"], 2))
        self.assertNotIn("A wish", json.dumps(out))  # how many, never their names


class Screens(unittest.TestCase):
    def test_the_words_of_the_line_up(self):
        script = """
import "./core/view.js";
const r = globalThis.viewRules, now = 1_800_000_000_000, at = now / 1000;
const works = { status: "works", title: "A", time: { due: at + 600, after: 15, mins: 50 } };
const late = { ...works, title: "L", time: { ...works.time, due: at - 3600, now: { role: "build", since: at - 7200, usual: 28, long: 40 } } };
const slow = r.runThings([{ kind: "tests", for: [], since: at - 3600, usual: 14 }], now);
const desk = { status: "stopped", title: "B", after: "A", time: { mins: 29 } };
const runs = r.runThings([{ kind: "tests", for: ["A", "B"], since: at - 300, usual: 14 }, { kind: "waits", for: [], since: null, usual: 15 }, { kind: "queued", for: ["C"], since: null, usual: 14 }], now);
console.log(JSON.stringify({ head: r.queueHead([works, desk, ...runs], now), quiet: r.queueHead([{ status: "planned", title: "C", rank: 1, time: { mins: 58 } }], now),
  late1: r.queueHead([late, works, desk], now), late2: r.queueHead([late, ...slow, desk, { status: "stopped", title: "C" }], now),
  works: r.queueWords(works, now).side, desk: r.queueWords(desk, now), runs: runs.map((x) => [x.status, x.title, x.run.sub, x.run.side]),
  late: r.runThings([{ kind: "tests", for: [], since: at - 3600, usual: 14 }], now)[0].run.side,
  durations: [3, 47, 49, 50, 74, 75, 105, 569, 570, 900].map(r.duration) }));
"""
        got = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
        self.assertEqual(got["head"], ["2 things run now", "The first is likely ready in about 10 min. Then 1 more for the desk, about 30 min of work."])
        self.assertEqual(got["quiet"], ["Nothing runs now", "First is C, about 1 hour of work."])
        self.assertEqual((got["works"], got["desk"]["side"], got["desk"]["sub"]), ("about 25 min", "about 30 min", "after A"))
        self.assertEqual(got["runs"], [["works", "Tests of everything", "for A and B · 5 min so far, usually 14", "about 10 min"], ["stopped", "Waits to go live", "", ""], ["stopped", "Tests of everything", "for C · waits for its turn", "about 15 min"]])
        self.assertEqual(got["late1"], ["2 things run now, one takes longer than usual", "The first is likely ready in about 25 min. Then 1 more for the desk, about 30 min of work."])
        self.assertEqual(got["late2"], ["2 things run now, 2 take longer than usual", "Then 2 more for the desk, about 30 min of work for 1 of them."])
        self.assertEqual(got["late"], "longer than usual")
        self.assertEqual(got["durations"], [pace.duration(m) for m in [3, 47, 49, 50, 74, 75, 105, 569, 570, 900]])


if __name__ == "__main__":
    unittest.main()
