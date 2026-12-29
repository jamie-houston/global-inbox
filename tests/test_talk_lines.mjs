// Talks on projects, topics and in Messages: the rules every screen draws them by. Made-up talks.
import assert from "node:assert/strict";
import test from "node:test";
import "../core/view.js";
import * as lib from "../screens/task-list/lib.js";

const rules = globalThis.viewRules;
const at = (h) => `2026-03-02T${String(h).padStart(2, "0")}:00:00+00:00`;
const say = (id, h, more = {}) => ({ id, talk: "a", kind: "say", at: at(h), text: `words ${id}`, ...more });

test("a reply is unread after the talk was read, else after the look at its page", () => {
  const x = { reply_at: at(10) };
  assert.equal(rules.unread({ ...x, read: at(9) }, at(11)), true);
  assert.equal(rules.unread({ ...x, read: at(11) }, at(9)), false);
  assert.equal(rules.unread(x, at(9)), true);
  assert.equal(rules.unread(x, undefined), false);
  assert.equal(rules.unread({ read: at(9) }, undefined), false);
});

test("Messages has one line for a talk: the newest, what it began with, and a dot", () => {
  const rows = [say("m2", 12, { came: { text: "It is blue.", at: at(13) }, read: at(11) }), { id: "o", talk: "o", kind: "report", at: at(11), text: "done" }, say("a", 9, { read: at(11) })];
  const [one, other] = rules.talkHeads(rows);
  assert.deepEqual([one.id, one.began, one.newest, one.fresh], ["m2", "words a", "It is blue.", true]);
  assert.equal(other, rows[1]);
  assert.equal(rules.talkHeads([say("a", 9, { came: "Blue.", reply_at: at(10), read: at(9) })])[0].fresh, true); // as the phone has it
});

const data = { projects: [{ project: "proj", since: at(8), quick: [{ id: "q", talk: "q", at: at(9), text: "Quick one?", reply: "Yes.", reply_at: at(10), state: "done" }], topics: [
  { name: "search", title: "Search", state: "works", page: { since: at(8), talk: [{ id: "a", talk: "a", at: at(11), text: "Which colour?", reply: "Blue.", reply_at: at(12), read: at(13), state: "done" }] } }] }] };

test("a project's foot has its own talks and its topics', the newest first; a topic's only its own", () => {
  const whole = lib.footTalks(data, "proj");
  assert.deepEqual(whole.map((t) => [t.id, t.under, t.fresh]), [["a", "Search", false], ["q", "", true]]);
  assert.deepEqual(lib.footTalks(data, "proj", "search").map((t) => [t.id, t.under]), [["a", ""]]);
});

test("a line of Messages that was written on a topic opens its talk", () => {
  const msg = { kind: "say", project: "proj", talk: "a", asked: { card: null, topic: "t1" } };
  assert.equal(rules.askedAt(msg).talk, "a");
  assert.equal(rules.askedAt({ ...msg, asked: { card: "c1", topic: "t1" } }).talk, undefined);
});

test("what the front desk did with a talk is its newest words, and ends the word that it has it", () => {
  const x = say("a", 9, { needs: "look", desk: true, did: [{ words: "Started:", title: "Job review" }] });
  assert.equal(rules.didWords(x), "Started: Job review");
  assert.equal(rules.needsWords(x), "This needs work done: look");
  assert.equal(lib.talksOn({ projects: [{ project: "proj", quick: [x], topics: [] }] }, "proj")[0].newest, "Started: Job review");
});

test("a line from the older files, which had no time, says none", () => {
  assert.equal(lib.ago("1970-01-01T00:00:00+00:00"), "");
  assert.equal(lib.ago(new Date(Date.now() - 7200000).toISOString()), "2h");
});
