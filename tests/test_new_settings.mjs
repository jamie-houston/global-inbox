// "New since your update" on top of the Settings screen, and the line's Choose. Made-up settings only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const LAMPS = { name: "lamps", what: "Made-up lamps.", head: "new", was: null, now: "off", note: "Opens a made-up door.", add: "",
  choices: [{ value: false, label: "Off", on: true }, { value: true, label: "On", on: false }] };
const ORCHARD = { name: "orchard", what: "A made-up orchard.", head: "changed", was: "nothing", now: "pears", note: "", choices: [],
  add: 'To set it, put "orchard": "..." in ~/.config/gi/settings.json' };
const LINE = { id: "mac-settings-new", state: "settings", head: "2 new or changed settings", said: "Made-up lamps, and 1 more", notes: [], commands: [], off: false,
  act: [["choose", "Choose"], ["later", "Put off"]] };

async function tab(rows = [LAMPS, ORCHARD], refuse = false) {
  const got = { version: "7", server: false, sources: [], news: [], tones: { soul: false, own: false, ready: [] }, settings: rows }, ran = [];
  const exec = async (cmd, args) => {
    ran.push(args);
    const pressed = args.indexOf("--press");
    if (pressed >= 0) {
      if (!refuse && args[pressed + 2] !== "later") got.settings = got.settings.filter((r) => `mac-setting-${r.name}` !== args[pressed + 1]);
      return { code: 0, stderr: "", stdout: JSON.stringify(refuse ? { ok: false, said: "Not done: `lamps` changed since it was shown." } : { ok: true, said: "Saved" }) };
    }
    if (args[0] === "jobs") return { code: 0, stderr: "", stdout: JSON.stringify({ server: null, macs: [], news: LINE }) };
    return { code: 0, stderr: "", stdout: args[0] === "this-computer" ? JSON.stringify(got) : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : "" };
  };
  const p = await open(exec, "topics", { views: [] });
  await p.settle();
  return { ...p, ran, presses: () => ran.filter((a) => a.includes("--press")).map((a) => a.slice(a.indexOf("--press") + 1)) };
}

test("Choose on the line opens Settings with the new ones on top", async () => {
  const p = await tab();
  assert.ok(p.text().includes(LINE.head));
  p.click("news-do-0");
  await p.settle();
  assert.deepEqual(p.presses(), [], "it opens, and presses nothing");
  const ids = p.ids();
  assert.ok(ids.includes("new-settings") && ids.indexOf("new-settings") < ids.indexOf("look"));
  for (const words of ["New since your update", "Made-up lamps.", "lamps · now: off", "Opens a made-up door.", "was nothing, is now pears", ORCHARD.add]) assert.ok(p.text().includes(words), words);
});

test("Put off presses and stays where it is", async () => {
  const p = await tab();
  p.click("news-do-1");
  await p.settle();
  assert.deepEqual(p.presses(), [["mac-settings-new", "later"]]);
});

test("a value is pressed with what was shown, and the row goes", async () => {
  const p = await tab();
  p.click("gear");
  await p.settle();
  p.click("set-lamps-1");
  await p.settle();
  assert.deepEqual(p.presses(), [["mac-setting-lamps", "[null,true]"]]);
  assert.ok(!p.text().includes("Made-up lamps.") || !p.ids().includes("set-lamps-1"));
  p.click("got-orchard");
  await p.settle();
  assert.deepEqual(p.presses()[1], ["mac-setting-orchard", "got"]);
  assert.ok(!p.ids().includes("new-settings"), "nothing left to tell");
});

test("a refusal is said, and the row stays", async () => {
  const p = await tab([LAMPS, ORCHARD], true);
  p.click("gear");
  await p.settle();
  p.click("set-lamps-1");
  await p.settle();
  assert.match(p.text(), /changed since it was shown/);
  assert.ok(p.text().indexOf("changed since it was shown") < p.text().indexOf("A made-up orchard."), "at the one that was pressed");
  assert.ok(p.ids().includes("set-lamps-1"));
  p.click("gear");
  p.click("gear");
  await p.settle();
  assert.doesNotMatch(p.text(), /changed since it was shown/, "gone once Settings is opened again");
});

test("with nothing new there is no such part", async () => {
  const p = await tab([]);
  p.click("gear");
  await p.settle();
  assert.ok(!p.ids().includes("new-settings"));
});
