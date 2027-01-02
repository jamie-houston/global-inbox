// The rules of the list of jobs, one file for the Mac and the phone: core/view.js. Made-up jobs only.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

await import("../core/view.js");
const { jobStarts, jobDraft, jobPick, jobSet, jobAddTime, jobDropTime, jobEditor, jobSend, jobs, jobWhen, jobLast, jobRan, jobFacts, jobButtons, jobSure } = globalThis.viewRules;

const NOW = new Date(2030, 3, 10, 12, 0).getTime() / 1000;
const job = (id, more = {}) => ({ id, name: id, group: "tell", what: "w", result: "r", link: "", when: "0 8 * * *", last: NOW - 3600 * 4, status: "ok", error: "", ai: false, cost: null, ...more });
const server = { at: NOW - 30, list: [job("well"), job("broke", { group: "keep", status: "failed", error: "no answer" }), job("lost", { status: "undelivered", error: "gone" }),
  job("late", { group: "do", status: "behind" }), job("stopped", { status: "off" }), job("fresh", { group: "do", status: "new", last: null })] };
const mac = [{ machine: "mac", at: NOW - 60, list: [job("mac-check", { group: "mac" }), job("mac-sync", { group: "mac" })] }];
const shape = (got) => got.parts.map((p) => [p.name, p.rows.map((r) => r.id), p.folded]);

test("what failed stands on top, then by group; what keeps things running is folded", () => {
  const got = jobs({ server, macs: mac }, NOW);
  assert.deepEqual(shape(got), [["Failed", ["broke", "lost", "late"], false], ["Tell you something", ["well"], false],
    ["Do something for you", ["fresh"], false], ["Off", ["stopped"], false], ["On the Mac", ["mac-check", "mac-sync"], true]]);
  assert.equal(got.line, "3 failed");
  assert.equal(got.bad, true);
  assert.equal(got.head, "8 jobs · 3 failed · 1 off · 1 not run yet");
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
  assert.deepEqual(words([job("a"), job("k", { group: "keep", status: "off" })]), ["1 fine, 1 off", "2 jobs · all went well · 1 off", "1 job, 1 off"]);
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

test("a job that is off stands under Off, whatever its group, and only its own buttons show", () => {
  const list = [job("a", { press: ["run", "pause"] }), job("k", { group: "keep", status: "off", press: ["resume"] }), job("n")];
  const got = jobs({ server: { at: NOW, list }, macs: [] }, NOW);
  assert.deepEqual(shape(got), [["Tell you something", ["a", "n"], false], ["Off", ["k"], false]]);
  // off and on are in "What starts it", not among them
  assert.deepEqual(got.parts.flatMap((p) => p.rows.map(jobButtons)), [[["run", "Run now"]], [], []]);
  assert.deepEqual(got.parts.flatMap((p) => p.rows.map((j) => jobStarts(j)?.press)), [["pause", "Turn off"], undefined, ["resume", "Turn on"]]);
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

// Run now on a review the front desk starts
const desk = (id, more = {}) => job(id, { group: "review", press: [], ai: true, ...more });
const looked = (more = {}, at = NOW - 60) => [{ machine: "mac", at, list: [{ id: "speed-look", group: "look", next: null, ...more }] }];
const reviewed = (data) => Object.fromEntries(jobs({ server: { at: NOW, list: [desk("speed-look"), desk("monthly-review"), desk("gmail-audit")] }, macs: [], ...data }, NOW)
  .parts.flatMap((p) => p.rows).map((r) => [r.id, r]));

test("the weekly look has Run now and Turn off, or Turn on while it is off", () => {
  const get = (more) => Object.fromEntries(jobs({ server: { at: NOW, list: [desk("stale-look")] }, macs: looked(more).map((m) => ({ ...m, list: m.list.map((j) => ({ ...j, id: "stale-look" })) })) }, NOW)
    .parts.flatMap((p) => p.rows).map((r) => [r.id, r]))["stale-look"];
  assert.deepEqual(jobButtons(get({})), [["review", "Run now · $3 at most"], ["review-off", "Turn off"]]);
  const off = get({ off: true, next: NOW + 60 });
  assert.deepEqual(jobButtons(off), [["review", "Run now · $3 at most"], ["review-on", "Turn on"]]);
  assert.equal(off.doing, "Turned off: it doesn't start by itself.");
  assert.equal(off.next, undefined);
  assert.equal(jobSure(off, "review-on"), undefined);
});

test("the speed look and the monthly review have their buttons with the price, and ask once more", () => {
  const got = reviewed({});
  assert.deepEqual(jobButtons(got["speed-look"]), [["review", "Run now · $5 at most"]]);
  assert.deepEqual(jobButtons(got["monthly-review"]), [["review", "Run now · $4 to $9"], ["review-tonight", "Run tonight"]]);
  assert.deepEqual(jobButtons(got["gmail-audit"]), []);
  assert.deepEqual(jobSure(got["speed-look"], "review"), { ask: "", yes: "Yes, run it · it uses your plan, $5 at most", no: "No" });
  assert.equal(jobSure(got["monthly-review"], "review-tonight").yes, "Yes, tonight · it uses your plan, $10 at most");
  assert.equal(Object.fromEntries(jobFacts(got["speed-look"], NOW)).Costs, "not measured yet, $5 at most");
  assert.equal(Object.fromEntries(jobFacts(got["monthly-review"], NOW)).Costs, "$4 to $9 a run, $10 at most");
  assert.equal(Object.fromEntries(jobFacts({ ...got["speed-look"], price: "$1.80 the first time" }, NOW)).Costs, "$1.80 the first time");
});

test("a run of a dollar or more asks, a cheap one says its price on the button", () => {
  const cheap = job("weekly-checkin", { group: "review", press: ["run"], ai: true, cost: { run: 0.03, month: 0.12 } });
  assert.deepEqual(jobButtons(cheap), [["run", "Run now · about 3¢"]]);
  assert.equal(jobSure(cheap, "run"), undefined);
  assert.equal(jobSure(job("a", { press: ["pause"] }), "pause").yes, "Yes, turn it off");
});

test("sent, runs since, planned: said on the row, and nothing to press meanwhile", () => {
  for (const [state, words] of [[{ desk: "sent" }, "Sent to the front desk"], [{ desk: "runs", since: NOW - 600 }, "Runs since 11:50"], [{ desk: "tonight" }, "Planned for tonight"]]) {
    const row = reviewed({ macs: looked(state) })["speed-look"];
    assert.deepEqual([row.doing, jobButtons(row)], [words, []]);
  }
  assert.equal(reviewed({ macs: looked({ desk: "runs", since: NOW - 86400 }) })["speed-look"].doing, "Runs since Tuesday, Apr 9 12:00");
});

test("a Mac that is away isn't said to be running it", () => {
  const row = reviewed({ macs: looked({ desk: "runs", since: NOW - 9000 }, NOW - 7200) })["speed-look"];
  assert.equal(row.doing, undefined);
  assert.equal(jobButtons(row).length, 1);
});

test("a press on the phone waits for the Mac and says so, and one that wasn't taken says why", () => {
  const asked = (state, macs = looked()) => reviewed({ asked: { "speed-look": state }, macs })["speed-look"];
  assert.equal(asked({ state: "waiting" }).doing, "Saved. The Mac takes it within a minute.");
  assert.equal(asked({ state: "waiting" }, looked({}, NOW - 7200)).doing, "Waits for the Mac. It is sent when the Mac wakes.");
  assert.deepEqual(jobButtons(asked({ state: "waiting" })), []);
  assert.equal(asked({ state: "unused", why: "ran" }).doing, "Not sent: it was started meanwhile.");
  assert.equal(asked({ state: "unused", why: "busy" }).doing, "Not sent: it runs or is sent already.");
  for (const why of ["failed", "moved", undefined]) assert.equal(asked({ state: "unused", why }).doing, "Not sent: the Mac couldn't take it. Press again.");
  assert.equal(jobButtons(asked({ state: "unused", why: "busy" })).length, 1);
  assert.equal(reviewed({ asked: { "speed-look": { state: "waiting" } }, macs: looked({ desk: "runs", since: NOW - 60 }) })["speed-look"].doing, "Runs since 11:59");
});

test("the day of a dated look still goes onto its job", () => {
  assert.equal(reviewed({ macs: looked({ next: NOW + 86400, desk: "sent" }) })["speed-look"].next, NOW + 86400);
});

const how = { kinds: ["min", "hour", "day", "days5", "week"], mins: [10, 30], now: { kind: "day", hours: [8], minute: 0 }, usual: { kind: "day", hours: [8], minute: 0 }, usual_line: "0 8 * * *" };
const timed = (more = {}) => job("t", { press: ["run", "pause", "often"], often: how, ...more });

test("what starts it: the clock, Change, off, and back to how it came only where it differs", () => {
  assert.deepEqual(jobStarts(timed()), { clock: "The clock: every day 8:00", change: true, back: null, state: "It is on", press: ["pause", "Turn off"], why: "" });
  const moved = jobStarts(timed({ when: "0 9 * * 1-5", often: { ...how, now: { kind: "days5", hours: [9], minute: 0 } } }));
  assert.equal(moved.clock, "The clock: weekdays 9:00");
  assert.deepEqual(moved.back, { words: "Back to how it came: every day 8:00", send: ["often", how.usual], sure: null });
  assert.equal(jobStarts(timed({ when: "7 */3 * * *", often: { ...how, now: null } })).clock.endsWith("(as it is now)"), true);
  assert.equal(jobStarts(job("n")), null);
});

test("a kind keeps the times the job has, and times are added, changed and taken away", () => {
  const j = timed();
  assert.deepEqual(jobDraft(j), how.now);
  assert.deepEqual(jobPick(j, jobDraft(j), "week"), { kind: "week", day: 1, hours: [8], minute: 0 });
  assert.deepEqual(jobPick(j, jobDraft(j), "min"), { kind: "min", every: 10 });
  const two = jobAddTime(jobDraft(j));
  assert.deepEqual(two.hours, [8, 9]);
  assert.deepEqual(jobSet(two, "hours", 7, 1).hours, [7, 8]);
  assert.deepEqual(jobDropTime(two, 0).hours, [9]);
});

test("Save is only there for a change, and asks again from $5 more a month", () => {
  const j = timed({ ai: true, asks: "each run", cost: { run: 0.5, month: 15 } });
  assert.equal(jobEditor(j, jobDraft(j)).save, null);
  const dear = jobAddTime(jobDraft(j)), first = jobEditor(j, dear);
  assert.deepEqual([first.price, first.save, first.ask], ["About 50¢ a run: $30.00 a month, now $15.00.", "Save", true]);
  assert.equal(jobEditor(j, dear, true).save, "Yes, $15.00 a month more");
  const off = jobEditor(timed({ ai: true, asks: "each run", cost: { run: 0.1, month: 3 }, status: "off" }), dear);
  assert.deepEqual([off.price, off.ask], ["About 10¢ a run: $6.00 a month.", true]);
  assert.deepEqual([jobEditor(timed(), dear).price, jobEditor(timed(), dear).ask], ["Free: it uses no AI.", false]);
  assert.deepEqual(jobSend(j, dear), ["often", dear]);
});

test("the Mac's own version job picks a kind only, and its word is what is sent", () => {
  const j = job("mac-gi-news", { press: ["run", "pause", "day", "week", "often"], often: { kinds: ["hour", "day", "week"], mins: [], now: { kind: "hour" }, usual: { kind: "hour" }, usual_line: "0 * * * *", word: true } });
  const ed = jobEditor(j, { kind: "day" });
  assert.deepEqual([ed.picks, ed.add, ed.save, jobSend(j, { kind: "day" })], [[], false, "Save", ["day"]]);
  assert.deepEqual(jobButtons(j), [["run", "Run now"]]);
});

test("a Mac's own job pressed on the phone says it was sent, and an on or off that waits can be taken back", () => {
  const week = (hour) => ({ kind: "week", day: 0, hours: [hour], minute: 0 });
  const row = job("mac-x", { group: "mac", when: "0 3 * * 0", press: ["pause", "often"], often: { kinds: ["week"], mins: [], now: week(3), usual: week(3), usual_line: "0 3 * * 0" } });
  const of = (state, at = NOW - 60, macs = [{ machine: "mac", at, list: [row] }]) =>
    jobs({ server: null, macs, ...(state && { asked: { "mac:mac-x": state } }) }, NOW).parts.flatMap((p) => p.rows);
  const got = of({ state: "waiting", on: "pause" })[0];
  assert.deepEqual([got.doing, got.press], ["Sent. The Mac takes it within a minute.", ["resume", "often"]]);
  assert.equal(jobStarts(got).state, "To be turned off");
  assert.equal(of({ state: "waiting", on: "pause" }, NOW - 7200)[0].doing, "Waits for the Mac. It is saved there when the Mac wakes.");
  assert.equal(of({ state: "waiting", on: "pause" }, 0, [{ machine: "mac", at: NOW, list: [{ ...row, running: true }] }])[0].doing, "Sent. It is running now, so the Mac does it after this run.");
  assert.deepEqual(of({ state: "waiting", often: week(5) })[0].often.now, week(5));
  assert.equal(of({ state: "unused", why: "changed" })[0].doing, "Not saved: it was changed meanwhile.");
  assert.equal(of({ state: "unused", why: "running" })[0].doing, "Not saved: it is running now.");
  assert.equal(of(null)[0].doing, undefined);
  const two = of({ state: "waiting", on: "pause" }, 0, [{ machine: "mac", at: NOW, list: [row] }, { machine: "other", at: NOW, list: [row] }]);
  assert.deepEqual(two.map((j) => [j.id, !!j.doing]), [["mac:mac-x", true], ["other:mac-x", false]]);
});
