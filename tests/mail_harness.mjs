// The "Needs me" tab without Herdr: fake gpui and herdr modules, the real main.js, mail.js and lib.js. Used by test_mail.mjs
// (a fake server) and mail_practice.mjs (the practice Hermes). `globalThis.fake.exec(cmd, args)` answers every command.
import { readFileSync } from "node:fs";
import { register } from "node:module";

import { answered } from "./fill.mjs";

export const BASE = "https://box.example:8443", PAGE = "https://box.example:8444"; // the made-up server in the made-up settings
const fake = (src) => `data:text/javascript,${encodeURIComponent(src)}`;
const stubs = {
  "gpui-kit": fake(`export class View {}; export const div = () => globalThis.fake.el();`),
  "gpui-base": fake(`export const v_flex = () => globalThis.fake.el(), h_flex = v_flex;
    export const ScrollHandle = { new: () => ({ scroll_to_item: (i) => (globalThis.fake.scrolled ??= []).push(i), offset: () => ({ y: 0 }), viewport_size: () => ({ height: 0 }), content_size: () => ({ height: 0 }) }) };
    export const TextView = { markdown: (id, text) => globalThis.fake.el().id(id).child(/-(result|left\d+)$/.test(id) ? text : globalThis.fake.drawn(text)) };
    export const InputState = { new: () => { if (globalThis.fake.drawing) throw new Error("InputState.new() while drawing"); return globalThis.fake.input(); } };
    export const Input = { new: (s) => { if (!s) throw new Error("no box"); return globalThis.fake.el().child(s); } };`),
  herdr: fake(`const f = () => globalThis.fake;
    export const exec = async (cmd, args, o) => { if (args[0] === "looked") { f().looks = (f().looks ?? 0) + 1; return { code: f().lookFails ? 1 : 0, stdout: "", stderr: "" }; } if (args[0] === "view" && args[1] === "--json") return f().viewsFail ? { code: 1, stdout: "", stderr: f().viewsFail } : { code: 0, stdout: JSON.stringify(f().views ?? []), stderr: "" }; f().ran.push([cmd, args]); return f().exec(cmd, args, o); },
    checking = () => false, closeOverlay = () => {}, openOverlay = () => {}, home = () => "/h", panes = () => f().panes ?? [], props = () => f().props ?? {}, layout = () => f().layout ?? {}, terminals = () => f().terminals ?? [], settings = () => f().settings ?? {}, layoutOptions = () => f().options ?? {},
    readTextFile = async (p) => f().files?.[p] ?? null, run = (c, a) => f().commands.push([c, a]), spaces = () => f().spaces ?? [], theme = () => new Proxy({}, { get: (_, k) => k }), window = () => ({ visible: !f().hidden }),
    shared = (k) => f().shared[k], setShared = (k, v) => { f().shared[k] = v; };`),
};
register(fake(`const stubs = ${JSON.stringify(stubs)};
  export async function resolve(s, c, next) { return stubs[s] ? { url: stubs[s], shortCircuit: true } : next(s, c); }`));

function el() {
  const node = { kids: [], id_: null, click: null, weight: null };
  const proxy = new Proxy(node, {
    get(n, k) {
      if (k in n) return n[k];
      if (k === "then") return undefined;
      return (...a) => {
        if (k === "child") { if (a[0] === undefined || a[0] === null) throw new Error("child of nothing"); n.kids.push(a[0]); }
        else if (k === "children") n.kids.push(...a[0]);
        else if (k === "id") n.id_ = a[0];
        else if (k === "on_click") n.click = a[0];
        else if (k === "on_link_click") n.link = a[0];
        else if (k === "on_key_down") n.keys = a[0];
        else if (k === "border_color") n.border = a[0];
        else if (k === "min_w" || k === "max_w" || k === "flex_none" || k === "w" || k === "h" || k === "w_full" || k === "max_w_full" || k === "max_h" || k === "overflow_y_scrollbar") n[`${k}_`] = a[0] ?? true;
        else if (k === "font_semibold") n.weight = "semibold";
        else if (k === "raw_html") n.raw = a[0];
        return proxy;
      };
    },
  });
  return proxy;
}
/** Markdown as it reads on the screen: a hard break is a new line, and an escaped mark is the mark. */
const drawn = (markdown) => markdown.replace(/\\\n/g, "\n").replace(/\\([!-/:-@[-`{-~])/g, "$1");
const input = () => {
  let value = "";
  const on = {};
  return { value: () => value, set_value: (v) => { if (typeof v !== "string") throw new Error("not text"); value = v; }, on: (e, f) => { on[e] = f; }, fire: (e, cx) => on[e]({}, cx) };
};

const NeedsMe = (await import("../screens/task-list/main.js")).default;

const STANDS = JSON.parse(readFileSync(new URL("../shapes/task-session-glance.json", import.meta.url), "utf8")).stands;

/** The tab reads today's cards with the projects, in one command. A test that answers only `cards` gets them put into that answer. */
const together = (exec) => async (cmd, args, o) => {
  const r = await exec(cmd, args, o);
  if (args[0] !== "projects-at-a-glance" || r.code !== 0) return r;
  const got = r.stdout ? JSON.parse(r.stdout) : {};
  if (got.cards !== undefined) return r;
  const cards = await exec(cmd, ["cards"], o);
  if (cards.code !== 0) return cards;
  return { ...r, stdout: JSON.stringify({ projects: [], loose: [], lines: [], stands: STANDS, tasks_as_of: null, ...got, cards: JSON.parse(cards.stdout || "null"), cards_error: null }) };
};

/** A tab with its Mail word picked. `exec(cmd, args)` answers commands; `fetch` must be set by the caller. */
export async function open(exec, word = "mail", herdr = {}) {
  globalThis.fake = { el, input, drawn, ran: [], commands: [], files: { "/h/.config/gi/settings.json": JSON.stringify({ dashboard: BASE, page: PAGE }) }, shared: { "needs-me.view": { word } }, exec: async (cmd, args, o) => answered(args, await together(exec)(cmd, args, o)), drawing: false, ...herdr };
  delete globalThis.overviewCopies; // each test begins with no other copy
  return copy(new NeedsMe());
}

/** One copy of a panel, begun; `beside(View)` begins another that sees the same Herdr. */
function copy(view) {
  const running = [];
  // A timer never runs by itself; `fire` runs one by hand, unless it was cancelled
  const after = (ms, f) => { let off = false; const timer = { ms, cancel() { off = true; }, fire: () => { if (!off) f(cx); off = true; } }; (globalThis.fake.timers ??= []).push(timer); return timer; };
  const cx = { notify() {}, spawn: (f) => running.push(f(cx)), timer: { after, every: (ms, f) => { cx[ms === 60000 ? "minute" : ms === 5000 ? "sessions" : "tick"] = () => f(cx); } } };
  view.init({}, cx);
  const settle = async () => { while (running.length) await running.shift(); };
  // as Herdr draws: the context is the one argument
  const draw = () => { globalThis.fake.drawing = true; try { return view.render(cx); } finally { globalThis.fake.drawing = false; } };
  const find = (id, node = draw()) => {
    if (node?.id_ === id) return node;
    for (const k of node?.kids ?? []) { const hit = find(id, k); if (hit) return hit; }
  };
  const click = (id, count = 1) => {
    const b = find(id);
    if (!b && id === `row-${view.pick}` && find("card")) return; // its line is the card that is open
    if (!b?.click) throw new Error(`${id} is not clickable`);
    b.click({ click_count: count }, cx);
    if (!globalThis.fake.holding) for (const t of [...(view.holds?.values() ?? [])]) t.fire?.(); // An answer's 4 s pass at once, unless a test holds them
  };
  const words = (node) => (typeof node === "string" ? [node] : (node?.kids ?? []).flatMap(words));
  const ids = () => { const out = []; const walk = (n) => { if (n?.id_) out.push(n.id_); for (const k of n?.kids ?? []) walk(k); }; walk(draw()); return out; };
  const tasks = () => { view.choose("tasks", cx); view.topics.inside = true; }; // the table of tasks, as "Show the task" opens it
  return { view, beside: (View) => copy(new View()), tasks, mail: view.mail, cx, settle, find, click, ids, text: () => words(draw()).join("\n"),
    type: (text) => view.mail.box.set_value(text), enter: () => view.mail.box.fire("submit", cx) };
}
