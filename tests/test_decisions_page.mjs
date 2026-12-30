// The Decisions button on a project's page and the page it opens: read only, in the column and in Details. Made-up data.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, questions, queue, status, topics } from "./needs_fixture.mjs";

const Details = (await import("../screens/view-details/main.js")).default;
const BLOCK = { type: "row", id: "root", children: [{ type: "block", id: "overview-left", content: { mod: "task-list", props: { column: true } } }] };
const SPACES = [{ id: "s1", name: "work", active: true, tabs: [{ id: "t1", name: "front desk", named: true, active: true }, { id: "t5", name: "Details" }] }];
const line = (words, src = "", was = "") => ({ words, src, was });
const PAGE_OF = { project: "bandroom", file: "/v/areas/home/bandroom/decisions.md", vault: "my notes", note: "areas/home/bandroom/it's/decisions", total: 5, conflicts: [], subjects: [
  { name: "", n: 0, items: [{ text: "Dates are 2026 unless said." }] },
  { name: "Walls", n: 3, items: [line("The walls are white, see [the shop](https://shop.example/paint) and obsidian://open?vault=other.", "Jordy, 12-02, chat.", "8 by 8"), { smaller: "Corners" }, line("Round corners."), line("No window.", "Sam, 12-03, the sheet.")] },
  { name: "Prices", n: 2, items: [{ head: ["What", "Now"], rows: [["Door", "$50"], ["Frame", "$20"]] }] },
  { name: "Open", n: 1, items: [line("Which hinge?")] }] };
const glance = (on = true) => ({ ...topics, lines: topics.lines.map((l) => (l.project === "bandroom" && on ? { ...l, decisions: true } : l)) });

async function tab({ options = {}, got = PAGE_OF, on = true, column = false, ...more } = {}) {
  const now = { questions, queue, status, cards, board: makeBoard(12), mail: { snoozed: {} }, show: [], "projects-at-a-glance": glance(on), decided: got };
  const run = async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" ? (cmd.endsWith("/gi") ? "[]" : JSON.stringify({ me: "jordy", messages: [] })) : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" });
  const p = await open(run, "topics", { ...(column && { props: { column: true }, layout: BLOCK }), spaces: SPACES, options, ...more });
  await p.settle();
  const reads = () => globalThis.fake.ran.filter(([, a]) => a[0] === "decided").map(([, a]) => a);
  return { ...p, now, reads };
}
const go = async (p) => { p.click("project-bandroom"); p.click("decisions"); await p.settle(); };
const count = (text, part) => text.split(part).length - 1;
const fold = (p, i) => p.ids().filter((id) => id.startsWith("dec-fold-"))[i];

test("a project with the file has the button, one without has none", async () => {
  const p = await tab();
  p.click("project-bandroom");
  assert.ok(p.ids().includes("decisions"));
  const q = await tab({ on: false });
  q.click("project-bandroom");
  assert.ok(!q.ids().includes("decisions"));
});

test("the page: every line and table once, the first subject open, a press opens another", async () => {
  const p = await tab();
  await go(p);
  assert.deepEqual(p.reads(), [["decided", "bandroom", "--json"]]);
  let text = p.text();
  assert.match(text, /Decisions: bandroom/);
  assert.match(text, /5 that count now/);
  assert.match(text, /Dates are 2026 unless said/);
  assert.match(text, /The walls are white/);
  assert.match(text, /Jordy, 12-02, chat\..*\(was: 8 by 8\)/);
  p.now.decided = { ...PAGE_OF, subjects: [{ name: "Walls", n: 1, items: [line("A wall.", "Jordy, 12-02, card `wall:colour`.")] }] };
  p.click("refresh");
  await p.settle();
  assert.match(p.text(), /Jordy, 12-02, card wall:colour\./, "a card's name without its marks");
  p.now.decided = PAGE_OF;
  p.click("refresh");
  await p.settle();
  text = p.text();
  assert.doesNotMatch(text, /Door/);
  p.click(fold(p, 1));
  p.click(fold(p, 2));
  text = p.text();
  for (const once of ["The walls are white", "Round corners.", "No window.", "Corners\n", "Door", "Frame", "| What | Now |", "Which hinge?"]) assert.equal(count(text, once), 1, once);
  p.click(fold(p, 0));
  assert.doesNotMatch(p.text(), /The walls are white/);
});

test("search goes through every subject, folded or not, at most 40 lines under their subject", async () => {
  const p = await tab();
  await go(p);
  const find = p.view.inputs.get("find:dec:bandroom");
  const look = (words) => { find.set_value(words); find.fire("change", p.cx); return p.text(); };
  let text = look("FRAME");
  assert.match(text, /Prices/);
  assert.match(text, /Frame/);
  assert.doesNotMatch(text, /Door|walls are white|Walls/);
  assert.match(look("8 by"), /The walls are white/); // what it was is looked through too
  assert.match(look("sheet"), /No window\./);
  assert.match(look("zebra"), /No decision has that word\./);
  p.now.decided = { ...PAGE_OF, subjects: [{ name: "Many", n: 50, items: Array.from({ length: 50 }, (_, i) => line(`Plank ${i}.`)) }] };
  p.click("refresh");
  await p.settle();
  text = look("plank");
  assert.equal(count(text, "Plank "), 40);
  assert.match(text, /10 more: type a longer word\./);
  assert.equal(p.reads().length, 2, "typing reads nothing");
});

test("a change shows while the page is open, and two versions are said on top", async () => {
  const p = await tab();
  await go(p);
  p.now.decided = { ...PAGE_OF, conflicts: ["decisions.sync-conflict-1.md"], subjects: [{ name: "Walls", n: 1, items: [line("The walls are blue.")] }] };
  p.cx.sessions();
  await p.settle();
  assert.match(p.text(), /The walls are blue\./);
  assert.match(p.text(), /Syncthing kept two versions: decisions\.sync-conflict-1\.md/);
  p.click("project-all");
  const n = p.reads().length;
  p.cx.sessions();
  await p.settle();
  assert.equal(p.reads().length, n, "shut, nothing is read");
});

test("an empty file, one without headings, a file that is gone and one that can't be read", async () => {
  const p = await tab({ got: { ...PAGE_OF, total: 0, subjects: [] } });
  await go(p);
  assert.match(p.text(), /Nothing is written in it yet\./);
  const q = await tab({ got: { ...PAGE_OF, total: 1, subjects: [{ name: "", n: 1, items: [line("Only this.")] }] } });
  await go(q);
  assert.match(q.text(), /Only this\./);
  const r = await tab({ got: { ...PAGE_OF, file: null, total: 0, subjects: [] } });
  await go(r);
  assert.match(r.text(), /The file isn't there any more\./);
  const exec = globalThis.fake.exec;
  globalThis.fake.exec = async (c, a) => (a[0] === "decided" ? { code: 1, stdout: "", stderr: "it doesn't read" } : exec(c, a));
  r.cx.sessions();
  await r.settle();
  assert.match(r.text(), /Can't read the decisions: it doesn't read/i);
});

test("Open in Obsidian opens the note by its own name, never an address from the text", async () => {
  const p = await tab();
  await go(p);
  p.click("dec-obsidian");
  await p.settle();
  assert.deepEqual(globalThis.fake.ran.filter(([c]) => c === "open").map(([, a]) => a), [["obsidian://open?vault=my%20notes&file=areas%2Fhome%2Fbandroom%2Fit's%2Fdecisions"]]);
  assert.equal(lib.openable("obsidian://open?vault=other"), null);
});

test("in the column it takes the project's place, Back gives it again, and after a restart it is there", async () => {
  const p = await tab({ column: true });
  p.view.sized(330, p.cx);
  await go(p);
  assert.ok(!p.ids().includes("decisions"));
  assert.match(p.text(), /‹ bandroom/);
  const again = await tab({ column: true, shared: { ...globalThis.fake.shared } });
  again.view.sized(330, again.cx);
  await again.settle();
  assert.match(again.text(), /Decisions: bandroom[^]*The walls are white/);
  again.click("back");
  assert.ok(again.ids().includes("decisions"));
});

test("with details in the main pane it opens in Details, and is there after a restart", async () => {
  const p = await tab({ options: { details: "main" }, column: true });
  globalThis.fake.panes = [{ mod: "view-details", pane: "p5", tab: "t5" }];
  p.click("project-bandroom");
  p.click("decisions");
  assert.deepEqual(globalThis.fake.shared[lib.OPEN].topic, "dec:bandroom");
  const step = async (d) => { d.ids(); for (let i = 0; i < 6; i++) { for (const t of globalThis.fake.timers ?? []) if (t.ms <= 1) t.fire(); await d.settle(); await new Promise(setImmediate); } };
  const d = p.beside(Details);
  await step(d);
  assert.match(d.text(), /Decisions: bandroom[^]*The walls are white/);
  assert.equal(globalThis.fake.shared[lib.THERE].topic, "dec:bandroom");
  const again = p.beside(Details);
  await step(again);
  assert.match(again.text(), /The walls are white/);
});

test("the saved example of what `task-session decided --json` gives is drawn whole", async () => {
  const got = JSON.parse(readFileSync(new URL("../shapes/task-session-decided.json", import.meta.url), "utf8"));
  const p = await tab({ got });
  await go(p);
  p.click(fold(p, 0));
  p.click(fold(p, 0));
  const text = p.text();
  for (const s of got.subjects) for (const item of s.items) assert.ok(text.includes(item.words ?? item.smaller ?? item.text ?? item.rows[0][0]), JSON.stringify(item));
  assert.ok(text.includes(got.conflicts[0]));
});

// --- Ask, Change and the open questions ------------------------------------

const full = (words, src, whole = `${words} ${src}`.trim()) => ({ words, src, was: "", line: whole });
const EDIT = { ...PAGE_OF, total: 3, subjects: [{ name: "Walls", n: 3, items: [full("The walls are white.", "Jordy, 12-02, chat."), full("No window.", "Sam, 12-03, the sheet."), { head: ["What", "Now"], rows: [["Door", "$50"]] }] }] };
const WALLS = "The walls are white. Jordy, 12-02, chat.";
const sent = () => globalThis.fake.ran.filter(([, a]) => a[0] === "decide" || a[0] === "topic").map(([, a]) => a);

/** The page with its box open on the first line: "ask" or "change". `refuse`: what task-session says instead of doing it. */
async function editing(mode, { refuse, ...more } = {}) {
  const p = await tab({ got: EDIT, ...more });
  const exec = globalThis.fake.exec;
  globalThis.fake.exec = async (cmd, args, o) => (refuse && args[0] === "decide" ? { code: 1, stdout: "", stderr: refuse } : exec(cmd, args, o));
  await go(p);
  p.click("dec-more-0-0");
  p.click(`dec-${mode}-0-0`);
  const box = () => p.view.inputs.get(`dec-${mode}:dec:bandroom`);
  return { ...p, box };
}

for (const column of [false, true]) {
  const where = column ? "the column" : "Details";

  test(`${where}: Ask sends the question with the line it is on`, async () => {
    const p = await editing("ask", { column });
    assert.equal(p.box().value(), "");
    p.box().set_value("-why white?");
    p.click("dec-send");
    await p.settle();
    assert.deepEqual(sent(), [["topic", `--on=${WALLS}`, "--", "ask", "bandroom", "-why white?"]]);
    assert.ok(!p.ids().includes("dec-send"));
  });

  test(`${where}: Change waits 4 seconds, and Undo sends nothing`, async () => {
    const p = await editing("change", { column });
    assert.equal(p.box().value(), "The walls are white.", "without who said it");
    p.box().set_value("The walls are green.");
    globalThis.fake.holding = true;
    p.click("dec-send");
    p.click("dec-undo");
    for (const t of globalThis.fake.timers) t.fire();
    await p.settle();
    assert.deepEqual(sent(), []);
    assert.equal(p.box().value(), "The walls are green.");
    globalThis.fake.holding = false;
    p.click("dec-send");
    await p.settle();
    assert.deepEqual(sent(), [["decide", `--instead=${WALLS}`, "--via", "screen", "--", "bandroom", "The walls are green."]]);
  });

  test(`${where}: a line edited meanwhile keeps the typed words, and a second Send replaces the new line`, async () => {
    const p = await editing("change", { column, refuse: "Nothing changed: that line was changed" });
    p.box().set_value("The walls are green.");
    const now = "The walls are white and tall. Jordy, 12-02, chat.";
    p.now.decided = { ...EDIT, subjects: [{ name: "Walls", n: 2, items: [full("The walls are white and tall.", "Jordy, 12-02, chat."), EDIT.subjects[0].items[1]] }] };
    p.click("dec-send");
    await p.settle();
    assert.match(p.text(), /Nothing changed/);
    assert.match(p.text(), /white and tall/);
    assert.equal(p.box().value(), "The walls are green.");
    p.click("dec-send");
    await p.settle();
    assert.equal(sent().at(-1)[1], `--instead=${now}`);
  });

  test(`${where}: the page drawn before the box found the new line: Send still works there`, async () => {
    const p = await editing("change", { column, refuse: "Nothing changed: that line was changed" });
    p.box().set_value("The walls are green.");
    const now = "The walls are white and tall. Jordy, 12-02, chat.";
    p.now.decided = { ...EDIT, subjects: [{ name: "Walls", n: 2, items: [full("The walls are white and tall.", "Jordy, 12-02, chat."), EDIT.subjects[0].items[1]] }] };
    const exec = globalThis.fake.exec;
    globalThis.fake.exec = async (cmd, args, o) => { const r = await exec(cmd, args, o); if (args[0] === "decided") p.text(); return r; };
    p.click("dec-send");
    for (let i = 0; i < 60; i++) { await Promise.resolve(); p.text(); }
    await p.settle();
    assert.ok(p.ids().includes("dec-send"));
    p.click("dec-send");
    await p.settle();
    assert.equal(sent().at(-1)[1], `--instead=${now}`);
  });

  test(`${where}: a line that is back after a moment can be sent again`, async () => {
    const p = await editing("change", { column });
    p.box().set_value("The walls are green.");
    p.now.decided = { ...EDIT, subjects: [{ name: "Walls", n: 1, items: [EDIT.subjects[0].items[1]] }] };
    p.click("refresh");
    await p.settle();
    assert.match(p.text(), /isn't there any more/);
    p.now.decided = EDIT;
    p.click("refresh");
    await p.settle();
    p.click("dec-send");
    await p.settle();
    assert.equal(sent().length, 1);
  });

  test(`${where}: a line that went altogether leaves the words on top, for another line`, async () => {
    const p = await editing("change", { column, refuse: "Nothing changed" });
    p.box().set_value("The walls are green.");
    p.now.decided = { ...EDIT, subjects: [{ name: "Walls", n: 1, items: [EDIT.subjects[0].items[1]] }] };
    p.click("dec-send");
    await p.settle();
    assert.match(p.text(), /isn't there any more/);
    assert.equal(p.box().value(), "The walls are green.");
    assert.ok(!p.ids().includes("dec-send"));
    p.click("dec-more-0-0");
    p.click("dec-change-0-0");
    assert.equal(p.box().value(), "The walls are green.");
    assert.ok(p.ids().includes("dec-send"));
  });

  test(`${where}: what was asked on a line stands under it, with its reply`, async () => {
    const quick = [{ id: "m1", talk: "m1", on: WALLS, text: "Why white?", at: "2026-01-02T10:00:00+00:00", state: "done", reply: "It was cheapest.", reply_at: "2026-01-02T10:01:00+00:00", why: "", needs: "" },
      { id: "m2", talk: "m2", on: "No window. Sam, 12-03, the sheet.", text: "Not even one?", at: "2026-01-02T10:00:00+00:00", state: "none", reply: "", reply_at: null, why: "", needs: "" }];
    const p = await tab({ got: EDIT, column });
    p.now["projects-at-a-glance"] = { ...p.now["projects-at-a-glance"], projects: p.now["projects-at-a-glance"].projects.map((x) => (x.project === "bandroom" ? { ...x, quick } : x)) };
    p.click("refresh");
    await p.settle();
    await go(p);
    const text = p.text();
    assert.match(text, /The walls are white[\s\S]*Why white\?[\s\S]*It was cheapest\.[\s\S]*No window[\s\S]*Not even one\?[\s\S]*No answer came/);
    assert.ok(p.ids().includes("make-m1") && p.ids().includes("again-m2"));
    p.click("again-m2");
    await p.settle();
    assert.deepEqual(sent().at(-1), ["topic", "--", "more", "m2", "Not even one?"]);
  });

  test(`${where}: a table is asked about, and is changed in Obsidian`, async () => {
    const p = await tab({ got: EDIT, column });
    await go(p);
    assert.match(p.text(), /It is changed in Obsidian\./);
    p.click("dec-table-0-2");
    p.view.inputs.get("dec-ask:dec:bandroom").set_value("Why $50?");
    p.click("dec-send");
    await p.settle();
    assert.equal(sent()[0][1], "--on=| What | Now | | --- | --- | | Door | $50 |");
  });

  test(`${where}: the open questions are the project's cards, and a private one is that word`, async () => {
    const p = await tab({ got: EDIT, column });
    await go(p);
    assert.match(p.text(), /Open questions/);
    assert.ok(p.ids().some((id) => id.includes("q:bandroom:colour")));
    const glanced = p.now["projects-at-a-glance"];
    p.now["projects-at-a-glance"] = { ...glanced, projects: glanced.projects.map((x) => (x.project === "bandroom" ? { ...x, cards: [...x.cards, { id: "q:bandroom:colour", text: "x", private: true }] } : x)) };
    p.click("refresh");
    await p.settle();
    assert.match(p.text(), /Open questions[\s\S]*Private/);
    assert.doesNotMatch(p.text().split("Open questions")[1], /colour for the walls/);
  });

  test(`${where}: a card answered elsewhere leaves the page at the next read`, async () => {
    const p = await tab({ got: EDIT, column });
    await go(p);
    assert.match(p.text().split("Open questions")[1], /colour for the walls/);
    const answered = (q) => !q.id.endsWith("q:bandroom:colour");
    p.now.questions = p.now.questions.filter(answered);
    p.now.cards = { ...p.now.cards, items: p.now.cards.items.filter(answered) };
    p.click("refresh");
    await p.settle();
    assert.doesNotMatch(p.text().split("Open questions")[1], /colour for the walls/);
  });
}
