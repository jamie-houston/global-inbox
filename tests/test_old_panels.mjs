// Overview beside the old Cards and Tasks panels: the same commands, words and address. Apart from Overview's own tests, as
// those go to others and the old panels don't. It leaves with the panels.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { open } from "./mail_harness.mjs"; // stands in for Herdr
import * as list from "../screens/task-list/lib.js";
import * as livePanel from "../screens/task-cards/lib.js";
import * as panel from "../screens/tasks/lib.js";
import { both, cards as todaysCards } from "./needs_fixture.mjs";

const here = new URL("..", import.meta.url).pathname;

test("every button runs exactly what the live Cards panel runs for the same card", () => {
  for (const i of todaysCards.items.filter((x) => x.needs)) {
    const c = list.card(both, `c:${i.id}`, null);
    const ours = (action, w) => list.command(action, c, w);
    const theirs = (action, w) => livePanel.command(i, action, w);
    for (const [action, w] of [["answer", "words"], ["approve"], ["change", "words"], ["discuss", "words"], ["snooze", "day"], ["go"], ["done"], ["backlog"]]) {
      if (["done", "backlog", "go"].includes(action) && !i.task) continue; // the live panel has no button there
      if (["answer", "approve", "change"].includes(action) && !i.key) continue; // A task has no question to answer: ours refuses, the panel doesn't offer it
      assert.deepEqual(ours(action, w), theirs(action, w), `${i.id} ${action}`);
    }
  }
});

test("the commands match the Tasks panel's: done and waiting take the same arguments, the same date words", () => {
  const src = readFileSync(`${here}screens/tasks/main.js`, "utf8");
  assert.match(src, /\["done", t\.id\]/);
  assert.match(src, /\["waiting", t\.id, day\]/);
  assert.match(src, /YYYY-MM-DD/);
  assert.equal(list.WAIT_BAD, "type the date as YYYY-MM-DD");
  assert.match(readFileSync(`${here}bin/task-session`, "utf8"), /hermes\("todoist-ops\.py", "demote"/); // not-now
  for (const k of ["SORTING", "LATE", "MAYBE", "ADDED_SHOWN", "GIVE_UP"]) assert.equal(list[k], panel[k], k);
  const base = "https://box.example:8443";
  assert.equal(list.captureRequest("x", base).url, `${base}/api/capture`);
});

test("the old card panel shows all points of a plan too", async () => {
  const points = [1, 2, 3, 4, 5].map((n) => `Point number ${n}`);
  const plan = { ...todaysCards.items.find((i) => i.kind === "plan"), summary: points };
  await open(async () => ({ code: 0, stdout: "{}", stderr: "" }), "needs"); // its boxes to draw with
  const Panel = (await import("../screens/task-cards/main.js")).default;
  const old = new Panel();
  Object.assign(old, { busy: new Map(), inputs: new Map([[plan.id, {}]]), snoozing: null });
  const words = (node) => (typeof node === "string" ? [node] : (node?.kids ?? []).flatMap(words));
  for (const point of points) assert.ok(words(old.item(plan)).includes(`• ${point}`), point);
});
