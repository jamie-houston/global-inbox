// A plan by its parts in the Overview tab, on made-up plans.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import * as list from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, status, topics } from "./needs_fixture.mjs";
import { PLANS, big } from "./plans_fixture.mjs";

const here = new URL("..", import.meta.url).pathname;
const idle = { ...status, queue: null, task: null, lines: [], last: [] };
const SID = "11111111-2222-3333-4444-555555555555";
const item = (more = {}) => ({ id: "q:paint:plan-7", kind: "plan", project: "project:bandroom", needs: true, title: "Paint", text: "Plan 7 is ready", key: "paint:plan-7", ask: "plan", choices: [],
  summary: ["One", "Two"], file: "07-x", actions: ["approve", "change", "discuss", "snooze"], thread: [], at: new Date().toISOString(), record: "r1", asked_by: SID, ...more });
const ID = "c:q:paint:plan-7";

async function tab({ text = PLANS[0].text, before = null, items = [item()], shared, word = "needs" } = {}) {
  const now = { questions: [], queue: [], status: idle, mixes: [], cards: { ...cards, items, snoozed: [] }, board: makeBoard(12), mail: { snoozed: {} }, show: [], messages: { me: "jordy", messages: [], finished: [] } };
  const server = { text, before, fail: "", answer: "" };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => {
    if (args[0] === "plan") return server.fail ? { code: 1, stdout: "", stderr: `task-session: ${server.fail}` } : { code: 0, stdout: JSON.stringify({ plan: server.text, before: server.before }), stderr: "" };
    if (args[0] === "answer" && server.answer) return { code: 1, stdout: "", stderr: `task-session: ${server.answer}` };
    if (args[0] === "linked") return { code: 0, stdout: JSON.stringify(server.linked), stderr: "" };
    if (args[0] === "messages") return { code: 0, stdout: JSON.stringify(cmd.endsWith("/gi") ? [] : now.messages), stderr: "" };
    return { code: 0, stdout: args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" };
  }, word, shared ? { shared } : {});
  await p.settle();
  const again = async () => { p.view.refresh(p.cx); await p.settle(); };
  const sent = () => globalThis.fake.ran.map(([, a]) => a).filter(([name]) => ["answer", "talk", "resume"].includes(name));
  const type = (part, words) => { const b = p.view.plans.box(ID, part); b.set_value(words); b.fire("change", p.cx); };
  return { ...p, now, server, again, sent, type };
}

for (const plan of PLANS) {
  test(`the Mac gives the phone's parts, choices and answer: ${plan.name}`, async () => {
    const p = await tab({ text: plan.text });
    const form = list.planForm({ plan: plan.text });
    assert.deepEqual(form && form.parts.map((x) => x.name), plan.parts);
    assert.deepEqual(form && form.choices, plan.choices);
    const press = () => {
      for (const [a, b, c] of plan.press) {
        if (a === "choice") p.click(`choice-${b}-${c}`);
        else {
          p.click(`note-${a}`);
          if (b !== undefined) p.type(a, b);
        }
      }
    };
    press();
    if (!plan.parts) assert.equal(p.find("note-0"), undefined);
    p.click("plan-feedback");
    await p.settle();
    if (plan.feedback) {
      assert.deepEqual(p.sent(), [["talk", "paint:plan-7", plan.feedback]]);
      return;
    }
    assert.deepEqual(p.sent(), [], "nothing typed: no feedback");
    assert.match(p.text(), /Type something first/);
    p.click("plan-approve");
    for (const t of p.view.holds.values()) t.fire();
    await p.settle();
    assert.deepEqual(p.sent(), [["answer", "paint:plan-7", plan.approve]]);
  });
  test(`Approve takes the notes with it: ${plan.name}`, async () => {
    const p = await tab({ text: plan.text });
    for (const [a, b, c] of plan.press) {
      if (a === "choice") p.click(`choice-${b}-${c}`);
      else {
        p.click(`note-${a}`);
        if (b !== undefined) p.type(a, b);
      }
    }
    p.click("plan-approve");
    for (const t of p.view.holds.values()) t.fire();
    await p.settle();
    assert.deepEqual(p.sent(), [["answer", "paint:plan-7", plan.approve]]);
  });
}

test("the rules are one file, which the phone's page loads as a plain script before its own", () => {
  // contents, not where the path leads: a link in the repo, a real file in the copy an install tests and in the installed panel
  assert.equal(readFileSync(`${here}screens/task-list/lib-plan.js`, "utf8"), readFileSync(`${here}core/plan.js`, "utf8"));
  const page = createContext({});
  runInContext(readFileSync(`${here}core/plan.js`, "utf8"), page);
  assert.equal(page.planRules.inParts(PLANS[1].text).choices[0][1][0], "red");
  assert.match(readFileSync(`${here}core/page.html`, "utf8"), /src="\/plan\.js"><\/script>\s*(<script src="\/[a-z.]+\.js"><\/script>\s*)*<script src="\/page\.js"/);
  assert.doesNotMatch(readFileSync(`${here}core/page.js`, "utf8"), /function (inParts|split)\b/);
});

test("a part opens in its place, a note opens at it, and the choices show which one is recommended", async () => {
  const p = await tab({ text: PLANS[1].text });
  assert.match(p.text(), /^What is in it$/m);
  assert.match(p.text(), /^No notes: all parts are OK as written$/m);
  assert.match(p.text(), /^Approve$/m);
  assert.match(p.text(), /^Send feedback$/m);
  assert.match(p.text(), /^A yes\. The build starts\. Notes you typed are built in\.$/m);
  assert.match(p.text(), /^Not a yes\. Its session changes the plan or answers you, here on this card\.$/m);
  const title = p.view.inPlace.title, shown = () => p.text().split("\n").filter((l) => l === title).length;
  assert.equal(shown(), 2, "the plan's name is on the card and in the bar that approves it");
  assert.match(p.text(), /red · recommended/);
  assert.doesNotMatch(p.text(), /Sand it/);
  for (const gone of ["a-approve", "send", "change", "feedback", "mark-0-OK"]) assert.equal(p.find(gone), undefined, gone);
  p.click("part-1");
  assert.match(p.text(), /Sand it/);
  assert.equal(p.view.plans.box(ID, 0), undefined);
  p.click("note-0");
  p.type(0, "why this wall?");
  assert.match(p.text(), /^1 of 2 parts have a note\.$/m);
  p.click("note-0"); // taken off
  assert.match(p.text(), /^No notes/m);
});

test("the box for the plan as a whole goes with either button, and Enter in it is feedback, never a yes", async () => {
  for (const [press, sends] of [[(p) => p.click("plan-feedback"), ["talk", "paint:plan-7", "part 1: why?; all of it"]],
    [(p) => p.view.inputs.get(ID).fire("submit", p.cx), ["talk", "paint:plan-7", "part 1: why?; all of it"]],
    [(p) => p.click("plan-approve"), ["answer", "paint:plan-7", `Approved. ${PLANS[1].choices[0][0]} red. Changes: part 1: why?; all of it`]]]) {
    const p = await tab({ text: PLANS[1].text });
    p.click("note-0");
    p.type(0, "why?");
    p.view.inputs.get(ID).set_value("all of it");
    press(p);
    for (const t of p.view.holds.values()) t.fire();
    await p.settle();
    assert.deepEqual(p.sent(), [sends]);
    assert.equal(p.view.plans.marks[ID], undefined, "taken: the notes are forgotten");
  }
});

test("marks, typed words and picked choices are still there after a refresh, another card, and closing and opening the tab", async () => {
  const items = [item(), item({ id: "q:paint:other", key: "paint:other", record: "r2" })];
  const p = await tab({ text: PLANS[1].text, items });
  p.click("note-1");
  p.type(1, "half a tho");
  p.click("choice-0-1");
  await p.again();
  p.click("row-c:q:paint:other");
  await p.settle();
  p.click(`row-${ID}`);
  await p.settle();
  const marked = (q) => [q.view.plans.box(ID, 1).value(), /^1 of 2 parts have a note\. Choices picked: 1 of 1\.$/m.test(q.text()), q.find("choice-0-1").border];
  assert.deepEqual(marked(p), ["half a tho", true, "accent"]);
  const next = await tab({ text: PLANS[1].text, items, shared: globalThis.fake.shared });
  assert.deepEqual([next.view.pick, ...marked(next)], [ID, "half a tho", true, "accent"]);
});

test("an answer that was taken forgets the marks and the next card opens; one that was refused keeps them", async () => {
  const p = await tab({ items: [item(), item({ id: "q:paint:other", key: "paint:other", record: "r2", at: new Date(Date.now() + 1000).toISOString() })] });
  p.click("note-0");
  p.type(0, "why?");
  p.server.answer = "the plan changed after this card was made, so your answer isn't saved";
  p.click("plan-approve");
  for (const t of p.view.holds.values()) t.fire();
  await p.settle();
  assert.match(p.text(), /The plan changed after this card/);
  assert.equal(p.view.plans.box(ID, 0).value(), "why?");
  p.server.answer = "";
  p.view.movedAt = 0;
  p.click("plan-approve");
  for (const t of p.view.holds.values()) t.fire();
  p.now.cards = { ...p.now.cards, items: p.now.cards.items.slice(1) };
  await p.settle();
  await p.again();
  assert.equal(p.view.pick, "c:q:paint:other");
  assert.equal(p.view.plans.marks[ID], undefined);
});

test("a new version of the plan: unchanged parts say as before and keep their notes, and a changed one keeps its words", async () => {
  const p = await tab({ text: PLANS[0].text });
  p.click("note-1");
  p.type(1, "no tiles");
  assert.doesNotMatch(p.text(), /as before/);
  p.server.text = "## Parts\n### The wall\nStrip it.\n### The floor\nTile it.";
  p.server.before = PLANS[0].text;
  p.now.cards = { ...p.now.cards, items: [item({ record: "r9" })] };
  await p.again();
  assert.equal(p.text().match(/^as before$/gm).length, 1);
  assert.equal(p.view.plans.box(ID, 1).value(), "no tiles");
  assert.match(p.text(), /^1 of 2 parts have a note\.$/m);
});

test("a card that goes while words are typed at a part stays, with the words", async () => {
  const p = await tab();
  p.click("note-1");
  p.type(1, "my long remark");
  p.now.cards = { ...p.now.cards, items: [] };
  await p.again();
  assert.equal(p.view.pick, ID);
  assert.match(p.text(), /my long remark/);
  p.click("forget");
  assert.equal(p.view.plans.marks[ID], undefined);
});

test("a plan that can't be read says why and offers to try again; there is no yes to words nobody saw", async () => {
  const p = await tab();
  p.server.fail = "there is no note '07-x'";
  p.now.cards = { ...p.now.cards, items: [item({ record: "r5" })] };
  await p.again();
  assert.match(p.text(), /Can't read the plan: There is no note '07-x'/);
  assert.equal(p.find("plan-approve"), undefined);
  assert.ok(p.find("feedback"));
  p.server.fail = "";
  p.click("plan-retry");
  await p.settle();
  assert.match(p.text(), /^Approve$/m);
});

test("a plan's text is Markdown with its HTML as letters, fetches no picture, and only an opened part is drawn", async () => {
  const p = await tab({ text: "## Parts\n### A\n![x](http://example.invalid/x.png) [[note|the note]] <b>b</b>" });
  p.click("part-0");
  const shown = p.find("text-r1-0");
  assert.equal(shown.raw, false);
  assert.equal(shown.kids[0], "x (http://example.invalid/x.png) the note <b>b</b>");
});

test("30 KB of tables: in parts nothing is drawn until opened, whole it is one view", async () => {
  const p = await tab({ text: big(60) });
  assert.ok(big(60).length > 30000);
  assert.equal(p.ids().filter((i) => i.startsWith("text-")).length, 0);
  assert.equal(p.ids().filter((i) => i.startsWith("part-")).length, 60);
  const whole = await tab({ text: "x\n".repeat(20000) });
  assert.equal(whole.ids().filter((i) => i.startsWith("text-")).length, 1);
});

test("Go to session on a plan opens the session that asked", async () => {
  const p = await tab();
  p.click("s-go");
  await p.settle();
  assert.deepEqual(p.sent(), [["resume", SID]]);
  const none = await tab({ items: [item({ asked_by: undefined })] });
  assert.equal(none.find("s-go"), undefined);
});

test("the same parts in a topic's opened card", async () => {
  const p = await tab();
  p.view.word = "topics";
  p.view.topics.data = { stands: { needs: "Needs you" }, loose: [], tasks_as_of: null, projects: [{ project: null, queue: false, done: 0, state: "needs", first: "Paint", cards: [], sessions: [],
    topics: [{ name: "paint", title: "Paint", about: "", state: "needs", line: "", steps: [], cards: [{ id: "q:paint:plan-7", needs: true, text: "Plan 7" }], sessions: [], left: [], came: [], notes: [], said: [], tasks: [] }] }] };
  p.view.topics.show("paint", p.cx);
  await p.settle();
  assert.match(p.text(), /^Approve$/m);
});

test("a web address in a card or its plan can be tapped; anything but https stays words", async () => {
  const mock = "https://hermes.example.com:8443/mockup-x.html";
  const p = await tab({ text: `See the [mock-up](${mock}).\n\nNot http://example.invalid/a or https://bank.example@example.invalid/b.`,
    items: [item({ text: "Look at https://example.invalid/page.", summary: [`Also (https://example.invalid/two), and ${mock}`] })] });
  assert.ok(!p.ids().some((i) => /^url-\d+$/.test(i)), "no second list under the text");
  const opened = () => globalThis.fake.ran.filter(([cmd]) => cmd === "open").map(([, a]) => a[0]);
  const no = ["http://example.invalid/a", "https://bank.example@example.invalid/b", "/Applications/Calculator.app", "https://example.invalid/not-on-the-card"];
  const texts = p.ids().filter((i) => /^w-.*-\d+$|^text-/.test(i));
  assert.ok(texts.some((i) => i.startsWith("text-")), "the plan's own text too");
  for (const id of texts) for (const url of ["https://example.invalid/page", "https://example.invalid/two", mock, ...no]) p.find(id).link(url, p.cx);
  await p.settle();
  assert.deepEqual([...new Set(opened())].sort(), ["https://example.invalid/page", "https://example.invalid/two", mock]);
});

// The buttons also stand inside the card, under its box: the ones at the bottom of the side weren't seen.
const atEnd = (p) => {
  const ids = p.ids(), at = ids.indexOf("plan-approve-end");
  assert.ok(at >= 0, `no button at the end of the card: ${ids.join(" ")}`);
  assert.ok(ids.indexOf("plan-feedback-end") > at);
  assert.ok(at > ids.indexOf("choice-0-1"), "after the last choice");
  assert.ok(ids.includes("plan-approve") && ids.includes("plan-feedback"), "and at the bottom of the side");
};
const inTopic = { stands: { needs: "Needs you" }, loose: [], tasks_as_of: null, projects: [{ project: null, queue: false, done: 0, state: "needs", first: "Paint", cards: [], sessions: [],
  topics: [{ name: "paint", title: "Paint", about: "", state: "needs", line: "", steps: [], cards: [{ id: "q:paint:plan-7", needs: true, text: "Plan 7" }], sessions: [], left: [], came: [], notes: [], said: [], tasks: [] }] }] };
const places = {
  "All projects": async (p) => p.view.show(ID, p.cx),
  "a project's page": async (p) => { p.view.topics.data = topics; p.view.topics.show(null, p.cx, "bandroom"); p.view.show(ID, p.cx); },
  "a topic's page": async (p) => { p.view.topics.data = inTopic; p.view.topics.show("paint", p.cx); p.view.show(ID, p.cx); },
  "search": async (p) => { p.view.searchBox.set_value("paint"); p.view.seek(p.cx); p.view.open(ID, p.cx); },
  "a Cmd-clicked link": async (p) => { p.server.linked = { state: "open", key: "paint:plan-7" }; await p.view.follow({ name: "paint:plan-7" }, p.cx); },
};
for (const [place, go] of Object.entries(places)) {
  test(`the button is at the end of a plan's card: ${place}`, async () => {
    const p = await tab({ text: PLANS[1].text });
    await go(p);
    await p.settle();
    atEnd(p);
    p.click("plan-approve-end");
    for (const t of p.view.holds.values()) t.fire();
    await p.settle();
    assert.deepEqual(p.sent(), [["answer", "paint:plan-7", `Approved. ${PLANS[1].choices[0][0]} red`]]);
  });
}

test("a long plan, and one shown whole, end with the buttons too", async () => {
  const long = await tab({ text: big(200) });
  assert.ok(long.ids().indexOf("plan-approve-end") > long.ids().indexOf("part-199"));
  const whole = await tab({ text: "Do it." });
  assert.ok(whole.ids().indexOf("plan-approve-end") > whole.ids().indexOf("text-r1"));
});

test("picking a choice changes the words of both bars at once, the recommended one too", async () => {
  const p = await tab({ text: PLANS[2].text });
  const count = (words) => p.text().split("\n").filter((l) => l === words).length;
  assert.equal(count("No notes: all parts are OK as written"), 2);
  p.click("choice-0-1");
  assert.equal(count("Choices picked: 1 of 2."), 2);
  p.click("choice-1-0");
  assert.equal(count("Choices picked: 2 of 2."), 2);
});

test("no button while the plan is read or can't be, and the card says so; none while an answer waits its 4 s", async () => {
  const p = await tab({ text: PLANS[1].text });
  const none = () => ["plan-approve", "plan-approve-end", "plan-feedback-end"].forEach((id) => assert.equal(p.find(id), undefined, id));
  p.view.plans.texts.set("r1", {});
  assert.match(p.text(), /Loading the plan… The button to approve it comes with it\./);
  none();
  p.view.plans.texts.set("r1", { error: "No such note" });
  assert.match(p.text(), /Can't read the plan: No such note\. You can approve it once it is read\./);
  none();
  p.view.plans.texts.delete("r1");
  p.view.plans.read(p.cx);
  await p.settle();
  globalThis.fake.holding = true;
  p.click("plan-approve-end");
  none();
  assert.ok(p.find("undo-answer"));
  p.click("undo-answer");
  atEnd(p);
});
