// A card's link, clicked in a chat: link.js leaves the name and brings Overview forward; the tab opens the card or says
// what became of it. Made-up cards, the fake Herdr of mail_harness.mjs.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { open, PAGE } from "./mail_harness.mjs";
import * as lib from "../screens/task-list/lib.js";

const { handleLink } = await import("../screens/task-list/link.js");
const SAVED = JSON.parse(readFileSync(new URL("../shapes/task-session-linked.json", import.meta.url)));
const PATTERN = new RegExp(JSON.parse(readFileSync(new URL("../screens/task-list/mod.json", import.meta.url))).link_handlers[0].pattern);
const URL_OF = `${PAGE}/#`;
const SET = { "/h/.config/gi/settings.json": JSON.stringify({ page: `${PAGE}/` }) };
const KEY = "replace Google Home:paint";

const card = (key, project) => ({ id: `q:${key}`, key, kind: "question", ask: "yesno", project, group: "needs", needs: true, title: `Card ${key}`, text: "Paint it?",
  actions: ["answer", "talk", "snooze"], at: "2026-12-20T10:00:00-07:00", choices: [], recommended: null, thread: [] });
const found = (more) => ({ name: KEY, key: KEY, state: "open", text: "Paint it?", answer: "", until: 0, ...more });

/** A tab whose task-session answers: `linked` -> what it says of a name, `cards` -> the open cards, read anew each time. */
async function tab(linked, cards, herdr = {}) {
  const exec = async (cmd, args) => {
    const ok = (x) => ({ code: 0, stdout: JSON.stringify(x), stderr: "" });
    if (args[0] === "linked") return ok(linked(args[1]));
    if (args[0] === "cards") return ok({ items: cards(), projects: [], counts: {}, snoozed: [] });
    if (args[0] === "board") return ok({ columns: {} });
    if (args[0] === "messages") return ok(cmd.endsWith("/gi") ? [] : { messages: [], finished: [] });
    if (args[0] === "status") return ok({ running: false, lines: [] });
    return ok([]);
  };
  const t = await open(exec, "tasks", herdr);
  await t.settle();
  return t;
}

/** Draw, and run the steps and commands that draw started. */
async function click(t, name = KEY) {
  globalThis.fake.shared[lib.LINK] = { name, at: Date.now() };
  const running = [], cx = { notify() {}, spawn: (f) => running.push(f(cx)), timer: { after: (_ms, f) => { setImmediate(f, cx); return { cancel() {} }; }, every() {} } };
  t.view.render(cx);
  for (let n = 0; n < 20; n++) { while (running.length) await running.shift(); await new Promise(setImmediate); }
}

test("the handler takes the phone page's address with a name, and only that", () => {
  assert.ok(PATTERN.test(`${URL_OF}global-inbox:plan-1`));
  assert.ok(!PATTERN.test(`${PAGE}/`)); // no name
  assert.equal(lib.linkName(`${URL_OF}replace%20Google%20Home:paint`), KEY);
  assert.equal(lib.linkName(`${URL_OF}%`), "");
});

test("a click leaves the name and selects the Overview tab, or opens one", async () => {
  for (const [panes, command] of [[[{ mod: "task-list", tab: "t1" }], ["tab.select", { id: "t1" }]], [[], ["tab.new", { name: "Overview", mod: "task-list" }]]]) {
    globalThis.fake = { panes, shared: {}, commands: [], files: SET };
    assert.equal(await handleLink({ link: { raw: `${URL_OF}demo:paint` } }), "handled");
    assert.deepEqual(globalThis.fake.commands, [command]);
    assert.equal(globalThis.fake.shared[lib.LINK].name, "demo:paint");
    assert.equal(globalThis.fake.shared[lib.LINK].opened, !panes.length);
  }
  globalThis.fake = { panes: [], shared: {}, commands: [], files: SET };
  assert.equal(await handleLink({ link: { raw: URL_OF } }), "pass");
});

test("an open card opens under All projects, once, and past a filter that hides it", async () => {
  const t = await tab(() => found(), () => [card("demo:other", null), card(KEY, "p1")]);
  globalThis.fake.shared["needs-me.whose"] = { kind: "area", value: "nowhere" };
  await click(t);
  assert.deepEqual([t.view.word, t.view.topics.needsMe], ["topics", true]);
  assert.equal(t.view.pick, `c:q:${KEY}`);
  assert.equal(t.view.linked, null);
  assert.equal(globalThis.fake.shared[lib.LINK], null);
});

test("a linked card stands on top of a list that starts at the top, however far down its own line is", async () => {
  const t = await tab(() => found(), () => [card("demo:a", null), card("demo:b", null), card(KEY, "p1")]);
  t.cx.timer.after = (_ms, f) => { f(t.cx); return { cancel() {} }; }; // A draw's second step runs
  await click(t);
  const shown = () => t.ids().filter((i) => i === "card" || i.startsWith("row-"));
  assert.equal(shown()[0], "card");
  assert.ok(!shown().includes(`row-c:q:${KEY}`), "and only once");
  assert.equal(globalThis.fake.scrolled.at(-1), 0, "and the list is scrolled to it, by the draws themselves");
  t.click("row-c:q:demo:a"); // another card: everything back in its place
  assert.notEqual(shown()[0], "card");
});

test("a card asked since the last read is read and opened", async () => {
  let cards = [card("demo:other", null)];
  const t = await tab(() => found(), () => cards);
  cards = [...cards, card(KEY, null)];
  await click(t);
  assert.equal(t.view.pick, `c:q:${KEY}`);
});

test("an answered card says so with the answer, and OK takes it away", async () => {
  const t = await tab(() => found({ state: "answered", answer: "blue" }), () => [card("demo:other", null)]);
  await click(t);
  assert.ok(t.text().includes("Already answered: “blue”"), t.text());
  assert.ok(t.text().includes("Paint it?"));
  t.click("linked-ok");
  assert.equal(t.view.linked, null);
});

test("put off, closed, gone: each is said; put off can be shown again", async () => {
  const until = Date.parse("2999-01-02T12:00:00Z");
  assert.match(lib.linkWords(found({ until })).words, /put off until 2999-01-02/);
  assert.equal(lib.linkWords(found({ until })).off, `q:${KEY}`);
  assert.match(lib.linkWords(found({ state: "settled", answer: "its task is closed" })).words, /closed without your answer: its task is closed/);
  assert.match(lib.linkWords({ ...found({ state: "gone" }), text: "" }).words, /no card called/);
  assert.equal(lib.linkWords(found()), null);
});

test("the tab reads the saved answer of task-session linked", () => {
  assert.equal(SAVED.state, "answered");
  assert.ok(lib.linkWords(SAVED).words.includes(SAVED.answer));
});

test("an old name left behind is dropped unread", async () => {
  const asked = [];
  const t = await tab((n) => (asked.push(n), found()), () => []);
  globalThis.fake.shared[lib.LINK] = { name: KEY, at: Date.now() - 120000 };
  const running = [], cx = { notify() {}, spawn: (f) => running.push(f(cx)), timer: { after: (_ms, f) => { setImmediate(f, cx); return { cancel() {} }; } } };
  t.view.render(cx);
  await Promise.all(running);
  assert.deepEqual(asked, []);
});

test("another site's link, or any link without a `page` setting, is left to the browser", async () => {
  const click = async (raw, files) => {
    globalThis.fake = { panes: [], shared: {}, commands: [], files };
    const got = await handleLink({ link: { raw } });
    assert.deepEqual([got === "pass", globalThis.fake.commands.length], [got === "pass", got === "pass" ? 0 : 1]);
    return got;
  };
  assert.equal(await click(`${PAGE}/#demo:paint`, SET), "handled"); // and the address as it is printed today, old links too
  for (const other of ["https://example.com/#demo:paint", `${PAGE}.example.com/#demo:paint`, "https://box.example:8443/#demo:paint", `https://example.com/?u=${PAGE}/#x`])
    assert.equal(await click(other, SET), "pass", other);
  for (const files of [{}, { "/h/.config/gi/settings.json": "{not json" }, { "/h/.config/gi/settings.json": "{}" }])
    assert.equal(await click(`${PAGE}/#demo:paint`, files), "pass");
});

test("without a `dashboard` setting Mail and the add box say its name, and nothing is sent", async () => {
  const sent = [];
  globalThis.fetch = async (url) => { sent.push(url); return { ok: true, status: 200, json: async () => ({ id: "c1" }) }; };
  const t = await tab(() => found({}), () => [], { files: { "/h/.config/gi/settings.json": JSON.stringify({ page: PAGE }) } });
  await assert.rejects(t.view.mail.request(t.cx, "/api/review?kind=email"), /no `dashboard` in ~\/\.config\/gi\/settings\.json/);
  assert.match(t.view.mail.error, /no `dashboard`/);
  const box = globalThis.fake.input();
  box.set_value("Buy a hose");
  t.view.addTask(t.cx, undefined, box);
  await t.settle();
  assert.match(t.view.added[0].said, /^Not saved: no `dashboard`/);
  assert.equal(box.value(), "Buy a hose");
  assert.deepEqual(sent, []);
  assert.equal(await handleLink({ link: { raw: `${PAGE}/#demo:paint` } }), "handled"); // what needs `page` alone goes on
});
