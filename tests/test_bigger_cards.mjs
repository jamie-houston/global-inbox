// Bigger cards: the switch, what stands on a card, and that a press does what it does on the opened thing. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { AGENT as AGENT_Q, CARDS, P, TOPICS, answers, python } from "./buttons_world.mjs";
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

const press = (p, what, count) => { p.ids(); p.view.shiftedAt = 0; // drawn, and a moment later
  p.click(`card:${what}`, count); };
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

const BOARD = answers.board, NOISE = ["cards", "projects-at-a-glance", "messages", "status", "board", "questions", "queue", "jobs", "mail", "show", "mixes"];
const commands = async (p) => { await p.settle(); for (const t of globalThis.fake.timers ?? []) t.fire(); await p.settle(); return JSON.stringify([globalThis.fake.ran.map(([, a]) => a).filter((a) => !NOISE.includes(a[0]) && !a.includes("seen")), globalThis.fake.commands]); };

test("every button of every kind of card runs what it runs on the opened card", async () => {
  let n = 0;
  const plain = answers.cards.items.map((i) => ({ ...i, private: false }));
  const all = plain.filter((i) => i.needs).map((i) => `c:${i.id}`).concat("q:g1");
  for (const pick of all) {
    const items = plain.filter((i) => `c:${i.id}` === pick), names = onCard(await tab({ items }), pick);
    assert.ok(names.length, `${pick} is no card`);
    for (const what of names.filter((x) => !["more", "read"].includes(x))) {
      const card = await tab({ items });
      press(card, `${pick} ${what}`);
      const got = [await commands(card), card.view.snoozing];
      const opened = await tab({ items });
      opened.view.open(pick, opened.cx);
      const c = lib.card(opened.view.data, pick, null), [id, value] = [what.split(":")[0], what.slice(what.indexOf(":") + 1)];
      const a = lib.onOpened(c, { id, value }), ids = opened.ids();
      const button = [`a-${a.id}`, `s-${a.id}`, a.action === "done" ? "a-done" : "", a.value === "close" ? "a-close" : ""].find((x) => ids.includes(x));
      assert.ok(button, `${pick} ${what}: ${ids.join(" ")}`);
      opened.click(button);
      assert.deepEqual(got, [await commands(opened), opened.view.snoozing], `${pick} ${what}`);
      n++;
    }
  }
  assert.ok(n > 15, String(n));
});

test("a family request's Do it stands under all of its words", () => {
  const items = [{ id: "t:r1", kind: "task", task: "r1", title: "W".repeat(60), request: "Pip", needs: true, buttons: { show: [{ id: "do-it", label: "Do it", main: true }], more: [] } }];
  assert.equal(lib.cardThing({ cards: { items } }, { projects: [] }, "c:t:r1", 64).title, items[0].title);
});

test("words with a hidden or odd break are read on the opened card", () => {
  for (const c of ["\r", "\u2028", "\t", "\u202e", "\u200b"]) assert.equal(lib.wholeWords(`Which${c}colour?`, 64), false, JSON.stringify(c));
});

test("a question's card says what it is about, as the opened one does", () => {
  const thing = (title) => lib.cardThing({ cards: { items: [question("short", "Shall it go?", { title })] } }, { projects: [] }, id("short"), 64);
  assert.equal(thing("The old fence").about, "The old fence");
  assert.equal(thing("Shall it go?").about, "");
});

test("a task of a private topic stays a line by its id: the one it is for too, and an agent's question on it", () => {
  const task = { id: "s1", title: "On it", buttons: { show: [{ id: "done", label: "Done" }], more: [] } };
  const data = { board: { columns: { todo: [task] } }, cards: { items: [{ id: "t:s1", kind: "task", task: "s1", title: "Renamed since", buttons: task.buttons }] },
    questions: [{ ...AGENT_Q }], queue: [{ id: "a1", attrs: { ref: "s1" } }] };
  const topic = (more) => ({ projects: [{ topics: [{ id: "x", name: "x", private: true, tasks: [], for: null, made: [], ...more }] }] });
  for (const pick of ["b:s1", "c:t:s1", "q:g1"]) {
    assert.ok(lib.cardThing(data, topic({}), pick, 64), pick);
    for (const how of [{ for: "s1" }, { made: ["s1"] }]) assert.equal(lib.cardThing(data, topic(how), pick, 64), null, `${pick} ${JSON.stringify(how)}`);
    assert.equal(lib.cardThing(data, null, pick, 64), null, `${pick}: which topics are private isn't known`);
  }
});

test("in the table of tasks too a press just after the list moved presses nothing", async () => {
  const p = await tab({ items: [], narrow: false });
  p.view.choose("tasks", p.cx);
  await p.settle();
  p.view.pick = null;
  const pick = p.ids().find((x) => x.startsWith("card:b:") && x.endsWith(" done"));
  p.view.shiftedAt = 0;
  p.view.data = { ...p.view.data, board: { ...BOARD, columns: { ...BOARD.columns, todo: [{ ...BOARD.columns.todo[0], id: "first", title: "A new one", due: "2020-01-01" }, ...BOARD.columns.todo] } } };
  p.click(pick);
  assert.equal(p.view.closing.size, 0);
});

test("a line that comes in between moves the list as well: a session, Working…, other buttons on a card above", async () => {
  const p = await tab();
  p.view.topics.show(null, p.cx, P, true);
  await p.settle();
  const [, t] = TOPICS.find(([name]) => name === "Planned"), moved = (change) => { p.ids(); p.view.shiftedAt = 0; change(); p.ids(); return p.view.shiftedAt > 0; };
  assert.equal(moved(() => {}), false);
  assert.equal(moved(() => { p.view.topics.busy = "x"; }), true);
  assert.equal(moved(() => { p.view.topics.busy = null; }), true);
  const rows = p.view.topics.data.projects[0].topics, own = rows.find((x) => x.name === t.name), was = own.sessions;
  assert.equal(moved(() => { own.sessions = [{ id: "new1", name: "shed", role: "impl", state: "works", step: 1, note: "open outside Herdr" }]; }), true);
  own.sessions = was;
  p.ids();
  assert.equal(moved(() => { own.buttons = { ...own.buttons, show: [{ id: "done", label: "Done" }] }; }), true);
});

test("a wait's card has the words its button is about, or Read it", () => {
  const card = (more) => lib.cardThing({ cards: { items: [{ id: "w:1", kind: "waits", title: "Garden shed", text: "Tell Pip the paint is in", buttons: { show: [{ id: "took", label: "I've passed it on" }], more: [] }, ...more }] } }, { projects: [] }, "c:w:1", 64);
  assert.deepEqual([card({}).title, card({}).about, card({}).buttons[0].id], ["Tell Pip the paint is in", "Garden shed", "took"]);
  for (const more of [{ text: "Tell Pip:\nit is in" }, { text: LONG }, { summary: ["And the brush."] }]) assert.deepEqual(card(more).buttons.map((b) => b.id), ["read"]);
});

test("words with an answer under them are drawn to their end, however wide", async () => {
  for (const [narrow, most] of [[true, 64], [false, 100]]) for (const text of ["W".repeat(most), "🏡".repeat(most / 2), "Wide words ".repeat(5).trim()]) {
    const p = await tab({ narrow, items: [question("short", text, { title: "The old fence" }), question("secret", "A made-up secret?", { private: true })] });
    assert.ok(onCard(p, id("short")).includes("answer:Green"), text);
    for (const words of [text, "The old fence"]) {
      const holds = []; walk(p.find(`row-${id("short")}`), (n) => { if (n?.kids?.includes(words)) holds.push(n); });
      assert.equal(holds.length, 1, words);
      assert.notEqual(typeof holds[0].max_h_, "number");
    }
  }
});

test("an opened card that gets longer moves what is under it", async () => {
  const p = await tab({ narrow: false }); // its card stands open in the list
  assert.ok(p.ids().includes("card"));
  p.view.shiftedAt = 0;
  p.ids();
  assert.equal(p.view.shiftedAt, 0);
  const items = p.view.data.cards.items.map((i) => (i.id === `q:${P}:secret` ? { ...i, thread: [{ who: "claude", text: "More on it", at: 1 }] } : i));
  p.view.data = { ...p.view.data, cards: { ...p.view.data.cards, items } };
  p.ids();
  assert.ok(p.view.shiftedAt > 0);
});

test("an agent's question whose task isn't read may have a report or a proof: Read it", () => {
  const ids = (queue) => lib.cardThing({ questions: [{ ...AGENT_Q, title: "Which nails?", text: "" }], queue }, { projects: [] }, "q:g1", 64).buttons.map((b) => b.id);
  assert.ok(ids(answers.queue).includes("answer"));
  assert.equal(ids([])[0], "read");
});

test("the popup menu, which has no list, draws its buttons", async () => {
  const p = await tab(), menu = new p.view.constructor();
  globalThis.fake.props = { menu: { options: lib.whoseOptions(p.view.data), current: lib.ALL } };
  menu.init({}, p.cx);
  const ids = []; walk(menu.render(p.cx), (n) => n?.id_ && ids.push(n.id_));
  assert.ok(ids.includes("whose-all"));
});

test("a draw that was broken off is drawn again at once, as lines, and a long page has no cards: nothing that waits is lost", async () => {
  const p = await tab({ items: Array.from({ length: 24 }, (_, n) => question(`n${n}`, `Question ${n}?`)) });
  const n = () => { p.view.unfolded.set("needs:all", 100); const ids = p.ids(); return [ids.filter((x) => x.endsWith(" answer:Green")).length, ids.filter((x) => x.startsWith("row-c:")).length]; };
  const [most, all] = n();
  assert.ok(most > 10 && most <= lib.CARDS_MOST, String(most));
  p.view.topics.draw = ((was) => function () { p.view.topics.draw = was; throw new Error("interrupted"); })(p.view.topics.draw);
  globalThis.fake.timers = [];
  let again = 0;
  const { notify } = p.cx;
  p.cx.notify = () => again++;
  assert.throws(() => p.ids());
  for (const t of globalThis.fake.timers) t.fire();
  await p.settle();
  p.cx.notify = notify;
  assert.equal(again, 1);
  assert.deepEqual(n(), [0, all]);
  assert.deepEqual(n(), [most, all]); // that one ended, so the cards are back
  p.view.linesDrawn = lib.ROWS_MOST + 1;
  assert.deepEqual(n(), [0, all]);
});

test("a long answer on a button stays inside its card", async () => {
  const p = await tab();
  const button = p.find(`card:${id("short")} answer:Green`);
  assert.equal(button.max_w_full_, true);
  assert.equal(button.min_w_, 0);
});

test("More on a card shows more there, and each of those runs what it runs on the opened card", async () => {
  const items = answers.cards.items.filter((i) => i.id === "t:tdate"), pick = "c:t:tdate";
  const unfold = async () => { const p = await tab({ items }); p.view.pick = null; press(p, `${pick} more`); await p.settle(); return p; };
  const p = await tab({ items }), shut = onCard(p, pick);
  press(p, `${pick} more`);
  await p.settle();
  assert.notEqual(p.view.pick, pick, "More doesn't open the card");
  const under = onCard(p, pick).filter((x) => !shut.includes(x));
  assert.deepEqual(onCard(p, pick).slice(0, shut.length), shut, "what stood there still does, so a second press at the same spot runs nothing");
  assert.ok(under.length, onCard(p, pick).join(" "));
  press(p, `${pick} more`);
  assert.deepEqual(onCard(p, pick), shut);
  for (const what of under) {
    const card = await unfold();
    press(card, `${pick} ${what}`);
    const got = [await commands(card), card.view.snoozing, card.view.changing ?? null];
    const opened = await tab({ items });
    opened.view.open(pick, opened.cx);
    opened.ids();
    opened.click("card-more");
    const id = what === "doing" ? "alone" : what, button = opened.ids().find((x) => x === `s-${id}` || x === id || x === `a-${id}`);
    assert.ok(button, `${what}: ${opened.ids().join(" ")}`);
    opened.click(button);
    assert.deepEqual(got, [await commands(opened), opened.view.snoozing, opened.view.changing ?? null], what);
  }
});

test("Put off under a topic card's More opens the topic with its times in sight", async () => {
  const p = await tab();
  const found = p.view.topics.data.projects.flatMap((x) => x.topics).find((t) => t.private === false && t.state !== "done" && t.buttons?.show.length && t.buttons.more.some((b) => b.ask) && p.ids().includes(`card:topic:${t.name} more`));
  assert.ok(found, "no such card drawn");
  press(p, `topic:${found.name} more`);
  press(p, `topic:${found.name} ${found.buttons.more.find((b) => b.ask).id}`);
  await p.settle();
  assert.ok(p.ids().some((x) => x.startsWith("topic-off-")), p.ids().join(" "));
});

test("each button of a task's card in the list runs its own, and Not on it never opens Put off", () => {
  for (const i of answers.cards.items.filter((i) => ["task", "step"].includes(i.kind) && i.buttons && !i.request)) {
    const card = lib.card({ cards: answers.cards, board: answers.board, questions: [] }, `c:${i.id}`, null);
    for (const b of [...i.buttons.show, ...i.buttons.more]) assert.equal(lib.onOpened(card, b)?.id, b.id === "doing" ? "alone" : b.id, `${i.id} ${b.id}`);
  }
});
