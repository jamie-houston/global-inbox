// Every task inside Projects: All projects' table of tasks, the place and time line, More, and the left column's width.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { both, cards, makeBoard, said, status, topics } from "./needs_fixture.mjs";

const { WHATS } = globalThis.viewRules;
const idle = { ...status, queue: null, task: null, lines: [], last: [] };
const task = (id, n, more = {}) => ({ id, n, title: `Task ${id}`, source: "todoist", context: "computer", minutes: 60, priority: 4, due: null, deadline: null, area: "home", note: null,
  project: null, topics: [], description: "", fields: {}, recurring: false, step: false, actions: ["start", "alone"], ...more });
/** Two that fit "by phone, 20 min", one that doesn't, one with no place or time, and three that are due. */
const small = () => ({ columns: {
  todo: [task("fits", 0, { context: "phone", minutes: 10 }), task("long", 1, { context: "phone", minutes: 60 }), task("bare", 2, { context: null, minutes: null }),
    task("late", 3, { due: "2000-01-01" }), task("dead", 4, { deadline: "2000-01-01", context: null }), task("duefits", 5, { due: "2000-01-01", context: "phone", minutes: 10 }),
    task("later", 6, { due: "2999-01-01" })],
  backlog: [task("back", 7, { context: "phone", minutes: 10 })],
  done: [task("gone", 8, { due: "2000-01-01" })],
}, facets: { areas: ["home"], projects: [], topics: [], contexts: ["computer", "phone"] }, questions_total: 0, in_main: [] });
const narrow = { ...lib.PLAIN, filters: [["context", "phone"], ["minutes", 20]] };
const data = (board) => ({ questions: [], queue: [], cards: null, board, failed: {} });
const idsIn = (got) => got.groups.map((g) => [g.name, g.rows.map((r) => r.ref)]);

async function tab(word = "tasks", lists = {}) {
  const now = { questions: [], queue: [], status: idle, mixes: [], cards, board: makeBoard(12), messages: { me: "jordy", messages: [] }, mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics, ...lists };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" && cmd.endsWith("/gi") ? JSON.stringify(now.messages.agents ?? []) : args[0] === "messages" ? JSON.stringify(now.messages.mine ?? now.messages) : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" }), word);
  await p.settle();
  const rows = () => p.ids().filter((i) => i.startsWith("row-")).map((i) => i.slice(4));
  const ran = () => globalThis.fake.ran.map(([, a]) => a).filter(([name]) => !(name in now));
  return { ...p, now, rows, ran };
}

test("the words on top are Projects, Messages, Mail and Jobs; a view kept on Tasks opens All tasks, one on Needs you opens Needs me", async () => {
  assert.deepEqual(lib.WORDS.map(([, label]) => label), ["Projects", "Messages", "Mail", "Jobs"]);
  for (const [word, mode] of [["tasks", true], ["needs", false], ["topics", false]]) {
    const p = await tab(word);
    assert.deepEqual([p.view.word, p.view.allTasks], ["topics", mode], word);
  }
});

test("All projects has everything, and a view of tasks the table; the add box is under the table only; it is kept with the view", async () => {
  const p = await tab("topics");
  assert.match(p.text(), /^▸ All other tasks · \d+, /m);
  assert.equal(p.find("add"), undefined);
  p.click("shape-filter");
  p.click("drop-what");
  p.click(`choice-${WHATS.findIndex(([k]) => k === "task")}`);
  assert.ok(p.find("add") && p.find("col-when"));
  assert.equal(globalThis.fake.shared["needs-me.view"].mode, "tasks");
  p.click("project-bandroom");
  assert.equal(p.find("shape-filter"), undefined); // A project's page is all of it at once
  assert.equal(p.find("add"), undefined);
  p.click("project-all");
  assert.ok(p.find("col-when"));
  p.click("shape-back"); // Clear
  assert.deepEqual([p.view.allTasks, p.find("col-when")], [false, undefined]);
});

test("a task opens under its own line, over the full width; nothing opens by itself, and a second press shuts it", async () => {
  const p = await tab();
  assert.equal(p.find("card"), undefined);
  const before = p.rows();
  p.click("row-b:t1002");
  assert.deepEqual(p.rows(), before);
  const order = p.ids().filter((i) => i === "row-b:t1002" || i === "card");
  assert.deepEqual(order, ["row-b:t1002", "card"]);
  const card = p.find("card");
  assert.deepEqual(["max_w_" in card, "w_" in card], [false, false]);
  p.click("row-b:t1002");
  assert.deepEqual([p.find("card"), p.view.pick], [undefined, null]);
});

test("while the worker works its line stays in sight, with Stop", async () => {
  const p = await tab("tasks", { status });
  assert.ok(p.find("stop"));
});

test("narrowed by place and time: what fits, all that is due in a group of its own, and how many have no place or time", () => {
  const got = lib.taskList(data(small()), narrow);
  assert.deepEqual(idsIn(got), [["Due, whatever fits", ["late", "dead"]], ["To do", ["fits", "duefits"]], ["Backlog", ["back"]]]);
  assert.equal(got.unplaced, 1); // `bare`; `dead` is shown, and `gone` is done
  assert.equal(lib.unplacedWords(narrow, 1), "1 task has no place or time, so it isn't listed.");
  assert.equal(lib.unplacedWords({ filters: [["context", "home"]] }, 2), "2 tasks have no place, so they aren't listed.");
  assert.equal(lib.unplacedWords({ filters: [["minutes", 20]] }, 2), "2 tasks have no time, so they aren't listed.");
  const plain = lib.taskList(data(small()), lib.PLAIN);
  assert.deepEqual([plain.unplaced, plain.groups.map((g) => g.name)], [0, ["To do", "Backlog"]]);
});

test("the due group keeps the other filters, Whose and the closed ones out", () => {
  const b = small();
  b.columns.todo.push(task("work", 9, { due: "2000-01-01", area: "work" }));
  const d = data(b);
  const got = lib.taskList(d, narrow, { keep: (l) => l.area !== "work" && l.ref !== "late" });
  assert.deepEqual(idsIn(got)[0], ["Due, whatever fits", ["dead"]]);
  assert.deepEqual(idsIn(lib.taskList(d, { ...narrow, filters: [...narrow.filters, ["state", "backlog"]] })), [["Backlog", ["back"]]]);
});

test("a saved filter's tasks are the ones it showed before: the due ones stand apart and aren't in it", () => {
  const d = data(makeBoard(150));
  const view = { ...lib.PLAIN, filters: [["minutes", 15]] };
  const before = lib.taskGroups(d, view).flatMap((g) => g.rows.map((r) => r.id));
  const got = lib.taskList(d, view, { open: new Map([["all", 999]]) });
  assert.deepEqual(got.groups.filter((g) => g.name !== "Due, whatever fits").flatMap((g) => g.rows.map((r) => r.id)), before);
});

test("the list shows fifty lines and \"N more\", every group named; the open task shows wherever it stands", async () => {
  const b = small();
  b.columns.todo = Array.from({ length: 120 }, (_, i) => task(`n${i}`, i));
  const p = await tab("tasks", { board: b });
  const count = () => p.rows().filter((i) => i.startsWith("b:n")).length;
  assert.equal(count(), 50);
  assert.match(p.text(), /^71 more$/m); // the backlog's one too
  assert.match(p.text(), /^Backlog · 1$/m);
  p.click("more-all");
  assert.equal(count(), 100);
  p.view.unfolded.delete("all");
  p.view.open("b:n110", p.cx);
  assert.equal(count(), 51);
  assert.ok(p.find("card"));
});

test("a task has the same buttons on its project's page as in All tasks", async () => {
  const p = await tab("tasks");
  const buttons = () => { const out = []; const walk = (n) => { if (n?.id_) out.push(n.id_); for (const k of n?.kids ?? []) walk(k); }; walk(p.find("card")); return out; };
  p.click("row-b:t1003");
  const all = buttons();
  assert.ok(all.includes("a-done") && all.includes("s-snooze"));
  const of = lib.boardTasks(p.view.data.board).find((t) => t.id === "t1003");
  p.click(`project-${of.project ?? `area:${of.area}`}`);
  p.click(`fold-tasks:${of.project ?? `area:${of.area}`}`);
  p.click("row-b:t1003");
  assert.deepEqual(buttons(), all);
});

test("\"Show the task\" on a message opens it in All tasks", async () => {
  const p = await tab("messages", { messages: said, queue: both.queue });
  p.click("row-m:g:g2");
  p.click("s-task");
  assert.deepEqual([p.view.word, p.view.allTasks, p.view.pick], ["topics", true, "t:t4"]);
});

test("at the left the lines fill the column: its width is on a box round the list, and each line takes all of it", async () => {
  const p = await tab("topics");
  const list = p.find("projects");
  assert.deepEqual(["w_" in list, "min_w_" in list, "max_w_" in list], [false, false, false]);
  const box = p.find("left");
  assert.deepEqual([box.w_, box.min_w_, box.max_w_], ["33%", 280, 480]);
  for (const id of ["project-all", "project-bandroom", "project-area:home"]) assert.ok("w_full_" in p.find(id), id);
});

test("opening a task asks for its card and then its line, so both come into sight", async () => {
  const p = await tab();
  const later = [];
  p.cx.timer.after = (ms, f) => { if (ms === 50) later.push(f); return { cancel() {} }; };
  p.click("row-b:t1002");
  const at = () => { const list = p.find("rows").kids; return list.findIndex((k) => k?.id_ === "card"); };
  globalThis.fake.scrolled = [];
  p.view.reveal = p.view.pick;
  const i = at(); // drawing it brings the card in
  later.splice(0).forEach((f) => f(p.cx));
  assert.deepEqual(globalThis.fake.scrolled.slice(0, 2), [i, i - 1]);
});

// The two halves are one list to Herdr, which keeps where it was scrolled to: opened half way down, a plan's "Approve all" could be
// pressed with its text out of sight, and what is due could be above the window (review, find 1).
test("everything, the table of tasks and a new filter each start the list at its top", async () => {
  const p = await tab("topics");
  const asked = (does) => { globalThis.fake.scrolled = []; does(); return globalThis.fake.scrolled[0]; };
  assert.equal(asked(p.tasks), 0, "All tasks");
  assert.equal(asked(() => p.click("shape-back")), 0, "everything");
  p.tasks();
  assert.equal(asked(() => p.view.views.put({ ...p.view.views.shape, place: "phone" }, p.cx)), 0, "a new filter");
});

