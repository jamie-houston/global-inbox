// The words of the desk's line-up in Queue, as the Mac and the phone draw them. Made-up data only.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import "../core/view.js";

const ROOT = fileURLToPath(new URL("..", import.meta.url));

test("the words of the line-up", () => {
  const r = globalThis.viewRules, now = 1_800_000_000_000, at = now / 1000;
  const works = { status: "works", title: "A", time: { due: at + 600, after: 15, mins: 50 } };
  const late = { ...works, title: "L", time: { ...works.time, due: at - 3600, now: { role: "build", since: at - 7200, usual: 28, long: 40 } } };
  const slow = r.runThings([{ kind: "tests", for: [], since: at - 3600, usual: 14 }], now);
  const desk = { status: "stopped", title: "B", after: "A", time: { mins: 29 } };
  const runs = r.runThings([{ kind: "tests", for: ["A", "B"], since: at - 300, usual: 14 }, { kind: "waits", for: [], since: null, usual: 15 }, { kind: "queued", for: ["C"], since: null, usual: 14 }], now);
  const got = { head: r.queueHead([works, desk, ...runs], now), quiet: r.queueHead([{ status: "planned", title: "C", rank: 1, time: { mins: 58 } }], now),
    late1: r.queueHead([late, works, desk], now), late2: r.queueHead([late, ...slow, desk, { status: "stopped", title: "C" }], now),
    works: r.queueWords(works, now).side, desk: r.queueWords(desk, now), runs: runs.map((x) => [x.status, x.title, x.run.sub, x.run.side]),
    late: r.runThings([{ kind: "tests", for: [], since: at - 3600, usual: 14 }], now)[0].run.side };
  assert.deepEqual(got.head, ["2 things run now", "The first is likely ready in about 10 min. Then 1 more for the desk, about 30 min of work."]);
  assert.deepEqual(got.quiet, ["Nothing runs now", "First is C, about 1 hour of work."]);
  assert.deepEqual([got.works, got.desk.side, got.desk.sub], ["about 25 min", "about 30 min", "after A"]);
  assert.deepEqual(got.runs, [["works", "Tests of everything", "for A and B · 5 min so far, usually 14", "about 10 min"], ["stopped", "Waits to go live", "", ""], ["stopped", "Tests of everything", "for C · waits for its turn", "about 15 min"]]);
  assert.deepEqual(got.late1, ["2 things run now, one takes longer than usual", "The first is likely ready in about 25 min. Then 1 more for the desk, about 30 min of work."]);
  assert.deepEqual(got.late2, ["2 things run now, 2 take longer than usual", "Then 2 more for the desk, about 30 min of work for 1 of them."]);
  assert.deepEqual(got.late, "longer than usual");
});

test("a time reads the same as the one core/pace.py writes", () => {
  const minutes = [3, 47, 49, 50, 74, 75, 105, 569, 570, 900];
  const theirs = execFileSync("python3", ["-c", "import json, sys; sys.path.insert(0, sys.argv[1]); from core import pace; print(json.dumps([pace.duration(m) for m in json.loads(sys.argv[2])]))", ROOT, JSON.stringify(minutes)], { encoding: "utf8" });
  assert.deepEqual(minutes.map(globalThis.viewRules.duration), JSON.parse(theirs));
});
