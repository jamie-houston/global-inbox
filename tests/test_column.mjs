// Overview as the column at the left of the layout: one Overview, one thing at a time when narrow, and looked.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { open, PAGE } from "./mail_harness.mjs";
import { ITEMS, answer } from "./mail_fixture.mjs";
import { both, cards, makeBoard, said, status, topics } from "./needs_fixture.mjs";

const { handleLink } = await import("../screens/task-list/link.js");
const BLOCK = { type: "row", id: "root", children: [{ type: "row", id: "sheet", children: [{ type: "block", id: "overview-left", content: { mod: "task-list", props: { column: true } } }] }] };
const idle = { ...status, queue: null, task: null, lines: [], last: [] };
const COLUMN = { props: { column: true }, layout: BLOCK };

async function tab(herdr = COLUMN, word = "topics") {
  const lists = { questions: both.questions, queue: both.queue, status: idle, mixes: [], cards, board: makeBoard(12), messages: said.mine, mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics };
  globalThis.fetch = async (url) => ({ ok: true, status: 200, json: async () => answer(ITEMS), url });
  const p = await open(async (cmd, args) => {
    const got = args[0] === "messages" ? (cmd.endsWith("/gi") ? said.agents : said.mine) : lists[args[0]];
    return { code: 0, stdout: got === undefined ? "" : JSON.stringify(got), stderr: "" };
  }, word, herdr);
  await p.settle();
  const again = async () => { p.view.refresh(p.cx); await p.settle(); };
  return { ...p, lists, again };
}
const has = (p, id) => p.ids().includes(id);

test("the column is found in the layout by the mod it holds", () => {
  assert.equal(lib.columnOf(BLOCK), "overview-left");
  assert.equal(lib.columnOf({ type: "row", children: [{ type: "block", id: "cards-left", content: { mod: "task-cards" } }] }), null);
  assert.equal(lib.columnOf(null), null);
  assert.equal(lib.columnOf({ type: "block", id: "x", content: { mod: "task-list" } }), null); // one that doesn't say it is the column
});

test("one Overview: the column closes a tab of it; a tab just opened shows the column and goes; without the block it stays", async () => {
  const panes = [{ mod: "task-list", pane: "p7", tab: "t1" }, { mod: "tasks", pane: "p8", tab: "t2" }];
  await tab({ ...COLUMN, panes });
  assert.deepEqual(globalThis.fake.commands, [["pane.close", { pane: "p7" }]]);
  const t = await tab({ layout: BLOCK, panes });
  assert.deepEqual(globalThis.fake.commands, [["layout.show", { id: "overview-left" }]]); // it isn't listed yet while it starts
  for (const timer of globalThis.fake.timers) timer.fire();
  assert.deepEqual(globalThis.fake.commands.at(-1), ["pane.close", { pane: "p7" }]);
  assert.equal(globalThis.fake.ran.length, 0); // it reads nothing and runs no presses
  assert.deepEqual(t.ids(), []); // and draws nothing
  const plain = await tab({ panes });
  assert.ok(globalThis.fake.commands.every(([c]) => c !== "pane.close"));
  assert.ok(has(plain, "w-topics"));
});

test("a card's link shows the column and opens no tab", async () => {
  globalThis.fake = { panes: [{ mod: "task-list", tab: "t1" }], shared: {}, commands: [], layout: BLOCK, files: { "/h/.config/gi/settings.json": JSON.stringify({ page: PAGE }) } };
  assert.equal(await handleLink({ link: { raw: `${PAGE}/#demo:paint` } }), "handled");
  assert.deepEqual(globalThis.fake.commands, [["layout.show", { id: "overview-left" }]]);
  assert.equal(globalThis.fake.shared[lib.LINK].opened, false);
});

test("in the column one thing shows: the projects, a project, a card; Back goes a step back", async () => {
  const p = await tab();
  assert.equal(p.view.pick, null); // nothing opens by itself
  assert.ok(has(p, "project-all") && !has(p, "right") && !has(p, "back"));
  assert.ok(!has(p, "session")); // A column has no tab to go back from
  p.click("project-all");
  assert.ok(has(p, "right") && !has(p, "projects") && has(p, "back"));
  assert.equal(p.view.pick, null);
  const line = p.ids().find((i) => i.startsWith("row-c:q:"));
  p.click(line);
  assert.equal(p.view.pick, line.slice(4));
  assert.ok(has(p, "card") && has(p, "back") && !has(p, "rows"));
  assert.ok(has(p, "w-topics") && has(p, "w-mail")); // both numbers stay in sight
  p.click("back");
  assert.equal(p.view.pick, null);
  assert.ok(has(p, "rows") && !has(p, "card"));
  p.click("back");
  assert.ok(has(p, "projects") && !has(p, "right"));
});

test("a topic's Back goes to its project, whose own place in the list is kept", async () => {
  const p = await tab();
  p.click("project-bandroom");
  const page = p.view.topics.scroll;
  p.view.topics.show("paint", p.cx, "bandroom");
  assert.notEqual(p.view.topics.scroll, page);
  assert.ok(!has(p, "topics-back")); // the one Back stands on top, outside what scrolls
  p.click("back");
  assert.equal(p.view.topics.open, null);
  assert.equal(p.view.topics.proj, "bandroom");
  assert.equal(p.view.topics.scroll, page);
  p.click("w-topics");
  assert.ok(has(p, "projects"));
});

test("typed words are still there after Back; a card answered elsewhere gives the list back", async () => {
  const p = await tab();
  p.click("project-all");
  p.click("row-c:q:bandroom:colour");
  p.view.inputs.get("c:q:bandroom:colour").set_value("half an answer");
  p.click("back");
  p.click("row-c:q:bandroom:colour");
  assert.equal(p.view.inputs.get("c:q:bandroom:colour").value(), "half an answer");
  p.view.inputs.get("c:q:bandroom:colour").set_value("");
  p.view.cardRow.kept = null; // by itself: in a row the next card comes
  p.lists.cards = { ...cards, items: cards.items.filter((i) => i.id !== "q:bandroom:colour") };
  await p.again();
  assert.equal(p.view.pick, null);
  assert.ok(has(p, "rows"));
});

test("All tasks, Messages, Search and Mail: the list, or what is opened", async () => {
  const p = await tab();
  p.click("project-all");
  p.tasks();
  assert.ok(!has(p, "col-title") && !has(p, "col-when"));
  p.click("row-b:t1001");
  assert.ok(has(p, "card") && !has(p, "row-b:t1001"));
  p.click("back");
  assert.ok(has(p, "row-b:t1001"));

  p.click("w-messages");
  const message = p.ids().find((i) => i.startsWith("row-m:"));
  assert.ok(!has(p, "card"));
  p.click(message);
  assert.ok(has(p, "card") && !has(p, message));
  p.click("back");
  assert.ok(has(p, message));

  p.view.searchBox.set_value("sand");
  p.view.seek(p.cx);
  while (p.view.hits?.more) p.view.look(p.cx);
  assert.ok(has(p, "found") && !has(p, "card"));
  p.view.endSearch(p.cx);

  p.click("w-mail");
  await p.settle();
  assert.ok(has(p, "mail-rows") && !has(p, "mail-card"));
  p.click("mail-bank");
  assert.ok(has(p, "mail-card") && !has(p, "mail-rows"));
  p.click("back");
  assert.ok(has(p, "mail-rows") && !has(p, "mail-card"));
});

test("the measured width decides, at Herdr's zoom, in a tab too", async () => {
  const p = await tab({ settings: { zoom: 0.9 } });
  assert.equal(p.view.narrow, false);
  assert.ok(has(p, "projects") && has(p, "right"));
  p.view.sized(600, p.cx); // 667 of ours
  assert.equal(p.view.narrow, true);
  assert.ok(!(has(p, "projects") && has(p, "right")));
  p.view.sized(700, p.cx); // 778
  assert.equal(p.view.narrow, false);
});

test("a button counts as having looked, once a minute; opening a line doesn't", async () => {
  const p = await tab();
  p.click("project-all"); // A line
  p.click("row-c:q:bandroom:colour");
  assert.equal(globalThis.fake.looks ?? 0, 0);
  p.click("back");
  p.click("shape-filter");
  p.click("shape-filter");
  await p.settle();
  assert.equal(globalThis.fake.looks, 1);
  p.view.lookedAt -= 61000;
  p.click("shape-filter");
  await p.settle();
  assert.equal(globalThis.fake.looks, 2);
});

test("closing the shown Overview tab goes to the tab on its left first, where Jordy was", async () => {
  const spaces = [{ id: "s1", active: true, tabs: [{ id: "t1" }, { id: "t2" }, { id: "t3", active: true }, { id: "t4" }] }];
  const panes = [{ mod: "task-list", pane: "p3", tab: "t3" }];
  await tab({ layout: BLOCK, panes, spaces });
  for (const timer of globalThis.fake.timers) timer.fire();
  assert.deepEqual(globalThis.fake.commands.slice(-2), [["tab.select", { id: "t2" }], ["pane.close", { pane: "p3" }]]);
  await tab({ ...COLUMN, panes: [...panes, { mod: undefined, pane: "p9", tab: "t3" }], spaces }); // A shell beside it: the tab stays, so no move
  assert.deepEqual(globalThis.fake.commands, [["pane.close", { pane: "p3" }]]);
});

test("Enter in a project's box or a topic's box counts as looked", async () => {
  const p = await tab();
  p.click("project-bandroom");
  const enter = async (id) => {
    p.view.lookedAt = 0;
    p.view.inputs.get(id).set_value("made-up words");
    p.view.inputs.get(id).fire("submit", p.cx);
    await p.settle();
  };
  await enter("box:bandroom");
  assert.equal(globalThis.fake.looks, 1);
  p.view.topics.show("paint", p.cx, "bandroom");
  await enter("say:paint");
  assert.equal(globalThis.fake.looks, 2);
});

