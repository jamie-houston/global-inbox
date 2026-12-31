// The view "Work" (what=work): every open topic once with its sessions under it, and the open sessions on no open topic. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { test } from "node:test";
import * as lines from "../screens/task-list/lines.js";
import * as shape from "../screens/task-list/list-shape.js";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const here = new URL("..", import.meta.url).pathname, { rules } = lines;
const go = (id) => ({ button: "Go to session", args: ["resume", id] });
const sess = (id, name, state) => ({ id, name, role: "impl", state, step: null, ...go(id) });
const now = Math.floor(Date.now() / 1000);
const known = (id, name, at, project, more = {}) => ({ id, name, role: "impl", state: "idle", project, since: now - 600, private: false, at: [at], ...go(id), ...more });
const topic = (name, title, state, sessions = [], more = {}) => ({ id: name, name, title, state, private: false, for: null, since: null, line: "", cards: [], steps: [], sessions, buttons: {}, came: [], said: [], notes: [], left: [], tasks: [], made: [], ...more });
const project = (name, topics) => ({ project: name, queue: false, topics, cards: [], sessions: [], done: 0, state: "works", first: "" });

const GLANCE = {
  projects: [
    project("garden", [topic("shed", "Paint the shed", "works", [sess("s-paint", "painter", "idle"), sess("s-over", "ended one", "ended")]),
      topic("gate", "Mend the gate", "needs"), topic("pond", "Dig the pond", "stopped"), topic("hedge", "Cut the hedge", "planned", [sess("s-hedge", "trimmer", "idle")]),
      topic("roof", "Tile the roof", "blocked"), topic("bench", "Some bench", "idea"),
      topic("secret", "A private topic", "works", [sess("s-secret", "a private session", "idle")], { private: true }),
      topic("old", "Old finished work", "done", [sess("s-late", "lingerer", "idle")], { signed: 0, ended: now - 9000, came_out: null }),
      topic("older", "Signed off work", "done", [], { signed: now - 8000, ended: now - 9000, came_out: null })]),
    project("kitchen", [topic("tap", "Fix the tap", "works")]),
  ],
  loose: [], lines: [{ project: "garden", name: "garden" }, { project: "kitchen", name: "kitchen" }], stands: {},
  running: [known("s-paint", "painter", "a1", "garden"), known("s-hedge", "trimmer", "a2", "garden"), known("s-secret", "a private session", "a3", "garden", { private: true }),
    known("s-late", "lingerer", "a4", "garden"), known("s-loose", "wanderer", "a5", "kitchen"), known("s-desk", "front desk", "a6", "", { role: "desk" })],
};
const term = (address, status, name) => ({ address, state: "live", agent: "claude-code", status, name });
const LIVE = [term("a1", "done", "painting"), term("a2", "done", "trimmer"), term("a3", "done", "Dentist notes"), term("a4", "done", "lingerer"), term("a5", "done", "wanderer"), term("a6", "done", "desk")];
const notes = [{ id: "project:garden", name: "Garden", area: "home", label: "garden" }, { id: "project:kitchen", name: "Kitchen", area: "work", label: "kitchen" }];
const CARDS = { items: [], groups: { blocked: [], running: [], touched: [], history: [] }, projects: notes, snoozed: [], unsent: 0 };

const OPEN = ["Paint the shed", "Mend the gate", "Dig the pond", "Cut the hedge", "Tile the roof", "Some bench", "A private topic", "Fix the tap"];
const SESSIONS = ["s-paint", "s-hedge", "s-secret", "s-late", "s-loose", "s-desk"];
const WORK = { name: "Work", what: "work" };

async function tab({ views = [WORK], on = "Work", glance = GLANCE, live = LIVE } = {}) {
  const exec = async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "projects-at-a-glance" ? JSON.stringify(glance) : args[0] === "cards" ? JSON.stringify(CARDS) : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : "" });
  const p = await open(exec, "topics", { views, terminals: live, shared: { "needs-me.view": { word: "topics", view: on } } });
  await p.settle();
  return p;
}
/** What is drawn, in order: group names, fold names, topic titles and session ids. */
const sessionIds = (p) => { p.ids(); return p.view.placed.filter((x) => SESSIONS.includes(x) || /^a\d$/.test(x)); };
const count = (text, words) => text.split(words).length - 1;
const at = (text, words) => { const i = text.indexOf(words); assert.ok(i >= 0, words); return i; };

test("every open topic and every open session is there exactly once, and nothing done or closed", async () => {
  const p = await tab();
  p.view.unfolded.set("queue:Planned", 100);
  p.view.unfolded.set("queue:Waiting", 100);
  p.view.views.prepare();
  const text = p.text();
  for (const title of OPEN) assert.equal(count(text, title) >= 1, true, title);
  for (const title of OPEN.filter((t) => t !== "A private topic")) assert.equal(count(text, title), 1, title);
  assert.deepEqual(sessionIds(p).sort(), [...SESSIONS].sort());
  assert.ok(!text.includes("Signed off work") && !text.includes("ended one") && !text.includes("Finished, last 7 days"));
  assert.equal(count(text, "Old finished work"), 1, "only as where the session that is still open is");
  assert.ok(at(text, "lingerer") > at(text, "Sessions on no topic"), "one of a done topic is with those on none");
});

test("the groups stand in their order, and the last three are folded to their number", async () => {
  const p = await tab(), text = p.text();
  const order = ["Needs you", "Mend the gate", "With the desk", "Working now", "Paint the shed", "painter", "Sessions on no topic", "Planned", "Waiting"].map((w) => at(text, w));
  assert.deepEqual(order, [...order].sort((a, b) => a - b));
  assert.ok(at(text, "Dig the pond") < at(text, "Working now"), "stopped is with the desk, above what runs");
  for (const hidden of ["Cut the hedge", "Tile the roof", "Some bench"]) assert.ok(!text.includes(hidden), hidden);
  assert.ok(!sessionIds(p).includes("s-hedge"), "folded with its topic");
});

test("a session that starts to ask brings its topic under Needs you with the 5 s look", async () => {
  const p = await tab();
  assert.ok(at(p.text(), "Paint the shed") > at(p.text(), "Working now"));
  globalThis.fake.terminals = LIVE.map((t) => (t.address === "a1" ? { ...t, status: "blocked" } : t.address === "a2" ? { ...t, status: "blocked" } : t));
  p.cx.sessions();
  await p.settle();
  const text = p.text();
  assert.ok(at(text, "Paint the shed") < at(text, "Working now"));
  assert.ok(at(text, "Cut the hedge") < at(text, "Working now"), "a folded one comes out of its fold");
  assert.ok(sessionIds(p).includes("s-hedge"));
  globalThis.fake.terminals = LIVE.map((t) => (t.address === "a5" ? { ...t, status: "blocked" } : t));
  p.cx.sessions();
  await p.settle();
  assert.ok(at(p.text(), "wanderer") < at(p.text(), "Working now"), "one on no topic that waits too");
});

test("live sessions are read for it also with the list of all sessions off, and not without it", async () => {
  const p = await tab();
  assert.ok("live" in p.view.data);
  const off = await tab({ on: "" });
  assert.equal("live" in off.view.data, false);
  off.click("view-0");
  assert.ok("live" in off.view.data, "read as soon as it is pressed");
});

test("Go to session goes there, and not on a list that just moved", async () => {
  const p = await tab();
  const ran = () => globalThis.fake.ran.map(([, a]) => a).filter((a) => a[0] === "resume");
  p.ids(); p.view.shiftedAt = Date.now();
  p.click("session-s-paint");
  await p.settle();
  assert.equal(ran().length, 0);
  p.view.shiftedAt = 0;
  p.click("session-s-paint");
  await p.settle();
  assert.deepEqual(ran(), [["resume", "s-paint"]]);
});

test("a private topic and session show the words of their project's page, never Herdr's name", async () => {
  const p = await tab();
  const list = () => p.text().split("Topics and sessions ·")[1]; // the list itself: Overview's own lines beside it aren't this view's
  assert.ok(list().includes("A private topic") && list().includes("a private session"));
  assert.ok(!list().includes("Dentist"));
  globalThis.fake.terminals = LIVE.map((t) => (t.address === "a3" ? { ...t, status: "blocked" } : t));
  p.cx.sessions();
  await p.settle();
  assert.ok(list().includes("a private session") && !list().includes("Dentist"), "also once it asks");
});

test("a private session that isn't on its project's page is on no project here", async () => {
  const glance = { ...GLANCE, running: [...GLANCE.running, known("s-hidden", "a private session", "a7", "kitchen", { private: true })] }, live = [...LIVE, term("a7", "blocked", "Dentist again")];
  const has = async (view) => { const p = await tab({ views: [{ ...WORK, ...view }], glance, live }); p.ids(); return [p.view.placed.includes("s-hidden"), p.view.views.ready().byId.get("session:s-hidden").projectName]; };
  assert.deepEqual(await has({}), [true, ""]);
  assert.deepEqual(await has({ project: "kitchen" }), [false, ""]);
  assert.deepEqual(await has({ area: "work" }), [false, ""]);
});

test("with nothing in it, it doesn't offer the topics that are done", async () => {
  const p = await tab({ views: [{ ...WORK, project: "garden" }], glance: { ...GLANCE, running: [], projects: [project("garden", [topic("old", "Old finished work", "done", [], { signed: 0, ended: now - 9000, came_out: null })])] }, live: [] });
  assert.ok(p.text().includes("Nothing here now."));
  assert.ok(!p.text().includes("Show topics"));
});

test("a topic that moves up counts as a move: a press just after it goes nowhere", async () => {
  const p = await tab();
  p.ids(); p.view.shiftedAt = 0;
  p.ids();
  assert.equal(p.view.shiftedAt, 0, "nothing moved");
  globalThis.fake.terminals = LIVE.map((t) => (t.address === "a2" ? { ...t, status: "blocked" } : t));
  p.cx.sessions();
  await p.settle();
  p.click("session-s-loose");
  await p.settle();
  assert.ok(!globalThis.fake.ran.some(([, a]) => a[0] === "resume"));
});

test("an area gives only that area, and says how many sessions have none", async () => {
  const p = await tab({ views: [{ ...WORK, area: "work" }] });
  const text = p.text();
  assert.ok(text.includes("Fix the tap") && text.includes("wanderer"));
  assert.ok(!text.includes("Paint the shed") && !text.includes("front desk"));
  assert.ok(text.includes("1 session has no area, so it isn't here."), text);
});

test("its filters are project and area only, and it says what it is", () => {
  const v = rules.tidy({ what: "work", status: "works", step: "plan", due: "today", place: "home", minutes: 15, show: "last", group: "date", order: "new" });
  assert.deepEqual(v, { ...rules.PLAIN, what: "work", group: "work" });
  assert.deepEqual(rules.picks(v).map((r) => r.key), ["what", "project"]);
  assert.equal(rules.words(v), "Topics and sessions");
  assert.equal(shape.says(v, []), "Topics and sessions");
  assert.ok(shape.picks(v, []).map((r) => r.key).every((k) => k === "what" || k === "project"));
});

test("with 115 topics and 20 sessions the draw stays within what Herdr takes", async () => {
  const states = ["needs", "works", "planned", "blocked", "idea"];
  const many = Array.from({ length: 115 }, (_, i) => topic(`t${i}`, `Made-up topic number ${i} with a long name that goes on and on`, states[i % 5], i < 20 ? [sess(`m${i}`, `made-up session ${i}`, "idle")] : []));
  const glance = { ...GLANCE, projects: [project("garden", many)], running: Array.from({ length: 20 }, (_, i) => known(`m${i}`, `made-up session ${i}`, `b${i}`, "garden")) };
  const live = Array.from({ length: 20 }, (_, i) => term(`b${i}`, "done", `s${i}`));
  const p = await tab({ glance, live });
  const started = performance.now();
  p.ids();
  assert.ok(performance.now() - started < 1000);
  assert.ok(p.view.placed.length < 250, `${p.view.placed.length}`);
  assert.ok(p.text().includes("Planned · 46"), "with what has no plan yet");
});

test("the other views hold what they held: no session, and done topics as before", () => {
  const data = { glance: GLANCE, cards: CARDS, board: { columns: {} }, questions: [], queue: [], said: { mine: { messages: [], finished: [] }, agents: [], failed: {} }, live: undefined };
  const all = lines.thingsOf(data, Date.now(), ["topic"]);
  assert.equal(all.length, 10);
  assert.ok(all.every((t) => t.sessions === undefined));
  assert.equal(all.find((t) => t.title === "Paint the shed").status, "works");
  assert.ok(!lines.thingsOf(data).some((t) => t.what === "session"));
});

test("gi view makes it on the Mac and refuses it for the phone, with the reason", (t) => {
  const home = mkdtempSync(`${tmpdir()}/gi-work-view-`);
  t.after(() => rmSync(home, { recursive: true, force: true }));
  const gi = (...args) => spawnSync("python3", [`${here}bin/gi`, "view", ...args], { env: { ...process.env, HOME: home }, encoding: "utf8" });
  const made = gi("Work", "what=work");
  assert.equal(made.status, 0, made.stderr);
  const list = JSON.parse(gi("--json").stdout), mine = list.find((v) => v.name === "Work");
  assert.equal(mine.what, "work");
  assert.deepEqual(Object.keys(mine).sort(), Object.keys(list.find((v) => v.name !== "Work")).sort(), "a view is its fields, nothing of what is in it");
  assert.match(gi("Work").stdout, /gi view Work what=work$/m);
  const refused = gi("--on", "phone", "Other", "what=work");
  assert.notEqual(refused.status, 0);
  assert.match(refused.stderr, /not on the phone: a view of topics and sessions/, "for this reason, not for the missing server");
  const wrong = gi("Work", "status=works");
  assert.notEqual(wrong.status, 0);
  assert.match(wrong.stderr, /means nothing/);
  assert.equal(readFileSync(`${home}/.config/gi/views.json`, "utf8").includes("\"Other\""), false);
  writeFileSync(`${home}/.config/gi/settings.json`, JSON.stringify({ hub: "made-up-hub" }));
  const both = gi("Again", "what=work"); // as typed on a Mac with a server: made here, and the server isn't asked
  assert.equal(both.status, 0, both.stderr);
  assert.match(both.stdout, /^Made: Again[\s\S]*Not on the phone: a view of topics and sessions/);
});
