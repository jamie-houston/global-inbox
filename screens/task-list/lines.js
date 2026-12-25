// What Overview's lists hold, turned into the things core/view.js picks from, with no UI in it: for Overview's views (list-views.js) and the panel
// "Any view", which has a link to this file. Tested by tests/test_any_view.mjs. `data` is Overview's own: {glance, cards, board, questions, queue,
// said, stopped}, null for one not read. A thing's `pick` is the line Overview opens for it; a topic or project has `open` instead, {name, key}.
import "./lib-view.js"; // `viewRules`, from core/view.js
import * as lib from "./lib.js";

export const rules = globalThis.viewRules;
export const SHOWN = 50; // lines on a page: Herdr stops a draw that takes too long
const MARK = { plan: "≡", question: "?", try: "▷", task: "○", topic: "◆", project: "▣", message: "✉", result: "✓" };
const KIND = { plan: "Plan", question: "Question", try: "To try", task: "Task", topic: "Topic", project: "Project", message: "Message", result: "Came out" };
const NOTHING = "Nothing came out yet";
const one = (text, n = 220) => lib.clip(String(text ?? "").slice(0, n + 80).replace(/\*\*|`/g, "").replace(/\s+/g, " ").trim(), n);
const lower = (s) => String(s ?? "").toLowerCase();

/** The projects that can be picked, as the left side of Overview names them: [{project, name, area, active}]. Active: its note is neither someday nor done. */
export function projectsOf(data) {
  const notes = new Map((data.cards?.projects ?? []).filter((p) => p.label).map((p) => [p.label, p]));
  const out = new Map((data.glance?.lines ?? []).filter((l) => l.project).map((l) => [l.project, { project: l.project, name: l.name, line: l }]));
  for (const label of notes.keys()) if (!out.has(label)) out.set(label, { project: label, name: label, line: null });
  return [...out.values()].map((p) => ({ ...p, area: lower(notes.get(p.project)?.area), active: notes.has(p.project) }));
}

/** Everything of these kinds, each once: a due task with a card is the task. A card that is put off or waits for a reply is in no view (`left`).
 *  A line's words (`line`, `text`) are functions, asked only for what is drawn: hundreds of reports are more than Herdr lets a draw take. */
export function thingsOf(data, now = Date.now(), kinds = Object.keys(KIND)) {
  const wants = (...k) => kinds.some((x) => k.includes(x));
  const projects = new Map(projectsOf(data).map((p) => [p.project, p]));
  const byId = new Map((data.cards?.projects ?? []).filter((p) => p.label).map((p) => [p.id, p.label]));
  const places = new Map();
  const on = (ref, area = "") => {
    const key = `${ref ?? ""}|${area}`;
    if (!places.has(key)) places.set(key, placeOf(ref, area));
    return places.get(key);
  };
  const placeOf = (ref, area) => {
    const label = ref ? byId.get(ref) ?? String(ref).replace(/^project:/, "") : "", p = projects.get(label);
    return { project: label, projectName: p?.name ?? (label && lib.labelName(label)), active: !!p?.active, area: p?.area || lower(area) };
  };
  const thing = (id, what, title, where, more) => ({ id, what, title: title || "(no words)", status: "", step: "", due: null, deadline: null, asleep: false, place: "", minutes: 0, at: null, last: "", line: () => "", text: () => "", ...where, ...more });
  const topics = [], topicOf = new Map();
  for (const p of data.glance?.projects ?? []) for (const t of p.topics) {
    const came = (t.page?.came ?? []).filter((x) => x.kind === "report" || x.kind === "reply"), last = came[came.length - 1];
    const it = thing(`topic:${t.id}`, "topic", t.title, on(p.project), { status: t.state, step: rules.stepOf(t), at: last?.at ?? null, last: last?.text ?? "", line: () => (t.state === "done" ? "" : t.line),
      text: () => [t.about, t.steps.length ? `Steps: ${t.steps.map((s) => `${s.done ? "✓" : "○"} ${s.name}`).join("  ")}` : "", last ? `Last result: ${last.text}` : NOTHING].filter(Boolean).join("\n\n"), where: "its topic page in Overview", open: { name: t.name, key: p.project ?? "" } });
    topics.push(it); topicOf.set(t.name, it);
  }
  const asks = lib.todays({ questions: data.questions, queue: data.queue, cards: data.cards }).filter((i) => i.kind !== "task" && i.kind !== "step" && !i.request);
  const cards = asks.map((i) => thing(`card:${i.id}`, i.kind === "plan" || i.kind === "waits" && !i.took ? "plan" : i.ask === "todo" ? "try" : "question", (i.text || i.title).trim().split("\n")[0], on(i.project ?? i.under),
    { status: "needs", step: i.kind === "plan" || i.kind === "waits" && !i.took ? "plan" : "", at: i.at ?? null, last: topicOf.get(i.topic)?.last ?? "", text: () => [i.text || i.title, ...(i.summary ?? [])].join("\n"), card: i.key ?? null, pick: `c:${i.id}`, where: "Overview, under Projects" }));
  // the Todoist task an agent asks about is the question, with the task's dates: one thing
  const refs = new Map((data.queue ?? []).filter((t) => t.attrs?.ref).map((t) => [t.id, t.attrs.ref])), todo = new Map(lib.boardTasks(data.board).map((t) => [t.id, t]));
  const about = (q) => todo.get(refs.get(q.task)), askedOf = new Set(wants("question") ? (data.questions ?? []).map((q) => refs.get(q.task)).filter(Boolean) : []);
  const agents = (data.questions ?? []).map((q) => thing(`gi:${q.id}`, "question", q.title, on(q.project), { status: "needs", due: about(q)?.due ?? null, deadline: about(q)?.deadline ?? null, at: q.asked ?? null, pick: `q:${q.id}`, text: () => [q.title, q.text].filter(Boolean).join("\n"), where: "Overview, under Projects" }));

  const windows = lib.needs({ stopped: data.stopped }).map((l) => thing(l.id, "question", l.title, on(l.on), { status: "needs", pick: l.id, text: () => l.title, where: "its own window" }));

  const today = new Map((data.cards?.items ?? []).filter((i) => i.kind === "task" || i.kind === "step").map((i) => [i.task, i]));
  const off = new Set((data.cards?.snoozed ?? []).map((x) => x.id)), board = lib.boardTasks(data.board), known = new Set(board.map((t) => t.id));
  const task = (t, state) => {
    const asleep = (t.asleep ?? 0) > now || off.has(`t:${t.id}`), card = today.get(t.id);
    return thing(`task:${t.id}`, "task", t.title, on(t.project, t.area), { status: lib.taskStatus({ ...t, state }, asleep), due: t.due?.slice(0, 10) ?? null, deadline: t.deadline?.slice(0, 10) ?? null, asleep, place: t.context ?? "", minutes: t.minutes ?? 0,
      at: t.done ?? null, rank: typeof t.n === "number" ? t.n : 1e9, todoist: t.id.slice(1), pick: card?.needs ? `c:${card.id}` : `b:${t.id}`, where: "Todoist" });
  };
  // today's card is read more often than the list, and the number goes by it
  const fresh = (t) => { const c = t.state === "todo" || t.state === "doing" ? today.get(t.id) : null; return c ? { ...t, due: c.due, deadline: c.deadline, step: c.kind === "step", request: c.request } : t; };
  const tasks = board.filter((t) => !askedOf.has(t.id) && !today.get(t.id)?.waits_for_reply).map((t) => task(fresh(t), t.state));
  // a card for a task the kept list doesn't have yet; that list may be a minute old
  for (const i of today.values()) if (!known.has(i.task) && !askedOf.has(i.task) && !i.waits_for_reply) tasks.push(task({ ...i, id: i.task, project: byId.get(i.project) ?? i.under ?? null, step: i.kind === "step" }, "todo"));
  const asked = new Set((data.questions ?? []).map((q) => q.task));
  for (const t of data.queue ?? []) if (!t.attrs?.ref && !asked.has(t.id)) tasks.push(thing(`gi:${t.id}`, "task", t.title, on(t.attrs?.project), { status: lib.taskStatus(t), rank: 1e9, pick: `t:${t.id}`, where: "Overview, in a view of tasks" }));
  tasks.sort((a, b) => a.rank - b.rank);

  const newest = new Map(); // of each project the topic with the last result
  for (const t of topics) if (t.at && !(Date.parse(newest.get(t.project)?.at) >= Date.parse(t.at))) newest.set(t.project, t);
  const whole = [...projects.values()].filter((p) => p.line).map((p) => {
    const mine = newest.get(p.project);
    return thing(`project:${p.project}`, "project", p.name, on(p.project), { status: p.line.state, at: mine?.at ?? null, last: mine ? `${mine.title}: ${mine.last}` : "", line: () => [p.line.first, p.line.side].filter(Boolean).join(" · "),
      text: () => [p.line.side, mine ? `Last result, ${mine.title}: ${mine.last}` : NOTHING].filter(Boolean).join("\n\n"), where: "its page in Overview", open: { name: null, key: p.project } });
  });
  const results = !wants("result") ? [] : (data.said?.mine?.finished ?? []).filter((m) => Date.parse(m.at) > now - 7 * 86400000).map((m) => thing(`result:${m.id}`, "result", m.result || m.text, on(m.project), { at: m.at, pick: `m:s:${m.id}`,
    text: () => [m.result, m.left && `Left: ${m.left}`, m.text].filter(Boolean).join("\n\n"), where: "Overview, under Finished" }));
  const named = { ...data, said: data.said ?? { mine: null, agents: null, failed: {} } };
  const messages = !wants("message") ? [] : lib.messagesOf(named).map((m) => thing(`message:${m.id}`, "message", m.text, on(m.project), { at: m.at, pick: m.id, line: () => { const l = lib.messageLine(named, m, now); return [l.who, m.about && `about: ${one(m.about, 120)}`, m.kind === l.what ? "" : l.what].filter(Boolean).join(" · "); },
    text: () => [m.about && `About: ${m.about}`, m.text, m.came?.text && `Came back: ${m.came.text}`].filter(Boolean).join("\n\n"), where: "Overview, under Messages" }));
  const seen = new Set();
  return [...cards, ...agents, ...windows, ...topics, ...whole, ...tasks, ...messages, ...results].filter((x) => kinds.includes(x.what) && !seen.has(x.id) && seen.add(x.id));
}

/** Cards in no view: put off, or waiting for a session's reply. "" when there are none. A task that is put off is in the views, and says so. */
export function left(data) {
  const off = (data.cards?.snoozed ?? []).filter((x) => x.kind !== "task").length, reply = lib.waitingForReply({ cards: data.cards }).length;
  return [off && `${off} put off`, reply && `${reply} waiting for a reply`].filter(Boolean).join(" and ");
}

/** Which lists this view needs that weren't read, in words; "" when all were. */
export function missing(data, view) {
  const has = rules.kinds(view.what), none = [];
  if (!data.board && !data.alone && has.includes("task")) none.push("the tasks");
  if (!data.cards && has.some((k) => k !== "topic" && k !== "message" && k !== "result")) none.push("what needs you");
  if (!data.questions && has.includes("question")) none.push("the agents' questions");
  if (!data.glance && (has.includes("topic") || has.includes("project"))) none.push("the topics");
  if (!data.said?.mine && has.some((k) => k === "message" || k === "result")) none.push("the messages");
  return none.length ? `Not read: ${none.join(", ")}. So this list may be short.` : "";
}

const dayWords = (date, today) => { const n = Math.round((Date.parse(date) - Date.parse(today)) / 86400000); return n < 0 ? `${-n} day${n === -1 ? "" : "s"} late` : n === 0 ? "today" : n === 1 ? "tomorrow" : date.slice(5); };

/** One thing as a line: {id, mark, title, sub, on, side, late}. */
export function lineOf(t, view, now, today) {
  const dates = [t.due && dayWords(t.due, today), t.deadline && `deadline ${dayWords(t.deadline, today)}`], ago = t.at ? lib.ago(t.at, now) : "";
  const side = t.what === "task" ? [...dates, t.place && placeWords(t.place), t.minutes && `${t.minutes} min`, t.asleep && "put off"]
    : t.what === "topic" || t.what === "project" ? [view.group !== "status" && rules.STATUS[t.status], ago] : t.what === "message" || t.what === "result" ? [ago] : [KIND[t.what], ago];
  return { id: t.id, mark: MARK[t.what], title: one(t.title), sub: one(view.show === "last" ? t.last || NOTHING : t.line()), on: view.group === "project" || t.what === "project" ? "" : t.projectName || lib.areaLabel(t.area),
    side: side.filter(Boolean).join(" · "), late: [t.due, t.deadline].some((d) => d && d < today) && t.status !== "done" };
}
const placeWords = (p) => ({ home: "at home", errands: "on errands", phone: "by phone", computer: "at the computer", driving: "in the car" })[p] ?? p;

/** What to draw: {says, n, rows: [{sect, n} | line], page, pages, empty, left, missing}. A group that goes on has its name on the next page too. */
export function drawn(things, view, { data, now = Date.now(), today = lib.localToday(new Date(now)), page = 0, size = SHOWN } = {}) {
  const found = things.filter((t) => rules.fits(view, t, today)), rows = [];
  const pages = Math.max(1, Math.ceil(found.length / size)), at = Math.min(page, pages - 1);
  let before = at * size, room = size;
  for (const g of rules.arrange(view, found, today)) {
    const some = g.things.slice(before, before + room);
    before = Math.max(0, before - g.things.length);
    if (!some.length) continue;
    if (g.name) rows.push({ sect: g.name, n: g.things.length });
    for (const t of some) rows.push(lineOf(t, view, now, today));
    room -= some.length;
    if (!room) break;
  }
  const says = rules.words(view, Object.fromEntries(projectsOf(data).map((p) => [p.project, p.name])));
  return { says, n: found.length, rows, page: at, pages, empty: found.length ? "" : says, missing: missing(data, view),
    left: rules.kinds(view.what).some((k) => k === "plan" || k === "question" || k === "try") ? left(data) : "" };
}

/** An opened line's words above its text. */
export const about = (t, now, today) => [KIND[t.what], t.projectName || lib.areaLabel(t.area), t.what === "task" || t.what === "topic" || t.what === "project" ? rules.STATUS[t.status] : "",
  t.due && `due ${dayWords(t.due, today)}`, t.deadline && `deadline ${dayWords(t.deadline, today)}`, t.at && lib.ago(t.at, now)].filter(Boolean).join(" · ");
