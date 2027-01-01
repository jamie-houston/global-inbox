// Where what comes of a press is found on the Mac: every button of every kind of card is pressed on the real panel, with
// made-up data that then has what the press brings. `places.json` says where each goes: `here`, the words and the reply or the new state are on the thing; else
// there is a line with a link. And from every kind of card to its topic, and Back. The phone's half is in page_check.mjs.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { AGENT, BOX, CARDS, OFF, P, SAID, TASKS, TOPICS, answers } from "./buttons_world.mjs";
import { open } from "./mail_harness.mjs";

const PLACES = JSON.parse(readFileSync(new URL("./places.json", import.meta.url), "utf8"));
const Details = (await import("../screens/view-details/main.js")).default, lib = await import("../screens/task-list/lib.js");
const YOU = "Why this one?", REPLY = "Because it lasts.", at = () => new Date().toISOString();
const READS = ["cards", "board", "messages", "projects-at-a-glance", "status", "questions", "list", "mail", "view", "presses", "queue", "show", "find", "plan", "mixes"];
const words = (n) => (typeof n === "string" ? n : (n?.kids ?? []).map(words).join(" ")).trim();
const buttons = (b) => [...b.show, ...b.more].filter((x) => !("box" in x));

/** The panel over a copy of the made-up data, which a press may change. */
async function tab(herdr = {}) {
  const now = structuredClone(answers);
  globalThis.fetch = async (url) => ({ ok: true, status: 200, json: async () => (String(url).includes("?id=") ? { sorted: true, text: "in Garden shed" } : { id: "9" }) });
  const p = await open(async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in now ? JSON.stringify(args[0] === "projects-at-a-glance" ? { ...now[args[0]], cards: now.cards } : now[args[0]]) : "" }), "topics", herdr);
  await p.settle();
  return { ...p, now, ran: () => globalThis.fake.ran.map(([, a]) => a).filter((a) => !READS.includes(a[0]) && !(a[0] === "topic" && a.includes("seen"))),
    fresh: async () => { p.view.refresh(p.cx, true); p.view.refreshSaid(p.cx); await p.settle(); } };
}
const card = (p, id) => p.now.cards.items.find((i) => i.id === id), topic = (p, name) => p.now["projects-at-a-glance"].projects[0].topics.find((t) => t.name === name);
const thread = () => [{ who: "robin", text: YOU, at: Date.now() / 1000 - 60 }, { who: "claude", text: REPLY, at: Date.now() / 1000 }];
const both = (p, what) => { const text = p.text(); assert.ok(text.includes(YOU), `${what}: the words`); assert.ok(text.includes(REPLY), `${what}: the reply`); };

/** Press the button with these words on what is open. `id`: of a place where it has a name of its own. */
async function press(p, label, ...ids) {
  const all = [], walk = (n) => { if (n?.click && n.id_) all.push(n); for (const k of n?.kids ?? []) walk(k); };
  walk(p.view.render(p.cx));
  const b = all.find((n) => ids.includes(n.id_)) ?? all.find((n) => /^((topic|s|a)-|(change|send|feedback|not-right)$)/.test(n.id_) && words(n) === label);
  assert.ok(b, `no ${label}: ${all.map((n) => n.id_)}`);
  p.view.movedAt = 0;
  b.click({ click_count: 1 }, p.cx);
  for (const t of [...p.view.holds.values(), ...p.view.closing.values()]) t.fire?.();
  await p.settle();
}
const pressed = {}, note = (kind, id) => { assert.ok(id in PLACES[kind], `${kind}: ${id} has no row`); (pressed[kind] ??= new Set()).add(id); return PLACES[kind][id]; };

test("every button of a topic: the state, or the words and the reply, are on its page", async () => {
  for (const [state, t] of TOPICS) for (const b of buttons(t.buttons)) {
    const p = await tab(), goes = note("topic", b.id), what = `${state}: ${b.label}`;
    p.view.topics.show(t.name, p.cx, P);
    p.view.topics.more = t.name;
    await p.settle();
    await press(p, b.label, `${b.id}:${t.name}`, `wrong:${t.name}`);
    if (b.id === "not-right") { p.view.inputs.get(`wrong:${t.name}`).set_value(YOU); await press(p, "", `wrong-send:${t.name}`); topic(p, t.name).page.came.push({ id: "w1", kind: "you", text: YOU, left: "", at: at() }, { id: "w2", kind: "reply", text: REPLY, left: "", at: at() }); }
    if (b.ask) await press(p, "", "topic-off-7");
    assert.ok(p.ran().length, `${what}: nothing ran`);
    assert.equal(p.view.topics.open, t.name, what);
    if (b.id === "not-right") { await p.fresh(); both(p, what); }
    assert.ok(goes === "here" || goes === "session" && p.ran().at(-1)[0] === "resume", what);
  }
  const p = await tab();
  note("topic", "say");
  p.view.topics.show("t-planned", p.cx, P);
  p.view.inputs.get("say:t-planned").set_value(YOU);
  await press(p, "", "topic-say");
  topic(p, "t-planned").page.talk.push({ id: "y1", text: YOU, at: at(), state: "done", why: "", reply: REPLY, reply_at: at(), needs: "" });
  await p.fresh();
  both(p, "say");
});

test("every button of a plan, a question, a thing to try, a message and a result", async () => {
  const LINES = [...CARDS.map(([kind, state, c]) => ["card", `${kind}: ${state}`, `c:${c.id}`, c]), ["card", "of the queue", `q:${AGENT.id}`, AGENT], ...SAID.map(([kind, , m]) => ["message", kind, `m:s:${m.id}`, m])];
  for (const [kind, state, pick, c] of LINES) for (const b of buttons(c.buttons)) {
    const p = await tab(), goes = note(kind, b.id), what = `${state}: ${b.label}`;
    p.view.open(pick, p.cx, true); // by itself: in a row the next card opens
    await p.settle();
    if (b.id !== "answer" && b.id !== "approve") p.view.inputs.get(pick)?.set_value(YOU);
    await press(p, b.label, ...(b.id === "approve" ? ["plan-approve-end"] : b.id === "feedback" && c.ask === "plan" ? ["plan-feedback-end"] : []));
    if (b.ask) await press(p, "", "z-week");
    assert.ok(p.ran().length, `${what}: nothing ran`);
    if (!["discuss", "feedback", "not-right"].includes(b.id)) { assert.ok(goes !== "here" || p.view.pick, what); continue; }
    assert.deepEqual([p.view.pick, p.view.topics.open], [pick, null], `${what}: it stays open`);
    Object.assign(kind === "card" ? card(p, c.id) : p.now.messages.finished[0], { thread: thread(), replied: true, waits: "" });
    await p.fresh();
    both(p, what);
    p.view.unfolded.set("finished", 50);
    p.view.unfolded.set(`group:${P}`, 50);
    const { row } = Object.values(p.view.one()).flat().find((x) => x.row?.id === pick);
    assert.match(row.note ?? row.right, b.id === "not-right" ? /^replied · you said: not right · / : /^replied · /, `${what}: its line`);
  }
  note("card", "back");
  const p = await tab();
  p.view.topics.run(["unsnooze", OFF.id], p.cx);
  await p.settle();
});

test("every button of a task", async () => {
  const session = TASKS.find(([state]) => state === "A session is on it")[2].buttons;
  for (const [state, , t] of TASKS) for (const b of buttons(t.buttons)) {
    const p = await tab(), goes = note("task", b.id), what = `${state}: ${b.label}`, pick = `b:${t.id}`;
    p.tasks();
    p.view.unfolded.set("rest", 50);
    p.view.open(pick, p.cx);
    p.view.moreCard = pick;
    await p.settle();
    await press(p, b.label, `s-${b.id === "doing" ? "alone" : b.id}`, `a-r-${b.id}`, ...(b.id === "done" ? ["a-done"] : []));
    if (b.id === "snooze") await press(p, "", "z-week");
    if (b.id === "due") await press(p, "", "set-none");
    if (b.id === "context") await press(p, "", "set-phone");
    if (b.id === "wait") { p.view.waitBox.set_value(new Date(Date.now() + 864e5).toLocaleDateString("en-CA")); await press(p, "", "wait"); }
    assert.ok(p.ran().length, `${what}: nothing ran`);
    const task = Object.values(p.now.board.columns).flat().find((x) => x.id === t.id);
    if (b.id === "discuss") {
      const i = card(p, `t:${t.id}`), m = { ...structuredClone(SAID[0][2]), id: "d1", kind: "discuss", about: "", text: YOU, task: t.id, at: at(), state: "answered", came: { text: REPLY, at: at() } };
      if (i) i.thread = thread(); else p.now.messages.messages.unshift(m); // one that isn't due has no card of today's: there it is in the messages
      await p.fresh();
      both(p, what);
    }
    if (goes === "desk") { p.now.board.in_main.push(t.id); await p.fresh(); assert.match(p.text(), /The front desk has it\./, what); }
    if (["start", "unattended"].includes(b.id)) { task.buttons = session; p.view.boardAt = 0; await p.fresh(); assert.match(p.text(), /A session has it\./, what); }
  }
});

test("a project's buttons: the question and its reply stay, a new topic and a task leave a line with a link", async () => {
  for (const b of buttons(BOX)) {
    const p = await tab(), goes = note("project", b.id);
    p.view.topics.show(null, p.cx, P);
    p.view.topics.more = `box:${P}`;
    p.view.inputs.get(`box:${P}`).set_value(YOU);
    await press(p, "", `box-${b.id}`);
    const g = p.now["projects-at-a-glance"].projects[0];
    if (goes === "here") g.quick.push({ id: "y2", text: YOU, at: at(), state: "done", why: "", reply: REPLY, reply_at: at(), needs: "" });
    if (goes === "topic") g.topics.push({ ...structuredClone(TOPICS[5][1]), id: "id-new", name: "new", title: "Paint", page: { ...structuredClone(TOPICS[5][1].page), since: at(), read: 7, unopened: true } });
    if (goes === "tasks") { p.view.checkAdded(p.cx); await p.settle(); assert.deepEqual(p.view.added.map((a) => a.text), [YOU]); const [a] = p.view.added; await press(p, "", `added-${a.at}`); assert.deepEqual([p.view.topics.allTasks, p.view.added], [true, []]); continue; }
    await p.fresh();
    if (goes === "here") both(p, b.label);
    else { assert.match(p.text(), /Your new topic: Paint ›/); await press(p, "", "made-new"); assert.equal(p.view.topics.open, "new"); await p.settle(); assert.deepEqual(globalThis.fake.ran.map(([, a]) => a).filter((a) => a.includes("seen") && a.at(-1) === "new"), [["topic", "--until", "7", "--", "seen", "new"]], "opened, so the line goes"); }
  }
  note("session", "go"); note("session", "reopen-session"); // the two ways to a window, pressed in test_buttons.mjs
});

test("no kind of button was left out, but for those no made-up card has", () => {
  const without = { topic: ["reopen"], card: ["pics", "took", "unblock", "show-plan"], message: [], session: [], task: [], project: [], prompt: ["answer", "enough", "feedback", "go"] }; // a prompt's: test_prompt_card.mjs, test_chat_card.mjs
  for (const [kind, rows] of Object.entries(PLACES)) assert.deepEqual(Object.keys(rows).filter((id) => !pressed[kind]?.has(id)).sort(), without[kind].sort(), kind);
});

/** Every kind of card on a topic: [its line, what puts it there]. */
const ON = [...CARDS.filter(([kind]) => kind !== "Message").map(([, , c]) => [`c:${c.id}`, (t) => t.cards.push({ id: c.id, kind: c.kind, text: c.text, needs: true })]), [`m:s:${SAID[2][2].id}`, (t) => t.page.came.push({ id: SAID[2][2].id, kind: "report", text: "x", left: "", at: at() })],
  [`m:s:${SAID[0][2].id}`, (t) => t.page.answers.push({ id: SAID[0][2].id, about: "", text: "x", at: at() })], ["b:tdo", (t) => t.made.push("tdo")]];

test("from every kind of card to its topic, and Back to the same card: from its list, the search, narrow, and in Details", async () => {
  for (const [pick, put] of ON) {
    const p = await tab();
    for (const t of p.now["projects-at-a-glance"].projects[0].topics) t.cards = [];
    put(topic(p, "t-planned"));
    await p.fresh();
    const there = async (q, where) => {
      const was = [q.view.pick, q.view.word, q.view.sought, q.view.topics.proj, q.view.topics.mode];
      await press(q, "", "card-topic");
      assert.deepEqual(q.view.topics.open, "t-planned", `${pick}, ${where}`);
      await press(q, "", q.view.narrow ? "back" : "topics-back");
      assert.deepEqual([q.view.pick, q.view.word, q.view.sought, q.view.topics.proj, q.view.topics.mode], was, `${pick}, ${where}`);
      assert.equal(q.view.topics.open, null);
    };
    if (pick.startsWith("m:")) p.view.choose("messages", p.cx); else if (pick.startsWith("b:")) p.tasks(); else p.view.topics.show(null, p.cx, P);
    if (pick !== `m:s:${SAID[2][2].id}`) { p.view.open(pick, p.cx); await p.settle(); await there(p, "its list"); }
    p.view.narrow = true;
    p.view.open(pick, p.cx);
    if (pick !== `m:s:${SAID[2][2].id}`) await there(p, "narrow");
    p.view.narrow = false;
    p.view.searchBox.set_value("the");
    p.view.seek(p.cx);
    p.view.open(pick, p.cx);
    await p.settle();
    await there(p, "the search");
    p.view.endSearch(p.cx);
    globalThis.fake.options = { details: "main" };
    const d = p.beside(Details);
    await d.settle();
    d.view.data = p.view.data;
    d.view.topics.data = p.view.topics.data;
    d.view.take({ pick, order: [] }, d.cx);
    await d.settle();
    await there(d, "Details");
  }
});

test("a word on top forgets the way back to a card, and a project's news ends when its page is left", async () => {
  const p = await tab(), g = p.now["projects-at-a-glance"].projects[0], seen = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => a.includes("seen") && a.at(-1) === `?${P}`);
  topic(p, "t-planned").cards = [{ id: `q:${P}:yes`, kind: "question", text: "x", needs: true }];
  Object.assign(g, { since: "2000-01-01T00:00:00Z", new: 1, new_at: at(), read: 5, quick: [{ id: "y3", text: YOU, at: at(), state: "done", why: "", reply: REPLY, reply_at: at(), needs: "" }] });
  await p.fresh();
  assert.match(p.text(), /with news/);
  assert.equal(lib.newsList(p.view.topics.data).filter((x) => x.name === null).length, 1);
  p.view.topics.show(null, p.cx, P);
  await p.settle();
  assert.deepEqual(seen(), [["topic", "--until", "5", "--", "seen", `?${P}`]]);
  assert.equal(lib.newsList(p.view.topics.data, undefined, null, P).filter((x) => x.name === null).length, 0, "not of the page that is open");
  p.view.choose("messages", p.cx);
  await p.settle();
  assert.equal(seen().length, 2, "what came while it was open was in sight");
  p.view.choose("topics", p.cx);
  p.view.topics.show(null, p.cx, P);
  p.view.open(`c:q:${P}:yes`, p.cx);
  await press(p, "", "card-topic");
  assert.ok(p.view.topics.trail.length);
  p.view.choose("topics", p.cx);
  assert.equal(p.view.topics.trail.length, 0);
});

test("card, topic, talk: Back goes there again step by step, each by its name", async () => {
  const p = await tab(), id = `q:${P}:yes`;
  topic(p, "t-planned").cards = [{ id, kind: "question", text: "x", needs: true }];
  await p.fresh();
  p.view.topics.show(null, p.cx, P, true);
  p.view.open(`c:${id}`, p.cx);
  await press(p, "", "card-topic");
  const t = p.view.topics.data.projects.flatMap((x) => x.topics).find((x) => x.name === "t-planned");
  t.page ??= { next: "", waits: "", answers: [], came: [], since: null };
  t.page.talk = [{ id: "s1", talk: "s1", text: "Which white?", at: new Date().toISOString(), state: "done", why: "", reply: "The warm one.", reply_at: new Date().toISOString(), needs: "" }];
  p.view.topics.showTalk("s1", P, p.cx);
  assert.match(p.text(), /‹ [^\n]+[\s\S]*Which white\?/);
  p.view.topics.back(p.cx);
  assert.equal(p.view.topics.open, "t-planned", "from the talk to the topic");
  p.view.topics.back(p.cx);
  assert.deepEqual([p.view.topics.open, p.view.pick, p.view.topics.trail.length], [null, `c:${id}`, 0], "and from the topic to the card");
});

test("the view pressed on a project's page is on again when Back comes to it", async () => {
  const p = await tab();
  p.view.topics.show(null, p.cx, P, true);
  p.view.views.there = { key: P, name: "Plans to approve" };
  p.view.topics.show(null, p.cx, "other");
  p.view.views.there = { key: "other", name: "Due today" };
  p.view.topics.back(p.cx);
  assert.deepEqual([p.view.topics.proj, p.view.views.there], [P, { key: P, name: "Plans to approve" }]);
});

test("from a project's page to a job in the wide column, and Back", async () => {
  const p = await tab();
  p.view.topics.show(null, p.cx, P, true);
  p.view.topics.show(`${lib.JOBS}n`, p.cx);
  assert.equal(p.view.topics.open, `${lib.JOBS}n`);
  await press(p, "", "topics-back");
  assert.deepEqual([p.view.topics.open, p.view.topics.proj, p.view.topics.trail.length], [null, P, 0]);
});

test("a line says replied until the user speaks again, and what they said before the last words is folded", async () => {
  const p = await tab(), id = `c:q:${P}:colour`, i = card(p, id.slice(2));
  p.view.topics.show(null, p.cx, P);
  const says = async (thread, replied) => { Object.assign(i, { thread, replied }); await p.fresh(); return lib.listRow(lib.needs(p.view.data).find((l) => l.id === id)).row.note; };
  assert.doesNotMatch(await says([], false), /replied/);
  assert.match(await says(thread(), true), /^replied · /);
  assert.doesNotMatch(await says([...thread(), { who: "robin", text: "And red?", at: Date.now() / 1000 }], false), /replied/);
  p.view.open(id, p.cx);
  await p.settle();
  assert.match(p.text(), /And red\?[\s\S]*Being answered\. The reply comes here\./); // its talk, as a line
  assert.doesNotMatch(p.text(), /What came before/);
  p.click("card-talk");
  assert.match(p.text(), /You[^\n]*\n\s*And red\?[\s\S]*Being answered\. The reply comes here\.[\s\S]*What came before \(2\)/);
  assert.ok(!p.text().includes(REPLY));
  p.click("card-talk");
  await says([{ who: "robin", text: YOU, at: 1, none: "The run failed." }], false);
  assert.match(p.text(), /No answer came\. The run failed\./);
  await press(p, "", "say-again");
  assert.deepEqual(p.ran().at(-1), ["talk", `${P}:colour`, YOU]);
});

test("a result the front desk dealt with without a word says so, and Send again sends the same words", async () => {
  const p = await tab(), m = p.now.messages.finished[0], pick = `m:s:${m.id}`;
  Object.assign(m, { thread: [{ who: "robin", text: YOU, at: 1, none: "The front desk has dealt with it." }], replied: false, waits: "" });
  await p.fresh();
  p.view.open(pick, p.cx);
  await p.settle();
  assert.match(p.text(), /No answer came\. The front desk has dealt with it\./);
  await press(p, "", "say-again");
  assert.deepEqual(p.ran().at(-1).slice(0, 1).concat(p.ran().at(-1).at(-1)), ["not-right", YOU]);
});

test("answered meanwhile in its topic, a card's way back still works", async () => {
  const p = await tab(), id = `q:${P}:yes`;
  topic(p, "t-planned").cards = [{ id, kind: "question", text: "x", needs: true }];
  await p.fresh();
  p.view.topics.show(null, p.cx, P);
  p.view.open(`c:${id}`, p.cx);
  await press(p, "", "card-topic");
  p.now.cards.items = p.now.cards.items.filter((i) => i.id !== id);
  topic(p, "t-planned").cards = [];
  await p.fresh();
  await press(p, "", "topics-back");
  await p.fresh();
  assert.deepEqual([p.view.topics.open, p.view.topics.proj, p.view.topics.trail.length], [null, P, 1], "one page fewer to go back through");
  assert.ok(p.text().length);
});
