// The phone's page (core/page.js) on a stand-in for a document, with a made-up list, and all that it asks for and sends written down. For test_beside_local_page.mjs
// and test_local_page.mjs. Made-up words only.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createContext, runInContext } from "node:vm";

export const core = (name) => readFileSync(new URL(`../core/${name}`, import.meta.url), "utf8");
export class Node {
  constructor(tag) { Object.assign(this, { tagName: tag.toUpperCase(), children: [], dataset: {}, style: {}, attrs: {}, className: "", hidden: false, value: "", own: "" }); this.classList = { toggle() {}, contains: (c) => this.className.split(" ").includes(c) }; }
  append(...more) { for (const x of more) { const n = typeof x === "object" ? x : Object.assign(new Node("#text"), { own: String(x) }); n.up = this; this.children.push(n); } }
  get textContent() { return this.own + this.children.map((c) => c.textContent).join(""); }
  set textContent(t) { [this.own, this.children] = [String(t), []]; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  focus() {}
  get childNodes() { return this.children; }
  replaceChildren(...more) { this.children = []; this.append(...more); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  querySelectorAll(s) { const [tag, name] = s.split("."); return this.all().filter((n) => n.tagName === tag.toUpperCase() && n.classList.contains(name)); } // "a.web"
  after(n) { this.up.children.splice(this.up.children.indexOf(this) + 1, 0, n); n.up = this.up; }
}
const AT = "2026-12-20T09:00:00-06:00", PLAN = "## Parts\n### The wall\nStrip it.\n### The floor\nSand it.\n\n## Choices\n### Which colour?\n- red (recommended)\n- blue";
export const LIST = { machines: [{ name: "mac", at: new Date().toISOString(), saved: 0 }], views: [], states: [["needs", "Needs you"], ["planned", "Planned"]], fin: [], msgs: [], pressed: [], talked: [],
  cards: [
    { id: "c1", rec: true, private: false, machine: "mac", at: AT, until: 0, kind: "choose", text: "Which colour?", short: "Which colour?", choices: ["Blue", "Green"], recommended: 0, summary: [], project: "paint", plan: false, thread: [],
      buttons: { show: [{ id: "answer", label: "Blue", value: "Blue", main: true }, { id: "answer", label: "Green", value: "Green" }, { id: "box", label: "", box: "Or type an answer" }, { id: "send", label: "Send" }, { id: "discuss", label: "Discuss" }], more: [], say: "" } },
    { id: "c2", rec: true, private: false, machine: "mac", at: AT, until: 0, kind: "plan", title: "The door", text: "The plan is ready", short: "The plan is ready", choices: [], recommended: null, summary: ["One day"], project: "paint", plan: true, thread: [],
      buttons: { show: [{ id: "box", label: "", box: "What should change?" }, { id: "change", label: "Change" }], more: [], say: "" } }],
  projects: [{ project: "paint", id: "p1", queue: false, done: 0, cards: [], sessions: [], pressed: [], topics: [{ id: "t1", kind: "topic", title: "The door", state: "planned", line: "", project: "paint", steps: [], cards: [], sessions: [], pressed: [], do: ["say", "start"],
    buttons: { show: [{ id: "start", label: "Start", main: true }], more: [], say: "" }, page: { next: "", waits: "", answers: [], came: [], talk: [], since: AT, new: 1, new_at: "2026-12-21T09:00:00-06:00" } }] }],
  boxes: [{ id: "p1", project: "paint", quick: [], older: 0, pressed: [], buttons: { show: [{ id: "box", box: "A question or a new topic" }, { id: "ask", label: "Ask" }], more: [], say: "" } }],
  lines: [{ project: "paint", name: "paint", area: null, ids: ["c1", "c2"], rest: "planned", side: "" }] };

export async function phone({ before = "", list = LIST } = {}) {
  const ids = new Map(), sent = [], nothing = () => {}, store = {}, timers = [];
  const dom = { hidden: false, body: new Node("body"), activeElement: null, createElement: (t) => new Node(t), addEventListener: nothing, querySelector: () => null, getElementById: (i) => ids.get(i) ?? ids.set(i, new Node("div")).get(i) };
  const reply = (url) => (url === "/waiting" ? list : url === "/sent" ? { agent: "Robo", sent: [] } : url.startsWith("/plan/") ? { plan: PLAN } : { ok: true, text: "Saved." });
  const context = createContext({ console, document: dom, URL, TextEncoder, AbortSignal: { timeout: () => undefined }, crypto, scrollY: 0, scrollTo: nothing, setTimeout: (f) => timers.push(f), clearTimeout: nothing, setInterval: nothing, addEventListener: nothing, Option: Node, structuredClone,
    matchMedia: () => ({ matches: false, addEventListener: nothing }), location: { hash: "", pathname: "/", origin: "https://page.example" }, history: { state: null, pushState(s) { this.state = s; }, replaceState(s) { this.state = s; }, go() {} },
    localStorage: { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } },
    fetch: async (url, how = {}) => { sent.push([how.method ?? "GET", url, how.headers ?? {}, how.body ?? null]); return { ok: true, status: 200, headers: { get: () => null }, json: async () => JSON.parse(JSON.stringify(reply(url))) }; } });
  runInContext(`${before}\n${["delta.js", "plan.js", "view.js", "page.views.js", "page.mail.js", "page.js"].map(core).join("\n")}\nshow = () => {};
    const card = (id) => node(data.cards.find((c) => c.id === id), "card").make(), topicNodes = () => topicView(projects()[0].topics[0]).map((i) => i.make()), projectNodes = () => projectView(lines()[0]).map((i) => i.make());`, context);
  const settle = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r)); };
  await settle();
  const run = (code) => runInContext(code, context), nodes = (x) => (Array.isArray(x) || x[Symbol.iterator] ? [...x] : [x]).flatMap((n) => [n, ...n.all()]);
  const press = async (code, words) => { const b = nodes(run(code)).find((n) => n.tagName === "BUTTON" && n.textContent.startsWith(words)); assert.ok(b, words); b.onclick(); await settle(); };
  return { sent, run, press, settle, nodes, take: () => JSON.parse(JSON.stringify(sent.splice(0))) };
}
