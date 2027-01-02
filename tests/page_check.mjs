// The phone's page in a real headless Chrome, at the Fold's two widths: the page's own three files,
// A small server with made-up cards in place of `gi page`, and Chrome driven over its debugging port. Nothing opens on a screen.
// Not a test_ file: the locked practice starts no browser, and an install runs every test_ file there. Run it by hand after a change to the page:
// node --test tests/page_check.mjs (outside the locked practice: there the browser's page process can't start)
import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { closeSync, existsSync, mkdtempSync, openSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import { after, afterEach, before, beforeEach, describe, test } from "node:test";

import { counts } from "../screens/task-list/lib.js";
import { answered, browser, goesWithMe, myTurn } from "./browser.mjs";
import { heard, sendOne, sendTwo } from "./guest_fixture.mjs";
import { PLANS } from "./plans_fixture.mjs";
import { LOOKUP } from "./pictures_world.mjs";
import { ITEMS } from "./mail_fixture.mjs";
import { AGENT, CARDS, OFF, P, SAID, TASKS, TOPICS, WANTED, phone } from "./buttons_world.mjs";

const CHROME = browser();
// a run that looked at nothing doesn't end green. The locked practice has a home of its own, so there is no browser to find there
if (!CHROME) throw new Error("no browser of the tests' own here. Inside the locked practice there is none: run `node --test tests/page_check.mjs` outside it. Else: npx playwright install chromium-headless-shell");
const WIDTHS = process.env.GI_WIDTHS?.split(",").map(Number) ?? [374, 720, 884]; // some of them: a part of this file, to run beside the other parts
let done; // gives up the turn at the browser
const CORE = new URL("../core/", import.meta.url);
const FILES = { "/": ["page.html", "text/html"], "/delta.js": ["delta.js", "text/javascript"], "/plan.js": ["plan.js", "text/javascript"], "/view.js": ["view.js", "text/javascript"], "/page.views.js": ["page.views.js", "text/javascript"], "/page.js": ["page.js", "text/javascript"], "/page.css": ["page.css", "text/css"], "/page.mail.js": ["page.mail.js", "text/javascript"], "/page.mail-lib.js": ["page.mail-lib.js", "text/javascript"], "/mail-lib.js": ["mail-lib.js", "text/javascript"] };
const CSP = "default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src data:"; // as core/page.py sends it
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

// --- the made-up server ------------------------------------------------------

let pressedTasks = [], taskReply = null; // what a button on a task sent, and [ok, words] to answer it with (null: it is done)
let onMessages = null; // the box on top of Messages, as `ask` of the list
let tasked = []; // what was said on a task
let board = null, asked = [], cards, plans, sent, answering, holding, held, adds, addReply, talk, noList, projects, fin, pressed, msgs;
let views = [], viewsFailed = null, changed = [], refuse = null; // the phone's list, what was sent to change it, and why the next change is refused
let slow = 0, refused = {}; // An answer takes this long; and of these cards it is refused, with these words
let linkedTo = {}; // what a card's link leads to, by what the page makes of its name
const called = (key) => createHash("sha256").update(key).digest("hex").slice(0, 16); // as `called` in core/road.py
let jobsPressed = []; // what a button on a job sent
let mailShown = null, mailPressed = [], mailRefuses = false; // what `/mail` gives, as adapters/mail_dashboard.py does, and what was pressed there
let jobsShown = null; // the jobs that run by themselves, as `jobs_shown` in bin/gi gives them
let boxes = [], acted = [], machineAt = null; // what may be written on, what was pressed there, and when the Mac was last heard (null: now)

const card = (id, more = {}) => ({ id, rec: true, private: false, machine: "mac", at: new Date().toISOString(), until: 0, kind: "choose", title: null,
  text: `Question ${id}?`, choices: ["red", "blue"], recommended: null, summary: [], project: "paint", plan: false, thread: [], ...more });
// the lines of the first level are the server's own (`core/feed.py`), not made up here
let bare = false; // Hermes was put back to before the buttons came along
const LINES = "import json,sys,time; sys.path.insert(0, sys.argv[1]); from core import buttons, feed; d = json.load(sys.stdin); p = lambda kind, x: buttons.for_phone(buttons.of(kind, x)); print(json.dumps({**feed.first_level(d['projects'], d['cards'], board=d.get('board'), asked=set(d['asked'])), 'cards': [{'buttons': p('card', {**c, 'ask': c['kind'], 'kind': 'plan' if c['kind'] == 'plan' else 'question', 'queue': not c['rec'], 'off': c.get('until', 0) > time.time()}), **c} if not c.get('private') else c for c in d['cards']], 'projects': [{**q, 'topics': [{'buttons': buttons.of_older(t), **t} if 'do' in t else t for t in q['topics']]} for q in d['projects']], 'boxes': [{'buttons': p('project', b), **b} for b in d['boxes']]}))";
const GIVEN = `${tmpdir()}/gi-page-given-${process.pid}.json`; // by a file: with 200 topics Node's pipe to Python hung twice, each waiting for the other
const lines = () => {
  writeFileSync(GIVEN, JSON.stringify({ projects, cards, board, asked, boxes }));
  const given = openSync(GIVEN, "r");
  try { return JSON.parse(execFileSync("python3", ["-c", LINES, new URL("..", CORE).pathname], { stdio: [given, "pipe", "inherit"], maxBuffer: 1 << 28 })); } finally { closeSync(given); }
};
const list = () => ({ ...(onMessages && { ask: onMessages }), tasked, machines: [{ name: "mac", at: machineAt ?? new Date().toISOString(), saved: 0 }], fin, msgs, pressed, views, views_failed: viewsFailed, ...(jobsShown && { jobs: jobsShown }), ...(mailShown && { mail: { n: mailShown.items.length } }), ...lines() });
// what may be in a view is the server's own too
const CHANGED = "import json,sys; sys.path.insert(0, sys.argv[1]); from core import views as v; was, words = json.load(sys.stdin); print(json.dumps(v.changed(was, words)))";
const changedView = (was, words) => JSON.parse(execFileSync("python3", ["-c", CHANGED, new URL("..", CORE).pathname], { input: JSON.stringify([was, words]) }));
const START = JSON.parse(execFileSync("python3", ["-c", "import json,sys; sys.path.insert(0, sys.argv[1]); from core import views; print(json.dumps(views.first([])))", new URL("..", CORE).pathname]));

const server = createServer((req, res) => {
  const reply = (code, body, type = "application/json") => {
    res.writeHead(code, { "Content-Type": `${type}; charset=utf-8`, "Content-Security-Policy": CSP, "Cache-Control": "no-store" });
    res.end(body);
  };
  if (FILES[req.url]) return reply(200, readFileSync(new URL(FILES[req.url][0], CORE)), FILES[req.url][1]);
  if (req.url === "/sent") return reply(200, JSON.stringify({ agent: "Robo", sent: talk })); // not the real one's name: the page shows what it is told
  if (req.url === "/mail" && req.method === "GET") return reply(mailShown ? 200 : 502, JSON.stringify(mailShown ?? {}));
  if (req.url === "/waiting") {
    if (noList) return reply(502, "{}");
    const body = JSON.stringify(list(), bare ? (k, v) => (k === "buttons" ? undefined : v) : null); // as it is now, however late it arrives
    if (!holding) return reply(200, body);
    holding = false;
    held = () => reply(200, body);
    return;
  }
  if (req.url.startsWith("/card/")) { const got = linkedTo[req.url.slice(6)]; return reply(got ? 200 : 404, JSON.stringify(got ?? {})); } // none: a Mac or a Hermes of before
  if (req.url.startsWith("/plan/")) return reply(200, JSON.stringify({ plan: plans[req.url.slice(6)] }));
  let body = "";
  req.on("data", (d) => (body += d));
  req.on("end", () => {
    if (req.url === "/task") { // as the adapter: done, the list is already read anew when it answers
      const got = JSON.parse(body);
      pressedTasks.push({ ...got, headers: [req.headers["x-gi-page"], req.headers["content-type"]] });
      if (!answering) return;
      const [ok, text] = taskReply ?? [true, "Done."];
      if (ok && board) {
        const change = { doing: { state: "doing" }, off: { state: "todo" }, wait: { state: "waiting" }, backlog: { state: "backlog" }, back: { state: "todo", asleep: null }, snooze: { asleep: Date.now() + 3600000 } }[got.do];
        board.list = board.list.flatMap((t) => (t.id !== got.id ? [t] : got.do === "done" || got.do === "cant" ? [] : [{ ...t, ...change }]));
      }
      return void setTimeout(() => reply(ok ? 200 : 409, JSON.stringify({ ok, text })), 150);
    }
    if (req.url === "/mail") {
      const got = JSON.parse(body);
      mailPressed.push(got);
      if (mailRefuses) return reply(502, JSON.stringify({ ok: false, text: "made-up refusal", failed: got.ids }));
      if (got.do === "act" && got.action !== "undo") mailShown.items = mailShown.items.filter((i) => !got.ids.includes(i.id));
      if (got.do === "forget") mailShown.rules = mailShown.rules.filter((r) => r.id !== got.id);
      if (got.do === "leave") mailShown.leave = mailShown.leave.filter((i) => i.id !== got.id);
      return reply(200, JSON.stringify({ ok: true, text: "", ...(got.do === "titles" && { titles: ["Subject bank", "Another"] }), ...(got.do === "labels" && { labels: ["Bills", "School"], on: [] }) }));
    }
    if (req.url === "/job") { // as the adapter: done, the list is already read anew when it answers
      const given = JSON.parse(body);
      jobsPressed.push(given);
      const j = jobsShown.server?.list.find((x) => x.id === given.id);
      if (!j) { // a Mac's own: saved, and the Mac does it later
        jobsShown.asked = { [`mac:${given.id}`]: { state: "waiting", ...(given.do === "often" ? { often: given.often } : { on: given.do }) } };
        return reply(200, JSON.stringify({ ok: true, text: "Saved. The Mac takes it within a minute." }));
      }
      if (given.do === "pause") Object.assign(j, { status: "off", press: ["resume"] });
      if (given.do === "resume") Object.assign(j, { status: "ok", press: ["run", "pause"] });
      return reply(200, JSON.stringify({ ok: true, text: { run: "It ran, and Hermes says it went well.", pause: "Off.", resume: "On again.", often: "Saved." }[given.do] }));
    }
    if (req.url === "/view") { // as `gi view` there
      const got = JSON.parse(body), at = views.findIndex((v) => v.name === got.name);
      changed.push(got);
      if (!answering) return;
      const why = refuse ?? (got.new && at >= 0 ? "Not saved: it is there already" : !got.new && at < 0 ? "Not saved: there is no view called that" : null);
      if (!why) {
        const [was] = at >= 0 ? views.splice(at, 1) : [null], to = got.place ? got.place - 1 : at >= 0 ? at : views.length;
        if (!got.remove) views.splice(to, 0, { ...changedView(was ?? { ...START[0], what: "", status: "", name: got.name }, got.fields), name: got.rename ?? got.name });
      }
      return reply(why ? 409 : 200, JSON.stringify({ ok: !why, text: why ?? "Saved.", views, views_failed: null }));
    }
    if (req.url === "/topic") { // as `core/feed.py`: written down, and it shows from then on
      const got = JSON.parse(body);
      acted.push(got);
      if (!answering) return;
      const on = [...projects, ...projects.flatMap((p) => p.topics), ...boxes, ...fin, onMessages].find((x) => x?.id === got.id);
      (on.pressed ??= []).push({ id: got.press, do: got.do, text: got.words, at: new Date().toISOString(), state: "waiting", why: null, by: null });
      return reply(200, JSON.stringify({ ok: true, text: "Saved." }));
    }
    sent.push(JSON.parse(body));
    if (!answering) return; // the dead connection: no reply ever comes
    if (req.url === "/add") {
      adds.push(sent.pop());
      const [code, text] = addReply ?? [200, "Sent. The reply comes here in a few minutes."];
      if (code === 200) talk.push(message(`n${talk.length}`, "waiting", "Sorting it: a few minutes", adds.at(-1).words));
      return void setTimeout(() => reply(code, JSON.stringify({ ok: code === 200, text })), 150);
    }
    const { id, do: what } = sent.at(-1);
    if (refused[id]) return void setTimeout(() => reply(409, JSON.stringify({ ok: false, text: refused[id] })), slow);
    if (what === "answer") cards = cards.filter((c) => c.id !== id);
    if (what === "snooze") cards = cards.map((c) => (c.id === id ? { ...c, until: Date.now() / 1000 + 86400 } : c)); // as `core/feed.py`
    if (what === "back") cards = cards.map((c) => (c.id === id ? { ...c, until: 0 } : c));
    setTimeout(() => reply(200, JSON.stringify({ ok: true, text: "Saved." })), slow);
  });
});

const message = (id, state = "done", reply = `Reply ${id}`, words = `Words ${id}`, link = null) => ({ id, words, at: Date.now() / 1000, state, reply, link });

// --- Chrome ------------------------------------------------------------------

let chrome, profile, socket, ids = 0, width = 374;
const waiting = new Map(), errors = [];

function call(method, params = {}) {
  return answered(new Promise((resolve, reject) => {
    waiting.set(++ids, { resolve, reject });
    socket.send(JSON.stringify({ id: ids, method, params }));
  }), method);
}

async function js(code) {
  const out = await call("Runtime.evaluate", { expression: code, returnByValue: true, awaitPromise: true });
  if (out.exceptionDetails) throw new Error(out.exceptionDetails.exception?.description ?? out.exceptionDetails.text);
  return out.result.value;
}

/** Asked while one page gives way to the next, the browser answers neither: that is "not yet". Any other error stays one. */
const swapped = (e) => { if (!/navigated or closed/.test(e.message)) throw e; };

async function until(code, ms = 5000) {
  for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) if (await js(code).catch(swapped)) return;
  throw new Error(`never true: ${code}`);
}

const q = JSON.stringify;
const onPage = () => js("document.getElementById('list').innerText");
const said = () => js("document.getElementById('said').innerText");
const buttons = () => js("[...document.querySelectorAll('#list button')].map((b) => b.innerText.replace(/\\s+/g, ' ').trim())");
const press = (label) => js(`(() => { const b = [...document.querySelectorAll('#list button')].find((b) => b.innerText.replace(/\\s+/g, ' ').trim().startsWith(${q(label)}));
  if (!b) throw new Error("no button " + ${q(label)} + " among " + [...document.querySelectorAll('#list button')].map((b) => b.innerText.replace(/\\s+/g, ' ').slice(0, 30)).join(" | ")); b.click(); })()`);
/** A word on top: the phone's way to Projects, Messages and Jobs. */
const word = (label) => js(`[...document.querySelectorAll('#words button')].find((b) => b.innerText.startsWith(${q(label)})).click()`);
const type = (key, words) => js(`(() => { const t = document.querySelector('[data-k="' + ${q(key)} + '"]'); t.value = ${q(words)}; t.dispatchEvent(new Event("input")); })()`);

async function start() {
  // A page opened again is at the level it was left on: each test begins at the list
  await until("(history.state?.depth && history.go(-history.state.depth), true)");
  await until("!history.state?.depth");
  await call("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
  await call("Page.navigate", { url: `http://127.0.0.1:${server.address().port}/` });
  await until("document.readyState === 'complete' && document.querySelectorAll('#left > *').length > 0");
  await js("hold.ms = 0"); // An answer goes at once: the tests of the row set the wait themselves
  await call("Page.resetNavigationHistory"); // Chrome keeps 50 entries: after many tests the list's own would be the one it drops
}

/** Open this card from All projects, and let the half second pass in which the page takes no press. */
async function openCard(line) {
  await press("All projects");
  await press(line);
  await sleep(600);
}

async function openPlan(text) {
  cards = [card("p", { kind: "plan", title: "Hall", text: "Plan 7 is ready", choices: [], plan: true })];
  plans = { p: text };
  await start();
  await openCard("Hall");
  await until("!document.getElementById('list').innerText.includes('Loading the plan')");
}

const topic = (id, state, more = {}) => ({ id, kind: "topic", title: `Topic ${id}`, state, line: "", since: null, place: 1, cards: [], answered: false, sessions: [],
  steps: [{ n: 0, name: "Plan", done: state !== "idea" }, { n: 1, name: "Step 1: the first part", done: state === "done" }], ...more });
const HOUR = 3600;
const OPEN = JSON.parse(execFileSync("python3", ["-c", "import json,sys; sys.path.insert(0, sys.argv[1]); from core import topics; print(json.dumps(topics.OPEN))", new URL("..", CORE).pathname])); // as the Mac sends it
const unfold = (...keys) => js(`(() => { for (const k of ${JSON.stringify(keys)}) open.add(k); draw(); })()`);
const madeUp = () => [
  { project: "Recipe site", queue: true, open: OPEN, done: 1, state: "needs", first: "Topic asks", sessions: [{ name: "loose helper", state: "idle", step: null, role: "hand" }], cards: [], topics: [
    topic("asks", "needs", { line: "Plan waits for your yes", cards: ["k1"] }),
    topic("sits", "stopped", { line: "Its session has sat idle, with nothing asked", since: Date.now() / 1000 - 2 * HOUR }),
    topic("works", "works", { line: "Step 1: the first part", sessions: [{ name: "builder", state: "works", step: 1, role: "impl" },
      { name: "a private session", state: "idle", step: null }, { name: "old one", state: "ended", step: 0, role: "plan" }] }),
    topic("held", "blocked", { line: "Waits for the paint · until 2027-01-05", waiting: { why: "Waits for the paint", on: null, until: "2027-01-05" } }),
    topic("next", "planned", { line: "Step 1: the first part" }),
    topic("bare", "idea", { line: "No plan yet", steps: [] }),
    topic("over", "done", { line: "It is painted." })] },
  { project: "Garden shed", queue: false, open: OPEN, done: 0, state: "needs", first: "Which roof?", sessions: [], cards: [{ id: "k2", text: "Which roof?" }], topics: [topic("walls", "planned")] },
  { project: "Private", queue: false, done: 0, state: "planned", first: "A private topic", sessions: [], cards: [], topics: [topic("p", "planned", { title: "A private topic", steps: [] })] },
];
const madeCards = () => [card("k1", { kind: "plan", title: "Search", text: "Plan 7 is ready", choices: [], plan: true, project: "Recipe site" }), card("k2", { text: "Which roof?", project: "Garden shed" }),
  card("k3", { text: "Which day?", project: null })];

const PARTS = "## Parts\n\n### First part\nDo the first thing.\n\n### Second part\nDo the second.";
const CHOICES = "## Choices\n\n### Which host?\n- A (recommended)\n- B";

describe("the phone's page in Chrome", () => {
  before(async () => {
    done = process.env.GI_TURN === "held" ? null : await myTurn(); // held: by who started this one beside others
    await new Promise((r) => server.listen(0, "127.0.0.1", r));
    profile = mkdtempSync(`${tmpdir()}/gi-page-`);
    goesWithMe(profile);
    chrome = spawn(CHROME, ["--headless=new", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "--no-first-run", "--disable-gpu", "about:blank"], { stdio: "ignore" });
    let port;
    for (let i = 0; i < 200 && !port; i++, await sleep(50)) {
      try { port = readFileSync(`${profile}/DevToolsActivePort`, "utf8").split("\n")[0]; } catch {}
    }
    const tabs = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    socket = new WebSocket(tabs.find((t) => t.type === "page").webSocketDebuggerUrl);
    await new Promise((r) => (socket.onopen = r));
    socket.onmessage = ({ data }) => {
      const m = JSON.parse(data);
      if (m.method === "Runtime.exceptionThrown") errors.push(m.params.exceptionDetails.exception?.description);
      const w = waiting.get(m.id);
      if (w) (m.error ? w.reject(new Error(m.error.message)) : w.resolve(m.result), waiting.delete(m.id));
    };
    await call("Runtime.enable");
  });

  after(async () => {
    socket?.close();
    if (chrome && chrome.exitCode === null && chrome.signalCode === null) { // one that died by itself sends no second "exit"
      const gone = new Promise((r) => chrome.once("exit", r));
      chrome.kill();
      await gone;
    }
    server.closeAllConnections();
    server.close();
    rmSync(GIVEN, { force: true });
    if (profile) rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 200 }); // Chrome's helpers may still be writing there
    await done?.();
    assert.deepEqual(errors, []);
  });

  // what a test left waiting for its Undo goes now, so it can't reach the next test's cards
  afterEach(async () => { slow = 0; await until("typeof release !== 'function' || (release(), !held.length)").catch(() => {});
    await js("typeof drafts === 'object' && Object.keys(drafts).forEach((k) => delete drafts[k])").catch(() => {}); // nor words typed into a box
  });
  beforeEach(async () => { await js("localStorage.clear()").catch(() => {}); sent = []; adds = []; addReply = null; answering = true; holding = false; held = null; cards = []; plans = {}; talk = []; noList = false; projects = []; boxes = []; acted = []; machineAt = null; fin = []; pressed = []; msgs = []; board = null; asked = []; views = []; viewsFailed = null; changed = []; refuse = null; slow = 0; refused = {}; jobsShown = null; jobsPressed = []; onMessages = null; tasked = []; mailShown = null; mailPressed = []; mailRefuses = false; });

  test("a topic's line in its project ends in when it last had news, whole at every width, and a private one has none", async () => {
    const was = width, since = Date.now() / 1000 - 2 * HOUR;
    for (const at of WIDTHS) {
      width = at;
      projects = madeUp();
      Object.assign(projects[0].topics.find((t) => t.id === "sits"), { line: "Its session has reported and is being checked by the front desk, word for word ".repeat(2), title: "A long title of a topic ".repeat(4) });
      for (const t of projects[1].topics) Object.assign(t, { private: true, since });
      await start();
      await js(`level("Recipe site", null, null, true)`);
      await until("document.body.innerText.includes('last news')");
      const row = await js(`(() => { const n = [...document.querySelectorAll(".sub")].find((x) => x.offsetParent && x.innerText.includes("last news")), b = n.getBoundingClientRect();
        return { words: n.innerText, cut: n.scrollWidth > n.clientWidth || n.scrollHeight > n.clientHeight + 1, out: b.right > innerWidth }; })()`);
      assert.match(row.words, /word for word +· last news \w{3} \d+, \d+:\d\d$/, `${at} px`);
      assert.deepEqual([row.cut, row.out, await js("document.documentElement.scrollWidth - innerWidth")], [false, false, 0], `${at} px`);
      await js(`level("Private", null, null, true)`);
      await until("document.body.innerText.includes('A private topic')");
      const all = await js(`[...document.querySelectorAll("button")].filter((b) => b.innerText.includes("A private topic")).map((b) => b.innerText).join()`);
      assert.doesNotMatch(all, /last news/, `${at} px`);
    }
    width = was;
  });

  test("the jobs: the word Jobs on top with how many failed, what failed first, the rest folded, and a job as its own page", async () => {
    const now = Math.floor(Date.now() / 1000);
    const job = (name, group, more = {}) => ({ id: name, name, group, what: `What ${name} is for.`, result: "A card on the phone", link: "", when: "0 8 * * *", last: now - 7200, status: "ok", error: "", ai: false, cost: null, ...more });
    jobsShown = { server: { at: now, failed: false, list: [
      job("Morning note", "tell", { status: "off", last: now - 90000 }), job("Weekly check-in", "tell", { when: "0 18 * * 0", ai: true, cost: { run: 0.01, month: 0.05 } }),
      job("Sort new mail", "do", { when: "15 7,12,17 * * *", ai: true, status: "failed", error: "the made-up server didn't answer" }), job("Read the statements", "do", { when: "30 10 3 * *", ai: true }),
      job("Build the pages", "keep", { when: "*/10 * * * *" }), job("Watch the alerts", "keep", { when: "*/5 * * * *" })] },
      macs: [{ machine: "mac", at: now - 8000, list: [job("Nightly check", "mac", { when: "0 3 * * *" }), job("To Hermes and back", "mac", { when: "*/1 * * * *" })] }] };
    const shot = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/phone-${name}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
    await start();
    assert.doesNotMatch(await onPage(), /Runs by itself/); // the line at the foot is gone
    assert.equal(await js("document.querySelector('#words button:last-child .n.bad').parentElement.innerText"), "Jobs1");
    await shot("projects");
    await word("Jobs");
    const page = await onPage();
    assert.match(page, /8 jobs · 1 failed · 1 off[\s\S]*Failed\s[\s\S]*Sort new mail[\s\S]*Tell you something[\s\S]*Weekly check-in[\s\S]*Do something for you[\s\S]*Off\s[\s\S]*Morning note[\s\S]*Keep it running\s+2 jobs, all fine[\s\S]*as of [\s\S]*the Mac is away/);
    assert.doesNotMatch(page, /Build the pages|Nightly check/);
    await shot("jobs");
    await press("● Sort new mail");
    assert.match(await onPage(), /What for\s+What Sort new mail is for\.[\s\S]*every day 7:15, 12:15, 17:15[\s\S]*failed: the made-up server didn't answer[\s\S]*uses AI, not measured/);
    await press("‹ Jobs");
    await press("2 jobs, all fine");
    assert.match(await onPage(), /Build the pages/);
    assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
    await shot("jobs-open");
    await press("● Build the pages");
    await press("‹ Jobs");
    await until("document.getElementById('list').innerText.includes('8 jobs') && !document.getElementById('list').innerText.includes('What for')");
  });

  test("mail: the word on top, a tap opens the email under its line, a decision and Always, the rules and the senders", async () => {
    mailShown = { items: ITEMS.map((i) => (i.id === "bank" ? { ...i, summary: "A made-up statement is ready.", title: "Subject bank with a title long enough to need a second line on a phone" } : i)), asleep: {}, archived_today: 2,
      leave: [{ id: "news.example.com", title: "A made-up newsletter", link: "https://mail.google.com/mail/u/0/#search/x", addr: "news@news.example.com" }],
      rules: [{ id: "0a1b2c", addr: "shop@example.com", bucket: "archive", added: "2026-12-01", example: "Sale 9", subject_contains: "" }] };
    onMessages = { id: "ask", on: true, pressed: [] };
    const shot = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/${width}-mail-${name}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
    const fits = async () => assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
    const all = structuredClone(mailShown);
    for (width of [320, 720]) { // and 390, below, where the buttons are pressed
      mailShown = structuredClone(all);
      await start();
      await word("Mail");
      await until("document.getElementById('list').innerText.includes('Rules and senders')");
      await fits();
      await shot("list");
      await press("Subject bank");
      await fits();
      await shot("card");
    }
    mailShown = structuredClone(all);
    width = 390;
    const sentDo = () => mailPressed.map((p) => `${p.do} ${p.action ?? p.when ?? ""} ${(p.ids ?? [p.id]).join("+")}`.replace(/  /, " "));
    await start();
    await word("Mail");
    await until("document.getElementById('list').innerText.includes('Rules and senders')");
    assert.match(await onPage(), /left[\s\S]*Now · \d+[\s\S]*Worth knowing · \d+[\s\S]*Routine · \d+[\s\S]*Hermes archived 2 emails today by itself\./);
    assert.deepEqual(mailPressed, []); // looking decides nothing
    await fits();
    await shot("list");
    await press("Subject bank");
    assert.match(await onPage(), /A made-up statement is ready\./);
    await fits();
    await shot("card");
    await press("Label ▾");
    await until("document.getElementById('list').innerText.includes('Your Gmail labels')");
    await press("Put off");
    assert.match(await onPage(), /Put off for[\s\S]*Tomorrow/);
    await press("Trash");
    await until("document.getElementById('foot')?.innerText.includes('Always trash')");
    await shot("always");
    await press("this sender");
    await until("document.getElementById('foot').innerText.includes('Last 30 days: 2 of 2')");
    await press("Yes, always");
    await until("document.getElementById('foot').innerText.includes('Rule saved.')");
    assert.deepEqual(sentDo().slice(1), ["act trash bank", "correct bank", "titles bank", "rule trash bank"]);
    await press("Undo");
    await until("document.getElementById('foot').innerText.includes('The rule stays.')");
    await press("What Hermes has learned");
    assert.match(await onPage(), /Archive · shop@example\.com/);
    await shot("rules");
    await press("Remove");
    assert.equal(mailPressed.filter((p) => p.do === "forget").length, 0);
    await press("Remove it?");
    await until("document.getElementById('list').innerText.includes('No rules.')");
    await press("‹ Mail");
    await press("Senders to leave");
    await fits();
    await shot("senders");
    await press("Done");
    await until("document.getElementById('list').innerText.includes('No senders left.')");
    assert.equal(sentDo().at(-1), "leave done news.example.com");
    assert.doesNotMatch(await js("document.body.innerText"), /newsletter: done/); // that line outlives Mail, so it names no mail
    await press("‹ Mail");
    await until("document.getElementById('list').innerText.includes('Rules and senders')");
    // decided here and put back somewhere else: it is here again at the next reading
    const bank = ITEMS.find((i) => i.id === "bank");
    mailShown.items.push({ ...bank, title: "Subject bank back" });
    await js("mailLoad()");
    await until("document.getElementById('list').innerText.includes('Subject bank back')");
    await press("Subject bank back");
    await press("Trash");
    await until("mail.waiting === 0 && !mail.loading && !document.getElementById('list').innerText.includes('Subject bank')");
    mailShown.items.push({ ...bank, title: "Subject bank again" });
    await js("mailLoad()");
    await until("document.getElementById('list').innerText.includes('Subject bank again')");
    // it can't be read: the list stays, and says from when it is
    const had = mailShown;
    mailShown = null;
    await js("mailLoad()");
    await until("document.getElementById('list').innerText.includes('This list is from')");
    assert.match(await onPage(), /Subject bank again/);
    mailShown = had;
    await js("mailLoad()");
    await until("!document.getElementById('list').innerText.includes('This list is from')");
    // a decision that failed logs no correction, and the email stays
    mailRefuses = true;
    mailPressed = [];
    await press("Subject bank again");
    await press("Trash");
    await until("document.getElementById('foot')?.innerText.includes('did not go through')");
    await until("mail.waiting === 0");
    assert.deepEqual(sentDo(), ["act trash bank"]);
    assert.match(await onPage(), /Subject bank again/);
    // Settings over Mail is not Mail: nothing of it stays
    await js("document.getElementById('gear').click()");
    await until("!document.getElementById('list').innerText.includes('Subject bank')");
    assert.equal(await js("mail.got"), null);
    assert.equal(await js("JSON.stringify({ ...localStorage }).includes('made-up') || JSON.stringify(history.state ?? {}).includes('Subject')"), false); // no mail is kept
  });

  test("an added shared job, still switched off: on the phone like the others, without buttons", async () => {
    const now = Math.floor(Date.now() / 1000), was = width;
    const added = { id: "mac-com.global-inbox-shared.counted", name: "Counted", group: "mac", what: "Counts the made-up notes of a folder. From Sam, in team.", result: "A line with the number", link: "", when: "switched off", last: null, status: "new", error: "", ai: false, cost: null, press: [] };
    jobsShown = { server: null, macs: [{ machine: "mac", at: now, list: [added] }] };
    for (const at of [374, 500, 800, 1200]) {
      width = at;
      await start();
      await word("Jobs");
      await press("1 job");
      await press("○ Counted");
      assert.match(await onPage(), /What for\s+Counts the made-up notes[\s\S]*switched off[\s\S]*not run yet/, `${at} px`);
      assert.equal(await js("[...document.querySelectorAll('#list button')].some((b) => /Run now|Switch|Take it off/.test(b.innerText))"), false, `${at} px`);
      assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0, `${at} px`);
      await press("‹ Jobs");
    }
    width = was;
  });

  test("the jobs with the reviews: a group of their own, open and first after what failed, and what the page doesn't show yet does no harm", async () => {
    const now = Math.floor(Date.now() / 1000), note = (line, more = {}) => ({ at: now - 7200, line, note: "made-up/review-1", failed: false, ...more });
    const job = (name, group, more = {}) => ({ id: name, name, group, what: `What ${name} is for.`, result: "A note", link: "", when: "0 8 * * *", last: now - 7200, status: "ok", error: "", ai: false, cost: null, next: null, before: [], ...more });
    jobsShown = { vault: "made-up", server: { at: now, failed: false, list: [job("Morning note", "tell"), job("Weekly check-in", "review", { next: now + 86400, before: [note("A made-up line"), note("", { failed: true }), note("Older one"), note("Older two"), note("The oldest")] }),
      job("Speed look", "review", { when: "Sundays 19:00, the front desk", last: null, status: "new" })] }, macs: [{ machine: "mac", at: now, list: [job("What it cost", "review", { before: [note("")] }), job("Nightly check", "mac")] }] };
    await start();
    await word("Jobs");
    const words = await onPage(), at = (w) => { assert.ok(words.includes(w), `${w}: ${words}`); return words.indexOf(w); };
    assert.ok(at("Reviews") < at("Weekly check-in") && at("Weekly check-in") < at("Tell you something"), words);
    at("Speed look"); at("What it cost"); at("A made-up line");
    const shot = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/phone-${name}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
    await press("● Weekly check-in");
    await shot("review");
    const page = await onPage();
    assert.match(page, /‹ Jobs\s+Weekly check-in[\s\S]*Next\s+tomorrow[\s\S]*What came of it\s+A made-up line\s+Open the note ›\s+Before[\s\S]*failed[\s\S]*Older two\s+Show all 4/);
    assert.doesNotMatch(page, /The oldest|Tell you something/); // narrow: the job takes the list's place
    assert.equal(await js("document.querySelector('.job a.link').getAttribute('href')"), "obsidian://open?vault=made-up&file=made-up%2Freview-1");
    await press("Show all 4");
    assert.match(await onPage(), /The oldest\s+Show fewer/);
    assert.ok(await js("document.documentElement.scrollWidth <= innerWidth"), "nothing sticks out");
    await js("location.reload()");
    await until("document.getElementById('list')?.innerText.includes('What came of it')");
    await press("‹ Jobs");
    await until("document.getElementById('list').innerText.includes('Tell you something')");
    const narrow = width;
    width = 884; // two sides: the list stays, the next press puts another job at the right
    await start();
    width = narrow;
    await word("Jobs");
    assert.match(await onPage(), /Tell you something[\s\S]*Press a job to read it here\./);
    await press("● Weekly check-in");
    await press("○ Speed look");
    const two = await onPage();
    assert.match(two, /Tell you something[\s\S]*What Speed look is for\./);
    assert.doesNotMatch(two, /What Weekly check-in is for/);
    assert.match(two, /Next\s+no day set/);
    await shot("two-sides");
    assert.ok(await js("document.documentElement.scrollWidth <= innerWidth"), "nothing sticks out");
  });

  test("Run now on a review the front desk starts: the price on the button, asked once more, and how it stands", async () => {
    const now = Math.floor(Date.now() / 1000);
    const narrow = width;
    const job = (id, name, more = {}) => ({ id, name, group: "review", what: "A made-up review.", result: "A note", link: "", when: "Sundays", last: null, status: "new", error: "", ai: true, cost: null, next: null, press: [], before: [], ...more });
    const list = [job("weekly-checkin", "Weekly check-in", { status: "ok", last: now - 7200, press: ["run", "pause"], cost: { run: 0.03, month: 0.12 } }), job("speed-look", "Speed look"), job("monthly-review", "Monthly review")];
    const shot = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/${width}-${name}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
    const fits = async () => assert.deepEqual(await js("[...document.querySelectorAll('#list button, #list .job *')].filter((n) => n.offsetParent && (n.getBoundingClientRect().right > innerWidth + 0.5 || (n.tagName === 'BUTTON' && n.scrollWidth > n.clientWidth + 1))).map((n) => n.textContent).concat(document.documentElement.scrollWidth > innerWidth ? ['the page'] : [])"), [], `nothing sticks out at ${width}`);
    for (const w of process.env.GI_WIDTHS ? WIDTHS : [374, 500, 800, 1200]) {
      width = w;
      jobsShown = { server: { at: now, failed: false, list }, macs: [] };
      jobsPressed = [];
      await start();
      await word("Jobs");
      await press("○ Monthly review");
      await sleep(600);
      assert.match((await buttons()).join("|"), /Run now · \$4 to \$9\|Run tonight/);
      assert.match(await onPage(), /Costs\s+\$4 to \$9 a run, \$10 at most/);
      await shot("monthly");
      await fits();
      await press("Run tonight");
      assert.match((await buttons()).join("|"), /Yes, tonight · it uses your plan, \$10 at most\|No/);
      assert.deepEqual(jobsPressed, []);
      await shot("monthly-sure");
      await fits();
      await press("Yes, tonight");
      for (let i = 0; i < 100 && !jobsPressed.length; i++) await sleep(50);
      assert.deepEqual(jobsPressed.map((p) => [p.id, p.do]), [["monthly-review", "review-tonight"]]);
      jobsShown = { asked: { "speed-look": { state: "waiting" } }, server: { at: now, failed: false, list }, macs: [{ machine: "mac", at: now - 7200, list: [] }] };
      await start();
      await word("Jobs");
      assert.match(await onPage(), /Waits for the Mac\. It is sent when the Mac wakes\./);
      await shot("waiting");
      await fits();
      jobsShown = { server: { at: now, failed: false, list }, macs: [{ machine: "mac", at: now, list: [{ id: "speed-look", group: "look", next: null, desk: "runs", since: now - 300 }] }] };
      await start();
      await word("Jobs");
      await press("○ Speed look");
      await sleep(600);
      assert.match(await onPage(), /Runs since \d+:\d\d/);
      assert.doesNotMatch((await buttons()).join("|"), /Run now/);
      await shot("runs");
      await fits();
    }
    width = narrow;
  });

  test("Ask on a result, a job and an area: the words go with what they are asked on, and the talks on it stand under", async () => {
    const at = new Date().toISOString(), now = Math.floor(Date.now() / 1000);
    const row = (id, kind, on) => ({ id, of: id, box: true, project: null, at, text: `Asked on the ${kind}`, state: "done", reply: `Reply on the ${kind}`, reply_at: at, thing: { kind, id: on, said: on } });
    onMessages = { id: "box1", on: true, quick: [row("k1", "result", "f1"), row("k2", "job", "Sort new mail"), row("k3", "area", "home")], pressed: [] };
    onMessages.quick[1].read = new Date(Date.parse(at) - 60000).toISOString(); // its reply came after it was read, the area's before
    onMessages.quick[2].read = new Date(Date.parse(at) + 60000).toISOString();
    fin = [{ id: "f1", at, kind: "report", private: false, project: null, title: "Painted", text: "Painted it.", left: null, thread: [], pressed: [], asks: true, buttons: { show: [{ box: "What is wrong?" }, { id: "not-right", label: "Send feedback" }], more: [] } }];
    jobsShown = { server: { at: now, failed: false, list: [{ id: "Sort new mail", name: "Sort new mail", group: "do", what: "Sorts it.", result: "", link: "", when: "0 8 * * *", last: now, status: "ok", error: "", ai: false, cost: null }] }, macs: [] };
    await start();
    const only = async (kind, others) => { const page = await onPage(); assert.match(page, new RegExp(`Asked on the ${kind}[\\s\\S]*Reply on the ${kind}`)); for (const k of others) assert.doesNotMatch(page, new RegExp(`Asked on the ${k}`)); };
    await js("level(ALL, null, { id: 'f1', type: 'fin' })");
    await sleep(600);
    await only("result", ["job", "area"]);
    onMessages.quick[0].reply = "A newer reply on the result";
    await js("load()");
    await until("document.getElementById('list').innerText.includes('A newer reply on the result')");
    assert.doesNotMatch(await js("document.getElementById('list').innerText"), /^Ask$/m); // its own box has Send feedback; what was asked there before still shows
    await word("Jobs");
    await sleep(600);
    await press("● Sort new mail");
    await only("job", ["result", "area"]);
    const fresh = (kind, id) => js(`thingFoot("${kind}", "${id}").map((x) => x.make()).filter((x) => x.classList.contains("fresh")).length`);
    assert.deepEqual([await fresh("job", "Sort new mail"), await fresh("area", "home")], [1, 0]);
    await sleep(600);
    await type("on:job:Sort new mail", "How often?");
    await press("Ask");
    await until("document.querySelector('[data-k=\"on:job:Sort new mail\"]').value === ''");
    await until("document.getElementById('list').innerText.includes('You: How often?')"); // the box empties first, the list with the press comes after
    assert.deepEqual(acted.map((x) => [x.id, x.do, x.words]), [["box1", "box-on", "job Sort new mail | How often?"]]);
    const area = await js("thingFoot('area', 'home').map((x) => x.make().innerText).join(' ')");
    assert.match(area, /Asked on the area/);
    assert.doesNotMatch(area, /Asked on the job/);
    assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
    onMessages = null;
  });

  test("a job's buttons: Run now, Turn off asks once more, and one that is off stands under Off and goes on from there", async () => {
    const now = Math.floor(Date.now() / 1000);
    const job = (name, group, press) => ({ id: name, name, group, what: `What ${name} is for.`, result: "", link: "", when: "0 8 * * *", last: now - 7200, status: "ok", error: "", ai: false, cost: null, press });
    jobsShown = { server: { at: now, failed: false, list: [job("Weekly note", "tell", ["run", "pause"]), job("Watch the alerts", "do", [])] }, macs: [] };
    const shot = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/phone-${name}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
    const tap = async (words) => { await sleep(600); await press(words); }; // A tap right after the layout moved does nothing
    await start();
    await word("Jobs");
    await press("● Watch the alerts");
    assert.doesNotMatch(await onPage(), /Run now|Turn off/);
    await press("‹ Jobs");
    await press("● Weekly note");
    await shot("job-buttons");
    await tap("Run now");
    await until("document.getElementById('list').innerText.includes('Hermes says it went well')");
    await tap("Turn off");
    assert.match(await onPage(), /It won't run by itself until you turn it on again\.\s+Yes, turn it off\s+Keep it on/);
    await shot("job-sure");
    await tap("Keep it on");
    assert.deepEqual(jobsPressed.map((p) => p.do), ["run"]);
    await tap("Turn off"); // left open, and the job opened anew: it asks nothing, and says nothing of an earlier press
    await tap("‹ Jobs");
    await tap("● Weekly note");
    assert.doesNotMatch(await onPage(), /It won't run|Hermes says/);
    await tap("Run now");
    await until("document.getElementById('list').innerText.includes('Hermes says it went well')");
    await tap("‹ Jobs");
    await tap("● Weekly note");
    assert.doesNotMatch(await onPage(), /Hermes says/);
    await tap("Turn off");
    await tap("Yes, turn it off");
    await until("/Off\\s[\\s\\S]*Weekly note[\\s\\S]*Turn on/.test(document.getElementById('list').innerText)");
    assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
    await shot("job-paused");
    await tap("Turn on");
    await until("document.getElementById('list').innerText.includes('On again.')");
    assert.deepEqual(jobsPressed.map((p) => [p.id, p.do]), [["Weekly note", "run"], ["Weekly note", "run"], ["Weekly note", "pause"], ["Weekly note", "resume"]]);
    assert.equal(new Set(jobsPressed.map((p) => p.press)).size, 4);
  });

  test("how often: a kind and a time are picked from lists, a dear one asks again, and what is sent is the choice and the time shown", async () => {
    const now = Math.floor(Date.now() / 1000), day = { kind: "day", hours: [8], minute: 0 };
    jobsShown = { server: { at: now, failed: false, list: [{ id: "Weekly note", name: "Weekly note", group: "tell", what: "w", result: "", link: "", when: "0 8 * * *", last: now - 7200, status: "ok", error: "",
      ai: true, asks: "each run", cost: { run: 0.5, month: 15 }, press: ["run", "pause", "often"], why: "A made-up why, long enough to need a second line on a phone that is held upright.",
      often: { kinds: ["hour", "day", "days5", "week"], mins: [], now: day, usual: day, usual_line: "0 8 * * *" } }] }, macs: [] };
    const shot = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/phone-${name}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
    const tap = async (words) => { await sleep(600); await press(words); };
    await start();
    await word("Jobs");
    await press("● Weekly note");
    assert.match(await onPage(), /What starts it\s+The clock: every day 8:00\s+Change\s+It is on\s+Turn off\s+A made-up why/);
    await tap("Change");
    assert.doesNotMatch(await onPage(), /\bSave\b/); // nothing is changed yet
    await tap("+ a time");
    assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
    assert.equal(await js("[...document.querySelectorAll('.starts button, .starts select')].every((e) => e.offsetHeight >= 44)"), true);
    await shot("job-often");
    await tap("Save");
    assert.deepEqual(jobsPressed, []);
    await tap("Yes, $15.00 a month more");
    await until("!document.getElementById('list').innerText.includes('Cancel')");
    assert.deepEqual(jobsPressed.map((p) => [p.id, p.do, p.often, p.was]), [["Weekly note", "often", { kind: "day", hours: [8, 9], minute: 0 }, "0 8 * * *"]]);
  });

  test("a job of the Mac's is turned off from here: the row says it was sent, and a sleeping Mac that it waits", async () => {
    const now = Math.floor(Date.now() / 1000), mine = { id: "mac-look", name: "Made-up job", group: "mac", what: "w", result: "", link: "", when: "0 3 * * 0", last: now - 7200, status: "ok", error: "",
      press: ["pause", "often"], often: { kinds: ["week"], mins: [], now: { kind: "week", day: 0, hours: [3], minute: 0 }, usual: { kind: "week", day: 0, hours: [3], minute: 0 }, usual_line: "0 3 * * 0" } };
    jobsShown = { server: null, macs: [{ machine: "mac", at: null, list: [mine] }] };
    const shot = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/phone-${name}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
    await start();
    await word("Jobs");
    await press("1 job, all fine · show");
    await press("● Made-up job");
    await sleep(600);
    await press("Turn off");
    await sleep(600);
    await press("Yes, turn it off");
    await until("document.getElementById('list').innerText.includes('Sent. The Mac takes it within a minute.')");
    assert.deepEqual(jobsPressed.map((p) => [p.id, p.do]), [["mac-look", "pause"]]);
    assert.match(await onPage(), /To be turned off\s+Turn on/);
    assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
    await shot("job-sent");
    jobsShown = { ...jobsShown, macs: [{ machine: "mac", at: now - 7200, list: [mine] }] };
    await start();
    await word("Jobs");
    await press("1 job, all fine · show").catch(() => {});
    assert.match(await onPage(), /Made-up job/);
    await press("● Made-up job").catch(() => {});
    await sleep(300);
    assert.match(await onPage(), /Waits for the Mac\. It is saved there when the Mac wakes\./);
    await shot("job-waits");
  });

  test("from a card, the word Jobs leads to the list, and Back from a job comes to the list", async () => {
    jobsShown = { server: { at: Math.floor(Date.now() / 1000), failed: false, list: [{ id: "n", name: "Morning note", group: "tell", what: "A made-up job.", result: "Messages", link: "", when: "0 8 * * *", last: 1, status: "ok", error: "", ai: false, cost: null }] }, macs: [] };
    cards = [card("w", { text: "Which day?" })];
    await start();
    await openCard("Which day?");
    await word("Jobs");
    await until("!document.querySelector('.card') && document.getElementById('list').innerText.includes('Morning note')");
    await press("● Morning note");
    assert.match(await onPage(), /‹ Jobs\s+Morning note\s[\s\S]*A made-up job\./);
    await js("history.back()");
    await until("document.getElementById('list').innerText.includes('1 job') && !document.getElementById('list').innerText.includes('A made-up job.')");
  });

  test("a card's words are laid out: the question on top, bold as bold, steps as a list, and a put-off one says until when", async () => {
    const until = new Date(2030, 11, 31, 12).getTime() / 1000;
    cards = [card("w", { kind: "todo", choices: [], text: "**Does it ask?**\nSee https://example.invalid/a and file:///Users/x/mock.html\n1. open it\n2. send it" }),
      card("z", { text: "Later one?", until })];
    await start();
    await openCard("Does it ask?");
    assert.deepEqual(await js(`[document.querySelector('.card h3').innerText, document.querySelectorAll('.card ol li').length, document.querySelector('.card a.web').href]`),
      ["Does it ask?", 2, "https://example.invalid/a"]);
    assert.match(await js(`document.querySelector('.card').innerText`), /file:\/\/\/Users\/x\/mock\.html[\s\S]*opens on the Mac only/);
    assert.doesNotMatch(await js(`document.querySelector('.card').innerText`), /\*\*/);
    cards = [card("n", { kind: "todo", choices: [], text: "3. Third first?\n3. three\n5. five\n<img src=x onerror=alert(1)>" })];
    await start();
    await openCard("3. Third first?");
    assert.deepEqual(await js(`[document.querySelector('.card h3').innerText, [...document.querySelectorAll('.card ol li')].map((l) => l.value), document.querySelectorAll('.card img').length]`), ["3. Third first?", [3, 5], 0]);
    cards = [card("z", { text: "Later one?", until })];
    await start();
    await press("All projects");
    await press("▸ Put off");
    assert.match(await js(`document.getElementById('list').innerText`), /Later one\?[\s\S]*put off until Tue, Dec 31/);
    // A card's line starts with the arrow of a line that opens, not a ring that looks like a box to tick (batch 32)
    assert.deepEqual(await js(`(() => { const m = document.querySelector('#list .row[data-id="z"]').firstElementChild;
      return [getComputedStyle(m, '::before').content, getComputedStyle(m).borderTopWidth]; })()`), ['"›" / ""', "0px"]);
  });

  for (const at of WIDTHS) describe(`at ${at} px`, () => {
    before(() => { width = at; });

    test("Move in the queue: every row and button fits, also with a very long title, and what it changes stands above Save", async (t) => {
      const long = "A made-up topic with a title that goes on and on, and averyveryverylongwordwithoutanyspaceinitatall";
      const planned = (n, title) => topic(`${n}`.repeat(16), "planned", { title, place: n, time: { left: "", walk: [0, n, 1, 2] } });
      projects = [{ project: "Recipe site", queue: true, open: OPEN, done: 0, state: "planned", first: "", sessions: [], cards: [], topics: [planned(1, "Print the labels"), planned(2, long), planned(3, "Sort the spoons"), planned(4, "Paint the shelf"),
        topic("held", "blocked", { title: "Hang the door", waiting: { why: "", on: "Print the labels", until: null } })] }];
      t.after(() => js("localStorage.removeItem('gi-view')").catch(() => {}));
      const own = width;
      for (width of at < 700 ? [320, at] : [at]) {
        await start();
        await js(`localStorage.setItem("gi-view", ${q(JSON.stringify({ on: "", draft: { what: "topic", group: "queue" } }))})`);
        await start();
        if (width < 700) await press("All projects");
        await press("Move");
        const first = await js("[...document.querySelectorAll('.ed')].map((r) => r.innerText.replace(/\\s+/g, ' '))");
        assert.equal(first.length, 4);
        await js("[...document.querySelectorAll('.ed')][3].querySelector('button').click()");
        assert.match(await js("[...document.querySelectorAll('.save')].find((d) => /Cancel/.test(d.innerText))?.innerText ?? ''"), /Paint the shelf: [\s\S]*, was [\s\S]*Hang the door waits for Print the labels, so it comes later too\.[\s\S]*Save this order[\s\S]*Cancel/);
        assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
        const out = await js("[...document.querySelectorAll('.ed, .ed *, .save *')].filter((e) => { const r = e.getBoundingClientRect(); return r.width && (r.left < 0 || r.right > innerWidth + 0.5); }).map((e) => e.outerHTML.slice(0, 80))");
        assert.deepEqual(out, []);
        const small = await js("[...document.querySelectorAll('.ed button, .save button')].map((b) => [b.innerText, Math.round(b.getBoundingClientRect().width), Math.round(b.getBoundingClientRect().height)]).filter(([, w, h]) => w < 36 || h < 40)");
        assert.deepEqual(small, []);
        assert.ok(await js("[...document.querySelectorAll('.ed .t')].every((t) => t.getBoundingClientRect().width >= 90)"), "room for the title");
        if (process.env.SHOTS) writeFileSync(`${process.env.SHOTS}/move-${width}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
      }
      width = own;
    });

    test("a Start that waits for its turn: between Working now and Planned, with its reason, and nothing sticks out", async (t) => {
      const long = "A made-up topic with a title that goes on and on, and averyveryverylongwordwithoutanyspaceinitatall", at_ = Date.now() / 1000;
      const waits = (n, title, line) => topic(`${n}`.repeat(16), "planned", { title, line, place: n, begins: at_ - 100 + n, turn: "waits", time: { left: "1 build left", walk: [0, n, 1, 2] } });
      projects = [{ project: "Garden shop", queue: true, open: OPEN, done: 0, state: "works", first: "", sessions: [], cards: [], topics: [topic("busy", "works", { title: "Opening hours" }),
        waits(1, "Find a plant", "after Opening hours: both change garden-shop"), waits(2, long, `after ${long}: both change garden-shop. That one stopped with something left`), topic("3".repeat(16), "planned", { title: "Sort the spoons", place: 3 })] }];
      t.after(() => js("localStorage.removeItem('gi-view')").catch(() => {}));
      const own = width;
      for (width of at < 700 ? [320, at] : [at]) {
        await start();
        await js(`localStorage.setItem("gi-view", ${q(JSON.stringify({ on: "", draft: { what: "topic", group: "queue" } }))})`);
        await start();
        if (width < 700) await press("All projects");
        const words = await js("document.body.innerText");
        assert.match(words, /2 more begin by themselves, while Overview is open\.[\s\S]*Opening hours[\s\S]*Begins by itself[\s\S]*Find a plant[\s\S]*after Opening hours: both change garden-shop[\s\S]*Planned, in this order[\s\S]*Sort the spoons/i);
        assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
        if (process.env.SHOTS) writeFileSync(`${process.env.SHOTS}/begins-${width}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
      }
      width = own;
    });

    test("the desk's line-up: what runs on top, steps under a line on a press, and nothing sticks out", async (t) => {
      const long = "A made-up topic with a title that goes on and on, and averyveryverylongwordwithoutanyspaceinitatall", at_ = Date.now() / 1000;
      const steps = [{ id: "a", n: 1, name: "Step 1: The frame", done: true }, { id: "b", n: 2, name: `Step 2: ${long}`, done: false, work: "about 1 hour" }, { id: "c", n: 0, name: "Review", done: false, work: "about 15 min" }];
      const one = (id, state, more) => topic(id, state, { steps, place: 1, sessions: [], ...more });
      projects = [{ project: "Recipe site", queue: true, open: OPEN, done: 0, state: "works", first: "", sessions: [], cards: [], wishes: 12,
        runs: [{ kind: "tests", for: ["Print the labels", long], since: at_ - 300, usual: 14 }, { kind: "queued", for: ["Sort the spoons"], since: null, usual: 14 }],
        topics: [one("w1", "works", { title: "Print the labels", sessions: [{ name: "x", state: "works", step: 2, role: "impl" }], time: { left: "1 build left", mins: 75, due: at_ + 900, after: 30, now: { role: "build", since: at_ - 720, usual: 28, long: 40 } } }),
          one("w2", "works", { title: long, sessions: [{ name: "y", state: "works", step: 2, role: "review" }], time: { left: "1 build left", mins: 75, due: at_ - 1500, after: 30, now: { role: "review", since: at_ - 2460, usual: 16, long: 20 } } }),
          one("d1", "stopped", { title: "Hang the door", after: long, time: { left: "built and reviewed; the tests of everything, then it goes live", mins: 30 } }),
          one("p1", "planned", { title: "Sort the spoons", time: { left: "1 build left", mins: 75 } }), one("p2", "planned", { title: "Paint the shelf", place: 2, time: { left: "1 build left", mins: 75 } })] }];
      const job = (id, name, more = {}) => ({ id, name, group: "do", status: "ok", when: "30 0 * * *", press: ["run"], next: null, last: null, before: [], ...more });
      jobsShown = { server: { at: at_, failed: false, list: [job("a", long, { running: true, since: at_ - 900, by: "you", usual: 120 }), job("b", long, { next: at_ + 60, usual: 400, status: "failed" }), job("c", "Sweep", { when: "*/5 * * * *" })] }, macs: [] };
      projects[0].checks = [[at_, 3], [at_ + 86400, 1]];
      t.after(() => { machineAt = null; return js("localStorage.removeItem('gi-view')").catch(() => {}); });
      const own = width;
      for (width of at < 700 ? [320, at, 430] : [at]) {
        await start();
        await js(`localStorage.setItem("gi-view", ${q(JSON.stringify({ on: "", draft: { what: "topic", group: "queue" } }))})`);
        await start();
        if (width < 700) await press("All projects");
        await js("document.querySelector('#list .row[data-id=\"topic:w1\"]').click()");
        await js("[...document.querySelectorAll('#list .row')].find((b) => b.innerText.includes('you pressed Run now')).click()"); // unfolds, as a topic does
        const words = await js("document.getElementById('list').innerText.replace(/\\s+/g, ' ')");
        for (const said of ["Started by you, ", "It stays here 10 minutes after it ends, with how it went.", "4 things run now, 2 take longer than usual", "a job, you pressed Run now · 15 min so far, usually about 2 min", "By the clock · next ", "Then 1 more for the desk, about 30 min of work.", "about 15 min left", "Open its page", "waits for its turn", "after A made-up", "1 more", "Small wishes, built together · 12"]) assert.ok(words.includes(said), `${said} in ${words}`);
        assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
        assert.deepEqual(await js("[...document.querySelectorAll('#list *')].filter((e) => { const r = e.getBoundingClientRect(); return r.width && (r.left < 0 || r.right > innerWidth + 0.5); }).map((e) => e.outerHTML.slice(0, 80))"), []);
        assert.ok(await js("document.querySelector('.insteps .link').getBoundingClientRect().height >= 40"), "room for a finger");
        await js("[...document.querySelectorAll('#list .fold')].find((b) => b.innerText.includes('By the clock')).click()");
        const clock = await js("document.getElementById('list').innerText.replace(/\\s+/g, ' ')");
        for (const said of ["Until tomorrow evening", "one isn't well", "failed last time · about 7 min", "The desk checks: 3 things on ", "1 small job runs every hour or more often: all well.", "Open Jobs"]) assert.ok(clock.includes(said), `${said} in ${clock}`);
        assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
        assert.deepEqual(await js("[...document.querySelectorAll('#list *')].filter((e) => { const r = e.getBoundingClientRect(); return r.width && (r.left < 0 || r.right > innerWidth + 0.5); }).map((e) => e.outerHTML.slice(0, 80))"), []);
        assert.deepEqual(await js("[...document.querySelectorAll('button.step, button.row')].map((b) => Math.round(b.getBoundingClientRect().height)).filter((h) => h < 40)"), []);
        assert.deepEqual(await js("[...document.querySelectorAll('button.step')].map((b) => [getComputedStyle(b).borderTopStyle, b.querySelector('.t').getBoundingClientRect().width >= 90, Math.round(b.getBoundingClientRect().width) > innerWidth / 4])"), [["none", true, true]]);
        if (process.env.SHOTS) writeFileSync(`${process.env.SHOTS}/clock-${width}.jpg`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true, format: "jpeg", quality: 40 })).data, "base64"));
        if (process.env.SHOTS) writeFileSync(`${process.env.SHOTS}/line-up-${width}.jpg`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true, format: "jpeg", quality: 40 })).data, "base64"));
        machineAt = new Date(Date.now() - 3 * 3600e3).toISOString(); // asleep: what was last heard, and nothing counts on
        await start();
        if (width < 700) await press("All projects");
        const off = await js("document.getElementById('list').innerText.replace(/\\s+/g, ' ')");
        assert.ok(off.includes("Your Mac is off or asleep This is as it was last heard") && !off.includes("run now") && !off.includes("Tests of everything"), off);
        assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
        if (process.env.SHOTS) writeFileSync(`${process.env.SHOTS}/line-up-off-${width}.jpg`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true, format: "jpeg", quality: 40 })).data, "base64"));
        machineAt = null;
      }
      width = own;
    });

    // One card after another
    const PLAIN = "Read me.\n\nThat is all.";
    const seven = () => [card("q1"), card("q2"), card("q3"), card("p1", { kind: "plan", title: "Hall", text: "Plan 1 is ready", choices: [], plan: true }),
      card("p2", { kind: "plan", title: "Shed", text: "Plan 2 is ready", choices: [], plan: true }), card("t1", { kind: "todo", choices: ["did it"], text: "Try the tap?" }), card("q4")];
    /** A row over these, opened by a tap on `first`; an answer waits `ms` for Undo. */
    async function row(list, first = "Question q1?", ms = 60000) {
      cards = list;
      plans = { p1: PLAIN, p2: PARTS };
      await start();
      await js(`hold.ms = ${ms}`);
      await press("All projects");
      await press("5 more from").catch(() => {}); // five more than three lie behind a fold
      await press(first);
      await sleep(600);
    }
    const here = () => js(`document.querySelector('.card[data-card]')?.dataset.card ?? null`);
    const nth = () => js(`document.querySelector('.rowbar .nth')?.innerText ?? null`);
    const strip = () => js(`document.querySelector('.held')?.innerText.replace(/\\s+/g, ' ') ?? ''`);
    const rest = () => sleep(750); // A card that came by itself takes no tap for a moment
    const answer = () => js(`(document.querySelector('.card[data-card] .bar button') ?? document.querySelector('.card[data-card] .btns button')).click()`);
    const bar = (label) => js(`[...document.querySelectorAll('.rowbar button')].find((b) => b.innerText === ${q(label)}).click()`);
    const undo = () => js(`document.querySelector('.held button').click()`);
    const gone = () => sent.filter((s) => s.do !== "seen").map((s) => s.id); // opening a talk or a topic says "seen"; no answer
    const posted = (n) => (async () => { for (let i = 0; i < 100 && sent.length < n; i++) await sleep(50); assert.equal(sent.length, n, JSON.stringify(gone())); })();

    test("row: seven cards of every kind are gone through from one tap, each answer once and on its own card", async () => {
      await row(seven(), "Question q1?", 200);
      const seen = [];
      for (let i = 1; i <= 7; i++) {
        assert.equal(await nth(), `${i} of 7`);
        await until("!document.getElementById('list').innerText.includes('Loading the plan')");
        seen.push(await here());
        assert.equal(await js("document.documentElement.scrollWidth <= innerWidth"), true);
        await answer();
        await rest();
      }
      await posted(7);
      assert.deepEqual(gone(), seen);
      assert.equal(new Set(seen).size, 7);
      assert.match(await onPage(), /7 answered/);
    });

    test("row: a double tap on an answer, on Skip and on Approve touches one card only", async () => {
      await row(seven());
      await js(`(() => { const tap = () => document.querySelector('.card[data-card] .btns button').click(); tap(); tap(); })()`);
      assert.equal(await nth(), "2 of 7");
      await rest();
      await js(`(() => { const tap = () => [...document.querySelectorAll('.rowbar button')].find((b) => b.innerText === 'Skip').click(); tap(); tap(); })()`);
      assert.equal(await nth(), "3 of 7");
      await rest();
      for (let i = 0; i < 3; i++) { await bar("Skip"); await rest(); } // on to the first plan
      await until("document.querySelector('.card .bar button') !== null");
      await js(`(() => { document.querySelector('.card .bar button').click(); document.querySelector('.card .bar button')?.click(); })()`);
      assert.equal(await nth(), "7 of 7");
      await js("release()");
      await posted(2);
      assert.deepEqual(gone().sort(), ["p1", "q1"]);
    });

    test("row: Undo sends nothing, and the card is as it was, with its marks and words", async () => {
      await row(seven(), "Shed");
      await until("document.querySelector('.part') !== null");
      await press("+ note");
      await type("v:p2:0", "Not like this");
      await answer();
      assert.match(await strip(), /Shed/);
      assert.notEqual(await here(), "p2");
      await undo();
      assert.deepEqual([await here(), await nth()], ["p2", "1 of 7"]);
      assert.equal(await js(`document.querySelector('[data-k="v:p2:0"]').value`), "Not like this");
      assert.ok((await buttons()).includes("− note"));
      await sleep(300);
      assert.deepEqual(gone(), []);
    });

    test("row: two answers close together, a slow server and one that refuses: none is lost", async () => {
      await row(seven());
      slow = 1200;
      refused = { q1: "It is a private card. Answer it on the Mac." };
      await answer();
      await rest();
      await answer();
      await rest();
      await answer();
      await js("release()");
      await posted(3);
      assert.deepEqual(gone(), ["q1", "q2", "q3"]);
      await until("document.querySelector('.held')?.innerText.includes('Not saved')", 9000);
      assert.match(await strip(), /Question q1\?.*private card/);
      await js(`document.querySelector('.held button').click()`);
      assert.equal(await here(), "q1");
      await rest();
      for (let i = 0; i < 6 && !(await onPage()).includes("answered"); i++) { await bar("Skip"); await rest(); }
      assert.match(await onPage(), /2 answered[\s\S]*1 not saved/);
    });

    test("row: a page that is left sends the held answer at once", async () => {
      await row(seven());
      await answer();
      assert.deepEqual(gone(), []);
      await js(`dispatchEvent(new Event("pagehide"))`);
      await posted(1);
      assert.deepEqual(gone(), ["q1"]);
    });

    test("row: answered on the Mac, a new one and one that turns private: the row goes on", async () => {
      await row(seven());
      await type("w:q1", "half a thought");
      cards = [...cards.slice(1).map((c) => (c.id === "q3" ? { ...c, private: true } : c)), card("q9")];
      await js("load()");
      await until("document.getElementById('list').innerText.includes('gone from the list')");
      assert.match(await onPage(), /half a thought/);
      assert.equal(await nth(), "1 of 7");
      await press("Next");
      await rest();
      assert.deepEqual([await here(), await nth()], ["q2", "1 of 6"]);
      await answer();
      await rest();
      assert.equal(await here(), "t1"); // q3 is private now
    });

    test("row: Skip, Previous, the phone's back, a reload and the topic link, from the middle of a row", async () => {
      projects = [{ project: "paint", queue: false, open: OPEN, done: 0, state: "needs", first: "x", sessions: [], cards: [], topics: [topic("asks", "needs", { cards: ["q2"] })] }];
      await row(seven());
      await type("w:q1", "kept words");
      await bar("Skip");
      await rest();
      assert.deepEqual([await here(), await nth()], ["q2", "2 of 7"]);
      await js(`document.querySelector('.card .link.its').click()`);
      await until("document.getElementById('list').innerText.includes('Topic asks')");
      await js("history.back()");
      await until("document.querySelector('.rowbar') !== null");
      assert.deepEqual([await here(), await nth()], ["q2", "2 of 7"]);
      await call("Page.reload");
      await until("document.querySelector('.rowbar') !== null && document.querySelector('.card[data-card]') !== null");
      assert.deepEqual([await here(), await nth()], ["q2", "2 of 7"]);
      await js("hold.ms = 60000");
      await rest();
      await bar("Previous");
      assert.deepEqual([await here(), await js(`document.querySelector('[data-k="w:q1"]').value`)], ["q1", "kept words"]);
      await js("history.back()");
      await until("document.querySelector('.rowbar') === null");
      assert.equal(await js("history.state.proj"), 0);
    });

    test("row: from a view, a project and a topic; from the search or one card alone, none", async () => {
      const paint = () => [card("q1"), card("q2"), card("o1", { project: "garden" })];
      projects = [{ project: "paint", queue: false, open: OPEN, done: 0, state: "needs", first: "x", sessions: [], cards: [], topics: [topic("asks", "needs", { cards: ["q1", "q2"] })] },
        { project: "garden", queue: false, open: OPEN, done: 0, state: "needs", first: "x", sessions: [], cards: [], topics: [] }];
      cards = paint();
      await start();
      await press("paint");
      await press("Question q1?");
      await sleep(600);
      assert.equal(await nth(), "1 of 2");
      await start();
      await press("paint");
      await press("Question q1?");
      await sleep(600);
      await js(`document.querySelector('.card .link.its').click()`);
      await until("document.getElementById('list').innerText.includes('Topic asks')");
      await press("Question q2?");
      await sleep(600);
      assert.equal(await nth(), "1 of 2");
      views = [{ ...START[0], name: "Mine", what: "question", status: "needs", group: "none" }];
      await start();
      await press("All projects");
      await press("Mine");
      await press("? Question q1?");
      await sleep(600);
      assert.equal(await nth(), "1 of 3");
      await start();
      await js(`(() => { const s = document.getElementById("search"); s.value = "q1"; s.dispatchEvent(new Event("input")); })()`);
      await press("Question q1?");
      assert.equal(await nth(), null);
      cards = [card("q1")];
      await js("localStorage.clear()");
      await start();
      await openCard("Question q1?");
      assert.equal(await nth(), at < 700 ? null : null);
      await js("hold.ms = 60000");
      await answer();
      await until("document.querySelector('.held') !== null"); // alone: back to the list, with Undo
      await undo();
      await until("document.querySelector('.card[data-card=q1]') !== null");
      assert.deepEqual(gone(), []);
    });

    test("row: the end's numbers fit what was done, with the Mac asleep too, and Go through the skipped", async () => {
      machineAt = "2026-01-01T00:00:00Z";
      await row([card("q1"), card("q2"), card("q3"), card("secret", { private: true })]);
      await answer();
      await rest();
      await js(`[...document.querySelectorAll('.card .foot button')].find((b) => b.innerText === 'Put off').click()`);
      await press("1 week");
      await rest();
      await bar("Skip");
      const end = await onPage();
      assert.match(end, /1 answered, 1 put off, 1 skipped[\s\S]*Question q3\?[\s\S]*1 private card[\s\S]*Mac is asleep/, end);
      await rest();
      await press("Go through the 1 skipped");
      assert.equal(await here(), "q3");
    });

    // What could still go wrong with the held answer
    const middle = (code) => js(`(() => { const r = (${code}).getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()`);

    test("hold: a double tap on the answer of a card alone opens nothing in the list it goes back to", async () => {
      cards = [...Array(14)].map((_, i) => card(`m${i}`, { project: null }));
      await start();
      await js(`hold.ms = 60000`);
      await press("All projects");
      await js(`[...open].forEach((k) => open.delete(k)); level(ALL, null, { id: "m13", type: "card" })`);
      await sleep(600);
      await js(`window.under = null; document.addEventListener("pointerdown", (e) => { window.under = e.target.closest("button")?.dataset.id ?? null; }, true)`);
      await js("level(ALL)");
      const line = await middle(`document.querySelector('${at < 700 ? "#left" : "#side"} button.row')`);
      await js(`level(ALL, null, { id: "m13", type: "card" })`);
      await sleep(600);
      const now = await middle(`document.querySelector('.card[data-card] .btns button')`);
      for (const [px, py] of [now, line]) { // the second half of the tap, on a line of the list
        for (const kind of ["mousePressed", "mouseReleased"]) await call("Input.dispatchMouseEvent", { type: kind, x: px, y: py, button: "left", clickCount: 1 });
        await sleep(120);
      }
      assert.ok(await js("window.under"), "the second tap was not on a line");
      await sleep(400);
      assert.equal(await js("leaf"), null);
      assert.equal(await js("held.length"), 1);
      await js("release()");
      await posted(1);
      assert.deepEqual(gone(), ["m13"]);
    });

    test("hold: a refused answer is told with its card and why, also when the next ones are answered at once", async () => {
      await row(seven());
      refused = { q1: "It was already answered, or closed." };
      await answer();
      await rest();
      await answer(); // q1 goes, and is refused
      await until("lostPress !== null");
      assert.match(await said(), /already answered.*Question q1\?/);
      await rest();
      await answer(); // the reason isn't gone with the next answer
      await js("release()");
      await until("!held.length");
      assert.match(await strip(), /Question q1\?.*already answered/);
    });

    test("hold: saved, and only the reply was lost: it isn't called not saved", async () => {
      await row(seven());
      await js("window.real = fetch; window.fetch = async (...a) => { const r = await real(...a); if (a[0] === '/answer') throw new Error('lost'); return r; }");
      pressed = [{ id: "x1", card: "q1", do: "answer", text: "red", at: new Date().toISOString(), state: "waiting", why: null }];
      await answer();
      await js("release()");
      await until("!held.length");
      await until("!data.cards.some((c) => c.id === 'q1')");
      await sleep(200);
      assert.equal(await strip(), "");
      await js("window.fetch = real");
      for (let i = 0; i < 6; i++) { await rest(); await bar("Skip"); }
      assert.match(await onPage(), /1 answered, 6 skipped/);
    });

    test("hold: a card that turns private while its answer waits is not named any more", async () => {
      await row(seven());
      refused = { q1: "It is a private card. Answer it on the Mac." };
      await answer();
      cards = cards.map((c) => (c.id === "q1" ? { ...c, private: true, text: "" } : c));
      await js("load()");
      await until("data.cards.find((c) => c.id === 'q1').private");
      assert.doesNotMatch(await strip(), /Question q1/);
      await js("release()");
      await until("!held.length");
      assert.doesNotMatch(await strip(), /Question q1/);
      assert.match(await strip(), /private card/);
    });

    test("hold: closed on the Mac while typed words wait: Undo gives the words back", async () => {
      await row(seven());
      await type("w:q1", "a long thought");
      await js(`document.querySelector('.card .send button').click()`);
      cards = cards.slice(1);
      await js("load()");
      await until("!data.cards.some((c) => c.id === 'q1')");
      await undo();
      assert.match(await onPage(), /a long thought/);
      assert.deepEqual(gone(), []);
    });

    test("row: a card that comes in at the end is new, not skipped", async () => {
      await row([card("q1"), card("q2")]);
      await answer();
      await rest();
      await answer();
      cards = [...cards, card("q9")];
      await js("load()");
      await until("data.cards.some((c) => c.id === 'q9')");
      assert.match(await onPage(), /2 answered, 1 new/);
      await rest();
      await press("Go through the 1 new");
      assert.equal(await here(), "q9");
    });

    test("hold: the strip of a card alone doesn't lie over a plan's Approve", async () => {
      await row(seven());
      await js(`level(ALL, null, { id: "q1", type: "card" })`);
      await sleep(600);
      await answer();
      await sleep(300);
      await js(`level(ALL, null, { id: "p2", type: "card" })`);
      await until("document.querySelector('.card .bar button') !== null");
      await js(`document.querySelector('.card[data-card]').firstElementChild.style.marginBottom = "1200px"`); // as long as a long plan
      await sleep(200);
      const [bottom, top] = await js(`[document.querySelector('.card .bar').getBoundingClientRect().bottom, document.getElementById('held').getBoundingClientRect().top]`);
      assert.ok(bottom <= top, `${bottom} ${top}`);
      await js("release()");
    });

    test("hold: the page is thrown away while typed words wait: they go once; refused then, the card is back with them", async () => {
      await row(seven());
      await type("w:q1", "sent once");
      await js(`document.querySelector('.card .send button').click()`);
      await call("Page.reload");
      await posted(1);
      assert.deepEqual(sent.map((s) => [s.id, s.words]), [["q1", "sent once"]]);
      await until("document.querySelector('.card[data-card]') !== null");
      await sleep(300);
      assert.equal(sent.length, 1);
      await js("hold.ms = 60000");
      const second = await here();
      refused = { [second]: "Hermes can't save it now." }; // as with no network: the page isn't there to hear it
      await type(`w:${second}`, "not lost");
      await js(`document.querySelector('.card .send button').click()`);
      await call("Page.reload");
      await posted(2);
      await until("document.querySelector('.rowbar') !== null");
      await js(`level(ALL, null, { id: ${q(second)}, type: "card" })`);
      await until(`document.querySelector('[data-k="w:${second}"]')?.value === "not lost"`);
    });

    test("hold: a talk is opened while an answer waits: Undo and Back, and the words typed there stay", async () => {
      boxes = [{ id: "bx", project: "paint", pressed: [], quick: [{ of: "say:q1", text: "How many tins?", at: new Date().toISOString(), state: "done", why: "", reply: "Four.", reply_at: new Date().toISOString(), needs: "" }] }];
      projects = [{ project: "paint", queue: false, open: OPEN, done: 0, state: "needs", first: "x", sessions: [], cards: [], topics: [] }];
      await row(seven());
      await answer();
      await js("history.back()");
      await until("document.querySelector('.rowbar') === null");
      await js(`openTalk("paint", "say:q1")`);
      await until("document.querySelector('[data-k^=\"say:\"]') !== null");
      const key = await js(`document.querySelector('[data-k^="say:"]').dataset.k`);
      await type(key, "and brushes?");
      assert.match(await strip(), /You answered/);
      await js("history.back()");
      await sleep(400);
      assert.deepEqual(gone(), []);
      await undo();
      await until("document.querySelector('.card[data-card=q1]') !== null");
      assert.equal(await js(`drafts[${q(key)}]`), "and brushes?");
      assert.deepEqual(gone(), []);
    });

    if (at >= 700) test("row: unfolded, the card that opens by itself starts one", async () => {
      cards = [card("q1"), card("q2"), card("q3")];
      await start();
      await js("hold.ms = 60000");
      await sleep(600);
      assert.equal(await nth(), "1 of 3");
      await answer();
      assert.deepEqual([await nth(), await here()], ["2 of 3", "q2"]);
    });

    // two earlier stories: a message to the agent, under Messages
    const typeTask = (words) => js(`(() => { const t = document.getElementById("task"); t.value = ${q(words)}; t.dispatchEvent(new Event("input")); })()`);
    const click = (id) => js(`document.getElementById(${q(id)}).click()`);
    const box = () => js(`({ open: !document.getElementById("adding").hidden, words: document.getElementById("task").value, off: document.getElementById("add").disabled,
      note: document.getElementById("note").innerText, wide: document.documentElement.scrollWidth <= innerWidth })`);
    const word = (name) => js(`[...document.querySelectorAll('#words button')].find((b) => b.innerText.startsWith(${q(name)})).click()`);
    const tabs = () => js(`[...document.querySelectorAll('#words button')].map((b) => [b.firstChild.textContent, b.querySelector(".n")?.textContent].filter(Boolean).join(" "))`);
    const chat = () => js(`document.getElementById("chat").innerText`);
    const pairs = () => js(`[...document.querySelectorAll('#chat .say')].map((e) => e.innerText)`);
    const wide = () => js("document.documentElement.scrollWidth - document.documentElement.clientWidth");
    async function fresh() {
      await js("localStorage.clear()").catch(() => {});
      await start();
      await js("localStorage.clear()");
      await start();
    }
    async function openBox() {
      cards = [card("a")];
      await fresh();
      await word("Messages");
    }

    test("Send sends the words once, empties the box, and they are in the chat", async () => {
      await openBox();
      assert.deepEqual(await box(), { open: true, words: "", off: true, note: "", wide: true });
      await typeTask("Buy a hose");
      await click("add");
      await click("add");
      await until("document.getElementById('note').innerText.startsWith('Sent. The reply comes here')");
      assert.deepEqual(adds.map((a) => a.words), ["Buy a hose"]);
      assert.equal((await box()).words, "");
      await until("document.getElementById('chat').innerText.includes('Sorting it')");
      assert.match(await chat(), /Buy a hose[\s\S]*Sorting it: a few minutes[\s\S]*Robo/);
    });

    test("the box is on Messages only, always open, and nothing says + Task or You and Hermes", async () => {
      cards = [card("a")];
      await fresh();
      assert.deepEqual([(await box()).open, await tabs()], [false, ["Projects 1", "Messages"]]);
      await word("Messages");
      assert.equal((await box()).open, true);
      assert.deepEqual(await js(`[document.getElementById("task").placeholder, document.getElementById("add").innerText]`), ["Message agent", "Send"]);
      assert.doesNotMatch(await js("document.body.innerText"), /\+ Task|You and Hermes/);
      await js(`(() => { const s = document.getElementById("search"); s.value = "a"; s.dispatchEvent(new Event("input")); })()`);
      assert.deepEqual([(await box()).open, await js("document.getElementById('chat').hidden")], [false, true]);
    });

    test("words that weren't sent stay, through a reload too, and go again under the same id", async () => {
      await openBox();
      addReply = [502, "Not sent. Hermes's dashboard is down."];
      await typeTask("Buy a hose");
      await click("add");
      await until("document.getElementById('note').innerText.startsWith('Not sent')");
      assert.equal((await box()).words, "Buy a hose");
      await start();
      assert.deepEqual([(await box()).open, (await box()).words], [true, "Buy a hose"]); // it opens on Messages
      addReply = null;
      await click("add");
      await until("document.getElementById('note').innerText.startsWith('Sent')");
      assert.equal(adds[1].id, adds[0].id);
      await typeTask("Buy a hose");
      await click("add");
      await until(`document.getElementById('task').value === ""`);
      assert.notEqual(adds[2].id, adds[0].id);
    });

    test("with no reply it says it may have been sent, and keeps the words", async () => {
      await openBox();
      answering = false;
      await js("AbortSignal.timeout = ((real) => () => real.call(AbortSignal, 300))(AbortSignal.timeout)");
      await typeTask("Buy a hose");
      await click("add");
      await until("document.getElementById('note').innerText.includes('may have been sent')");
      assert.deepEqual([(await box()).words, (await box()).off], ["Buy a hose", false]);
    });

    const SAYS = ["Sorting it: a few minutes", "On your list: Home, due tomorrow", "In the Home backlog: no date, so it is not on today’s list",
      "Looking it up", "About an hour.", "Do you want this answered, or kept as a task?", "Not sorted yet: still in the Inbox"];

    test("each kind of reply is under its words with the agent's name, and HTML in it is only text", async () => {
      talk = SAYS.map((says, i) => message(`m${i}`, says.startsWith("Do you") ? "asks" : "waiting", says, `Said ${i}`,
        says.startsWith("Do you") ? { url: "https://example.org/task/m5", words: "Open it in Todoist" } : null));
      talk.push(message("x", "answered", "<img src=x onerror=alert(1)><b>bold</b>", "A very long word ".repeat(20) + "x".repeat(200), { url: "javascript:alert(1)", words: "not a link" }));
      await fresh();
      await word("Messages");
      await press("x").catch(() => {});
      await js(`[...document.querySelectorAll('#chat button')].find((b) => b.innerText.includes("earlier")).click()`);
      const all = await chat();
      SAYS.forEach((says, i) => assert.ok(all.includes(`Said ${i}`) && all.includes(says), says));
      assert.equal(await js("document.querySelectorAll('#chat .reply').length"), 8);
      assert.deepEqual(await js("[...new Set([...document.querySelectorAll('#chat .reply .st')].map((e) => e.innerText))]"), ["Robo"]);
      assert.match(all, /<img src=x onerror=alert\(1\)><b>bold<\/b>/);
      assert.equal(await js("document.querySelectorAll('#chat img, #chat b').length"), 0);
      assert.deepEqual(await js("[...document.querySelectorAll('#chat a')].map((a) => [a.innerText, a.getAttribute('href')])"), [["Open it in Todoist", "https://example.org/task/m5"]]);
      assert.equal(await wide(), 0);
    });

    test("the box is above the messages, the newest right under it, older ones after", async () => {
      talk = [message("1"), message("2"), message("3")];
      await openBox();
      await until("document.querySelectorAll('#chat .say').length === 3");
      assert.deepEqual(await pairs(), ["Words 3", "Words 2", "Words 1"]);
      assert.equal(await js(`document.getElementById("adding").getBoundingClientRect().bottom <= document.querySelector("#chat .say").getBoundingClientRect().top`), true);
    });

    test("the last three show, and an older one the agent asks about; the number on Messages is how many it asks about", async () => {
      cards = [card("a")];
      talk = [message("1"), message("2", "asks"), message("3"), message("4"), message("5"), message("6")];
      await fresh();
      await until("document.querySelectorAll('#words .n').length === 2");
      assert.deepEqual(await tabs(), ["Projects 1", "Messages 1"]);
      assert.equal(await js("document.querySelectorAll('#words .n.soft').length"), 0); // yellow, as on Projects
      await word("Messages");
      assert.deepEqual(await pairs(), ["Words 6", "Words 5", "Words 4", "Words 2"]);
      assert.match(await chat(), /Show 2 earlier$/);
      await js(`document.querySelector('#chat button').click()`);
      assert.deepEqual(await pairs(), [6, 5, 4, 3, 2, 1].map((n) => `Words ${n}`));
      talk = talk.map((m) => ({ ...m, state: "done" }));
      await js("loadTalk()");
      assert.deepEqual(await tabs(), ["Projects 1", "Messages"]);
    });

    test("a reply that comes while a message is being typed costs no letter and leaves the cursor", async () => {
      talk = [message("1", "waiting", "Looking it up")];
      await openBox();
      await typeTask("Buy a hose");
      await js(`(() => { const t = document.getElementById("task"); t.focus(); t.setSelectionRange(3, 3); window.box = t; })()`);
      talk = [message("1", "answered", "About an hour.")];
      await js("loadTalk()");
      assert.match(await chat(), /About an hour\./);
      assert.deepEqual(await js(`[document.activeElement === window.box, window.box.value, window.box.selectionStart]`), [true, "Buy a hose", 3]);
    });

    test("with no list from /waiting, the chat, its replies, the box and the number still show", async () => {
      noList = true;
      talk = [message("1", "asks", "Answer it, or keep it?")];
      await js("localStorage.clear()").catch(() => {});
      await call("Page.navigate", { url: `http://127.0.0.1:${server.address().port}/` });
      await until("document.readyState === 'complete' && document.querySelectorAll('#chat > *').length > 0");
      await js("localStorage.clear()");
      assert.deepEqual(await tabs(), ["Projects", "Messages 1"]);
      await word("Messages");
      assert.match(await chat(), /Words 1[\s\S]*Answer it, or keep it\?/);
      assert.equal((await box()).open, true);
      await typeTask("Buy a hose");
      await click("add");
      await until("document.getElementById('note').innerText.startsWith('Sent')");
    });

    test("a plan in the form is drawn part by part", async () => {
      await openPlan(`Why.\n\n${PARTS}\n\n${CHOICES}`);
      assert.match(await onPage(), /First part[\s\S]*Which host\?/);
      assert.ok((await buttons()).includes("Arecommended"));
      await press("Approve");
      await until(`${q("x")} && !document.getElementById('list').innerText.includes('First part')`);
      await until("document.getElementById('said').innerText.startsWith('Saved')"); // it leaves the list before it is sent
      assert.equal(sent[0].words, "Approved. Which host? A");
    });

    // find 1: words the parts form would not draw
    for (const [name, text] of [
      ["text under Parts before the first part", `## Parts\n\nWARNING\n\n### One\nx`],
      ["a second Parts", `${PARTS}\n\n## Parts\n\n### Three\nWARNING`],
      ["a second Choices", `${PARTS}\n\n${CHOICES}\n\n## Choices\n\n### WARNING?\n- yes\n- no`],
      ["text under Choices before the first question", `${PARTS}\n\n## Choices\n\nWARNING\n\n### Which?\n- A\n- B`],
      ["a line under a question that is no answer", `${PARTS}\n\n## Choices\n\n### Which?\nWARNING\n- A\n- B`],
      ["the second line of an answer", `${PARTS}\n\n## Choices\n\n### Which?\n- A\n  WARNING\n- B`],
      ["an answer set in", `${PARTS}\n\n## Choices\n\n### Which?\n- A\n- B\n  - WARNING`],
      ["recommended on the second answer", `${PARTS}\n\n## Choices\n\n### Which host? WARNING\n- A\n- B (recommended)`],
    ]) {
      test(`a plan with ${name} is shown whole`, async () => {
        await openPlan(text);
        assert.match(await onPage(), /WARNING/);
        const all = await buttons();
        assert.ok(all.includes("Approve") && !all.includes("+ note"), all.join(" | "));
        assert.ok(!all.some((b) => b.endsWith("recommended")), all.join(" | "));
      });
    }

    // Criterion 6: the same parts, choices and answer as the Mac's tab (test_plan.mjs)
    test("ten made-up plans give the Mac's parts, choices and answer, with either button", async () => {
      const tap = (sel, i) => js(`document.querySelectorAll(${q(sel)})[${i}].click()`);
      for (const plan of PLANS) {
        for (const [button, words, does] of [["Send feedback", plan.feedback, "discuss"], ["Approve", plan.approve, "answer"]]) {
          sent = [];
          await openPlan(plan.text);
          await js("for (const kept of [marks.p, picks.p, drafts]) for (const k of Object.keys(kept ?? {})) delete kept[k]; draw()"); // emptied, not dropped: a card already drawn writes to these
          const drawn = await js(`[...document.querySelectorAll('#list .part .head span:last-child')].map((e) => e.innerText.replace(/ [▴▾]$/, ""))`);
          assert.deepEqual(drawn, plan.parts ?? [], plan.name);
          for (const [a, b, c] of plan.press) {
            if (a === "choice") await js(`document.querySelectorAll('#list .btns')[${b}].querySelectorAll('button')[${c}].click()`);
            else {
              await js(`[...document.querySelectorAll('#list .part')[${a}].querySelectorAll('button')].find((x) => x.innerText.includes('note')).click()`);
              if (b !== undefined) await type(`v:p:${a}`, b);
            }
          }
          await press(button);
          if (!words) {
            await until("document.getElementById('said').innerText === 'Type something first.'");
            assert.deepEqual(sent, [], plan.name);
            continue;
          }
          await until(does === "answer" ? "document.getElementById('said').innerText.startsWith('Saved')" : "true");
          await sleep(300);
          assert.deepEqual(sent.map((x) => [x.words, x.do]), [[words, does]], `${plan.name}: ${button}`);
        }
      }
    });

    test("on a short screen the plan's buttons stay in sight, at its top and further down, with three notes open", async () => {
      await openPlan(`## Parts\n${Array.from({ length: 8 }, (_, i) => `### Part ${i + 1}\nMade-up words about it.`).join("\n")}`);
      for (const i of [0, 1, 2]) await js(`[...document.querySelectorAll('#list .part')[${i}].querySelectorAll('button')].find((x) => x.innerText.includes('note')).click()`);
      await call("Emulation.setDeviceMetricsOverride", { width, height: 520, deviceScaleFactor: 1, mobile: width < 600 });
      const seen = () => js("(() => { const all = [...document.querySelectorAll('#list .bar button')]; return all.length === 2 && all.every((b) => { const r = b.getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight && b.contains(document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2)); }); })()");
      for (const at of [0, 0.5]) {
        await js(`(() => { const part = document.querySelectorAll('#list .part')[${at ? 4 : 0}]; part.scrollIntoView({ block: "${at ? "center" : "start"}" }); })()`);
        await sleep(100);
        assert.ok(await seen(), `in sight and nothing over them, ${at ? "further down" : "at the top"}`);
      }
      await js("delete marks.p; draw()"); // or the next test finds them marked
    });

    test("what is marked and typed on a plan is still there after the page is loaded again, until it is sent", async () => {
      sent = [];
      await openPlan(PARTS);
      await press("+ note");
      await type("v:p:0", "half a tho");
      await type("w:p", "and the whole");
      await openPlan(PARTS);
      assert.equal(await js(`document.querySelector('[data-k="v:p:0"]').value`), "half a tho");
      assert.equal(await js(`document.querySelector('[data-k="w:p"]').value`), "and the whole");
      await press("Approve");
      await until("document.getElementById('said').innerText.startsWith('Saved')");
      await openPlan(PARTS); // the same card again, as after an answer that came back unused
      assert.equal(await js(`document.querySelector('[data-k="v:p:0"]')?.value ?? ""`), "");
    });

    test("a plan whose note changed: what was typed on it is on its new card, and a yes to the old one is not sent to the new", async () => {
      sent = [];
      await openPlan(PARTS);
      const old = cards[0];
      await press("+ note");
      await type("v:p:0", "half a tho");
      await type("w:p", "and the whole");
      cards = [{ ...old, id: "p2", first: "p" }];
      plans = { p2: PARTS.replace("the first thing", "another thing") };
      await js("load()");
      await until("data.cards[0]?.id === 'p2'");
      assert.deepEqual(await js("[drafts['w:p2'].split('\\n').sort().join('|'), drafts['w:p'] ?? null, drafts['v:p:0'] ?? null]"), ["and the whole|half a tho", null, null]);
      assert.deepEqual(sent, []);
      // sent from the page, and the Mac says the plan had changed by then
      await js("localStorage.clear()");
      await openPlan(PARTS);
      await press("+ note");
      await type("v:p:0", "too dear");
      await press("Approve"); // only a yes is refused: feedback follows the card (bin/task-session, a press from the phone)
      await until("document.getElementById('said').innerText.startsWith('Saved')");
      const { id: on, do: what, words } = sent.at(-1);
      assert.equal(on, "p");
      cards = [{ ...old, id: "p3", first: "p" }];
      plans = { p3: PARTS };
      pressed = [{ id: "x", card: "p", do: what, text: words, at: new Date().toISOString(), state: "unused", why: "changed" }];
      await js("load()");
      await until("data.cards[0]?.id === 'p3'");
      assert.equal(await js("drafts['w:p3']"), "too dear");
      assert.equal(sent.length, 1);
    });

    // find 4: words in the box and another button
    test("what goes to the person outside, and what they answered: plain words, and each button sends its own", async () => {
      const row = (id, c) => card(id, { text: c.text, choices: c.choices, kind: c.ask, summary: c.summary ?? [], project: "garden" });
      for (const [c, head] of [[sendOne, "Send this to Sam?"], [sendTwo, "Send these 2 questions to Sam?"], [heard, "Sam answered 3 questions"]]) {
        cards = [row("g", c)];
        await fresh();
        await openCard(head);
        const text = await js("document.querySelector('.card').innerText");
        for (const line of [c.text, ...(c.summary ?? []).map((s) => s.replace("\n", " "))].join("\n").split("\n")) assert.ok(text.includes(line), line);
        assert.equal(await js("document.querySelectorAll('.card a, .card li b b').length"), 0);
        assert.equal(await wide(), 0);
        if (process.env.SHOTS) writeFileSync(`${process.env.SHOTS}/${at}-${c.ask}-${c.text.length}.jpg`, Buffer.from((await call("Page.captureScreenshot", { format: "jpeg", quality: 45 })).data, "base64"));
        await type("w:g", "Send");
        await press("Send feedback"); // even the word Send, typed, sends nothing
        await until("document.getElementById('said').innerText.startsWith('Saved')");
        assert.deepEqual([sent.at(-1).do, sent.at(-1).words], ["discuss", "Send"]);
        cards = [row("h", c)];
        await fresh();
        await openCard(head);
        await press(c.choices[0]);
        await sleep(200);
        assert.equal(sent.at(-1).words, c.choices[0]);
      }
    });

    test("the longest result of a lookup: nothing cut off at the side, its last line can be reached, and the buttons come after it", async () => {
      const { result, left, sites } = LOOKUP(12000);
      cards = [card("a", { rec: false, from: "claude", kind: "finished", title: "Which kettle is quiet?", text: "Best fit: Model A. https://summary.example/a", choices: ["close"], result, left, sites })];
      await start();
      await openCard("Best fit: Model A.");
      await press("Read all of it");
      assert.equal(await js("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0);
      const seen = await js(`(() => { const box = document.querySelector(".made"), res = box.querySelector(".res"), r = (e) => e.getBoundingClientRect(), last = [...res.querySelectorAll("a")].at(-1);
        last.scrollIntoView({ block: "center" });
        const at = r(last), b = [...document.querySelectorAll("#list button")].filter((b) => b.offsetParent && r(b).top >= r(box).bottom).map((b) => b.innerText.trim());
        return { wide: [box, res, ...res.querySelectorAll("a")].filter((e) => e.scrollWidth > e.clientWidth && e.clientWidth || r(e).right > innerWidth + 1).length, there: last.contains(document.elementFromPoint(at.left + 5, at.top + 5)),
          last: last.href, ends: res.textContent.endsWith(last.textContent), b, links: [...document.querySelectorAll("#list .card a, .made a")].map((a) => a.href).filter((h) => !h.startsWith("https://") || h.includes("summary")) }; })()`);
      assert.deepEqual({ ...seen, b: null }, { wide: 0, there: true, last: "https://last.example/end", ends: true, b: null, links: [] });
      assert.ok(seen.b.some((w) => w.startsWith("Copy the result")) && seen.b.some((w) => /^close/i.test(w)), seen.b.join(" | "));
    });

    test("a choice doesn't go while words are in the box, and does once it is cleared", async () => {
      for (const more of [{}, { rec: false, from: "claude", c: 1 }]) { // A card of the Mac, and one of gi's own
        sent = [];
        cards = [card("a", more)];
        await start();
        await openCard("Question a?");
        await type("w:a", "Not before Friday!");
        await press("red");
        await sleep(200);
        assert.deepEqual(sent, []);
        assert.match(await said(), /You typed something: send it, or clear it first/);
        await type("w:a", "");
        await press("red");
        await until("!document.getElementById('list').innerText.includes('Question a?')");
        await sleep(200);
        assert.equal(sent[0].words, "red");
      }
    });

    test("Approve takes the words in the box with it, and the notes", async () => {
      sent = [];
      await openPlan(PARTS);
      await type("w:p", "Not before Friday!");
      await press("+ note"); // the first part's
      await type("v:p:0", "smaller");
      await press("Approve");
      await until("document.getElementById('said').innerText.startsWith('Saved')");
      assert.equal(sent[0].words, "Approved. Changes: part 1: smaller; Not before Friday!");
    });

    // find 6: a list asked for before the press arrives after it
    test("an answered card doesn't come back with a late list", async () => {
      cards = [card("a")];
      await start();
      await openCard("Question a?");
      holding = true;
      await js("void load()");
      for (let i = 0; i < 100 && !held; i++) await sleep(20);
      await press("red");
      await until("!document.getElementById('list').innerText.includes('Question a?')");
      // Chrome holds a second fetch of the same address until the first is in, so the old list would show only for a moment: watch for that
      await js(`window.back = false; new MutationObserver(() => { window.back ||= document.getElementById("list").innerText.includes("Question a?"); })
        .observe(document.getElementById("list"), { childList: true, subtree: true })`);
      held();
      await sleep(500);
      assert.equal(await js("window.back"), false);
    });

    // find 8: where a link goes
    test("a link in a plan shows its address", async () => {
      await openPlan("See [the form](https://example.org/a_(b)) and **[this](https://example.org/c)**.");
      assert.match(await onPage(), /See the form \(https:\/\/example\.org\/a_\(b\)\) and this \(https:\/\/example\.org\/c\)\./);
      assert.deepEqual(await js("[...document.querySelectorAll('#list a')].map((a) => a.textContent)"), ["https://example.org/a_(b)", "https://example.org/c"]); // the address, never the words
      assert.equal(await js("document.querySelector('#list .text .st').innerText"), "(https://example.org/a_(b))");
    });

    test("each button beside a box is one line and nothing sticks out", async () => {
      for (const [show, beside] of [[async () => { cards = [card("a")]; await start(); await openCard("Question a?"); }, [1]], [() => openPlan(PARTS), []]]) { // a plan's two stand under its box
        await show();
        assert.deepEqual(await js(`[...document.querySelectorAll('#list .send button')].map((b) => {
          const r = document.createRange(); r.selectNodeContents(b); return r.getClientRects().length; })`), beside);
        assert.equal(await js("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0);
      }
    });

    test("the message box's button is one line and nothing sticks out", async () => {
      await openBox();
      await typeTask("Buy a very long hose for the shed, the green one, before the weekend ".repeat(3));
      assert.deepEqual(await js(`(() => { const r = document.createRange(); r.selectNodeContents(document.getElementById("add")); return r.getClientRects().length; })()`), 1);
      assert.equal(await js("document.documentElement.scrollWidth - document.documentElement.clientWidth"), 0);
      await js("localStorage.clear()"); // unsent words would open the next test on Messages
    });

    // two earlier stories: Projects
    const texts = (sel) => js(`[...document.querySelectorAll(${q(sel)})].map((e) => e.innerText.replace(/\\s+/g, " ").trim())`);
    const tap = (sel, has) => js(`(() => { const b = [...document.querySelectorAll(${q(sel)})].find((b) => b.innerText.includes(${q(has)})); if (!b) throw new Error("none with " + ${q(has)}); b.click(); })()`);
    const sideways = () => js("document.documentElement.scrollWidth - document.documentElement.clientWidth");
    const text = (sel) => js(`document.querySelector(${q(sel)}).innerText`);
    const where = at < 700 ? "#left" : "#side"; // where a level below the list shows
    const inside = () => text(where);
    const depth = () => js("history.state?.depth ?? 0");
    const atDepth = (n) => until(`(history.state?.depth ?? 0) === ${n}`);
    const inOrder = (all, words) => words.reduce((from, w) => {
      const found = all.indexOf(w, from);
      assert.ok(found >= 0, `${w} in ${all}`);
      return found + w.length;
    }, 0);
    async function projectsPage() {
      [cards, projects] = [madeCards(), madeUp()];
      plans = { k1: PARTS };
      fin = [{ id: "f1", at: new Date().toISOString(), kind: "report", private: false, project: "paint", title: "Painted", text: "Painted it.", left: null }];
      pressed = [{ id: "u", card: "x", do: "answer", text: "Red", at: new Date().toISOString(), why: "answered", state: "unused", project: "paint", title: "Which colour?" },
        { id: "t", card: "y", do: "answer", text: "Blue", at: new Date().toISOString(), why: null, state: "taken", project: "paint", title: "Which other?" }];
      await start();
    }
    const allProjects = () => tap("#left .pl", "All projects");

    test("it opens on All projects with the number, then every project by where it stands, Private after them and what has no project last", async () => {
      await projectsPage();
      const all = await text("#left");
      inOrder(all, ["All projects", "3", "An answer wasn't used", "Needs you · 2", "Recipe site", "1 of 7 done", "Search", "Garden shed", "Which roof?", "Private", "No project, by area", "No project", "Which day?"]);
      assert.doesNotMatch(all, /Painted|Blue|Not used|Finished|Put off/);
      assert.equal(await sideways(), 0);
    });

    test("an answer that wasn't used is said on the All projects line, also with nothing else waiting", async () => {
      pressed = [{ id: "u", card: "x", do: "answer", text: "Red", at: new Date().toISOString(), why: "answered", state: "unused", project: "paint", title: "Which colour?" }];
      await start();
      assert.match(await text("#left"), /All projects\s+An answer wasn't used/);
      assert.doesNotMatch(await text("#left"), /Nothing needs you/);
      pressed = [];
      await js("load()");
      assert.match(await text("#left"), /All projects\s+Nothing needs you/);
    });

    test("a state with more than six shows five, and the rest at a press", async () => {
      projects = Array.from({ length: 8 }, (_, i) => ({ project: `p${i}`, queue: false, done: 0, state: "planned", first: "", sessions: [], cards: [], topics: [topic(`t${i}`, "planned")] }));
      await start();
      const names = () => texts("#left .pl b");
      assert.deepEqual(await names(), ["All projects", "p0", "p1", "p2", "p3", "p4"]);
      assert.match(await text("#left"), /Planned · 8[\s\S]*3 more/);
      await tap("#left button", "3 more");
      await js("load()");
      assert.equal((await names()).length, 9);
    });

    test("All projects has the unused answer on top, what needs you by project, and the rest folded: each thing once, by id", async () => {
      await projectsPage();
      cards = cards.concat(card("off", { until: Date.now() / 1000 + 3600, text: "Later one?", project: "Garden shed" }),
        ...[1, 2, 3, 4].map((n) => card(`m${n}`, { text: `Many ${n}?`, project: "Garden shed" })), card("secret", { private: true, project: undefined, text: undefined }));
      await js("load()");
      await allProjects();
      inOrder(await inside(), ["All projects", "Not used:", "Which day?", " more", "Finished, last 7 days · 1", "Put off · 1"]);
      for (const has of [" more", "Finished, last 7 days", "Put off"]) await tap(`${where} button`, has);
      const ids = await js(`[...document.querySelectorAll(${q(where)} + " [data-id]")].map((e) => e.dataset.id).sort()`);
      assert.deepEqual(ids, ["f1", "k1", "k2", "k3", "m1", "m2", "m3", "m4", "off", "secret", "u"]);
      await js("load()"); // the folds survive the refresh
      assert.match(await inside(), /Painted[\s\S]*Later one\?/);
      assert.equal(await js(`document.querySelectorAll(${q(where)} + " [data-id]").length`), 11);
    });

    test("a press on a card opens its own page and nothing unfolds in the list; Back goes card, All projects, list", async () => {
      await projectsPage();
      await allProjects();
      assert.equal(await js(`document.querySelectorAll(${q(where)} + " textarea").length`), 0);
      await tap(`${where} .row`, "Which roof?");
      assert.equal(await depth(), 2);
      assert.match(await inside(), /‹ List[\s\S]*Which roof\?[\s\S]*red[\s\S]*blue/);
      assert.doesNotMatch(await inside(), /Which day\?|Finished/);
      await tap(`${where} .rowbar button`, "List");
      await atDepth(1);
      assert.match(await inside(), /Which day\?/);
      await tap(`${where} .row`, "Which day?");
      await js("history.back()");
      await atDepth(1);
      await js("history.back()");
      await atDepth(0);
      await sleep(100);
      assert.match(await text("#left"), /All projects[\s\S]*Garden shed/);
    });

    test("a project's page is as before, and Back goes again step by step", async () => {
      await projectsPage();
      await tap("#left .pl", "Recipe site");
      assert.match(await inside(), /Recipe site\s+1 of 7 done[\s\S]*Needs you · 1[\s\S]*Search[\s\S]*With the desk · 1[\s\S]*Working now · 1[\s\S]*Planned · 1\s+next: Topic next[\s\S]*Waiting · 1\s+first back Jan 5[\s\S]*No plan yet · 1[\s\S]*Done · 1[\s\S]*Sessions on no topic[\s\S]*loose helper/i);
      assert.match(await inside(), /sat idle for 2 hours, with nothing asked/);
      await tap(`${where} .row`, "Topic works");
      await tap(`${where} button`, "Who worked on it"); // folded until pressed
      assert.match(await inside(), /‹ Recipe site[\s\S]*Topic works[\s\S]*1 of 2 steps[\s\S]*Working now[\s\S]*Step 1: the first part\s+now[\s\S]*builder\s+works, on step 1 \(impl\)[\s\S]*a private session\s+is idle[\s\S]*1 earlier/i);
      assert.doesNotMatch(await inside(), /old one/);
      await tap(`${where} button`, "earlier");
      await js("load()"); // the 20-second refresh keeps the open topic and the fold
      assert.match(await inside(), /Topic works[\s\S]*old one\s+ended, on Plan/);
      await tap(`${where} .up button`, "Recipe site");
      await atDepth(1);
      assert.doesNotMatch(await inside(), /Topic asks/); // its question stands for it, and has the way to it
      await tap(`${where} .row`, "Search");
      await tap(`${where} .its`, "Topic asks");
      assert.doesNotMatch(await inside(), /First part/); // its one card is a line too
      await tap(`${where} .row`, "Search");
      await until(`document.querySelector(${q(where)}).innerText.includes("First part")`);
      assert.match(await inside(), /‹ Topic asks/);
      for (const n of [3, 2, 1, 0]) {
        await js("history.back()");
        await atDepth(n);
      }
      await sleep(100);
      assert.equal(await js("location.pathname"), "/");
    });

    test("an answer goes up one level, to where the card was opened from", async () => {
      await projectsPage();
      await tap("#left .pl", "Recipe site");
      await tap(`${where} .row`, "Search");
      await tap(`${where} .its`, "Topic asks");
      await tap(`${where} .row`, "Search");
      await until(`document.querySelector(${q(where)}).innerText.includes("First part")`);
      await sleep(600);
      await press("Approve");
      await until("document.getElementById('said').innerText.startsWith('Saved')");
      await atDepth(3);
      assert.deepEqual(sent.map((x) => [x.id, x.words]), [["k1", "Approved"]]);
      assert.match(await inside(), /Topic asks/);
      assert.doesNotMatch(await inside(), /Plan: Search|First part/);
    });

    test("a card on no topic stands at the top of its project; its page, the folds and typed words outlast a refresh", async () => {
      await projectsPage();
      await tap("#left .pl", "Garden shed");
      assert.match(await inside(), /Needs you · 1\s+Which roof\?/i);
      await tap(`${where} .row`, "Which roof?");
      await type("w:k2", "metal");
      await js(`document.querySelector('[data-k="w:k2"]').focus()`);
      cards = cards.concat(card("k9", { text: "A new one?" }));
      await js("load()");
      assert.deepEqual(await js(`[document.activeElement.dataset.k, document.activeElement.value, history.state.depth]`), ["w:k2", "metal", 2]);
      cards = cards.filter((c) => c.id !== "k2"); // answered on the Mac meanwhile
      await js("load()");
      assert.match(await text("#left"), /closed meanwhile[\s\S]*metal/);
      assert.match(await inside(), /That one is gone/);
      assert.equal(await depth(), 2); // it doesn't move by itself
      await tap(`${where} .up button`, "Garden shed");
      await atDepth(1);
    });

    test("from the bottom of a long plan Back is in sight, and the list is where it was left", async () => {
      cards = Array.from({ length: 30 }, (_, i) => card(`c${i}`, { kind: "plan", title: `Plan ${i}`, text: "ready", choices: [], plan: true, project: `p${String(i).padStart(2, "0")}` }));
      plans = Object.fromEntries(cards.map((c) => [c.id, "A line of the plan.\n\n".repeat(200)]));
      await start();
      await allProjects();
      const spot = () => js(`[scrollY, document.getElementById("side").scrollTop]`);
      await tap(`${where} button`, "25 more");
      await js(`(() => { const b = document.querySelectorAll(${q(where)} + " .row")[20]; b.scrollIntoView({ block: "center" }); })()`);
      const before = await spot();
      assert.ok(before[at < 700 ? 0 : 1] > 300, `${before}`);
      await js(`document.querySelectorAll(${q(where)} + " .row")[20].click()`);
      await until(`document.querySelector(${q(where)}).innerText.includes("A line of the plan")`);
      assert.equal((await spot())[at < 700 ? 0 : 1], 0);
      await js(`scrollTo(0, 1e9); document.getElementById("side").scrollTop = 1e9`);
      const [top, bottom, height] = await js(`(() => { const r = document.querySelector(".rowbar button").getBoundingClientRect(); return [r.top, r.bottom, innerHeight]; })()`);
      assert.ok(top > -1 && bottom <= height, `${top} ${bottom}`); // A fraction of a pixel is rounding
      await js("history.back()");
      await atDepth(1);
      await sleep(100);
      assert.deepEqual(await spot(), before);
    });

    test("Back never does nothing and never leaves: after Messages, after a project that went, and after two presses at once", async () => {
      await projectsPage();
      await tap("#left .pl", "Recipe site");
      await tap(`${where} .row`, "Topic works");
      await tap("#words button", "Messages");
      await atDepth(0); // nothing above Messages that Back would go up without showing it

      await tap("#words button", "Projects");
      await tap("#left .pl", "Recipe site");
      await tap(`${where} .row`, "Topic works");
      const all = projects;
      projects = all.slice(1);
      cards = cards.filter((c) => c.id !== "k1");
      await js("load()");
      await atDepth(0);
      projects = all;
      await js("load()");

      await tap("#left .pl", "Recipe site");
      await until(`history.state?.proj === "Recipe site"`);
      await js(`(() => { level("Garden shed", null, null, true); level("Private", null, null, true); })()`);
      await until(`history.state?.proj === "Private"`);
      await sleep(100);
      assert.deepEqual(await js("[location.pathname, history.state.proj, history.state.depth]"), ["/", "Private", 1]);
      await js(`(() => { up(); up(); })()`); // A double tap on the bar
      await atDepth(0);
      await sleep(200);
      assert.equal(await js("location.pathname"), "/");
      assert.match(await text("#left"), /All projects/);
    });

    test("the search finds projects, topics and cards, and Back from a card comes to the results", async () => {
      await projectsPage();
      const search = (words) => js(`(() => { const s = document.getElementById("search"); s.value = ${q(words)}; s.dispatchEvent(new Event("input")); })()`);
      await search("garden");
      assert.match(await onPage(), /Projects\s+1[\s\S]*Garden shed/i);
      await search("which day");
      await tap("#left .row", "Which day?");
      assert.match(await text("#left"), /‹ Search[\s\S]*Which day\?/);
      await js("history.back()");
      await atDepth(0);
      assert.match(await onPage(), /Questions\s+1[\s\S]*Which day\?/i);
      await search("topic held");
      await tap("#left .row", "Topic held");
      await until(`document.getElementById("list").innerText.includes("Waits for the paint")`);
      assert.equal(await js(`document.getElementById("search").value`), "");
      await js("history.back()");
      await atDepth(0);
      assert.equal(await js(`document.getElementById("search").value`), "topic held");
    });

    test("a message opens on its own page, and its card's link opens the card in All projects", async () => {
      msgs = [{ id: "s1", at: new Date().toISOString(), kind: "answer", private: false, project: "Garden shed", text: "Tin will do", came: null, card: "k2", about: "Which roof?", state: "dealt", says: "Dealt with. Written down: The roof is tin." }];
      await projectsPage();
      await tap("#words button", "Messages");
      await tap("#left button", "Your answers");
      assert.match(await text("#left .row"), /you · dealt with/);
      await tap("#left .row", "Tin will do");
      assert.match(await text("#left"), /‹ Messages[\s\S]*You\s[\s\S]*Tin will do[\s\S]*dealt with[\s\S]*Written down: The roof is tin\./);
      assert.equal(await js(`document.getElementById("adding").hidden && document.getElementById("chat").hidden`), true);
      await js("history.back()");
      await atDepth(0);
      assert.equal(await js(`document.getElementById("adding").hidden`), false);
      await tap("#left .row", "Tin will do");
      await tap(`#left button`, "Open its card");
      await atDepth(2);
      assert.match(await inside(), /‹ Tin will do[\s\S]*Which roof\?[\s\S]*red/);
      await js("history.back()");
      await atDepth(1);
      assert.match(await inside(), /‹ Messages[\s\S]*Tin will do/);
    });

    test("Open its card and Read the report from a search empty the box, and Back goes to the message, then the results", async () => {
      msgs = [{ id: "s1", at: new Date().toISOString(), kind: "answer", private: false, project: "Garden shed", text: "Tin will do", came: null, card: "k2", about: "Which roof?" },
        { id: "f1", at: new Date().toISOString(), kind: "report", private: false, project: "paint", text: "Painted the lot", came: null, card: null, about: null }];
      const search = (words) => js(`(() => { const s = document.getElementById("search"); s.value = ${q(words)}; s.dispatchEvent(new Event("input")); })()`);
      for (const [words, line, way] of [["tin will", "Tin will do", "Open its card"], ["painted the lot", "Painted the lot", "Read the report"]]) {
        await projectsPage();
        await search(words);
        await tap("#left .row", line);
        await tap("#left button", way);
        await atDepth(2);
        assert.equal(await js(`document.getElementById("search").value`), "");
        await js("history.back()");
        await atDepth(1);
        assert.match(await inside(), /‹ Search/);
        await js("history.back()");
        await atDepth(0);
        assert.equal(await js(`document.getElementById("search").value`), words);
      }
    });

    test("nothing sticks out, the sides are one or two by the width, and unfolded the first card is open", async () => {
      await projectsPage();
      await sleep(100);
      const [left, side] = await js(`["left", "side"].map((i) => document.getElementById(i).getBoundingClientRect()).map((r) => [r.left, r.right, r.width])`);
      if (at < 700) assert.equal(await js("document.getElementById('side').children.length"), 0);
      else {
        assert.ok(side[0] >= left[1] && side[2] > 300, `${left} ${side}`);
        inOrder(await text("#side"), ["Not used:", "All projects", "Which roof?", "red"]);
        await sleep(600);
        await press("red"); // it is answered there, and the next one opens
        await until("document.getElementById('side').innerText.includes('Which day?') || document.getElementById('side').innerText.includes('Plan: Search')");
        assert.equal(await depth(), 0);
      }
      assert.equal(await sideways(), 0);
      if (process.env.SHOTS) {
        const shot = async (name) => writeFileSync(`${process.env.SHOTS}/${name}-${at}.png`, Buffer.from((await call("Page.captureScreenshot", {})).data, "base64"));
        await projectsPage();
        await shot("list");
        await allProjects();
        await shot("needs");
        await tap(`${where} .row`, "Search");
        await until(`document.querySelector(${q(where)}).innerText.includes("First part")`);
        await shot("card");
        await js("history.go(-history.state.depth)");
        await atDepth(0);
        await tap("#left .pl", "Recipe site");
        await shot("project");
        await js("history.go(-history.state.depth)");
      }
    });

    // A topic's page
    const AGO = (min) => new Date(Date.now() - min * 60000).toISOString();
    const LONG = "The long overview of the household paperwork and every single projection";
    const paged = () => {
      const made = madeUp();
      const page = (more) => ({ next: "Sand the second coat of the bench before it rains again", waits: "your answer", since: AGO(60), new: 0, new_at: null, asked: [], answers: [], came: [], talk: [],
        older_answers: 0, older_came: 0, older_talk: 0, ...more });
      made[0].topics[0] = { ...made[0].topics[0], title: LONG, description: "Where the paperwork goes, and who is asked about it.", made: [],
        notes: [{ id: "n1", name: "73-a-note-with-a-very-long-name-that-has-to-wrap-somewhere-or-other" }],
        page: page({ new: 3, new_at: AGO(5),
          answers: [{ id: "a1", about: "Which folder should the old statements go in, the blue one or the box in the hall?", text: "The blue one", at: AGO(5) }], older_answers: 3,
          came: [...Array.from({ length: 12 }, (_, i) => ({ id: `c${i}`, kind: "report", text: `Report number ${i}`, left: "nothing", at: AGO(200 - i) })),
            { id: "new", kind: "report", text: "Sorted the hall box, see https://example.com/a/very/long/address/that/never/ends/at/all", left: "the attic", at: AGO(5) }],
          talk: [{ id: "t1", text: "Are the tax papers in there?", at: AGO(10), state: "done", why: "", reply: "Yes, in the second sleeve.", reply_at: AGO(5), needs: "" }] }) };
      made[0].topics[1] = { ...made[0].topics[1], title: `${LONG}, and then the next one`, page: page({ new: 2, new_at: AGO(1) }) };
      return made;
    };
    async function openTopic() {
      [cards, projects] = [madeCards(), paged()];
      plans = { n1: "# Boards\n\nTen boards." };
      await start();
      await js(`level("Recipe site", "asks", null, true)`); // in the list its question stands for it
      await sleep(200);
    }
    const sticks = async () => assert.equal(await sideways(), 0);

    test("a topic's page has what the Mac's has, the rest folded with its numbers, and opening it is a press that says what was seen", async () => {
      await openTopic();
      inOrder(await inside(), ["The long overview", "3 new since you looked", "Next", "Sand the second coat", "Waits for: your answer", "Done", "Sorted the hall box",
        "Your answers · 4 · 1 new", "What came out, in full · 14 · 1 new", "What it is, notes and issues", "Talks · 1 · 1 new"]);
      assert.doesNotMatch(await inside(), /The blue one|Ten boards|Report number 0\b|Where the paperwork goes|second sleeve/);
      assert.deepEqual(sent.map((x) => [x.id, x.do, typeof x.words]), [["asks", "seen", "string"]]);
      await sticks();
      await tap(`${where} button`, "Your answers");
      inOrder(await inside(), ["3 older: on the Mac", "The blue one"]);
      await tap(`${where} button`, "What it is");
      assert.match(await inside(), /Where the paperwork goes/);
      await tap(`${where} button`, "Talks");
      inOrder(await inside(), ["Are the tax papers", "second sleeve"]);
      await tap(`${where} button`, "What came out, in full");
      inOrder(await inside(), ["Note: 73-a-note", "3 more", "Left: the attic"]);
      await tap(`${where} button`, "3 more");
      assert.match(await inside(), /Report number 0\b/);
      await tap(`${where} button`, "Note: 73");
      await until(`document.querySelector('${where}').innerText.includes('Ten boards')`);
      await sticks();
      assert.equal(sent.length, 1); // said once
      if (process.env.SHOTS) {
        const shot = async (name) => writeFileSync(`${process.env.SHOTS}/${name}-${at}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
        await shot("topic-open");
        await openTopic();
        await shot("topic-closed");
        await tap("#left .pl, #side .pl, .up button", at < 700 ? "Recipe site" : "Recipe site");
        await shot("topic-project");
      }
    });

    test("Next new in the bar goes to the next topic with something new, and each name there is one line, cut off", async () => {
      await openTopic();
      const up = () => js(`(() => { const b = document.querySelector('${where} .up'); return [b.innerText.replace(/\\s+/g, " "), b.getBoundingClientRect().height,
        b.querySelector(".next").scrollWidth > b.querySelector(".next").clientWidth]; })()`);
      const [words, tall] = await up();
      assert.match(words, /‹ Recipe site Next new: The long overview.*and then the next one ›/);
      assert.ok(tall < 56, `one line: ${tall}`);
      await sticks();
      await tap(`${where} .up button`, "Next new");
      assert.match(await inside(), /Sand the second coat/);
      assert.equal(await depth(), 3); // A step like any other: Back comes to the topic before
    });

    // The buttons are the table's, and nothing here has one of its own
    test("every kind of card in every state has the buttons of the table, and none sticks out", async () => {
      const made = phone();
      [cards, projects, boxes, plans, fin, msgs, board, machineAt] = [made.cards, made.projects, made.boxes, Object.fromEntries(made.cards.map((c) => [encodeURIComponent(c.id), "A shed.\n\n## Parts\n\n### The walls\nWood.\n\n### The roof\nTin.\n"])), made.fin, [], made.board, null];
      await start();
      // buttons and boxes as they are read: "*" the main one, "[]" a box, "(…)" words in a button's place; less a plan's own parts and folds
      const read = (at) => js(`[...document.querySelectorAll(${q(at)})].flatMap((n) => (n.tagName === "TEXTAREA" ? [n] : [...n.querySelectorAll("button, textarea, .does > p, a")])).map((n) => n.tagName === "TEXTAREA" ? "[]" : n.tagName === "P" ? "(" + n.innerText + ")"
        : (n.classList.contains("main") ? "*" : "") + [...n.childNodes].filter((x) => !x.classList?.contains("rec")).map((x) => x.textContent).join(""))`);
      const parts = (all) => { const n = all.findIndex((x) => x === "More" || x === "Less"); return { show: n < 0 ? all : all.slice(0, n), more: n >= 0 && all[n] === "Less" ? all.slice(n + 1).filter((x) => x !== "Copy link") : [] }; }; // "Copy link" is the page's own, not the table's (test_address)
      const to = async (state) => { await js(`(() => { pickedAt = movedAt = 0; ${state}; draw(); })()`); await sleep(30); };
      for (const [state, t] of TOPICS) {
        await to(`open.clear(); proj = ${q(t.private ? "Private" : P)}; topic = ${q(t.id)}; leaf = null`);
        await to(`open.add("more:${t.id}")`);
        assert.deepEqual(parts(await read(`${where} .write, ${where} .does`)), WANTED[`Topic: ${state}`].phone, state);
        await sticks();
      }
      for (const [name, id] of [...CARDS.map(([kind, state, c]) => [`${kind}: ${state}`, c.id]), ["Question: From an agent of the queue", AGENT.id], ["Question: Put off", OFF.id]]) {
        if (!cards.some((c) => c.id === id)) continue; // only the Mac has it
        await to(`open.clear(); proj = ${q(P)}; topic = null; leaf = { type: "card", id: ${q(id)} }`);
        if (name.startsWith("Plan")) await until(`!!document.querySelector('${where} .bar')`);
        const all = (await read(`${where} section.card .btns, ${where} section.card > textarea, ${where} section.card .bar, ${where} section.card .send, ${where} section.card .foot`));
        assert.deepEqual(all.filter((x) => WANTED[name].phone.show.includes(x) || !["More", "Copy link"].includes(x)),
          name.startsWith("Plan: Waits") ? ["[]", ...WANTED[name].phone.show.filter((x) => x !== "[]")] : WANTED[name].phone.show, name); // a plan's box stands above its two buttons // "Copy link" and the More it needs are the page's own
        await sticks();
      }
      await to(`open.clear(); proj = ${q(P)}; topic = null; leaf = { type: "fin", id: ${q(SAID[2][2].id)} }`);
      assert.deepEqual(await read(`${where} section.card .send`), WANTED["Result: Came out"].phone.show);
      await sticks();
      for (const [state, column, t] of TASKS) {
        await to(`open.clear(); proj = ${q(P)}; topic = leaf = null`);
        await to(`for (const k of ["task:${t.id}", "more:${t.id}", "tasks:${P}", "due:${P}"]) open.add(k)`);
        assert.deepEqual(parts(await read(`${where} .task.on .go .btns`)), WANTED[`Task: ${state}`].phone, `${state} (${column})`);
        await sticks();
        for (const what of ["snooze", "wait", "due", "context"]) { await to(`open.add("asks:${what}:${t.id}")`); await sticks(); } // all that can be asked, open at once
      }
      await to(`open.clear(); proj = ${q(P)}; topic = leaf = null`);
      await to(`open.add("more:project:${P}")`);
      assert.deepEqual(parts(await read(`${where} .write`)), WANTED["Project: Any state"].phone);
      await sticks();
    });

    // --- where what comes of a press is found; the Mac's half is test_where.mjs ---
    const YOU = "Why this one?", REPLY = "Because it lasts.", talked = () => [{ you: true, text: YOU, at: Date.now() / 1000 - 9 }, { you: false, text: REPLY, at: Date.now() / 1000 }];
    async function world() {
      const made = phone();
      [cards, projects, boxes, plans, fin, msgs, board, machineAt, acted, sent] = [made.cards, made.projects, made.boxes, {}, made.fin, [], made.board, null, [], []];
      for (const c of cards.filter((c) => c.plan)) plans[encodeURIComponent(c.id)] = "A shed.";
      return projects.find((p) => p.project === P);
    }
    const show = async (state) => { await js(`(() => { pickedAt = movedAt = 0; ${state}; draw(); })()`); await sleep(30); };

    test("the words and the reply are where they were written: a card, a result, a topic, a project; and the line says replied", async () => {
      const own = await world(), t = own.topics.find((x) => x.title === "t planned"), result = fin[0].id, at = new Date().toISOString();
      const talking = cards.filter((c) => c.rec && c.buttons.show.some((b) => b.id === "feedback") && !c.plan);
      assert.ok(talking.length >= 5);
      await start();
      const both = async (what) => { await js("load()"); await until(`document.querySelector('${where}').innerText.includes(${q(REPLY)})`); assert.ok((await inside()).includes(YOU), what); await sticks(); };
      for (const c of talking) {
        await show(`proj = ${q(P)}; topic = null; leaf = { type: "card", id: ${q(c.id)} }`);
        await type(`w:${c.id}`, YOU);
        await tap(`${where} button`, "Send feedback");
        await until("document.getElementById('said').innerText.startsWith('Saved')");
        assert.deepEqual([sent.at(-1).id, sent.at(-1).do, sent.at(-1).words], [c.id, "discuss", YOU]);
        Object.assign(cards.find((x) => x.id === c.id), { thread: talked(), replied: true });
        await show(`leaf = { type: "card", id: ${q(c.id)} }`);
        await both(c.text);
        await show(`leaf = null; proj = ALL; most.set("needs:all", Infinity); phoneViews.clear()`); // past the first five too
        await unfold("off");
        assert.match(await js(`document.querySelector('[data-id=${q(c.id)}]').innerText`), /replied · /, c.text);
      }
      await show(`proj = ALL; topic = null; leaf = { type: "fin", id: ${q(result)} }`);
      await type(`fin:${result}`, YOU);
      await tap(`${where} .send button`, "Send feedback");
      await until("document.getElementById('said').innerText.startsWith('Saved')");
      Object.assign(fin[0], { pressed: [], thread: talked(), replied: true });
      await both("a result");
      await show("leaf = null");
      await unfold("fin");
      assert.match(await js(`document.querySelector('[data-id=${q(result)}]').innerText`), /replied · you said: not right/);
      const line = { text: YOU, at, state: "done", why: "", reply: REPLY, reply_at: at, needs: "" };
      t.page.talk = [{ ...line, about: "The plan for the shed", card: talking[0].id }];
      await show(`proj = ${q(P)}; topic = ${q(t.id)}`);
      await js(`open.add("page:" + ${q(t.id)} + ":talks"), draw()`);
      await both("a topic");
      assert.match(await inside(), /On “The plan for the shed”/);
      boxes[0].quick = [line];
      await show(`proj = ${q(P)}; topic = null`);
      await both("a project");
    });

    test("a result the front desk dealt with without a word says so, with Send again", async () => {
      await world();
      fin[0].thread = [{ you: true, text: YOU, at: 1, none: "The front desk has dealt with it." }];
      await start();
      await show(`proj = ALL; topic = null; leaf = { type: "fin", id: ${q(fin[0].id)} }`);
      assert.match(await inside(), /No answer came\. The front desk has dealt with it\./);
      await tap(`${where} button`, "Send again");
      await until("document.getElementById('said').innerText.startsWith('Saved')");
      assert.deepEqual([acted.at(-1)?.do ?? sent.at(-1).do, acted.at(-1)?.words ?? sent.at(-1).words], ["not-right", YOU]);
    });

    test("while there is no reply it says that it comes here, or why none does, with Send again", async () => {
      await world();
      const c = cards.find((x) => x.rec && x.kind !== "plan");
      c.thread = [{ you: true, text: YOU, at: 1 }];
      await start();
      await show(`proj = ALL; leaf = { type: "card", id: ${q(c.id)} }`);
      assert.match(await inside(), /Being answered\. The reply comes here\./);
      c.thread = [{ you: true, text: YOU, at: 1, none: "The run failed." }];
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('No answer came. The run failed.')`);
      await tap(`${where} button`, "Send again");
      await until("document.getElementById('said').innerText.startsWith('Saved')");
      assert.deepEqual([sent.at(-1).do, sent.at(-1).words], ["discuss", YOU]);
    });

    test("from every kind of card to its topic, and Back to the same one, also from the search and from Messages", async () => {
      const own = await world(), t = own.topics.find((x) => x.title === "t planned"), task = board.list.find((x) => x.state === "todo");
      msgs = [{ id: "m1", at: new Date().toISOString(), kind: "answer", private: false, project: P, text: "Green it is", about: "Which colour?", came: null, card: null }];
      const all = cards.filter((c) => !c.private && c.rec);
      for (const x of own.topics) x.cards = [];
      Object.assign(t, { cards: all.map((c) => c.id), made: [task.id] });
      Object.assign(t.page, { came: [{ kind: "report", text: "The walls stand", left: "", at: msgs[0].at, of: fin[0].id }], answers: [{ about: "Which colour?", text: "Green it is", at: msgs[0].at, of: "m1" }] });
      await start();
      const there = async (find, what) => {
        const depth = await js("history.state?.depth ?? 0");
        await tap(`#list .its`, "Topic: t planned");
        await until(`topic === ${q(t.id)} && document.querySelector('#list').innerText.includes('What came out, in full')`);
        assert.equal(await js("history.state.depth"), depth + 1, what);
        await sticks();
        await js("up()");
        await until(`!topic && document.querySelector('#list').innerText.includes(${q(find)}) && !!document.querySelector('#list .its')`);
      };
      for (const [type, x, find] of [...all.map((c) => ["card", c, "Put off"]), ["fin", fin[0], "Read the whole report"], ["msgs", msgs[0], "Green it is"]].filter(([type, x]) => type !== "card" || !x.until)) {
        await js(`(() => { pickedAt = 0; level(ALL, null, { id: ${q(x.id)}, type: ${q(type)} }); })()`);
        await until("history.state?.card");
        await there(find, `${type} ${x.id}`);
        assert.equal(await js("leaf.id"), x.id);
      }
      await js(`open.add("answers"); place = "msgs"; level(null, null, null, true)`);
      await until("!history.state?.depth");
      await tap("#list .row", "Green it is");
      await there("Green it is", "Messages");
      assert.equal(await js("leaf.id + place"), "m1msgs");
      await js("up()");
      await until("!leaf");
      await js(`place = "turn"; (() => { const s = document.getElementById("search"); s.value = "colour"; s.oninput(); })()`);
      await tap("#list .row", "Which colour?");
      await there("Which colour?", "the search");
      assert.equal(await js(`document.getElementById("search").value`), "colour");
      await js("up()");
      await until("!leaf");
      await js(`document.getElementById("search").value = ""; level(${q(P)})`);
      await unfold(`task:${task.id}`, `tasks:${P}`, `due:${P}`);
      await there(task.title, "a task");
    });

    test("a result opened in one project whose topic is on another goes there, and Back to the same one", async () => {
      const own = await world(), t = structuredClone(own.topics.find((x) => x.title === "t planned"));
      Object.assign(t, { id: "far", title: "t far", project: "elsewhere", cards: [] });
      t.page.came = [{ kind: "report", text: "The walls stand", left: "", at: new Date().toISOString(), of: fin[0].id }];
      projects.push({ project: "elsewhere", queue: false, topics: [t], cards: [], sessions: [], done: 0, state: t.state, first: t.title });
      await start();
      await js(`(() => { pickedAt = 0; level(${q(P)}, null, { id: ${q(fin[0].id)}, type: "fin" }); })()`);
      await until("history.state?.card");
      await tap("#list .its", "Topic: t far");
      await sleep(50);
      assert.equal(await js("topic"), "far");
      await js("up()");
      await until("!topic && leaf");
      assert.deepEqual(await js("[proj, leaf.id]"), [P, fin[0].id]);
    });

    test("a private card or topic has no name, no words and no link; news of a project and a new topic have their way", async () => {
      const own = await world(), t = own.topics.find((x) => x.title === "t planned");
      const shut = projects.find((p) => p.project === "Private").topics[0], c = cards.find((x) => x.rec);
      Object.assign(c, { private: true, text: "", summary: [], choices: [], thread: [] });
      shut.cards = [c.id];
      await start();
      await show(`proj = ALL; leaf = { type: "card", id: ${q(c.id)} }`);
      assert.match(await inside(), /A private card/);
      assert.equal(await js(`document.querySelectorAll('${where} .its').length`), 0);
      const id = own.id ??= "p1", at = new Date().toISOString();
      boxes[0].id = id;
      boxes[0].quick = [{ text: YOU, at, state: "done", why: "", reply: REPLY, reply_at: at, needs: "" }];
      Object.assign(own, { since: new Date(Date.now() - 60000).toISOString(), new: 1, new_at: at });
      Object.assign(t.page, { unopened: true, since: at, new: 0 }); // nothing new on it, and still never opened
      for (const x of own.topics) if (x.page && x !== t) x.page.new = 0;
      await show("leaf = topic = null; proj = ALL");
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('1 reply for you: ${P}')`);
      await sticks();
      sent = [];
      await tap(`${where} button`, `1 reply for you: ${P}`);
      await until(`document.querySelector('${where} [data-fresh]')?.innerText.includes(${q(REPLY)})`);
      await until("document.hidden === false");
      for (let i = 0; i < 400 && !sent.length; i++) await sleep(50);
      assert.deepEqual(sent.map((x) => [x.id, x.do, x.words]), [[id, "seen", at]]);
      assert.doesNotMatch(await inside(), /for you/);
      await tap(`${where} button`, "Your new topic: t planned");
      await until(`topic === ${q(t.id)}`);
      for (let i = 0; i < 400 && sent.length < 2; i++) await sleep(50);
      assert.deepEqual(sent.slice(1).map((x) => [x.id, x.do]), [[t.id, "seen"]], "opened, so the line goes");
    });

    // writing and pressing there
    const BUTTONS = ["say", "start", "done", "first", "room", "off"];
    async function openWritable(more = {}) {
      [cards, projects, acted, boxes, machineAt] = [madeCards(), paged(), [], [{ id: "bx", project: "Recipe site", quick: [], pressed: [] }], null];
      Object.assign(projects[0].topics[0], { do: BUTTONS, state: "planned", cards: [], pressed: [] }, more);
      projects[0].topics[1].title = "The other one";
      await start();
      await js(`level("Recipe site", "asks", null, true)`); // it is folded under Planned
      await sleep(600);
    }
    const labels = () => js(`[...document.querySelectorAll('${where} .write button, ${where} .does button')].map((b) => b.innerText)`);
    const snap = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/${name}-${at}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));

    test("card, topic, talk: Back goes there again step by step, with each spot and the half-typed words", async () => {
      await openWritable({ cards: ["k1"] });
      const snap = async (name) => process.env.SHOTS && (await sleep(200), writeFileSync(`${process.env.SHOTS}/${name}-${at}.png`, Buffer.from((await call("Page.captureScreenshot", {})).data, "base64")));
      const linked = projects.flatMap((p) => p.topics).find((t) => t.title.startsWith("The long overview"));
      linked.page.talk = [{ of: "say:t1", text: "Which paint?", at: AGO(5), state: "done", why: "", reply: "The blue one.", reply_at: AGO(4), needs: "" }];
      await js("level(null, null, null, true)");
      await js("load()");
      await allProjects();
      await sleep(600);
      await press("Search");
      await sleep(600);
      await snap("walk-1-card");
      await tap(`${where} button`, "Topic:");
      await type(`say:${linked.id}`, "half a thought");
      await sleep(600);
      await snap("walk-2-topic");
      await tap(`${where} button`, "Talks");
      await tap(`${where} .talk`, "Which paint?");
      await until(`document.querySelector('${where}').innerText.includes('The blue one.')`);
      assert.match(await inside(), /‹ The long overview/);
      await snap("walk-3-talk");
      await js("up()");
      await until(`document.querySelector('[data-k="say:${linked.id}"]')?.value === "half a thought"`);
      await snap("walk-4-back-topic");
      await js("up()");
      await until(`document.querySelector('${where}').innerText.includes('Plan 7 is ready') || document.querySelector('${where}').innerText.includes('Do the first thing')`);
      assert.equal(await js("history.state.card?.id"), "k1", "the card it came from, not the list");
      await snap("walk-5-back-card");
      await js("up()");
      await until("!history.state?.card");
      await snap("walk-6-back-start");
    });

    test("a topic has its box and its buttons in the Mac's words, and only those the server gave", async () => {
      await openWritable({ sessions: [{ name: "old one", state: "ended", step: 0, role: "plan" }] });
      assert.deepEqual(await labels(), ["Ask", "Start: Step 1: the first part", "More"]);
      await tap(`${where} .does button`, "More");
      assert.deepEqual((await labels()).slice(2), ["Less", "When there is room", "First", "Put off", "Done", "Copy link"]);
      await tap(`${where} .does button`, "Put off");
      assert.deepEqual((await labels()).slice(8), ["Tomorrow", "1 week", "1 month"]);
      await sticks();
      await snap("press-topic");
      projects[0].topics[0].do = ["say", "reopen"];
      projects[0].topics[0].state = "done";
      await js("load()");
      await sleep(200);
      assert.deepEqual((await labels()).slice(1), ["Put it back on the list", "Less", "Copy link"]);
      projects[0].topics[0].do = undefined; // An older Mac, or a private topic
      await js("load()");
      await sleep(200);
      assert.deepEqual(await labels(), []);
    });

    test("a page still open when Hermes is put back draws a topic, a project and a card without their buttons, and nothing breaks", async () => {
      await openWritable();
      bare = true;
      try {
        await js("load()");
        await sleep(200);
        assert.ok(!(await labels()).some((l) => l.startsWith("Start")));
        assert.match(await inside(), /What it is, notes and issues/);
        for (const place of ["topic = null; leaf = null", "leaf = { type: 'card', id: data.cards[0].id }"]) {
          assert.ok(await js(`${place}; draw(); document.querySelector('${where}').innerText.trim().length > 20`), place);
        }
      } finally {
        bare = false;
      }
    });

    test("a question goes out once with its own name, the box is empty after, and it says what became of it", async () => {
      await openWritable();
      await type("say:asks", " Which paint? ");
      await tap(`${where} .write button`, "Ask");
      await until(`document.querySelector('${where}').innerText.includes('The Mac takes it within a minute')`);
      assert.deepEqual(acted.map((x) => [x.id, x.do, x.words, /^[0-9a-f]{24}$/.test(x.press)]), [["asks", "say", "Which paint?", true]]);
      assert.equal(await js(`document.querySelector('[data-k="say:asks"]').value`), "");
      projects[0].topics[0].pressed[0].state = "claimed";
      await until(`document.querySelector('${where}').innerText.includes('On its way')`, 8000); // by itself: it looks more often now
      projects[0].topics[0].pressed = [];
      projects[0].topics[0].page.talk.push({ id: "t2", text: "Which paint?", at: AGO(0), state: "done", why: "", reply: "The blue one from the hall.", reply_at: AGO(0), needs: "" });
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('Talks')`);
      await tap(`${where} button`, "Talks");
      await until(`document.querySelector('${where}').innerText.includes('The blue one from the hall.')`);
      await sticks();
    });

    test("with the Mac asleep it is kept and says so, unless another machine is at it", async () => {
      await openWritable();
      machineAt = AGO(30);
      await js("load()");
      await sleep(200);
      await type("say:asks", "Which paint?");
      await tap(`${where} .write button`, "Ask");
      await until(`document.querySelector('${where}').innerText.includes('Kept. The Mac is asleep; this goes out when it wakes.')`);
      await snap("press-asleep");
      projects[0].topics[0].pressed[0].state = "claimed";
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('On its way')`);
      assert.doesNotMatch(await inside(), /asleep/);
      projects[0].topics[0].pressed[0] = { ...projects[0].topics[0].pressed[0], state: "unused", why: "private" };
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('Not used: it names something private')`);
    });

    test("one the Mac doesn't take while it is awake says that Overview must be open, and an old name isn't used again", async () => {
      await openWritable({ pressed: [{ id: "p1", do: "say", text: "Which paint?", at: AGO(5), state: "waiting", why: null, by: null }] });
      assert.match(await inside(), /Kept\. The Mac takes it once Overview is open there\./);
      machineAt = AGO(30);
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('Kept. The Mac is asleep')`);
      assert.deepEqual(await js(`(() => { const n = (x) => nameOf("k", () => x), first = n("a"), again = n("b"); names.get("k").at -= 600001; return [first, again, n("c")]; })()`), ["a", "a", "c"]);
    });

    test("a button pressed twice is one press, and one with no reply keeps its name", { timeout: 40000 }, async () => {
      await openWritable();
      await js(`(() => { const b = [...document.querySelectorAll('${where} .does button')].find((b) => b.innerText.startsWith("Start:")); b.click(); b.click(); })()`);
      await until(`document.querySelector('${where}').innerText.includes('You pressed: Start')`);
      assert.deepEqual(acted.map((x) => x.do), ["start"]);
      assert.equal(await js(`[...document.querySelectorAll('${where} .does button')].find((b) => b.innerText.startsWith("Start:")).disabled`), true);
      if (at > 374) return; // the wait is the page's own limit: once is enough
      answering = false;
      await sleep(600);
      await tap(`${where} .does button`, "More");
      await tap(`${where} .does button`, "When there is room");
      await until("document.getElementById('said').innerText.startsWith('No reply')", 17000);
      answering = true;
      await sleep(600);
      await tap(`${where} .does button`, "When there is room");
      await until(`document.querySelector('${where}').innerText.includes('You pressed: When there is room')`);
      assert.deepEqual([acted[1].do, acted[1].press], [acted[2].do, acted[2].press]);
    });

    test("a project's page has the box with its buttons, and its quick questions with their replies", async () => {
      [cards, projects, acted, machineAt] = [madeCards(), madeUp(), [], null];
      boxes = [{ id: "bx", project: "Recipe site", pressed: [], quick: [{ of: "say:q1", text: "How many recipes?", at: AGO(9), state: "done", why: "", reply: "Forty.", reply_at: AGO(8), needs: "" },
        { of: "say:q2", text: "And the soups?", at: AGO(9), state: "none", why: "", reply: "", reply_at: null, needs: "" }] }];
      await start();
      await tap("#left .pl", "Recipe site");
      await sleep(600);
      assert.deepEqual(await labels(), ["Ask", "New topic", "More"]);
      await tap(`${where} .write button`, "More");
      assert.deepEqual(await labels(), ["Ask", "New topic", "Less", "Add as a task", "When there is room", "Copy link"]);
      assert.equal(await js(`[...document.querySelectorAll('${where} .write button')].every((b) => b.disabled === !["Less", "Copy link"].includes(b.innerText))`), true);
      inOrder(await inside(), ["Robo picks the project", "How many recipes?", "Forty.", "And the soups?", "No answer came."]);
      await tap(`${where} .talk`, "And the soups?");
      await until(`document.querySelector('${where}').innerText.includes("Send again")`);
      await js("history.back()");
      await until(`document.querySelector('${where}').innerText.includes("How many recipes?")`);
      await sleep(600);
      await type("box:bx", "Soups: a list of them");
      await snap("press-project");
      await tap(`${where} .write button`, "New topic");
      await until(`document.querySelector('${where}').innerText.includes('New topic: Soups: a list of them')`);
      await type("box:bx", "Buy onions");
      await sleep(600);
      await tap(`${where} .write button`, "More");
      await tap(`${where} .write button`, "Add as a task");
      await until("document.getElementById('said').innerText.startsWith('Sent.')");
      assert.deepEqual([acted.map((x) => [x.id, x.do]), adds.map((x) => x.words)], [[["bx", "new"]], ["Buy onions"]]);
      await sticks();
    });

    test("a plan that waits without a card says where to read it", async () => {
      [cards, projects] = [madeCards(), madeUp()];
      projects[0].topics[0] = { ...projects[0].topics[0], cards: [], wait: true };
      await start();
      await tap("#left .pl", "Recipe site");
      await tap(`${where} button.row`, "Topic asks");
      assert.match(await inside(), /Read this one on the Mac\./);
    });

    test("folded while typing in the card that opened by itself, that card stays on the screen", { skip: at < 700 }, async () => {
      await projectsPage();
      await type("w:k2", "metal");
      await call("Emulation.setDeviceMetricsOverride", { width: 374, height: 900, deviceScaleFactor: 1, mobile: true });
      await until("document.getElementById('left').innerText.includes('‹ All projects')");
      assert.deepEqual(await js(`[document.querySelector('[data-k="w:k2"]').value, history.state.depth]`), ["metal", 2]);
    });

    // A card's link in a chat is this page's address with the card's name after `#`. What the page makes of that name the server knows the card by. The first
    // three are a Mac or a Hermes of before that: "All projects" opens, where the card is listed
    const follow = async (hash) => {
      await call("Emulation.setDeviceMetricsOverride", { width, height: 900, deviceScaleFactor: 1, mobile: width < 600 });
      await call("Page.navigate", { url: "about:blank" });
      await call("Page.navigate", { url: `http://127.0.0.1:${server.address().port}/${hash}` });
      await until("document.readyState === 'complete' && document.querySelectorAll('#left > *').length > 0");
      await js("hold.ms = 0");
    };

    test("a card's link opens All projects with that project's cards all shown, and Back goes to the list", async () => {
      cards = [card("o", { text: "Which day?", project: null }), ...[1, 2, 3, 4, 5, 6].map((n) => card(`m${n}`, { text: `Many ${n}?`, project: "Garden shed" }))];
      await follow("#Garden%20shed:which-roof");
      await atDepth(1);
      assert.match(await inside(), /All projects[\s\S]*Many 1\?[\s\S]*Many 6\?[\s\S]*Show fewer/);
      await js("history.back()");
      await atDepth(0);
      assert.match(await text("#left"), /No project, by area/);
    });

    test("a link to a card whose project has only cards that wait for a reply opens Messages, where the talks are", async () => {
      cards = [card("o", { text: "Which day?", project: null }), card("w", { text: "Which roof?", project: "Garden shed", waiting: true })];
      await follow("#Garden%20shed:which-roof");
      await until("place === 'msgs'");
    });

    test("a link with a name the page doesn't know, a private one or a broken one changes nothing", async () => {
      cards = [card("a"), card("secret", { private: true, project: undefined, text: undefined })];
      for (const hash of ["#attic:which-roof", "#Private:x", "#secret", "#%E0%A4%A", "#<img src=x>:y"]) {
        await follow(hash);
        await sleep(100);
        assert.equal(await depth(), 0, hash);
        assert.match(await text("#left"), /All projects\s*2/);
      }
      assert.equal(await js("document.querySelectorAll('#list img').length"), 0);
    });

    
    const ROOF = "Garden shed:which-roof", roof = (more) => { linkedTo = { [called(ROOF)]: { state: "open", id: "k2", title: null, text: "Which roof?", project: "Garden shed", at: new Date().toISOString(), answer: null, waits: false, topic: null, ...more } }; };
    const onLeft = (words) => until(`document.getElementById("list").innerText.includes(${q(words)})`);

    test("a card's link opens that card; answered there, it says so, and Back goes to All projects", async () => {
      roof();
      cards = madeCards();
      cards.find((c) => c.id === "k2").looked = "the notes"; 
      projects = madeUp();
      await follow("#Garden%20shed:which-roof");
      await atDepth(2);
      assert.match(await inside(), /‹ All projects[\s\S]*Which roof\?[\s\S]*red[\s\S]*Looked at first: the notes/);
      await sleep(600);
      roof({ state: "answered", answer: "red", waits: true });
      await press("red");
      await onLeft("You answered: red");
      await onLeft("takes it within a minute"); // sent
      assert.deepEqual(sent.at(-1), { id: "k2", words: "red", do: "answer" });
      assert.match(await inside(), /The Mac takes it within a minute/);
      await js("history.back()");
      await atDepth(1);
      assert.match(await inside(), /Which day\?/);
      linkedTo = {};
    });

    test("row: a card from a link stands alone; answered, it says so before it is sent, and Undo brings it back", async () => {
      roof();
      cards = madeCards();
      projects = madeUp();
      await follow("#Garden%20shed:which-roof");
      await atDepth(2);
      await js("hold.ms = 60000");
      await sleep(600);
      await press("red");
      assert.match(await inside(), /You answered: red[\s\S]*Not sent yet/);
      assert.equal(await js("document.querySelector('.rowbar')"), null);
      await js(`document.querySelector('.held button').click()`);
      assert.match(await inside(), /Which roof\?[\s\S]*red[\s\S]*blue/);
      assert.deepEqual(sent, []);
      linkedTo = {};
    });

    test("a link to one that is answered, put off, closed or not here says so; the topic is a link, and Back comes to it again", async () => {
      cards = madeCards();
      projects = madeUp();
      roof({ state: "answered", answer: "Tin will do", topic: { id: "walls", title: "Topic walls" } });
      await follow("#Garden%20shed:which-roof");
      await onLeft("You answered: Tin will do");
      assert.match(await inside(), /Which roof\?/);
      await press("Topic: Topic walls ›");
      await onLeft("○"); // an open step: only a topic's page has it
      assert.match(await text("#list"), /‹ Which roof\?[\s\S]*Topic walls/);
      await js("history.back()");
      await onLeft("You answered: Tin will do");
      cards = [card("k2", { text: "Which roof?", project: "Garden shed", until: Date.now() / 1000 + 86400 })];
      roof();
      await follow("#Garden%20shed:which-roof");
      await onLeft("Put off until");
      roof({ state: "closed" });
      await follow("#Garden%20shed:which-roof");
      await onLeft("It was closed without your answer");
      linkedTo = { [called("secret:x")]: { state: "gone" } };
      await follow("#secret:x");
      await onLeft("That card isn't here");
      assert.doesNotMatch(await onPage(), /secret/);
      linkedTo = {};
    });

    test("a second link pressed while the page is open opens that card, and one that comes in later shows by itself", async () => {
      cards = madeCards();
      projects = madeUp();
      linkedTo = { [called("p:day")]: { state: "open", id: "k3", text: "Which day?", project: null, at: new Date().toISOString() }, [called("p:new")]: { state: "gone" } };
      await follow("#p:day");
      await onLeft("Which day?");
      await js("void (location.hash = '#p:new')");
      await onLeft("That card isn't here");
      cards.push(card("k9", { text: "A new one?" }));
      linkedTo[called("p:new")] = { state: "open", id: "k9", text: "A new one?", project: "paint", at: new Date().toISOString() };
      await js("load()");
      await onLeft("A new one?");
      linkedTo = {};
    });

    test("the same link pressed again opens its card again, and Back from there goes up as ever", async () => {
      cards = madeCards();
      projects = madeUp();
      roof();
      await follow("#Garden%20shed:which-roof");
      await atDepth(2);
      await js("history.go(-2)");
      await atDepth(0);
      await js("void (location.hash = '#Garden%20shed:which-roof')");
      await atDepth(2);
      assert.match(await inside(), /Which roof\?/);
      await js("history.back()");
      await atDepth(1);
      assert.match(await inside(), /Which day\?/);
      linkedTo = {};
    });

    test("an address of any kind opens its place, a link pressed on the page is a step Back undoes, and Copy link gives the same address", async () => {
      cards = madeCards();
      projects = madeUp();
      cards.push(card("k9", { text: "A new one?" }));
      const walls = projects[1].topics[0], key = projects[1].project;
      linkedTo = {};
      await follow("#topic/walls");
      await onLeft("○"); // an open step: only a topic's page has it
      await js(`const a = Object.assign(document.createElement("a"), { href: location.origin + "/#card/k9" }); document.body.append(a); a.click(); a.remove()`);
      await until("history.state?.card?.id === 'k9'"); // its words are in the list beside the topic already, on a wide screen
      await onLeft("A new one?");
      await js("history.back()");
      await onLeft("○"); // an open step: only a topic's page has it
      await js("void (window.copied = [], navigator.clipboard.writeText = async (x) => void copied.push(x))");
      await press("More");
      await press("Copy link");
      await until("copied.length === 1");
      assert.equal(await js("copied[0] === location.origin + '/#topic/walls'"), true);
      await follow(`#project/${encodeURIComponent(key)}`);
      await onLeft(walls.title);
      await follow("#card/k9");
      await onLeft("A new one?");
      for (const [hash, words] of [["#topic/nothing", "That topic isn't here"], ["#talk/nothing", "That talk isn't here"], ["#project/nothing", "That project isn't here"], ["#card/nothing", "That card isn't here"], ["#decision/x/abc", "read on the Mac"]]) {
        await follow(hash);
        await onLeft(words);
        assert.doesNotMatch(await onPage(), /nothing|abc/);
      }
    });

    test("Back to a link's card, over another link or after the page was opened again, asks for it at once", async () => {
      cards = madeCards();
      projects = madeUp();
      roof({ state: "answered", answer: "Tin will do", topic: { id: "walls", title: "Topic walls" } });
      await follow("#Garden%20shed:which-roof");
      await onLeft("You answered: Tin will do");
      await press("Topic: Topic walls ›");
      await onLeft("○"); // an open step: only a topic's page has it
      await js("void (window.before = true)");
      await call("Page.reload");
      await until("!window.before && document.readyState === 'complete' && document.querySelectorAll('#left > *').length > 0");
      await onLeft("○"); // an open step: only a topic's page has it
      noList = true; // so it can't come with the list, which is asked for every 20 seconds
      try {
        await js("history.back()");
        await onLeft("You answered: Tin will do");
      } finally { noList = false; }
      linkedTo = {};
    });

    test("what turned private is gone from the page and from its memory: a plan's text, a link's card, what was answered", async () => {
      const KEY = "Recipe site:search", was = { state: "answered", id: "k9", title: null, text: "GONEcard words", project: "Recipe site", at: new Date().toISOString(), answer: "GONEanswer", waits: false, topic: { id: "asks", title: "Topic asks" } };
      [projects, cards, plans, linkedTo] = [madeUp(), madeCards(), { k1: "GONEplan text" }, { [called(KEY)]: was }];
      pressed = [{ id: "p1", card: "k2", do: "answer", text: "GONEpress", at: new Date().toISOString(), why: null, state: "waiting", project: "Garden shed", title: "Which roof?" }];
      await start();
      await js(`location.hash = ${q(encodeURIComponent(KEY))}`);
      await until("document.getElementById('list').innerText.includes('GONEanswer')");
      await press("Topic: Topic asks"); // the topic lies over the link's card
      await js("fetchPlan('k1')");
      await until("plans.k1 === 'GONEplan text'");
      linkedTo = { [called(KEY)]: { state: "gone" } };
      const shut = (c) => ({ id: c.id, rec: true, private: true, machine: "mac", at: c.at, until: 0 });
      cards = cards.map((c) => (c.id === "k1" ? shut(c) : c));
      pressed = [{ ...pressed[0], text: "", private: true, project: null, title: null }];
      await js("load()");
      await until("led.got.state === 'gone'");
      assert.equal(await js("JSON.stringify([data, plans, led]).includes('GONE')"), false);
      assert.equal(await js("document.body.innerText.includes('GONE') || JSON.stringify([{ ...localStorage }, history.state]).includes('GONE')"), false);
      await js("history.back()");
      await until("document.getElementById('list').innerText.includes(\"That card isn't here\")");
      await start();
      await press("All projects");
      await unfold("pressed");
      assert.match(await onPage(), /Private[^]*You answered: \(private\)/);
    });

    test("what was written on a topic, a project and a plan is in Messages and the search, opens there, and Back comes to the list", async () => {
      const at = (min) => new Date(Date.now() - min * 60000).toISOString(), say = (id, words, reply, min, asked, project = "Recipe site") => ({ id, at: at(min), kind: "discuss", private: false, project, text: words, came: reply, card: null, about: null, asked });
      cards = madeCards();
      projects = madeUp();
      const walls = projects[1].topics[0];
      walls.page = { next: "", waits: "", answers: [], came: [], since: null, new: 0, new_at: null, asked: [], older_answers: 0, older_came: 0, older_talk: 0,
        talk: [{ text: "Order the wood?", at: at(5), state: "done", why: "", reply: "Ten boards.", reply_at: at(4), needs: "" }] };
      boxes = [{ id: "b1", project: "Garden shed", quick: [{ text: "How many nails?", at: at(3), state: "done", why: "", reply: "Forty.", reply_at: at(2), needs: "" }], pressed: [], buttons: { show: [], more: [], say: "" } }];
      msgs = [say("w1", "How many nails?", "Forty.", 3, { card: null, topic: null }, "Garden shed"), say("w2", "Order the wood?", "Ten boards.", 5, { card: null, topic: "walls" }, "Garden shed"), say("w3", "Why seven?", "It is small.", 6, { card: "k1", topic: "asks" })];
      const search = (words) => js(`(() => { const s = document.getElementById("search"); s.value = ${q(words)}; s.dispatchEvent(new Event("input")); })()`);
      for (const [line, reply, words, there] of [["How many nails?", "forty", "Forty.", /‹ (Search|Messages)[\s\S]*Garden shed/], ["Order the wood?", "ten boards", "Ten boards.", /‹ (Search|Messages)[\s\S]*Topic walls/], ["Why seven?", "it is small", "Plan 7 is ready", /‹ (Search|Messages)/]]) {
        await start();
        await search(reply);
        await tap("#left .row", line);
        await onLeft(words);
        assert.match(await text("#list"), there, line);
        await js("history.back()");
        await until(`document.getElementById("search").value === ${q(reply)} && !document.getElementById("find").hidden`);
        await search("");
        await tap("#words button", "Messages");
        await tap("#left .row", line);
        await onLeft(words);
        assert.match(await text("#list"), /‹ Messages/, line);
        await js("history.back()");
        await until(`!document.getElementById("adding").hidden`);
        await tap("#words button", "Projects");
      }
      await search("nowhere at all");
      await onLeft("only the newest 20 are here: the Mac has all");
      boxes = [];
      msgs = [];
    });

    test("a topic or card named in a message is a link there, a private one is none, and Back comes to the message where it was", async () => {
      cards = [...madeCards(), card("named", { title: "Which roof do we use", text: "Which roof do we use?" }), card("hush", { private: true, title: "The quiet one here" })];
      projects = madeUp();
      Object.assign(projects[1].topics[0], { title: "Lay the new floor" });
      msgs = [{ id: "n1", at: new Date().toISOString(), kind: "discuss", private: false, project: "Recipe site", card: null, about: null, came: null,
        text: `${"A long line.\n".repeat(60)}Did we lay the new floor, and Which roof do we use? Not the quiet one here.` }];
      const links = () => js(`[...document.querySelectorAll('#list .say a, #list .reply a')].map((a) => a.textContent)`);
      for (const [name, there] of [["lay the new floor", /Lay the new floor/], ["Which roof do we use", /Which roof do we use\?/]]) {
        await start();
        await tap("#words button", "Messages");
        await tap("#left .row", "A long line.");
        await onLeft("Not the quiet one here.");
        assert.deepEqual(await links(), ["lay the new floor", "Which roof do we use"]);
        await js(`document.querySelector('#list .say a').scrollIntoView({ block: "center" })`);
        const was = await js("[scrollY, document.getElementById('side').scrollTop]");
        await sleep(800); // A tap right after the layout moved does nothing
        await tap("#list .say a", name);
        assert.match(await text("#list"), there, name);
        assert.match(await text("#list"), /‹ /, name);
        await js("history.back()");
        await onLeft("Not the quiet one here.");
        await until(`String([scrollY, document.getElementById('side').scrollTop]) === ${q(String(was))}`);
      }
      const page = () => js(`document.getElementById("list").innerHTML`);
      assert.match(await page(), /<a[^>]*>lay the new floor/);
      Object.assign(projects[1].topics[0], { title: "A private topic", private: true });
      cards = cards.map((c) => (c.id === "named" ? { id: c.id, private: true } : c));
      await js("load()");
      await until(`!document.querySelector('#list .say a, #list .reply a')`);
      assert.match(await page(), /Did we lay the new floor, and Which roof do we use\? Not/); // the words as they were, and no mark that there was a link
      msgs = [];
    });

    // The tasks. The board is made up, as the dashboard prints it; the server's own code reads it.
    const day = (n) => new Date(Date.now() + n * 86400000).toLocaleDateString("sv-SE");
    const task = (id, state, more = {}) => ({ id, title: `Task ${id}`, under: "shed", area: "home", context: null, minutes: null, priority: 4, due: null, deadline: null, step: false, recurring: false, asleep: null, state, ...more });
    const someTasks = () => [
      task("t1", "todo", { title: "Order the roof", context: "computer", minutes: 30, due: day(0) }),
      task("t2", "doing", { title: "Pick the lens", context: "home", minutes: 10 }),
      task("t3", "todo", { title: "Call the paint shop", context: "phone", minutes: 10 }),
      task("t4", "backlog", { title: "Measure the door", context: "home", minutes: 10 }),
      task("t5", "todo", { title: "File the bill", under: null, area: "financial", context: "computer", minutes: 60, deadline: day(1) }),
      task("t6", "waiting", { title: "Wait for the glue", context: "waiting" }),
      task("t7", "todo", { title: "Sleeping one", due: day(-2), asleep: Date.now() + 3600000 }),
      task("t8", "todo", { title: "Ask about the tent", under: "trip", area: "family", context: "phone", minutes: 20 }),
      task("t9", "todo", { title: "A step", context: "phone", minutes: 10, step: true }),
    ];
    const withTasks = (list = someTasks(), more = {}) => {
      board = { at: Date.now() / 1000, failed: false, reading: false, today: day(0), notes: { shed: true, quiet: true }, link: "https://app.todoist.com/app/task/", words: "Open in Todoist", list, ...more };
    };
    const rows = () => js(`[...document.querySelectorAll(${q(where)} + " .task .row")].map((b) => b.dataset.id)`);
    const allTasks = () => tap("#left .pl", "All projects");

    test("a family request is in the number and in All projects, above what is only due", async () => {
      withTasks([task("t1", "todo", { title: "Order the roof", due: day(0) }), task("t6", "todo", { title: "Pip asks for tape", request: "Pip" })]);
      cards = [];
      await start();
      assert.match(await text("#left"), /All projects\s*2/);
      await tap("#left .pl", "All projects");
      assert.match(await inside(), /Pip asks for tape[\s\S]*Due · 1[\s\S]*Order the roof/);
    });

    test("Ask on a task: its opened line has its talk and one box, and a press is drawn once", async () => {
      const at = new Date().toISOString();
      withTasks([task("t1", "todo", { title: "Order the roof", due: day(0) }), task("t2", "todo", { title: "Pick the lens", due: day(0) })]);
      cards = [];
      onMessages = { id: "box1", on: true, quick: [], pressed: [] };
      tasked = [{ id: "t1", thread: [{ you: true, text: "Which tiles?", at }, { you: false, text: "The red ones.", at }] }];
      await start();
      await allTasks();
      assert.doesNotMatch(await inside(), /Which tiles/); // folded: two lines a task
      await js("open.add('task:t1'), open.add('task:t2'), draw()");
      assert.equal((await inside()).split("The red ones.").length, 2); // on its own task alone
      assert.equal(await js(`document.querySelectorAll('[data-k^="on:task:"]').length`), 2);
      await type("on:task:t1", "How many?");
      await js(`[...document.querySelector('[data-k="on:task:t1"]').closest(".task").querySelectorAll("button")].find((b) => b.textContent === "Ask").click()`);
      await until("document.querySelector('[data-k=\"on:task:t1\"]').value === '' && document.body.innerText.includes('You: How many?')"); // the press is drawn with the list that comes after
      assert.deepEqual(acted.map((x) => [x.id, x.do, x.words]), [["box1", "box-on", "task t1 | How many?"]]);
      assert.match(await inside(), /You: How many\?/);
      tasked[0].thread.push({ you: true, text: "How many?", at: new Date(Date.now() + 1000).toISOString() });
      await js("load()");
      await until(`!document.body.innerText.includes("You: How many?")`);
      assert.equal((await inside()).split("How many?").length, 2);
      assert.match(await js(`notUsed({ do: "box-on", why: "moved" })`), /that task isn't open any more/);
      assert.equal(await js("document.documentElement.scrollWidth - innerWidth"), 0);
      onMessages = null;
      tasked = [];
    });

    test("due tasks and subtasks are in the number and on top of All projects, a snoozed one is not", async () => {
      withTasks();
      cards = [card("a", { project: "shed" }), card("w", { project: "shed", waiting: true })];
      await start();
      assert.match(await text("#left"), /All projects\s*4/); // A card, the due one, the deadline, the step
      assert.match(await text("#words"), /Projects\s*4/);
      assert.match(await text("#left"), /Order the roof|Question a\?/);
      assert.match(await text("#left"), /quiet[\s\S]*Nothing open|Nothing open[\s\S]*quiet/i);
      await tap("#left .pl", "All projects");
      assert.match(await inside(), /Question a\?[\s\S]*A step[\s\S]*Due · 2[\s\S]*Order the roof/); // what waits on you, then what is only due
      assert.doesNotMatch(await inside(), /Waiting for a reply|Question w\?/); // it is a talk in Messages
      assert.match(await inside(), /File the bill/);
      assert.doesNotMatch((await inside()).split("All other tasks")[0], /Sleeping one|Call the paint shop/);
    });

    test("a task an agent asks about is counted as the Mac's screen counts it: by its question, a subtask by both", async () => {
      withTasks([task("t1", "todo", { due: day(0) }), task("t2", "todo", { step: true }), task("t3", "todo", { due: day(0) })]);
      cards = [card("g", { rec: false, project: "shed", kind: "choose", about: "t1" })];
      asked = ["t1", "t2"];
      const mac = { questions: [{ id: "g1", task: "q1" }, { id: "g2", task: "q2" }], queue: [{ id: "q1", attrs: { ref: "t1" } }, { id: "q2", attrs: { ref: "t2" } }],
        cards: { items: ["t1", "t2", "t3"].map((t) => ({ id: `t:${t}`, kind: t === "t2" ? "step" : "task", task: t, needs: true })) } };
      cards.push(card("h", { rec: false, project: "shed", kind: "choose", about: "t2" }));
      await start();
      assert.equal(counts(mac).needs, 4);
      assert.match(await text("#words"), /Projects\s*4/);
      await tap("#left .pl", "All projects");
      assert.doesNotMatch(await inside(), /Task t1/);
      assert.match(await inside(), /Task t2|more from shed/);
    });

    test("unfolded, the page opens on a card that needs the person, and the headings add up to the number", async () => {
      withTasks([task("t1", "todo", { due: day(0), under: "trip" })]);
      const hour = (n) => new Date(Date.now() - n * 3600000).toISOString();
      cards = [card("w", { project: "attic", waiting: true, at: hour(9) }), card("a", { project: "shed", at: hour(1) }), card("b", { project: "shed", at: hour(2), waiting: true })];
      await start();
      if (width >= 700) {
        assert.match(await text("#side"), /Question a\?/);
        assert.doesNotMatch(await text("#side"), /Question w\?/);
      }
      await tap("#left .pl", "All projects");
      const counts = await texts(`${where} .sect .n`);
      assert.equal(counts.reduce((sum, n) => sum + Number(n), 0), 2);
      assert.match(await text("#words"), /Projects\s*2/);
      assert.doesNotMatch(await inside(), /Question w\?/); // it is a talk in Messages
    });

    test("with no view pressed: what waits, what is due, then every other task, the backlog folded; a task opens in its place", async () => {
      withTasks();
      await start();
      await allTasks();
      assert.deepEqual((await rows()).sort(), ["t1", "t5", "t9"]); // A step and what is due; the rest is one line
      assert.match(await inside(), /All other tasks · 5\s+4 to do · 1 in the backlog[\s\S]*Put off · 1/);
      await tap(`${where} button`, "All other tasks");
      assert.deepEqual((await rows()).slice(3), ["t2", "t3", "t8", "t6", "t4"]);
      inOrder(await inside(), ["All other tasks", "Doing · 1", "To do · 2", "Waiting · 1", "Backlog · 1"]);
      await tap(`${where} .row`, "Order the roof");
      assert.deepEqual(await links(), []); // the way to Todoist is under "More"
      await tap(`${where} .task.on button`, "More");
      assert.deepEqual(await links(), [web("Open in Todoist", "https://app.todoist.com/app/task/1")]);
      await js("load()");
      assert.equal(await js(`document.querySelectorAll(${q(where)} + " .task.on").length`), 1);
      assert.equal(await sideways(), 0);
    });

    test("a project's page and an area's have their tasks, and search finds them", async () => {
      withTasks();
      await start();
      await tap("#left .pl", "shed");
      assert.match(await inside(), /Needs you · 2[\s\S]*Order the roof[\s\S]*Tasks · 5\s+4 to do · 1 in the backlog/i);
      await tap(`${where} button`, "Tasks · 5");
      inOrder(await inside(), ["Pick the lens", "Backlog · 1", "Measure the door"]);
      assert.doesNotMatch(await inside(), /Ask about the tent/);
      await js("history.back()");
      await atDepth(0);
      await tap("#left .pl", "Financial");
      assert.match(await inside(), /File the bill/);
      await js("history.back()");
      await atDepth(0);
      await js(`(() => { const s = document.getElementById("search"); s.value = "tent"; s.dispatchEvent(new Event("input")); })()`);
      assert.match(await onPage(), /Tasks[\s\S]*Ask about the tent/i);
      await js(`(() => { const s = document.getElementById("search"); s.value = ""; s.dispatchEvent(new Event("input")); })()`);
    });

    test("a long list shows fifty, and fifty more at a press", async () => {
      withTasks(Array.from({ length: 120 }, (_, i) => task(`t${100 + i}`, "todo")));
      await start();
      await allTasks();
      await unfold("rest");
      assert.equal((await rows()).length, 50);
      await tap(`${where} button`, "70 more");
      assert.equal((await rows()).length, 100);
      await tap(`${where} button`, "20 more");
      assert.equal((await rows()).length, 120);
    });

    test("before the first reading it says so, and after a failed one how old the tasks are", async () => {
      withTasks([], { at: null, reading: true });
      cards = [card("a")];
      await start();
      assert.match(await text("#age"), /Reading your tasks…/);
      await allTasks();
      assert.match(await inside(), /Reading your tasks…/);
      withTasks(someTasks(), { at: Date.now() / 1000 - 600, failed: true });
      await js("load()");
      assert.match(await text("#age"), /Can't read your tasks now: they are from 10 min ago/);
      assert.match(await inside(), /Order the roof/);
    });

    // the views: a button each, a filter of drop-downs, and their names behind the gear
    const viewButtons = () => texts(`${where} .views button`);
    const lit = () => texts(`${where} .views button.on`);
    const says = () => text(`${where} .says span`);
    const pickView = (key, label) => js(`(() => { const s = document.querySelector('${where} [data-pick="${key}"]'), o = [...s.options].find((o) => o.textContent.replace(/ · \\d+$/, "") === ${q(label)}); if (!o) throw new Error("no " + ${q(label)} + " in " + [...s.options].map((o) => o.textContent)); s.value = o.value; s.onchange(); })()`);
    const settled = () => until("!busy && document.getElementById('said').innerText !== 'Sending…'");
    const lineIds = () => js(`[...document.querySelectorAll('${where} [data-id]')].map((b) => b.dataset.id)`);
    const gear = async () => { await sleep(600); await js("document.getElementById('gear').click()"); await until(`document.querySelector('${where} .editor')`); };
    const viewsPage = async (list = structuredClone(START)) => {
      [views, cards, projects] = [list, madeCards(), madeUp()];
      withTasks([...someTasks(), task("t10", "todo", { title: "Buy the paint", under: "Garden shed", context: "errands", minutes: 20 })], { notes: { shed: true, "Garden shed": true }, areas: { shed: "home", "Garden shed": "home" } });
      await js("localStorage.removeItem('gi-view')").catch(() => {});
      await start();
      assert.equal(await depth(), 0); // it still opens on the list of projects
      assert.match(await text("#left"), /All projects/);
      await tap("#left .pl", "All projects");
    };

    test("a project's page has the same buttons, shows that project's part of a view, and leaves All projects as it was", async () => {
      await viewsPage([...structuredClone(START), { ...START[0], name: "Elsewhere", project: "Recipe site" }]);
      const list = async () => { await js("history.back()"); await until("(history.state?.depth ?? 0) === 0"); }; // narrow: the list is under the page
      await list();
      await tap("#left .pl", "Garden shed");
      assert.deepEqual([await viewButtons(), await lit()], [START.map((v) => v.name), []]);
      const whole = await inside();
      await tap(`${where} .views button`, "Waiting on me");
      assert.deepEqual(await lit(), ["Waiting on me"]);
      assert.match(await inside(), /Garden shed\n/);
      assert.equal(await js(`document.querySelectorAll(${q(where)} + " .says").length`), 0);
      await snap("views-project");
      await tap(`${where} .views button`, "Waiting on me");
      assert.equal(await inside(), whole);
      await list();
      await tap("#left .pl", "All projects");
      assert.deepEqual(await lit(), []);
    });

    test("the views are buttons on All projects, one shows what it says, and pressed again everything is back", async () => {
      await viewsPage();
      assert.deepEqual([await viewButtons(), await lit()], [START.map((v) => v.name), []]);
      await snap("views-none");
      await tap(`${where} .views button`, "Waiting on me");
      assert.deepEqual(await lit(), ["Waiting on me"]);
      assert.match(await says(), / · \d+$/);
      inOrder(await inside(), ["Which roof?"]);
      assert.doesNotMatch(await inside(), /Pick the lens|Order the roof/); // it is only due, so it waits for nobody
      await sticks();
      await snap("views-one");
      await start(); // A reload keeps it
      await tap("#left .pl", "All projects");
      assert.deepEqual(await lit(), ["Waiting on me"]);
      await tap(`${where} .views button`, "Waiting on me");
      assert.deepEqual(await lit(), []);
      assert.match(await inside(), /All other tasks/);
    });

    test("a filter is picked from drop-downs, kept as a view, changed, put back and taken away again", async () => {
      await viewsPage();
      await tap(`${where} .says button`, "Filter");
      await sticks();
      // each choice says how many it gives, and those that give nothing wait behind Show all
      const offeredOf = (key) => js(`[...document.querySelector('${where} .drops select[data-pick="${key}"]').options].map((o) => o.text)`);
      const short = await offeredOf("status");
      await tap(`${where} .drops button`, "Show all");
      const whole = await offeredOf("status");
      assert.ok(whole.length > short.length && whole.some((t) => / · 0$/.test(t)) && !short.slice(1).some((t) => / · 0$/.test(t)), `${short} / ${whole}`);
      await pickView("what", "tasks");
      await until(`[...document.querySelectorAll('${where} .drops button')].some((b) => b.innerText === "Show all")`); // A pick holds them back again
      const said = (await offeredOf("place")).find((t) => t.startsWith("by phone")).match(/ · (\d+)$/)[1];
      await pickView("place", "by phone");
      assert.equal((await js(`document.querySelector('${where} .says span').innerText`)).match(/ · (\d+)$/)[1], said);
      assert.match(await inside(), /Keep this as a view\?/);
      assert.match(await inside(), /Due, whatever fits[\s\S]*Order the roof/i); // due, and not in it by its place alone
      assert.match(await inside(), /Waits for you or is due, and isn't in this · \d+/);
      assert.match(await inside(), /\d+ tasks? (has|have) no place, so (it isn't|they aren't) listed/);
      await sticks();
      await snap("views-filter");
      await tap(`${where} .save button`, "Save as a view");
      await type("view:name", "On the phone");
      await sticks();
      await tap(`${where} .save button`, "Save");
      await until(`document.querySelector('${where}').innerText.includes('is a view on this phone now')`);
      await settled();
      assert.deepEqual([(await viewButtons()).at(-1), await lit(), views.at(-1).place, views.at(-1).what], ["On the phone", ["On the phone"], "phone", "task"]);
      await tap(`${where} .save button`, "Undo");
      await settled();
      await until(`document.querySelectorAll('${where} .views button').length === ${START.length}`);
      assert.equal(views.length, START.length);
      assert.match(await inside(), /Keep this as a view\?/); // the picks are still there
      await tap(`${where} .save button`, "Clear");
      assert.doesNotMatch(await inside(), /Keep this as a view/);

      await tap(`${where} .views button`, "Waiting on me");
      await tap(`${where} .says button`, "Filter");
      await pickView("order", "newest first");
      assert.match(await inside(), /“Waiting on me”, changed/);
      await tap(`${where} .save button`, "Change “Waiting on me”");
      await until(`document.querySelector('${where}').innerText.includes('is changed.')`);
      await settled();
      assert.notEqual(views[0].order, "");
      await tap(`${where} .save button`, "Undo");
      await settled();
      assert.deepEqual(views, START);
    });

    // Folded by state
    const calmPage = async (n = 1) => {
      const long = "The long overview of the household paperwork and every single projection of it, for a hundred years to come";
      const wait = (id, waiting) => topic(id, "blocked", { title: `${long} ${id}`, line: long, waiting });
      projects = madeUp();
      projects[0].topics.push(...Array.from({ length: n }, (_, i) => [wait(`d${i}`, { why: long, on: null, until: day(9) }), wait(`o${i}`, { why: long, on: long, until: day(3) }), wait(`n${i}`, { why: "", on: null, until: null })]).flat(), topic("said", "done", { signed: 0, ended: Math.floor(Date.now() / 1000) - 100 }));
      cards = [...madeCards(), card("k4", { text: `**${"A question with many words in it ".repeat(3).trim().slice(0, 88)}?** And the rest of it.`, short: `${"A question with many words in it ".repeat(3).trim().slice(0, 88)}?`, size: { secs: 100, words: "to try, 4 steps, 3 min" }, project: "Recipe site" })];
      withTasks([...Array.from({ length: 5 }, (_, i) => task(`u${i}`, "todo", { title: `${long} ${i}`, under: "Recipe site", due: day(i ? 0 : -2) })), task("r1", "todo", { under: "Recipe site" }), task("r2", "backlog", { under: "Recipe site" })]);
      fin = [{ id: "f1", at: new Date().toISOString(), kind: "report", private: false, project: "paint", title: long, text: "Painted it.", left: null }];
      await start();
    };
    const shot72 = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/${name}-${at}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: true })).data, "base64"));
    const foldsOpen = () => js(`[...document.querySelectorAll('${where} .fold')].filter((b) => b.ariaExpanded === "true").length`);

    test("a project and All projects are folded by state, nothing sticks out folded or unfolded, and what is unfolded outlasts a refresh and a reload", async () => {
      await calmPage();
      await tap("#left .pl", "Recipe site");
      inOrder(await inside(), ["Needs you · 7", "to try, 4 steps, 3 min", "Due · 5", "1 late", "With the desk · 1", "Working now · 1", "Planned · 1", "next: Topic next", "Waiting · 4", "first back", "1 without a date", "No plan yet · 1", "Tasks · 2", "1 to do · 1 in the backlog", "Done · 2", "1 to sign off"]);
      await sticks();
      assert.ok(await js(`[...document.querySelectorAll('${where} .short')].every((e) => e.getBoundingClientRect().height <= 2 * parseFloat(getComputedStyle(e).lineHeight) + 1)`), "two rows at most");
      await shot72("calm-project");
      for (const name of ["Due · 5", "Planned · 1", "Waiting · 4", "No plan yet · 1", "Tasks · 2", "Done · 2"]) await tap(`${where} .fold`, name);
      await sticks();
      inOrder(await inside(), ["Back on a date · 2", "After another topic · 1", "after The long", "Without a date · 1", "Backlog · 1"]);
      await shot72("calm-project-open");
      assert.equal(await foldsOpen(), 6);
      await js("load()");
      assert.equal(await foldsOpen(), 6);
      assert.ok(await js(`[...document.querySelectorAll('${where} .fold')].every((b) => b.getBoundingClientRect().height >= 40)`), "big enough for a thumb");
      await start();
      await tap("#left .pl", "Recipe site");
      assert.equal(await foldsOpen(), 6);
      await js("history.back()");
      await atDepth(0);
      await tap("#left .pl", "All projects");
      inOrder(await inside(), ["Which roof?", "Due · 5", "1 late", "All other tasks · 2", "Finished, last 7 days · 1"]);
      await sticks();
      await shot72("calm-all");
      for (const name of ["Due · 5", "All other tasks", "Finished"]) await tap(`${where} .fold`, name);
      await sticks();
      await shot72("calm-all-open");
    });

    test("words without a break stick out nowhere, also at 320 px, and what is pressed is big enough", async () => {
      const long = "W".repeat(120);
      projects = [{ project: long, queue: true, open: OPEN, done: 0, state: "needs", first: long, sessions: [], cards: [], topics: [topic("asks", "needs", { title: long, cards: ["k"] }), topic("plan", "planned", { title: long }),
        topic("rain", "blocked", { title: long, line: long, waiting: { why: long, on: long, until: day(3) } }), topic("wet", "blocked", { title: long, line: long, waiting: { why: long, on: null, until: day(3) } })] }];
      cards = [card("k", { text: `${long}?`, short: `${long.slice(0, 89)}…`, size: { secs: 60, words: "in your words, 1 min" }, project: long })];
      withTasks([task("l1", "todo", { title: long, under: long }), task("l2", "todo", { title: long, under: long, due: day(-1) })]);
      fin = [];
      const own = width;
      for (width of at < 700 ? [320, at] : [at]) {
        await start();
        await tap("#left .pl", long);
        await sticks();
        for (const name of ["Planned", "Waiting", "Tasks"]) if (!(await js(`[...document.querySelectorAll('${where} .fold')].find((b) => b.innerText.includes("${name}")).ariaExpanded === "true"`))) await tap(`${where} .fold`, name);
        await sticks();
        assert.ok(await js(`[...document.querySelectorAll('${where} .fold, ${where} .row')].every((b) => b.getBoundingClientRect().height >= 40)`));
        await tap(`${where} .row`, "in your words");
        await sticks();
        assert.ok(await js(`document.querySelector('${where} .its').getBoundingClientRect().height >= 36`)); // as every other way out of a card
      }
      width = own;
    });

    test("a refresh takes no typed word, no fold and no place in the box; a put-off task is two presses from coming back", async () => {
      await calmPage();
      boxes = [{ id: "b", project: "Recipe site", quick: [], do: ["ask"], pressed: [] }];
      const list = [...board.list, task("z1", "todo", { title: "Sort the seeds", asleep: Date.now() + 9e7 })];
      withTasks(list);
      [pressedTasks, taskReply] = [[], null];
      await start();
      await tap("#left .pl", "All projects");
      await tap(`${where} .fold`, "Put off · 1");
      await tap(`${where} .task .row`, "Sort the seeds");
      await tap(`${where} .task.on .go button`, "Bring it back");
      await until("!tasks().find((t) => t.id === 'z1').asleep");
      assert.deepEqual(pressedTasks.map((p) => [p.id, p.do]), [["z1", "back"]]);
      assert.doesNotMatch(await inside(), /Put off · 1/);
      await tap(`${where} .row`, "A question with many words");
      await type("w:k4", "half a sen");
      await js(`(() => { const t = document.querySelector('[data-k="w:k4"]'); t.focus(); t.setSelectionRange(4, 4); })()`);
      projects[0].topics.find((t) => t.id === "next").cards = ["k4"]; // its topic comes in under the hand: the card is drawn anew
      await js("load()");
      assert.match(await inside(), /Topic next ›/);
      assert.deepEqual(await js(`(() => { const t = document.activeElement; return [t.dataset.k, t.value, t.selectionStart]; })()`), ["w:k4", "half a sen", 4]);
      await js("history.back()");
      await atDepth(1);
      assert.match(await inside(), /All projects/);
    });

    test("with the Mac shut the folded page shows, with its age; from an older Mac nothing is folded by state", async () => {
      await calmPage();
      machineAt = new Date(Date.now() - 9 * HOUR * 1000).toISOString();
      await js("load()");
      await tap("#left .pl", "Recipe site");
      assert.match(await text("#age"), /No word from the Mac since/);
      inOrder(await inside(), ["Needs you · 7", "Planned · 1", "Waiting · 4"]);
      for (const p of projects) { delete p.open; for (const t of p.topics) delete t.waiting; }
      await js("load()");
      inOrder(await inside(), ["Planned · 1", "Topic next", "Waiting · 4", "Topic held", "Waits for the paint · until 2027-01-05", "No plan yet · 1", "Topic bare", "Done · 2", "Topic over"]);
      await sticks();
    });

    test("a hundred and fifty topics that wait open at once and stick out nowhere", async () => {
      await calmPage(50);
      await tap("#left .pl", "Recipe site");
      const took = await js(`(() => { const t = performance.now(); [...document.querySelectorAll('${where} .fold')].find((b) => b.innerText.includes("Waiting · 151")).click(); return performance.now() - t; })()`);
      assert.ok(took < 500, `${took} ms`);
      assert.equal(await js(`document.querySelectorAll('${where} .mark.blocked').length`), 151);
      await sticks();
    });

    test("the gear's page gives the views other names, moves and takes away, each with its way back; a refusal is said and nothing is lost", async () => {
      await viewsPage();
      await gear();
      await sticks();
      await snap("views-edit");
      const small = (name, what) => js(`document.querySelector('${where} [aria-label=' + JSON.stringify(${q(`${what}: ${name}`)}) + ']').click()`);
      await small("Due today", "Move up");
      await until(`document.querySelector('${where}').innerText.includes('is moved')`);
      await settled();
      assert.equal(views[0].name, "Due today");
      await tap(`${where} .save button`, "Undo");
      await settled();
      await small("Due today", "Delete");
      await until(`document.querySelector('${where}').innerText.includes('is deleted')`);
      await settled();
      assert.equal(views.length, START.length - 1);
      await tap(`${where} .save button`, "Undo");
      await settled();
      assert.deepEqual(views, START);
      await type("view:n:Due today", "Today");
      refuse = "Not saved: the disk is full";
      await tap(`${where} .editor button`, "Done");
      await until("document.getElementById('said').innerText.includes('the disk is full')");
      assert.equal(await js(`document.querySelector('[data-k="view:n:Due today"]').value`), "Today");
      refuse = null;
      await settled();
      await tap(`${where} .editor button`, "Done");
      await until(`document.querySelector('${where}').innerText.includes('has its new name')`);
      await settled();
      assert.deepEqual([views[1].name, await js(`document.querySelectorAll('${where} .editor').length`)], ["Today", 0]);
    });

    test("a view pressed off, or picks cleared, leave All projects open, also beside the list", async () => {
      await viewsPage();
      await tap(`${where} .views button`, "Waiting on me");
      await start(); // with two sides the view is there at once, with no level open
      if (at < 800) await tap("#left .pl", "All projects");
      assert.deepEqual(await lit(), ["Waiting on me"]);
      await tap(`${where} .views button`, "Waiting on me");
      await sleep(300);
      assert.deepEqual([await viewButtons(), await lit()], [START.map((v) => v.name), []]);
      assert.match(await inside(), /All other tasks/);
      assert.equal(await sideways(), 0);
    });

    test("every button and box of the views is big enough for a thumb", async () => {
      await viewsPage();
      await tap(`${where} .says button`, "Filter");
      await pickView("what", "tasks");
      const small = () => js(`[...document.querySelectorAll('${where} .views button, ${where} .says button, ${where} .drops select, ${where} .drops button, ${where} .save button, ${where} .save input, ${where} .editor button, ${where} .editor input')].map((b) => [b.innerText || b.ariaLabel, Math.round(b.getBoundingClientRect().width), Math.round(b.getBoundingClientRect().height)]).filter(([, w, h]) => w < 36 || h < 40)`);
      assert.deepEqual(await small(), []);
      await tap(`${where} .save button`, "Save as a view");
      assert.deepEqual(await small(), []);
      await gear();
      assert.deepEqual(await small(), []);
    });

    test("Back from what a view opened goes up one level, to the view", async () => {
      await viewsPage([...structuredClone(START), { ...START[0], name: "Came out", what: "topic", status: "", show: "last", group: "none", order: "new" }]);
      await tap(`${where} .views button`, "Waiting on me");
      for (const line of ["Which roof?", "Topic asks"]) {
        if (line === "Topic asks") {
          await tap(`${where} .views button`, "Came out");
        }
        await tap(`${where} button.row`, line);
        await atDepth(2);
        await sleep(600);
        assert.match(await onPage(), new RegExp(line.replace("?", "\\?")));
        await js("history.back()");
        await atDepth(1);
        assert.equal((await lit()).length, 1);
        await sleep(600);
      }
      await js("history.back()");
      await atDepth(0);
      assert.match(await text("#left"), /All projects/);
    });

    test("an empty view says so and the ways on, and an answer nobody took is on top in every view", async () => {
      await viewsPage([{ ...START[0], name: "Never", what: "task", project: "nowhere", status: "blocked" }, ...structuredClone(START)]);
      pressed = [{ id: "x", card: "k2", do: "answer", text: "slate", at: new Date().toISOString(), state: "unused", why: "second", about: "Which roof?" }];
      await tap(`${where} .views button`, "Never");
      await js("load()");
      assert.match(await inside(), /Nothing here now/);
      inOrder(await inside(), ["slate", "Nothing here now"]);
      await tap(`${where} button`, "Show everything");
      assert.deepEqual(await lit(), []);
      pressed = [];
    });

    test("a list that doesn't read is said and everything shows; odd names are only text and stick out nowhere", async () => {
      await viewsPage();
      [views, viewsFailed] = [null, "views.json doesn't read"];
      await js("load()");
      assert.match(await inside(), /Can't read your views, so everything shows/);
      assert.match(await inside(), /Which roof\?[\s\S]*All other tasks/);
      viewsFailed = null;
      await viewsPage([...START, { ...START[0], name: "<img src=x onerror=alert(1)>" }, { ...START[0], name: "W".repeat(120) }, { ...START[0], name: "a long name of words ".repeat(5).trim(), colour: "red", what: "hologram" }]);
      await sticks();
      assert.equal(await js("document.querySelectorAll('#list img').length"), 0);
      for (let i = 0; i < 3; i++) {
        await js(`[...document.querySelectorAll('${where} .views button')].at(-1 - ${i}).click()`);
        assert.equal(await sideways(), 0);
      }
      await gear();
      await sticks();
      assert.equal(await js(`[...document.querySelectorAll('${where} .views button, ${where} .ed > *, ${where} .save > *')].every((b) => b.getBoundingClientRect().right <= innerWidth && b.getBoundingClientRect().left >= 0)`), true);
    });

    test("after a night with the Mac shut and yesterday's tasks, what is due today is due and in the number", async () => {
      cards = [];
      withTasks([task("t1", "todo", { title: "Order the roof", due: day(0) })], { today: day(-1), at: Date.now() / 1000 - 30000, failed: true });
      machineAt = new Date(Date.now() - 9 * 3600000).toISOString();
      views = structuredClone(START);
      await start();
      assert.match(await text("#left"), /All projects\s*1/);
      await tap("#left .pl", "All projects");
      await tap(`${where} .views button`, "Due today");
      assert.match(await inside(), /Order the roof/);
    });

    // The buttons. Which a task has comes from the server's own code; the made-up server only takes the press.
    const buttonTasks = () => [
      task("t1", "todo", { title: "Order the roof", context: "computer", due: day(0) }),
      task("t2", "doing", { title: "Pick the lens" }),
      task("t3", "todo", { title: "Call the paint shop" }),
      task("t4", "todo", { title: "Water the plants", recurring: true, due: day(0) }),
      task("t5", "todo", { title: "A step", step: true }),
      task("t6", "todo", { title: "Pip asks for tape", request: "Pip" }),
    ];
    const openTask = async (title, list = buttonTasks()) => {
      [pressedTasks, taskReply] = [[], null];
      withTasks(list);
      await start();
      await allTasks();
      await unfold("rest", "due");
      await tap(`${where} .row`, title);
    };
    const onTask = () => texts(`${where} .task.on button:not(.row):not(.tickbox)`);
    const boxOf = (id) => `document.querySelector(${q(where)} + ' .task [data-id="${id}"]')?.closest(".line").querySelector("button.tickbox")`;
    const bt = (words) => js(`(() => { const b = [...document.querySelectorAll(${q(where)} + " .task button:not(.row)")].find((b) => b.innerText.trim() === ${q(words)});
      if (!b) throw new Error("no button " + ${q(words)}); b.click(); })()`);
    const sentTask = () => pressedTasks.map((p) => [p.id, p.do, p.value]);
    const setDate = (key, value) => js(`(() => { const i = document.querySelector(${q(where)} + ' [data-d="${key}"]'); i.value = ${q(value)}; i.oninput(); })()`);
    const lineOf = (id) => js(`document.querySelector(${q(where)} + ' .task [data-id="${id}"]')?.closest(".task").innerText.replace(/\\s+/g, " ") ?? null`);
    const got = async (n) => { for (let i = 0; i < 100 && pressedTasks.length < n; i++) await sleep(50); assert.equal(pressedTasks.length, n); };

    test("each task has the buttons that fit it, and no others", async () => {
      await openTask("Call the paint shop");
      assert.deepEqual(await onTask(), ["Done", "I'm on it", "Put off", "More"]);
      await bt("Put off");
      assert.deepEqual((await onTask()).slice(4), ["1 hour", "Tomorrow", "1 week", "1 month"]);
      await bt("More");
      const all = await onTask();
      assert.deepEqual(all.slice(-4), ["Move to backlog", "Wait until", "Date", "Place"]);
      for (const [press, asks] of [["Wait until", ["Wait"]], ["Date", ["Today", "Tomorrow", "In a week", "No date", "Set date"]], ["Place", ["home", "errands", "phone", "computer", "driving", "online"]]]) {
        await bt(press);
        assert.deepEqual((await onTask()).slice(8), asks); // one at a time
        assert.equal(await sideways(), 0);
      }
      for (const [title, has, not] of [["Order the roof", ["Wait until", "Date"], ["Move to backlog"]], ["Water the plants", ["Place"], ["Wait until", "Date", "Move to backlog"]],
        ["A step", ["Wait until"], ["Move to backlog"]]]) {
        await openTask(title);
        await bt("More");
        const found = await onTask();
        for (const words of has) assert.ok(found.includes(words), `${title}: ${words}`);
        for (const words of not) assert.ok(!found.includes(words), `${title}: not ${words}`);
      }
      await openTask("Pick the lens");
      assert.deepEqual(await onTask(), ["Done", "Not on it", "Put off", "More"]);
      await openTask("Pip asks for tape");
      assert.deepEqual(await onTask(), ["Do it", "Not now", "Done", "Can't"]);
    });

    test("each button sends its word and value, with the lock's headers", async () => {
      for (const [title, presses, sends] of [
        ["Call the paint shop", ["I'm on it"], ["t3", "doing", ""]], ["Pick the lens", ["Not on it"], ["t2", "off", ""]],
        ["Call the paint shop", ["Put off", "1 hour"], ["t3", "snooze", "hour"]], ["Call the paint shop", ["Put off", "Tomorrow"], ["t3", "snooze", "day"]],
        ["Call the paint shop", ["Put off", "1 week"], ["t3", "snooze", "week"]], ["Call the paint shop", ["Put off", "1 month"], ["t3", "snooze", "month"]],
        ["Call the paint shop", ["More", "Move to backlog"], ["t3", "backlog", ""]], ["Call the paint shop", ["More", "Date", "Today"], ["t3", "due", "today"]],
        ["Call the paint shop", ["More", "Date", "No date"], ["t3", "due", "none"]], ["Call the paint shop", ["More", "Place", "errands"], ["t3", "context", "errands"]],
        ["Pip asks for tape", ["Do it"], ["t6", "do-it", ""]], ["Pip asks for tape", ["Not now"], ["t6", "not-now", ""]], ["Pip asks for tape", ["Can't"], ["t6", "cant", ""]],
      ]) {
        await openTask(title);
        for (const words of presses) await bt(words);
        await got(1);
        assert.deepEqual(sentTask(), [sends], `${title}: ${presses}`);
        assert.deepEqual(pressedTasks[0].headers, ["answer", "application/json"]);
        assert.ok(pressedTasks[0].press.length > 8);
      }
      for (const [ask, label, key, sends] of [["Wait until", "Wait", "wait:t3", "wait"], ["Date", "Set date", "due:t3", "due"]]) {
        await openTask("Call the paint shop");
        await bt("More");
        await bt(ask);
        assert.equal(await js(`[...document.querySelectorAll(${q(where)} + " .task .send button")].find((b) => b.innerText === ${q(label)}).disabled`), true);
        await setDate(key, day(5));
        await js("load()"); // A typed date survives the refresh
        await bt(label);
        await got(1);
        assert.deepEqual(sentTask(), [["t3", sends, day(5)]]);
      }
    });

    test("Bring it back on a waiting, a backlog and a put-off task sends its word, and the line is on the list again", async () => {
      const list = [task("t7", "waiting", { title: "The paint comes" }), task("t8", "backlog", { title: "Build a bench" }), task("t9", "todo", { title: "Sort the seeds", asleep: Date.now() + 9e7 })];
      for (const t of list) {
        [pressedTasks, taskReply] = [[], null];
        withTasks(list.map((x) => ({ ...x })));
        await start();
        await js(`(() => { proj = ALL; phoneViews.clear(); open.add("task:${t.id}"); draw(); })()`);
        await js(`pressTask(tasks().find((t) => t.id === "${t.id}"), "back")`);
        await got(1);
        assert.deepEqual(sentTask(), [[t.id, "back", ""]]);
        await until(`(() => { const t = tasks().find((x) => x.id === "${t.id}"); return t.state === "todo" && !t.asleep && t.do.includes("snooze"); })()`);
      }
    });

    test("Bring it back on a put-off card brings it among what needs me", async () => {
      board = null;
      cards = [card("a", { until: Date.now() / 1000 + 90000 })];
      sent = [];
      await start();
      await js(`(() => { proj = ALL; open.add("off"); leaf = { id: "a", type: "card" }; pickedAt = 0; draw(); })()`);
      assert.doesNotMatch(await onPage(), /Answering it/);
      await press("Bring it back");
      await until("data.cards[0].until === 0");
      assert.deepEqual(sent, [{ id: "a", words: "", do: "back" }]);
      await until("[...document.querySelectorAll('#list button')].some((b) => b.innerText.trim() === 'Put off')"); // once the press itself is through too
    });

    // What is done, by the server's own shape of it
    const SEC = Math.floor(Date.now() / 1000), OKS = [{ id: "ok", label: "OK", main: true }, { id: "not-right", label: "Send feedback", words: { ask: "What isn't right?", send: "Send to the front desk" } }];
    const over = (id, ago, more = {}) => topic(id, "done", { ended: SEC - ago, signed: 0, came_out: { text: `Topic ${id} is live, and this sentence says in some words what came out of it.`, see: `Open the page of ${id}, then press its name`, at: SEC - ago + 5 }, pressed: [], do: ["say", ...(more.signed ? ["ok-off"] : ["ok", "not-right"])], ...more,
      buttons: { show: more.signed ? [{ id: "ok-off", label: "Take the OK back" }] : OKS, more: [], say: "" } });
    const VIEW = { what: "", project: "", area: "", status: "", step: "", due: "", place: "", minutes: 0, show: "", group: "project", order: "", agent: null, filters: [] };
    async function donePage(topics, view = {}) {
      const mine = { ...VIEW, name: "Done", what: "topic", status: "done", show: "last", order: "new", ...view };
      [views, cards, acted, boxes, machineAt, projects] = [[mine], [], [], [], null, [{ project: "Garden shed", id: "pr1", queue: true, done: topics.length, state: "done", first: "", sessions: [], cards: [], pressed: [], topics }]];
      await js("localStorage.removeItem('gi-view')").catch(() => {});
      await start();
      await tap("#left .pl", "All projects");
      await tap(`${where} .views button`, mine.name);
      await sleep(600);
    }
    const press77 = (has, n = 0) => js(`(() => { const b = [...document.querySelectorAll('${where} button')].filter((b) => b.innerText.trim() === ${q(has)})[${n}]; if (!b) throw new Error("no " + ${q(has)}); movedAt = 0; b.click(); })()`);
    const shot77 = async (name) => process.env.SHOTS && writeFileSync(`${process.env.SHOTS}/${name}-${at}.png`, Buffer.from((await call("Page.captureScreenshot", { captureBeyondViewport: false })).data, "base64"));

    test("Done shows what came out, OK waits for Undo and goes once, and what is signed is folded below", { timeout: 40000 }, async () => {
      await donePage([over("a", 100), over("b", 900), over("c", 500, { came_out: null }), over("d", 50, { signed: SEC - 20 }), topic("e", "planned")]);
      inOrder(await inside(), ["Garden shed", "OK to all 2", "Topic a", "See it: Open the page of a", "Topic c", "Not said yet whether it is live", "Topic b", "Signed off · 1"]);
      assert.doesNotMatch(await inside(), /Topic d|Topic e/);
      await sticks();
      await shot77("done");
      await press77("OK");
      await press77("Undo OK");
      await sleep(4300);
      assert.deepEqual(acted, []);
      await press77("OK");
      await until(`document.querySelector('${where}').innerText.includes('OK, on its way…')`, 6000);
      assert.deepEqual(acted.map((x) => [x.id, x.do, x.words, /^[0-9a-f]{24}$/.test(x.press)]), [["a", "ok", "", true]]);
      projects[0].topics[0] = over("a", 100, { signed: SEC });
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('Signed off · 2')`);
      assert.equal(await said(), ""); // the Mac took it, so what was said of it goes
      await tap(`${where} button`, "Signed off · 2");
      await sticks();
      await press77("Take the OK back");
      await until("true");
      await sleep(400);
      assert.deepEqual([acted.at(-1).id, acted.at(-1).do], ["a", "ok-off"]);
    });

    test("OK to all signs up to the newest that was there, through its project", { timeout: 40000 }, async () => {
      await donePage([over("a", 100), over("b", 900), over("c", 50, { came_out: null })]);
      await press77("OK to all 2");
      await js("dispatchEvent(new Event('pagehide'))"); // leaving sends what waits
      await sleep(500);
      assert.deepEqual(acted.map((x) => [x.id, x.do, x.words]), [["pr1", "ok", `${SEC - 95} a b`]]);
      await until(`document.querySelector('${where}').innerText.includes('OK, on its way…')`);
      delete projects[0].id; // An older server
      await js("signs.clear(); load()");
      await sleep(300);
      assert.doesNotMatch(await inside(), /OK to all/);
    });

    test("Not right opens a box, its words go once, and the buttons are the same in a view with another name and on the topic's page", async () => {
      await donePage([over("a", 100), topic("e", "planned")], { name: "Mine", status: "" });
      assert.equal(await js(`[...document.querySelectorAll('${where} .over')].length`), 1);
      await press77("Send feedback");
      await sticks();
      await shot77("done-box");
      await type("wrong:a", "The door sticks");
      await press77("Send to the front desk");
      await sleep(400);
      assert.deepEqual(acted.map((x) => [x.id, x.do, x.words]), [["a", "not-right", "The door sticks"]]);
      assert.match(await inside(), /The door sticks/);
      await donePage([over("a", 100)]);
      await tap(`${where} button.row`, "Topic a");
      await sleep(600);
      assert.deepEqual(await js(`[...document.querySelectorAll('${where} .does button')].map((b) => b.innerText)`), ["OK", "Send feedback"]);
      assert.match(await inside(), /Topic a is live/);
      await sticks();
      await shot77("done-page");
    });

    test("200 done topics: fifty and then more, nothing sticks out, and one from an older Mac or a private one has no button", async () => {
      await donePage(Array.from({ length: 200 }, (_, n) => over(`t${n}`, 100 + n)));
      assert.equal(await js(`[...document.querySelectorAll('${where} .over')].length`), 50);
      assert.match(await inside(), /OK to these 50/); // it signs what is shown
      await sticks();
      const [old, own] = [topic("old", "done"), topic("own", "done", { private: true })];
      await donePage([old, own]);
      assert.equal(await js(`[...document.querySelectorAll('${where} .over')].length`), 0);
      assert.match(await inside(), /Topic old/);
    });

    test("what you decided on: the line says it is kept, the plan's text opens on the topic's page, the picture has its address", async () => {
      const row = (kind, more) => ({ kind, id: `${kind}1`, text: "The whole shed, seen from the garden and from the street, with its door", said: "", at: new Date().toISOString(), kept: true, file: "", there: true, why: "", url: "", ...more });
      const url = "https://box.example:8443/kept-0123456789ab.html";
      plans.plan1 = `# The shed\n\nA red door, ${"and a long story ".repeat(30)}\n\n| a | b |\n|---|---|\n| ${"x".repeat(90)} | 2 |`;
      await donePage([over("a", 100, { decided: [row("plan", { said: `Approved. ${"With a long answer ".repeat(12)}` }), row("picture", { url }), row("picture", { id: "p2", kept: false, why: "gone" }), row("plan", { id: "plan2", kept: false })] }), over("b", 200)]);
      assert.equal((await inside()).match(/Plan and picture kept/g).length, 1);
      await sticks();
      await tap(`${where} button.row`, "Topic a");
      await sleep(600);
      await tap(`${where} button`, "What you decided on");
      inOrder(await inside(), ["What you decided on", "The plan you approved", "You said: Approved.", "The picture you picked", "The picture wasn't kept: the page wasn't there any more", "The plan you approved", "On the Mac"]);
      assert.deepEqual(await js(`[...document.querySelectorAll('${where} a.web')].map((a) => [a.href, a.target, a.rel])`), [[url, "_blank", "noopener noreferrer"]]);
      await tap(`${where} .entry button`, "The plan you approved");
      await until(`document.querySelector('${where}').innerText.includes('A red door')`);
      await sticks();
      await shot77("decided");
    });

    test("a topic's issues and pull requests are links on its page, and a long name sticks out of neither width", async () => {
      await donePage([over("a", 100, { items: ["garden/issues/7", `${"a-long-name-".repeat(12)}/issues/8`].map((x) => ({ ref: `github:example/${x.replace("/issues/", "#")}`, url: `https://github.com/example/${x}` })) })]);
      await tap(`${where} button.row`, "Topic a");
      await sleep(600);
      await tap(`${where} button`, "What it is, notes and issues");
      assert.deepEqual(await js(`[...document.querySelectorAll('${where} a.web')].map((a) => a.protocol + a.pathname.slice(0, 15))`), ["https:/example/garden", "https:/example/a-long"]);
      await sticks();
      await shot77("topic-links");
    });

    // batch item 25
    test("Back from a report opened in Messages comes to Messages; what was pressed leads to what it was about", async () => {
      const made = phone();
      [board, cards, fin, acted, projects, boxes] = [null, [], made.fin, [], [{ project: P, id: "pr1", queue: true, done: 0, state: "planned", first: "", sessions: [], cards: [], topics: [topic("e", "planned")] }], []];
      pressed = [{ id: "x1", card: "e", project: P, about: "Topic e", do: "start", text: "", at: new Date().toISOString(), state: "used", why: null, by: null, title: "Topic e", private: false }];
      await start();
      msgs = [{ id: fin[0].id, at: new Date().toISOString(), kind: "report", private: false, project: P, text: "The roof is on", came: null, card: null, about: null }];
      await js("load()");
      await word("Messages");
      await sleep(600);
      await tap("button", "The roof is on");
      await sleep(600);
      await tap("button", "Read the report");
      await sleep(600);
      assert.equal(await js("leaf?.type"), "fin");
      await js("history.back()");
      await sleep(600);
      assert.deepEqual(await js("[place, leaf]"), ["msgs", null]);
      await js("say('Saved. The Mac takes it within a minute.')");
      await word("Projects");
      assert.equal(await said(), "");
      await tap("#left .pl", "All projects");
      await js("open.add('pressed'); draw()");
      await js("pickedAt = movedAt = 0; wayTo(data.pressed[0])()");
      await sleep(600);
      assert.deepEqual(await js("[proj === ALL, topic]"), [true, "e"]);
    });

    test("Refresh stands at the top, reads again at once, and says that it reads", async () => {
      [board, cards, fin, acted, projects, boxes, pressed] = [null, [card("a", { title: "Gate" })], [], [], [], [], []];
      await start();
      assert.equal(await js("document.getElementById('refresh').innerText"), "Refresh");
      assert.ok(await js("(() => { const b = document.getElementById('refresh').getBoundingClientRect(); return b.width > 0 && b.bottom <= document.getElementById('list').getBoundingClientRect().top && b.right <= innerWidth; })()"), "in sight, above the list");
      holding = true;
      await tap("button", "Refresh");
      await until("document.getElementById('refresh').innerText === 'Reading…'");
      while (holding) await sleep(50);
      held();
      await until("document.getElementById('refresh').innerText === 'Refresh'");
    });

    test("Not right on a result waits for words, goes once, and says what became of it", async () => {
      const made = phone();
      [board, cards, fin, acted, projects, boxes] = [null, [], made.fin, [], [], []];
      await start();
      const id = fin[0].id, key = `fin:${id}`;
      await js(`(() => { proj = ALL; leaf = { id: ${q(id)}, type: "fin" }; pickedAt = movedAt = 0; draw(); })()`);
      assert.equal(await js(`[...document.querySelectorAll('${where} .send button')].find((b) => b.innerText === "Send feedback").disabled`), true);
      await type(key, "The roof leaks");
      await tap(`${where} .send button`, "Send feedback");
      await until(`document.querySelector('${where}').innerText.includes('The Mac takes it within a minute')`);
      assert.deepEqual(acted.map((x) => [x.id, x.do, x.words, /^[0-9a-f]{24}$/.test(x.press)]), [[id, "not-right", "The roof leaks", true]]);
      assert.equal(await js(`document.querySelector('[data-k=${q(key)}]').value`), "");
      fin[0].pressed = [{ ...fin[0].pressed[0], state: "unused", why: "private" }];
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('Not used: it names something private')`);
      machineAt = new Date(Date.now() - 3600000).toISOString();
      fin[0].pressed = [{ ...fin[0].pressed[0], state: "waiting", why: null }];
      await js("load()");
      await until(`document.querySelector('${where}').innerText.includes('The Mac is asleep')`);
      fin = [];
      machineAt = null;
    });

    test("the line says at once what was pressed, and a press that failed gives the line back with why", async () => {
      await openTask("Call the paint shop");
      answering = false;
      await bt("I'm on it");
      assert.match(await lineOf("t3"), /In progress, saving…/);
      assert.deepEqual(await onTask(), []); // one at a time
      answering = true;
      await openTask("Call the paint shop");
      taskReply = [false, "Not done: it recurs."];
      await bt("I'm on it");
      await until("document.getElementById('said').innerText === 'Not done: it recurs.'");
      assert.match(await lineOf("t3"), /Not done: it recurs\./);
      assert.doesNotMatch(await lineOf("t3"), /In progress/);
      assert.deepEqual((await onTask()).slice(0, 2), ["Done", "I'm on it"]);
    });

    test("with no reply, the same press goes again under the same name", async () => {
      await openTask("Call the paint shop");
      await js(`(() => { const real = window.fetch; window.fetch = (u, o) => (u === "/task" && !window.lost ? (window.lost = 1, real(u, o).then(() => Promise.reject(new Error("lost")))) : real(u, o)); })()`);
      taskReply = [false, "unused"]; // the server's list stays as it was
      await bt("I'm on it");
      await until("document.getElementById('said').innerText.startsWith('No reply')");
      taskReply = null;
      await bt("I'm on it");
      await got(2);
      assert.equal(pressedTasks[0].press, pressedTasks[1].press);
    });

    test("a press with no reply loses its name once another press on the task is sent", async () => {
      await openTask("Call the paint shop");
      await js(`(() => { const real = window.fetch; window.fetch = (u, o) => (u === "/task" && !window.lost ? (window.lost = 1, real(u, o).then(() => Promise.reject(new Error("lost")))) : real(u, o)); })()`);
      taskReply = [false, "unused"];
      await bt("I'm on it");
      await until("document.getElementById('said').innerText.startsWith('No reply')");
      await bt("Put off");
      await bt("1 hour");
      await got(2);
      await until("document.getElementById('said').innerText === 'unused'");
      taskReply = null;
      await bt("I'm on it");
      await got(3);
      assert.notEqual(pressedTasks[2].press, pressedTasks[0].press);
    });

    test("after a press the list is read again: the line is as the server has it", async () => {
      await openTask("Call the paint shop");
      await bt("I'm on it");
      await until(`[...document.querySelectorAll(${q(where)} + " .task .row")].some((b) => b.dataset.id === "t3" && b.innerText.includes("in progress") && !b.innerText.includes("saving"))`);
      assert.equal(await js(`presses.size`), 0);
    });

    test("Done waits four seconds for Undo, and Undo sends nothing", { timeout: 30000 }, async () => {
      await openTask("Order the roof");
      await bt("Done");
      assert.match(await lineOf("t1"), /Done.*Undo/);
      assert.deepEqual(await onTask(), ["Undo"]); // no second Done to press
      await sleep(1000);
      await bt("Undo");
      assert.doesNotMatch(await lineOf("t1"), /Undo/);
      await sleep(4200);
      assert.deepEqual(sentTask(), []);
      await bt("Done");
      await sleep(3000);
      assert.deepEqual(sentTask(), []);
      await got(1);
      assert.deepEqual(sentTask(), [["t1", "done", ""]]);
      await until(`!document.querySelector(${q(where)} + ' .task [data-id="t1"]')`);
      await sleep(1000);
      assert.equal(pressedTasks.length, 1);
    });

    test("the box on a task's line is Done, with the same Undo", { timeout: 30000 }, async () => {
      await openTask("Order the roof");
      await bt("More"); // the line stays open; its box is there closed or open
      await js(`${boxOf("t1")}.click()`);
      assert.match(await lineOf("t1"), /Done.*Undo/);
      assert.equal(await js(`Boolean(${boxOf("t1")})`), false); // no second Done
      await bt("Undo");
      await sleep(4200);
      assert.deepEqual(sentTask(), []);
      const size = await js(`(() => { const r = ${boxOf("t1")}.getBoundingClientRect(); return [r.width, r.height]; })()`);
      assert.ok(size[0] >= 32 && size[1] >= 40, String(size));
      await js(`${boxOf("t1")}.click()`);
      await got(1);
      assert.deepEqual(sentTask(), [["t1", "done", ""]]);
    });

    test("a box takes no tap just as the list has moved under the finger", { timeout: 30000 }, async () => {
      await openTask("Order the roof");
      await js(`${boxOf("t1")}.click()`);
      await got(1);
      await js(`${boxOf("t3")}.click()`); // the Undo row has just gone
      assert.doesNotMatch(await lineOf("t3"), /Undo/);
      await until(`!document.querySelector(${q(where)} + ' .task [data-id="t1"]')`);
      await js(`${boxOf("t3")}.click()`); // and now the line
      assert.doesNotMatch(await lineOf("t3"), /Undo/);
      await sleep(600);
      await js(`${boxOf("t3")}.click()`);
      assert.match(await lineOf("t3"), /Done.*Undo/);
      await bt("Undo");
    });

    test("Done on a recurring task says which date was seen", { timeout: 30000 }, async () => {
      await openTask("Water the plants");
      await bt("Done");
      await got(1);
      assert.deepEqual(sentTask(), [["t4", "done", day(0)]]);
      const unshown = buttonTasks().map((t) => (t.id === "t4" ? { ...t, due: null, repeats_on: day(1) } : t));
      await openTask("Water the plants", unshown); // in the backlog it shows no date, and still says which
      await bt("Done");
      await got(1);
      assert.deepEqual(sentTask(), [["t4", "done", day(1)]]);
    });

    test("Done goes at once when the page is left, and only once", async () => {
      for (const left of [`dispatchEvent(new Event("pagehide"))`,
        `(() => { Object.defineProperty(document, "hidden", { value: true, configurable: true }); document.dispatchEvent(new Event("visibilitychange")); })()`]) {
        await openTask("Order the roof");
        await bt("Done");
        await js(left);
        await sleep(500);
        assert.deepEqual(sentTask(), [["t1", "done", ""]]);
        await sleep(4000);
        assert.equal(pressedTasks.length, 1);
      }
    });

    test("Put off on a card sends a time, and the card leaves Needs me; typed words stop it", async () => {
      board = null;
      cards = [card("a")];
      sent = [];
      await start();
      await openCard("Question a?");
      await type("w:a", "half a thought");
      await press("Put off");
      await press("Tomorrow");
      assert.match(await said(), /You typed something/);
      assert.deepEqual(sent, []);
      await type("w:a", "");
      await press("Tomorrow");
      await until("document.getElementById('said').innerText.startsWith('Saved')");
      assert.deepEqual(sent, [{ id: "a", words: "day", do: "snooze" }]);
      assert.doesNotMatch(await onPage(), /Question a\?/);
    });

    test("a plan has Put off too, and a private card and gi's own question have none", async () => {
      await openPlan(PARTS);
      assert.ok((await buttons()).includes("Put off"));
      for (const c of [{ id: "s", private: true, rec: true, machine: "mac", at: new Date().toISOString(), until: 0 }, card("g", { rec: false, kind: "question", from: "bot", title: "Own" })]) {
        cards = [c];
        await start();
        await openCard(c.private ? "A private card" : "Question g?");
        assert.ok(!(await buttons()).includes("Put off"));
      }
    });

    // Item 5: a web address can be tapped
    const links = () => js(`[...document.querySelectorAll('#list a')].map((a) => [a.textContent, a.getAttribute('href'), a.target, a.rel, getComputedStyle(a).unicodeBidi])`);
    const web = (shown, href = shown) => [shown, href, "_blank", "noopener noreferrer", "isolate-override"];

    test("an https address in a plan can be tapped, in a new tab, and is shown as it is; nothing else is a link", async () => {
      await openPlan(["See https://example.org/x?a=1&b=2, then (https://example.org/y).", "- [the form](https://example.org/a_(b)) and `https://example.org/code`",
        "**https://example.org/bold** and HTTPS://Upper.Example",
        "Not these: http://plain.example javascript:alert(1) [x](javascript:alert(1)) data:text/html,hi https://me@evil.example/ https:evil.example [n](Note.md)",
        "[https://good.example](https://evil.example/)", "Look-alike https://\u0440aypal.example/ and turned https://example.org/\u202egpj.exe", "```\nhttps://in-a-block.example\n```"].join("\n\n"));
      assert.deepEqual(await links(), [web("https://example.org/x?a=1&b=2"), web("https://example.org/y"), web("https://example.org/a_(b)"), web("https://example.org/code"),
        web("https://example.org/bold"), web("https://upper.example/", "https://upper.example/"), web("https://evil.example/"),
        web("https://xn--aypal-uye.example/"), web("https://example.org/%E2%80%AEgpj.exe")]);
      const all = await onPage();
      for (const words of ["http://plain.example", "javascript:alert(1)", "data:text/html,hi", "https://me@evil.example/", "https:evil.example", "https://good.example (", "https://in-a-block.example"]) {
        assert.ok(all.includes(words), words);
      }
      assert.match(all, /then \(https:\/\/example\.org\/y\)\./);
      assert.equal(await js("document.querySelectorAll('#list img, #list script, #list iframe').length"), 0);
      assert.equal(await wide(), 0);
    });

    test("an address in a question's words, its summary and what was said under it can be tapped", async () => {
      cards = [card("a", { text: "Is https://example.org/h right?\nSee https://example.org/w.", thread: [{ you: false, text: "At https://example.org/t", at: new Date().toISOString() }] })];
      await start();
      await openCard("Is https://example.org/h right?");
      assert.deepEqual(await links(), [web("https://example.org/h"), web("https://example.org/w"), web("https://example.org/t")]);
      cards = [card("p", { kind: "plan", title: "Hall", text: "Ready at https://example.org/p", choices: [], plan: true, summary: ["Uses https://example.org/s"] })];
      plans = { p: PARTS };
      await start();
      await openCard("Hall");
      assert.deepEqual((await links()).map((l) => l[0]), ["https://example.org/p", "https://example.org/s"]);
    });

    // find 3: a reply that never comes (the last test: it waits out the page's own limit)
    test("a dead connection is given up after about 15 seconds, and the page goes on", { timeout: 40000 }, async () => {
      cards = [card("a")];
      await start();
      await openCard("Question a?");
      answering = false;
      await press("red");
      await sleep(6000);
      assert.equal(await said(), "Sending…");
      await until("document.getElementById('said').innerText.startsWith('No reply')", 13000);
      answering = true;
      await js("document.querySelector('.held button').click()"); // "Open", on the strip that says it wasn't saved
      await sleep(800);
      await press("blue");
      await until("!document.getElementById('list').innerText.includes('Question a?')");
      for (let i = 0; i < 100 && sent.length < 2; i++) await sleep(50); // it left the screen at the press
      assert.deepEqual(sent.map((s) => s.words), ["red", "blue"]);
    });
  });
});
