// Every kind of card in every state, made up, and the story's table of which buttons each has. For test_buttons.mjs (the Mac's
// panel) and page_check.mjs (the phone's page). A state is worked out by the real `core/buttons.py`: nothing here says which row a thing gets.
import { execFileSync } from "node:child_process";

const REPO = new URL("..", import.meta.url).pathname;
export const python = (code, data) => JSON.parse(execFileSync("python3", ["-B", "-c", `import json, sys\nsys.path.insert(0, sys.argv[1])\nfrom core import buttons, feed, one_view, topics\nfrom core.feed import iso\nfrom adapters import tasks_dashboard\nd = json.load(sys.stdin)\n${code}`, REPO],
  { input: JSON.stringify(data), maxBuffer: 1 << 26 }));

export const P = "garden-shed";
const ago = (min) => new Date(Date.now() - min * 60000).toISOString();
const steps = (done) => ["Plan", "The walls", "The roof"].map((name, n) => ({ id: `s${n}`, n, name, done: n < done }));
const goes = { button: "Go to session" }, again = { button: "Reopen session" };
const ses = (id, state, more = goes) => ({ id, name: "shed", role: "impl", state, step: 1, ...more, ...(more.button && { args: ["resume", id] }) });
const topic = (name, state, more = {}) => ({ id: `id-${name}`, name, title: name.replaceAll("-", " "), about: "", description: "", state, line: `Line of ${name}`, since: null, private: false, for: null, made: [], steps: steps(1), place: 1,
  cards: [], sessions: [], came: [], said: [], notes: [], left: [], tasks: [], ...more, page: { next: "The walls", waits: "", since: null, new: 0, new_at: null, asked: [], answers: [], came: [], talk: [], ...more.page } });
const ask = (key, kind, text) => ({ id: `q:${P}:${key}`, kind, text, needs: true, waits_for_reply: false });

/** [the table's state, the topic] */
export const TOPICS = [
  ["No plan yet", topic("t-idea", "idea", { steps: [] })],
  ["Plan waits for your yes", topic("t-plan", "needs", { steps: steps(0), asks: "plan", cards: [ask("plan", "plan", "The plan for the shed is ready")] })],
  ["Plan waits, and has no card yet", topic("t-wait", "needs", { steps: steps(0), wait: { at: ago(9), note: "shed-plan" } })],
  ["A question waits", topic("t-ask", "needs", { asks: "question", cards: [ask("colour", "question", "Which colour?")] })],
  ["Its session asks in its own window", topic("t-dialog", "needs", { sessions: [ses("s2", "waits")] })],
  ["Planned", topic("t-planned", "planned")],
  ["Planned, when there is room", topic("t-room", "planned", { room: "waits" })],
  ["Start pressed, waits for its turn", topic("t-begins", "planned", { begins: Date.now() / 1000 - 60, line: "when there is room: 2 work now" })],
  ["Its start failed", topic("t-failed", "needs", { failed: true, line: "It didn't begin: no window" })],
  ["In progress", topic("t-works", "works", { sessions: [ses("s3", "works")] })],
  ["A reply to you is owed, and its session is gone", topic("t-owed", "works", { sessions: [ses("s6", "ended", again)], cards: [{ ...ask("owed", "question", "Which nails?"), needs: false, waits_for_reply: true }] })],
  ["Stopped, its session is still open", topic("t-idle", "stopped", { sessions: [ses("s5", "idle")] })],
  ["Stopped, its session has ended", topic("t-ended", "stopped", { sessions: [ses("s4", "ended", again)] })],
  ["Blocked or put off", topic("t-off", "blocked")],
  ["All steps done, not closed", topic("t-all", "planned", { steps: steps(3) })],
  ["Done", topic("t-done", "done", { steps: steps(3), ended: Date.now() / 1000 - 600, signed: 0, came_out: { text: "The shed stands.", see: "Look out of the window", at: Date.now() / 1000 - 500 } })],
  ["Done, signed off", topic("t-signed", "done", { steps: steps(3), ended: Date.now() / 1000 - 900, signed: Date.now() / 1000 - 300, came_out: null })],
  ["Private", topic("t-private", "planned", { title: "A private topic", private: true })],
];

const item = (key, kind, a, text, more = {}) => ({ id: `q:${P}:${key}`, kind, project: `project:${P}`, group: "needs", needs: true, waits_for_reply: false, title: "Garden shed", text, key: `${P}:${key}`, ask: a, choices: [], thread: [], at: ago(20), actions: [], ...more });
/** [the table's kind, its state, the card as `task-session cards` has it, with what `core/buttons.py` asks of one] */
export const CARDS = [
  ["Plan", "Waits for your yes", item("plan", "plan", "plan", "The plan for the shed is ready", { record: "r1", file: "shed-plan", asked_by: "s-plan", summary: ["Two parts."] })],
  ["Question", "Pick one", item("colour", "question", "choose", "Which colour?", { choices: ["Green", "Brown"], recommended: 0, asked_by: "s-q" })],
  ["Question", "Yes or no", item("yes", "question", "yesno", "Shall it have a window?", { asked_by: "s-q" })],
  ["Question", "Your own words", item("words", "question", "text", "What goes in it?", { asked_by: "s-q" })],
  ["Question", "May a small change go in?", item("change", "question", "choose", "May this small change go in?", { choices: ["Approve", "No"], see: true })],
  ["Thing to try", "Waits for you", item("try", "question", "todo", "Open the door and close it.", { asked_by: "s-q" })],
  ["Question", "An answer no session read", { ...item("x", "unanswered", null, "Which one?\nYou answered: The blue one", { task: "b9", message: "m9", summary: ["It ended."] }), id: "a:m9", key: undefined }],
];
export const AGENT = { id: "g1", number: 3, kind: "question", title: "Which nails?", text: "It says more here.", choices: ["Long", "Short"], from: { name: "codex", kind: "agent" }, asked: ago(10), task: "a1", project: P };
const robin = { name: "robin", kind: "person" }, session = { name: "session", kind: "agent" };
const msg = (id, state, more = {}) => ({ id, at: ago(30), kind: "answer", from: robin, to: session, text: "Green", about: "Which colour?", key: null, task: null, project: P, state, says: "It says so.", over: false, session: { id: `s-${id}`, title: "shed", alive: true }, came: null, ...more });
export const SAID = [
  ["Message", "Answered, or on its way", msg("m1", "answered")],
  ["Message", "Its session ended without an answer", { ...msg("m9", "ended", { task: "b9" }), session: { id: "s-m9", title: "shed", alive: false }, back: true }],
  ["Result", "Came out", msg("f1", "", { kind: "report", asks: true, from: session, to: { name: "front desk", kind: "agent" }, text: "The walls stand.", result: "The walls stand", left: "the roof" })],
];

const DAY = new Date().toLocaleDateString("en-CA");
const task = (id, title, facts = {}) => ({ id, source: "todoist", title, context: "home", minutes: 30, priority: 4, due: null, deadline: null, target: null, pinned: false, important: false, step: false, status: "active", area: "home",
  note: null, project: P, under: P, topics: [P], description: "", fields: {}, recurring: false, folder: null, asleep: null, n: 1, actions: [], ...facts });
/** [the table's state, its column, the task as the board has it, what is known of it on the Mac beside that] */
export const TASKS = [
  ["To do", "todo", task("tdo", "Oil the garden gate")],
  ["To do, with a date", "todo", task("tdate", "Order the window", { due: DAY })],
  ["To do, repeats", "todo", task("trepeat", "Water the pots", { due: DAY, recurring: true })],
  ["To do, put off", "todo", task("tasleep", "Sort the seeds", { asleep: Date.now() + 9e7 })],
  ["You are on it", "doing", task("tyours", "Paint the door", { topics: [P, "doing"] }), { yours: true }],
  ["A session is on it", "doing", task("tsession", "Hang the lamp", { description: "Continue: mac 11111111-2222-3333-4444-555555555555 /x" }), { session: true, yours: false, pause: true }],
  ["Waiting", "waiting", task("twaits", "The paint comes", { due: DAY })],
  ["Backlog", "backlog", task("tback", "Build a bench", { source: "backlog" })],
  ["Family request", "todo", task("tasks", "Fix my bike", { request: "Pip" })],
];

// The story's table, word for word but for: "Done" on a topic, whose two rows are of the done list; and a task that is put off, which it doesn't name.
const TABLE = `
| Topic | No plan yet | **Make a plan** | Start it here, in a tab (Mac) · When there is room · First · Put off · Done |
| Topic | Plan waits for your yes | (Its buttons are on the plan) | none |
| Topic | Plan waits, and has no card yet | **Show me the plan** | none |
| Topic | A question waits | (Its buttons are on the question) | Start: step 1 · Start it here, in a tab (Mac) |
| Topic | Its session asks in its own window | **Go to session** (Mac) | none |
| Topic | Planned | **Start: step 1** | Start it here, in a tab (Mac) · When there is room · First · Put off · Done |
| Topic | Planned, when there is room | **Start it now** · Not any more | Start it here, in a tab (Mac) · First · Put off · Done |
| Topic | Start pressed, waits for its turn | Not any more (Mac) | none |
| Topic | Its start failed | **Start: step 1** | Put off · Done |
| Topic | In progress | **Go to session** (Mac) | none |
| Topic | A reply to you is owed, and its session is gone | (Its buttons are on the question) | none |
| Topic | Stopped, its session is still open | **Go to session** (Mac) · Hand off | Put off · Done |
| Topic | Stopped, its session has ended | **Start: step 1** | Start it here, in a tab (Mac) · Reopen session (Mac) · When there is room · Put off · Done |
| Topic | Blocked or put off | **Bring it back** | Start: step 1 · Start it here, in a tab (Mac) · Done |
| Topic | All steps done, not closed | **Done** | Put off |
| Topic | Done | **OK** · Send feedback | none |
| Topic | Done, signed off | Take the OK back | none |
| Topic | Private | none | First · Put off · Done |
| Plan | Waits for your yes | **Approve** · ‹A change, a question, anything. Or leave it empty.› · Send feedback · Put off · Talk it through in its session (Mac) | none |
| Question | Pick one | **Green** · Brown · ‹Or an answer of your own, or a question back› · Send feedback · Put off · Talk it through in its session (Mac) | none |
| Question | Yes or no | Yes · No · ‹Or an answer of your own, or a question back› · Send feedback · Put off · Talk it through in its session (Mac) | none |
| Question | Your own words | ‹Your answer, or a question back› · **Send feedback** · Put off · Talk it through in its session (Mac) | none |
| Question | Put off | **Bring it back** | none |
| Question | May a small change go in? | **Approve** · No · ‹Or your own words, or a question› · Send feedback · Put off · See the change (Mac) | none |
| Question | An answer no session read | **Send again** (Mac) · No answer needed (Mac) · Put off (Mac) · Go to session (Mac) | none |
| Question | From an agent of the queue | Long · Short · ‹Or type an answer› · Send | none |
| Thing to try | Waits for you | **It works** · ‹What did you see? Leave it empty if all is well.› · Send feedback · Put off · Talk it through in its session (Mac) | none |
| Task | To do | **Done** · I'm on it · Put off · Start with Claude (Mac) | Move to backlog · Wait until · Date · Place · Hand to the front desk (Mac) · Run unattended (Mac) · Send feedback (Mac) · Open in Todoist |
| Task | To do, with a date | **Done** · I'm on it · Put off · Start with Claude (Mac) | Wait until · Date · Place · Hand to the front desk (Mac) · Run unattended (Mac) · Send feedback (Mac) · Open in Todoist |
| Task | To do, repeats | **Done** · I'm on it · Put off · Start with Claude (Mac) | Place · Hand to the front desk (Mac) · Run unattended (Mac) · Send feedback (Mac) · Open in Todoist |
| Task | To do, put off | **Done** · I'm on it · Bring it back · Start with Claude (Mac) | Move to backlog · Wait until · Date · Place · Hand to the front desk (Mac) · Run unattended (Mac) · Send feedback (Mac) · Open in Todoist |
| Task | You are on it | **Done** · Not on it · Put off · Start with Claude (Mac) | Wait until · Date · Place · Hand to the front desk (Mac) · Send feedback (Mac) · Open in Todoist |
| Task | A session is on it | **Done** · Put off · Go to session (Mac) · Pause (Mac) | Wait until · Date · Place · Send feedback (Mac) · Open in Todoist |
| Task | Waiting | **Done** · Bring it back | Wait until · Date · Place · Send feedback (Mac) · Open in Todoist |
| Task | Backlog | **Bring it back** · Done | Place · Start with Claude (Mac) · Send feedback (Mac) · Open in Todoist |
| Task | Family request | **Do it** · Not now · Done · Can't | none |
| Message | Answered, or on its way | Go to session (Mac) | none |
| Message | Its session ended without an answer | **Send again** (Mac) · No answer needed (Mac) · Reopen session (Mac) | none |
| Result | Came out | ‹What isn't right? Or a question› · Send feedback · Go to session (Mac) | none |
| Session | Open | Go to session (Mac) | none |
| Session | Ended | Reopen session (Mac) | none |
| Project | Any state | ‹A question or a new topic› · **Ask** · New topic | Add as a task · When there is room |`;

/** What a screen must show: {show, more}, a button as its words with "*" before the main one, a box as "[]", words with no button as "(…)". */
export const WANTED = Object.fromEntries(TABLE.trim().split("\n").map((row) => {
  const [kind, state, show, more] = row.replaceAll("Start: step 1", "Start: The walls").split("|").slice(1, 5).map((x) => x.trim());
  const cells = (cell, mac) => (cell === "none" ? [] : cell.split(" · ").filter((x) => mac || !x.endsWith(" (Mac)")).map((x) => x.replace(/ \(Mac\)$/, "").replace(/^\*\*(.*)\*\*$/, "*$1").replace(/^‹.*›$/, "[]")));
  const own = kind === "Topic" ? ["[]", "*Ask"] : [];
  return [`${kind}: ${state}`, { mac: { show: [...own, ...cells(show, true)], more: cells(more, true) }, phone: { show: state === "Private" ? [] : [...own, ...cells(show, false)], more: state === "Private" ? [] : cells(more, false) } }];
}));

const every = python(`print(json.dumps({"topics": [buttons.of("topic", {**t, "project": d["p"]}) for _, t in d["topics"]], "cards": [buttons.of("card", c) for *_, c in d["cards"]],
  "agent": buttons.of("card", {**d["agent"], "queue": True}), "said": [buttons.of("message", m) for *_, m in d["said"]], "box": buttons.of("project", {}), "off": buttons.of("card", {"kind": "question", "off": True}),
  "tasks": [buttons.of("task", {**t, "state": column, "asleep": bool(t["asleep"]), **more}) for column, t, more in d["tasks"]], "stands": topics.STANDS}))`,
{ topics: TOPICS, cards: CARDS, agent: AGENT, said: SAID, p: P, tasks: TASKS.map(([, column, t, more = {}]) => [column, t, more]) });
TOPICS.forEach(([, t], n) => { t.buttons = every.topics[n]; });
CARDS.forEach((c, n) => { c[2].buttons = every.cards[n]; });
SAID.forEach((c, n) => { c[2].buttons = every.said[n]; });
AGENT.buttons = every.agent;
TASKS.forEach(([, , t], n) => { t.buttons = every.tasks[n]; });
export const BOX = every.box, OFF = { id: `q:${P}:later`, kind: "question", project: `project:${P}`, title: "Garden shed", until: Date.now() + 9e7, text: "Which door?", buttons: every.off };

const cards = { front_desk: { id: "front-desk", kind: "front-desk", name: "Front desk", needs: 1, unfiled: 0, snoozed: 1, chips: {} }, projects: [{ id: `project:${P}`, name: "Garden shed", area: "home", label: P, needs: 0, snoozed: 0, chips: {}, last_line: "", group: "touched", sessions: [] }],
  // the same tasks as today's cards have them, less the one that is put off and those that never need anyone
  items: [...CARDS.map(([, , c]) => c), ...TASKS.filter(([, column, t]) => ["todo", "doing"].includes(column) && !t.asleep).map(([, , t]) => ({ id: `t:${t.id}`, kind: "task", project: `project:${P}`, group: "needs", needs: !!t.due || !!t.request, waits_for_reply: false,
    title: t.title, text: null, due: t.due, deadline: null, task: t.id, thread: [], actions: [], buttons: t.buttons, ...(t.request && { request: t.request }) }))], groups: { blocked: [], running: [], touched: [], history: [] }, snoozed: [OFF], tasks_as_of: null };
const project = { project: P, queue: true, topics: TOPICS.map(([, t]) => t), cards: [], sessions: [ses("l1", "idle"), ses("l2", "ended", again)], quick: [], done: 1, state: "needs", first: "" };
const line = { project: P, area: null, name: P, rest: "needs", first: "", side: "", ids: [], buttons: BOX };
/** What Overview's commands answer. */
export const answers = { questions: [AGENT], queue: [{ id: "a1", title: "Which nails?", state: "asks", question: "g1", attrs: { project: P } }], cards, status: null, mixes: [], board: { columns: Object.fromEntries(["backlog", "todo", "doing", "waiting", "done"].map((c) => [c, TASKS.filter((x) => x[1] === c).map((x) => x[2])])), facets: { areas: ["home"], projects: [{ value: P, label: "Garden shed" }], topics: [], contexts: ["home"] }, questions_total: 0, in_main: [] },
  messages: { me: "robin", messages: SAID.slice(0, 2).map((x) => x[2]), finished: [SAID[2][2]] }, mail: { snoozed: {} }, show: [], plan: { plan: "A shed.\n\n## Parts\n\n### The walls\nWood.\n\n### The roof\nTin.\n", before: null },
  "projects-at-a-glance": { stands: every.stands, tasks_as_of: null, projects: [project], loose: [], answers: [], off: {}, lines: [line], cards, cards_error: null } };

/** The same as the phone's page gets it: topics by the real `views` and `projects`' rows, cards by the real `card_row`. */
export const phone = () => python(`import time
row = lambda c, until=0: feed.card_row({"id": c["id"], "at": time.time(), "until": until, **{k: c.get(k) for k in ("ask", "text", "choices", "recommended", "summary")}, "title": c.get("title"), "project": d["p"], "plan": "A shed." if c["kind"] == "plan" else None}, "mac", [], time.time())
cards = [row(c) for *_, c in d["cards"] if c["kind"] != "unanswered"] + [row(d["off"], time.time() + 9e4)]
g = d["agent"]
cards.append({"id": g["id"], "rec": False, "private": False, "machine": "mac", "kind": g["kind"], "from": g["from"]["name"], "project": d["p"], "title": g["title"], "text": g["text"], "choices": g["choices"], "at": g["asked"], "proof": None, "buttons": buttons.of("card", {**g, "queue": True})})
seen = {"projects": [{"project": d["p"], "queue": True, "topics": [{**t, "cards": [{"id": c["id"], "private": False, "waits_for_reply": c.get("waits_for_reply", False)} for c in t["cards"]]} for _, t in d["topics"]], "cards": [], "sessions": [{k: v for k, v in e.items() if k not in ("button", "args")} for e in d["loose"]]}]}
events = [{"ev": "view", "of": of, "at": time.time(), "what": what} for of, what in topics.views(seen, [d["p"]]).items()]
board = {"at": time.time(), "failed": False, "reading": False, "link": "https://app.todoist.com/app/task/", "words": "Open in Todoist", "today": d["today"], "notes": {d["p"]: True}, "areas": {},
  "list": [tasks_dashboard.task(t, column) for column, t in d["tasks"]]}
out = {"cards": cards, "projects": feed.projects(events, {c["id"]: c for c in cards}, set(), time.time()), "boxes": feed.boxes(events, {})}
f = d["result"]
out["fin"] = [feed.result_row({"id": f["id"], "at": iso(time.time()), "kind": "report", "private": False, "project": d["p"], "text": f["text"], "came": None, "card": None, "about": None}, f["result"], f["left"], [])]
print(json.dumps({**out, "board": board, **feed.first_level(out["projects"], cards, board=board)}))`,
{ topics: TOPICS, cards: CARDS, agent: AGENT, p: P, loose: project.sessions, tasks: TASKS.map(([, column, t, more]) => [more?.session ? "todo" : column, t]), today: DAY, result: SAID[2][2], off: { ...OFF, ask: "choose", choices: ["Left", "Right"] } });
