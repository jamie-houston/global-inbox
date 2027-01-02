// A Start that waits for its turn, on a Mac without a server: its place in the Queue, its words, and Move that leaves it alone. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import * as lines from "../screens/task-list/lines.js";

const { rules } = lines, now = new Date(2026, 2, 10, 9, 0).getTime(), VIEW = { ...rules.PLAIN, what: "topic", group: "queue" };
const WHY = "after Opening hours: both change garden-shop";
const topic = (id, state, more = {}) => ({ id, name: id, title: id, state, list: state, turn: state === "works" ? "runs" : "planned", line: "", place: 0, cards: [], sessions: [], steps: [], time: { left: "1 build left", mins: 40, walk: [0, 1, 3, 2] }, ...more });
const thing = (t) => ({ id: t.id, what: "topic", status: t.state, rank: t.place, begins: t.begins, time: t.time });
const all = [topic("later", "planned", { place: 1 }), topic("second", "planned", { place: 2, begins: 200, line: "when there is room: 2 work now" }), topic("first", "planned", { place: 3, begins: 100, line: WHY }),
  topic("busy", "works")];

test("between Working now and Planned, the one pressed first first; with none waiting there is no such part", () => {
  const got = rules.arrange(VIEW, all.map(thing), "2026-03-10").map((g) => [g.name, g.things.map((x) => x.id)]);
  assert.deepEqual(got, [["Working now", ["busy"]], ["Begins by itself", ["first", "second"]], ["Planned, in this order", ["later"]]]);
  assert.ok(!rules.arrange(VIEW, all.filter((t) => !t.begins).map(thing), "2026-03-10").some((g) => g.name === "Begins by itself"));
});

test("the top says how many begin, and only while Overview is open", () => {
  const sub = (list) => rules.queueHead(list.map(thing), now)[1];
  assert.match(sub(all), /^2 more begin by themselves, while Overview is open\./);
  assert.match(sub(all.filter((t) => t.id !== "second")), /^1 more begins by itself, while Overview is open\./);
  assert.match(sub(all.filter((t) => t.begins)), /^2 begin by themselves/);
  assert.doesNotMatch(sub(all.filter((t) => !t.begins)), /by itself|by themselves/);
});

test("its page says the same", () => {
  assert.deepEqual(rules.strip(all[2], "9:00"), { turn: "planned", head: `Begins by itself: ${WHY}`, sub: "since 9:00" });
});

test("Move has the planned ones only", () => {
  const got = rules.moving(all, { was: ["later"], ops: [] }, now);
  assert.deepEqual([got.order, got.note], [["later"], ""]);
});

test("the button takes the Start back", () => {
  assert.deepEqual(lib.topicCommand({ name: "first", title: "first" }, { id: "start-off" }, now), ["topic", "--off", "--", "start", "first"]);
});
