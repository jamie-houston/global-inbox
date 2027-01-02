// A calmer Overview on the phone: the same groups, numbers, short lines and sizes as on the Mac, from one made-up
// record and board (phone_views.py), each screen drawn by its own code. The phone's page runs here on a stand-in for a document; in a browser it is page_check.mjs.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createContext, runInContext } from "node:vm";
import { open } from "./mail_harness.mjs";
import { said, status } from "./needs_fixture.mjs";

const made = JSON.parse(execFileSync("python3", [fileURLToPath(new URL("phone_views.py", import.meta.url))], { maxBuffer: 1 << 26 }));
const copy = (x) => JSON.parse(JSON.stringify(x)), core = (name) => readFileSync(new URL(`../core/${name}`, import.meta.url), "utf8");

// --- the phone's page, with as much of a document as it asks for ---
class Node {
  constructor(tag) { Object.assign(this, { tagName: tag.toUpperCase(), children: [], dataset: {}, style: {}, attrs: {}, className: "", hidden: false, value: "", own: "" }); this.classList = { toggle() {}, add: (c) => { this.className += ` ${c}`; }, contains: (c) => this.className.split(" ").includes(c) }; }
  append(...more) { for (const x of more) { const n = typeof x === "object" ? x : Object.assign(new Node("#text"), { own: String(x) }); n.up = this; this.children.push(n); } }
  get textContent() { return this.own + this.children.map((c) => c.textContent).join(""); }
  set textContent(t) { [this.own, this.children] = [String(t), []]; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  replaceChildren(...more) { this.children = []; this.append(...more); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  find(cls) { return this.all().filter((n) => n.classList.contains(cls)); }
  contains(n) { return n === this || this.all().includes(n); }
  querySelector(sel) { return this.find(sel.slice(1))[0] ?? null; }
  after(n) { this.up.children.splice(this.up.children.indexOf(this) + 1, 0, n); n.up = this.up; }
}
function phone(list = copy(made.phone), stored = {}) {
  const ids = new Map(), nothing = () => {}, dom = { hidden: false, body: new Node("body"), activeElement: null, createElement: (t) => new Node(t), addEventListener: nothing,
    getElementById: (i) => ids.get(i) ?? ids.set(i, new Node("div")).get(i) };
  const context = createContext({ console, document: dom, URL, AbortSignal, crypto, scrollY: 0, scrollTo: nothing, setTimeout: () => 0, clearTimeout: nothing, setInterval: nothing, addEventListener: nothing, Option: Node,
    matchMedia: () => ({ matches: false, addEventListener: nothing }), location: { hash: "" }, history: { state: null, pushState(s) { this.state = s; } }, fetch: async () => { throw new Error("no server"); },
    localStorage: { getItem: (k) => stored[k] ?? null, setItem: (k, v) => { stored[k] = v; } } });
  // what is drawn, as nodes: `show` puts them on the real page
  runInContext(`${["delta.js", "plan.js", "view.js", "page.views.js", "page.mail.js", "page.js"].map(core).join("\n")}\nfunction page(l) { draw = () => {}; return (l === null ? firstLevel(null) : l === ALL ? allProjects() : projectView(lineAt(l))).map((i) => i.make()); }
    const give = (d) => { data = d; phoneViews.fresh(data); }, all = ALL, opened = (id) => node(data.cards.find((c) => c.id === id), "card").make(), unfolded = open;`, context);
  const of = (code) => runInContext(code, context);
  context.given = { machines: [{ name: "mac", at: new Date().toISOString(), saved: 0 }], views: [], ...list };
  of("give(given)");
  return { of, stored, page: (l) => { context.key = l; return of("page(key)"); }, press: (nodes, words) => { const b = nodes.flatMap((n) => [n, ...n.all()]).find((n) => n.tagName === "BUTTON" && n.textContent.includes(words)); assert.ok(b, words); b.onclick(); } };
}
const flat = (nodes) => [...nodes].flatMap((n) => [n, ...n.all()]); // the page's own lists are of another realm: `[...]` makes them ours
/** The heads of the groups on the phone, as the Mac words them: "Planned · 2, next: …". `▸`: folded. */
const heads = (nodes) => [...nodes].flatMap((n) => {
  const f = n.find("fold")[0];
  if (!f) return n.className === "sect" || n.tagName === "H4" ? [n.textContent] : [];
  const [arrow, t] = f.children, [head, words] = t.children;
  return [`${arrow.textContent} ${head.textContent}${words ? `, ${words.textContent}` : ""}`];
});
/** The lines of what is asked: [short line, size]. */
const asked = (nodes) => [...nodes].filter((n) => n.find("short").length).map((n) => [n.find("short")[0].textContent, n.find("sub")[0].textContent.split(" · ")[0]]).sort();

// --- the Mac's, the same record ---
async function mac() {
  const now = { cards: made.mac.cards, "projects-at-a-glance": made.mac.overview, board: made.mac.board, questions: [], queue: [], status: { ...status, queue: null, task: null, lines: [], last: [] },
    messages: { ...said, mine: { ...said.mine, messages: [], finished: [] } }, mail: { snoozed: {} }, show: [] };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" ? JSON.stringify(cmd.endsWith("/gi") ? [] : now.messages.mine) : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" }), "topics");
  await p.settle();
  p.view.sized(400, p.cx);
  p.view.pick = null;
  return p;
}
const GROUP = /^([▸▾] .+ · \d+|(Needs you|With the desk|Working now|Planned|Waiting|No plan yet|Done|Doing|To do|Backlog|Due|Back on a date|After another topic|Without a date) · \d+$)/;
const grouped = (text) => text.split("\n").filter((l) => GROUP.test(l));
const sizes = (text) => text.split("\n").flatMap((l, i, all) => (/^(yes or no|pick one|in your words|to try|plan)\b.*\b(sec|min)( ·|$)/.test(l) ? [[all[i - 1], l.split(" · ")[0]]] : [])).sort();
const KEYS = ["state:planned:proj", "state:blocked:proj", "state:idea:proj", "state:done:proj", "tasks:proj", "due:proj"];

test("a project's page has the same groups, numbers, short lines and sizes on both, folded and unfolded", async () => {
  const p = await mac(), it = phone();
  p.click("project-proj");
  await p.settle();
  const mine = it.page("proj");
  assert.ok(grouped(p.text()).length >= 8 && sizes(p.text()).length >= 4, p.text());
  assert.deepEqual(heads(mine).filter((h) => GROUP.test(h)), grouped(p.text()));
  assert.deepEqual(asked(mine), sizes(p.text()));
  const folded = heads(mine).join("\n");
  for (const words of [/^▸ Planned · \d, next: Next$/m, /^▸ Waiting · 5, first back \w+ \d+ · 1 without a date$/m, /^▸ Due · [4-9], 1 late$/m, /^▸ Tasks · \d+, \d+ to do/m]) assert.match(folded, words);
  for (const key of KEYS) { p.view.unfolded.set(key, 50); it.of(`unfolded.add(${JSON.stringify(key)})`); }
  p.cx.notify?.();
  const all = it.page("proj");
  // the Mac heads a group in an opened one with its number apart, so only its name is held against the phone's
  const names = (list) => list.map((h) => h.replace(/^▾ /, "").replace(/ · \d+.*$/, ""));
  for (const name of ["Back on a date", "After another topic", "Without a date"]) assert.ok(names(heads(all)).includes(name) && p.text().includes(name), name);
  const wait = flat(all).filter((n) => n.classList.contains("sub")).map((n) => n.textContent);
  for (const words of ["after Next · It has to dry", "It is wet out", "The paint is wet"]) assert.ok(wait.some((w) => w.startsWith(words)) && p.text().includes(words.split(" · ").at(-1)), words);
});

test("All projects has the same groups and numbers on both", async () => {
  const p = await mac(), it = phone();
  p.click("project-all");
  await p.settle();
  const mine = heads(it.page(it.of("all"))), theirs = grouped(p.text());
  assert.ok(theirs.some((h) => h.startsWith("▸ Due · ")) && theirs.some((h) => h.startsWith("▸ All other tasks · ")), p.text());
  assert.deepEqual(mine.filter((h) => GROUP.test(h)), theirs);
  assert.deepEqual(asked(it.page(it.of("all"))), sizes(p.text()));
});

test("unfolded, everything the page has of a project is there once: topics, questions, tasks", () => {
  const it = phone(), d = it.of("data");
  for (const key of KEYS) it.of(`unfolded.add(${JSON.stringify(key)})`);
  const own = d.projects.find((p) => p.project === "proj"), nodes = it.page("proj"), shown = flat(nodes).map((n) => n.dataset.id).filter(Boolean);
  const tasks = d.tasks.list.filter((t) => t.under === "proj").map((t) => t.id), cards = d.cards.filter((c) => c.project === "proj").map((c) => c.id);
  assert.deepEqual(shown.sort(), [...copy(tasks), ...copy(cards)].sort());
  const titles = flat(nodes).filter((n) => n.tagName === "BUTTON" && n.find("mark").length + n.find("st").length).map((n) => n.find("t")[0].textContent);
  const stands = own.topics.filter((t) => t.state === "needs" && t.cards.some((c) => cards.includes(c)));
  for (const t of own.topics) assert.equal(titles.filter((x) => x === t.title || x.startsWith(t.title)).length, stands.includes(t) ? 0 : 1, t.title);
  assert.ok(stands.length);
  for (const t of stands) assert.ok(t.cards.some((c) => it.of(`opened(${JSON.stringify(c)})`).find("its").some((b) => b.textContent === `Topic: ${t.title} ›`)), `${t.title}: its question has the way to it`);
});

test("a card that turned private says nothing of its topic, also while that topic's line still names it", () => {
  const d = copy(made.phone), t = d.projects.flatMap((p) => p.topics).find((x) => x.cards.length), i = d.cards.findIndex((c) => c.id === t.cards[0]);
  const { id, rec, machine, at, until } = d.cards[i];
  d.cards[i] = { id, rec, private: true, machine, at, until };
  const it = phone(d);
  it.page(null); // the page's own drawing is off from here
  const node = it.of(`opened(${JSON.stringify(id)})`);
  assert.match(node.textContent, /A private card/);
  assert.ok(!node.textContent.includes(t.title), node.textContent);
});

test("with many tasks due on a project, a step and a family request stay in sight: they wait for an answer", () => {
  const d = copy(made.phone), due = d.tasks.list.find((t) => t.under === "proj" && t.needs);
  d.tasks.list.push({ ...due, id: "s1", title: "Is it dry?", step: true }, { ...due, id: "s2", title: "Pip asks for tape", request: "Pip" });
  const it = phone(d), nodes = it.page("proj"), shown = flat(nodes).map((n) => n.dataset.id);
  assert.ok(heads(nodes).some((h) => h.startsWith("▸ Due · ")));
  assert.ok(shown.includes("s1") && shown.includes("s2") && !shown.includes(due.id), shown.join());
});

test("from an older Mac, which says nothing of what is open or waited for, every state is open with its lines as they were", () => {
  const old = copy(made.phone);
  for (const p of old.projects) { delete p.open; for (const t of p.topics) { delete t.waiting; delete t.list; } }
  const nodes = phone(old).page("proj"), text = nodes.map((n) => n.textContent).join("\n");
  const mine = heads(nodes);
  for (const h of ["Planned · ", "Waiting · 5", "No plan yet · ", "Done · "]) assert.ok(mine.some((x) => x.startsWith(h)), h);
  assert.match(text, /It is wet out · until \d{4}-/);
  assert.doesNotMatch(text, /Without a date|without a date/);
  assert.match(phone(old).page(null).map((n) => n.textContent).join("\n"), /proj/);
});

test("a page still open while Hermes was put back to before: cards with no short line and no size show as they did", () => {
  const old = copy(made.phone);
  for (const c of old.cards) { delete c.short; delete c.size; }
  const text = phone(old).page("proj").map((n) => n.textContent).join("\n");
  assert.match(text, /Plan · /);
  assert.match(text, /Which roof\?/);
  assert.doesNotMatch(text, /undefined|NaN/);
});

test("what waits in a project where all waits: the day the first is back on its line, and nothing said of private ones", () => {
  const d = copy(made.phone), own = d.projects.find((p) => p.project === "proj");
  own.topics = own.topics.filter((t) => t.state === "blocked");
  own.cards = [];
  d.cards = [];
  d.tasks.list = [];
  Object.assign(d.lines.find((l) => l.project === "proj"), { ids: [], rest: "blocked", first: "Frost" });
  d.projects.push({ project: "Private", queue: false, open: own.open, done: 0, topics: [1, 2].map((n) => ({ id: `s${n}`, title: "A private topic", state: "blocked", private: true, line: "", steps: [], cards: [], sessions: [] })), cards: [], sessions: [] });
  d.lines.push({ project: "Private", name: "Private", area: null, ids: [], needs: 0, tasks: 0, first: "", side: "0 of 2 done", rest: "blocked" });
  const it = phone(d), list = it.page(null).map((n) => n.textContent);
  assert.ok(list.some((l) => /^projback \w+ \d+/.test(l)), list.join("\n"));
  assert.ok(list.some((l) => l.startsWith("Private0 of 2 done")), list.join("\n"));
  assert.deepEqual(heads(it.page("Private")).filter((h) => h.includes("Waiting")), ["▸ Waiting · 2"]);
  it.of('unfolded.add("state:blocked:Private")');
  assert.equal(it.page("Private").filter((n) => n.textContent.includes("A private topic")).length, 2);
});

test("what was unfolded outlasts a reload, what was open in a card doesn't, and a broken store is all folded", () => {
  const it = phone();
  it.press(it.page("proj"), "Waiting · 5");
  it.of('unfolded.add("part:x:1"); keepFolds()');
  assert.deepEqual(JSON.parse(it.stored["gi-folds"]), ["state:blocked:proj"]);
  const again = phone(undefined, it.stored);
  assert.ok(heads(again.page("proj")).some((h) => h.startsWith("▾ Waiting · 5")));
  again.press(again.page("proj"), "Waiting · 5");
  assert.deepEqual(JSON.parse(again.stored["gi-folds"]), []);
  assert.ok(heads(phone(undefined, { "gi-folds": "{oops" }).page("proj")).some((h) => h.startsWith("▸ Waiting · 5")));
});

const boxRow = (more) => ({ id: `m-${more.talk}`, at: new Date().toISOString(), kind: "discuss", private: false, project: null, came: more.reply ?? null, card: null, box: true, state: "done", reply: "", needs: "", why: "", asked: { card: null, topic: null, talk: more.talk }, ...more });

test("a question from the box has its reply under it in Messages until opened, and a waiting one is on top", () => {
  const it = phone(), now = new Date().toISOString();
  it.of("draw = () => {}");
  it.of(`data.msgs = ${JSON.stringify([boxRow({ talk: "t1", text: "How many cups?", reply: "About four.", reply_at: now, read: "1970-01-01T00:00:00Z" })])};
    data.ask = ${JSON.stringify({ id: "box1", quick: [], pressed: [{ id: "p1", card: "box1", do: "box", text: "Where is the hose?", state: "waiting", why: "", at: now }] })}`);
  const drawn = () => flat(it.of("msgs().map((i) => i.make())"));
  assert.ok(drawn().some((n) => n.className === "under" && n.textContent === "About four."));
  assert.ok(drawn().some((n) => n.textContent.includes("Where is the hose?")));
  it.of(`data.msgs[0].read = ${JSON.stringify(new Date(Date.now() + 60000).toISOString())}`);
  assert.ok(!drawn().some((n) => n.className === "under"));
});

test("the box on top asks and adds a task once a Mac has written it, and sends to the agent without", () => {
  const it = phone(), at = (id) => it.of(`at(${JSON.stringify(id)})`);
  it.of("draw = () => {}");
  it.of("task.words = 'x'; taskBox()");
  it.of("data.ask = { id: 'box1', quick: [], pressed: [] }; taskBox()");
  assert.deepEqual([at("ask").hidden, at("add").textContent, at("task").placeholder], [false, "Add as a task", "Ask anything"]);
  it.of("delete data.ask; taskBox()");
  assert.deepEqual([at("ask").hidden, at("add").textContent, at("task").placeholder], [true, "Send", "Message agent"]);
});

test("a topic's page has its issues and pull requests as links: https ones, as the Mac sends them", () => {
  const d = copy(made.phone), t = d.projects.flatMap((p) => p.topics).find((x) => !x.private);
  const long = `github:example/${"r".repeat(150)}#9`;
  t.items = [{ ref: "github:example/garden#7", url: "https://github.com/example/garden/issues/7" }, { ref: long, url: `https://github.com/example/${"r".repeat(150)}/issues/9` }, { ref: "local:12", url: "" },
    { ref: "github:example/older#1" }, { ref: "github:example/odd#1", url: "javascript:alert(1)" }];
  const it = phone(d), nodes = flat(it.of(`draw = () => {}; open.add(${JSON.stringify(`page:${t.id}:about`)}); topicView(projects().flatMap((p) => p.topics).find((x) => x.id === ${JSON.stringify(t.id)})).map((i) => i.make())`));
  const text = nodes.map((n) => n.textContent).join("\n"), links = nodes.filter((n) => n.tagName === "A");
  assert.ok(text.includes("What it is, notes and issues"));
  assert.deepEqual(links.map((a) => a.href), ["https://github.com/example/garden/issues/7", `https://github.com/example/${"r".repeat(150)}/issues/9`]);
  assert.ok(links.every((a) => a.textContent.length <= 80), "a long address is cut");
  for (const id of ["local:12", "github:example/older#1", "github:example/odd#1"]) assert.ok(text.includes(id), "what has no address to open is named by its id");
  delete t.items;
  const none = flat(phone(d).of(`draw = () => {}; open.add(${JSON.stringify(`page:${t.id}:about`)}); topicView(projects().flatMap((p) => p.topics).find((x) => x.id === ${JSON.stringify(t.id)})).map((i) => i.make())`));
  assert.ok(!none.some((n) => n.tagName === "A" || n.textContent.includes("github:example")));
});

test("an opened plan says which one it is: its key, with its project, and when it was asked", () => {
  const plan = { id: "garden:plan-7", rec: true, kind: "plan", private: false, project: "garden", title: "Plan 7", text: "Plan 7 is ready", summary: ["A shed."], plan: null, at: "2030-03-04T12:00:00Z", thread: [] };
  const it = phone({ ...copy(made.phone), cards: [plan] });
  it.page(it.of("all")); // stubs the draw
  const said = flat(it.of("opened('garden:plan-7')").all()).map((n) => n.textContent).join("\n");
  assert.match(said, /garden:plan-7/);
  assert.match(said, /Mar 4, \d{1,2}:00 [AP]M/);
});

test("All projects: only a stopped topic is there, so it doesn't say that nothing waits; one whose answer is about to be taken isn't there", () => {
  const list = { ...copy(made.phone), cards: [], tasks: { ...copy(made.phone.tasks), list: [] } }, page = (d) => { const it = phone(d); return it.page(it.of("all")).map((n) => n.textContent).join("\n"); };
  const stopped = list.projects.flatMap((p) => p.topics).filter((t) => t.state === "stopped");
  assert.ok(stopped.length);
  const nothing = /Nothing (needs|waits)/i;
  assert.match(page(list), /With the desk · /);
  assert.doesNotMatch(page(list), nothing);
  stopped.forEach((t) => { t.taking = true; });
  assert.doesNotMatch(page(list), /With the desk · /);
  assert.match(page(list), nothing);
});

test("All projects: a topic that is the user's or the desk's and has no card stands there, once", () => {
  const list = { ...copy(made.phone), cards: [], tasks: { ...copy(made.phone.tasks), list: [] } }, one = (title, state, of, more = {}) => ({ id: title, kind: "topic", title, state, list: of, line: "", place: 1, cards: [], sessions: [], steps: [], ...more });
  list.projects = [{ ...list.projects[0], cards: [], topics: [one("Built", "works", "stopped"), one("A day old", "works", "needs"), one("At a question", "needs", "needs"), one("Has a card", "needs", "needs", { cards: ["k1"] }), one("Runs", "works", "works"),
    { id: "p", kind: "topic", private: true, state: "needs", list: "needs", place: 2, title: "A private topic", line: "", steps: [], cards: [], sessions: [] }]}];
  const it = phone(list), text = it.page(it.of("all")).map((n) => n.textContent).join("\n");
  assert.match(text, /Needs you · 2\n[\s\S]*A day old[\s\S]*At a question[\s\S]*With the desk · 1\n[\s\S]*Built/);
  assert.doesNotMatch(text, /Has a card|Runs|A private topic/);
});

test("Move in the queue: what another order changes, then one press with the whole order; a private topic is neither shown nor sent", () => {
  const list = copy(made.phone), planned = (id, title, place) => ({ id, title, state: "planned", place, cards: [], steps: [], time: { words: "", walk: [0, 1, 3, 2] } });
  list.projects = [{ ...list.projects[0], topics: [planned("a".repeat(16), "Shed", 1), { kind: "topic", private: true, state: "planned", place: 2, title: "A private topic", line: "", steps: [], cards: [], sessions: [] }, planned("b".repeat(16), "Fence", 3)] }];
  const p = phone(list, { "gi-view": JSON.stringify({ on: "", draft: { what: "topic", group: "queue" } }) }), draw = () => p.page(p.of("all"));
  p.press(draw(), "Move");
  p.press(flat(draw()).filter((n) => n.className === "ed" && n.textContent.includes("Fence")), "Top");
  const sent = [];
  p.of("globalThis").fetch = async (url, how) => { sent.push(JSON.parse(how.body)); throw new Error("no server"); };
  assert.ok(flat(draw()).some((n) => n.textContent === "The order changes. The days come after Save."));
  p.press(draw(), "Save this order");
  assert.deepEqual([sent[0].id, sent[0].do, sent[0].words], ["b".repeat(16), "order", `${"b".repeat(16)} ${"a".repeat(16)} / 1 0`]);
});

test("Move in the queue: \"Sent\" is said only once it was, a refused Save says why, and the button is there again", async () => {
  const list = copy(made.phone), planned = (id, title, place) => ({ id, title, state: "planned", place, cards: [], steps: [], sessions: [], time: { words: "", walk: [0, 1, 3, 2] } });
  const [shed, fence] = ["a".repeat(16), "b".repeat(16)];
  list.projects = [{ ...list.projects[0], topics: [planned(shed, "Shed", 1), planned(fence, "Fence", 2)] }];
  const p = phone(list, { "gi-view": JSON.stringify({ on: "", draft: { what: "topic", group: "queue" } }) }), draw = () => p.page(p.of("all"));
  const has = (words) => flat(draw()).some((n) => n.textContent.includes(words)), done = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r)); };
  p.of("load = async () => {}");
  p.press(draw(), "Move");
  p.press(flat(draw()).filter((n) => n.className === "ed" && n.textContent.includes("Fence")), "Top");
  p.press(draw(), "Save this order"); // no server
  await done();
  assert.ok(!has("Sent."));
  assert.ok(has("Save this order"));
  p.of("globalThis").fetch = async () => ({ json: async () => ({ ok: true }) });
  p.press(draw(), "Save this order");
  await done();
  assert.ok(has("Sent. The Mac takes it within a minute."));
  assert.ok(!has("Save this order"));
  p.of("data").projects[0].topics[1].pressed = [{ id: "p1", do: "order", text: `${fence} ${shed} / 1 0`, at: new Date(Date.now() + 1000).toISOString(), state: "unused", why: "moved" }];
  assert.ok(!has("Sent."));
  assert.ok(has("Save this order"));
  assert.match(p.of("notUsed({ do: 'order', why: 'moved' })"), /the order had changed by then/);
});
