// The rules of a view (core/view.js) and the lines made of Overview's lists, on made-up data. The tab "Any view" that began them is taken out.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, questions, queue, said, topics } from "./needs_fixture.mjs";
import * as lines from "../screens/task-list/lines.js";

const { rules } = lines, here = new URL("..", import.meta.url).pathname;
const TODAY = "2026-12-21", NOW = Date.parse("2026-12-21T12:00:00-06:00");
const board = makeBoard(80);
const data = { glance: topics, cards, board, questions, queue, said: { ...said, mine: { ...said.mine, finished: [{ ...said.mine.messages[2], result: "The lane is done." }, { ...said.mine.messages[2], id: "old", at: "2026-12-01T12:00:00-06:00" }] } } };
const things = lines.thingsOf(data, NOW);
const show = (view, more = {}) => lines.drawn(things, rules.tidy(view), { data, now: NOW, today: TODAY, size: 9999, ...more });
const ids = (view) => show(view).rows.filter((r) => r.id).map((r) => r.id);
const t = (more) => ({ id: "x", what: "task", project: "", area: "", status: "planned", step: "", due: null, deadline: null, place: "", minutes: 0, at: null, ...more });

test("the rules file is the same one in the panel, and leaves only `viewRules`", () => {
  assert.equal(readFileSync(`${here}screens/task-list/lib-view.js`, "utf8"), readFileSync(`${here}core/view.js`, "utf8"));
  assert.doesNotMatch(readFileSync(`${here}core/view.js`, "utf8"), /^\s*(?:import|export)\b/m);
});

test("each thing is there once, and everything Overview counts is in a view", () => {
  assert.equal(new Set(things.map((x) => x.id)).size, things.length);
  const wanted = cards.items.filter((i) => i.needs).map((i) => (i.kind === "task" || i.kind === "step" ? `task:${i.task}` : `card:${i.id}`));
  const have = new Set([...ids({ status: "needs" }), ...ids({ due: "today" })]);
  for (const id of wanted) assert.ok(have.has(id), `${id} is in "needs me" or "due today"`);
  assert.equal(ids({ what: "topic" }).length, topics.projects.flatMap((p) => p.topics).length);
  assert.equal(ids({ what: "project" }).length, topics.lines.filter((l) => l.project).length);
  assert.deepEqual(ids({ what: "result" }), ["result:wire"], "a report older than a week is no result");
});

test("a card is a plan, a question or something to try; one put off is only counted", () => {
  const of = (id) => things.find((x) => x.id === `card:${id}`).what;
  assert.deepEqual(["q:global-inbox:plan-49", "q:bandroom:colour", "q:bandroom:try"].map(of), ["plan", "question", "try"]);
  assert.match(show({}).left, /^1 put off/);
  assert.ok(!things.some((x) => x.id.includes("bandroom:later")));
  assert.equal(show({ what: "topic" }).left, "");
});

test("waiting for approval is the plans, and the topics whose plan waits", () => {
  assert.deepEqual(ids({ status: "needs", step: "plan" }), ids({ what: "plan" }));
  const on = things.filter((x) => x.what === "topic" && x.status === "needs" && x.step === "plan").map((x) => x.id);
  assert.deepEqual(ids({ what: "topic", status: "needs", step: "plan" }).sort(), on.sort());
});

test("a waiting topic with no card is a plan, or a question when a change isn't read yet", () => {
  const wait = (more) => lines.thingsOf({ cards: { ...cards, items: [{ id: "w:1", kind: "waits", title: "A", text: "A", project: null, under: "garden", needs: true, ...more }] } }, NOW).find((x) => x.id === "card:w:1");
  assert.equal(wait({}).what, "plan");
  assert.equal(wait({ took: "x" }).what, "question");
});

test("due is today or late, or a deadline by tomorrow; a week is six days on; what sleeps or is done isn't due", () => {
  const due = (span, more) => rules.fits(rules.tidy({ due: span }), t(more), TODAY);
  assert.deepEqual(["2026-12-20", "2026-12-21", "2026-12-22"].map((d) => due("today", { due: d })), [true, true, false]);
  assert.deepEqual(["2026-12-22", "2026-12-23"].map((d) => due("today", { deadline: d })), [true, false]);
  assert.deepEqual(["2026-12-27", "2026-12-28"].map((d) => due("week", { due: d })), [true, false]);
  assert.equal(due("today", { due: "2026-12-20", asleep: true }), false);
  assert.equal(due("today", {}), false);
});

test("a done task is only in a view of what is done, a done topic also in one of all topics", () => {
  assert.equal(rules.fits(rules.tidy({}), t({ status: "done" }), TODAY), false);
  assert.equal(rules.fits(rules.tidy({ status: "done" }), t({ status: "done" }), TODAY), true);
  assert.equal(rules.fits(rules.tidy({ what: "topic" }), t({ what: "topic", status: "done" }), TODAY), true);
});

test("project: all, active ones, an area, or one", () => {
  const fits = (view, more) => rules.fits(rules.tidy(view), t(more), TODAY);
  assert.equal(fits({ project: rules.ACTIVE }, { project: "a", active: true }), true);
  assert.equal(fits({ project: rules.ACTIVE }, { project: "a" }), false);
  assert.equal(fits({ project: "a" }, { project: "ab" }), false);
  assert.equal(fits({ area: "home" }, { area: "home" }), true);
  assert.ok(ids({ project: "bandroom" }).every((id) => things.find((x) => x.id === id).project === "bandroom"));
});

test("a pick that means nothing for the kind is dropped, and isn't offered", () => {
  const v = rules.tidy({ what: "message", status: "blocked", due: "today", place: "home", minutes: 15, step: "plan", show: "last", group: "status" });
  assert.deepEqual(v, { ...rules.PLAIN, what: "message" });
  const keys = (view) => rules.picks(rules.tidy(view)).map((r) => r.key);
  assert.deepEqual(keys({ what: "topic" }), ["what", "project", "status", "show", "group", "order"]);
  assert.deepEqual(keys({ what: "plan" }), ["what", "project", "minutes", "show", "group", "order"]);
  assert.ok(keys({ what: "task" }).includes("due"));
});

test("picks that together can never have a thing are dropped, and aren't offered", () => {
  const dates = { due: "today", group: "date", order: "due" }, keys = (view) => rules.picks(rules.tidy(view)).map((r) => r.key);
  for (const what of ["", "task"]) {
    assert.deepEqual(rules.tidy({ what, status: "done", place: "home", ...dates }), { ...rules.PLAIN, what, status: "done", place: "home" }, "a done task has no date");
    assert.ok(!keys({ what, status: "done" }).includes("due"));
    assert.deepEqual([rules.tidy({ what, status: "blocked", ...dates }).due, rules.tidy({ what, status: "blocked", ...dates }).group], ["", "date"], "one that waits has a date, but isn't due");
  }
  assert.deepEqual(rules.tidy({ status: "needs", step: "plan", place: "home", minutes: 15, ...dates }), { ...rules.PLAIN, status: "needs", step: "plan", minutes: 15 }, "a task has no step, and a plan has a size");
  assert.deepEqual(keys({ status: "needs", step: "plan" }), ["what", "project", "status", "minutes", "group", "order"]);
  assert.equal(rules.tidy({ what: "task", step: "plan", due: "today" }).due, "today", "a step that means nothing takes nothing along");
});

test("whatever was kept, the view is a whole one", () => {
  for (const odd of [null, 7, [], { what: 3 }, { what: "gone", group: "x", minutes: "15", project: 5, extra: 1 }]) assert.deepEqual(rules.tidy(odd), rules.PLAIN);
});

test("every choice that is offered gives a view it is lit in, with words and an order", () => {
  for (const [what] of rules.WHATS) {
    const view = rules.tidy({ what });
    for (const row of rules.picks(view, lines.projectsOf(data))) for (const o of row.options) {
      const next = rules.tidy({ ...view, ...o.set }), again = rules.picks(next, lines.projectsOf(data)).find((r) => r.key === row.key);
      assert.equal(again.now, o.label, `${what}: ${row.name} ${o.label}`);
      const d = show(next);
      assert.ok(d.says && !/undefined|null/.test(d.says), d.says);
      assert.equal(d.rows.filter((r) => r.id).length, d.n - d.tucked); // a queue's folded groups are one line each
    }
  }
});

test("newest first by time, what has none last; groups by state and date in their own order", () => {
  const view = rules.tidy({ what: "topic", order: "new", group: "none" });
  const list = [t({ id: "none", what: "topic" }), t({ id: "old", what: "topic", at: "2026-12-01T00:00:00Z" }), t({ id: "new", what: "topic", at: "2026-12-20T00:00:00Z" })];
  assert.deepEqual(rules.arrange(view, list, TODAY)[0].things.map((x) => x.id), ["new", "old", "none"]);
  assert.deepEqual(rules.arrange({ ...view, order: "old" }, list, TODAY)[0].things.map((x) => x.id), ["old", "new", "none"]);
  const dated = [t({ due: null }), t({ due: "2026-12-30" }), t({ due: "2026-12-19" }), t({ due: TODAY })];
  assert.deepEqual(rules.arrange(rules.tidy({ what: "task", group: "date" }), dated, TODAY).map((g) => g.name), ["Late", "Today", "Later", "No date"]);
  assert.deepEqual(rules.arrange(rules.tidy({ what: "topic", group: "status" }), [t({ what: "topic", status: "done" }), t({ what: "topic", status: "needs" })], TODAY).map((g) => g.name), ["Needs you", "Done"]);
});

test("fifty lines a page; the pages together are the whole list, once, and a group's name keeps its whole number", () => {
  const whole = show({ what: "task" }), first = show({ what: "task" }, { size: 7 }), seen = [];
  for (let page = 0; page < first.pages; page++) {
    const rows = show({ what: "task" }, { size: 7, page }).rows;
    assert.ok(rows[0].sect && rows.filter((r) => r.id).length <= 7);
    seen.push(...rows.filter((r) => r.id).map((r) => r.id));
  }
  assert.deepEqual(seen, whole.rows.filter((r) => r.id).map((r) => r.id));
  assert.deepEqual(first.rows[0], whole.rows[0]);
  assert.equal(show({ what: "task" }, { size: 7, page: 99 }).page, first.pages - 1, "a page that is gone gives the last one");
});

test("an empty view says what it looks for, and a list that wasn't read is named", () => {
  assert.match(show({ what: "try", area: "family" }).empty, /^Things to try in Family/);
  assert.match(lines.missing({ cards, glance: topics, questions }, rules.tidy({})), /the tasks/);
  assert.equal(lines.missing(data, rules.tidy({})), "");
  assert.deepEqual(lines.thingsOf({}, NOW), []);
});

// --- the panel, with stand-ins for Herdr ---

const words = (n) => (typeof n === "string" ? n : (n?.kids ?? []).map(words).join("\n"));

test("a tab of the taken-out page \"Any view\" that is still open is closed, and nothing else is", async () => {
  const pane = (mod, n) => ({ pane: `p${n}`, tab: `t${n}`, mod, name: mod });
  const p = await open(async () => ({ code: 0, stdout: "{}", stderr: "" }), "topics", { panes: [pane("task-list", 1), pane("view-any", 2), pane("terminal", 3)] });
  p.view.rename();
  assert.deepEqual([...new Set(globalThis.fake.commands.filter(([c]) => c === "pane.close").map(([, a]) => a.pane))], ["p2"]);
});
