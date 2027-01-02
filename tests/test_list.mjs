// The "Needs me" screen's reader, run on the saved `gi` shapes, then on a made-up record:
// An answer built from a card goes to a practice record (GI_STATE in a throwaway folder), never to the real queue.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { test } from "node:test";
import * as list from "../screens/task-list/lib.js";
import { createServer } from "node:http";
import { filled } from "./fill.mjs";
import { NO_VALUES } from "./no_values.mjs";
import { both as lists, lostCards, makeBoard, manySaid, said } from "./needs_fixture.mjs";

const { full } = await import("../screens/task-list/list-shape.js");
const here = new URL("..", import.meta.url).pathname;
const shape = (n) => JSON.parse(readFileSync(`${here}shapes/${n}.json`, "utf8"));
const data = { questions: shape("gi-questions"), queue: shape("gi-queue") };
const now = Date.parse("2026-12-20T22:50:00-06:00");

test("Needs you has a line for every card gi lists, in gi's order, and its number is the count", () => {
  const rows = list.lines(data, "needs", now);
  assert.deepEqual(rows.map((r) => r.title), data.questions.map((q) => q.title));
  assert.equal(list.counts(data).needs, data.questions.length);
  assert.deepEqual(rows.map((r) => r.what), ["finished", "finished", "question"]);
  assert.equal(rows[0].when, "7m");
  assert.equal(rows[0].who, "pretend");
});

test("Tasks holds the whole queue with its state in words", () => {
  const tasks = list.lines(data, "tasks", now);
  assert.deepEqual(tasks.map((r) => [r.id, r.what]), [
    ["t:t4", "working"], ["t:t1", "finished, yours to close"], ["t:t2", "waits for t1"], ["t:t3", "finished, yours to close"]]);
  assert.deepEqual(tasks.map((r) => r.dot), ["green", "red", "yellow", "red"]);
});

test("empty lists say so, in words for each", () => {
  const none = { questions: [], queue: [] };
  for (const w of ["needs", "tasks"]) { assert.deepEqual(list.lines(none, w), []); assert.ok(list.emptyWords(w).length > 10); }
  assert.deepEqual(list.counts(none), { needs: 0, tasks: 0, snoozed: 0, failed: [] });
});

test("a question card has its own choices, a words box and the number gi answer takes", () => {
  const c = list.card(data, "q:20261220-mac-4af6aeea", shape("gi-show"), now);
  assert.deepEqual(c.answers.map((a) => a.value), ["yes", "no"]);
  assert.equal(c.number, 4);
  assert.equal(c.task, "t4");
  assert.equal(c.stop, true); // t4 is the running one
  assert.ok(c.words);
  assert.deepEqual(list.command("answer", c, " yes "), ["answer", "--via", "screen", "4", "yes"]);
  assert.equal(list.command("answer", c, "  "), null);
  assert.deepEqual(list.command("stop", c), ["stop"]);
});

test("a finished task's card shows its report and proof, offers Close it, and answers with `close`", () => {
  const c = list.card(data, "t:t1", [], now);
  assert.equal(c.answers[0].label, "Close it");
  assert.deepEqual(list.command("answer", c, c.answers[0].value), ["answer", "--via", "screen", "3", "close"]);
  assert.equal(c.report, "ok");
  assert.deepEqual(c.proof, { branch: "gi/t1", files: ["b"], tests: "Tests passed." });
  assert.match(c.words.placeholder, /Not right/);
  assert.equal(c.closeTask, false);
});

test("a task nobody asks about is closed with `gi close`; a gone card is null", () => {
  const c = list.card(data, "t:t2", null, now);
  assert.equal(c.words, null);
  assert.equal(c.closeTask, true);
  assert.deepEqual(list.command("close", c), ["close", "--via", "screen", "t2"]);
  assert.equal(list.card(data, "q:nope", null), null);
  assert.equal(list.card(data, null, null), null);
});

test("the thread leaves out the card itself", () => {
  const c = list.card(data, "q:20261220-mac-928e8dc9", shape("gi-show"), now);
  assert.equal(c.before.length, 4);
  assert.ok(!c.before.some((m) => m.id === "20261220-mac-928e8dc9"));
});

test("the worker strip says what runs, or that nothing does", () => {
  assert.equal(list.worker(shape("gi-status"), now).text, "Working on t4 with pretend (script), 7m");
  const idle = { ...shape("gi-status"), queue: null, task: null }, mix = { name: "A", what: "tasks" };
  assert.equal(list.worker(shape("gi-status"), now, null, data.queue).text, "Working on “four” (t4) with pretend (script), 7m");
  assert.deepEqual([list.worker(idle).running, list.worker(idle).start, list.worker(idle, now, mix).start], [false, false, true]);
  assert.match(list.worker({ ...idle, queue: "A" }, now, mix).text, /between tasks · in “A”/); // on, so Stop and no Start
  assert.equal(list.worker({ ...idle, queue: "A" }, now, mix).running, true);
  assert.equal(list.worker(null, now, mix).start, false);
  const split = { at: "2026-12-20T22:39:49-06:00", halves: ["mac"] };
  assert.match(list.worker({ ...idle, split }, now).text, /^A split with Hermes was repaired 10m ago · Nothing running/);
  assert.equal(list.worker({ ...idle, split }, now, mix).start, true);
  const last = [{ mix: "A", at: "2026-12-20T22:40:00-06:00", ends: { done: 1, asked: 1, cant: 2 }, stopped: false }];
  assert.equal(list.worker({ ...idle, last }, now, mix).text, "Last run ended 10m ago: 1 done, 1 asked, 2 couldn't");
  assert.equal(list.worker({ ...idle, last: [{ ...last[0], ends: {}, stopped: true }] }, now, mix).text, "Last run stopped 10m ago: no task finished");
});

test("an opened job that hasn't started says where to start it, with a press that goes there; one that runs doesn't", () => {
  const queue = [{ id: "t7", state: "todo", title: "A made-up job", agent: "pretend", attrs: {} }, { id: "t8", state: "doing", title: "Another", attrs: {} }];
  const made = { questions: [], queue }, mix = { name: "made-up view" };
  const job = list.card(made, "t:t7", [], now), runs = list.card(made, "t:t8", [], now);
  const can = { running: false, start: true }, not = { running: false, start: false };
  assert.deepEqual(list.startWhere(job, can, mix, true), { words: "Start is on the line above the list. It works every job of this view.", label: "Go to Start", go: "list" });
  assert.deepEqual(list.startWhere(job, not, null, false), { words: "Start is on a view of tasks. Press one that has this job.", label: "Show the views", go: "views" });
  assert.equal(list.startWhere(job, can, mix, false).go, "views"); // another view is pressed: its Start wouldn't work this one
  assert.equal(list.startWhere(job, { running: true, start: false }, mix, true), null);
  assert.equal(list.startWhere(runs, can, mix, true), null);
});

test("an agent out of room is said with the time it is back, and not once that time has passed", () => {
  const then = new Date(now + 3600000), status = { ...shape("gi-status"), agents: [{ name: "claude", model: "sonnet", room: then.toISOString(), open_only: false }] };
  assert.match(list.worker(status, now).text, /^claude is out of room until (\w+ \d+, )?\d\d:\d\d · Working on t4/);
  assert.equal(list.worker(status, now + 7200000).text.includes("out of room"), false);
});

const home = { kind: "area", value: "home" };
test("a name from anywhere reaches gi as one argument, never as a flag", () => {
  const m = { name: "--agent $(x) '", what: "tasks", agent: "pretend" };
  assert.deepEqual(list.startArgs(m), ["start", "--via", "screen", "--mix=--agent $(x) '", "--agent=pretend"]);
});

test("gi works the tasks the list shows: its filters and the screen's agree on every task of a made-up board", { skip: NO_VALUES }, () => {
  const board = makeBoard(80, { today: list.localToday() });
  for (const [n, t] of Object.entries(board.columns).filter(([k]) => k !== "done").flatMap(([, l]) => l).entries()) if (n % 3 === 0) t.topics = [...t.topics, n % 2 ? "agent" : "agent-pretend"];
  const d = { queue: [], questions: [], cards: null, board }; // no cards: a project's area is then Todoist's own, which is what gi reads
  const wholes = [list.ALL, home, { kind: "project", value: "project:bandroom" }];
  const filters = [[], [["agent", "*"]], [["agent", "agent"]], [["minutes", 30]], [["due", "2026-12-21"]], [["deadline", "2026-12-25"]], [["deadline", "*"]], [["priority", 2]], [["context", "phone"], ["state", "todo"]], [["topic", "review"]], [["project", "garden"]], [["area", "work"], ["agent", "*"]], [["due", "today"]], [["due", "week"], ["agent", "*"]], [["status", "works"]], [["status", "planned"], ["due", "today"]], [["status", "idea"]], [["status", "blocked"], ["context", "home"]], [["status", "needs"]]];
  const mixes = wholes.flatMap((whose) => filters.map((f) => ({ name: "m", what: "tasks", whose, filters: f, by: "none", sort: "rank", agent: null })));
  const shown = mixes.map((m) => list.taskGroups(d, m).flatMap((g) => g.rows).filter((l) => list.visible(l, m.whose)).map((l) => l.ref).sort());
  const python = `import json, sys
sys.path.insert(0, ${JSON.stringify(here)})
from adapters.store_todoist import has
from core.mixes import holds
d = json.load(sys.stdin)
projects = {p["value"] for p in d["board"]["facets"]["projects"]}
tasks = [(i["id"], {"seen": {"has": has(i, c, projects)}}) for c, l in d["board"]["columns"].items() if c != "done" for i in l]
print(json.dumps([sorted(n for n, t in tasks if holds(m, t)) for m in d["mixes"]]))`;
  const got = JSON.parse(execFileSync("python3", ["-c", python], { input: JSON.stringify({ board, mixes }), encoding: "utf8" }));
  assert.deepEqual(got, shown);
  assert.ok(shown.filter((s) => s.length).length > 15);
});

test("a task is in the project Hermes says it is under, and a label with no note shows in words", () => {
  const task = (id, more) => ({ id, title: id, topics: [], area: "financial", n: 1, ...more });
  const board = { facets: { projects: [{ value: "shed", label: "Shed" }] }, columns: { todo: [
    task("t1", { topics: ["credit-cards", "review"], under: "credit-cards" }), task("t2", { topics: ["shed"], under: "shed" }), task("t3", { topics: ["shed"] })] } };
  assert.deepEqual(list.boardTasks(board).map((t) => [t.project, t.topics]),
    [["credit-cards", ["credit-cards", "review"]], ["shed", []], ["shed", []]]); // the last: an older Hermes
  const cards = { projects: [], items: [{ id: "t:t1", kind: "task", task: "t1", project: null, under: "credit-cards", needs: true, title: "t1" }], snoozed: [] };
  const d = { queue: [], questions: [], board, cards };
  assert.equal(list.needs(d)[0].project, "Credit cards");
  assert.equal(list.needs(d)[0].projectId, "project:credit-cards");
  assert.equal(list.taskGroups(d).flatMap((g) => g.rows).find((r) => r.ref === "t1").project, "Credit cards");
  assert.equal(list.whoseLabel(d, { kind: "project", value: "project:credit-cards" }), "Credit cards");
});

test("long text is cut with an ellipsis, and a bad time is empty", () => {
  assert.equal(list.clip("abcdef", 4), "abc…");
  assert.equal(list.ago("nonsense"), "");
});

test("an answer made from a card, run on a practice record, starts the task's next run", { timeout: 60000 }, async (t) => {
  const home = realpathSync(mkdtempSync(`${tmpdir()}/list-`));
  t.after(() => rmSync(home, { recursive: true, force: true, maxRetries: 20 }));
  const repo = `${home}/repo`;
  mkdirSync(`${home}/config`);
  const git = (...a) => execFileSync("git", ["-C", repo, "-c", "user.name=t", "-c", "user.email=t@t", ...a], { stdio: "pipe" });
  execFileSync("git", ["init", "-q", "-b", "main", repo]);
  writeFileSync(`${repo}/a.txt`, "one\n");
  git("add", "-A"); git("commit", "-qm", "first");
  writeFileSync(`${home}/config/settings.json`, JSON.stringify({ me: "jordy", machine: "mac", agent: "pretend", repos: { "made-up": { path: repo, test: "true" } } }));
  writeFileSync(`${home}/agent.py`, `import os, subprocess, sys, time
def job(*a): return subprocess.run([sys.executable, ${JSON.stringify(here)} + "/bin/job", *a], check=True, capture_output=True, text=True).stdout
task = job("task")
if "Answer from jordy" in task: job("end", "done", "Did it.")
else: job("ask", "Show the commit too?", "--yesno"); open(os.environ["HOME"] + "/asked", "w").close(); time.sleep(5)
`);
  const env = { HOME: home, PATH: process.env.PATH, TMPDIR: process.env.TMPDIR, GI_STATE: `${home}/state`, GI_CONFIG: `${home}/config`,
    GI_PRETEND: `${home}/agent.py`, PYTHONDONTWRITEBYTECODE: "1", GLOBAL_INBOX_LOCKED: "1" };
  const gi = (...a) => spawnSync("python3", [`${here}bin/gi`, ...a], { env, encoding: "utf8", timeout: 30000 });
  assert.equal(gi("add", "Do it", "--repo", "made-up").status, 0);
  const worker = spawn("python3", [`${here}bin/gi`, "run"], { env, stdio: "ignore" });
  try {
    const until = async (look) => { for (let i = 0; i < 200; i++) { const got = look(); if (got) return got; await new Promise((r) => setTimeout(r, 50)); } assert.fail("never happened"); };
    await until(() => existsSync(`${home}/asked`));
    const questions = await until(() => { const q = JSON.parse(gi("questions", "--json").stdout); return q.length ? q : null; });
    const state = { questions, queue: JSON.parse(gi("queue", "--json").stdout) };
    const c = list.card(state, `q:${questions[0].id}`, null);
    const args = list.command("answer", c, c.answers[0].value); // the Yes button
    assert.deepEqual(args, ["answer", "--via", "screen", "1", "yes"]);
    const r = gi(...args);
    assert.equal(r.status, 0, r.stdout + r.stderr);
    await until(() => existsSync(`${home}/state/runs/t1-2/pid`));
    assert.match(readFileSync(`${home}/state/runs/t1-2/job/task.md`, "utf8"), /\n\*\*Answer from jordy:\*\*\n\n> yes\n/);
    assert.match(readFileSync(`${home}/state/record.jsonl`, "utf8"), /"kind": "answer".*"via": "screen"/);
    // A refused answer is gi's own words, which the screen shows as they come
    const again = gi(...args);
    assert.notEqual(again.status, 0);
    assert.match(again.stderr + again.stdout, /already answered/);
  } finally {
    // it writes in the folder until it has stopped, so the folder may only go after that
    const stopped = worker.exitCode === null && worker.signalCode === null ? new Promise((r) => worker.once("exit", r)) : null;
    worker.kill("SIGINT");
    await stopped;
  }
});

// ---- Today's cards beside the agents' questions ----
import { both, cards as todaysCards, questions as asked, queue as queued } from "./needs_fixture.mjs";

test("the number is both lists together, with no id twice, and snoozed cards are counted apart", () => {
  const mine = todaysCards.items.filter((i) => i.needs).length;
  assert.equal(mine, 7); // the fixture's own count, one not due is left out
  assert.equal(list.counts(both).needs, asked.length + mine);
  const ids = list.lines(both, "needs").map((l) => l.id);
  assert.equal(new Set(ids).size, ids.length);
  assert.equal(list.counts(both).snoozed, 2);
  assert.ok(!ids.some((id) => id.includes("t9104") || id.includes("t9105")), "a card not due, or snoozed, is not in the list");
  assert.equal(list.needsLabel(both), String(asked.length + mine));
});

test("a Todoist task an agent is already asking about shows once, as the agent's question", () => {
  const data = { ...both, queue: queued.map((t) => (t.id === "t4" ? { ...t, attrs: { ...t.attrs, ref: "t9101" } } : t)), questions: asked.map((q) => (q.id === "20261220-mac-4af6aeea" ? q : q)) };
  const lines = list.lines(data, "needs").map((l) => l.id);
  assert.ok(lines.includes("q:20261220-mac-4af6aeea"));
  assert.ok(!lines.includes("c:t:t9101"), "the card for that Todoist task is not drawn a second time");
  assert.equal(new Set(lines).size, lines.length);
});

test("a list that didn't load leaves the other, and says which failed and why", () => {
  const noCards = { ...both, cards: null, failed: { cards: "task-session cards exited 1" } };
  assert.equal(list.lines(noCards, "needs").length, asked.length);
  assert.match(list.failedWords(noCards), /Couldn't read today's cards \(no reason given\)\. Showing the agents' questions and the agents' tasks only/);
  assert.equal(list.needsLabel(noCards), `${asked.length}?`);
  const noAsks = { ...both, questions: null, failed: { questions: "gi: can't read the record" } };
  assert.equal(list.lines(noAsks, "needs").length, 7);
  assert.match(list.failedWords(noAsks), /agents' questions \(can't read the record\)\. Showing .*today's cards/);
  assert.equal(list.failedWords(both), null);
  const none = { questions: null, queue: null, cards: null, failed: { questions: "x", queue: "x", cards: "y" } };
  assert.deepEqual(list.lines(none, "needs"), []);
  assert.match(list.failedWords(none), /Nothing to show/);
});

test("turned off, today's cards add nothing and nothing is called failed", () => {
  const off = { ...both, cards: null };
  assert.equal(list.counts(off).needs, asked.length);
  assert.equal(list.failedWords(off), null);
});

const withChange = { ...both, cards: filled({ ...both.cards, items: both.cards.items.map((i) => (i.id === "q:bandroom:quote" ? { ...i, buttons: undefined, ask: "choose", choices: ["Approve", "No"], actions: [...i.actions, "see"] } : i)) })[0] };
test("every kind of today's card has one design: its own answers, the words box, then the standard buttons", () => {
  const draw = (id) => list.card(both, `c:${id}`, null);
  const choose = draw("q:bandroom:colour");
  assert.deepEqual(choose.answers.map((a) => a.label), ["warm white", "grey", "neither of those"]);
  assert.deepEqual(choose.standard.map((s) => s.label), ["Put off", "Talk it through in its session"]);
  assert.deepEqual([choose.before.map((m) => m.who), choose.said.map((m) => m.who), choose.waits], [["claude"], ["You"], "Being answered. The reply comes here."]);
  assert.deepEqual(draw("q:bandroom:quote").answers.map((a) => a.label), ["Yes", "No"]);
  assert.deepEqual(draw("q:bandroom:try").answers.map((a) => a.label), ["It works"]);
  assert.deepEqual(draw("q:bandroom:try").standard.map((s) => s.label), ["Put off"]); // no task, so no session to go to
  assert.deepEqual(draw("q:bandroom:free").answers, []);
  const small = list.card(withChange, "c:q:bandroom:quote", null); // A small change made in a copy
  assert.deepEqual([small.answers.map((a) => a.label), small.standard.map((s) => s.label)], [["Approve", "No"], ["Put off", "See the change"]]);
  assert.deepEqual([list.command("see", small), list.command("answer", small, "Approve")], [["room-see", "bandroom:quote"], ["answer", "bandroom:quote", "Approve"]]);
  const plan = draw("q:global-inbox:plan-49");
  assert.deepEqual(plan.answers.map((a) => a.label), ["Approve"]); // the word of the bar under the plan's text
  assert.deepEqual([plan.words.label, plan.words.placeholder], ["Send feedback", "A change, a question, anything. Or leave it empty."]);
  assert.equal(plan.bullets.length, 2);
  const rows = (id) => { const { show, more } = draw(id).rows; return [show.map((s) => s.label), more.map((s) => s.label)]; };
  assert.deepEqual(rows("t:t9101"), [["Done", "I'm on it", "Put off", "Start with Claude"], ["Wait until", "Date", "Place", "Hand to the front desk", "Run unattended", "Send feedback", "Open in Todoist"]]);
  assert.deepEqual(rows("t:t9103"), [["Done", "Put off", "Go to session"], ["Wait until", "Date", "Place", "Send feedback", "Open in Todoist"]]);
  assert.equal(draw("t:t9103").kind, "subtask for you");
  assert.equal(list.card(both, "c:t:nope", null), null);
  assert.equal(choose.project, "Bandroom remodel");
  assert.equal(choose.looked, ""); // asked before that change
  const looked = structuredClone(both);
  looked.cards.items.find((i) => i.id === "q:bandroom:colour").looked = "the notes";
  assert.equal(list.card(looked, "c:q:bandroom:colour", null).looked, "Looked at first: the notes");
});

test("each button of a card runs the task-session command the live panel runs; a gi card runs gi", () => {
  const run = (id, action, w) => list.command(action, list.card(both, `c:${id}`, null), w);
  assert.deepEqual(run("q:bandroom:colour", "answer", "grey"), ["answer", "bandroom:colour", "grey"]);
  assert.deepEqual(run("q:bandroom:colour", "discuss", "why grey?"), ["talk", "bandroom:colour", "why grey?"]);
  const exact = { tool: "task-session", key: "bandroom:colour", item: { version: "c1" } }; // the very card on the screen, never a newer one under the same key
  assert.deepEqual(list.command("answer", { ...exact, item: {}, record: "p1" }, "Approve"), ["answer", "p1", "Approve"]); // an older `task-session` gives a plan `record` only
  for (const [action, words, want] of [["answer", "Grey", ["answer", "c1", "Grey"]], ["discuss", "why?", ["talk", "c1", "why?"]]]) assert.deepEqual(list.command(action, exact, words), want);
  assert.deepEqual(run("q:global-inbox:plan-49", "approve"), ["answer", "global-inbox:plan-49", "Approved"]);
  assert.deepEqual(run("t:t9101", "done"), ["done", "t9101"]);
  assert.deepEqual(run("t:t9101", "discuss", "later?"), ["talk-task", "t9101", "later?"]);
  assert.deepEqual(run("t:t9101", "snooze", "week"), ["snooze", "t:t9101", "week"]);
  assert.deepEqual(list.SNOOZES.map(([label]) => label), ["1 hour", "Tomorrow", "1 week", "1 month"]);
  assert.deepEqual(run("t:t9103", "go"), ["continue", "t9103"]);
  assert.deepEqual(run("t:t9101", "start"), ["open", "t9101"]); // A session of its own: `start` would send it to the front desk
  assert.deepEqual(run("t:t9101", "alone"), ["doing", "t9101"]);
  assert.deepEqual(run("t:t9101", "off"), ["doing", "t9101", "--off"]);
  assert.deepEqual(run("t:t9101", "backlog"), ["not-now", "t9101"]);
  assert.equal(run("q:bandroom:colour", "answer", "  "), null);
  assert.equal(run("q:bandroom:colour", "discuss", "  "), null); // feedback is never empty
  assert.equal(run("q:global-inbox:plan-49", "discuss"), null); // feedback needs words
  assert.equal(run("t:t9101", "discuss"), null);
  assert.equal(run("t:t9101", "snooze"), null);
  assert.equal(list.card(both, "c:t:t9101", null).tool, "task-session");
  assert.equal(list.card(both, "q:20261220-mac-4af6aeea", null).tool, "gi");
  assert.deepEqual(list.card(both, "q:20261220-mac-4af6aeea", null).standard, []); // gi can't snooze, discuss or go to a session yet
});

test("the saved `task-session cards` shape reads: three cards need Jordy, and each can be drawn", () => {
  const saved = shape("task-session-cards");
  const data = { questions: [], queue: [], cards: saved, failed: {} };
  const mine = list.lines(data, "needs");
  assert.equal(mine.length, saved.items.filter((i) => i.needs).length);
  for (const l of mine) assert.ok(list.card(data, l.id, null), l.id);
});

// ---- Whose, and back to the session ----------------------------------------------------------------------------

// A separate count, from the raw data with plain loops: which project each thing belongs to is written out here by hand
// (the fixture's projects: bandroom and garden are home, global-inbox is work; "made-up" and the rest are in no project list).
const AREA_OF = { bandroom: "home", garden: "home", "global-inbox": "work" };
const project_of = (s) => (s ?? "").replace(/^project:/, "");
function expectedCounts(d, whoseKind, whoseValue) {
  const inWhose = (proj) => {
    const p = project_of(proj);
    if (whoseKind === "all") return true;
    if (whoseKind === "area") return !!p && AREA_OF[p] === whoseValue;
    return !!p && p === project_of(whoseValue);
  };
  let questions = 0, cardsNeed = 0, tasks = 0;
  for (const q of d.questions) if (inWhose(q.project) && q.kind === "question") questions++;
  let asks = 0;
  for (const q of d.questions) if (inWhose(q.project)) asks++;
  for (const i of d.cards.items) if (i.needs && inWhose(i.project)) { cardsNeed++; if (i.kind === "question") questions++; }
  for (const t of d.queue) if (inWhose(t.attrs?.project)) tasks++;
  return { needs: asks + cardsNeed, tasks };
}

test("every what with every whose gives the lines a separate count gives, and Needs you's number is the same count", async () => {
  const { both } = await import("./needs_fixture.mjs");
  const opts = list.whoseOptions(both);
  const choices = [list.ALL, ...opts.areas, ...opts.projects].map((o) => (o === list.ALL ? o : { kind: o.kind, value: o.value }));
  assert.ok(opts.areas.length >= 2 && opts.projects.length >= 3, "the fixture has two areas and several projects");
  for (const w of choices) {
    const want = expectedCounts(both, w.kind, w.value);
    assert.equal(list.lines(both, "needs", 0, w).length, want.needs, `needs, ${w.kind} ${w.value}`);
    assert.equal(list.lines(both, "tasks", 0, w).length, want.tasks, `tasks, ${w.kind} ${w.value}`);
    assert.equal(list.counts(both, w).needs, want.needs);
    assert.equal(list.needsLabel(both, w), String(want.needs));
  }
  // An area's lines are the lines of its projects, and nothing else
  const home = opts.areas.find((a) => a.value === "home");
  const byProject = opts.projects.filter((p) => AREA_OF[project_of(p.value)] === "home")
    .reduce((n, p) => n + list.lines(both, "needs", 0, p).length, 0);
  assert.equal(list.lines(both, "needs", 0, home).length, byProject);
});

test("a project's area comes from the data: change the projects' area and the picker and the lines follow", async () => {
  const { both } = await import("./needs_fixture.mjs");
  const moved = { ...both, cards: { ...both.cards, projects: both.cards.projects.map((p) => (p.id === "project:garden" ? { ...p, area: "family" } : p)) } };
  assert.deepEqual(list.whoseOptions(moved).areas.map((a) => a.value), ["family", "home", "work"]);
  const fam = list.lines(moved, "needs", 0, { kind: "area", value: "family" });
  assert.deepEqual(fam.map((l) => l.title), ["Which tomatoes?"]);
  assert.deepEqual(list.lines(both, "needs", 0, { kind: "area", value: "family" }), []);
  // with the cards list gone (off or failed) there are no areas to pick, and every line is still under all
  const bare = { ...both, cards: null };
  assert.deepEqual(list.whoseOptions(bare).areas, []);
  assert.equal(list.lines(bare, "needs", 0).length, both.questions.length);
});

test("a card with no project is under all, in no area or project, and never lost", async () => {
  const { both } = await import("./needs_fixture.mjs");
  const loose = list.lines(both, "needs", 0).filter((l) => !l.projectId);
  assert.ok(loose.length >= 2, "the fixture's Todoist tasks have no project");
  for (const l of loose) assert.ok(list.visible(l, list.ALL) && !list.visible(l, { kind: "area", value: "home" }) && !list.visible(l, { kind: "project", value: "project:bandroom" }));
  const opts = list.whoseOptions(both);
  const sum = [...opts.projects].reduce((n, p) => n + list.lines(both, "needs", 0, p).length, 0);
  assert.equal(sum + loose.length, list.lines(both, "needs", 0).length, "every line is in one project or in none");
  // A gi card whose project the cards don't know has a project to pick and no area
  const odd = list.lines(both, "needs", 0).find((l) => l.project === "made-up");
  assert.equal(odd.area, "");
  assert.ok(opts.projects.some((p) => p.value === odd.projectId));
});

test("the picked whose stays in the options, a snoozed card is counted by whose, and empty lists name it", async () => {
  const { both } = await import("./needs_fixture.mjs");
  const none = { kind: "project", value: "project:nowhere" };
  assert.ok(list.whoseOptions(both, none).projects.some((p) => p.value === none.value));
  assert.equal(list.counts(both, list.ALL).snoozed, 2);
  assert.equal(list.counts(both, { kind: "project", value: "project:bandroom" }).snoozed, 1);
  assert.equal(list.counts(both, { kind: "area", value: "work" }).snoozed, 0);
  assert.equal(list.whoseLabel(both, { kind: "area", value: "home" }), "Home");
  assert.equal(list.whoseLabel(both, { kind: "project", value: "project:bandroom" }), "Bandroom remodel");
  assert.match(list.emptyWords("needs", "Garden"), /for Garden/);
  assert.equal(list.emptyWords("needs"), "Nothing waits for you.");
});

const tab = (id, index, name, active = false, named = true) => ({ id, index, name, named, active });
const spaces = (...tabs) => [{ id: "s1", name: "mynotes", active: true, tabs }];

test("Session: X goes to the tab Jordy came from; an ended one says so", () => {
  const here = [tab("t1", 1, "front desk"), tab("t2", 2, "impl"), tab("t3", 3, "Needs me", true)];
  // the shown tab is this one already: use what was remembered, else the tab just before
  assert.equal(list.cameFrom(spaces(...here), "t3", "t1"), "t1");
  assert.equal(list.cameFrom(spaces(...here), "t3", "gone"), "t2");
  // the shown tab is another one: that's where Jordy is
  assert.equal(list.cameFrom(spaces(tab("t1", 1, "a"), tab("t3", 3, "Needs me"), tab("t2", 2, "b", true)), "t3", "t1"), "t2");
  assert.equal(list.cameFrom(spaces(tab("t3", 1, "Needs me", true)), "t3", null), null);
  const ok = list.sessionButton(spaces(...here), "t2");
  assert.deepEqual([ok.alive, ok.label, ok.id], [true, "Session: impl", "t2"]);
  assert.equal(list.sessionButton(spaces(tab("t5", 1, "2", false, false)), "t5").label, "Session: mynotes");
  const gone = list.sessionButton(spaces(...here), "t9");
  assert.equal(gone.alive, false);
  assert.match(gone.ended, /has ended/);
  assert.match(list.sessionButton(spaces(...here), null).ended, /no session/i);
});

// --- the tasks of a whole board -------------------------------------------------------------------------------------------
const withBoard = (n = 150, extra = {}) => ({ questions: [], queue: [], cards: null, failed: {}, board: filled(makeBoard(n))[0], ...extra });

test("Tasks shows every open task of the board once, by state, in rank order; done ones only when asked for", () => {
  const d = withBoard();
  const g = list.taskGroups(d);
  assert.deepEqual(g.map((x) => x.name), ["Doing", "To do", "Waiting", "Backlog"]);
  const all = g.flatMap((x) => x.rows);
  assert.equal(all.length, 150 - 3); // 3 are done
  assert.equal(new Set(all.map((r) => r.id)).size, all.length);
  for (const x of g) assert.deepEqual(x.rows.map((r) => Number(r.id.slice(3))), x.rows.map((r) => Number(r.id.slice(3))).sort((a, b) => a - b));
  const done = list.taskGroups(d, { filters: [["state", "done"]], by: "none", sort: "rank" });
  assert.equal(done[0].rows.length, 3);
});

test("attributes and their values come from the board, so a new facet needs no screen code", () => {
  const d = withBoard(40);
  d.board.facets.colours = ["red", "blue"];
  for (const t of d.board.columns.todo) t.colour = "blue";
  const a = list.attributes(d.board);
  assert.deepEqual(a.map((x) => x.key).slice(0, 2), ["state", "area"]);
  const colour = a.find((x) => x.key === "colour");
  assert.deepEqual(colour.values.map((v) => v.value), ["red", "blue"]);
  const rows = list.taskGroups(d, { filters: [["colour", "blue"]], by: "none", sort: "rank" })[0].rows;
  assert.equal(rows.length, d.board.columns.todo.length);
  assert.equal(list.taskGroups(d, { filters: [["agent", "agent"]], by: "none", sort: "rank" }).flatMap((g) => g.rows).length > 0, true);
});

test("filter, group and sort: each is checked against a count made another way", () => {
  const d = withBoard();
  const open = Object.entries(d.board.columns).filter(([k]) => k !== "done").flatMap(([, l]) => l);
  const phone = list.taskGroups(d, { filters: [["context", "phone"]], by: "none", sort: "rank" }).flatMap((g) => g.rows);
  assert.equal(phone.length, open.filter((t) => t.context === "phone").length);
  const small = list.taskGroups(d, { filters: [["minutes", 30]], by: "none", sort: "rank" }).flatMap((g) => g.rows);
  assert.equal(small.length, open.filter((t) => t.minutes !== null && t.minutes <= 30).length);
  const both = list.taskGroups(d, { filters: [["minutes", 30], ["context", "phone"]], by: "none", sort: "rank" }).flatMap((g) => g.rows);
  assert.equal(both.length, open.filter((t) => t.minutes !== null && t.minutes <= 30 && t.context === "phone").length);
  const byArea = list.taskGroups(d, { filters: [], by: "area", sort: "priority" });
  assert.equal(byArea.reduce((n, g) => n + g.rows.length, 0), open.length);
  const prios = byArea[0].rows.map((r) => open.find((t) => `b:${t.id}` === r.id).priority);
  assert.deepEqual(prios, [...prios].sort((a, b) => a - b)); // sorted, ties in rank order
  assert.deepEqual(list.taskGroups(d, { filters: [["context", "nowhere"]], by: "none", sort: "rank" }), []);
});

test("every column of Tasks can be sorted by, and a view can be saved with each", () => {
  const d = withBoard(40), rows = (sort) => list.taskGroups(d, { ...list.PLAIN, by: "none", sort }, "2026-12-21")[0].rows;
  assert.deepEqual(Object.keys(list.COLUMN_SORT), ["who", "title", "project", "what", "when", "deadline"]);
  for (const key of Object.values(list.COLUMN_SORT)) assert.equal(full({ what: "task", order: key }).order, key);
  const titles = rows("title").map((r) => r.title);
  assert.deepEqual(titles, [...titles].sort((a, b) => a.localeCompare(b)));
  assert.deepEqual([...new Set(rows("state").map((r) => r.what))], ["Doing", "To do", "Waiting", "Backlog"]); // the order the groups have
  const projects = rows("project").map((r) => r.project);
  assert.deepEqual(projects.slice(0, projects.indexOf("")), projects.filter(Boolean).sort((a, b) => a.localeCompare(b)));
});

test("a task an agent has shows once, as the agent's line; the agent's tasks that are not in Todoist follow, unfiltered only", () => {
  const d = withBoard(20, { queue: [
    { id: "t1", title: "same one", state: "doing", agent: "claude", attrs: { project: "bandroom", ref: "t1002" }, waits_for: null },
    { id: "t2", title: "local only", state: "waiting", agent: "codex", attrs: { project: "garden" }, waits_for: { kind: "person" } }] });
  const rows = list.taskGroups(d).flatMap((g) => g.rows);
  assert.equal(rows.filter((r) => r.ref === "t1002").length, 1);
  assert.equal(rows.find((r) => r.ref === "t1002").id, "t:t1"); // the agent's own line and card
  assert.equal(rows.find((r) => r.ref === "t1002").who, "claude");
  assert.equal(rows.filter((r) => r.title === "local only").length, 1);
  assert.equal(list.taskGroups(d).at(-1).name, "Agents' tasks not in Todoist");
  assert.equal(list.taskGroups(d, { filters: [["area", "home"]], by: "none", sort: "rank" }).flatMap((g) => g.rows).some((r) => r.title === "local only"), false);
});

test("150 tasks are fast to work out and to count, and the whose picker counts them all", () => {
  const d = withBoard(150);
  const t0 = performance.now();
  list.taskGroups(d); list.counts(d); list.whoseOptions(d); list.lines(d, "tasks");
  for (let i = 0; i < 20; i++) list.taskGroups(d, { filters: [["context", "phone"]], by: "area", sort: "due" });
  assert.ok(performance.now() - t0 < 300, `took ${performance.now() - t0} ms`);
  assert.equal(list.counts(d).tasks, 147);
  const whose = { kind: "area", value: "home" };
  assert.equal(list.lines(d, "tasks", Date.now(), whose).length, list.taskGroups(d).flatMap((g) => g.rows).filter((r) => r.area === "home").length);
});

test("a task card: its attributes read from data, Done and Move to backlog and Wait run what the Tasks panel runs", () => {
  const d = withBoard(40);
  const c = list.card(d, "b:t1002", null);
  assert.equal(c.tool, "task-session");
  assert.deepEqual(c.attrs.map((a) => a.name), list.attributes(d.board).map((a) => a.key));
  assert.deepEqual(list.command("done", c, "-"), ["done", "t1002"]);
  assert.deepEqual(list.command("backlog", c, "-"), ["not-now", "t1002"]);
  assert.deepEqual(list.command("wait", c, "2026-12-30"), ["waiting", "t1002", "2026-12-30"]);
  assert.equal(list.command("wait", c, "next week"), null);
  assert.equal(list.card(d, "b:nope", null), null);
  const backlog = list.card(d, `b:${d.board.columns.backlog[0].id}`, null);
  const labels = (x) => [...x.rows.show, ...x.rows.more].filter((s) => !["pause", "unattended", "desk", "store", "wait", "due", "context"].includes(s.id)).map((s) => s.label), first = (state, more = () => true) => list.card(d, `b:${d.board.columns[state].find(more).id}`, null);
  assert.deepEqual(labels(backlog), ["Bring it back", "Done", "Go to session", "Send feedback"]); // already in the backlog; and not under Needs you, so nothing to put off
  assert.deepEqual(labels(first("backlog", (t) => t.actions.length === 2)), ["Bring it back", "Done", "Start with Claude", "Send feedback"]);
  assert.deepEqual(labels(c), ["Done", "I'm on it", "Put off", "Start with Claude", "Send feedback"]); // it has a date
  assert.deepEqual(labels(first("doing", (t) => t.actions[0] === "start")).slice(0, 4), ["Done", "Not on it", "Put off", "Start with Claude"]);
  assert.ok(!labels(first("doing")).includes("I'm on it"));
  assert.deepEqual([list.command("start", c, "-"), list.command("alone", c, "-"), list.command("snooze", c, "day"), list.command("discuss", c, "")],
    [["open", "t1002"], ["doing", "t1002"], ["snooze", "t:t1002", "day"], null]);
  const until = Date.parse("2026-12-23T06:00:00"), asleep = { ...d, cards: { snoozed: [{ id: "t:t1002", until }] } };
  assert.match(list.card(asleep, "b:t1002", null).when, /put off until 2026-12-23 06:00$/);
  const done = list.card(d, `b:${d.board.columns.done[0].id}`, null);
  assert.deepEqual([done.answers, done.words, done.standard, done.rows], [[], null, [], { show: [], more: [] }]);
});

test("no button but the task card's own `agent` choice gives a task to an agent", () => {
  const d = withBoard(40);
  const c = list.card(d, "b:t1002", null);
  const every = ["done", "backlog", "wait", "answer", "approve", "discuss", "go", "start", "alone", "close", "stop", "snooze", "label", "agent", "agent-claude"]
    .flatMap((a) => [list.command(a, c, "2026-12-30"), list.command(a, c, "agent"), list.command(a, c, "@agent")]);
  for (const args of every.filter(Boolean)) {
    assert.ok(["done", "not-now", "waiting", "answer", "talk-task", "continue", "open", "doing", "snooze"].includes(args[0]), `unexpected command ${args.join(" ")}`);
    assert.ok(!args.some((x) => /\blabel\b|todoist-ops/.test(String(x))), args.join(" "));
  }
});

const withAgents = { status: { ...shape("gi-status"), task: null } };

test("a task card changes an attribute with `task-session set`, only to a value it offers; an agent only as the screen's own click", () => {
  const d = withBoard(40, withAgents);
  const c = list.card(d, "b:t1002", null);
  const offered = (name) => c.attrs.find((a) => a.name === name).choices?.map((o) => o.value) ?? null;
  assert.equal(offered("state"), null);
  assert.deepEqual(offered("agent"), ["agent", "agent-claude", "agent-pretend", "none"]);
  assert.deepEqual(list.command("set", c, ["priority", "1"]), ["set", "t1002", "priority", "1"]);
  assert.deepEqual(list.command("set", c, ["agent", "agent-claude"]), ["set", "t1002", "agent", "agent-claude", "--via", "screen"]);
  assert.deepEqual(list.command("set", c, ["due", "2027-01-31"]), ["set", "t1002", "due", "2027-01-31"]);
  for (const bad of [["priority", "5"], ["due", "soon"], ["area", "2027-01-31"], ["state", "done"], ["colour", "red"], ["topic", "agent"], ["topic", "gmail"], "agent", undefined]) assert.equal(list.command("set", c, bad), null, String(bad));
  const done = list.card(d, `b:${d.board.columns.done[0].id}`, null);
  assert.ok(done.attrs.every((a) => !a.choices));
  const backlog = list.card(d, `b:${d.board.columns.backlog[0].id}`, null);
  assert.equal(backlog.attrs.find((a) => a.name === "due").choices, null);
  assert.equal(list.card(withBoard(40), "b:t1002", null).attrs.find((a) => a.name === "agent").choices, null); // gi didn't say which agents there are
});

test("what the card offers is what `task-session set` takes", () => {
  const src = ["bin/task-session", "commands/cmd_board.py"].map((f) => readFileSync(`${here}${f}`, "utf8")).join("\n");
  const words = (name) => [...src.match(new RegExp(`^${name} = \\((.*?)\\)`, "m"))[1].matchAll(/"([^"]+)"/g)].map((m) => m[1]);
  const c = list.card(withBoard(40, withAgents), "b:t1002", null);
  const offered = (name) => c.attrs.find((a) => a.name === name).choices.map((o) => o.value);
  for (const [name, key] of [["CONTEXTS", "context"], ["MINUTES", "minutes"], ["AREAS", "area"]]) assert.deepEqual(offered(key), words(name));
  assert.deepEqual(c.attrs.map((a) => a.name).filter((n) => !["state", "deadline"].includes(n)).sort(), words("CHANGES").sort());
  assert.equal(list.NOT_TOPIC.source, `^(?:${src.match(/^NOT_TOPIC = re\.compile\(r"(.*)", re\.I\)/m)[1]})$`);
});

test("outside the backlog a project's label comes among the topics; it is the project, and `agent` is the agent", () => {
  const d = withBoard(12);
  Object.assign(d.board.columns.doing[0], { project: null, topics: ["doing", "garden", "review", "agent-codex"] });
  const t = list.boardTasks(d.board).find((x) => x.state === "doing");
  assert.deepEqual([t.project, t.topics, t.agent], ["garden", ["review"], "agent-codex"]);
});

test("a task closed here says so while its tick waits, and offers no Done until it can't be told", () => {
  const ticks = (state) => ({ status: { ...withAgents.status, ticks: state ? [{ task: "t1", ref: "t1002", state }] : [] } });
  const at = (state) => { const d = withBoard(40, ticks(state)); return [list.card(d, "b:t1002", null), list.taskGroups(d).flatMap((g) => g.rows).find((r) => r.ref === "t1002").what]; };
  for (const s of ["waiting", "sending"]) {
    const [c, what] = at(s);
    assert.match(c.tick, /You closed this one.*waits/);
    assert.deepEqual([c.answers, c.standard, c.words, what], [[], [], null, "closed, tick waits"]);
  }
  const [c, what] = at("unsure");
  assert.match(c.tick, /can't be told/);
  assert.deepEqual([c.answers.map((a) => a.label), what], [["Done"], "ticked? unsure"]);
  assert.equal(at(null)[0].tick, "");
});

test("`gi look` is wanted only for a line that waits or an agent's task ticked in Todoist, and never beside a worker", () => {
  const d = withBoard(80, withAgents), gone = d.board.columns.done[0].id;
  assert.equal(list.wantsLook(d), false);
  assert.equal(list.wantsLook({ ...d, status: { ...d.status, unsent: 1 } }), true);
  const queue = [{ id: "t1", title: "x", state: "waiting", attrs: { ref: gone } }];
  assert.equal(list.wantsLook({ ...d, queue }), true);
  assert.equal(list.wantsLook({ ...d, queue: [{ ...queue[0], attrs: { ref: "t1002" } }] }), false);
  assert.equal(list.wantsLook({ ...d, queue, status: { ...d.status, task: "t2" } }), false);
  assert.equal(list.wantsLook({ ...d, status: null }), false);
});

test("the add box posts a line, and says what its answers mean", async () => {
  const seen = [];
  const server = createServer((req, res) => {
    let body = "";
    req.on("data", (c) => (body += c));
    req.on("end", () => { seen.push([req.method, req.url, req.headers["x-dash"], body]); res.setHeader("content-type", "application/json"); res.end(req.url.includes("?id=") ? '{"sorted":true,"text":"Home: hose"}' : '{"id":"c1"}'); });
  });
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const base = `http://127.0.0.1:${server.address().port}`;
  const q = list.captureRequest("Buy a hose", base);
  const r = await fetch(q.url, q.options);
  assert.deepEqual(list.captureOutcome(r.status, await r.json()), { id: "c1", said: list.SORTING });
  assert.deepEqual(seen[0], ["POST", "/api/capture", "1", '{"text":"Buy a hose"}']);
  assert.equal((await (await fetch(list.captureCheck("c1", base))).json()).sorted, true);
  server.close();
  assert.equal(list.captureOutcome(400, { error: "no text" }).said, "Not saved: no text");
  assert.equal(list.captureOutcome(500, null).said, list.MAYBE); // it may have landed: never sent again by itself
  assert.equal(list.captureOutcome(200, {}).bad, true);
});

test("when Todoist can't be reached the last list stays, with its age, and says why; without one it says so", () => {
  const d = withBoard(20, { failed: { board: "task-session board exited 1: No route to host" }, boardAge: 7 * 60000 });
  const words = list.failedWords(d);
  assert.match(words, /Todoist can't be reached/);
  assert.match(words, /7 min old/);
  assert.match(words, /nothing is written/);
  assert.ok(list.taskGroups(d).length > 0);
  const none = { questions: [], queue: [], cards: null, board: null, failed: { board: "No route to host" } };
  assert.match(list.failedWords(none), /Couldn't read Todoist's tasks/);
  assert.equal(list.failedWords(withBoard(5)), null);
});

test("the lean copy kept between openings drops the long text and still draws the list", () => {
  const board = makeBoard(30);
  const lean = list.lean(board);
  assert.ok(JSON.stringify(lean).length < JSON.stringify(board).length);
  assert.deepEqual(list.taskGroups({ ...withBoard(0), board: lean }).map((g) => g.rows.length), list.taskGroups(withBoard(0, { board })).map((g) => g.rows.length));
});

test("without a board the Tasks word is the agents' queue, as before", () => {
  const d = { questions: [], queue: data.queue, failed: {} };
  assert.deepEqual(list.lines(d, "tasks").map((r) => r.id), data.queue.map((t) => `t:${t.id}`));
});

// --- Messages, and the deadline -------------------------------------------------------------------------------------
const talked = { ...lists, cards: lostCards, said };
const messageLines = (d, talk, whose, now) => list.messagesOf(d, talk, whose).map((m) => list.messageLine(d, m, now));
const noon = Date.parse("2026-12-21T12:00:00-06:00");

test("the readers take the saved shapes of both commands", () => {
  const d = { ...lists, said: { mine: shape("task-session-messages"), agents: shape("gi-messages"), failed: {} } };
  const lines = [...messageLines(d), ...messageLines(d, { ...list.TALK, agents: true })];
  assert.equal(lines.length, d.said.mine.messages.length + d.said.agents.length);
  for (const l of lines) assert.ok(list.card(d, l.id, null).title);
});

test("Messages: both lists, newest first, each with where it went and what became of it; agents among themselves only when asked", () => {
  const rows = messageLines(talked, list.TALK, list.ALL, noon);
  assert.deepEqual(rows.map((r) => [r.id, r.who, r.what]), [
    ["m:s:lost", "you → session", "ended, no answer"], ["m:s:open", "you → session", "no answer yet"], ["m:g:g2", "codex → you", "question"], ["m:g:g1", "you → codex", "answered"],
    ["m:g:g3", "sam → codex", "not used"], ["m:s:came", "you → session", "answered"], ["m:s:sent", "you → session", "handed over"], ["m:s:held", "you → session", "held"],
    ["m:s:saved", "you → session", "not picked up yet"], ["m:s:over", "you → session", "dealt with"], ["m:s:reply", "session → you", "reply"]]);
  assert.deepEqual(rows.filter((r) => r.needs).map((r) => r.id), ["m:s:lost"]);
  assert.deepEqual([rows[0].when, rows[0].project, rows[0].mark], ["5m", "Bandroom remodel", "person"]);
  const between = { ...list.TALK, agents: true };
  assert.deepEqual(messageLines(talked, between).map((r) => r.id), ["m:s:wire", "m:g:g4"]);
  assert.deepEqual([list.talkers(talked, list.TALK), list.talkers(talked, between)], [["codex", "sam", "session"], ["claude", "codex", "front desk", "session"]]);
  assert.deepEqual(messageLines(talked, { ...list.TALK, who: "codex" }).map((r) => r.id), ["m:g:g2", "m:g:g1", "m:g:g3"]);
  assert.deepEqual(messageLines(talked, list.TALK, { kind: "project", value: "project:garden" }).map((r) => r.id), ["m:g:g2", "m:g:g1", "m:s:sent", "m:s:saved", "m:s:reply"]);
});

test("messages change no number", () => {
  assert.deepEqual(list.counts(talked), list.counts({ ...talked, said: undefined }));
  assert.deepEqual(list.counts({ ...talked, said: { mine: null, agents: null, failed: { mine: "x", agents: "y" } } }), list.counts(talked));
});

test("a message's card says which session has it, if it is open, and what came back; Send again only while its card is up", () => {
  const c = list.card(talked, "m:s:lost", null, noon);
  assert.deepEqual([c.title, c.text], ["Which PDFs?", "Make both PDFs"]);
  assert.deepEqual(c.bullets, ["The session got it, and ended without answering.", "Session “Make the plans”: ended"]);
  assert.deepEqual(list.command(c.standard[0].action, c), ["resume", said.mine.messages[0].session.id]);
  assert.deepEqual([list.command("again", c), list.command("enough", c)], [["again", "lost"], ["enough", "lost"]]);
  assert.deepEqual(c.answers.map((a) => a.id), ["again", "enough"]);
  assert.deepEqual(list.card(talked, "m:s:over", null, noon).answers, []); // that one is settled
  assert.deepEqual(c.before.map((m) => [m.who, m.text]), [["you", "Which colour?\nred"], ["session", "Painted."]]);
  const open = list.card(talked, "m:s:open", null, noon);
  assert.deepEqual([open.standard[0].label, open.bullets[1], open.answers, open.came], ["Go to session", "Session “Paint”: still open", [], null]);
  assert.deepEqual(list.card(talked, "m:s:came", null, noon).came, { text: "Painted.", when: "28m" });
  assert.deepEqual(list.card(talked, "m:s:saved", null, noon).standard, []);
  const g = list.card(talked, "m:g:g2", null, noon);
  assert.deepEqual([g.standard.map((s) => s.action), g.before.map((m) => m.text)], [["show-task"], ["Paint the fence\nYours now.", "Paint the fence\nPaint the fence"]]);
  assert.equal(list.command("open", g), null);
  assert.equal(list.card(talked, "m:s:nope", null, noon), null);
});

test("an answer nobody answered is a card that needs Jordy, with its own buttons and no box", () => {
  assert.equal(list.counts(talked).needs, list.counts(lists).needs + 1);
  const l = list.needs(talked).find((x) => x.id === "c:a:lost");
  assert.deepEqual([l.title, l.what, l.project], ["Which PDFs?\nYou answered: Make both PDFs", "no answer", "Bandroom remodel"]);
  const c = list.card(talked, l.id, null, noon);
  assert.deepEqual([c.answers.map((a) => a.label), c.standard.map((a) => a.label), c.words], [["Send again", "No answer needed"], ["Put off", "Go to session"], null]);
  assert.deepEqual([list.command("again", c), list.command("enough", c), list.command("snooze", c, "day"), list.command("go", c)],
    [["again", "lost"], ["enough", "lost"], ["snooze", "a:lost", "day"], ["continue", "t1002"]]);
});

test("a task's card has what was said about it", () => {
  const c = list.card({ ...talked, board: makeBoard(12) }, "b:t1002", null, noon);
  assert.deepEqual(c.before.map((m) => [m.who, m.kind, m.text, m.when]), [["you", "answered", "Which colour?\nred", "30m"], ["session", "answer", "Painted.", "28m"], ["you", "ended, no answer", "Which PDFs?\nMake both PDFs", "5m"]]);
});

test("pages of messages: all of them are reachable, and a page past the end is the last one", () => {
  const rows = messageLines({ ...lists, said: manySaid(120) });
  const pages = [0, 1, 2].map((n) => list.pageOf(rows, n));
  assert.deepEqual(pages.flatMap((p) => p.rows), rows);
  assert.deepEqual(pages.map((p) => [p.newer, p.older]), [[null, 1], [0, 2], [1, null]]);
  assert.equal(pages[1].words, `51–100 of ${rows.length}`);
  assert.deepEqual(list.pageOf(rows, 9), pages[2]);
  assert.deepEqual(list.pageOf([], 3), { rows: [], words: "", newer: null, older: null });
});

test("a list of messages that wasn't read is named, and the other one shows", () => {
  const d = { ...lists, said: { ...said, agents: null, failed: { agents: "gi: can't read the record\nmore" } } };
  assert.match(list.saidFailed(d), /agents' queue \(can't read the record\)\. Showing the rest only/);
  assert.ok(messageLines(d).length);
  assert.equal(list.saidFailed(talked), null);
  assert.equal(list.failedWords(d), null); // Needs you is whole all the same
});

test("the deadline is beside the date in the list and on the card, and can be filtered, grouped and sorted by", () => {
  const d = withBoard(40);
  const rows = (view = list.PLAIN) => list.taskGroups(d, view, "2026-12-21").flatMap((g) => g.rows);
  const late = rows().find((r) => r.ref === "t1001");
  assert.deepEqual([late.when, late.deadline], ["3d late", "12-31"]);
  assert.equal(rows().find((r) => r.ref === "t1003").deadline, "1d late");
  assert.equal(list.card(d, "b:t1001", null).when, "due 2026-12-18 · deadline 2026-12-31");
  const attr = list.card(d, "b:t1001", null).attrs.find((a) => a.name === "deadline");
  assert.deepEqual([attr.value, attr.choices], ["2026-12-31", null]); // shown, not changed here
  const by = (more) => rows({ ...list.PLAIN, by: "none", ...more });
  assert.ok(by({ filters: [["deadline", "2026-12-25"]] }).length && by({ filters: [["deadline", "2026-12-25"]] }).every((r) => r.deadline === "1d late"));
  const sorted = by({ sort: "deadline" }).map((r) => r.deadline);
  assert.equal(sorted[0], "1d late");
  assert.equal(sorted.at(-1), "");
  assert.equal(list.filterWords(d.board, { filters: [["deadline", "2026-12-25"]] }), "deadline by 2026-12-25");
  const today = list.card(lists, "c:t:t9101", null);
  assert.deepEqual([today.due, today.deadline], ["2026-12-18", "2026-12-31"]);
});
