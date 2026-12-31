// Words that were written on a topic, a project or a plan are found by the search and stand in Messages, and a press on them opens where they were
// written. Made-up data on the real panel. The phone's half is in page_check.mjs.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { filled } from "./fill.mjs";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, said, status, topics } from "./needs_fixture.mjs";

const Details = (await import("../screens/view-details/main.js")).default;
const at = (min) => new Date(Date.now() - min * 60000).toISOString();
const idle = { ...status, queue: null, task: null, lines: [], last: [] };
const COLOUR = "bandroom:colour";
const say = (id, text, reply, asked, more = {}) => ({ ...said.mine.messages[0], id, at: at(2), kind: "say", to: { name: "answering run", kind: "agent" }, text, about: "", key: null, task: null, project: "bandroom",
  state: "answered", says: "", session: null, came: { text: reply, at: at(1) }, asked, ...more });

async function tab({ word = "needs", ...herdr } = {}) {
  const glance = structuredClone(topics), bandroom = glance.projects[0];
  bandroom.quick = [{ id: "quick", text: "How many nails?", at: at(2), state: "done", why: "", reply: "Forty zinc ones.", reply_at: at(1), needs: "" }];
  const paint = bandroom.topics.find((t) => t.name === "paint");
  paint.page = { next: "", waits: "", answers: [], came: [], since: null, new: 0, new_at: null, asked: [], talk: [{ id: "wood", text: "Order the wood?", at: at(2), state: "done", why: "", reply: "Ten boards.", reply_at: at(1), needs: "" }] };
  const mine = { me: "jordy", finished: [], messages: [say("quick", "How many nails?", "Forty zinc ones.", { card: null, topic: null }), say("wood", "Order the wood?", "Ten boards.", { card: null, topic: "paint" }),
    say("plan", "Why this white?", "It is warmer.", { card: COLOUR, topic: "paint" }, { key: COLOUR }), say("old", "An older one?", "It went.", { card: null, topic: null })] };
  const now = { questions: [], queue: [], status: idle, cards, board: filled(makeBoard(12))[0], mail: { snoozed: {} }, show: [], "projects-at-a-glance": glance };
  const p = await open(async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "messages" ? JSON.stringify(cmd.endsWith("/gi") ? [] : mine) : args[0] in now ? JSON.stringify(now[args[0]]) : "" }), word, herdr);
  // some steps wait for a timer of a moment, which the made-up Herdr never runs by itself
  const settled = p.settle;
  p.settle = async () => { for (let i = 0; i < 6; i++) { for (const t of globalThis.fake.timers ?? []) if (t.ms <= 1) t.fire(); await new Promise(setImmediate); } for (const t of globalThis.fake.timers ?? []) if (t.ms <= 1) t.fire(); await settled(); };
  await p.settle();
  const find = async (words) => { p.view.searchBox.set_value(words); p.view.seek(p.cx); await p.settle(); };
  return { ...p, search: find };
}
const there = (p) => [p.view.word, p.view.topics.open, p.view.topics.proj, p.view.pick];

for (const narrow of [false, true]) test(`from the search each opens where it was written, and Back comes to the search with its words${narrow ? ", in the column too" : ""}`, async () => {
  for (const [id, words, open_, reply] of [["quick", "zinc", ["talk:quick", "bandroom"], "Forty zinc ones."], ["wood", "ten boards", ["paint"], "Ten boards."], ["plan", "warmer", ["paint"], null]]) {
    const p = await tab(narrow ? { props: { column: true } } : {});
    await p.search(words);
    assert.ok(p.ids().includes(`row-m:s:${id}`), `${id} is found by its reply`);
    p.click(`row-m:s:${id}`);
    await p.settle();
    const [word, topic, proj, pick] = there(p);
    assert.deepEqual([word, topic, ...(open_.length > 1 ? [proj] : [])], ["topics", ...open_], id);
    if (id === "plan") assert.equal(pick, `c:q:${COLOUR}`);
    if (reply) assert.ok(p.text().includes(reply), `${id}: the reply is on it`);
    if (narrow && id === "plan") p.click("back"); // one thing at a time: from the card to its topic first
    assert.match(p.text(), /‹ Search/);
    p.click(p.ids().includes("topics-back") ? "topics-back" : "back");
    await p.settle();
    assert.equal(p.view.sought, words);
    assert.ok(p.ids().includes(`row-m:s:${id}`), `${id}: back in the list`);
  }
});

test("from Messages too; Back comes to Messages", async () => {
  const p = await tab({ word: "messages" });
  p.click("row-m:s:wood");
  await p.settle();
  assert.deepEqual(there(p).slice(0, 2), ["topics", "paint"]);
  p.click(p.ids().includes("topics-back") ? "topics-back" : "back");
  await p.settle();
  assert.equal(p.view.word, "messages");
  assert.ok(p.ids().includes("row-m:s:wood"));
});

test("one that its project's page no longer shows opens as a message, with the reply", async () => {
  const p = await tab({ word: "messages" });
  p.click("row-m:s:old");
  await p.settle();
  assert.deepEqual([p.view.word, p.view.pick], ["messages", "m:s:old"]);
  assert.match(p.text(), /It went\./);
});

test("the search looks past Filter, and opens there as well", async () => {
  const p = await tab({ shared: { "needs-me.whose": { kind: "area", value: "family" }, "needs-me.view": { word: "needs" } } });
  await p.search("ten boards");
  p.click("row-m:s:wood");
  await p.settle();
  assert.deepEqual([p.view.topics.open, p.view.whose], ["paint", lib.ALL]);
});

test("with details in the main pane a topic opens in Details and the search stays as it is; a project opens in Overview", async () => {
  const p = await tab({ props: { column: true }, options: { details: "main" }, layout: { type: "row", children: [{ type: "block", id: "col", content: { mod: "task-list", props: { column: true } } }] }, spaces: [{ id: "s1", active: true, tabs: [{ id: "t1", active: true }] }] });
  await p.search("ten boards");
  p.click("row-m:s:wood");
  await p.settle();
  assert.equal(globalThis.fake.shared["needs-me.open"].topic, "paint");
  assert.equal(globalThis.fake.shared["needs-me.open"].unfold, "talks"); // so its reply is in sight there too
  assert.equal(p.view.sought, "ten boards");
  await p.search("zinc");
  p.click("row-m:s:quick");
  await p.settle();
  assert.equal(globalThis.fake.shared["needs-me.open"].topic, "talk:quick"); // its talk, as a topic's page: in Details
});

test("a link: a written line opens its topic, and a task opens once the tasks are read", async () => {
  const p = await tab();
  p.view.want("m:s:wood", p.cx);
  await p.settle();
  assert.equal(p.view.topics.open, "paint");
  const q = await tab(), board = q.view.last, task = lib.boardTasks(board.board).find((t) => t.source === "todoist");
  q.view.last = null;
  q.view.data = { ...q.view.data, board: null };
  q.view.wanted = { id: `b:${task.id}`, after: q.view.reads - 1 };
  q.view.arrive(q.view.reads, q.cx); // the cards are read, the tasks aren't yet
  assert.equal(q.view.linked, null);
  q.view.refreshBoard(q.cx);
  await q.settle();
  assert.equal(q.view.pick, `b:${task.id}`);
  q.click("card-more");
  assert.match(q.text(), /Open in Todoist/);
});
