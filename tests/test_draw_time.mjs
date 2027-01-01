// Herdr breaks off a draw that takes too long, and a long page then comes out cut off. What a draw asks for again and again is worked
// out once in it. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { P, answers } from "./buttons_world.mjs";
import { open } from "./mail_harness.mjs";

const lib = await import("../screens/task-list/lib.js");
globalThis.fetch = async () => { throw new Error("no server"); };

test("the left side is worked out once in a draw, and anew in the next", async () => {
  const p = await open(async (cmd, args) => ({ code: 0, stderr: "", stdout: args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : args[0] in answers ? JSON.stringify(answers[args[0]]) : "" }), "topics", {});
  await p.settle();
  const topics = p.view.topics;
  topics.proj = P;
  const two = lib.oneDraw(() => [topics.side(), topics.side()]);
  assert.equal(two[0], two[1]);
  assert.notEqual(lib.oneDraw(() => topics.side()), two[0]);
  assert.notEqual(topics.side(), topics.side(), "outside a draw nothing is kept");
});

test("which links of a plan's words may be pressed is worked out on a press, not on every draw", () => {
  const got = lib.planText("See [the page](https://example.invalid/a).");
  assert.equal(typeof Object.getOwnPropertyDescriptor(got, "open").get, "function");
  assert.deepEqual([...got.open], ["https://example.invalid/a"]);
});

test("the longest result of a lookup: only a word with an address in it is searched for one, and the next draw works out nothing", () => {
  const text = Array.from({ length: 180 }, (_, i) => `${i}. A made-up line about kettles, **as long** as one on a page${i % 60 ? "" : " at https://shop.example/a"}.`).join("\n").slice(0, 12000);
  const was = RegExp.prototype[Symbol.split];
  let searched = 0; // letters a pattern went through to split them: in Herdr the search for addresses took 60 ms and more on all of it, over its limit
  RegExp.prototype[Symbol.split] = function (s, ...more) { if (this.source.includes("https?")) searched += s.length; return was.call(this, s, ...more); };
  try {
    const made = lib.madeWords(text);
    assert.match(made, /<https:\/\/shop\.example\/a>/);
    assert.ok(searched > 0 && searched < 200, String(searched));
    searched = 0;
    assert.equal(lib.madeWords(text), made);
    assert.equal(searched, 0);
  } finally { RegExp.prototype[Symbol.split] = was; }
});
