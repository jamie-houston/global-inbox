// Your own buttons at the left: each is a fixed list or a saved view. The real `gi` answers `view` and `buttons`, in a made-up home.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { after, test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const root = new URL("..", import.meta.url).pathname, day = new Date().toLocaleDateString("en-CA"), at = new Date(Date.now() - 1800000).toISOString();
const homes = [];
after(() => { for (const h of homes) rmSync(h, { recursive: true, force: true }); });

const run = (id, state, project) => ({ id, name: id, role: "impl", state, project, since: Math.floor(Date.now() / 1000) - 600, private: false, at: [], button: "Go to session", args: ["resume", id] });
const page = (project) => ({ project, queue: false, cards: [], done: 0, state: "works", first: "", topics: [], sessions: [] });
const line = (project, name) => ({ project, area: null, name, rest: "works", first: "", side: "" });
const GLANCE = { projects: [page("garden"), page("kitchen")], loose: [], lines: [line("garden", "Garden"), line("kitchen", "Kitchen")], stands: {},
  running: [run("s-dig", "waits", "garden"), run("s-taste", "works", "kitchen")] };
const card = (key, project, text) => ({ id: `q:${project}:${key}`, kind: "question", project: `project:${project}`, group: "needs", needs: true, waits_for_reply: false, title: project, text, short: text, key: `${project}:${key}`, ask: "yesno", choices: [], buttons: [], actions: [] });
const due = (id, project, title) => ({ id: `task:${id}`, task: id, kind: "task", project: `project:${project}`, group: "needs", needs: true, title, text: title, short: title, due: day, buttons: [], actions: [] });
const CARDS = { items: [card("a", "garden", "Green door?"), card("b", "kitchen", "Gas or electric?"), due("7", "garden", "Water the beans")],
  projects: ["garden", "kitchen"].map((p) => ({ id: `project:${p}`, name: p, label: p, area: "home" })), snoozed: [] };
const BOARD = { columns: { now: [{ id: "7", content: "Water the beans", title: "Water the beans", project: "garden", area: "home", due: day }] }, facets: { projects: [] } };
const exec = (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "projects-at-a-glance" ? JSON.stringify({ ...GLANCE, cards: CARDS }) : args[0] === "cards" ? JSON.stringify(CARDS) :
  args[0] === "questions" || args[0] === "queue" ? "[]" : args[0] === "board" ? JSON.stringify(BOARD) : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] === "messages" ? JSON.stringify({ messages: [] }) : "" });

/** A home with the real `gi` and these views. */
function home(views = [["Asks", "what=asks"], ["Questions", "what=question"]]) {
  const dir = mkdtempSync(`${tmpdir()}/gi-own-`);
  homes.push(dir);
  mkdirSync(`${dir}/.config/gi`, { recursive: true });
  writeFileSync(`${dir}/.config/gi/settings.json`, JSON.stringify({ server: "http://127.0.0.1:1" }));
  writeFileSync(`${dir}/.config/gi/views.json`, "[]");
  const gi = (...args) => spawnSync("python3", [`${root}bin/gi`, ...args], { env: { PATH: process.env.PATH, HOME: dir, PYTHONDONTWRITEBYTECODE: "1", GI_PRACTICE_LOCK: process.env.GI_PRACTICE_LOCK ?? "1" }, encoding: "utf8" });
  const ok = (...args) => { const r = gi(...args); assert.equal(r.status, 0, `${args.join(" ")}: ${r.stderr}`); return r.stdout; };
  for (const v of views) ok("view", ...v);
  const views_ = () => JSON.parse(ok("view", "--json")), row = () => JSON.parse(ok("buttons", "--json")).row;
  return { dir, gi, ok, views: views_, row, file: `${dir}/.config/gi/buttons.json` };
}

async function tab(h, { rail = true, sessions = false, pick = null, view = {}, herdr = {} } = {}) {
  const was = { word: "topics", ...(rail && { rail: true }), ...(sessions && { sessions: true }), ...(pick && { pickOne: true, proj: pick }), ...view };
  const sent = [];
  const answer = async (cmd, args) => {
    if (cmd.endsWith("/gi") && (args[0] === "view" || args[0] === "buttons")) {
      sent.push(args);
      const r = h.gi(...args);
      return { code: r.status, stdout: r.stdout, stderr: r.stderr };
    }
    return exec(cmd, args);
  };
  const p = await open(answer, was.word, { terminals: [], ...herdr, shared: { "needs-me.view": was } });
  Object.defineProperty(globalThis.fake, "views", { get: () => h.views() });
  p.sent = sent;
  p.read = async () => { p.view.refresh(p.cx, true); await p.settle(); };
  await p.read();
  return p;
}
const strip = (p) => p.ids().filter((id) => id.startsWith("rail-") && !["rail-off", "rail-on"].includes(id)) // off, on: the switch on the Settings screen
  .filter((id) => id !== "rail").map((id) => id.slice(5));
const lit = (p) => strip(p).filter((k) => p.find(`rail-${k}`).weight === "semibold");
const press = async (p, key) => { p.ids(); p.view.railMoved = 0; p.click(`rail-${key}`); await p.settle(); };
const words = (n) => (typeof n === "string" ? [n] : (n?.kids ?? []).flatMap(words));
const number = (p, key) => { p.ids(); return words(p.find(`rail-${key}`)).slice(1).join(""); };
const listed = (p) => { p.ids(); return p.view.placed.filter((x) => typeof x === "string" && !/^(rail-|w-|view-\d)/.test(x)); };
const click = async (p, id) => { p.ids(); p.view.railMoved = 0; p.click(id); await p.settle(); };
const names = (p) => { p.ids(); return p.view.views.list.map((v, n) => (p.find(`view-${n}`) ? v.name : null)).filter(Boolean); };
const FIXED = ["topics", "tasks", "messages", "mail", "jobs"];

test("without the file the starting row, with Tasks as the name; with the switch off nothing changes and nothing is asked of gi buttons", async () => {
  const h = home(), p = await tab(h);
  assert.deepEqual(strip(p), FIXED);
  assert.ok(words(p.find("rail-tasks")).includes("Tasks"));
  assert.ok(p.ids().includes("strip-edit"));
  assert.equal(existsSync(h.file), false);
  h.ok("buttons", "--add", "Asks");
  const off = await tab(h, { rail: false });
  assert.deepEqual(strip(off), []);
  assert.deepEqual(names(off), ["Asks", "Questions"], "all views stay over the list");
  assert.ok(!off.sent.some((a) => a[0] === "buttons"));
});

test("a view on the strip leaves the row of views, and shows what it shows there", async () => {
  const h = home(), plain = await tab(h, { rail: false });
  plain.view.views.press(plain.view.views.list[0], plain.cx);
  const want = listed(plain);
  h.ok("buttons", "--add", "Asks", "--place", "2");
  const p = await tab(h);
  assert.deepEqual(strip(p), ["topics", "view:Asks", "tasks", "messages", "mail", "jobs"]);
  assert.deepEqual(names(p), ["Questions"]);
  await press(p, "view:Asks");
  assert.deepEqual(listed(p).filter((x) => x.startsWith("row") || x.includes(":")), want.filter((x) => x.startsWith("row") || x.includes(":")));
  assert.ok(p.text().includes("Green door?") && p.text().includes("Gas or electric?"));
  await press(p, "view:Asks");
  assert.deepEqual(lit(p), ["view:Asks"], "a second press doesn't show everything");
});

test("while a view at the left is pressed there is no row of the others; Filter and what it hides stay, and so does the project picker", async () => {
  const h = home([["Asks", "what=asks"], ["Questions", "what=question"], ["Loud", "what=task", 'filters=[["priority", 1]]']]);
  h.ok("buttons", "--add", "Asks"); h.ok("buttons", "--add", "Loud");
  const p = await tab(h);
  assert.deepEqual(names(p), ["Questions"]);
  await press(p, "view:Asks");
  assert.deepEqual(names(p), []);
  assert.ok(p.find("shape-filter") && p.find("strip-edit"));
  await click(p, "shape-filter");
  assert.deepEqual([names(p), lit(p)], [[], ["view:Asks"]]);
  await press(p, "view:Loud");
  assert.ok(p.find("kept-0"), "what it hides");
  await click(p, "kept-0");
  assert.ok(!p.find("kept-0") && p.find("shape-filter"));
  await press(p, "topics");
  assert.deepEqual(names(p), ["Questions"]);
  const picked = await tab(h, { pick: "garden" });
  assert.deepEqual(names(picked), ["Questions"]);
  await press(picked, "view:Asks");
  assert.deepEqual([names(picked), lit(picked)], [[], ["view:Asks"]]);
  assert.ok(picked.find("pick-open") && picked.find("pick-clear"));
  const off = await tab(h, { rail: false });
  off.view.views.press(off.view.views.list[0], off.cx);
  assert.deepEqual(names(off), ["Asks", "Questions", "Loud"]);
});

test("the red number is what waits or is due in the view, as Overview counts it", async () => {
  const h = home([["Asks", "what=asks"], ["Questions", "what=question"], ["All", "status=needs"], ["Chores", "what=task"], ["Old", "what=message"], ["Work", "what=work"]]);
  for (const n of ["Asks", "Questions", "All", "Chores", "Old", "Work"]) h.ok("buttons", "--add", n);
  const p = await tab(h);
  assert.equal(number(p, "topics"), "3");
  assert.equal(number(p, "view:All"), "2"); // the two questions: that is what the view shows
  assert.equal(number(p, "view:Chores"), "1"); // the task that is due
  assert.equal(number(p, "view:Asks"), "2");
  assert.equal(number(p, "view:Questions"), "2");
  assert.equal(number(p, "view:Old"), "");
  assert.equal(number(p, "view:Work"), "1", "the session that waits");
  p.view.data = { ...p.view.data, failed: { queue: "no" } };
  p.view.settle(p.cx);
  assert.equal(number(p, "view:Asks"), "2?");
  const picked = await tab(h, { pick: "garden" });
  assert.deepEqual([number(picked, "view:All"), number(picked, "view:Asks"), number(picked, "view:Chores"), number(picked, "view:Work")], ["1", "1", "1", "1"]);
});

test("the numbers are worked out once for a reading, not at each draw", async () => {
  const h = home();
  h.ok("buttons", "--add", "Asks");
  const p = await tab(h);
  const was = p.view.views.reds;
  assert.equal(was.n["Asks"], "2");
  p.ids(); p.ids();
  assert.equal(p.view.views.reds, was);
});

test("exactly one button is lit: each kind of view, a restart, a project picked", async () => {
  const views = [["Asks", "what=asks"], ["Chores", "what=task"], ["Topics", "what=topic"], ["Projects", "what=project"], ["Said", "what=message"], ["Work", "what=work"]];
  const h = home(views);
  for (const [n] of views) h.ok("buttons", "--add", n);
  for (const pick of [null, "garden"]) {
    const p = await tab(h, { pick });
    for (const key of [...views.map(([n]) => `view:${n}`), "topics", "tasks", "messages", "view:Asks", "mail", "view:Chores", "topics"]) {
      await press(p, key);
      assert.deepEqual(lit(p), [key], `${key}, pick ${pick}`);
      const again = await tab(h, { view: globalThis.fake.shared["needs-me.view"] });
      // what a button showed on a project's page isn't kept over a restart, so there it may be Overview that is lit
      if (pick) assert.equal(lit(again).length, 1, `${key} after a restart, pick ${pick}`);
      else assert.deepEqual(lit(again), [key], `${key} after a restart`);
      p.ids();
    }
  }
});

test("a view that means nothing under the pick says so and stays lit", async () => {
  const h = home([["Projects", "what=project"]]);
  h.ok("buttons", "--add", "Projects");
  const p = await tab(h, { pick: "garden" });
  await press(p, "view:Projects");
  assert.ok(p.text().includes("means nothing on"), p.text());
  assert.deepEqual(lit(p), ["view:Projects"]);
  assert.equal(number(p, "view:Projects"), "");
});

test("a pick changed while a view is shown: it stays that view", async () => {
  const h = home();
  h.ok("buttons", "--add", "Asks");
  const p = await tab(h, { view: { pickOne: true } });
  await press(p, "view:Asks");
  p.click("pick-open");
  p.view.pickMoved = 0;
  p.click("pick-garden");
  assert.deepEqual(lit(p), ["view:Asks"]);
  assert.deepEqual(p.view.views.ids(), ["c:q:garden:a"]);
  p.click("pick-clear");
  assert.deepEqual(lit(p), ["view:Asks"]);
  assert.equal(p.view.views.ids().length, 2);
});

test("a list that was taken off and opened by a link has its button at the foot until you leave; a view deleted while open leaves Overview lit", async () => {
  const h = home();
  h.ok("buttons", "Overview", "Asks");
  const p = await tab(h);
  assert.deepEqual(strip(p), ["topics", "view:Asks"]);
  p.view.choose("messages", p.cx);
  assert.deepEqual([strip(p), lit(p)], [["topics", "view:Asks", "messages"], ["messages"]]);
  p.view.choose("tasks", p.cx);
  assert.deepEqual([strip(p), lit(p)], [["topics", "view:Asks", "tasks"], ["tasks"]]);
  await press(p, "topics");
  assert.deepEqual(strip(p), ["topics", "view:Asks"]);
  await press(p, "view:Asks");
  h.ok("view", "Asks", "--remove");
  await p.read();
  assert.deepEqual([strip(p), lit(p)], [["topics"], ["topics"]]);
});

test("what gi does shows at the next reading", async () => {
  const h = home(), p = await tab(h);
  h.ok("buttons", "--add", "Asks", "--place", "2");
  await p.read();
  assert.deepEqual(strip(p), ["topics", "view:Asks", "tasks", "messages", "mail", "jobs"]);
  h.ok("view", "Asks", "--rename", "Waiting");
  await p.read();
  assert.deepEqual(strip(p)[1], "view:Waiting");
  h.ok("buttons", "--take-off", "Waiting");
  await p.read();
  assert.deepEqual(strip(p), FIXED);
});

test("Edit adds, moves and takes off, each with Undo, and gi buttons shows the same", async () => {
  const h = home(), p = await tab(h, { view: { word: "messages" } });
  await click(p, "strip-edit");
  assert.deepEqual(lit(p), []); // the gear alone
  const same = () => assert.deepEqual(strip(p).map((k) => k.replace("view:", "")), h.row().filter((k) => k !== "sessions")); // All live sessions is off
  const undo = async (was) => { await click(p, "shape-undo"); assert.deepEqual(h.row(), was); same(); };
  let was = h.row();
  await click(p, "offer-view:Asks");
  assert.deepEqual(h.row(), [...was, "Asks"]);
  same();
  await undo(was);
  await click(p, "offer-view:Asks");
  was = h.row();
  await click(p, `button-up-${was.length - 1}`);
  assert.equal(h.row().at(-2), "Asks");
  same();
  await undo(was);
  await click(p, "button-down-1");
  assert.deepEqual(h.row().slice(1, 3), [was[2], was[1]]);
  await undo(was);
  assert.equal(p.ids().includes("button-off-0"), false, "Overview can't be taken off");
  await click(p, "button-off-1");
  assert.equal(h.row().includes(was[1]), false);
  same();
  await undo(was);
});

test("Back to the starting buttons: the row as at the start, every view still there, and Undo restores it", async () => {
  const h = home();
  h.ok("buttons", "Overview", "Questions", "Asks");
  const p = await tab(h);
  await click(p, "strip-edit");
  const views = h.views();
  await click(p, "buttons-reset");
  assert.deepEqual([strip(p), existsSync(h.file), h.views()], [FIXED, false, views]);
  await click(p, "shape-undo");
  assert.deepEqual(h.row(), ["topics", "Questions", "Asks"]);
  assert.deepEqual(strip(p), ["topics", "view:Questions", "view:Asks"]);
});

test("a view deleted or renamed on the Settings screen takes its button along, and Undo brings it back in its place", async () => {
  const h = home();
  h.ok("buttons", "--add", "Asks", "--place", "2");
  const p = await tab(h);
  await click(p, "strip-edit");
  await click(p, "delete-0");
  assert.deepEqual(strip(p), FIXED);
  await click(p, "shape-undo");
  assert.deepEqual(strip(p), ["topics", "view:Asks", "tasks", "messages", "mail", "jobs"]);
  p.view.views.shaping.names.get("Asks").set_value("Waiting");
  await click(p, "edit-done");
  assert.equal(strip(p)[1], "view:Waiting");
});

test("after Save as a view, Put it at the left", async () => {
  const h = home(), p = await tab(h);
  await press(p, "topics");
  p.view.views.put({ what: "plan" }, p.cx);
  await click(p, "shape-name");
  p.view.views.shaping.input.set_value("Plans");
  await click(p, "shape-save");
  await click(p, "shape-put");
  assert.equal(h.row().at(-1), "Plans");
  assert.deepEqual(lit(p), ["view:Plans"]);
});

test("a press within half a second after the row moved does nothing", async () => {
  const h = home(), p = await tab(h);
  p.ids(); p.view.railMoved = 0;
  h.ok("buttons", "--add", "Asks", "--place", "2");
  await p.read();
  p.ids();
  p.click("rail-tasks");
  assert.equal(p.view.list, "topics");
});

test("two windows: Undo in one takes back its own change only, not what the other or a command did since", async () => {
  const h = home(), p = await tab(h), other = await tab(h);
  await click(p, "strip-edit");
  await click(p, "offer-view:Asks");
  await click(other, "strip-edit");
  await click(other, "offer-view:Questions");
  await click(p, "shape-undo");
  assert.deepEqual(h.row(), ["topics", "sessions", "tasks", "messages", "mail", "jobs", "Questions"]);
  await click(p, "button-off-2");
  h.ok("buttons", "--take-off", "Questions");
  await click(p, "shape-undo");
  assert.deepEqual(h.row(), ["topics", "sessions", "tasks", "messages", "mail", "jobs"]);
});

test("the row moved by a command while Edit is open: a press just then changes nothing", async () => {
  const h = home(), p = await tab(h);
  await click(p, "strip-edit");
  p.ids(); p.view.railMoved = 0;
  h.ok("buttons", "--add", "Asks", "--place", "2");
  await p.read();
  const was = h.row();
  p.ids();
  p.click("button-off-2");
  await p.settle();
  assert.deepEqual(h.row(), was);
});

test("one reading of gi buttons that fails keeps the row; the switch turned on during a reading shows the owner's row", async () => {
  const h = home(), real = h.gi;
  h.ok("buttons", "Overview", "Asks");
  const p = await tab(h);
  h.gi = (...args) => (args[0] === "buttons" ? { status: 1, stdout: "", stderr: "busy" } : real(...args));
  await p.read();
  assert.deepEqual(strip(p), ["topics", "view:Asks"]);
  h.gi = real;
  const off = await tab(h, { rail: false });
  off.view.refresh(off.cx, true);
  off.view.showRail(true, off.cx);
  await off.settle();
  assert.deepEqual(strip(off), ["topics", "view:Asks"]);
});

test("Edit says of a list in the row why it isn't at the left", async () => {
  const h = home(), p = await tab(h);
  await click(p, "strip-edit");
  assert.ok(p.text().includes("Sessions (shows when All live sessions is on)"), p.text());
});

test("a file that doesn't read: the starting row, said on screen, and Edit doesn't write over it", async () => {
  const h = home();
  writeFileSync(h.file, "not json{");
  const p = await tab(h);
  assert.deepEqual(strip(p), FIXED);
  assert.ok(p.text().includes("Can't read your buttons"), p.text());
  await click(p, "strip-edit");
  await click(p, "offer-view:Asks");
  assert.ok(p.text().includes("doesn't read"));
});

test("an older gi, which has no buttons, leaves the starting row", async () => {
  const h = home(), real = h.gi;
  h.gi = (...args) => (args[0] === "buttons" ? { status: 2, stdout: "", stderr: "invalid choice" } : real(...args));
  const p = await tab(h);
  assert.deepEqual(strip(p), FIXED);
});

test("1, 12 and 30 buttons with long and wide names: the strip scrolls, Edit stays outside what scrolls, and it is drawn quickly", async () => {
  const views = Array.from({ length: 30 }, (_, i) => [`WWWWMMMM WWWWMMMM and a long name ${i}`, "what=asks"]);
  const h = home(views);
  for (const count of [1, 12, 30]) {
    h.ok("buttons", "Overview", ...views.slice(0, count - 1).map(([n]) => n));
    const p = await tab(h);
    assert.equal(strip(p).length, count);
    const inside = [], walk = (n) => { if (n?.id_) inside.push(n.id_); for (const k of n?.kids ?? []) walk(k); };
    walk(p.find("strip-list"));
    assert.equal(inside.includes("strip-edit"), false);
    assert.ok(p.ids().includes("strip-edit"));
    const list = p.find("strip-list");
    assert.ok("min_w" in list === false);
    const started = performance.now();
    p.ids();
    assert.ok(performance.now() - started < 500);
  }
});

test("a view of topics and sessions on the strip reads Herdr's live list for its number", async () => {
  const h = home([["Work", "what=work"]]);
  h.ok("buttons", "--add", "Work");
  const p = await tab(h);
  assert.equal(p.view.readsLive, true);
  h.ok("buttons", "--take-off", "Work");
  await p.read();
  assert.equal(p.view.readsLive, false);
});
