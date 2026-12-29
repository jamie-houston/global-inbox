// Our Asks pane without Herdr: fake gpui and herdr modules, real state.js, recorded.js and main.js.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

const fake = (src) => `data:text/javascript,${encodeURIComponent(src)}`;
const stubs = {
  "gpui-kit": fake(`export class View {}; export const div = () => globalThis.fake.el(), svg = div, image = div;`),
  "gpui-base": fake(`export const v_flex = () => globalThis.fake.el(), h_flex = v_flex;
    export const InputState = { new: () => globalThis.fake.input() };
    export const Input = { new: (s) => globalThis.fake.el().child(s) };`),
  herdr: fake(`const f = () => globalThis.fake;
    export const exec = (...a) => f().exec(...a), hc = (a) => f().hc(a), home = () => "/h", appHome = () => "/h/app",
      terminals = () => f().terminals, agents = () => [], spaces = () => [{ id: "s1", name: "Home", active: true }],
      focused = () => null, theme = () => ({}), window = () => ({ visible: f().visible ?? true }), layout = () => f().layout,
      run = () => {}, readTextFile = async () => null, nextCommand = () => new Promise(() => {}),
      shared = (k) => f().shared[k], setShared = (k, v) => { f().shared[k] = JSON.parse(JSON.stringify(v)); };`),
};
register(fake(`const stubs = ${JSON.stringify(stubs)};
  export async function resolve(s, c, next) { return stubs[s] ? { url: stubs[s], shortCircuit: true } : next(s, c); }`));
globalThis.localStorage = { getItem: () => null, setItem() {} };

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
const settle = async () => { for (let i = 0; i < 30; i++) await new Promise((done) => setImmediate(done)); };
const lib = await import("../screens/task-asks/lib.js");

const q = (key, task, extra = {}) => ({ key, task, project: null, title: task && `Task ${task}`, text: `Question ${key}`,
  kind: null, choices: [], recommended: null, session: false, thread: [], ...extra });
const LIST = [q("t1:a", "t1", { kind: "yesno", session: true }), q("t2:a", "t2", { kind: "choose", choices: ["Red", "Blue"], recommended: 1 }),
  q("t1:b", "t1", { kind: "todo" }), q("proj:x", null, { project: "proj" })];
const ask = (id, extra = {}) => ({ id, address: `${id}-term`, space: "s1", agent: id, kind: "APPROVAL", state: "pending",
  question: `Live ${id}`, options: [{ n: 1, label: "Yes" }], detected_at: Date.now(), ...extra });

async function pane({ asks = [], list = LIST, show, terminals = [] } = {}) {
  const f = globalThis.fake = { el, input, terminals, calls: [], hcs: [], timers: [], shared: {},
    layout: { children: [{ id: "panel", children: [{ id: "panel-body", active: "asks" }] }] } };
  f.shared["asks.state"] = { schema: 1, asks };
  if (show) f.shared["task-asks.show"] = show;
  f.exec = async (program, args) => {
    f.calls.push(args);
    return { code: 0, stderr: "", stdout: args[0] === "questions" ? JSON.stringify(list) : "saved.\n" };
  };
  f.hc = async (args) => { f.hcs.push(args); return { code: 1, stdout: "", stderr: "" }; };
  const cx = { notify() {}, stop_propagation() {}, spawn: (fn) => fn(cx), timer: {
    every: (ms, fn) => { if (ms === 1000) f.watch = fn; },
    after: (_ms, fn) => { const t = { fn, off: false, cancel() { this.off = true; } }; f.timers.push(t); return t; },
  } };
  const Asks = (await import("../screens/task-asks/main.js")).default;
  const view = new Asks();
  view.init({}, cx);
  await settle();
  const all = (node = view.render(cx), out = []) => {
    out.push(node);
    for (const k of node?.kids ?? []) if (k) all(k, out);
    return out;
  };
  const text = () => all().filter((n) => typeof n === "string").join("\n");
  const click = async (id) => {
    const n = all().find((x) => x?.id_ === id);
    assert.ok(n?.click, `no button ${id}`);
    n.click({}, cx);
    await settle();
  };
  const fire = async () => { for (const t of f.timers.splice(0)) if (!t.off) t.fn(cx); await settle(); };
  const sent = () => f.calls.filter((c) => c[0] !== "questions");
  return { view, f, cx, text, click, fire, sent };
}

test("one list: stopped sessions first, then by task, then Projects, one count", async () => {
  const p = await pane({ asks: [ask("w")] });
  const text = p.text();
  assert.match(text, /5 waiting/);
  const at = ["Stopped until you answer", "Live w", "Task t1", "Question t1:a", "Question t1:b", "Task t2", "Projects", "Question proj:x"]
    .map((s) => text.indexOf(s));
  assert.deepEqual(at, [...at].sort((a, b) => a - b));
  assert.ok(at[0] >= 0);
});

test("a card's label narrows to its task; All questions goes back; closing forgets it", async () => {
  const p = await pane({ asks: [ask("w")], show: { task: "t1", at: Date.now() } });
  assert.match(p.text(), /2 waiting/);
  assert.match(p.text(), /Only: Task t1/);
  assert.doesNotMatch(p.text(), /Question t2:a|Question proj:x|Live w/);
  await p.click("all-questions");
  assert.match(p.text(), /5 waiting/);
  p.f.shared["task-asks.show"] = { task: "t2", at: Date.now() - 10000 };
  p.f.visible = false; // another app in front is not closing the pane
  p.f.watch(p.cx);
  p.f.watch(p.cx);
  assert.equal(p.f.shared["task-asks.show"].task, "t2");
  p.f.layout.children[0].hidden = true;
  p.f.watch(p.cx);
  assert.equal(p.f.shared["task-asks.show"].task, null);
});

test("a recorded prose card from the task's own session is shown once", () => {
  const asks = [ask("a", { delivery: "send" }), ask("b", { delivery: "send" }), ask("c")];
  const terminals = [{ address: "a-term", labels: { todoist: "t1" } }, { address: "b-term", labels: {} },
    { address: "c-term", labels: { todoist: "t1" } }];
  assert.deepEqual(lib.unrecorded(asks, LIST, terminals).map((a) => a.id), ["b", "c"]);
});

test("choose, yes/no, write and to do save through task-session; Undo sends nothing; no hc at all", async () => {
  const p = await pane();
  await p.click("opt-t1:a-1"); // No
  await p.click("undo-t1:a");
  await p.fire();
  assert.deepEqual(p.sent(), []);
  await p.click("opt-t1:a-0");
  await p.click("opt-t2:a-1");
  await p.click("opt-t1:b-0");
  await p.click("other-proj:x");
  p.view.recorded.input.enter("next week", p.cx);
  await p.click("later-t2:a").catch(() => {}); // it is waiting out its Undo
  await p.fire();
  assert.deepEqual(p.sent(), [["answer", "t1:a", "yes"], ["answer", "t2:a", "Blue"], ["answer", "t1:b", "it works"],
    ["answer", "proj:x", "next week"]]);
  assert.match(p.text(), /saved\./);
  assert.deepEqual(p.f.hcs, []);
});

test("Later, Discuss and Open terminal each run their own command", async () => {
  const p = await pane();
  await p.click("later-t2:a");
  await p.click("week-t2:a");
  await p.fire();
  await p.click("talk-t1:a");
  p.view.recorded.input.enter("why?", p.cx);
  await settle();
  await p.click("talk-t1:a"); // nothing typed: Send takes it as it is
  await p.click("send-talk-t1:a");
  await p.click("go-t1:a");
  assert.deepEqual(p.sent(), [["later", "t2:a", "week"], ["talk", "t1:a", "why?"], ["talk", "t1:a", ""], ["continue", "t1"]]);
});
