// The queue list: by where topics stand, one order over all projects, and the words of a topic's time on both screens. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import * as lines from "../screens/task-list/lines.js";
import { LIST, phone } from "./page_fixture.mjs";

const { rules } = lines, now = new Date(2026, 2, 10, 9, 0).getTime();
const noon = (days) => new Date(2026, 2, 10 + days, 12, 0).getTime() / 1000;

test("a day word, never an hour or a date", () => {
  const word = (days) => rules.timeWords({ left: "x", at: noon(days) }, "planned", now).side;
  assert.deepEqual([-1, 0, 1, 2, 7, 8, 10, 15, 21].map(word), ["today", "today", "tomorrow", "Thursday", "in a week", "in a week", "in 1½ weeks", "in 2 weeks", "in 3 weeks"]);
});

test("what a line says under the name and on the right", () => {
  const since = now / 1000 - 25 * 60, time = { left: "1 build left · about 1½ hours of work", at: noon(0), now: { role: "build", since, usual: 42, long: 60 } };
  assert.deepEqual(rules.timeWords(time, "works", now), { sub: "build, 25 min so far, usually 42 · 1 build left · about 1½ hours of work", side: "today", long: false });
  assert.deepEqual(rules.timeWords({ ...time, now: { ...time.now, since: since - 3600 } }, "works", now), { sub: "build, 85 min so far, longer than usual · 1 build left · about 1½ hours of work", side: "today", long: true });
  assert.deepEqual(rules.timeWords({ side: "your answer", left: "1 build left" }, "needs", now), { sub: "", side: "your answer", long: false }); // its own line stays
  assert.deepEqual(rules.timeWords({ left: "no plan yet, so no time" }, "idea", now), { sub: "no plan yet, so no time", side: "", long: false });
  assert.deepEqual(rules.timeWords(undefined, "planned", now), { sub: "", side: "", long: false });
});

test("the queue: by where it stands, planned by place over all projects", () => {
  const t = (id, status, place, at = null) => ({ id, what: "topic", status, rank: place, at, project: id[0] });
  const things = [t("a1", "planned", 3), t("b1", "planned", 1), t("a2", "planned", 2), t("b2", "idea", 0), t("a3", "blocked", 5), t("b3", "works", 6), t("a4", "needs", 7),
    t("b4", "done", 8, "2026-03-08T10:00:00Z"), t("a5", "done", 9, "2026-03-09T10:00:00Z"), t("b5", "stopped", 10)];
  const got = rules.arrange({ ...rules.PLAIN, what: "topic", group: "queue" }, things, "2026-03-10");
  assert.deepEqual(got.map((g) => [g.name, g.things.map((x) => x.id), !!g.folded, !!g.numbered]), [
    ["Needs you", ["a4"], true, false], ["Working now", ["b3"], false, false], ["With the desk", ["b5"], false, false], ["Planned, in this order", ["b1", "a2", "a1", "b2"], false, true],
    ["Waiting", ["a3"], true, false], ["Done", ["a5", "b4"], true, false]]);
  assert.equal(rules.tidy({ what: "topic", group: "queue" }).group, "queue");
  assert.equal(rules.tidy({ what: "task", group: "queue" }).group, "project");
});

test("the Mac and the phone say the same words for the same topic, and fold what a queue folds", async () => {
  const soon = new Date().setHours(36, 0, 0, 0) / 1000, at = "2026-03-09T09:00:00Z"; // tomorrow at noon, at whatever hour this runs
  const time = (more) => ({ left: "1 build left · about 1½ hours of work", counted: "A build is 40 min: a guess, not a promise.", ...more });
  const steps = [{ n: 1, name: "Plan", done: true }, { n: 2, name: "Hang it", done: false, work: "about 1 hour" }];
  const topic = (id, title, state, place, more) => ({ ...LIST.projects[0].topics[0], id, name: title, title, state, place, steps, tasks: [], page: { next: "", waits: "", answers: [], came: [], talk: [], since: at, new: 0, new_at: null }, ...more });
  const topics = [topic("t1", "The door", "planned", 2, { time: time({ at: soon }) }), topic("t2", "The window", "planned", 1, { time: time({ at: soon }) }),
    topic("t3", "The roof", "needs", 3, { line: "Which tiles?", time: { side: "your answer" } })];

  const mac = lines.thingsOf({ glance: { projects: [{ project: "paint", topics }] } }, Date.now(), ["topic"]);
  const view = rules.tidy({ what: "topic", group: "queue" }), shut = lines.drawn(mac, view, { data: { glance: { projects: [] } } });
  assert.deepEqual(shut.rows.filter((r) => r.id || r.more).map((r) => r.title ?? r.words), ["The window", "1 more"]); // of the planned the first, until pressed
  const got = lines.drawn(mac, view, { data: { glance: { projects: [] } }, open: new Map([["queue:planned", lib.OPEN_STEP]]) });
  const shown = got.rows.filter((r) => r.id);
  assert.deepEqual(shown.map((r) => [r.nr, r.title, r.sub, r.side]), [[1, "The window", "1 build left · about 1½ hours of work", "tomorrow"], [2, "The door", "1 build left · about 1½ hours of work", "tomorrow"]]);
  assert.deepEqual(got.rows.filter((r) => r.fold).map((r) => [r.name, r.n, r.open]), [["Needs you", 1, false]]);
  assert.equal(got.tucked, 1);
  assert.deepEqual(got.head, ["Nothing runs now", ""]); // these have no minutes

  const list = { ...LIST, cards: [], lines: [{ ...LIST.lines[0], ids: [] }], views: [{ ...rules.PLAIN, name: "Queue", what: "topic", group: "queue" }], projects: [{ ...LIST.projects[0], topics }] };
  const p = await phone({ list }), text = (code) => p.run(code).map((n) => n.textContent).join("\n");
  await p.press("projectNodes()", "Queue");
  const queue = text("projectNodes()");
  for (const r of shown) assert.ok(queue.includes(`${r.nr}${r.title}${r.sub}paint${r.side}`), `${r.title} in ${queue}`);
  assert.ok(queue.includes("Needs you · 1") && !queue.includes("Which tiles?"), queue);

  const page = lib.topicView({ answers: [], off: {}, stands: { planned: "Planned" }, projects: [{ project: "paint", topics, cards: [], sessions: [] }] }, "The door");
  assert.deepEqual(page.steps.map((s) => s.side), ["", "about 1 hour"]);
  const counted = "1 build left · about 1½ hours of work. A build is 40 min: a guess, not a promise.";
  assert.ok(page.time === counted);
  p.run(`open.add("steps:t1")`);
  const its = text("topicNodes()");
  assert.ok(its.includes("Hang itabout 1 hour") && its.includes(counted), its);
});

test("a view that isn't a queue says what it said before there were times", async () => {
  const t = { ...LIST.projects[0].topics[0], id: "t1", name: "t1", title: "The door", state: "planned", line: "Its own line", steps: [], tasks: [], page: { next: "", waits: "", answers: [], came: [], talk: [], since: null, new: 0, new_at: null } };
  const timed = { ...t, time: { left: "1 build left", at: noon(1), why: "No times: made up." } };
  const mac = (x, group) => lines.drawn(lines.thingsOf({ glance: { projects: [{ project: "paint", topics: [x] }] } }, now, ["topic"]), rules.tidy({ what: "topic", group }), { data: { glance: { projects: [] } }, now });
  const page = async (x, group) => {
    const p = await phone({ list: { ...LIST, cards: [], lines: [{ ...LIST.lines[0], ids: [] }], views: [{ ...rules.PLAIN, name: "Mine", what: "topic", group }], projects: [{ ...LIST.projects[0], topics: [x] }] } });
    await p.press("projectNodes()", "Mine");
    return p.run("projectNodes()").map((n) => n.textContent).join("\n");
  };
  for (const group of ["project", "status", "none"]) {
    assert.deepEqual(mac(timed, group), mac(t, group), group);
    assert.equal(await page(timed, group), await page(t, group), group);
  }
  assert.notDeepEqual(mac(timed, "queue"), mac(t, "queue"));
});

test("an opened group is 25 topics of two lines, what is done too, so a full list and one group fit a draw", () => {
  const t = (n, status) => ({ id: `${status}${n}`, what: "topic", status, rank: n, title: "x", line: () => "", project: "p", ...(status === "done" && { out: "It hangs.", at: "2026-03-08T10:00:00Z" }) });
  const things = ["planned", "done", "needs"].flatMap((s) => Array.from({ length: 60 }, (_, n) => t(n, s)));
  const draw = (open) => lines.drawn(things, rules.tidy({ what: "topic", group: "queue" }), { data: { glance: { projects: [] } }, now, open: new Map(open) }).rows;
  const shut = draw([]).filter((r) => r.fold), done = draw([["queue:Done", lib.OPEN_STEP]]).filter((r) => r.id?.startsWith("done"));
  assert.deepEqual(shut.map((r) => [r.name, r.n, r.rows]), [["Needs you", 60, lib.OPEN_STEP], ["Done", 60, lib.OPEN_STEP]]);
  assert.equal(done.length, 25);
  assert.ok(done.every((r) => r.flat), "not the tall one with its buttons");
  assert.equal(2 * lines.SHOWN + lib.OPEN_STEP, lib.ROWS_MOST);
  assert.equal(draw([["queue:Done", 2 * lib.OPEN_STEP]]).find((r) => r.more === "queue:Done").words, "10 more");
});

test("a topic listed under Planned says so on its page too, in one word", () => {
  const top = (more) => rules.strip({ turn: "waits", act: null, line: "", ...more });
  assert.equal(top({ list: "planned", line: "The page" }).head, "Planned: The page");
  assert.deepEqual(top({ list: "planned", line: "No plan yet", act: "nothing yet: no next step is written down" }), { turn: "planned", head: "Planned: No plan yet", sub: "" });
  assert.equal(top({ list: "blocked", line: "a dry week" }).head, "Waiting: a dry week");
});

test("the line-up on All projects: what runs on top, test runs among the topics, the first planned, the small wishes; only that the Mac is off when it is", async () => {
  const t = (id, title, state, place, time) => ({ ...LIST.projects[0].topics[0], id, name: title, title, state, place, time, line: "", steps: [], tasks: [], page: { next: "", waits: "", answers: [], came: [], talk: [], since: null, new: 0, new_at: null } });
  const topics = [t("t1", "The door", "planned", 2, { mins: 60 }), t("t2", "The window", "planned", 1, { mins: 60 })];
  const runs = [{ kind: "tests", for: ["The roof"], since: Date.now() / 1000 - 300, usual: 14 }], wishes = [{ project: "paint", n: 7, title: "A better brush" }];
  const view = { ...rules.PLAIN, name: "Queue", what: "topic", group: "queue" };
  const list = { ...LIST, cards: [], views: [view], lines: [{ ...LIST.lines[0], ids: [] }], projects: [{ ...LIST.projects[0], topics, runs, wishes: 1 }] }; // the phone gets how many, never their names
  const shown = async (l) => {
    const p = await phone({ list: l });
    const text = () => p.run("allProjects().map((i) => i.make())").map((n) => n.textContent).join("\n");
    await p.press("allProjects().map((i) => i.make())", "Queue");
    return { p, text };
  };
  const { p, text } = await shown(list);
  const first = text();
  for (const words of ["1 thing runs now", "The first is likely ready in about 10 min.", "Tests of everythingfor The roof · 5 min so far, usually 14", "The window", "1 more", "Small wishes, built together · 1"]) assert.ok(first.includes(words), `${words} in ${first}`);
  assert.ok(!first.includes("The door") && !first.includes("A better brush"), first);
  p.run(`open.add("queue:planned"); open.add("queue:wishes")`);
  assert.ok(text().includes("The door") && text().includes("Their names are on the Mac."), text());
  const off = (await shown({ ...list, machines: [{ name: "mac", at: "2026-01-01T00:00:00Z", saved: 0 }] })).text();
  assert.ok(off.includes("Your Mac is off or asleep") && !off.includes("Tests of everything") && !off.includes("runs now"), off);
  const mac = lines.drawn(lines.thingsOf({ glance: { projects: [{ project: "paint", topics }] } }, Date.now(), ["topic"]), rules.tidy(view), { data: { glance: { runs, wishes, projects: [] } }, open: new Map([["queue:wishes", 25]]) });
  assert.equal(mac.head[0], "1 thing runs now");
  assert.deepEqual(mac.rows.map((r) => r.sect ?? r.fold ?? r.more ?? r.wish ?? r.title), ["Working now", "Tests of everything", "Planned, in this order", "The window", "queue:planned", "queue:wishes", "A better brush"]);
});

const STEPS = [{ id: "s1", n: 1, name: "Step 1: The frame", done: true }, { id: "s2", n: 2, name: "Step 2: The glass", done: false, work: "about 1 hour" }, { id: "s3", n: 0, name: "Review", done: false, work: "about 15 min" }];
const glass = (due) => ({ ...LIST.projects[0].topics[0], id: "t1", name: "The window", title: "The window", state: "works", list: "works", line: "", tasks: [], steps: STEPS, sessions: [{ id: "x", name: "x", role: "impl", state: "works", step: 2 }],
  time: { mins: 75, due, after: 15, now: { role: "build", since: due - 1680, usual: 28, long: 40 } }, page: { next: "", waits: "", answers: [], came: [], talk: [], since: null, new: 0, new_at: null } });

test("a press on a line of the line-up shows its steps, each with its time, and the way to its page", async () => {
  const due = Date.now() / 1000 + 600, view = { ...rules.PLAIN, name: "Queue", what: "topic", group: "queue" }, t = glass(due);
  assert.deepEqual(rules.stepRows(t, Date.now()).map((s) => [s.mark, s.side]), [["✓", ""], ["●", "about 10 min left"], ["○", "about 15 min"]]);
  assert.equal(rules.stepRows(glass(due - 7200), Date.now())[1].side, "longer than usual");
  assert.equal(rules.stepRows(t)[1].side, "now"); // elsewhere, as ever
  const p = await phone({ list: { ...LIST, cards: [], views: [view], lines: [{ ...LIST.lines[0], ids: [] }], projects: [{ ...LIST.projects[0], topics: [t] }] } });
  const text = () => p.run("allProjects().map((i) => i.make())").map((n) => n.textContent).join("\n");
  await p.press("allProjects().map((i) => i.make())", "Queue");
  assert.ok(!text().includes("The glass"), text());
  p.run(`open.add("steps:t1")`);
  for (const words of ["✓Step 1: The frame", "●Step 2: The glassabout 10 min left", "○Reviewabout 15 min", "Open its page"]) assert.ok(text().includes(words), `${words} in ${text()}`);
  const things = lines.thingsOf({ glance: { projects: [{ project: "paint", topics: [t] }] } }, Date.now(), ["topic"]);
  const draw = (open) => lines.drawn(things, rules.tidy(view), { data: { glance: { projects: [] } }, open }).rows.map((r) => r.step ?? r.page ?? r.sect ?? r.title);
  assert.deepEqual(draw(new Map()), ["Working now", "The window"]);
  assert.deepEqual(draw(new Map([["steps:topic:t1", 3]])), ["Working now", "The window", "✓ Step 1: The frame", "● Step 2: The glass", "○ Review", "topic:t1"]);
});

test("with the Mac off nothing counts on: the phone's line-up is as it was last heard", async () => {
  const at = Date.now() - 7200e3, view = { ...rules.PLAIN, name: "Queue", what: "topic", group: "queue" };
  const p = await phone({ list: { ...LIST, cards: [], views: [view], lines: [{ ...LIST.lines[0], ids: [] }], machines: [{ name: "mac", at: new Date(at).toISOString(), saved: 0 }], projects: [{ ...LIST.projects[0], topics: [glass(at / 1000 + 600)] }] } });
  await p.press("allProjects().map((i) => i.make())", "Queue");
  const text = p.run("allProjects().map((i) => i.make())").map((n) => n.textContent).join("\n");
  assert.ok(text.includes("build, 18 min so far, usually 28") && text.includes("This is as it was last heard, ") && !text.includes("longer than usual"), text);
});

test("the line-up with jobs: what runs among what is worked on, and By the clock folded before what waits, on both", async () => {
  const at = Date.now() / 1000, job = (id, name, more = {}) => ({ id, name, group: "do", status: "ok", when: "30 0 * * *", press: ["run"], next: null, last: null, before: [], ...more });
  const jobs = { server: { at, failed: false, list: [job("a", "Made up sweep", { running: true, since: at - 20, by: "you", usual: 30 }), job("b", "Made up order", { next: at + 60, usual: 20 }), job("c", "Made up beat", { when: "*/5 * * * *" })] }, macs: [] };
  const view = { ...rules.PLAIN, name: "Queue", what: "topic", group: "queue" }, glance = { checks: [[at, 2]], projects: [] };
  const mac = (open) => lines.drawn([], rules.tidy(view), { data: { glance, jobs }, open: new Map(open) });
  const shut = mac([]);
  assert.deepEqual(shut.rows.map((r) => r.sect ?? r.fold ?? r.title), ["Working now", "⟳ Made up sweep", "queue:clock"]);
  assert.match(shut.rows[2].n, /^next \d+:\d\d · 1$/);
  assert.equal(shut.runs.get("job:a").job, "a");
  assert.deepEqual([shut.rows[1].key, shut.rows[1].steps], ["steps:job:a", 3]);
  assert.deepEqual(mac([["steps:job:a", 3]]).rows.slice(2, 5).map((r) => r.step ?? r.wish ?? r.page), ["Started by", "It stays here 10 minutes after it ends, with how it went.", "job:a"]);
  const all = mac([["queue:clock", 25]]).rows.slice(3), opened = all.slice(1);
  assert.equal(all[0].wish, "Until tomorrow evening");
  assert.deepEqual([opened[0].job, opened[0].side], ["b", "a minute or less"]);
  assert.match(opened[0].step, /^\d+:\d\d  Made up order$/);
  assert.match(opened[1].wish, /^The desk checks: 2 things on /);
  assert.deepEqual([opened[2].wish, opened[3].jobs], ["1 small job runs every hour or more often: all well.", "Open Jobs"]);
  const old = lines.drawn([], rules.tidy(view), { data: { glance, jobs: { ...jobs, server: { ...jobs.server, at: at - 7200, failed: true } } } });
  assert.match(old.head[1], /Hermes can't be reached\. This is from /);

  const list = { ...LIST, cards: [], views: [view], lines: [{ ...LIST.lines[0], ids: [] }], projects: [{ ...LIST.projects[0], topics: [], runs: [], checks: [[at, 2]] }], jobs };
  const p = await phone({ list });
  const text = () => p.run("allProjects().map((i) => i.make())").map((n) => n.textContent).join("\n");
  await p.press("allProjects().map((i) => i.make())", "Queue");
  for (const words of ["1 thing runs now", "⟳ Made up sweepa job, you pressed Run now", "By the clock · next "]) assert.ok(text().includes(words), `${words} in ${text()}`);
  assert.ok(!text().includes("Made up order0") && !text().includes("The desk checks"), text());
  assert.ok(!text().includes("Started by"), text());
  await p.press("allProjects().map((i) => i.make())", "●⟳ Made up sweep");
  for (const words of ["Started byyou, ", "It stays here 10 minutes after it ends, with how it went.", "Open its page"]) assert.ok(text().includes(words), `${words} in ${text()}`);
  p.run(`open.add("queue:clock")`);
  for (const words of ["Until tomorrow evening", "Made up ordera minute or less", "The desk checks: 2 things on ", "1 small job runs every hour or more often: all well.", "Open Jobs"]) assert.ok(text().includes(words), `${words} in ${text()}`);
});

test("a topic's line says when it last had news", () => {
  const since = new Date(2026, 0, 1, 22, 30).getTime() / 1000, say = (t) => rules.lastNews({ state: "stopped", since, ...t });
  assert.equal(say({}), "last news Jan 1, 22:30");
  assert.equal(say({ page: { new_at: new Date(2026, 0, 2, 9, 5).toISOString() } }), "last news Jan 2, 9:05"); // a newer reply
  assert.equal(say({ page: { new_at: null } }), "last news Jan 1, 22:30");
  const came = (day, kind) => ({ kind, at: new Date(2026, 0, day, 9, 5).toISOString() });
  assert.equal(say({ page: { new_at: null, came: [came(2, "report"), came(3, "you")] } }), "last news Jan 2, 9:05"); // read since, and their own words are no news
  assert.equal(say({ since: new Date(2026, 0, 4, 8, 0).getTime() / 1000, page: { came: [came(2, "report")] } }), "last news Jan 4, 8:00");
  assert.equal(say({ private: true }), "");
  assert.equal(say({ since: null }), ""); // nothing is known of when
  assert.equal(say({ state: "planned", time: { at: since } }), ""); // its line is about the queue's times
  assert.equal(say({ state: "works", time: { now: { role: "impl", since } } }), "");
  assert.equal(say({ state: "planned", time: { left: "no plan yet, so no time" } }), "last news Jan 1, 22:30");
});

test("on the Mac a plan's card says how long it has waited, as a question does", async () => {
  const { oneList } = await import("../screens/task-list/lib.js");
  const at = new Date(Date.now() - 3 * 86400000).toISOString();
  const cards = { projects: [], items: [{ id: "q:demo:door-plan", kind: "plan", needs: true, title: "Plan for the door", text: "Plan for the door", at }] };
  const row = oneList({ cards, questions: [] }).groups.map((g) => g.row).find((r) => r?.id === "c:q:demo:door-plan");
  assert.match(row.note, /3d/);
});
