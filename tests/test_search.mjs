// Search in Overview, on made-up lists: every kind, the numbers, the box, and "Not right? Say what".
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as list from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, status } from "./needs_fixture.mjs";

const idle = { ...status, queue: null, task: null, lines: [], last: [] };
const now = Date.now();
const iso = (hours) => new Date(now - hours * 3600000).toISOString();
const W = "zebrawort";
const card = (id, kind, more = {}) => ({ id: `q:garden:${id}`, kind, project: "project:bandroom", needs: true, title: id, text: `About ${id}?`, key: `garden:${id}`,
  ask: kind === "plan" ? "plan" : "yesno", choices: [], actions: ["answer"], thread: [], at: iso(5), ...more });
const plan = (id, more = {}) => card(id, "plan", { record: `r-${id}`, file: id, summary: [], actions: ["approve", "change"], ...more });
const said = (id, more = {}) => ({ id, at: iso(3), kind: "answer", from: { name: "jordy", kind: "person" }, to: { name: "session", kind: "agent" }, text: `Words of ${id}`,
  about: "", key: null, task: null, project: "bandroom", state: "answered", says: "", over: false, session: null, came: null, ...more });
const report = (id, more = {}) => said(id, { kind: "report", from: { name: "session", kind: "agent" }, to: { name: "front desk", kind: "agent" }, state: "",
  text: `Report ${id}.`, result: `Result of ${id}`, left: "nothing", ...more });

function lists() {
  const board = makeBoard(12);
  const [state, rows] = Object.entries(board.columns).find(([k, l]) => k !== "done" && l.length);
  board.columns[state] = [{ ...rows[0], description: `Buy ${W} seeds` }, ...rows.slice(1)];
  const items = [card("ask", "question", { text: `Is the ${W.toUpperCase()} in?` }), plan("one"), card("other", "question")];
  const done = report("rep", { result: `The ${W} is planted` });
  return {
    questions: [], queue: [], status: idle, mixes: [], board, mail: { snoozed: {} }, show: [],
    cards: { ...cards, items, snoozed: [{ id: "q:garden:later", kind: "question", project: null, title: "Later", text: `More ${W}?`, until: now + 9e6 }] },
    messages: { me: "jordy", messages: [said("msg", { text: `Plant the ${W}` }), done, said("plain")], finished: [done, report("quiet")] },
  };
}

const texts = { "r-one": `## Goal\n\nOnly in the plan's text: ${W}.` };

async function tab(data = lists(), shared, word = "needs") {
  globalThis.fetch = async () => { throw new Error("no server"); };
  const pressed = [];
  const p = await open(async (cmd, args) => {
    const [name] = args;
    if (name === "messages") return { code: 0, stdout: JSON.stringify(cmd.endsWith("/gi") ? [] : data.messages), stderr: "" };
    if (name === "plan") return { code: 0, stdout: JSON.stringify({ plan: texts[args[1]] ?? "Nothing here.", before: null }), stderr: "" };
    if (name === "not-right") { pressed.push(args); return { code: 0, stdout: "No front desk is open. It gets your words when it opens.\n", stderr: "" }; }
    if (name in data) return { code: 0, stdout: JSON.stringify(data[name]), stderr: "" };
    return { code: 0, stdout: "", stderr: "" };
  }, word, shared ? { shared } : {});
  await p.settle();
  const timers = [];
  p.cx.timer.after = (ms, f) => { const t = { ms, f, cancel() { this.off = true; } }; timers.push(t); return t; };
  const wait = async () => { while (timers.length) { for (const t of timers.splice(0)) if (!t.off) t.f(p.cx); await p.settle(); } };
  const type = async (words) => { p.view.searchBox.set_value(words); p.view.searchBox.fire("change", p.cx); await wait(); };
  const rows = () => p.ids().filter((i) => i.startsWith("row-")).map((i) => i.slice(4));
  return { ...p, data, pressed, type, rows, wait, timers };
}

test("a word put in one of each kind is found in each, and in a plan's text; the numbers equal the rows", async () => {
  const p = await tab();
  await p.type(W);
  const got = p.view.hits;
  assert.deepEqual(got.chips, [["Tasks", 1], ["Questions", 2], ["Plans", 1], ["Finished", 1], ["Messages", 1]]);
  assert.equal(got.ids.length, 5); // the put-off question has a line with "Show again", not a card
  assert.ok(p.find("show-q:garden:later"));
  assert.deepEqual(p.rows(), got.ids);
  assert.deepEqual(got.ids.slice(1), ["c:q:garden:ask", "c:q:garden:one", "m:s:rep", "m:s:msg"]);
  p.click("kind-Plans");
  assert.deepEqual(p.rows(), ["c:q:garden:one"]);
  p.click("kind-");
  assert.equal(p.rows().length, 5);
});

test("50 rows a group at most, then more; a long list is searched in time", async () => {
  const data = lists();
  data.board = makeBoard(150);
  data.messages = { me: "jordy", messages: Array.from({ length: 400 }, (_, i) => said(`n${i}`, { text: `${i} ${"long words ".repeat(300)}` })), finished: [] };
  const p = await tab(data);
  const before = performance.now();
  await p.type("o");
  p.text();
  const first = performance.now() - before;
  assert.ok(first < 180, `${first} ms after the 120 ms wait`);
  assert.equal(p.view.hits.chips.find(([n]) => n === "Messages")[1], 400);
  assert.equal(p.rows().filter((i) => i.startsWith("m:")).length, 50);
  p.click("more-found:Messages");
  assert.equal(p.rows().filter((i) => i.startsWith("m:")).length, 100);
});

test("a long first search is done in steps, and ends with everything", () => {
  const data = { ...lists(), questions: [], queue: [] };
  data.said = { mine: data.messages, agents: [] };
  let got = list.search(data, W, { until: 0 });
  assert.equal(got.more, true);
  for (let n = 0; got.more && n < 100; n++) got = list.search(data, W, { until: 0 });
  assert.deepEqual(got.chips, list.search(data, W).chips);
});

test("letters typed close together are searched once; an emptied box and Esc put the list back with its card", async () => {
  const p = await tab();
  p.click("row-c:q:garden:other");
  p.view.searchBox.set_value("z");
  p.view.searchBox.fire("change", p.cx);
  p.view.searchBox.set_value("ze");
  p.view.searchBox.fire("change", p.cx);
  assert.deepEqual(p.timers.map((t) => [t.ms, !!t.off]), [[120, true], [120, false]]);
  await p.wait();
  p.click("row-m:s:msg");
  p.view.refresh(p.cx);
  await p.settle();
  assert.deepEqual([p.view.sought, p.view.pick], ["ze", "m:s:msg"]); // the result stays open
  await p.type("");
  assert.deepEqual([p.view.sought, p.view.pick], ["", "c:q:garden:other"]);
  await p.type(W);
  p.click("row-m:s:msg");
  p.find("search").keys({ keystroke: "escape" }, p.cx);
  assert.deepEqual([p.view.sought, p.view.pick, p.view.searchBox.value()], ["", "c:q:garden:other", ""]);
});

test("a word on top ends the search; the tab opened again shows the list as before it", async () => {
  const p = await tab();
  await p.type(W);
  p.click("row-m:s:msg");
  assert.equal(globalThis.fake.shared["needs-me.view"].pick, "c:q:garden:one"); // A plan is first in its group
  p.click("w-messages");
  assert.deepEqual([p.view.sought, p.view.searchBox.value(), p.view.word, p.view.pick], ["", "", "messages", null]);
});

test("a search looks everywhere, whatever Filter hides, and from Mail too", async () => {
  const p = await tab(lists(), { "needs-me.whose": { kind: "area", value: "family" }, "needs-me.view": { word: "needs" } });
  await p.type(W);
  assert.equal(p.view.hits.ids.length, 5);
  p.click("row-c:q:garden:ask");
  assert.ok(p.find("a-c-Yes")); // not said to be hidden
});

test("finished work takes 'Not right?': the words and which report, once; other messages don't", async () => {
  const p = await tab();
  p.click("fold-finished");
  p.click("row-m:s:rep");
  p.view.inputs.get("m:s:rep").set_value("the bed is empty");
  p.click("not-right");
  await p.settle();
  assert.deepEqual(p.pressed, [["not-right", "--", "rep", "the bed is empty"]]);
  assert.equal(p.view.inputs.get("m:s:rep").value(), "");
  assert.match(p.text(), /It gets your words when it opens/);
  assert.equal(list.card({ said: { mine: p.data.messages, agents: [] } }, "m:s:msg", null).words, null);
});

test("words half typed on a finished report are still there when the tab opens again", async () => {
  const p = await tab();
  p.click("fold-finished");
  p.click("row-m:s:rep");
  p.view.inputs.get("m:s:rep").set_value("half");
  p.view.inputs.get("m:s:rep").fire("change", p.cx);
  const next = await tab(lists(), globalThis.fake.shared);
  assert.equal(next.view.inputs.get("m:s:rep")?.value(), "half");
});
