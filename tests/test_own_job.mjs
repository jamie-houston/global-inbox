// Share a job of your own, pressed through on fake modules: Share, the words it asks for first, where to, and the press that sends what was shown.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

const PAGE = "+share/my.weekly";
const row = { id: "mac-my.weekly", name: "Weekly count", group: "mac", what: "Counts.", result: "A line", link: "", when: "Mon 8:30", last: null, status: "ok", error: "", ai: false, cost: null, press: [], mine: "my.weekly" };
const got = (more) => ({ ok: true, id: "my.weekly", name: "Weekly count", words: true, places: [{ place: "team", who: "only who was let in" }, { place: "all", who: "everyone" }], to: "", files: {}, stops: [], shown: "", ...more });

async function page(says) {
  const ran = [];
  globalThis.fetch = async () => { throw new Error("no server"); };
  const p = await open(async (_cmd, args) => {
    if (args[0] !== "shared") return { code: 1, stdout: "", stderr: "made up" };
    ran.push(args.slice(1, -1));
    assert.equal(args.at(-1), "--json");
    return { code: 0, stdout: JSON.stringify(says(args[1], args)), stderr: "" };
  }, "jobs");
  await p.settle();
  const { jobs } = p.view;
  jobs.got = { server: null, shared: true, macs: [{ machine: "mac", at: Date.now() / 1000, list: [row] }] };
  const draw = () => { const box = globalThis.fake.el(); jobs.one(box, PAGE); return box; };
  const all = (node) => (typeof node === "string" ? [node] : (node?.kids ?? []).flatMap(all));
  const find = (id, node = draw()) => (node?.id_ === id ? node : (node?.kids ?? []).map((k) => typeof k === "object" && find(id, k)).find(Boolean));
  const settle = async () => { await p.settle(); jobs.shared.ensure(PAGE, p.cx); await p.settle(); };
  jobs.shared.opened(PAGE, p.cx);
  await settle();
  return { p, jobs, ran, settle, find, text: () => all(draw()).join("\n"), press: async (id) => { const b = find(id); assert.ok(b?.click, id); b.click({ click_count: 1 }, p.cx); await settle(); } };
}

test("nothing can be sent before a place is picked, and the press sends exactly what was shown", async () => {
  const files = { "job.json": "{}\n", "count.py": "print(1)\n" };
  const t = await page((verb, args) => (verb === "send" ? { ok: true, said: "Sent to team as a pull request.", link: "https://example.com/pull/7" }
    : args.includes("--to") ? got({ files, to: "team", as: "sam · noreply@localhost", shown: "abc" }) : got({ files })));
  assert.match(t.text(), /Nothing has left this Mac\.[\s\S]*team · only who was let in[\s\S]*all · everyone[\s\S]*What goes: 2 files, nothing else[\s\S]*print\(1\)/);
  assert.equal(t.find("own-send"), undefined);
  await t.press("own-to-team");
  assert.deepEqual(t.ran.at(-1), ["mine", "my.weekly", "--to", "team"]);
  await t.press("own-send");
  assert.deepEqual(t.ran.find(([verb]) => verb === "send"), ["send", "my.weekly", "--to", "team", "--shown", "abc"]);
  assert.match(t.text(), /Sent to team as a pull request\./);
  assert.ok(t.find("own-open"));
  assert.equal(t.find("own-send"), undefined);
});

test("what stops it is named, and it can be mended but not sent", async () => {
  const t = await page((verb) => (verb === "copy" ? { ok: true, said: "A session opens." } : got({ files: { "a.py": "x\n" }, to: "team", stops: ["a.py, line 1: “Acme”, a word on your list"] })));
  assert.match(t.text(), /1 thing stops it:\na\.py, line 1: “Acme”/);
  assert.equal(t.find("own-send"), undefined);
  await t.press("own-copy");
  assert.ok(t.ran.some((a) => a.join(" ") === "copy my.weekly"));
  assert.match(t.text(), /A session opens\./);
});

test("with an empty list it asks for the two words first, and goes on once both are there", async () => {
  let words = false;
  const t = await page((verb) => (verb === "words" ? ((words = true), { ok: true, said: "On your list." }) : got({ words })));
  assert.match(t.text(), /Your employer's name[\s\S]*Your own name/);
  assert.doesNotMatch(t.text(), /Where to/);
  await t.press("own-words");
  assert.match(t.text(), /Fill in both\./);
  const box = (key) => t.p.view.inputs.get(`own:${key}`);
  assert.ok(box("employer"), "its boxes are made when the page is read");
  box("employer").set_value("Acme");
  box("name").set_value("-Sam");
  await t.press("own-words");
  assert.deepEqual(t.ran.find(([verb]) => verb === "words"), ["words", "--word=Acme", "--word=-Sam"]);
  assert.match(t.text(), /Where to[\s\S]*Make it with Claude|Make it with Claude/);
});
