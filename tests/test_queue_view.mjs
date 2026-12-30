// The queue list: by where topics stand, one order over all projects, and the words of a topic's time on both screens. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lines from "../screens/task-list/lines.js";

const { rules } = lines, now = new Date(2026, 2, 10, 9, 0).getTime();
const noon = (days) => new Date(2026, 2, 10 + days, 12, 0).getTime() / 1000;

test("a day word, never an hour or a date", () => {
  const word = (days) => rules.timeWords({ left: "x", at: noon(days) }, "planned", now).side;
  assert.deepEqual([-1, 0, 1, 2, 7, 8, 10, 15, 21].map(word), ["today", "today", "tomorrow", "Thursday", "in a week", "in a week", "in 1½ weeks", "in 2 weeks", "in 3 weeks"]);
});

test("what a line says under the name and on the right", () => {
  const since = now / 1000 - 25 * 60, time = { left: "1 build left · about 1½ hours of work", at: noon(0), now: { role: "build", since, usual: 42, long: 60 } };
  assert.deepEqual(rules.timeWords(time, "works", now), { sub: "build, 25 min so far, usually 42 · 1 build left · about 1½ hours of work", side: "today", long: false });
  assert.deepEqual(rules.timeWords({ ...time, now: { ...time.now, since: since - 3600 } }, "works", now), { sub: "build, 85 min so far, longer than usual · 1 build left · about 1½ hours of work", side: "today", long: true });
  assert.deepEqual(rules.timeWords({ side: "your answer", left: "1 build left" }, "needs", now), { sub: "", side: "your answer", long: false }); // its own line stays
  assert.deepEqual(rules.timeWords({ left: "no plan yet, so no time" }, "idea", now), { sub: "no plan yet, so no time", side: "", long: false });
  assert.deepEqual(rules.timeWords(undefined, "planned", now), { sub: "", side: "", long: false });
});

test("the queue: by where it stands, planned by place over all projects", () => {
  const t = (id, status, place, at = null) => ({ id, what: "topic", status, rank: place, at, project: id[0] });
  const things = [t("a1", "planned", 3), t("b1", "planned", 1), t("a2", "planned", 2), t("b2", "idea", 4), t("a3", "blocked", 5), t("b3", "works", 6), t("a4", "needs", 7),
    t("b4", "done", 8, "2026-03-08T10:00:00Z"), t("a5", "done", 9, "2026-03-09T10:00:00Z"), t("b5", "stopped", 10)];
  const got = rules.arrange({ ...rules.PLAIN, what: "topic", group: "queue" }, things, "2026-03-10");
  assert.deepEqual(got.map((g) => [g.name, g.things.map((x) => x.id), !!g.folded, !!g.numbered]), [
    ["Needs you", ["a4"], true, false], ["Stopped", ["b5"], false, false], ["In progress", ["b3"], false, false], ["Planned, in this order", ["b1", "a2", "a1"], false, true],
    ["Waiting", ["b2", "a3"], true, false], ["Done", ["a5", "b4"], true, false]]);
  assert.equal(rules.tidy({ what: "topic", group: "queue" }).group, "queue");
  assert.equal(rules.tidy({ what: "task", group: "queue" }).group, "project");
});
