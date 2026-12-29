// Made-up but real-looking data for the "Needs me" screen: the saved `gi` shapes, plus today's cards of every kind
// in the shape `task-session cards` prints. Used by test_list.mjs and screens_check.mjs. Nothing here is Jordy's.
import { readFileSync } from "node:fs";
import { filled } from "./fill.mjs";

const here = new URL("..", import.meta.url).pathname;
export const shape = (n) => JSON.parse(readFileSync(`${here}shapes/${n}.json`, "utf8"));

const item = (id, kind, extra) => ({ id, kind, project: "project:bandroom", group: "needs", needs: true, title: "Bandroom remodel", text: null, ...extra });
export const cards = {
  front_desk: { id: "front-desk", kind: "front-desk", name: "Front desk", needs: 7, unfiled: 1, snoozed: 2, chips: { question: 3, plan: 1, task: 2, step: 1 } },
  projects: [
    { id: "project:bandroom", name: "Bandroom remodel", area: "home", label: "bandroom", needs: 6, snoozed: 1, chips: {}, last_line: "", group: "blocked", sessions: [] },
    { id: "project:global-inbox", name: "global-inbox", area: "work", label: "global-inbox", needs: 1, snoozed: 1, chips: {}, last_line: "", group: "blocked", sessions: [] },
    { id: "project:garden", name: "Garden", area: "home", label: "garden", needs: 0, snoozed: 0, chips: {}, last_line: "", group: "touched", sessions: [] },
  ],
  items: [
    item("q:bandroom:colour", "question", { text: "Which colour for the walls?", key: "bandroom:colour", ask: "choose", choices: ["warm white", "grey", "neither of those"], recommended: 0,
      actions: ["answer", "talk", "snooze", "go"], task: "t9102", thread: [{ who: "claude", text: "Two samples are on the wall." }, { who: "jordy", text: "Show me in daylight." }] }),
    item("q:bandroom:quote", "question", { text: "Is the electrician's quote enough?", key: "bandroom:quote", ask: "yesno", choices: [], actions: ["answer", "talk", "snooze", "go"], task: "t9102", thread: [] }),
    item("q:bandroom:try", "question", { project: "project:global-inbox", text: "Label one task `agent`, type `gi run`, tick it.", key: "global-inbox:try", ask: "todo", choices: [], actions: ["answer", "talk", "snooze"], thread: [] }),
    item("q:bandroom:free", "question", { text: "What should the stair rail look like? ".repeat(6), key: "bandroom:rail", ask: "text", choices: [], actions: ["answer", "talk", "snooze"], thread: [] }),
    item("q:global-inbox:plan-49", "plan", { project: "project:global-inbox", title: "global-inbox", text: "Plan 49 is ready", key: "global-inbox:plan-49", ask: "plan", choices: [], file: "49-more-agents",
      summary: ["Adds a third agent.", "Three sessions, nothing new on screen."], actions: ["approve", "change", "discuss", "snooze"] }),
    item("t:t9101", "task", { project: null, title: "Call the plumber", due: "2026-12-18", deadline: "2026-12-31", task: "t9101", actions: ["done", "discuss", "snooze", "start", "alone", "backlog"] }),
    item("t:t9103", "step", { project: null, title: "Ask the club for the entry form (step 1 of 3 · Enter the race)", due: "2027-03-31", task: "t9103", actions: ["done", "discuss", "snooze", "go"] }),
    item("t:t9104", "task", { group: "other", needs: false, project: null, title: "Not due yet: sharpen the mower blade", task: "t9104", actions: ["done", "discuss", "snooze", "go"] }),
  ],
  groups: { blocked: ["project:bandroom", "project:global-inbox"], running: [], touched: [], history: [] },
  snoozed: [{ id: "t:t9105", kind: "task", project: null, title: "Renew the licence", until: Date.parse("2026-12-30T08:00:00-06:00") },
    { id: "q:bandroom:later", kind: "question", project: "project:bandroom", title: "Bandroom remodel", until: Date.parse("2026-12-24T08:00:00-06:00") }],
  tasks_as_of: null,
};

const q = shape("gi-questions");
export const questions = [
  ...q,
  { ...q[2], number: 5, id: "q-long", kind: "question", title: "A very long title that would run past the end of its column — é ☃ 日本語", text: "Which of these?", choices: ["red", "blue", "neither of those"], project: "bandroom-remodel-with-a-long-name", from: { name: "codex", kind: "agent" } },
  { ...q[0], number: 6, id: "q-job", kind: "alert", title: "Backup is two days old", text: "", choices: ["close"], from: { name: "hermes", kind: "job" }, task: "t2", project: "global-inbox" },
  { ...q[2], number: 7, id: "q-garden", kind: "question", title: "Which tomatoes?", text: "Roma or beefsteak?", choices: ["roma", "beefsteak"], project: "garden", from: { name: "claude", kind: "agent" } },
].map((x) => ({ ...x, short: x.title.slice(0, 90) }));
Object.assign(cards, filled(cards)[0]); questions.splice(0, questions.length, ...filled(questions)[0]);
export const status = shape("gi-status");
export const queue = shape("gi-queue").map((t) => (t.id === "t2" ? { ...t, attrs: { ...t.attrs, project: "bandroom" } } : t));
export const both = { questions, queue, cards, failed: {} };

// What was said, as `task-session messages` and `gi messages` print it: one of every state, agents among themselves, untrusted words.
const jordy = { name: "jordy", kind: "person" }, session = { name: "session", kind: "agent" }, desk = { name: "front desk", kind: "agent" }, codex = { name: "codex", kind: "agent" };
const at = (min) => new Date(Date.parse("2026-12-21T12:00:00-06:00") - min * 60000).toISOString();
const chat = (id, title, alive) => ({ id: `${id}1111111-2222-3333-4444-555555555555`, title, alive });
const msg = (id, min, extra) => ({ id, at: at(min), kind: "answer", from: jordy, to: session, text: "yes", about: "", key: null, task: null, project: null, state: "", says: "", over: false, session: null, came: null, ...extra });
export const said = {
  mine: { me: "jordy", messages: [
    msg("lost", 5, { text: "Make both PDFs", about: "Which PDFs?", key: "t1002:pdf", task: "t1002", project: "bandroom", state: "ended", says: "The session got it, and ended without answering.", session: chat("a", "Make the plans", false) }),
    msg("open", 9, { kind: "discuss", text: "Why warm white?", key: "bandroom:colour", project: "Bandroom remodel", state: "arrived", says: "The session has it and is still open. No answer yet.", session: chat("b", "Paint", true) }),
    msg("wire", 12, { kind: "report", from: session, to: desk, text: "Lane finished.", project: "global-inbox", session: chat("c", "impl", false) }),
    msg("came", 30, { text: "red", about: "Which colour?", task: "t1002", key: "t1002:colour", project: "bandroom", state: "answered", says: "The session answered.", session: chat("a", "Make the plans", false), came: { text: "Painted.", at: at(28) } }),
    msg("sent", 31, { kind: "discuss", text: "Look again", project: "garden", state: "sent", says: "Handed to the session. Not seen arriving yet.", session: chat("d", "", true) }),
    msg("held", 32, { task: "t1003", state: "held", says: "Held on this Mac: its session hasn't been opened since. Go to session hands it over." }),
    msg("saved", 33, { key: "garden:x", project: "garden", state: "saved", says: "Saved. No session has it yet: the next one on this reads it." }),
    msg("over", 34, { state: "dealt", over: true, says: "Dealt with.", session: chat("e", "Old", false) }),
    msg("reply", 35, { kind: "reply", from: session, to: jordy, text: "<b>run</b> $(rm -rf /)\n# Not a heading\n[click](javascript:x)", about: "Is it safe?", key: "garden:x", project: "garden", session: chat("d", "", true) }),
  ] },
  agents: [
    { id: "g2", at: at(20), kind: "question", from: codex, to: jordy, text: "Which?", about: "Paint the fence", task: "t4", project: "garden", state: "", says: "", came: null },
    { id: "g1", at: at(21), kind: "task", from: jordy, to: codex, text: "Paint the fence", about: "Paint the fence", task: "t4", project: "garden", state: "answered", says: "The agent answered.", came: { text: "Which?", at: at(20) } },
    { id: "g3", at: at(22), kind: "task", from: { name: "sam", kind: "person" }, to: codex, text: "Mine too", about: "Mine too", task: "t99", project: null, state: "refused", says: "It wasn't used: it came second.", came: null },
    { id: "g4", at: at(23), kind: "report", from: codex, to: { name: "claude", kind: "agent" }, text: "Yours now.", about: "Paint the fence", task: "t4", project: "garden", state: "", says: "", came: null },
  ],
  failed: {},
};
Object.assign(said.mine, filled(said.mine)[0]);
export const manySaid = (n, text = "yes") => ({ ...said, mine: { me: "jordy", messages: Array.from({ length: n }, (_, i) => msg(`n${i}`, 40 + i, { text: `${i} ${text}`, about: text, task: "t1002", project: "bandroom", state: "answered", says: text, session: chat("a", text, false), came: { text, at: at(39 + i) } })) } });
/** The card that comes back up when a session ends on an answer. */
export const unanswered = { id: "a:lost", kind: "unanswered", project: "project:bandroom", group: "needs", needs: true, title: "Make the plans", text: "Which PDFs?\nYou answered: Make both PDFs",
  summary: ["The session got it, and ended without answering."], task: "t1002", message: "lost", actions: ["again", "enough", "snooze", "go"] };
Object.assign(unanswered, filled({ items: [unanswered] })[0].items[0]);
export const lostCards = { ...cards, items: [unanswered, ...cards.items] };

/** Projects: the saved shape, and on top of it made-up projects with a topic of every state, a card the made-up cards have too,
 *  sessions of every kind and untrusted words. */
export const glanceShape = shape("task-session-glance");
const long = "A very long line that goes on ".repeat(12);
const sitting = (id, name, state, more = {}) => ({ id, name, role: "impl", state, step: null, ...more });
const goes = (id) => ({ button: "Go to session", args: ["resume", id] });
const again = (id) => ({ button: "Reopen session", args: ["resume", id] });
const topic = (name, state, more = {}) => ({ id: `id-${name}`, name, title: name.replaceAll("-", " "), about: `What ${name} is`, state, line: "", since: null, private: false, for: null, made: [], steps: [], place: 1,
  cards: [], sessions: [], came: [], said: [], notes: [], left: [], tasks: [], ...more });
const project = (name, topics_, more = {}) => ({ project: name, queue: false, topics: topics_, cards: [], sessions: [], done: topics_.filter((t) => t.state === "done").length,
  state: topics_[0]?.state ?? null, first: topics_[0]?.title ?? "", ...more });
const steps = (done, ...names) => names.map((name, n) => ({ id: `s${n}`, n, name, done: n < done }));
const card = (id, text, needs = true) => ({ id, kind: "question", text, needs, waits_for_reply: false });
export const topics = { stands: glanceShape.stands, open: glanceShape.open, tasks_as_of: null, projects: [
  project("bandroom", [
    topic("paint", "needs", { line: "Which colour for the walls?", steps: steps(1, "Plan", "Sand it", "Paint it"), left: ["Order the paint", long], tasks: ["Try the colour"],
      cards: [card("q:bandroom:colour", "Which colour for the walls?"), card("q:bandroom:quote", "Is the electrician's quote enough?"), card("q:bandroom:rail", "Put off till Friday", false)],
      said: [{ text: "Yes", about: "Start with the walls?", at: at(50), waits: false }], sessions: [sitting("s-paint", "Paint the bandroom", "idle", goes("s-paint"))] }),
    topic("broken-one", "stopped", { line: "Its session ended without a report", sessions: [sitting("s-broken", "impl", "ended", again("s-broken"))] }),
    topic("worker-repairs", "works", { line: "fix it", steps: steps(2, "Plan", "find it", "fix it"), sessions: [sitting("s-work", "worker", "works", { step: 2, button: "Go to session", args: ["continue", "t9"] }),
      sitting("s-app", "app one", "idle", { note: "open in the Claude app" }), sitting("s-old", "older", "ended", again("s-old")), sitting("s-gone", "gone one", "ended", { note: "no longer saved" }),
      sitting("s-moved", "moved one", "paused", { note: "its folder is gone" })] }),
    topic("held", "blocked", { line: "The paint is wet · until 2026-12-30", waiting: { why: "The paint is wet", on: null, until: "2026-12-30" } }),
    topic("next-one", "planned", { line: "Sand it", steps: steps(1, "Plan", "Sand it") }),
    topic("bare", "idea"),
    topic("wordy", "planned", { title: long, about: long, line: long, came: Array.from({ length: 5 }, () => ({ text: long, at: at(41), by: long, left: null })) }),
    topic("shipped", "done", { came: [{ text: "Shipped.", at: at(41), by: "impl", left: null }], notes: ["49-answers"], close: { words: `Its task is still open: ${long}`, button: "Done", args: ["done", "t7"] } }),
  ], { queue: true, cards: [{ id: "q:bandroom:rail", text: "Put off till Friday", private: false }], sessions: [sitting("s-loose", "a typo", "idle", goes("s-loose")), sitting("s-earlier", "old photos", "ended", again("s-earlier"))] }),
  project("garden", [topic("at-a-dialog", "needs", { line: "Its session is stopped at a question in its own window", sessions: [sitting("s-dialog", "impl", "waits", goes("s-dialog"))] }),
    topic("fence", "done", { came: [{ text: "<b>It works</b> $(rm -rf /)", at: at(41), by: long, left: null }] })]),
  project(null, [topic("unfiled", "idea")], { loners: [{ id: "t8", title: "Mend the chair", button: "Go to session", args: ["continue", "t8"] }, { id: "t9", title: long, note: "no longer saved" }] }),
  project("global-inbox", [], { sessions: [sitting("s-only", "only one", "idle", goes("s-only"))], state: null, first: "" }),
], loose: [{ key: "demo:loose", about: "Leave it?", text: "yes", at: at(30), project: "bandroom" }],
  // `core/one_view.py`'s lines for the above and for the made-up cards
  lines: [
    { project: "bandroom", area: null, name: "bandroom", rest: "needs", first: "paint", side: "1 of 8 done", ids: ["q:bandroom:colour", "q:bandroom:quote", "q:bandroom:free"] },
    { project: "garden", area: null, name: "garden", rest: "needs", first: "at a dialog", side: "1 of 2 done", ids: [] },
    { project: "global-inbox", area: null, name: "global-inbox", rest: "done", first: "", side: "1 session", ids: ["q:bandroom:try", "q:global-inbox:plan-49"] },
    { project: "credit-cards", area: null, name: "Credit cards", rest: "tasks", first: "", side: "18 tasks", ids: [] },
    { project: null, area: "home", name: "Home", rest: "tasks", first: "", side: "3 tasks", ids: ["t:t9101", "t:t9103"] },
    { project: null, area: null, name: "No project", rest: "idea", first: "unfiled", side: "0 of 1 done", ids: [] },
  ] };

// Todoist's task list in the shape `task-session board` prints (made up; the real one has 3 doing, 44 to do, 99 in the backlog).
export function makeBoard(n = 12, { today = "2026-12-21" } = {}) {
  const projects = [{ value: "bandroom", label: "Bandroom remodel" }, { value: "garden", label: "Garden" }, { value: "global-inbox", label: "global-inbox" }];
  const areas = ["home", "work", "personal", "family", "financial"], contexts = ["home", "errands", "phone", "computer", "online"], topics = ["agent", "review", "save-money"];
  const cols = { backlog: [], todo: [], doing: [], waiting: [], done: [] };
  const mk = (i, state) => ({ id: `t${1000 + i}`, source: "todoist", title: `Task ${i} ${"words ".repeat(i % 7)}`.trim(), context: i % 4 ? contexts[i % 5] : null, minutes: [null, 10, 30, 60][i % 4],
    priority: 1 + (i % 4), due: i % 5 === 0 ? today : i % 5 === 1 ? "2026-12-18" : i % 5 === 2 ? "2026-12-30" : null, target: null, deadline: i % 5 === 1 ? "2026-12-31" : i % 10 === 3 ? "2026-12-20" : null, pinned: false, important: false, step: false,
    status: "active", area: areas[i % 5], note: null, project: i % 3 === 2 ? null : projects[i % 3].value, topics: i % 6 === 0 ? [topics[i % 3]] : [], description: i % 9 === 0 ? "Notes on it.\nContinue: mac abc /x" : "", fields: {}, recurring: false,
    folder: null, n: i, ...(state !== "done" && { actions: i % 9 === 0 ? ["go"] : state === "doing" ? ["start"] : ["start", "alone"] }), ...(state === "done" ? { done: "2026-12-21T04:00:00Z" } : {}) });
  const states = ["backlog", "backlog", "todo", "todo", "doing", "waiting", "backlog", "todo"];
  for (let i = 0; i < n; i++) { const s = i % 40 === 39 ? "done" : states[i % states.length]; cols[s].push(mk(i, s)); }
  return { columns: cols, facets: { areas, projects, topics, contexts }, questions_total: 0, in_main: [] };
}
