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
  export const Input = { new: () => make("input") }, TextView = { markdown: (_id, words) => Object.assign(make("text"), { words }) }, InputState = { new: () => ({}) };
  export const ScrollHandle = { new: () => ({ went: [], scroll_to_item(i) { this.went.push(i); }, offset: () => ({ y: 0 }), viewport_size: () => ({ height: 0 }), content_size: () => ({ height: 0 }) }) };
  export const theme = () => ({ selected: "SELECTED", accent: "ACCENT" });
  const no = () => null;
  export { no as exec, no as checking, no as closeOverlay, no as home, no as layout, no as layoutOptions, no as openOverlay, no as panes, no as props, no as readTextFile, no as writeTextFile,
    no as run, no as setShared, no as settings, no as shared, no as spaces, no as terminals, no as window, no as hc };`;
registerHooks({ resolve: (name, context, next) => (["gpui-kit", "gpui-base", "herdr"].includes(name) ? { url: `data:text/javascript,${encodeURIComponent(STUBS)}`, shortCircuit: true } : next(name, context)) });
const { written } = await import("../screens/task-list/talks.js");
await import("../screens/task-list/lib.js");
const messageLine = (view, id, words) => written(view, id, words, { named: true })[0];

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

test("a name inside an address, a file's name or code is no link", () => {
  for (const text of ["https://box.example/?q=paint the shed", "see `paint the shed`", "open paint the shed.md", "the topic retro.md"]) assert.deepEqual(links(text), [], text);
  assert.equal(links("Go and paint the shed. It is `dry`: https://box.example/a").length, 1);
});

test("two topics with one name, or two cards, are no link: it could be the wrong one; a topic goes before a card", () => {
  const two = linkNames([{ title: "Mend the gate", name: "gate-1", to: "a" }, { title: "Mend the gate", name: "gate-2", to: "b" }, { title: "Clean the pond", to: "c" }],
    [{ short: "Which paint?", to: "d" }, { short: "Which paint?", to: "e" }, { short: "Clean the pond", to: "f" }]);
  assert.deepEqual(namesIn("Mend the gate, clean the pond. Which paint?", two).filter((p) => p[1]), [["clean the pond", "c"]]);
});

test("the Mac: a name in a message is pressed, and Back has a page to come to; the message's own marks press nothing", () => {
  const went = [], view = { pick: null, data: { cards: { items: [{ id: "q:x", kind: "question", title: "garden", short: "Which hinge for the gate?", private: false }] } },
    topics: { open: "Fences", data: { projects: [{ project: "garden", topics: [{ name: "Paint the shed", title: "Paint the shed" }, { name: "Fences", title: "Fences" }] }] },
      fromCard: (topic, card) => went.push([topic, card]) } };
  assert.ok(!messageLine(view, "l0", "Nothing named in the topic Fences").words.includes("name.invalid")); // the page that is open
  const line = messageLine(view, "l1", "[x](https://example.com) then paint the shed");
  assert.equal(line.tag, "text");
  assert.match(line.words, /\[paint the shed\]\(https:\/\/name\.invalid\/1\)$/);
  line.set.on_link_click("https://example.com/");
  assert.deepEqual(went, []);
  line.set.on_link_click("https://name.invalid/1");
  assert.deepEqual(went, [[{ name: "Paint the shed", project: "garden" }, null]]);
});

test("the Mac: a card is named by its question, not by its project; a private one, or one not known to be ordinary, is no link", () => {
  const view = (card, topics = []) => ({ pick: null, data: { cards: { items: [{ id: "q:x", kind: "question", title: "Garden club", short: "Which hinge for the gate?", ...card }] } }, topics: { data: { projects: [{ project: "Garden club", cards: [], topics }] } } });
  const linked = (v, words) => messageLine(v, "l", words).words.includes("name.invalid");
  assert.ok(linked(view({ private: false }), "So: which hinge for the gate?"));
  assert.ok(!linked(view({ private: false }), "Garden club is well"));
  assert.ok(linked(view({ private: false, title: "Buy a hinge", task: "t1" }), "First buy a hinge"));
  for (const more of [{ private: true }, {}]) assert.ok(!linked(view(more), "So: which hinge for the gate?"));
  assert.ok(!linked(view({ private: false }, [{ name: "x", title: "x y", cards: [{ id: "q:x", private: true }] }]), "So: which hinge for the gate?")); // its session turned private since
});
