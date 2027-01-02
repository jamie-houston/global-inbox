// The browser tests use a browser of their own, one at a time. Made-up folders, no browser is started.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, mkdtempSync, readFileSync, rmSync, symlinkSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { test } from "node:test";
import { answered, browser, goesWithMe, myTurn, patternOf } from "./browser.mjs";

test("the browser is the newest headless shell, never Jordy's Chrome", (t) => {
  const caches = mkdtempSync(`${tmpdir()}/browsers-`);
  t.after(() => rmSync(caches, { recursive: true, force: true }));
  assert.equal(browser(caches, {}), null); // none of its own: no falling back to the one in Applications
  for (const n of ["999", "1228"]) {
    mkdirSync(`${caches}/chromium_headless_shell-${n}/chrome-headless-shell-mac-arm64`, { recursive: true });
    writeFileSync(`${caches}/chromium_headless_shell-${n}/chrome-headless-shell-mac-arm64/chrome-headless-shell`, "");
  }
  assert.match(browser(caches, {}), /shell-1228\//);
  assert.doesNotMatch(readFileSync(new URL("page_check.mjs", import.meta.url), "utf8"), /Applications\/Google Chrome/);
});

test("the page's check fails where it finds no browser", () => {
  const { NODE_TEST_CONTEXT, ...env } = process.env; // or the run inside a run reports to this one and ends green
  const run = spawnSync(process.execPath, ["--test", "tests/page_check.mjs"], { cwd: new URL("..", import.meta.url), env: { ...env, CHROME: "/no/such/browser" }, encoding: "utf8" });
  assert.notEqual(run.status, 0);
  assert.match(run.stdout + run.stderr, /outside it/);
});

test("a second run waits for the first one's browser to be gone", async () => {
  const port = 40000 + (process.pid % 20000);
  const first = await myTurn(port, 10);
  let second = null;
  const waiting = myTurn(port, 10).then((done) => (second = done));
  await new Promise((r) => setTimeout(r, 100));
  assert.equal(second, null);
  await first();
  await waiting;
  await second();
});

// behind the fence `gi` runs an agent's changes in, `pkill` can't look for a program, and there is no browser either
const blind = spawnSync("/usr/bin/pgrep", ["-x", "no-such-program"]).status > 1 && "no program can be looked for here";
test("a killed run takes its browser and the browser's folder along", { skip: blind }, async (t) => {
  const folder = mkdtempSync(`${tmpdir()}/goes-`);
  t.after(() => rmSync(folder, { recursive: true, force: true }));
  const pretend = spawn("/bin/sh", ["-c", "sleep 60; :", folder], { detached: true, stdio: "ignore" }); // as a browser with its profile
  t.after(() => pretend.kill("SIGKILL"));
  const gone = new Promise((r) => pretend.once("exit", (_, signal) => r(signal)));
  const run = spawn(process.execPath, ["--input-type=module", "-e", `import { goesWithMe } from ${JSON.stringify(new URL("browser.mjs", import.meta.url).href)};
    goesWithMe(${JSON.stringify(folder)}); console.log("up"); setInterval(() => {}, 1000);`], { stdio: ["ignore", "pipe", "inherit"] });
  await new Promise((r) => run.stdout.once("data", r));
  assert.ok(existsSync(folder));
  run.kill("SIGKILL");
  assert.equal(await gone, "SIGKILL");
  while (existsSync(folder)) await new Promise((r) => setTimeout(r, 50));
});

test("only a temporary folder of the run's own can go with it", (t) => {
  const folder = mkdtempSync(`${tmpdir()}/goes-`), link = `${tmpdir()}/link-abc123`;
  symlinkSync(folder, link);
  t.after(() => { rmSync(link); rmSync(folder, { recursive: true }); });
  mkdirSync(`${folder}/in-abc123`);
  for (const wrong of ["", undefined, ".", "/", "/tmp", tmpdir(), `${folder}/`, `${folder}/in-abc123`, link, `${tmpdir()}/none-abc123`]) assert.throws(() => patternOf(wrong), `${wrong}`); // not `goesWithMe`: with its check broken, it would do it
});

test("a browser that never answers is given up on, with a word about where it can't run", async () => {
  assert.equal(await answered(Promise.resolve(7), "Runtime.enable", 50), 7);
  await assert.rejects(answered(new Promise(() => {}), "Runtime.enable", 50), /no answer to Runtime\.enable in 0\.05 s.*practice/);
});
