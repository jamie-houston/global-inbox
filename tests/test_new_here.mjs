// "2 new since you looked ↓" on a topic's page: a press always shows the first new thing. Herdr's elements are stand-ins, all data is made up.
//   global-inbox practice run node --test tests/test_new_here.mjs
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { registerHooks } from "node:module";
import { test } from "node:test";

const STUBS = `
  const make = (tag) => { const el = { tag, kids: [], set: {} }; const p = new Proxy(el, { get: (o, k) => {
    if (k in o || typeof k === "symbol") return o[k];
    if (k === "child") return (x) => { o.kids.push(x); return p; };
    if (k === "children") return (l) => { o.kids.push(...l); return p; };
    return (...a) => { o.set[k] = a.length > 1 ? a : a[0]; return p; };
  } }); return p; };
  export const div = () => make("div"), v_flex = () => make("v"), h_flex = () => make("h");
  export const Input = { new: () => make("input") }, TextView = { markdown: (_id, words) => { const t = make("text"); t.kids.push(words); return t; } }, InputState = { new: () => ({}) };
  export const ScrollHandle = { new: () => ({ went: [], scroll_to_item(i) { this.went.push(i); }, offset: () => ({ y: 0 }), viewport_size: () => ({ height: 0 }), content_size: () => ({ height: 0 }) }) };
  export const theme = () => ({ selected: "SELECTED", accent: "ACCENT" });
  const no = () => null;
  export { no as exec, no as checking, no as closeOverlay, no as home, no as layout, no as layoutOptions, no as openOverlay, no as panes, no as props, no as readTextFile, no as writeTextFile,
    no as run, no as setShared, no as settings, no as shared, no as spaces, no as terminals, no as window, no as hc };`;
registerHooks({ resolve: (name, context, next) => (["gpui-kit", "gpui-base", "herdr"].includes(name) ? { url: `data:text/javascript,${encodeURIComponent(STUBS)}`, shortCircuit: true } : next(name, context)) });
const { Topics } = await import("../screens/task-list/topics.js");
const lib = await import("../screens/task-list/lib.js");

const kidsOf = () => ({ kids: [], child(x) { this.kids.push(x); return this; } });

const OLD = "2030-01-01T10:00:00Z", LOOKED = "2030-01-02T10:00:00Z", NEW = "2030-01-03T10:00:00Z";
const answer = (n, at = OLD) => ({ id: `a${n}`, about: `Question ${n}`, text: `Answer ${n}`, at });
const came = (n, at = OLD, more = {}) => ({ id: `r${n}`, kind: "report", text: `Result ${n}`, left: "", at, ...more });
const say = (n, at = OLD) => ({ id: `s${n}`, text: `Talk ${n}`, at: OLD, reply: `Reply ${n}`, reply_at: at, state: "replied" });
const card = (n, at = OLD) => ({ id: `q${n}`, at, kind: "question", text: `Card ${n}`, needs: true, waits_for_reply: false });
const list = (n, make) => Array.from({ length: n }, (_, i) => make(i + 1));

function topics({ cards = [], steps = [], narrow = false, ...page }) {
  const view = { narrow, inputs: new Map(), holds: new Set(), unfolded: new Map(), big: (x) => x, dot: () => ({}), data: null, page: null, pick: null, placed: [],
    button: (id, label, press) => ({ tag: "button", id, label, press, kids: [], set: {} }) };
  view.save = () => {};
  const t = view.topics = new Topics(view);
  t.data = { stands: { waits: "Waits" }, projects: [{ project: "garden", topics: [{ name: "beds", title: "Beds", state: "waits", line: "", cards, steps, tasks: [], sessions: [], notes: [],
    page: { next: "", waits: "", since: LOOKED, new: 1, answers: [], came: [], talk: [], asked: [NEW, NEW, NEW], ...page } }] }] };
  return t;
}
const all = (el) => (el && typeof el === "object" ? [el, ...(el.kids ?? []).flatMap(all)] : []);
const words = (el) => (typeof el === "object" ? [...(typeof el?.label === "string" ? [el.label] : []), ...(el?.kids ?? []).map(words)].join(" ") : String(el));
/** With its folds open, as after a press on each. */
const unfolded = (t) => { for (const k of ["answers", "came", "talks"]) t.kept.add(`beds/${k}`); return t; };
const lit = (kids) => kids.flatMap(all).filter((el) => el.set?.bg === "SELECTED");
const draw = (t, ...more) => { const box = kidsOf(); t.one(box, "beds", ...more); return box.kids; };
const clock = () => { const due = []; const cx = { notified: 0, notify() { this.notified++; }, timer: { after: (ms, go) => { const x = { ms, go, cancel() { x.gone = true; } }; due.push(x); return x; } } };
  return { cx, run: (to) => { for (const x of due.filter((x) => x.ms <= to && !x.gone && !x.ran)) { x.ran = true; x.go(cx); } } }; };

/** Press the button, and say where the page went, what is lit and what was drawn. */
function press(t, { more = [], scroll = t.scroll } = {}) {
  const kids = draw(t, ...more), button = kids.flatMap(all).find((x) => x.id === "new-here");
  assert.ok(button, "the button is there");
  const { cx, run } = clock();
  button.press(cx);
  draw(t, ...more); // Herdr draws after a press: what was folded stands open
  run(100);
  run(100); // to the end of the page, and from there to it
  const after = draw(t, ...more), at = scroll.went.at(-1), shown = lit(after).map(words).join(" ");
  assert.equal(cx.notified > 0, true);
  run(10000);
  assert.deepEqual(lit(draw(t, ...more)), [], "only for a moment");
  return { at, shown, there: words(after[at]), button, went: scroll.went };
}

const CASES = {
  "a new answer: that answer is lit, not the block": [{ answers: [answer(1), answer(2, NEW)], steps: [{ n: 1, name: "Dig", done: false }] }, /^Question 2 .*Answer 2/, /^Question 2 /],
  "a new answer beside many steps, and none before it": [{ answers: [answer(1, NEW)], steps: list(30, (n) => ({ n, name: `Dig ${n}`, done: false })) }, /^Question 1 .*Answer 1/, /^▾ Your answers · 1 · 1 new$/],
  "a new result": [{ came: [came(1), came(2, NEW), came(3, NEW)] }, /^Result 2 /, /New since you looked/],
  "a new reply under an old result": [{ came: [came(1, OLD, { thread: [{ text: "Rain", at: NEW }] }), came(2)] }, /Result 1 .*Rain/, /^▾ What came out, in full · 2 · 1 new$/],
  "a new reply under a result that is folded away": [{ came: [came(1, OLD, { thread: [{ text: "Rain", at: NEW }] }), ...list(14, (n) => came(n + 1))] }, /Result 1 .*Rain/, /Result 1/],
  "a talk with a new reply": [{ talk: [say(1), say(2, NEW)] }, /Talk 2/, /^▾ Talks · 2 · 1 new$/],
  "a new reply in the oldest of many talks": [{ talk: [{ ...say(0, OLD), at: "2029-01-01T10:00:00Z", reply_at: NEW }, ...list(14, (n) => ({ ...say(n), at: `2030-02-${10 + n}T10:00:00Z`, reply_at: null, reply: null }))] }, /Talk 0/, /Talk 0/],
  "the new card, not the first one": [{ cards: [card(1), { ...card(3), at: undefined }, card(2, NEW)] }, /^Card 2 Jan 3, \d+:\d\d [AP]M$/, /Card 2/],
  "the first of several, as they stand on the page": [{ cards: [card(1)], answers: [answer(1, NEW)], came: [came(1, NEW)], talk: [say(1, NEW)] }, /Answer 1/, /^▾ Your answers · 1 · 1 new$/],
};
for (const [name, [data, shows, goes]] of Object.entries(CASES)) {
  test(`from its project: ${name}`, () => {
    const { shown, there } = press(topics(data));
    assert.match(shown.trim(), shows);
    assert.match(there, goes);
    assert.doesNotMatch(shown, /Dig/);
  });
  test(`from Search: ${name}`, () => {
    const t = topics(data), scroll = t.sideScroll; // any other handle
    const { shown, there } = press(t, { more: [false, new Set(), scroll], scroll });
    assert.match(shown.trim(), shows);
    assert.match(there, goes);
    assert.deepEqual(t.scroll.went, [], "the page under the search stays where it is");
  });
}

test("a second press lights it again, for the whole moment", () => {
  const t = topics({ came: [came(1, NEW)] }), { cx, run } = clock();
  const button = () => draw(t).flatMap(all).find((x) => x.id === "new-here");
  button().press(cx);
  run(100);
  button().press(cx);
  assert.equal(lit(draw(t)).length, 1);
  run(10000);
  assert.equal(lit(draw(t)).length, 0);
});

test("in a box that says no places it still lights the new thing", () => {
  const t = topics({ came: [came(1, NEW)] }), { cx, run } = clock(), made = [];
  const box = { child(x) { made.push(x); return this; } };
  t.one(box, "beds");
  made.flatMap(all).find((x) => x.id === "new-here").press(cx);
  t.one(box, "beds");
  run(100);
  assert.deepEqual(t.scroll.went, []);
  assert.equal(lit(draw(t)).length, 1);
});

test("nothing new: no button, and nothing is folded or drawn otherwise", () => {
  const t = topics({ answers: list(12, (n) => answer(n)), came: list(12, (n) => came(n)), talk: list(12, (n) => say(n)) }), shut = draw(t).flatMap(all).map((x) => x.label), kids = draw(unfolded(t));
  for (const words of ["▸ Your answers · 12", "▸ What came out, in full · 12", "▸ Talks · 12"]) assert.ok(shut.includes(words), words); // no word of new
  assert.equal(kids.flatMap(all).some((x) => x.id === "new-here"), false);
  assert.equal(kids.flatMap(all).filter((x) => x.label === "2 more").length, 2);
  assert.equal(kids.flatMap(all).filter((x) => x.label === "2 older").length, 1);
  assert.deepEqual(lit(kids), []);
});

test("a new reply under an old result opens up that one, not all after it", () => {
  const { came: got } = lib.topicView(topics({ came: [came(1, OLD, { thread: [{ text: "Rain", at: NEW }] }), ...list(300, (n) => came(n + 1))] }).data, "beds");
  assert.deepEqual([got.list.length, got.list[0].id, got.more], [11, "r1", 290]);
});

test("a new card that isn't drawn isn't counted", () => assert.equal(lib.topicView(topics({}).data, "beds").news, 0));

test("Search hands its page a scroll handle that the page follows", async () => {
  const { readFile } = await import("node:fs/promises");
  const main = await readFile(new URL("../screens/task-list/main.js", import.meta.url), "utf8");
  assert.match(main, /this\.cardScroll = ScrollHandle\.new\(\)/);
  assert.match(main, /track_scroll\(this\.cardScroll\)/);
  assert.match(main, /topics\.one\([^\n]*, this\.cardScroll\)/);
  assert.match(main, /topics\.answer\([^\n]*, this\.cardScroll\)/);
});

test("narrow: a topic's page has its own scroll handle, and the button moves that one", () => {
  const t = topics({ narrow: true, came: [came(1), came(2, NEW)] });
  t.open = "beds";
  const { there } = press(t);
  assert.equal(t.scroll, t.deep);
  assert.match(there, /New since you looked/);
  assert.deepEqual(t.page.went, []);
});

test("a put-off card that is new is counted and gone to", () => {
  const { shown, button } = press(topics({ cards: [card(1), { ...card(2, NEW), needs: false, until: Date.parse("2030-03-01T10:00:00Z") }] }));
  assert.match(button.label, /^1 new/);
  assert.match(shown, /Card 2/);
});

test("many new answers leave the way to the older ones", () => {
  const t = topics({ answers: [...list(5, (n) => answer(n)), ...list(12, (n) => answer(n + 5, NEW))] }), kids = draw(unfolded(t));
  assert.equal(kids.flatMap(all).filter((x) => x.label === "5 more").length, 1);
});

test("the page gone or another topic open before the light is off: no error, and nothing lit there", () => {
  const t = topics({ came: [came(1, NEW)] }), { cx, run } = clock(), beds = t.data.projects[0].topics[0];
  t.data.projects[0].topics.push({ ...beds, name: "path", title: "Path" });
  draw(t).flatMap(all).find((x) => x.id === "new-here").press(cx);
  const other = kidsOf();
  t.one(other, "path");
  run(100); // the folds were drawn: now it is lit, where that page is
  assert.equal(t.lit.name, "beds");
  assert.deepEqual(lit(other.kids), []);
  t.data = null;
  run(10000);
  assert.equal(t.lit, null);
});

test("a fold that is drawn late is waited for: the new thing is lit, not the shut fold", () => {
  const t = topics({ came: [came(1), came(2, NEW)] }), { cx, run } = clock();
  draw(t).flatMap(all).find((x) => x.id === "new-here").press(cx);
  run(100); // no frame yet
  assert.equal(t.lit, null);
  draw(t);
  run(100);
  assert.match(lit(draw(t)).map(words).join(" "), /Result 2/);
});

/** A page as Herdr scrolls it: rows of 40, a window of 200. A request is taken by the next frame, only the last one, and moves the least it needs. */
function page(rows, frameEvery) {
  const ROW = 40, WINDOW = 200, END = 12, due = [], h = { y: 0, asked: null, scroll_to_item(i) { this.asked = i; }, offset() { return { y: this.y }; },
    viewport_size: () => ({ height: WINDOW }), content_size: () => ({ height: rows * ROW + END }) };
  let now = 0;
  const cx = { notify() {}, timer: { after: (ms, go) => { const x = { at: now + ms, go, cancel() { x.gone = true; } }; due.push(x); return x; } } };
  const run = (to) => { for (; now < to; now++) {
    if (now % frameEvery === frameEvery - 1 && h.asked !== null) { h.y = Math.min(Math.max(h.y, (h.asked + 1) * ROW - WINDOW), h.asked * ROW); h.asked = null; }
    for (const x of due.filter((x) => x.at === now && !x.gone)) x.go(cx);
  } };
  return { h, cx, run, inside: (i) => i * ROW >= h.y && (i + 1) * ROW <= h.y + WINDOW };
}
for (const [what, frame] of [["fast", 16], ["slow", 130]]) for (const [where, results] of [["with much after it", [...list(12, (n) => came(n)), ...list(12, (n) => came(n + 12, NEW))]], ["at the very end", [...list(12, (n) => came(n)), came(13, NEW)]]]) {
  test(`${what} frames, a new result ${where}: it stands whole in the window, its heading above it`, () => {
    const t = unfolded(topics({ came: results })), kids = draw(t), { h, cx, run, inside } = page(kids.length, frame);
    const button = (() => { const box = kidsOf(); t.one(box, "beds", true, new Set(), h); return box.kids.flatMap(all).find((x) => x.id === "new-here"); })();
    button.press(cx);
    run(500);
    const heading = kids.findIndex((k) => words(k) === "New since you looked");
    assert.ok(heading > 0 && inside(heading) && inside(heading + 1), `scrolled ${h.y}, heading at ${heading * 40}`);
    assert.match(words(kids[heading + 1]), /^Result 13 /);
  });
}

for (const [what, frame] of [["fast", 16], ["slow", 130]]) {
  test(`${what} frames, a card that is opened stands with its top at the top of the window`, () => {
    const t = topics({}), { h, cx, run } = page(30, frame);
    Object.defineProperty(t, "scroll", { value: h });
    t.found = { last: 29, at: 10 };
    t.bring(cx);
    run(1500);
    assert.equal(h.y, 10 * 40);
  });
}

test("40 answers, 30 results and 30 talks, all new: a shut fold says how many, an open one draws every one", () => {
  const t = topics({ answers: list(40, (n) => answer(n, NEW)), came: list(30, (n) => came(n, NEW)), talk: list(30, (n) => say(n, NEW)) });
  const shut = draw(t).flatMap(all).map((x) => x.label);
  for (const words of ["▸ Your answers · 40 · 40 new", "▸ What came out, in full · 30 · 30 new", "▸ Talks · 30 · 30 new"]) assert.ok(shut.includes(words), words);
  const open = `${draw(unfolded(t)).map(words).join(" ")} `;
  for (const [what, n] of [["Answer", 40], ["Result", 30], ["Talk", 30]]) for (const i of list(n, (x) => x)) assert.ok(open.includes(`${what} ${i} `), `${what} ${i}`);
});

test("a session's line cuts its step off where it is narrow, never what its cache has left", () => {
  const t = topics({}), sec = Date.now() / 1000;
  const line = (more) => t.sessionLine(lib.projectView({ ...t.data, projects: [{ ...t.data.projects[0], sessions: [{ id: "s", name: "Sam", role: "impl", state: "idle", step: null, ...more }] }] }, "garden").sessions.live[0], () => {});
  const last = (row) => row.kids.at(-1);
  const both = last(line({ cache: sec + 200 }));
  assert.deepEqual(both.kids.map((x) => [words(x), "truncate" in x.set, "flex_none" in x.set]), [["idle (impl)", true, false], ["· cache: 3 min left", false, true]]);
  const plain = last(line({}));
  assert.deepEqual([words(plain), "truncate" in plain.set], ["idle (impl)", true]);
});
