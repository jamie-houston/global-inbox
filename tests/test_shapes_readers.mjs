// The readers of written shapes, run on the saved examples in shapes/ and nothing else.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as tasks from "../screens/tasks/lib.js";
import * as questions from "../screens/questions/lib.js";
import * as email from "../screens/email-review/lib.js";

const shape = (name) => JSON.parse(readFileSync(new URL(`../shapes/${name}.json`, import.meta.url), "utf8"));

test("the Tasks panel groups the saved board: shape task-session-board", () => {
  const board = shape("task-session-board");
  const { groups, backlog } = tasks.view(board, {}, "", "2030-01-01");
  const names = Object.fromEntries(groups.map((g) => [g.name, g.tasks.map((t) => t.id)]));
  assert.deepEqual(names.Doing, ["t9102"]);
  assert.ok(names.Today?.includes("t9101"), "a task due before today lands in Today");
  assert.equal(backlog, board.columns.backlog.length);
  for (const t of groups.flatMap((g) => g.tasks)) assert.ok(tasks.meta(t, "2030-01-01") !== undefined);
});

test("the project rows read the saved list: shape task-session-projects", () => {
  const data = shape("task-session-projects");
  for (const row of data.rows) {
    assert.ok(tasks.rowArea(row));
    assert.ok(tasks.rowButton(row), `row ${row.id ?? row.name} has a button`);
  }
  assert.match(tasks.idle(data.idle_one_offs), /\d/);
});

test("the Questions cards read the saved questions: shape task-session-questions", () => {
  const list = shape("task-session-questions");
  assert.deepEqual(questions.answers(list.find((q) => q.kind === "choose")).map((a) => a[0]), ["red", "blue"]);
  assert.deepEqual(questions.answers(list.find((q) => q.kind === "yesno")).map((a) => a[1]), ["yes", "no"]);
  for (const q of list) assert.ok(questions.where(q));
});

test("the Email panel reads the saved Review: shape dashboard-review-email", () => {
  const all = email.flatten(shape("dashboard-review-email"));
  const cards = email.build(all);
  assert.equal(cards.length, 2, "the dated email and its original share a card; the two receipts share one");
  const dated = cards.find((c) => c.items.some((i) => i.group === "dated"));
  assert.equal(dated.items.length, 2);
  for (const c of cards) {
    assert.ok(email.primaryLabel(c), "every card has a button");
    assert.ok(email.chips(c) !== undefined);
  }
  assert.deepEqual(email.unsub(cards.find((c) => c.items[0].addr === "orders@hardware.example")), { id: "m1" });
});

test("the Label button and the rule preview read the saved answers: shapes dashboard-labels, dashboard-rules-from-sender", () => {
  const labels = shape("dashboard-labels");
  assert.ok(labels.labels.includes(labels.on[0]), "the labels on the emails are among Jordy's labels");
  const from = shape("dashboard-rules-from-sender");
  assert.equal(email.matching(from.titles, "sender", "").length, from.titles.length);
  assert.equal(email.matching(from.titles, "subject", "other").length, 1);
});

