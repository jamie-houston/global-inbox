// Bigger cards: the switch, what stands on a card, and that a press does what it does on the opened thing. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { CARDS, P, TOPICS, answers, python } from "./buttons_world.mjs";
import { open } from "./mail_harness.mjs";

const lib = await import("../screens/task-list/lib.js");
globalThis.fetch = async () => { throw new Error("no server"); };

/** Every row of the table as `of` gives it when nothing is left out. */
const ROWS = python(`
rows = []
for (kind, state), row in buttons.TABLE.items():
    thing = {"steps": [{"n": 1, "name": "The walls", "done": False}], "sessions": [{"state": "works", "args": ["resume", "a"]}, {"state": "ended", "args": ["resume", "b"]}], "choices": ["Approve", "No"] if state == "small change" else ["Green", "Brown"], "ask": "todo" if state == "try" else None}
    show, more = ([b for w in buttons.words(half) for b in buttons.made(kind, state, w, thing)] for half in row.split("|"))
    rows.append([kind, state, {"show": show, "more": more}])
print(json.dumps(rows))`, null);

test("a card has the buttons in sight of the opened thing, for every row of the table", () => {
  for (const [kind, state, buttons] of ROWS) {
    const show = buttons.show.filter((b, n) => !("box" in b) && !(n && "box" in buttons.show[n - 1]));
    const got = lib.cardButtons(buttons, { plan: state === "plan" }).map((b) => b.id);
    const gated = state === "plan" || state === "small change";
    const want = gated ? ["read", ...show.filter((b) => b.id === "off").map((b) => b.id)] : [...show.map((b) => b.id), ...(buttons.more.length ? ["more"] : [])];
    assert.deepEqual(got, want, `${kind} ${state}`);
  }
});

test("words that aren't whole get no answer", () => {
  const buttons = { show: [{ id: "answer", label: "Green", value: "Green" }, { id: "off", label: "Put off", ask: [] }], more: [] };
  assert.deepEqual(lib.cardButtons(buttons, { whole: false }).map((b) => b.id), ["read", "off"]);
  assert.equal(lib.wholeWords("Which colour?", 64), true);
  for (const text of ["x".repeat(65), "Two\nlines", "See [this](https://example.invalid/a)", ""]) assert.equal(lib.wholeWords(text, 64), false, text);
});

const question = (key, text, more = {}) => ({ id: `q:${P}:${key}`, kind: "question", project: `project:${P}`, group: "needs", needs: true, title: "Garden shed", text, short: text.slice(0, 30), key: `${P}:${key}`,
  ask: "choose", choices: ["Green", "Brown"], actions: [], thread: [], private: false, at: new Date(Date.now() - 6e5).toISOString(),
  buttons: { show: [{ id: "answer", label: "Green", value: "Green", main: true }, { id: "answer", label: "Brown", value: "Brown" }], more: [{ id: "off", label: "Put off", ask: [["1 week", "week"]] }] }, ...more });
const LONG = `Which colour shall the door of the shed be, ${"seen from the house and ".repeat(6)}from the road?`;
const ITEMS = [question("short", "Which colour?"), question("long", LONG),
  question("plan", "The plan is ready", { kind: "plan", ask: "plan", buttons: { show: [{ id: "approve", label: "Approve all", main: true }], more: [] } }),
  question("small", "May it go in?", { buttons: { show: [{ id: "answer", label: "Approve", value: "Approve" }, { id: "answer", label: "No", value: "No" }], more: [] } }),
  question("secret", "A made-up secret?", { private: true })];

const walk = (n, f) => { f(n); for (const k of n?.kids ?? []) walk(k, f); };
const tab = async ({ items = ITEMS, cards = true, narrow = true } = {}) => {
  const p = await open(async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] === "cards" ? JSON.stringify({ ...answers.cards, items, snoozed: [] })
    : args[0] === "projects-at-a-glance" ? JSON.stringify({ ...answers[args[0]], cards: { ...answers.cards, items, snoozed: [] } })
    : args[0] in answers ? JSON.stringify(answers[args[0]]) : "" }), "topics", {});
  await p.settle();
  p.view.narrow = narrow;
  p.view.asCards = cards;
  p.view.topics.inside = true; // in the column, the list is a page of its own
  p.view.unfolded.set("needs:all", 100);
  if (p.ids().includes("back")) p.click("back"); // in the column the first card stands open by itself
  if (!narrow) p.view.pick = id("secret"); // wide, the picked one opens in its place; the others are cards
  p.ids(); // drawn as it now stands
  return p;
};
/** The ids of the buttons of one thing's card. */
const onCard = (p, id) => p.ids().filter((x) => x.startsWith(`card:${id} `)).map((x) => x.slice(`card:${id} `.length));
const id = (key) => `c:q:${P}:${key}`;

test("the switch is off until turned on, and only then is it saved", async () => {
  const p = await tab({ cards: false });
  assert.equal(p.ids().some((x) => x.startsWith("card:")), false);
  p.view.save();
  assert.equal("cards" in globalThis.fake.shared["needs-me.view"], false);
  p.view.views.shaping.open("edit");
  p.click("cards-on");
  assert.equal(globalThis.fake.shared["needs-me.view"].cards, true);
  p.click("cards-off");
  assert.equal("cards" in globalThis.fake.shared["needs-me.view"], false);
});

test("a plan, a small change and a cut question have no yes on them, narrow and wide", async () => {
  for (const narrow of [true, false]) {
    const p = await tab({ narrow });
    assert.deepEqual(onCard(p, id("short")), ["answer:Green", "answer:Brown", "more"]);
    for (const key of ["long", "plan", "small"]) assert.deepEqual(onCard(p, id(key)), ["read"], `${key} ${narrow}`);
    assert.deepEqual(onCard(p, id("secret")), []);
  }
});

const press = (p, what, count) => { p.view.shiftedAt = 0; p.click(`card:${what}`, count); };
const ran = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => ["answer", "snooze", "topic", "resume", "done", "ask", "open"].includes(a[0]) && !a.includes("seen"));

test("an answer on a card is held as on the opened card, and runs once", async () => {
  const p = await tab();
  globalThis.fake.holding = true;
  press(p, `${id("short")} answer:Green`);
  press(p, `${id("short")} undo`);
  for (const t of globalThis.fake.timers ?? []) t.fire();
  await p.settle();
  assert.deepEqual(ran(), []);
  globalThis.fake.holding = false;
  press(p, `${id("short")} answer:Green`, 2);
  await p.settle();
  assert.deepEqual(ran(), []);
  press(p, `${id("short")} answer:Green`);
  await p.settle();
  assert.deepEqual(ran(), [["answer", `${P}:short`, "Green"]]);
});

test("Read it opens the card, and nothing runs", async () => {
  const p = await tab();
  press(p, `${id("long")} read`);
  await p.settle();
  assert.equal(p.view.pick, id("long"));
  assert.deepEqual(ran(), []);
});

test("a list that moved just before a press presses nothing", async () => {
  const p = await tab();
  p.ids();
  p.view.data.cards.items.unshift(question("new", "Which nails?"));
  p.ids(); // drawn anew: everything under the new one is elsewhere
  p.click(`card:${id("short")} answer:Green`);
  await p.settle();
  assert.deepEqual(ran(), []);
  press(p, `${id("short")} answer:Green`);
  await p.settle();
  assert.equal(ran().length, 1);
});

/** A page as drawn, as words: ids and texts in order. */
const drawnAs = (node) => { const out = []; walk(node, (n) => out.push(typeof n === "string" ? n : n?.id_ ?? "·")); return out.join("|"); };

test("private things are drawn the same with the switch on", async () => {
  const p = await tab();
  const [, secretTopic] = TOPICS.find(([name]) => name === "Private");
  const secret = () => { const box = globalThis.fake.el(); p.view.placed = []; for (const t of [p.view.entry({ row: { id: id("secret"), dot: "red", title: "A made-up secret?", right: "" } })]) box.child(t); return drawnAs(box); };
  const session = () => { const box = globalThis.fake.el(); p.view.topics.sessions(box, "x", { live: [{ id: "s", name: "a private session", words: "open", on: true, private: true, button: "Go to session", args: ["resume", "s"] }], earlier: [] }); return drawnAs(box); };
  // its topic, on its project's page, and a task on it
  const onIt = (isPrivate) => lib.oneDraw(() => lib.cardThing({ ...p.view.data, board: { columns: { todo: [{ id: "s1", title: "On it", buttons: { show: [{ id: "done", label: "Done" }] } }] } } },
    { projects: [{ topics: [{ id: "x", name: "x", private: isPrivate, tasks: ["On it"] }] }] }, "b:s1", 64));
  assert.ok(onIt(false), "the task of an ordinary topic has a card");
  assert.equal(onIt(true), null);
  p.view.placed = [];
  p.view.cardsDrawn = 0;
  assert.equal(p.view.topics.topicCard(secretTopic.name, P, { dot: "red", title: secretTopic.name, line: "", side: "" }), null);
  const on = [secret(), session()];
  p.view.asCards = false;
  assert.deepEqual([secret(), session()], on);
});

test("a topic's card runs what its page runs", async () => {
  const p = await tab();
  p.view.topics.show(null, p.cx, P, true);
  await p.settle();
  p.ids();
  const [, t] = TOPICS.find(([name]) => name === "Planned");
  press(p, `topic:${t.name} start`);
  await p.settle();
  assert.deepEqual(ran(), [["topic", "--", "start", t.name]]);
});

test("a task's card runs what its opened card runs", async () => {
  const items = answers.cards.items.filter((i) => i.id === "t:tdate"), first = await tab({ items });
  assert.equal(items.length, 1);
  const pick = first.ids().find((x) => x.startsWith("card:c:t:tdate "))?.split(" ")[0].slice("card:".length);
  const names = onCard(first, pick);
  assert.ok(names.includes("done") && names.length > 2, names.join(" "));
  const after = async (p) => { await p.settle(); for (const t of globalThis.fake.timers ?? []) t.fire(); await p.settle(); return JSON.stringify(globalThis.fake.ran.map(([, a]) => a).filter((a) => !["cards", "projects-at-a-glance", "messages", "status", "board", "questions", "queue", "jobs", "mail", "show"].includes(a[0]))); };
  for (const what of names.filter((n) => n !== "more")) {
    const card = await tab({ items });
    press(card, `${pick} ${what}`);
    const got = [await after(card), card.view.snoozing];
    assert.ok(got[0] !== "[]" || got[1], `${what} did nothing`);
    const opened = await tab({ items });
    opened.view.open(pick, opened.cx);
    const button = opened.ids().find((x) => x === `s-${what === "doing" ? "alone" : what}` || x === `s-${what}` || x === `show-${what}` || x === what || x.endsWith(`-${what}`) && !x.startsWith("card:"));
    assert.ok(button, `${what}: ${opened.ids().join(" ")}`);
    opened.click(button);
    assert.deepEqual(got, [await after(opened), opened.view.snoozing], what);
  }
});

test("the table of tasks is cards too, with no columns over them", async () => {
  const items = answers.cards.items.filter((i) => i.id === "t:tdate");
  const p = await tab({ items, narrow: false });
  p.view.choose("tasks", p.cx);
  await p.settle();
  p.view.pick = null;
  const ids = p.ids(), carded = ids.filter((x) => x.startsWith("card:b:"));
  assert.ok(carded.length, ids.join(" "));
  assert.equal(ids.some((x) => x.startsWith("col-")), false);
  const pick = carded[0].split(" ")[0].slice("card:".length);
  p.click(`row-${pick}`);
  await p.settle();
  assert.equal(p.view.pick, pick);
  p.ids();
  p.click(`row-${pick}`); // a second press shuts it, as on a line
  await p.settle();
  assert.equal(p.view.pick, null);
  p.view.asCards = false;
  assert.ok(p.ids().some((x) => x.startsWith("col-")));
  assert.equal(p.ids().some((x) => x.startsWith("card:")), false);
});
