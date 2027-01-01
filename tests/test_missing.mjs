// What only the old panels did, now in Overview: family requests, the task buttons, a session stopped at a question.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { filled } from "./fill.mjs";
import { open } from "./mail_harness.mjs";
import { ITEMS, answer } from "./mail_fixture.mjs";
import { both, cards, makeBoard, said, status, topics } from "./needs_fixture.mjs";

const idle = { ...status, queue: null, task: null, lines: [], last: [] };

/** A made-up board and cards with a family request (t1002), a task with a session (t1003, doing) and a fresh one (t1007). */
function made() {
  const board = makeBoard(12);
  const task = (id) => Object.values(board.columns).flat().find((t) => t.id === id);
  Object.assign(task("t1002"), { title: "Fix the gate", request: "Pip", due: null, actions: ["start", "alone"] });
  Object.assign(task("t1004"), { description: "Look at two.\nLeft off: the second lens\nContinue: mac 11111111-2222-3333-4444-555555555555 /x", actions: ["go"] });
  Object.assign(task("t1007"), { description: "", actions: ["start", "alone"], folder: "areas/home/garden", note: null, due: null });
  const item = (id, more) => ({ id: `t:${id}`, kind: "task", project: null, group: "needs", needs: true, waits_for_reply: false, title: task(id).title, text: null,
    actions: ["done", "discuss", "snooze", ...task(id).actions, "backlog"], task: id, due: null, deadline: null, thread: [], ...more });
  const items = [item("t1002", { request: "Pip" }), item("t1004", { actions: ["go", "pause"] }), item("t1007")];
  return { board, task, cards: { ...cards, items } };
}

const dataOf = (more = {}) => { const [m, b] = (({ cards, board }) => filled(cards, board))(made()); return { questions: [], queue: [], cards: m, board: b, failed: {}, stopped: [], labelled: [], ...more }; };
const ids = (c) => c.map((x) => x.id);

test("a family request stands first under Needs you, with who asked and the panel's four buttons, and nothing else", () => {
  const data = dataOf();
  const { groups } = lib.oneList(data);
  assert.deepEqual(groups.slice(0, 2), [{ sect: "From the family", n: 1 }, lib.listRow(lib.needs(data).find((l) => l.id === "c:t:t1002"))]);
  assert.equal(groups[1].row.right, "From Pip");
  assert.equal(groups.filter((g) => g.row?.id === "c:t:t1002").length, 1);
  const REQUEST = ["do-it", "not-now", "done", "cant"]; // what `task-session request` takes, as the old Tasks panel sent it
  assert.deepEqual(lib.REQUEST.map(([a]) => a), REQUEST);
  for (const pick of ["c:t:t1002", "b:t1002"]) { // under Needs you, and under All tasks
    const c = lib.card(data, pick, null);
    assert.equal(c.text, "From Pip");
    assert.deepEqual(c.answers.map((a) => a.label), ["Do it", "Not now", "Done", "Can't"]);
    assert.deepEqual(c.standard, []); // no Done that only ticks it, no Move to backlog
    assert.ok(!c.words && !c.taskCard);
    for (const [i, action] of REQUEST.entries()) assert.deepEqual(lib.command("request", c, c.answers[i].value), ["request", "t1002", action]);
    assert.equal(lib.command("request", c, "delete"), null);
  }
});

test("each picked button runs the old panel's command with its words", () => {
  const data = dataOf();
  for (const prefix of ["c:t:", "b:"]) {
    const card = (id) => lib.card(data, prefix + id, null);
    const rows = (id) => { const r = card(id).rows; return [ids(r.show), ids(r.more)]; };
    assert.deepEqual(rows("t1007"), [["done", "alone", "snooze", "start"], ["backlog", "wait", "due", "context", "desk", "unattended", "discuss", "store"]]);
    assert.deepEqual(rows("t1004"), [["done", "snooze", "go", "pause"], ["wait", "due", "context", "discuss", "store"]]); // A session is on it: no Run unattended
    const c = card("t1007"), args = (a) => lib.command(a, c, "-");
    assert.deepEqual(args("unattended"), ["unattended", "t1007"]); // tasks/main.js: act(task, …, ["unattended", id])
    assert.deepEqual(args("desk"), ["start", "t1007"]); // its Start
    assert.deepEqual(args("pause"), ["pause", "t1007"]);
    assert.deepEqual(lib.command("wait", c, "2027-01-02"), ["waiting", "t1007", "2027-01-02"]);
    assert.equal(c.where, "Project notes: areas/home/garden");
  }
});

test("Pause and Left off go by the panel's rules", () => {
  const data = dataOf();
  const t = data.board.columns.doing.find((x) => x.id === "t1004");
  assert.ok(t, "made up as being done");
  assert.equal(lib.card(data, "b:t1004", null).left, ""); // being done: the panel shows no "Left off"
  const paused = dataOf();
  const p = paused.board.columns.doing.find((x) => x.id === "t1004");
  paused.board.columns.doing = paused.board.columns.doing.filter((x) => x !== p);
  paused.board.columns.todo.push(p);
  const c = lib.card(paused, "c:t:t1004", null);
  assert.equal(c.left, "the second lens"); // the last "Left off:" line of its description
  assert.ok(!lib.card({ ...paused, board: filled({ ...paused.board, columns: { todo: [{ ...p, buttons: undefined }] } })[0] }, "b:t1004", null).rows.show.some((s) => s.id === "pause"));
});

const live = (address, more) => ({ address, state: "live", status: "blocked", name: "photo helper", labels: { project: "garden" }, ...more });

test("a session stopped at a question is one line, a worker's too, and only while it is stopped", () => {
  const list = [live("a1"), live("a2", { name: null, title: "✳ Sort the soup", labels: { dispatched: "1", project: "none" } }),
    live("a3", { status: "working" }), live("a4", { state: "exited" })];
  const data = dataOf({ stopped: lib.stoppedSessions(list) });
  const lines = lib.needs(data).filter((l) => l.kind === "stopped");
  assert.deepEqual(lines.map((l) => l.title), ["Session “photo helper” waits for you", "Session “Sort the soup” waits for you"]);
  assert.equal(lib.counts(data).needs, lib.needs(dataOf()).length + 2);
  assert.equal(lib.oneList(data).ids.filter((i) => i === "w:a1").length, 1);
  assert.deepEqual([...lib.needsByLine(data, topics).entries()].flatMap(([k, v]) => v.filter((l) => l.id.startsWith("w:")).map((l) => [k, l.id])), [["garden", "w:a1"], ["", "w:a2"]]);
  const c = lib.card(data, "w:a1", null);
  assert.deepEqual(c.standard.map((s) => s.label), ["Go to session"]);
  assert.equal(lib.card(dataOf(), "w:a1", null), null);
});

async function tab(extra = {}) {
  const m = made();
  const lists = { questions: [], queue: [], status: idle, mixes: [], cards: m.cards, board: m.board, messages: said.mine, mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics };
  globalThis.fetch = async (url) => ({ ok: true, status: 200, json: async () => answer(ITEMS), url });
  const p = await open(async (cmd, args) => {
    const got = args[0] === "messages" ? (cmd.endsWith("/gi") ? said.agents : said.mine) : lists[args[0]];
    return { code: 0, stdout: got === undefined ? "" : JSON.stringify(got), stderr: "" };
  }, "topics", extra);
  await p.settle();
  return p;
}
const press = async (p, id) => { assert.ok(p.ids().includes(id), `no ${id} in ${p.ids()}`); p.click(id); await p.settle(); };
const sent = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => ["request", "pause", "unattended", "start", "open", "waiting"].includes(a[0]));

test("on the tab: a request's button, and a task's buttons behind More", async () => {
  const p = await tab();
  assert.ok(!p.ids().includes("a-done") && !p.ids().includes("s-backlog") && !p.ids().includes("card-more"));
  await press(p, "a-r-do-it");
  await press(p, "row-c:t:t1007");
  assert.ok(p.ids().includes("a-done") && p.ids().includes("s-start") && p.ids().includes("s-alone") && p.ids().includes("s-snooze"));
  assert.ok(!p.ids().includes("s-unattended"));
  await press(p, "card-more");
  await press(p, "s-desk");
  await press(p, "s-unattended");
  await press(p, "s-store");
  assert.deepEqual(sent(), [["request", "t1002", "do-it"], ["start", "t1007"], ["unattended", "t1007"]]);
  await press(p, "s-wait");
  p.view.waitBox.set_value("2027-01-02");
  await press(p, "wait");
  assert.deepEqual(sent().at(-1), ["waiting", "t1007", "2027-01-02"]);
  assert.equal(p.view.waitBox.value(), "");
  assert.deepEqual(globalThis.fake.ran.find(([c]) => c === "open")[1], ["https://app.todoist.com/app/task/1007"]);
});

test("on the tab: a stopped session shows at the next look, goes once answered, and Go to session shows its window", async () => {
  const p = await tab();
  const watch = () => p.cx.sessions();
  assert.ok(!p.ids().includes("row-w:a1"));
  globalThis.fake.terminals = [live("a1")];
  watch();
  await p.settle();
  await press(p, "row-w:a1");
  await press(p, "s-go");
  assert.deepEqual(globalThis.fake.commands.slice(-2), [["terminal.keep", { terminal: "a1", place: "tab" }], ["agent.focus", { terminal: "a1" }]]);
  globalThis.fake.panes = [{ terminal: "a1", pane: "p1", tab: "t1" }]; // it has a pane now: only shown
  await press(p, "s-go");
  assert.deepEqual(globalThis.fake.commands.at(-1), ["agent.focus", { terminal: "a1" }]);
  assert.equal(globalThis.fake.commands.filter(([c]) => c === "terminal.keep").length, 1);
  globalThis.fake.terminals = [live("a1", { status: "working" })];
  watch();
  await p.settle();
  assert.ok(!p.ids().includes("row-w:a1"));
  assert.notEqual(p.view.pick, "w:a1"); // the card gives way to the next
});
