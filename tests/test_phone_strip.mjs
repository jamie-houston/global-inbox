// A topic's page on the phone: the strip on top says the same as on the Mac, from one made-up record (phone_views.py); how old it is when the Mac or the way
// to it is gone; the folds, with what is new in them; and that no screen calls a topic "Stopped".
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import * as lib from "../screens/task-list/lib.js";
import { core, phone } from "./page_fixture.mjs";

const made = JSON.parse(execFileSync("python3", [fileURLToPath(new URL("phone_views.py", import.meta.url))], { maxBuffer: 1 << 26 }));
const copy = (x) => JSON.parse(JSON.stringify(x)), now = () => new Date().toISOString();
const given = (more = {}) => ({ ...copy(made.phone), machines: [{ name: "mac", at: now(), saved: 0 }], ...more });
const open = (list) => phone({ list });
const all = (list) => list.projects.flatMap((p) => p.topics);
const flat = (nodes) => [...nodes].flatMap((n) => [n, ...n.all()]);
const page = (it, id) => it.run(`draw = () => {}; topicView(projects().flatMap((p) => p.topics).find((t) => t.id === ${JSON.stringify(id)})).map((i) => i.make())`);
const top = (it, id) => copy(it.run(`topOf(projects().flatMap((p) => p.topics).find((t) => t.id === ${JSON.stringify(id)}))`) ?? null);
/** The strip of each kind there is, on top of what the record holds: [whose turn, its list, what is said]. */
const KINDS = [["you", "needs", {}], ["desk", "stopped", { act: "To review" }], ["runs", "works", { line: "Paints the door" }], ["waits", "blocked", { line: "Waits for the glue" }], ["done", "done", { line: "Finished" }],
  ["desk", "planned", { act: "Goes next" }], ["desk", "stopped", { line: "No session on it", act: "Start it again" }], ["you", "needs", { act: "Say if it may go on" }], ["runs", "works", { act: "Step 2" }], ["waits", "blocked", { act: "Until Friday" }]];

test("ten topics: the strip says the same on the Mac and on the phone", async () => {
  const mac = copy(made.mac.overview), list = given(), pairs = mac.projects.flatMap((p) => p.topics).filter((t) => !t.private).map((t) => [t, all(list).find((x) => x.title === t.title)]).filter(([, x]) => x);
  assert.ok(pairs.length >= 5, `${pairs.length} topics on both`);
  const same = async () => {
    const it = await open(list), at = Date.now();
    return pairs.map(([t, x]) => {
      const view = lib.topicView(mac, t.name, at).top;
      assert.ok(view, t.name);
      const idle = (v) => ({ ...v, sub: v.sub.replace(/idle for [^,]+,/, "idle,") }); // the record was made on a clock put ahead: how long it is idle is counted from now on both
      assert.deepEqual(idle(top(it, x.id)), idle(copy(view)), t.name);
      return view;
    });
  };
  const real = await same(); // as the record has them
  let n = 0;
  for (const [turn, listed, more] of KINDS) { // and each kind on one of them
    const [t, x] = pairs[n++ % pairs.length];
    for (const y of [t, x]) Object.assign(y, { turn, list: listed, line: "", act: "", since: Math.floor(Date.now() / 1000) - 7200, ...more });
    real.push(...await same());
  }
  assert.ok(new Set(real.map((v) => v.turn)).size >= 5, "every turn was held against the Mac's");
});

test("a private topic: the strip says whose turn it is and nothing of its own", async () => {
  for (const [state, list, turn] of [["needs", "needs", "you"], ["stopped", "stopped", "desk"], ["works", "works", "runs"], ["blocked", "blocked", "waits"], ["done", "done", "done"]]) {
    const l = given(), t = all(l).find((x) => x.private) ?? all(l)[0];
    for (const k of Object.keys(t)) if (!["id", "kind", "place", "steps", "sessions", "cards"].includes(k)) delete t[k];
    Object.assign(t, { private: true, title: "A private topic", line: "", state, list, steps: [], sessions: [], cards: [], words: "SECRET", act: "SECRET", about: undefined });
    const got = top(await open(l), t.id);
    assert.deepEqual([got.turn, got.sub], [turn, ""]);
    assert.ok(!flat(page(await open(l), t.id)).some((n) => n.textContent.includes("SECRET")), list);
  }
});

test("what an older Mac sends, without whose turn it is, still draws: the line of before", async () => {
  const l = given();
  for (const t of all(l)) for (const k of ["turn", "act", "list"]) delete t[k];
  for (const t of all(l).filter((t) => !t.private)) {
    const nodes = flat(page(await open(l), t.id));
    assert.ok(!nodes.some((n) => /^turn /.test(n.className)) && nodes.some((n) => /^mark /.test(n.className)), t.title);
  }
});

test("the Mac shut, or Hermes away: how old it is, and nothing in green", async () => {
  const strip = (it, id) => flat(page(it, id)).find((n) => /^turn /.test(n.className));
  const list = given(), t = all(list).find((x) => !x.private);
  Object.assign(t, { turn: "runs", list: "works", state: "works", line: "Paints the door", since: Date.now() / 1000 - 600 });
  const fine = strip(await open(list), t.id);
  assert.ok(!fine.textContent.includes("as of") && !fine.className.includes("old"));
  const shut = copy(list);
  shut.machines[0].at = new Date(Date.now() - 6 * 3600e3).toISOString();
  const gone = await open(list);
  gone.run("lost = true");
  for (const it of [await open(shut), gone]) {
    const s = strip(it, t.id);
    assert.match(s.textContent, /as of /);
    assert.ok(s.className.split(" ").includes("old"), "the class that takes the green away");
  }
  const css = core("page.css");
  assert.match(css, /\.turn\.runs\.old \{ --turn:var\(--dim\)/);
  assert.match(css, /body\.old \.mark\.works, body\.old \.tick \{ color:var\(--dim\)/);
});

test("a phone that wakes with an old list says so at once, not when the try for a new one ends", async () => {
  const it = await open(given()), drawn = (at) => it.run(`{ let n = 0; draw = () => { n++; }; load = loadTalk = () => {}; data.machines[0].at = ${JSON.stringify(at)}; refresh(); n; }`);
  assert.equal(drawn(new Date(Date.now() - 6 * 3600e3).toISOString()), 1);
  assert.equal(drawn(now()), 0, "a list of just now stays as it is");
});

test("what is new is never in a shut fold without its number, and a fold stays as it was left", async () => {
  const list = given(), t = all(list).find((x) => !x.private && x.page), since = new Date(Date.now() - 3600e3).toISOString(), later = new Date(Date.now() - 60e3).toISOString();
  Object.assign(t, { turn: "runs", list: "works", state: "works", since: Date.now() / 1000 - 60 });
  Object.assign(t.page, { since, new: 2, new_at: later, answers: [{ of: "a1", about: "Which paint?", text: "The green one", at: later }],
    came: [{ kind: "report", text: "The door is sanded", at: later, of: "r1" }], talk: [], asked: [] });
  const it = await open(list), words = () => flat(page(it, t.id)).filter((n) => n.tagName === "BUTTON" && /^[▸▾]/.test(n.textContent)).map((n) => n.textContent);
  const shut = words();
  assert.ok(shut.some((w) => /Your answers · 1 · 1 new/.test(w)), shut.join(" | "));
  assert.ok(shut.some((w) => /What came out, in full · 1 · 1 new/.test(w)), shut.join(" | "));
  assert.ok(!flat(page(it, t.id)).some((n) => n.textContent === "The green one"));
  it.run(`at("list").querySelector = () => null`); // the stand-in has none: it only scrolls
  flat(page(it, t.id)).find((n) => n.tagName === "BUTTON" && n.textContent.includes("new since you looked")).onclick();
  assert.ok(flat(page(it, t.id)).some((n) => n.textContent === "The green one"), "the way to what is new opens its fold");
  assert.ok(it.run(`IS_FOLD.test("page:${t.id}:answers")`), "kept over a reload");
});

test("a change to a plan that the desk is to read is not in the number until it is the user's turn", async () => {
  const count = async (more) => {
    const list = given(), t = all(list).find((x) => !x.private);
    list.cards = [];
    for (const x of all(list)) delete x.wait;
    Object.assign(t, { wait: "took", ...more });
    return (await open(list)).run(`phoneViews.thingsOf(data).filter((x) => x.id === "wait:${t.id}").length`);
  };
  assert.equal(await count({ turn: "desk", list: "stopped" }), 0);
  assert.equal(await count({ turn: "you", list: "needs" }), 1);
  const old = given(), t = all(old).find((x) => !x.private);
  t.wait = "took"; delete t.turn;
  assert.equal((await open(old)).run(`phoneViews.thingsOf(data).filter((x) => x.id === "wait:${t.id}").length`), 1, "an older Mac doesn't say: as before");
});

test("no screen calls a topic Stopped", async () => {
  const root = new URL("../", import.meta.url), files = readdirSync(new URL("screens/", root), { recursive: true }).filter((f) => /\.js$/.test(f)).map((f) => `screens/${f}`);
  const found = [...files, ...readdirSync(new URL("core/", root)).filter((f) => /\.(js|html)$/.test(f)).map((f) => `core/${f}`)]
    .flatMap((f) => readFileSync(new URL(f, root), "utf8").split("\n").map((l, i) => [`${f}:${i + 1}`, l])).filter(([, l]) => /["'`>]Stopped\b(?! until you answer| on an error)/.test(l)); // those two: a session's question and a task's error, not a topic
  assert.deepEqual(found.map(([at]) => at), []);
});
