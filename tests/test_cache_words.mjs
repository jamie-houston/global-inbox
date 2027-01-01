// What a session's line says of time, on both screens: how long it has worked or been idle, and what its cache has left. Made-up data only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import "../core/view.js";
import { sessionList, sessionView } from "../screens/task-list/lib.js";

const now = 1_900_000_000, ms = now * 1000;
const times = (e) => globalThis.viewRules.sessionTimes(e, ms);

test("how long it works or sits", () => {
  assert.deepEqual(times({ state: "works", since: now - 12 * 60 - 5 }), { long: "12 min", cache: "" });
  assert.deepEqual(times({ state: "idle", since: now - 3700 }), { long: "1 hour", cache: "" });
  assert.equal(times({ state: "idle", since: now - 5 * 3600 }).long, "5 hours");
  assert.equal(times({ state: "idle", since: now - 3 * 86400 }).long, "3 days");
  assert.equal(times({ state: "works", since: now - 20 }).long, ""); // the first minute
  assert.equal(times({ state: "waits", since: now - 900 }).long, "");
});

test("what the cache has left, of one that waits", () => {
  assert.equal(times({ state: "idle", cache: now + 200 }).cache, "cache: 3 min left");
  assert.equal(times({ state: "waits", cache: now + 3600 }).cache, "cache: 60 min left");
  assert.equal(times({ state: "idle", cache: now + 59 }).cache, "cache: under 1 min left");
  assert.equal(times({ state: "idle", cache: now }).cache, "cache cold");
  assert.equal(times({ state: "works", cache: now + 200 }).cache, "");
  assert.equal(times({ state: "idle" }).cache, "");
});

const sec = Math.floor(Date.now() / 1000);
const entry = (id, state, more) => ({ id, name: id, role: "impl", state, step: null, ...more });
const known = (id, state, more) => ({ id, name: id, role: "impl", state, project: "garden", private: false, at: [id], ...more });
const glance = (sessions, running) => ({ projects: [{ project: "garden", cards: [], topics: [{ name: "shed", title: "Shed", steps: [], sessions }], sessions: [] }], running });
const term = (address, state) => ({ address, state, name: address }); // as `liveAgents` gives them

test("the list of all sessions says it, and what Herdr says now wins", () => {
  const g = glance([entry("a", "idle", { since: sec - 725, cache: sec + 190 }), entry("b", "idle", { since: sec - 725, cache: sec + 190 })],
    [known("a", "idle", { since: sec - 725, cache: sec + 190 }), known("b", "idle", { since: sec - 725, cache: sec + 190 })]);
  const rows = new Map(sessionList(g, [term("a", "idle"), term("b", "works")]).groups.flatMap((x) => x.rows).map((r) => [r.id, r.words]));
  assert.equal(rows.get("a"), "idle, 12 min (impl) · cache: 3 min left");
  assert.equal(rows.get("b"), "working (impl)"); // it works since the glance was read: neither the idle time nor the cache
});

test("a project's page goes by the live state the glance found", () => {
  const g = glance([entry("a", "idle", { live: "works", since: sec - 725 })], []);
  assert.equal(sessionView(g, "a").words, "working (impl)");
});
