// Overview with a task list on this Mac itself (`"tasks": "local"`), drawn without Herdr over made-up answers: the list, the add box, and no word of a list elsewhere.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";
import * as lib from "../screens/task-list/lib.js";
import { both, cards, makeBoard, status } from "./needs_fixture.mjs";

const FILE = "/h/.config/gi/settings.json", OWN = { vault: "~/notes", tasks: "local", sources: { local: { run: "sources/local", level: "personal", keep: true } } };
const ELSEWHERE = /hermes|todoist|server|dashboard|e-?mail/i;

/** Overview over these lists. `gone`: {command: what it says as it fails}. `items`: what adding a task answers. */
async function overview(settings, { gone = {}, items = { code: 0, stdout: '{"outcome": "done"}', stderr: "" } } = {}) {
  const calls = [], lists = { questions: both.questions, queue: [], status, mixes: [], cards: { ...cards, items: [], snoozed: [] }, board: makeBoard(12), "projects-at-a-glance": {}, messages: [] };
  globalThis.fetch = async (url) => { throw new Error(`asked for ${url}`); };
  const p = await open(async (cmd, args) => {
    calls.push([cmd.split("/").pop(), ...args]);
    if (cmd.endsWith("/items")) return items;
    return gone[args[0]] ? { code: 1, stdout: "", stderr: gone[args[0]] } : { code: 0, stdout: JSON.stringify(lists[args[0]] ?? {}), stderr: "" };
  }, "tasks", { files: { [FILE]: JSON.stringify(settings) } });
  await p.settle();
  return { ...p, calls };
}

test("the list is there with its add box, and nothing speaks of another list", async () => {
  const p = await overview(OWN);
  assert.match(p.text(), /Task 1/);
  assert.ok(p.ids().includes("add"));
  assert.ok(!p.ids().includes("w-mail"));
  assert.doesNotMatch(p.text(), ELSEWHERE);
});

test("a line added goes to `items`, and is on the list at once", async () => {
  const p = await overview(OWN);
  p.view.addBox.set_value("--done Paint = the gate");
  p.click("add");
  await p.settle();
  assert.deepEqual(p.calls.find(([c]) => c === "items"), ["items", "add", "--in", "local", "--json", "--", "--done Paint = the gate"]);
  assert.match(p.text(), /On your list/);
  assert.equal(p.view.addBox.value(), "");
  assert.ok(p.calls.filter(([, a]) => a === "board").length > 1, "the list is read again");
});

test("the words of one that was added aren't kept by Herdr, where `forget` doesn't come", async () => {
  const p = await overview(OWN);
  p.view.addBox.set_value("Paint the gate");
  p.click("add");
  await p.settle();
  p.view.save();
  assert.match(p.text(), /Paint the gate/);
  assert.doesNotMatch(JSON.stringify(globalThis.fake.shared), /Paint the gate/);
});

test("one that isn't saved says why, and its words are back in the box", async () => {
  for (const [items, says] of [[{ code: 1, stdout: '{"outcome": "not possible", "why": "that is too long"}', stderr: "" }, /Not saved: that is too long/], [{ code: 1, stdout: "", stderr: "Nothing was changed: local: broken" }, /Not saved: Nothing was changed/],
    [{ code: 1, stdout: '{"outcome": "unsure"}', stderr: "" }, /May have been saved/]]) {
    const p = await overview(OWN, { items });
    p.view.addBox.set_value("Paint the gate");
    p.click("add");
    await p.settle();
    assert.match(p.text(), says);
    assert.equal(p.view.addBox.value(), "Paint the gate");
  }
});

test("a list that can't be read, or a setting that is wrong, is said, with no word of another list", async () => {
  const p = await overview(OWN, { gone: { board: "local: what it keeps doesn't read" } });
  assert.match(p.text(), /Couldn't read your tasks/);
  assert.match(p.text(), /doesn't read/);
  assert.doesNotMatch(p.text(), ELSEWHERE);
});

test("the setting counts only on a Mac without a server and without a store", () => {
  assert.ok(lib.ownTasks(JSON.stringify(OWN)));
  assert.ok(!lib.ownTasks('{"vault": "~/notes"}'));
  for (const k of ["server", "store", "hub", "page", "dashboard"]) assert.ok(!lib.ownTasks(JSON.stringify({ ...OWN, [k]: "x" })), k);
  for (const text of ["", "{", "null", "[]"]) assert.ok(!lib.ownTasks(text));
});

test("without the setting there is no list and no add box", async () => {
  const p = await overview({ vault: "~/notes" });
  assert.ok(!p.ids().includes("add"));
  assert.ok(!p.calls.some(([, a]) => a === "board"));
});
