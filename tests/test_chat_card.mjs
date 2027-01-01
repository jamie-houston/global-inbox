// A question a session only wrote in its chat, as a card in Overview: when it is there, and what puts it away. A stand-in answers `task-session prompt`.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { cards as made, makeBoard, status, topics } from "./needs_fixture.mjs";

const Details = (await import("../screens/view-details/main.js")).default;
const BIRD = "zebrafinch", ID = "w:a1";
const term = (more = {}) => ({ address: "a1", state: "live", status: "done", name: "bench", labels: { project: "garden" }, turn: 1, ...more });
const chat = (is = "chat-1", asked = [`m-${is}`]) => ({ kind: "chat", is, asked, title: `Shall I feed the ${BIRD}?`, text: "It is noon.", buttons: { show: [{ box: "Type an answer" },
  { id: "feedback", label: "Send feedback", main: true, mac: true }, { id: "enough", label: "No answer needed", mac: true }, { id: "go", label: "Go to session", mac: true }], more: [] } });
const error = { ...chat("chat-e"), kind: "error", title: "It stopped on an error", buttons: { show: [{ id: "answer", label: "Continue", value: "1", mac: true }, ...chat().buttons.show], more: [] } };

async function screen(got, { terminals = [term()], tab = "t1", shared } = {}) {
  const now = { questions: [], queue: [], status: { ...status, queue: null, task: null, lines: [], last: [] }, cards: { ...made, items: [] }, board: makeBoard(0), mail: { snoozed: {} }, show: [], "projects-at-a-glance": topics };
  const s = { got, reads: 0, sent: [], refuse: "", fails: false };
  const run = async (cmd, args) => {
    if (args[0] === "prompt" && args.length === 2) { s.reads++; return { code: s.fails ? 1 : 0, stderr: "", stdout: JSON.stringify(s.got) }; }
    if (args[0] === "prompt") { s.sent.push(args); return { code: s.refuse ? 1 : 0, stderr: s.refuse, stdout: "" }; }
    return { code: 0, stderr: "", stdout: args[0] === "messages" ? "[]" : args[0] in now ? JSON.stringify(now[args[0]]) : "" };
  };
  const p = await open(run, "topics", { holding: true, terminals, panes: [{ mod: "task-list", pane: "p1", tab: "t1", name: "Overview" }, { pane: "p2", tab: "t2", terminal: "a1" }],
    spaces: [{ id: "s1", name: "work", active: true, tabs: [{ id: "t1", name: "Overview", active: tab === "t1" }, { id: "t2", name: "bench", active: tab === "t2" }] }], ...(shared && { shared }) });
  p.view.sized?.(380, p.cx);
  await p.settle();
  Object.assign(s, p);
  s.watch = async () => { p.view.watchSessions(p.cx); await p.settle(); await p.settle(); };
  s.there = () => p.view.data.stopped.some((x) => x.address === "a1");
  s.press = (id) => { p.view.movedAt = 0; p.click(id); };
  await s.watch();
  return s;
}

test("it is a card that counts, read once for the turn", async () => {
  const p = await screen(chat());
  assert.ok(p.there());
  for (let n = 0; n < 4; n++) await p.watch();
  assert.equal(p.reads, 1);
  p.view.open(ID, p.cx);
  assert.match(p.text(), /Shall I feed the zebrafinch/);
  assert.equal(p.view.data.stopped.filter((x) => x.address === "a1").length, 1);
});

test("none while its window is in front", async () => {
  const p = await screen(chat(), { tab: "t2" });
  assert.ok(!p.there());
});

test("not rested yet, nothing asked, or not readable: no card, and it isn't asked every 5 s", async () => {
  for (const got of [{ kind: "later", in: 90 }, null]) {
    const p = await screen(got);
    await p.watch(); await p.watch();
    assert.ok(!p.there());
    assert.equal(p.reads, 1);
  }
});

test("No answer needed: away for that turn, also once a copy starts anew; the next question is a new card", async () => {
  const p = await screen(chat());
  p.view.open(ID, p.cx);
  assert.equal(p.text().split("No answer needed").length, 2, "once");
  p.press("a-enough");
  assert.ok(!p.there());
  assert.deepEqual(p.sent, []);
  const kept = globalThis.fake.shared["needs-me.chats"];
  assert.deepEqual(kept, ["m-chat-1"]);
  assert.ok(!(await screen(chat("chat-1b", ["m-chat-1", "m-chat-1b"]), { shared: { "needs-me.chats": kept } })).there());
  assert.ok((await screen(chat("chat-2"), { shared: { "needs-me.chats": kept } })).there());
});

test("words go to that session and that turn; nothing of them or of the question is kept", async () => {
  const p = await screen(chat());
  p.view.open(ID, p.cx);
  p.view.inputs.get(ID).set_value(`not the ${BIRD}`);
  p.view.save();
  assert.ok(!JSON.stringify(globalThis.fake.shared).includes(BIRD));
  p.press("a-feedback" in p ? "a-feedback" : "feedback");
  await p.settle();
  for (const t of globalThis.fake.timers.filter((t) => t.ms === 4000 || t.ms === 1)) t.fire();
  await p.settle();
  assert.deepEqual(p.sent, [["prompt", "a1", "--is", "chat-1", `--text=not the ${BIRD}`]]);
  await p.watch();
  assert.ok(!p.there());
  assert.ok(!JSON.stringify(globalThis.fake.shared).includes(BIRD));
});

test("it works again by then: the card's answer isn't sent, it says so, and the words stay", async () => {
  const p = await screen(chat());
  p.view.open(ID, p.cx);
  p.refuse = "nothing was sent: it works on";
  p.view.inputs.get(ID).set_value("yes");
  p.press("feedback");
  await p.settle();
  assert.match(p.text(), /nothing was sent/i);
  assert.equal(p.view.inputs.get(ID).value(), "yes");
});

test("a new turn takes it away", async () => {
  const list = [term()], p = await screen(chat(), { terminals: list });
  list[0].status = "working"; list[0].turn = 2;
  await p.watch();
  assert.ok(!p.there());
  p.got = null; list[0].status = "done";
  await p.watch();
  assert.ok(!p.there());
  assert.equal(p.reads, 2);
});

test("many sessions at the start are read a few at a time, and each once", async () => {
  const p = await screen(null, { terminals: Array.from({ length: 12 }, (_, n) => term({ address: `b${n}` })) });
  p.view.prompts.clear(); p.reads = 0;
  p.view.watchSessions(p.cx);
  assert.ok(p.reads <= 3, `${p.reads}`);
  for (let n = 0; n < 12; n++) await p.watch();
  assert.equal(p.reads, 12);
});

test("an error: what went wrong, and Continue", async () => {
  const p = await screen(error, { terminals: [term({ status: "error" })] });
  p.view.open(ID, p.cx);
  p.press("a-c-Continue");
  for (const t of globalThis.fake.timers.filter((t) => t.ms === 4000)) t.fire();
  await p.settle();
  assert.deepEqual(p.sent, [["prompt", "a1", "--is", "chat-e", "--pick", "1"]]);
});

test("a permission is never opened by itself, a chat question may be", () => {
  const data = (kind) => ({ stopped: [{ address: "a1", prompt: { kind } }] });
  assert.deepEqual(["permission", "unread", "chat", "error", "choice"].map((k) => lib.opensItself(data(k), ID)), [false, false, true, true, true]);
});

/** Details beside it, with this card open. */
async function details(p) {
  globalThis.fake.options = { details: "main" };
  p.view.toDetails({ pick: ID });
  const d = p.beside(Details);
  globalThis.fake.panes = [...globalThis.fake.panes, { mod: "view-details", pane: "p5", tab: "t5" }];
  globalThis.fake.spaces = [{ id: "s1", name: "work", active: true, tabs: [{ id: "t5", name: "Details", active: true }, { id: "t2", name: "bench", active: false }] }];
  d.pass = async () => { for (let i = 0; i < 3; i++) { d.text(); for (const t of globalThis.fake.timers.filter((t) => t.ms === 1)) t.fire(); d.cx.tick(); d.cx.sessions?.(); await d.settle(); } };
  await d.pass();
  return d;
}

test("in Details: the question, a line to type and No answer needed, and what is done there is done in the list too", async () => {
  const p = await screen(chat()), d = await details(p);
  assert.match(d.text(), /Shall I feed the zebrafinch/);
  assert.match(d.text(), /Written in its chat/);
  d.view.movedAt = 0;
  d.view.inputs.get(ID).set_value("not today");
  d.click("feedback");
  await d.settle();
  for (const t of globalThis.fake.timers.filter((t) => t.ms === 4000)) t.fire();
  await d.settle();
  assert.deepEqual(p.sent, [["prompt", "a1", "--is", "chat-1", "--text=not today"]]);
  await p.watch(); await d.pass();
  assert.ok(!p.there());
  const q = await screen(chat("chat-3")), e = await details(q);
  e.view.movedAt = 0;
  e.click("a-enough");
  await q.watch(); await e.pass();
  assert.ok(!q.there());
  assert.doesNotMatch(e.text(), /zebrafinch/);
});

test("a half-typed answer is still there after a look at the session's window", async () => {
  const p = await screen(chat());
  p.view.open(ID, p.cx);
  p.view.inputs.get(ID).set_value("not tod");
  const [space] = globalThis.fake.spaces, front = (id) => { globalThis.fake.spaces = [{ ...space, tabs: space.tabs.map((t) => ({ ...t, active: t.id === id })) }]; };
  front("t2"); await p.watch();
  assert.ok(!p.there());
  front("t1"); await p.watch();
  p.view.open(ID, p.cx);
  assert.equal(p.view.inputs.get(ID).value(), "not tod");
});
