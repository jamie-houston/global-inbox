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
