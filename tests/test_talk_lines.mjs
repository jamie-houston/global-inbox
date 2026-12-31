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

test("a thing's foot has the talks begun on it, wherever they stand, and what goes on with them", () => {
  const thing = { kind: "result", id: "r1", said: "The shelf is up." }, row = (id, h, more) => ({ id, talk: id, at: at(h), text: `words ${id}`, state: "way", ...more });
  const some = { projects: [{ project: null, quick: [row("j", 9, { box: true, thing: { kind: "job", id: "r1", said: "" } })], topics: [] },
    { project: "proj", quick: [row("a", 10, { thing }), row("b", 11, { talk: "a" }), row("c", 12)], topics: [{ name: "t", title: "T", state: "idea", page: { talk: [row("d", 13, { thing })] } }] }] };
  assert.deepEqual(lib.thingTalks(some, "result", "r1").map((t) => [t.id, t.rows.length]), [["d", 1], ["a", 2]]);
  assert.deepEqual(lib.thingTalks(some, "job", "r1").map((t) => t.id), ["j"]);
  assert.deepEqual(lib.thingTalks(null, "job", "r1"), []);
});

test("a result whose words may be answered on the Mac keeps what was asked of it, and its box is the button's", () => {
  const from = { name: "session", kind: "agent" }, row = { id: "r1", tool: "task-session", kind: "report", at: at(9), from, to: from, text: "Up.", result: "It holds.", state: "",
    buttons: { show: [{ box: "What is wrong?" }, { id: "not-right", label: "Not right" }], more: [] } };
  const card = (asks) => lib.card({ said: { mine: { me: "jordy", messages: [], finished: [{ ...row, asks }] }, agents: [], failed: {} } }, "m:s:r1", null);
  assert.equal(card(true).asked, "on:result:r1");
  assert.equal(card(true).words?.placeholder, "What is wrong?");
  assert.equal(card(false).asked, undefined);
  assert.equal(card(false).words?.placeholder, "What is wrong?");
});

test("what was said on a card is one talk: its first words, the newest, and new while the reply has the last word", () => {
  const talk = (c) => { const t = lib.cardTalk({ pick: "c:q", ...c }); return t && [t.title, t.newest, t.fresh]; };
  assert.equal(talk({ said: [], before: [{ who: "You", text: "x" }] }), null);
  assert.deepEqual(talk({ said: [{ who: "You", text: "Why?" }], before: [] }), ["Why?", "", false]);
  assert.deepEqual(talk({ said: [{ who: "You", text: "And red?" }, { who: "Reply", text: "Red too." }], before: [{ who: "you", text: "Why?" }] }), ["Why?", "Red too.", true]);
});

test("what is written on a thing goes to that thing, in a talk to the talk, else to the topic", () => {
  assert.deepEqual(lib.sayArgs("on:job:gi:sync", "-- why?", "Sync: failed"), ["topic", "--kind=job", "--about=Sync: failed", "--", "ask", "gi:sync", "-- why?"]);
  assert.deepEqual(lib.sayArgs("on:area:home", "What?"), ["topic", "--kind=area", "--", "ask", "home", "What?"]);
  assert.deepEqual(lib.sayArgs("talk:a1", "And?"), ["topic", "--", "more", "a1", "And?"]);
  assert.deepEqual(lib.sayArgs("search", "Hm?"), ["topic", "--", "say", "search", "Hm?"]);
});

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

test("a question from the box: what stands under it until it is opened, and the number beside Messages", () => {
  const way = { ...say("a", 9), box: true, state: "way" }, done = { ...say("b", 9, { came: "Blue.", reply_at: at(10), read: at(1) }), box: true, state: "answered" };
  assert.match(rules.boxUnder(way).words, /^On its way/);
  assert.deepEqual(rules.boxUnder(done), { reply: "Blue.", words: "" });
  assert.equal(rules.boxUnder({ ...done, read: at(11) }), null); // opened
  assert.equal(rules.boxUnder({ ...done, box: undefined }), null); // asked somewhere else
  assert.deepEqual(rules.boxUnder({ ...way, state: "none", why: "It took too long.", read: at(1) }), { words: "No answer came. It took too long.", again: true });
  assert.equal(rules.boxUnder({ ...way, state: "none", read: at(11) }), null);
  // opening a talk is said once for what is new in it: a reply, or that none came
  const failed = { ...way, state: "none", read: at(1) };
  assert.equal(rules.toRead([failed]), failed.at);
  assert.equal(rules.toRead([{ ...failed, read: at(11) }]), "");
  assert.equal(rules.toRead([way]), "");
  const row = (x) => lib.talkView({ projects: [{ project: "proj", quick: [x], topics: [] }] }, "a").rows[0].failed;
  assert.deepEqual([row(failed), row({ ...failed, read: at(11) }), row(way)], [true, undefined, undefined]);
  assert.equal(rules.toRead([{ ...failed, box: undefined }]), "");
  assert.match(rules.boxUnder({ ...done, needs: "paint it" }).words, /^This needs work done: paint it/);
  assert.equal(rules.boxNew([way, done, { ...done, id: "c" }, { ...done, id: "d", talk: "d" }, { ...done, talk: "e", box: false }]), 2);
});

test("a talk on no project: its line holds the reply, a press finds it, and Filter doesn't hide it while it is new", () => {
  const asked = { id: "q", talk: "q", kind: "say", at: at(9), box: true, state: "answered", project: null, text: "Cups?", came: { text: "A little over 4.", at: at(10) }, read: at(1),
    from: { name: "jordy", kind: "person" }, to: { name: "answering run", kind: "agent" }, asked: { card: null, topic: null, talk: "q" } };
  const data = { said: { mine: { me: "jordy", messages: [asked] }, agents: [], failed: {} } };
  const glance = { projects: [{ project: null, topics: [], quick: [{ id: "q", talk: "q", box: true, text: "Cups?", at: at(9), reply: "A little over 4.", reply_at: at(10), state: "done" }] }] };
  const [row] = lib.messagesOf(data, lib.TALK, { kind: "project", value: "project:garden" });
  assert.equal(lib.messageLine(data, row).under.reply, "A little over 4.");
  assert.deepEqual(lib.askedOn(data, glance, "m:s:q"), { name: null, talk: "q", key: "", pick: null, title: "Cups?" });
  const c = lib.talkView(glance, "q");
  assert.deepEqual([c.key, c.make, c.unfile], [null, ["topic", "--", "make", "q"], undefined]);
  glance.projects[0].project = "garden";
  assert.deepEqual(lib.talkView(glance, "q").unfile, ["topic", "--", "unfile", "q"]);
});
