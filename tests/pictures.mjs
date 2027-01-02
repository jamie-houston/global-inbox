#!/usr/bin/env node
// Makes the pictures in docs/pictures again, from the real screens on made-up data (pictures_world.mjs). Run it by hand after a change to a screen:
//   node tests/pictures.mjs [NAME...]        no name: all of them but the try-…, which go to a folder of their own in /tmp and never into the docs
// The Mac's: a Herdr of its own (own home, own core, no commands run) shows Overview's real files with a made-up state. ITS WINDOW OPENS ON THE
// SCREEN for about a minute and closes by itself; yours is never touched. The phone's: the page's own files in a headless browser, nothing opens.
// Then look at each new one before it is committed, and put its new print into share/fine.txt (docs/install.md).
import { execFile, execFileSync, spawn } from "node:child_process";
import { mkdirSync, mkdtempSync, readFileSync, rmSync, statSync, writeFileSync } from "node:fs";
import { once } from "node:events";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { promisify } from "node:util";

import { CLOCK } from "./pictures_clock.mjs"; // before the world, which reads the clock
import { browser, goesWithMe, myTurn } from "./browser.mjs";
import { cardsTried, lookupShown, mac, macBox, NEWS, newsShown, overOnes, ownShown, phone, phoneBox, picking, sessionsShown, settingsShown, view, views, walkShown, workShown } from "./pictures_world.mjs";

const code = new URL("..", import.meta.url).pathname, OUT = `${code}docs/pictures`, MOST = 200_000, TALL = 900; // bytes, window px
const sleep = (ms) => new Promise((r) => setTimeout(r, ms)), run = promisify(execFile);
const q = JSON.stringify;

// --- what is on each picture ------------------------------------------------------
const NOTES = "c:q:recipe-site:notes";
const MAC = { // name: [width, height, panel, state, how the state goes in]; the window is TALL, and less of it is kept
  "overview-projects": [1180, 700, "task-list", () => mac.alone({ pick: NOTES })],
  "overview-project": [1180, 860, "task-list", () => mac.alone({ pick: NOTES }, { proj: "recipe-site" })],
  "overview-topic": [1180, 800, "task-list", () => mac.alone({}, { proj: "recipe-site", open: "search-box" })],
  "overview-done": [1180, 500, "task-list", () => mac.alone({ views: overOnes })],
  "overview-plan": [1180, 790, "task-list", () => mac.alone({ pick: "c:q:recipe-site:dark" })],
  "overview-walk": [1180, 900, "task-list", () => walkShown(6)],
  "overview-messages": [1180, 520, "task-list", () => mac.alone({ word: "messages", pick: "m:s:m2" })],
  "overview-search": [1180, 520, "task-list", () => mac.alone({ search: "photo", pick: "c:q:photo-book:cover" })],
  "overview-column": [340, 520, "task-list", () => mac.alone({ column: true })],
  "overview-cards": [1180, 700, "task-list", () => mac.alone({ cards: true })],
  "overview-sessions": [1180, 430, "task-list", () => sessionsShown()],
  "overview-work": [1180, 800, "task-list", () => workShown()],
  "overview-pick": [1180, 520, "task-list", () => mac.alone({ pickOne: true, choosingPick: true, pick: NOTES }, { proj: "recipe-site" })],
  "home-projects": [1180, 700, "task-list", () => mac.full({ views: { list: views.list, on: "" } })],
  "overview-rail": [1180, 520, "task-list", () => ownShown()],
  "home-tasks": [1180, 700, "task-list", () => mac.full({ word: "tasks", views: picking, pick: "b:b1" })],
  "home-views": [1180, 420, "task-list", () => mac.full({ views, pick: "c:q:recipe-site:dark" })],
  "home-mail": [1180, 700, "task-list", () => mac.full({ word: "mail", mail: { ...mac.full().mail, pick: "window" } })],
};
const PHONE = { // name: what is pressed to get there, one after the other
  "phone-projects": [], "phone-all": ["All projects"], "phone-question": ["All projects", "Should the search"], "phone-plan": ["All projects", "The plan for Dark"],
  "phone-project": ["Recipe site"], "phone-topic": ["Recipe site", "Should the search", "Topic: Search box"], "phone-tasks": ["All projects", "By phone", "Filter"], "phone-messages": ["#Messages"],
};
// to look at before a release, not for the docs
const TRY = "try-", TRIES = "/tmp/gi-pictures";
const LEAST = 480; // Herdr's window is never narrower: a "try-" of less is zoomed in, so that it really has that width
MAC["try-messages-narrow"] = [340, 700, "task-list", macBox];
for (const w of [280, 300, 374, 600, 1100]) {
  MAC[`try-cards-${w}`] = [w, TALL, "task-list", () => cardsTried(w)];
  MAC[`try-cards-project-${w}`] = [w, TALL, "task-list", () => cardsTried(w, { proj: "recipe-site" })];
  MAC[`try-cards-tasks-${w}`] = [w, TALL, "task-list", () => ({ ...cardsTried(w, { mode: "tasks" }), word: "tasks" })];
  MAC[`try-cards-topics-${w}`] = [w, TALL, "task-list", () => { // no questions over them, so the topics are in sight
    const state = cardsTried(w, { proj: "recipe-site" });
    state.data.cards.items = [];
    return state;
  }];
}
for (const w of [280, 300, 374, 600, 1100]) MAC[`try-rail-${w}`] = [w, TALL, "task-list", () => ({ ...mac.alone({ rail: true, sessions: true, pickOne: true, cards: true }, { proj: "recipe-site" }), column: w < 700, narrow: w < 700 })];
for (const w of [280, 300, 374, 600, 1100]) MAC[`try-sessions-${w}`] = [w, TALL, "task-list", () => ({ ...sessionsShown(" WWWWMMMMWWWWMMMMWWWWMMMM and more"), column: w < 700, narrow: w < 700 })];
for (const w of [280, 300, 374, 600, 1100]) MAC[`try-work-${w}`] = [w, TALL, "task-list", () => ({ ...workShown(" WWWWMMMMWWWWMMMMWWWWMMMM and more"), column: w < 700, narrow: w < 700, inside: w < 700 })];
const MANY = Array.from({ length: 24 }, (_, i) => view(i % 2 ? `WWWWMMMM WWWWMMMM and more ${i}` : `Plans of the garden ${i}`, { what: "plan" }));
for (const w of [280, 374, 600]) MAC[`try-own-${w}`] = [w, TALL, "task-list", () => ({ ...ownShown(w === 374 ? MANY.slice(0, 5) : MANY), column: true, narrow: true })];
MAC["try-own-edit"] = [1100, TALL, "task-list", () => ({ ...ownShown(MANY.slice(0, 2)), views: { ...ownShown(MANY.slice(0, 2)).views, on: "", shaping: { box: "edit", part: "buttons" } } })];
// What a lookup found: its beginning, opened, and as long as it gets
for (const w of [280, 374, 1180]) for (const [name, size, open] of [["", 1600, false], ["open-", 1600, true], ["most-", 12000, true]])
  MAC[`try-lookup-${name}${w}`] = [w, TALL, "task-list", () => lookupShown(size, open, w < 700 ? { column: true, narrow: true } : {})];
for (const w of [280, 374]) MAC[`try-lookup-end-${w}`] = MAC[`try-lookup-most-${w}`]; // the same, its end
// Cards one after another, wide and narrow: the second one with the first's Undo, and the end
const DARK = "c:q:recipe-site:dark", going = (cur, w) => ({ ...mac.alone({ pick: cur === "end" ? null : cur, ...(w < 700 && { column: true, narrow: true }) }),
  row: { from: { at: "all" }, ids: [DARK, NOTES], cur, done: { [DARK]: "answered" }, skipped: cur === "end" ? [NOTES] : [], sent: [[DARK, { what: "answer", words: "Approved" }]] } });
for (const w of [374, 1180]) for (const cur of [NOTES, "end"]) MAC[`try-row-${cur === "end" ? "end-" : ""}${w}`] = [w, TALL, "task-list", () => going(cur, w)];
// Sharing a job of your own: what stops it, ready to go, and the words it asks for first
const SHARE = "+share/my.weekly";
const shares = { stopped: { stops: ["summary.py, line 3: “Acme”, a word on your list"] }, ready: { at: "github.example/garden-club/team-jobs", as: "sam · noreply@localhost", shown: "x" }, words: { words: false } };
for (const w of [374, 800]) for (const [name, more] of Object.entries(shares)) MAC[`try-share-${name}-${w}`] = [w, TALL, "task-list", () => ({ ...mac.alone({ ...(w < 700 && { column: true, narrow: true }) }, { open: `jobs:${SHARE}` }), word: "jobs",
  jobs: { got: { server: null, shared: true, macs: [{ machine: "mac", at: Date.now() / 1000, list: [{ id: "mac-my.weekly", name: "Weekly summary", group: "mac", what: "What was done this week.", result: "A note", link: "", when: "Mon 8:30", last: null, status: "ok", error: "", ai: false, cost: null, press: ["run"], mine: "my.weekly" }] }] } },
  adds: { data: { [SHARE]: { ok: true, id: "my.weekly", name: "Weekly summary", words: true, places: [{ place: "team-jobs", who: "only who was let in" }, { place: "global-inbox", who: "everyone" }], to: "team-jobs", stops: [], shown: "",
    files: { "job.json": '{\n "name": "Weekly summary",\n "run": "summary.py"\n}\n', "summary.py": "import os\n\nprint(len(os.listdir(os.environ['NOTES'])))  # counts them\n" }, ...more } } } })];
// The line about a newer version, in each of its states
for (const w of [500, 800, 1200]) for (const n of Object.keys(NEWS)) MAC[`try-news-${n}-${w}`] = [w, 420, "task-list", () => newsShown(n, w < 700 ? { column: true, narrow: true } : {})];
// What an update brought, on top of Settings
for (const w of [374, 500, 800, 1200]) for (const [n, said] of [["", null], ["-refused", ["local_page", "Not done: `local_page` changed since it was shown."]]])
  MAC[`try-settings${n}-${w}`] = [w, TALL, "task-list", () => settingsShown(said, w < 700 ? { column: true, narrow: true } : {})];
for (const n of ["settings", "done-settings"]) MAC[`try-news-${n}-374`] = [374, 420, "task-list", () => newsShown(n, { column: true, narrow: true })];
for (const n of ["try-phone-messages", "try-phone-asleep"]) PHONE[n] = ["#Messages"];

const PAGES = { "home-one-person": 760 }; // the other page a phone opens: name: height

/** A small PNG that holds nothing but the picture. */
function save(name, from, width, keep = "100%") { // `keep`: how much of its height, from the top
  const to = `${name.startsWith(TRY) ? TRIES : OUT}/${name}.png`;
  execFileSync("magick", [from, "-crop", `100%x${keep}+0+0`, "+repage", "-resize", `${width}x>`, "-alpha", "off", "-strip", "-dither", "None", "-colors", "96", "-define", "png:exclude-chunks=all", "-define", "png:include-chunks=tRNS", `PNG8:${to}`]);
  const size = statSync(to).size;
  console.log(`${size < MOST ? "ok  " : "BIG "} ${name}  ${Math.round(size / 1000)} KB`);
  if (size >= MOST) process.exitCode = 1;
}

// --- the Mac ------------------------------------------------------------------------
async function macs(names) {
  const home = mkdtempSync("/private/tmp/pictures-") /* short: a socket's path may have 104 letters */, app = `${home}/app`;
  const env = { ...process.env, HOME: home, HERDR_APP_HOME: app, HC_SESSION: `pictures-${process.pid}`, HERDR_TELEMETRY: "0", HERDR_APP_NO_UPDATE: "1", HERDR_APP_NO_SOUND: "1" };
  for (const k of ["HC_TERMINAL_ID", "HC_SOCKET", "HC_TERMINAL_SOCKET"]) delete env[k]; // or it would be a terminal of the real one
  const herdr = async (...words) => (await run("herdr-app", words, { env, timeout: 20000 })).stdout;
  const write = (path, data) => writeFileSync(`${app}/${path}`, q(data));
  mkdirSync(`${app}/mods`, { recursive: true });
  mkdirSync(`${app}/layouts`);
  write("shared.json", { layout: "pictures", "frame.welcomed": "finished", "workspace.panels": [] });
  write("update-notes.json", { last_run: execFileSync("herdr-app", ["--version"], { encoding: "utf8" }).match(/\d+(\.\d+)+/)[0], presented: [] }); // or it says "Updated" over the picture
  write("settings.json", { zoom: 1, sounds: { enabled: false } });
  let window = null, wide = 0, before = "";
  const close = async () => {
    if (!window) return;
    const it = window, gone = new Promise((r) => it.once("exit", r));
    window = null;
    await herdr("do", "app.quit").catch(() => it.kill());
    const late = setTimeout(() => it.kill(), 5000);
    await gone;
    clearTimeout(late); // or it would end the next window
  };
  const errors = () => herdr("status").then((s) => JSON.parse(s).errors, () => null);
  try {
    for (const name of names) {
      const [width, height, panel, state, how] = MAC[name];
      // under a new name each time, so what is on the screen is never the picture before
      execFileSync("cp", ["-RL", `${code}screens/${panel}`, `${app}/mods/${name}`]); // its links as real files: Herdr follows none out of a panel
      const main = `${app}/mods/${name}/main.js`, was = readFileSync(main, "utf8");
      // Herdr's own word for "only draw": the panel then shows preview.js and runs nothing. One without the word gets its state in place of `init`
      const drawn = was.replace("import { checking, ", "const checking = () => true;\nimport { ")
        // nothing scrolls a picture: its card stands on its foot, so the end is what shows
        .replaceAll('.overflow_y_scrollbar().track_scroll(this.cardScroll).gap(8)', (was) => (name.includes("-end-") ? ".overflow_hidden().justify_end().gap(8)" : was));
      if (drawn === was && !how) throw new Error(`${panel}/main.js no longer takes \`checking\` first from herdr: mend this line`);
      writeFileSync(`${app}/mods/${name}/clock.js`, CLOCK);
      writeFileSync(main, `import "./clock.js";\n${how ? `import preview from "./preview.js";\n${drawn}\n${how}\n` : drawn}`);
      writeFileSync(`${app}/mods/${name}/preview.js`, `export default ${q(state())};\n`);
      write("layouts/pictures.json", { id: "root", type: "column", titlebar: "none", theme: "atom-one-dark", children: [{ id: "it", type: "block", content: { mod: name } }] });
      if (width !== wide) { // A window for each width; the next picture of that width only changes what is in it
        await close();
        write("settings.json", { zoom: name.startsWith(TRY) ? Math.max(1, LEAST / width) : 1, sounds: { enabled: false } });
        write("window.json", { state: "windowed", bounds: [80, 80, width, TALL] });
        window = spawn("herdr-app", [], { env, stdio: "ignore" });
        wide = width;
        for (let i = 0; i < 40 && !(await errors()); i++) await sleep(250);
      }
      await sleep(1500); // its first draws
      let wrong = await errors();
      for (let i = 0; i < 8 && !wrong; i++) wrong = await sleep(500).then(errors); // busy with a slow draw
      if (!wrong) throw new Error("its window didn't open");
      if (wrong.length) throw new Error(`${name}: ${q(wrong)}`);
      let shot = before;
      for (let i = 0; i < 12 && shot === before; i++) { // a slow draw still shows the picture before
        if (i) await sleep(500);
        await herdr("shot", `${home}/${name}.png`);
        shot = readFileSync(`${home}/${name}.png`, "base64");
      }
      if (shot === before) throw new Error(`${name}: its window still shows the picture before`);
      before = shot;
      save(name, `${home}/${name}.png`, width * 1.5, `${Math.round((100 * height) / TALL)}%`);
    }
  } finally {
    await close();
    await run("hc", ["server", "stop"], { env }).catch(() => {});
    rmSync(home, { recursive: true, force: true });
  }
}

// --- the phone ------------------------------------------------------------------------
async function phones(names) {
  const chromium = browser();
  if (!chromium) throw new Error("no browser of the tests' own here: npx playwright install chromium-headless-shell");
  const done = await myTurn(), folder = mkdtempSync(`${tmpdir()}/pictures-`);
  goesWithMe(folder);
  const FILES = { "/": ["page.html", "text/html"], "/delta.js": ["delta.js", "text/javascript"], "/plan.js": ["plan.js", "text/javascript"], "/view.js": ["view.js", "text/javascript"], "/page.views.js": ["page.views.js", "text/javascript"], "/page.mail.js": ["page.mail.js", "text/javascript"], "/page.mail-lib.js": ["page.mail-lib.js", "text/javascript"], "/mail-lib.js": ["mail-lib.js", "text/javascript"], "/page.js": ["page.js", "text/javascript"], "/page.css": ["page.css", "text/css"] };
  let showing = "";
  const server = createServer((req, res) => {
    const reply = (body, type = "application/json") => { res.writeHead(200, { "Content-Type": `${type}; charset=utf-8` }); res.end(body); };
    if (FILES[req.url]) return reply(readFileSync(`${code}core/${FILES[req.url][0]}`), FILES[req.url][1]);
    if (req.url === "/sent") return reply(q(phone.sent));
    if (req.url === "/waiting") return reply(q(showing.startsWith("try-phone-") ? phoneBox(showing === "try-phone-asleep") : phone.waiting()));
    if (req.url.startsWith("/plan/")) return reply(q({ plan: phone.plans[req.url.slice(6)] }));
    reply(q({ ok: true, text: "" }));
  });
  // the page for one person has a server of its own, with questions of its own
  const ask = names.includes("home-one-person") ? spawn("python3", ["-u", `${code}ask/made_up_page.py`, `${folder}/ask`, "47615"], { stdio: ["ignore", "pipe", "ignore"] }) : null;
  const link = ask && String((await once(ask.stdout, "data"))[0]).trim();
  await new Promise((r) => server.listen(0, "127.0.0.1", r));
  const chrome = spawn(chromium, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${folder}`, "--no-first-run", "--disable-gpu", "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1", // nothing leaves this Mac, a page's fonts neither
     "about:blank"], { stdio: "ignore" });
  try {
    let port;
    for (let i = 0; i < 200 && !port; i++, await sleep(50)) try { port = readFileSync(`${folder}/DevToolsActivePort`, "utf8").split("\n")[0]; } catch {}
    const socket = new WebSocket((await (await fetch(`http://127.0.0.1:${port}/json/list`)).json()).find((t) => t.type === "page").webSocketDebuggerUrl);
    await new Promise((r) => (socket.onopen = r));
    const waits = new Map();
    let ids = 0;
    socket.onmessage = ({ data }) => { const m = JSON.parse(data), w = waits.get(m.id); if (w) (m.error ? w[1](new Error(m.error.message)) : w[0](m.result), waits.delete(m.id)); };
    const call = (method, params = {}) => new Promise((ok, no) => { waits.set(++ids, [ok, no]); socket.send(q({ id: ids, method, params })); });
    const js = async (words) => {
      const out = await call("Runtime.evaluate", { expression: words, returnByValue: true, awaitPromise: true });
      if (out.exceptionDetails) throw new Error(out.exceptionDetails.exception?.description ?? out.exceptionDetails.text);
      return out.result.value;
    };
    await call("Page.enable");
    await call("Page.addScriptToEvaluateOnNewDocument", { source: CLOCK });
    const size = (height) => call("Emulation.setDeviceMetricsOverride", { width: 374, height, deviceScaleFactor: 2, mobile: true });
    const shoot = async (name) => {
      const { data } = await call("Page.captureScreenshot", { format: "png" });
      writeFileSync(`${folder}/${name}.png`, Buffer.from(data, "base64"));
      save(name, `${folder}/${name}.png`, 748);
    };
    for (const name of names.filter((n) => PAGES[n])) {
      await size(PAGES[name]);
      await call("Page.navigate", { url: link });
      await sleep(1500);
      await shoot(name);
    }
    await size(760);
    for (const name of names.filter((n) => PHONE[n])) {
      showing = name;
      await call("Page.navigate", { url: "about:blank" });
      await sleep(100);
      await call("Page.navigate", { url: `http://127.0.0.1:${server.address().port}/` });
      for (let i = 0; i < 100 && !(await js("document.querySelectorAll('#left > *').length")); i++) await sleep(50);
      await js("localStorage.clear(); sessionStorage.clear()");
      for (const words of PHONE[name]) {
        await js(`(() => { const all = [...document.querySelectorAll(${q(words[0] === "#" ? "#words button" : "button")})].filter((b) => b.offsetParent);
          const b = all.find((b) => b.innerText.replace(/\\s+/g, " ").replace(/^[^A-Za-z]+/, "").startsWith(${q(words.replace("#", ""))}));
          if (!b) throw new Error("no button " + ${q(words)} + " among " + all.map((b) => b.innerText)); b.click(); })()`);
        await sleep(700);
      }
      await shoot(name);
      await js("history.go(-(history.state?.depth ?? 0))");
    }
    socket.close();
  } finally {
    ask?.kill();
    const gone = new Promise((r) => chrome.once("exit", r));
    chrome.kill();
    await gone;
    server.closeAllConnections();
    server.close();
    rmSync(folder, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 });
    await done();
  }
}

const asked = process.argv.slice(2), all = [...Object.keys(MAC), ...Object.keys(PHONE), ...Object.keys(PAGES)];
const unknown = asked.filter((n) => !all.includes(n));
if (unknown.length) { console.error(`no picture ${unknown.join(", ")}. There is: ${all.join(", ")}`); process.exit(2); }
const wanted = (of) => Object.keys(of).filter((n) => (asked.length ? asked.includes(n) : !n.startsWith(TRY)));
for (const folder of [OUT, TRIES]) mkdirSync(folder, { recursive: true });
const small = [...wanted(PHONE), ...wanted(PAGES)];
if (small.length) await phones(small);
if (wanted(MAC).length) { console.log("A Herdr window opens now, and closes by itself."); await macs(wanted(MAC)); }
process.exit(process.exitCode ?? 0);
