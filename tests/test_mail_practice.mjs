// Runs mail_practice.py (which sets up the practice Hermes and starts mail_practice.mjs) from node: only node tests are given a
// `node` when the installer runs them.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { execFile } from "node:child_process";
import { test } from "node:test";

test("every Mail button does its work on the practice Hermes", async () => {
  const here = new URL("mail_practice.py", import.meta.url).pathname;
  const [error, out] = await new Promise((done) => execFile("python3", [here], { env: { ...process.env, NODE: process.execPath } },
    (e, stdout, stderr) => done([e, stdout + stderr])));
  assert.ok(!error, out);
});
