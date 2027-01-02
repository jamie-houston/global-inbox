// The three folds against full screens, on made-up lists: All projects shows five of what needs the user, a project's page
// has a line each for Planned, Waiting and No plan yet, and Messages folds the answers that have no reply. Mac and phone by the same rules.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import * as list from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, status } from "./needs_fixture.mjs";

const at = (hours) => new Date(Date.now() - hours * 3600000).toISOString();
const ask = (n, project) => ({ id: `q:${project}:${n}`, kind: "question", project: `project:${project}`, needs: true, title: project, text: `Question ${n} of ${project}?`,
  key: `${project}:${n}`, ask: "yesno", choices: [], actions: ["answer", "talk", "snooze"], thread: [], at: at(100 - n) });
const asks = (n, project = "bandroom") => Array.from({ length: n }, (_, i) => ask(i + 1, project));
const mine = (id, more = {}) => ({ id, at: at(2), kind: "answer", from: { name: "jordy", kind: "person" }, to: { name: "session", kind: "agent" }, text: `Words of ${id}`, about: `Asked ${id}`,
  key: null, task: null, project: "garden", state: "answered", says: "", over: false, session: null, came: null, ...more });

async function tab(items, messages = [], word = "needs") {
  const answers = { questions: [], queue: [], status: { ...status, queue: null, task: null, lines: [], last: [] }, mixes: [], cards: { ...cards, items, snoozed: [] }, board: makeBoard(0),
    messages: { me: "jordy", messages, finished: [] }, mail: { snoozed: {} }, show: [], "projects-at-a-glance": {} };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in answers ? JSON.stringify(answers[args[0]]) : "", stderr: "" }), word);
  await p.settle();
  const rows = () => p.ids().filter((i) => i.startsWith("row-") && !i.startsWith("row-b:")).map((i) => i.slice(4)).concat(p.ids().includes("card") && p.view.pick ? [p.view.pick] : []);
  return { ...p, rows };
}

test("All projects shows five of what needs the user, then the true number of the rest; a press shows them all", async () => {
  const p = await tab([...asks(17), ask(1, "garden")]);
  assert.equal(p.rows().length, 5);
  assert.match(p.text(), /^13 more$/m);
  assert.doesNotMatch(p.text(), /more from/);
  p.click("more-needs:all");
  assert.equal(p.rows().length, 18);
  assert.match(p.text(), /^Show fewer$/m);
  p.click("more-needs:all");
  assert.equal(p.rows().length, 5);
});

test("five or fewer: all of them, and no line under them", async () => {
  const p = await tab([...asks(4), ask(1, "garden")]);
  assert.equal(p.rows().length, 5);
  assert.doesNotMatch(p.text(), / more$|Show fewer/m);
});

test("a project's page has one line each, with its number, for what is planned, what waits and what has no plan", () => {
  const topic = (state, n) => ({ id: `${state}${n}`, name: `${state}${n}`, title: `${state} ${n}`, state, line: "x", steps: [], cards: [], sessions: [], place: n });
  const glance = { open: ["needs", "stopped", "works"], stands: { planned: "Planned", blocked: "Waiting", idea: "No plan yet" },
    projects: [{ project: "shed", done: 0, cards: [], sessions: [], queue: false, topics: ["planned", "blocked", "idea"].flatMap((s) => [topic(s, 1), topic(s, 2)]) }] };
  const got = list.projectView(glance, "shed", () => true);
  assert.deepEqual(got.groups.map((g) => [g.name, g.n, g.open]), [["Planned", 2, false], ["Waiting", 2, false], ["No plan yet", 2, false]]);
});

test("Messages folds the answers that have no reply, with their number; one with a reply, and one that never arrived, stay", async () => {
  const replied = mine("r", { came: { text: "A reply", at: at(1) } }), lost = mine("lost", { state: "ended" });
  const p = await tab([], [replied, lost, ...Array.from({ length: 56 }, (_, i) => mine(`a${i}`))], "messages");
  assert.match(p.text(), /▸ Your answers · 56/);
  assert.deepEqual(p.rows().sort(), ["m:s:lost", "m:s:r"]);
  p.click("fold-answers:quiet");
  assert.equal(p.rows().length, 52); // fifty of them, and the two
  assert.match(p.text(), /^6 more$/m);
});

// --- the phone's page, on a stand-in for a document (as tests/test_calmer_phone.mjs) ---
class Node {
  constructor(tag) { Object.assign(this, { tagName: tag.toUpperCase(), children: [], dataset: {}, style: {}, attrs: {}, className: "", hidden: false, value: "", own: "" }); this.classList = { toggle() {}, add: (...c) => { this.className += ` ${c.join(" ")}`; }, remove() {}, contains: (c) => this.className.split(" ").includes(c) }; }
  append(...more) { for (const x of more) { const n = typeof x === "object" ? x : Object.assign(new Node("#text"), { own: String(x) }); n.up = this; this.children.push(n); } }
  get textContent() { return this.own + this.children.map((c) => c.textContent).join(""); }
  set textContent(t) { [this.own, this.children] = [String(t), []]; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  replaceChildren(...more) { this.children = []; this.append(...more); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  find(cls) { return this.all().filter((n) => n.classList.contains(cls)); }
  querySelector(sel) { return this.find(sel.slice(1))[0] ?? null; }
  after(n) { this.up.children.splice(this.up.children.indexOf(this) + 1, 0, n); n.up = this.up; }
}
const core = (name) => readFileSync(new URL(`../core/${name}`, import.meta.url), "utf8");
function phone(more) {
  const ids = new Map(), nothing = () => {}, dom = { hidden: false, body: new Node("body"), activeElement: null, createElement: (t) => new Node(t), addEventListener: nothing,
    getElementById: (i) => ids.get(i) ?? ids.set(i, new Node("div")).get(i) };
  const context = createContext({ console, document: dom, URL, AbortSignal, crypto, scrollY: 0, scrollTo: nothing, setTimeout: () => 0, clearTimeout: nothing, setInterval: nothing, addEventListener: nothing,
    matchMedia: () => ({ matches: false, addEventListener: nothing }), location: { hash: "" }, history: { state: null, pushState(s) { this.state = s; } }, fetch: async () => { throw new Error("no server"); },
    localStorage: { getItem: () => null, setItem: nothing } });
  runInContext(`${["delta.js", "plan.js", "view.js", "page.views.js", "page.mail.js", "page.js"].map(core).join("\n")}\nfunction look(what) { draw = () => {}; return what === "msgs" ? msgs() : needsMe(false).asks; }
    const give = (d) => { data = d; phoneViews.fresh(data); };`, context);
  context.given = { machines: [{ name: "mac", at: new Date().toISOString(), saved: 0 }], views: [], cards: [], fin: [], msgs: [], pressed: [], projects: [], ...more };
  runInContext("give(given)", context);
  const flat = (what) => { context.what = what; return [...runInContext("look(what)", context)].map((n) => (n.make ? n.make() : n)).flatMap((n) => [n, ...n.all()]); };
  const lines = (what) => flat(what).filter((n) => n.tagName === "BUTTON" && n.dataset.id).map((n) => n.dataset.id);
  const words = (what) => flat(what).filter((n) => n.tagName === "BUTTON" && !n.dataset.id).map((n) => n.textContent);
  return { lines, words, press: (what, label) => flat(what).find((n) => n.tagName === "BUTTON" && n.textContent === label).onclick() };
}
const card = (n, project) => ({ id: `c${n}`, kind: "question", project, title: project, text: `Question ${n}?`, short: `Question ${n}?`, at: at(100 - n), until: 0, private: false, rec: true, machine: "mac", choices: [], thread: [], actions: [] });

test("the phone's All projects: five, the true number of the rest, and a press for all", () => {
  const p = phone({ cards: [...Array.from({ length: 17 }, (_, i) => card(i, "bandroom")), card(20, "garden")] });
  assert.equal(p.lines("needs").length, 5);
  assert.deepEqual(p.words("needs").filter((w) => / more/.test(w)), ["13 more"]);
  p.press("needs", "13 more");
  assert.equal(p.lines("needs").length, 18);
  p.press("needs", "Show fewer");
  assert.equal(p.lines("needs").length, 5);
});

test("the phone's Messages folds the answers that have no reply; a private one, whose reply it isn't told of, stays a line", () => {
  const row = (id, more = {}) => ({ id, at: at(2), kind: "answer", private: false, project: "garden", text: `Words ${id}`, came: null, card: null, ...more });
  const p = phone({ msgs: [row("replied", { came: "A reply" }), row("lost", { state: "ended" }), row("secret", { private: true, text: undefined, came: undefined }),
    ...Array.from({ length: 55 }, (_, i) => row(`a${i}`))] });
  assert.deepEqual(p.lines("msgs").sort(), ["lost", "replied", "secret"]);
  const fold = p.words("msgs").find((w) => w.includes("Your answers"));
  assert.match(fold, /^▸Your answers · 55$/);
  p.press("msgs", fold);
  assert.equal(p.lines("msgs").length, 3 + 50);
  p.press("msgs", "5 more");
  assert.equal(p.lines("msgs").length, 3 + 55);
});
