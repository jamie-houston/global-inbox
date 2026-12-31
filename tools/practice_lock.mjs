// Test files import this first: outside the practice lock (practice_lock.py) they refuse to run.
import cp from "node:child_process";
import { mkdirSync, rmdirSync } from "node:fs";
import { syncBuiltinESMExports } from "node:module";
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

// the run's compiled Python library (tools/one_run.py) also for the programs a test starts with an environment of its own
const compiled = process.env.PYTHONPYCACHEPREFIX;
if (compiled) {
  for (const name of ["spawn", "spawnSync", "execFile", "execFileSync", "execSync", "exec"]) {
    const start = cp[name];
    cp[name] = (...args) => start(...args.map((a) => (a?.env ? { ...a, env: { PYTHONPYCACHEPREFIX: compiled, ...a.env } } : a)));
  }
  syncBuiltinESMExports();
}
