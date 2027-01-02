// A calmer Overview: what a page folds by state, a question's short line and size, and what waits, on made-up
// data. The short line, the size and the clock of what waits are in test_calmer.py.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import * as lines from "../screens/task-list/lines.js";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, said, status, topics } from "./needs_fixture.mjs";

const { rules } = lines, idle = { ...status, queue: null, task: null, lines: [], last: [] };
const ask = (n, more = {}) => ({ id: `q:bandroom:n${n}`, key: `bandroom:n${n}`, kind: "question", project: "project:bandroom", needs: true, waits_for_reply: false, title: "Bandroom", text: `**Question ${n}?** The rest of ${n}, with **bold** words.`,
  short: `Question ${n}?`, size: { secs: 10 + n, words: "yes or no, 10 sec" }, ask: "yesno", at: new Date(Date.now() - 3 * 3600000).toISOString(), choices: [], actions: ["answer"], thread: [], buttons: { show: [], more: [], say: "" }, ...more });
const due = (n) => ({ id: `t:d${n}`, kind: "task", project: "project:bandroom", needs: true, waits_for_reply: false, title: `Due ${n}`, text: null, due: n ? "2000-01-01" : lib.localToday(), task: `d${n}`, actions: ["done"], buttons: { show: [], more: [], say: "" } });
const wait = (name, waiting) => ({ ...topics.projects[0].topics.find((t) => t.name === "held"), id: `id-${name}`, name, title: name, waiting });
const WAITING = [wait("on-a-date", { why: "The shop is shut", on: null, until: "2027-01-08" }), wait("sooner", { why: "", on: null, until: "2026-12-28" }),
  wait("after-one", { why: "", on: "Next one", until: null }), wait("both", { why: "", on: "Next one", until: "2027-02-01" }), wait("no-date", { why: "Each waits for a dry day", on: null, until: null })];

function world({ items = [], more = [], glance = {} } = {}) {
  const g = structuredClone(topics);
  g.projects[0].topics = [...g.projects[0].topics.filter((t) => t.name !== "held" || !more.length), ...more];
  g.lines.forEach((l) => { l.ids = l.project === "bandroom" ? items.map((i) => i.id) : []; });
  return { cards: { ...cards, items, snoozed: [] }, "projects-at-a-glance": { ...g, ...glance }, board: makeBoard(40), questions: [], queue: [], status: idle, messages: { ...said, mine: { ...said.mine, messages: [], finished: [] } }, mail: { snoozed: {} }, show: [] };
}
async function tab(now, herdr = {}) {
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" ? JSON.stringify(cmd.endsWith("/gi") ? now.messages.agents : now.messages.mine) : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" }), "topics", herdr);
  await p.settle();
  return { ...p, names: () => p.ids().filter((i) => /^topic-/.test(i)).map((i) => i.slice(6)) };
}
const page = async (...a) => { const p = await tab(world(...a)); p.view.sized(400, p.cx); p.view.pick = null; p.click("project-bandroom"); await p.settle(); return p; };
const openAll = (p) => { for (let n = 0; n < 4; n++) for (const id of p.ids()) if (id.startsWith("fold-") && p.text().includes("▸") && !p.view.unfolded.has(id.slice(5))) p.click(id); };

test("a project's page: open what needs you, stopped and in progress; the rest one line each; unfolded, everything once", async () => {
  const items = [ask(1, { topic: "paint" }), ask(2)], p = await page({ items, more: WAITING });
  const every = topics.projects[0].topics.filter((t) => t.name !== "held").concat(WAITING).map((t) => t.name);
  assert.deepEqual(p.names(), ["broken-one", "worker-repairs"], "folded, only these are drawn as topics");
  const text = p.text(), at = (w) => { const n = text.search(w); assert.ok(n >= 0, String(w)); return n; };
  const order = [/^Needs you · 3$/m, /^With the desk · 1$/m, /^Working now · 1$/m, /^▸ Planned · 2, next: next one$/m, /^▸ Waiting · 5, first back Dec 28 · 1 without a date$/m, /^▸ No plan yet · 1$/m, /^▸ Tasks · \d+, \d+ to do · \d+ in the backlog$/m, /^▸ Done · 1$/m].map(at);
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  openAll(p);
  assert.deepEqual(p.names().sort(), every.filter((n) => n !== "paint").sort());
  const { now, back } = lib.tasksOn(p.view.data, "bandroom"), rows = p.ids().filter((i) => i.startsWith("row-b:"));
  assert.deepEqual(rows.sort(), [...now, ...back].map((x) => `row-${x.row.id}`).sort());
  p.click("row-c:q:bandroom:n1"); // the one whose question stands there: the question has the way to it
  p.click("card-topic");
  assert.equal(p.view.topics.open, "paint");
});

test("what waits is in three groups, each once: by date, after another topic, and without a date", async () => {
  const p = await page({ more: WAITING });
  p.click("fold-state:blocked:bandroom");
  const text = p.text().split("\n"), at = (w) => text.indexOf(w);
  assert.deepEqual(p.names().slice(-5), ["sooner", "on-a-date", "after-one", "both", "no-date"]);
  assert.ok(at("Back on a date") < at("sooner") && at("on-a-date") < at("After another topic") && at("both") < at("Without a date") && at("Without a date") < at("no-date"));
  for (const words of ["Dec 28", "Jan 8", "The shop is shut", "after Next one", "after Next one, or Feb 1", "Each waits for a dry day"]) assert.ok(at(words) > 0, words);
  assert.deepEqual(rules.waitsOf(WAITING).open.map((t) => t.name), ["no-date"]);
});

test("needs you: what is asked, then a topic with no card, then what is due, one line when it is more than three", async () => {
  const bare = { ...wait("bare-one", null), state: "needs", line: "It waits for you" };
  for (const n of [3, 4]) {
    const p = await page({ items: [...Array.from({ length: n }, (_, i) => due(i)), ask(1)], more: [bare] }), text = p.text();
    assert.ok(text.indexOf("Question 1?") < text.indexOf("bare-one") && text.indexOf("bare-one") < text.search(/Due/), "in this order");
    assert.match(text, new RegExp(`^Needs you · ${n + 3}$`, "m")); // `paint` has no card here
    assert.equal(/^▸ Due · 4, 3 late$/m.test(text), n === 4);
    assert.equal(p.ids().filter((i) => i.startsWith("row-c:t:")).length, n === 4 ? 0 : 3);
    assert.equal(lib.counts(p.view.data).needs, n + 1, "the number is what it was");
    if (n === 4) { p.click("fold-due:bandroom"); assert.equal(p.ids().filter((i) => i.startsWith("row-c:t:")).length, 4); }
  }
  const quiet = topics.projects[0].topics.filter((t) => t.state === "planned"), g = world();
  g["projects-at-a-glance"].projects[0].topics = quiet;
  g["projects-at-a-glance"].projects[0].cards = [];
  const p = await tab(g);
  p.click("project-bandroom");
  assert.match(p.text(), /^Nothing needs you\.$/m);
});

test("a question is its short line with its size and age; opened, all of it is there", async () => {
  const p = await page({ items: [ask(1), ask(2, { kind: "plan", record: "r2", size: { secs: 170, words: "plan, 8 parts, 3 min" } })] }), text = p.text();
  assert.match(text, /^Question 1\?$/m);
  assert.match(text, /^yes or no, 10 sec · 3h$/m);
  assert.match(text, /^plan, 8 parts, 3 min · 3h$/m);
  assert.doesNotMatch(text, /\*\*|The rest of/);
  p.click("row-c:q:bandroom:n1");
  assert.match(p.text(), /The rest of 1/);
  assert.equal(lib.needs({ cards: { ...cards, items: [ask(1, { short: undefined, size: undefined })] } })[0].title, ask(1).text, "cards of before have no short line");
});

test("what is unfolded is kept with the view, and what a search unfolded isn't", async () => {
  const p = await page({ more: WAITING });
  p.click("fold-state:blocked:bandroom");
  p.view.unfolded.set("found:Tasks", 100);
  p.view.save();
  const kept = globalThis.fake.shared["needs-me.view"];
  assert.deepEqual(kept.unfolded, [["state:blocked:bandroom", lib.OPEN_STEP]]);
  const again = await tab(world({ more: WAITING }), { shared: { "needs-me.view": kept } });
  assert.match(again.text(), /^▾ Waiting · 5/m);
  again.click("fold-state:blocked:bandroom");
  assert.equal(globalThis.fake.shared["needs-me.view"].unfolded, undefined);
});

test("the project list: Waiting with the day the first topic is back, and Planned before it", async () => {
  const g = (list) => { const x = structuredClone(topics); x.projects[1].topics = list; x.lines[1] = { ...x.lines[1], rest: "blocked", side: "0 of 1 done" }; return x; };
  const row = (list) => lib.leftSide({ cards: { ...cards, items: [] } }, g(list)).rows.garden;
  assert.equal(row(WAITING).back, "back Dec 28");
  assert.equal(row(WAITING.slice(4)).back, "no date");
  assert.equal(row(WAITING).side, "0 of 1 done", "its page still says how much is done");
  const names = Object.keys(topics.stands);
  assert.ok(names.indexOf("planned") < names.indexOf("blocked") && lib.STATES.indexOf("planned") < lib.STATES.indexOf("blocked"));
  assert.equal(topics.stands.blocked, "Waiting");
});

test("a view of 2 minutes has exactly what takes 120 seconds or less, whatever it is called", () => {
  const items = [[1, 10], [2, 120], [3, 121], [4, 400]].map(([n, secs]) => ask(n, { size: { secs, words: "" } })).concat(ask(5, { size: undefined }));
  const data = { ...world({ items }), said: null, glance: topics, board: { ...makeBoard(6), columns: { todo: [{ ...makeBoard(6).columns.todo[0], id: "tq", minutes: 2 }, { ...makeBoard(6).columns.todo[0], id: "tl", minutes: 15 }] } } };
  const things = lines.thingsOf(data);
  for (const name of ["What fits in 2 minutes", "Anything"]) {
    const v = rules.tidy({ name, minutes: 2 });
    assert.equal(v.minutes, 2);
    assert.deepEqual(things.filter((x) => rules.fits(v, x, lib.localToday())).map((x) => x.pick).sort(), ["b:tq", "c:q:bandroom:n1", "c:q:bandroom:n2"]);
  }
});

test("a list from before this, with no word on what is open or waited for, draws with nothing lost", async () => {
  const old = structuredClone(topics.projects);
  old[0].topics.forEach((t) => delete t.waiting);
  const p = await page({ glance: { open: undefined, projects: old } });
  p.view.topics.data.open = undefined;
  assert.ok(p.names().includes("next-one") && p.names().includes("held"));
  assert.match(p.text(), /The paint is wet · until 2026-12-30/);
});

test("a line height is a length with its unit: a bare number is a multiple of the letters, and pushed a question's words out of sight", () => {
  for (const f of ["main", "topics", "list-views", "card-plan"]) assert.doesNotMatch(readFileSync(new URL(`../screens/task-list/${f}.js`, import.meta.url), "utf8"), /line_height\(\d{2}/, f);
});

test("more than 25 topics in one group come 25 at a press, each once, and none is left out", async () => {
  const many = Array.from({ length: 120 }, (_, n) => ({ ...topics.projects[0].topics[0], id: `w${n}`, name: `w${n}`, title: `W ${n}`, state: "blocked", cards: [], sessions: [], waiting: { why: "", on: n % 3 === 1 ? "paint" : null, until: n % 3 ? null : "2026-12-28" } }));
  const p = await page({ more: many });
  p.click("fold-state:blocked:bandroom");
  const there = () => p.ids().filter((i) => /^topic-w\d+$/.test(i));
  for (const n of [25, 50, 75, 100, 120]) {
    assert.deepEqual([there().length, new Set(there()).size], [n, n]);
    if (n < 120) p.click("more-state:blocked:bandroom");
  }
  assert.ok(!p.find("more-state:blocked:bandroom"));
});

test("a page never unfolds more than a draw has time for: what else was open folds, a group's own part and the questions stay", async () => {
  const many = (state) => Array.from({ length: 40 }, (_, n) => ({ ...topics.projects[0].topics[0], id: `${state}${n}`, name: `${state}${n}`, title: `T ${n}`, state, cards: [], sessions: [], waiting: { why: "", on: null, until: null } }));
  const p = await page({ items: [ask(1)], more: [...many("blocked"), ...many("idea"), ...many("planned")] }), v = p.view, open = () => [...v.unfolded.keys()];
  p.click("fold-state:planned:bandroom"); p.click("fold-state:blocked:bandroom");
  assert.deepEqual(open(), ["state:planned:bandroom", "state:blocked:bandroom"]);
  p.click("fold-state:idea:bandroom");
  assert.deepEqual(open(), ["state:idea:bandroom"]);
  p.click("more-state:idea:bandroom");
  assert.deepEqual([open(), v.unfolded.get("state:idea:bandroom")], [["state:idea:bandroom"], 100]);
  p.click("fold-tasks:bandroom");
  assert.ok(open().includes("tasks:bandroom") && v.rows <= lib.ROWS_MOST);
  assert.ok(p.ids().includes("row-c:q:bandroom:n1"));
  v.rows = 1000; v.openHere = new Set(["rest", "finished", "group:x", "back:rest"]);
  v.unfolded = new Map([["rest", 50], ["finished", 50], ["group:x", 50], ["back:rest", 50], ["state:idea:elsewhere", 50]]);
  v.makeRoom("back:rest", 50);
  assert.deepEqual(open(), ["rest", "group:x", "back:rest", "state:idea:elsewhere"]);
});

test("after two draws in a row that Herdr broke off, what is unfolded folds, and one alone changes nothing", async () => {
  const p = await page({ more: WAITING });
  p.click("fold-state:blocked:bandroom");
  p.text();
  assert.equal(p.view.cut, 0, "a whole draw");
  p.view.cut = 1;
  assert.match(p.text(), /^▾ Waiting/m);
  p.view.cut = 2;
  assert.match(p.text(), /^▸ Waiting/m);
  assert.equal(p.view.cut, 0);
});

test("All projects: a stopped topic stands under what needs the user, with Reopen session", async () => {
  const p = await tab(world({ items: [ask(1)] }));
  p.view.sized(400, p.cx); p.view.pick = null; p.click("project-all"); await p.settle();
  const text = p.text();
  assert.match(text, /^With the desk · 1$/m);
  assert.ok(text.indexOf("Question 1?") < text.indexOf("With the desk · 1"), "after what is asked");
  assert.deepEqual(p.names(), ["at-a-dialog", "broken-one"]); // the first's session stands at a question in its own window: no card says so
  const before = globalThis.fake.ran.length;
  p.click("live-s-broken"); await p.settle();
  assert.deepEqual(globalThis.fake.ran.slice(before).map(([, a]) => a).find((a) => a[0] === "resume"), ["resume", "s-broken"]);
  p.click("topic-broken-one");
  assert.equal(p.view.topics.open, "broken-one");
});

test("All projects: every topic that is the user's or the desk's and has no card stands there once, under whose turn it is", async () => {
  const none = (name, state, list, more) => ({ ...wait(name, null), state, list, line: "x", cards: [], sessions: [], ...more });
  const p = await tab(world({ items: [ask(1)], more: [none("built", "works", "stopped", { act: "install it" }), none("handed", "planned", "stopped"), none("day-old", "works", "needs"),
    none("at-a-question", "needs", "needs"), none("has-a-card", "needs", "needs", { cards: [{ id: "q:bandroom:n1", private: false }] }), none("has-its-line", "needs", "needs", { wait: { at: null, note: "" } }), none("runs", "works", "works")] }));
  p.view.sized(400, p.cx); p.view.pick = null; p.click("project-all"); await p.settle();
  assert.match(p.text(), /^Needs you · 3$/m);
  assert.match(p.text(), /^With the desk · 3$/m);
  assert.match(p.text(), /^Install it$/m);
  assert.deepEqual(p.names(), ["day-old", "at-a-question", "at-a-dialog", "broken-one", "built", "handed"]);
});

test("All projects: a topic whose answer the front desk is about to take isn't called stopped yet", async () => {
  const now = world({ items: [ask(1)] });
  now["projects-at-a-glance"].projects.flatMap((p) => p.topics).filter((t) => t.state === "stopped").forEach((t) => { t.taking = true; });
  const p = await tab(now);
  p.view.sized(400, p.cx); p.view.pick = null; p.click("project-all"); await p.settle();
  assert.doesNotMatch(p.text(), /With the desk ·/);
});

test("a project's page: what is worked on with nothing running stands under whose turn it is", async () => {
  const works = (name, more) => ({ ...wait(name, null), state: "works", line: "x", ...more });
  const p = await page({ more: [works("done-its-part", { quiet: true, list: "stopped" })] }), text = p.text();
  assert.match(text, /^With the desk · 2$/m);
  assert.doesNotMatch(text, /Open, not running/);
  assert.deepEqual(p.names(), ["broken-one", "done-its-part", "worker-repairs"]);
});
