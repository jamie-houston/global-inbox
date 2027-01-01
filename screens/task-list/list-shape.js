// Shaping a view, with no UI in it: a view in full, what the table of tasks shows for it, its words, and the `gi view` commands that make it,
// change it and take that back. What means something for which view is core/view.js's. The drop-downs are list-shaping.js.
import * as lib from "./lib.js";
import { missing, rules, thingsOf } from "./lines.js";

export const PLAIN = { ...rules.PLAIN, agent: null, filters: [] }; // everything
export const TASKS = { ...PLAIN, what: "task", group: "status" }; // the table of tasks with nothing picked
// what only the table groups or sorts by (core/views.py has the same); no drop-down offers them, a view keeps them
const GROUPS = ["area", "topic", "priority", "minutes", "deadline", "agent"], ORDERS = ["title", "project", "state", ...GROUPS];

/** Every field, without what means nothing for its kind. */
export function full(view) {
  const v = { ...PLAIN, ...view }, out = { ...rules.tidy(v), agent: null, filters: [] };
  if (out.what !== "task") return out;
  if (GROUPS.includes(v.group)) out.group = v.group;
  if (ORDERS.includes(v.order)) out.order = v.order;
  return { ...out, agent: v.agent, filters: v.filters };
}

/** Do they show the same? Who works it is no part of that. */
export const same = (a, b) => JSON.stringify({ ...full(a), agent: null }) === JSON.stringify({ ...full(b), agent: null });

/** A view of tasks as the table has it: {filters, by, sort}. As `as_mix` in core/views.py, which the worker goes by. */
export function queryOf(v) {
  const filters = [...v.filters, ...(v.place ? [["context", v.place]] : []), ...(v.minutes ? [["minutes", v.minutes]] : []), ...(v.due ? [["due", v.due]] : []),
    ...(v.status === "done" ? [["state", "done"]] : v.status ? [["status", v.status]] : [])];
  return { filters, by: { status: "state", date: "due" }[v.group] ?? v.group, sort: v.order || "rank" };
}

/** Which things of `lines.thingsOf` have the filters that only the table knows (priority, label, agent): a test for one. */
export function filtered(view, data) {
  if (!view.filters.length) return () => true;
  const { groups } = lib.taskList(data, { ...queryOf(PLAIN), filters: view.filters }, { open: new Map([["all", Infinity]]) });
  const picks = new Set(groups.flatMap((g) => g.rows.flatMap((l) => [l.id, `c:t:${l.ref}`])));
  return (t) => picks.has(t.pick);
}

/** Is a line of the table in the view's project or area? */
export function keeps(v, projects, data) {
  if (v.area && !v.project) return (l) => lib.visible(l, { kind: "area", value: v.area });
  if (!v.project) return () => true;
  const ids = new Set((v.project === rules.ACTIVE ? projects.filter((p) => p.active).map((p) => p.project) : [v.project]).map((p) => lib.place(data, `project:${p}`).projectId));
  return (l) => (!v.area || l.area === v.area) && ids.has(l.projectId);
}

/** The view as a sentence, also one grouped or sorted by a field that only the table has. */
export function says(view, projects) {
  const v = full(view), group = GROUPS.includes(v.group) && v.group, order = ORDERS.includes(v.order) && v.order;
  const words = rules.words({ ...v, ...(group && { group: "none" }), ...(order && { order: "" }) }, Object.fromEntries(projects.map((p) => [p.project, p.name])));
  return [words, group && `grouped by ${lib.attributeLabel(group)}`, order && `sorted by ${lib.attributeLabel(order)}`].filter(Boolean).join(", ");
}

/** The drop-downs that mean something for it. A view of tasks has one for priority and for label too, with what the tasks of `board` have. */
export const picks = (v, projects, board = null) => [...rules.picks(v, projects, { steps: true }).map((r) => ({ ...r, now: r.now || `by ${lib.attributeLabel(v[r.key])}`, plain: r.options[0].on })),
  ...(v.what === "task" ? [["priority", "Priority"], ["topic", "Label"]] : []).map(([key, name]) => kept(v, key, name, board)).filter((r) => r.options.length > 1)];

/** A drop-down for a filter by a field of a task. One pick for a field: it takes the place of any other on it. */
function kept(v, key, name, board) {
  const now = v.filters.find(([k]) => k === key)?.[1], others = v.filters.filter(([k]) => k !== key), a = lib.attributes(board).find((x) => x.key === key);
  const values = (a?.values ?? []).map((o) => o.value), all = now === undefined || values.some((x) => String(x) === String(now)) ? values : [...values, now];
  const label = (x) => (x === lib.ANY ? "has one" : a ? lib.valueLabel(a, x) : String(x));
  const options = [{ label: "any", set: { filters: others }, on: now === undefined }, ...all.map((x) => ({ label: label(x), set: { filters: [...others, [key, x]] }, on: String(x) === String(now) }))];
  return { key, name, options, now: options.find((o) => o.on).label, plain: options[0].on };
}

// --- how many each choice gives (core/view.js has which are offered, the same as on the phone) ---

/** For one reading: how many things a view has, of those `seen` lets by; null: not all it goes by is read. `table`: the count of a view of
 *  tasks, for a panel that shows those as its table. */
export function counter(data, { seen = () => true, table = null, now = Date.now() } = {}) {
  const made = new Map(), today = lib.localToday(new Date(now));
  return (view) => {
    if (missing(data, view)) return null;
    if (table && view.what === "task") return table(view);
    if (!made.has(view.what)) made.set(view.what, thingsOf(data, now, rules.kinds(view.what)).filter(seen));
    const fit = filtered(view, data);
    return made.get(view.what).filter((t) => rules.fits(view, t, today) && fit(t)).length;
  };
}

/** As core/view.js has them; a view here keeps more than the phone's. */
export const numbers = (row, v, count) => rules.numbers(row, v, count, full);
export const { offered } = rules;

export const { nameOf, another } = rules;

/** A name to begin with, from what is picked. */
export function suggest(v, projects, names, board = null) {
  const rows = picks(v, projects, board), of = (key) => rows.find((r) => r.key === key && !r.plain)?.now;
  const some = [of("status")?.toLowerCase(), of("step")?.toLowerCase(), of("due") && `due ${of("due")}`, of("place"), of("minutes"), of("priority") && `priority ${of("priority")}`, of("topic"), of("project")].filter(Boolean);
  const words = [...(v.what || !some.length ? [rows.find((r) => r.key === "what").now] : []), ...some].join(", ");
  return another(lib.clip(words[0].toUpperCase() + words.slice(1), 40), names);
}

// --- the commands: a name is an argument of its own behind `--`, never a flag ---

const typed = (k, v) => `${k}=${k === "filters" ? (v.length ? JSON.stringify(v) : "") : v || ""}`;
const fields = (was, now) => Object.keys(PLAIN).filter((k) => JSON.stringify(was[k]) !== JSON.stringify(now[k])).map((k) => typed(k, now[k]));

export const makeArgs = (name, v, at = null) => ["view", "--new", ...(at === null ? [] : [`--place=${at + 1}`]), "--", name, typed("what", v.what), ...fields({ ...PLAIN, what: v.what }, v)];
export const changeArgs = (name, was, now) => ["view", "--", name, ...fields(was, now)];
export const renameArgs = (from, to) => ["view", `--rename=${to}`, "--", from];
export const placeArgs = (name, at) => ["view", `--place=${at + 1}`, "--", name];
export const removeArgs = (name) => ["view", "--remove", "--", name];

// --- the buttons at the left: `gi buttons` keeps their order, each a list that is always there or a saved view ---

export const FIXED = new Map([["topics", "Overview"], ["sessions", "Sessions"], ["tasks", "Tasks"], ["messages", "Messages"], ["mail", "Mail"], ["jobs", "Jobs"]]);
export const START = [...FIXED.keys()];
export const label = (entry) => FIXED.get(entry) ?? entry;
/** The commands for one button (`at`: from 0; none: at the end), and for the whole row. */
export const buttonArgs = (entry, at) => ["buttons", `--add=${label(entry)}`, ...(at === undefined ? [] : [`--place=${at + 1}`])];
export const offArgs = (entry) => ["buttons", `--take-off=${label(entry)}`];
export const rowArgs = (row) => ["buttons", "--", ...row.map(label)];
