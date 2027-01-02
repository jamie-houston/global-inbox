// What the "Overview" screen shows, with no UI in it. Tested by tests/test_list.mjs.
// It only reshapes what `gi questions | queue | show | status --json` and `task-session cards` print: the screen works nothing out.
// `data` is {questions, queue, cards, failed}: a list that didn't load is null and named in `failed`; cards is also null when the
// settings turn it off. Every id is prefixed by its list: q: an agent's question (gi), t: a queued task (gi), c: today's card.
import "./lib-plan.js"; // a plan by its parts and a card's lines: `planRules`, the phone's page's own (core/plan.js)
import "./lib-view.js"; // what fits a view: `viewRules` (core/view.js)

export const WORDS = [["topics", "Projects"], ["messages", "Messages"], ["mail", "Mail"], ["jobs", "Jobs"]];
/** The word on top for a kept or saved one. "needs" (Needs you) and "tasks" are both Projects now: everything on All projects, and its
 *  table of tasks. A page kept from before still says "needs" and "tasks". */
export const wordOf = (w, sessions = false) => (w === "needs" ? "topics" : words(sessions).some(([k]) => k === w) ? w : "topics");
/** The words on top. "Sessions", after Projects, only with its switch on, on the Settings screen. */
export const SESSIONS_WORD = ["sessions", "Sessions"];
export const words = (sessions) => (sessions ? [WORDS[0], SESSIONS_WORD, ...WORDS.slice(1)] : WORDS);

/** One line under the words: what the picked one shows. */
export const ABOUT = {
  sessions: "Every session that is open: those that need you first, then the desk's, then those at work, then the rest.",
  tasks: "Every open task, yours and the agents', backlog included.",
  topics: "Projects by where they stand. All projects has what needs you now, and every task. A view shows a part of it: press it again for everything. Filter makes one.",
  messages: "What was said between you, your sessions and the agents in the last 30 days.",
  mail: "Only the emails that need a decision from you.",
  jobs: "What runs again and again, by itself or when you press it.",
};

/** What a command said when it failed, without the program's own framing. `first`: it begins the line, so with a capital. */
export function plain(why, first = true) {
  let s = String(why ?? "").trim();
  if (/^Traceback /m.test(s)) s = `That didn't work: ${s.split("\n").pop()}`;
  s = s.replace(/^(gi|task-session): /, "");
  const silent = s.match(/^(gi|task-session) (\S+) exited \S+$/);
  if (silent) s = first ? `That didn't work, and no reason was given (${silent[1]} ${silent[2]})` : "no reason given";
  return first && s ? s[0].toUpperCase() + s.slice(1) : s;
}

/** Column widths in px: fixed, so every row lines up. The title takes what is left. */
export const COLS = { mark: 14, who: 110, project: 130, what: 120, when: 56, deadline: 64 };

export const clip = (text, n) => ((text ?? "").length > n ? `${text.slice(0, n - 1)}…` : (text ?? ""));

/** "5m", "3h", "2d" since an ISO time. */
export function ago(iso, now = Date.now()) {
  const t = Date.parse(iso);
  if (!(t > 0)) return ""; // 0: from the older files, which had no time
  const s = Math.max(0, Math.round((now - t) / 1000));
  if (s < 60) return "now";
  if (s < 3600) return `${Math.floor(s / 60)}m`;
  if (s < 86400) return `${Math.floor(s / 3600)}h`;
  return `${Math.floor(s / 86400)}d`;
}

const KIND_WORDS = { question: "question", finished: "finished", alert: "stuck", plan: "plan" };
export const kindWords = (kind) => KIND_WORDS[kind] ?? kind;

/** What a task is doing, in words. */
export function stateWords(t) {
  if (t.state === "doing") return "working";
  if (t.state === "waiting") {
    if (t.waits_for?.kind === "person") return t.ended === "done" ? "finished, yours to close" : "waiting on you";
    if (t.waits_for?.kind === "task") return `waits for ${t.waits_for.name}`;
    return "waiting";
  }
  return t.state ?? "";
}

/** The dot's colour name (as task-cards): red needs the user, green working, yellow waiting, grey otherwise. */
export function stateDot(t) {
  if (t.state === "doing") return "green";
  if (t.waits_for?.kind === "person") return "red";
  if (t.state === "waiting") return "yellow";
  return "grey";
}

/** A person is a round mark, an agent or a job a square one. */
export const round = (who) => who?.kind === "person";

const KIND_CARD = { question: "question", plan: "plan", step: "subtask for you", task: "task due", closed: "closed", unanswered: "no answer", waits: "waits for you" };

const norm = (s) => String(s ?? "").trim().toLowerCase();

/** Where a card belongs: its project (id and name) and that project's area. Both come from the cards' own project list
 *  (`task-session cards`, whose projects carry `area` from their notes), never from a list here. `ref` is a project id
 *  ("project:garden") or the label `gi` stores ("garden"); one the list doesn't know keeps its own words and has no area.
 *  No project at all: all three are empty, and the card is shown under "all" only. */
export function place(data, ref) {
  if (!ref) return { projectId: "", project: "", area: "" };
  const r = String(ref);
  const p = (data.cards?.projects ?? []).find((x) => x.id === r || x.id === `project:${r}` || norm(x.name) === norm(r) || (x.label && norm(x.label) === norm(r)));
  if (p) return { projectId: p.id, project: p.name, area: norm(p.area) };
  const bare = r.replace(/^project:/, "");
  return { projectId: `project:${bare}`, project: looseLabels(data).has(bare) ? labelName(bare) : bare, area: "" };
}

export const labelName = (v) => cap(String(v).replaceAll("-", " "));
/** The labels a task is under that have no project note: they show in words, "Credit cards". */
const looseLabels = (data) => kept(data, "loose", () => {
  const notes = new Set((data.board?.facets?.projects ?? []).map((p) => p.value));
  const under = [...(data.cards?.items ?? []), ...(data.cards?.snoozed ?? []), ...Object.values(data.board?.columns ?? {}).flat()].map((x) => x.under);
  return new Set(under.filter((v) => v && !notes.has(v)));
});

/** "Whose": everything, one area (its lower-case name) or one project (its id). */
export const ALL = { kind: "all", value: "" };

/** Is a line (or snoozed card) in this "whose"? A card with no project or no area is in "all" and nowhere else, never lost. */
export const visible = (l, whose = ALL) =>
  whose.kind === "area" ? !!l.area && l.area === whose.value : whose.kind === "project" ? !!l.projectId && l.projectId === whose.value : true;

export const areaLabel = (a) => (a ? a[0].toUpperCase() + a.slice(1) : "");

/** Today's cards that need the user, less any a question from `gi` already shows (a Todoist task an agent is asking about). */
export function todays(data) {
  const asked = new Set((data.questions ?? []).map((q) => (data.queue ?? []).find((t) => t.id === q.task)?.attrs?.ref).filter(Boolean));
  return (data.cards?.items ?? []).filter((i) => i.needs && !(i.kind === "task" && asked.has(i.task)));
}

/** Cards the user discussed that wait for a session's reply: shown under the ones that need the user and not counted. `task-session` says which. */
export const waitingForReply = (data, whose = ALL) => (data.cards?.items ?? []).filter((i) => i.waits_for_reply)
  .map((i) => ({ ...cardLine(data, i), dot: "yellow", needs: false, what: "with its session" })).filter((l) => visible(l, whose));

/** One line from today's card. A family request says who asked. */
function cardLine(data, i, today = localToday()) { // `today`: from who has many, as asking the clock is slow in Herdr
  if (i.request) return { id: `c:${i.id}`, dot: "red", mark: "person", who: i.request, title: i.title, ...place(data, i.project ?? i.under), what: `From ${i.request}`, when: "", deadline: "", needs: true, kind: "request", at: "" };
  const asks = i.kind === "question" || i.kind === "plan" || i.kind === "unanswered" || i.kind === "waits";
  return {
    id: `c:${i.id}`, dot: "red", mark: asks ? "agent" : "job", who: asks ? "session" : LIST, title: (asks ? i.short ?? i.text : i.title) || i.title, asks, size: i.size?.words ?? "", replied: !!i.replied,
    ...place(data, i.project ?? i.under), what: KIND_CARD[i.kind] ?? i.kind, when: i.due ? `due ${i.due.slice(5)}` : "", deadline: lessDue(i.deadline, today), overdue: isLate(i, today), needs: true, kind: i.kind, at: i.at ?? i.due ?? i.deadline ?? "",
  };
}

const askLine = (data, q, now) => ({
  id: `q:${q.id}`, dot: "red", mark: q.from?.kind ?? "agent", who: q.from?.name ?? "", title: q.short ?? q.title, asks: true, size: q.size?.words ?? "", ...place(data, q.project),
  what: kindWords(q.kind), when: ago(q.asked, now), needs: true, kind: q.kind, closes: `gi:${q.task}`, at: q.asked ?? "",
});

/** Everything that needs the user, both lists, no id twice: the agents' questions first (gi's order), then today's cards (the router's order). */
export function needs(data, now = Date.now()) {
  if (!drawn) return needLines(data, now);
  if (!drawn.has(data)) drawn.set(data, needLines(data, now));
  return drawn.get(data);
}

/** Runs one draw, in which what needs you is worked out once: both sides and the word on top ask, and a long list is close to what
 *  Herdr lets a draw take. */
let drawn = null;
export function oneDraw(draw) {
  drawn = new Map();
  try { return draw(); } finally { drawn = null; }
}

/** What `make` returns, worked out once in a draw for each `key`; outside a draw, each time. */
export function perDraw(key, make) {
  if (!drawn) return make();
  if (!drawn.has(key)) drawn.set(key, make());
  return drawn.get(key);
}

function needLines(data, now) {
  const seen = new Set(), today = localToday();
  return [...(data.questions ?? []).map((q) => askLine(data, q, now)), ...todays(data).map((i) => cardLine(data, i, today)), ...(data.stopped ?? []).map((s) => stoppedLine(data, s))]
    .filter((l) => !seen.has(l.id) && seen.add(l.id));
}

// --- a session stopped at a question in its own window: Herdr's live list says which, nothing is recorded ---

const terminalName = (t) => clip(String(t.name || t.title || t.labels?.role || "without a name").replace(/^[^\p{L}\p{N}]+/u, ""), 60);
/** Of `terminals()`, the live ones that are blocked, a worker's too. */
export const stoppedSessions = (terminals) => (terminals ?? []).filter((t) => t.state === "live" && t.status === "blocked").map((t) => ({
  address: t.address, name: terminalName(t), turn: t.turn ?? null, msg: t.report?.msg ?? "",
  label: t.labels?.project && t.labels.project !== "none" ? t.labels.project : "" }));

/** Of `terminals()`, the AI's sessions that sit idle or stopped on an error: each is asked once a turn whether its chat holds a question. */
export const restingSessions = (terminals) => (terminals ?? []).filter((t) => t.state === "live" && ["idle", "done", "error"].includes(t.status) && t.turn).map((t) => ({
  address: t.address, name: terminalName(t), turn: t.turn, msg: t.status === "error" ? "error" : "rests", rests: true,
  label: t.labels?.project && t.labels.project !== "none" ? t.labels.project : "" }));
/** Is there a card for it now? `away`: the marks of questions that were put away or replied to. `front`: the terminals in sight. */
export const showsChat = (s, away, front) => ["chat", "error"].includes(s.prompt?.kind) && !front.includes(s.address) && !(s.prompt.asked ?? []).some((m) => away.includes(m));

const LIVE_STATE = { working: "works", blocked: "waits", error: "waits" }; // Herdr's status, read as `task-session` reads it; else idle
/** Of `terminals()`, the live ones with an agent in them, for the list of all sessions. */
export const liveAgents = (terminals) => (terminals ?? []).filter((t) => t.state === "live" && (t.agent || t.status)).map((t) => ({ address: t.address,
  state: LIVE_STATE[t.status] ?? "idle", name: t.agent && !t.agent.startsWith("claude") ? terminalName(t) : "a session with no name yet" })); // the record names Claude's, and may cover one

/** The tasks a live session is labelled with. */
export const labelledTasks = (terminals) => (terminals ?? []).filter((t) => t.state === "live" && t.labels?.todoist).map((t) => t.labels.todoist);

// `s.prompt`: what \`task-session prompt\` read off its window (core/prompts.py), in memory only
const stoppedTitle = (s) => s.prompt?.title || `Session “${s.name}” waits for you`;
/** May it be opened by itself? A permission, or one not read yet, never: the owner opens it. */
export const opensItself = (data, id) => !id.startsWith("w:") || ["choice", "chat", "error"].includes((data.stopped ?? []).find((s) => s.address === id.slice(2))?.prompt?.kind);
const stoppedLine = (data, s) => ({ id: `w:${s.address}`, dot: s.prompt?.kind === "permission" ? "orange" : "red", mark: "agent", who: "session", title: s.prompt?.kind === "permission" ? `${s.name}: ${stoppedTitle(s)}` : stoppedTitle(s), ...place(data, s.label), on: s.label,
  what: "session", when: "", needs: true, kind: "stopped", at: "" });

function stoppedCard(data, pick) {
  const s = (data.stopped ?? []).find((x) => x.address === pick.slice(2));
  if (!s) return null;
  const p = s.prompt, asks = p && p.kind !== "unread", permission = asks && p.kind === "permission";
  const own = asks ? rowsOf(p.buttons) : { answers: [], words: null };
  return { pick, tool: "window", number: null, task: null, key: null, address: s.address, is: asks ? p.is : null, permission, sender: { name: asks ? s.name : "session", round: false },
    kind: permission ? "" : p?.kind === "chat" ? "Written in its chat" : p?.kind === "error" ? "An error" : asks ? "A choice" : "stopped", project: place(data, s.label).project,
    when: "", title: stoppedTitle(s), text: permission ? "" : p?.text || (asks ? "" : "It stopped at a question in its own window. Answer it there."),
    code: permission ? p.text : "", hint: permission ? "“Yes, and don’t ask again” is only in its own window." : "", answers: own.answers, words: own.words, report: "", proof: null, bullets: [], due: "",
    standard: [{ id: "go", label: "Go to session", action: "window" }], stop: false, closeTask: false, before: [], marks: p?.asked ?? [] };
}

/** The numbers: one on Needs you (both lists), the others only counted; snoozed cards apart; `failed` names the lists that didn't load. */
export const counts = (data, whose = ALL) => {
  const all = needs(data).filter((l) => visible(l, whose));
  return {
    needs: all.length, get tasks() { return taskLines(data).filter((l) => visible(l, whose)).length; }, // only when asked: it goes through every task, and each draw is here three times
    snoozed: (data.cards?.snoozed ?? []).filter((x) => visible(place(data, x.project ?? x.under), whose)).length, failed: Object.keys(data.failed ?? {}),
  };
};

const LIST_NAMES = { questions: "the agents' questions", queue: "the agents' tasks", cards: "today's cards", get board() { return LIST === "Todoist" ? "Todoist's tasks" : "your tasks"; } };

// --- Needs you as one list. Everything that needs the user by project, then what waits, finished, answered today and put off. ---

export const GROUP_SHOWN = 2, GROUP_WHOLE = 3, OPEN_STEP = 50; // a longer group shows two; opened, fifty more at a press
const WEEK = 7 * 86400000;
export const byProject = (l) => l.project || "No project";
const sinceAt = (l) => Date.parse(l.at) || Infinity;

/** Lines in groups, the one with the fewest first, so many from one never bury another's; then by name. In a group plans first, then
 *  the oldest. `by` says what a line is grouped by. */
export function grouped(rows, by = byProject) {
  return gather(rows, by).map(([name, list]) => ({ name, rows: list.sort((a, b) => (b.kind === "plan") - (a.kind === "plan") || sinceAt(a) - sinceAt(b) || 0) }))
    .sort((a, b) => a.rows.length - b.rows.length || a.name.localeCompare(b.name));
}
function gather(rows, by) {
  const out = new Map();
  for (const r of rows) {
    const key = by(r);
    if (!out.has(key)) out.set(key, []);
    out.get(key).push(r); // copying the list for each line is more than Herdr lets a draw take, at hundreds of reports
  }
  return [...out];
}

/** What stands at the right of a line: how long a question has waited, when a task is due, else what kind it is. */
function right(l) {
  if (l.kind === "plan") return "Plan";
  if (l.kind === "question") return l.when || l.what;
  if (l.kind === "task" || l.kind === "step") return [l.when, l.deadline && `deadline ${l.deadline}`].filter(Boolean).join(" · ") || l.what;
  return l.what;
}
/** `note`: under the short line of what is asked, how long it takes and since when it waits. */
export const listRow = (l, more = {}) => ({ row: { id: l.id, dot: l.dot, title: l.title, right: l.asks ? right(l) : lineWords(right(l), l), ...(l.asks && { note: lineWords([l.size, l.when].filter(Boolean).join(" · ") || right(l), l) }), late: l.when?.endsWith("late") || l.deadline?.endsWith("late"), ref: l.ref, closes: l.closes, ...(l.kind === "plan" && { plan: true }), ...more } });

/** One group's lines: two and "N more" when it is long. `open` has how many an opened one shows; the picked line and plans always show. */
function section(key, name, rows, open, pick) {
  const out = [{ sect: name, n: rows.length }];
  if (rows.length <= GROUP_WHOLE) return [...out, ...rows];
  const most = open.get(key) ?? GROUP_SHOWN;
  const shown = rows.filter((x, i) => i < most || x.row.id === pick || x.row.plan), rest = rows.length - shown.length;
  if (!rest && !open.has(key)) return [...out, ...shown]; // all plans: nothing is folded away, and nothing to fold
  return [...out, ...shown, { more: key, words: rest ? `${rest} more from ${name}` : "Show fewer", to: rest ? most + OPEN_STEP : null }];
}

/** All projects: the first five lines of what needs the user, the open one with them, and one line for the rest. A press there shows them, fifty at a time.
 *  A heading goes with the lines under it; `big`: one that stands over other headings. */
function firstFive(entries, open, pick) {
  const { ALL_SHOWN } = globalThis.viewRules, key = "needs:all", most = open.get(key) ?? ALL_SHOWN;
  const out = [];
  let at = 0, hidden = 0, heads = [];
  for (const x of entries) {
    if (!x.row) heads = x.big ? [x] : [...heads.filter((h) => h.big), x];
    else if (at++ < most || x.row.id === pick) { out.push(...heads, x); heads = []; }
    else hidden++;
  }
  if (!hidden && at <= ALL_SHOWN) return out;
  return [...out, { more: key, words: hidden ? `${hidden} more` : "Show fewer", to: hidden ? most + OPEN_STEP : null, rows: Math.min(hidden, OPEN_STEP) }];
}

export function folded(key, name, rows, open, pick, tail = "") {
  if (!rows.length) return [];
  const head = { fold: key, name, n: rows.length, tail, open: open.has(key) };
  return head.open ? [head, ...firstOf(key, rows, open, pick)] : [head];
}
const firstOf = (key, rows, open, pick) => {
  const most = open.get(key) ?? OPEN_STEP;
  return [...rows.filter((x, i) => i < most || x.row?.id === pick), ...(rows.length > most ? [{ more: key, words: `${rows.length - most} more`, to: most + OPEN_STEP }] : [])];
};

export const ROWS_MOST = 150; // lines on a page at a press that unfolds: Herdr breaks off a draw of about 50 ms, sooner on a busy Mac
export const { DUE_SHOWN } = globalThis.viewRules;
const { lineWords } = globalThis.viewRules;
/** The tasks that are due: more than three are one line until it is pressed. `rows`: what is drawn of them when open. */
export function dueFold(key, due, rows, open) {
  if (due.length <= DUE_SHOWN) return rows;
  const head = { fold: key, name: "Due", n: due.length, tail: lateWords(due.filter((l) => l.overdue).length), open: open.has(key) };
  return head.open ? [head, ...rows] : [head];
}

/** Open tasks as one line; opened, those to do and then the backlog. `now`: what is drawn of the first, `n` of them. */
export function taskFold(key, name, n, now, back, open, pick) {
  if (!n && !back.length) return [];
  const head = { fold: key, name, n: n + back.length, tail: taskWords(n, back.length), open: open.has(key), rows: Math.min(n, OPEN_STEP) + Math.min(back.length, OPEN_STEP) };
  return head.open ? [head, ...now, ...(back.length ? [{ sect: "Backlog", n: back.length }, ...firstOf(`back:${key}`, back, open, pick)] : [])] : [head];
}

/** The reports of the last week, newest first, whole: the messages list holds only the newest few hundred. */
const finished = (data) => kept(data.said, "finished", () => (data.said?.mine?.finished ?? []).map((m) => ({ ...m, id: `m:s:${m.id}`, message: m.id, tool: "task-session", time: Date.parse(m.at) }))
  .sort((a, b) => b.time - a.time));

/** {groups, below, ids}. `flat`: under a view, what is finished isn't grouped by project. `groups` and `below` are what to draw in order: {sect, n}, {row}, {more, words, to}, {fold, name, n, tail, open} or
 *  {off}. `ids` are the lines that can be opened, as they are on screen. `open` is a Map of what is unfolded; `gone(line)` hides one. */
export function oneList(data, { whose = ALL, by = byProject, open = new Map(), pick = null, gone = () => false, flat = false, now = Date.now() } = {}) {
  const named = new Map(); // a project is looked up once: hundreds of reports share a few
  const placed = (project) => named.get(project) ?? named.set(project, place(data, project)).get(project);
  const shows = (project) => visible(placed(project), whose);
  const mine = needs(data, now).filter((l) => visible(l, whose) && !gone(l)).map((l) => ({ ...l, when: l.asks && !l.when && l.at ? ago(l.at, now) : l.when }));
  const byGroup = (lines) => grouped(lines, by).flatMap((g) => [{ sect: g.name, n: g.rows.length }, ...g.rows.map((l) => listRow(l))]); // whole: the cut is over all of them
  const due = mine.filter((l) => l.kind === "task"); // a task that is only due asks less than what waits for an answer
  const family = mine.filter((l) => l.kind === "request"); // the family's stand first, whatever the project
  const few = due.length <= DUE_SHOWN;
  const groups = [...firstFive([...(family.length ? [{ sect: "From the family", n: family.length }, ...family.map((l) => listRow(l))] : []),
    ...byGroup(mine.filter((l) => l.kind !== "task" && l.kind !== "request")), ...(few && due.length ? [{ sect: "Due", n: due.length, big: true }, ...byGroup(due)] : [])], open, pick),
    ...(few ? [] : dueFold("due", due, byGroup(due), open))];

  const done = finished(data).filter((m) => m.time > now - WEEK && shows(m.project))
    .map((m) => ({ project: placed(m.project).project, time: m.time, m }));
  // a report is worded only if it is shown, as in `search`
  const report = (x) => (x.report ? { row: { id: x.row.id, dot: "green", title: oneLine(x.report.result || x.report.text), right: lineWords(ago(x.report.at, now), { replied: x.report.replied, result: x.report.thread?.length }) } } : x);
  const last = FINISHED, shut = { fold: "finished", name: last, n: done.length, tail: "", open: open.has("finished") };
  const reports = flat ? folded("finished", last, done.map((d) => ({ row: { id: d.m.id }, report: d.m })), open, pick).map(report) : !done.length ? [] : !shut.open ? [shut] : [shut, ...gather(done, byProject) // newest first: the groups come in the order of their newest
    .flatMap(([name, list]) => section(`fin:${name}`, name, list.map((d) => ({ row: { id: d.m.id }, report: d.m })), open, pick).map(report))];
  const today = localToday(new Date(now));
  const off = (data.cards?.snoozed ?? []).filter((x) => shows(x.project ?? x.under)).sort((a, b) => a.until - b.until)
    .map((x) => ({ off: { id: x.id, title: x.title, until: `until ${monthDay(new Date(x.until))}` } }));

  const below = [
    ...reports,
    ...folded("off", "Put off", off, open, pick),
  ];
  return { groups, below, ids: [...groups, ...below].filter((x) => x.row).map((x) => x.row.id) };
}

/** With no view pressed, under what needs the user: every other open task as one line, opened in rank order by where it stands, the backlog last. What has a line
 *  above or below already isn't here again; one whose card `whose` hides is, as a card goes by its project and a task by its own area too. As `oneList`'s lines. */
export function otherTasks(data, { whose = ALL, keep = () => true, open = new Map(), pick = null, today = localToday() } = {}) {
  const refs = new Map((data.queue ?? []).map((t) => [t.id, t.attrs?.ref])), shows = (project) => whose.kind === "all" || visible(place(data, project), whose);
  const above = new Set((data.cards?.snoozed ?? []).filter((x) => x.kind === "task" && shows(x.project ?? x.under)).map((x) => x.id.slice(2)));
  for (const i of data.cards?.items ?? []) if ((i.kind === "task" || i.kind === "step") && (i.needs || i.waits_for_reply) && shows(i.project ?? i.under)) above.add(i.task);
  for (const q of data.questions ?? []) if (shows(q.project)) above.add(refs.get(q.task)).add(`t:${q.task}`);
  const groups = (data.board ? taskGroups(data, PLAIN, today) : [{ name: "", rows: taskLines(data) }]).map((g) => ({ ...g, rows: g.rows.filter((l) => !(l.ref && above.has(l.ref)) && !above.has(l.id) && keep(l)) })).filter((g) => g.rows.length);
  const line = (l) => listRow(l, { right: [l.project, l.when, l.deadline && `deadline ${l.deadline}`].filter(Boolean).join(" · ") });
  const back = groups.find((g) => g.name === STATE_WORDS.backlog), most = open.get("rest") ?? TASKS_SHOWN, entries = [];
  let at = 0, hidden = 0;
  for (const g of groups.filter((g) => g !== back)) {
    const shown = g.rows.filter((l, i) => at + i < most || l.id === pick);
    at += g.rows.length;
    hidden += g.rows.length - shown.length;
    if (shown.length) entries.push(...(g.name ? [{ sect: g.name, n: g.rows.length }] : []), ...shown.map(line));
  }
  if (hidden) entries.push({ more: "rest", words: `${hidden} more`, to: most + OPEN_STEP });
  return taskFold("rest", "All other tasks", at, entries, (back?.rows ?? []).map(line), open, pick);
}

// --- search: the rules of `results()` on the phone's page, plus Tasks. It looks everywhere, whatever Filter says. --

export const FOUND_SHOWN = 50; // a group shows this many, and that many more at a press
const hays = new WeakMap(); // what a line is searched by, worked out once: a key pressed must not lower-case hundreds of long texts again
const has = (of, q, words, turn) => {
  let hay = hays.get(of);
  if (hay === undefined) {
    if (turn.read && Date.now() >= turn.until) return !(turn.more = true); // left for the next step
    turn.read++;
    hays.set(of, (hay = words().filter(Boolean).join(" ").toLowerCase()));
  }
  return hay.includes(q);
};

/** The plans whose text a search needs, by the id `task-session plan` reads them with. */
export const planRecords = (data) => [...(data?.cards?.items ?? []), ...(data?.cards?.snoozed ?? [])].filter((x) => x.kind === "plan" && x.record).map((x) => x.record);

/** Lines with `q` (lower case) in them, in groups. `plan(record)` is what was read of a plan, `{text}`, if it was. -> {chips: [[group, how many]],
 *  kind: the one group shown or "", entries (as `oneList`'s), ids, more}. A put-off card can't be opened: its line has "Bring it back".
 *  `until`: stop reading new lines at this time and say `more`; what was read is kept, so calling again gets further. */
export function search(data, q, { plan = () => null, open = new Map(), kind = "", pick = null, now = Date.now(), until = Infinity, topics = null } = {}) {
  const turn = { until, read: 0, more: false };
  const named = new Map(); // a project's name is looked up once: hundreds of lines share a few
  const projectName = (ref) => named.get(ref) ?? named.set(ref, place(data, ref).project).get(ref);
  // a line is worded only if it is shown: wording hundreds of long ones is more than Herdr lets a draw take
  const row = (id, dot, title, right) => ({ id, make: () => ({ row: { id, dot, title: oneLine(title), right: right().filter(Boolean).join(" · ") } }) });
  const inPlan = (x) => { const got = x.record && plan(x.record); return !!got?.text && has(got, q, () => [got.text], turn); };

  const queue = new Map((data.queue ?? []).filter((t) => t.attrs?.ref).map((t) => [t.attrs.ref, t]));
  const names = new Map((data.board?.facets?.projects ?? []).map((p) => [p.value, p.label]));
  const onBoard = data.board ? boardTasks(data.board) : [];
  const theirs = (t) => row(`t:${t.id}`, stateDot(t), t.title, () => [projectName(t.attrs?.project), stateWords(t)]);
  const there = new Set(onBoard.map((t) => t.id));
  const tasks = [
    ...onBoard.filter((t) => has(t, q, () => [t.title, t.description, names.get(t.project) ?? (t.project && projectName(t.project)), t.topics], turn))
      .sort((a, b) => (a.state === "done") - (b.state === "done") || rankOf(a) - rankOf(b))
      .map((t) => {
        const g = queue.get(t.id);
        return g ? theirs(g) : row(`b:${t.id}`, t.state === "doing" ? "green" : t.state === "waiting" ? "yellow" : "grey", t.title, () => [names.get(t.project) ?? (t.project && projectName(t.project)), stateName(t.state)]);
      }),
    ...(data.queue ?? []).filter((t) => !there.has(t.attrs?.ref) && has(t, q, () => [t.title, projectName(t.attrs?.project)], turn)).map(theirs),
  ];

  const asks = (data.cards?.items ?? []).filter((i) => ["question", "unanswered", "plan"].includes(i.kind));
  const off = (data.cards?.snoozed ?? []).filter((x) => ["question", "unanswered", "plan"].includes(x.kind));
  const words = (x) => [x.title, x.text, projectName(x.project), x.summary];
  const found = (plans) => {
    const is = (x) => (x.kind === "plan") === plans && (has(x, q, () => words(x), turn) || inPlan(x));
    return [
      ...(plans ? [] : (data.questions ?? []).filter((x) => has(x, q, () => [x.title, x.text, projectName(x.project)], turn)).map((x) => row(`q:${x.id}`, "red", x.title, () => [projectName(x.project)]))),
      ...asks.filter(is).map((i) => row(`c:${i.id}`, "red", i.text || i.title, () => [projectName(i.project)])),
      ...off.filter(is).map((x) => ({ make: () => ({ off: { id: x.id, title: oneLine(x.text || x.title), until: "put off" } }) })),
    ];
  };

  const week = finished(data).filter((m) => m.time > now - WEEK), reported = new Set(week.map((m) => m.id));
  const answered = new Set((topics?.answers ?? []).map((a) => `m:s:${a.id}`)); // in their own group, not a second time under Messages
  const groups = [
    ["Your answers", [...(topics?.answers ?? [])].reverse().filter((a) => has(a, q, () => [a.text, a.about, a.title, projectName(a.project)], turn))
      .map((a) => row(`a:${a.id}`, "grey", a.about ? `${clip(oneLine(a.about), 120)} → ${a.text}` : a.text, () => [a.title || projectName(a.project), a.at && ago(a.at, now)]))],
    ["Topics", (topics?.projects ?? []).flatMap((p) => p.topics.filter((t) => has(t, q, () => [t.title, t.name, t.about, t.line, ...t.steps.map((s) => s.name), ...(t.page?.talk ?? []).flatMap((x) => [x.text, x.reply]), ...(t.came ?? []).map((m) => m.text), ...(t.said ?? []).map((m) => m.text)], turn))
      .map((t) => row(`p:${t.name}`, STAND_DOT[globalThis.viewRules.listed(t)], t.title, () => [p.project ?? NONE, topics.stands[globalThis.viewRules.listed(t)]])))],
    ["Tasks", tasks],
    ["Questions", found(false)],
    ["Plans", found(true)],
    ["Finished", week.filter((m) => has(m, q, () => [m.result, m.left, m.text, projectName(m.project)], turn))
      .map((m) => row(m.id, "green", m.result || m.text, () => [projectName(m.project), ago(m.at, now)]))],
    ["Messages", everySaid(data).filter((m) => !reported.has(m.id) && !answered.has(m.id) && has(m, q, () => [m.text, m.came?.text, m.about, projectName(m.project)], turn))
      .map((m) => row(m.id, "grey", m.text, () => [nameOf(data, m.from), ago(m.at, now)]))],
  ].filter(([, list]) => list.length);
  const only = groups.some(([name]) => name === kind) ? kind : "";
  const entries = groups.filter(([name]) => !only || name === only).flatMap(([name, list]) => {
    const most = open.get(`found:${name}`) ?? FOUND_SHOWN;
    const shown = list.filter((x, i) => i < most || (pick && x.id === pick)).map((x) => x.make()), rest = list.length - shown.length;
    return [{ sect: name, n: list.length }, ...shown, ...(rest ? [{ more: `found:${name}`, words: `${rest} more`, to: most + FOUND_SHOWN }] : [])];
  });
  return { chips: groups.map(([name, list]) => [name, list.length]), kind: only, entries, ids: entries.filter((x) => x.row).map((x) => x.row.id), more: turn.more };
}

/** Is the list the picked line comes from read? Until it is, the line isn't gone. */
export function wasRead(data, pick) {
  const [kind, from] = [pick[0], pick[2]];
  if (kind === "p" || kind === "a" || kind === "w") return true;
  if (kind === "c") return !!data.cards || !data.failed?.cards;
  if (kind === "q") return !!data.questions;
  if (kind === "t") return !!data.queue;
  if (kind === "b") return !!data.board;
  return !!(from === "g" ? data.said?.agents : data.said?.mine);
}

// --- A card's link, clicked in a chat. link.js leaves its name under LINK; `task-session linked` says what it is. ---

export const LINK = "needs-me.link";

// Where the server is, is in this file under the home folder: `dashboard` and `page`. Nothing is built in.
export const SETTINGS = ".config/gi/settings.json";
/** An address from the settings file's text, or null: not there, or the file doesn't read. */
export function setting(text, name) {
  try { const v = JSON.parse(text)?.[name]; return typeof v === "string" && v ? v.replace(/\/+$/, "") || null : null; } catch (e) { return null; }
}
/** Under this many px of ours Overview shows one thing at a time. */
export const TWO_SIDES = 700;
/** The id of the layout's block that holds Overview as a column, or null: then it is a tab. `node`: Herdr's `layout()`. */
export function columnOf(node) {
  if (!node || typeof node !== "object") return null;
  if (node.type === "block" && node.content?.mod === "task-list" && node.content.props?.column) return node.id ?? null;
  for (const child of node.children ?? []) { const hit = columnOf(child); if (hit) return hit; }
  return null;
}
// Where a question, plan, topic or task opens: in the column, or in one tab of the main pane, Details. The layout's own option `details` says so
// (Settings, Look; docs/screens.md).
export const DETAILS = "view-details"; // that tab's mod
export const JOBS = "jobs:"; // before a job's id, in the place of a topic's: what is open is that job
export const OPEN = "needs-me.open"; // shared: what was pressed, for Details to take: {pick} or {topic, key}, and {order, from, at}, with `unfold`: the fold that must stand open
export const THERE = "needs-me.details"; // shared: what Details has open: {pick, topic, key, order, from, kept}. Only Details writes it
export const TYPED = "needs-me.typed"; // shared: {n, words, plans}: what is half typed and marked, one for Overview and Details. `n` goes up at each change
export const inMain = (options) => options?.details === "main";
/** The one rule for where a thing opens. `what`: {card: its name} (a link), {pick: its line} or {topic, key} (no topic: the project), with `overview` if it has
 *  no page in Details, and `order`, the lines beside it: the
 *  next one after an answer comes from there. `herd`: Herdr's {layout, options, panes, spaces}. -> what to leave for the panel that takes it, and
 *  the commands that bring it to the front: {key, value, commands}. */
export function opens({ layout, options, panes, spaces }, what, now = Date.now()) {
  const tabs = (spaces ?? []).find((s) => s.active)?.tabs ?? [];
  const { card, overview, ...rest } = what;
  if (!inMain(options) || overview) {
    const block = columnOf(layout), own = !block && panes.find((p) => p.mod === "task-list");
    return { key: LINK, value: { ...(card ? { name: card } : rest), at: now, opened: !block && !own },
      commands: [block ? ["layout.show", { id: block }] : own ? ["tab.select", { id: own.tab }] : ["tab.new", { name: "Overview", mod: "task-list" }]] };
  }
  const own = panes.find((p) => p.mod === DETAILS), here = own && tabs.some((t) => t.id === own.tab), from = tabs.find((t) => t.active && t.id !== own?.tab)?.id;
  return { key: card ? LINK : OPEN, value: { ...(card ? { name: card } : rest), ...(from && { from }), at: now },
    commands: here ? [["tab.select", { id: own.tab }]] : [["tab.new", { name: "Details", mod: DETAILS }], ...(own ? [["pane.close", { pane: own.pane }]] : [])] };
}
/** This Mac has no server: the file reads and names none, by the same rule as `alone` in core/settings.py. Then Overview has no
 *  Mail, no add box and no task list but the agents' own, and says nothing of them. A file that is gone or doesn't read is trouble, not this. */
export function alone(text) {
  try {
    const v = JSON.parse(text);
    return !!v && typeof v === "object" && !Array.isArray(v) && !["server", "dashboard", "page", "hub", "store"].some((k) => k in v);
  } catch (e) { return false; }
}
/** What the front desk button of a Mac without a server says, or null where there is none to open. */
export function deskName(text) {
  const held = alone(text) ? JSON.parse(text).front_desk : null;
  return typeof held !== "string" || !held ? null : held === "desk" ? "Front desk" : held;
}
/** Has this Mac, without a server, a task list of its own? The rule is `wanted` in adapters/own_tasks.py; whether the setting is right, `task-session board` says. */
export const ownTasks = (text) => alone(text) && (JSON.parse(text).tasks ?? null) !== null;
let LIST = "Todoist";
/** What the task list is called on screen. Set with each look at the settings. */
export const nameList = (own) => { LIST = own ? "Your tasks" : "Todoist"; };
export const listAway = () => (LIST === "Todoist" ? "Todoist can't be reached" : "Your task list can't be read");
/** Is the page for this Mac's own browsers asked for? As `local_page` in core/settings.py. */
export const localPage = (text) => alone(text) && JSON.parse(text).local_page === true;
export const noSetting = (name) => `no \`${name}\` in ~/${SETTINGS} (or it doesn't read)`;
export function linkName(raw) {
  const at = String(raw ?? "").indexOf("#");
  try { return at < 0 ? "" : decodeURIComponent(raw.slice(at + 1)); } catch (e) { return ""; }
}

/** What to say of a linked card that can't just be opened: null for one that is open. */
export function linkWords(l, now = Date.now()) {
  if (l.kind && l.kind !== "card") return l.state === "open" ? null : { words: `That ${l.kind} isn't there: it is gone, or was changed.` };
  if (l.state === "open" && l.until <= now) return null;
  const about = l.text ? `\n${clip(l.text.replace(/\s+/g, " "), 200)}` : "";
  if (l.state === "gone") return { words: l.name.startsWith("card/") ? "That card isn't there: it is gone, or was changed." : `There is no card called “${l.name}”.` };
  if (l.state === "open") return { words: `That card is put off until ${localToday(new Date(l.until))}.${about}`, off: `q:${l.key}` };
  if (l.state === "answered") return { words: `Already answered: “${l.answer}”${about}` };
  return { words: `That card was closed without your answer${l.answer ? `: ${l.answer}` : "."}${about}` };
}

/** What the Filter button says is hiding lines just now; "" when nothing is. */
export function hiding(data, word, whose, query, talk) {
  return [whose.kind !== "all" && whoseLabel(data, whose), word === "tasks" && query.filters.length && data.board && filterWords(data.board, query),
    word === "messages" && talk.who && `from or to ${talk.who}`].filter(Boolean).join(", ");
}

/** What to say when a list didn't load. null when all did. Says which, what shows instead, and why. */
export function failedWords(data) {
  const f = Object.entries(data.failed ?? {}).filter(([k]) => !(k === "board" && data.board));
  const old = data.failed?.board && data.board ? `${listAway()} (${clip(plain(data.failed.board, false).split("\n")[0], 90)}): the task list is the last one read, ${ageWords(data.boardAge ?? 0)} old, and nothing is written until it is read again.` : null;
  if (!f.length) return old;
  const shown = Object.keys(LIST_NAMES).filter((k) => data[k] && !data.failed[k]).map((k) => LIST_NAMES[k]);
  return (old ? `${old} ` : "") + `Couldn't read ${f.map(([k]) => LIST_NAMES[k] ?? k).join(" or ")} (${f.map(([, why]) => clip(plain(why, false).split("\n")[0], 90)).join("; ")}). ${shown.length ? `Showing ${shown.join(" and ")} only, so the number is short.` : "Nothing to show."}`;
}

/** "Needs you 16", with a ? when a list is missing so the number can't pass for the whole. */
export const needsLabel = (data, whose = ALL) => { const n = counts(data, whose); return `${n.needs}${n.failed.length ? "?" : ""}`; };

const queueLine = (data, t) => ({
  id: `t:${t.id}`, dot: stateDot(t), mark: null, who: t.agent ?? "", title: t.title, ...place(data, t.attrs?.project),
  what: stateWords(t), when: "", needs: t.waits_for?.kind === "person", closes: `gi:${t.id}`,
});

const taskLines = (data, view = PLAIN) => (data.board ? taskGroups(data, view).flatMap((g) => g.rows) : (data.queue ?? []).map((t) => queueLine(data, t)));

/** The lines for one word, of one "whose" (all, by default). */
export function lines(data, word, now = Date.now(), whose = ALL, view = PLAIN) {
  const all = word === "tasks" ? taskLines(data, view) : needs(data, now);
  return all.filter((l) => visible(l, whose));
}

/** What to say when a list is empty. With a "whose" picked, it says whose, and that "all" may show more. */
export const emptyWords = (word, whoseWords = "") => {
  const here = whoseWords ? ` for ${whoseWords}` : "";
  return {
    needs: `Nothing waits for you${here}.`, tasks: whoseWords ? `No task in the queue${here}.` : "The queue is empty. Add a task with: gi add \"…\" --repo NAME",
    messages: `Nothing was said${here} in the last 30 days.`,
    topics: whoseWords ? `No topic${here}.` : "No topic yet. The front desk names one when it starts work, or type: task-session topic new \"NAME: what it is\"",
  }[word];
};

/** The choices for "whose", from the data: every area and project that has a line (or a snoozed card) somewhere, plus the one picked.
 *  Areas come from the projects' own notes. Sorted by name; "all" is not in the list. */
export function whoseOptions(data, keep = ALL, topics = null) {
  const seen = [...needs(data), ...waitingForReply(data), ...taskLines(data), ...[...new Set([...everySaid(data), ...(topics?.projects ?? []), ...(topics?.loose ?? [])].map((m) => m.project).filter(Boolean))].map((p) => place(data, p)), ...(data.cards?.snoozed ?? []).map((x) => place(data, x.project ?? x.under))];
  const projects = new Map(), areas = new Map();
  for (const l of seen) {
    if (l.projectId) projects.set(l.projectId, l.project);
    if (l.area) areas.set(l.area, areaLabel(l.area));
  }
  if (keep.kind === "area" && !areas.has(keep.value)) areas.set(keep.value, areaLabel(keep.value));
  if (keep.kind === "project" && !projects.has(keep.value)) projects.set(keep.value, place(data, keep.value).project);
  const sorted = (m, kind) => [...m].map(([value, label]) => ({ kind, value, label })).sort((a, b) => a.label.localeCompare(b.label));
  return { areas: sorted(areas, "area"), projects: sorted(projects, "project") };
}

/** The picker's words: "All", "Home" or a project's name. */
export function whoseLabel(data, whose = ALL) {
  if (whose.kind === "area") return areaLabel(whose.value);
  if (whose.kind === "project") return place(data, whose.value).project;
  return "All";
}

/** The strip under the words: what the worker is doing. `status` is `gi status --json`. */
/** `mix`: the picked saved mix that shows tasks, or null; only one of those can be started. */
export function worker(status, now = Date.now(), mix = null, queue = []) {
  const found = working(status, now, mix, queue), split = status?.split;
  const full = (status?.agents ?? []).filter((a) => Date.parse(a.room) > now).map((a) => `${a.name} is out of room until ${clockOf(a.room, now)}`);
  const strip = full.length ? { ...found, text: `${full.join(" · ")} · ${found.text}` } : found; // in front: the end is cut off first
  if (!split) return strip;
  const when = ago(split.at, now);
  return { ...strip, text: `A split with Hermes was repaired ${when === "now" ? "just now" : `${when} ago`} · ${strip.text}` }; // in front: the end is cut off first
}

/** When a thing was asked, on its opened card: date and time. "" if it has none. */
export function stampOf(iso) {
  const d = new Date(iso);
  return d.getTime() > 0 ? `${monthDay(d)}, ${d.getHours() % 12 || 12}:${String(d.getMinutes()).padStart(2, "0")} ${d.getHours() < 12 ? "AM" : "PM"}` : "";
}
/** The month in three letters and the day. Herdr's toLocaleDateString looks at no options and gives only numbers. */
const monthDay = (d) => `${"Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ")[d.getMonth()]} ${d.getDate()}`;

/** The time alone today, else with the day in front. */
function clockOf(iso, now) {
  const then = new Date(iso), time = then.toTimeString().slice(0, 5);
  return then.toDateString() === new Date(now).toDateString() ? time : `${monthDay(then)}, ${time}`;
}

function working(status, now, mix, queue) {
  if (!status) return { running: false, start: false, text: "Can't tell yet if an agent is working." };
  const model = status.model ? ` (${status.model})` : "";
  const since = status.since ? `, ${ago(status.since, now)}` : "";
  const where = status.queue && status.queue !== "tasks" ? ` · in “${clip(status.queue, 40)}”` : "";
  const title = (queue ?? []).find((t) => t.id === status.task)?.title;
  if (status.task) return { running: true, start: false, text: `Working on ${title ? `“${clip(title, 80)}” (${status.task})` : status.task} with ${status.agent}${model}${since}${where}` };
  if (status.queue) return { running: true, start: false, text: `The worker is on, between tasks${where}` };
  if (!mix) return { running: false, start: false, text: "Nothing running. Press a view of tasks to start an agent on it, or type: gi run" };
  const last = (status.last ?? []).find((l) => l.mix === mix.name);
  if (!last) return { running: false, start: true, text: "No agent has worked this view yet." };
  const ends = Object.entries(last.ends).map(([how, n]) => `${n} ${ENDED[how] ?? how}`).join(", ") || "no task finished";
  const when = ago(last.at, now);
  return { running: false, start: true, text: `Last run ${last.stopped ? "stopped" : "ended"} ${when === "now" ? "just now" : `${when} ago`}: ${ends}` };
}
/** An opened job that hasn't started says where Start is: {words, label, go}, or null. `w`: `worker()` of the same moment; `mine`: the pressed
 *  view `mix` has this job. It only says and goes there: starting stays with the line above the list. */
export function startWhere(c, w, mix, mine) {
  if (!c.unstarted || w.running) return null;
  if (mix && mine && w.start) return { words: "Start is on the line above the list. It works every job of this view.", label: "Go to Start", go: "list" };
  return { words: "Start is on a view of tasks. Press one that has this job.", label: "Show the views", go: "views" };
}
const ENDED = { cant: "couldn't", later: "to try again" };

// --- a view of tasks and the worker ------------

export const ANY = "*"; // a filter's value for "has one, whichever it is"; core/mixes.py reads it the same way
export const sameWhose = (a, b) => a.kind === b.kind && (a.kind === "all" || a.value === b.value);

/** `gi`'s arguments. A name or a value is one argument of its own, never a flag. */
export const startArgs = (mix) => ["start", "--via", "screen", `--mix=${mix.name}`, ...(mix.agent ? [`--agent=${mix.agent}`] : [])];

/** The agents a mix can be worked with: null is each task's own (its label), else the usual one. */
export const agentChoices = (status) => [{ value: null, label: "each task's own" }, ...(status?.agents ?? []).map((a) => ({ value: a.name, label: a.open_only ? `${a.name} (only projects marked open)` : a.name }))];

export const SNOOZES = [["1 hour", "hour"], ["Tomorrow", "day"], ["1 week", "week"], ["1 month", "month"]];

/** The picked card, one design for every kind: `q:ID` (an agent's question), `t:ID` (a queued task), `c:ID` (one of today's cards).
 *  `thread` is `gi show TASK --json` for the first two. Null if it is gone.
 *  Rows in a fixed order: `answers` (its own buttons), `words` (the box and what stands beside it), `standard` (the rest). Which a card has, with their
 *  words, is `core/buttons.py`'s (`buttons` of the data, by `rowsOf`; a task's by `taskOf`). `tool`: the program every button of the card runs. */
export function card(data, pick, thread, now = Date.now()) {
  if (!pick || pick.startsWith("p:") || pick.startsWith("a:")) return null; // `p:` a topic, `a:` an answer found by the search: `topics.js` draws them
  if (pick.startsWith("c:")) return withTask(data, todayCard(data, pick, now));
  if (pick.startsWith("b:")) return withTask(data, boardCard(data, pick, localToday(), now));
  if (pick.startsWith("w:")) return stoppedCard(data, pick);
  if (pick.startsWith("m:")) return messageCard(data, pick, now);
  const [kind, id] = [pick.slice(0, 1), pick.slice(2)];
  let q = null, t = null;
  if (kind === "q") {
    q = (data.questions ?? []).find((x) => x.id === id);
    if (!q) return null;
    t = (data.queue ?? []).find((x) => x.id === q.task) ?? null;
  } else {
    t = (data.queue ?? []).find((x) => x.id === id);
    if (!t) return null;
    q = (data.questions ?? []).find((x) => x.id === t.question) ?? null;
  }
  const c = {
    pick, tool: "gi", number: q?.number ?? null, task: t?.id ?? q?.task ?? null, closes: `gi:${t?.id ?? q?.task}`, ref: t?.attrs?.ref ?? null,
    sender: q ? { name: q.from?.name ?? "", round: round(q.from) } : { name: t.agent ?? "", round: false },
    title: q?.title ?? t.title, text: q?.text ?? "", kind: q ? kindWords(q.kind) : stateWords(t),
    project: q?.project ?? t?.attrs?.project ?? "", when: q ? ago(q.asked, now) : "", stamp: stampOf(q?.asked),
    report: t?.report ?? "", proof: null, bullets: [], due: "",
    ...rowsOf(q?.buttons),
    stop: t?.state === "doing", closeTask: !!t && !q && t.state !== "doing",
    found: q && (q.result || q.left?.length || q.sites?.length) ? { result: q.result, left: q.left, sites: q.sites } : null, // of a lookup (`viewRules.found`)
    before: (thread ?? []).filter((m) => m.id !== q?.id).map((m) => ({ id: m.id, who: m.from?.name ?? "", kind: m.kind, text: m.text, when: ago(m.at, now) })),
  };
  if (t?.proof) c.proof = { branch: t.proof.branch, files: t.proof.files ?? [], tests: t.proof.tests ?? "" };
  if (!q && t?.state === "todo") c.unstarted = true;
  return c;
}

// what a button of `core/buttons.py` is called here: [its row, id, action]. The others are the card's own answers
const PLACES = { discuss: "standard", off: "standard", go: "standard", "reopen-session": "standard", see: "standard", pics: "standard" };
const ACTIONS = { off: "snooze", "show-plan": "plan-card", "reopen-session": "open" };
export const BRING_BACK = "Bring it back"; // on a line of what was put off: a card has this one button then (tests/test_buttons.mjs holds it to the table)

/** The three rows of a card, from its `buttons`: {answers, words, standard}. */
export function rowsOf(buttons) {
  const all = [...(buttons?.show ?? []), ...(buttons?.more ?? [])], at = all.findIndex((b) => "box" in b), beside = at < 0 ? null : all[at + 1];
  const out = { answers: [], words: beside && { placeholder: all[at].box, id: beside.id, label: beside.label, strong: !!beside.main, ...(beside.next && { next: beside.next }) }, standard: [] };
  for (const b of all) {
    if (b === beside || "box" in b) continue;
    const action = ACTIONS[b.id] ?? b.id;
    out[PLACES[b.id] ?? "answers"].push({ id: b.id === "answer" ? `c-${b.label}` : action, label: b.label, action, value: b.value, strong: !!b.main, ...(b.ask && { ask: b.ask }), ...(b.next && { next: b.next }) });
  }
  return out;
}

const NAMED = { start: "Start with Claude", store: "Open in Todoist" }; // core/ names neither
/** A task's buttons, from its `buttons`: {show, more}, each in order. A family request's go another way (`requestCard`). */
const taskOf = (buttons) => {
  const made = (b) => { const id = b.id === "doing" ? "alone" : b.id; return { id, label: NAMED[id] ?? b.label, action: id, strong: !!b.main, ...(b.ask && { ask: b.ask }) }; };
  return { show: (buttons?.show ?? []).map(made), more: (buttons?.more ?? []).map(made) };
};

/** What was said on a card: `said`, the last words and the reply, which stand open; `waits`: what is said while there is none; `before`: the rest, folded. */
export function saidOn(thread, now) {
  const { before, now: last } = globalThis.viewRules.spoken(thread ?? []), row = (m, n) => ({ id: `h${n}`, who: m.who ?? "", kind: "", text: m.text, when: m.at ? ago(new Date(m.at * 1000).toISOString(), now) : "" });
  const again = last.length && "none" in last[last.length - 1] ? last[last.length - 1].text : null;
  return { said: last.map((m, n) => ({ ...row(m, before.length + n), who: m.who === "claude" ? "Reply" : "You" })), waits: globalThis.viewRules.awaits(thread ?? []), again, before: before.map(row) };
}

/** One of today's cards, with the buttons the router allows it (`actions`): same order and words as the live panel's card. */
function todayCard(data, pick, now) {
  const i = (data.cards?.items ?? []).find((x) => x.id === pick.slice(2));
  if (!i) return null;
  if (i.request) return requestCard(data, pick, i.task, i.title, i.request, place(data, i.project ?? i.under).project, i.buttons);
  const task = !!i.task && (i.kind === "task" || i.kind === "step");
  const c = {
    pick, tool: "task-session", item: i, number: null, task: i.task ?? null, key: i.key ?? null,
    sender: { name: ["question", "plan", "unanswered"].includes(i.kind) ? "session" : i.kind === "waits" ? "topic" : LIST, round: false }, message: i.message ?? null,
    title: i.title, text: i.text ?? "", kind: KIND_CARD[i.kind] ?? i.kind, project: place(data, i.project ?? i.under).project, when: i.due ? `due ${i.due}` : "", stamp: stampOf(i.at),
    report: "", proof: null, bullets: i.summary ?? [], due: i.due ?? "", deadline: i.deadline ?? "", plan: i.file ?? "", looked: globalThis.viewRules.lookedAt(i),
    ...(task ? { answers: [], words: null, standard: [], rows: taskOf(i.buttons) } : rowsOf(i.buttons)),
    record: i.kind === "plan" && i.file ? i.record ?? null : null, // a plan's text is read by this (card-plan.js)
    stop: false, closeTask: false, taskCard: task,
    ...saidOn(i.thread, now), ...(i.thread?.length ? {} : task ? saidOnTask(data, i.task, now) : { before: earlier(data, i, now) }),
  };
  return c;
}

// --- the old Tasks panel's buttons, moved over ---

/** As the panel's, in its words (a test compares them). */
export const REQUEST = [["do-it", "Do it"], ["not-now", "Not now"], ["done", "Done"], ["cant", "Can't"]];

/** A family request: who asked, their words and the four buttons, nothing that runs them. */
function requestCard(data, pick, task, title, from, project, buttons) {
  return { pick, tool: "task-session", board: pick.startsWith("b:"), number: null, task, closes: task, key: null, item: null, sender: { name: from, round: true }, kind: "family request",
    project, when: "", title, text: `From ${from}`, answers: (buttons?.show ?? []).map((b) => ({ id: `r-${b.id}`, label: b.label, action: "request", value: b.id, strong: !!b.main })),
    words: null, standard: [], report: "", proof: null, bullets: [], due: "", plan: "", stop: false, closeTask: false, ...saidOnTask(data, task, Date.now()) };
}

const leftOff = (description) => [...description.matchAll(/^Left off: (.+)$/gm)].pop()?.[1] ?? "";

/** What a task's card gets from the task itself: "Left off", its note, what its Date and Place can be, and on a card of today's its own words.
 *  Without the task list only what needs none of it. */
function withTask(data, c) {
  if (!c?.taskCard) return c;
  const t = boardTasks(data.board).find((x) => x.id === c.task);
  if (!t) return c;
  const description = t.description ?? "";
  c.attrs ??= attrsOf(data, t, localToday(), true).filter((a) => ASKED.includes(a.name));
  c.has = (data.board.in_main ?? []).includes(t.id) ? "The front desk has it." : [...c.rows.show, ...c.rows.more].some((b) => b.action === "go") ? "A session has it." : "";
  c.left = t.state !== "doing" ? leftOff(description) : "";
  c.where = t.note ? `Note: ${t.note}` : t.folder ? `Project notes: ${t.folder}` : "";
  if (!c.board) {
    c.about = clip(description.split("\n").filter((l) => !/^\s*(Continue:|obsidian:\/\/|Left off:)/.test(l)).join("\n").trim(), 600);
  }
  return c;
}

/** The buttons of a task that ask something first, under More: a date to wait until, its date, its place. */
export const ASKS = ["wait", "due", "context"];
const ASKED = ["due", "context"]; // of these what is asked are the choices of the task's own attribute

const planCard = (project, title, note, topic) => ["ask", project, `Plan for: ${title.replace(/[\[\]]/g, "")}`, "--plan", "--summary", "Read it, then say yes or what to change",
  "--file", note, "--topic", topic];

/** The arguments each button runs, for the program the card names (`c.tool`). null: nothing to run.
 *  gi: answers are marked `--via screen`. task-session: the same arguments the live panel runs, so both do the same. */
export function command(action, c, words) {
  const w = typeof words === "string" ? words.trim() : "";
  if (c.tool === "gi") {
    switch (action) {
      case "answer": return c.number != null && w ? ["answer", "--via", "screen", String(c.number), w] : null;
      case "close": return c.task ? ["close", "--via", "screen", c.task] : null;
      case "stop": return ["stop"];
      default: return null;
    }
  }
  if (c.tool === "window") { // `is`: the very prompt on the screen. The words in one piece with their name, as they may begin with a dash
    if (!c.is || !w) return null;
    return action === "answer" ? ["prompt", c.address, "--is", c.is, "--pick", w] : action === "discuss" ? ["prompt", c.address, "--is", c.is, `--text=${w}`] : null;
  }
  const key = c.key, task = c.task, id = c.item?.id ?? `t:${task}`;
  const shown = key && (c.item?.version ?? c.record ?? key); // the very card on the screen: a yes, a Send or feedback never goes to a newer one under the same key
  switch (action) {
    case "unblock": return c.item?.topic ? ["topic", "--", "unblock", c.item.topic] : null;
    case "snooze": return w ? ["snooze", id, w] : null; // `words` is the chosen time: hour, day, week or month
    case "approve": return key ? ["answer", shown, "Approved"] : null;
    case "took": return c.item?.took ? ["took", c.item.took] : null;
    // the card goes to the phone as any plan's: a plan that names people too, by its owner's own choice
    case "plan-card": return c.item?.note && c.item.under ? planCard(c.item.under, c.title, c.item.note, c.item.topic) : null;
    case "answer": return key && w ? ["answer", shown, w] : null;
    case "discuss": return !w ? null : key ? ["talk", shown, w] : task ? ["talk-task", task, w] : null; // never empty
    case "pics": return key ? ["person", "pictures", key] : null;
    case "see": return key ? ["room-see", key] : null;
    case "go": return c.session ? ["resume", c.session.id] : task ? ["continue", task] : c.item?.asked_by ? ["resume", c.item.asked_by] : null;
    case "start": return task ? ["open", task] : null; // a session of its own; `task-session start` is the front desk's
    case "back": return task ? ["bring-back", task] : null;
    case "alone": return task ? ["doing", task] : null;
    case "off": return task ? ["doing", task, "--off"] : null;
    case "done": return task ? ["done", task] : null;
    case "backlog": return task ? ["not-now", task] : null;
    case "request": return task && REQUEST.some(([a]) => a === w) ? ["request", task, w] : null;
    case "pause": return task ? ["pause", task] : null;
    case "unattended": return task ? ["unattended", task] : null;
    case "desk": return task ? ["start", task] : null; // the front desk's: it reads it and says the next step
    case "again": case "enough": return c.message ? [action, c.message] : null;
    case "open": return c.session ? ["resume", c.session.id] : null;
    case "not-right": return c.message && w ? ["not-right", "--", c.message, w] : null;
    case "set": { // `words` is [attribute, value]: only what the card offers, or a typed date
      const [name, value] = Array.isArray(words) ? words : [], a = c.attrs?.find((x) => x.name === name);
      if (!task || !(a?.choices?.some((o) => o.value === value) || (a?.date && DATE.test(value)))) return null;
      return ["set", task, name, value, ...(name === "agent" ? ["--via", "screen"] : [])];
    }
    case "wait": return task && DATE.test(w) ? ["waiting", task, w] : null; // as the Tasks panel: a date, YYYY-MM-DD
    default: return null;
  }
}

/** The tab the shown space has selected, if it isn't this one: where the user is when this tab isn't the one in front. */
export function shownElsewhere(spaces, own) {
  const shown = (spaces ?? []).find((s) => s.active)?.tabs.find((t) => t.active);
  return shown && shown.id !== own ? shown.id : null;
}

/** The tab the user came from, as an id. `spaces` is Herdr's `spaces()`, `own` this tab's id, `saved` the one remembered last time.
 *  In order: the tab the shown space has selected, if it isn't this one (read at once when the tab opens); else the one remembered,
 *  if it still exists; else the tab just before this one, else any other. null: nothing to go back to. */
export function cameFrom(spaces, own, saved) {
  const tabs = (spaces ?? []).flatMap((s) => s.tabs.map((t) => ({ ...t, space: s })));
  const elsewhere = shownElsewhere(spaces, own);
  if (elsewhere) return elsewhere;
  if (saved && tabs.some((t) => t.id === saved)) return saved;
  const me = tabs.find((t) => t.id === own);
  const others = tabs.filter((t) => t.id !== own && (!me || t.space.id === me.space.id));
  return (others.filter((t) => me && t.index < me.index).pop() ?? others[0])?.id ?? null;
}

/** The "Session: X" button: its words, and whether the session is still there. An ended session says so, in words. */
export function sessionButton(spaces, id) {
  if (!id) return { alive: false, label: "No session to go back to", ended: "There is no session to go back to: this tab was opened with nothing before it." };
  const t = (spaces ?? []).flatMap((s) => s.tabs.map((x) => ({ ...x, space: s }))).find((x) => x.id === id);
  if (!t) return { alive: false, label: "Session ended", ended: "The session you came from has ended, so there is nothing to go back to. Pick another tab." };
  return { alive: true, label: `Session: ${t.named ? t.name : t.space.name}`, id };
}

// --- a plan by its parts ---------------------------------------------------------------------------------

const sigOf = (text) => { let h = 5381; for (let i = 0; i < text.length; i++) h = (Math.imul(h, 33) ^ text.charCodeAt(i)) >>> 0; return `${text.length}.${h}`; };

/** `task-session plan --json`'s {plan, before} by its parts, each {name, body, key, sig, asBefore}; null: it isn't written in parts. */
export function planForm({ plan, before }) {
  const { inParts } = globalThis.planRules;
  const form = inParts(plan);
  if (!form) return null;
  const was = (before && inParts(before)?.parts) || [];
  const old = new Set(was.map((p) => JSON.stringify(p)));
  const seen = new Map();
  return { ...form, parts: form.parts.map(([name, body]) => {
    seen.set(name, (seen.get(name) ?? 0) + 1);
    const asBefore = old.has(JSON.stringify([name, body]));
    const prior = asBefore ? undefined : was.filter(([n]) => n === name)[seen.get(name) - 1]?.[1]; // a part that changed: its old words
    return { name, body, key: seen.get(name) > 1 ? `${name} #${seen.get(name)}` : name, sig: sigOf(body), asBefore, ...(prior === undefined ? {} : { was: prior }) };
  }) };
}

/** A part's mark. An OK was for the words as they were: a changed part loses it. A Change or an Ask stays, with what was typed. */
export const markOf = (state, part) => { const m = state?.parts[part.key]; return m && (m.sig === part.sig || m.mark !== "OK") ? m.mark : undefined; };
export const chosenOf = (state, [question, options]) => Math.max(0, options.indexOf(state?.picks[question]));
export const planReply = (form, state, words, whole) => globalThis.planRules.planReply(form, (i) => { const m = markOf(state, form.parts[i]); return m && m !== "OK" ? words(i) : ""; }, // "Change" and "Ask": marks of before
  (i) => (form.choices[i][1].includes(state?.picks[form.choices[i][0]]) ? chosenOf(state, form.choices[i]) : undefined), whole); // nothing: not picked


// The addresses in a card's words, to be pressed where they stand. The phone page's rule (core/page.js): data from a session, so https only,
// no name before an @, and what shows is where it goes. The Mac also opens plain http on itself, a session's dev server, and a file of its own that only shows something: never a program,
// nothing from Downloads, nothing private. The dot or bracket after one is the sentence's, not the address's.
const ADDRESS = /((?:https?:\/\/|file:\/\/\/)[^\s<>"`|“”«»]+)/i;
const SHOWN_ONLY = /\.(html?|pdf|png|jpe?g|gif|webp|md|txt)$/i;

/** A card's text as lines to draw (core/plan.js). */
export const cardLines = (text) => globalThis.planRules.cardLines(text);

const LOCAL_HOST = /^(?:(?:[^.]+\.)*localhost|127\.0\.0\.1|\[::1\])$/;

/** The address as it may be opened and shown, or null. */
export function openable(found) {
  let url = null, path = "";
  try { url = new URL(found); path = decodeURIComponent(url.pathname); } catch { return null; }
  if (url.username || url.password) return null;
  // plain http only for this Mac: a dev server
  if (url.protocol === "https:" || url.protocol === "http:" && LOCAL_HOST.test(url.hostname)) return url.href === `${found}/` ? found : url.href;
  if (url.protocol !== "file:" || url.host || url.search || !SHOWN_ONLY.test(path)) return null;
  if (/\/\/|[\x00-\x1f\x7f]/.test(path)) return null; // written to look like another path
  return /[^/]\/private\/|\/downloads\//i.test(path) ? null : url.href; // a private folder under any other; /private/tmp is macOS's own
}

function trimmed(found) {
  while (".,;:!?'’‘…*~]}".includes(found.at(-1)) || (found.endsWith(")") && found.split("(").length < found.split(")").length)) found = found.slice(0, -1);
  return found;
}

export function addresses(...texts) {
  const out = new Set();
  for (const text of texts) {
    String(text ?? "").split(ADDRESS).forEach((bit, i) => {
      const to = i % 2 && openable(trimmed(bit));
      if (to) out.add(to);
    });
  }
  return [...out];
}

/** The addresses in these texts, as `has`: looked for at a press, since a draw has little time. */
export function pressable(...texts) {
  let all = null;
  return { has: (to) => (all ??= new Set(addresses(...texts))).has(to) };
}

// Every mark of Markdown is escaped, so a card's words stay words: no link with other words over it, no heading, nothing fetched.
const literal = (words) => words.replace(/[!-/:-@[-`{-~]/g, "\\$&");
const linked = (words) => words.split(ADDRESS).map((bit, i) => {
  if (!(i % 2)) return literal(bit);
  const found = trimmed(bit), to = openable(found);
  return to ? `<${to}>${literal(bit.slice(found.length))}` : literal(bit);
}).join("");

const blanks = (s) => [...s].map((c) => `&#${c.charCodeAt(0)};`).join(""); // at a line's start: written so, they stay and are copied as blanks

/** A message's line in pieces (`viewRules.namesIn`) as Markdown in which only the names can be pressed, at `NAMED_AT` + the piece's place. */
export const NAMED_AT = "https://name.invalid/";
export const namedLine = (pieces, from = 0) => pieces.map(([words, to], i) => (to ? `[${literal(words)}](${NAMED_AT}${from + i})` : literal(words))).join("").replace(/^[ \t]+/, blanks);

/** One line of a card as Markdown that shows **bold**, `code` and the addresses that can be pressed, and everything else as it was typed. */
export function marked(line) {
  return shownText(line).split(/(`[^`\n]+`|\*\*(?=\S)(?:[^*]|\*(?!\*))+?(?<=\S)\*\*)/).map((bit, i) => {
    if (!(i % 2)) return linked(bit);
    if (bit.startsWith("*")) return `**${linked(bit.slice(2, -2))}**`;
    return ADDRESS.test(bit) ? linked(bit.slice(1, -1)) : bit;
  }).join("");
}

// What a lookup found is words from web pages: nothing in it is a heading, bold or a link with other words over it, and only a whole https address can be pressed.
export const webOnly = (found) => (/^https:\/\//i.test(found) ? openable(found) : null);
const madeWord = (word) => word.split(ADDRESS).map((bit, i) => {
  if (!(i % 2)) return literal(bit);
  const found = trimmed(bit), to = webOnly(found);
  return to ? `<${to}>${literal(bit.slice(found.length))}` : literal(bit);
}).join("");
const madeLine = (line) => {
  const kept = line.replace(/\t/g, "    ").replace(/^ +| {2,}/g, (s) => "\u00a0".repeat(s.length)); // Markdown would close them up
  return kept.includes("://") ? kept.split(" ").map((w) => (w.includes("://") ? madeWord(w) : literal(w))).join(" ") : literal(kept); // the search for addresses is slow in Herdr
};
const made = new Map(); // kept from draw to draw: the longest would take a good part of what Herdr lets one take
/** All of it as one Markdown text, so the longest is one thing to draw; each line stays a line. */
export function madeWords(text) {
  if (!made.has(text)) {
    if (made.size > 50) made.clear();
    made.set(text, String(text).replace(/^\s*\n|\s+$/g, "").split(/\n\s*\n/).map((part) => part.split("\n").map(madeLine).join("\\\n")).join("\n\n"));
  }
  return made.get(text);
}

const RICH = /\*\*|`|(https?|file):\/\//;
const richLines = new Map(); // kept from draw to draw, as `made` is
function richLine(line) {
  if (!richLines.has(line)) {
    if (richLines.size > 2000) richLines.clear();
    richLines.set(line, marked(line));
  }
  return richLines.get(line);
}

export const LINES = 60; // of a card, the lines in which bold, addresses and names are looked for: Herdr breaks off a draw that takes too long, and the tab would stay empty
export const ESCAPED = 300; // and the lines after these are one block of code, which needs no escaping

/** Lines ([{mark, text}], {gap: true} for an empty one) as one Markdown text, so that a selection runs over all of them; each line stays a line.
 *  `rich`: **bold**, `code` and addresses are read. `piecesOf`: a line's names that can be pressed (`viewRules.namesIn`); `pieces` is all of them.
 *  Of a `rich` text both are for its first `LINES` lines; the rest stays as typed, from `ESCAPED` on as a block of code. `bold`: where the bold words stand in it. */
export function linesMarkdown(lines, rich, piecesOf) {
  const pieces = [], early = rich ? LINES : ESCAPED, late = lines.slice(early, ESCAPED); // the late ones together: line by line takes too long
  let markdown = "", gap = false;
  for (const l of lines.slice(0, early)) {
    if (l.gap) { gap = !!markdown; continue; }
    let words;
    if (rich && RICH.test(l.text)) words = richLine(l.text);
    else {
      const got = piecesOf?.(l.text) ?? [[l.text, null]];
      words = namedLine(got, pieces.length);
      pieces.push(...got);
    }
    markdown += (markdown ? (gap ? "\n\n" : "\\\n") : "") + (l.mark ? `${literal(l.mark)} ` : "") + words;
    gap = false;
  }
  const bold = rich ? boldRanges(markdown) : [];
  if (late[0]?.gap) gap = !!late.shift();
  const typed = (some) => some.map((l) => (l.gap ? "" : `${l.mark ? `${l.mark} ` : ""}${l.text}`)).join("\n"), rest = typed(late);
  if (rest) markdown += (gap ? "\n\n" : "\\\n") + literal(rest).replace(/^[ \t]+/gm, blanks).replace(/\n+/g, (s) => (s.length > 1 ? "\n\n" : "\\\n"));
  if (lines.length > ESCAPED) markdown += `\n\n${fenced(typed(lines.slice(ESCAPED)))}`;
  return { markdown, pieces, bold };
}

/** A block shown as code, with more backticks round it than it has in it. */
export function fenced(text) {
  const marks = "`".repeat(Math.max(3, ...(text.match(/`+/g) ?? []).map((m) => m.length + 1)));
  return `${marks}\n${text}\n${marks}`;
}

/** Where the bold words stand in what `marked` returned, as [start, end]: a star of the card's own is escaped there, so none is taken. */
export const boldRanges = (markdown) => [...markdown.matchAll(/(?<!\\)\*\*(.*?[^\\])\*\*/g)].map((m) => [m.index + 2, m.index + 2 + m[1].length]);

/** A card's lines that a session of ours wrote, for `addresses`. Not the answers of the person outside: a link in those is never one to tap. */
export const ourBullets = (c) => (c.item?.ask === "heard" ? [] : c.bullets);

/** A plan's text as the tab shows it: a picture is only its link, so nothing is fetched by opening a card, and a note's link is its words. */
export const shownText = (text) => String(text).replace(/!\[/g, "[").replace(/\[\[(?:[^\]|]*\|)?([^\]]*)\]\]/g, "$1");

// Code (left as it is), a link, what is left of a link of an odd shape, a link's address on a line of its own, a bare file:// address.
const IN_PLAN = /^[ \t]*(```+|~~~+)[^]*?(?:^[ \t]*\1[^\n]*$|(?![^]))|`[^`\n]+`|\[([^[\]\n]*)\]\(\s*<?([^\s()<>]+(?:\([^\s()<>]*\)[^\s()<>]*)*)>?(?:\s+"[^"\n]*")?\s*\)|\]\(|^ {0,3}\[[^\]\n]+\]:|(?<!<)file:\/\/\/[^\s<>"`|“”«»]+/gm;

/** A plan's text as Markdown in which each link shows where it goes, as on the phone, and `open`: the addresses that may be pressed. One that
 *  still stands behind other words is not among them. */
export function planText(words) {
  const text = shownText(words).replace(IN_PLAN, (all, _fence, name, to) => {
    if (to !== undefined) return `${name} (${openable(to) ? `<${to}>` : to})`;
    if (all === "](") return "] (";
    if (all.endsWith("]:")) return all.replace("[", "\\[");
    if (!/^file:/i.test(all)) return all;
    const found = trimmed(all);
    return openable(found) ? `<${found}>${all.slice(found.length)}` : all;
  });
  let open; // asked for on a press only: a long page has hundreds of texts, and a draw has a time limit
  return { text, get open() { return (open ??= new Set(addresses(text.replace(/\]\(\s*\S*|\]:\s*\S*/g, " ")))); } };
}

// --- the user's real tasks. `data.board` is `task-session board`, the command the Tasks panel reads. ---------------
// What a task has (its attributes) and what each can be come from the board's own facets and tasks, not from a list here.

/** The first view of Tasks: every task not done, grouped by state, in rank order. */
export const PLAIN = { filters: [], by: "state", sort: "rank" };


const STATE_WORDS = { ...globalThis.viewRules.TASK_STATES, done: "Done" };
const cap = (v) => (typeof v === "string" && v ? v[0].toUpperCase() + v.slice(1) : String(v));
const stateName = (k) => STATE_WORDS[k] ?? cap(k);
/** Attributes that are numbers or dates are filtered as "N or less" / "by DATE": every other one as "is". */
const LESS = new Set(["minutes", "due", "deadline"]);
/** Plain fields of a board task that are attributes too (the column it is in becomes `state`). */
const FIELDS = ["state", "priority", "minutes", "due", "deadline", "agent"];
const AGENT = /^agent(-|$)/; // the labels that let an agent have a task
const agentName = (v) => (v === "agent" ? "any" : v === "none" ? "none" : v.replace(/^agent-/, ""));

/** Every task on the board, flat, with the column it sits in as `state`. Columns in the board's own order. */
const byBoard = new WeakMap(); // a board is read once a minute and drawn many times: what is worked out from it is kept with it
const kept = (board, name, make) => {
  if (!board || typeof board !== "object") return make();
  const m = byBoard.get(board) ?? {};
  byBoard.set(board, m);
  return (m[name] ??= make());
};

export function boardTasks(board) {
  return kept(board, "tasks", () => boardTasksOf(board));
}
const boardTasksOf = (board) => {
  const projects = new Set((board?.facets?.projects ?? []).map((p) => p.value)); // outside the backlog the board gives a project's label among the topics
  return Object.entries(board?.columns ?? {}).flatMap(([state, list]) => (list ?? []).map((t) => {
    const topics = t.topics ?? [], note = t.project ?? topics.find((x) => projects.has(x)) ?? null; // its project note's label
    const project = t.under !== undefined ? t.under : note; // Hermes says which project a task is in; an older one doesn't
    const its = (x) => x === note || (x === project && projects.has(x)); // a label with no note stays a label too
    return { ...t, state, project, agent: topics.find((x) => AGENT.test(x)) ?? null, topics: topics.filter((x) => !its(x) && x !== state && !AGENT.test(x)) };
  }));
};

/** The attributes: [{key, label, many, less, values: [{value, label}]}]. A facet (`areas`, `topics`…) is one attribute, named by its
 *  singular; the task's field is that name, or the facet's own name when the task keeps a list (`topics`). Values: the facet's, plus
 *  any a task has that the facet lacks. `state`, `priority`, `minutes`, `due`: the values the tasks have, in order. */
export function attributes(board) {
  return kept(board, "attributes", () => attributesOf(board));
}
function attributesOf(board) {
  const tasks = boardTasks(board);
  const out = [];
  for (const [facet, list] of Object.entries(board?.facets ?? {})) {
    const key = facet.replace(/s$/, "");
    const many = tasks.some((t) => Array.isArray(t[facet]) && t[key] === undefined);
    const field = many ? facet : key;
    const values = list.filter((o) => !AGENT.test(o)).map((o) => (typeof o === "string" ? { value: o, label: cap(o) } : { value: o.value, label: o.label }));
    const have = new Set(values.map((o) => o.value));
    for (const t of tasks) for (const v of [].concat(t[field] ?? [])) if (!have.has(v)) { have.add(v); values.push({ value: v, label: key === "project" ? labelName(v) : cap(v) }); }
    out.push({ key, field, many, less: LESS.has(key), values });
  }
  for (const key of FIELDS) {
    if (out.some((a) => a.key === key)) continue;
    const seen = [...new Set(tasks.map((t) => t[key]).filter((v) => v !== null && v !== undefined))];
    seen.sort((a, b) => (typeof a === "number" ? a - b : String(a).localeCompare(String(b))));
    out.push({ key, field: key, many: false, less: LESS.has(key), values: seen.map((v) => ({ value: v, label: key === "state" ? stateName(v) : key === "agent" ? agentName(v) : String(v) })) });
  }
  // `state` first, in the board's column order
  const state = out.find((a) => a.key === "state");
  const known = Object.keys(STATE_WORDS), columns = Object.keys(board?.columns ?? {}); // what is being done first, the backlog and done last
  state.values = [...known.filter((k) => columns.includes(k)), ...columns.filter((k) => !known.includes(k))].map((v) => ({ value: v, label: stateName(v) }));
  return [state, ...out.filter((a) => a !== state)];
}

const valuesOf = (a, t) => [].concat(t[a.field] ?? []);
const hasValue = (a, t, v) => (v === ANY ? valuesOf(a, t).some((x) => x !== null) : a.less ? valuesOf(a, t).some((x) => x !== null && x <= v) : valuesOf(a, t).some((x) => String(x) === String(v)));

/** An attribute's name on screen. A Todoist label is `topic` in the commands and saved mixes, and "label" here: a topic is what the Topics word lists. */
export const attributeLabel = (key) => (key === "topic" ? "label" : key);
export const valueLabel = (a, v) => (a.less ? (a.key === "minutes" ? `${v} min or less` : `by ${v}`) : a.values.find((o) => String(o.value) === String(v))?.label ?? String(v));

/** A filter of a view that no field of a task answers by itself, as a test of a task: due "today" or "week", which move, and where it stands.
 *  null: an ordinary one. The rules are core/view.js's. */
const { DUE, STATUS, FINISHED, backWords, isDue, isLate, lateWords, stateTail, taskWords, waitGroups } = globalThis.viewRules;
const STANDS = { doing: "works", waiting: "blocked", todo: "planned", backlog: "idea", done: "done" };
/** Where a task stands, in a view's words. `asleep`: put off, so it doesn't need the user. */
export const taskStatus = (t, asleep = false) => (!asleep && (t.state === "todo" || t.state === "doing") && (t.step || t.request) ? "needs" : STANDS[t.state] ?? "planned");
function viewFilter(k, v, data, today) {
  if (k !== "status" && !(k === "due" && v in DUE)) return null;
  const off = new Set((data.cards?.snoozed ?? []).map((x) => x.id)), now = Date.now();
  const asleep = (t) => (t.asleep ?? 0) > now || off.has(`t:${t.id}`);
  return k === "status" ? (t) => taskStatus(t, asleep(t)) === v : (t) => isDue({ due: t.due, deadline: t.deadline, asleep: asleep(t), status: taskStatus(t) }, today, v);
}

/** "every task", or the filters in words. */
export const filterWords = (board, view) => {
  const attrs = attributes(board);
  return view.filters.length ? view.filters.map(([k, v]) => { if (k === "status") return STATUS[v] ?? v; if (k === "due" && v in DUE) return `due ${DUE[v]}`; const a = attrs.find((x) => x.key === k); const n = attributeLabel(k); return v === ANY ? `with any ${n}` : a ? `${n} ${a.less ? valueLabel(a, v) : `is ${valueLabel(a, v)}`}` : `${n} ${v}`; }).join(", ") : "every task";
};

/** What a click on each column sorts by. A title is no attribute: nothing else is done with it. */
export const COLUMN_SORT = { who: "agent", title: "title", project: "project", what: "state", when: "due", deadline: "deadline" };

const rankOf = (t) => (typeof t.n === "number" ? t.n : 1e9);
const lessDue = (due, today) => {
  if (!due) return "";
  const days = Math.round((Date.parse(today) - Date.parse(due)) / 86400000);
  return days > 0 ? `${days}d late` : days === 0 ? "today" : due.slice(5);
};
export const localToday = (d = new Date()) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;

const memo = new WeakMap();

/** The task lines in groups, for one view: [{name, rows}]. A task an agent has (its `ref` is the Todoist id) is one line, the agent's, so
 *  it shows once; the agent's tasks that aren't in Todoist follow, in a group of their own, and only when nothing but "any agent" is filtered.
 *  Done tasks show only when a filter picks that state. Rank is the board's own order. Cached per board and view. */
export function taskGroups(data, view = PLAIN, today = localToday()) {
  const hit = memo.get(data) ?? new Map();
  memo.set(data, hit);
  const key = JSON.stringify([view, today]);
  if (hit.has(key)) return hit.get(key);
  const attrs = attributes(data.board);
  const by = attrs.find((a) => a.key === view.by);
  const queue = new Map((data.queue ?? []).filter((t) => t.attrs?.ref).map((t) => [t.attrs.ref, t]));
  const wantsDone = view.filters.some(([k, v]) => k === "state" && v === "done");
  const names = new Map(attrs.find((a) => a.key === "project")?.values.map((o) => [o.value, o.label]) ?? []);
  const tests = view.filters.map(([k, v]) => { const a = attrs.find((x) => x.key === k); return viewFilter(k, v, data, today) ?? ((t) => !a || hasValue(a, t, v)); });
  const mine = boardTasks(data.board).filter((t) => (wantsDone || t.state !== "done") && tests.every((fits) => fits(t)));
  const sort = view.sort === "title" ? { field: "title", less: true } : attrs.find((a) => a.key === view.sort);
  const sortValue = sort?.key === "state" ? (t) => sort.values.findIndex((o) => o.value === t.state) // as the groups go
    : view.sort === "title" ? (t) => norm(t.title) : (t) => valuesOf(sort, t)[0] ?? null;
  const cmp = (a, b) => {
    if (sort) {
      const x = sortValue(a), y = sortValue(b);
      if (x !== y) return x === null ? 1 : y === null ? -1 : typeof x === "number" ? x - y : sort.less ? (x < y ? -1 : 1) : String(x).localeCompare(String(y)); // dates and titles sort as they are: localeCompare is slow in Herdr
    }
    return rankOf(a) - rankOf(b);
  };
  mine.sort(cmp);
  const places = new Map(), days = new Map(); // each project and date is worked out once: a long list is close to what Herdr lets a draw take
  const once = (m, k, make) => { if (!m.has(k)) m.set(k, make(k)); return m.get(k); };
  const line = (t) => {
    const g = queue.get(t.id), tick = tickOf(data, t.id), at = once(places, t.project, (p) => place(data, p));
    const base = { ...at, area: norm(t.area) === "inbox" ? "" : at.area || norm(t.area), project: names.get(t.project) ?? at.project, ref: t.id, state: t.state, deadline: once(days, t.deadline, (d) => lessDue(d, today)) };
    if (g) return { ...queueLine(data, g), ...base, when: lessDue(t.due, today) };
    return { id: `b:${t.id}`, dot: t.state === "doing" ? "green" : t.state === "waiting" ? "yellow" : "grey", mark: null, who: "", title: t.title, ...base,
      what: tick && t.state !== "done" ? TICK_SHORT[tick] : stateName(t.state), when: once(days, t.due, (d) => lessDue(d, today)), needs: false, closes: t.id };
  };
  const groups = new Map();
  for (const t of mine) {
    const v = by ? (valuesOf(by, t)[0] ?? null) : "";
    const name = !by ? "" : v === null ? `no ${attributeLabel(by.key)}` : by.key === "state" ? stateName(v) : valueLabel(by, v);
    const order = by ? (by.values.findIndex((o) => String(o.value) === String(v)) + 1 || 9999) : 0;
    const g = groups.get(name) ?? { name, order: v === null ? 99999 : order, rows: [] };
    g.rows.push(line(t));
    groups.set(name, g);
  }
  const out = [...groups.values()].sort((a, b) => a.order - b.order);
  const onBoard = new Set(boardTasks(data.board).map((t) => t.id));
  const loose = view.filters.some(([k, v]) => k !== "agent" || v !== ANY) ? [] : (data.queue ?? []).filter((t) => !onBoard.has(t.attrs?.ref)).map((t) => queueLine(data, t));
  if (loose.length) out.push({ name: LIST === "Todoist" ? "Agents' tasks not in Todoist" : "Agents' tasks", order: 100000, rows: loose });
  const named = out.map(({ name, rows }) => ({ name, rows }));
  hit.set(key, named);
  return named;
}

// --- All tasks: the place and time line, and what a narrowed list leaves out. ---

const NARROW = { context: "place", minutes: "time" }; // the filters on place and time, and what a task then lacks
export const filterOf = (view, key) => view.filters.find(([k]) => k === key)?.[1];
export const DUE_GROUP = "Due, whatever fits";

export const unplacedWords = (view, n) => {
  const lacks = Object.keys(NARROW).filter((k) => filterOf(view, k) !== undefined).map((k) => NARROW[k]).join(" or ");
  return `${n} task${n === 1 ? " has" : "s have"} no ${lacks}, so ${n === 1 ? "it isn't" : "they aren't"} listed.`;
};

/** What All tasks draws: {groups: [{name, n, rows}], more, unplaced}. The groups are `taskGroups`'s, so a view has the tasks it
 *  always had. The list shows fifty lines and "N more", and the open one; every group keeps its name and number. A list narrowed by place or time also shows, in a group of its own, what is
 *  due and doesn't fit (due by today, or a deadline by tomorrow), and counts the rest that have no place or time to fit by.
 *  `keep(line)`: Whose and what was just closed. */
export function taskList(data, view = PLAIN, { keep = () => true, open = new Map(), pick = null, today = localToday() } = {}) {
  const read = (v) => (data.board ? taskGroups(data, v, today) : [{ name: "", rows: lines(data, "tasks") }])
    .map((g) => ({ name: g.name, rows: g.rows.filter(keep) })).filter((g) => g.rows.length);
  let groups = read(view), unplaced = 0;
  const narrowed = Object.keys(NARROW).filter((k) => filterOf(view, k) !== undefined);
  if (narrowed.length && data.board) {
    const fit = new Set(groups.flatMap((g) => g.rows.map((r) => r.id)));
    const tasks = new Map(boardTasks(data.board).map((t) => [t.id, t]));
    const next = day(today, 1), due = [];
    for (const r of read({ ...view, filters: view.filters.filter(([k]) => !NARROW[k]) }).flatMap((g) => g.rows)) {
      const t = tasks.get(r.ref);
      if (fit.has(r.id) || !t || t.state === "done") continue;
      if ((t.due && t.due <= today) || (t.deadline && t.deadline <= next)) due.push(r);
      else if (narrowed.some((k) => t[k] === null || t[k] === undefined)) unplaced++;
    }
    if (due.length) groups = [{ name: DUE_GROUP, rows: due }, ...groups];
  }
  const most = open.get("all") ?? TASKS_SHOWN;
  let room = most, hidden = 0;
  const out = groups.map(({ name, rows }) => {
    const shown = rows.filter((r, i) => i < room || r.id === pick);
    room = Math.max(0, room - rows.length);
    hidden += rows.length - shown.length;
    return { name, n: rows.length, rows: shown };
  });
  return { groups: out, unplaced, more: hidden ? { more: "all", words: `${hidden} more`, to: most + OPEN_STEP } : null };
}

/** A task closed here whose tick isn't in Todoist: "waiting", or "unsure" (it may have arrived). null: nothing to say. */
export const tickOf = (data, ref) => { const s = (data.status?.ticks ?? []).find((x) => x.ref === ref)?.state; return s === "sending" ? "waiting" : s ?? null; };
const TICK_SHORT = { waiting: "closed, tick waits", unsure: "ticked? unsure" };
const TICK_WORDS = { waiting: "You closed this one. Its tick waits, and goes to Todoist when it can be reached.",
  unsure: "You closed this one, but it can't be told if its tick reached Todoist. If it is still open there, press Done." };

/** Is there something only `gi look` settles, with no worker to do it: a line waiting to go to Todoist, or an agent's task ticked there? */
export function wantsLook(data) {
  if (!data?.status || data.status.task) return false;
  const all = boardTasks(data.board), open = new Set(all.filter((t) => t.state !== "done").map((t) => t.id));
  const ticked = new Set(all.filter((t) => t.state === "done" && !open.has(t.id)).map((t) => t.id));
  return data.status.unsent > 0 || (data.queue ?? []).some((t) => ticked.has(t.attrs?.ref));
}

const day = (today, n) => new Date(Date.parse(today) + n * 86400000).toISOString().slice(0, 10);
const pick1 = (values, label = String) => values.map((value) => ({ value, label: label(value) }));

/** What `task-session set` takes for one attribute of a task, as buttons; null where it can't be changed here. */
function choicesFor(a, t, data, today) {
  switch (a.key) {
    case "priority": return pick1(["1", "2", "3", "4"]);
    case "minutes": return pick1(["10", "30", "60", "240"]);
    case "context": return pick1(["home", "errands", "phone", "computer", "driving", "online"]);
    case "area": return t.step ? null : pick1(["home", "work", "personal", "family", "financial"], cap);
    case "project": return [...a.values.filter((o) => (data.board.facets?.projects ?? []).some((p) => p.value === o.value)), { value: "none", label: "none" }];
    case "due": return t.recurring || t.state === "backlog" ? null
      : [["today", day(today, 0)], ["tomorrow", day(today, 1)], ["in a week", day(today, 7)], ["none", "none"]].map(([label, value]) => ({ label, value }));
    case "topic": return (data.board.facets?.topics ?? []).filter((v) => !NOT_TOPIC.test(v)).map((v) => (t.topics.includes(v) ? { value: `no:${v}`, label: `✕ ${v}` } : { value: v, label: v }));
    case "agent": return data.status?.agents ? pick1(["agent", ...data.status.agents.map((x) => `agent-${x.name}`), "none"], agentName) : null;
    default: return null; // the state has its own buttons
  }
}
/** As in task-session (a test compares them): labels that say where a task came from or its state. */
export const NOT_TOPIC = /^(?:(agent|via|filed)(-.*)?|gmail|calendar|capture|question|health|needs-triage|backlog|moved-to-backlog|dropped|doing|waiting|pin|important)$/i;

/** What a task has and what each can be made, for its card. `may`: may it be changed now. */
function attrsOf(data, t, today, may) {
  return attributes(data.board).map((a) => {
    const vs = valuesOf(a, t).filter((v) => v !== null);
    const choices = may ? choicesFor(a, t, data, today) : null;
    return { name: a.key, choices: choices?.length ? choices : null, date: a.key === "due" && !!choices, now: vs.map(String), value: vs.length ? vs.map((v) => (a.less ? String(v) : valueLabel(a, v))).join(", ") : "none" };
  });
}

/** Done, and what to do with one task of Todoist's: the picked card of a board task (`b:ID`, or the agent's own `t:` card when an agent has it). */
export function boardCard(data, pick, today = localToday(), now = Date.now()) {
  const id = pick.slice(2);
  const t = boardTasks(data.board).find((x) => x.id === id);
  if (!t) return null;
  if (t.request && t.state !== "done") return requestCard(data, pick, t.id, t.title, t.request, t.project ? labelName(t.project) : "", t.buttons);
  const open = t.state !== "done", tick = open ? tickOf(data, t.id) : null;
  const attrs = attrsOf(data, t, today, open && !tick);
  const text = (t.description ?? "").split("\n").filter((l) => !/^\s*(Continue:|obsidian:\/\/|Left off:)/.test(l)).join("\n").trim();
  const answers = tick && open && tick !== "waiting" ? [{ id: "done", label: "Done", action: "done" }] : []; // its words say when to press it
  const until = (data.cards?.snoozed ?? []).find((x) => x.id === `t:${t.id}`)?.until, end = until && new Date(until);
  return {
    pick, tool: "task-session", board: true, done: !open, number: null, task: t.id, closes: t.id, tick: TICK_WORDS[tick] ?? "", key: null, item: null, sender: { name: LIST, round: false },
    title: t.title, text: clip(text, 600), kind: stateName(t.state), project: attributes(data.board).find((a) => a.key === "project")?.values.find((o) => o.value === t.project)?.label ?? t.project ?? "",
    when: [t.due && `due ${t.due}`, t.deadline && `deadline ${t.deadline}`, end && `put off until ${localToday(end)} ${end.toTimeString().slice(0, 5)}`].filter(Boolean).join(" · "), report: "", proof: null, bullets: [], due: "", plan: "", answers,
    words: null, standard: [], rows: taskOf(open && !tick ? t.buttons : null), stop: false, closeTask: false, ...saidOnTask(data, t.id, now), attrs, taskCard: open && !tick,
  };
}

// --- Messages. `data.said` is {mine, agents, failed}: `task-session messages` (the user and the Claude sessions) and
// `gi messages` (the queue), each null when it wasn't read. They say what became of each message; nothing here works that out.

export const SAID_SHOWN = 50; // a page: Herdr stops a draw that takes too long
/** Which messages: with people, or between agents only (never mixed in, never counted); and from or to one name, or "" for anyone. */
export const TALK = { agents: false, who: "", page: 0 };

/** Both lists as one, newest first. `id` is the line's; `message` the one the commands take. */
function everySaid(data) {
  const from = (list, letter, tool) => (list ?? []).map((m) => ({ ...m, id: `m:${letter}:${m.id}`, message: m.id, tool, time: Date.parse(m.at) }));
  return kept(data.said, "all", () => [...from(data.said?.mine?.messages, "s", "task-session"), ...from(data.said?.agents, "g", "gi")].sort((a, b) => b.time - a.time));
}
const nameOf = (data, who) => (who.kind === "person" && who.name === data.said?.mine?.me ? "you" : who.name);
const ofTalk = (data, talk) => everySaid(data).filter((m) => (m.from.kind !== "person" && m.to.kind !== "person") === talk.agents);
const saidWords = (m) => globalThis.viewRules.saidWord(m) || m.kind;
const oneLine = (text) => clip(String(text ?? "").slice(0, 400).replace(/\*\*/g, "").replace(/\s+/g, " ").trim(), 200);

/** The messages of one view. Only picked out here: `messageLine` words the ones a page shows, as hundreds would be too slow to draw. */
export function messagesOf(data, talk = TALK, whose = ALL) {
  const shown = new Map(); // project -> is it in this "whose"
  const inWhose = (p) => { if (!shown.has(p)) shown.set(p, visible(place(data, p), whose)); return shown.get(p); };
  const justAsked = (m) => !!globalThis.viewRules.boxUnder(m); // what you asked in the box shows until you opened it, whatever Filter has
  return ofTalk(data, talk).filter((m) => (!talk.who || m.from.name === talk.who || m.to.name === talk.who) && (inWhose(m.project) || justAsked(m)));
}
export function messageLine(data, m, now = Date.now()) {
  const under = globalThis.viewRules.boxUnder(m); // then the reply stands under the line, not in it
  return { id: m.id, mark: m.from.kind, who: `${nameOf(data, m.from)} → ${nameOf(data, m.to)}`,
    title: oneLine(m.began ? (under ? m.began : `${clip(m.began, 80)} — ${m.newest}`) : m.about ? `${clip(m.text, 200)} — ${m.about}` : m.text), ...place(data, m.project), what: saidWords(m), when: ago(m.at, now), needs: m.state === "ended",
    ...(m.fresh && { fresh: true }), ...(under && { under, talk: m.talk, said: m.text }) };
}

/** Where a message that was written on a plan, a topic or a project opens: {name, key, pick}, the topic (null: the project's page), its project and the plan's card
 *  while that is open. null: it has a page of its own, as one has whose topic is gone, or that its project doesn't show any more. */
export function askedOn(data, glance, id) {
  const m = id?.startsWith("m:s:") ? everySaid(data).find((x) => x.id === id) : null, at = m && globalThis.viewRules.askedAt(m);
  if (!at) return null;
  const t = at.topic && topicOf(glance, at.topic), p = at.project !== null && (glance?.projects ?? []).find((p) => (p.project ?? "") === at.project); // "": on no project
  if (t) return { name: t.name, ...(at.talk && { talk: at.talk }), key: t.project ?? "", pick: at.card ? `c:q:${at.card}` : null, title: m.text };
  const row = p?.quick?.find((x) => x.id === m.message);
  return row ? { name: null, talk: row.talk ?? row.id, key: p.project ?? "", pick: null, title: m.text } : null;
}

/** {rest, quiet}: the lines that show, and the user's answers that nothing came back to, which fold into one line. */
export function quietApart(data, rows) {
  const quiet = new Set(rows.filter((m) => m.from.kind === "person" && nameOf(data, m.from) === "you" && globalThis.viewRules.quietAnswer(m)));
  return { rest: rows.filter((m) => !quiet.has(m)), quiet: [...quiet] };
}

/** Everyone who said or was told something in this view, by name. The user is in all of the first one, so isn't a choice. */
export const talkers = (data, talk) => [...new Set(ofTalk(data, talk).flatMap((m) => [m.from, m.to]).filter((w) => nameOf(data, w) !== "you").map((w) => w.name))].sort();

/** One page of lines, and its words ("51–100 of 230"; "" when they all fit). */
export function pageOf(rows, page) {
  const last = Math.max(0, Math.ceil(rows.length / SAID_SHOWN) - 1), at = Math.min(page, last), from = at * SAID_SHOWN;
  return { rows: rows.slice(from, from + SAID_SHOWN), words: last ? `${from + 1}–${Math.min(rows.length, from + SAID_SHOWN)} of ${rows.length}` : "", newer: at > 0 ? at - 1 : null, older: at < last ? at + 1 : null };
}

const SAID_LISTS = { mine: "what you and your sessions said", agents: "what was said in the agents' queue" };
/** What to say when a list of messages wasn't read; null when both were. */
export function saidFailed(data) {
  const f = Object.entries(data.said?.failed ?? {});
  return f.length ? `Couldn't read ${f.map(([k, why]) => `${SAID_LISTS[k]} (${clip(plain(why, false).split("\n")[0], 90)})`).join(" or ")}. ${f.length < 2 ? "Showing the rest only." : ""}`.trim() : null;
}

/** What was said before about the same question, task or (with neither) in the same session, oldest first, each with what came back. */
function earlier(data, { key, task, session, talk, tool = "task-session", pick }, now) {
  const all = everySaid(data);
  const at = pick ? all.findIndex((m) => m.id === pick) : -1;
  const same = all.slice(pick && at < 0 ? all.length : at + 1).filter((m) => m.tool === tool &&
    ((talk && m.talk === talk) || (key && m.key === key) || (task && m.task === task) || (!key && !task && session && !m.key && !m.task && m.session?.id === session.id)));
  const texts = new Set(all.filter((m) => m.from.kind !== "person").map((m) => m.text)); // an answer that is a message of its own shows once
  return same.reverse().flatMap((m) => [{ id: m.id, talk: m.kind === "discuss" || m.kind === "reply", who: nameOf(data, m.from), kind: saidWords(m), text: m.about ? `${m.about}\n${m.text}` : m.text, when: ago(m.at, now) },
    ...(m.came && !texts.has(m.came.text) ? [{ id: `${m.id}-came`, talk: true, who: nameOf(data, m.to), kind: "answer", text: m.came.text, when: ago(m.came.at, now) }] : [])]);
}

/** What was said on a task: as on any card if today's card of it has the talk, else from the messages, where the last thing said is a talk. */
function saidOnTask(data, task, now) {
  const thread = (data.cards?.items ?? []).find((i) => i.task === task && i.id === `t:${task}`)?.thread;
  if (thread?.length) return saidOn(thread, now);
  const rows = earlier(data, { task }, now), at = rows.findLastIndex((r) => r.who === "you");
  if (at < 0 || !rows.slice(at).every((r) => r.talk)) return { before: rows };
  return { said: rows.slice(at).map((r) => ({ ...r, who: r.who === "you" ? "You" : "Reply" })), waits: at === rows.length - 1 ? `${cap(rows[at].kind)}.` : "", before: rows.slice(0, at) };
}

/** One message: where it went, whether it arrived, which session has it and if that is still open, and what came back. */
function messageCard(data, pick, now) {
  const m = everySaid(data).find((x) => x.id === pick) ?? finished(data).find((x) => x.id === pick);
  if (!m) return null;
  const report = m.kind === "report" && (m.result || m.left);
  const inQueue = m.tool === "gi" && (data.queue ?? []).some((t) => t.id === m.task);
  const rows = rowsOf(m.buttons), asks = m.kind === "report" && m.tool === "task-session" && m.asks;
  return {
    pick, tool: m.tool, number: null, task: m.task ?? null, key: m.key ?? null, ref: null, item: null, message: m.message, ...(asks && { asked: onThing("result", m.message) }), session: m.session ?? null,
    chat: m.from.kind === "person" || report || m.about || m.text !== oneLine(m.text) ? { mine: m.from.kind === "person", who: m.from.kind === "person" ? "You" : nameOf(data, m.from), text: m.text, when: ago(m.at, now) } : null,
    sender: { name: `${nameOf(data, m.from)} → ${nameOf(data, m.to)}`, round: round(m.from) }, title: (report && m.result) || m.about || oneLine(m.text), text: report || m.about || m.text !== oneLine(m.text) ? m.text : "",
    kind: m.kind, project: place(data, m.project).project, when: ago(m.at, now), stamp: stampOf(m.at), report: "", proof: null, due: "", plan: "",
    bullets: [report && m.left && `Left: ${m.left}`, m.says, m.session && `Session${m.session.title ? ` “${clip(m.session.title, 80)}”` : ""}: ${m.session.alive ? "still open" : "ended"}`].filter(Boolean),
    came: m.came ? { text: m.came.text, when: ago(m.came.at, now) } : null, ...rows,
    standard: [...rows.standard, ...(inQueue ? [{ id: "task", label: "Show its task", action: "show-task" }] : [])],
    stop: false, closeTask: false, ...(m.thread?.length && { ...saidOn(m.thread, now), ...(m.waits && { waits: m.waits }) }), before: earlier(data, { ...m, pick }, now),
  };
}

// --- Projects. `data` is `task-session projects-at-a-glance --json`: {projects, loose, stands, tasks_as_of}. It says where
// every topic stands, puts them in order and says how a session can be gone to; here it is only laid out. ---

// by a topic's `list`: red only for the user, green only for what runs, yellow for what is with the desk
const STAND_DOT = { needs: "red", stopped: "yellow", works: "green", blocked: "grey", planned: "ring", idea: "ring", done: "ring", signed: "ring" };
const NONE = "No project";
const SESSION_WORDS = { works: "working", waits: "waits for you", idle: "idle", paused: "paused", ended: "ended" };
const doneOf = (p) => `${p.done} of ${p.topics.length} done`;
const stepsOf = (t) => (t.steps.length && t.state !== "done" ? `${t.steps.filter((s) => s.done).length} of ${t.steps.length} steps` : "");
/** A topic's row on its project's page: under its name what it says of its time, else its own line; on the right the day, then its steps. */
function timedRow(t, state) {
  const time = globalThis.viewRules.timeWords(t.begins ? null : t.time, state, Date.now());
  return { line: state === "done" ? "" : deskWords(t) || time.sub || t.line, news: globalThis.viewRules.lastNews(t), side: [time.side, stepsOf(t), t.page?.new && `${t.page.new} new`].filter(Boolean).join(" · "), ...(time.long && { long: true }) };
}
/** Of a topic that is with the desk, what the desk is to do; "" of any other. */
export const deskWords = (t) => (t.list === "stopped" && t.act ? cap(t.act) : "");
/** The topics that are the user's or the desk's (`list`) with no card that says so, of the projects shown. */
export const stalled = (glance, shows) => projectsShown(glance, shows).flatMap((p) => p.topics.filter(globalThis.viewRules.noCard)
  .map((x) => ({ ...x, line: deskWords(x) || x.line, news: globalThis.viewRules.lastNews(x), project: p.project })));
/** A project's key, "" for the topics without one. */
const keyOf = (p) => p.project ?? "";
export const projectsShown = (data, shows = () => true) => (data?.projects ?? []).filter((p) => shows(p.project));
export const topicOf = (data, name) => {
  for (const p of data?.projects ?? []) { const t = p.topics.find((x) => x.name === name); if (t) return { ...t, project: p.project }; }
  return null;
};

/** The topic a card is on: the one it names, or the one that has it (a question about a task names none). By that a page leaves the topic out. */
export const topicWith = (data, item, { task, message } = {}) => {
  const all = (data?.projects ?? []).flatMap((p) => p.topics), on = (t) => [t.page?.came, t.page?.answers].some((l) => l?.some((x) => x.id === message));
  const has = (item && all.find((t) => t.cards.some((c) => c.id === item.id))) ?? (task && all.find((t) => t.for === task || t.made?.includes(task))) ?? (message && all.find(on));
  return topicOf(data, item?.topic ?? has?.name);
};

// --- the left side and what a project has. `glance` is the same answer; `glance.lines` are `core/one_view.py`'s: a line for each
// project, and for what has no project by its area, with the cards on it that need the person. ---

export const STATES = ["needs", "stopped", "works", "planned", "blocked", "idea", "tasks", "nothing", "done"]; // as `core/one_view.py` orders them
export const STATE_SHOWN = 6, STATE_CUT = 5; // more than six of a state: five and "N more"
export const STAND_DOTS = { ...STAND_DOT, tasks: "grey" };
const LINE_WORDS = { tasks: "Only tasks", nothing: "Nothing open" }; // the states no topic has
/** A line's key: a project's label, "area:home" for what has no project, "" for the topics without one. */
export const lineKey = (l) => l.project ?? (l.area ? `area:${l.area}` : "");

/** The key of the line each thing that needs the person stands on: a card of today's as the line says, one of `gi`'s own questions by its
 *  project, else by its task's. */
function needKeys(data, glance) {
  const out = new Map();
  for (const l of glance?.lines ?? []) for (const id of l.ids ?? []) out.set(`c:${id}`, lineKey(l));
  const rows = new Map((data.cards?.projects ?? []).map((p) => [p.id, p.label || p.name]));
  const items = new Map((data.cards?.items ?? []).map((i) => [`c:${i.id}`, i]));
  const tasks = new Map((data.board ? boardTasks(data.board) : []).map((t) => [t.id, t]));
  const queue = new Map((data.queue ?? []).map((t) => [t.id, t]));
  const ofTask = (t) => t?.project ?? (t?.area ? `area:${norm(t.area)}` : "");
  return (line) => {
    if (line.on !== undefined) return line.on; // a stopped session: its own label says
    if (out.has(line.id)) return out.get(line.id);
    const i = items.get(line.id);
    if (i) return rows.get(i.project) || i.under || ofTask(tasks.get(i.task));
    const q = (data.questions ?? []).find((x) => `q:${x.id}` === line.id);
    if (!q) return "";
    if (q.project) { const at = place(data, q.project); const p = (data.cards?.projects ?? []).find((x) => x.id === at.projectId); return p ? p.label || p.name : q.project; }
    return ofTask(tasks.get(queue.get(q.task)?.attrs?.ref));
  };
}

/** What needs the person, by the key of its line. The same cards the number on Projects counts: `needs`, this "whose", less the hidden. */
export function needsByLine(data, glance, { whose = ALL, gone = () => false, now = Date.now() } = {}) {
  const key = needKeys(data, glance);
  const out = new Map();
  for (const l of needs(data, now)) {
    if (!visible(l, whose) || gone(l)) continue;
    const k = key(l);
    if (!out.has(k)) out.set(k, []);
    out.get(k).push(l.asks && !l.when && l.at ? { ...l, when: ago(l.at, now) } : l);
  }
  for (const list of out.values()) list.sort((a, b) => (b.kind === "plan") - (a.kind === "plan") || sinceAt(a) - sinceAt(b) || 0);
  return out;
}

/** The left side: {states: [{state, name, n, rows, more}], areas: rows, lines: {key: row}}. A row is {key, name, dot, line, side, back, n, state}; `back`: of one whose topics all wait, when the first is back.
 *  `shows(line)`: is this project in the Filter? A line with something that needs the person shows whatever it says, as it passed it. */
export function leftSide(data, glance, { whose = ALL, gone, open = new Map(), pick = null, now = Date.now() } = {}) {
  const found = needsByLine(data, glance, { whose, gone, now });
  const lines = [...(glance?.lines ?? [])];
  for (const [key, list] of found) {
    if (lines.some((l) => lineKey(l) === key)) continue;
    const area = key.startsWith("area:") ? key.slice(5) : null, project = area || !key ? null : key;
    lines.push({ project, area, name: area ? cap(area) : project ? list[0].project || project : "No project", rest: "tasks", first: "", side: "" });
  }
  const asked = new Map((glance?.projects ?? []).map((p) => [p.project, p]));
  const rows = lines.map((l) => {
    const key = lineKey(l), mine = found.get(key) ?? [];
    const state = mine.length ? "needs" : l.rest;
    const at = l.project ? place(data, l.project) : { area: l.area ?? "", projectId: "" };
    const replied = !!asked.get(l.project)?.new;
    const back = state === "blocked" ? backWords((glance.projects ?? []).find((p) => p.project === l.project)?.topics ?? []) : "";
    return { key, name: l.name, state, back: back && lineWords(back, { replied }), dot: STAND_DOTS[state] ?? "ring", line: mine.length ? mine[0].title : state === "done" || state === "tasks" || state === "nothing" ? "" : l.first, side: lineWords(l.side, { replied }), buttons: l.buttons, decisions: l.decisions, n: mine.length, byArea: !l.project, shown: mine.length > 0 || visible(at, whose) };
  }).filter((r) => r.shown);
  const words = { ...glance?.stands, ...LINE_WORDS };
  const states = STATES.map((state) => {
    const all = rows.filter((r) => !r.byArea && r.state === state);
    const whole = all.length <= STATE_SHOWN || open.has(`st:${state}`);
    const shown = whole ? all : all.filter((r, i) => i < STATE_CUT || r.key === pick);
    return { state, name: words[state] ?? state, n: all.length, rows: shown, more: all.length <= STATE_SHOWN ? "" : whole ? "Show fewer" : `${all.length - shown.length} more` };
  }).filter((g) => g.n);
  return { states, areas: rows.filter((r) => r.byArea), rows: Object.fromEntries(rows.map((r) => [r.key, r])) };
}

// --- a project's decisions, as `task-session decided PROJECT --json` gives them (core/decided.py). This only reads. ---

export const DEC = "dec:"; // the Decisions page where a topic's name stands (`Topics.open`): then the project's key
export const FOUND_MOST = 40; // lines a search shows: more would stop a draw

/** Where Obsidian has the note. Made from the note's name, never from an address that stands in the text (`openable` refuses those). */
export const obsidianUrl = (got) => `obsidian://open?vault=${encodeURIComponent(got.vault)}&file=${encodeURIComponent(got.note)}`;

export const wasWords = (x) => [x.src, x.was && `(was: ${x.was})`].filter(Boolean).join(" ");
export const tableMarkdown = ({ head, rows }) => {
  const wide = Math.max(head.length, ...rows.map((r) => r.length), 1), row = (cells) => `| ${Array.from({ length: wide }, (_, i) => cells[i] ?? "").join(" | ")} |`;
  return [row(head), row(Array(wide).fill("---")), ...rows.map(row)].join("\n");
};

/** The lines that have these words, under their subject, at most `FOUND_MOST`: {groups: [{name, items}], more}. A table keeps its names
 *  and the rows that have them; a smaller heading isn't a line. */
export function decisionsFound(got, words) {
  const sought = words.trim().toLowerCase(), has = (x) => shownText(x).toLowerCase().includes(sought);
  const groups = [];
  let shown = 0, more = 0;
  for (const s of got.subjects) {
    const items = [];
    for (const item of s.items) {
      if (item.smaller !== undefined) continue;
      const lines = item.rows ? item.rows.filter((r) => has(r.join(" "))) : has(item.text ?? `${item.words} ${wasWords(item)}`) ? [item] : [];
      const take = lines.slice(0, FOUND_MOST - shown);
      shown += take.length;
      more += lines.length - take.length;
      if (take.length) items.push(item.rows ? { head: item.head, rows: take } : item);
    }
    if (items.length) groups.push({ name: s.name, items });
  }
  return { groups, more };
}

/** Where these words stand in a line's Markdown, as [start, end], for `highlight_range`. */
export function foundRanges(markdown, words) {
  const sought = words.trim().toLowerCase(), low = markdown.toLowerCase(), out = [];
  for (let at = sought ? low.indexOf(sought) : -1; at >= 0; at = low.indexOf(sought, at + sought.length)) out.push([at, at + sought.length]);
  return out;
}

/** Answers nobody took, on top of what needs you; not counted. */
export const looseAnswers = (glance, shows = () => true, now = Date.now()) =>
  (glance?.loose ?? []).filter((q) => shows(q.project)).map((q) => ({ key: q.key, title: cap(q.key.split(":").pop().replaceAll("-", " ")), when: ago(q.at, now), project: q.project }));

export const TASKS_SHOWN = 50;
/** A line's open tasks in rank order: {now, back} (the backlog apart), each as a line that opens its card. `skip`: the ids already above. */
export function tasksOn(data, key, { skip = new Set(), gone = () => false, today = localToday() } = {}) {
  if (!data.board) return { now: [], back: [] };
  const area = key.startsWith("area:") ? key.slice(5) : key ? null : "";
  const queue = new Map((data.queue ?? []).filter((t) => t.attrs?.ref).map((t) => [t.attrs.ref, t]));
  const mine = boardTasks(data.board).filter((t) => t.state !== "done" && !skip.has(t.id)
    && (area === null ? t.project === key : !t.project && norm(t.area) === area)).sort((a, b) => rankOf(a) - rankOf(b));
  const rows = mine.map((t) => {
    const g = queue.get(t.id);
    const due = lessDue(t.due, today), deadline = lessDue(t.deadline, today);
    return { state: t.state, row: { id: g ? `t:${g.id}` : `b:${t.id}`, dot: t.state === "doing" ? "green" : t.state === "waiting" ? "yellow" : "grey", title: t.title,
      right: [due && `due ${due}`, deadline && `deadline ${deadline}`, t.state !== "todo" && stateName(t.state)].filter(Boolean).join(" · "), late: due.endsWith("late") || deadline.endsWith("late"), ref: t.id, closes: g ? `gi:${g.id}` : t.id } };
  }).filter((x) => !gone(x.row));
  return { now: rows.filter((x) => x.state !== "backlog"), back: rows.filter((x) => x.state === "backlog") };
}

/** A project's open tasks, less those under "Needs you", as one line. */
export const projectTasks = (key, { now, back }, open, pick) => taskFold(`tasks:${key}`, "Tasks", now.length, firstOf(`tasks:${key}`, now, open, pick), back, open, pick);

/** The topics these cards (by their lines) are about, by name. */
export const topicsOf = (data, lines) => new Set((data.cards?.items ?? []).filter((i) => i.topic && lines.has(`c:${i.id}`)).map((i) => i.topic));

/** The picked project's topics by where they stand; null when it has none of its own here. */
export function projectView(data, key, shows = () => true) {
  const p = projectsShown(data, shows).find((x) => keyOf(x) === key);
  if (!p) return null;
  const open = data.open ?? Object.keys(data.stands);
  const of = (group) => p.topics.filter((t) => globalThis.viewRules.listed(t) === group);
  // the rows are made when they are drawn: most groups are folded, and one can have a hundred topics
  const groups = Object.entries(data.stands).map(([state, word]) => ({
    state, name: word, n: of(state).length, open: open.includes(state), tail: stateTail(state, of(state)), waits: state === "blocked" ? () => waitRows(p.topics) : null,
    made: null,
    get rows() { return (this.made ??= of(state).map((t, n) => ({ name: t.name, cards: t.cards.map((c) => `c:${c.id}`), title: t.title, ...timedRow(t, t.state), dot: STAND_DOT[state], nr: state === "planned" && p.queue ? n + 1 : 0,
      live: sessionRows(t.sessions, []).live.map((e) => ({ ...e, state: e.brief })) }))); },
  })).filter((g) => g.n);
  return { key: keyOf(p), name: p.project ?? NONE, count: p.topics.length ? doneOf(p) : "", cards: p.cards, sessions: sessionRows(p.sessions, []),
    loners: (p.loners ?? []).map((x) => ({ id: x.id, name: x.title, button: x.button ?? null, args: x.args ?? null, note: x.note ?? "" })), groups: groups.filter((g) => g.state !== "done"), done: groups.find((g) => g.state === "done") ?? null };
}

/** The topics that wait, in their groups: [{name, rows: {topic name: {line, side}}}]: why, for what, and the day it is back. */
const waitRows = (topics) => waitGroups(topics).map(({ name, rows }) => ({ name, rows: new Map(rows.map(({ topic: t, words, day }) =>
  [t.name, { line: [...words, stepsOf(t), t.page?.new && `${t.page.new} new`].filter(Boolean).join(" · "), side: day }])) }));

/** Sessions as rows: {live, earlier}; each has its words and either a button (`args` for `task-session`) or a note in its place. */
function sessionRows(sessions, steps) {
  const step = (e) => { const s = e.step === null || e.step === undefined ? null : steps.find((x) => x.n === e.step); return s ? `“${s.name}”` : ""; };
  const now = (e) => e.live ?? e.state; // what Herdr said when the glance was read, over the record
  const row = (e) => {
    const state = now(e), word = SESSION_WORDS[state] ?? state;
    const { long, cache } = globalThis.viewRules.sessionTimes({ state, since: state === e.state ? e.since : null, cache: e.cache }, Date.now());
    const first = long ? `${word}, ${long}` : word, says = [first, step(e) && `on ${step(e)}`, e.role && e.role !== e.name && `(${e.role})`].filter(Boolean).join(" ");
    return { id: e.id, name: e.name, on: state === "works" || state === "waits", ...(state === "waits" && { asks: true }), ...(e.private && { private: true }), ...(long && { timed: true }),
      brief: [first, cache].filter(Boolean).join(" · "),
      words: [says, cache].filter(Boolean).join(" · "), ...(cache && { says, cache }),
      button: e.button ?? null, args: e.args ?? null, note: e.note ?? "" };
  };
  const live = (e) => ["works", "waits", "idle"].includes(now(e));
  return { live: sessions.filter(live).map(row), earlier: sessions.filter((e) => !live(e)).map(row) };
}

const SESSION_STATES = { waits: "you", works: "runs", idle: "waits" }; // what an open window does -> whose turn it is, where the record says no more
/** The heading a session stands under in the list of them all: whose turn it is, in the words of every page; two kinds that only wait have their own. */
const sessionGroup = (x) => (x.turn !== "waits" ? x.turn : !x.topic ? "own" : x.kept.startsWith("Finished") ? "finished" : "waits");
const SESSION_GROUPS = [["you"], ["desk"], ["runs"], ["own", "Yours, on no topic"], ["waits"], ["done"], ["finished", "Finished, kept until live"]];

/** Every open session once: {groups: [{is, name, rows}], waits}. Two readings, joined by window: the glance's `running` (the record, its names
 *  covered) and `live` (`liveAgents`), whose state wins. A row's words and button are those of its project's page. One the record
 *  hasn't read yet is "a session with no name yet" (another make of agent, which it never has, keeps Herdr's name), gone to by its window. In each group the longest first; where the two differ, since when isn't known. */
export function sessionList(glance, live) {
  const on = new Map(); // session id -> its entry on a project's page
  for (const p of glance?.projects ?? []) {
    for (const entry of p.sessions ?? []) if (!on.has(entry.id)) on.set(entry.id, { entry, project: p.project ?? "" });
    for (const t of p.topics) for (const entry of t.sessions) if (!on.get(entry.id)?.topic) on.set(entry.id, { entry, project: p.project ?? "", topic: t.title || t.name, steps: t.steps });
  }
  const open = new Map((live ?? []).map((t) => [t.address, t])), used = new Set(), all = new Map();
  for (const r of glance?.running ?? []) {
    const here = r.at.map((a) => open.get(a)?.state).filter(Boolean); // it can be open in two windows
    if (r.at.length && live && !here.length) continue; // its window has closed since the glance was read
    for (const a of r.at) used.add(a);
    const states = Object.keys(SESSION_STATES), found = on.get(r.id);
    const state = states.find((s) => here.includes(s)) ?? (states.includes(r.state) ? r.state : "idle");
    const entry = found?.entry ?? r, began = state === r.state ? r.since : null; // where its window has since done something else, since when isn't known
    const row = sessionRows([{ ...entry, state, live: undefined, since: began, private: r.private }], found?.steps ?? []).live[0];
    const same = found?.entry.state === state; // else its window did something since: that is newer than why it was still there
    all.set(r.id, { ...row, state, turn: (same && found.entry.turn) || SESSION_STATES[state], kept: (same && found.entry.kept) || "", ...(found && { onPage: true }), project: found?.project ?? r.project, topic: found?.topic, since: began ? began * 1000 : null });
  }
  for (const t of open.values()) if (!used.has(t.address)) all.set(t.address, { id: t.address, at: t.address, window: true, name: t.name,
    state: t.state, turn: SESSION_STATES[t.state], kept: "", on: t.state !== "idle", words: SESSION_WORDS[t.state], button: "Go to session", project: "", since: null });
  const rows = [...all.values()].sort((a, b) => (a.since ?? Infinity) - (b.since ?? Infinity) || a.name.localeCompare(b.name));
  return { groups: SESSION_GROUPS.map(([is, name]) => ({ is, name: name ?? globalThis.viewRules.TURNS[is], rows: rows.filter((x) => sessionGroup(x) === is) })).filter((g) => g.rows.length),
    waits: rows.filter((x) => x.turn === "you").length };
}

const leftWords = (left) => (left && !/^\W*(nothing|none)( is)?( left)?\W*$/i.test(left) ? `Left: ${left}` : "");

export const SESSIONPAGE = "session:"; // a session where a topic's name stands (`Topics.open`): then its id

/** A session's page: who has to act by why it is still there (`why_kept` in core/topics.py), its buttons as its line has them, its topic, what is
 *  open there and what it last reported. null: it is on no page any more. */
export function sessionView(glance, id, now = Date.now()) {
  let found = null;
  for (const p of glance?.projects ?? []) {
    for (const t of p.topics) { const e = t.sessions.find((x) => x.id === id); if (e) found ??= { e, p, t }; }
  }
  for (const p of glance?.projects ?? []) { const e = p.sessions?.find((x) => x.id === id); if (e) found ??= { e, p, t: null }; }
  if (!found) return null;
  const { e, p, t } = found, rules = globalThis.viewRules;
  const row = sessionRows([e], t?.steps ?? []), line = row.live[0] ?? row.earlier[0];
  const step = t?.steps.find((s) => s.n === e.step)?.name;
  const at = glance.running?.find((r) => r.id === id)?.since;
  const since = !at ? "" : e.turn === "runs" ? ago(new Date(at * 1000).toISOString(), now).replace(/ ago$/, "") : stampOf(new Date(at * 1000).toISOString());
  const why = e.turn === "runs" && step ? step : e.kept && e.kept[0].toLowerCase() + e.kept.slice(1);
  const said = t?.page?.came.find((x) => x.id === e.said);
  return { ...line, key: keyOf(p), project: p.project ?? NONE, top: rules.strip({ turn: e.turn, act: "", line: why }, since),
    topic: t && { name: t.name, title: t.title, turn: rules.strip(t)?.head ?? "" },
    next: (t?.steps ?? []).filter((s) => !s.done).map((s) => s.name),
    report: said ? { text: said.text, left: leftWords(said.left), when: stampOf(said.at) } : null };
}

/** What the record says of whose turn a card is, or null: one that stands under Needs you is the user's; a task that is done, and a
 *  report that leaves nothing, is done. */
export function cardTop(data, c) {
  const rules = globalThis.viewRules, top = (turn, line = "") => rules.strip({ turn, act: "", line }, c.stamp || "");
  if (needs(data).some((l) => l.id === c.pick)) return top("you");
  const m = c.pick.startsWith("m:") && (everySaid(data).find((x) => x.id === c.pick) ?? finished(data).find((x) => x.id === c.pick));
  if (c.done || m?.kind === "report" && !leftWords(m.left)) return top("done");
  return null;
}

export const PAGE_SHOWN = 10; // answers, or things that came out: the newest, and "N more"

/** Topics with something new since the user looked, and projects where a quick question got its reply (`name` null), the newest first, less what is open. */
export function newsList(data, shows = () => true, open = null, page = null) {
  return projectsShown(data, shows).flatMap((p) => [...(p.new && (open || keyOf(p) !== page) ? [{ name: null, title: p.project, project: "What you asked there", key: keyOf(p), n: p.new, at: p.new_at ?? "", dot: "ring" }] : []),
    ...p.topics.filter((t) => t.page?.new && t.name !== open)
      .map((t) => ({ name: t.name, title: t.title, project: p.project ?? NONE, key: keyOf(p), n: t.page.new, at: t.page.new_at ?? "", dot: STAND_DOT[globalThis.viewRules.listed(t)] }))])
    .sort((a, b) => Date.parse(b.at) - Date.parse(a.at) || 0);
}

/** What a topic's button runs, by its id in `core/buttons.py`; `days`: of Put off. One that goes to a session brings its own. */
export function topicCommand(t, b, now, days) {
  const topic = (...more) => ["topic", ...more.slice(0, -1), "--", more.at(-1), t.name];
  switch (b.id) {
    case "start": case "start-here": case "hand-off": case "done": case "reopen": case "unblock": case "room": return topic(b.id);
    case "first": return topic("order");
    case "room-now": return topic("--now", "room");
    case "room-off": return topic("--off", "room");
    case "start-off": return topic("--off", "start");
    case "off": return ["topic", "--until", localToday(new Date(now + days * 86400000)), "--", "blocked", t.name, "Put off"];
    case "ok": return topic("ok");
    case "ok-off": return topic("--off", "ok");
    case "show-plan": return planCard(t.project, t.title, t.wait.note, t.name);
    default: return b.args ?? null;
  }
}

/** The buttons in sight of a topic, each with what it runs. */
export const topicButtons = (t, now = Date.now()) => (t.buttons?.show ?? []).map((b) => ({ ...b, args: topicCommand(t, b, now) }));

/** The weekday, month and day of a time in ms. */
export const dayWords = (ms) => `${"Sun Mon Tue Wed Thu Fri Sat".split(" ")[new Date(ms).getDay()]}, ${monthDay(new Date(ms))}`;

/** What the user wrote and what came back, as a page draws it. `again`: the command that sends the same words once more. */
function talkRow(x, when) {
  const rules = globalThis.viewRules, talk = x.talk ?? x.of ?? x.id;
  return { id: x.id, talk, ...(x.read && { read: x.read }), ...(x.about && { on: { card: x.card, words: clip(x.about, 60) } }), text: x.text, when: when(x.at), reply: x.reply, replied: when(x.reply_at),
    words: rules.sayWords(x), again: x.state === "none" ? ["topic", "--", "more", talk, x.text] : null, ...(rules.toRead([x]) && { failed: true }), needs: rules.needsWords(x),
    ...(x.did && { did: x.did }), newestDid: rules.didWords(x), ...(x.nothing && { nothing: x.nothing }), send: x.send ? ["topic", "--", "desk", talk] : null };
}

/** The topics the user made on this project's page and hasn't opened yet. */
export const newTopics = (data, key) => ((data?.projects ?? []).find((p) => keyOf(p) === key)?.topics ?? []).filter((t) => t.page?.unopened).map((t) => ({ name: t.name, words: globalThis.viewRules.newTopic(t.title) }));

/** The rows of a page as talks, the one written in last first. `since`: when the user last looked at that page. */
function talksFrom(rows, since, now) {
  const rules = globalThis.viewRules, when = (at) => (at ? ago(at, now) : "");
  const row = (x) => ({ ...talkRow(x, when), fresh: rules.unread(x, since) });
  return rules.talks(rows).map(({ id, rows: raw, last }) => {
    let all, head; // worded only when drawn or opened: a list of hundreds would be too slow to draw
    const newest = () => (head ??= talkRow(raw[raw.length - 1], when));
    return { id, last,
      get title() { return oneLine(raw[0].text); },
      get on() { return raw[0].about ? `On “${clip(raw[0].about, 60)}”` : ""; },
      line: raw[0].on, // the line of the decisions it was asked on
      get newest() { const x = newest(); return oneLine(x.newestDid || x.needs || x.reply || x.words || x.text); },
      get when() { return when(last); },
      get fresh() { return raw.some((r) => rules.unread(r, since)); },
      get rows() { return (all ??= raw.map(row)); } };
  });
}

/** The talks of one project's page (`key`: its label). `was`: as in `topicView`. */
export function talksOn(data, key, now = Date.now(), was) {
  const p = (data?.projects ?? []).find((p) => p.project === key);
  return talksFrom(p?.quick, was === undefined ? p?.since : was, now);
}

/** The talks in the foot of a page, the one written in last first: a topic's (`name`), or a project's with those of its topics, each under its
 *  topic's title (`under`). */
export function footTalks(data, key, name, now = Date.now(), was) {
  const p = (data?.projects ?? []).find((p) => (p.project ?? "") === (key ?? ""));
  const on = (t, under) => talksFrom(t.page?.talk, was === undefined ? t.page?.since : was, now).map((x) => Object.assign(x, { under }));
  if (name) return (p?.topics ?? []).filter((t) => t.name === name).flatMap((t) => on(t, ""));
  return [...talksOn(data, key, now, was).map((x) => Object.assign(x, { under: "" })), ...(p?.topics ?? []).flatMap((t) => on(t, t.title))]
    .sort((a, b) => (a.last < b.last ? 1 : a.last > b.last ? -1 : 0));
}

/** The talks begun on one thing (`thing` of a row, core/talks.py), wherever they stand, the one written in last first. */
export function thingTalks(data, kind, id, now = Date.now()) {
  const out = [];
  for (const p of data?.projects ?? []) for (const [rows, since] of [[p.quick, p.since], ...p.topics.map((t) => [t.page?.talk, t.page?.since])]) {
    const begun = new Set((rows ?? []).filter((x) => x.thing?.kind === kind && x.thing.id === id).map((x) => x.talk));
    if (begun.size) out.push(...talksFrom(rows.filter((x) => begun.has(x.talk)), since, now));
  }
  return out.sort((a, b) => (a.last < b.last ? 1 : a.last > b.last ? -1 : 0));
}

/** What was said back and forth on a card, as a talk's line (`talksFrom`), or null. `fresh`: the last word is a reply, and the user has said
 *  nothing since: the record doesn't say when a card was read. */
export function cardTalk(c) {
  const said = c?.said ?? [], all = [...(c?.before ?? []), ...said];
  if (!said.length) return null;
  const last = all[all.length - 1];
  return { id: c.pick, title: oneLine(all[0].text), newest: all.length > 1 ? oneLine(last.text) : "", when: last.when, fresh: last.who !== "You" };
}

export const askBox = (pick) => `ask:${pick}`; // the box to ask in on a task's card, which has no other
export const asksHere = (c) => !!c?.taskCard && [...(c.rows?.show ?? []), ...(c.rows?.more ?? [])].some((s) => s.action === "discuss");

export const ON = "on:"; // what is written on a thing goes by this, its kind and its id
export const onThing = (kind, id) => `${ON}${kind}:${id}`;

/** The command that sends what was written in the box of this name. `about`: what the screen says of a job. */
export function sayArgs(name, text, about) {
  if (name.startsWith(TALKPAGE)) return ["topic", "--", "more", name.slice(TALKPAGE.length), text];
  if (!name.startsWith(ON)) return ["topic", "--", "say", name, text];
  const [, kind, id] = name.match(/^on:([a-z]+):(.*)$/s);
  return ["topic", `--kind=${kind}`, ...(about ? [`--about=${about}`] : []), "--", "ask", id, text];
}

export const TALKPAGE = "talk:"; // a talk where a topic's name stands (`Topics.open`): then the id of its first line

/** One talk as its own page shows it, wherever it was written; null if it is gone. */
export function talkView(data, id, now = Date.now(), was) {
  for (const p of data?.projects ?? []) {
    const quick = talksOn(data, p.project, now, was).find((t) => t.id === id);
    const unfile = p.project && (p.quick ?? []).some((x) => x.box && (x.talk ?? x.id) === id); // found by its name in the words, maybe wrongly
    if (quick) return { ...quick, key: p.project, topic: null, read: p.read, make: ["topic", "--", "make", id], ...(unfile && { unfile: ["topic", "--", "unfile", id] }) };
    for (const t of p.topics) {
      const rows = (t.page?.talk ?? []).filter((x) => (x.talk ?? x.id) === id);
      if (!rows.length) continue;
      const when = (at) => (at ? ago(at, now) : ""), since = was === undefined ? t.page.since : was;
      const shown = rows.map((x) => ({ ...talkRow(x, when), fresh: globalThis.viewRules.unread(x, since) }));
      const last = shown[shown.length - 1], open = (t.cards ?? []).length > 0;
      if (last.needs && !last.did && !rows[rows.length - 1].desk && !open && !t.private && (t.do ?? []).includes("start")) last.start = ["topic", "--", "start", t.name];
      return { id, rows: shown, title: oneLine(shown[0].text), key: p.project, topic: { name: t.name, title: t.title }, read: t.page.read, make: null };
    }
  }
  return null;
}

/** One topic as the right side shows it; null if it is gone. `was`: when the user had looked before this opening, so that what is new stays
 *  marked while the page is open. `all`: which of "answers" and "came" are shown whole. */
export function topicView(data, name, now = Date.now(), { was, all = new Set() } = {}) {
  const t = topicOf(data, name);
  if (!t) return null;
  const page = t.page ?? { next: "", waits: "", answers: [], came: [], since: null };
  const when = (at) => (at ? ago(at, now) : "");
  const since = was === undefined ? page.since : was;
  const fresh = (at) => !!since && !!at && Date.parse(at) > Date.parse(since);
  const next = t.steps.find((s) => !s.done);
  const steps = globalThis.viewRules.stepRows(t);
  const allDone = t.steps.length > 0 && !next;
  const cut = (key, list) => {
    const kept = all.has(key) ? list : list.filter((x, i) => i >= list.length - PAGE_SHOWN || x.fresh || x.thread?.some((m) => m.fresh)); // nothing new is left out
    return { list: kept, more: list.length - kept.length };
  };
  const answers = page.answers.map((a) => ({ id: a.id, about: clip(a.about, 200), text: a.text, at: a.at, when: when(a.at), fresh: fresh(a.at) }));
  const came = [...(t.notes ?? []).map((n) => ({ id: `note-${n}`, text: `Note: ${n}`, note: n, when: "", fresh: false })),
    ...page.came.map((x) => ({ id: x.id, kind: x.kind, text: x.kind === "step" ? `✓ Step done: ${x.text}` : x.kind === "you" ? `You: ${x.text}` : x.kind === "reply" ? `Reply: ${x.text}` : x.text,
      left: leftWords(x.left), when: stampOf(x.at), fresh: x.kind !== "you" && fresh(x.at), put: !!x.put, thread: (x.thread ?? []).map((m) => ({ text: `${m.you ? "You" : "Reply"}: ${m.text}`, when: when(m.at), fresh: !m.you && fresh(m.at) })) }))];
  const asks = t.cards.map((x) => fresh(x.at));
  const open = t.sessions.some((e) => ["works", "waits", "idle"].includes(e.state));
  const talk = (page.talk ?? []).map((x, i, all) => ({ ...talkRow(x, when), fresh: globalThis.viewRules.unread(x, since),
    start: x.needs && !x.did && !x.desk && i === all.length - 1 && !open && !t.private ? ["topic", "--", "start", t.name] : null }));
  const over = globalThis.viewRules.doneOf(t); // of one that is done: what came out, and how to see it
  const runs = (list) => (list ?? []).map((b) => ({ ...b, ...(b.ask ? { ask: b.ask.map(([label, days]) => ({ id: `off-${days}`, label, args: topicCommand(t, b, now, Number(days)) })) } : { args: topicCommand(t, b, now) }) }));
  const news = [...answers, ...came, ...came.flatMap((x) => x.thread ?? []), ...talk].filter((x) => x.fresh).length + asks.filter(Boolean).length;
  const rules = globalThis.viewRules;
  const asked = t.turn === "you" && t.state === "needs" && t.cards.some((x) => !x.waits_for_reply); // its card says the question, right below
  const top = rules.strip({ ...t, line: asked ? "" : t.line, out: over.out }, t.since ? (t.turn === "runs" ? ago(new Date(t.since * 1000).toISOString(), now).replace(/ ago$/, "") : stampOf(new Date(t.since * 1000).toISOString())) : "");
  // what waits for this one: the same wait, read from the other side
  const holds = (data.projects ?? []).flatMap((p) => p.topics).filter((o) => o.name !== t.name && (o.waiting?.on === t.title || o.waiting?.on?.startsWith(`${t.title}, `))).map((o) => ({ name: o.name, title: o.title }));
  const waits = page.waits && !top?.head.includes(page.waits.replace(/^waits for /i, "")) && { mark: "", name: `Waits for: ${page.waits}`, side: "" };
  const ahead = [...steps.filter((s) => s.mark !== "✓").map((s) => ({ ...s })), ...(t.state === "done" ? [] : [waits].filter(Boolean))];
  // the written next line stands first, unless an open step or the strip says it already
  const written = allDone ? "All steps done." : page.next;
  if (t.state !== "done" && written && !top?.head.includes(written) && !ahead.some((s) => s.name && (s.name.includes(written) || written.includes(s.name)))) ahead.unshift({ mark: "", name: written, side: "" });
  const finished = came.filter((x) => x.kind === "step" || x.kind === "report").slice(-rules.DONE_SHOWN).reverse();
  // an answer nobody has taken: it was given at or after the time the thing has stood with the desk (or the user) since, and stays in sight
  const held = ["desk", "you"].includes(t.turn) && t.since ? answers.filter((a) => Date.parse(a.at) / 1000 >= Math.floor(t.since)) : [];
  return { held, top, holds, ahead, finished, reported: page.came.filter((x) => x.kind === "step").map((x) => x.text), time: t.time?.counted ? `${t.time.left}. ${t.time.counted}` : "",
    name: t.name, title: t.title, project: t.project ?? NONE, key: t.project ?? "", about: t.about, description: t.description ?? "", talk, state: over.status === "signed" ? `${data.stands.done}, signed off ${dayWords(t.signed * 1000)}` : data.stands[globalThis.viewRules.listed(t)], dot: STAND_DOT[globalThis.viewRules.listed(t)], line: over.out ?? t.line, see: over.see ? `See it: ${over.see}` : "", over: !!over.out,
    news, asked: asks.indexOf(true), looked: since ? when(since) : "", count: stepsOf(t), cards: t.cards, steps, tasks: (t.tasks ?? []).filter(Boolean), decided: globalThis.viewRules.decidedOf(t).map((x) => ({ ...x, when: when(x.at) })), answers: cut("answers", answers), came: cut("came", came),
    sessions: sessionRows(t.sessions, t.steps), close: t.close ?? null, show: runs(t.buttons?.show), more: runs(t.buttons?.more), say: t.buttons?.say ?? "" };
}

/** What names no topic, of one project (`key`: its label, "" for none): {answers, reports, older}. Answers of every age, the newest first. */
export function offTopic(data, key, now = Date.now()) {
  const answers = (data?.answers ?? []).filter((a) => !a.topic && (a.project ?? "") === key).reverse()
    .map((a) => ({ id: a.id, text: a.about ? `${clip(a.about, 200)} → ${a.text}` : a.text, when: a.at ? ago(a.at, now) : "" }));
  const found = data?.off?.[key] ?? { reports: [], total: 0 };
  return { answers, reports: [...found.reports].reverse().map((r) => ({ id: r.id, text: r.text, when: r.at ? ago(r.at, now) : "" })), older: found.total - found.reports.length };
}

/** A project's topics to put something in: those not done first. */
export function topicsFor(data, key) {
  const p = (data?.projects ?? []).find((x) => keyOf(x) === key);
  return [...(p?.topics ?? [])].sort((a, b) => (a.state === "done") - (b.state === "done")).map((t) => ({ name: t.name, title: t.title, done: t.state === "done" }));
}

/** An answer on no topic that nobody took, opened; null if it is gone. */
export function looseView(data, key, now = Date.now()) {
  const q = (data?.loose ?? []).find((x) => x.key === key);
  return q ? { title: cap(q.key.split(":").pop().replaceAll("-", " ")), project: q.project ?? NONE,
    lines: [`You answered “${clip(q.text, 60)}”, and no session has taken it.`, `The next session on ${q.project ?? "its project"} reads it and clears it.`, `${q.about} → ${q.text}`], when: ago(q.at, now) } : null;
}

/** How old the Todoist lines are when Hermes can't be reached; null when they are fresh. `tasks_as_of` is a time, or "never". */
export function todoistAge(data, now = Date.now()) {
  if (!data?.tasks_as_of) return null;
  if (data.tasks_as_of === "never") return `${listAway()} and was never read here, so its tasks are missing.`;
  return `${listAway()}: its tasks are the last ones read, ${ageWords(now - Date.parse(data.tasks_as_of))} old.`;
}

/** The dated words for "Wait", as the Tasks panel checks them. */
export const DATE = /^\d{4}-\d{2}-\d{2}$/;
export const WAIT_BAD = "type the date as YYYY-MM-DD";

// The add box posts a line to Hermes's capture route, as the Tasks panel does (it is worded the same: a test compares them).
export const SORTING = "Saved. Sorting, about 2 min.";
export const LATE = "Not sorted yet: still in the Inbox";
export const MAYBE = "May have been saved: check the Todoist Inbox before sending again.";
export const ADDED_SHOWN = 3;
export const GIVE_UP = 600000;
export const captureRequest = (text, base) => ({ url: `${base}/api/capture`, options: { method: "POST", headers: { "Content-Type": "application/json", "X-Dash": "1" }, body: JSON.stringify({ text }) } });
/** The same line for a list on this Mac itself: what `items` is given, and what became of it. Nothing sorts it, so it is done at once. */
export const ownAdd = (text, project) => ["add", "--in", "local", "--json", "--", text, ...(project ? [`project=${project}`] : [])];
export function ownOutcome(r) {
  try {
    const j = JSON.parse(r.stdout);
    if (j.outcome === "done") return { said: "✓ On your list", done: true };
    if (j.outcome === "unsure") return { said: "May have been saved: look at your tasks before adding it again.", bad: true, done: true };
    return { said: `Not saved: ${j.why ?? j.outcome}`, bad: true, done: true };
  } catch (e) { return { said: `Not saved: ${(r.stderr || r.stdout || "").trim()}`, bad: true, done: true }; }
}
export const captureCheck = (id, base) => `${base}/api/capture?id=${id}`;
/** What a post's answer means: saved (has an id), refused (400/403, with its words), or unsure (it may have landed). */
export const captureOutcome = (status, j) => (status >= 200 && status < 300 && j?.id ? { id: j.id, said: SORTING } : status === 400 || status === 403 ? { said: `Not saved: ${j?.error}`, bad: true, done: true } : { said: MAYBE, bad: true, done: true });

/** Seconds-level words for how old the last good list is. */
export function ageWords(ms) {
  const min = Math.floor(ms / 60000);
  return min < 1 ? "under a minute" : min < 60 ? `${min} min` : `${Math.floor(min / 60)} hr`;
}

/** A task list with no long text, small enough to keep between openings of the tab. */
export const lean = (board) => ({ ...board, columns: Object.fromEntries(Object.entries(board.columns).map(([k, l]) => [k, l.map(({ description, fields, folder, note, ...t }) => t)])) });

// --- bigger cards: what stands on one, without opening it. Which buttons a thing has is still `core/buttons.py`'s ---

export const READ = "Read it", CARD_MORE = "More";
export const CARDS_MOST = 20; // on one page; what comes after stays lines, as Herdr breaks off a long draw
export const CARD_WORDS = { narrow: 64, wide: 100 }; // letters that fit whole in a card's two rows, in the column and wider

/** Are these all the words, and do they fit? In doubt: no. */
export function wholeWords(text, most) {
  const s = String(text ?? "").replaceAll("**", "").trim();
  return !!s && s.length <= most && !/[\p{Cc}\p{Bidi_Control}\u200b\u2028\u2029\ufeff]/u.test(s) && !s.includes("](");
}

/** A card's buttons, from the thing's `buttons`: those in sight, less a box and what stands beside it, then "More" with what it unfolds, `under`. Where a press would
 *  be a yes to words that aren't in sight (`plan`, a small change, not `whole`): "Read it" and Put off only. */
export function cardButtons(buttons, { plan = false, whole = true } = {}) {
  const show = buttons?.show ?? [], inSight = show.filter((b, n) => !("box" in b) && !(n && "box" in show[n - 1]));
  const yes = inSight.some((b) => b.id === "approve" || (b.id === "answer" && /^approve/i.test(b.value)));
  if (plan || yes || !whole) return [{ id: "read", label: READ }, ...inSight.filter((b) => b.id === "off")];
  return [...inSight, ...(buttons?.more?.length ? [{ id: "more", label: CARD_MORE, under: buttons.more.filter((b) => !("box" in b)) }] : [])];
}

/** What a card's button is on the opened card: the same answer or button there, by what it runs. */
export function onOpened(c, b) {
  const action = b.id === "doing" ? "alone" : c.rows ? b.id : ACTIONS[b.id] ?? b.id; // on a task `off` is "Not on it"
  return [...(c.answers ?? []), ...(c.standard ?? []), ...(c.rows?.show ?? []), ...(c.rows?.more ?? [])]
    .find((a) => (a.action === "request" ? a.value === b.id : a.action === action && (b.id !== "answer" || a.value === b.value)));
}

const cardIndex = (data, glance) => {
  const secret = glance.projects.flatMap((p) => p.topics).filter((t) => t.private !== false);
  return {
    cards: new Map((data.cards?.items ?? []).map((i) => [i.id, i])), board: new Map(boardTasks(data.board).map((t) => [t.id, t])),
    questions: new Map((data.questions ?? []).map((q) => [q.id, q])), topics: new Set(secret.flatMap((t) => [t.id, t.name])), tasks: new Set(secret.flatMap((t) => [t.for, ...(t.made ?? []), ...(t.tasks ?? [])])), // ids and titles
  };
};
const fits = (buttons, most) => (buttons.show ?? []).filter((b) => b.id === "answer").map((b) => b.label).join("  ").length <= most;
/** What a question is about, when its words don't say it: the opened card says it over them. */
const aboutOf = (title, text) => (title && !String(text ?? "").includes(title) ? title : "");
const aTask = (buttons) => ({ show: (buttons?.show ?? []).map((b) => (NAMED[b.id] ? { ...b, label: NAMED[b.id] } : b)), more: buttons?.more ?? [] });

/** The line `pick` as a card: {buttons, key: what a press of it is busy under, closes, title: its words whole, or null, about}; null: it stays
 *  a line, as everything private does and what has no button. A question or plan that doesn't say it is ordinary is taken as private, and so
 *  is everything while the topics aren't read. */
export function cardThing(data, glance, pick, most) {
  if (!glance?.projects) return null;
  const at = perDraw("cards.index", () => cardIndex(data, glance)), id = pick.slice(2);
  const made = (buttons, more, how = {}) => (buttons?.show?.length || buttons?.more?.length ? { buttons: cardButtons(buttons, how), title: null, ...more } : null);
  const request = (t, more) => { const whole = wholeWords(t.title, most); return made(t.buttons, { ...more, title: whole ? t.title : null }, { whole }); };
  if (pick.startsWith("c:")) {
    const i = at.cards.get(id), ask = i?.kind === "question" || i?.kind === "plan";
    if (!i || i.private || (ask && i.private !== false) || at.topics.has(i.topic) || at.tasks.has(i.task ?? i.title) || at.tasks.has(i.title)) return null;
    const key = i.key ?? i.task ?? pick, closes = i.task ?? undefined;
    if (i.kind === "task" || i.kind === "step") return i.request ? request(i, { key, closes }) : made(aTask(i.buttons), { key, closes });
    const says = ask || i.kind === "waits", about = says ? aboutOf(i.title, i.text) : "";
    const whole = !says || (wholeWords(i.text, most) && (!about || wholeWords(about, most)) && !i.summary?.length && !i.thread?.length && !i.pics && !i.see && fits(i.buttons ?? {}, most));
    return made(i.buttons, { key, closes, about, title: says && whole ? i.text.replaceAll("**", "").trim() : null }, { plan: i.kind === "plan", whole });
  }
  if (pick.startsWith("q:")) {
    const q = at.questions.get(id), t = q && (data.queue ?? []).find((x) => x.id === q.task);
    if (!q || at.tasks.has(t?.attrs?.ref ?? q.task)) return null;
    const whole = wholeWords(q.title, most) && (!q.text || q.text === q.title) && !!t && !t.report && !t.proof && !q.result && !q.left?.length && !q.sites?.length && fits(q.buttons ?? {}, most);
    return made(q.buttons, { key: t?.attrs?.ref ?? q.task, closes: `gi:${q.task}`, title: whole ? q.title : null }, { plan: q.kind === "plan", whole });
  }
  if (pick.startsWith("b:")) {
    const t = at.board.get(id);
    if (!t || at.tasks.has(t.id) || at.tasks.has(t.title) || t.state === "done" || tickOf(data, t.id)) return null;
    return t.request ? request(t, { key: t.id, closes: t.id }) : made(aTask(t.buttons), { key: t.id, closes: t.id });
  }
  return null;
}
