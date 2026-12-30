// Moving in the queue: the order as it would be, what that changes, and what waits. The walk on the screen gives what core/pace.py gives.
// Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { test } from "node:test";
import * as lines from "../screens/task-list/lines.js";

const { rules } = lines, DAY = 86400, now = new Date(2026, 2, 10, 9, 0).getTime();
const at = now / 1000;
// 3 steps a day; two side by side: one in progress, a, b, a private one, c
const rows = [["r", at + 3600, 0], ["a", 0, 3], ["b", 0, 1], ["p", 0, 2], ["c", 0, 9]];
const place = { r: 0, a: 1, b: 2, p: 3, c: 4, d: 5, w: 6 };
const topic = (id, state = "planned", more = {}) => {
  const r = rows.find((x) => x[0] === id);
  return { id, title: id.toUpperCase(), state, place: place[id], ...(r && { walk: [r[1], r[2], 3, 2] }), ...more };
};
const own = [topic("r", "works"), topic("p", "planned", { hidden: true, title: undefined })];
const planned = [topic("a"), topic("b"), topic("c")], all = [...own, ...planned];

test("the walk on the screen is the walk of core/pace.py", () => {
  const python = execFileSync("python3", ["-c", `
import json, sys
sys.path.insert(0, ".")
from core import pace
print(json.dumps(pace.run(json.load(sys.stdin), 3, 2, ${at})))`], { input: JSON.stringify(rows) });
  assert.deepEqual(rules.walkOf({ pace: 3, side: 2 }, rows, at), JSON.parse(python));
});

test("top, up and down; a topic that isn't planned any more is passed over", () => {
  const ids = ["a", "b", "c"];
  assert.deepEqual(rules.moved(ids, [["c", "top"]]), ["c", "a", "b"]);
  assert.deepEqual(rules.moved(ids, [["c", "up"], ["a", "down"]]), ["c", "a", "b"]);
  assert.deepEqual(rules.moved(ids, [["a", "up"], ["gone", "top"]]), ids);
});

test("only the lines whose words change are named, and one that isn't shown keeps its place", () => {
  const got = rules.moving(all, { was: ["a", "b", "c"], ops: [["c", "top"]] }, now);
  assert.deepEqual(got.order, ["c", "a", "b"]);
  assert.ok(got.changed);
  assert.equal(got.note, "");
  const before = rules.moving(all, { was: ["a", "b", "c"], ops: [] }, now);
  assert.equal(before.changes.length, 0);
  assert.ok(got.changes.length);
  for (const c of got.changes) assert.notEqual(c.day, c.was);
  assert.equal(got.changes.find((c) => c.id === "b").was, "tomorrow"); // b now waits behind c
});

test("what waits for the topic moved down is said, and never refused", () => {
  const more = [...all, topic("w", "blocked", { waiting: { on: "A, Step 1: x" } })];
  const got = rules.moving(more, { was: ["a", "b", "c"], ops: [["a", "down"]] }, now);
  assert.deepEqual(got.waits, ["W waits for A, so it comes later too."]);
  assert.ok(got.changed);
});

test("an order that changed meanwhile is said, and the moves are kept", () => {
  const draft = { was: ["a", "b", "c"], ops: [["c", "top"]] };
  const started = [topic("a", "works"), topic("b"), topic("c"), topic("d")];
  const got = rules.moving(started, draft, now);
  assert.deepEqual(got.order, ["c", "b", "d"]);
  assert.equal(got.note, "The order changed meanwhile: A was started or ended; D is new.");
  const other = rules.moving([topic("b", "planned", { place: 0.5 }), topic("a"), topic("c")], draft, now);
  assert.equal(other.note, "The order changed meanwhile: somebody moved topics.");
});

test("a topic in progress has no line to move", () => {
  const got = rules.moving(all, { was: ["a", "b", "c"], ops: [["r", "top"]] }, now);
  assert.deepEqual(got.order, ["a", "b", "c"]);
  assert.ok(!got.rows.some((r) => r.id === "r"));
});
