// The rules of the list of jobs, one file for the Mac and the phone: core/view.js. Made-up jobs only.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

await import("../core/view.js");
const { jobs, jobWhen, jobLast, jobRan, jobFacts, jobButtons } = globalThis.viewRules;

const NOW = new Date(2030, 3, 10, 12, 0).getTime() / 1000;
const job = (id, more = {}) => ({ id, name: id, group: "tell", what: "w", result: "r", link: "", when: "0 8 * * *", last: NOW - 3600 * 4, status: "ok", error: "", ai: false, cost: null, ...more });
const server = { at: NOW - 30, list: [job("well"), job("broke", { group: "keep", status: "failed", error: "no answer" }), job("lost", { status: "undelivered", error: "gone" }),
  job("late", { group: "do", status: "behind" }), job("stopped", { status: "off" }), job("fresh", { group: "do", status: "new", last: null })] };
const mac = [{ machine: "mac", at: NOW - 60, list: [job("mac-check", { group: "mac" }), job("mac-sync", { group: "mac" })] }];
const shape = (got) => got.parts.map((p) => [p.name, p.rows.map((r) => r.id), p.folded]);

test("what failed stands on top, then by group; what keeps things running is folded", () => {
  const got = jobs({ server, macs: mac }, NOW);
  assert.deepEqual(shape(got), [["Failed", ["broke", "lost", "late"], false], ["Tell you something", ["well"], false],
    ["Do something for you", ["fresh"], false], ["Paused", ["stopped"], false], ["On the Mac", ["mac-check", "mac-sync"], true]]);
  assert.equal(got.line, "3 failed");
  assert.equal(got.bad, true);
  assert.equal(got.head, "8 jobs · 3 failed · 1 paused · 1 not run yet");
  assert.deepEqual(got.notes, []);
});

test("all well is one line, and a fold says how many", () => {
  const got = jobs({ server: { at: NOW, list: [job("a"), job("k", { group: "keep" })] }, macs: [] }, NOW);
  assert.equal(got.line, "2, all fine");
  assert.equal(got.head, "2 jobs · all went well");
  const { key, name, folded, fold } = got.parts.at(-1);
  assert.deepEqual([key, name, folded, fold], ["keep", "Keep it running", true, "1 job, all fine"]);
});

test("Hermes away is said and the Mac's own still show; a sleeping Mac's say from when they are", () => {
  const away = jobs({ server: { failed: true, list: [] }, macs: mac }, NOW);
  assert.deepEqual(away.notes, ["Hermes can't be reached, so only the Mac's own are here."]);
  assert.equal(away.line, "Hermes away");
  assert.equal(away.bad, true);
  const old = jobs({ server, macs: [{ ...mac[0], at: NOW - 7200 }] }, NOW);
  assert.equal(old.parts.at(-1).name, "On the Mac · as of today 10:00, the Mac is away");
  const last = jobs({ server: { at: NOW - 3600, failed: true, list: server.list }, macs: [] }, NOW);
  assert.deepEqual(last.notes, ["Hermes can't be reached. This is from today 11:00."]);
});

test("without a server in the settings there is only the Mac's, and no error", () => {
  const got = jobs({ server: null, macs: mac }, NOW);
  assert.deepEqual([got.line, got.bad, got.notes], ["2, all fine", false, []]);
  assert.equal(jobs({ server: null, macs: [] }, NOW).line, "none");
  assert.equal(jobs({ server: { at: null, failed: false, list: [] }, macs: mac }, NOW).line, "reading…");
});

test("all went well is only said when each job is known to have", () => {
  const at = NOW - 30, words = (list, more = {}, macs = []) => { const got = jobs({ server: { at, failed: false, list, ...more }, macs }, NOW); return [got.line, got.head, got.parts.at(-1)?.fold]; };
  assert.deepEqual(words([job("a"), job("k", { group: "keep", status: "new", last: null })]), ["1 fine, 1 not run yet", "2 jobs · 1 went well · 1 not run yet", "1 job, 1 not run yet"]);
  assert.deepEqual(words([job("a"), job("k", { group: "keep", status: "off" })]), ["1 fine, 1 paused", "2 jobs · all went well · 1 paused", "1 job, 1 paused"]);
  assert.deepEqual(words([job("a")], { failed: true }), ["Hermes away", "1 job · Hermes away", "1 job, all fine"]);
  assert.deepEqual(words([], { at: null }).slice(0, 2), ["reading…", "0 jobs · reading…"]);
  const slept = [{ ...mac[0], at: NOW - 7200 }];
  assert.deepEqual(words([job("a")], {}, slept), ["3 fine, the Mac is away", "3 jobs · the Mac is away", "2 jobs, all fine"]); // its part says as of when
  assert.equal(jobs({ server: { at, list: [] }, macs: slept }, NOW).bad, false); // A closed Mac is no trouble
});

test("two Macs have the same jobs, and each shows", () => {
  const rows = jobs({ server: null, macs: [mac[0], { ...mac[0], machine: "other" }] }, NOW).parts[0].rows;
  assert.equal(new Set(rows.map((r) => r.id)).size, 4);
  assert.deepEqual(rows.map((r) => r.name), ["mac-check · mac", "mac-sync · mac", "mac-check · other", "mac-sync · other"]);
});

test("the phone gets no time of a reading that is fresh", () => {
  assert.equal(jobs({ server: { at: null, read: true, failed: false, list: [job("a")] }, macs: [{ ...mac[0], at: null }] }, NOW).line, "3, all fine");
});

test("a job that keeps no time isn't said to have never run", () => {
  assert.equal(jobRan(job("a", { last: null }), NOW), "");
  assert.equal(jobRan(job("a", { last: null, status: "new" }), NOW), "not run yet");
  assert.equal(Object.fromEntries(jobFacts(job("a", { last: null }), NOW))["Last run"], "went well");
});

test("when it runs, in words", () => {
  assert.deepEqual(["0 8 * * *", "15 7,12,17 * * *", "*/2 * * * *", "*/1 * * * *", "1 * * * *", "0 18 * * 0", "0 9 * * 1", "0 10 2 * *", "once at 2030-03-23 17:20", "*/90 * * * *"].map(jobWhen),
    ["every day 8:00", "every day 7:15, 12:15, 17:15", "every 2 minutes", "every minute", "every hour", "Sundays 18:00", "Mondays 9:00", "monthly on the 2nd, 10:00", "once at 2030-03-23 17:20", "every 90 minutes"]);
});

test("when it last ran, in words", () => {
  assert.deepEqual([NOW - 30, NOW - 300, NOW - 3600 * 3, NOW - 86400, NOW - 86400 * 9, null].map((t) => jobLast(t, NOW)),
    ["just now", "5 minutes ago", "today 9:00", "yesterday 12:00", "Apr 1", "not run yet"]);
});

test("what a job says of itself", () => {
  const facts = Object.fromEntries(jobFacts(job("a", { ai: true, cost: { run: 0.0004, month: 0.012 } }), NOW));
  assert.deepEqual(facts, { "What for": "w", Runs: "every day 8:00", "Last run": "today 8:00, went well", Result: "r", AI: "about under 1¢ a run, 1¢ a month" });
  assert.equal(Object.fromEntries(jobFacts(job("a", { ai: true }), NOW)).AI, "uses AI, not measured");
  assert.equal(Object.fromEntries(jobFacts(job("a"), NOW)).AI, "none");
  assert.equal(Object.fromEntries(jobFacts(job("a", { status: "failed", error: "no answer" }), NOW))["Last run"], "today 8:00, failed: no answer");
  assert.equal(Object.fromEntries(jobFacts(job("a", { ai: true, cost: { run: 0.76, month: 4.6 } }), NOW)).AI, "about 76¢ a run, $4.60 a month");
});

test("a paused job stands under Paused, whatever its group, and only its own buttons show", () => {
  const list = [job("a", { press: ["run", "pause"] }), job("k", { group: "keep", status: "off", press: ["resume"] }), job("n")];
  const got = jobs({ server: { at: NOW, list }, macs: [] }, NOW);
  assert.deepEqual(shape(got), [["Tell you something", ["a", "n"], false], ["Paused", ["k"], false]]);
  assert.deepEqual(got.parts.flatMap((p) => p.rows.map(jobButtons)), [[["run", "Run now"], ["pause", "Pause"]], [], [["resume", "Turn on again"]]]);
});

test("with Hermes away there is nothing to press: what shows is from before", () => {
  const got = jobs({ server: { at: NOW - 3600, failed: true, list: [job("a", { press: ["run"] })] }, macs: [] }, NOW);
  assert.deepEqual(got.parts[0].rows.map(jobButtons), [[]]);
});

test("the list as `gi` hands it over is read, and Run now is only on the named job: shape gi-jobs", () => {
  const got = jobs(JSON.parse(readFileSync(new URL("../shapes/gi-jobs.json", import.meta.url), "utf8")), 2000);
  const rows = got.parts.flatMap((p) => p.rows), own = rows.filter((r) => r.group === "mac");
  assert.deepEqual(Object.fromEntries(own.map((r) => [r.id, jobButtons(r)])), { "mac-check": [], "mac-com.example.weekly-summary": [["run", "Run now"]], "mac-com.example.gone": [] });
  assert.equal(got.line, "2 failed");
  for (const r of rows) assert.ok(jobFacts(r, 2000).every(([, said]) => typeof said === "string"), r.id);
});
