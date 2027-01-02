// A card's words as Overview lays them out: the question on top, each line of its own, **bold** as bold, steps as a list, and each
// address pressable where it stands.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import * as lib from "../screens/task-list/lib.js";
import { open } from "./mail_harness.mjs";
import { cards, makeBoard, status } from "./needs_fixture.mjs";

const lines = lib.cardLines;
const WALL = "May the shed get a new door, with one handle? **Found and fixed:** the rust on both of the hinges, a loose board at the back, and a few small holes. **What the door gives:** a dry floor in winter. **Paint later, only on a dry day:** in the colour of the gate.";
const STEPS = "Check that the new lamp in the shed now goes off by itself at night (step 4). 1. In the shed, open the box, then the lid. 2. Press: the button marked /test/ 3. It should go off after a minute. A blink is fine.";

test("a card's lines stay lines, and steps and bullets are a list", () => {
  assert.deepEqual(lines("Question?\n\n\n1. one\n2) two\n- three\n· four\n**bold** words"), [{ mark: "", text: "Question?" }, { gap: true },
    { mark: "1.", text: "one" }, { mark: "2)", text: "two" }, { mark: "•", text: "three" }, { mark: "•", text: "four" }, { mark: "", text: "**bold** words" }]);
});

test("an old card that is one long paragraph is cut before its bold labels and its numbered steps", () => {
  assert.deepEqual(lines(WALL).map((l) => l.text.slice(0, 22)), ["May the shed get a new", "**Found and fixed:** t", "**What the door gives:", "**Paint later, only on"]);
  assert.deepEqual(lines(STEPS).map((l) => l.mark), ["", "1.", "2.", "3."]);
  assert.deepEqual(lines("Draft 20, version 2. " + "word ".repeat(40)).length, 1, "a number in a sentence begins no list");
});

test("only https, this Mac itself, or a plain file of it, can be pressed; what shows is where it goes", () => {
  assert.equal(lib.openable("https://example.invalid/a"), "https://example.invalid/a");
  assert.equal(lib.openable("file:///Users/x/.local/share/mock.html"), "file:///Users/x/.local/share/mock.html");
  for (const no of ["http://example.invalid/a", "https://bank.example@example.invalid/b", "file://server/share/a.html", "file:///Users/x/run.command",
    "file:///Applications/Calculator.app", "file:///Users/x/Documents/mynotes/private/a.md", "file:///Users/x/Documents/mynotes/%70rivate/a.md", "file:///Users/x/Downloads/a.html", "file:///Users/x/notes/private/a.md"]) assert.equal(lib.openable(no), null, no);
  for (const no of ["file:///Users/x/vault//private/a.md", "file:///Users/x/vault/%2Fprivate/a.md", "file:////server/share/a.html", "file:///Users/x/a.command%00.html", "file:///Users/x/a.command%0a.html"])
    assert.equal(lib.openable(no), null, no);
  assert.equal(lib.openable("file:///private/tmp/mock.html"), "file:///private/tmp/mock.html");
  assert.equal(lib.marked("see https://example.invalid/a_b."), "see <https://example.invalid/a_b>\\.");
  assert.equal(lib.marked("**Go** to [bank](http://x.invalid) www.x.invalid"), "**Go** to \\[bank\\]\\(http\\:\\/\\/x\\.invalid\\) www\\.x\\.invalid");
});

test("plain http is for this computer only, however its address is written", () => {
  const goes = { "http://localhost:3000": "http://localhost:3000", "http://LOCALHOST:3000/a?b=1": "http://localhost:3000/a?b=1", "http://shop.localhost:3000/": "http://shop.localhost:3000/",
    "http://127.0.0.1:8080/a": "http://127.0.0.1:8080/a", "http://[::1]:5173/": "http://[::1]:5173/", "http://2130706433/": "http://127.0.0.1/", "http://127.1/": "http://127.0.0.1/", "http://127.0.0.1./": "http://127.0.0.1/" };
  for (const [found, to] of Object.entries(goes)) assert.equal(lib.openable(found), to, found); // another form is shown as what it is
  for (const no of ["http://localhost.example.invalid/", "http://127.0.0.1.example.invalid/", "http://notlocalhost.invalid/", "http://localhost@example.invalid/", "http://example.invalid#localhost", "http://example.invalid/?localhost",
    "http://localhost./", "http://0.0.0.0/", "http://127.0.0.2/", "http://[::ffff:127.0.0.1]/", "http://[::2]/", "ftp://localhost/"]) assert.equal(lib.openable(no), null, no);
  assert.equal(lib.marked("open http://localhost:3000."), "open <http://localhost:3000>\\.");
  assert.deepEqual(lib.addresses("http://127.1/a and http://example.invalid/b"), ["http://127.0.0.1/a"]);
});

test("Herdr's font has one weight, so the bold words are tinted: where they stand in what is drawn", () => {
  const md = lib.marked("**Go on:** then **stop**, not \\*\\* this");
  assert.deepEqual(lib.boldRanges(md).map(([a, b]) => md.slice(a, b)), ["Go on\\:", "stop"]);
});

test("a link in a plan shows where it goes, and only an address that shows can be pressed", () => {
  const web = "https://example.invalid/a", evil = "https://evil.invalid/x", mock = "file:///Users/x/mock.html";
  const of = (text) => { const p = lib.planText(text); return [p.text, [...p.open]]; };
  assert.deepEqual(of(`See the [mock-up](${web}) now`), [`See the mock-up (<${web}>) now`, [web]]);
  assert.deepEqual(of(`[mock](${mock} "t") and ${mock}.`), [`mock (<${mock}>) and <${mock}>.`, [mock]]);
  assert.deepEqual(of(`[https://bank.invalid](${evil})`), [`https://bank.invalid (<${evil}>)`, ["https://bank.invalid", evil]]);
  assert.deepEqual(of("[run](/Applications/Calculator.app) [x](file:///Users/x/run.command)"), ["run (/Applications/Calculator.app) x (file:///Users/x/run.command)", []]);
  assert.deepEqual(of(`<${web}> and ${web}`), [`<${web}> and ${web}`, [web]]);
  assert.ok(!of(`[a [b] c](${evil})`)[0].includes("]("), "a link of an odd shape is no link");
  assert.deepEqual(of(`[bank][1]\n\n[1]: ${evil}`)[0], `[bank][1]\n\n\\[1]: ${evil}`);
  const code = "```\n[a](b) file:///Users/x/mock.html\n```\nand `[a](b)`";
  assert.equal(of(code)[0], code, "code stays as it was written");
  assert.deepEqual(of(`\\\`[bank](${evil})\\\``)[1], [], "what only looked like code may still be a link: it can't be pressed");
});

const item = (more) => ({ id: "q:a", kind: "question", project: "project:bandroom", group: "needs", needs: true, title: "Paint", text: "", key: "a", ask: "yesno", choices: [], actions: ["answer"], thread: [], ...more });
const opened = () => globalThis.fake.ran.filter(([cmd]) => cmd === "open").map(([, a]) => a[0]);
async function card(more, real = (path) => `${path}\n`) {
  const now = { questions: [], queue: [], status, mixes: [], cards: { ...cards, items: [item(more)], snoozed: [] }, board: makeBoard(3), mail: { snoozed: {} }, show: [], messages: { me: "jordy", messages: [], finished: [] } };
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (cmd, args) => ({ code: 0, stdout: cmd === "realpath" ? real(args[0]) : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in now ? JSON.stringify(now[args[0]]) : "", stderr: "" }), "needs");
  await p.settle();
  p.view.show("c:q:a", p.cx);
  await p.settle();
  return p;
}
const nodes = (p) => p.ids().filter((i) => /^w-.*-\d+$/.test(i));

test("the address is pressed where it stands, and isn't listed a second time", async () => {
  const mock = "file:///Users/x/mock.html", web = "https://example.invalid/page";
  const p = await card({ text: `Which? **A** or B\nPicture: ${mock}`, summary: [`Also ${web}`] });
  assert.ok(!p.ids().some((i) => /^url-/.test(i)), "no second list");
  assert.deepEqual(nodes(p).map((i) => i.split("-")[1]), ["title", "text", "b"], p.ids().join(" ")); // each text one piece, so a selection runs over its lines
  for (const id of nodes(p)) for (const url of [web, mock, "http://example.invalid/no"]) p.find(id).link(url, p.cx);
  await p.settle();
  assert.deepEqual([...new Set(opened())].sort(), [mock, web]);
});

test("a very long card is drawn in few pieces, with no word lost", async () => {
  const p = await card({ text: Array.from({ length: 300 }, (_, i) => `${i % 3 ? "" : "\n"}- word${i} https://example.invalid/${i}`).join("\n") });
  assert.equal(nodes(p).length, 2, p.ids().join(" "));
  for (let i = 0; i < 300; i++) assert.match(p.text(), new RegExp(`word${i} <?https://example\\.invalid/${i}\\b`));
});

test("bold and addresses are read in the first lines only, or the draw of a long card is broken off", () => {
  const { markdown } = lib.linesMarkdown(lib.cardLines("- **a** https://example.invalid/1\n".repeat(lib.LINES + 5)), true);
  assert.equal(markdown.match(/<https:/g).length, lib.LINES);
  assert.equal(markdown.match(/\\\*\\\*a\\\*\\\*/g).length, 5, "the rest as typed");
  const typed = [...Array.from({ length: lib.LINES }, () => ({ mark: "", text: "x" })), { gap: true }, { mark: "•", text: "a" }, { mark: "", text: "\tb" }, { gap: true }, { mark: "", text: "c" }];
  assert.ok(lib.linesMarkdown(typed, true).markdown.endsWith("x\n\n• a\\\n&#9;b\n\nc"), "and its lines stay lines");
});

test("a very long text is all there: its end is a block of code, whose marks it can't close", () => {
  const long = Array.from({ length: lib.ESCAPED + 3 }, (_, i) => ({ mark: "", text: i === lib.ESCAPED + 1 ? "```" : `line_${i}` }));
  for (const rich of [true, false]) {
    const { markdown } = lib.linesMarkdown(long, rich), at = lib.ESCAPED;
    assert.ok(markdown.endsWith(`line\\_${at - 1}\n\n\`\`\`\`\nline_${at}\n\`\`\`\nline_${at + 2}\n\`\`\`\``), markdown.slice(-120));
  }
});

test("blanks that begin a line stay blanks: a tab after an empty line makes no block of code", () => {
  const { markdown } = lib.linesMarkdown([{ mark: "", text: "a" }, { gap: true }, { mark: "", text: "\t *b*" }], false);
  assert.equal(markdown, "a\n\n&#9;&#32;\\*b\\*");
});

test("a ``` block is one box with one Copy button, which takes the lines as typed; a mark never closed is words", async () => {
  const text = "Send this from work:\n\n```\nHello,\n  the **shed** key is `here`.\n```\nThen close it.";
  const p = await card({ text });
  const code = p.ids().filter((i) => /^copy-w-text-/.test(i));
  assert.equal(code.length, 1, p.ids().join(" "));
  p.cx.write_to_clipboard = (words) => { p.copied = words; };
  p.find(code[0]).click({}, p.cx);
  assert.equal(p.copied, "Hello,\n  the **shed** key is `here`.");
  assert.deepEqual((await card({ text: "a\n```\nb" })).ids().filter((i) => i.startsWith("copy-w")), []);
  assert.deepEqual((await card({ ask: "heard", text: "Their answers", summary: ["```\nrm\n```"] })).ids().filter((i) => i.startsWith("copy-w")), [], "somebody else's words stay as typed");
  assert.deepEqual(globalThis.planRules.blocks("  ```sh\n  a\n    b\n  ```"), [{ code: true, text: "a\n  b" }]);
  assert.equal(lib.fenced("a ``` b").split("\n")[0], "````");
});

test("a file that is really another one, by a link on this Mac, isn't opened", async () => {
  const mock = "file:///Users/x/mock.html";
  for (const real of ["/Users/x/vault/private/a.md", "/Applications/Calculator.app", "/Users/x/run.command", ""]) {
    globalThis.fake.ran.length = 0;
    const p = await card({ text: `Picture: ${mock}` }, () => real);
    p.find(nodes(p).find((i) => i.startsWith("w-text"))).link(mock, p.cx);
    await p.settle();
    assert.deepEqual(opened(), [], real);
  }
});

test("the words of the person outside are never pressable", async () => {
  const p = await card({ ask: "heard", text: "Their answers", summary: ["Which?\nhttps://example.invalid/theirs **now**"] });
  globalThis.fake.ran.length = 0;
  for (const id of nodes(p)) p.find(id).link?.("https://example.invalid/theirs", p.cx);
  await p.settle();
  assert.deepEqual(opened(), []);
  assert.match(p.text(), /https:\/\/example\.invalid\/theirs/);
});
