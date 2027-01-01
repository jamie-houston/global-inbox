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
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import pace, topics

NOW = 1_800_000_000
N = {"build": 28, "review": 16, "build_long": 40, "review_long": 20, "builds": 20, "days": 3, "tests": 14}
COUNTS = {"all": N, "own": {}, "pace": 3}


def row(ident="a", state="works", live=(), built=False):
    return {"id": ident, "project": "p", "state": state, "place": 1, "built": built, "live": list(live),
            "steps": [{"kind": "build", "done": False}, {"kind": "review", "done": False}]}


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
        self.assertEqual((mine["due"], mine["after"]), (NOW - 600 + 73 * 60, 15))

    def test_built_has_only_tests_and_going_live_left(self):
        self.assertEqual(pace.times([row(state="stopped", built=True)], COUNTS, NOW)["a"]["mins"], 29)


def topic(reports, steps_done=False):
    steps = [{"id": "s1", "n": 1, "done": steps_done}, {"id": "r", "n": 0, "done": steps_done, "closing": "review"}]
    return {"steps": steps, "reports": reports, "sessions": [{"sid": "i", "step": "s1", "role": "impl"}, {"sid": "v", "step": "r", "role": "review"}]}


class Built(unittest.TestCase):
    def test_built_and_reviewed(self):
        closing, topics.closing_of = topics.closing_of, lambda s: s.get("closing")
        self.addCleanup(setattr, topics, "closing_of", closing)
        self.assertTrue(topics.built_and_reviewed(topic([{"by": "i"}, {"by": "v"}])))
        self.assertTrue(topics.built_and_reviewed(topic([], steps_done=True)))
        self.assertFalse(topics.built_and_reviewed(topic([{"by": "i"}])))
        self.assertFalse(topics.built_and_reviewed(topic([{"by": "i"}, {"by": "v", "unfinished": True}])))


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
        self.ts.STATE = folder.name
        os.mkdir(f"{folder.name}/{self.ts.TEST_WAITS}")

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

    def test_only_the_time_of_passed_runs_is_read(self):
        with open(f"{self.ts.STATE}/whole-runs.jsonl", "w") as f:
            f.write('{"seconds": 840}\nhalf a li')
        self.assertEqual(self.ts.tests_took(), [840])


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
                "runs": [{"kind": "live", "for": [], "since": None, "usual": 15}], "wishes": [{"project": "p", "n": 1, "title": "A wish"}]}
        out = topics.views(seen)
        self.assertEqual((out["project:p"]["runs"], out["project:p"]["wishes"]), (seen["runs"], seen["wishes"]))


class Screens(unittest.TestCase):
    def test_the_words_of_the_line_up(self):
        script = """
import "./core/view.js";
const r = globalThis.viewRules, now = 1_800_000_000_000, at = now / 1000;
const works = { status: "works", title: "A", time: { due: at + 600, after: 15, mins: 50 } };
const desk = { status: "stopped", title: "B", after: "A", time: { mins: 29 } };
const runs = r.runThings([{ kind: "tests", for: ["A", "B"], since: at - 300, usual: 14 }, { kind: "waits", for: [], since: null, usual: 15 }], now);
console.log(JSON.stringify({ head: r.queueHead([works, desk, ...runs], now), quiet: r.queueHead([{ status: "planned", title: "C", rank: 1, time: { mins: 58 } }], now),
  works: r.queueWords(works, now).side, desk: r.queueWords(desk, now), runs: runs.map((x) => [x.status, x.title, x.run.sub, x.run.side]),
  late: r.runThings([{ kind: "tests", for: [], since: at - 3600, usual: 14 }], now)[0].run.side,
  durations: [3, 47, 49, 50, 74, 75, 105, 569, 570, 900].map(r.duration) }));
"""
        got = json.loads(subprocess.run(["node", "--input-type=module", "-e", script], cwd=ROOT, capture_output=True, text=True, check=True).stdout)
        self.assertEqual(got["head"], ["2 things run now", "The first is likely ready in about 10 min. Then 1 more for the desk, about 30 min of work."])
        self.assertEqual(got["quiet"], ["Nothing runs now", "First is C, about 1 hour of work."])
        self.assertEqual((got["works"], got["desk"]["side"], got["desk"]["sub"]), ("about 25 min", "about 30 min", "after A"))
        self.assertEqual(got["runs"], [["works", "Tests of everything", "for A and B · 5 min so far, usually 14", "about 10 min"], ["stopped", "Goes live after its tests", "", ""]])
        self.assertEqual(got["late"], "longer than usual")
        self.assertEqual(got["durations"], [pace.duration(m) for m in [3, 47, 49, 50, 74, 75, 105, 569, 570, 900]])


if __name__ == "__main__":
    unittest.main()
