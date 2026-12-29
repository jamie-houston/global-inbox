// The card panel's reader, run on the saved `cards` example and a fuller made-up answer.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as cards from "../screens/task-cards/lib.js";

const saved = JSON.parse(readFileSync(new URL("../shapes/task-session-cards.json", import.meta.url), "utf8"));

const full = {
  front_desk: { id: "front-desk", name: "Front desk", needs: 3, unfiled: 1, chips: { question: 2, plan: 1 } },
  projects: [
    { id: "project:a", name: "Alpha", needs: 3, chips: { question: 2, plan: 1 }, last_line: "Done: a thing", group: "blocked",
      sessions: [{ id: "s1", title: "one", dot: "red", open: true, task: "t1" }, { id: "s2", title: "two", dot: "grey", open: false, task: null }] },
    { id: "project:b", name: "Beta", needs: 0, chips: {}, last_line: "", group: "history", sessions: [] },
  ],
  items: [
    { id: "q:1", kind: "question", project: "project:a", group: "needs", needs: true, title: "T", text: "Which?", key: "k1",
      ask: "choose", choices: ["red", "blue"], recommended: 1, actions: ["answer", "talk", "snooze", "go"], task: "t1" },
    { id: "q:2", kind: "plan", project: "project:a", group: "needs", needs: true, title: "Plan", text: "Ready", key: "k2",
      ask: "plan", choices: [], summary: ["x"], file: "40-card-panel", actions: ["approve", "change", "discuss", "snooze"] },
    { id: "t:9", kind: "task", project: null, group: "other", needs: false, title: "Loose", task: "t9", actions: ["done", "discuss", "snooze", "go", "backlog"] },
  ],
  groups: { blocked: ["project:a"], running: [], touched: [], history: ["project:b"] },
  tasks_as_of: null,
};

test("the panel lists the front desk, then each group's cards, and drops an empty History", () => {
  const m = cards.panel(full);
  assert.equal(m.front.needs, 3);
  assert.deepEqual(m.front.chips, ["2 questions", "1 plan"]);
  assert.deepEqual(m.groups.map((g) => [g.key, g.cards.map((c) => c.id)]),
    [["blocked", ["project:a"]], ["running", []], ["touched", []], ["history", ["project:b"]]]);
  assert.deepEqual(m.groups[0].cards[0].dots, ["red", "grey"]);
  const none = cards.panel({ ...full, groups: { ...full.groups, history: [] } });
  assert.ok(!none.groups.some((g) => g.key === "history"));
});

test("a card in a group the panel doesn't know shows under History", () => {
  const m = cards.panel({ ...full, groups: { ...full.groups, history: [], mystery: ["project:b"] } });
  assert.deepEqual(m.groups.find((g) => g.key === "history").cards.map((c) => c.id), ["project:b"]);
});

test("the dot colours are plain ANSI so green is green", () => {
  assert.deepEqual(cards.DOT, { green: "ansi2", red: "ansi1", yellow: "ansi3", grey: "dim" });
});

test("the saved example reads without a missing field", () => {
  const m = cards.panel(saved);
  assert.equal(m.front.id, "front-desk");
  assert.ok(cards.pane(saved, saved.projects[0].id));
  assert.ok(cards.pane(saved, "front-desk").groups.length);
});

test("the front desk pane lists every project's items; a project's pane only its own", () => {
  assert.equal(cards.pane(full, "front-desk").groups.flatMap((g) => g.items).length, 3);
  const a = cards.pane(full, "project:a");
  assert.deepEqual(a.groups.map((g) => g.key), ["needs"]);
  assert.equal(a.last, "Done: a thing");
  assert.equal(cards.pane(full, "project:none"), null);
});

test("each button maps to the command the old panels send", () => {
  const [q, plan, t] = full.items;
  assert.deepEqual(cards.command(plan, "approve"), ["answer", "k2", "Approved"]);
  assert.deepEqual(cards.command(q, "answer", "blue"), ["answer", "k1", "blue"]);
  assert.deepEqual(cards.command(q, "go"), ["continue", "t1"]);
  assert.deepEqual(cards.command(t, "done"), ["done", "t9"]);
  assert.deepEqual(cards.command(t, "backlog"), ["not-now", "t9"]); // the command that moves an undated task to the backlog
  assert.deepEqual(cards.choices(q), [["red", "red"], ["blue", "blue"]]);
  assert.deepEqual(cards.choices({ ask: "yesno" }), [["Yes", "yes"], ["No", "no"]]);
});

test("snooze maps every item to the one command, with its four lengths, and wake undoes it", () => {
  const [q, plan, t] = full.items;
  assert.deepEqual(cards.SNOOZES, [["1 hour", "hour"], ["Tomorrow", "day"], ["1 week", "week"], ["1 month", "month"]]);
  assert.deepEqual(cards.command(q, "snooze", "hour"), ["snooze", "q:1", "hour"]);
  assert.deepEqual(cards.command(plan, "snooze", "week"), ["snooze", "q:2", "week"]);
  assert.deepEqual(cards.command(t, "snooze", "day"), ["snooze", "t:9", "day"]); // the button says Tomorrow, the command is `day`
  assert.deepEqual(cards.command(t, "snooze", "month"), ["snooze", "t:9", "month"]);
  assert.equal(cards.command(t, "snooze"), null); // no length chosen: nothing runs
  assert.deepEqual(cards.command(t, "unsnooze"), ["unsnooze", "t:9"]);
});

test("typed words answer, change or discuss; with no words only Discuss sends", () => {
  const [q, plan, t] = full.items;
  assert.deepEqual(cards.command(q, "answer", "  my own answer "), ["answer", "k1", "my own answer"]);
  assert.deepEqual(cards.command(q, "talk", "why?"), ["talk", "k1", "why?"]);
  assert.deepEqual(cards.command(plan, "change", "shorter"), ["answer", "k2", "Change: shorter"]);
  assert.deepEqual(cards.command(plan, "discuss", "why?"), ["talk", "k2", "why?"]);
  for (const a of ["answer", "change"]) assert.equal(cards.command(q, a, "   "), null);
  for (const i of [q, plan]) for (const a of ["talk", "discuss"]) assert.deepEqual(cards.command(i, a, "   "), ["talk", i.key, ""]);
  assert.deepEqual(cards.command(t, "discuss"), ["talk-task", "t9", ""]);
  assert.ok(cards.takesAnswer(q) && cards.takesAnswer(plan) && !cards.takesAnswer(t));
  assert.deepEqual(cards.command(t, "discuss", "why?"), ["talk-task", "t9", "why?"]); // A task has no question key: its own session
});

test("a long answer is passed whole to the pane (the panel wraps it, nothing is clipped here)", () => {
  const long = "word ".repeat(400);
  const data = { ...full, items: [{ ...full.items[0], text: long }] };
  assert.equal(cards.pane(data, "project:a").groups[0].items[0].text, long);
});

test("hidden items are counted on the front desk, the card and its pane", () => {
  const data = { ...full, front_desk: { ...full.front_desk, snoozed: 2 },
    projects: [{ ...full.projects[0], snoozed: 1 }, full.projects[1]],
    snoozed: [{ id: "t:1", kind: "task", project: "project:a", title: "x", until: 1 }, { id: "t:2", kind: "task", project: null, title: "y", until: 1 }] };
  const m = cards.panel(data);
  assert.equal(m.front.snoozed, 2);
  assert.equal(m.groups[0].cards[0].snoozed, 1);
  assert.equal(cards.pane(data, "project:a").snoozed.length, 1);
  assert.equal(cards.pane(data, "front-desk").snoozed.length, 2);
});

test("every kind is one card: own answers, then words, then the same standard actions in the same order", () => {
  const [q, plan, t] = full.items;
  const labels = (item) => cards.cardRows(item).standard.map((r) => r.label);
  assert.deepEqual(labels(q), ["Discuss", "Snooze", "Go to session"]);
  assert.deepEqual(labels(plan), ["Discuss", "Snooze"]); // A plan has no session of its own
  assert.deepEqual(labels(t), ["Discuss", "Snooze", "Go to session", "Move to backlog"]);
  const order = ["Discuss", "Snooze", "Go to session", "Move to backlog"];
  for (const item of full.items) {
    const l = labels(item);
    assert.deepEqual(l, order.filter((x) => l.includes(x))); // never reordered
  }
  assert.deepEqual(cards.cardRows(q).answers.map((r) => r.label), ["red", "blue"]);
  assert.deepEqual(cards.cardRows(plan).answers.map((r) => r.label), ["Approve"]);
  assert.deepEqual(cards.cardRows(t).answers.map((r) => r.label), ["Done"]);
  assert.deepEqual(cards.cardRows({ ask: "todo", actions: ["answer", "talk", "snooze"], choices: [] }).answers.map((r) => r.label), ["It works"]);
  assert.deepEqual([q, plan, t].map((i) => Boolean(cards.cardRows(i).words)), [true, true, true]); // everything open can be discussed
  assert.deepEqual([q, plan, t].map((i) => cards.cardRows(i).words.send), [true, true, false]); // A typed answer only where one makes sense
  assert.equal(cards.cardRows(plan).words.change, true);
  assert.equal(cards.cardRows({ kind: "closed", actions: [] }).words, null); // A closed item has nothing to press
});
