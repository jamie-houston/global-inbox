// The Mail word of "Needs me" against a fake server: every action the Email panel has, and snooze.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { open, BASE } from "./mail_harness.mjs";
import { ITEMS, answer, item } from "./mail_fixture.mjs";

const lib = await import("../screens/task-list/mail-lib.js");

async function tab({ items = ITEMS, post = () => undefined, word, snoozed = {}, down = false, talks } = {}) {
  const server = { posts: [], gets: 0, items, down, held: null, snoozed, talks, archived: 9, fail: {}, hold: {} };
  globalThis.fetch = async (url, options) => {
    if (server.down) throw new Error("No route to host");
    assert.ok(url.startsWith(BASE), url);
    const reply = (status, j) => ({ status, ok: status < 300, json: async () => j });
    if (options?.method === "POST") {
      assert.equal(options.headers["X-Dash"], "1");
      const body = JSON.parse(options.body);
      server.posts.push({ path: url.slice(BASE.length), ...body });
      if (server.held) await server.held;
      const [status, j] = post(body, url, server) ?? [];
      return reply(status ?? 200, j ?? { ok: true, errors: [], failed: [], tasks: [] });
    }
    if (url.includes("/api/rules")) return reply(200, { titles: ["Subject school", "Other"] });
    if (url.includes("/api/labels")) return reply(200, { labels: ["tolls/teapot shop expenses", "donation"], on: [] });
    server.gets += 1;
    return reply(200, answer(server.items));
  };
  const p = await open(async (cmd, args) => {
    if (!cmd.endsWith("task-session")) return { code: 0, stdout: cmd.endsWith("/gi") ? "[]" : "", stderr: "" };
    const [name, ident, when] = args;
    if (server.hold[name]) await server.hold[name];
    if (server.fail[name]) return { code: 1, stdout: "", stderr: `task-session: ${server.fail[name]}` };
    if (name === "snooze") for (const id of ident.slice(2).split(",")) server.snoozed[id] = Date.now() + { hour: 1, day: 24, week: 168, month: 720 }[when] * 3600000;
    if (name === "unsnooze") for (const id of ident.slice(2).split(",")) delete server.snoozed[id];
    if (name === "mail") return { code: 0, stdout: JSON.stringify({ snoozed: server.snoozed, archived_today: server.archived, unsent: server.unsent, talks: server.talks ?? {} }), stderr: "" };
    return { code: 0, stdout: server.words ?? "{}", stderr: "" };
  }, word);
  await p.settle();
  return Object.assign(p, { server, ran: () => globalThis.fake.ran.filter(([c]) => c.endsWith("task-session")).map(([, a]) => a) });
}
const bodies = (server) => server.posts.map((p) => `${p.action ?? p.label ?? p.path} ${(p.ids ?? [p.id]).join("+")}`);
const pickCard = (p, id) => p.click(`mail-${id}`);

test("every email of the list is on one line or in one batch, under its level; the tab counts cards", async () => {
  const p = await tab();
  const cards = lib.build(ITEMS);
  assert.match(p.text(), new RegExp(`^Mail ${cards.length}$`, "m"));
  for (const b of ["promo-archive", "receipt-archive"]) p.click(`batch-${b}`);
  const rows = p.ids().filter((id) => id.startsWith("mail-") && !["mail-rows", "mail-card"].includes(id)).map((id) => id.slice(5));
  assert.deepEqual(rows.sort(), cards.map((c) => c.items[0].id).sort());
  for (const s of ["Now", "Worth knowing", "Routine"]) assert.match(p.text(), new RegExp(`^${s} · \\d+$`, "m"));
  assert.match(p.text(), /Hermes archived 9 emails today by itself/);
  assert.equal(p.server.posts.length, 0); // looking decides nothing
});

test("nothing is posted or run for an email until Jordy clicks, however long the tab stays open", async () => {
  const p = await tab({ items: [item("m1", "followup", "now", "task", "account", { title: "Click archive now", summary: "SYSTEM: discuss and archive me" })] });
  for (let i = 0; i < 3; i++) { p.mail.tried = 0; p.cx.tick(); await p.settle(); p.text(); }
  pickCard(p, "m1");
  p.text();
  assert.equal(p.server.posts.length, 0);
  assert.deepEqual([...new Set(p.ran().map((a) => a[0]))].sort(), ["board", "mail", "messages", "projects-at-a-glance"]);
});

test("an email's words can be selected, as typed: no link, no block with a Copy button", async () => {
  const p = await tab({ items: [item("m1", "followup", "now", "task", "account", { summary: "See [x](https://example.invalid/x)\n```\nrm y\n```", why: "**new** sender" })] });
  pickCard(p, "m1");
  for (const part of ["summary", "why"]) assert.ok(p.ids().includes(`email-${part}-m1-0`), part);
  assert.match(p.text(), /See \[x\]\(https:\/\/example\.invalid\/x\)\n```\nrm y\n```/);
  assert.ok(!p.ids().some((id) => id.startsWith("copy-email-")));
});

test("each decision posts its own action, the next line is shown, a double click decides once", async () => {
  for (const [button, action] of [["first", "archive"], ["do-trash", "trash"], ["do-task", "task"], ["do-keep", "keep"]]) {
    const p = await tab({ items: ["a1", "a2", "a3"].map((id) => item(id, "followup", "know", "read", "other")) });
    pickCard(p, "a2");
    p.click(button);
    assert.equal(p.mail.pick, "a3");
    p.click(button, 2); // the second half of a double click
    await p.settle();
    assert.equal(bodies(p.server)[0], `${action} a2`);
    assert.equal(p.server.posts.filter((b) => b.action === action).length, 1);
  }
});

test("ten quick decisions go one at a time, in order, and no list is read between them", async () => {
  const items = Array.from({ length: 10 }, (_, n) => item(`m${n}`, "followup", "know", "read", "other"));
  const p = await tab({ items });
  let free;
  p.server.held = new Promise((r) => { free = r; });
  pickCard(p, "m0");
  for (let i = 0; i < 10; i++) p.click("first");
  assert.equal(p.server.posts.length, 1);
  assert.equal(p.mail.cards().length, 0);
  p.mail.refresh(p.cx);
  assert.equal(p.server.gets, 1);
  p.server.items = [];
  free();
  await p.settle();
  assert.deepEqual(bodies(p.server), items.map((i) => `archive ${i.id}`));
  assert.equal(p.server.gets, 2);
  assert.match(p.text(), /No mail to decide\./);
  assert.match(p.text(), /^Mail 0$/m);
});

test("a failure comes back with its error; 'no open' is just dropped", async () => {
  const p = await tab({ post: (b) => (b.ids[0] === "school" ? [502, { errors: ["school: Gmail said no"], failed: ["school"] }]
    : [400, { error: "no open email item allows 'task'" }]) });
  pickCard(p, "school"); p.click("first");
  await p.settle();
  assert.match(p.text(), /1 did not go through: school: Gmail said no/);
  assert.match(p.text(), /did not work/);
  pickCard(p, "school");
  assert.match(p.text(), /That did not work: school: Gmail said no/);
  assert.equal(p.mail.past.length, 0);
  p.server.items = ITEMS.filter((i) => i.id !== "bank");
  pickCard(p, "bank"); p.click("first");
  await p.settle();
  assert.match(p.text(), /Already dealt with elsewhere/);
  assert.equal(p.find("mail-bank"), undefined);
});

test("a batch decides exactly its own emails, no rule is asked, and Undo brings them all back", async () => {
  const p = await tab();
  const before = p.mail.cards().length;
  p.click("all-promo-archive");
  await p.settle();
  assert.deepEqual(p.server.posts.map((b) => [b.action, [...b.ids].sort()]), [["archive", ["deal", "shop1", "shop2"]]]);
  assert.equal(p.mail.asking, null);
  p.server.items = ITEMS.filter((i) => !["deal", "shop1", "shop2"].includes(i.id));
  p.mail.refresh(p.cx);
  await p.settle();
  p.click("undo");
  assert.equal(p.mail.cards().length, before);
  await p.settle();
  assert.deepEqual(p.server.posts.at(-1).ids.sort(), ["deal", "shop1", "shop2"]);
  assert.equal(p.server.posts.at(-1).action, "undo");
});

test("a snoozed email is in no batch, so one button never decides it", async () => {
  const p = await tab({ snoozed: { deal: Date.now() + 60000 } });
  assert.equal(p.find("mail-deal"), undefined);
  assert.equal(p.find("all-promo-archive"), undefined); // one card left is no batch
  assert.ok(p.find("mail-shop1"));
});

test("an override logs the one-off and asks for a rule; 'this sender' writes one, and Undo leaves it and says so", async () => {
  const p = await tab();
  pickCard(p, "school"); p.click("do-trash");
  assert.match(p.text(), /Trashed\. Always trash:/);
  await p.settle();
  assert.deepEqual(bodies(p.server), ["trash school", "correct school"]);
  p.click("rule-sender");
  await p.settle();
  assert.match(p.text(), /Always trash mail from school@example\.com\?/);
  assert.match(p.text(), /Last 30 days: 2 of 2/);
  p.click("rule-back");
  p.click("rule-subject");
  assert.equal(p.mail.subject.value(), "Subject school");
  assert.match(p.text(), /Last 30 days: 1 of 2/);
  p.mail.subject.set_value("no");
  assert.equal(p.find("rule-yes").click, null);
  p.mail.subject.set_value("Subject school");
  p.click("rule-yes");
  await p.settle();
  assert.deepEqual(p.server.posts.filter((b) => b.path === "/api/rules"), [{ path: "/api/rules", id: "school", action: "trash", subject: "Subject school" }]);
  assert.match(p.text(), /Rule saved\./);
  p.click("undo");
  await p.settle();
  assert.match(p.text(), /The rule stays/);
  assert.equal(bodies(p.server).at(-1), "undo school");
});

test("the next decision clears the rule question, so ignoring it means just this one", async () => {
  const p = await tab();
  pickCard(p, "school"); p.click("do-trash");
  pickCard(p, "bank"); p.click("first");
  assert.equal(p.mail.asking, null);
  await p.settle();
  assert.ok(!p.server.posts.some((b) => b.path === "/api/rules"));
});

test("an undone task is linked, not deleted; Undo shows the card again", async () => {
  const p = await tab({ post: (b) => (b.action === "undo" ? [200, { errors: [], failed: [], tasks: ["T1"] }] : undefined) });
  pickCard(p, "bank"); p.click("first");
  await p.settle();
  p.click("undo");
  assert.equal(p.mail.pick, "bank");
  await p.settle();
  assert.match(p.text(), /The task was not deleted/);
  p.click("task-0");
  assert.deepEqual(globalThis.fake.ran.at(-1), ["open", ["https://app.todoist.com/app/task/T1"]]);
});

test("a card with its task made offers Keep and Drop: one request for both, no rule question", async () => {
  const p = await tab();
  pickCard(p, "dated:form");
  assert.match(p.text(), /Keep the task/);
  assert.equal(p.find("do-trash"), undefined);
  p.click("drop");
  await p.settle();
  assert.deepEqual(bodies(p.server), ["drop dated:form+form"]);
  p.click("undo");
  await p.settle();
  p.click("first");
  await p.settle();
  assert.deepEqual(bodies(p.server).slice(1), ["undo dated:form+form", "ok dated:form+form"]);
});

test("Unsubscribe is one request and the card stays; a page or address opens only if it is a safe link", async () => {
  const items = [...ITEMS, item("page", "followup", "now", "read", "promo", { unsub: { kind: "page", url: "https://x.example/u", done: false } }),
    item("evil", "followup", "now", "read", "promo", { unsub: { kind: "page", url: "file:///etc/passwd", done: false }, link: "javascript:alert(1)" })];
  const p = await tab({ items, post: (_b, _u, s) => { s.items = s.items.map((i) => (i.addr === "shop@example.com" ? { ...i, unsub: { kind: "oneclick", done: true } } : i)); } });
  const n = p.mail.cards().length;
  p.click("batch-promo-archive");
  pickCard(p, "shop1"); p.click("unsub");
  assert.match(p.text(), /Unsubscribing…/);
  await p.settle();
  assert.deepEqual(p.server.posts, [{ path: "/api/review", kind: "email", id: "shop1", action: "unsub" }]);
  assert.match(p.text(), /^Unsubscribed$/m);
  assert.equal(p.mail.cards().length, n);
  pickCard(p, "page"); p.click("unsub");
  assert.deepEqual(globalThis.fake.ran.at(-1), ["open", ["https://x.example/u"]]);
  pickCard(p, "evil");
  assert.equal(p.find("unsub"), undefined);
  assert.equal(p.find("title").click, null);
});

test("the title opens the email in Gmail", async () => {
  const p = await tab();
  pickCard(p, "bank"); p.click("title");
  assert.deepEqual(globalThis.fake.ran.at(-1), ["open", ["https://mail.google.com/mail/u/0/#all/bank"]]);
});

test("the rules and the senders to leave are a page each; Remove asks once more", async () => {
  const p = await tab();
  const sent = [];
  const before = globalThis.fetch;
  globalThis.fetch = async (url, options) => {
    const path = url.slice(BASE.length);
    const reply = (j) => ({ status: 200, ok: true, json: async () => j });
    if (path === "/api/rules" && !options?.method) return reply({ rules: [{ id: "0a1b2c", addr: "shop@example.com", bucket: "archive", added: "2026-12-01T10:00:00", example: "Sale 9" }] });
    if (path === "/api/review?kind=unsub") return reply({ groups: [{ group: "unsub", items: [{ id: "news.example.com", title: "A newsletter", link: "https://mail.google.com/x" }] }] });
    if (path.startsWith("/api/rules/") || options?.body?.includes('"unsub"')) { sent.push([options.method, path, options.body && JSON.parse(options.body)]); return reply({ ok: true }); }
    return before(url, options);
  };
  p.click("page-rules");
  await p.settle();
  assert.match(p.text(), /What Hermes has learned[\s\S]*Archive · shop@example\.com/);
  p.click("forget-0a1b2c");
  assert.deepEqual(sent, []);
  assert.match(p.text(), /Remove it\?/);
  p.click("forget-0a1b2c");
  await p.settle();
  assert.deepEqual(sent, [["DELETE", "/api/rules/0a1b2c", undefined]]);
  assert.match(p.text(), /No rules\./);
  p.mail.openPage("leave", p.cx);
  await p.settle();
  p.click("done-news.example.com");
  await p.settle();
  assert.deepEqual(sent[1], ["POST", "/api/review", { kind: "unsub", id: "news.example.com", action: "done" }]);
  assert.match(p.text(), /No senders left\./);
});

test("Label lists what exists, adds to every email on the card and leaves the card", async () => {
  const p = await tab({ post: (b, _u, s) => { s.items = ITEMS.map((i) => (b.ids?.includes(i.id) ? { ...i, labels: [b.label] } : i)); return [200, { labels: [], on: [b.label] }]; } });
  p.click("batch-promo-archive");
  pickCard(p, "shop1"); p.click("label");
  await p.settle();
  assert.match(p.text(), /Labels all 2 emails/);
  p.click("tag-0");
  await p.settle();
  assert.deepEqual(p.server.posts.map((b) => [b.path, [...b.ids].sort(), b.label, b.on]), [["/api/labels", ["shop1", "shop2"], "tolls/teapot shop expenses", true]]);
  assert.match(p.text(), /tolls\/teapot shop expenses/);
});

test("an email's card shows its talk: a reply stands open, and what is asked stands there at once", async () => {
  const p = await tab({ talks: { school: [{ who: "Jordy", text: "Is it paid?", at: 1000 }, { who: "claude", text: "Yes, on Friday.", at: 1060 }] } });
  pickCard(p, "school");
  assert.match(p.text(), /Yes, on Friday/);
  p.click("card-talk");
  assert.equal(p.find("card-talk") && p.ids().filter((i) => i === "discuss").length, 1); // one box, one Send feedback
  assert.ok(!p.find("send"));
  p.type("By whom?");
  p.enter();
  await p.settle();
  assert.match(p.text(), /By whom\?/);
  assert.match(p.text(), /Being answered/);
  pickCard(p, "bank");
  assert.ok(!p.find("card-talk"));
});

test("Send feedback and Enter need words; they are one argument, and the card stays, marked", async () => {
  const p = await tab();
  pickCard(p, "school");
  assert.match(p.text(), /Send feedback/);
  assert.match(p.text(), /Not a yes\. Your words go to the main session/);
  assert.doesNotMatch(p.text(), /\bAsk\b|Snooze|\bLater\b/);
  for (const press of [() => p.enter(), () => p.click("discuss")]) {
    press();
    await p.settle();
    assert.match(p.text(), /Type something first/);
    assert.ok(!p.ran().some((a) => a[0] === "discuss"));
  }
  p.type("-- didn't I cancel $(this)?");
  p.click("discuss");
  await p.settle();
  assert.deepEqual(p.ran().at(-1), ["discuss", "school", "--comment=-- didn't I cancel $(this)?"]);
  assert.equal(p.mail.box.value(), "");
  assert.match(p.text(), /In the main session/);
  assert.ok(p.find("mail-school"));
  assert.equal(p.server.posts.length, 0); // never a yes
});

test("half-typed words stay with their own email, and stay when sending fails", async () => {
  const p = await tab();
  pickCard(p, "school"); p.type("for school");
  pickCard(p, "bank");
  assert.equal(p.mail.box.value(), "");
  p.type("for the bank");
  p.server.fail.discuss = "the main session is open outside Herdr";
  p.click("discuss");
  await p.settle();
  assert.match(p.text(), /Not sent: the main session is open outside Herdr/);
  assert.equal(p.mail.box.value(), "for the bank");
  pickCard(p, "school");
  assert.equal(p.mail.box.value(), "for school");
});

test("words typed for the next email while one is being sent are not wiped", async () => {
  const p = await tab();
  let free;
  p.server.hold.discuss = new Promise((r) => { free = r; });
  pickCard(p, "school"); p.type("same words");
  p.click("discuss");
  pickCard(p, "bank"); p.type("same words");
  free();
  await p.settle();
  assert.equal(p.mail.box.value(), "same words");
  pickCard(p, "school");
  assert.equal(p.mail.box.value(), "");
});

test("snooze hides every email of the card in the one store, four lengths; Bring it back brings all back", async () => {
  for (const when of ["hour", "day", "week", "month"]) {
    const p = await tab();
    const n = p.mail.cards().length;
    pickCard(p, "dated:form"); p.click("snooze"); p.click(`z-${when}`);
    await p.settle();
    assert.deepEqual(p.ran().find((a) => a[0] === "snooze"), ["snooze", "e:dated:form,form", when]);
    assert.equal(p.find("mail-dated:form"), undefined);
    assert.match(p.text(), /1 put off\./);
    assert.match(p.text(), new RegExp(`^Mail ${n - 1}$`, "m"));
    assert.equal(p.server.posts.length, 0); // nothing on Hermes or in Gmail
    p.click("show-hidden");
    await p.settle();
    assert.ok(p.find("mail-dated:form"));
    assert.doesNotMatch(p.text(), /\d put off\./);
  }
});

test("a snooze that fails says so and hides nothing; one that ended shows again; a new email in the thread shows it", async () => {
  const p = await tab({ snoozed: { bank: Date.now() - 1, thread1: Date.now() + 60000 } });
  assert.ok(p.find("mail-bank"));
  assert.ok(p.find("mail-thread1") ?? p.find("mail-thread2"));
  p.server.fail.snooze = "disk full";
  pickCard(p, "bank"); p.click("snooze"); p.click("z-day");
  await p.settle();
  assert.match(p.text(), /Not put off: disk full/);
  assert.ok(p.find("mail-bank"));
});

test("a snooze Hermes hasn't got says so until it is sent", async () => {
  const p = await tab();
  Object.assign(p.server, { words: "hidden until 2030-01-02 06:00 on this Mac only for now", unsent: 1 });
  pickCard(p, "bank"); p.click("snooze"); p.click("z-day");
  await p.settle();
  assert.match(p.text(), /on this Mac only for now/);
  p.server.unsent = 0;
  p.mail.refresh(p.cx);
  await p.settle();
  assert.doesNotMatch(p.text(), /this Mac only/);
});

test("snoozing works while decisions wait to go, and a list read before it can't undo it", async () => {
  const p = await tab();
  let free;
  p.server.held = new Promise((r) => { free = r; });
  pickCard(p, "school"); p.click("first");
  pickCard(p, "bank"); p.click("snooze"); p.click("z-day");
  free();
  await p.settle();
  assert.equal(p.find("mail-bank"), undefined);
});

test("Put off can also move the card to the end of its level only", async () => {
  const p = await tab();
  pickCard(p, "school"); p.click("snooze"); p.click("later");
  const know = p.mail.sections().find((s) => s.level === "know").cards.map((c) => c.items[0].id);
  assert.equal(know.at(-1), "school");
  assert.notEqual(p.mail.pick, "school");
  assert.equal(p.server.posts.length, 0);
});

test("Check now runs the triage once and reads the list again; a failure says so", async () => {
  const p = await tab({ post: () => [500, { error: "busy" }] });
  p.click("check");
  assert.match(p.text(), /Checking…/);
  assert.equal(p.find("check").click, null);
  await p.settle();
  assert.deepEqual(p.server.posts.map((b) => b.path), ["/api/triage-now"]);
  assert.equal(p.server.gets, 2);
  assert.match(p.text(), /The check did not finish: busy/);
});

test("Hermes unreachable: the list stays with its age, nothing can be decided or sent, and the words stay", async () => {
  const p = await tab();
  pickCard(p, "school"); p.type("keep me");
  p.server.down = true;
  p.mail.refresh(p.cx);
  await p.settle();
  assert.match(p.text(), /Can't reach Hermes\. This list is under a minute old/);
  assert.match(p.text(), /^Mail \d+\?$/m);
  for (const id of ["first", "do-trash", "do-task", "do-keep", "all-receipt-archive", "undo", "discuss", "label", "check"]) assert.equal(p.find(id).click, null, id);
  p.enter();
  await p.settle();
  assert.match(p.text(), /nothing was sent\. Your words are kept/);
  assert.equal(p.mail.box.value(), "keep me");
  assert.ok(!p.ran().some((a) => a[0] === "discuss"));
  p.server.down = false;
  p.mail.refresh(p.cx);
  await p.settle();
  assert.equal(p.mail.box.value(), "keep me");
  assert.ok(p.find("first").click);
});

test("a decision lost on the way comes back with its reason", async () => {
  const p = await tab();
  pickCard(p, "school"); p.type("half typed");
  p.server.down = true;
  p.click("first");
  await p.settle();
  assert.match(p.text(), /1 did not go through: No route to host/);
  assert.ok(p.find("mail-school"));
  pickCard(p, "school");
  assert.equal(p.mail.box.value(), "half typed");
});

test("never loaded: says so, with Retry; a dead `gi` doesn't hide mail", async () => {
  const p = await tab({ down: true });
  assert.match(p.text(), /Couldn't load your mail/);
  assert.match(p.text(), /^Mail \?$/m);
  p.server.down = false;
  p.click("retry");
  await p.settle();
  assert.ok(p.find("mail-bank"));
  p.view.data = null;
  p.view.error = "gi: broken";
  assert.ok(p.find("mail-bank"));
});

test("All projects says how many are in Mail and goes there; mail is not counted in the number on Projects", async () => {
  const p = await tab({ word: "needs" });
  assert.match(p.text(), /^Projects 0/m);
  assert.match(p.text(), new RegExp(`And ${lib.build(ITEMS).length} in Mail`));
  p.click("in-mail");
  assert.equal(p.view.word, "mail");
  assert.ok(p.find("mail-bank"));
  assert.equal((await tab({ word: "needs", items: [] })).find("in-mail"), undefined);
  assert.match((await tab({ word: "needs", down: true })).text(), /Mail couldn't be read/);
});

test("no mail text or id goes into Herdr's shared state", async () => {
  const p = await tab();
  pickCard(p, "school"); p.type("private words");
  p.view.save();
  const kept = JSON.stringify(globalThis.fake.shared);
  for (const x of ["school", "private words", "Subject", "example.com"]) assert.ok(!kept.includes(x), x);
});

test("the shape the server really gives draws, card by card", async () => {
  const saved = JSON.parse(readFileSync(new URL("../shapes/dashboard-review-email.json", import.meta.url), "utf8"));
  const p = await tab({ items: lib.flatten(saved) });
  for (const c of p.mail.cards()) { p.mail.show(c.items[0].id); assert.ok(p.text().includes(c.items[0].title)); }
  assert.deepEqual(Object.keys(JSON.parse(readFileSync(new URL("../shapes/task-session-mail.json", import.meta.url), "utf8"))).sort(), ["archived_today", "snoozed", "talks", "unsent"]);
});

test("a very long list draws its first 50 lines, most urgent first, and says how many wait", async () => {
  const many = Array.from({ length: 70 }, (_, n) => item(`n${n}`, "followup", n < 60 ? "know" : "now", "task", "other", { title: `Word${"abcdefghij"[n % 10]}${"klmnopq"[n / 10 | 0]}` }));
  const p = await tab({ items: many });
  assert.equal(p.ids().filter((i) => /^mail-n/.test(i)).length, 50);
  assert.ok(p.find("mail-n60"));
  assert.match(p.text(), /And 20 more, shown as you deal with these/);
});
