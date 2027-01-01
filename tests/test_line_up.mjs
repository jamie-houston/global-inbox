// The words of the desk's line-up in Queue, as the Mac and the phone draw them. Made-up data only.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import "../core/view.js";

const ROOT = fileURLToPath(new URL("..", import.meta.url));

test("the words of the line-up", () => {
  const r = globalThis.viewRules, now = 1_800_000_000_000, at = now / 1000;
  const works = { status: "works", title: "A", time: { due: at + 600, after: 15, mins: 50 } };
  const late = { ...works, title: "L", time: { ...works.time, due: at - 3600, now: { role: "build", since: at - 7200, usual: 28, long: 40 } } };
  const slow = r.runThings([{ kind: "tests", for: [], since: at - 3600, usual: 14 }], now);
  const desk = { status: "stopped", title: "B", after: "A", time: { mins: 29 } };
  const runs = r.runThings([{ kind: "tests", for: ["A", "B"], since: at - 300, usual: 14 }, { kind: "waits", for: [], since: null, usual: 15 }, { kind: "queued", for: ["C"], since: null, usual: 14 }], now);
  const got = { head: r.queueHead([works, desk, ...runs], now), quiet: r.queueHead([{ status: "planned", title: "C", rank: 1, time: { mins: 58 } }], now),
    late1: r.queueHead([late, works, desk], now), late2: r.queueHead([late, ...slow, desk, { status: "stopped", title: "C" }], now),
    works: r.queueWords(works, now).side, desk: r.queueWords(desk, now), runs: runs.map((x) => [x.status, x.title, x.run.sub, x.run.side]),
    late: r.runThings([{ kind: "tests", for: [], since: at - 3600, usual: 14 }], now)[0].run.side };
  assert.deepEqual(got.head, ["2 things run now", "The first is likely ready in about 10 min. Then 1 more for the desk, about 30 min of work."]);
  assert.deepEqual(got.quiet, ["Nothing runs now", "First is C, about 1 hour of work."]);
  assert.deepEqual([got.works, got.desk.side, got.desk.sub], ["about 25 min", "about 30 min", "after A"]);
  assert.deepEqual(got.runs, [["works", "Tests of everything", "for A and B · 5 min so far, usually 14", "about 10 min"], ["stopped", "Waits to go live", "", ""], ["stopped", "Tests of everything", "for C · waits for its turn", "about 15 min"]]);
  assert.deepEqual(got.late1, ["2 things run now, one takes longer than usual", "The first is likely ready in about 25 min. Then 1 more for the desk, about 30 min of work."]);
  assert.deepEqual(got.late2, ["2 things run now, 2 take longer than usual", "Then 2 more for the desk, about 30 min of work for 1 of them."]);
  assert.deepEqual(got.late, "longer than usual");
});

// --- the jobs in the line-up (an earlier story) ---

const NOW = new Date(2030, 2, 10, 22, 5).getTime(), AT = NOW / 1000; // a Sunday, 22:05
const day = (d, h, m) => new Date(2030, 2, d, h, m).getTime() / 1000;
const job = (id, more = {}) => ({ id, name: id, group: "do", status: "ok", when: "30 0 * * *", press: ["run"], next: null, last: null, before: [], ...more });
const got = (list, more = {}) => ({ server: { at: AT, failed: false, list, ...more }, macs: [] });

test("a job is in Working now when you pressed it, or when it has run for more than a minute", () => {
  const r = globalThis.viewRules;
  const list = [job("pressed", { running: true, since: AT - 20, by: "you", usual: 30 }),
    job("quick", { running: true, since: AT - 20, by: "clock" }),
    job("hangs", { running: true, since: AT - 900, by: "clock", usual: 120, when: "*/2 * * * *" }),
    job("a-bit-over", { running: true, since: AT - 130, by: "clock", usual: 120 }), // half of all runs are over the middle one
    job("by-hand", { running: true, since: AT - 20, by: "hand", next: day(11, 6, 30) }),
    job("died", { ended: AT - 300, how: "stopped", by: "you" }), // when it was found, not when it stopped
    job("new", { running: true, since: AT - 90, by: "clock" }),
    job("ended", { ended: AT - 300, how: "failed", by: "you" }),
    job("long-ago", { ended: AT - 700, how: "ok", by: "you" }),
    job("by-itself", { ended: AT - 60, how: "ok", by: "clock" })];
  const rows = r.jobThings(got(list), NOW);
  assert.deepEqual(rows.map((x) => [x.job, x.status, x.title, x.run.sub, x.run.side, x.run.long]), [
    ["pressed", "works", "⟳ pressed", "a job, you pressed Run now · 20 sec so far, usually a minute or less", "", false],
    ["hangs", "works", "⟳ hangs", "a job · 15 min so far, usually about 2 min", "longer than usual", true],
    ["a-bit-over", "works", "⟳ a-bit-over", "a job · 2 min so far, usually about 2 min", "", false],
    ["by-hand", "works", "⟳ by-hand", "a job, started by hand · 20 sec so far", "", false],
    ["died", "works", "⟳ died", "a job you pressed · it stopped before it was done", "", false],
    ["new", "works", "⟳ new", "a job · 1 min so far", "", false],
    ["ended", "works", "⟳ ended", "a job you pressed · it failed, 5 min ago", "", false]]);
  assert.deepEqual(r.queueHead(rows, NOW), ["5 things run now, one takes longer than usual", ""]); // the ended one doesn't run, and a job is given no ready time
  const of = (id) => rows.find((x) => x.job === id), stays = "It stays here 10 minutes after it ends, with how it went.";
  assert.deepEqual([of("pressed").facts, of("pressed").note], [[["Started by", "you, 22:04"]], stays]);
  assert.deepEqual([of("by-hand").facts, of("by-hand").note], [[["Started by", "hand, 22:04"], ["Next by itself", "tomorrow 6:30"]], stays]);
  assert.deepEqual([of("hangs").facts, of("hangs").note], [[["Started by", "the clock, 21:50"]], ""]);
});

test("the Mac's own running job has no time, and one that runs often isn't shown", () => {
  const r = globalThis.viewRules, mac = (more) => ({ server: null, macs: [{ machine: "mac", at: AT, list: [job("mac-a", { group: "mac", running: true, ...more })] }] });
  assert.deepEqual(r.jobThings(mac({}), NOW).map((x) => x.run.sub), ["a job"]);
  assert.deepEqual(r.jobThings(mac({ when: "*/1 * * * *" }), NOW), []);
  assert.deepEqual(r.jobThings(mac({ when: "*/1440 * * * *" }), NOW).length, 1);
});

test("nothing counts on as running once Hermes or the Mac is away", () => {
  const r = globalThis.viewRules, going = job("a", { running: true, since: AT - 900, by: "you" });
  assert.deepEqual(r.jobThings(got([going], { failed: true, at: AT - 3600 }), NOW), []);
  assert.deepEqual(r.jobThings({ server: null, macs: [{ machine: "mac", at: AT - 3600, list: [going] }] }, NOW), []);
  assert.match(r.byClock(got([going], { failed: true, at: AT - 3600 }), [], NOW).age, /^Hermes can't be reached\. This is from /);
  // a screen that slept, or a reading that failed on this side: nobody said so, but it is old
  assert.deepEqual(r.jobThings(got([going], { at: AT - 3600 }), NOW), []);
  const old = r.byClock(got([going, job("beat", { when: "*/5 * * * *" }), job("went", { next: AT - 1800 })], { at: AT - 3600 }), [], NOW);
  assert.deepEqual([old.age, old.small, old.n], ["Hermes's jobs are as of today 21:05.", "1 small job runs every hour or more often.", 0]);
  assert.equal(r.jobThings(got([going], { at: AT - 120 }), NOW).length, 1);
});

test("by the clock: what runs less often than hourly until tomorrow evening, the rest in one line, and the desk's checks", () => {
  const r = globalThis.viewRules;
  const list = [job("Order", { next: day(11, 0, 30), usual: 20 }), job("Sweep", { next: day(11, 6, 0), usual: 300, status: "failed", when: "0 6 * * *" }),
    job("Weekly", { next: day(12, 7, 0), when: "0 7 * * 2" }), job("Off", { next: day(11, 1, 0), status: "off" }), job("Fresh", { next: day(11, 2, 0) }),
    job("beat", { next: day(10, 22, 10), when: "*/5 * * * *" }), job("hourly", { next: day(10, 23, 1), when: "1 * * * *" })];
  const clock = r.byClock(got(list), [[day(12, 12, 0), 3], [day(11, 12, 0), 1]], NOW);
  assert.deepEqual([clock.next, clock.n], ["0:30", 3]);
  assert.deepEqual(clock.rows.map((x) => [x.job, x.time, x.name, x.usual]), [["Order", "0:30", "Order", "a minute or less"], ["Fresh", "2:00", "Fresh", ""], ["Sweep", "6:00", "Sweep", "failed last time · about 5 min"]]);
  assert.deepEqual(clock.checks, "The desk checks: 1 thing on Monday, 3 on Tuesday");
  assert.deepEqual([clock.small, clock.tail, clock.first], ["2 small jobs run every hour or more often: all well.", "one isn't well", "Order, 0:30"]);
  const bad = r.byClock(got([job("beat", { when: "*/5 * * * *", status: "failed" }), job("ok", { when: "every 30m" })]), [], NOW);
  assert.deepEqual([bad.small, bad.tail, bad.n], ["1 of 2 small jobs isn't well: beat.", "one isn't well", 0]);
  assert.equal(r.byClock(got([]), [], NOW), null);
  assert.equal(r.byClock(null, [], NOW), null);
});

test("by the clock says what is wrong in its own words, where tomorrow begins, and nothing of days that are over", () => {
  const r = globalThis.viewRules, morning = new Date(2030, 2, 10, 9, 0).getTime(), at = morning / 1000;
  const c = r.byClock({ server: { at, failed: false, list: [job("Late", { next: day(10, 8, 0), status: "behind" }), job("Mute", { next: day(10, 12, 15), status: "undelivered" }), job("Goes", { next: day(10, 8, 58), running: true, since: at - 30 }),
    job("Order", { next: day(11, 0, 30) }), job("Sweep", { next: day(11, 6, 0) }), job("odd", { when: "1-59/2 * * * *" }), job("hour", { when: "every 1h" }), job("fresh", { when: "*/5 * * * *", status: "new" })] }, macs: [] },
    [[day(9, 12, 0), 4], [day(10, 12, 0), 2]], morning);
  assert.deepEqual(c.rows.map((x) => [x.time, x.name, x.usual, x.day ?? ""]), [["8:00", "Late", "behind schedule", ""], ["8:58", "Goes", "runs now", ""], ["12:15", "Mute", "couldn't deliver last time", ""], ["0:30", "Order", "", "Tomorrow"], ["6:00", "Sweep", "", ""]]);
  assert.deepEqual([c.next, c.first, c.tail], ["12:15", "Mute, 12:15", "2 aren't well"]);
  assert.deepEqual([c.small, c.checks], ["3 small jobs run every hour or more often: 1 not run yet.", "The desk checks: 2 things on Sunday"]);
});

test("when nothing runs, the top line says what is next by the clock too", () => {
  const r = globalThis.viewRules;
  assert.deepEqual(r.queueHead([{ status: "planned", title: "C", rank: 1, time: { mins: 58 } }], NOW, "Order, 0:30"),
    ["Nothing runs now", "First is C, about 1 hour of work. By the clock: Order, 0:30."]);
  assert.deepEqual(r.queueHead([], NOW, "Order, 0:30"), ["Nothing runs now", "By the clock: Order, 0:30."]);
});

test("a time reads the same as the one core/pace.py writes", () => {
  const minutes = [3, 47, 49, 50, 74, 75, 105, 569, 570, 900];
  const theirs = execFileSync("python3", ["-c", "import json, sys; sys.path.insert(0, sys.argv[1]); from core import pace; print(json.dumps([pace.duration(m) for m in json.loads(sys.argv[2])]))", ROOT, JSON.stringify(minutes)], { encoding: "utf8" });
  assert.deepEqual(minutes.map(globalThis.viewRules.duration), JSON.parse(theirs));
});
