// A link to a topic, a talk, a project, a decision or a card, on the Mac: followed, it opens that place with Back from there; gone,
// it says so; "Copy link" stands under More. Made-up data.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { P, TOPICS, answers } from "./buttons_world.mjs";
import { open } from "./mail_harness.mjs";

const lib = await import("../screens/task-list/lib.js");
const TOPIC = TOPICS[0][1];

async function tab(linked, herdr) {
  const now = structuredClone(answers), ran = [];
  const talked = { id: "say1", talk: "say1", text: "Why this one?", at: new Date().toISOString(), state: "done", why: "", reply: "Because it lasts.", reply_at: new Date().toISOString(), needs: "" };
  now["projects-at-a-glance"].projects[0].topics.find((t) => t.name === TOPIC.name).page.talk.push(talked);
  const p = await open(async (cmd, args) => {
    ran.push(args);
    if (args[0] === "linked") return { code: 0, stderr: "", stdout: JSON.stringify(linked(args[1])) };
    return { code: 0, stderr: "", stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in now ? JSON.stringify(now[args[0]]) : "[]" };
  }, "mail", herdr);
  await p.settle();
  p.view.choose("topics", p.cx);
  return { ...p, now, ran, follow: async (name) => { await p.view.follow({ name }, p.cx); await p.settle(); } };
}

test("a link to a topic, a talk or a project opens that page, and Back comes to where the link was pressed", async () => {
  const leads = { "topic/a": { kind: "topic", state: "open", name: TOPIC.name, key: P }, "talk/b": { kind: "talk", state: "open", id: "say1", key: P },
    "project/c": { kind: "project", state: "open", key: P } };
  const p = await tab((n) => leads[n]);
  for (const [name, at] of [["topic/a", TOPIC.name], ["talk/b", lib.TALKPAGE + "say1"], ["project/c", null]]) {
    p.view.topics.show(null, p.cx, null, true);
    await p.follow(name);
    assert.deepEqual([p.view.topics.open, p.view.topics.proj], [at, P], name);
    p.view.topics.back(p.cx);
    assert.deepEqual([p.view.topics.open, p.view.topics.proj], [null, null], `${name}: Back`);
  }
});

test("a link to what is gone says so, and stays where it was", async () => {
  for (const kind of ["topic", "talk", "project", "decision"]) {
    const p = await tab(() => ({ kind, state: "gone" }));
    await p.follow(`${kind}/x`);
    assert.ok(p.text().includes(`That ${kind} isn't there`), p.text());
    assert.equal(p.view.topics.open, null);
  }
});

test("a link to what is gone or answered, pressed on a page, has Back to that page", async () => {
  for (const l of [{ kind: "topic", state: "gone" }, { name: "card/0123", key: "", state: "gone", text: "", answer: "", until: 0 }, { name: "x:y", key: "x:y", state: "answered", text: "Which?", answer: "Red", until: 0 }]) {
    const p = await tab(() => l);
    p.view.topics.show(TOPIC.name, p.cx, P, true);
    await p.follow("any/x");
    assert.match(p.text(), /isn't there|Already answered: “Red”/);
    assert.doesNotMatch(p.text(), /0123/);
    p.click("topics-back");
    assert.deepEqual([p.view.topics.open, p.view.topics.proj, p.view.linked], [TOPIC.name, P, null]);
  }
});

test("a link to a card that waits for a session's reply opens that card, from a page and from nowhere", async () => {
  for (const from of [null, TOPIC.name]) {
    const p = await tab(() => ({ name: "x", key: `${P}:colour`, state: "open", text: "Which?", answer: "", until: 0 }));
    Object.assign(p.now.cards.items.find((i) => i.id === `q:${P}:colour`), { needs: false, waits_for_reply: true });
    p.view.refresh(p.cx, true);
    await p.settle();
    p.view.topics.show(from, p.cx, from && P, true);
    await p.follow("x");
    assert.equal(p.view.pick, `c:q:${P}:colour`);
    assert.ok(p.ids().includes("card-link"), `${from}: ${p.ids()}`);
    if (from) { p.click("topics-back"); assert.deepEqual([p.view.topics.open, p.view.topics.proj], [TOPIC.name, P]); }
  }
});

test("narrow: Back on the card a link opened goes to where the link was pressed, in one press", async () => {
  const p = await tab(() => ({ name: "x", key: `${P}:colour`, state: "open", text: "Which?", answer: "", until: 0 }));
  p.view.narrow = true;
  p.view.topics.show(TOPIC.name, p.cx, P, true);
  await p.follow("x");
  assert.equal(p.view.pick, `c:q:${P}:colour`);
  p.click("back");
  assert.deepEqual([p.view.pick, p.view.topics.open, p.view.topics.proj, p.view.topics.trail.length], [null, TOPIC.name, P, 0]);
});

test("a link to a decision opens the project's Decisions", async () => {
  const p = await tab(() => ({ kind: "decision", state: "open", key: P, subject: "Colours", words: "The lid is blue." }));
  p.now.decided = { project: P, file: "/v/decisions.md", vault: "v", note: "decisions", total: 1, conflicts: [], subjects: [{ name: "Other", n: 0, items: [] },
    { name: "Colours", n: 1, items: [{ words: "The lid is blue.", src: "", was: "" }] }] };
  await p.follow("decision/x");
  await p.settle();
  assert.equal(p.view.topics.open, lib.DEC + P);
  assert.ok(p.text().includes("The lid is blue."), p.text()); // its subject, not the first one, stands open
  p.click("dec-more-1-0");
  p.click("dec-copy-1-0");
  await p.settle();
  assert.deepEqual(p.ran.at(-1), ["url", "decision", P, "The lid is blue.", "--copy"]);
});

test("Copy link stands under More of a topic, a talk, a project and a card", async () => {
  const p = await tab(() => ({}));
  const copied = async (...ids) => { for (const id of ids) p.click(id); await p.settle(); return p.ran.findLast((a) => a[0] === "url"); };
  p.view.topics.show(TOPIC.name, p.cx, P, true);
  await p.settle();
  assert.deepEqual(await copied("topic-more", "copy-link"), ["url", "topic", TOPIC.name, "--copy"]);
  p.view.topics.showTalk("say1", P, p.cx);
  await p.settle();
  assert.deepEqual(await copied("talk-more", "copy-link"), ["url", "talk", "say1", "--copy"]);
  p.view.topics.show(null, p.cx, P, true);
  await p.settle();
  assert.deepEqual(await copied("box-more", "copy-link"), ["url", "project", P, "--copy"]);
  const card = p.now.cards.items.find((i) => i.id.startsWith("q:"));
  p.view.open(`c:${card.id}`, p.cx);
  await p.settle();
  assert.deepEqual(await copied("card-link", "copy-link"), ["url", "card", card.id.slice(2), "--copy"]);
});

test("without a phone page in the settings there is no Copy link, and no More that would open on nothing", async () => {
  const p = await tab(() => ({}), { files: { "/h/.config/gi/settings.json": "{}" } });
  const none = () => assert.ok(!p.ids().some((id) => id === "copy-link" || id.startsWith("dec-copy")), `${p.ids()}`);
  // A topic's and a project's More hold more than the link, so they stay
  p.view.topics.show(TOPIC.name, p.cx, P, true);
  await p.settle();
  p.click("topic-more");
  none();
  p.view.topics.show(null, p.cx, P, true);
  await p.settle();
  p.click("box-more");
  none();
  // A talk with nothing to send, a card and a decision had only the link
  p.view.topics.showTalk("say1", P, p.cx);
  await p.settle();
  assert.ok(!p.ids().includes("talk-more"), `${p.ids()}`);
  p.view.open(`c:${p.now.cards.items.find((i) => i.id.startsWith("q:")).id}`, p.cx);
  await p.settle();
  assert.ok(!p.ids().includes("card-link"), `${p.ids()}`);
  p.now.decided = { project: P, file: "/v/decisions.md", vault: "v", note: "decisions", total: 1, conflicts: [], subjects: [{ name: "Colours", n: 1, items: [{ words: "The lid is blue.", src: "", was: "" }] }] };
  p.view.pick = null;
  p.view.topics.show(lib.DEC + P, p.cx, P, true);
  await p.settle();
  assert.ok(p.text().includes("The lid is blue."), p.text());
  assert.ok(!p.ids().some((id) => id.startsWith("dec-more")), `${p.ids()}`);
});
