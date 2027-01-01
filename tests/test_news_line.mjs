// The line on top of Overview (screens/task-list/news.js) without Herdr: what it says and what each button presses.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

const fake = (src) => `data:text/javascript,${encodeURIComponent(src)}`;
const stubs = {
  "gpui-kit": fake(`export const div = () => globalThis.el();`),
  "gpui-base": fake(`export const v_flex = () => globalThis.el(), h_flex = v_flex;`),
  herdr: fake(`export const theme = () => ({});`),
};
register(fake(`const stubs = ${JSON.stringify(stubs)};
  export async function resolve(s, c, next) { return stubs[s] ? { url: stubs[s], shortCircuit: true } : next(s, c); }`));

globalThis.el = () => {
  const node = { kids: [] };
  const proxy = new Proxy(node, { get: (n, k) => (k in n ? n[k] : k === "then" ? undefined : (...a) => {
    if (k === "child") n.kids.push(a[0]);
    if (k === "children") n.kids.push(...a[0]);
    return proxy;
  }) });
  return proxy;
};
const { newsLine } = await import("../screens/task-list/news.js");

const NEWS = { id: "mac-news-version", head: "A new version of Overview: 2 things new", said: "Two, and 1 more", commands: ["pull", "install"],
  notes: [{ title: "Two", lines: ["So it is."] }, { title: "One", lines: [] }] };

function screen(news = NEWS, said = {}) {
  const pressed = [], view = { jobs: { got: { news }, said, press: (id, what) => pressed.push([id, what]) }, button: (id, words, click) => ({ id, words, click }) };
  const draw = () => {
    const box = globalThis.el(), words = [], buttons = {};
    newsLine(view, box);
    const walk = (x) => (typeof x === "string" ? words.push(x) : "click" in x ? (buttons[x.words] = x.click) : x.kids.forEach(walk));
    box.kids.forEach(walk);
    return { words, buttons, drawn: box.kids.length };
  };
  return { draw, pressed, view };
}

test("nothing new, nothing drawn", () => {
  assert.equal(screen(null).draw().drawn, 0);
});

test("the line, its notes, and Put off with the three lengths", () => {
  const s = screen();
  let got = s.draw();
  assert.deepEqual(got.words, [NEWS.head, NEWS.said]);
  assert.deepEqual(Object.keys(got.buttons), ["Copy the two commands", "What's new", "Put off"]);
  got.buttons["Copy the two commands"]({});
  got.buttons["What's new"]({});
  got = s.draw();
  assert.ok(got.words.includes("So it is.") && got.buttons.Less);
  got.buttons["Put off"]({});
  got = s.draw();
  for (const words of ["1 hour", "Tomorrow", "Until the next update"]) {
    got.buttons[words]({});
    assert.ok(!s.view.newsOff);
    s.view.newsOff = true;
  }
  assert.deepEqual(s.pressed.map(([, what]) => what), ["copy", "off-hour", "off-day", "off-next"]);
});

test("where nothing can be copied it has Run now, and an old \"Put off\" isn't said again", () => {
  const s = screen({ ...NEWS, commands: [], notes: [] }, { "mac-news-version": ["Put off", false] });
  const got = s.draw();
  assert.deepEqual(Object.keys(got.buttons), ["Run now", "Put off"]);
  assert.ok(!got.words.includes("Put off for") && got.words.length === 2);
});

test("Update now in place of the copy, and what is pressed is the version that was shown", () => {
  const s = screen({ ...NEWS, off: true, act: [["update-abc", "Update now"]] });
  const got = s.draw();
  assert.deepEqual(Object.keys(got.buttons), ["Update now", "What's new", "Put off"]);
  got.buttons["Update now"]({});
  assert.deepEqual(s.pressed, [["mac-news-version", "update-abc"]]);
});

test("while it updates there is nothing to press, and it looks again soon", () => {
  const s = screen({ ...NEWS, notes: [], commands: [], off: false, act: [] }, { "mac-news-version": ["Updating…", false] });
  const got = s.draw();
  assert.deepEqual(Object.keys(got.buttons), []);
  assert.deepEqual(got.words, [NEWS.head, NEWS.said]);
});

test("Updated has OK and the way back; a failure has the installer's words, and the two commands where nothing else works", () => {
  const done = screen({ ...NEWS, commands: [], off: false, act: [["ok", "OK"], ["go-back", "Go back to the version before"]] }).draw();
  assert.deepEqual(Object.keys(done.buttons), ["OK", "What's new", "Go back to the version before"]);
  const broken = screen({ ...NEWS, state: "broken", copy: true, notes: [], off: false, act: [["ok", "OK"]], more: ["The installer said:", "no room"] }).draw();
  assert.deepEqual(Object.keys(broken.buttons), ["OK", "Copy the two commands"]);
  assert.deepEqual(broken.words.slice(2), ["The installer said:", "no room"]);
  const locked = screen({ ...NEWS, state: "halfway", copy: true, commands: ["rm a.lock"], notes: [], off: false, act: [["finish", "Finish"]], more: ["1. Close it."] }).draw();
  assert.deepEqual(Object.keys(locked.buttons), ["Finish", "Copy the command"]);
});
