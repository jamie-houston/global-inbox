// The Done list on the Mac: a topic that is done has OK and Not right wherever it is drawn, "OK to all" signs only what is on the
// screen, and what is signed is under "Signed off". Made-up data; the record's half is in test_done_list.py, the phone's in page_check.mjs.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lines from "../screens/task-list/lines.js";
import { answers, P } from "./buttons_world.mjs";
import { open } from "./mail_harness.mjs";

const { rules } = lines, SEC = Math.floor(Date.now() / 1000), OK = { id: "ok", label: "OK", main: true }, BAD = { id: "not-right", label: "Not right", words: { ask: "What isn't right?", send: "Send to the front desk" } };
globalThis.fetch = async () => { throw new Error("no server"); };
const topic = (name, state, more = {}) => ({ id: name, name, title: name, about: "", state, line: "", since: null, place: 1, cards: [], sessions: [], steps: [], came: [], said: [], notes: [], left: [], tasks: [], page: null, buttons: { show: [], more: [], say: "" }, ...more });
/** One that is done: `ago` seconds since, signed or not, and what came out (null: nobody said). */
const done = (name, ago, { signed = 0, out = `${name} works.`, ...more } = {}) => topic(name, "done", { ended: SEC - ago, signed, came_out: out && { text: out, see: "Open it", at: SEC - ago + 5 },
  buttons: { show: signed ? [{ id: "ok-off", label: "Take the OK back" }] : [OK, BAD], more: [], say: "" }, ...more });
const VIEW = { what: "", project: "", area: "", status: "", step: "", due: "", place: "", minutes: 0, show: "", group: "project", order: "", agent: null, filters: [] };
const DONE = { ...VIEW, name: "Done", what: "topic", status: "done", show: "last", order: "new" };

async function tab(topics, { views = [DONE], on = "Done", ...herdr } = {}) {
  const glance = { ...answers["projects-at-a-glance"], projects: [{ ...answers["projects-at-a-glance"].projects[0], topics, sessions: [] }] };
  const now = { ...answers, "projects-at-a-glance": glance };
  const p = await open(async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in now ? JSON.stringify(now[args[0]]) : args[0] === "topic" ? "said" : "" }), "topics", { views, holding: true, ...herdr });
  await p.settle();
  const at = views.findIndex((v) => v.name === on);
  if (at >= 0) p.click(`view-${at}`);
  return { ...p, at: (list) => { glance.projects[0].topics = list; }, ran: () => globalThis.fake.ran.map(([, a]) => a).filter((a) => a[0] === "topic" && !a.includes("seen")),
    pass: async (ms) => { for (const t of globalThis.fake.timers.filter((t) => t.ms === ms)) t.fire(); await p.settle(); } };
}
const words = (n) => (typeof n === "string" ? n : (n?.kids ?? []).map(words).join(" ")).trim();
const has = (p, name) => ["ok", "wrong", "ok-off"].filter((k) => p.find(`${k}:${name}`));

test("the list shows what came out whole, the newest first, one with no sentence says so, and what is signed is folded below", async () => {
  const p = await tab([done("Old", 90000), done("New", 100), done("Bare", 500, { out: null }), done("Signed one", 900, { signed: SEC - 50 }), topic("Open one", "planned")]);
  const text = p.text(), order = ["New", "Bare", "Old"].map((w) => text.indexOf(`\n${w}\n`));
  assert.ok(order.every((n, i) => n > (order[i - 1] ?? 0)), `${order} in ${text}`);
  assert.match(text, /New works\./);
  assert.match(text, /See it: Open it/);
  assert.match(text, /Not said yet whether it is live/);
  assert.doesNotMatch(text, /Signed one|Open one/);
  assert.match(text, /▸ Signed off · 1/);
  p.click("fold-signed");
  assert.match(p.text(), /Signed one/);
  assert.deepEqual(has(p, "Signed one"), ["ok-off"]);
});

test("a topic has the same buttons in Done, in a view with another name, in one without groups, and on its page; one that isn't done has none", async () => {
  const mine = [DONE, { ...VIEW, name: "Whatever I call it", what: "topic", group: "status" }, { ...VIEW, name: "The lot", what: "topic", group: "none", show: "stand" }], list = [done("Shed", 100), topic("Path", "planned"), done("Bench", 200, { signed: SEC - 9 })];
  for (const on of ["Whatever I call it", "The lot"]) {
    const p = await tab(list, { views: mine, on });
    assert.deepEqual([has(p, "Shed"), has(p, "Path"), has(p, "Bench")], [["ok", "wrong"], [], ["ok-off"]], on);
  }
  const p = await tab(list, { views: mine });
  assert.deepEqual(has(p, "Shed"), ["ok", "wrong"]);
  for (const [name, want] of [["Shed", ["ok", "wrong"]], ["Path", []], ["Bench", ["ok-off"]]]) {
    p.view.topics.show(name, p.cx, P);
    await p.settle();
    assert.deepEqual(has(p, name), want, `${name}'s page`);
  }
});

test("OK waits four seconds for Undo, then signs once, and says so until the list has it", async () => {
  const p = await tab([done("Shed", 100), done("Path", 200)]);
  p.click("ok:Shed");
  assert.match(words(p.find("ok:Shed")), /^Undo/);
  p.view.movedAt = 0;
  p.click("ok:Shed");
  await p.pass(4000);
  assert.deepEqual(p.ran(), []);
  p.view.movedAt = 0;
  p.click("ok:Shed");
  p.at([done("Shed", 100, { signed: SEC }), done("Path", 200)]);
  await p.pass(4000);
  assert.deepEqual(p.ran(), [["topic", "--", "ok", "Shed"]]);
  assert.deepEqual(has(p, "Shed"), []);
  assert.deepEqual(has(p, "Path"), ["ok", "wrong"]);
  p.click("fold-signed");
  p.view.movedAt = 0;
  p.click("ok-off:Shed");
  await p.settle();
  assert.deepEqual(p.ran().at(-1), ["topic", "--off", "--", "ok", "Shed"]);
});

test("OK to all is there for two or more, counts no one without a sentence, and signs up to the newest that was on the screen", async () => {
  const key = `ok-all:${P}`, p = await tab([done("Shed", 100), done("Path", 200), done("Bare", 50, { out: null })]);
  assert.equal(words(p.find(key)), "OK to all 2");
  p.click(key);
  await p.pass(4000);
  assert.deepEqual(p.ran(), [["topic", "--project", P, "--until", String(SEC - 95), "--", "ok", "Shed", "Path"]]);
  assert.equal((await tab([done("Shed", 100), done("Bare", 50, { out: null })])).find(key), undefined);
});

test("OK to all names those on the screen, and says so where the list goes on", () => {
  const all = Array.from({ length: 60 }, (_, n) => ({ what: "topic", status: "done", project: "p", said: 1000 - n, raw_id: `i${n}` }));
  assert.equal(rules.allOk(all, all).label, "OK to all 60");
  const some = rules.allOk(all.slice(10, 13), all);
  assert.deepEqual([some.label, some.of], ["OK to these 3", [{ project: "p", until: 990, ids: ["i10", "i11", "i12"] }]]);
  assert.equal(rules.allOk(all.slice(0, 1), all.slice(0, 1)), null);
});

test("Not right asks what, sends the words once, and says where the topic went", async () => {
  const p = await tab([done("Shed", 100)]);
  p.click("wrong:Shed");
  const box = p.view.inputs.get("wrong:Shed");
  p.view.movedAt = 0;
  p.click("wrong-send:Shed"); // nothing typed: nothing goes
  assert.deepEqual(p.ran(), []);
  box.set_value("The door sticks");
  p.at([topic("Shed", "planned", { line: "Not right: The door sticks" })]);
  p.click("wrong-send:Shed");
  await p.settle();
  assert.deepEqual(p.ran(), [["topic", "--", "not-right", "Shed", "The door sticks"]]);
  assert.equal(box.value(), "");
  assert.match(p.text(), /It is back under Planned/);
});

test("signing changes no number on Projects and at the left", async () => {
  const count = async (signed) => { const p = await tab([done("Shed", 100, { signed }), topic("Path", "planned")], { on: "" }); return p.text().split("\n").filter((l) => /\d/.test(l) && !/ago|:/.test(l)); };
  assert.deepEqual(await count(SEC), await count(0));
});

test("200 done topics: thirty are drawn, and a press shows the next in their place, as Herdr stops a draw that takes too long", async () => {
  const p = await tab(Array.from({ length: 200 }, (_, n) => done(`T${n}`, 100 + n)));
  const shown = () => p.ids().filter((i) => /^ok:T/.test(i));
  assert.deepEqual([shown().length, shown()[0]], [30, "ok:T0"]);
  assert.equal(words(p.find(`ok-all:${P}`)), "OK to these 30");
  p.click("more-view");
  assert.deepEqual([shown().length, shown()[0]], [30, "ok:T30"]);
  assert.match(p.text(), /140 more/);
});

// The plan and the picture the user decided on
const plan = (more = {}) => ({ kind: "plan", id: "c1", text: "The plan", said: "Approved, with a red door", at: new Date(SEC * 1000).toISOString(), kept: true, file: "", there: false, why: "", private: false, url: "", ...more });
const picture = (more = {}) => ({ ...plan(), kind: "picture", id: "p1", text: "Shed", said: "", file: "kept-0123456789ab.html", there: true, url: "file:///h/kept/kept-0123456789ab.html", ...more });
const PAGE = { next: "", waits: "", answers: [], came: [], talk: [], since: null, new: 0, new_at: null, read: SEC, asked: [] };
const paged = (decided, more = {}) => done("Shed", 100, { page: PAGE, decided, ...more });
async function shedPage(decided, exec, more) {
  const p = await tab([paged(decided, more)]);
  const was = globalThis.fake.exec;
  globalThis.fake.exec = async (cmd, args, o) => exec?.(cmd, args) ?? was(cmd, args, o);
  p.view.topics.show("Shed", p.cx, P);
  await p.settle();
  if (p.find("fold-decided")) p.click("fold-decided");
  return p;
}

test("a done line says what is kept, and one from an older task-session says nothing of it", async () => {
  const kept = async (decided) => /(\S.*) kept/.exec((await tab([paged(decided)])).text())?.[1];
  assert.deepEqual([await kept([plan(), picture()]), await kept([picture()]), await kept([plan({ kept: false })]), await kept(undefined)], ["Plan and picture", "Picture", undefined, undefined]);
});

test("the topic's page opens the approved text, all of it, and the picture in the browser", async () => {
  const text = Array.from({ length: 450 }, (_, n) => `line ${n};`).join("\n"), ran = [];
  const p = await shedPage([plan(), picture()], (cmd, args) => {
    ran.push([cmd, args]);
    return args[0] === "plan" ? { code: 0, stdout: text, stderr: "" } : cmd === "realpath" ? { code: 0, stdout: `${args[0]}\n`, stderr: "" } : null;
  });
  assert.match(p.text(), /What you decided on[\s\S]*The plan you approved[\s\S]*You said: Approved, with a red door[\s\S]*The picture you picked/);
  p.click("decided-c1");
  await p.settle();
  assert.deepEqual(ran.filter(([, a]) => a[0] === "plan").map(([, a]) => a), [["plan", "--", "c1"]]);
  assert.match(p.text(), /line 199;/);
  assert.doesNotMatch(p.text(), /line 200;/);
  p.view.movedAt = 0;
  p.click("text-more");
  p.view.movedAt = 0;
  p.click("text-more");
  assert.match(p.text(), /line 400;[\s\S]*line 449;/);
  assert.equal(p.find("text-more"), undefined);
  p.click("decided-p1");
  await p.settle();
  assert.deepEqual(ran.filter(([c]) => c === "open"), [["open", ["file:///h/kept/kept-0123456789ab.html"]]]);
});

test("what isn't there says why and opens nothing; a card that kept no text opens its note and says so", async () => {
  const p = await shedPage([plan({ kept: false }), picture({ kept: false, file: "", url: "", why: "changed" }), picture({ id: "p2", url: "" })]);
  assert.match(p.text(), /The note of the plan you approved, as it is now[\s\S]*The picture wasn't kept: the page changed after your yes[\s\S]*It isn't on this Mac any more/);
  assert.deepEqual(["decided-c1", "decided-p1", "decided-p2"].map((id) => !!p.find(id)), [true, false, false]);
  assert.doesNotMatch((await shedPage(undefined)).text(), /What you decided on/);
});
