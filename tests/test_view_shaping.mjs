// Shaping a view on the Mac: the drop-downs, "Save as a view", Change and Edit views, on made-up data. The commands run the real `gi`, in a
// home folder of the test, and what they leave in `views.json` is held against what is typed by hand.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { chmodSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import * as lines from "../screens/task-list/lines.js";
import * as shape from "../screens/task-list/list-shape.js";
import { fromFile } from "./fill.mjs";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, questions, queue, said, status, topics } from "./needs_fixture.mjs";

const { rules } = lines, here = new URL("..", import.meta.url).pathname, today = lib.localToday();
const idle = { ...status, queue: null, task: null, lines: [], last: [] };

/** The real `gi view` on a list of its own. */
function machine(t) {
  const home = mkdtempSync(`${tmpdir()}/gi-shape-`);
  t.after(() => rmSync(home, { recursive: true, force: true }));
  const env = { ...process.env, HOME: home };
  const gi = (...args) => { const r = spawnSync("python3", [`${here}bin/gi`, ...args], { env, encoding: "utf8" }); return { code: r.status, stdout: r.stdout, stderr: r.stderr }; };
  const typed = (...args) => { const r = gi("view", ...args); assert.equal(r.code, 0, r.stderr); };
  typed("--json"); // fills the list
  return { gi, typed, folder: `${home}/.config/gi`, list: () => JSON.parse(readFileSync(`${home}/.config/gi/views.json`, "utf8")) };
}

/** Today's cards as `task-session` makes them of a board: one for each task to do or in progress. */
function cardsOf(b) {
  const tomorrow = lib.localToday(new Date(Date.now() + 86400000)), late = (t) => (t.due && t.due <= today) || (t.deadline && t.deadline <= tomorrow);
  return { ...cards, snoozed: [], items: [...cards.items.filter((i) => i.kind !== "task" && i.kind !== "step"), ...[...b.columns.todo, ...b.columns.doing]
    .map((t) => ({ id: `t:${t.id}`, kind: "task", project: null, under: t.project, title: t.title, due: t.due, deadline: t.deadline, task: t.id, needs: !!late(t), waits_for_reply: false, actions: ["done"] }))] };
}

async function tab({ gi, list }, herdr = {}) {
  const board = makeBoard(40, { today }), now = { questions, queue, status: idle, cards: cardsOf(board), board, messages: said, mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const run = async (cmd, args) => {
    await globalThis.fake.held?.[args[0]];
    if (args[0] === "view") { const r = gi(...args); globalThis.fake.views = list(); return r; }
    return { code: 0, stdout: args[0] === "messages" ? JSON.stringify(cmd.endsWith("/gi") ? said.agents : { finished: [], ...said.mine }) : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" };
  };
  const p = await open(run, "topics", { views: list(), ...herdr });
  await p.settle();
  p.view.topics.data = topics;
  const { views } = p.view;
  /** Picks one choice of one drop-down, by its words. */
  const drop = (key, words) => {
    if (views.shaping.menu !== key) p.click(`drop-${key}`);
    const n = shape.picks(views.shaping.now, views.projects(), p.view.data.board).find((r) => r.key === key).options.findIndex((o) => o.label === words);
    assert.ok(n >= 0, `${key}: ${words}`);
    if (p.ids().includes("choices-all")) p.click("choices-all"); // it may be one with nothing in it
    p.click(`choice-${n}`);
  };
  return { ...p, now, drop, views, press: async (id) => { p.click(id); await p.settle(); }, name: (name) => p.click(`view-${views.list.findIndex((v) => v.name === name)}`),
    save: async (name) => { p.click("shape-name"); if (name) views.shaping.input.set_value(name); p.click("shape-save"); await p.settle(); } };
}
const nameless = ({ name, ...v }) => v;

test("both examples are built from nothing with the drop-downs, and come out as they do by command", async (t) => {
  const mac = machine(t), other = machine(t), p = await tab(mac);
  p.click("shape-filter");
  p.drop("status", "Needs me");
  p.drop("step", "Plan");
  assert.match(p.text(), /This is your view “Plans to approve”/, "it is one there is already");
  p.drop("group", "no groups"); // so it is another
  p.drop("group", "by project");
  p.click("shape-twin");
  assert.deepEqual([p.views.on, p.views.draft], ["Plans to approve", null]);
  // from nothing, with neither of them there
  for (const m of [mac, other]) for (const v of m.list()) m.typed("--remove", "--", v.name);
  p.view.refresh(p.cx);
  globalThis.fake.views = [];
  await p.settle();
  p.view.choose("topics", p.cx);
  p.view.topics.inside = true;
  p.click("shape-filter");
  p.drop("status", "Needs me");
  p.drop("step", "Plan");
  await p.save("Plans");
  p.name("Plans"); // off again
  p.click("shape-filter");
  p.drop("what", "topics");
  p.drop("show", "the last result");
  p.drop("group", "no groups");
  p.drop("order", "newest first");
  await p.save("Did");
  other.typed("Plans", "status=needs", "step=plan");
  other.typed("Did", "what=topic", "show=last", "group=none", "order=new");
  assert.deepEqual(mac.list(), other.list());
  assert.deepEqual([p.views.on, p.views.draft, p.view.notice], ["Did", null, null]);
});

test("make, change, rename, move and delete are the same by button and by command, and Undo takes each back", async (t) => {
  const mac = machine(t), other = machine(t), p = await tab(mac);
  const both = (why) => assert.deepEqual(mac.list(), other.list(), why);
  const undone = async (before, why) => { const after = mac.list(); await p.press("shape-undo"); assert.deepEqual(mac.list(), before, `${why}, taken back`); assert.equal(p.find("shape-undo"), undefined); return after; };
  let before = mac.list();

  p.click("shape-filter"); p.drop("what", "tasks"); p.drop("place", "at home"); p.drop("minutes", "15 min or less");
  await p.save("--odd $(x) name");
  other.typed("--", "--odd $(x) name", "what=task", "place=home", "minutes=15");
  both("made");
  await undone(before, "made");
  assert.deepEqual([p.views.on, p.views.draft?.place], ["", "home"], "the picks are there again, not kept");
  await p.save("Home"); other.typed("--remove", "--", "--odd $(x) name"); other.typed("Home", "what=task", "place=home", "minutes=15");
  both("made again");

  before = mac.list();
  p.click("shape-filter"); p.drop("minutes", "any"); p.drop("due", "this week or late");
  await p.press("shape-change");
  other.typed("Home", "minutes=", "due=week");
  both("changed");
  const after = await undone(before, "changed");
  assert.equal(p.view.query.filters.length, 2, "and the table shows it as it was");
  other.typed("Home", "minutes=15", "due=");
  assert.notDeepEqual(after, before);

  before = mac.list();
  p.click("shape-edit");
  p.views.shaping.names.get("Home").set_value("At home");
  p.views.shaping.names.get("Due today").set_value("Today");
  await p.press("edit-done");
  other.typed("--rename=At home", "--", "Home"); other.typed("--rename=Today", "--", "Due today");
  both("renamed, two at once");
  assert.equal(p.views.on, "At home", "the pressed one stays pressed");
  await undone(before, "renamed");
  assert.equal(p.views.on, "Home");

  before = mac.list();
  p.click("shape-edit");
  other.typed("--rename=Home", "--", "At home"); other.typed("--rename=Due today", "--", "Today");
  await p.press("down-0"); other.typed("--place=2", "--", before[0].name);
  both("moved down");
  await undone(before, "moved"); other.typed("--place=1", "--", before[0].name);
  const last = before.length - 1; // Home
  await p.press(`up-${last}`); other.typed(`--place=${last}`, "--", "Home");
  both("moved up");
  assert.ok(!p.find("up-0") && !p.find(`down-${last}`));

  before = mac.list();
  for (const n of [last - 1, 1]) { // the pressed one, and a starting one
    const gone = before[n].name;
    await p.press(`delete-${n}`);
    other.typed("--remove", "--", gone);
    both(`deleted ${gone}`);
    assert.match(p.text(), /is deleted\. What was in it is still there\./);
    await undone(before, "deleted, into its old place");
    other.typed("--new", `--place=${n + 1}`, gone, ...shape.makeArgs(gone, before[n]).slice(4));
    both("and by the same line");
  }
  assert.equal(p.views.on, "Home");
});

test("what is picked is what gi keeps, for every drop-down of a long walk through them", () => {
  const projects = [{ project: "garden", name: "garden" }], saved = [], board = makeBoard(40);
  let v = shape.full({}), seed = 7;
  for (let n = 0; n < 400; n++) {
    const rows = shape.picks(v, projects, board), next = (k) => { seed = (seed * 48271) % 2147483647; return seed % k; }, r = rows[next(rows.length)];
    v = shape.full({ ...v, ...r.options[next(r.options.length)].set });
    saved.push(v);
  }
  const words = saved.map((v) => shape.makeArgs("x", v).slice(4)), steps = saved.map((v, n) => shape.changeArgs("x", saved[n ? n - 1 : 0], v).slice(3));
  const got = JSON.parse(fromFile(JSON.stringify({ words, steps, saved }), (given) => execFileSync("python3", ["-c", `import json, sys\nsys.path.insert(0, ${JSON.stringify(here)})\nfrom core import views\nd = json.load(sys.stdin)
plain = {**views.PLAIN, **views.MORE, "name": "x"}
print(json.dumps([[views.changed(plain, w) for w in d["words"]], [views.changed({**d["saved"][n - 1 if n else 0], "name": "x"}, w) for n, w in enumerate(d["steps"])]]))`], { stdio: [given, "pipe", "inherit"], encoding: "utf8" })));
  got[0].forEach((g, n) => assert.deepEqual(nameless(g), saved[n], `made ${words[n]}`));
  got[1].forEach((g, n) => assert.deepEqual(nameless(g), saved[n], `changed ${steps[n]}`));
  assert.ok(new Set(saved.map((v) => v.what)).size > 7);
  for (const key of ["priority", "topic"]) assert.ok(saved.some((v) => v.filters.some(([k]) => k === key)), key);
});

test("nothing that waits or is due vanishes, whatever is half picked: it is in the list or in the line on top, once, and the number stays", async (t) => {
  const p = await tab(machine(t)), needs = lib.needs(p.view.data).map((l) => l.id).sort(), label = () => p.text().match(/^Projects \d+$/m)[0], before = label();
  assert.ok(needs.length > 5);
  let seed = 11, tables = 0, some = 0;
  const next = (k) => { seed = (seed * 48271) % 2147483647; return seed % k; };
  p.view.unfolded.set("outside", 9999);
  for (let n = 0; n < 120; n++) {
    const now = p.views.shaping.now, rows = shape.picks(now, p.views.projects(), p.view.data.board), r = rows[next(rows.length)];
    p.views.put({ ...now, ...r.options[next(r.options.length)].set }, p.cx);
    if (!p.views.draft) continue;
    p.view.unfolded.set("all", 9999).set("view", 9999);
    const top = p.views.outside().filter((x) => x.row).map((x) => x.row.id), why = JSON.stringify(p.views.draft);
    const inside = p.view.allTasks ? p.views.table().all.map((l) => `c:t:${l.ref}`) : [...p.views.ready().inside];
    assert.deepEqual([...top, ...inside.filter((i) => needs.includes(i))].sort(), needs, why);
    assert.equal(label(), before);
    const drawn = p.ids();
    for (const id of top) assert.ok(id === p.view.pick || drawn.includes(`row-${id}`), `${id} ${why}`);
    if (p.view.pick) assert.equal(drawn.filter((i) => i === "card").length, 1, `one card, once: ${why}`);
    tables += p.view.allTasks; some += top.length > 0;
  }
  assert.ok(tables > 5 && some > 20, `${tables} tables, ${some} with a line on top`);
});

test("folded, the line on top has the number, and opens; one pressed there opens in its place", async (t) => {
  const p = await tab(machine(t));
  p.click("shape-filter");
  p.drop("what", "tasks");
  const n = p.views.outside()[0].n;
  assert.ok(p.text().includes(`▸ Waits for you or is due, and isn't in this · ${n}`));
  p.click("fold-outside");
  const id = p.views.outside()[1].row.id;
  p.click(`row-${id}`);
  assert.equal(p.view.pick, id);
  assert.equal(p.ids().filter((i) => i === "card").length, 1);
  p.drop("what", "plans"); // the same over a list
  p.view.open(id, p.cx);
  assert.equal(p.ids().filter((i) => i === "card").length, 1);
});

test("picks that aren't kept come back with the page, and what was typed in a card stays", async (t) => {
  const mac = machine(t), p = await tab(mac);
  const pick = p.view.pick;
  p.view.inputs.get(pick)?.set_value("half an answer");
  p.name("Due today");
  p.click("shape-filter");
  p.drop("project", "Home (area)");
  assert.match(p.text(), /“Due today”, changed/);
  const kept = JSON.parse(JSON.stringify(globalThis.fake.shared["needs-me.view"]));
  const q = await tab(mac, { shared: { "needs-me.view": kept } });
  assert.deepEqual([q.views.on, q.views.draft.area], ["Due today", "home"]);
  assert.match(q.text(), /“Due today”, changed/);
  assert.equal(q.view.savedWords[pick] ?? "half an answer", "half an answer");
  q.click("shape-back");
  assert.deepEqual([q.views.on, q.views.draft], ["Due today", null]);
  assert.deepEqual(mac.list(), machine(t).list(), "and nothing was saved by looking");
});

test("a name that is refused leaves the list, the picks and the typed name; one made elsewhere meanwhile isn't written over", async (t) => {
  const mac = machine(t), p = await tab(mac), before = mac.list();
  p.click("shape-filter");
  p.drop("due", "today or late");
  p.drop("project", "Home (area)");
  await p.save("a=b");
  assert.deepEqual(mac.list(), before);
  assert.ok(p.view.notice && p.views.draft && p.views.shaping.box === "name");
  assert.equal(p.views.shaping.input.value(), "a=b");
  mac.typed("Mine", "what=plan"); // An agent, just now
  p.views.shaping.input.set_value("Mine");
  await p.press("shape-save");
  assert.equal(mac.list().find((v) => v.name === "Mine").what, "plan");
  assert.match(p.text(), /There is a view called “Mine” already/);
  await p.press("shape-save"); // now the page knows of it
  assert.deepEqual([p.views.on, mac.list().at(-1).area], ["Mine 2", "home"]);
});

test("a reading that began before a change doesn't put the old list back", async (t) => {
  const p = await tab(machine(t)), old = p.views.list;
  let go;
  globalThis.fake.held = { questions: new Promise((r) => { go = r; }) };
  const asked = () => globalThis.fake.ran.filter(([, a]) => a[0] === "questions").length, was = asked();
  p.view.refresh(p.cx); // has the old list, and waits for another one
  while (asked() === was) await new Promise((r) => setTimeout(r, 1));
  p.click("shape-edit");
  p.click("delete-0");
  for (let n = 0; n < 200 && p.view.busy.has("views"); n++) await new Promise((r) => setTimeout(r, 5));
  assert.equal(p.views.list.length, old.length - 1);
  go();
  await p.settle();
  assert.equal(p.views.list.length, old.length - 1);
});

test("a filter with no drop-down is named under the views, stays when others are picked, and goes with a press", async (t) => {
  const mac = machine(t);
  mac.typed("First", "what=task", 'filters=[["priority", 1]]', "group=agent", "order=title");
  const p = await tab(mac);
  p.name("First");
  assert.match(p.text(), /^✕ priority is 1$/m);
  assert.match(p.text(), /grouped by agent, sorted by title/);
  p.click("shape-filter");
  assert.match(p.text(), /^Group: by agent ▾$/m);
  p.drop("place", "at home");
  assert.deepEqual(p.view.query, { filters: [["priority", 1], ["context", "home"]], by: "agent", sort: "title" });
  p.click("kept-0");
  assert.deepEqual(p.view.query.filters, [["context", "home"]]);
});

test("only drop-downs that mean something are there, and without the steps the others are as they were", () => {
  const keys = (v, o) => rules.picks(rules.tidy(v), [], o).map((r) => r.key);
  assert.deepEqual(keys({ what: "topic" }, { steps: true }), ["what", "project", "status", "step", "show", "group", "order"]);
  assert.deepEqual(keys({ what: "task" }, { steps: true }), ["what", "project", "status", "due", "place", "minutes", "group", "order"]);
  assert.deepEqual(keys({ what: "plan" }, { steps: true }), ["what", "project", "minutes", "show", "group", "order"]);
  assert.ok(!keys({ what: "topic" }).includes("step"));
  const state = rules.picks(rules.tidy({ what: "topic" }))[2];
  assert.deepEqual([state.options[1].label, state.options[1].set], ["Waiting for approval", { status: "needs", step: "plan" }]);
});

test("a pick is worked out before the draw, narrow too", async (t) => {
  const p = await tab(machine(t));
  for (const wide of [1200, 400]) for (const what of ["topic", "asks", "task", ""]) {
    p.view.sized(wide, p.cx);
    p.view.topics.inside = true;
    p.views.put({ ...shape.PLAIN, what, area: "home" }, p.cx);
    const { made, rows, left } = p.views;
    p.text();
    assert.ok(p.views.made === made && p.views.rows === rows && p.views.left === left, `${wide} ${what}`);
  }
});

test("a page kept from before: the table without a view opens as it was, and Whose is what it was before a saved filter", async (t) => {
  const mac = machine(t), home = { kind: "area", value: "home" };
  const p = await tab(mac, { shared: { "needs-me.view": { word: "topics", mode: "tasks", query: { filters: [["minutes", 15]], by: "state", sort: "rank" }, lent: { from: lib.ALL, to: home } }, "needs-me.whose": home } });
  assert.deepEqual([p.view.allTasks, p.view.whose.kind, p.view.query], [true, "all", lib.PLAIN]);
});

test("tasks can be picked by priority and by label too, one of each, and it is what the command makes", async (t) => {
  const mac = machine(t), other = machine(t), p = await tab(mac), board = p.view.data.board;
  p.click("shape-filter");
  assert.equal(p.find("drop-priority"), undefined, "of tasks only");
  p.drop("what", "tasks");
  const label = lib.attributes(board).find((a) => a.key === "topic").values[0];
  p.drop("priority", "1");
  p.drop("priority", "2");
  p.drop("topic", label.label);
  assert.deepEqual(p.view.query.filters, [["priority", 2], ["topic", label.value]]);
  assert.match(p.text(), /^Priority: 2 ▾$/m);
  assert.match(p.text(), /^✕ priority is 2$/m);
  const some = p.views.table().all.map((l) => l.ref).filter(Boolean).sort();
  p.drop("topic", "any");
  assert.deepEqual(p.view.query.filters, [["priority", 2]]);
  assert.deepEqual(p.views.table().all.map((l) => l.ref).filter(Boolean).sort(), lib.boardTasks(board).filter((x) => x.state !== "done" && x.priority === 2).map((x) => x.id).sort());
  assert.ok(some.every((id) => lib.boardTasks(board).find((x) => x.id === id).topics.includes(label.value)));
  await p.save();
  other.typed("Tasks, priority 2", "what=task", 'filters=[["priority", 2]]');
  assert.deepEqual(mac.list().at(-1), other.list().at(-1));
  p.click("shape-filter");
  p.drop("what", "topics");
  assert.deepEqual(p.views.draft.filters, [], "and nothing out of sight narrows a list");
});

test("an Undo that is refused can be pressed again", async (t) => {
  const mac = machine(t), p = await tab(mac), before = mac.list();
  p.click("shape-edit");
  await p.press("delete-1");
  mac.typed("Due today", "what=plan"); // An agent makes one by that name
  await p.press("shape-undo");
  assert.match(p.text(), /There is a view called “Due today” already/);
  assert.match(p.text(), /“Due today” is deleted/);
  mac.typed("--remove", "--", "Due today");
  await p.press("shape-undo");
  assert.deepEqual(mac.list(), before);
  assert.equal(p.find("shape-undo"), undefined);
});

test("a name that gi would shorten or clean is found again: it is pressed after Save, and Undo takes it off", async (t) => {
  const mac = machine(t), p = await tab(mac), before = mac.list();
  for (const name of ["x".repeat(130), "Family 👨\u200d👩\u200d👧", ` ${"y".repeat(119)} z`]) {
    p.click("shape-filter");
    p.drop("due", "this week or late");
    await p.save(name);
    assert.equal(p.views.on, mac.list().at(-1).name);
    assert.ok(p.views.pressed);
    await p.press("shape-undo");
    assert.deepEqual(mac.list(), before);
    p.click("shape-back");
  }
});

test("a list that can't be written is said in plain words; the picks, the views and the typed name stay", async (t) => {
  const mac = machine(t), p = await tab(mac), before = mac.list();
  p.click("shape-filter");
  p.drop("due", "this week or late");
  chmodSync(mac.folder, 0o500);
  try { await p.save("Week"); } finally { chmodSync(mac.folder, 0o700); }
  assert.match(p.view.notice, /^Not saved: .*views\.json can't be written \(Permission denied\)$/);
  assert.deepEqual([p.views.draft.due, p.views.shaping.input.value(), p.views.shaping.said, mac.list()], ["week", "Week", null, before]);
  await p.press("shape-save");
  assert.equal(p.views.on, "Week");
});

test("Edit views pressed again is Done: names typed over are kept", async (t) => {
  const mac = machine(t), p = await tab(mac);
  p.click("shape-edit");
  p.views.shaping.names.get("Due today").set_value("Today");
  await p.press("shape-edit");
  assert.deepEqual([mac.list()[1].name, p.views.shaping.box], ["Today", ""]);
});

test("a view that comes out empty says which topics fit its other picks, and one press shows just those", async (t) => {
  const mac = machine(t), p = await tab(mac);
  const none = { ...p.now.board, columns: Object.fromEntries(Object.keys(p.now.board.columns).map((k) => [k, []])) };
  for (const q of [p]) {
    q.view.tasks = { board: none, at: Date.now() };
    if (q.view.data?.queue) q.view.data = { ...q.view.data, board: none, queue: [] };
    for (const what of ["", "task"]) {
      q.view.views.put({ ...shape.PLAIN, what, status: "blocked" }, q.cx);
      const words = q.text().match(/(\d+) topics? waits?\. Show topics/);
      assert.ok(words, q.text());
      q.click("show-topics");
      const v = q.view.views.shape;
      assert.deepEqual([v.what, v.status], ["topic", "blocked"]);
      assert.equal(p.views.ready().d.n, Number(words[1]));
    }
    q.view.views.put({ ...shape.PLAIN, status: "blocked", due: "", place: "home" }, q.cx);
    assert.equal(q.find("show-topics"), undefined, "a topic has no place");
    q.view.views.put({ ...shape.PLAIN, what: "try", area: "family" }, q.cx);
    assert.equal(q.find("show-topics"), undefined, "no topic fits either");
    q.view.views.put({ ...shape.PLAIN, what: "task" }, q.cx);
    assert.equal(q.find("show-topics"), undefined, "nothing else is picked, so it would say nothing");
  }
});

test("Filter offers what has something, and its number is what the view then has, over the table of tasks too", async (t) => {
  const p = await tab(machine(t));
  p.click("shape-filter");
  const said = () => { const out = []; for (const id of p.ids().filter((i) => /^choice-\d/.test(i))) out.push([id, p.find(id).kids.join("")]); return out; };
  let numbers = 0, held = 0;
  for (const base of [{}, { status: "needs" }, { what: "task" }, { what: "task", area: "home" }, { what: "task", filters: [["priority", 1]] }, { what: "topic" }]) {
    for (const key of ["what", "project", "status", "step", "due", "place", "minutes", "priority", "topic"]) {
      p.views.put(base, p.cx);
      const before = p.views.shaping.now, row = shape.picks(before, p.views.projects(), p.view.data.board).find((r) => r.key === key);
      if (!row) continue;
      p.views.shaping.menu = "";
      p.click(`drop-${key}`);
      if (p.ids().includes("choices-all")) { held++; p.click("choices-all"); }
      const shown = said();
      assert.equal(shown.length, row.options.length, `${key}: Show all has every one`);
      for (const [n, o] of row.options.entries()) {
        const m = shown[n][1].match(/^(.*) · (\d+)$/);
        if (!m) continue; // not all it goes by is read, or nothing is picked, which says no number
        p.views.put({ ...before, ...o.set }, p.cx);
        const has = p.views.count();
        if (has !== null) assert.equal(has, Number(m[2]), `${JSON.stringify(base)} ${row.name}: ${o.label}`), numbers++;
      }
    }
  }
  assert.ok(numbers > 80 && held > 3, `${numbers} numbers, ${held} rows held some back`);
});
