// The page on this Mac is drawn by the phone's own files. So here: what the phone's page asks for and sends, press by press, written out. It was so before
// the other page was made. Made-up words only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { phone } from "./page_fixture.mjs";

const HEAD = { "Content-Type": "application/json", "X-Gi-Page": "answer" };
const post = (url, body) => ["POST", url, HEAD, JSON.stringify(body)];

test("what the phone's page asks for and sends, press by press", async () => {
  const p = await phone();
  assert.deepEqual(p.take(), [["GET", "/waiting", {}, null], ["GET", "/sent", {}, null]]);
  p.run("pickedAt = 0");
  await p.press("card('c1')", "Green");
  assert.deepEqual(p.take(), []); // held for Undo
  p.run("release()");
  await p.settle();
  assert.deepEqual(p.take(), [post("/answer", { id: "c1", words: "Green", do: "answer" }), ["GET", "/waiting", {}, null]]);
  p.run("fetchPlan('c2')");
  await p.settle();
  assert.deepEqual(p.take(), [["GET", "/plan/c2", {}, null]]);
  p.run("held.length = 0; pickedAt = 0");
  await p.press("card('c2')", "Approve all");
  p.run("release()");
  await p.settle();
  assert.deepEqual(p.take(), [post("/answer", { id: "c2", words: "Approved. Which colour? red", do: "answer" }), ["GET", "/waiting", {}, null]]);
  await p.run("markSeen(projects()[0].topics[0])");
  assert.deepEqual(p.take(), [post("/answer", { id: "t1", do: "seen", words: "2026-12-21T09:00:00-06:00" })]);
  await p.press("topicNodes()", "Start");
  const [[method, url, headers, body], ...rest] = p.take(), given = JSON.parse(body);
  assert.deepEqual([method, url, headers, given.id, given.do, given.words, rest], ["POST", "/topic", HEAD, "t1", "start", "", [["GET", "/waiting", {}, null]]]);
  assert.match(given.press, /^[0-9a-f]{24}$/);
});
