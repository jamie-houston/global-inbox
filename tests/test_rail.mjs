// Buttons at the left (a switch in Edit views, off until switched on): a strip in place of the words on top. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const day = new Date().toLocaleDateString("en-CA"), at = new Date(Date.now() - 1800000).toISOString();
const run = (id, state, project) => ({ id, name: id, role: "impl", state, project, since: Math.floor(Date.now() / 1000) - 600, private: false, at: [], button: "Go to session", args: ["resume", id] });
const page = (project) => ({ project, queue: false, cards: [], done: 0, state: "works", first: "", topics: [], sessions: [] });
const line = (project, name) => ({ project, area: null, name, rest: "works", first: "", side: "" });
const GLANCE = { projects: [page("garden"), page("kitchen")], loose: [], lines: [line("garden", "Garden"), line("kitchen", "Kitchen")], stands: {},
  running: [run("s-dig", "waits", "garden"), run("s-cook", "waits", "kitchen"), run("s-taste", "works", "kitchen")] };
const card = (key, project, text) => ({ id: `q:${project}:${key}`, kind: "question", project: `project:${project}`, group: "needs", needs: true, waits_for_reply: false, title: project, text, short: text, key: `${project}:${key}`, ask: "yesno", choices: [], buttons: [], actions: [] });
const due = (id, project, title) => ({ id: `task:${id}`, task: id, kind: "task", project: `project:${project}`, group: "needs", needs: true, title, text: title, short: title, due: day, buttons: [], actions: [] });
const CARDS = { items: [card("a", "garden", "Green door?"), card("b", "kitchen", "Gas or electric?"), due("7", "garden", "Water the beans")],
  projects: ["garden", "kitchen"].map((p) => ({ id: `project:${p}`, name: p, label: p, area: "home" })), snoozed: [] };
const MESSAGES = [{ id: "m1", at, kind: "answer", from: { name: "robin", kind: "person" }, to: { name: "session", kind: "agent" }, text: "Plant the beans", about: "", key: null, task: null, project: "garden", state: "answered", says: "", over: false, session: null }];
const BOARD = { columns: {}, facets: { projects: [] } };

const exec = (cards) => async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "projects-at-a-glance" ? JSON.stringify({ ...GLANCE, cards: cards.now }) :
  args[0] === "cards" ? JSON.stringify(cards.now) : args[0] === "questions" || args[0] === "queue" ? "[]" : args[0] === "board" ? JSON.stringify(BOARD) : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] === "messages" ? JSON.stringify({ messages: MESSAGES }) : "" });

async function tab({ rail = true, sessions = false, pick = null, view = {}, herdr = {}, cards = { now: CARDS } } = {}) {
  const was = { word: "topics", ...(rail && { rail: true }), ...(sessions && { sessions: true }), ...(pick && { pickOne: true, proj: pick }), ...view };
  const p = await open(exec(cards), was.word, { terminals: [], ...herdr, shared: { "needs-me.view": was } });
  await p.settle();
  return p;
}
const strip = (p) => p.ids().filter((id) => id.startsWith("rail-"));
const lit = (p) => strip(p).filter((id) => p.find(id).weight === "semibold");
const saved = () => globalThis.fake.shared["needs-me.view"];
const press = async (p, key) => { p.ids(); p.view.railMoved = 0; p.click(`rail-${key}`); await p.settle(); };
const number = (p, key) => { const words = (n) => (typeof n === "string" ? [n] : (n?.kids ?? []).flatMap(words)); return words(p.find(`rail-${key}`)).slice(1).join(""); };
/** What is drawn of the list, without the strip and the words on top. */
const listed = (p) => { p.ids(); return p.view.placed.filter((x) => typeof x === "string" && !/^(rail-|w-)/.test(x)); };

test("exactly one button is lit in every state, also after a restart and after Sessions goes off while open", async () => {
  for (const pick of [null, "garden"]) {
    const p = await tab({ sessions: true, pick });
    assert.deepEqual(strip(p), ["rail-topics", "rail-sessions", "rail-tasks", "rail-messages", "rail-mail"]);
    assert.equal(p.ids().some((id) => id.startsWith("w-")), false, "in place of the words");
    for (const key of ["topics", "sessions", "tasks", "messages", "mail", "tasks", "topics"]) {
      await press(p, key);
      assert.deepEqual(lit(p), [`rail-${key}`], `${key}, pick ${pick}`);
      const again = await tab({ view: saved() });
      assert.equal(lit(again).length, 1, `${key} after a restart, pick ${pick}`);
      p.ids(); // the newer copy began over the shared settings; the first one draws on
    }
    await press(p, "sessions");
    p.view.showSessions(false, p.cx);
    assert.deepEqual(lit(p), ["rail-topics"]);
    assert.equal(strip(p).includes("rail-sessions"), false);
  }
});

test("each button shows the same list, with the same number, as the word it stands for", async () => {
  for (const [key, word] of [["topics", "topics"], ["sessions", "sessions"], ["tasks", "tasks"], ["messages", "messages"], ["mail", "mail"]]) {
    const old = await tab({ rail: false, sessions: true });
    old.view.choose(word, old.cx);
    const want = listed(old);
    const p = await tab({ sessions: true });
    await press(p, key);
    assert.deepEqual(listed(p), want.filter((x) => !x.startsWith("w-")), key);
  }
  const p = await tab({ sessions: true });
  assert.deepEqual([number(p, "topics"), number(p, "sessions"), number(p, "tasks")], ["3", "2", "1"]);
  const picked = await tab({ sessions: true, pick: "kitchen" });
  assert.deepEqual([number(picked, "topics"), number(picked, "sessions"), number(picked, "tasks")], ["1", "1", ""]);
  const garden = await tab({ pick: "garden" });
  await press(garden, "tasks");
  assert.ok(garden.text().includes("Water the beans"), "the picked project's tasks");
  assert.ok(!garden.text().includes("Green door?"), "tasks only");
  await press(garden, "topics");
  assert.ok(garden.text().includes("Green door?"), "the page again");
});

test("half-typed words are still there after going to another button and back", async () => {
  const p = await tab();
  await press(p, "messages");
  const box = p.view.inputs.get("ask");
  box.set_value("the green one, bu");
  await press(p, "tasks");
  await press(p, "topics");
  await press(p, "messages");
  assert.equal(p.view.inputs.get("ask"), box);
  assert.equal(box.value(), "the green one, bu");
});

test("a button that moved just before a press is not taken", async () => {
  const p = await tab({ sessions: true });
  p.ids(); p.view.railMoved = 0;
  p.view.showSessions(false, p.cx); // Work now stands where Sessions stood
  p.click("rail-tasks");
  assert.equal(p.view.list, "topics");
  p.view.railMoved = 0;
  p.click("rail-tasks");
  assert.equal(p.view.list, "tasks");
});

test("no Mail button where there is no mail", async () => {
  const p = await tab();
  assert.ok(strip(p).includes("rail-mail"));
  p.view.alone = true;
  assert.equal(strip(p).includes("rail-mail"), false);
});

test("in Details, what was open under a button is shown again; one that is gone opens nothing", async () => {
  const p = await tab({ herdr: { options: { details: "main" } } });
  const sent = [];
  p.view.toDetails = function (what) { sent.push(what); this.keepOpen(what); };
  p.view.main = true;
  p.view.open("c:q:garden:a", p.cx);
  await press(p, "messages");
  await press(p, "topics");
  assert.deepEqual(sent.map((w) => w.pick), ["c:q:garden:a", "c:q:garden:a"]);
  assert.deepEqual(saved().under, { topics: { pick: "c:q:garden:a" } });
  p.view.data = { ...p.view.data, cards: { ...p.view.data.cards, items: p.view.data.cards.items.slice(1) } };
  sent.length = 0;
  await press(p, "messages");
  await press(p, "topics");
  assert.deepEqual(sent, []);
});

test("switch off: no strip, the words as before, and nothing of it saved", async () => {
  const p = await tab({ rail: false });
  assert.deepEqual(strip(p), []);
  assert.ok(p.ids().includes("w-topics"));
  p.view.save();
  assert.equal("rail" in saved() || "under" in saved(), false);
  p.view.views.shaping.open("edit");
  p.click("rail-on");
  assert.equal(saved().rail, true);
  p.click("rail-off");
  assert.equal("rail" in saved() || "under" in saved(), false);
});
