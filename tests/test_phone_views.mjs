// The phone's views show the same things as the Mac's: one made-up record and board (phone_views.py), read by each screen's own code. And what waits
// for the person or is due is never left out without a word: with the Mac shut, with yesterday's tasks, with private ones among it.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { createContext, runInContext } from "node:vm";
import * as lines from "../screens/task-list/lines.js";

const { rules } = lines, core = (name) => readFileSync(new URL(`../core/${name}`, import.meta.url), "utf8");
const context = createContext({ console });
runInContext(`${core("view.js")}\nconst stateOf = (l) => (l.ids.length ? "needs" : l.rest);\n${core("page.views.js")}`, context);
const phone = runInContext("phoneViews", context), plain = (x) => JSON.parse(JSON.stringify(x));
const made = JSON.parse(execFileSync("python3", [fileURLToPath(new URL("phone_views.py", import.meta.url))], { maxBuffer: 1 << 26 }));
const copy = () => plain(made.phone);
const day = (n) => new Date(Date.now() + n * 86400000).toLocaleDateString("en-CA");

/** One name for a thing on both: the ids of topics and cards are changed on the way, their words aren't. */
const title = (x) => x.title ?? (x.type === "card" ? x.raw.short : x.type === "project" ? x.raw.name : x.raw.title);
const called = (x) => (x.what === "task" || x.what === "project" ? x.id : `${x.what}: ${title(x)}`);
/** Every shape the Filter can make, by its own drop-downs, two deep. */
function shapes(projects) {
  const out = new Map(), add = (v) => { const t = rules.tidy(v); out.set(JSON.stringify(t), t); return t; };
  const around = (v) => rules.picks(v, projects, { steps: true }).filter((r) => !["group", "order", "show"].includes(r.key)).flatMap((r) => r.options.map((o) => add({ ...v, ...o.set })));
  for (const a of around(add(rules.PLAIN))) for (const b of around(a)) around(b);
  return [...out.values()];
}

test("the same view has the same things on both screens, by id", () => {
  const theirs = lines.thingsOf(made.mac), mine = [...phone.thingsOf(copy())], today = day(0);
  assert.ok(theirs.length > 20 && new Set(theirs.map((x) => x.what)).size >= 6, "too little to compare");
  const all = shapes([{ project: "proj", name: "proj" }, { project: "credit-cards", name: "Credit cards" }]);
  assert.ok(all.length > 300);
  let some = 0;
  for (const v of all) {
    const of = (things) => things.filter((x) => rules.fits(v, x, today)).map(called).sort();
    const mac = of(theirs);
    some += mac.length > 0;
    assert.deepEqual([...of(mine)], mac, JSON.stringify(v));
  }
  assert.ok(some > 100);
  const field = (things) => Object.fromEntries(things.map((x) => [called(x), ["status", "step", "project", "projectName", "active", "area", "due", "deadline", "asleep", "place", "minutes", "last"].map((k) => x[k])]));
  assert.deepEqual(field(mine), field(theirs));
});

const waits = (d) => new Set(d.lines.flatMap((l) => l.ids));
const isWaiting = (x, ids) => ids.has(x.type === "card" ? x.raw.id : `t:${x.raw.id}`) && (x.type === "card" || x.what === "task");

test("in every shape, what waits or is due is in it, on top of it, or named as not in it", () => {
  const d = copy(), ids = waits(d);
  d.projects[0].topics[1].wait = true;
  for (const v of shapes([{ project: "proj", name: "proj" }])) {
    const got = phone.worked(v, d), out = phone.outside(got), shown = [...got.found, ...got.missed, ...out];
    assert.equal(new Set(shown).size, shown.length, JSON.stringify(v));
    const there = new Set(shown.map((x) => x.id));
    for (const x of got.all) if (isWaiting(x, ids) || x.id.startsWith("wait:")) assert.ok(there.has(x.id), `${JSON.stringify(v)}: ${x.id}`);
    for (const x of got.all) if ((v.place || v.minutes) && !got.found.includes(x) && rules.fits({ ...v, place: "", minutes: 0 }, x, got.today) && rules.isDue(x, got.today)) assert.ok(got.missed.includes(x), `${JSON.stringify(v)}: ${x.id}`);
  }
});

test("a place or a time says how many tasks have none, as the Mac's table does", () => {
  const d = copy(), today = day(0);
  Object.assign(d.tasks.list.find((t) => t.id === "t2"), { context: null, minutes: null, due: null });
  for (const v of [{ what: "task", place: "home" }, { what: "task", minutes: 10 }, { place: "home", minutes: 30, project: "proj" }].map(rules.tidy)) {
    const got = phone.worked(v, d), wide = { ...v, place: "", minutes: 0 };
    const none = got.all.filter((x) => x.what === "task" && rules.fits(wide, x, today) && !rules.isDue(x, today) && (v.place && !x.place || v.minutes && !x.minutes));
    assert.equal(got.unplaced, none.length, JSON.stringify(v));
    assert.ok(none.some((x) => x.id === "task:t2"));
  }
  assert.equal(phone.worked(rules.tidy({ what: "task" }), d).unplaced, 0);
});

test("with yesterday's tasks, what became due since is due, and in the number once", () => {
  const d = copy(), before = [...waits(d)];
  const yesterday = d.tasks.list.map((t) => ({ ...t }));
  d.tasks.today = day(-1);
  d.tasks.list = yesterday;
  Object.assign(d.tasks.list.find((t) => t.id === "t2"), { due: day(0), due_now: false, needs: false }); // to do, not due when it was read
  Object.assign(d.tasks.list.find((t) => t.id === "t10"), { due: day(0), due_now: false, needs: false }); // in the backlog: due, but not in the number
  phone.fresh(d);
  phone.fresh(d);
  assert.deepEqual([...d.lines.flatMap((l) => l.ids)].sort(), [...before, "t:t2"].sort());
  assert.ok(phone.worked(rules.tidy({ due: "today" }), d).found.some((x) => x.id === "task:t2"));
  assert.ok(["t2", "t10"].every((id) => d.tasks.list.find((t) => t.id === id).due_now));
  const same = copy();
  phone.fresh(same);
  assert.deepEqual(same, copy()); // today's own list isn't touched
});

test("a private card or topic says only that it is there, and is in no view by project or area", () => {
  const d = copy();
  d.cards.push({ id: "p1", rec: true, private: true, machine: "mac", at: new Date().toISOString(), until: 0 });
  d.projects.push({ project: "Private", queue: false, topics: [{ id: "p2", title: "A private topic", state: "needs", steps: [], cards: [], private: true, line: "" }], cards: [], sessions: [] });
  d.lines.push({ project: "Private", name: "Private", area: null, ids: ["p1"], needs: 1, tasks: 0, first: "", side: "", rest: "needs" });
  const hidden = ["card:p1", "topic:p2", "project:Private"], things = phone.thingsOf(d);
  for (const x of things.filter((y) => hidden.includes(y.id))) assert.deepEqual([x.project, x.projectName, x.area, x.active, x.step, x.last, x.line], ["", "Private", "", false, "", "", ""], x.id);
  for (const v of shapes([{ project: "proj", name: "proj" }])) {
    const got = phone.worked(v, d), has = [...got.found].filter((x) => hidden.includes(x.id)).map((x) => x.id);
    if (v.project || v.area) assert.deepEqual(has, [], JSON.stringify(v));
    const asks = rules.kinds(v.what).some((k) => ["plan", "question", "try"].includes(k)), may = asks && ["", "needs"].includes(v.status) && !v.due && !v.place && !v.minutes;
    if (may && !has.includes("card:p1")) assert.ok(got.untold > 0, JSON.stringify(v)); // it can't say if it belongs there, so it says that it can't
  }
  assert.ok(phone.worked(rules.tidy({ status: "needs" }), d).found.some((x) => x.id === "card:p1"));
});

test("a card put off or waiting for a reply is in no view, and one of a kind nobody knows is a question", () => {
  const d = copy(), [a, b] = d.cards;
  a.waiting = true;
  b.until = Date.now() / 1000 + 600;
  d.cards.push({ id: "new", rec: true, private: false, kind: "hologram", text: "What now?", project: "proj", at: null, until: 0 });
  const got = phone.worked(rules.tidy({}), d).found.map((x) => x.id);
  assert.ok(!got.includes(`card:${a.id}`) && !got.includes(`card:${b.id}`) && got.includes("card:new"));
  assert.ok(phone.worked(rules.tidy({ what: "question" }), d).found.some((x) => x.id === "card:new"));
});

test("an agent's question stands for its task, with the task's dates, as on the Mac; a subtask is there itself", () => {
  const d = copy();
  d.cards.push({ id: "g1", rec: false, private: false, kind: "choose", text: "Red?", title: "Red?", project: "proj", at: new Date().toISOString(), about: "t1" },
    { id: "g2", rec: false, private: false, kind: "choose", text: "Blue?", title: "Blue?", project: "proj", at: new Date().toISOString(), about: "t3" });
  const found = phone.worked(rules.tidy({ due: "today" }), d).found.map((x) => x.id), all = phone.thingsOf(d).map((x) => x.id);
  assert.ok(found.includes("card:g1") && !all.includes("task:t1") && all.includes("task:t3"));
});

// --- the Filter's choices, as on the Mac: only those that give something, each with its number ---

test("a number beside a choice is what picking it shows, and one that gives nothing is held back until Show all", () => {
  const d = copy();
  let numbers = 0, held = 0;
  for (const base of [{}, { status: "needs" }, { what: "topic", project: "proj" }, { what: "task", due: "today" }].map(rules.tidy)) {
    const all = phone.choices(base, d, true), some = phone.choices(base, d, false);
    assert.deepEqual(some.map((r) => r.key), all.map((r) => r.key));
    for (const [i, row] of all.entries()) {
      assert.ok(!row.more, `${row.key}: Show all has every one`);
      const counted = !["show", "group", "order"].includes(row.key);
      for (const o of row.some) {
        const n = o.label.match(/ · (\d+)$/)?.[1], picked = rules.tidy({ ...base, ...o.set });
        if (!counted || JSON.stringify(picked) === JSON.stringify(rules.PLAIN)) { // everything, with no view pressed, says no number
          assert.equal(n, undefined, `${row.key}: ${o.label}`);
          continue;
        }
        assert.equal(Number(n), phone.worked(picked, d).found.length, `${JSON.stringify(base)} ${row.name}: ${o.label}`);
        numbers++;
      }
      const left = row.some.filter((o) => !some[i].some.some((x) => x.i === o.i));
      held += left.length;
      for (const o of left) assert.ok(o.i && !o.on && / · 0$/.test(o.label), `${row.key}: ${o.label} was held back`);
      for (const o of some[i].some) assert.ok(!o.i || o.on || !/ · 0$/.test(o.label), `${row.key}: ${o.label}`);
      assert.equal(some[i].more, left.length > 0);
    }
  }
  assert.ok(numbers > 60 && held > 5, `${numbers} numbers, ${held} held back`);
});

test("with a view pressed, everything has its number too; a list that wasn't read says none", () => {
  const d = copy();
  const [first] = phone.choices(rules.tidy({ what: "task" }), d, true, true).find((r) => r.key === "what").some;
  assert.equal(Number(first.label.match(/ · (\d+)$/)[1]), phone.worked(rules.PLAIN, d).found.length);
  delete d.tasks;
  const what = phone.choices(rules.PLAIN, d, false).find((r) => r.key === "what");
  assert.ok(what.some.some((o) => o.label === "tasks"), "no number, and not held back");
});
