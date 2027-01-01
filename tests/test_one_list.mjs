// Overview as one list, on made-up lists: the groups, what is below them, the Filter button, and what stays.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as list from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { both, cards, makeBoard, said, status } from "./needs_fixture.mjs";

const idle = { ...status, queue: null, task: null, lines: [], last: [] };
const now = Date.now();
const iso = (hours) => new Date(now - hours * 3600000).toISOString();
const ask = (n, project, more = {}) => ({ id: `q:${project}:${n}`, kind: "question", project: `project:${project}`, needs: true, title: project, text: `Question ${n} of ${project}?`,
  key: `${project}:${n}`, ask: "yesno", choices: [], actions: ["answer", "talk", "snooze"], thread: [], at: iso(100 - n), ...more });
const many = [...Array.from({ length: 13 }, (_, i) => ask(i + 1, "bandroom")), ask(1, "garden")];
const only = (items, snoozed = []) => ({ ...cards, items, snoozed });
const report = (id, hours, project, more = {}) => ({ id, at: iso(hours), kind: "report", from: { name: "session", kind: "agent" }, to: { name: "front desk", kind: "agent" },
  text: `Report ${id}.\nMore of it.`, about: "", key: null, task: null, project, state: "", says: "", over: false, session: null, came: null, result: `Result of ${id}`, left: "nothing", ...more });
const answer = (id, hours, more = {}) => ({ ...report(id, hours, "garden"), kind: "answer", from: { name: "jordy", kind: "person" }, to: { name: "session", kind: "agent" },
  text: `Words of ${id}`, about: `Asked ${id}`, state: "answered", result: null, left: null, ...more });
const heard = (finished, messages = []) => ({ me: "jordy", messages, finished });
const quiet = { questions: [], queue: [], cards: only([]), messages: heard([]) };

async function tab(lists = {}, shared, word = "needs") {
  const now_ = { questions: [], queue: [], status: idle, mixes: [], cards: only(many), board: makeBoard(12), messages: heard([]), mail: { snoozed: {} }, jobs: { server: null, macs: [] }, show: [], "projects-at-a-glance": {}, ...lists };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => {
    if (args[0] === "messages") return { code: 0, stdout: JSON.stringify(cmd.endsWith("/gi") ? [] : now_.messages), stderr: "" };
    if (args[0] in now_) return { code: 0, stdout: JSON.stringify(now_[args[0]]), stderr: "" };
    return { code: 0, stdout: "", stderr: "" };
  }, word, shared ? { shared } : {});
  await p.settle();
  const again = async () => { p.view.refresh(p.cx); await p.settle(); };
  // the open card stands in its line's place; every other task is there too, which tests/test_views.mjs looks at
  const rows = () => p.ids().filter((i) => !i.startsWith("row-b:")).flatMap((i) => (i.startsWith("row-") ? [i.slice(4)] : i === "card" ? [p.view.pick] : []));
  const ran = () => globalThis.fake.ran.map(([, a]) => a).filter(([name]) => !(name in now_) && name !== "messages");
  return { ...p, now: now_, again, rows, ran };
}

test("the words on top are Projects, Messages, Mail and Jobs; a view left on Questions or Needs you opens all projects", async () => {
  assert.deepEqual(list.WORDS.map(([, label]) => label), ["Projects", "Messages", "Mail", "Jobs"]);
  for (const word of ["questions", "needs"]) {
    const p = await tab({}, { "needs-me.view": { word, proj: "bandroom", topic: "paint" } }); // what was picked under Projects before
    assert.deepEqual([p.view.word, p.view.topics.needsMe], ["topics", true]);
  }
});

test("the picked project survives closing the tab on another word", async () => {
  const p = await tab({}, { "needs-me.view": { word: "messages", proj: "bandroom" } });
  assert.equal(p.view.topics.proj, "bandroom");
});

test("13 questions of one project never hide the one of another: fewest first, five shown, and the number is every card", async () => {
  const p = await tab();
  assert.deepEqual(p.rows(), ["c:q:garden:1", "c:q:bandroom:1", "c:q:bandroom:2", "c:q:bandroom:3", "c:q:bandroom:4"]);
  assert.match(p.text(), /^Projects 14$/m);
  assert.match(p.text(), /^Garden$/m);
  assert.match(p.text(), /^9 more$/m);
  p.click("more-needs:all");
  assert.equal(p.rows().length, 14);
  p.click("more-needs:all"); // "Show fewer"
  assert.equal(p.rows().length, 5);
});

test("groups hold questions, plans, due tasks and steps; plans first, then oldest; no project has its own name", () => {
  const data = { questions: [], queue: [], cards: only([ask(2, "garden"), ask(1, "garden"), ask(3, "garden", { id: "q:garden:plan", kind: "plan" }),
    { ...ask(4, "garden"), id: "t:t1", kind: "task", project: null, due: "2026-12-18", at: undefined, task: "t1" }]) };
  const got = list.grouped(list.needs(data));
  assert.deepEqual(got.map((g) => [g.name, g.rows.map((r) => r.id)]),
    [["No project", ["c:t:t1"]], ["Garden", ["c:q:garden:plan", "c:q:garden:1", "c:q:garden:2"]]]);
  assert.deepEqual(list.grouped(list.needs(data), (l) => l.kind).map((g) => g.name), ["plan", "task", "question"]); // what to group by is a value: step 6 gives it topics
});

test("what waits on you comes first, plans marked, the first five of it; what is only due stands under Due", () => {
  const due = (n, project) => ({ ...ask(n, project), id: `t:t${n}`, kind: "task", due: "2026-12-18", task: `t${n}` });
  const plan = (n) => ask(n, "bandroom", { id: `q:bandroom:p${n}`, kind: "plan" });
  const data = { questions: [], queue: [], cards: only([due(1, "attic"), plan(1), plan(2), plan(3), ask(4, "bandroom"), ask(5, "garden"), due(6, "bandroom")]) };
  const { groups, ids } = list.oneList(data);
  assert.deepEqual(groups.map((x) => (x.row ? x.row.id : x.sect ?? x.words)), [
    "Garden", "c:q:garden:5", "Bandroom remodel", "c:q:bandroom:p1", "c:q:bandroom:p2", "c:q:bandroom:p3", "c:q:bandroom:4", "2 more"]);
  const all = list.oneList(data, { open: new Map([["needs:all", 100]]) }).groups;
  assert.deepEqual(all.slice(7).map((x) => (x.row ? x.row.id : x.sect ?? x.words)), ["Due", "attic", "c:t:t1", "Bandroom remodel", "c:t:t6", "Show fewer"]);
  assert.equal(groups.find((x) => x.row?.id === "c:q:bandroom:p3").row.right, "Plan");
  assert.equal(list.counts(data).needs, ids.length + 2); // two are folded; the number counts them
  const onlyPlans = list.oneList({ questions: [], queue: [], cards: only([plan(1), plan(2), plan(3), plan(4)]) }).groups;
  assert.equal(onlyPlans.filter((x) => x.row).length, 4);
  assert.equal(onlyPlans.some((x) => x.more), false); // four: all of them
});

test("every card, due task and step under Needs you or Questions before is there once, whatever is opened", () => {
  const data = { ...both, cards: { ...cards, items: [...cards.items, ...many] } };
  const old = list.needs(data).map((l) => l.id);
  const open = new Map([["needs:all", 1000]]);
  const shown = list.oneList(data, { open }).groups.filter((x) => x.row).map((x) => x.row.id);
  assert.deepEqual([...shown].sort(), [...old].sort());
});

test("nothing picked: the first opens; an answered card gives way to the next one; a card left open stays", async () => {
  const p = await tab();
  assert.equal(p.view.pick, "c:q:garden:1");
  assert.ok(p.find("a-c-Yes"));
  p.click("a-c-Yes");
  p.now.cards = only(many.filter((i) => i.id !== "q:garden:1"));
  await p.settle();
  await p.again();
  assert.equal(p.view.pick, "c:q:bandroom:1");
  p.view.press("answer", p.cx, "yes"); // the second half of the click that answered the one before
  assert.equal(p.ran().length, 1);
  p.click("row-c:q:bandroom:2");
  p.now.cards = only([ask(0, "garden"), ...p.now.cards.items]); // A new one comes in above it
  await p.again();
  assert.equal(p.view.pick, "c:q:bandroom:2");
});

test("what is half typed and the open card survive a refresh, and closing and opening the tab", async () => {
  const p = await tab();
  p.click("row-c:q:bandroom:2");
  p.view.inputs.get("c:q:bandroom:2").set_value("half a tho");
  p.view.inputs.get("c:q:bandroom:2").fire("change", p.cx); // saved as it is typed, not at the next reading
  await p.again();
  assert.deepEqual([p.view.pick, p.view.inputs.get("c:q:bandroom:2").value()], ["c:q:bandroom:2", "half a tho"]);
  const next = await tab({}, globalThis.fake.shared);
  assert.deepEqual([next.view.pick, next.view.inputs.get("c:q:bandroom:2").value()], ["c:q:bandroom:2", "half a tho"]);
});

test("a card that goes while words are in its box stays in sight with the words", async () => {
  const p = await tab();
  p.click("row-c:q:bandroom:1");
  p.view.inputs.get("c:q:bandroom:1").set_value("my long answer");
  p.now.cards = only(many.filter((i) => i.id !== "q:bandroom:1"));
  await p.again();
  assert.equal(p.view.pick, "c:q:bandroom:1");
  assert.match(p.text(), /gone/);
  assert.match(p.text(), /my long answer/);
});

test("finished work of a week, newest first, by project, two and then more; opening one shows the report and what is left", async () => {
  const p = await tab({ ...quiet, messages: heard([report("a", 1, "bandroom"), report("b", 2, "garden"), report("c", 3, "bandroom"), report("d", 4, "bandroom"),
    report("e", 5, "bandroom", { left: "Test it on the phone" }), report("old", 24 * 8, "garden")]) });
  assert.deepEqual([p.rows(), p.view.pick], [[], null]);
  assert.match(p.text(), /^▸ Finished, last 7 days · 5$/m);
  p.click("fold-finished");
  assert.deepEqual(p.rows(), ["m:s:a", "m:s:c", "m:s:b"]);
  assert.match(p.text(), /^2 more from Bandroom remodel$/m);
  assert.match(p.text(), /^Projects 0$/m);
  p.click("more-fin:Bandroom remodel");
  p.click("row-m:s:e");
  assert.match(p.text(), /Result of e/);
  assert.match(p.text(), /Report e\./);
  assert.match(p.text(), /Left: Test it on the phone/);
});

test("what was answered is in Messages, what is put off is folded; Show again brings one back", async () => {
  const until = Date.parse("2026-12-30T08:00:00-06:00");
  const p = await tab({ ...quiet, cards: only([], [{ id: "t:t9105", kind: "task", project: null, title: "Renew the licence", until }]),
    messages: heard([], [answer("now", 0), answer("before", 30)]) });
  assert.doesNotMatch(p.text(), /You answered today/);
  assert.match(p.text(), /^▸ Put off · 1$/m);
  assert.deepEqual(p.rows(), []);
  p.click("fold-off");
  assert.match(p.text(), /Renew the licence/);
  assert.match(p.text(), /until Dec 30/);
  p.click("show-t:t9105");
  await p.settle();
  assert.deepEqual(p.ran(), [["unsnooze", "t:t9105"]]);
});

test("a card Jordy discussed waits under the groups, uncounted", async () => {
  const p = await tab({ cards: only([ask(1, "garden"), ask(2, "garden", { needs: false, waits_for_reply: true })]) });
  assert.match(p.text(), /^Projects 1$/m);
  assert.doesNotMatch(p.text(), /Waiting for a reply/); // it is a talk in Messages
  assert.deepEqual(p.rows(), ["c:q:garden:1"]);
});

test("Projects has one Filter, the views\': no Whose beside it, and a Whose picked before narrows nothing there but still Messages", async () => {
  const garden = { kind: "project", value: "project:garden" };
  const p = await tab({ cards: only(many), messages: heard([report("a", 1, "bandroom")]) }, { "needs-me.whose": garden });
  assert.equal(p.find("filter"), undefined);
  assert.ok(p.find("shape-filter"));
  assert.equal(p.view.whose.kind, "all");
  assert.doesNotMatch(p.text(), /Whose/);
  assert.match(p.text(), /Bandroom/);
  p.click("w-messages");
  assert.deepEqual(p.view.whose, garden);
  assert.match(p.text(), /^Filter: Garden ▾$/m);
  p.click("filter");
  assert.ok(p.find("whose-all"));
  p.click("w-topics");
  assert.equal(p.find("whose-all"), undefined);
});

test("the worker's line shows under All tasks only; Refresh and the session button stay", async () => {
  const p = await tab();
  assert.doesNotMatch(p.text(), /Nothing running/);
  assert.ok(p.find("refresh") && p.find("session"));
  p.tasks();
  assert.match(p.text(), /Nothing running/);
});

test("200 finished items and 60 cards, all opened, draw a bounded number of lines at a time", async () => {
  const items = Array.from({ length: 60 }, (_, i) => ask(i, "bandroom"));
  const p = await tab({ cards: only(items), messages: heard(Array.from({ length: 200 }, (_, i) => report(`r${i}`, i / 10, "bandroom"))) });
  assert.equal(p.rows().length, 5);
  p.click("fold-finished");
  assert.equal(p.rows().length, 7);
  p.click("more-needs:all");
  p.click("more-fin:Bandroom remodel");
  assert.equal(p.rows().length, 107); // 55 questions, and fifty finished more at a press
  assert.match(p.text(), /^148 more from Bandroom remodel$/m);
});

test("a card that gives way keeps what a command said, and the second half of a click on Done closes nothing", async () => {
  const p = await tab();
  p.view.notice = "already answered: yes";
  p.now.cards = only([ask(0, "garden", { id: "t:t1", key: undefined, kind: "task", task: "t1", actions: ["done"] })]);
  await p.again();
  assert.deepEqual([p.view.pick, p.view.notice], ["c:t:t1", "already answered: yes"]);
  p.view.finish({ task: "t1", closes: "t1", pick: "c:t:t1", tool: "task-session" }, p.cx);
  assert.equal(p.view.closing.size, 0);
});

test("what Hermes hasn't got is said until it is sent", async () => {
  const p = await tab();
  p.view.notice = "showing again on this Mac only for now";
  p.now.cards = { ...only([]), unsent: 1 };
  await p.again();
  assert.match(p.view.notice, /this Mac only/);
  p.now.cards.unsent = 0;
  await p.again();
  assert.equal(p.view.notice, null);
});

test("the rows of 'where each thing goes' that nothing else names: an answer nobody took, Not right?, a tick that waits, Session", async () => {
  const glance = { projects: [], lines: [], stands: {}, tasks_as_of: null, loose: [{ key: "garden:left-over", project: "garden", q: "Which pot?", text: "The red one", about: "Which pot?", at: iso(1) }] };
  const board = makeBoard(12);
  const task = board.columns.todo[0];
  const p = await tab({ cards: only([ask(1, "garden")]), messages: heard([report("done-one", 1, "garden")]), board, "projects-at-a-glance": glance,
    status: { ...idle, ticks: [{ ref: task.id, state: "waiting" }] } });
  const text = p.text();
  assert.ok(text.indexOf("Answers nobody took") >= 0 && text.indexOf("Answers nobody took") < text.lastIndexOf("Question 1 of garden?"), "on top of what needs you");
  assert.match(text, /^Left over$/m);
  assert.match(text, /^Projects 1$/m); // not counted
  assert.match(text, /^(No session to go back to|Session.*)$/m);
  p.click("fold-finished");
  p.click("row-m:s:done-one");
  assert.match(p.text(), /What isn't right\?|Send feedback/);
  p.view.open(`b:${task.id}`, p.cx);
  await p.settle();
  assert.match(p.text(), /Its tick waits/);
});

/** What a draw asks Herdr to scroll to, the step it waits for included; and where the open card and the list's end are. */
function scrolls(p) {
  p.cx.timer.after = (_ms, f) => { f(p.cx); return { cancel() {} }; };
  globalThis.fake.scrolled = [];
  p.ids(); // A draw, as Herdr's
  const to = globalThis.fake.scrolled;
  const find = (n) => (n?.id_ === "rows" ? n : (n?.kids ?? []).map(find).find(Boolean));
  const list = find(p.view.render(p.cx));
  return { to, card: [list.kids.length - 1, list.kids.findIndex((k) => k.id_ === "card")] };
}

test("the card that opens after an answer, or at a press, is scrolled to by way of the list's end, so its top shows", async () => {
  const p = await tab();
  scrolls(p); // what opened with the tab
  assert.deepEqual(scrolls(p).to, [], "once, and not at every draw");
  p.now.cards = only(many.filter((c) => c.id !== p.view.pick.slice(2)));
  globalThis.fake.scrolled = [];
  p.view.refresh(p.cx); // the answer is read
  while (p.view.reveal === null) await new Promise(setImmediate);
  const after = scrolls(p);
  assert.ok(after.card[1] >= 0 && after.card[1] < after.card[0]);
  assert.deepEqual(after.to, after.card);
  await p.settle();
  p.click(`row-${p.rows().find((i) => i !== p.view.pick)}`);
  p.ids();
  assert.equal(globalThis.fake.scrolled.length, 4, "a press scrolls too, at the next draw");
  p.click("project-bandroom");
  await p.settle();
  assert.ok(globalThis.fake.scrolled.includes(0), "another page starts at its top");
});

test("after an answer the next question opens; with nothing asking, the next line, not the first", async () => {
  const p = await tab({ cards: only(many.slice(0, 2)), messages: heard([report("r1", 1, "garden"), report("r2", 2, "garden"), report("r3", 3, "garden")]) });
  const [one, two] = many.slice(0, 2).map((c) => `c:${c.id}`), results = ["m:s:r1", "m:s:r2", "m:s:r3"];
  const next = (order, gone) => {
    const { view } = p;
    view.topics.ids = () => order.filter((i) => i !== gone);
    view.pick = "c:gone";
    view.order = order.map((i) => (i === gone ? "c:gone" : i));
    view.settle(p.cx);
    return view.pick;
  };
  assert.equal(next([one, "m:s:r1", two], one), two, "past what came out");
  assert.equal(next([one, ...results], one), "m:s:r1", "nothing asks");
  assert.equal(next(results, "m:s:r2"), "m:s:r3");
});
