// The walk-through of a new install: it opens by itself only where `install.sh` left its mark, comes back on the page it was closed on, and its
// switches are the Settings screen's own. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const MARK = "/h/.local/share/overview/walk.json";
const row = (name, now) => ({ name, what: `what ${name} is`, now, note: "", shown: now, choices: [], add: `"${name}": "FOLDER"` });
const computer = { version: "1", server: false, sources: [], news: [], settings: [], tones: { soul: false, own: false, ready: [] },
  all: { file: "made-up.json", groups: [{ name: "Folders", rows: [row("vault", "made-up-notes"), row("project_folders", "made-up-elsewhere"), row("repos_folder", "made-up-code")] }] } };

/** A tab that finds `mark` (the page; null: no mark). What `task-session walk` is told is kept in it, as the file would. */
async function tab(mark, view = {}, settings = {}, got = computer) {
  const files = { "/h/.config/gi/settings.json": JSON.stringify({ vault: "made-up-notes", ...settings }) };
  if (mark !== null) files[MARK] = JSON.stringify({ page: mark });
  const ran = [];
  const exec = async (cmd, args) => {
    ran.push(args.join(" "));
    if (args[0] === "walk" && files[MARK]) { if (args[1] === "done") delete files[MARK]; else files[MARK] = JSON.stringify({ page: Number(args[1]) }); }
    const out = args[0] === "this-computer" ? JSON.stringify(got) : args[0] === "buttons" ? JSON.stringify({ row: ["topics", "tasks", "jobs"], own: false })
      : args[0] === "messages" && cmd.endsWith("/gi") ? "[]" : "";
    return { code: 0, stderr: "", stdout: out };
  };
  const p = await open(exec, "topics", { files, shared: { "needs-me.view": { word: "topics", ...view } } });
  const settle = async () => { for (let n = 0; n < 5; n++) { await new Promise((go) => setImmediate(go)); await p.settle(); } };
  await settle();
  const press = async (id) => { p.ids(); p.view.railMoved = 0; p.click(id); await settle(); };
  return { ...p, settle, press, ran, files, page: () => (files[MARK] ? JSON.parse(files[MARK]).page : null), at: () => p.ids().find((id) => /^walk-\d$/.test(id)) ?? null };
}

test("a first install opens it, with the buttons at the left on; closed on page 3 it comes back there", async () => {
  const p = await tab(0);
  assert.equal(p.at(), "walk-1");
  assert.ok(p.view.rail && p.ids().includes("rail"));
  assert.equal(p.page(), 1);
  assert.ok(!p.ids().includes("walk-back"));
  await p.press("walk-next");
  await p.press("walk-next");
  assert.equal(p.page(), 3);
  const again = await tab(p.page(), { rail: true });
  assert.equal(again.at(), "walk-3");
  assert.ok(again.text().includes("3 of 8"));
});

test("after Skip all or Done it doesn't come back, and the buttons stay on", async () => {
  const p = await tab(0);
  await p.press("walk-skip");
  assert.equal(p.at(), null);
  assert.equal(p.page(), null);
  assert.ok(p.view.rail);
  const done = await tab(8, { rail: true });
  assert.ok(!done.ids().includes("walk-skip"));
  await done.press("walk-next");
  assert.equal(done.at(), null);
  assert.equal(done.page(), null);
});

test("without the mark nothing opens and nothing is switched", async () => {
  for (const view of [{}, { rail: true }]) {
    const p = await tab(null, view);
    assert.equal(p.at(), null);
    assert.equal(!!p.view.rail, !!view.rail);
    assert.ok(!p.ran.some((r) => r.startsWith("walk")));
  }
});

test("buttons switched off on a page stay off when it opens again", async () => {
  const p = await tab(6, { rail: false });
  assert.equal(p.at(), "walk-6");
  assert.ok(!p.view.rail && !p.ids().includes("walk-buttons"));
});

test("a switch pressed on a page shows the same in Settings, and the other way round", async () => {
  const p = await tab(6, { rail: true });
  assert.ok(p.ids().includes("walk-buttons"));
  await p.press("cards-on");
  await p.press("rail-off");
  await p.press("gear");
  assert.ok(p.ids().includes("settings") && p.at() === null);
  assert.equal(p.find("cards-on").border, "accent");
  assert.equal(p.find("rail-off").border, "accent");
  await p.press("rail-on");
  await p.press("tour");
  assert.equal(p.at(), "walk-1");
  for (let n = 1; n < 6; n++) await p.press("walk-next");
  assert.equal(p.find("rail-on").border, "accent");
  assert.ok(p.ids().includes("walk-buttons"));
});

test("page 5 shows the notes' and the code's folder, as Settings does", async () => {
  const p = await tab(5), text = p.text();
  for (const words of ["made-up-notes", "made-up-code", '"vault": "FOLDER"', "made-up.json"]) assert.ok(text.includes(words), words);
  assert.ok(!text.includes("made-up-elsewhere"));
});

test("Show me around writes no mark, and pressing a list leaves a first install's mark for next time", async () => {
  const p = await tab(null);
  await p.press("gear");
  await p.press("tour");
  await p.press("walk-next");
  assert.equal(p.at(), "walk-2");
  assert.equal(p.page(), null);
  const q = await tab(2, { rail: true });
  await q.press("rail-jobs");
  assert.equal(q.at(), null);
  assert.equal(q.page(), 2);
});

test("what a search finds isn't opened under it", async () => {
  const p = await tab(2, { rail: true });
  p.view.searchBox.set_value("made-up");
  p.view.seek(p.cx);
  await p.settle();
  p.view.endSearch(p.cx); // as opening a topic from the results does
  await p.settle();
  assert.equal(p.at(), null);
  assert.equal(p.page(), 2); // it comes back the next time
});

const DESK = { name: "front_desk", what: "what the front desk is", now: "On", note: "what it costs", shown: "desk", add: "",
  choices: [{ value: null, label: "Off", on: false }, { value: "desk", label: "On", on: true }] };
const withDesk = { ...computer, desk: true, tones: { soul: false, own: false, ready: [{ name: "dry", on: true, sounds: ["a made-up line"] }] },
  all: { file: "made-up.json", groups: [{ name: "Sessions and agents", rows: [DESK] }] } };

test("page 7 has the front desk's switch and its ways to talk; without a desk no ways to talk; with a server no page", async () => {
  const p = await tab(7, { rail: true }, { front_desk: "desk" }, withDesk);
  assert.ok(p.ids().includes("desk-front_desk-0") && p.ids().includes("tone-dry"));
  assert.ok(p.text().includes("what it costs") && p.text().includes("(an estimate)"));
  const off = await tab(7, { rail: true }, {}, { ...withDesk, desk: false });
  assert.ok(off.ids().includes("desk-front_desk-0") && !off.ids().includes("tone-dry"));
  const server = await tab(7, { rail: true }, { server: { hosts: ["made-up-host"] } }, withDesk);
  assert.ok(server.text().includes("7 of 7") && !server.ids().includes("desk-front_desk-0"));
});

test("the Front desk button is there only without a server and when on, and a press asks for the desk", async () => {
  for (const view of [{ rail: true }, { rail: false }]) {
    const p = await tab(null, view, { front_desk: "desk" });
    assert.ok(p.ids().includes("front-desk"));
    await p.press("front-desk");
    assert.equal(p.ran.filter((r) => r === "front-desk").length, 1);
    for (const settings of [{}, { front_desk: "desk", server: { hosts: ["made-up-host"] } }]) assert.ok(!(await tab(null, view, settings)).ids().includes("front-desk"));
  }
});
