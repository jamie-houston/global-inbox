// What the page of a topic and of a project starts and changes: each button runs one command, an answer is held back
// four seconds, a changed part of a plan shows its old words, and Discuss goes on in the topic. Made-up data.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { heard, sendOne } from "./guest_fixture.mjs";
import { filled } from "./fill.mjs";
import { open } from "./mail_harness.mjs";
import { both, cards, makeBoard, status, topics } from "./needs_fixture.mjs";

const NOW = Date.parse("2026-12-23T12:00:00-06:00");
const at = "2026-12-22T09:00:00-06:00";
const page = (more = {}) => ({ next: "Paint it", waits: "", answers: [], came: [], since: null, new: 0, new_at: null, ...more });
const glance = (of = {}, more = {}) => ({ ...topics, answers: [], off: {}, ...more,
  projects: topics.projects.map((p) => ({ ...p, ...(p.project === "bandroom" ? more.bandroom : {}), topics: p.topics.map((t) => ({ ...t, page: of[t.name] ?? page() })) })) });

async function tab(data = glance(), more = {}, holding = false) {
  const now = { questions: both.questions, queue: both.queue, status, mixes: [], cards, board: makeBoard(12), messages: { me: "jordy", messages: [] }, mail: { snoozed: {} }, show: [], "projects-at-a-glance": data, ...more };
  globalThis.fetch = async (url, options) => ({ status: 200, json: async () => (options?.method === "POST" ? { id: "cap1" } : {}) });
  const p = await open(async (cmd, args) => ({ code: 0, stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" }), "topics", { holding });
  await p.settle();
  const ran = (...first) => globalThis.fake.ran.map(([, a]) => a).filter((a) => first.includes(a[0]) && !a.includes("seen"));
  return { ...p, ran };
}
/** By the ways there are: its own line, the folded line of its state, or the question that stands there for it. */
const open_ = async (p, name) => {
  p.click("project-bandroom");
  if (name === "paint") { p.click("row-c:q:bandroom:quote"); p.click("card-topic"); } else { if (!p.find(`topic-${name}`)) p.click("fold-state:planned:bandroom"); p.click(`topic-${name}`); }
  await p.settle();
};

test("Start is the next step, or a plan where there are no steps; none while a session is there, or for a private one", () => {
  const data = glance();
  const start = (name) => { const v = lib.topicView(filled(data)[0], name, NOW); return [...v.show, ...v.more].find((b) => b.id === "start"); };
  assert.deepEqual([start("next-one").label, start("next-one").args], ["Start: Sand it", ["topic", "--", "start", "next-one"]]);
  assert.equal(start("bare").label, "Make a plan");
  assert.equal(start("paint"), undefined); // its session is open
  assert.equal(start("shipped"), undefined);
  data.projects[0].topics.find((t) => t.name === "bare").private = true;
  assert.equal(start("bare"), undefined);
});

test("what goes to the person outside and what they answered: Send or Go ahead, Change with words, Put off, the pictures", () => {
  const item = (c, ...more) => ({ id: "q:g:1", key: "g:1", kind: "question", title: "Garden", text: c.text, actions: ["answer", "change", "talk", "snooze", ...more], ...c });
  for (const [c, more, labels, later] of [[sendOne, [], ["Send", "Don't ask"], ["Put off"]], [heard, ["pics"], ["Go ahead with these"], ["Put off", "Open the pictures"]]]) {
    const shown = lib.card({ cards: filled({ items: [item(c, ...more)] })[0] }, "c:q:g:1", []);
    assert.deepEqual([shown.answers.map((a) => a.label), shown.standard.map((s) => s.label)], [labels, later]);
    assert.deepEqual([shown.words.id, shown.bullets], ["feedback", c.summary ?? []]);
    assert.deepEqual(lib.addresses(shown.text, ...lib.ourBullets(shown)), c.ask === "send" ? ["https://made-up.invalid/prices"] : []); // the evil one is in an answer
  }
});

test("Start, and under More: Done, First, Put off; each runs its command", async () => {
  const p = await tab();
  await open_(p, "next-one");
  p.click("topic-start");
  await p.settle();
  assert.equal(p.find("topic-first"), undefined); // folded
  p.click("topic-more");
  for (const id of ["topic-first", "topic-off", "topic-off-7", "topic-done"]) { p.click(id); await p.settle(); }
  const [start, first, off, done] = p.ran("topic");
  assert.deepEqual([start, first, done], [["topic", "--", "start", "next-one"], ["topic", "--", "order", "next-one"], ["topic", "--", "done", "next-one"]]);
  assert.deepEqual([off[0], off.slice(3)], ["topic", ["--", "blocked", "next-one", "Put off"]]);
  assert.match(off[2], /^\d{4}-\d{2}-\d{2}$/);
});

test("handed over for when there is room: its two buttons in place of Start, and the box and More that hand over", async () => {
  const data = glance(), one = () => data.projects[0].topics.find((t) => t.name === "next-one");
  const view = () => lib.topicView(filled(data)[0], "next-one", NOW), ids = () => [...view().show, ...view().more].map((b) => b.id);
  assert.ok(ids().includes("room"));
  one().private = true;
  assert.ok(!ids().includes("room"));
  Object.assign(one(), { private: false, room: "runs" });
  assert.ok(!ids().includes("room"));
  one().room = "waits";
  const p = await tab(data);
  p.click("project-bandroom");
  p.view.inputs.get("box:bandroom").set_value("Why is the shed cold?"); p.click("box-more"); p.click("box-room"); await p.settle();
  p.click("fold-state:planned:bandroom"); p.click("topic-next-one"); await p.settle();
  assert.equal(p.find("topic-start"), undefined);
  p.click("topic-room-now"); await p.settle();
  p.click("topic-room-off"); await p.settle();
  assert.deepEqual(p.ran("topic"), [["topic", "--project", "bandroom", "--", "room", "Why is the shed cold?: Why is the shed cold?"],
    ["topic", "--now", "--", "room", "next-one"], ["topic", "--off", "--", "room", "next-one"]]);
});

test("the box on a project's page asks, adds a task with the project's label, or makes a topic", async () => {
  const p = await tab();
  p.click("project-bandroom");
  const box = () => p.view.inputs.get("box:bandroom");
  box().set_value("How long is it?"); p.click("box-ask"); await p.settle();
  assert.equal(box().value(), "");
  box().set_value("Shelves: put some up"); p.click("box-new"); await p.settle();
  box().set_value("Buy screws"); p.click("box-more"); p.click("box-task"); await p.settle();
  assert.deepEqual(p.ran("topic", "captured"), [["topic", "--", "ask", "bandroom", "How long is it?"], ["topic", "--project", "bandroom", "--", "new", "Shelves: put some up"],
    ["captured", "cap1", "bandroom"]]);
  assert.match(p.text(), /Buy screws ·/);
  assert.match(p.text(), /Add as a task: Hermes picks the project/);
});

test("a quick question stands on its project's page with its reply and \"Make it a topic\"", async () => {
  const quick = [{ id: "q1", text: "How long is it?", at, state: "done", why: "", reply: "Two metres.", reply_at: at, needs: "" }];
  const p = await tab(glance({}, { bandroom: { quick } }));
  p.click("project-bandroom");
  assert.match(p.text(), /How long is it\?[\s\S]*Two metres\./);
  p.click("talk-q1");
  await p.settle();
  assert.match(p.text(), /You[\s\S]*How long is it\?[\s\S]*Reply[\s\S]*Two metres\./);
  p.click("talk-make");
  await p.settle();
  assert.deepEqual(p.ran("topic"), [["topic", "--", "make", "q1"]]);
});

test("an answer undone within its 4 seconds reaches nobody; left alone it is sent once", async () => {
  const p = await tab(glance(), {}, true);
  await open_(p, "paint");
  p.click("card-q:bandroom:quote");
  p.click("a-c-Yes");
  assert.equal(p.find("a-c-Yes"), undefined);
  const held = [...p.view.holds.values()];
  assert.deepEqual(held.map((t) => t.ms), [4000]);
  p.click("undo-answer");
  held[0].fire();
  await p.settle();
  assert.deepEqual(p.ran("answer"), []);
  p.click("a-c-Yes");
  for (const t of [...p.view.holds.values()]) { t.fire(); t.fire(); }
  await p.settle();
  assert.deepEqual(p.ran("answer"), [["answer", "bandroom:quote", "yes"]]);
});

test("Change on an old answer is held too, then sent with its id; it says it undoes nothing", async () => {
  const p = await tab(glance({ "next-one": page({ answers: [{ id: "m1", about: "Which colour?", text: "Red", at }] }) }), {}, true);
  await open_(p, "next-one");
  p.click("fold-answers");
  p.click("change-m1");
  assert.match(p.text(), /It undoes no work/);
  p.view.inputs.get("change:m1").set_value("Blue");
  p.click("change-send");
  p.click("change-undo");
  assert.equal(p.view.holds.size, 0);
  p.click("change-send");
  assert.deepEqual(p.ran("topic"), []);
  for (const t of [...p.view.holds.values()]) t.fire();
  await p.settle();
  assert.deepEqual(p.ran("topic"), [["topic", "--", "change", "m1", "Blue"]]);
});

test("a session on no topic is put in a project, or taken out of it", async () => {
  const p = await tab();
  p.click("project-bandroom");
  p.click("file-s-loose");
  assert.equal(p.find("project-of-bandroom"), undefined); // it is in that one
  p.click("project-of-garden");
  await p.settle();
  p.click("file-s-loose");
  p.click("project-of-none");
  await p.settle();
  assert.deepEqual(p.ran("file"), [["file", "s-loose", "garden"], ["file", "s-loose", "none"]]);
});

test("a part of a plan that changed keeps its old words; one as before and a new one have none", () => {
  const plan = (a, extra = "") => `## Parts\n\n### Box\n\n${a}\n\n### List\n\nsame\n${extra}`;
  const form = lib.planForm({ plan: plan("new words", "\n### Lid\n\nhinged\n"), before: plan("old words") });
  assert.deepEqual(form.parts.map((x) => [x.name, x.asBefore, x.was]), [["Box", false, "old words"], ["List", true, undefined], ["Lid", false, undefined]]);
});

test("feedback on a topic's plan stays on the plan", async () => {
  const item = { id: "q:bandroom:plan-7", kind: "plan", project: "project:bandroom", needs: true, title: "Sand it", text: "Plan 7 is ready", key: "bandroom:plan-7", ask: "plan", choices: [],
    summary: ["One"], file: "07-x", actions: ["approve", "change", "discuss"], thread: [], at, topic: "next-one", asked_by: "s" };
  const p = await tab(glance({}, { cards: { ...cards, items: [item] } }), { cards: { ...cards, items: [item] } });
  p.view.open("c:q:bandroom:plan-7", p.cx, true); // by itself: in a row the next card opens
  await p.settle();
  p.view.inputs.get("c:q:bandroom:plan-7").set_value("why?");
  p.click(p.find("plan-feedback") ? "plan-feedback" : "feedback");
  await p.settle();
  assert.deepEqual([p.view.topics.open, p.view.pick, p.ran("topic")], [null, "c:q:bandroom:plan-7", []]);
  assert.deepEqual(p.ran("talk"), [["talk", "bandroom:plan-7", "why?"]]);
});
