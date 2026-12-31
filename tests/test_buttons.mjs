// Which buttons a card has on the Mac: the real panels draw every kind in every state, and each is compared with the story's table:
// words, order, which is the main one, what is under More. The phone's half is in page_check.mjs. Made-up data (buttons_world.mjs).
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { AGENT, BOX, CARDS, OFF, P, SAID, TASKS, TOPICS, WANTED, answers, phone } from "./buttons_world.mjs";
import { open } from "./mail_harness.mjs";

const lib = await import("../screens/task-list/lib.js"), Details = (await import("../screens/view-details/main.js")).default;
globalThis.fetch = async () => { throw new Error("no server"); };
const tab = async (herdr = {}) => {
  const p = await open(async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in answers ? JSON.stringify(answers[args[0]]) : "" }), "topics", herdr);
  await p.settle();
  return p;
};
const DAY = new Date(Date.now() + 864e5).toLocaleDateString("en-CA");
const words = (n) => (typeof n === "string" ? n : (n?.kids ?? []).map(words).join(" ")).trim();
// what is on a card or page and isn't one of its buttons: the lines of other things, a plan's parts and folds, the way back
const NOT = /^(row-|at-|before$|topics-back$|part-|mark-|pick-|rest-|session-|live-|file-|earlier-|topic-t|card-q|project-|new-here|news|back-|plan-fold|fold-|w-|m-|card-topic$|copy-link$|card-link$|card-of-)/; // "Copy link" and a card's "More", which has only that, are no buttons of the table (test_address.mjs)
const walk = (n, out = []) => {
  if (n?.click && n.id_ && !NOT.test(n.id_)) out.push((n.border === "accent" ? "*" : "") + words(n));
  if (n?.value && !n.kids) out.push("[]");
  if (n?.id_ === "says") out.push(`(${words(n)})`);
  for (const k of n?.kids ?? []) walk(k, out);
  return out;
};
const el = () => globalThis.fake.el();
const cut = (all, more) => { const at = all.findIndex((x) => /^\*?(More|Less)/.test(x)); return { show: at < 0 ? all : all.slice(0, at), more: more && at >= 0 ? all.slice(at + 1) : [] }; };

/** A topic's own buttons, closed and with More open. `draw`: the page into a box. */
const ofTopic = (p, name) => {
  const draw = () => { const box = el(); p.view.pick = null; p.view.topics.one(box, name); return walk(box); };
  p.view.topics.more = name;
  const out = cut(draw(), true);
  p.view.topics.more = null;
  assert.deepEqual(cut(draw(), true).show, out.show);
  return out;
};

test("every topic, in its page, is as in the table", async () => {
  const p = await tab();
  for (const [state, t] of TOPICS) {
    p.view.topics.show(t.name, p.cx, P);
    await p.settle();
    assert.deepEqual(ofTopic(p, t.name), WANTED[`Topic: ${state}`].mac, state);
  }
});

test("Put off asks how long, and each button runs its command", async () => {
  const p = await tab(), ran = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => a[0] !== "topic" || !a.includes("seen"));
  const press = async (name, ...ids) => { p.view.topics.show(name, p.cx, P); p.view.pick = null; await p.settle(); for (const id of ids) { p.view.movedAt = 0; p.click(id); await p.settle(); } const last = ran().filter((a) => ["topic", "ask", "resume"].includes(a[0])).at(-1); globalThis.fake.ran.length = 0; return last; };
  assert.deepEqual(await press("t-planned", "topic-start"), ["topic", "--", "start", "t-planned"]);
  const off = await press("t-planned", "topic-more", "topic-off", "topic-off-7");
  assert.deepEqual([off[1], off.slice(3)], ["--until", ["--", "blocked", "t-planned", "Put off"]]);
  assert.match(off[2], /^\d{4}-\d{2}-\d{2}$/);
  assert.deepEqual(await press("t-planned", "topic-first"), ["topic", "--", "order", "t-planned"]);
  assert.deepEqual(await press("t-planned", "topic-room"), ["topic", "--", "room", "t-planned"]);
  assert.deepEqual(await press("t-room", "topic-room-now"), ["topic", "--now", "--", "room", "t-room"]);
  assert.deepEqual(await press("t-room", "topic-room-off"), ["topic", "--off", "--", "room", "t-room"]);
  assert.deepEqual(await press("t-off", "topic-unblock"), ["topic", "--", "unblock", "t-off"]);
  assert.deepEqual(await press("t-all", "topic-done"), ["topic", "--", "done", "t-all"]);
  assert.deepEqual(await press("t-signed", "ok-off:t-signed"), ["topic", "--off", "--", "ok", "t-signed"]);
  assert.deepEqual(await press("t-works", "topic-go"), ["resume", "s3"]);
  assert.deepEqual(await press("t-ended", "topic-more", "topic-reopen-session"), ["resume", "s4"]);
  assert.deepEqual(await press("t-wait", "topic-show-plan"), ["ask", P, "Plan for: t wait", "--plan", "--summary", "Read it, then say yes or what to change", "--file", "shed-plan", "--topic", "t-wait"]);
});

/** A card's buttons as they are drawn. A plan's own button stands under its text, so it is taken from there. */
const ofCard = (p, pick) => {
  const c = lib.card(p.view.data, pick, null), box = el();
  assert.ok(c, pick);
  p.view.pick = pick;
  p.view.fillCard(box, c);
  const drawn = walk(box), bar = p.view.planBar(c);
  if (!bar) return { show: drawn, more: [] };
  // the plan's two buttons stand under its box; the table names the yes first, as the phone's page is sent them
  const [words, yes, ...rest] = drawn.slice(drawn.indexOf("[]"));
  return { show: [yes, words, ...rest], more: [] };
};
const LINES = [...CARDS.map(([kind, state, c]) => [`${kind}: ${state}`, `c:${c.id}`]), ["Question: From an agent of the queue", `q:${AGENT.id}`], ...SAID.map(([kind, state, m]) => [`${kind}: ${state}`, `m:s:${m.id}`])];

test("every plan, question, thing to try, message and result is as in the table", async () => {
  const p = await tab();
  for (const [name, pick] of LINES) {
    p.view.open(pick, p.cx);
    await p.settle();
    assert.deepEqual(ofCard(p, pick), WANTED[name].mac, name);
  }
});

const STAMP = /[A-Z][a-z]{2} \d{1,2}, \d{1,2}:\d\d [AP]M/;

test("every opened card that was asked says when, date and time, and so do a topic's results", async () => {
  const p = await tab();
  for (const [name, pick] of [...LINES, ["a result", "m:s:f1"]]) {
    p.view.open(pick, p.cx);
    await p.settle();
    const box = el();
    p.view.fillCard(box, lib.card(p.view.data, pick, null));
    assert.match(words(box), STAMP, name);
  }
  const t = lib.topicOf(p.view.topics.data, TOPICS[0][1].name), was = t.page.came;
  t.page.came = [{ id: "x1", kind: "report", text: "The walls stand.", at: new Date().toISOString() }];
  assert.match(lib.topicView(p.view.topics.data, t.name).came.list.at(-1).when, STAMP);
  t.page.came = was;
});

/** A task's, closed and with More open. */
const ofTask = (p, pick) => {
  const c = lib.card(p.view.data, pick, null), draw = () => { const box = el(); p.view.pick = pick; p.view.fillCard(box, c); return walk(box); };
  assert.ok(c, pick);
  p.view.inputs.delete(lib.askBox(pick)); // with its box, Ask stands beside that (the test below)
  p.view.moreCard = pick;
  const out = cut(draw(), true);
  p.view.moreCard = null;
  assert.deepEqual(cut(draw(), true).show, out.show);
  return out;
};

test("every task is as in the table, and the same from today's cards, All tasks and its project", async () => {
  const p = await tab();
  for (const [state, column, t] of TASKS) {
    assert.deepEqual(ofTask(p, `b:${t.id}`), WANTED[`Task: ${state}`].mac, `${state}, in All tasks`);
    if (["todo", "doing"].includes(column) && !t.asleep) assert.deepEqual(ofTask(p, `c:t:${t.id}`), WANTED[`Task: ${state}`].mac, `${state}, today's card`);
  }
});

test("a result has Send feedback and no Ask beside it: Enter sends it once, and the words stay if they weren't taken", async () => {
  const p = await tab(), pick = "m:s:f1", said = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => a[0] === "topic" || a[0] === "not-right");
  p.view.open(pick, p.cx);
  await p.settle();
  assert.doesNotMatch(p.text(), /^Ask$/m);
  const input = p.view.inputs.get(pick), run = p.view.session;
  p.view.movedAt = 0;
  globalThis.fake.ran.length = 0;
  input.fire("submit", p.cx);
  await p.settle();
  assert.deepEqual(said(), [], "an empty box sends nothing");
  input.set_value("how high?");
  p.view.session = async (args) => { await run.call(p.view, args); return { code: 1, stdout: "", stderr: "not now" }; };
  input.fire("submit", p.cx);
  await p.settle();
  assert.equal(input.value(), "how high?", "not taken: the words stay");
  p.view.session = run;
  p.view.refresh(p.cx); // the failed send read the list again through the same failure
  await p.settle();
  globalThis.fake.ran.length = 0;
  p.view.movedAt = 0;
  input.fire("submit", p.cx);
  input.fire("submit", p.cx);
  await p.settle();
  assert.deepEqual(said(), [["not-right", "--", "f1", "how high?"]], "a double press sends once");
});

test("a task has one box to ask in, on its card, and what is typed there goes to its session", async () => {
  const p = await tab(), said = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => a[0] === "talk-task");
  for (const pick of ["b:tdo", "c:t:tdo"]) {
    globalThis.fake.ran.length = 0;
    p.view.open(pick, p.cx);
    p.view.moreCard = pick;
    await p.settle();
    const c = lib.card(p.view.data, pick, null), draw = () => { const box = el(); p.view.fillCard(box, c); return walk(box); };
    assert.equal(draw().filter((x) => x === "Send feedback").length, 1, "one button, not in More too");
    const input = p.view.inputs.get(lib.askBox(pick));
    input.fire("submit", p.cx);
    assert.deepEqual(said(), [], "Enter on an empty box");
    p.view.movedAt = 0;
    input.set_value("-- which shelf?");
    p.click("s-discuss");
    await p.settle();
    assert.deepEqual(said(), [["talk-task", "tdo", "-- which shelf?"]]);
    assert.equal(input.value(), "", "taken: the box is empty");
    p.view.movedAt = 0;
    p.click("s-discuss");
    await p.settle();
    assert.equal(said().length, 1, "with no words nothing is sent");
  }
});

test("each button of a task runs its command, and Wait until, Date and Place ask first", async () => {
  const p = await tab(), ran = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => !["jobs", "cards", "board", "messages", "projects-at-a-glance", "status", "questions", "list", "mail", "view", "presses", "queue", "show", "find"].includes(a[0])).at(-1);
  const press = async (pick, ...ids) => { p.view.open(pick, p.cx); p.view.moreCard = pick; p.view.snoozing = false; p.view.changing = null; await p.settle(); globalThis.fake.ran.length = 0; for (const id of ids) { p.view.movedAt = 0; assert.ok(p.find(id), `${pick} has no ${id}: ${p.ids()}`); p.click(id); await p.settle(); } return ran(); };
  for (const pick of ["b:tdo", "c:t:tdo"]) {
    assert.deepEqual(await press(pick, "s-alone"), ["doing", "tdo"], pick);
    assert.deepEqual(await press(pick, "s-snooze", "z-week"), ["snooze", "t:tdo", "week"], pick);
    assert.deepEqual(await press(pick, "s-start"), ["open", "tdo"], pick);
    assert.deepEqual(await press(pick, "s-backlog"), ["not-now", "tdo"], pick);
    assert.deepEqual(await press(pick, "s-due", "set-none"), ["set", "tdo", "due", "none"], pick);
    assert.deepEqual(await press(pick, "s-context", "set-phone"), ["set", "tdo", "context", "phone"], pick);
    await press(pick, "s-wait");
    p.view.waitBox.set_value(DAY);
    p.click("wait");
    await p.settle();
    assert.deepEqual(ran(), ["waiting", "tdo", DAY], pick);
  }
  assert.deepEqual(await press("b:tyours", "s-off"), ["doing", "tyours", "--off"]);
  assert.deepEqual(await press("b:tsession", "s-go"), ["continue", "tsession"]);
  assert.deepEqual(await press("b:tsession", "s-pause"), ["pause", "tsession"]);
  p.click("fold-rest"); // its lines are folded away at first
  for (const id of ["twaits", "tback", "tasleep"]) assert.deepEqual(await press(`b:${id}`, "s-back"), ["bring-back", id], `${id}: ${p.ids()}`);
  assert.deepEqual(await press("b:tasks", "a-r-not-now"), ["request", "tasks", "not-now"]);
});

test("a put-off card has only Bring it back, on every line that shows it", async () => {
  const p = await tab();
  const box = el();
  p.view.topics.card(box, { id: OFF.id, text: OFF.text, needs: false, until: OFF.until, buttons: OFF.buttons });
  const only = (n, out = []) => { if (n?.click && n.id_) out.push((n.border === "accent" ? "*" : "") + words(n)); for (const k of n?.kids ?? []) only(k, out); return out; };
  assert.deepEqual(only(box), WANTED["Question: Put off"].mac.show);
  assert.deepEqual(only(p.view.entry({ off: { id: OFF.id, title: "Which door?", until: "tomorrow" } })), WANTED["Question: Put off"].mac.show);
  p.view.linked = lib.linkWords({ state: "open", key: `${P}:later`, until: Date.now() + 9e7, name: "x" });
  assert.deepEqual(only(p.view.linkedBar()), ["*Bring it back", "OK"]);
});

test("a session has the one way to it, and a project's box its four", async () => {
  const p = await tab();
  p.view.topics.show(null, p.cx, P);
  await p.settle();
  assert.deepEqual([words(p.find("session-l1"))], WANTED["Session: Open"].mac.show);
  p.view.topics.folds.add(`earlier:project:${P}`);
  assert.deepEqual([words(p.find("session-l2"))], WANTED["Session: Ended"].mac.show);
  const box = el();
  p.view.topics.more = `box:${P}`;
  p.view.topics.ask(box, { key: P, name: P, buttons: BOX });
  assert.deepEqual(cut(walk(box), true), WANTED["Project: Any state"].mac);
});

test("the same card has the same buttons from All projects, its project, a view, the search, a link and the main pane", async () => {
  const view = { ...globalThis.viewRules.PLAIN, name: "Questions", what: "question", agent: null, filters: [] };
  const p = await tab({ views: [view] }), pick = `c:q:${P}:colour`, want = WANTED["Question: Pick one"].mac;
  let seen = [];
  const spy = (view) => { const real = view.fillCard.bind(view); view.fillCard = (side, c, foot) => { const out = real(side, c, foot); if (c.pick === pick) seen.push(walk(foot && foot !== side ? foot : side)); return out; }; };
  spy(p.view);
  const at = async (name, go) => { seen = []; await go(); await p.settle(); p.view.render(p.cx); assert.ok(seen.length, `${name}: not drawn`); assert.deepEqual(seen.at(-1), want.show, name); };
  await at("All projects", () => { p.view.choose("topics", p.cx); p.view.topics.show(null, p.cx, null); p.view.open(pick, p.cx); });
  await at("its project", () => { p.view.topics.show(null, p.cx, P); p.view.open(pick, p.cx); });
  await at("its topic", () => { p.view.topics.show("t-ask", p.cx, P); p.view.open(pick, p.cx); });
  await at("a view", () => { p.view.topics.show(null, p.cx, null); p.click("view-0"); assert.ok(p.view.views.now, "it is pressed"); p.view.open(pick, p.cx); });
  p.click("view-0");
  await at("the search", () => { p.view.sought = "colour"; p.view.open(pick, p.cx); });
  p.view.sought = "";
  await at("a link", () => p.view.arrive((p.view.wanted = { id: pick, after: 0 }, 1), p.cx));
  globalThis.fake.options = { details: "main" };
  const d = p.beside(Details);
  await d.settle();
  spy(d.view);
  seen = [];
  d.view.data = p.view.data;
  d.view.take({ pick, order: [] }, d.cx);
  await d.settle();
  d.view.render(d.cx);
  assert.deepEqual(seen.at(-1), want.show, "the main pane");
  d.view.take({ topic: "t-planned", key: P }, d.cx);
  await d.settle();
  d.view.topics.data = p.view.topics.data;
  assert.deepEqual(ofTopic(d, "t-planned"), WANTED["Topic: Planned"].mac, "a topic in the main pane");
});

test("A link brings a topic, a project, a message and a result to Overview, with the buttons they have there", async () => {
  const p = await tab();
  await p.view.follow({ topic: "t-planned", key: P }, p.cx);
  await p.settle();
  assert.deepEqual([p.view.topics.open, ofTopic(p, "t-planned")], ["t-planned", WANTED["Topic: Planned"].mac]);
  await p.view.follow({ topic: null, key: P }, p.cx);
  assert.deepEqual([p.view.topics.open, p.view.topics.proj], [null, P]);
  for (const [kind, state, m] of SAID) {
    await p.view.follow({ pick: `m:s:${m.id}` }, p.cx);
    await p.settle();
    assert.equal(p.view.pick, `m:s:${m.id}`);
    assert.ok(p.find("card"), "it is drawn");
    assert.deepEqual(ofCard(p, p.view.pick), WANTED[`${kind}: ${state}`].mac);
  }
});

test("what the phone's page is sent is as in the table too, and of a private topic nothing", () => {
  const got = phone(), said = ({ show, more }) => { const words = (list) => list.map((b) => ("box" in b ? "[]" : `${b.main ? "*" : ""}${b.label}`)); return { show: words(show), more: words(more) }; };
  const topics = Object.fromEntries(got.projects.flatMap((p) => p.topics).map((t) => [t.id, t]));
  for (const [state, t] of TOPICS) {
    const { buttons, do: may } = topics[t.id], want = WANTED[`Topic: ${state}`].phone;
    if (state === "Private") { assert.deepEqual([buttons, may ?? []], [undefined, []]); continue; }
    const now = said(buttons);
    assert.deepEqual({ show: ["[]", "*Ask", ...(buttons.say ? [`(${buttons.say})`] : []), ...now.show], more: now.more }, want, state);
    assert.deepEqual(may, ["say", ...[...buttons.show, ...buttons.more].map((b) => b.id)], `${state}: what may be pressed`);
  }
  for (const [name, id] of [...CARDS.map(([kind, state, c]) => [`${kind}: ${state}`, c.id]), ["Question: From an agent of the queue", AGENT.id]]) {
    const c = got.cards.find((x) => x.id === id);
    if (c) assert.deepEqual(said(c.buttons), WANTED[name].phone, name);
  }
  assert.deepEqual(said(got.cards.find((x) => x.id === OFF.id).buttons), WANTED["Question: Put off"].phone);
  assert.deepEqual(said(got.fin[0].buttons), WANTED["Result: Came out"].phone);
  for (const [state, , t] of TASKS) {
    const row = got.tasks.list.find((x) => x.id === t.id), now = got.tasks.buttons[row.buttons];
    const named = { ...now, more: now.more.map((b) => (b.id === "store" ? { ...b, label: got.board.words } : b)) }; // the page has the link's words from the adapter
    assert.deepEqual(said(named), WANTED[`Task: ${state}`].phone, state);
    assert.deepEqual(row.do, [...now.show, ...now.more].map((b) => b.id).filter((id) => id !== "store"), `${state}: what may be pressed`);
    assert.doesNotMatch(JSON.stringify(row), /Continue|11111111/);
  }
  assert.deepEqual(said(got.boxes[0].buttons), WANTED["Project: Any state"].phone);
});
