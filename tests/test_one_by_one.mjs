// One card after another on the Mac (screens/task-list/row.js): a press on a view or a card starts a row, the answer waits for Undo while the next card is
// open, and it goes to the card it was typed under. The rules are the phone's (`row` in core/view.js; there: "row:" in page_check.mjs).
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { cards as made, makeBoard, questions, queue, said, status, topics } from "./needs_fixture.mjs";
import { PLANS } from "./plans_fixture.mjs";

const Details = (await import("../screens/view-details/main.js")).default;
const BLOCK = { type: "row", id: "root", children: [{ type: "block", id: "overview-left", content: { mod: "task-list", props: { column: true } } }] };
const SPACES = [{ id: "s1", name: "work", active: true, tabs: [{ id: "t1", name: "front desk", active: true }] }];
const AT_DETAILS = [{ ...SPACES[0], tabs: [{ id: "t1", name: "front desk" }, { id: "t5", name: "Details", active: true }] }];
const VIEWS = [{ name: "Waiting on me", status: "needs" }, { name: "Due today", due: "today" }, { name: "Plans to approve", status: "needs", step: "plan" }];
const ask = (n, more = {}) => ({ id: `q:bandroom:ask-${n}`, key: `bandroom:ask-${n}`, kind: "question", project: "project:bandroom", group: "needs", needs: true, title: `Ask ${n}`, text: `Ask ${n}?`,
  ask: "choose", choices: ["Yes", "No"], actions: ["answer", "discuss", "snooze"], thread: [], at: `2026-12-20T1${n}:00:00-06:00`, ...more });
const plan = (n) => ask(n, { kind: "plan", ask: "plan", record: `r-${n}`, title: `Plan ${n}`, text: `Plan ${n} is ready`, choices: [], actions: ["approve", "change", "discuss"], file: `0${n}-x`, summary: ["One"] });
const id = (n) => `c:q:bandroom:ask-${n}`;

/** `wide`: a tab with both sides; `main`: Details in the main pane; else the narrow column. `keep`: the shared state of a window that was shut. */
async function screen({ items = [1, 2, 3, 4].map((n) => ask(n)), way = "narrow", rail = false, keep } = {}) {
  const now = { questions: [], queue, status: { ...status, queue: null, task: null, lines: [], last: [] }, cards: { ...made, items }, board: makeBoard(0), mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics,
    buttons: { row: ["topics", "Waiting on me", "Plans to approve"] }, plan: { plan: PLANS[0].text, before: null } };
  const fails = {};
  const run = async (cmd, args) => (fails[args[0]] ? { code: 1, stdout: "", stderr: fails[args[0]] } : { code: 0, stderr: "",
    stdout: args[0] === "messages" ? JSON.stringify(cmd.endsWith("/gi") ? said.agents : said.mine) : args[0] in now ? JSON.stringify(now[args[0]]) : "" });
  const wide = way === "wide", p = await open(run, "topics", { ...(wide ? {} : { props: { column: true }, layout: BLOCK }), spaces: SPACES, options: { details: way === "main" ? "main" : "column" }, holding: true, timers: [], views: VIEWS,
    shared: keep ?? { "needs-me.view": { word: "topics", ...(rail && { rail: true }) } } });
  p.view.sized?.(wide ? 1400 : 380, p.cx);
  await p.settle();
  const s = { ...p, now, fails, way };
  s.view_ = (name) => p.ids().find((i) => new RegExp(`^view-${VIEWS.findIndex((v) => v.name === name)}$`).test(i));
  s.details = async () => { const d = p.beside(Details); globalThis.fake.panes = [{ mod: "view-details", pane: "p5", tab: "t5" }]; globalThis.fake.spaces = AT_DETAILS; await step(d); return d; };
  s.drop = (...n) => { now.cards = { ...now.cards, items: now.cards.items.filter((i) => !n.map((x) => id(x).slice(2)).includes(i.id)) }; };
  s.read = async () => { await new Promise((r) => setTimeout(r, 2)); p.view.refresh(p.cx); await calm(p); };
  return s;
}
const calm = async (p) => { for (const t of globalThis.fake.timers.filter((t) => t.ms === 1)) t.fire(); await p.settle(); }; // what a draw put off to just after it
const step = async (p) => { p.text(); await calm(p); p.text(); await calm(p); };
const fire = async (p, ms = 10000) => { for (const t of globalThis.fake.timers.filter((t) => t.ms === ms)) t.fire(); await calm(p); };
const sent = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => ["answer", "talk", "snooze"].includes(a[0]));
const press = (p, what) => { p.view.movedAt = 0; p.click(what); };
const yes = (p) => press(p, "a-c-Yes");
const openView = async (p, name = "Waiting on me") => { p.click("project-all"); press(p, p.view_(name)); await calm(p); };

test("a view opens its first card at once, and an answer the next one: narrow, wide, and in Details", async () => {
  for (const way of ["narrow", "wide", "main"]) {
    const p = await screen({ way });
    if (way === "wide") press(p, p.view_("Waiting on me")); else await openView(p);
    const q = way === "main" ? await p.details() : p;
    assert.equal(q.view.pick, id(1), way);
    assert.match(q.text(), /1 of 4/);
    yes(q);
    assert.equal(q.view.pick, id(2), way);
    assert.match(q.text(), /You answered “Yes” · Ask 1/);
    assert.deepEqual(sent(), [], "it waits for Undo");
    await fire(q);
    assert.deepEqual(sent().map((a) => a.at(-1)), ["Yes"]);
    assert.ok(sent()[0].join().includes("ask-1"));
  }
});

test("a plan is two presses: the view, and Approve", async () => {
  const p = await screen({ items: [ask(1), plan(2), plan(3)] });
  await openView(p, "Plans to approve");
  await calm(p);
  assert.equal(p.view.pick, id(2));
  press(p, p.ids().find((i) => /^plan-approve/.test(i)));
  assert.equal(p.view.pick, id(3));
  await fire(p);
  assert.deepEqual(sent(), [["answer", "r-2", "Approved"]].map((a) => [a[0], sent()[0][1], a[2]]));
  assert.match(sent()[0][1], /2/);
});

test("a second press that turns the view off, and a view of what is due, open nothing in the narrow list", async () => {
  const p = await screen();
  await openView(p);
  press(p, "back");
  press(p, p.view_("Waiting on me"));
  assert.equal(p.view.pick, null);
  press(p, p.view_("Due today"));
  assert.equal(p.view.pick, null);
});

test("an answer goes to the card it was typed under, also when the next one comes up at that moment", async () => {
  const p = await screen();
  await openView(p);
  p.view.inputs.get(id(1)).set_value("under one");
  press(p, "feedback");
  assert.equal(p.view.pick, id(2));
  p.click("a-c-Yes"); // the second half of a double-click
  assert.equal(p.view.pick, id(2));
  p.view.inputs.get(id(2)).set_value("under two");
  press(p, "feedback"); // the first one goes out now
  await calm(p);
  assert.deepEqual(sent().map((a) => a.slice(-2).join(" ")).map((x) => /ask-1.*under one/.test(x)), [true]);
  await fire(p);
  assert.equal(sent().length, 2, "each once");
  assert.match(sent()[1].join(" "), /ask-2.*under two/);
});

test("Undo sends nothing and brings the card back with its words, after an answer, Put off and feedback", async () => {
  for (const what of ["a-c-Yes", "z-day", "feedback"]) {
    const p = await screen();
    await openView(p);
    p.view.inputs.get(id(1)).set_value("my words");
    if (what === "z-day") press(p, "s-snooze");
    press(p, what);
    assert.equal(p.view.pick, id(2), what);
    press(p, "row-undo");
    assert.equal(p.view.pick, id(1), what);
    assert.equal(p.view.inputs.get(id(1)).value(), "my words");
    await fire(p);
    await fire(p, 4000);
    assert.deepEqual(sent(), [], what);
    assert.match(p.text(), /1 of 4/);
    yes(p);
    assert.equal(p.view.pick, id(2), "and it can be answered again");
  }
});

test("a card that was answered, put off or answered elsewhere doesn't come back; an old reading brings none either", async () => {
  const p = await screen();
  await openView(p);
  yes(p);
  press(p, "s-snooze"); press(p, "z-day");
  assert.equal(p.view.pick, id(3));
  await fire(p); // both have run, and the list that was read still has them
  assert.equal(p.view.pick, id(3));
  p.drop(1, 2, 3);
  await p.read();
  assert.equal(p.view.pick, id(4), "answered on the phone: the next one");
  assert.match(p.text(), /4 of 4/);
  yes(p);
  assert.match(p.text(), /2 answered, 1 put off/);
  await fire(p);
  p.drop(4);
  await p.read();
  assert.match(p.text(), /2 answered, 1 put off/);
  press(p, "row-leave");
  assert.equal(p.view.pick, null);
  assert.ok(p.ids().includes("rows"));
});

test("a card answered elsewhere stays while there are words in its box; a list that wasn't read says of none that it is gone", async () => {
  const p = await screen();
  await openView(p);
  p.view.inputs.get(id(1)).set_value("half");
  await p.read();
  assert.equal(p.view.inputs.get(id(1)).value(), "half", "the list was read again");
  p.fails["projects-at-a-glance"] = "away";
  await p.read();
  assert.equal(p.view.pick, id(1));
  delete p.fails["projects-at-a-glance"];
  p.drop(1);
  await p.read();
  assert.equal(p.view.pick, id(1));
  assert.match(p.text(), /half/);
  press(p, "row-skip");
  assert.equal(p.view.pick, id(2));
});

test("one that wasn't saved is named on the next card, and opens again with its words", async () => {
  const p = await screen();
  await openView(p);
  p.fails.talk = "no room";
  p.view.inputs.get(id(1)).set_value("my words");
  press(p, "feedback");
  await fire(p);
  assert.equal(p.view.pick, id(2));
  assert.match(p.text(), /Not saved: Ask 1/);
  press(p, "row-open");
  assert.equal(p.view.pick, id(1));
  assert.equal(p.view.inputs.get(id(1)).value(), "my words");
});

test("Skip, Previous, the end, and through the skipped again", async () => {
  const p = await screen({ items: [ask(1), ask(2)] });
  await openView(p);
  press(p, "row-skip");
  press(p, "row-previous");
  assert.equal(p.view.pick, id(1));
  press(p, "row-skip");
  yes(p);
  assert.match(p.text(), /The end[^]*1 answered, 1 skipped/);
  press(p, "row-again");
  assert.equal(p.view.pick, id(1));
});

test("wide, the end opens no other card, also after the list is read again", async () => {
  const p = await screen({ way: "wide", items: [ask(1), ask(2)] });
  await openView(p);
  press(p, "row-skip");
  yes(p);
  await fire(p);
  p.drop(2);
  await p.read();
  assert.equal(p.view.pick, null);
  assert.match(p.text(), /1 answered, 1 skipped/);
  assert.ok(p.ids().includes("rows"), "the list is still there");
});

test("no private card is brought up by a row, and one that turns private isn't named", async () => {
  const p = await screen({ items: [ask(1, { private: true }), ask(2), ask(3)] });
  await openView(p);
  assert.equal(p.view.pick, id(2));
  assert.match(p.text(), /1 of 2/);
  yes(p);
  p.now.cards = { ...p.now.cards, items: p.now.cards.items.map((i) => ({ ...i, private: true })) };
  await p.read();
  assert.match(p.text(), /You answered “Yes” · A private card/);
  assert.doesNotMatch(p.find("row-strip") ? p.text().split("\n").filter((x) => x.startsWith("You answered")).join() : "", /Ask/);
});

test("a card pressed in a list begins there and those above it come last; also those behind \"N more\"; a link's card stands alone", async () => {
  const p = await screen({ items: Array.from({ length: 9 }, (_, n) => ask(n + 1)) });
  p.click("project-all");
  press(p, `row-${id(3)}`);
  assert.match(p.text(), /3 of 9|1 of 9/);
  assert.deepEqual(p.view.cardRow.kept.ids, [3, 4, 5, 6, 7, 8, 9, 1, 2].map(id));
  p.view.open(id(2), p.cx, true);
  assert.equal(p.view.cardRow.now, null);
  press(p, "a-c-Yes");
  assert.equal(p.view.pick, id(2), "its answer waits 4 s on the card itself");
  assert.ok(p.find("undo-answer"));
});

test("what is held goes out when the panel closes, and the row comes back with the window without a word of a card", async () => {
  const p = await screen();
  await openView(p);
  press(p, "row-skip");
  yes(p);
  const keep = structuredClone(globalThis.fake.shared);
  assert.doesNotMatch(JSON.stringify(keep["needs-me.view"].row), /Ask|Yes/);
  const shut = p.view.close(p.cx);
  await calm(p);
  await shut;
  await calm(p);
  assert.equal(sent().length, 1);
  const q = await screen({ keep, items: [1, 3, 4].map((n) => ask(n)) });
  assert.equal(q.view.pick, id(3));
  assert.deepEqual(q.view.cardRow.kept.skipped, [id(1)]);
});

test("a button at the left opens the first card, or the one that was open under it", async () => {
  const p = await screen({ way: "main", rail: true });
  const rail = (key) => { p.ids(); p.view.railMoved = 0; p.view.movedAt = 0; p.click(`rail-${key}`); };
  rail("view:Waiting on me");
  const d = await p.details();
  assert.equal(d.view.pick, id(1));
  press(d, "row-skip");
  yes(d);
  assert.equal(d.view.pick, id(3));
  rail("topics");
  p.view.keptOpen["view:Waiting on me"] = { pick: id(4) };
  rail("view:Waiting on me");
  await step(d);
  assert.equal(d.view.pick, id(4));
  for (const n of [1, 3]) { press(d, "row-skip"); assert.equal(d.view.pick, id(n), "never the one that is on its way"); }
  press(d, "row-skip");
  assert.match(d.text(), /The end/);
});

test("closing the panel waits until what was held has begun, in a row and by itself", async () => {
  for (const alone of [false, true]) {
    const p = await screen();
    await openView(p);
    if (alone) p.view.open(id(1), p.cx, true);
    yes(p);
    let shut = false;
    p.view.close(p.cx).then(() => { shut = true; });
    await new Promise(setImmediate);
    assert.equal(shut, false, "Herdr stops what has not begun once this ends");
    await calm(p);
    await new Promise(setImmediate);
    assert.equal(shut, true);
    assert.equal(sent().length, 1);
  }
});

test("feedback that never went out, as the window was killed, doesn't count as asked: the card is back with its words", async () => {
  const p = await screen();
  await openView(p);
  p.view.inputs.get(id(1)).set_value("my words");
  press(p, "feedback");
  const q = await screen({ keep: structuredClone(globalThis.fake.shared) });
  for (const n of [2, 3, 4]) { assert.equal(q.view.pick, id(n)); press(q, "row-skip"); }
  assert.equal(q.view.pick, id(1));
  assert.equal(q.view.inputs.get(id(1)).value(), "my words");
});

test("feedback that wasn't saved is no longer counted as asked once its card is opened again", async () => {
  const p = await screen({ items: [ask(1), ask(2)] });
  await openView(p);
  p.fails.talk = "no room";
  p.view.inputs.get(id(1)).set_value("my words");
  press(p, "feedback");
  await fire(p);
  press(p, "row-open");
  p.view.inputs.get(id(1)).set_value("");
  await p.read();
  assert.equal(p.view.pick, id(1), "the card that was just opened stays");
  press(p, "row-skip"); press(p, "row-skip");
  assert.match(p.text(), /The end[^]*2 skipped/);
  assert.doesNotMatch(p.text(), /asked about/);
});

test("an answer that wasn't saved as the card was answered on the phone: said, and the line can be put away; typed words are shown first", async () => {
  for (const words of ["", "my words"]) {
    const p = await screen();
    await openView(p);
    p.fails.answer = p.fails.talk = "it is answered already";
    if (words) p.view.inputs.get(id(1)).set_value(words);
    press(p, words ? "feedback" : "a-c-Yes");
    p.drop(1);
    await fire(p);
    await p.read();
    assert.match(p.text(), /Not saved: Ask 1/);
    if (words) { press(p, "row-open"); assert.match(p.text(), /my words/); } else press(p, "row-ok");
    assert.doesNotMatch(p.text(), /Not saved/);
  }
});

test("Enter held down in a box sends nothing of the next card", async () => {
  const p = await screen();
  await openView(p);
  p.view.inputs.get(id(1)).set_value("under one");
  p.view.inputs.get(id(2)).set_value("half typed");
  p.view.movedAt = 0;
  p.view.inputs.get(id(1)).fire("submit", p.cx);
  assert.equal(p.view.pick, id(2));
  p.view.movedAt = 0; // more than half a second later
  p.view.inputs.get(id(1)).fire("submit", p.cx);
  assert.equal(p.view.pick, id(2));
  await fire(p);
  assert.equal(sent().length, 1);
});

test("an answer's line on top goes by itself: a press just then, aimed at what stood there, isn't taken", async () => {
  const p = await screen();
  await openView(p);
  yes(p);
  p.view.movedAt = 0;
  await fire(p);
  p.click("a-c-No");
  assert.equal(p.view.pick, id(2));
});

test("a view with nothing left to open doesn't show the end of the row before", async () => {
  const p = await screen({ items: [ask(1), ask(2)] });
  await openView(p);
  yes(p); yes(p);
  await fire(p);
  p.drop(1, 2);
  await p.read();
  assert.match(p.text(), /2 answered/);
  p.click("row-leave");
  press(p, p.view_("Waiting on me"));
  press(p, p.view_("Waiting on me"));
  assert.doesNotMatch(p.text(), /2 answered/);
});

test("Undo from a topic's page beside the list shows the card again", async () => {
  for (const way of ["narrow", "wide"]) {
    const p = await screen({ way });
    if (way === "wide") press(p, p.view_("Waiting on me")); else await openView(p);
    yes(p);
    p.view.topics.show("next-one", p.cx, "project:bandroom");
    await calm(p);
    press(p, "row-undo");
    assert.match(p.text(), /Ask 1\?/, way);
  }
});

test("Undo from Messages, or from a topic's page in Details, shows the card again", async () => {
  const p = await screen();
  await openView(p);
  yes(p);
  p.view.choose("messages", p.cx);
  press(p, "row-undo");
  assert.match(p.text(), /Ask 1\?/);
  const q = await screen({ way: "main" });
  await openView(q);
  const d = await q.details();
  yes(d);
  d.view.topics.open = "next-one";
  press(d, "row-undo");
  assert.equal(d.view.topics.open, null);
  assert.equal(d.view.pick, id(1));
  await fire(d);
  assert.deepEqual(sent(), []);
});

test("Undo pressed at the moment the answer goes out does nothing, and the open card stays", async () => {
  const p = await screen();
  await openView(p);
  yes(p);
  const undo = p.find("row-undo");
  await fire(p);
  undo.click({ click_count: 1 }, p.cx);
  assert.equal(p.view.pick, id(2));
  assert.equal(sent().length, 1);
});

test("a card that is on its way is not in a row begun meanwhile", async () => {
  const p = await screen();
  await openView(p);
  yes(p);
  p.click("back");
  press(p, `row-${id(3)}`);
  assert.deepEqual(p.view.cardRow.kept.ids, [3, 4, 2].map(id));
  assert.match(p.text(), /1 of 3/);
});

test("Undo on a plan keeps what was picked and noted", async () => {
  const p = await screen({ items: [plan(1), plan(2)] });
  await openView(p, "Plans to approve");
  await calm(p);
  p.view.plans.state(id(1)).picks.Colour = "Red";
  press(p, p.ids().find((i) => /^plan-approve/.test(i)));
  assert.equal(p.view.pick, id(2));
  press(p, "row-undo");
  assert.equal(p.view.pick, id(1));
  assert.deepEqual(p.view.plans.state(id(1)).picks, { Colour: "Red" });
  await fire(p);
  assert.deepEqual(sent(), []);
});
