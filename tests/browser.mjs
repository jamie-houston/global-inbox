// The browser the tests drive: one of their own, one at a time. Never Jordy's Chrome: started many at once, its temporary copy crashed
// and put error boxes on Jordy's screen.
import { spawn } from "node:child_process";
import { existsSync, lstatSync, readdirSync } from "node:fs";
import { createServer } from "node:net";
import { homedir, tmpdir } from "node:os";
import { dirname } from "node:path";

/** Playwright's headless shell, the newest there is; $CHROME names another. null: none, and the browser tests are skipped. */
export function browser(caches = `${homedir()}/Library/Caches/ms-playwright`, env = process.env) {
  if (env.CHROME) return existsSync(env.CHROME) ? env.CHROME : null;
  const number = (name) => Number(name.split("-").pop());
  const names = existsSync(caches) ? readdirSync(caches).filter((n) => n.startsWith("chromium_headless_shell-")) : [];
  for (const name of names.sort((a, b) => number(b) - number(a))) {
    for (const arch of ["mac-arm64", "mac-x64"]) {
      const at = `${caches}/${name}/chrome-headless-shell-${arch}/chrome-headless-shell`;
      if (existsSync(at)) return at;
    }
  }
  return null;
}

/** Waits until no other test run on this Mac has a browser, then holds the turn: a port only one can listen on, let go by the system when
 *  its holder dies, however it dies. -> a function that gives the turn up. */
export async function myTurn(port = 47613, every = 500) {
  for (;;) {
    const holder = createServer();
    const got = await new Promise((done, fail) => {
      holder.once("error", (e) => (e.code === "EADDRINUSE" ? done(false) : fail(e)));
      holder.listen(port, "127.0.0.1", () => done(true));
    });
    if (got) return () => new Promise((done) => holder.close(done));
    await new Promise((r) => setTimeout(r, every));
  }
}

/** The `pkill` pattern for `folder`. Only one that `mkdtempSync` just made in the temporary folder: "/tmp" or "." would reach nearly every program. */
export function patternOf(folder) {
  if (typeof folder !== "string" || dirname(folder) !== tmpdir() || !/-[A-Za-z0-9]{6}$/.test(folder) || !lstatSync(folder).isDirectory())
    throw new Error(`not a temporary folder of this run: ${folder}`);
  return folder.replace(/[.[\]{}()*+?^$|\\]/g, "\\$&"); // as it is written, not as a pattern
}

/** When this process is gone, however it ended, what still runs with `folder` in its command (the browser, by its profile) is ended and the
 *  folder removed: a killed run left its browser on for days. A shell beside us waits for its input to close, which the system does. */
export function goesWithMe(folder) {
  const named = patternOf(folder);
  const beside = spawn("/bin/sh", ["-c", 'cat > /dev/null; pkill -9 -f "$1"; sleep 1; rm -rf "$0"', folder, named], { detached: true, stdio: ["pipe", "ignore", "ignore"] });
  beside.unref();
  beside.stdin.unref();
}

/** `reply`, or an error after `ms`: inside the locked practice Chrome starts and lets itself be asked, but its page process never answers. */
export function answered(reply, what, ms = 60000) {
  let late;
  return Promise.race([reply, new Promise((_, no) => (late = setTimeout(no, ms,
    new Error(`the browser gave no answer to ${what} in ${ms / 1000} s. It can't run inside the locked practice: run \`node --test tests/page_check.mjs\` outside it`))))])
    .finally(() => clearTimeout(late));
}
