// The phone's page sends only what changed (global-inbox batch item 41), from the phone's side: what `core/delta.py` replies is put
// together by `core/delta.js`. On made-up data. The server's side alone is in test_delta.py.
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createContext, runInContext } from "node:vm";

const root = new URL("..", import.meta.url).pathname;
const context = createContext({});
const rules = runInContext(`${readFileSync(`${root}core/delta.js`, "utf8")}\ndeltaRules`, context);
const plain = (x) => JSON.parse(JSON.stringify(x)); // made in the other context, so compared as words

/** The replies of one server to a phone that asks after each of these pages. */
const served = (pages) => JSON.parse(execFileSync("python3", ["-c", `
import json, sys
sys.path.insert(0, sys.argv[1])
from core import delta
sent, have, out = delta.Sent(), None, []
for page in json.load(sys.stdin):
    code, body, headers = sent.reply("/waiting", page, have)
    out.append({"code": code, "body": body.decode(), "headers": headers})
    have = headers["X-Gi-Tag"]
print(json.dumps(out))`, root], { input: JSON.stringify(pages), encoding: "utf8" }));

/** What a phone that gets these replies in turn shows, and which picture it said it had each time. */
async function phone(replies) {
  const said = [], pages = [], left = [...replies];
  const read = rules.reader(async (url, o) => {
    said.push(o.headers["X-Gi-Have"] ?? null);
    const r = left.shift();
    return { status: r.code, ok: r.code < 300, headers: { get: (n) => r.headers[n] ?? null }, json: async () => JSON.parse(r.body) };
  });
  while (left.length) pages.push(plain(await read("/waiting").catch(() => "failed")));
  return { said, pages };
}

const page = (n = 200) => ({
  cards: Array.from({ length: n }, (_, i) => ({ id: `c${i}`, text: `Made-up question ${i}?`, private: false })),
  projects: [{ project: "garden", topics: Array.from({ length: n }, (_, i) => ({ id: `t${i}`, line: `made-up topic ${i}`, talk: [] })) }],
  machines: [{ name: "mac", at: "2026-01-01T10:00:00" }], views: null,
});

test("nothing is sent when nothing changed", async () => {
  const replies = served([page(), page()]);
  assert.deepEqual([replies[1].code, replies[1].body], [204, ""]);
  assert.deepEqual((await phone(replies)).pages[1], page());
});

test("little is sent when little changed, and the phone has the new page", async () => {
  const next = page();
  next.machines[0].at = "2026-01-01T10:00:20";
  next.projects[0].topics[7].line = "made-up topic 7, further";
  next.projects[0].topics.unshift({ id: "new", line: "a new one", talk: [] });
  next.cards.splice(3, 1);
  next.cards.unshift(next.cards.pop());
  next.views = [{ name: "made-up" }];
  next.extra = 1;
  const later = plain(next);
  delete later.extra;
  later.projects = [];
  const replies = served([page(), next, later]);
  assert.deepEqual((await phone(replies)).pages.slice(1), [next, later]);
  assert.ok(replies[1].body.length < replies[0].body.length / 10, `${replies[1].body.length}`);
});

test("words that turned private are gone from the phone's page", async () => {
  const next = page();
  next.cards[5] = { id: "c5", private: true };
  const got = (await phone(served([page(), next]))).pages[1];
  assert.doesNotMatch(JSON.stringify(got), /Made-up question 5\?/);
  assert.deepEqual(got, next);
});

test("a reply that doesn't fit what the phone has isn't shown", async () => {
  const replies = [{ code: 200, body: '{"a": 1}', headers: { "X-Gi-Tag": "one" } },
    { code: 200, body: '{"d": {}}', headers: { "X-Gi-Tag": "three", "X-Gi-Base": "two" } },
    { code: 200, body: '{"a": 3}', headers: {} }]; // An older server: all of it, no tag
  assert.deepEqual(await phone(replies), { said: [null, "one", null], pages: [{ a: 1 }, "failed", { a: 3 }] });
});

test("only our server's word for this very picture counts as nothing changed", async () => {
  const one = { code: 200, body: '{"a": 1}', headers: { "X-Gi-Tag": "one" } };
  const got = await phone([one, { code: 204, body: "", headers: {} }, { code: 204, body: "", headers: { "X-Gi-Tag": "two" } }, { code: 204, body: "", headers: { "X-Gi-Tag": "one" } }]);
  assert.deepEqual(got.pages, [{ a: 1 }, "failed", "failed", { a: 1 }]);
});
