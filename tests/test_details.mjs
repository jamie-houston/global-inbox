// Details in the main pane: Overview and its Details tab are two copies of one panel. What is typed and marked is one, an answer
// goes out once, and a card opens where the setting says, whoever opens it.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { open, PAGE } from "./mail_harness.mjs";
import { cards as made, makeBoard, questions, queue, said, status, topics } from "./needs_fixture.mjs";
import { PLANS } from "./plans_fixture.mjs";

const Details = (await import("../screens/view-details/main.js")).default;
const { handleLink } = await import("../screens/task-list/link.js");
const BLOCK = { type: "row", id: "root", children: [{ type: "block", id: "overview-left", content: { mod: "task-list", props: { column: true } } }] };
const SPACES = [{ id: "s1", name: "work", active: true, tabs: [{ id: "t1", name: "front desk", named: true, active: true }, { id: "t2", name: "impl", named: true }] }, { id: "s2", name: "other", tabs: [{ id: "t9" }] }];
const AT_DETAILS = [{ ...SPACES[0], tabs: [...SPACES[0].tabs.map((t) => ({ ...t, active: false })), { id: "t5", name: "Details", active: true }] }, SPACES[1]];
const COLOUR = "c:q:bandroom:colour", idle = { ...status, queue: null, task: null, lines: [], last: [] };
const cards = { ...made, items: made.items.map((i) => (i.kind === "plan" ? { ...i, record: `r-${i.key}` } : i)) };
const PLANNED = `c:${cards.items.find((i) => i.kind === "plan").id}`;

async function column(options = { details: "main" }, more = {}) {
  const now = { questions, queue, status: idle, cards, board: makeBoard(12), mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics, plan: { plan: PLANS[0].text, before: null } };
  const run = async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" ? JSON.stringify(cmd.endsWith("/gi") ? said.agents : said.mine) : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" });
  const p = await open(run, "topics", { props: { column: true }, layout: BLOCK, spaces: SPACES, options, holding: true, ...more });
  await p.settle();
  p.view.unfolded.set("needs:all", 100); // all of them: the cut to five is tests/test_folds.mjs's
  p.click("project-all");
  const details = async () => { const d = p.beside(Details); globalThis.fake.panes = [{ mod: "view-details", pane: "p5", tab: "t5" }]; globalThis.fake.spaces = AT_DETAILS; await step(d); return d; };
  return { ...p, now, details };
}
/** Draw, and let the steps it began run. */
async function step(p) {
  p.ids();
  for (let i = 0; i < 6; i++) { for (const t of globalThis.fake.timers ?? []) if (t.ms <= 1) t.fire(); await p.settle(); await new Promise(setImmediate); }
}
const fire = async (p, ...ms) => { for (const t of globalThis.fake.timers.filter((t) => (ms.length ? ms : [4000, 10000]).includes(t.ms))) t.fire(); // 10 s: in a row
  await p.settle(); };
const answers = () => globalThis.fake.ran.filter(([, a]) => a[0] === "answer");
const shared = () => globalThis.fake.shared;

// --- two copies, one state -----------------------------------------------------------------------------------------------

test("words typed in one copy are in the other, and neither writes over what the other wrote", async () => {
  const p = await column({ details: "column" });
  p.click(`row-${COLOUR}`);
  const type = (q, id, words) => { q.view.inputs.get(id).set_value(words); q.view.inputs.get(id).fire("change", q.cx); };
  type(p, COLOUR, "half");
  globalThis.fake.options = { details: "main" };
  await step(p);
  p.click(`row-${COLOUR}`);
  const d = await p.details();
  assert.equal(d.view.inputs.get(COLOUR).value(), "half");
  type(d, COLOUR, "half an answer");
  p.view.save(); // the older copy, which still has "half" in its own box
  assert.equal(shared()[lib.TYPED].words[COLOUR], "half an answer");
  p.view.box("box:garden", "", () => {});
  type(p, "box:garden", "a question");
  type(d, COLOUR, "half an answer more");
  await step(p);
  assert.deepEqual(shared()[lib.TYPED].words, { [COLOUR]: "half an answer more", "box:garden": "a question" });
  assert.equal(p.view.inputs.get(COLOUR).value(), "half an answer more");
  type(d, COLOUR, "");
  await step(p);
  assert.equal(p.view.inputs.get(COLOUR).value(), "", "emptied there is emptied here");
});

test("a plan's marks and the words at them are one too", async () => {
  const p = await column();
  p.click(`row-${PLANNED}`);
  const d = await p.details();
  d.click("note-0");
  d.view.plans.box(PLANNED, 0).set_value("smaller");
  d.view.save();
  await step(p);
  globalThis.fake.options = {};
  await step(p);
  p.click(`row-${PLANNED}`);
  await p.settle();
  assert.equal(p.view.plans.box(PLANNED, 0).value(), "smaller");
  assert.equal(Object.keys(p.view.plans.marks[PLANNED].parts).length, 1);
  p.view.plans.box(PLANNED, 0).set_value("smaller still");
  p.view.save();
  await step(d);
  assert.equal(d.view.plans.box(PLANNED, 0).value(), "smaller still");
});

test("what was typed before this version is still there", async () => {
  const p = await column({}, { shared: { "needs-me.view": { word: "topics", words: { [COLOUR]: "from before" }, plans: { x: { parts: {}, picks: { q: 1 } } } } } });
  p.click(`row-${COLOUR}`);
  assert.equal(p.view.inputs.get(COLOUR).value(), "from before");
  assert.deepEqual(shared()[lib.TYPED].words, { [COLOUR]: "from before" });
  assert.equal(shared()["needs-me.view"].words, undefined, "one home");
});

test("words typed in an older version after an undo are the ones that count, not those kept before it", async () => {
  const p = await column({}, { shared: { [lib.TYPED]: { n: 7, words: { [COLOUR]: "sent long ago" }, plans: {} }, "needs-me.view": { word: "topics", words: { "box:garden": "new" }, plans: {} } } });
  assert.deepEqual([shared()[lib.TYPED].words, shared()[lib.TYPED].n], [{ "box:garden": "new" }, 8]);
  assert.equal(shared()["needs-me.view"].words, undefined);
  p.click(`row-${COLOUR}`);
  assert.equal(p.view.inputs.get(COLOUR).value(), "");
});

test("words on their way to a topic can't be sent again from the other copy, whichever way it is switched", async () => {
  const says = () => globalThis.fake.ran.filter(([, a]) => a.includes("say"));
  const p = await column();
  p.view.topics.show("paint", p.cx, "bandroom");
  const d = await p.details(), exec = globalThis.fake.exec;
  let taken;
  globalThis.fake.exec = (cmd, args) => (args.includes("say") ? new Promise((go) => { taken = () => go({ code: 0, stdout: "", stderr: "" }); }) : exec(cmd, args));
  d.view.inputs.get("say:paint").set_value("hello");
  d.view.save();
  d.view.topics.say("paint", d.cx);
  globalThis.fake.options = {}; // Column, while a busy session takes its time
  p.ids();
  for (const t of globalThis.fake.timers) if (t.ms <= 1) t.fire();
  await new Promise((go) => setTimeout(go, 5));
  p.view.topics.show("paint", p.cx, "bandroom");
  assert.equal(p.view.inputs.get("say:paint").value(), "hello");
  assert.match(p.text(), /You · On its way…\s+hello/);
  p.view.topics.say("paint", p.cx);
  assert.equal(says().length, 1);
  taken();
  await d.settle();
  await step(p);
  assert.equal(p.view.inputs.get("say:paint").value(), "", "taken there is gone here");
  assert.doesNotMatch(p.text(), /On its way/);
});

test("an answer in its 4 seconds is sent once, whichever way it is switched, and can't be given twice", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  const d = await p.details();
  d.click(d.ids().find((i) => i.startsWith("a-")));
  assert.equal(d.view.holds.size, 1);
  globalThis.fake.options = { details: "column" };
  d.cx.tick();
  assert.ok(!globalThis.fake.commands.some(([c]) => c === "pane.close"), "the tab stays while it holds an answer");
  await step(p);
  p.click(`row-${COLOUR}`); // in the column meanwhile
  assert.ok(!p.ids().some((i) => i.startsWith("a-")));
  assert.match(p.text(), /being sent/i);
  await fire(d);
  assert.equal(answers().length, 1);
  d.cx.tick();
  assert.deepEqual(globalThis.fake.commands.at(-1), ["pane.close", { pane: "p5" }]);

  const q = await column({ details: "column" }); // and the other way
  q.click(`row-${COLOUR}`);
  q.click(q.ids().find((i) => i.startsWith("a-")));
  globalThis.fake.options = { details: "main" };
  await step(q);
  assert.ok(q.find("row-undo"), "Undo stays in sight");
  await fire(q);
  assert.equal(answers().length, 1);
});

test("closing the tab lets a held answer go out", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  const d = await p.details();
  d.click(d.ids().find((i) => i.startsWith("a-")));
  const closed = d.view.close(d.cx);
  await fire(d, 1);
  await closed;
  assert.equal(answers().length, 1);
  await fire(d);
  assert.equal(answers().length, 1);
});

// --- where a card opens ---------------------------------------------------------------------------------------------------

test("anything but Main pane is the column", () => {
  for (const o of [undefined, {}, { details: "column" }, { details: true }]) assert.equal(lib.inMain(o), false);
  assert.equal(lib.inMain({ details: "main" }), true);
});

test("pressed in the column: a question, a plan, a topic and a task open in Details, and the list keeps its place", async () => {
  const p = await column();
  const before = p.ids().filter((i) => i.startsWith("row-"));
  for (const id of [COLOUR, PLANNED]) {
    p.click(`row-${id}`);
    assert.equal(shared()[lib.OPEN].pick, id);
    assert.deepEqual(globalThis.fake.commands.at(-1), ["tab.new", { name: "Details", mod: "view-details" }]);
    assert.equal(p.view.pick, null);
    assert.deepEqual(p.ids().filter((i) => i.startsWith("row-")), before);
  }
  assert.equal(shared()[lib.OPEN].from, "t1");
  p.click("back");
  p.click("project-bandroom");
  p.view.topics.show("paint", p.cx, "bandroom");
  assert.deepEqual([shared()[lib.OPEN].topic, shared()[lib.OPEN].key], ["paint", "bandroom"]);
  assert.equal(p.view.topics.open, null);
  p.tasks();
  p.click("row-b:t1001");
  assert.equal(shared()[lib.OPEN].pick, "b:t1001");
});

test("Details draws the card, then the next one pressed in its place; a tab that is there is selected, one in another space gives way", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  const d = await p.details();
  assert.match(d.text(), /Back to your session/);
  d.cx.tick();
  assert.deepEqual(globalThis.fake.commands.at(-1), ["pane.rename", { pane: "p5", name: "Details" }]);
  assert.equal(d.view.pick, COLOUR);
  assert.ok(d.find("card") && !d.find("w-topics"));
  assert.equal(p.find(`row-${COLOUR}`).id_, `row-${COLOUR}`);
  globalThis.fake.spaces = [{ ...SPACES[0], tabs: [...SPACES[0].tabs, { id: "t5", name: "Details" }] }, SPACES[1]];
  p.click(`row-${PLANNED}`);
  assert.deepEqual(globalThis.fake.commands.at(-1), ["tab.select", { id: "t5" }]);
  await step(d);
  assert.equal(d.view.pick, PLANNED);
  assert.ok(d.find("plan-approve"));
  globalThis.fake.spaces = [SPACES[0], { ...SPACES[1], tabs: [{ id: "t5" }] }];
  p.click(`row-${COLOUR}`);
  assert.deepEqual(globalThis.fake.commands.slice(-2), [["tab.new", { name: "Details", mod: "view-details" }], ["pane.close", { pane: "p5" }]]);
});

test("a topic, and a task, are drawn there too, and Back goes to the tab it was pressed in", async () => {
  const p = await column();
  p.view.topics.show("paint", p.cx, "bandroom");
  const d = await p.details();
  assert.ok(d.find("topic-say") && d.find("card"));
  assert.equal(shared()[lib.THERE].topic, "paint");
  d.click("session");
  assert.deepEqual(globalThis.fake.commands.at(-1), ["tab.select", { id: "t1" }]);
  p.tasks();
  p.click("row-b:t1001");
  await step(d);
  assert.equal(d.view.topics.open, null);
  assert.ok(d.find("a-done"));
});

test("a fold in Details stays as it was left, also after a reload", async () => {
  const p = await column(), d = await p.details();
  d.view.topics.kept.add("paint/talks");
  d.view.save();
  const again = await p.details();
  assert.ok(again.view.topics.kept.has("paint/talks"));
  again.view.topics.kept.delete("paint/talks");
  again.view.save();
  assert.ok(!(await p.details()).view.topics.kept.has("paint/talks"));
});

test("a link in a chat opens in Details, and the column leaves it alone", async () => {
  const p = await column();
  globalThis.fake.files = { "/h/.config/gi/settings.json": JSON.stringify({ page: PAGE }) };
  assert.equal(await handleLink({ link: { raw: `${PAGE}/#bandroom:colour` } }), "handled");
  assert.deepEqual(globalThis.fake.commands.at(-1), ["tab.new", { name: "Details", mod: "view-details" }]);
  await step(p);
  assert.equal(shared()[lib.LINK].name, "bandroom:colour");
  p.now.linked = { name: "bandroom:colour", key: "bandroom:colour", state: "open", text: "", answer: "", until: 0 };
  const d = await p.details();
  await step(d);
  assert.equal(d.view.pick, COLOUR);
  assert.equal(shared()[lib.LINK], null);
});

test("a linked card that the column's reading doesn't have yet isn't called missing: Details' own reading decides", async () => {
  const p = await column(), d = await p.details(), exec = globalThis.fake.exec;
  let read;
  const wait = new Promise((go) => { read = go; });
  p.now.linked = { name: "bandroom:new", key: "bandroom:new", state: "open", text: "", answer: "", until: 0 };
  globalThis.fake.exec = async (cmd, args) => { if (args[0] === "projects-at-a-glance") await wait; return exec(cmd, args); };
  const following = d.view.follow({ name: "bandroom:new" }, d.cx);
  await following;
  assert.ok(d.view.wanted);
  p.view.data = { ...p.view.data };
  p.view.began = p.view.readAt = Date.now() + 1; // the column's, which began before the card was asked
  d.cx.tick();
  await new Promise((go) => setTimeout(go, 5));
  assert.ok(d.view.wanted, "still waited for");
  assert.equal(d.view.linked, null);
  read();
  await d.settle();
  assert.equal(d.view.wanted, null);
  assert.match(d.view.linked.words, /isn't in the list here/);
});

test("after an answer the next question opens; the last one leaves an empty page; the column shows which is open", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  const order = shared()[lib.OPEN].order, d = await p.details();
  p.ids();
  assert.equal(p.view.there.pick, COLOUR);
  const without = (gone) => { p.now.cards = { ...cards, items: cards.items.filter((i) => !gone.includes(`c:${i.id}`)) }; };
  without([COLOUR]);
  await new Promise((go) => setTimeout(go, 5)); // A reading is newer by its time
  p.view.refresh(p.cx);
  await p.settle();
  d.cx.tick();
  await step(d);
  const next = order.slice(order.indexOf(COLOUR) + 1).find((i) => i !== COLOUR);
  assert.equal(d.view.pick, next);
  p.ids();
  assert.equal(p.view.there.pick, next);
  d.view.open("b:t1001", d.cx);
  p.now.board = makeBoard(0);
  d.view.refresh(d.cx, true);
  await d.settle();
  await d.settle();
  assert.equal(d.view.pick, null, "a task that wasn't among them doesn't lead to a question");
});

// --- it reads nothing twice ---------------------------------------------------------------------------------------------------

test("Details takes the column's reading; it runs no presses and no room; without the column it reads by itself", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  globalThis.fake.ran.length = 0;
  const d = await p.details();
  d.cx.tick();
  await d.settle();
  assert.deepEqual(globalThis.fake.ran.filter(([, a]) => ["questions", "queue", "projects-at-a-glance", "messages", "board", "presses", "room"].includes(a[0])), []);
  assert.equal(d.cx.minute, undefined);
  delete globalThis.overviewCopies;
  d.view.readAt = 0;
  d.cx.tick();
  await d.settle();
  assert.ok(globalThis.fake.ran.some(([, a]) => a[0] === "projects-at-a-glance"));
  assert.ok(!globalThis.fake.ran.some(([, a]) => ["presses", "room"].includes(a[0])));
});

test("a reading of the column that began before an answer given here isn't taken", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  const d = await p.details();
  p.now.cards = { ...cards, items: cards.items.filter((i) => `c:${i.id}` !== COLOUR) };
  d.view.refresh(d.cx);
  await d.settle();
  assert.notEqual(d.view.pick, COLOUR);
  const { data } = d.view;
  d.cx.tick();
  assert.equal(d.view.data, data);
});

test("Details takes the column's phone page with its reading, so Copy link is there before it has read the settings itself", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  const d = await p.details();
  d.view.page = null; // A tab just opened: nothing read of its own
  d.view.taken = d.view.began = null;
  d.cx.tick();
  await d.settle();
  assert.ok(d.ids().includes("card-link"), `${d.ids()}`);
});

test("Details reloaded before Overview, at an install, takes the older copy's reading and doesn't throw", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  const d = await p.details();
  delete p.view.jobs; // A copy from before there were jobs
  d.view.taken = d.view.began = null;
  assert.doesNotThrow(() => d.cx.tick());
});

test("the panel is Overview's own files", () => {
  const here = new URL("..", import.meta.url).pathname;
  assert.equal(readFileSync(`${here}screens/view-details/base.js`, "utf8"), readFileSync(`${here}screens/task-list/main.js`, "utf8"));
});

test("every file the panel's files load is in the panel's own folder too: an installed copy has no other", () => {
  const dir = new URL("../screens/view-details/", import.meta.url), files = readdirSync(dir).filter((f) => f.endsWith(".js"));
  for (const f of files) for (const [, name] of readFileSync(new URL(f, dir), "utf8").matchAll(/^\s*(?:import|export)\b[^"']*["']\.\/([^"']+)["']/gm)) assert.ok(existsSync(new URL(name, dir)), `${f} loads ${name}`);
});

test("Details has Overview's Refresh at the top, and it reads again", async () => {
  const p = await column();
  p.click(`row-${COLOUR}`);
  const d = await p.details();
  assert.ok(d.ids().indexOf("refresh") >= 0 && d.ids().indexOf("refresh") < d.ids().indexOf("rows"), "above the card");
  globalThis.fake.ran = [];
  d.click("refresh");
  await d.settle();
  assert.ok(globalThis.fake.ran.some(([, a]) => a[0] === "projects-at-a-glance"));
});

test("a talk opened from a topic in Details has Back, to that topic", async () => {
  const p = await column();
  p.view.topics.show("paint", p.cx, "bandroom");
  const d = await p.details();
  const data = structuredClone(d.view.topics.data), paint = data.projects.flatMap((x) => x.topics).find((t) => t.name === "paint");
  paint.page ??= { next: "", waits: "", answers: [], came: [], since: null };
  paint.page.talk = [{ id: "s1", talk: "s1", text: "Which white?", at: new Date().toISOString(), state: "done", why: "", reply: "The warm one.", reply_at: new Date().toISOString(), needs: "" }];
  paint.page.read = 1234.5;
  d.view.topics.data = data;
  const went = [], list = d.view.topics.scroll, real = list.scroll_to_item;
  d.click("fold-talks"); // its line is in there
  d.text();
  list.scroll_to_item = (n) => went.push(n);
  d.view.topics.showTalk("s1", "bandroom", d.cx);
  assert.match(d.text(), /‹ [^\n]+[\s\S]*Which white\?[\s\S]*The warm one\./);
  await d.settle();
  assert.deepEqual(globalThis.fake.ran.map(([, a]) => a).filter((a) => a.includes("seen") && a.at(-1) === "talk:s1"), [["topic", "--until", "1234.5", "--", "seen", "talk:s1"]], "read up to the reading that was shown");
  d.click("topics-back");
  assert.equal(d.view.topics.open, "paint");
  list.scroll_to_item = real;
  assert.ok(went.at(-1) > 0, "the talk it was opened from is in sight again, not the top of the topic");
});

test("an issue's lines are read on the timer too, only while the tab is in front and with no press on its way", async () => {
  const p = await column();
  const d = await p.details();
  const topics = d.view.topics, ref = "github:example/garden#3";
  p.now["topic-items"] = { items: [], problems: [] };
  const reads = () => globalThis.fake.ran.filter(([, a]) => a[0] === "topic-items").length;
  const tick = async () => { d.view.tick(d.cx); await d.settle(); };
  topics.data = { projects: [{ name: "garden", topics: [{ name: "Beds", items: [] }], cards: [] }], loose: [], lines: [] };
  topics.open = "Beds";
  await tick();
  topics.data.projects[0].topics[0].items = [{ ref }]; // put on the topic while its page is open
  globalThis.fake.spaces = SPACES;
  await tick();
  assert.equal(reads(), 0, "not in front");
  globalThis.fake.spaces = AT_DETAILS;
  topics.pressed.set(ref, { busy: "Closing…" });
  await tick();
  assert.equal(reads(), 0, "a press is on its way");
  topics.pressed.delete(ref);
  await tick();
  assert.equal(reads(), 1);
});

test("an opened plan says which one it is, and when it was asked", async () => {
  cards.items.find((i) => i.kind === "plan").at = "2030-03-04T12:00:00Z"; // the last test of the file
  const p = await column();
  p.click(`row-${PLANNED}`);
  const d = await p.details();
  await step(d);
  assert.match(d.text(), /global-inbox:plan-49/);
  assert.match(d.text(), / · Mar 4, \d{1,2}:00 [AP]M$/m);
});

// --- jobs: a list under the word Jobs, and one job beside it ----------------------------------------------------------

const madeJob = (id, more = {}) => ({ id, name: id, group: "review", what: `What ${id} is for`, result: "", link: "", when: "0 18 * * 0", last: Date.now() / 1000 - 3600, status: "ok", error: "", ai: false, cost: null, press: [], next: null,
  before: [{ at: Date.now() / 1000 - 3600, line: `Newest of ${id}`, note: `notes/${id}`, failed: false }, { at: Date.now() / 1000 - 86400 * 7, line: `Older of ${id}`, note: "", failed: false }], ...more });
const JOBS = { vault: "made-up", server: { at: Date.now() / 1000, failed: false, list: [madeJob("speed-look"), madeJob("weekly-checkin"), madeJob("broken", { group: "do", status: "failed", error: "made up", before: [] })] }, macs: [] };
async function jobsColumn(options) {
  const p = await column(options);
  p.now.jobs = JOBS;
  p.view.jobs.read(p.cx, true);
  await step(p);
  p.click("w-jobs");
  await step(p);
  return p;
}

test("the word Jobs shows the list, and a job opens beside it; the reviews stand in their order, what failed on top", async () => {
  const p = await jobsColumn({ details: "column" });
  assert.deepEqual(p.ids().filter((id) => /^job-(?!list|rows)/.test(id)), ["job-broken", "job-weekly-checkin", "job-speed-look"]);
  assert.ok(p.text().includes("Newest of weekly-checkin"));
  p.click("job-weekly-checkin");
  await step(p);
  assert.equal(p.view.topics.open, "jobs:weekly-checkin");
  for (const words of ["What weekly-checkin is for", "Next", "no day set", "Older of weekly-checkin", "Open the note"]) assert.ok(p.text().includes(words), words);
  assert.ok(p.view.inputs.has("say:on:job:weekly-checkin"));
  assert.ok(!p.ids().includes("job-speed-look"), "narrow: the job takes the list's place");
  p.click("back");
  p.click("job-speed-look");
  await step(p);
  assert.equal(p.view.topics.open, "jobs:speed-look");
  p.click("w-topics");
  assert.equal(p.view.topics.open, null, "another word leaves it");
});

test("with details in the main pane a job opens in Details, and the list marks it", async () => {
  const p = await jobsColumn();
  p.click("job-weekly-checkin");
  await step(p);
  const d = await p.details();
  assert.equal(d.view.topics.open, "jobs:weekly-checkin");
  assert.ok(d.text().includes("What weekly-checkin is for"), d.text());
  assert.equal(p.view.topics.open, null);
  assert.ok(!p.text().includes("What weekly-checkin is for"), "only the list here");
});

/** The words inside one button, its number among them. */
const inside = (p, id) => { const words = (n) => (typeof n === "string" ? [n] : (n?.kids ?? []).flatMap(words)); return words(p.find(id)).join(" "); };

test("how many jobs failed stands in the word's own button, and is gone when none did", async () => {
  const p = await jobsColumn();
  assert.equal(inside(p, "w-jobs"), "Jobs 1");
  p.now.jobs = { ...JOBS, server: { ...JOBS.server, list: [madeJob("speed-look")] } };
  p.view.jobs.read(p.cx, true);
  await step(p);
  assert.equal(inside(p, "w-jobs"), "Jobs");
});

test("a job that goes while it is open says so, and the way back is the list", async () => {
  const p = await jobsColumn({ details: "column" });
  p.click("job-weekly-checkin");
  p.now.jobs = { ...JOBS, server: { ...JOBS.server, list: [madeJob("speed-look")] } };
  p.view.jobs.read(p.cx, true);
  await step(p);
  assert.ok(p.text().includes("That job isn't there any more."), p.text());
  p.click("back");
  assert.ok(p.ids().includes("job-speed-look"));
});

test("a talk opened from a job leads back to that job", async () => {
  const p = await jobsColumn({ details: "column" });
  const talk = { id: "tk1", talk: "tk1", at: new Date().toISOString(), text: "Why so late?", thing: { kind: "job", id: "weekly-checkin" } };
  p.view.topics.data = p.now["projects-at-a-glance"] = { ...topics, projects: topics.projects.map((x, i) => (i ? x : { ...x, quick: [talk] })) };
  p.now.linked = { kind: "talk", id: "tk1", key: "garden" };
  p.click("job-weekly-checkin");
  await p.view.follow({ name: "talk/tk1" }, p.cx);
  await step(p);
  assert.notEqual(p.view.word, "jobs");
  p.view.topics.back(p.cx);
  assert.deepEqual([p.view.word, p.view.topics.open], ["jobs", "jobs:weekly-checkin"]);
});

test("in the queue a press on a running job unfolds it, its page is one line further, and Open Jobs leads to the list", async () => {
  const p = await column({ details: "column" }, { views: [{ ...globalThis.viewRules.PLAIN, name: "Queue", what: "topic", group: "queue" }] });
  const AT = Date.now() / 1000;
  p.now.jobs = { ...JOBS, server: { ...JOBS.server, list: [madeJob("speed-look", { running: true, by: "you", since: AT - 5 }), madeJob("nightly", { when: "30 0 * * *", next: AT + 3600 })] } };
  p.view.jobs.read(p.cx, true);
  await step(p);
  p.click("view-0");
  await step(p);
  p.click("view-job:speed-look");
  await step(p);
  assert.notEqual(p.view.topics.open, "jobs:speed-look");
  p.click("page-job:speed-look");
  await step(p);
  assert.equal(p.view.topics.open, "jobs:speed-look");
  p.click("back");
  await step(p);
  p.click("fold-queue:clock");
  await step(p);
  p.click("clock-nightly");
  await step(p);
  assert.equal(p.view.topics.open, "jobs:nightly");
  p.click("back");
  await step(p);
  p.click("open-jobs");
  await step(p);
  assert.ok(p.ids().includes("job-nightly"), p.ids().join(" "));
});
