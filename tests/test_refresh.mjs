// Every panel that reads data has Refresh at its top. Overview's is in test_one_list.mjs's world, Details' with
// their own tests; here the smaller panels, each drawn with what it would have read, without running its `init`.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

const fake = (src) => `data:text/javascript,${encodeURIComponent(src)}`;
const stubs = {
  "gpui-kit": fake(`export class View {}; export const div = () => globalThis.fake.el(), svg = div, image = div;`),
  "gpui-base": fake(`export const v_flex = () => globalThis.fake.el(), h_flex = v_flex;
    export const InputState = { new: () => ({ value: () => "", set_value() {}, on() {}, focus() {} }) };
    export const Input = { new: () => globalThis.fake.el() };
    export const ScrollHandle = { new: () => ({ scroll_to_item() {} }) };`),
  herdr: fake(`const f = () => globalThis.fake;
    export const exec = async (cmd, args) => { f().ran.push(args[0]); return { code: 0, stdout: f().out[args[0]] ?? "[]", stderr: "" }; }, hc = async () => ({ code: 1 }),
      home = () => "/h", appHome = () => "/h/app", terminals = () => [], agents = () => [], spaces = () => [{ id: "s1", name: "Home", active: true, tabs: [] }], panes = () => [],
      focused = () => null, theme = () => ({}), window = () => ({ visible: true }), layout = () => ({}), layoutOptions = () => ({}), props = () => ({}), settings = () => ({}),
      run = () => {}, readTextFile = async () => null, nextCommand = () => new Promise(() => {}), checking = () => false,
      shared = (k) => f().shared[k], setShared = (k, v) => { f().shared[k] = v; };`),
};
register(fake(`const stubs = ${JSON.stringify(stubs)};
  export async function resolve(s, c, next) { return stubs[s] ? { url: stubs[s], shortCircuit: true } : next(s, c); }`));
globalThis.localStorage = { getItem: () => null, setItem() {} };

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

/** The panel, drawn with `state`: its Refresh, pressed, must stand above the list `under` and run `reads`. */
async function refreshes(name, state, under, reads) {
  const f = globalThis.fake = { el, ran: [], shared: {}, out: {} };
  const Panel = (await import(`../screens/${name}/main.js`)).default;
  const view = new Panel(), running = [];
  Object.assign(view, state);
  const cx = { notify() {}, stop_propagation() {}, spawn: (fn) => running.push(fn(cx)), timer: { after: () => ({ cancel() {} }), every() {} } };
  const all = (n, out = []) => { if (n?.id_) out.push(n); for (const k of n?.kids ?? []) all(k, out); return out; };
  const drawn = all(view.render(cx)), at = drawn.findIndex((n) => n.id_ === "refresh");
  assert.ok(at >= 0, `${name} has Refresh`);
  const list = drawn.findIndex((n) => n.id_ === under);
  assert.ok(list < 0 || at < list, `${name}: at the top`);
  const words = (n) => (typeof n === "string" ? [n] : (n?.kids ?? []).flatMap(words));
  assert.deepEqual(words(drawn[at]), ["Refresh"]);
  drawn[at].click({ click_count: 1 }, cx);
  while (running.length) await running.shift();
  if (reads) assert.ok(f.ran.includes(reads), `${name} runs ${reads}: ${f.ran}`);
  return view;
}

const counted = (view) => ({ ...view, refresh() { this.pressed = true; } });

test("Tasks", async () => {
  await refreshes("tasks", { projects: false, added: [], choices: {}, snoozed: {}, data: null, box: {}, busy: new Map() }, "list", "board");
});

test("Email review", async () => {
  const view = await refreshes("email-review", counted({ isHeader: false, data: { groups: [] }, later: [], past: [], errors: new Map(), gone: new Set(), jobs: [], open: new Set() }), "list");
  assert.ok(view.pressed);
});

test("Cards", async () => {
  await refreshes("task-cards", { id: null, data: { items: [], projects: [], groups: {}, front_desk: { id: "front-desk", name: "Front desk", needs: 0, unfiled: 0, chips: {} } }, busy: new Map(), inputs: new Map(), snoozing: null }, "cards", "cards");
});

test("Asks", async () => {
  const { Recorded } = await import("../screens/task-asks/recorded.js");
  const recorded = Object.assign(Object.create(Recorded.prototype), { list: [], error: null, tried: 0, said: null, pending: new Map(), busy: new Set(), errors: new Map() });
  await refreshes("task-asks", { recorded, all: false, config: null, drafts: {}, showAnswered: false }, "asks-list", "questions");
});

test("Questions", async () => {
  await refreshes("questions", { isEngine: false, pending: new Map(), busy: new Set(), errors: new Map(), open: new Set() }, "list", "questions");
});

