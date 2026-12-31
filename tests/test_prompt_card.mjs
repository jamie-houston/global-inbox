// A session's prompt as a card in Overview: what it shows, when its buttons are there, and what a press runs. A stand-in answers `task-session prompt`.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { cards as made, makeBoard, status, topics } from "./needs_fixture.mjs";

const Details = (await import("../screens/view-details/main.js")).default;
const BIRD = "zebrafinch", WIN = 5000;
const term = (address, msg = "m", more = {}) => ({ address, state: "live", status: "blocked", name: `bench ${address}`, labels: { project: "garden" }, turn: 1, report: { msg }, ...more });
const answer = (label, value, main) => ({ id: "answer", label, value, mac: true, ...(main && { main }) });
const go = { id: "go", label: "Go to session", mac: true }, send = { id: "feedback", label: "Send feedback", mac: true };
const choice = (is = "c1") => ({ kind: "choice", is, title: `Which ${BIRD} goes on top?`, text: "", buttons: { show: [answer("The table", "1", true), answer("The hands", "2"), { box: "Or type an answer" }, send, go], more: [] } });
const permission = (is = "p1") => ({ kind: "permission", is, title: "Do you want to proceed?", text: `make ${BIRD}\n  --all \`x\``,
  buttons: { show: [answer("Yes, this once", "1"), answer("No", "3"), { box: "No, and say what to do instead" }, send, go], more: [] } });
const unread = (is = "u1") => ({ kind: "unread", is, title: "", text: "", buttons: { show: [go], more: [] } });

/** `asks`: address -> what is read there. `wide`: a tab with both sides. */
async function screen(asks, { wide = false, items = [], tab = "Overview", refuse = "", view } = {}) {
  const now = { questions: [], queue: [], status: { ...status, queue: null, task: null, lines: [], last: [] }, cards: { ...made, items }, board: makeBoard(0), mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics };
  const s = { asks, sent: [], reads: 0, refuse };
  const run = async (cmd, args) => {
    if (args[0] === "prompt" && args.length === 2) { s.reads++; return { code: 0, stderr: "", stdout: JSON.stringify(s.asks[args[1]] ?? null) }; }
    if (args[0] === "prompt") { s.sent.push(args); return { code: s.refuse ? 1 : 0, stderr: s.refuse, stdout: "" }; }
    return { code: 0, stderr: "", stdout: args[0] === "messages" ? "[]" : args[0] in now ? JSON.stringify(now[args[0]]) : "" };
  };
  const p = await open(run, "topics", { holding: true, terminals: Object.keys(asks).map((a) => term(a)), panes: [{ mod: "task-list", pane: "p1", tab: "t1", name: "Overview" }],
    spaces: [{ id: "s1", name: "work", active: true, tabs: [{ id: "t1", name: tab, active: true }] }], ...(view && { shared: { "needs-me.view": view } }) });
  p.view.sized?.(wide ? 1400 : 380, p.cx);
  await p.settle();
  Object.assign(s, p);
  s.watch = async () => { p.view.watchSessions(p.cx); await p.settle(); await p.settle(); };
  s.fire = async (ms) => { for (const t of globalThis.fake.timers.filter((t) => t.ms === ms || t.ms === 1)) t.fire(); await p.settle(); };
  s.later = () => { p.view.movedAt = 0; };
  s.has = (id) => p.ids().includes(id);
  await s.watch();
  return s;
}
const YES = "a-c-Yes, this once";

test("a choice: its question, its answers and the box; the press waits for Undo and names the very prompt", async () => {
  const p = await screen({ a1: choice() });
  p.view.open("w:a1", p.cx);
  assert.match(p.text(), /Which zebrafinch goes on top/);
  p.later();
  p.click("a-c-The hands");
  assert.deepEqual(p.sent, []);
  assert.ok(p.has("undo-answer"));
  await p.fire(4000);
  assert.deepEqual(p.sent, [["prompt", "a1", "--is", "c1", "--pick", "2"]]);
});

test("Undo presses nothing", async () => {
  const p = await screen({ a1: choice() });
  p.view.open("w:a1", p.cx);
  p.later();
  p.click("a-c-The hands");
  p.click("undo-answer");
  await p.fire(4000);
  assert.deepEqual(p.sent, []);
});

test("a permission: the whole command as it stands, Yes this once, No, and none of it blue", async () => {
  const p = await screen({ a1: permission() });
  p.view.open("w:a1", p.cx);
  assert.ok(p.text().includes("make zebrafinch\n  --all `x`"));
  assert.match(p.text(), /only in its own window/);
  assert.ok(p.has(YES) && p.has("a-c-No"));
  assert.ok(!lib.card(p.view.data, "w:a1", null).answers.some((a) => a.strong));
  p.later();
  p.click(YES);
  await p.fire(4000);
  assert.deepEqual(p.sent, [["prompt", "a1", "--is", "p1", "--pick", "1"]]);
});

test("the list says whose permission it is, as they all ask the same", async () => {
  const p = await screen({ a1: permission() });
  assert.match(p.text(), /\S+: Do you want to proceed\?/);
});

test("a permission never opens by itself: not at the start, not after an answer, not from the kept view", async () => {
  const p = await screen({ a1: choice(), a2: permission(), a3: unread() }, { wide: true });
  assert.notEqual(p.view.pick, "w:a2");
  p.view.open("w:a1", p.cx);
  p.later();
  p.click("a-c-The hands");
  await p.fire(4000);
  globalThis.fake.terminals = [term("a2"), term("a3")];
  await p.watch();
  assert.ok(!["w:a2", "w:a3"].includes(p.view.pick), String(p.view.pick));
  assert.ok(!p.has(YES));
  const kept = await screen({ a2: permission() }, { wide: true, view: { word: "topics", pick: "w:a2" } });
  assert.ok(!kept.has(YES), "open since before: its answers wait for a press");
});

test("the second half of a double-click, and Enter held down, land on nothing", async () => {
  const p = await screen({ a1: permission() });
  p.view.open("w:a1", p.cx);
  p.click(YES);
  const box = p.view.inputs.get("w:a1");
  box.set_value("Use the other");
  box.fire("submit", p.cx);
  await p.fire(4000);
  assert.deepEqual(p.sent, []);
});

test("Enter in a permission's box is No with the words, and an empty box sends nothing", async () => {
  const p = await screen({ a1: permission() });
  p.view.open("w:a1", p.cx);
  p.later();
  const box = p.view.inputs.get("w:a1");
  box.fire("submit", p.cx);
  assert.deepEqual(p.sent, []);
  box.set_value("- not that one");
  box.fire("submit", p.cx);
  await p.settle();
  assert.deepEqual(p.sent, [["prompt", "a1", "--is", "p1", "--text=- not that one"]]);
});

test("another permission in the same window: its answers wait for a press, and typed words don't go to it", async () => {
  const p = await screen({ a1: permission("p1") });
  p.view.open("w:a1", p.cx);
  p.view.inputs.get("w:a1").set_value("for the first");
  p.asks.a1 = permission("p2"); // the same words, a new prompt: Herdr's list reads the same
  await p.watch();
  assert.ok(!p.has(YES));
  assert.equal(p.view.inputs.get("w:a1")?.value() ?? "", "");
  p.later();
  p.click("show-prompt");
  assert.ok(p.has(YES));
  p.click(YES);
  await p.fire(4000);
  assert.deepEqual(p.sent, [], "the press that showed them doesn't press them");
  p.later();
  p.click(YES);
  await p.fire(4000);
  assert.deepEqual(p.sent.map((a) => a[3]), ["p2"]);
});

test("a held answer keeps the prompt it was given to, whatever comes there meanwhile", async () => {
  const p = await screen({ a1: permission("p1") });
  p.view.open("w:a1", p.cx);
  p.later();
  p.click(YES);
  p.asks.a1 = permission("p2");
  await p.watch();
  p.refuse = "task-session: nothing was pressed: it was answered in its own window, or it asks something else now";
  await p.fire(4000);
  await p.watch();
  assert.deepEqual(p.sent.map((a) => a[3]), ["p1"]);
  assert.match(p.text(), /othing was pressed/);
  assert.ok(!p.has(YES));
});

test("closing the panel sends a held answer at once, and once", async () => {
  const p = await screen({ a1: choice() });
  p.view.open("w:a1", p.cx);
  p.later();
  p.click("a-c-The table");
  const closing = p.view.close(p.cx);
  await p.fire(1);
  await closing;
  await p.fire(4000);
  assert.deepEqual(p.sent, [["prompt", "a1", "--is", "c1", "--pick", "1"]]);
});

test("a Mac that slept through the seconds of Undo presses nothing, and says so", async () => {
  const p = await screen({ a1: permission() });
  p.view.open("w:a1", p.cx);
  p.later();
  p.click(YES);
  const real = Date.now;
  Date.now = () => real() + 3600e3;
  try { await p.fire(4000); } finally { Date.now = real; }
  assert.deepEqual(p.sent, []);
  assert.match(p.text(), /othing was pressed/);
  assert.ok(!p.has("undo-answer"));
});

test("two presses give one", async () => {
  const p = await screen({ a1: choice() });
  p.view.open("w:a1", p.cx);
  p.later();
  const card = lib.card(p.view.data, "w:a1", null);
  p.view.press("answer", p.cx, "1", card, false);
  p.view.press("answer", p.cx, "2", card, false);
  await p.fire(4000);
  assert.deepEqual(p.sent.map((a) => a.at(-1)), ["1"]);
});

test("one that can't be read has Go to session only", async () => {
  const p = await screen({ a1: unread() });
  p.view.open("w:a1", p.cx);
  assert.match(p.text(), /Answer it there/);
  assert.deepEqual(p.ids().filter((i) => /^(a-|s-)/.test(i)), ["s-go"]);
});

test("the number is the same everywhere, and in the tab's name, with 0, 1 and 3 prompts", async () => {
  for (const [n, name] of [[0, "Overview"], [1, "Overview"], [3, "Overview"], [3, "My board"], [3, "Overview (9)"]]) {
    const p = await screen(Object.fromEntries([choice(), permission(), unread()].slice(0, n).map((x, i) => [`a${i}`, x])), { tab: name });
    assert.equal(lib.counts(p.view.data, p.view.whose).needs, n);
    assert.equal(lib.needs(p.view.data).length, n);
    const names = globalThis.fake.commands.filter(([c]) => c === "tab.rename").map(([, a]) => a.name), bare = name.replace(/ \(9\)$/, "");
    assert.equal(names.at(-1) ?? name, n ? `${bare} (${n})` : bare);
  }
});

test("no word of a prompt is kept or sent, nor what is typed to it", async () => {
  const p = await screen({ a1: choice(), a2: permission() });
  for (const id of ["w:a1", "w:a2"]) {
    p.view.open(id, p.cx);
    p.view.inputs.get(id).set_value(`not ${BIRD}`);
    p.view.save();
    p.view.toDetails({ pick: id });
  }
  p.later();
  p.click(YES);
  await p.fire(4000);
  const { shared, commands, files, ran } = globalThis.fake;
  assert.ok(!JSON.stringify([shared, commands, files, ran]).includes(BIRD));
});

test("Details reads the window by itself: a new prompt with the same words is the one that is pressed", async () => {
  const p = await screen({ a1: choice("c1") });
  globalThis.fake.options = { details: "main" };
  p.view.toDetails({ pick: "w:a1" });
  const d = p.beside(Details);
  globalThis.fake.panes = [{ mod: "view-details", pane: "p5", tab: "t5" }];
  globalThis.fake.spaces = [{ id: "s1", name: "work", active: true, tabs: [{ id: "t5", name: "Details", active: true }] }];
  const pass = async () => { for (let i = 0; i < 3; i++) { d.text(); for (const t of globalThis.fake.timers.filter((t) => t.ms === 1)) t.fire(); d.cx.tick(); d.cx.sessions?.(); await d.settle(); } }; // only what its own timers do
  await pass();
  assert.ok(d.ids().includes("a-c-The hands"));
  p.asks.a1 = choice("c2");
  await pass();
  d.view.movedAt = 0;
  d.click("a-c-The hands");
  await p.fire(4000);
  assert.deepEqual(p.sent, [["prompt", "a1", "--is", "c2", "--pick", "2"]]);
});

test("in Details a permission that was pressed in Overview shows its answers", async () => {
  const p = await screen({ a1: permission() });
  globalThis.fake.options = { details: "main" };
  p.view.toDetails({ pick: "w:a1" });
  const d = p.beside(Details), calm = async () => { d.text(); for (const t of globalThis.fake.timers.filter((t) => t.ms === 1)) t.fire(); await d.settle(); };
  for (let i = 0; i < 3; i++) await calm();
  d.view.watchSessions(d.cx);
  for (let i = 0; i < 3; i++) await calm();
  assert.equal(d.view.pick, "w:a1");
  assert.ok(d.ids().includes(YES));
  d.click(YES);
  assert.deepEqual([...d.view.holds.keys()], [], "nor does the click that opened it land there");
});
