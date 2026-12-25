// Test files import this first: outside the practice lock (practice_lock.py) they refuse to run.
import { mkdirSync, rmdirSync } from "node:fs";
import { userInfo } from "node:os";

function locked() {
  if (process.env.GLOBAL_INBOX_LOCKED !== "1") return false;
  const probe = `${userInfo().homedir}/.global-inbox-lock-probe-${process.pid}`;
  try { mkdirSync(probe); } catch (e) { return e.code === "EPERM"; }
  rmdirSync(probe);
  return false;
}

if (!locked()) {
  console.error("This test only runs locked. From the repo: global-inbox practice run node --test tests/FILE");
  process.exit(1);
}
