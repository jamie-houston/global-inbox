// Run now and Run tonight on a review the front desk starts, on the Mac's screen: asked once more, then `task-session`, not `gi`. Made-up words only.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { test } from "node:test";
import { open } from "./mail_harness.mjs";

globalThis.fetch = async () => { throw new Error("no server"); };

const job = { id: "monthly-review", name: "Monthly review", group: "review", what: "A made-up review.", result: "A note", link: "", when: "Sundays", last: null, status: "new", error: "", ai: true, cost: null, next: null, press: [], before: [] };
const GOT = { server: { at: Math.floor(Date.now() / 1000), failed: false, list: [job] }, macs: [] };

async function panel(answer) {
  const ran = [];
  const p = await open(async (cmd, args) => {
    if (args[0] === "jobs") return { code: 0, stdout: JSON.stringify(GOT), stderr: "" };
    if (args[0] === "review-run") { ran.push([cmd.split("/").pop(), ...args]); return answer; }
    return { code: 0, stdout: "", stderr: "" };
  }, "jobs");
  await p.settle();
  p.view.topics.open = "jobs:monthly-review";
  const click = async (id) => { p.click(id); await p.settle(); };
  return { p, ran, click };
}

for (const [button, when] of [["review", "now"], ["review-tonight", "tonight"]]) {
  test(`${button}: one yes, one press, and what task-session said stands under it`, async () => {
    const { p, ran, click } = await panel({ code: 0, stdout: "Sent to the front desk. It starts it and tells you.\n", stderr: "" });
    await click(`job-${button}-monthly-review`);
    assert.deepEqual(ran, []);
    await click("job-yes-monthly-review");
    assert.deepEqual(ran, [["task-session", "review-run", "monthly-review", when]]);
    assert.match(p.text(), /Sent to the front desk\. It starts it and tells you\./);
  });
}

test("what the press was answered with goes once the run was seen, and doesn't come back after it", async () => {
  const { p, click } = await panel({ code: 0, stdout: "Sent to the front desk. It starts it and tells you.\n", stderr: "" });
  await click("job-review-monthly-review");
  await click("job-yes-monthly-review");
  const mac = (more) => { GOT.macs = [{ machine: "mac", at: Math.floor(Date.now() / 1000), list: more ? [{ id: "monthly-review", group: "look", next: null, ...more }] : [] }]; };
  const jobs = p.view.jobs, look = async () => { jobs.read(p.cx ?? { spawn: (f) => f({ notify() {} }), notify() {} }, true); await p.settle(); return p.text(); };
  try {
    mac({ desk: "sent" });
    assert.match(await look(), /It starts it and tells you/);
    mac(); // the desk took it off without a start
    assert.doesNotMatch(await look(), /Sent to the front desk/);
    await click("job-review-monthly-review");
    await click("job-yes-monthly-review");
    mac({ desk: "runs", since: Math.floor(Date.now() / 1000) - 60 });
    assert.match(await look(), /Runs since/);
    mac();
    assert.doesNotMatch(await look(), /Sent to the front desk|Runs since/);
  } finally { GOT.macs = []; }
});

test("a refusal is shown in task-session's words", async () => {
  const { p, click } = await panel({ code: 1, stdout: "", stderr: "task-session: the monthly review runs or is sent already, so nothing was sent\n" });
  await click("job-review-monthly-review");
  await click("job-yes-monthly-review");
  assert.match(p.text(), /The monthly review runs or is sent already, so nothing was sent/);
  assert.doesNotMatch(p.text(), /task-session:/);
});
