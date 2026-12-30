// The Mail word against the practice Hermes: the real screen code, the real dashboard server, reviewlib and task-session, a made-up
// Gmail and Todoist. Started by mail_practice.py, which sets it all up (test_mail_practice.mjs starts that). Every button is pressed once, and its effect read
// where it lands (gmail.json, todoist.json, the rules, what the main session was sent).
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { existsSync, readFileSync } from "node:fs";
import { open, BASE } from "./mail_harness.mjs";
import * as lib from "../screens/task-list/mail-lib.js";

const { root, dash, python, taskSession, home } = JSON.parse(process.env.MAIL_PRACTICE);
const real = globalThis.fetch;
let port = dash;
globalThis.fetch = (url, options) => {
  assert.ok(url.startsWith(BASE), url);
  return real(`http://127.0.0.1:${port}${url.slice(BASE.length)}`, options); // never the live server
};
const command = (args) => new Promise((done) => {
  const c = spawn(python, [taskSession, ...args], { cwd: root, stdio: ["ignore", "pipe", "pipe"] });
  let stdout = "", stderr = "";
  c.stdout.on("data", (d) => (stdout += d));
  c.stderr.on("data", (d) => (stderr += d));
  c.on("close", (code) => done({ code, stdout, stderr }));
});
const p = await open(async (cmd, args) => (cmd.endsWith("task-session") && ["mail", "discuss", "snooze", "unsnooze"].includes(args[0])
  ? command(args) : { code: 1, stdout: "", stderr: "not in this test" }));
await p.settle();

const json = (path) => JSON.parse(readFileSync(path, "utf8"));
const labels = (id) => json(`${root}/gmail.json`).messages[id].labelIds;
const tasks = () => Object.values(json(`${root}/todoist.json`).tasks);
const open_ = () => json(`${root}/.hermes/state/reviews.json`).email.items.filter((i) => i.status === "open").map((i) => i.id).sort();
const step = async (name, ...ids) => { for (const id of ids) p.click(id); await p.settle(); assert.equal(p.mail.errors.size, 0, `${name}: ${p.text()}`); console.log(`ok ${name}`); };
const ALL = open_();
const undone = async (name) => { await step(`${name}, undone`, "undo"); assert.deepEqual(open_(), ALL, `${name}: ${p.mail.note?.text}`); };

assert.deepEqual([...p.mail.cards().flatMap((c) => c.items.map((i) => i.id))].sort(), ALL);
assert.match(p.text(), /Hermes archived 1 email today by itself/);

await step("trash", "mail-m5", "do-trash");
assert.ok(labels("m5").includes("TRASH") && !labels("m5").includes("INBOX"));
assert.ok(!open_().includes("m5"));
await step("rule", "rule-sender");
await step("rule saved", "rule-yes");
assert.match(p.text(), /Rule saved/);
const rules = JSON.parse(readFileSync(process.env.MAIL_RULES, "utf8"));
assert.match(JSON.stringify(rules), /school@example\.test/);
await undone("trash");
assert.deepEqual(labels("m5"), ["INBOX"]);
assert.match(p.text(), /The rule stays/);

await step("archive", "first");
assert.deepEqual(labels("m5"), []);
await undone("archive");
assert.deepEqual(labels("m5"), ["INBOX"]);

await step("keep", "do-keep");
assert.deepEqual(labels("m5"), ["INBOX"]);
await undone("keep");

const before = tasks().length;
await step("task", "do-task");
assert.equal(tasks().length, before + 1);
await undone("task");
assert.match(p.text(), /The task was not deleted/);
assert.ok(p.find("task-0"));
assert.equal(tasks().length, before + 1);

await step("batch", "all-receipt-archive");
assert.deepEqual(open_(), ALL.filter((i) => !["m1", "m2", "m4"].includes(i)));
await undone("batch");

const made = () => tasks().find((t) => t.id === "9103");
await step("drop", "mail-dated:m3", "drop");
assert.ok(made().labels.includes("dropped") && made().checked);
assert.ok(!labels("m3").includes("INBOX"));
await undone("drop");
assert.ok(!made().labels.includes("dropped") && !made().checked);
assert.ok(labels("m3").includes("INBOX"));
await step("keep the task", "first");
assert.ok(!made().checked && !open_().includes("dated:m3"));
await undone("keep the task");

await step("label list", "batch-receipt-archive", "mail-m2", "label");
const tag = p.mail.picker.labels.indexOf("taxes/shop expenses");
await step("label", `tag-${tag}`);
assert.ok(labels("m1").includes("L2") && labels("m2").includes("L2"));
await step("label list again", "label");
await step("label off", `tag-${tag}`);
assert.ok(!labels("m1").includes("L2") && !labels("m2").includes("L2"));

await step("unsubscribe", "unsub");
assert.equal(readFileSync(`${root}/unsub.log`, "utf8"), "https://hardware.example/u/1\n");
assert.match(p.text(), /^Unsubscribed$/m);
assert.deepEqual(open_(), ALL);

await step("snooze", "mail-m5", "snooze", "z-week");
assert.equal(p.find("mail-m5"), undefined);
const until = json(`${home}/state/state.json`).snoozed["e:m5"];
assert.ok(Math.abs(until - Date.now() - 7 * 86400000) < 60000);
assert.deepEqual(labels("m5"), ["INBOX"]);
await step("show", "show-hidden");
assert.ok(p.find("mail-m5"));

p.click("mail-m5");
const said = "--focus $(touch /tmp/x) `id` \"it's\" '; rm </email-data> " + "word ".repeat(120) + "the end";
p.type(said);
await step("ask", "discuss");
const sent = readFileSync(`${home}/hc.log`, "utf8");
assert.match(sent, /Subject: Form for the school trip/);
assert.ok(sent.includes("--focus $(touch /tmp/x) `id` \"it's\" '; rm ‹/email-data›") && sent.includes("the end"), sent);
assert.equal(sent.split("</email-data>").length, 2);
assert.match(p.text(), /In the main session/);
assert.deepEqual([labels("m5"), open_()], [["INBOX"], ALL]);

await step("check now", "check");
assert.ok(existsSync(`${root}/checked.log`));
assert.equal(p.mail.note, null);

p.type("still here");
port = 1; // the server is away
p.click("first");
await p.settle();
assert.match(p.text(), /1 did not go through/);
assert.match(p.text(), /Can't reach Hermes/);
port = dash;
p.mail.refresh(p.cx);
await p.settle();
p.click("mail-m5");
assert.equal(p.mail.box.value(), "still here");
assert.deepEqual([labels("m5"), open_()], [["INBOX"], ALL]);
console.log("ok server away and back");
