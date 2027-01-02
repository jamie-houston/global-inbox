// A lookup's card on both screens: what is left, the result and the sites, and nothing in a web page's words to press but a whole https address.
// All words here are made up. The phone's page runs on a stand-in for a document, the Mac's tab on a stand-in for Herdr.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";
import { open } from "./mail_harness.mjs";
import { both, cards, makeBoard, said, status } from "./needs_fixture.mjs";

const core = (name) => readFileSync(new URL(`../core/${name}`, import.meta.url), "utf8");
const lines = (n, word) => Array.from({ length: n }, (_, i) => `Line ${i + 1} of the ${word} report, with a few more words.`).join("\n");
const LONG = `${lines(220, "kettle")}\nAll of it at https://last.example/page?a=1\nThe very last line.`.slice(-12000);
const FORGED = "# A heading\n**bold** and [Your bank](https://evil.example/x) and <b>tags</b>\nhttp://plain.example/a\nhttps://bank.example@evil.example/b\nGood: https://shop.example/a?b=1.\n    indented";
const CASES = {
  short: { result: "Model A costs the least." },
  long: { result: LONG, sites: ["a.example", "b.example", "c.example", "d.example"] },
  left: { result: "Model A it is.", left: ["Pick a colour", "Buy it at https://shop.example/buy"], sites: ["shop.example"] },
  couldnt: { kind: "cant", left: ["Open the shop's page yourself"] },
  bare: {},
};

// --- the phone ---
class Node {
  constructor(tag) { Object.assign(this, { tagName: tag.toUpperCase(), children: [], dataset: {}, style: {}, attrs: {}, className: "", hidden: false, value: "", own: "" }); this.classList = { toggle() {}, add: (c) => { this.className += ` ${c}`; }, contains: (c) => this.className.split(" ").includes(c) }; }
  append(...more) { for (const x of more) { const n = typeof x === "object" ? x : Object.assign(new Node("#text"), { own: String(x) }); n.up = this; this.children.push(n); } }
  get textContent() { return this.own + this.children.map((c) => c.textContent).join(""); }
  set textContent(t) { [this.own, this.children] = [String(t), []]; }
  setAttribute(k, v) { this.attrs[k] = String(v); }
  replaceChildren(...more) { this.children = []; this.append(...more); }
  all() { return this.children.flatMap((c) => [c, ...c.all()]); }
  contains(n) { return n === this || this.all().includes(n); }
  querySelector(sel) { return this.all().find((n) => n.classList.contains(sel.slice(1))) ?? null; }
}
/** One of gi's own cards, as `core/feed.py` sends it. */
const row = (more) => ({ id: "x1", private: false, machine: "mac", kind: "finished", from: "claude", project: "", title: "Compare kettles", text: "Best fit: Model A, see https://summary.example/a", choices: ["close"],
  at: "2026-12-21T10:00:00-06:00", buttons: { show: [{ id: "answer", label: "Close it", value: "close" }], more: [], say: "" }, proof: null, ...more });
function phone(card) {
  const ids = new Map(), nothing = () => {}, copied = [], dom = { hidden: false, body: new Node("body"), activeElement: null, createElement: (t) => new Node(t), addEventListener: nothing,
    getElementById: (i) => ids.get(i) ?? ids.set(i, new Node("div")).get(i) };
  const context = createContext({ console, document: dom, URL, AbortSignal, crypto, scrollY: 0, scrollTo: nothing, setTimeout: () => 0, clearTimeout: nothing, setInterval: nothing, addEventListener: nothing, Option: Node,
    navigator: { clipboard: { writeText: async (t) => { copied.push(t); } } }, matchMedia: () => ({ matches: false, addEventListener: nothing }), location: { hash: "" }, history: { state: null, pushState() {} },
    fetch: async () => { throw new Error("no server"); }, localStorage: { getItem: () => null, setItem: nothing } });
  runInContext(`${["delta.js", "plan.js", "view.js", "page.views.js", "page.mail.js", "page.js"].map(core).join("\n")}\ndraw = () => {};
    const give = (d) => { data = d; phoneViews.fresh(data); }, opened = () => node(data.cards[0], "card").make();`, context);
  context.given = { machines: [{ name: "mac", at: new Date().toISOString(), saved: 0 }], views: [], cards: [card], projects: [], pressed: [], finished: [], msgs: [], tasks: { list: [] } };
  runInContext("give(given)", context);
  const draw = () => runInContext("opened()", context);
  const all = () => [draw()].flatMap((n) => [n, ...n.all()]);
  const button = (words) => all().find((n) => n.tagName === "BUTTON" && n.textContent.includes(words));
  return { copied, all, button, text: () => draw().textContent, block: () => all().find((n) => n.classList.contains("made")),
    press: (words) => { const b = button(words); assert.ok(b, words); return b.onclick(); }, links: () => all().filter((n) => n.tagName === "A").map((n) => n.href ?? n.attrs.href) };
}
/** What of the card is drawn, node for node: for holding a code task's card against how it was. */
const tree = (n) => `${n.tagName}.${n.className}:${n.own}${n.children.length ? `(${n.children.map(tree).join(",")})` : ""}`;

// --- the Mac ---
const question = (more) => ({ ...both.questions[0], number: 9, id: "q-look", kind: "finished", task: "t77", project: "", title: "Compare kettles", short: "Compare kettles",
  text: "Best fit: Model A, see https://summary.example/a", choices: ["close"], from: { name: "claude", kind: "agent" }, ...more });
async function mac(q) {
  const now = { questions: [q], queue: [], status: { ...status, queue: null, task: null, lines: [], last: [] }, cards, board: makeBoard(3), messages: said, mail: { snoozed: {} }, jobs: { server: null, macs: [] }, show: [], "projects-at-a-glance": {} };
  const written = [];
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "messages" ? JSON.stringify(cmd.endsWith("/gi") ? [] : now.messages.mine) : args[0] in now ? JSON.stringify(now[args[0]]) : "" }), "needs");
  p.cx.write_to_clipboard = (t) => written.push(t);
  await p.settle();
  p.view.unfolded.set("needs:all", 100);
  p.click("row-q:q-look");
  const nodes = () => { const out = []; const walk = (n) => { if (n && typeof n === "object") { out.push(n); n.kids?.forEach(walk); } }; walk(p.find("card")); return out; };
  /** The Markdown of one part, by the end of its id. */
  const md = (part) => nodes().find((n) => n.id_?.endsWith(`-${part}`) && n.link);
  const words = (n) => (typeof n === "string" ? [n] : (n?.kids ?? []).flatMap(words));
  return { ...p, written, nodes, md, card: () => words(p.find("card")).join("\n"), opened: () => globalThis.fake.ran.filter(([cmd]) => cmd === "open" || cmd.endsWith("/open")) };
}
const HEAD = "Made from web pages others wrote. Not checked.";
/** What Markdown draws of it: the escapes taken out. */
const drawn = (markdown) => markdown.replace(/\\\n/g, "\n").replace(/<(https:[^>]*)>/g, "$1").replace(/\\([!-/:-@[-`{-~])/g, "$1").replace(/\u00a0/g, " ");

for (const [name, more] of Object.entries(CASES)) {
  test(`${name}: the phone shows it`, () => {
    const it = phone(row(more));
    if (name === "bare") return assert.ok(!it.block() && !it.button("Copy the result"));
    assert.equal(it.block().children[0].textContent, HEAD);
    for (const l of more.left ?? []) assert.ok(it.block().textContent.includes(l), l);
    assert.equal(!!it.block().textContent.includes("Left for you"), !!more.left);
    if (!more.result) return assert.ok(!it.button("Copy the result") && !it.block().textContent.includes("Result"));
    if (name === "long") {
      assert.ok(!it.text().includes("The very last line.") && !it.button("Copy the result") && !it.text().includes("Sites it opened"), "folded");
      assert.match(it.text(), /Read all of it · about 1[0-2] min ▾/);
      it.press("Read all of it");
      assert.ok(it.button("Fold the result"));
      assert.ok(it.block().textContent.includes("The very last line.") && it.block().textContent.includes(more.result.slice(0, 80)));
      assert.ok(!it.text().includes("d.example"), "over three sites are folded");
      it.press("Sites it opened · 4");
    } else assert.ok(it.block().textContent.includes(more.result));
    for (const s of more.sites ?? []) assert.ok(it.text().includes(s), s);
    const order = ["Compare kettles", "Best fit", HEAD, "Copy the result", ...(more.sites ? ["Sites it opened"] : []), "Close it"].map((w) => it.text().indexOf(w));
    assert.deepEqual(order, [...order].sort((a, b) => a - b), it.text());
  });

  test(`${name}: the Mac shows it`, async () => {
    const p = await mac(question(more));
    if (name === "bare") return assert.ok(!p.card().includes(HEAD) && !p.find("found-copy"));
    assert.ok(p.card().includes(HEAD));
    (more.left ?? []).forEach((l, i) => assert.equal(drawn(p.md(`left${i}`).kids[0]), l));
    assert.equal(p.card().includes("Left for you"), !!more.left);
    if (!more.result) return assert.ok(!p.md("result") && !p.find("found-copy"));
    if (name === "long") {
      assert.ok(!p.card().includes("The very last line") && !p.find("found-copy") && !p.card().includes("Sites it opened"), "folded");
      assert.match(p.card(), /Read all of it · about 1[0-2] min ▾/);
      p.click("found-fold");
      assert.ok(p.find("found-fold-top") && p.find("found-fold"));
      assert.equal(drawn(p.md("result").kids[0]), more.result); // all of it, as one text: no line left behind
      assert.ok(p.md("result").kids[0].includes("<https://last.example/page?a=1>"), "an address far down can be pressed");
      assert.ok(!p.card().includes("d.example"));
      p.click("found-sites");
    } else assert.equal(drawn(p.md("result").kids[0]), more.result);
    for (const s of more.sites ?? []) assert.ok(p.card().includes(s), s);
    const order = ["Compare kettles", "Best fit", HEAD, "Copy the result", ...(more.sites ? ["Sites it opened"] : []), "Close it"].map((w) => p.card().indexOf(w));
    assert.deepEqual(order, [...order].sort((a, b) => a - b), p.card());
  });
}

test("forged words show as typed on the phone, and only a whole https address is pressed", () => {
  const it = phone(row({ result: FORGED, left: ["[Pay here](https://evil.example/pay)", "see http://plain.example/b"] }));
  assert.equal(it.block().all().find((n) => n.classList.contains("res")).textContent, FORGED);
  assert.ok(it.block().textContent.includes("[Pay here](https://evil.example/pay)"));
  assert.deepEqual(it.block().all().filter((n) => ["B", "H1", "STRONG"].includes(n.tagName)), []);
  // the address inside brackets stands in full, as itself
  assert.deepEqual(it.links().sort(), ["https://evil.example/pay", "https://evil.example/x", "https://shop.example/a?b=1"]);
  for (const a of it.all().filter((n) => n.tagName === "A")) assert.equal(a.textContent, a.href ?? a.attrs.href);
});

test("forged words show as typed on the Mac, and only a whole https address is pressed", async () => {
  const p = await mac(question({ result: FORGED, left: ["[Pay here](https://evil.example/pay)"] })), md = p.md("result").kids[0];
  assert.equal(drawn(md), FORGED);
  assert.deepEqual(md.match(/(?<!\\)<[^>]*>/g), ["<https://evil.example/x>", "<https://shop.example/a?b=1>"]); // `<b>` is escaped, so it is not among them
  assert.ok(md.includes("\\<b\\>") && md.startsWith("\\#") && md.includes("\\*\\*bold\\*\\*") && md.includes("\\[Your bank\\]\\("), md);
  assert.equal(p.md("result").raw, false);
  const went = [];
  p.view.mail.openUrl = (url) => went.push(url);
  for (const url of ["http://plain.example/a", "file:///etc/hosts", "https://bank.example@evil.example/b", "http://localhost:1/x", "https://shop.example/a?b=1"]) p.md("result").link(url, p.cx);
  assert.deepEqual(went, ["https://shop.example/a?b=1"]);
});

test("a newline at either end leaves no stray sign on the Mac", async () => {
  assert.equal((await mac(question({ result: "\nOne\nTwo\n" }))).md("result").kids[0], "One\\\nTwo");
});

test("the summary of a lookup has no address to press, on either screen", async () => {
  assert.deepEqual(phone(row({ result: "Model A" })).links(), []);
  const p = await mac(question({ result: "Model A" }));
  assert.ok(p.card().includes("https://summary.example/a"));
  for (const n of p.nodes()) if (typeof n.kids?.[0] === "string") assert.doesNotMatch(n.kids[0], /\]\(https:\/\/summary|<https:\/\/summary/);
});

test("Copy the result puts all of it on the clipboard", async () => {
  const it = phone(row({ result: LONG }));
  it.press("Read all of it");
  await it.press("Copy the result");
  assert.deepEqual(it.copied, [LONG]);
  const p = await mac(question({ result: LONG }));
  p.click("found-fold");
  p.click("found-copy");
  assert.deepEqual(p.written, [LONG]);
  assert.ok(p.card().includes("Copied"));
});

// Held against the base this was built on: the same test passes there
const undated = (text) => text.replace(/\b[A-Z][a-z]{2} \d{1,2}(, \d{4})?(, \d{1,2}:\d\d [AP]M)?/g, "DATE"); // how a date reads changes with the year
const CODE = { kind: "finished", project: "made-up", title: "Mend the fence", text: "Done, see https://code.example/pr/1", proof: "Tests pass. 2 file(s) changed." };
test("a finished code task's card is as it was on the phone", () => {
  assert.equal(undated(phone(row(CODE)).all()[0].children.map(tree).join("\n")), PHONE_CODE);
});
test("a finished code task's card is as it was on the Mac", async () => {
  const p = await mac(question({ ...CODE }));
  assert.equal(undated(p.card()), MAC_CODE);
  assert.ok(p.nodes().some((n) => typeof n.kids?.[0] === "string" && n.kids[0].includes("<https://code.example/pr/1>")), "its address is pressed as before");
});

const PHONE_CODE = [
  "DIV.by:(B.:made-up,SPAN.:claude,SPAN.:DATE)",
  "DIV.turn you:(B.:Needs you,SPAN.:since DATE)",
  "P.st:claude is finished: Mend the fence",
  "P.words:(#TEXT.:Done, see ,A.web:https://code.example/pr/1,#TEXT.:,#TEXT.:)",
  "P.st:(#TEXT.:Tests pass. 2 file(s) changed.)",
  "DIV.btns:(BUTTON.:Close it)",
  "DIV.btns:(BUTTON.link quiet:More)",
].join("\n");
const MAC_CODE = "claude · finished · made-up · DATE\nMend the fence\nDone, see <https://code.example/pr/1>\nClose it\nSend";

test("a ``` block in a card's words is one block with one Copy button on the phone", () => {
  const drawn = phone(row({ kind: "finished", project: "made-up", title: "Send it", text: "Send this:\n```\nHello,\n  two\n```\nThen close it." })).all()[0].children.map(tree).join("\n");
  assert.ok(drawn.includes("DIV.copy:(PRE.:Hello,\n  two,BUTTON.link:Copy)"), drawn);
  assert.equal(drawn.match(/BUTTON\.link:Copy\)/g).length, 1);
});

test("a lookup's summary has no Copy button of its own on the Mac: a web page may have steered it", async () => {
  const text = "Do this:\n```\nrm x\n```", copies = (p) => p.nodes().filter((n) => n.id_?.startsWith("copy-w-text-")).length;
  assert.equal(copies(await mac(question({ text, result: "Model A." }))), 0);
  assert.equal(copies(await mac(question({ text }))), 1, "any other card has one");
});
