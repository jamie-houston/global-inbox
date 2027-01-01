// Overview on a Mac with no server: the real `task-session` and `gi` in a made-up home whose settings name none, drawn
// without Herdr. No error, no word about a server or a task list elsewhere, no call out. And with a server in the settings all is as it was.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFile, execFileSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname } from "node:path";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";
import { NO_VALUES } from "./no_values.mjs";
import * as lib from "../screens/task-list/lib.js";
import { both, cards, makeBoard, status } from "./needs_fixture.mjs";

const here = new URL("..", import.meta.url).pathname, FILE = "/h/.config/gi/settings.json";
const SERVER = { server: { hosts: ["hub.invalid"], scripts: "/x" }, dashboard: "https://box.example:8443", page: "https://box.example:8444" };
const ELSEWHERE = /hermes|todoist|server|dashboard|e-?mail|settings\.json|can't (read|refresh|be reached)|couldn't/i;

/** A made-up home with these settings; `run(cmd, args)` runs the real commands there. Whatever would leave the Mac notes it was called. */
function home(t, settings, notes = false) {
  const dir = realpathSync(mkdtempSync(`${tmpdir()}/alone-`));
  t.after(() => rmSync(dir, { recursive: true, force: true, maxRetries: 20 }));
  const put = (path, text, mode) => { mkdirSync(dirname(`${dir}/${path}`), { recursive: true }); writeFileSync(`${dir}/${path}`, text, { mode }); };
  put(".config/gi/settings.json", JSON.stringify(settings));
  for (const name of ["ssh", "curl", "open", "claude", "hc", "herdr-app"]) put(`bin/${name}`, `#!/bin/sh\necho "${name} $*" >> "${dir}/calls"\nexit 1\n`, 0o755);
  if (notes) put("notes/areas/work/paint/paint.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: paint\n---\n"), put("notes/areas/work/paint/paint inbox.md", "## FOR JORDY\n\n## FROM JORDY\n");
  const env = { HOME: dir, PATH: `${dir}/bin:/usr/bin:/bin`, TMPDIR: process.env.TMPDIR, PYTHONDONTWRITEBYTECODE: "1", GLOBAL_INBOX_LOCKED: "1" };
  const run = (cmd, args) => new Promise((done) => execFile("python3", [`${here}bin/${cmd.split("/").pop()}`, ...args], { env, cwd: dir }, (e, stdout, stderr) => done({ code: e ? e.code || 1 : 0, stdout, stderr })));
  return { run, calls: () => (existsSync(`${dir}/calls`) ? readFileSync(`${dir}/calls`, "utf8").trim().split("\n") : []) };
}

/** Overview over that home. `out`: what it fetched, which must stay empty. */
async function overview(run, settings, word) {
  const out = [];
  globalThis.fetch = async (url) => { out.push(url); throw new Error("no server"); };
  const p = await open(run, word, { files: { [FILE]: JSON.stringify(settings) } });
  await p.settle();
  return { ...p, out };
}

test("an empty settings file: every page of Overview draws, with no error, no word of a server and no call out", { timeout: 60000, skip: NO_VALUES }, async (t) => {
  const h = home(t, {}), p = await overview(h.run, {}, "mail"); // A view kept from a Mac that had mail
  assert.equal(p.view.word, "topics");
  const clean = (where) => {
    assert.doesNotMatch(p.text(), ELSEWHERE, where);
    for (const id of ["w-mail", "add", "box-task", "in-mail"]) assert.ok(!p.ids().includes(id), `${where}: ${id}`);
    assert.deepEqual([p.view.error, p.view.notice, p.view.boardError, p.view.topics.error, p.view.data.failed], [null, null, null, null, {}], where);
  };
  clean("All projects");
  assert.match(p.text(), /Nothing waits for you/);
  p.click("shape-filter");
  clean("the drop-downs");
  p.tasks();
  clean("All tasks");
  p.click("w-messages");
  clean("Messages");
  p.click("filter");
  clean("Whose");
  p.view.searchBox.set_value("paint");
  p.view.searchBox.fire("submit", p.cx);
  clean("Search");
  p.click("refresh");
  p.cx.tick();
  p.cx.minute();
  await p.settle();
  clean("after a refresh and a minute");
  assert.deepEqual([p.out, h.calls()], [[], []]);
});

test("with a notes folder: a card is asked, seen and answered, and a topic made from the project's page", { timeout: 60000, skip: NO_VALUES }, async (t) => {
  const set = { vault: "~/notes" }, h = home(t, set, true);
  const ask = await h.run("task-session", ["ask", "paint", "--yesno", "Paint it blue?"]);
  assert.equal(ask.code, 0, ask.stderr);
  assert.doesNotMatch(ask.stdout + ask.stderr, ELSEWHERE);
  assert.doesNotMatch(ask.stdout, /link/);
  const p = await overview(h.run, set, "topics");
  assert.match(p.view.pick, /^c:q:paint:/, p.text()); // the one card, open by itself
  assert.doesNotMatch(p.text(), ELSEWHERE);
  const yes = p.ids().find((i) => /c-yes$/i.test(i));
  assert.ok(yes, p.ids().join(" "));
  p.click(yes);
  await p.settle();
  assert.match((await h.run("task-session", ["answers", "paint"])).stdout, /Paint it blue\?/);
  p.click("project-paint");
  assert.doesNotMatch(p.text(), ELSEWHERE);
  assert.ok(!p.ids().includes("box-task"));
  p.view.inputs.get("box:paint").set_value("Trim: the window frames");
  p.click("box-new");
  await p.settle();
  assert.match((await h.run("task-session", ["topics"])).stdout, /Trim/);
  p.click("fold-state:planned:paint");
  p.click("topic-trim");
  p.click("fold-about");
  assert.match(p.text(), /the window frames/);
  assert.doesNotMatch(p.text(), ELSEWHERE);
  assert.deepEqual([p.out, h.calls().filter((c) => !/^(hc|herdr-app) /.test(c))], [[], []]);
});

test("an agent's tasks are All tasks, under no name that speaks of another list", async () => {
  const say = (name, now) => ({ code: 0, stdout: JSON.stringify(now), stderr: "" });
  const lists = { questions: both.questions, queue: both.queue, status, mixes: [], cards: { ...cards, items: [], snoozed: [] }, "projects-at-a-glance": {}, messages: [] };
  const p = await overview(async (_cmd, [name]) => say(name, lists[name] ?? {}), {}, "tasks");
  assert.match(p.text(), new RegExp(both.queue[0].title.slice(0, 20).replace(/[^\w ]/g, ".")));
  assert.doesNotMatch(p.text(), ELSEWHERE);
  assert.ok(!globalThis.fake.ran.some(([, a]) => a[0] === "board" || a[0] === "mail"));
});

test("with a server in the settings nothing changes: Mail, the add boxes and the task list are there, and one that doesn't answer is an error", async () => {
  const lists = { questions: both.questions, queue: both.queue, status, mixes: [], cards, board: makeBoard(12), mail: { snoozed: {} }, "projects-at-a-glance": {}, messages: [] };
  const run = (gone = []) => async (_cmd, [name]) => (gone.includes(name) ? { code: 1, stdout: "", stderr: "ssh: connect to host" } : { code: 0, stdout: JSON.stringify(lists[name] ?? {}), stderr: "" });
  const p = await overview(run(), SERVER, "tasks");
  for (const id of ["w-mail", "add"]) assert.ok(p.ids().includes(id), id);
  assert.match(p.text(), /Task 1/);
  assert.ok(p.out.length > 0, "mail is asked for");
  const away = await overview(run(["board"]), SERVER, "tasks");
  assert.match(away.text(), /Couldn't read Todoist's tasks/);
  assert.ok(away.ids().includes("w-mail"));
  assert.match(away.text(), /Mail \?/);
  // part of the settings lost: broken, so it says so, and is never taken for a Mac without a server
  const half = await overview(run(["board"]), { page: SERVER.page }, "tasks");
  assert.match(half.text(), /Couldn't read Todoist's tasks/);
  assert.ok(half.ids().includes("add"));
});

test("a settings file that can't be read holds up no list, and Mail says so", async () => {
  const lists = { questions: both.questions, queue: both.queue, status, mixes: [], cards, board: makeBoard(12), mail: { snoozed: {} }, "projects-at-a-glance": {}, messages: [] };
  const p = await overview(async (_cmd, [name]) => ({ code: 0, stdout: JSON.stringify(lists[name] ?? {}), stderr: "" }), SERVER, "tasks");
  Object.defineProperty(globalThis.fake.files, FILE, { get() { throw new Error("EPERM"); } }); // as Herdr's reader: it rejects
  lists.queue = both.queue.map((q) => ({ ...q, title: `Newer ${q.title}` }));
  p.view.refresh(p.cx, true);
  p.view.mail.refresh(p.cx);
  await p.settle();
  assert.deepEqual([p.view.error, p.view.boardError, p.view.alone], [null, null, false]);
  assert.match(p.text(), /Newer /);
  assert.match(p.view.mail.error, /EPERM/);
  for (const id of ["w-mail", "add"]) assert.ok(p.ids().includes(id), id);
});

test("the screen and the commands go by one rule for “no server”", () => {
  const cases = ["{}", '{"vault": "~/notes", "me": "sam", "repos": {}}', "", "[]", "null", "{not json", '"x"', "7",
    ...["server", "dashboard", "page", "hub", "store"].flatMap((k) => [`{"${k}": null}`, `{"${k}": {}}`, `{"vault": "~/n", "${k}": "x"}`])];
  const dir = mkdtempSync(`${tmpdir()}/alone-rule-`);
  try {
    const code = `import json, os, sys\nsys.path.insert(0, sys.argv[1])\nfrom core import settings\nout = []\nfor text in json.loads(sys.argv[2]):\n    open(settings.file(), "w").write(text)\n    out.append(settings.alone())\nos.remove(settings.file())\nprint(json.dumps([*out, settings.alone()]))`;
    const theirs = JSON.parse(execFileSync("python3", ["-c", code, here, JSON.stringify(cases)], { env: { ...process.env, GI_CONFIG: dir, PYTHONDONTWRITEBYTECODE: "1" }, encoding: "utf8" }));
    assert.deepEqual([...cases, null].map((x) => lib.alone(x)), theirs);
    assert.deepEqual(theirs.map((x, i) => x && i), [0, 1, ...theirs.slice(2).map(() => false)]);
  } finally { rmSync(dir, { recursive: true, force: true, maxRetries: 20 }); }
});
