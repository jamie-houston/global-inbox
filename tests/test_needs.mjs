// The buttons of the "Needs me" tab, pressed without Herdr (mail_harness.mjs): two cards at once, saved mixes, Start and Stop.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { open } from "./mail_harness.mjs";
import { both, cards, lostCards, makeBoard, manySaid, said, status } from "./needs_fixture.mjs";

const idle = { ...status, queue: null, task: null, lines: ["15:02  t1 started: Fix it"], last: [] };
const { PLAIN } = await import("../screens/task-list/list-shape.js");
const mix = { ...PLAIN, name: "--agent $(x)", what: "task", area: "home", group: "status", filters: [["agent", "*"]] };

/** The tab on made-up lists. `held[command]` is a promise that command waits for; `answers[command]` its result. */
async function tab(word, lists = {}, herdr = {}) {
  const held = {}, answers = {}, now = { questions: both.questions, queue: both.queue, status: idle, cards, board: makeBoard(12), messages: said, mail: { snoozed: {} }, jobs: { server: null, macs: [] }, show: [], "projects-at-a-glance": {}, ...lists };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => {
    if (args[0] === "messages" && now.messages) { const own = now.messages[cmd.endsWith("/gi") ? "agents" : "mine"]; return own ? { code: 0, stdout: JSON.stringify(own), stderr: "" } : { code: 1, stdout: "", stderr: "it broke" }; }
    if (args[0] in now) return { code: 0, stdout: JSON.stringify(now[args[0]]), stderr: "" };
    if (held[args[0]]) await held[args[0]];
    return { code: 0, stdout: "", stderr: "", ...answers[args[0]] };
  }, word, { views: [mix], ...herdr });
  await p.settle();
  p.view.unfolded.set("needs:all", 100); // all of them: the cut to five is tests/test_folds.mjs's
  const ran = () => globalThis.fake.ran.map(([, a]) => a).filter(([name]) => !(name in now));
  const hold = (name) => { let go; held[name] = new Promise((r) => { go = r; }); return () => { delete held[name]; go(); }; };
  return { ...p, now, answers, ran, hold };
}

test("two cards at once: each runs its own command, the other keeps its buttons, and neither can be pressed twice", async () => {
  const p = await tab("needs");
  const answered = p.hold("answer");
  p.click("row-c:q:bandroom:quote");
  p.view.inputs.get("c:q:bandroom:quote").set_value("half");
  p.click("row-c:q:bandroom:colour");
  p.view.cardRow.kept = null; // a card by itself: a row is tests/test_one_by_one.mjs's
  p.click("a-c-grey");
  assert.match(p.text(), /Working…/);
  assert.equal(p.find("a-c-grey"), undefined);
  p.view.press("answer", p.cx, "grey"); // A second press that got through all the same
  p.click("row-c:q:bandroom:quote"); // the same Todoist task, but another question
  p.view.cardRow.kept = null;
  assert.doesNotMatch(p.text(), /Working…/);
  p.click("s-snooze");
  assert.ok(p.find("z-day"));
  p.click("a-c-Yes");
  p.click("row-c:t:t9101");
  const talked = p.hold("talk-task");
  p.view.inputs.get("ask:c:t:t9101").set_value("why");
  p.click("s-discuss");
  assert.match(p.text(), /Working…/);
  assert.deepEqual(p.ran(), [["answer", "bandroom:colour", "grey"], ["answer", "bandroom:quote", "yes"], ["talk-task", "t9101", "why"]]);
  p.answers.answer = { code: 1, stderr: "not saved" };
  answered();
  await new Promise((r) => setTimeout(r, 20));
  assert.match(p.text(), /Working…/); // this card's own command still runs
  assert.match(p.view.notice, /^“Bandroom remodel”: not saved$/); // and the one that failed is named
  talked();
  await p.settle();
  assert.equal(p.view.busy.size, 0);
});

test("a card's delayed close waits only for its own command", async () => {
  const p = await tab("needs");
  const later = [];
  p.cx.timer.after = (ms, f) => { if (ms > 50) later.push([ms, f]); return { cancel() {} }; }; // not a draw's own step, to scroll
  const answered = p.hold("answer"), snoozed = p.hold("snooze");
  p.click("row-c:q:bandroom:colour");
  p.view.cardRow.kept = null; // a card by itself: a row is tests/test_one_by_one.mjs's
  p.click("a-c-grey");
  later.shift()[1](p.cx); // the answer's own 4 s
  const card = { board: true, task: "t1002", closes: "t1002", pick: "b:t1002", title: "x", tool: "task-session", item: { id: "t1002" } };
  p.view.finish(card, p.cx);
  p.view.press("snooze", p.cx, "day", card);
  later.shift()[1](p.cx); // the 4 s are over while this card's snooze still runs
  assert.deepEqual([later.length, later[0][0], p.view.closing.has("t1002")], [1, 500, true]);
  snoozed();
  await new Promise((r) => setTimeout(r, 20));
  later.shift()[1](p.cx);
  assert.deepEqual(p.ran().at(-1), ["done", "t1002"]); // the other card's answer is still running, and doesn't hold it
  answered();
  await p.settle();
});

test("Start, Stop and a card's action don't hold each other, and Stop works while a card is busy", async () => {
  const p = await tab("needs", { status });
  const answered = p.hold("answer");
  p.click("row-c:q:bandroom:colour");
  p.click("a-c-grey");
  p.tasks();
  p.click("stop");
  p.click("stop"); // once
  assert.deepEqual(p.ran().filter(([n]) => n === "stop"), [["stop"]]);
  answered();
  await p.settle();
});

test("a view of tasks is pressed, and worked with a chosen agent; what gi refuses shows in its words; nothing starts by itself", async () => {
  const p = await tab("tasks");
  assert.equal(p.find("start"), undefined); // every task: not a view that is kept
  p.click("view-0");
  assert.deepEqual([p.view.query.filters, p.view.whose.kind], [[["agent", "*"]], "all"]);
  p.click("with");
  p.click("with-pretend");
  globalThis.fake.views = [{ ...mix, agent: "pretend" }];
  await p.settle();
  assert.deepEqual(p.ran(), [["view", "--on=mac", "--", mix.name, "agent=pretend"]]); // reading, pressing and choosing started nothing
  p.answers.start = { code: 1, stderr: "gi: a worker is already running (process 12). One at a time." };
  p.click("start");
  p.click("start");
  await p.settle();
  assert.deepEqual(p.ran().slice(1), [["start", "--via", "screen", "--mix=--agent $(x)", "--agent=pretend"]]);
  assert.match(p.text(), /One at a time/);
  assert.match(p.text(), /t1 started: Fix it/); // "What it did" opened with it
  p.view.views.put({ ...p.view.views.shape, minutes: 15 }, p.cx);
  assert.equal(p.find("start"), undefined, "while its picks are changed the worker would take others than are shown");
});

test("a slow old reading never replaces a newer one", async () => {
  const p = await tab("tasks");
  p.view.shown = 1e9;
  globalThis.fake.views = [];
  p.view.refresh(p.cx);
  await p.settle();
  assert.equal(p.view.views.list.length, 1);
});

test("a card Jordy discussed leaves the list, to be a talk in Messages, and isn't counted", async () => {
  const p = await tab("needs");
  const before = p.text().match(/Projects (\d+)/)[1];
  p.now.cards = { ...cards, items: cards.items.map((i) => (i.id === "t:t9101" ? { ...i, needs: false, group: "running", waits_for_reply: true } : i)) };
  p.view.refresh(p.cx);
  await p.settle();
  assert.equal(Number(p.text().match(/Projects (\d+)/)[1]), before - 1);
  assert.doesNotMatch(p.text(), /Waiting for a reply/);
  assert.equal(p.find("row-c:t:t9101"), undefined);
});

test("Messages: an answer whose session ended is seen, sent again from its card, and its session opened; looking runs nothing", async () => {
  const p = await tab("messages", { cards: lostCards });
  assert.match(p.text(), /ended, no answer/);
  assert.doesNotMatch(p.text(), /Lane finished/);
  assert.match(p.text(), /^Messages$/m); // no number
  p.click("row-m:s:lost");
  assert.match(p.text(), /Session “Make the plans”: ended/);
  assert.doesNotMatch(p.text(), /Painted\./);
  p.click("before");
  assert.match(p.text(), /Painted\./);
  p.click("before");
  assert.doesNotMatch(p.text(), /Painted\./);
  assert.deepEqual(p.ran(), []);
  p.click("s-open");
  await p.settle();
  p.click("a-again");
  p.click("w-topics");
  await p.settle();
  p.click("row-c:a:lost");
  p.click("a-enough");
  await p.settle();
  assert.deepEqual(p.ran(), [["resume", said.mine.messages[0].session.id], ["again", "lost"], ["enough", "lost"]]);
});

test("Messages: the filters, the pages, an agent's task, and the view kept until another word is picked", async () => {
  const p = await tab("messages");
  const rows = () => p.ids().filter((i) => i.startsWith("row-"));
  p.click("talk-agents");
  assert.deepEqual(rows(), ["row-m:s:wire", "row-m:g:g4"]);
  p.click("talk-who");
  p.click("who-claude");
  assert.deepEqual(rows(), ["row-m:g:g4"]);
  assert.deepEqual(globalThis.fake.shared["needs-me.view"].talk, { agents: true, who: "claude", page: 0 });
  p.click("w-topics");
  p.click("w-messages");
  p.click("row-m:g:g2");
  p.click("s-task");
  assert.deepEqual([p.view.list, p.view.pick], ["tasks", "t:t4"]);
  p.now.messages = manySaid(120);
  p.view.refresh(p.cx);
  await p.settle();
  p.click("w-messages");
  assert.equal(rows().length, 50);
  p.click("talk-older");
  p.click("talk-older");
  assert.equal(p.find("talk-older"), undefined);
  assert.deepEqual(p.ran(), []);
});

test("Messages: one list that fails is named and the other shows; both failing never says that nothing was said", async () => {
  const p = await tab("messages", { messages: { mine: null, agents: said.agents } });
  assert.match(p.text(), /Couldn't read what you and your sessions said \(it broke\)/);
  assert.ok(p.find("row-m:g:g1"));
  p.now.messages = { mine: null, agents: null };
  p.view.refresh(p.cx);
  await p.settle();
  assert.doesNotMatch(p.text(), /Nothing was said/);
  p.click("w-topics");
  assert.doesNotMatch(p.text(), /Couldn't read/);
  p.now.messages = { mine: { me: "jordy", messages: [] }, agents: [] };
  p.view.refresh(p.cx);
  await p.settle();
  p.click("w-messages");
  assert.match(p.text(), /Nothing was said in the last 30 days/);
});

test("what was pressed on the phone is taken in once a minute, also with the tab not in front, and nothing shows when that fails", async () => {
  const p = await tab("needs");
  const looks = () => p.ran().filter(([name]) => name === "presses").length;
  assert.equal(looks(), 0); // not at the opening, and no press is needed
  globalThis.fake.hidden = true;
  p.cx.tick();
  p.cx.minute();
  p.cx.minute();
  await p.settle();
  assert.equal(looks(), 2);
  p.answers.presses = { code: 1, stderr: "hermes can't be reached" };
  p.cx.minute();
  await p.settle();
  assert.doesNotMatch(p.text(), /reached/);
});

test("the tab is called Overview, and one already open as “Needs me” is renamed and still looks what was pressed on the phone", async () => {
  const mod = JSON.parse(readFileSync(new URL("../screens/task-list/mod.json", import.meta.url), "utf8"));
  assert.deepEqual([mod.title, mod.palette[0].title, mod.palette[0].args], ["Overview", "Overview: projects and tasks", { name: "Overview", mod: "task-list" }]);
  assert.match(mod.palette[0].words, /needs me/); // the old name still finds it
  assert.match(mod.palette[0].title, /^Overview\b/); // and so does the tab's
  const panes = [{ pane: "p1", mod: "task-list", tab: "t1", name: null }, { pane: "p2", mod: "task-list", tab: "t2", name: "my list" }, { pane: "p3", mod: "tasks", tab: "t3", name: null }];
  const spaces = [{ tabs: [{ id: "t1", name: "Needs me" }, { id: "t2", name: "my own" }, { id: "t3", name: "Needs me" }] }];
  const p = await tab("needs", {}, { panes, spaces });
  // the pane's own header says Overview too, not the folder's name; a name someone gave it stays
  const { commands } = globalThis.fake, numbers = commands.splice(2);
  assert.deepEqual(commands, [["pane.rename", { pane: "p1", name: "Overview" }], ["tab.rename", { id: "t1", name: "Overview" }]]);
  assert.ok(numbers.every(([c, a]) => c === "tab.rename" && /^(Overview|my own) \(\d+\)$/.test(a.name) && a.id !== "t3"), "and how much waits, in its name");
  p.cx.minute();
  await p.settle();
  assert.equal(p.ran().filter(([n]) => n === "presses").length, 1);
});

const lit = (p, id) => p.find(id).border === "accent";

test("an error is in plain words and goes after the next thing that works", async () => {
  const p = await tab("tasks", { status });
  p.answers.stop = { code: 1, stderr: "gi: there is no view called “Agent queue” any more" };
  p.click("stop");
  await p.settle();
  assert.match(p.text(), /^There is no view called “Agent queue” any more$/m);
  assert.doesNotMatch(p.text(), /gi:/);
  p.click("w-topics");
  assert.doesNotMatch(p.text(), /Agent queue” any more/);
  for (const [why, plain] of [["task-session: nothing to hide: that card is gone", "Nothing to hide: that card is gone"], ["gi stop exited 1", "That didn't work, and no reason was given (gi stop)"],
    ["Traceback (most recent call last):\n  File \"x\", line 1\nOSError: disk full", "That didn't work: OSError: disk full"]]) {
    p.answers.stop = { code: 1, stderr: why };
    p.click("w-topics");
    p.tasks();
    p.click("stop");
    await p.settle();
    assert.ok(p.text().split("\n").includes(plain), plain);
    p.click("refresh");
    await p.settle();
    assert.ok(!p.text().includes(plain));
  }
});

test("each word on top says what it shows, and nothing on the screen says mix", async () => {
  const p = await tab("needs");
  const says = { topics: /^Projects by where they stand\..*and every task\..*$/m,
    messages: /^What was said/m, mail: /^Only the emails that need a decision/m };
  for (const [word, line] of Object.entries(says)) {
    p.click(`w-${word}`);
    await p.settle();
    assert.match(p.text(), line, word);
    for (const [other, l] of Object.entries(says)) if (other !== word) assert.doesNotMatch(p.text(), l);
  }
  p.click("w-topics");
  p.tasks();
  assert.match(p.text(), /^Every open task/m);
  assert.doesNotMatch(p.text(), says.topics);
  p.click("shape-filter");
  assert.doesNotMatch(p.text(), /\bmix/i);
});

test("feedback with nothing typed sends nothing, on a question and on a task", async () => {
  const p = await tab("needs");
  for (const [id, button] of [["q:bandroom:colour", "feedback"], ["t:t9101", "s-discuss"]]) {
    p.click(`row-c:${id}`);
    p.click(button);
    await p.settle();
  }
  assert.deepEqual(p.ran(), []);
});

test("a plan shows all its points", async () => {
  const points = [1, 2, 3, 4, 5].map((n) => `Point number ${n}`);
  const plan = { ...cards.items.find((i) => i.kind === "plan"), summary: points };
  const p = await tab("needs", { cards: { ...cards, items: [plan] } });
  p.click(`row-c:${plan.id}`);
  for (const point of points) assert.ok(p.text().includes(`•\n${point}`), point); // the dot stands beside its line
});

test("a task's card starts it with Claude, or only marks it, from Needs you and from Tasks", async () => {
  const p = await tab("needs");
  p.click("row-c:t:t9101");
  assert.equal(p.find("s-go"), undefined);
  p.click("s-start");
  await p.settle();
  p.click("s-alone");
  await p.settle();
  p.click("row-c:t:t9103"); // this one has a session
  assert.deepEqual([p.find("s-start"), p.find("s-alone")], [undefined, undefined]);
  p.click("s-go");
  await p.settle();
  p.click("w-topics");
  p.tasks();
  p.click("row-b:t1002");
  for (const id of ["s-start", "s-alone", "s-discuss"]) {
    p.view.waitBox.set_value("2027-01-0"); // the date being typed is no word for a session
    if (id === "s-discuss") p.view.inputs.get("ask:b:t1002").set_value("why");
    p.click(id);
    await p.settle();
  }
  p.click("s-snooze");
  p.click("z-day");
  await p.settle();
  assert.deepEqual(p.ran(), [["open", "t9101"], ["doing", "t9101"], ["continue", "t9103"],
    ["open", "t1002"], ["doing", "t1002"], ["talk-task", "t1002", "why"], ["snooze", "t:t1002", "day"]]);
});

test("a task started under Needs you is shown so in Tasks at once", async () => {
  const p = await tab("needs");
  const boards = () => globalThis.fake.ran.filter(([, a]) => a[0] === "board").length, before = boards();
  p.click("row-c:t:t9101");
  p.click("s-alone");
  await p.settle();
  assert.equal(boards(), before + 1);
});

test("a click on a column of Tasks sorts by it, and the view's words say so", async () => {
  const p = await tab("tasks");
  const lit = () => p.ids().filter((id) => id.startsWith("col-") && p.find(id).weight);
  assert.deepEqual(lit(), []); // no column shows the rank
  for (const [col, name, words] of [["when", "due", "by due date"], ["project", "project", "sorted by project"], ["title", "title", "sorted by title"], ["what", "state", "sorted by state"], ["who", "agent", "sorted by agent"], ["deadline", "deadline", "sorted by deadline"]]) {
    p.click(`col-${col}`);
    assert.deepEqual([lit(), p.view.query.sort, p.text().includes(words)], [[`col-${col}`], name, true], col);
  }
  p.click("col-deadline"); // no direction: the same column again changes nothing
  assert.equal(p.view.query.sort, "deadline");
  p.click("w-topics");
  assert.ok(!p.ids().some((id) => id.startsWith("col-"))); // only Tasks can be sorted
});
