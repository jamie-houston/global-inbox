// The Questions cards without Herdr: fake gpui and herdr modules, real state.js, engine.js and main.js.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

const fake = (src) => `data:text/javascript,${encodeURIComponent(src)}`;
const stubs = {
  "gpui-kit": fake(`export class View {}; export const div = () => globalThis.fake.el();`),
  "gpui-base": fake(`export const v_flex = () => globalThis.fake.el(), h_flex = v_flex;
    export const InputState = { new: () => globalThis.fake.input() };
    export const Input = { new: (s) => globalThis.fake.el().child(s) };`),
  herdr: fake(`const f = () => globalThis.fake;
    export const exec = (...a) => f().exec(...a), hc = (a) => f().hc(a), home = () => "/h",
      terminals = () => f().terminals, agents = () => [], theme = () => ({}), window = () => ({ visible: true }),
      layout = () => f().layout, props = () => f().props, run = (...a) => f().ran.push(a),
      shared = (k) => f().shared[k], setShared = (k, v) => { f().shared[k] = JSON.parse(JSON.stringify(v)); };`),
};
register(fake(`const stubs = ${JSON.stringify(stubs)};
  export async function resolve(s, c, next) { return stubs[s] ? { url: stubs[s], shortCircuit: true } : next(s, c); }`));

// every builder method returns the element; children, id and click handler are kept
function el() {
  const node = { kids: [], id_: null, click: null };
  const proxy = new Proxy(node, {
    get(n, k) {
      if (k in n) return n[k];
      if (k === "then") return undefined;
      return (...a) => {
        if (k === "child") n.kids.push(a[0]);
        else if (k === "children") n.kids.push(...a[0]);
        else if (k === "id") n.id_ = a[0];
        else if (k === "on_click") n.click = a[0];
        else if (k === "when" && a[0]) a[1](proxy);
        return proxy;
      };
    },
  });
  return proxy;
}
const input = () => {
  let value = "";
  const on = {};
  return { value: () => value, set_value: (v) => { value = v; }, on: (e, f) => { on[e] = f; }, focus() {},
    enter(v, cx) { value = v; on.submit?.({}, cx); } };
};

const tick = () => new Promise((done) => setImmediate(done));
const settle = async () => { for (let i = 0; i < 30; i++) await tick(); };
const lib = await import("../screens/questions/lib.js");
const { parseLastMessage, normalize, parseReport } = await import("../screens/questions/parse.js");

const term = (address, status, extra = {}) => ({ address, state: "live", turn: 1, labels: {}, ...extra,
  status: typeof status === "string" ? { state: status } : status });
const stored = (key, extra = {}) => ({ key, task: null, project: "proj", text: `Question ${key}`, kind: null,
  choices: [], recommended: null, session: false, thread: [], ...extra });

async function world({ terminals = [], list = [], screens = {}, model = null } = {}) {
  const f = globalThis.fake = { el, input, ran: [], sent: [], calls: [], timers: [], shared: {}, terminals,
    layout: { id: "root", children: [{ id: "questions-tab" }] }, props: {}, refuse: null };
  f.exec = async (program, args) => {
    if (program === "/h/.local/bin/claude") { f.calls.push(args); return { code: 0, stdout: JSON.stringify({ structured_output: model }) }; }
    if (args[0] === "questions") return { code: 0, stdout: JSON.stringify(list) };
    f.sent.push(args);
    if (f.refuse === args[0]) return { code: 1, stderr: "task-session: nope", stdout: "" };
    return { code: 0, stdout: "saved.", stderr: "" };
  };
  f.hc = async (args) => {
    const t = f.terminals.find((x) => x.address === args.at(-1) || args.includes(x.address));
    if (args[0] === "read") return { code: 0, stdout: JSON.stringify({ text: screens[t.address] ?? "" }) };
    if (args[0] === "get") return { code: 0, stdout: JSON.stringify(t) };
    f.sent.push(["hc", ...args]);
    t.status = { state: "working" };
    return { code: 0, stdout: "{}", stderr: "" };
  };
  const cx = { notify() {}, spawn: (fn) => { fn(cx); }, timer: {
    every: (_ms, fn) => { f.tick = () => fn(cx); },
    after: (ms, fn) => { const t = { ms, fn: () => fn(cx), off: false }; f.timers.push(t); return { cancel: () => { t.off = true; } }; },
  } };
  const Questions = (await import("../screens/questions/main.js")).default;
  const engine = new Questions();
  f.props = { engine: true };
  engine.init({}, cx);
  const view = new Questions();
  f.props = {};
  view.init({}, cx);
  const walk = (node, out = []) => {
    if (typeof node === "string") out.push(node);
    else if (node?.kids) { out.push(node); node.kids.forEach((k) => walk(k, out)); }
    return out;
  };
  const nodes = () => walk(view.render());
  const w = {
    f, cx, view,
    text: () => nodes().filter((n) => typeof n === "string").join("\n"),
    find: (id) => nodes().find((n) => n?.id_ === id),
    async click(id) { const n = w.find(id); assert.ok(n?.click, `no button ${id} in\n${w.text()}`); n.click({}, cx); await settle(); },
    async tick() { f.tick(); await settle(); },
    // run what is waiting out its delay (the Undo window)
    async wait() { for (const t of f.timers.splice(0)) if (!t.off && t.ms === 5000) t.fn(); await settle(); },
    count: () => f.shared["questions.count"],
  };
  await w.tick();
  return w;
}

test("yes and no are real buttons, Undo sends nothing, a refusal offers Retry", async () => {
  const w = await world({ list: [stored("p:a", { kind: "yesno" })] });
  await w.tick();
  assert.equal(w.count(), 1);
  await w.click("line-p:a");
  await w.click("opt-p:a-0");
  assert.match(w.text(), /Sending: Yes/);
  await w.click("undo-p:a");
  await w.wait();
  assert.deepEqual(w.f.sent, []);
  w.f.refuse = "answer";
  await w.click("opt-p:a-1");
  await w.wait();
  assert.deepEqual(w.f.sent, [["answer", "p:a", "no"]]);
  assert.match(w.text(), /nope/);
  w.f.refuse = null;
  await w.click("retry-p:a");
  assert.deepEqual(w.f.sent.at(-1), ["answer", "p:a", "no"]);
});

test("to do, choices, a written answer, Discuss, Later and the reply", async () => {
  const w = await world({ list: [stored("p:todo", { kind: "todo" }),
    stored("p:pick", { kind: "choose", choices: ["Red", "Blue"], recommended: 1 }),
    stored("p:free", { session: true, task: "t5", thread: [{ who: "jordy", text: "why?" }, { who: "claude", text: "because" }] })] });
  assert.match(w.text(), /Question p:free · replied/);
  await w.click("line-p:todo");
  await w.click("wrong-p:todo");
  w.view.input.enter("it crashed", w.cx);
  await w.wait();
  await w.click("line-p:pick");
  assert.match(w.text(), /2\. Blue · recommended/);
  await w.click("opt-p:pick-0");
  await w.wait();
  await w.click("line-p:free");
  assert.match(w.text(), /Claude: because/);
  await w.click("talk-p:free");
  w.view.input.enter("and then?", w.cx);
  await settle();
  await w.click("talk-p:free"); // nothing typed: Send takes it as it is
  await w.click("send-talk-p:free");
  await w.click("talk-p:free");
  w.view.input.enter("", w.cx);
  await settle();
  await w.click("go-p:free");
  await w.click("later-p:free");
  await w.click("week-p:free");
  await w.wait();
  assert.deepEqual(w.f.sent, [["answer", "p:todo", "something is wrong: it crashed"], ["answer", "p:pick", "Red"],
    ["talk", "p:free", "and then?"], ["talk", "p:free", ""], ["talk", "p:free", ""], ["continue", "t5"], ["later", "p:free", "week"]]);
});

test("a permission dialog becomes a card and a pick presses its number", async () => {
  const t = term("t1", { state: "blocked", kind: "permission", msg: "approve Bash: ls", app: "claude-code" });
  const w = await world({ terminals: [t], screens: { t1: "Do you want to proceed?\n❯ 1. Yes\n  2. No\n" } });
  assert.match(w.text(), /Stopped until you answer/);
  assert.equal(w.count(), 1);
  await w.click("opt-t1:1:" + w.f.shared["questions.live"].asks[0].id.split(":")[2] + "-2");
  assert.deepEqual(w.f.sent, []);
  await w.wait();
  assert.deepEqual(w.f.sent[0], ["hc", "keys", "t1", "2"]);
  assert.equal(w.f.shared["questions.live"].asks[0].state, "delivered");
});

test("a plain yes/no question from a finished turn gets Yes and No, from a classifier with no tools", async () => {
  const w = await world({ terminals: [term("t2", "done")], screens: { t2: "❯ do it\n\n⏺ Shall I ship it?\n" },
    model: { asks: true, yesno: true, kind: "QUESTION", question: "Shall I ship it?", options: [], questions: [], recommended: null, context: "", confidence: 1 } });
  assert.match(w.text(), /1\. Yes/);
  assert.match(w.text(), /2\. No/);
  const args = w.f.calls[0];
  assert.equal(args[args.indexOf("--tools") + 1], "");
});

test("no doubles: workers get permission cards only, and a recorded question shows once", async () => {
  const dialog = { state: "blocked", kind: "question", msg: "answer: Which? (A · B)" };
  const w = await world({
    terminals: [term("t3", dialog, { parent: "t9", name: "gi-impl" }), term("t4", "done", { parent: "t9", name: "gi-plan" }),
      term("t5", "done", { labels: { todoist: "t7" } })],
    screens: { t4: "❯ go\n\n⏺ Which one?\n", t5: "❯ go\n\n⏺ Which one?\n" },
    list: [stored("t7:x", { task: "t7" })],
    model: { asks: true, yesno: false, kind: "QUESTION", question: "Which one?", options: [], questions: [], recommended: null, context: "", confidence: 1 } });
  await w.tick();
  assert.equal(w.f.calls.length, 1); // the worker's turn was not even read by the model
  assert.equal(w.count(), 1);
  assert.doesNotMatch(w.text(), /Stopped until you answer/);
});

test("nothing is noticed while another layout is shown", async () => {
  const w = await world({ terminals: [term("t1", { state: "blocked", kind: "permission", msg: "approve Bash: ls" })] });
  w.f.shared = {};
  w.f.layout = { id: "root", children: [{ id: "asks" }] };
  await w.tick();
  assert.equal(w.f.shared["questions.live"], undefined);
});

test("who is a worker, and what the parser keeps", () => {
  assert.ok(lib.isWorker({ parent: "t1", name: "gi-impl" }));
  assert.ok(!lib.isWorker({ parent: "t1", name: "gi-orch" }));
  assert.ok(!lib.isWorker({ name: "gi-impl" }));
  assert.equal(lib.plain("see [[a-b]] and [[x|the note]]"), "see a-b and the note");
  assert.equal(parseLastMessage("❯ x\n\n⏺ Ready?\n").message, "Ready?");
  assert.deepEqual(normalize({ yesno: true, options: ["Now", "Later"] }).options, ["Now", "Later"]);
  assert.equal(parseReport({ kind: "question", msg: "answer: Which? (A (Recommended) · B)" }).recommended, 0);
});
