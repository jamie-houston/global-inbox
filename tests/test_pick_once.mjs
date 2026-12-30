// A project picked once ("All projects ▾", off until switched on): every list then shows only that project. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const now = Math.floor(Date.now() / 1000), ago = (min) => new Date(Date.now() - min * 60000).toISOString();
const go = (id) => ({ button: "Go to session", args: ["resume", id] });
const sess = (id, name, state) => ({ id, name, role: "impl", state, step: null, ...go(id) });
const run = (id, name, state, project, more = {}) => ({ id, name, role: "impl", state, project, since: now - 600, private: false, at: [], ...go(id), ...more });
const topic = (project, name, sessions) => ({ id: name, name, title: name, state: "works", private: false, for: null, since: null, line: "", cards: [], steps: [], sessions, buttons: {}, about: "", tasks: [], made: [], page: { new: 0 } });
const page = (project, sessions, topics) => ({ project, queue: false, cards: [], done: 0, state: "works", first: "", topics, sessions });
const line = (project, name) => ({ project, area: null, name, rest: "works", first: "", side: "" });

const PROJECTS = ["garden", "kitchen"];
const GLANCE = {
  projects: [
    page("garden", [sess("s-loose", "wanderer", "waits")], [topic("garden", "shed", [sess("s-paint", "painter", "works")])]),
    page("kitchen", [], [topic("kitchen", "oven", [sess("s-cook", "cook", "waits"), sess("s-taste", "taster", "waits")])])],
  loose: [], lines: [line("garden", "Garden"), line("kitchen", "Kitchen")], stands: {},
  running: [run("s-loose", "wanderer", "waits", "garden"), run("s-paint", "painter", "works", "garden"), run("s-cook", "cook", "waits", "kitchen"), run("s-taste", "taster", "waits", "kitchen"),
    run("s-desk", "front desk", "waits", "", { role: "desk" }),
    // private, of the garden, and on no page of it: it may not turn up in the garden's picked list
    run("s-hidden", "a private session", "waits", "garden", { private: true })],
};
const card = (key, project, text) => ({ id: `q:${project}:${key}`, kind: "question", project: `project:${project}`, group: "needs", needs: true, waits_for_reply: false, title: project, text, short: text, key: `${project}:${key}`, ask: "yesno", choices: [], buttons: [], actions: [] });
const CARDS = { items: [card("a", "garden", "Green door?"), card("b", "kitchen", "Gas or electric?"), card("c", "kitchen", "Which tiles?")],
  projects: PROJECTS.map((p) => ({ id: `project:${p}`, name: p, label: p, area: "home" })), snoozed: [] };
const person = { name: "robin", kind: "person" }, session = { name: "session", kind: "agent" };
const msg = (id, project, text, more = {}) => ({ id, at: ago(30), kind: "answer", from: person, to: session, text, about: "", key: null, task: null, project, state: "answered", says: "", over: false, session: null, ...more });
const MESSAGES = [msg("m1", "garden", "Plant the beans"), msg("m2", "kitchen", "Buy the oven"), msg("m3", "", "Nobody's project"),
  msg("m4", "kitchen", "Oven or hob?", { read: ago(20), came: { at: ago(5), text: "Oven" } })];

function exec({ glance = GLANCE, cards = CARDS } = {}) {
  return async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "projects-at-a-glance" ? JSON.stringify({ ...glance, cards }) :
    args[0] === "cards" ? JSON.stringify(cards) : args[0] === "questions" || args[0] === "queue" ? "[]" : args[0] === "board" ? JSON.stringify({ columns: {}, facets: { projects: [] } }) : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] === "messages" ? JSON.stringify({ messages: MESSAGES }) : "" });
}

async function tab({ on = true, sessions = on, proj = null, word = "topics", world = {}, shared = {}, herdr = {} } = {}) {
  const view = { word, ...(on && { pickOne: true }), ...(sessions && { sessions: true }), ...(proj && { proj }), ...shared };
  const p = await open(exec(world), word, { terminals: [], ...herdr, shared: { "needs-me.view": view } });
  await p.settle();
  return p;
}
const to = (p, word) => p.view.choose(word, p.cx);
const sessionIds = (p) => { to(p, "sessions"); p.ids(); return p.view.placed.filter((x) => typeof x === "string" && /^s-[a-z]+$/.test(x)).sort(); };
const messageIds = (p) => { to(p, "messages"); return p.view.messages().map((m) => m.id).sort(); };
/** The number the red line says are for you elsewhere; 0: it says none. */
const more = (p) => Number(p.text().match(/(\d+) more for you/)?.[1] ?? 0);

test("switch off: no line, nothing narrowed, nothing saved", async () => {
  const p = await tab({ on: false, proj: "garden" });
  assert.equal(p.ids().includes("pick-open"), false);
  to(p, "messages");
  assert.equal(p.view.messages().length, 4);
  p.view.save();
  assert.equal("pickOne" in globalThis.fake.shared["needs-me.view"], false);
  assert.equal(p.view.topics.proj, "garden", "the open page works as before");
});

test("for each project, each list has that project's things, and picked plus more is the whole number", async () => {
  const all = await tab();
  const whole = { projects: 3, sessions: 5, messages: 4 }; // of sessions: those that wait; of messages the reply not opened is the one for you
  assert.equal(sessionIds(all).length, 6);
  assert.equal(messageIds(all).length, whole.messages);
  for (const [project, needs, sessions, waits, messages, replies] of [["garden", 1, ["s-loose", "s-paint"], 1, ["m:s:m1"], 0], ["kitchen", 2, ["s-cook", "s-taste"], 2, ["m:s:m2", "m:s:m4"], 1]]) {
    const p = await tab({ proj: project });
    assert.ok(p.text().includes(`Needs you · ${needs}`), `${project}: its page`);
    assert.equal(needs + more(p), whole.projects, `${project}: projects`);
    assert.deepEqual(sessionIds(p), sessions, project);
    assert.equal(waits + more(p), whole.sessions, `${project}: sessions`);
    assert.deepEqual(messageIds(p), messages, project);
    assert.equal(replies + more(p), 1, `${project}: replies not opened`);
  }
});

test("the pick is the same after another word, a restart, and in Details", async () => {
  const p = await tab();
  p.click("pick-open");
  p.click("pick-kitchen");
  assert.equal(p.view.picked, "kitchen");
  for (const word of ["sessions", "messages", "mail", "topics", "tasks"]) {
    to(p, word);
    assert.equal(p.view.picked, "kitchen", word);
    assert.ok(p.text().includes("Project: Kitchen"), word);
  }
  p.view.save();
  const kept = globalThis.fake.shared["needs-me.view"];
  assert.equal(kept.pickOne, true);
  assert.equal((await tab({ shared: kept, on: false })).view.picked, "kitchen", "after a restart");
  p.view.main = true; // cards and topics open in Details
  p.view.show("c:q:garden:a", p.cx);
  p.view.topics.show("shed", p.cx, "garden", true);
  assert.equal(p.view.picked, "kitchen", "what opens in Details leaves the list's pick");
  p.view.main = false;
  p.click("pick-clear");
  assert.equal(p.view.picked, null);
  assert.ok(p.text().includes("All projects ▾"));
});

test("a project that is gone or renamed clears the pick and says so", async () => {
  const p = await tab({ proj: "attic" });
  assert.equal(p.view.topics.proj, null);
  assert.ok(p.text().includes("is gone or has another name"));
});

test("a reading that failed clears no pick", async () => {
  const p = await tab({ proj: "attic", world: { glance: { ...GLANCE, lines: [] }, cards: null } });
  assert.equal(p.view.topics.proj, "attic");
});

test("a private session is in the picked list only if it is on that project's page", async () => {
  const p = await tab({ proj: "garden" });
  assert.equal(sessionIds(p).includes("s-hidden"), false);
  const on = { ...GLANCE, projects: [{ ...GLANCE.projects[0], sessions: [...GLANCE.projects[0].sessions, sess("s-hidden", "a private session", "waits")] }, GLANCE.projects[1]] };
  assert.equal(sessionIds(await tab({ proj: "garden", world: { glance: on } })).includes("s-hidden"), true);
  assert.equal(sessionIds(await tab({ proj: "kitchen", world: { glance: on } })).includes("s-hidden"), false);
});

test("the line under the words is there with a pick whatever it counts, and Mail says it stays whole", async () => {
  const p = await tab({ proj: "garden" });
  assert.ok(p.ids().includes("pick-else"));
  const none = await tab({ proj: "garden", world: { cards: { ...CARDS, items: [CARDS.items[0]] } } });
  assert.ok(none.ids().includes("pick-else"), "it keeps its room, so no line moves under a press");
  assert.ok(none.text().includes("Nothing else waits for you"));
  to(p, "mail");
  assert.ok(p.text().includes("Mail belongs to no project"));
  p.click("pick-clear");
  assert.ok(!p.text().includes("Mail belongs to no project"));
});

test("Messages: a project chosen in Filter is the pick; an area clears it", async () => {
  const p = await tab({ word: "messages" });
  p.view.setWhose({ kind: "project", value: "project:kitchen" }, p.cx);
  assert.equal(p.view.picked, "kitchen");
  assert.deepEqual(p.view.messages().map((m) => m.id).sort(), ["m:s:m2", "m:s:m4"]);
  p.view.setWhose({ kind: "area", value: "home" }, p.cx);
  assert.equal(p.view.picked, null);
});

test("switching off clears the pick", async () => {
  const p = await tab();
  p.view.views.shaping.open("edit");
  p.click("pick-off");
  assert.equal("pickOne" in globalThis.fake.shared["needs-me.view"], false);
  p.click("pick-on");
  assert.equal(globalThis.fake.shared["needs-me.view"].pickOne, true);
  const q = await tab({ proj: "garden" });
  q.view.showPick(false, q.cx);
  assert.equal(q.view.topics.proj, null);
});

test("narrow: \"‹ Projects\" clears the pick", async () => {
  const p = await tab({ proj: "garden" });
  p.view.narrow = true;
  p.view.topics.inside = true;
  p.view.pick = null;
  p.click("back");
  assert.equal(p.view.picked, null);
});

test("alone, without the list of sessions; and together with it and the bigger cards", async () => {
  const alone = await tab({ proj: "garden", sessions: false });
  assert.equal(alone.ids().includes("w-sessions"), false);
  assert.deepEqual(messageIds(alone), ["m:s:m1"]);
  const both = await tab({ proj: "garden", shared: { cards: true } });
  assert.ok(both.text().includes("Needs you · 1"));
  assert.deepEqual(sessionIds(both), ["s-loose", "s-paint"]);
});

test("a list of projects that changed just before a press takes no press", async () => {
  const p = await tab();
  p.click("pick-open");
  p.ids(); // drawn open
  p.view.topics.data = { ...p.view.topics.data, lines: [...p.view.topics.data.lines, line("attic", "Attic")] };
  p.ids();
  p.click("pick-kitchen");
  assert.equal(p.view.picked, null);
  p.view.pickMoved = 0;
  p.click("pick-kitchen");
  assert.equal(p.view.picked, "kitchen");
});

test("a card's link to another project's card opens it and leaves the pick", async () => {
  const p = await tab({ proj: "garden" });
  await p.view.follow({ name: "kitchen:b", pick: "c:q:kitchen:b" }, p.cx);
  await p.settle();
  assert.equal(p.view.picked, "garden");
  assert.equal(p.view.pick, "c:q:kitchen:b");
  assert.ok(p.text().includes("Gas or electric?"));
});

test("a pick goes through what waits only once more than the switch off does", async () => {
  const items = Array.from({ length: 200 }, (_, i) => card(`x${i}`, "kitchen", "Which tiles?"));
  const looked = async (on) => {
    const p = await tab({ on, sessions: false, proj: "garden", world: { cards: { ...CARDS, items } } });
    let n = 0;
    const was = p.view.gone.bind(p.view);
    p.view.gone = (l) => (n++, was(l));
    p.ids();
    return n;
  };
  const off = await looked(false), on = await looked(true);
  assert.ok(on - off <= 210, `${off} off, ${on} on`); // 200 things, each asked about once
});

// --- from the review ---

const NEWS = { ...GLANCE, projects: [{ ...GLANCE.projects[0], new: 1, since: now - 900, read: now }, GLANCE.projects[1]] };
const seen = () => globalThis.fake.ran.filter(([, args]) => args.includes("seen")).length;

test("a pick under another word says nothing was looked at: what is new on the project's page stays new", async () => {
  const p = await tab({ word: "sessions", world: { glance: NEWS } });
  p.click("pick-open");
  p.click("pick-garden");
  to(p, "messages");
  to(p, "mail");
  await p.settle();
  assert.equal(seen(), 0);
  to(p, "topics"); // the page is in sight now
  to(p, "messages");
  await p.settle();
  assert.equal(seen(), 1);
});

test("a project picked under another word has the box on its page at once", async () => {
  const p = await tab({ word: "sessions" });
  p.click("pick-open");
  p.click("pick-garden");
  to(p, "topics");
  assert.ok(p.view.inputs.has("box:garden"));
});

test("Show all shows all: no area left in Messages, no view left in Projects", async () => {
  const p = await tab({ word: "messages" });
  p.view.setWhose({ kind: "area", value: "work" }, p.cx);
  p.click("pick-open");
  p.click("pick-garden");
  p.click("pick-more");
  assert.equal(p.view.messages().length, 4);
  const q = await tab();
  q.view.choose("tasks", q.cx);
  assert.equal(q.view.allTasks, true);
  q.click("pick-open");
  q.click("pick-garden");
  q.click("pick-more");
  assert.equal(q.view.picked, null);
  assert.equal(q.view.allTasks, false);
  assert.ok(q.text().includes("Gas or electric?"));
});

test("that a project is gone is said once, not again after the next pick", async () => {
  const p = await tab({ proj: "attic" });
  p.view.topics.show(null, p.cx, "garden", true); // pressed in the list
  p.text();
  p.click("pick-clear");
  assert.equal(p.text().includes("is gone or has another name"), false);
  const q = await tab({ proj: "attic" });
  q.view.topics.show(null, q.cx, "garden", true);
  q.text();
  q.view.narrow = q.view.topics.inside = true;
  q.view.pick = null;
  q.click("back");
  assert.equal(q.text().includes("is gone or has another name"), false);
});

test("narrow: a line that shows under a pick opens, also a question from the box on no project", async () => {
  const p = await tab({ word: "messages", proj: "garden" });
  p.view.narrow = true;
  const m = p.view.data.said.mine.messages.find((x) => x.id === "m3");
  const was = globalThis.viewRules.boxUnder;
  globalThis.viewRules.boxUnder = (x) => (x.message === "m3" ? { words: "On its way…" } : was(x));
  try {
    assert.ok(m && p.view.messages().some((x) => x.id === "m:s:m3"), "it shows");
    p.view.open("m:s:m3", p.cx);
    assert.equal(p.view.cardOpen(), true);
  } finally { globalThis.viewRules.boxUnder = was; }
});

test("the open list of projects closes after two draws in a row that Herdr broke off", async () => {
  const p = await tab();
  p.click("pick-open");
  p.view.cut = 1; // one: drawn again as it was
  p.view.render(p.cx);
  assert.equal(p.view.choosingPick, true);
  p.view.cut = 2;
  p.view.render(p.cx);
  assert.equal(p.view.choosingPick, false);
});
