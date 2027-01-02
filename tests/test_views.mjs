// Views: the words `gi view` takes against the screens' rules, and All projects with and without a view
// pressed, on made-up data. What `gi view` itself does is in test_gi.py.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import * as lines from "../screens/task-list/lines.js";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, questions, queue, said, status, topics } from "./needs_fixture.mjs";

const { rules } = lines, here = new URL("..", import.meta.url).pathname;
const python = (code, input = "null") => JSON.parse(execFileSync("python3", ["-c", `import json, sys\nsys.path.insert(0, ${JSON.stringify(here)})\nfrom core import views\nd = json.load(sys.stdin)\n${code}`], { input, encoding: "utf8" }));
const START = python(`print(json.dumps(views.first([]) + [views.whole({"name": name, **fields}) for name, fields in views.RETIRED]))`); // the taken-out one is still a view somebody may have
const START_NAMES = START.map((v) => v.name);
const own = (name, more) => ({ ...rules.PLAIN, name, agent: null, filters: [], ...more });
const today = lib.localToday(), idle = { ...status, queue: null, task: null, lines: [], last: [] };

// what is due by the clock of the test: the made-up cards have dates of their own
const board = () => {
  const b = makeBoard(40, { today });
  b.columns.waiting[0].due = "2000-01-01"; // one that waits isn't due, whatever its date
  b.columns.todo[0].asleep = Date.now() + 9e6;
  b.columns.todo[1].step = true;
  return b;
};
/** Today's cards as `task-session` makes them of a board: one for each task to do or in progress, by its rule for "needs the user". */
const cardsOf = (b, more = []) => {
  const tomorrow = lib.localToday(new Date(Date.now() + 86400000)), late = (t) => (t.due && t.due <= today) || (t.deadline && t.deadline <= tomorrow);
  const tasks = [...b.columns.todo, ...b.columns.doing], asleep = (t) => (t.asleep ?? 0) > Date.now();
  return { ...cards, items: [...cards.items.filter((i) => i.kind !== "task" && i.kind !== "step"), ...more,
    ...tasks.filter((t) => !asleep(t)).map((t) => ({ id: `t:${t.id}`, kind: t.step ? "step" : "task", project: null, under: t.project, title: t.title, due: t.due, deadline: t.deadline, task: t.id, needs: !!(late(t) || t.step || t.request), waits_for_reply: false, actions: ["done"] }))],
    snoozed: [...cards.snoozed.filter((x) => x.kind !== "task"), ...tasks.filter(asleep).map((t) => ({ id: `t:${t.id}`, kind: "task", project: null, title: t.title, until: t.asleep }))] };
};
const window_ = { address: "a1", state: "live", status: "blocked", name: "A session", labels: { project: "garden" } };

async function tab({ word = "topics", views = START, herdr = {}, ...lists } = {}) {
  const b = lists.board ?? board();
  const now = { questions, queue, status: idle, cards: cardsOf(b), board: b, messages: said, mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics, jobs: { server: null, macs: [] }, ...lists };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" ? JSON.stringify(cmd.endsWith("/gi") ? now.messages.agents : { finished: [], ...now.messages.mine }) : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" }), word, { views, terminals: [window_], ...herdr });
  await p.settle();
  p.view.topics.data = now["projects-at-a-glance"];
  return { ...p, now, press: (name) => p.click(`view-${views.findIndex((v) => v.name === name)}`), lit: (id) => p.find(id).border === "accent",
    rows: () => { const l = p.find("rows"); const out = []; const walk = (n) => { if (n?.id_ === "card") return out.push(p.view.pick); if (/^row-|^view-/.test(n?.id_ ?? "")) out.push(n.id_.replace(/^(row|view)-/, "")); for (const k of n?.kids ?? []) walk(k); }; walk(l); return out; },
    ran: () => globalThis.fake.ran.map(([, a]) => a).filter(([name]) => !(name in now)) };
}
const all = (p) => { for (const k of ["all", "view", "rest", "back:rest", "waiting", "due"]) p.view.unfolded.set(k, 9999); for (const g of lib.oneList(p.view.data, { open: p.view.unfolded }).groups) if (g.more) p.view.unfolded.set(g.more, 9999); return p.rows(); };
const needIds = (p) => lib.needs(p.view.data).map((l) => l.id).sort();
const listed = (p) => { const { d, byId } = p.view.views.ready(); return d.rows.filter((r) => r.id).map((r) => byId.get(r.id)); };
const picks = (p) => listed(p).map((x) => x.pick).sort();

test("what `gi view` takes is what the screens know, for every kind, state and step", () => {
  const kinds = rules.WHATS.map(([k]) => k), combos = kinds.flatMap((what) => ["", ...Object.keys(rules.STATUS)].flatMap((s) => ["", "plan", "build"].map((step) => [what, s, step])));
  const theirs = python("print(json.dumps([views.WHATS, list(views.PLAIN), views.AREAS, views.ACTIVE, [views.may(*c) for c in d]]))", JSON.stringify(combos));
  assert.deepEqual(theirs.slice(0, 4), [kinds, Object.keys(rules.PLAIN), rules.AREAS, rules.ACTIVE]);
  combos.forEach(([what, s, step], n) => {
    const may = rules.allowed(what, { status: s, step });
    for (const key of ["status", "step", "due", "place", "show", "group", "order"]) {
      const had = theirs[4][n][key].filter((w) => !(what === "task" && ["title", "project", "state", "area", "topic", "priority", "minutes", "deadline", "agent"].includes(w) && !may[key].includes(w))); // the table's own columns
      assert.deepEqual(had, may[key], `${what} ${s} ${step}: ${key}`);
    }
  });
});

test("what `gi view` saves the screen shows unchanged", () => {
  const saved = python(`print(json.dumps([views.changed({**views.PLAIN, **views.MORE, "name": "x"}, w) for w in d]))`,
    JSON.stringify([[], ["what=topic"], ["what=project"], ["minutes=25"], ["status=needs", "step=plan"], ["what=asks", "show=last"], ["what=result"], ["due=week", "place=home", "area=home"], ["project=project:garden", "group=date"]]));
  for (const { name, agent, filters, ...v } of [...saved, ...START]) assert.deepEqual(rules.tidy(v), v);
  assert.equal(saved.at(-1).project, "garden");
});

test("the names of the starting views are in the list that fills the file, and in no other code", () => {
  const code = ["bin/gi", "bin/task-session", "core/view.js", "screens/task-list/lib.js", "screens/task-list/lines.js", "screens/task-list/list-shape.js", "screens/task-list/list-shaping.js", "screens/task-list/list-views.js", "screens/task-list/move.js", "screens/task-list/main.js", "screens/task-list/topics.js",
    ...readdirSync(`${here}commands`).filter((f) => f.endsWith(".py")).map((f) => `commands/${f}`)];
  for (const f of code) {
    const text = readFileSync(`${here}${f}`, "utf8").replace(/VIEW_HELP = f"""[\s\S]*?"""/, "");
    for (const name of START_NAMES) assert.ok(!text.includes(name), `${name} in ${f}`);
  }
});

test("Plans to approve has every plan the number counts and nothing else, by id", async () => {
  const wait = (id, more) => ({ id: `w:${id}`, kind: "waits", title: id, text: id, project: null, under: "garden", needs: true, waits_for_reply: false, topic: id, note: "n", at: null, actions: [], ...more });
  const b = board(), p = await tab({ board: b, cards: cardsOf(b, [wait("no-card"), wait("unread", { took: "x" })]) });
  p.press("Plans to approve");
  const counted = lib.needs(p.view.data).filter((l) => l.kind === "plan" || l.id === "c:w:no-card").map((l) => l.id).sort();
  assert.equal(counted.length, 2);
  assert.deepEqual(picks(p), counted);
  assert.match(p.text(), /waiting for your approval.* · 2$/m);
});

test("What everything did has every topic once, newest first, each with the words its own page shows last", async () => {
  const data = JSON.parse(JSON.stringify(topics)), every = data.projects.flatMap((x) => x.topics);
  every.forEach((t, n) => { t.page = { since: 1, read: 1, new: 0, answers: [], came: n % 4 === 3 ? [] : [{ id: `a${n}`, kind: "report", text: `First of ${n}`, at: "2026-12-01T00:00:00Z", by: "x" }, { id: `b${n}`, kind: "reply", text: `Last of ${n}`, at: new Date(Date.parse("2026-12-02T00:00:00Z") + ((n * 7) % 11) * 3600000).toISOString(), by: "x" }] }; });
  const p = await tab({ "projects-at-a-glance": data });
  p.press("What everything did");
  const got = listed(p);
  assert.deepEqual(got.map((x) => x.id).sort(), every.map((t) => `topic:${t.id}`).sort());
  const times = got.map((x) => Date.parse(x.at) || 0);
  assert.deepEqual(times, [...times].sort((a, b) => b - a));
  for (const x of got) {
    const t = every.find((t) => `topic:${t.id}` === x.id), row = p.find(`view-${x.id}`), words = JSON.stringify(row, (k, v) => (k === "click" ? undefined : v));
    assert.ok(words.includes(t.page.came.length ? t.page.came.at(-1).text : "Nothing came out yet"), t.name);
  }
  p.click(`view-topic:id-paint`); // A press opens its page
  assert.deepEqual([p.view.topics.open, p.view.topics.proj], ["paint", "bandroom"]);
  p.click("project-all");
  assert.equal(p.view.views.on, "What everything did", "and All projects gives the view back");
});

test("Waiting on me and Due today together are exactly the number, which no view changes", async () => {
  // An agent asks about a Todoist task that is due: one thing, the question
  const b = board(), due = b.columns.todo.find((t) => t.due === today && !t.asleep && !t.step), q = { ...queue[0], id: "t77", attrs: { ...queue[0].attrs, ref: due.id } };
  const c = cardsOf(b), other = c.items.find((i) => i.kind === "task" && i.needs && i.task !== due.id);
  Object.assign(other, { needs: false, waits_for_reply: true }); // discussed: in its own line under the list, and in no view
  const p = await tab({ board: b, cards: c, queue: [...queue, q], questions: [...questions, { ...questions[0], id: "q-due", number: 9, task: "t77" }] });
  const n = needIds(p), label = () => p.text().match(/^Projects \d+$/m)[0];
  assert.ok(n.includes("w:a1") && n.includes("q:q-due") && !n.includes(`c:t:${due.id}`));
  const before = label();
  assert.equal(before, `Projects ${n.length}`);
  const both = [];
  for (const name of ["Waiting on me", "Due today"]) { p.press(name); both.push(...picks(p)); assert.equal(label(), before); }
  assert.deepEqual([...new Set(both)].sort(), n);
  assert.ok(picks(p).includes("q:q-due"), "the question has the task's date");
  assert.ok(!both.includes(`b:${b.columns.waiting[0].id}`) && !both.some((i) => i.endsWith(other.task)));
});

test("with no view pressed, everything the pair showed is there, once", async () => {
  const p = await tab(), rows = all(p), refs = (list) => list.map((i) => i.replace(/^(c:t|b|t):/, "")).sort();
  const queued = new Map(p.view.data.queue.map((t) => [t.id, t.attrs?.ref ?? t.id]));
  const need = needIds(p), asked = new Set(p.view.data.questions.map((q) => q.task));
  const tasks = lib.taskGroups(p.view.data).flatMap((g) => g.rows.map((l) => l.id)).filter((i) => !asked.has(i.slice(2)));
  const asleep = p.view.data.cards.snoozed.filter((x) => x.kind === "task").map((x) => x.id.slice(2)); // under Put off
  assert.equal(new Set(rows).size, rows.length, "once by line");
  for (const id of need) assert.ok(rows.includes(id), id);
  const shown = refs(rows.filter((i) => /^(c:t|b|t):/.test(i)));
  assert.equal(new Set(shown).size, shown.length, "once by task");
  assert.deepEqual(shown.map((i) => queued.get(i) ?? i).sort(), refs(tasks).filter((i) => !asleep.includes(i)).map((i) => queued.get(i) ?? i).sort());
  const text = p.text(), at = (w) => text.search(w);
  assert.ok(at(/^▾ Due · /m) >= 0 && at(/^▾ Due · /m) < at(/^▾ All other tasks · /m) && at(/^▾ All other tasks · /m) < at(/^▸ Put off/m));
  p.click("fold-off");
  assert.match(p.text(), /until/);
});

test("a view is worked out before the draw in a narrow tab too: at a press, a reading and N more", async () => {
  const b = board();
  b.columns.todo.push(...Array.from({ length: 120 }, (_, n) => ({ ...b.columns.todo[2], id: `tx${n}`, title: `Extra ${n}` })));
  const views = [...START, own("Everything")], p = await tab({ board: b, views }), v = p.view.views;
  const ready = (why) => { const { made, folded } = v; assert.ok(made && made.data === p.view.data && made.glance === p.view.topics.data, why); p.text(); assert.ok(v.made === made && v.folded === folded, `${why}: the draw took what was ready`); };
  p.view.pick = null; // An open card would take the whole page
  p.view.sized(400, p.cx);
  p.view.topics.inside = true;
  p.press("Everything");
  ready("a press");
  p.view.refresh(p.cx);
  await p.settle();
  ready("a reading");
  p.click("more-view");
  ready("N more");
});

test("fifty of the other tasks, then N more; until it is pressed, one line", async () => {
  const b = board();
  b.columns.todo.push(...Array.from({ length: 120 }, (_, n) => ({ ...b.columns.todo[2], id: `tx${n}`, due: null, deadline: null, title: `Extra ${n}` })));
  const p = await tab({ board: b }), count = () => p.rows().filter((i) => i.startsWith("b:")).length;
  assert.equal(count(), 0);
  assert.match(p.text(), /^▸ All other tasks · \d+, \d+ to do · \d+ in the backlog$/m);
  p.click("fold-rest");
  const back = lib.boardTasks(p.view.data.board).filter((t) => t.state === "backlog").length;
  assert.equal(count(), 50 + back);
  p.click("more-rest");
  assert.equal(count(), 100 + back);
});

test("a view of tasks is the table with its filters, the same tasks as before, and lit until something is changed", async () => {
  const mix = { name: "15 minutes at home", what: "tasks", whose: { kind: "area", value: "home" }, filters: [["minutes", 15]], by: "state", sort: "rank", agent: null };
  const [view, back] = python("v = views.from_mix(d); print(json.dumps([v, views.as_mix(v)]))", JSON.stringify(mix));
  assert.deepEqual(back, mix);
  const p = await tab({ views: [...START, view] }), here = `view-${START.length}`;
  const keep = (l) => lib.visible(l, mix.whose), before = lib.taskList(p.view.data, mix, { keep, open: new Map([["all", 9999]]) }).groups.flatMap((g) => g.rows.map((r) => r.id));
  p.press(mix.name);
  p.view.unfolded.set("all", 9999);
  assert.deepEqual([p.view.allTasks, p.rows().filter((i) => !i.startsWith("m:"))], [true, before]);
  assert.equal(p.view.whose.kind, "all", "the rest of the page isn't narrowed by it");
  assert.ok(p.lit(here) && p.find("add") && p.find("col-when") && !p.find("shape-change"));
  p.click("col-title");
  assert.ok(p.lit(here) && p.find("shape-change"), "changed, and not kept");
  p.click("shape-back");
  assert.ok(p.lit(here) && !p.find("shape-change"));
  p.press(mix.name); // A second press: everything
  assert.deepEqual([p.view.allTasks, p.lit(here)], [false, false]);
  assert.deepEqual(p.ran(), []);
});

test("a moving date and a state filter the table by a view's own rules, and are said in words", () => {
  const b = board(), data = { questions: [], queue: [], cards: cardsOf(b), board: b, failed: {} };
  const things = lines.thingsOf({ ...data, glance: topics }, Date.now(), ["task"]);
  for (const f of [{ due: "today" }, { due: "week" }, { status: "needs" }, { status: "planned" }, { status: "works", due: "week" }, { status: "idea" }]) {
    const filters = Object.entries(f), table = lib.taskGroups(data, { ...lib.PLAIN, filters }).flatMap((g) => g.rows.map((l) => l.ref)).sort();
    assert.deepEqual(table, things.filter((x) => rules.fits(rules.tidy({ what: "task", ...f }), x, today)).map((x) => x.id.slice(5)).sort(), JSON.stringify(f));
    assert.ok(table.length, JSON.stringify(f));
  }
  assert.equal(lib.filterWords(b, { filters: [["due", "today"], ["status", "needs"]] }), "due today or late, Needs me");
});

test("the buttons take the place of the pair; none is hidden; a second press shows everything; what is pressed is kept", async () => {
  const many = [...START, ...Array.from({ length: 20 }, (_, n) => own(`Mine ${n}`, { what: "plan" }))];
  const p = await tab({ views: many });
  assert.equal(p.find("mode-need"), undefined);
  assert.equal(p.ids().filter((i) => /^view-\d+$/.test(i)).length, many.length);
  assert.ok(!many.some((_, n) => p.lit(`view-${n}`)));
  p.press("Due today");
  assert.deepEqual([p.lit("view-1"), p.lit("view-0"), globalThis.fake.shared["needs-me.view"].view], [true, false, "Due today"]);
  assert.doesNotMatch(p.text(), /^▸ All other tasks · /m);
  p.press("Due today");
  assert.match(p.text(), /^▸ All other tasks · /m);
  p.press("Due today");
  p.click("w-messages");
  p.click("w-topics");
  assert.equal(p.view.views.now, null, "a word on top starts afresh");
  const again = await tab({ herdr: { shared: { "needs-me.view": { word: "topics", view: "Due today" } } } });
  assert.equal(again.view.views.on, "Due today");
});

test("with every view deleted, one gone while pressed, or a list that can't be read, the page works", async () => {
  const p = await tab({ views: [] });
  assert.match(p.text(), /^▸ All other tasks · /m);
  assert.ok(p.find("shape-filter"));
  const q = await tab();
  q.press("Due today");
  globalThis.fake.views = [];
  q.view.refresh(q.cx);
  await q.settle();
  assert.match(q.text(), /^▸ All other tasks · /m);
  const r = await tab({ herdr: { viewsFail: "gi: views.json doesn't read" } });
  assert.match(r.text(), /Can't read your views: views\.json doesn't read/);
  assert.match(r.text(), /^▸ All other tasks · /m);
});

test("whatever is pressed, answers nobody took stand on top and the rest is folded below; an empty view says what it looks for", async () => {
  const p = await tab({ views: [...START, own("None", { what: "try", area: "family" })], messages: { ...said, mine: { ...said.mine, finished: [{ ...said.mine.messages[2], at: new Date().toISOString(), result: "The lane is done." }] } } });
  for (const name of ["Due today", "What everything did", "None"]) {
    p.press(name);
    const text = p.text();
    const nobody = text.indexOf("Answers nobody took"), says = text.indexOf(p.view.views.ready().d.says);
    assert.ok(says > 0 && says < nobody && nobody < text.search(/^▸ (Finished|Put off)/m), name);
    assert.match(text, /^▸ Finished, last 7 days · 1$/m);
    assert.match(text, /^▸ Put off · \d+$/m);
    assert.doesNotMatch(text, /^The lane is done\.$/m);
  }
  assert.match(p.text(), /^Things to try in Family.* · 0$/m);
  assert.match(p.text(), /Nothing here now/);
  p.click("fold-finished");
  p.click("row-m:s:wire");
  assert.equal(p.ids().filter((i) => i === "card").length, 1, "opened in its place, once");
});

test("a view of places has what is due and doesn't fit on top", async () => {
  const p = await tab({ views: [own("At home", { place: "home" }), ...START] });
  p.press("At home");
  assert.deepEqual(p.view.views.ready().top.map((x) => x.fold), ["missed"], "more than three are one line");
  p.click("fold-missed");
  const got = p.view.views.ready();
  assert.ok(got.top.length > 1 && got.d.n);
  assert.match(p.text(), /^▾ Due, whatever fits · \d+$/m);
  const inside = new Set(got.d.rows.map((r) => r.id));
  assert.ok(got.top.slice(1).every((r) => !inside.has(r.id)));
});

test("a job that hasn't started, opened in its pressed view, is drawn, and says where Start is with a press that goes there", async () => {
  const [view] = python("print(json.dumps([views.from_mix(d)]))", JSON.stringify({ name: "Agent tasks", what: "tasks", whose: { kind: "all" }, filters: [], by: "state", sort: "rank", agent: null }));
  const job = { ...queue[0], id: "t77", state: "todo", title: "A made-up job", question: null, attrs: {} };
  const p = await tab({ views: [...START, view], queue: [...queue, job] });
  p.press("Agent tasks");
  p.view.unfolded.set("all", 9999);
  p.click("row-t:t77");
  await p.settle();
  assert.match(p.text(), /Start is on the line above the list/);
  p.click("to-start");
  assert.equal(p.view.pick, null);
  assert.ok(p.find("start"));
  assert.deepEqual(p.ran().filter(([name]) => name === "run"), [], "nothing is started");
});

test("a card opens in its place in a view, and an answered one gives way to the next", async () => {
  const p = await tab();
  p.press("Waiting on me");
  const ids = p.rows();
  assert.ok(p.find("card") && p.view.pick, "the first opens by itself");
  const at = ids.indexOf(p.view.pick), next = p.view.views.ids()[p.view.views.ids().indexOf(p.view.pick) + 1];
  assert.ok(at >= 0);
  const gone = p.view.pick;
  p.now.questions = p.now.questions.filter((q) => `q:${q.id}` !== gone);
  p.now.cards = { ...p.now.cards, items: p.now.cards.items.filter((i) => `c:${i.id}` !== gone) };
  p.view.refresh(p.cx);
  await p.settle();
  assert.equal(p.view.pick, next);
  p.press("What everything did");
  assert.equal(p.view.pick, null, "in a list of topics nothing opens by itself");
});

test("a card's link leaves the view, so the card is in sight", async () => {
  const p = await tab({ linked: { name: "bandroom:colour", key: "bandroom:colour", state: "open", text: "", answer: "", until: 0 } });
  p.press("What everything did");
  await p.view.follow({ name: "bandroom:colour" }, p.cx);
  await p.settle();
  assert.deepEqual([p.view.views.now, p.view.pick], [null, "c:q:bandroom:colour"]);
});

test("without a server, Todoist or cards, a view shows what there is and names no list that isn't there", async () => {
  const p = await tab({ board: null, cards: { ...cards, items: [], snoozed: [] }, herdr: { files: { "/h/.config/gi/settings.json": "{}" }, terminals: [] } });
  assert.equal(p.view.alone, true);
  for (const v of START) { p.press(v.name); assert.doesNotMatch(p.text(), /Todoist|Hermes|Not read/, v.name); p.press(v.name); }
  assert.doesNotMatch(p.text(), /Todoist|Hermes/);
});

test("200 tasks, 90 topics and 60 cards: a view is worked out before the draw, and draws fifty lines", async () => {
  const b = makeBoard(200, { today }), many = JSON.parse(JSON.stringify(topics));
  many.projects[0].topics = Array.from({ length: 90 }, (_, n) => ({ ...many.projects[0].topics[n % 8], id: `n${n}`, name: `n${n}` }));
  const c = cardsOf(b, Array.from({ length: 60 }, (_, n) => ({ ...cards.items[0], id: `q:many:${n}`, key: `many:${n}` })));
  const p = await tab({ board: b, cards: c, "projects-at-a-glance": many });
  for (const v of START) {
    p.press(v.name);
    const made = p.view.views.made;
    assert.ok(p.rows().length <= 51, v.name);
    assert.equal(p.view.views.made, made, "the draw took what was ready");
    p.press(v.name);
  }
});

test("on a project's page a view shows that project's things; one of another project, another area or of projects is left out", async () => {
  const at = { project: "garden", area: "home", active: true }, there = (v) => rules.inProject({ ...rules.PLAIN, ...v }, at);
  for (const v of START) assert.equal(there(v).project, "garden");
  assert.equal(there({ area: "home" }).area, "");
  assert.equal(there({ project: rules.ACTIVE }).project, "garden");
  assert.equal(there({ group: "project" }).group, "none");
  for (const v of [{ project: "bandroom" }, { area: "work" }, { what: "project" }]) assert.equal(there(v), null);
  assert.equal(rules.inProject({ ...rules.PLAIN, project: rules.ACTIVE }, { ...at, active: false }), null);

  const p = await tab({ views: [own("Bandroom only", { project: "bandroom" }), ...START] });
  const key = "garden";
  p.view.topics.proj = key;
  p.cx.notify();
  assert.ok(p.find("view-1"), "the row is on the project's page");
  assert.equal(p.find("view-0"), undefined, "a view of another project isn't");
  p.click("view-1");
  assert.ok(p.lit("view-1"));
  assert.ok(listed(p).length && listed(p).every((x) => x.project === key));
  assert.equal(p.view.views.on, "", "All projects' own view stays as it was");
  p.click("view-1");
  assert.ok(!p.lit("view-1") && !p.view.views.now, "a second press gives the whole page again");
});

test("the jobs: the word on top opens their list, a press on a job shows its facts, and Back returns to the list", async () => {
  const row = (name, status) => ({ id: name, name, group: "tell", what: "A made-up job.", result: "Messages", link: "", when: "0 8 * * *", last: 1, status, error: "", ai: false, cost: null });
  const p = await tab({ jobs: { server: { at: Math.floor(Date.now() / 1000), failed: false, list: [row("Morning note", "failed"), row("Weekly note", "ok")] }, macs: [] } });
  p.click("w-jobs");
  assert.ok(p.find("job-Morning note") && p.find("job-Weekly note"));
  assert.doesNotMatch(p.text(), /A made-up job\./);
  p.click("job-Morning note");
  assert.equal(p.view.topics.open, `${lib.JOBS}Morning note`);
  assert.match(p.text(), /A made-up job\./);
  p.view.topics.back(p.cx);
  assert.deepEqual([p.view.word, p.view.topics.open], ["jobs", null]);
  assert.ok(p.find("job-Morning note") && p.find("job-Weekly note"));
});

test("Run now on a job of the Mac's own, without a server: no address goes along", async () => {
  const row = { id: "mac-com.example.weekly-summary", name: "Weekly summary", group: "mac", what: "", result: "", link: "", when: "0 15 * * 5", last: 1, status: "ok", error: "", ai: false, cost: null, press: ["run"] };
  const p = await tab({ jobs: { server: null, macs: [{ machine: "mac", at: Math.floor(Date.now() / 1000), list: [row, { ...row, id: "mac-check", name: "Nightly check", press: undefined }] }] } });
  for (const id of ["w-jobs", "jobs-mac", "job-mac-check"]) p.click(id);
  assert.equal(p.view.topics.open, `${lib.JOBS}mac-check`);
  assert.ok(!p.find("job-run-mac-check"), "none on one of ours");
  p.view.topics.back(p.cx);
  p.click(`job-${row.id}`);
  p.view.jobs.url = null; // as settings without `dashboard` leave it
  p.click(`job-run-${row.id}`);
  await p.settle();
  assert.deepEqual(globalThis.fake.ran.map(([, a]) => a).filter((a) => a[0] === "jobs" && a.includes("--press")), [["jobs", "--json", "--press", row.id, "run"]]);
});

test("a card, then a job, then Back lands on the card; the word Jobs keeps the picked project", async () => {
  const row = { id: "n", name: "Morning note", group: "tell", what: "A made-up job.", result: "Messages", link: "", when: "0 8 * * *", last: 1, status: "ok", error: "", ai: false, cost: null };
  const p = await tab({ jobs: { server: { at: Math.floor(Date.now() / 1000), failed: false, list: [row] }, macs: [] } });
  p.view.topics.proj = "garden";
  p.view.pick = "c:q:q-due";
  p.cx.notify();
  p.view.topics.show(`${lib.JOBS}n`, p.cx);
  assert.equal(p.view.topics.open, `${lib.JOBS}n`);
  assert.equal(p.view.topics.placeName(p.view.topics.mark()), "Morning note");
  p.view.topics.back(p.cx);
  await p.settle();
  assert.deepEqual([p.view.topics.open, p.view.topics.proj, p.view.pick], [null, "garden", "c:q:q-due"]);
  for (const id of ["w-jobs", "job-n", "w-topics"]) p.click(id);
  assert.deepEqual([p.view.topics.open, p.view.topics.proj], [null, "garden"]);
});

test("a list of areas that is handed in is what a view picks from and says, and a gone one is said to be gone", () => {
  const view = { ...rules.PLAIN, area: "garden" }, areas = { garden: "Back Garden" };
  const row = rules.picks(view, [], { areas }).find((r) => r.key === "project");
  assert.deepEqual([row.now, row.options.filter((o) => o.label.endsWith("(area)")).length], ["Back Garden (area)", 1]);
  assert.match(rules.words(view, {}, areas), /in Back Garden,/);
  assert.match(rules.words({ ...view, area: "pond" }, {}, areas), /in Pond \(that area isn't there\)/);
  assert.match(rules.words({ ...view, area: "home" }), /in Home/);
});

test("Move in the queue says what another order changes, and Save sends the whole order with the one it was made from", async () => {
  const topic = (id, title, place) => ({ id, name: id, title, state: "planned", place, steps: [], time: { words: "", walk: [0, 1, 3, 2] } });
  const glance = { projects: [{ project: "home", name: "Home", topics: [topic("t-a", "Shed", 1), topic("t-b", "Fence", 2)] }] };
  const p = await tab({ views: [{ name: "Next up", what: "topic", group: "queue" }], "projects-at-a-glance": { ...topics, ...glance } });
  p.press("Next up");
  p.click("move");
  assert.ok(!p.find("move-save"), "nothing moved, nothing to save");
  p.click("move-top-t-b");
  assert.match(p.text(), /The order changes|, was /);
  p.click("move-save");
  await p.settle();
  assert.deepEqual(p.ran().at(-1), ["topic", "--was=t-a,t-b", "--", "order", "t-b", "t-a"]);
});
