// The Tasks panel without Herdr: fake gpui and herdr modules, real lib.js and main.js.
import "../tools/practice_lock.mjs";
import assert from "node:assert/strict";
import { register } from "node:module";
import { test } from "node:test";

const fake = (src) => `data:text/javascript,${encodeURIComponent(src)}`;
const stubs = {
  "gpui-kit": fake(`export class View {}; export const div = () => globalThis.fake.el();`),
  "gpui-base": fake(`export const v_flex = () => globalThis.fake.el(), h_flex = v_flex;
    export const InputState = { new: () => globalThis.fake.input() };
    export const Input = { new: (s) => globalThis.fake.el().child(s) };`),
  herdr: fake(`export const exec = (...a) => globalThis.fake.exec(...a), home = () => "/h",
    terminals = () => globalThis.fake.terminals, theme = () => ({}), window = () => ({ visible: true }),
    layout = () => globalThis.fake.layout, props = () => globalThis.fake.props, run = (...a) => globalThis.fake.ran?.push(a),
    setShared = (k, v) => { (globalThis.fake.shared ??= {})[k] = v; },
    readTextFile = async () => JSON.stringify({ dashboard: "https://box.example:8443" });`),
};
register(fake(`const stubs = ${JSON.stringify(stubs)};
  export async function resolve(s, c, next) { return stubs[s] ? { url: stubs[s], shortCircuit: true } : next(s, c); }`));

// every builder method returns the element; children, id and click handler are kept
function el() {
  const node = { kids: [], id_: null, click: null };
  const proxy = new Proxy(node, {
    get(n, k) {
      if (k in n) return n[k];
      if (k === "then") return undefined;
      return (...a) => {
        if (k === "child") n.kids.push(a[0]);
        else if (k === "children") n.kids.push(...a[0]);
        else if (k === "id") n.id_ = a[0];
        else if (k === "on_click") n.click = a[0];
        else if (k === "when" && a[0]) a[1](proxy);
        return proxy;
      };
    },
  });
  return proxy;
}
const input = () => {
  let value = "";
  const on = {};
  return { value: () => value, set_value: (v) => { value = v; }, on: (e, f) => { on[e] = f; }, focus() {}, blur() {},
    type(v, cx) { value = v; on.change?.({}, cx); } };
};

const UUID = "11111111-1111-1111-1111-111111111111";
const task = (id, n, extra = {}) => ({ id, n, title: `Task ${id}`, source: "todoist", area: "home", topics: [],
  description: "", context: "computer", minutes: 30, due: null, deadline: null, folder: null, ...extra });
const board = () => ({
  in_main: ["tmain"],
  facets: { areas: ["home"], projects: [], topics: ["gmail"], contexts: ["computer"] },
  columns: {
    doing: [task("tdoing", 0, { description: `Continue: mac ${UUID} /a` }), task("tmain", 1)],
    todo: [task("tdue", 2, { due: "2000-01-01" }),
      task("tpaused", 3, { description: `x\n\nContinue: mac ${UUID} /a\n\nLeft off: half done` }),
      ...Array.from({ length: 12 }, (_, i) => task(`tn${i}`, 10 + i))],
    waiting: [task("twait", 4, { context: "waiting" })],
    backlog: [task("tback", 30, { source: "backlog", context: null, minutes: null })],
    done: [],
  },
});

const lib = await import("../screens/tasks/lib.js");
const names = (v) => Object.fromEntries(v.groups.map((g) => [g.name, g.tasks.map((t) => t.id)]));

test("groups, the Next cap, and the backlog only when searched or filtered", () => {
  const v = lib.view(board(), {}, "", "2026-12-19");
  const g = names(v);
  assert.deepEqual(g.Doing, ["tdoing", "tmain"]);
  assert.deepEqual(g.Today, ["tdue"]);
  assert.deepEqual(g.Paused, ["tpaused"]);
  assert.equal(g.Next[0], "twait"); // rank order across columns
  assert.equal(g.Next.length, 10);
  assert.equal(v.groups.at(-1).more, 3);
  assert.equal(v.backlog, 1);
  assert.ok(names(lib.view(board(), {}, "tback", "2026-12-19")).Next.includes("tback"));
  assert.equal(names(lib.view(board(), { area: "home" }, "", "2026-12-19")).Next.length, 14); // no cap, backlog in
});

test("place and time narrow as What now does", () => {
  const data = board();
  data.columns.todo = [task("tphone", 1, { context: "phone" }), task("tlong", 2, { minutes: 120 }),
    task("tbare", 3, { context: null }), task("tbaredue", 4, { context: null, due: "2000-01-01" })];
  data.columns.doing = data.columns.waiting = [];
  const ids = (c) => lib.view(data, c, "", "2026-12-19").groups.flatMap((g) => g.tasks.map((t) => t.id)).sort();
  assert.deepEqual(ids({ place: "laptop" }), ["tbaredue", "tlong"]);
  assert.deepEqual(ids({ time: "30" }), ["tbaredue", "tphone"]);
  assert.deepEqual(ids({}), ["tbare", "tbaredue", "tlong", "tphone"]);
  assert.deepEqual(lib.boardArgs({ area: "home", topic: "gmail", time: "30" }),
    ["board", "--area", "home", "--topic", "gmail"]);
});

async function panel(setup = {}) {
  const store = {};
  globalThis.localStorage = { getItem: (k) => store[k] ?? null, setItem: (k, v) => { store[k] = v; } };
  const calls = [], timers = [], looks = [];
  const f = globalThis.fake = {
    el, input, terminals: [{ state: "live", labels: { todoist: "tn0" } }], offline: false, why: "task-session: ssh failed", refuse: null,
    async exec(cmd, args) {
      if (args[0] === "looked") { looks.push(args); return { code: 0, stderr: "", stdout: "" }; }
      calls.push(cmd === "open" ? ["open", ...args] : args);
      if (f.offline) return { code: 1, stdout: "", stderr: f.why };
      if (args[0] === f.refuse) return { code: 1, stdout: "", stderr: "task-session: busy; left open\n" };
      const list = args[0] === "board" ? setup.marked ?? board() : args[0] === "projects" ? f.projects : null;
      return { code: 0, stderr: "", stdout: list ? JSON.stringify(list) : "ok\n" };
    },
  };
  Object.assign(f, setup);
  const cx = { notify() {}, spawn: (fn) => fn(cx), timer: {
    every() {},
    after: (_ms, fn) => { const t = { fn, off: false, cancel() { this.off = true; } }; timers.push(t); return t; },
  } };
  const Tasks = (await import("../screens/tasks/main.js")).default;
  const view = new Tasks();
  view.init({}, cx);
  const settle = () => new Promise((r) => setTimeout(r, 0));
  await settle();
  const all = (node = view.render(cx), out = []) => {
    out.push(node);
    for (const k of node?.kids ?? []) if (k) all(k, out);
    return out;
  };
  const find = (id) => all().find((n) => n?.id_ === id);
  const click = async (id) => {
    const n = find(id);
    assert.ok(n?.click, `no live button ${id}`);
    n.click({}, cx);
    await settle();
  };
  const text = () => all().filter((n) => typeof n === "string").join("\n");
  const sent = () => calls.filter((c) => c[0] !== "board" && c[0] !== "projects");
  const fire = async () => { for (const t of timers.splice(0)) if (!t.off) t.fn(cx); await settle(); };
  return { view, cx, f, calls, looks, sent, click, find, text, fire, settle, store };
}

test("a button press records a look, once a minute; loading the list does not", async () => {
  const p = await panel();
  assert.equal(p.looks.length, 0);
  await p.click("more-tdue");
  await p.click("more-twait");
  assert.equal(p.looks.length, 1);
});

test("each card offers only what fits, and each button runs its command", async () => {
  const p = await panel();
  assert.ok(p.find("start-tdue") && !p.find("go-tdue"));
  for (const id of ["go-tpaused", "go-tmain", "go-tn0"]) assert.ok(p.find(id), id); // mac line, main, label
  assert.ok(p.find("pause-tdoing") && !p.find("pause-tdue"));
  assert.match(p.text(), /Left off: half done/);
  await p.click("start-tdue");
  await p.click("go-tpaused");
  await p.click("pause-tdoing");
  await p.click("more-tdue"); // dated: no Not now
  assert.ok(!p.find("later-tdue"));
  await p.click("todoist-tdue");
  await p.click("more-twait");
  await p.click("later-twait");
  await p.click("wait-twait");
  p.view.date.set_value("next week");
  await p.click("save-twait");
  assert.match(p.text(), /YYYY-MM-DD/);
  p.view.date.set_value("2999-01-02");
  await p.click("save-twait");
  assert.deepEqual(p.sent(), [["start", "tdue"], ["continue", "tpaused"], ["pause", "tdoing"],
    ["open", "https://app.todoist.com/app/task/due"], ["not-now", "twait"], ["waiting", "twait", "2999-01-02"]]);
});

test("a task marked as yours has a way to take the mark off, and no Pause without a session", async () => {
  const marked = board();
  marked.columns.doing.push(task("talone", 5, { topics: ["doing"] }));
  const p = await panel({ marked });
  assert.ok(p.find("off-talone") && !p.find("pause-talone") && !p.find("off-tdoing"));
  await p.click("off-talone");
  assert.deepEqual(p.sent(), [["doing", "talone", "--off"]]);
});

test("Pause is there wherever the router says so, not only under Doing", async () => {
  const desk = board();
  desk.in_main = ["tmain", "tn0"];
  desk.columns.todo.find((t) => t.id === "tn0").actions = ["go", "pause"];
  const p = await panel({ marked: desk });
  assert.ok(p.find("pause-tn0") && !p.find("pause-tn1"));
  await p.click("pause-tn0");
  assert.deepEqual(p.sent(), [["pause", "tn0"]]);
});

test("Done waits for Undo, and a refusal is shown with the card kept", async () => {
  const p = await panel();
  await p.click("done-tdue");
  await p.click("undo-tdue");
  await p.fire();
  assert.deepEqual(p.sent(), []);
  await p.click("done-tdue");
  await p.fire();
  assert.deepEqual(p.sent(), [["done", "tdue"]]);
  p.f.refuse = "pause";
  await p.click("pause-tdoing");
  assert.match(p.text(), /Task tdoing: busy; left open/);
  assert.ok(p.find("pause-tdoing").click);
});

test("Hermes unreachable: the old list, its age, buttons off; filters are remembered", async () => {
  const p = await panel();
  await p.click("place-laptop");
  await p.click("drop-area");
  await p.click("opt-area-home");
  assert.deepEqual(p.calls.at(-1), ["board", "--area", "home"]);
  assert.deepEqual(JSON.parse(p.store.choices), { place: "laptop", area: "home" });
  p.f.offline = true;
  p.view.refresh(p.cx);
  await p.settle();
  assert.match(p.text(), /Can't reach Hermes\. This list is under a minute old\./);
  assert.match(p.text(), /Task tdue/);
  for (const id of ["start-tdue", "done-tdue", "pause-tdoing", "drop-area"]) assert.equal(p.find(id).click, null, id);
  p.f.offline = false;
  await p.click("clear");
  assert.deepEqual(p.calls.at(-1), ["board"]);
  assert.ok(p.find("start-tdue").click);
});

test("a first load that fails says why where the list would be, and Retry loads it", async () => {
  const p = await panel({ offline: true,
    why: "task-session: ssh failed: ssh: connect to host 192.0.2.22 port 22: No route to host\n" });
  assert.match(p.text(), /Couldn't load your tasks/);
  assert.match(p.text(), /No route to host/);
  assert.match(p.text(), /Privacy & Security → Local Network/);
  assert.doesNotMatch(p.text(), /Loading/);
  p.f.offline = false;
  await p.click("retry");
  assert.match(p.text(), /Task tdue/);
  assert.doesNotMatch(p.text(), /Couldn't load/);
});

test("Snooze hides a card for the chosen time without touching the task, and Unhide brings it back", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: Date.parse("2026-12-19T12:00:00") });
  const p = await panel();
  await p.click("snooze-tdue");
  await p.click("hide-tdue-1h");
  await p.click("snooze-tdoing");
  await p.click("hide-tdoing-1w");
  assert.ok(!p.find("start-tdue") && !p.find("pause-tdoing"));
  assert.match(p.text(), /2 snoozed/);
  assert.deepEqual(p.sent().map((c) => c[0]), ["snoozes", "snoozes"]); // only the list the card panel reads: no Todoist date or label changes
  assert.deepEqual(Object.keys(JSON.parse(p.sent()[1][1])).sort(), ["tdoing", "tdue"]);
  await p.click("snoozed");
  assert.match(p.text(), /Task tdue\n1 hr left/);
  assert.match(p.text(), /Task tdoing\n7 days left/);
  await p.click("unhide-tdoing");
  assert.ok(p.find("pause-tdoing"));
  t.mock.timers.tick(3600000);
  assert.ok(p.find("start-tdue")); // expired
  assert.doesNotMatch(p.text(), /snoozed/);
  await p.click("snooze-tdue");
  await p.click("hide-tdue-1d");
  assert.deepEqual(JSON.parse(p.store.snoozed).tdue,
    { until: new Date("2026-12-20T06:00:00").getTime(), title: "Task tdue" }); // kept across a restart
  assert.ok(!p.find("start-tdue"));
});

test("Tomorrow ends at 6:00 the next local day: evening, just after midnight, and over a clock change", async (t) => {
  const zone = process.env.TZ;
  process.env.TZ = "America/Matamoros";
  t.after(() => { if (zone === undefined) delete process.env.TZ; else process.env.TZ = zone; });
  t.mock.timers.enable({ apis: ["Date"], now: 0 });
  const p = await panel();
  for (const [pressed, ends, left] of [
    ["2026-12-21T21:15", "2026-12-22T06:00", "9 hr left"],
    ["2026-12-22T00:30", "2026-12-23T06:00", "30 hr left"], // not the same morning, and not "2 days"
    ["2026-10-31T23:00", "2026-11-01T06:00", "8 hr left"], // the clocks go back that night
    ["2027-03-13T22:00", "2027-03-14T06:00", "7 hr left"], // and forward
  ]) {
    t.mock.timers.setTime(Date.parse(pressed));
    await p.click("snooze-tdue");
    assert.match(p.text(), /Tomorrow/);
    await p.click("hide-tdue-1d");
    assert.equal(JSON.parse(p.store.snoozed).tdue.until, Date.parse(ends), pressed);
    if (!p.view.showSnoozed) await p.click("snoozed");
    assert.match(p.text(), new RegExp(`Task tdue\n${left}`));
    await p.click("unhide-tdue");
  }
});

test("question counts, the Questions row, a blocked session and Run unattended", async () => {
  const data = board();
  data.questions_total = 4;
  data.columns.todo[0].questions = 3;
  const p = await panel();
  p.view.data = data;
  assert.match(p.text(), /Questions: 3/);
  assert.match(p.text(), /Questions: 4/);
  assert.doesNotMatch(p.text(), /Waiting on you/);
  p.f.terminals = [{ state: "live", status: "blocked", labels: { todoist: "tdue" } }];
  assert.match(p.text(), /Waiting on you/);
  assert.match(p.text(), /Questions: 3/); // both show
  p.f.terminals = [{ state: "live", status: "done", labels: { todoist: "tdue" } }];
  assert.doesNotMatch(p.text(), /Waiting on you/);
  await p.click("more-tdue");
  await p.click("alone-tdue");
  assert.deepEqual(p.sent(), [["unattended", "tdue"]]);
});

test("Questions opens our Asks pane, then the Questions tab, else says so; never the main session", async () => {
  const data = board();
  data.questions_total = 4;
  data.columns.todo[0].questions = 3;
  const p = await panel();
  p.view.data = data;
  p.view.fresh = false; // opening a pane needs no Hermes
  p.f.ran = [];
  p.f.layout = { children: [{ id: "asks", content: { mod: "task-asks" } }, { id: "questions-tab" }] };
  await p.click("asks-tdue");
  assert.equal(p.f.shared["task-asks.show"].task, "tdue");
  await p.click("questions");
  assert.equal(p.f.shared["task-asks.show"].task, null);
  const opened = [["layout.select", { stack: "panel-body", child: "asks" }], ["layout.show", { id: "panel" }]];
  assert.deepEqual(p.f.ran, [...opened, ...opened]);
  // agent-ask's own pane is not ours
  p.f.ran.length = 0;
  p.f.layout = { children: [{ id: "asks", content: { mod: "asks" } }, { id: "questions-tab" }] };
  await p.click("questions");
  assert.deepEqual(p.f.ran, [["layout.select", { stack: "tasks-panel", child: "questions-tab" }]]);
  p.f.layout = { children: [] };
  await p.click("asks-tdue");
  assert.match(p.text(), /no Asks pane/);
  assert.deepEqual(p.sent(), []);
});

test("family requests lead, whatever is filtered or snoozed, and offer only the four buttons", () => {
  const data = board();
  data.columns.todo.push(task("tfam", 99, { request: "Robin", context: null, minutes: null }));
  const v = lib.view(data, { place: "out", time: "10" }, "", "2026-12-19", new Set(["tfam"]));
  assert.equal(v.groups[0].name, "From the family");
  assert.deepEqual(v.groups[0].tasks.map((t) => t.id), ["tfam"]);
  assert.ok(!v.groups.slice(1).some((g) => g.tasks.some((t) => t.id === "tfam")));
  assert.deepEqual(lib.REQUEST.map(([a]) => a), ["do-it", "not-now", "done", "cant"]);
});

// The add box: a fake Hermes server in place of fetch.
async function addPanel(answer) {
  const asked = [];
  globalThis.fetch = async (url, options) => {
    asked.push([options?.method ?? "GET", url.replace("https://box.example:8443", ""), options?.body]);
    const [status, body] = answer(options?.method ?? "GET", asked.length);
    if (!status) throw new Error(body);
    return { ok: status === 200, status, json: async () => body };
  };
  const p = await panel();
  p.add = async (line) => {
    p.view.box.set_value(line);
    p.view.addTask(p.cx);
    await p.settle();
  };
  return { ...p, asked };
}

test("a line is posted once, says Saved, then where it landed; no session is touched", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: 0 });
  let done = false;
  const p = await addPanel((method) => method === "POST" ? [200, { id: "abc" }]
    : [200, done ? { sorted: true, text: "In the Home backlog: no date" } : { sorted: false, text: "" }]);
  await p.add("  fix the gate  ");
  assert.deepEqual(p.asked, [["POST", "/api/capture", JSON.stringify({ text: "fix the gate" })]]);
  assert.equal(p.view.box.value(), "");
  assert.match(p.text(), /fix the gate\nSaved\. Sorting, about 2 min\./);
  t.mock.timers.tick(10000);
  p.view.checkAdded(p.cx);
  await p.settle();
  assert.match(p.text(), /Sorting, about 2 min/);
  done = true;
  t.mock.timers.tick(10000);
  p.view.checkAdded(p.cx);
  await p.settle();
  assert.match(p.text(), /✓ In the Home backlog: no date/);
  assert.equal(p.asked.at(-1)[1], "/api/capture?id=abc");
  const count = p.asked.length;
  t.mock.timers.tick(10000);
  p.view.checkAdded(p.cx);
  assert.equal(p.asked.length, count); // sorted lines are left alone
  assert.deepEqual(p.sent(), []); // no task-session command
});

test("ten minutes unsorted, and several lines keep their own status", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: 0 });
  let n = 0;
  const p = await addPanel((method) => method === "POST" ? [200, { id: `id${++n}` }] : [200, { sorted: false, text: "" }]);
  for (const line of ["one", "two", "three", "four"]) await p.add(line);
  assert.doesNotMatch(p.text(), /^one$/m); // the last three
  t.mock.timers.tick(600000);
  p.view.checkAdded(p.cx);
  await p.settle();
  assert.equal(p.text().match(/Not sorted yet: still in the Inbox/g).length, 3);
});

test("a failed post keeps the text in the box and never sends again by itself", async (t) => {
  t.mock.timers.enable({ apis: ["Date"], now: 0 });
  let status = 0;
  const p = await addPanel(() => [status, status ? { error: "text required (max 500 chars)" } : "unreachable"]);
  await p.add("fix the gate");
  assert.equal(p.view.box.value(), "fix the gate");
  assert.match(p.text(), /May have been saved: check the Todoist Inbox before sending again\./);
  t.mock.timers.tick(60000);
  p.view.checkAdded(p.cx);
  await p.settle();
  assert.equal(p.asked.length, 1);
  status = 400; // the server refused: certainly not saved
  await p.add("fix the gate");
  assert.match(p.text(), /Not saved: text required/);
  assert.equal(p.view.box.value(), "fix the gate");
});

const session = (id, extra = {}) => ({ id, title: `Session ${id}`, last: "2000-01-02T10:00", open: false, ...extra });
const row = (name, extra = {}) => ({ kind: "project", name, area: "home", last: "2000-01-02", left_off: "", tasks: 0,
  questions: 0, task_list: [], question_list: [], sessions: [], helpers: 0, ...extra });
const projects = () => ({
  rows: [
    row("Garden", { left_off: "beds measured", tasks: 1, questions: 1, helpers: 3,
      task_list: [{ id: "t1", title: "Buy trays", minutes: 20 }], question_list: [{ task: "t1", text: "Which seeds?" }],
      sessions: [session("new"), session("live", { open: true, task: "t1" })] }),
    row("Shed", { sessions: [session("old")] }),
    row("Fresh"),
  ],
  idle_one_offs: { home: 2, financial: 5 }, unmatched: [session("loose")], tasks_as_of: null,
});

test("Projects tab: rows as option A draws them, one button each, details on a click", async () => {
  const p = await panel({ props: { view: "projects" }, projects: projects(), ran: [] });
  assert.deepEqual(p.calls[0], ["projects"]);
  for (const words of ["▸ Garden", "beds measured", "No note of where this was left", "1 task",
    "Questions: 1", "Other tasks: Financial 5 · Home 2", "▸ Sessions with no project: 1", "Jan 2"]) {
    assert.ok(p.text().includes(words), words);
  }
  assert.ok(!p.text().includes("Session new"));
  await p.click("open-Garden");
  for (const words of ["Buy trays", "20 min", "Which seeds?", "Session new", "open now", "+ 3 helper runs, not listed"]) {
    assert.ok(p.text().includes(words), words);
  }
  for (const id of ["act-Garden", "act-Shed", "act-Fresh", "session-Garden-0"]) await p.click(id);
  assert.deepEqual(p.sent(), [["continue", "t1"], ["resume", "old"], ["begin", "Fresh"], ["resume", "new"]]);
  await p.click("show-tasks");
  assert.deepEqual(p.f.ran.at(-1), ["layout.select", { stack: "tasks-panel", child: "tasks-tab" }]);
  await p.click("unmatched");
  assert.match(p.text(), /Session loose/);
});

test("Projects tab: with Hermes down the list says how old its tasks are", async () => {
  const old = new Date(Date.now() - 3 * 3600000).toISOString();
  const p = await panel({ props: { view: "projects" }, projects: { ...projects(), tasks_as_of: old } });
  assert.match(p.text(), /Can't reach Hermes\. Tasks and questions are 3 hr old\./);
  p.f.offline = true;
  p.view.refresh(p.cx);
  await p.settle();
  assert.match(p.text(), /This list is under a minute old/);
  assert.match(p.text(), /Garden/);
});

test("Projects tab: a session open outside Herdr has no Go; the row takes the newest Herdr can", async () => {
  const app = session("app", { elsewhere: "app" });
  const data = { ...projects(), unmatched: [], rows: [
    row("BIRDS", { sessions: [app, session("older")] }),
    row("Only", { sessions: [app] }),
    row("Live", { sessions: [app, session("live", { open: true })] }),
  ] };
  const p = await panel({ props: { view: "projects" }, projects: data, ran: [] });
  for (const id of ["act-BIRDS", "act-Only", "act-Live"]) await p.click(id);
  assert.deepEqual(p.sent(), [["resume", "older"], ["begin", "Only"], ["resume", "live"]]);
  await p.click("open-BIRDS");
  assert.ok(p.text().includes("open in the Claude app"));
  assert.equal(p.find("session-BIRDS-0"), undefined);
  assert.ok(p.find("session-BIRDS-1"));
});

test("Projects tab: Put in… files a session with no project under one press", async () => {
  const p = await panel({ props: { view: "projects" }, projects: projects(), ran: [] });
  await p.click("unmatched");
  assert.equal(p.find("pick-loose-Garden"), undefined);
  await p.click("putin-loose");
  await p.click("pick-loose-Shed");
  assert.deepEqual(p.sent(), [["file", "loose", "Shed"]]);
  assert.equal(p.find("pick-loose-Garden"), undefined);
});

test("how long ago", () => {
  const now = new Date("2026-12-20T12:00");
  const said = ["2026-12-20T11:48", "2026-12-20T09:00", "2026-12-20", "2026-12-19", "2026-12-18T01:00", "2026-12-09", ""]
    .map((d) => lib.when(d, now));
  assert.deepEqual(said, ["12 min ago", "3 hr ago", "today", "yesterday", "2 days ago", "Dec 9", "not worked on"]);
});

test("the server's address is the settings' `dashboard`; a file without it, or one that doesn't read, names none", () => {
  assert.equal(lib.dashboard('{"dashboard": "https://box.example:8443/"}'), "https://box.example:8443");
  for (const text of ["{}", "{not json", null]) assert.equal(lib.dashboard(text), null);
});
