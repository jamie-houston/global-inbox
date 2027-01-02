// Overview beside the old Cards panel: the same commands. And what it took over from the Tasks panel, kept as it was there. Apart
// from Overview's own tests, as those go to others and the old panels don't. It leaves with the panels.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { open } from "./mail_harness.mjs"; // stands in for Herdr
import * as list from "../screens/task-list/lib.js";
import * as livePanel from "../screens/task-cards/lib.js";
import { both, cards as todaysCards } from "./needs_fixture.mjs";

const here = new URL("..", import.meta.url).pathname;

test("every button runs exactly what the live Cards panel runs for the same card", () => {
  for (const i of todaysCards.items.filter((x) => x.needs)) {
    const c = list.card(both, `c:${i.id}`, null);
    const ours = (action, w) => list.command(action, c, w);
    const theirs = (action, w) => livePanel.command(i, action, w);
    for (const [action, w] of [["answer", "words"], ["approve"], ["discuss", "words"], ["snooze", "day"], ["go"], ["done"], ["backlog"]]) {
      if (["done", "backlog", "go"].includes(action) && !i.task) continue; // the live panel has no button there
      if (["answer", "approve"].includes(action) && !i.key) continue; // A task has no question to answer: ours refuses, the panel doesn't offer it
      assert.deepEqual(ours(action, w), theirs(action, w), `${i.id} ${action}`);
    }
  }
});

test("what came from the Tasks panel stays as it was there: the date words, the add box's words and address", () => {
  assert.match(readFileSync(`${here}commands/cmd_board.py`, "utf8"), /hermes\("todoist-ops\.py", "demote"/); // not-now
  const was = { SORTING: "Saved. Sorting, about 2 min.", LATE: "Not sorted yet: still in the Inbox",
    MAYBE: "May have been saved: check the Todoist Inbox before sending again.", ADDED_SHOWN: 3, GIVE_UP: 600000 };
  for (const [k, value] of Object.entries(was)) assert.equal(list[k], value, k);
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
