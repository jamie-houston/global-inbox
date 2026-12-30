// The list of all live sessions (the word "Sessions", off until switched on). Two readings are joined: the glance's and Herdr's live
// list. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const ran = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => ["resume", "continue"].includes(a[0]));
const go = (id) => ({ button: "Go to session", args: ["resume", id] });
const sess = (id, name, state, more = {}) => ({ id, name, role: "impl", state, step: null, ...go(id), ...more });
const now = Math.floor(Date.now() / 1000);
const known = (id, name, state, at, more = {}) => ({ id, name, role: "impl", state, project: "garden", since: now - 600, private: false, at: at ? [at] : [], ...go(id), ...more });
const topic = (name, title, sessions) => ({ id: name, name, title, state: "works", private: title === "A private topic", for: null, since: null, line: "", cards: [], steps: [], sessions, buttons: {}, came: [], said: [], notes: [], left: [], tasks: [], made: [] });

const GLANCE = {
  projects: [{ project: "garden", queue: false, cards: [], done: 0, state: "works", first: "",
    topics: [topic("shed", "Paint the shed", [sess("s-paint", "painter", "works"), sess("s-gone", "old one", "ended")]),
      topic("secret", "A private topic", [sess("s-secret", "a private session", "idle")])],
    sessions: [sess("s-loose", "wanderer", "idle")] }],
  loose: [], lines: [], stands: {},
  running: [known("s-paint", "painter", "works", "a1"), known("s-secret", "a private session", "idle", "a2", { private: true }),
    known("s-loose", "wanderer", "idle", "a3", { since: now - 7200 }), known("s-desk", "front desk", "idle", "a4", { role: "desk", project: "" }),
    known("s-app", "in the app", "works", null, { button: undefined, args: undefined, note: "open in the Claude app" })],
};
const term = (address, status, name, more = {}) => ({ address, state: "live", agent: "claude-code", status, name, ...more });
const LIVE = [term("a1", "working", "✳ painting"), term("a2", "done", "Dentist notes"), term("a3", "done", "wanderer"), term("a4", "done", "desk"),
  term("a9", "working", "✳ unknown to the record"), { address: "a8", state: "live", name: "a shell" }, term("a7", "done", "over", { state: "exited" })];

async function tab({ on = true, live = LIVE, glance = GLANCE, ...herdr } = {}) {
  const exec = async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "projects-at-a-glance" ? JSON.stringify(glance) : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : "" });
  const p = await open(exec, "topics", { terminals: live, ...herdr, shared: { "needs-me.view": { word: on ? "sessions" : "topics", ...(on && { sessions: true }) } } });
  await p.settle();
  return p;
}
/** The lines of the list, in order: the ids it draws. */
const lines = (p) => { p.ids(); return p.view.placed.filter((x) => typeof x === "string" && /^(s-|a\d)/.test(x) && !x.includes(" ")); };

test("with the switch off there is no word, and nothing new is read or saved", async () => {
  const p = await tab({ on: false });
  assert.equal(p.ids().includes("w-sessions"), false);
  assert.equal("live" in p.view.data, false);
  p.view.save();
  assert.equal("sessions" in globalThis.fake.shared["needs-me.view"], false);
  p.view.views.shaping.open("edit");
  p.click("sessions-on");
  assert.equal(globalThis.fake.shared["needs-me.view"].sessions, true);
  assert.equal(p.ids().includes("w-sessions"), true);
  p.click("sessions-off");
  assert.equal("sessions" in globalThis.fake.shared["needs-me.view"], false);
  assert.equal("live" in p.view.data, false);
});

test("every open session is there once, and no ended one", async () => {
  const p = await tab();
  assert.deepEqual(lines(p).sort(), ["a9", "s-app", "s-desk", "s-loose", "s-paint", "s-secret"]);
  const text = p.text();
  for (const words of ["painter", "wanderer", "front desk", "a session with no name yet", "Paint the shed", "on no topic", "garden"]) assert.ok(text.includes(words), words);
  assert.ok(!text.includes("unknown to the record"), "not read yet: it may be a private one");
  assert.ok(!text.includes("old one") && !text.includes("a shell") && !/\bover\b/.test(text));
  assert.ok(lines(p).indexOf("s-loose") < lines(p).indexOf("s-desk"), "in a group the longest first");
});

test("one that starts to ask is at the top after the 5 s look, and counted on the word", async () => {
  const p = await tab();
  assert.ok(!p.text().includes("Waits for you"));
  assert.equal(lines(p)[0] === "s-loose", false);
  globalThis.fake.terminals = LIVE.map((t) => (t.address === "a3" ? { ...t, status: "blocked" } : t));
  p.cx.sessions();
  await p.settle();
  assert.equal(lines(p)[0], "s-loose");
  assert.ok(p.text().includes("Sessions 1"));
});

test("a private one shows the words it shows on its project's page, never Herdr's name", async () => {
  const p = await tab();
  assert.ok(p.text().includes("a private session") && p.text().includes("A private topic"));
  assert.ok(!p.text().includes("Dentist"));
  globalThis.fake.terminals = LIVE.map((t) => (t.address === "a2" ? { ...t, status: "blocked" } : t));
  p.cx.sessions();
  await p.settle();
  assert.ok(!p.text().includes("Dentist"), "also once it asks");
});

test("a list that moved just before a press doesn't press another session's button", async () => {
  const p = await tab();
  p.ids(); p.view.shiftedAt = 0;
  globalThis.fake.terminals = LIVE.map((t) => (t.address === "a3" ? { ...t, status: "blocked" } : t));
  p.cx.sessions();
  await p.settle();
  p.click("session-s-paint"); // drawn by this very press: it moved just now
  await p.settle();
  assert.deepEqual(ran(), []);
  p.view.shiftedAt = 0;
  p.click("session-s-paint");
  await p.settle();
  assert.deepEqual(ran(), [["resume", "s-paint"]]);
});

test("one Herdr alone knows is gone to by its window", async () => {
  const p = await tab();
  p.ids(); p.view.shiftedAt = 0;
  p.click("session-a9");
  assert.deepEqual(globalThis.fake.commands.map((c) => c[0]), ["terminal.keep", "agent.focus"]);
});

const moved = async (p, terminals) => { globalThis.fake.terminals = terminals; p.cx.sessions(); await p.settle(); };

test("an agent the record never has keeps Herdr's name", async () => {
  const p = await tab({ live: [...LIVE, term("a10", "working", "another make", { agent: "codex" })] });
  assert.ok(p.text().includes("another make"));
});

test("a session open in two windows is there once, and waits if one of them does", async () => {
  const running = GLANCE.running.map((r) => (r.id === "s-loose" ? { ...r, at: ["a3", "a5"] } : r));
  const p = await tab({ glance: { ...GLANCE, running }, live: [...LIVE, term("a5", "blocked", "wanderer")] });
  assert.equal(lines(p).includes("a5"), false);
  assert.equal(lines(p)[0], "s-loose");
});

test("a heading that comes or goes moves the lines too: a press just then isn't taken", async () => {
  const two = [term("a1", "blocked", "painting"), term("a3", "done", "wanderer")];
  const p = await tab({ live: two, glance: { ...GLANCE, running: GLANCE.running.filter((r) => ["s-loose", "s-paint"].includes(r.id)) } });
  const before = lines(p);
  p.view.shiftedAt = 0;
  await moved(p, [two[0], { ...two[1], status: "blocked" }]); // both wait now: the second heading is gone, the order is the same
  p.view.shiftedAt = 0;
  p.click("session-s-loose");
  await p.settle();
  assert.deepEqual([before, lines(p)], [["s-paint", "s-loose"], ["s-paint", "s-loose"]]);
  assert.deepEqual(ran(), []);
});

test("a line on top that says a reading failed moves the lines too", async () => {
  const p = await tab();
  p.ids();
  p.view.topics.error = "away";
  p.view.shiftedAt = 0;
  p.click("session-s-paint");
  await p.settle();
  assert.deepEqual(ran(), []);
});

test("a window that has closed since isn't pressed", async () => {
  const p = await tab();
  p.ids(); p.view.shiftedAt = 0;
  globalThis.fake.terminals = LIVE.filter((t) => t.address !== "a9");
  p.click("session-a9");
  assert.deepEqual(globalThis.fake.commands, []);
});

test("one the record still has as paused is drawn, as idle", async () => {
  const p = await tab({ glance: { ...GLANCE, running: [...GLANCE.running, known("s-back", "came back", "paused", null)] } });
  assert.ok(p.text().includes("came back"));
});
