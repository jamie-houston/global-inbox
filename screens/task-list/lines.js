// What Overview's lists hold, turned into the things core/view.js picks from, with no UI in it: for Overview's views (list-views.js).
// Tested by tests/test_any_view.mjs. `data` is Overview's own: {glance, cards, board, questions, queue,
// said, stopped}, null for one not read. A thing's `pick` is the line Overview opens for it; a topic or project has `open` instead, {name, key}.
import "./lib-view.js"; // `viewRules`, from core/view.js
import * as lib from "./lib.js";

export const rules = globalThis.viewRules;
export const DONE_SHOWN = 30; // of topics that are done, whose words are drawn whole
export const SHOWN = 50; // lines on a page: Herdr stops a draw that takes too long
const MARK = { plan: "≡", question: "?", try: "▷", task: "○", topic: "◆", project: "▣", message: "✉", result: "✓", session: "●" };
const KIND = { plan: "Plan", question: "Question", try: "To try", task: "Task", topic: "Topic", project: "Project", message: "Message", result: "Came out", session: "Session" };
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
export function thingsOf(data, now = Date.now(), kinds = Object.keys(KIND).filter((k) => k !== "session")) {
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
    const it = thing(`topic:${t.id}`, "topic", t.title, on(p.project), { time: t.time, after: t.after, begins: t.begins, since: t.since, rank: t.place, step: rules.stepOf(t), at: last?.at ?? null, came: last?.at ?? null, last: last?.text ?? "", line: () => (t.state === "done" ? "" : lib.deskWords(t) || t.line), ...rules.doneOf(t), buttons: () => lib.topicButtons({ ...t, project: p.project }), stepsN: t.steps?.length ?? 0, steps: (at) => rules.stepRows(t, at),
      text: () => [t.about, t.steps.length ? `Steps: ${t.steps.map((s) => `${s.done ? "✓" : "○"} ${s.name}`).join("  ")}` : "", rules.doneOf(t).out ?? (last ? `Last result: ${last.text}` : NOTHING), rules.doneOf(t).see && `See it: ${t.came_out.see}`].filter(Boolean).join("\n\n"), where: "its topic page in Overview", open: { name: t.name, key: p.project ?? "" } });
    topics.push(it); topicOf.set(t.name, it);
  }
  const timed = (size) => (size ? { minutes: size.secs / 60, size: size.words } : {});
  const asks = lib.todays({ questions: data.questions, queue: data.queue, cards: data.cards }).filter((i) => i.kind !== "task" && i.kind !== "step" && !i.request);
  const cards = asks.map((i) => thing(`card:${i.id}`, i.kind === "plan" || i.kind === "waits" && !i.took ? "plan" : i.ask === "todo" ? "try" : "question", i.short || (i.text || i.title).trim().split("\n")[0], on(i.project ?? i.under),
    { status: "needs", step: i.kind === "plan" || i.kind === "waits" && !i.took ? "plan" : "", at: i.at ?? null, last: topicOf.get(i.topic)?.last ?? "", text: () => [i.text || i.title, ...(i.summary ?? [])].join("\n"), card: i.key ?? null, replied: !!i.replied, ...timed(i.size), pick: `c:${i.id}`, where: "Overview, under Projects" }));
  // the Todoist task an agent asks about is the question, with the task's dates: one thing
  const refs = new Map((data.queue ?? []).filter((t) => t.attrs?.ref).map((t) => [t.id, t.attrs.ref])), todo = new Map(lib.boardTasks(data.board).map((t) => [t.id, t]));
  const about = (q) => todo.get(refs.get(q.task)), askedOf = new Set(wants("question") ? (data.questions ?? []).map((q) => refs.get(q.task)).filter(Boolean) : []);
  const agents = (data.questions ?? []).map((q) => thing(`gi:${q.id}`, "question", q.short || q.title, on(q.project), { status: "needs", ...timed(q.size), due: about(q)?.due ?? null, deadline: about(q)?.deadline ?? null, at: q.asked ?? null, pick: `q:${q.id}`, text: () => [q.title, q.text].filter(Boolean).join("\n"), where: "Overview, under Projects" }));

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

  // for "work": each open topic has its open sessions (`core.what` "session" is asked for), and those on none are things of their own. A private one
  // that its project's page doesn't have is on no project here either
  const loose = [];
  if (wants("session")) {
    const holds = new Map();
    for (const p of data.glance?.projects ?? []) for (const t of p.topics) if (t.state !== "done") for (const e of t.sessions) if (!holds.has(e.id)) holds.set(e.id, `topic:${t.id}`);
    const byTopic = new Map(topics.map((t) => [t.id, t]));
    for (const row of lib.sessionList(data.glance, data.live).groups.flatMap((g) => g.rows)) {
      const topic = byTopic.get(holds.get(row.id)), waits = row.state === "waits";
      if (!topic) loose.push(thing(`session:${row.id}`, "session", row.name, on(row.private && !row.onPage ? "" : row.project), { status: waits ? "needs" : "", session: row }));
      else { (topic.sessions ??= []).push(row); if (waits) topic.status = "needs"; }
    }
  }

  const newest = new Map(); // of each project the topic with the last result
  for (const t of topics) if (t.came && !(Date.parse(newest.get(t.project)?.came) >= Date.parse(t.came))) newest.set(t.project, t);
  const whole = [...projects.values()].filter((p) => p.line).map((p) => {
    const mine = newest.get(p.project);
    return thing(`project:${p.project}`, "project", p.name, on(p.project), { status: p.line.state, at: mine?.came ?? null, last: mine ? `${mine.title}: ${mine.last}` : "", line: () => [p.line.first, p.line.side].filter(Boolean).join(" · "),
      text: () => [p.line.side, mine ? `Last result, ${mine.title}: ${mine.last}` : NOTHING].filter(Boolean).join("\n\n"), where: "its page in Overview", open: { name: null, key: p.project } });
  });
  const results = !wants("result") ? [] : (data.said?.mine?.finished ?? []).filter((m) => Date.parse(m.at) > now - 7 * 86400000).map((m) => thing(`result:${m.id}`, "result", m.result || m.text, on(m.project), { at: m.at, pick: `m:s:${m.id}`, replied: !!m.replied, result: !!m.thread?.length,
    text: () => [m.result, m.left && `Left: ${m.left}`, m.text].filter(Boolean).join("\n\n"), where: "Overview, under Finished" }));
  const named = { ...data, said: data.said ?? { mine: null, agents: null, failed: {} } };
  const messages = !wants("message") ? [] : lib.messagesOf(named).map((m) => thing(`message:${m.id}`, "message", m.text, on(m.project), { at: m.at, pick: m.id, line: () => { const l = lib.messageLine(named, m, now); return [l.who, m.about && `about: ${one(m.about, 120)}`, m.kind === l.what ? "" : l.what].filter(Boolean).join(" · "); },
    text: () => [m.about && `About: ${m.about}`, m.text, m.came?.text && `Came back: ${m.came.text}`].filter(Boolean).join("\n\n"), where: "Overview, under Messages" }));
  const seen = new Set();
  return [...cards, ...agents, ...windows, ...topics, ...loose, ...whole, ...tasks, ...messages, ...results].filter((x) => kinds.includes(x.what) && !seen.has(x.id) && seen.add(x.id));
}

/** Cards in no view: put off, or waiting for a session's reply. "" when there are none. A task that is put off is in the views, and says so. */
export function left(data) {
  const off = (data.cards?.snoozed ?? []).filter((x) => x.kind !== "task").length, reply = lib.waitingForReply({ cards: data.cards }).length;
  return [off && `${off} put off`, reply && `${reply} waiting for a reply`].filter(Boolean).join(" and ");
}

/** Which lists this view needs that weren't read, in words; "" when all were. */
export function missing(data, view) {
  const has = rules.kinds(view.what), none = [];
  if (!data.board && !(data.alone && !data.own) && has.includes("task")) none.push("the tasks");
  if (!data.cards && has.some((k) => !["topic", "session", "message", "result"].includes(k))) none.push("what needs you");
  if (!data.questions && has.includes("question")) none.push("the agents' questions");
  if (!data.glance && (has.includes("topic") || has.includes("project"))) none.push("the topics");
  if (!data.said?.mine && has.some((k) => k === "message" || k === "result")) none.push("the messages");
  return none.length ? `Not read: ${none.join(", ")}. So this list may be short.` : "";
}

const dayWords = (date, today) => { const n = Math.round((Date.parse(date) - Date.parse(today)) / 86400000); return n < 0 ? `${-n} day${n === -1 ? "" : "s"} late` : n === 0 ? "today" : n === 1 ? "tomorrow" : date.slice(5); };

/** One thing as a line: {id, mark, title, sub, on, side, late}. */
export function lineOf(t, view, now, today) {
  if (t.run) return { id: t.id, mark: MARK.session, title: t.title, ...t.run, on: "" }; // a test run, going live or a job
  const dates = [t.due && dayWords(t.due, today), t.deadline && `deadline ${dayWords(t.deadline, today)}`], ago = t.at ? lib.ago(t.at, now) : "";
  const time = !t.begins && (t.time || t.after) && view.group === "queue" ? rules.queueWords(t, now) : null, grouped = ["status", "queue", "work"].includes(view.group);
  const side = time?.side ? [!grouped && rules.statusWord(t.what, t.status), time.side] : t.what === "task" ? [...dates, t.place && placeWords(t.place), t.minutes && `${t.minutes} min`, t.asleep && "put off"]
    : t.what === "topic" || t.what === "project" ? [!grouped && rules.statusWord(t.what, t.status), ago] : t.what === "message" || t.what === "result" ? [ago] : [t.size || KIND[t.what], ago];
  if (t.out) side.splice(1, 1, t.status === "signed" ? `OK ${lib.dayWords(Date.parse(t.at))}` : lib.dayWords(Date.parse(t.at)));
  return { id: t.id, mark: MARK[t.what], title: one(t.title), sub: t.out ? one(t.out, 300) : one(view.show === "last" ? t.last || NOTHING : time?.sub || t.line()), ...(time?.long && view.show !== "last" && { long: true }), ...(t.out && view.group === "queue" && { flat: true }), on: view.group === "project" || t.what === "project" ? "" : t.projectName || lib.areaLabel(t.area),
    ...(t.see && { see: `See it: ${one(t.see)}` }), ...(t.kept && { kept: t.kept }), side: rules.lineWords(side.filter(Boolean).join(" · "), t), late: [t.due, t.deadline].some((d) => d && d < today) && t.status !== "done" };
}
const placeWords = (p) => ({ home: "at home", errands: "on errands", phone: "by phone", computer: "at the computer", driving: "in the car" })[p] ?? p;

/** What to draw: {says, n, rows: [{sect, n, ok} | line], signed, page, pages, empty, left, missing}. `ok`: "OK to all". `signed`: of a list of what is done and
 *  waits for the user's OK, {n, rows} of what has it, those of page `signs` (from 1; 0: none). A group that goes on has its name on the next page too. */
export function drawn(things, view, { data, now = Date.now(), today = lib.localToday(new Date(now)), page = 0, size = SHOWN, signs = 0, open = new Map() } = {}) {
  // the line-up, in a queue that narrows nothing: what runs on top, test runs among the topics, the small wishes before what waits
  const lineUp = rules.wholeQueue(view), found = [...things.filter((t) => rules.fits(view, t, today)), ...(lineUp ? [...rules.runThings(data.glance?.runs, now), ...rules.jobThings(data.jobs, now)] : [])], rows = [];
  let clock = lineUp ? rules.byClock(data.jobs, data.glance?.checks, now) : null;
  const clocked = clock?.first, age = clock?.age;
  const clockRows = () => {
    const key = "queue:clock", to = open.get(key);
    if (clock && (clock.rows.length || clock.small || clock.checks)) rows.push({ fold: key, name: "By the clock", n: clock.next ? `next ${clock.next} · ${clock.n}` : clock.n, ...(clock.tail && { tail: clock.tail }), open: !!to, rows: lib.OPEN_STEP },
      ...(to ? [...(clock.rows.length ? [{ wish: "Until tomorrow evening" }] : []), ...clock.rows.flatMap((r) => [...(r.day ? [{ wish: r.day }] : []), { job: r.job, step: `${r.time}  ${r.name}`, side: r.usual }]), ...[clock.checks, clock.small].filter(Boolean).map((wish) => ({ wish })), { jobs: "Open Jobs" }] : []));
    clock = null;
  };
  let wishes = lineUp ? data.glance?.wishes ?? [] : [];
  const wishRows = () => {
    const key = "queue:wishes", to = open.get(key);
    if (wishes.length) rows.push({ fold: key, name: "Small wishes, built together", n: wishes.length, open: !!to, rows: lib.OPEN_STEP }, ...(to ? wishes.map((w) => ({ wish: w.title })) : []));
    wishes = [];
  };
  const pages = Math.max(1, Math.ceil(found.length / size)), at = Math.min(page, pages - 1);
  let before = at * size, room = size, tucked = 0;
  for (const g of rules.arrange(view, found, today)) {
    if (g.name === "Waiting" || g.name === "Done") { clockRows(); wishRows(); }
    const line = (t, i) => ({ ...lineOf(t, view, now, today), ...(g.numbered && { nr: i + 1 }) });
    if (g.folded) { // one line until it is opened: it takes no room from the others. A topic has two lines, as on a project's page
      const key = `queue:${g.name}`, n = g.things.length, to = open.get(key) ?? 0, most = to / 2;
      tucked += n;
      rows.push({ fold: key, name: g.name, n, open: open.has(key), rows: Math.min(2 * n, lib.OPEN_STEP) }, ...g.things.slice(0, most).map(line));
      if (to && n > most) rows.push({ more: key, words: `${n - most} more`, to: to + lib.OPEN_STEP });
      continue;
    }
    const from = before, some = g.things.slice(before, before + room);
    before = Math.max(0, before - g.things.length);
    if (!some.length) continue;
    const ok = g.name && rules.allOk(some, things);
    if (g.name) rows.push({ sect: g.name, n: g.things.length, ...(ok && { ok }) });
    const unfolded = (t, i) => { // in the line-up a press shows a topic's steps, or what is known of a job's run, and the way to its page
      const key = `steps:${t.id}`, row = line(t, i);
      if (t.job) return [{ ...row, key, steps: t.facts.length + (t.note ? 2 : 1) }, ...(open.has(key) ? [...t.facts.map(([step, side]) => ({ step, side })), ...(t.note ? [{ wish: t.note, under: true }] : []), { page: t.id }] : [])];
      if (!lineUp || !t.stepsN) return [row];
      return [{ ...row, key, steps: t.stepsN }, ...(open.has(key) ? [...t.steps(now).map((s) => ({ step: `${s.mark} ${s.name}`, side: s.side, here: s.mark === "●" })), { page: t.id }] : [])];
    };
    const first = lineUp && g.numbered && !open.has("queue:planned") && some.length > 1; // of the planned the first, the rest on a press
    rows.push(...(first ? some.slice(0, 1) : some).flatMap((t, i) => unfolded(t, from + i)));
    if (first) {
      tucked += some.length - 1;
      rows.push({ more: "queue:planned", words: `${g.things.length - 1} more`, to: lib.OPEN_STEP });
    }
    room -= some.length;
    if (!room && !["queue", "work"].includes(view.group)) break;
  }
  clockRows();
  wishRows();
  const says = rules.words(view, Object.fromEntries(projectsOf(data).map((p) => [p.project, p.name])));
  const over = view.what === "topic" && view.status === "done" ? things.filter((t) => rules.fits({ ...view, status: "signed" }, t, today)) : [];
  const log = { ...view, status: "signed", group: "none", order: "new" };
  const signed = over.length ? { n: over.length, rows: signs ? rules.arrange(log, over, today)[0].things.slice((signs - 1) * DONE_SHOWN, signs * DONE_SHOWN).map((t) => lineOf(t, log, now, today)) : [] } : null;
  // a session on no project has no area: with one picked, the line says how many aren't here
  const noArea = view.what === "work" && view.area ? things.filter((t) => !t.area).reduce((n, t) => n + (t.what === "session" ? 1 : t.sessions?.length ?? 0), 0) : 0;
  const without = noArea && `${noArea} session${noArea === 1 ? " has no area, so it isn't" : "s have no area, so they aren't"} here.`;
  const why = without || view.group === "queue" && found.map((t) => t.time?.why).find(Boolean);
  return { says, n: found.length, rows, ...(lineUp && { head: ((h) => [h[0], [h[1], age].filter(Boolean).join(" ")])(rules.queueHead(found, now, clocked)), runs: new Map(found.filter((t) => t.run).map((t) => [t.id, t])) }), tucked, ...(why && { why }), signed, page: at, pages, empty: found.length ? "" : says, missing: missing(data, view),
    left: rules.kinds(view.what).some((k) => k === "plan" || k === "question" || k === "try") ? left(data) : "" };
}

const IS = { needs: ["needs you", "need you"], stopped: ["stopped", "stopped"], works: ["is in progress", "are in progress"], planned: ["is planned", "are planned"], blocked: ["waits", "wait"],
  idea: ["has no plan yet", "have no plan yet"], done: ["is done", "are done"], signed: ["is signed off", "are signed off"] };
/** A view with nothing in it may still have topics that fit its other picks: they are in no view that doesn't ask for them, so nothing stands twice.
 *  -> {words, view}: how many, and the view that shows them; null: none, or a pick that no topic has. `keep`: may this one be seen? */
export function instead(view, data, { now = Date.now(), today = lib.localToday(new Date(now)), keep = () => true } = {}) {
  if (["topic", "work", "project", "message", "result"].includes(view.what) || view.due || view.place || view.minutes || view.filters?.length) return null;
  if (!(view.status || view.step || view.project || view.area)) return null; // nothing else picked: any topic fits
  const topics = rules.tidy({ ...view, what: "topic" }), n = thingsOf(data, now, ["topic"]).filter((t) => rules.fits(topics, t, today) && keep(t)).length;
  return n ? { words: `${n} topic${n === 1 ? "" : "s"} ${IS[view.status]?.[n === 1 ? 0 : 1] ?? (n === 1 ? "fits this" : "fit this")}. Show topics`, view: topics } : null;
}

/** An opened line's words above its text. */
export const about = (t, now, today) => [KIND[t.what], t.projectName || lib.areaLabel(t.area), t.what === "task" || t.what === "topic" || t.what === "project" ? rules.statusWord(t.what, t.status) : "",
  t.due && `due ${dayWords(t.due, today)}`, t.deadline && `deadline ${dayWords(t.deadline, today)}`, t.at && lib.ago(t.at, now)].filter(Boolean).join(" · ");
