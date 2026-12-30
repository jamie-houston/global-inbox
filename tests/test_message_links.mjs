// A topic, plan or card named in a message is a link: one rule for the Mac and the phone (core/view.js). All names are made up.
//   global-inbox practice run node --test tests/test_message_links.mjs
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";
import "../core/view.js";

const STUBS = `
  const make = (tag) => { const el = { tag, kids: [], set: {} }; const p = new Proxy(el, { get: (o, k) => {
    if (k in o || typeof k === "symbol") return o[k];
    if (k === "child") return (x) => { o.kids.push(x); return p; };
    if (k === "children") return (l) => { o.kids.push(...l); return p; };
    return (...a) => { o.set[k] = a.length > 1 ? a : a[0]; return p; };
  } }); return p; };
  export const div = () => make("div"), v_flex = () => make("v"), h_flex = () => make("h");
  export const Input = { new: () => make("input") }, TextView = { markdown: () => make("text") }, InputState = { new: () => ({}) };
  export const ScrollHandle = { new: () => ({ went: [], scroll_to_item(i) { this.went.push(i); }, offset: () => ({ y: 0 }), viewport_size: () => ({ height: 0 }), content_size: () => ({ height: 0 }) }) };
  export const theme = () => ({ selected: "SELECTED", accent: "ACCENT" });
  const no = () => null;
  export { no as exec, no as checking, no as closeOverlay, no as home, no as layout, no as layoutOptions, no as openOverlay, no as panes, no as props, no as readTextFile, no as writeTextFile,
    no as run, no as setShared, no as settings, no as shared, no as spaces, no as terminals, no as window, no as hc };`;
registerHooks({ resolve: (name, context, next) => (["gpui-kit", "gpui-base", "herdr"].includes(name) ? { url: `data:text/javascript,${encodeURIComponent(STUBS)}`, shortCircuit: true } : next(name, context)) });
const { messageLine } = await import("../screens/task-list/talks.js");

const { linkNames, namesIn } = viewRules;
const topics = [
  { title: "Paint the shed", name: "Paint the shed", to: "t1" },
  { title: "Retro", name: "Retro", to: "t2" },
  { title: "Secret garden party", name: "Secret garden party", private: true, to: "t3" },
];
const cards = [{ title: "Plan: a new gate", kind: "plan", to: "c1" }, { title: "Which hinge for the gate?", to: "c2" }, { title: "The hidden one here", private: true, to: "c3" }];
const names = linkNames(topics, cards);
const links = (text) => namesIn(text, names).filter((p) => p[1] !== null);

test("a name of two words or more is a link wherever it stands whole, in any case", () => {
  assert.deepEqual(links("I did paint the shed, then Which hinge for the gate? is open."), [["paint the shed", "t1"], ["Which hinge for the gate?", "c2"]]);
  assert.deepEqual(links("repaint the shed, paint the shedding, see /paint the shed"), []);
  assert.deepEqual(links("Approve a new gate first"), [["a new gate", "c1"]]); // a plan is named without "Plan:"
});

test("a name of one word is a link only when it is quoted or called a topic or a plan", () => {
  assert.deepEqual(links("We had a retro. Retro went well."), []);
  for (const text of ['See "Retro".', "See “Retro”.", "the topic Retro is done", "the Retro topic", "plan retro"]) assert.equal(links(text).length, 1, text);
  assert.deepEqual(links("Retrofit the topic Retrofit"), []);
});

test("a private one is no link, and the text stays as it was", () => {
  const text = 'Secret garden party and "The hidden one here"';
  assert.deepEqual(namesIn(text, names), [[text, null]]);
  assert.ok(!JSON.stringify(names).includes("garden party"));
});

test("the pieces are the whole text, and the longer of two names wins", () => {
  const two = linkNames([{ title: "the shed", to: "a" }, { title: "Paint the shed", to: "b" }], []);
  const text = "Go and paint the shed today, not the shed door.";
  assert.equal(namesIn(text, two).map((p) => p[0]).join(""), text);
  assert.deepEqual(namesIn(text, two).filter((p) => p[1]), [["paint the shed", "b"], ["the shed", "a"]]);
});

test("the Mac: a name in a message is pressed, and Back has a page to come to; the message's own marks press nothing", () => {
  const went = [], view = { pick: null, data: { cards: { items: [{ id: "q:x", kind: "question", title: "Which hinge for the gate?" }] } },
    topics: { open: "Fences", data: { projects: [{ project: "garden", topics: [{ name: "Paint the shed", title: "Paint the shed" }, { name: "Fences", title: "Fences" }] }] },
      fromCard: (topic, card) => went.push([topic, card]) } };
  assert.equal(messageLine(view, "l0", "Nothing named in the topic Fences"), "Nothing named in the topic Fences"); // the page that is open
  const line = messageLine(view, "l1", "[x](https://example.com) then paint the shed");
  assert.equal(line.tag, "text");
  line.set.on_link_click("https://example.com/");
  assert.deepEqual(went, []);
  line.set.on_link_click("https://name.invalid/1");
  assert.deepEqual(went, [[{ name: "Paint the shed", project: "garden" }, null]]);
});
