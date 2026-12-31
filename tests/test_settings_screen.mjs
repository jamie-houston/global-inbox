// The Settings screen behind the gear: its parts in their order, Done in sight however long it is, what this computer has, the release
// notes and the way the front desk talks. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const views = Array.from({ length: 15 }, (_, i) => ({ name: `made-up view ${i + 1}`, what: "plan" }));
const notes = Array.from({ length: 11 }, (_, i) => ({ title: `made-up change ${i + 1}`, lines: [`what ${i + 1} does`] }));
const tones = (on, more = {}) => ({ soul: false, own: false, ready: ["plain", "warm", "dry", "short"].map((name) => ({ name, on: name === on, sounds: [`a ${name} line`] })), ...more });

async function tab(more = {}) {
  const got = { version: "7", server: false, sources: ["orchard"], news: notes, tones: tones("dry"), ...more }, ran = [];
  const exec = async (cmd, args) => {
    ran.push(args.join(" "));
    if (args[0] === "personality") { got.tones = tones(args[1]); return { code: 0, stderr: "", stdout: `${args[1]}: the front desk talks so from its next start.\n` }; }
    return { code: 0, stderr: "", stdout: args[0] === "this-computer" ? JSON.stringify(got) : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : "" };
  };
  const p = await open(exec, "topics", { views });
  await p.settle();
  p.click("gear");
  await p.settle();
  return { ...p, ran };
}

const inside = (node, out = []) => { if (node?.id_) out.push(node.id_); for (const k of node?.kids ?? []) inside(k, out); return out; };

test("the parts stand in their order, the page scrolls as a whole and Done doesn't", async () => {
  const p = await tab(), page = p.find("settings"), ids = p.ids(), text = p.text();
  assert.ok("overflow_y_scrollbar_" in page, "the page scrolls");
  assert.ok(inside(page).includes("delete-14") && !inside(page).includes("edit-done") && ids.includes("edit-done"));
  assert.deepEqual(ids.filter((id) => ["saved-buttons", "saved-views", "look", "this-computer", "whats-new"].includes(id)), ["saved-buttons", "saved-views", "look", "this-computer", "whats-new"]);
  for (const words of ["Version 7", "No server", "orchard", "made-up change 1", "a warm line"]) assert.ok(text.includes(words), words);
});

test("the older notes come a few at a time", async () => {
  const p = await tab();
  assert.ok(!p.text().includes("made-up change 9"));
  p.click("notes-more");
  assert.ok(p.text().includes("made-up change 11"));
  assert.ok(!p.ids().includes("notes-more"));
});

test("a way to talk is picked with one press; with a soul.md there is none to press", async () => {
  const p = await tab();
  p.click("tone-warm");
  await p.settle();
  assert.ok(p.ran.includes("personality warm"));
  assert.ok(p.text().includes("from its next start"));
  const own = await tab({ tones: tones("", { soul: true }) });
  assert.ok(!own.ids().includes("tone-warm"));
  assert.ok(own.text().includes("soul.md"));
});

test("Done closes it", async () => {
  const p = await tab();
  p.click("edit-done");
  await p.settle();
  assert.ok(!p.ids().includes("settings"));
});
