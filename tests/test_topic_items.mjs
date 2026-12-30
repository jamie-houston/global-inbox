// The issues and pull requests on a topic's page, as they are drawn. All data is made up.
//   node --test tests/test_topic_items.mjs
import assert from "node:assert/strict";
import { test } from "node:test";

const { itemsView, kept } = await import("../screens/task-list/items.js");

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
