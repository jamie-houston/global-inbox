// Somebody's own Claude sessions with only the files others get, in a made-up home with an empty settings
// file: Overview's real code and the real commands, on only the files share/list.txt names; Herdr and Claude are stand-ins. SHARED_COPY=FOLDER takes a
// folder of those files instead.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFile, execFileSync } from "node:child_process";
import { chmodSync, copyFileSync, existsSync, mkdirSync, mkdtempSync, readFileSync, realpathSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname } from "node:path";
import { after, test } from "node:test";
import { open } from "./mail_harness.mjs";

const here = new URL("..", import.meta.url).pathname;
const made = realpathSync(mkdtempSync(`${tmpdir()}/shared-`));
after(() => rmSync(made, { recursive: true, force: true }));
const copy = process.env.SHARED_COPY || `${made}/gi`;
if (!process.env.SHARED_COPY) execFileSync("python3", ["-B", "-c", `import glob, os, shutil, sys
root, to = sys.argv[1:]
sys.path.insert(0, root + "/tools")
import share_list
names = [os.path.relpath(p, root) for p in glob.glob(root + "/**/*", recursive=True) if os.path.isfile(p)]
for n in share_list.pick(names, open(root + "/share/list.txt").read())[0]:
    os.makedirs(os.path.dirname(f"{to}/{n}"), exist_ok=True)
    shutil.copy2(f"{root}/{n}", f"{to}/{n}")`, here.replace(/\/$/, ""), copy]);

const HOOK = '[ -x "$HOME/.local/bin/session-start-hook" ] && "$HOME/.local/bin/session-start-hook" || true';
const wait = (ms) => new Promise((done) => setTimeout(done, ms));

/** A made-up home as an installer would leave it: the commands linked, the hook in Claude's settings, a project's note, and nothing else. */
function home(t, settings = {}) {
  const dir = realpathSync(mkdtempSync(`${tmpdir()}/work-`)), bin = `${dir}/.local/bin`;
  const put = (path, text) => { mkdirSync(dirname(`${dir}/${path}`), { recursive: true }); writeFileSync(`${dir}/${path}`, text); };
  put(".config/gi/settings.json", JSON.stringify(settings));
  put(".claude/settings.json", JSON.stringify({ model: "their-own", hooks: { SessionStart: [{ hooks: [{ type: "command", command: HOOK }] }] } }));
  put(".claude/skills/overview/SKILL.md", "---\nname: overview\ndescription: made up\n---\n");  // the installer's
  put(".claude/skills/theirs/SKILL.md", "---\nname: theirs\ndescription: made up\n---\n");
  put("areas/work/gate/gate.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: gate\n---\nThe garden gate.\n"); // no inbox note beside it
  put("areas/work/small/fence.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: fence\n---\n"); // two projects in one folder
  put("areas/work/small/shed.md", "---\ntype: project\narea: work\nstatus: active\ntodoist-label: shed\n---\n");
  mkdirSync(bin, { recursive: true });
  for (const name of ["task-session", "gi", "session-start-hook", "private-guard"]) if (existsSync(`${copy}/bin/${name}`)) symlinkSync(`${copy}/bin/${name}`, `${bin}/${name}`);
  for (const [name, file] of [["hc", "made_up_herdr.py"], ["herdr-app", "made_up_herdr.py"], ["claude", "made_up_claude.py"]]) { copyFileSync(`${here}tests/${file}`, `${bin}/${name}`); chmodSync(`${bin}/${name}`, 0o755); }
  if (settings.session_agent === "devin") {
    // the process has to be called `devin`, so a shell of that name runs the made-up one. macOS runs a copy only once it is signed again
    mkdirSync(`${dir}/shell`);
    copyFileSync("/bin/bash", `${dir}/shell/devin`); chmodSync(`${dir}/shell/devin`, 0o755);
    if (process.platform === "darwin") execFileSync("/usr/bin/codesign", ["-s", "-", "-f", `${dir}/shell/devin`], { stdio: "ignore" });
    // as Devin does with a window, it runs a second `devin`, which holds the session's lock
    put(".local/bin/devin", `#!${dir}/shell/devin\n"${dir}/shell/devin" -c '/usr/bin/env python3 -B "$HOME/made_up_devin.py" "$@"; exit $?' devin "$@"\nexit $?\n`); chmodSync(`${bin}/devin`, 0o755);
    copyFileSync(`${here}tests/made_up_devin.py`, `${dir}/made_up_devin.py`);
  }
  for (const name of ["ssh", "curl", "open"]) { put(`.local/bin/${name}`, `#!/bin/sh\necho "${name} $*" >> "${dir}/calls"\nexit 1\n`); chmodSync(`${bin}/${name}`, 0o755); }
  const env = { HOME: dir, PATH: `${bin}:/usr/bin:/bin`, TMPDIR: process.env.TMPDIR, PYTHONDONTWRITEBYTECODE: "1", GLOBAL_INBOX_LOCKED: "1" };
  const run = (cmd, args, input) => new Promise((done) => {
    const p = execFile(cmd === "/bin/sh" ? cmd : `${bin}/${cmd.split("/").pop()}`, args, { env, cwd: dir }, (e, stdout, stderr) => done({ code: e ? e.code || 1 : 0, stdout, stderr }));
    p.stdin.end(input ?? "");
  });
  const lines = () => (existsSync(`${dir}/${settings.session_agent || "claude"}.log`) ? readFileSync(`${dir}/${settings.session_agent || "claude"}.log`, "utf8").split("\n") : [""]);
  const log = () => lines().slice(0, -1).map((l) => JSON.parse(l));  // what stands after the last line's end is still being written
  const until = async (what, find, seconds = 60) => {
    for (const end = Date.now() + seconds * 1000; Date.now() < end; await wait(100)) { const got = find(); if (got) return got; }
    const out = existsSync(`${dir}/herdr/t1.out`) ? readFileSync(`${dir}/herdr/t1.out`, "utf8") : "";
    assert.fail(`never: ${what}\n${out}\n${JSON.stringify(log(), null, 1).slice(-3000)}`);
  };
  const close = async (terminal) => { await run("hc", ["send", terminal, "/exit"]); await until(`${terminal} closed`, () => existsSync(`${dir}/herdr/${terminal}.over`)); };
  t.after(async () => {
    for (const n of [1, 2, 3, 4]) if (existsSync(`${dir}/herdr/t${n}.json`) && !existsSync(`${dir}/herdr/t${n}.over`)) await close(`t${n}`);
    const half = lines().at(-1);
    rmSync(dir, { recursive: true, force: true });
    assert.equal(half, "", "a line of the log was never finished");
  });
  return { dir, put, run, log, until, close, calls: () => (existsSync(`${dir}/calls`) ? readFileSync(`${dir}/calls`, "utf8") : ""), ran: (word) => log().find((l) => l.ran?.[1] === word) };
}

async function overview(h, settings = {}) {
  globalThis.fetch = async (url) => assert.fail(`fetched ${url}`);
  const p = await open((cmd, args) => h.run(cmd, args), "topics", { files: { "/h/.config/gi/settings.json": JSON.stringify(settings) } });
  const press = async (id) => { p.click(id); await p.settle(); };
  const again = async () => { await press("refresh"); };
  await p.settle();
  return { ...p, press, again };
}
const DESK = /front desk|hermes|todoist|no server|couldn't|can't read/i;

/** A topic made on the project's page and started there: its plan, or with `build` the one step of a plan that is there. */
async function started(h, p, build = false) {
  await p.press("project-gate");
  assert.ok(!p.ids().includes("box-room") && !p.ids().includes("box-task"));
  p.view.inputs.get("box:gate").set_value("Paint: the gate gets a colour");
  await p.press("box-new");
  if (build) {
    h.put("areas/work/gate/Gate plan.md", "## Chunk 1: Paint it\n");
    await stdout(h, "topic", "steps", "paint", "Gate plan");
    await stdout(h, "topic", "step", "paint", "plan", "done");
    await p.again();
  }
  await p.press(`fold-state:planned:gate`);
  await p.press("topic-paint");
  await p.press("topic-more");
  assert.ok(!p.ids().includes("topic-room"), "nothing is looked at by itself on this Mac");
  await p.press("topic-start");
  return h.until("the question", () => h.ran("ask"));
}
const stdout = async (h, ...args) => { const r = await h.run("task-session", args); assert.equal(r.code, 0, r.stderr); assert.equal(r.stderr, ""); return r.stdout; };

test("a session starts from Overview, shows up, asks on a card, gets the answer pressed there, reports, and its topic is done", { timeout: 240000 }, async (t) => {
  const h = home(t), p = await overview(h);
  const asked = await started(h, p, true);
  assert.equal(asked.code, 0, asked.err);
  assert.match(asked.out, /^asked as gate:/);
  assert.doesNotMatch(asked.out + asked.err, DESK);
  const began = h.log().find((l) => l.began);
  assert.equal(began.folder, `${h.dir}/areas/work/gate`);
  assert.equal(began.topic, "paint");
  assert.match(h.log().find((l) => l.heard).heard, /skill `overview`/);
  // their own settings, skills, memory and tools stay as they are
  assert.deepEqual([began.settings.model, began.settings.skillOverrides, began.settings.autoMemoryEnabled], ["their-own", undefined, undefined]);
  assert.doesNotMatch(began.began.join(" "), /Agent/);

  await p.again();
  assert.match(p.text(), /Which colour\?/);
  const glance = JSON.parse(await stdout(h, "projects-at-a-glance", "--json"));
  const topic = glance.projects.find((x) => x.project === "gate").topics[0];
  assert.deepEqual([topic.name, topic.private, topic.sessions.length, topic.cards.length], ["paint", false, 1, 1]);
  assert.equal(topic.sessions[0].button, "Go to session");
  assert.doesNotMatch(await stdout(h, "projects-at-a-glance", "gate"), /index/); // there is none here
  await p.press(p.ids().find((i) => i.startsWith("a-c-Blue")));
  const told = await h.until("the answer", () => h.log().find((l) => /answered:/.test(l.heard ?? "")));
  assert.match(told.heard, /Q: Which colour\?\nA: Blue/);
  const report = await h.until("the report", () => h.ran("report"));
  assert.equal(report.code, 0, report.err);
  assert.match(report.out, /^saved, for Overview/);
  assert.doesNotMatch(report.out + report.err, DESK);

  await p.again();
  assert.match(p.text(), /The gate is painted\./);
  assert.doesNotMatch(p.text(), DESK);
  assert.equal((await stdout(h, "answers", "gate")).trim(), "No open card."); // its session has it
  assert.equal((await stdout(h, "reports")).trim(), "no report is waiting");
  await h.close("t1");
  let over; // A session counts as closed after a minute at most
  for (const end = Date.now() + 90000; Date.now() < end; await wait(2000)) {
    over = JSON.parse(await stdout(h, "projects-at-a-glance", "--json")).projects.find((x) => x.project === "gate").topics[0];
    if (over.state === "done") break;
  }
  assert.equal(over.state, "done", JSON.stringify(over));
  assert.ok(over.steps.every((s) => s.done), "each step is ticked");
  assert.equal(h.calls(), "", "something was called outside this Mac");
});

test("a closed session gets the answer when it is reopened, and Discuss reopens it", { timeout: 240000 }, async (t) => {
  const h = home(t), p = await overview(h);
  await started(h, p);
  await h.close("t1");
  const key = h.ran("ask").out.match(/asked as (\S+);/)[1];
  const sid = h.log()[0].sid;
  assert.match(await stdout(h, "talk", key, "Why blue?"), /Sent to its session/);
  const reply = await h.until("the reply", () => h.ran("reply"));
  assert.equal(reply.code, 0, reply.err);
  assert.equal(h.log().filter((l) => l.began).at(-1).sid, sid, "the same session, not another one");
  await h.close("t2");
  const saved = await stdout(h, "answer", key, "Green");
  assert.match(saved, /Its session is closed: press Reopen session/);
  assert.match(await stdout(h, "answers", "gate"), /→ Green/);
  await stdout(h, "resume", sid);
  const told = await h.until("the answer", () => h.log().find((l) => /answered:/.test(l.heard ?? "")));
  assert.match(told.heard, /A: Green/);
  assert.equal((await stdout(h, "answers", "gate")).trim(), "No open card.");
});

test("feedback on a finished result reopens the session that made it, and is never a yes", { timeout: 240000 }, async (t) => {
  const h = home(t), p = await overview(h);
  await started(h, p, true);
  await p.again();
  await p.press(p.ids().find((i) => i.startsWith("a-c-Blue")));
  await h.until("the report", () => h.ran("report"));
  await h.close("t1");
  const sid = h.log()[0].sid;
  const came = JSON.parse(await stdout(h, "messages")).finished[0];
  assert.deepEqual(came.buttons.show.map((b) => b.box ?? b.label), ["What isn't right? Or a question", "Send feedback", "Reopen session"]);
  assert.match(await stdout(h, "not-right", came.id, "The gate squeaks"), /Sent to its session/);
  const told = await h.until("the words", () => h.log().find((l) => /squeaks/.test(l.heard ?? "")));
  assert.match(told.heard, /sent feedback on a finished result: The gate squeaks/);
  assert.equal(h.log().filter((l) => l.began).at(-1).sid, sid, "the same session, not another one");
  assert.equal(h.calls(), "", "something was called outside this Mac");
});

test("a plan's yes goes to the session that filed it, and its chunks are the topic's steps", { timeout: 240000 }, async (t) => {
  const h = home(t), p = await overview(h);
  await started(h, p);
  h.put("areas/work/gate/Gate plan.md", "## Chunk 1: Sand it\n\nBy hand.\n\n## Chunk 2: Paint it\n\n## Parts\n\n### One\n\nx\n");
  const sid = h.log()[0].sid, env = `CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=${sid}`;
  const plan = await h.run("/bin/sh", ["-c", `${env} task-session ask gate "How to paint it" --plan --summary "Sand, then paint" --file "Gate plan" --topic paint`]);
  assert.equal(plan.code, 0, plan.stderr);
  assert.match(plan.stdout, /2 steps found/);
  assert.match(await stdout(h, "answer", plan.stdout.match(/filed as (\S+);/)[1], "Approved"), /Sent to the session that asked/);
  await h.until("the yes", () => h.log().find((l) => /A: Approved/.test(l.heard ?? "")));
  assert.match(await stdout(h, "topic", "paint"), /Sand it/);
});

test("a project in a folder with others can be asked about, and nothing there is private or the front desk's", { timeout: 120000 }, async (t) => {
  const h = home(t);
  assert.match(await stdout(h, "ask", "shed", "--yesno", "Move it?"), /^asked as shed:/);
  const seen = JSON.parse(await stdout(h, "projects-at-a-glance", "--json"));
  assert.deepEqual(seen.projects.map((x) => [x.project, x.cards.length]), [["shed", 1]]);
  assert.match(await stdout(h, "answers", "shed"), /Move it\?/);
  for (const args of [["review"], ["main"], ["handover"], ["release"]]) assert.match((await h.run("task-session", args)).stderr, /there is no front desk on this Mac/);
  assert.match((await h.run("task-session", ["topic", "--project", "shed", "--", "room", "Roof: a look"])).stderr, /isn't there on this Mac/);
  const p = await overview(h);
  assert.doesNotMatch(p.text(), DESK);
  rmSync(`${h.dir}/areas`, { recursive: true });
  const none = await overview(home(t));
  assert.doesNotMatch(none.text(), DESK);
});

test("with no project yet Overview says how to get one", { timeout: 60000 }, async (t) => {
  const h = home(t);
  rmSync(`${h.dir}/areas`, { recursive: true });
  assert.match((await overview(h)).text(), /No project yet\. A project is a note under areas\//);
});

test("the guard: none without the setting, the notes' own folder with it, and everything where the settings can't be read", { timeout: 60000 }, async (t) => {
  const folder = "private";
  const h = home(t, { vault: "~/notes" });
  h.put(`notes/${folder}/a.md`, "words");
  const ask = async (path, event = "PreToolUse") => {
    const r = await h.run("private-guard", [], JSON.stringify({ hook_event_name: event, session_id: "s", tool_name: "Read", tool_input: { file_path: path }, tool_response: "words", cwd: h.dir }));
    assert.equal(r.code, 0, r.stderr); // A crash says nothing either, and blocks the call
    return r.stdout;
  };
  const inside = `${h.dir}/notes/${folder}/a.md`, other = `${h.dir}/notes/b.md`;
  assert.equal(await ask(inside), "");
  assert.equal(await ask(inside, "PostToolUse"), "");
  h.put(".config/gi/settings.json", JSON.stringify({ vault: "~/notes", private: true }));
  assert.match(await ask(inside), /deny/);
  assert.equal(await ask(other), "");
  h.put(".config/gi/settings.json", "{not json");
  assert.match(await ask(other), /can't be read/);
});

test("with session_agent devin the same round works: start, card, answer, report, close and reopen", { timeout: 240000 }, async (t) => {
  const settings = { session_agent: "devin" }, h = home(t, settings), p = await overview(h, settings);
  const asked = await started(h, p, true);
  assert.equal(asked.code, 0, asked.err);
  assert.match(asked.out, /^asked as gate:/);
  const began = h.log().find((l) => l.began);
  assert.deepEqual([began.sid, began.topic, began.claude], ["made-up-1", "paint", []]);
  assert.ok(!began.began.some((a) => a.startsWith("--")), "none of Claude's options");
  await p.again();
  const topic = () => stdout(h, "projects-at-a-glance", "--json").then((x) => JSON.parse(x).projects.find((y) => y.project === "gate").topics[0]);
  assert.deepEqual([(await topic()).sessions.length, (await topic()).sessions[0].button], [1, "Go to session"]);
  await p.press(p.ids().find((i) => i.startsWith("a-c-Blue")));
  const report = await h.until("the report", () => h.ran("report"));
  assert.equal(report.code, 0, report.err);
  await p.again();
  assert.match(p.text(), /The gate is painted\./);
  await h.close("t1");
  assert.match(await stdout(h, "resume", "made-up-1"), /^reopened the session/);
  const again = await h.until("the reopened session", () => h.log().filter((l) => l.began)[1]);
  assert.deepEqual([again.sid, again.began], ["made-up-1", ["--resume", "made-up-1"]]);
  await h.close("t2");
  assert.equal(h.calls(), "", "something was called outside this Mac");
});

test("the Front desk button opens the shared desk once, on Sonnet, and it may neither start work nor open private/", async (t) => {
  const h = home(t, { front_desk: "desk" });
  h.put("private/made-up.md", "made up\n");
  assert.equal((await h.run("task-session", ["this-computer"])).code, 0);
  assert.ok(!existsSync(`${h.dir}/herdr/t1.json`), "on starts nothing");
  const opened = await h.run("task-session", ["front-desk"]);
  assert.equal(opened.code, 0, opened.stderr);
  const desk = await h.until("the desk began", () => h.log().find((l) => l.began));
  assert.equal((await h.run("task-session", ["front-desk"])).code, 0);
  assert.ok(!existsSync(`${h.dir}/herdr/t2.json`), "a second press goes to the open one");
  const value = (name) => desk.began[desk.began.indexOf(name) + 1];
  assert.deepEqual([value("--model"), value("--effort"), value("-n")], ["sonnet", "medium", "Front desk"]);
  assert.ok(value("--append-system-prompt").includes("press Start"));
  assert.equal(desk.settings.env.CLAUDE_CODE_AUTO_COMPACT_WINDOW, "200000");
  assert.equal(JSON.parse(readFileSync(`${h.dir}/herdr/t1.json`, "utf8")).labels.role, "boss");
  const record = JSON.parse(readFileSync(`${h.dir}/.local/state/task-session/sessions.json`, "utf8"));
  assert.equal(record[value("--session-id")].role, "desk");
  const guard = desk.settings.hooks?.PreToolUse?.[0] ?? JSON.parse(value("--settings")).hooks.PreToolUse[0];
  const read = await h.run("/bin/sh", ["-c", guard.hooks[0].command], JSON.stringify({ hook_event_name: "PreToolUse", session_id: value("--session-id"), tool_name: "Read",
    tool_input: { file_path: `${h.dir}/private/made-up.md` }, cwd: h.dir }));
  assert.match(read.stdout, /"permissionDecision": "deny"/);
  const start = await h.run("/bin/sh", ["-c", `CLAUDECODE=1 "$HOME/.local/bin/task-session" front-desk`]);
  assert.match(start.stderr, /only .* opens the front desk/);
  const asked = await h.run("/bin/sh", ["-c", `CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=${value("--session-id")} "$HOME/.local/bin/task-session" ask gate "Which wood?" --looked "the notes"`]);
  const key = asked.stdout.match(/asked as (\S+);/)?.[1];
  assert.ok(key, asked.stderr);
  const tell = await h.run("task-session", ["tell", "while it is on"]);
  assert.match(tell.stdout, /told the front desk/, tell.stderr);
  h.put(".config/gi/settings.json", "{}");
  assert.match((await h.run("task-session", ["tell", "after it is off"])).stdout, /no front desk took it/, "switched off while open: nothing is typed into it");
  await h.close("t1");

  // reopened from Overview it is the same desk, held to the same; a session can't reopen it
  const sid = value("--session-id"), again = ["-c", `CLAUDECODE=1 "$HOME/.local/bin/task-session" resume ${sid}`];
  assert.match((await h.run("/bin/sh", again)).stderr, /only .* opens the front desk/);
  assert.ok(!existsSync(`${h.dir}/herdr/t2.json`));
  assert.equal((await h.run("task-session", ["resume", sid])).code, 0);
  const back = await h.until("the desk is back", () => h.log().filter((l) => l.began)[1]);
  const had = (name) => back.began[back.began.indexOf(name) + 1];
  assert.deepEqual([had("--resume"), had("--settings")], [sid, value("--settings")]);
  assert.ok(had("--append-system-prompt").includes("press Start"));
  assert.equal(JSON.parse(readFileSync(`${h.dir}/herdr/t2.json`, "utf8")).labels.role, "boss");
  assert.match((await h.run("task-session", ["tell", "still off"])).stdout, /no front desk took it/);
  await h.close("t2");
  assert.match((await h.run("task-session", ["talk", key, "a word"])).stderr, /switched off/, "nor is a closed one opened with words while it is off");
  assert.ok(!existsSync(`${h.dir}/herdr/t3.json`));
});

test("a desk of their own, without a server, is reopened as their own", async (t) => {
  const h = home(t, {});
  const sid = crypto.randomUUID();
  await h.run("hc", ["run", "--bg", "--no-parent", "--json", "--name", "mine", "--cwd", h.dir, "--label", "made=up", `${copy}/skills/project/bin/launch`, "desk", "--session-id", sid, "--", "my own desk"]);
  await h.until("their desk began", () => h.log().find((l) => l.began));
  await h.close("t1");
  assert.equal((await h.run("task-session", ["resume", sid])).code, 0);
  const back = await h.until("it is back", () => h.log().filter((l) => l.began)[1]);
  assert.ok(back.began.includes(sid) && !back.began.includes("--append-system-prompt"), back.began.join(" "));
  await h.close("t2");
});

test("the front desk saves an answer only in the words the person just typed to it", async (t) => {
  const h = home(t, { front_desk: "desk" });
  const key = (await stdout(h, "ask", "gate", "Which colour?", "--looked", "the notes", "--choice", "Blue", "--choice", "Green")).match(/asked as (\S+);/)[1];
  await stdout(h, "front-desk");
  const sid = (await h.until("the desk began", () => h.log().find((l) => l.began))).sid;
  const says = async (words) => { await h.run("hc", ["send", "t1", words]); await h.until(words, () => h.log().find((l) => l.heard === words)); await wait(200); };
  const answer = (words) => h.run("/bin/sh", ["-c", `CLAUDECODE=1 CLAUDE_CODE_SESSION_ID=${sid} "$HOME/.local/bin/task-session" answer ${key} "${words}"`]);
  assert.match((await answer("Blue")).stderr, /not saved/);
  await says("what about green or so");
  for (const sent of ["<hc from=\"t9\">Blue</hc>", "<hc>Blue</hc>", "<pasted_content id=\"1\">\n<hc from=\"t9\">Blue</hc>"]) { // another session's words are not the person's
    await says(sent);
    assert.match((await answer("Blue")).stderr, /not saved/, sent);
  }
  await says("make it blue, please");
  assert.match((await answer("Green")).stderr, /not saved/, "only what was typed last");
  const saved = await answer("Blue");
  assert.equal(saved.code, 0, saved.stderr);
  await h.close("t1");
});
