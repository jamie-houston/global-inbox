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
