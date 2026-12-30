// The issues and pull requests on a topic's page, as they are drawn. All data is made up.
//   node --test tests/test_topic_items.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

import { open } from "./mail_harness.mjs";

const { itemsView, kept, pressArgs, pressSaid } = await import("../screens/task-list/items.js");
globalThis.fetch = async () => { throw new Error("no server"); };

const NOW = Date.parse("2030-03-01T12:00:00Z"), at = (min) => NOW / 1000 - min * 60;
const PR = { ref: "github:example/garden#4", kind: "pr", title: "Oil the gate", url: "https://github.com/example/garden/pull/4", state: "waiting", says: "Review required", turn: "other", why: "waits for a review" };
const ISSUE = { ref: "github:example/garden#3", kind: "issue", title: "The gate sticks", url: "https://github.com/example/garden/issues/3", state: "open", says: "Open", turn: "me", why: "given to you" };
const ids = (...items) => items.map(({ ref }) => ({ ref }));
const view = (items, more = {}) => itemsView(ids(...items), { got: { items, problems: [], ...more } }, NOW);

test("a topic without items has no list", () => {
  assert.equal(itemsView([], undefined, NOW), null);
  assert.equal(itemsView(undefined, undefined, NOW), null);
});

test("one line each: title, state, whose turn, and one age for all", () => {
  const v = view([{ ...PR, seen: at(3) }, { ...ISSUE, seen: at(3) }]);
  assert.deepEqual(v.rows.map((r) => [r.title, r.says, r.id, r.dot, r.when]), [
    ["Oil the gate", "Review required · their turn: waits for a review", "PR example/garden#4", "grey", ""], ["The gate sticks", "Open · your turn: given to you", "Issue example/garden#3", "red", ""]]);
  assert.equal(v.when, "read 3m ago");
});

test("a merged one says so, and is nobody's turn", () => {
  const [r] = view([{ ...PR, state: "done", says: "Merged", turn: undefined, why: undefined, seen: at(0) }]).rows;
  assert.deepEqual([r.says, r.dot], ["Merged", "ring"]);
});

test("different ages stand at their own lines", () => {
  const v = view([{ ...PR, seen: at(3) }, { ...ISSUE, seen: at(120) }]);
  assert.deepEqual([v.when, ...v.rows.map((r) => r.when)], ["", "read 3m ago", "read 2h ago"]);
});

test("one that is gone", () => assert.match(view([{ ref: PR.ref, kind: "issue", title: null, state: "gone", seen: at(0) }]).rows[0].says, /^Gone, or no longer visible/));

test("while it is read, and without a source: the ids, as links where there is an address", () => {
  const v = itemsView(ids(PR), undefined, NOW);
  assert.deepEqual([v.when, v.rows[0].title, v.rows[0].url], ["reading…", "example/garden#4", ""]);
  assert.equal(view([{ ref: PR.ref, url: "https://github.com/example/garden/issues/4" }]).rows[0].url, "https://github.com/example/garden/issues/4");
  assert.equal(view([{ ref: PR.ref, url: "file:///etc/passwd" }]).rows[0].url, "");
});

test("a source that is away: how it was, its age, and what to do", () => {
  const why = "the program `gh` wasn't found. Install it, or if you have it, put a link to it in ~/.local/bin";
  const v = view([{ ...PR, seen: at(120) }], { problems: [{ source: "github", why }] });
  assert.equal(v.when, "read 2h ago");
  assert.equal(v.notes[0], `github can't be read now: ${why}. This is how it was.`);
  assert.doesNotMatch(view([{ ref: PR.ref, url: null }], { problems: [{ source: "github", why }] }).notes[0], /how it was/);
  assert.match(itemsView(ids(PR), { error: "it broke" }, NOW).notes[0], /it broke/);
});

test("what has no copy on disk stays in memory, with its age", () => {
  const before = { items: [{ ...PR, seen: at(30) }] };
  const away = [{ source: "github", why: "not reachable" }];
  assert.equal(kept({ items: [{ ref: PR.ref, url: null }], problems: away }, before).items[0].title, "Oil the gate");
  assert.equal(kept({ items: [{ ref: PR.ref, url: null }], problems: [] }, before).items[0].title, undefined, "the source was taken out");
  assert.equal(kept({ items: [{ ...PR, says: "Merged", seen: at(0) }], problems: [] }, before).items[0].says, "Merged");
  assert.equal(kept({ items: [{ ref: ISSUE.ref }], problems: [] }, before).items[0].title, undefined);
});

test("the lines are what hangs on the topic now, not what was last read", () => {
  const got = { items: [{ ...PR, seen: at(3) }], problems: [] };
  assert.deepEqual(itemsView(ids(ISSUE), { got, error: "it broke" }, NOW).rows.map((r) => r.ref), [ISSUE.ref]);
  assert.deepEqual(itemsView(ids(ISSUE, PR), { got }, NOW).rows.map((r) => r.title), ["example/garden#3", "Oil the gate"]);
});

test("only an https address is pressed, with no name or password in it, and a long title is cut", () => {
  const at = (url) => view([{ ref: "github:example/garden#4", kind: "pr", title: "T", state: "open", url, seen: NOW / 1000 }]).rows[0].url;
  assert.equal(at("https://github.com/example/garden/pull/4"), "https://github.com/example/garden/pull/4");
  for (const url of ["http://example.com/pull/4", "https://name:word@example.com/x", "https://name@example.com/x", "javascript:alert(1)", "file:///etc/hosts", "https://", ""]) assert.equal(at(url), "", url);
  const long = view([{ ref: "github:example/garden#4", kind: "pr", title: "word ".repeat(100), state: "open", seen: NOW / 1000 }]).rows[0].title;
  assert.ok(long.length <= 120 && long.endsWith("…"), long);
});

// --- closing and reopening an issue, from its line ---

test("an issue that may be closed or opened has the press, and nothing else has one", () => {
  const press = (item) => view([{ ...item, seen: at(0) }]).rows[0].press;
  assert.deepEqual(press({ ...ISSUE, can: { done: null }, version: "v1" }), { what: "done", label: "Close", version: "v1" });
  assert.deepEqual(press({ ...ISSUE, state: "done", can: { reopen: null }, version: "v2" }), { what: "reopen", label: "Reopen", version: "v2" });
  for (const item of [ISSUE, { ...ISSUE, can: {} }, { ...PR, can: { done: null } }, { ...ISSUE, kind: "task", can: { done: null } }, { ...ISSUE, state: "gone", can: { done: null } }])
    assert.equal(press(item), undefined, JSON.stringify(item));
  assert.equal(itemsView(ids(ISSUE), undefined, NOW).rows[0].press, undefined, "not read yet");
});

test("the command of a press has the id, the version and the press, and no word of the issue", () => {
  assert.deepEqual(pressArgs({ ref: ISSUE.ref, what: "done", version: "v1" }, "p1"), ["done", ISSUE.ref, "--version=v1", "--press=p1", "--json"]);
  assert.deepEqual(pressArgs({ ref: ISSUE.ref, what: "done", value: { reason: "not planned" }, version: "v1" }, "p2"), ["done", ISSUE.ref, "reason=not planned", "--version=v1", "--press=p2", "--json"]);
  assert.deepEqual(pressArgs({ ref: ISSUE.ref, what: "reopen" }, "p3"), ["reopen", ISSUE.ref, "--press=p3", "--json"]);
});

test("each outcome is said, and only a done one can be undone", () => {
  const said = (got, what = "done", code = got.outcome === "done" ? 0 : 1) => pressSaid({ ref: ISSUE.ref, what }, { code, stdout: JSON.stringify(got), stderr: "" });
  const undo = { what: "reopen", value: null, version: "v2" };
  assert.deepEqual(said({ outcome: "done", undo }), { words: "Closed.", bad: false, undo: { ref: ISSUE.ref, ...undo } });
  assert.equal(said({ outcome: "done", undo: null }, "reopen").words, "Reopened.");
  for (const [outcome, words] of [["changed meanwhile", /^Nothing was changed: it changed since/], ["surely not sent", /^Nothing was changed: it couldn't be reached/],
    ["not possible", /^Nothing was changed: only an issue/], ["unsure", /^It isn't known whether this was done/]]) {
    const got = said({ outcome, why: outcome === "not possible" ? "only an issue" : null, undo });
    assert.match(got.words, words, outcome);
    assert.deepEqual([got.bad, got.undo], [true, undefined], outcome);
  }
  assert.equal(said({ outcome: "surely not sent", why: "not signed in" }).words, "Nothing was changed: not signed in.");
  assert.equal(said({ outcome: "surely not sent", why: "not reachable" }).words, "Nothing was changed: it couldn't be reached.");
  assert.match(pressSaid({ what: "done" }, { code: 1, stdout: "", stderr: "Nothing was changed: there is no such source\n" }).words, /no such source/);
  for (const r of [{ code: 1, stdout: "", stderr: "Traceback" }, { code: null, stdout: "half {", stderr: "" }, undefined])
    assert.match(pressSaid({ what: "done" }, r).words, /^It isn't known/);
});

test("on the topic's page: a press sends once, reads again, and Undo sends the change back", async () => {
  const issueNow = { ...ISSUE, can: { done: null }, version: "v1", seen: NOW / 1000 };
  const answered_ = { outcome: "done", why: null, undo: { what: "reopen", value: null, version: "v2" } };
  let reads = 0, waits;
  const p = await open(async (cmd, args) => {
    if (cmd.endsWith("/items")) { await waits; return { code: 0, stderr: "", stdout: JSON.stringify(answered_) }; }
    if (args[0] === "topic-items") { reads++; return { code: 0, stderr: "", stdout: JSON.stringify({ items: [issueNow, { ...PR, can: {}, seen: NOW / 1000 }], problems: [] }) }; }
    return { code: 0, stderr: "", stdout: "" };
  }, "topics", {});
  await p.settle();
  const topics = p.view.topics, name = "Beds";
  const { div } = await import("gpui-kit");
  topics.data = { projects: [{ name: "garden", topics: [{ name, items: ids(issueNow, PR) }], cards: [] }], loose: [], lines: [] };
  topics.open = name;
  const draw = () => { globalThis.fake.drawing = true; const box = div(); topics.itemLines(box, name); globalThis.fake.drawing = false; return box; };
  const find = (id, node) => (node?.id_ === id ? node : (node?.kids ?? []).reduce((hit, k) => hit ?? find(id, k), undefined));
  const words = (node) => (typeof node === "string" ? [node] : (node?.kids ?? []).flatMap(words)).join(" ");
  topics.readItems(p.cx);
  await p.settle();
  assert.ok(find(`item-press-${ISSUE.ref}`, draw()), "the issue has its press");
  assert.equal(find(`item-press-${PR.ref}`, draw()), undefined, "a pull request has none");
  let go; waits = new Promise((r) => { go = r; });
  const button = find(`item-press-${ISSUE.ref}`, draw());
  button.click({}, p.cx);
  button.click({}, p.cx); // pressed twice
  assert.equal(find(`item-press-${ISSUE.ref}`, draw()), undefined, "no press while one is on its way");
  assert.match(words(draw()), /Closing…/);
  const before = reads;
  go(); await p.settle();
  const sent = () => globalThis.fake.ran.filter(([cmd]) => cmd.endsWith("/items")).map(([, a]) => a);
  assert.equal(sent().length, 1);
  assert.deepEqual(sent()[0].slice(0, 3), ["done", ISSUE.ref, "--version=v1"]);
  assert.ok(reads > before, "read again at once");
  assert.match(words(draw()), /Closed\./);
  find(`item-undo-${ISSUE.ref}`, draw()).click({}, p.cx);
  await p.settle();
  assert.deepEqual(sent()[1].slice(0, 3), ["reopen", ISSUE.ref, "--version=v2"]);
  assert.notEqual(sent()[1].at(-2), sent()[0].at(-2), "a press of its own");
});
