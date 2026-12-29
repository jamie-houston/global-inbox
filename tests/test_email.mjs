// The Email panel without Herdr: fake gpui and herdr modules, a fake server, real lib.js and main.js.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { existsSync, readFileSync } from "node:fs";
import { register } from "node:module";
import { homedir } from "node:os";
import { test } from "node:test";

const fake = (src) => `data:text/javascript,${encodeURIComponent(src)}`;
const stubs = {
  "gpui-kit": fake(`export class View {}; export const div = () => globalThis.fake.el();`),
  "gpui-base": fake(`export const v_flex = () => globalThis.fake.el(), h_flex = v_flex;
    export const InputState = { new: () => globalThis.fake.input() };
    export const Input = { new: (s) => globalThis.fake.el().child(s) };`),
  herdr: fake(`export const exec = async (...a) => { globalThis.fake.ran.push(a); return globalThis.fake.result ?? { code: 0, stdout: "", stderr: "" }; },
    home = () => "/h",
    layout = () => ({ id: "tasks-panel", active: globalThis.fake.tab }), props = () => globalThis.fake.props,
    run = () => {}, shared = (k) => globalThis.fake.shared[k], setShared = (k, v) => { globalThis.fake.shared[k] = v; },
    theme = () => ({}), window = () => ({ visible: true }),
    readTextFile = async () => JSON.stringify({ dashboard: "https://box.example:8443" });`),
};
register(fake(`const stubs = ${JSON.stringify(stubs)};
  export async function resolve(s, c, next) { return stubs[s] ? { url: stubs[s], shortCircuit: true } : next(s, c); }`));

function el() {
  const node = { kids: [], id_: null, click: null };
  const proxy = new Proxy(node, {
    get(n, k) {
      if (k in n) return n[k];
      if (k === "then") return undefined;
      return (...a) => {
        if (k === "child") n.kids.push(a[0]);
        else if (k === "children") n.kids.push(...a[0]);
        else if (k === "id") n.id_ = a[0];
        else if (k === "on_click") n.click = a[0];
        return proxy;
      };
    },
  });
  return proxy;
}
const input = () => {
  let value = "";
  const on = {};
  return { value: () => value, set_value: (v) => { value = v; }, on: (e, f) => { on[e] = f; }, fire: (e, cx) => on[e]({}, cx) };
};

const item = (id, group, level, rec, type, extra = {}) => ({ id, group, level, rec, type, title: `Subject ${id}`,
  detail: `detail ${id}`, link: `https://mail.google.com/mail/u/0/#all/${id}`, added: "2026-12-19T10:00:00",
  sent: "2026-12-19T09:00:00+00:00", summary: "", why: "", addr: `${id}@example.com`, sender: id,
  unsub: { kind: "none", done: false }, ...extra });
const ITEMS = [
  item("bank", "followup", "now", "task", "account"),
  item("school", "followup", "know", "read", "other"),
  item("dated:form", "dated", "know", "made", "account", { detail: "due Friday" }),
  item("form", "followup", "know", "task", "other"),
  item("shop1", "archived", "routine", "archive", "promo", { addr: "shop@example.com", title: "Sale 1",
    unsub: { kind: "oneclick", done: false } }),
  item("shop2", "archived", "routine", "archive", "promo", { addr: "shop@example.com", title: "Last chance" }),
  item("deal", "archived", "routine", "archive", "promo"),
  item("cafe", "archived", "routine", "archive", "receipt"),
  item("gas", "archived", "routine", "archive", "receipt"),
  item("feed", "delete", "routine", "trash", "other"),
  item("feed2", "delete", "routine", "trash", "other"),
  item("chore", "followup", "routine", "task", "receipt"),
  item("chore2", "followup", "routine", "task", "receipt"),
  item("old", "archived", "routine", "archive", ""),
  item("urgent", "archived", "now", "archive", "receipt"),
  item("thread1", "archived", "routine", "archive", "delivery", { link: "https://mail.google.com/x", title: "Parcel 12 sent" }),
  item("thread2", "archived", "routine", "trash", "delivery", { link: "https://mail.google.com/x", title: "Parcel 13 sent" }),
];
const answer = (items) => ({ groups: ["followup", "delete", "archived", "dated"]
  .map((group) => ({ group, items: items.filter((i) => i.group === group).map(({ group: _, ...i }) => i) })) });

const lib = await import("../screens/email-review/lib.js");
const shape = (cards) => cards.map((c) => c.items.map((i) => i.id).join("+"));

const PAGE = new URL("../hermes/dashboard-build.py", import.meta.url).pathname;
test("cards match the Review page's own grouping code", { skip: !existsSync(PAGE) }, () => {
  const src = readFileSync(PAGE, "utf8");
  const cut = (from, to) => src.slice(src.indexOf(from), src.indexOf(to, src.indexOf(from)));
  const page = new Function(`let cards = [];
    ${cut("const REC={archive", "const OTHER=")}
    ${cut("const RANK={now", "let cards=[]")}
    ${cut("// Repeats share a card", "// Unsubscribe shows what")}
    return { REC, APPROVE, HINT, run(d) { build(d); return cards; } };`)();
  assert.deepEqual(shape(lib.build(lib.flatten(answer(ITEMS)))), shape(page.run(answer(ITEMS))));
  assert.deepEqual(lib.REC, page.REC);
  assert.deepEqual(lib.APPROVE, page.APPROVE);
  assert.deepEqual(lib.HINT, page.HINT);
});

test("a batch is one type and one archive or trash call, under Routine only", () => {
  const s = lib.sections(lib.build(ITEMS));
  const batches = s.flatMap((x) => x.batches.map((b) => [x.level, b.name, b.label, b.items.map((i) => i.id).sort()]));
  assert.deepEqual(batches.sort((a, b) => a[1].localeCompare(b[1])), [
    ["routine", "Promos", "Leave 3 archived", ["deal", "shop1", "shop2"]],
    ["routine", "Receipts", "Leave 2 archived", ["cafe", "gas"]],
  ]);
  // Other, no type, "make a task", Now, and a thread whose emails disagree all stay single cards
  const single = s.flatMap((x) => x.cards).flatMap((c) => c.items.map((i) => i.id));
  for (const id of ["feed", "feed2", "old", "chore", "chore2", "urgent", "thread1", "thread2"]) assert.ok(single.includes(id), id);
  // A card that came back with an error leaves its batch
  assert.deepEqual(lib.sections(lib.build(ITEMS), [], new Set(["cafe"])).flatMap((x) => x.batches).map((b) => b.name), ["Promos"]);
});

test("Later goes to the end of its level; only safe links open", () => {
  const routine = (later) => lib.sections(lib.build(ITEMS), later).at(-1).cards.map((c) => c.items[0].id);
  assert.equal(routine(["feed"]).at(-1), "feed");
  assert.equal(lib.mailLink("file:///etc/passwd"), null);
  assert.equal(lib.mailLink("https://mail.google.com.evil.example/"), null);
  assert.equal(lib.unsubLink("javascript:alert(1)"), null);
  assert.equal(lib.unsubLink("-a Calculator"), null);
  assert.equal(lib.unsubLink("mailto:a@b.co"), "mailto:a@b.co");
});

// ---- the view, against a fake server ----

function panel({ items = ITEMS, post = () => undefined, isHeader = false } = {}) {
  const server = { posts: [], gets: 0, items, down: false, held: null };
  globalThis.fake = { el, input, ran: [], shared: {}, props: isHeader ? { header: true } : {}, tab: "email-tab" };
  globalThis.fetch = async (url, options) => {
    if (server.down) throw new Error("No route to host");
    const reply = (status, j) => ({ status, ok: status < 300, json: async () => j });
    if (options?.method === "POST") {
      assert.equal(options.headers["X-Dash"], "1");
      const body = JSON.parse(options.body);
      server.posts.push(body);
      if (server.held) await server.held;
      const [status, j] = post(body, url) ?? [];
      return reply(status ?? 200, j ?? { errors: [], failed: [], tasks: [] });
    }
    if (url.includes("/api/rules")) return reply(200, { titles: ["Subject school", "Other"] });
    if (url.includes("/api/labels")) return reply(200, { labels: ["tolls/teapot shop expenses", "donation"], on: [] });
    server.gets += 1;
    return reply(200, answer(server.items));
  };
  const running = [];
  const cx = { notify() {}, spawn: (f) => running.push(f(cx)), timer: { after: () => ({ cancel() {} }), every: (_ms, f) => { cx.tick = f; } } };
  const view = new View();
  view.init({}, cx);
  const settle = async () => { while (running.length) await running.shift(); };
  const find = (id, node = view.render()) => {
    if (node?.id_ === id) return node;
    for (const k of node?.kids ?? []) { const hit = find(id, k); if (hit) return hit; }
  };
  const click = (id) => { const b = find(id); assert.ok(b?.click, `${id} is not clickable`); b.click({ click_count: 1 }, cx); };
  const text = (node = view.render()) => (typeof node === "string" ? [node] : (node?.kids ?? []).flatMap(text));
  return { view, server, cx, settle, find, click, text: () => text().join("\n") };
}
const View = (await import("../screens/email-review/main.js")).default;
const bodies = (server) => server.posts.map((p) => `${p.action ?? "rule"} ${(p.ids ?? [p.id]).join("+")}`);

test("ten quick decisions go one at a time, in order, and the cards leave at once", async () => {
  const items = Array.from({ length: 10 }, (_, n) => item(`m${n}`, "followup", "know", "read", "other"));
  const p = panel({ items });
  await p.settle();
  let free;
  p.server.held = new Promise((r) => { free = r; });
  for (const i of items) p.click(`first-${i.id}`);
  assert.equal(p.server.posts.length, 1);
  assert.equal(p.view.cards().length, 0);
  p.view.refresh(p.cx); // never while decisions wait
  assert.equal(p.server.gets, 1);
  p.server.items = [];
  free();
  await p.settle();
  assert.deepEqual(bodies(p.server), items.map((i) => `archive ${i.id}`));
  assert.equal(p.server.gets, 2);
  assert.equal(globalThis.fake.shared["email-review.count"], 0);
});

test("a failure comes back with its error; 'no open' is just dropped", async () => {
  const p = panel({ post: (b) => (b.ids[0] === "school" ? [502, { errors: ["school: Gmail said no"], failed: ["school"] }]
    : [400, { error: "no open email item allows 'task'" }]) });
  await p.settle();
  p.click("first-school");
  await p.settle();
  assert.match(p.text(), /That did not work: school: Gmail said no/);
  assert.equal(p.view.past.length, 0);
  p.server.items = ITEMS.filter((i) => i.id !== "bank");
  p.click("first-bank");
  await p.settle();
  assert.match(p.text(), /Already dealt with elsewhere/);
  assert.ok(!p.view.cards().some((c) => c.items[0].id === "bank"));
});

test("a batch decides exactly the emails under its header, and Undo brings them all back", async () => {
  const p = panel();
  await p.settle();
  const before = shape(p.view.cards());
  p.click("all-promo-archive");
  await p.settle();
  assert.deepEqual(p.server.posts.map((b) => [b.action, [...b.ids].sort()]), [["archive", ["deal", "shop1", "shop2"]]]);
  assert.equal(p.view.asking, null);
  p.server.items = ITEMS.filter((i) => !["deal", "shop1", "shop2"].includes(i.id));
  p.view.refresh(p.cx);
  await p.settle();
  p.server.held = new Promise(() => {});
  p.click("undo");
  assert.deepEqual(shape(p.view.cards()).sort(), before.sort());
});

test("an override logs the one-off behind the decision and asks without blocking", async () => {
  const p = panel();
  await p.settle();
  p.click("trash-school");
  assert.match(p.text(), /Trashed\. Always trash:/);
  await p.settle();
  assert.deepEqual(bodies(p.server), ["trash school", "correct school"]);
  p.click("first-bank"); // the next decision clears the line, with no extra click
  assert.equal(p.view.asking, null);
  await p.settle();
  assert.ok(!p.server.posts.some((b) => !b.kind));
});

test("'this sender' writes one rule; Undo leaves it and says so", async () => {
  const p = panel();
  await p.settle();
  p.click("trash-school");
  await p.settle();
  p.click("rule-sender");
  await p.settle();
  p.click("rule-yes");
  await p.settle();
  assert.deepEqual(p.server.posts.filter((b) => !b.kind), [{ id: "school", action: "trash", subject: null }]);
  p.click("undo");
  await p.settle();
  assert.match(p.text(), /The rule stays/);
  assert.equal(bodies(p.server).at(-1), "undo school");
});

test("a task card with several emails is one request; an undone task is linked, not deleted", async () => {
  const p = panel({ post: (b) => (b.action === "undo" ? [200, { errors: [], failed: [], tasks: ["T1"] }] : undefined) });
  await p.settle();
  p.click("batch-promo-archive");
  p.click("task-shop1");
  await p.settle();
  assert.deepEqual(p.server.posts[0].ids.sort(), ["shop1", "shop2"]);
  assert.equal(p.server.posts.filter((b) => b.action === "task").length, 1);
  p.click("undo");
  await p.settle();
  assert.match(p.text(), /The task was not deleted/);
  p.click("task-0");
  assert.deepEqual(globalThis.fake.ran.at(-1), ["open", ["https://app.todoist.com/app/task/T1"]]);
});

test("Unsubscribe is one request and the card stays", async () => {
  const done = ITEMS.map((i) => (i.addr === "shop@example.com" ? { ...i, unsub: { kind: "oneclick", done: true } } : i));
  const p = panel({ post: () => { p.server.items = done; } }); // the server's next list has it marked
  await p.settle();
  p.click("batch-promo-archive");
  p.click("unsub-shop1");
  await p.settle();
  assert.equal(p.view.cards().length, lib.build(ITEMS).length);
  assert.deepEqual(p.server.posts, [{ kind: "email", id: "shop1", action: "unsub" }]);
  assert.match(p.text(), /Unsubscribed/);
});

test("Hermes unreachable: the list stays with its age and the buttons are off", async () => {
  const p = panel();
  await p.settle();
  p.server.down = true;
  p.view.refresh(p.cx);
  await p.settle();
  assert.match(p.text(), /Can't reach Hermes\. This list is under a minute old\./);
  for (const id of ["first-bank", "trash-school", "all-receipt-archive", "undo"]) assert.equal(p.find(id).click, null, id);
});

test("never loaded: says so, with Retry and no old mail", async () => {
  globalThis.localStorage = undefined; // nothing to read a saved list from
  const p = panel();
  p.server.down = true;
  p.view.data = null;
  p.view.seq += 1;
  await p.settle();
  p.view.refresh(p.cx);
  await p.settle();
  assert.match(p.text(), /Couldn't load your mail/);
});

test("the header counts cards and keeps no mail", async () => {
  const p = panel({ isHeader: true });
  await p.settle();
  assert.match(p.text(), new RegExp(`Email \\(${lib.build(ITEMS).length}\\)`));
  assert.deepEqual(Object.values(globalThis.fake.shared), [lib.build(ITEMS).length]);
});

test("a card with its task made offers Drop: one request for the task card, and Undo", async () => {
  const p = panel({ items: [...ITEMS, item("dated:school", "dated", "know", "made", "other")] });
  await p.settle();
  assert.equal(p.find("trash-dated:school"), undefined);
  assert.match(p.text(), /Keep the task/);
  p.click("drop-dated:school");
  await p.settle();
  assert.deepEqual(bodies(p.server), ["drop dated:school+school"]); // no "correct", no rule question
  assert.equal(p.view.asking, null);
  p.click("undo");
  await p.settle();
  assert.equal(bodies(p.server).at(-1), "undo dated:school+school");
});

test("Label lists what exists, adds to every email on the card and leaves the card", async () => {
  const p = panel({ post: (b) => { p.server.items = ITEMS.map((i) => (b.ids?.includes(i.id) ? { ...i, labels: [b.label] } : i)); return [200, { labels: [], on: [b.label] }]; } });
  await p.settle();
  p.click("batch-promo-archive");
  p.click("label-shop1");
  await p.settle();
  assert.match(p.text(), /Labels all 2 emails/);
  p.click("tag-0");
  await p.settle();
  assert.deepEqual(p.server.posts, [{ ids: p.server.posts[0].ids, label: "tolls/teapot shop expenses", on: true }]);
  assert.deepEqual([...p.server.posts[0].ids].sort(), ["shop1", "shop2"]);
  assert.match(p.text(), /tolls\/teapot shop expenses/);
  assert.equal(p.view.cards().length, lib.build(ITEMS).length);
});

test("Discuss hands the ids and the comment to task-session; the card stays, marked", async () => {
  const p = panel();
  await p.settle();
  p.click("discuss-school");
  p.view.comment.set_value("-- didn't I cancel this?");
  p.view.comment.fire("submit", p.cx);
  await p.settle();
  assert.deepEqual(globalThis.fake.ran.at(-1).slice(0, 2),
    ["/h/.local/bin/task-session", ["discuss", "school", "--comment=-- didn't I cancel this?"]]);
  assert.match(p.text(), /In the main session/);
  assert.equal(p.view.talk, null);
  assert.equal(p.server.posts.length, 0);
  globalThis.fake.result = { code: 1, stdout: "", stderr: "task-session: the main session is open outside Herdr" };
  p.click("discuss-bank");
  p.click("send-bank");
  await p.settle();
  assert.match(p.text(), /Not sent: the main session is open outside Herdr/);
  assert.equal(p.view.talk.key, "bank"); // the comment is kept
});
