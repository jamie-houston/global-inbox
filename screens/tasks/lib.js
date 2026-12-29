// What the Tasks panel shows, with no UI in it. Tested by tests/test_panel.mjs.

// Same map as what-now.py, which the dashboard's Tasks page uses.
export const DEVICES = { laptop: ["computer", "online"], phone: ["phone", "online"], out: ["errands", "phone"] };
export const PLACES = [["", "Anywhere"], ["laptop", "Laptop"], ["phone", "Phone"], ["out", "Out"]];
export const TIMES = [["", "Any time"], ["10", "10 min"], ["20", "20 min"], ["30", "30 min"], ["60", "1 hour"],
  ["120", "2 hours"], ["240", "Afternoon"]];
export const FILTERS = ["area", "project", "topic", "context"]; // the ones `board` takes
const NEXT_MAX = 10;

export function localDay(d = new Date()) {
  const two = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${two(d.getMonth() + 1)}-${two(d.getDate())}`;
}

export function boardArgs(choices) {
  return ["board", ...FILTERS.flatMap((k) => (choices[k] ? [`--${k}`, choices[k]] : []))];
}

const lastLine = (t, re) => [...(t.description ?? "").matchAll(re)].pop()?.[1];
export const macSession = (t) => !!lastLine(t, /^Continue: (mac [0-9a-f-]{36} .+)$/gm);
export const leftOff = (t) => lastLine(t, /^Left off: (.+)$/gm) ?? null;
export function hasSession(t, inMain, labelled) {
  return macSession(t) || !!lastLine(t, /^Continue: ([A-Za-z0-9._-]+)\s*$/gm) || inMain.includes(t.id) || labelled.has(t.id);
}

/** Task ids whose session is stopped on a dialog. Live, never saved. */
export const stuck = (terminals) => new Set(terminals
  .filter((x) => x.state === "live" && x.status === "blocked" && x.labels?.todoist).map((x) => x.labels.todoist));

const isDue = (t, today) => (t.due && t.due <= today) || (t.deadline && t.deadline <= today);

export function projectName(t) {
  return t.project || (t.folder ? t.folder.split("/").pop() : null) || t.area;
}

// Mirrors what-now.py `pick`: a due or pinned task shows even with no context or time label.
function fits(t, place, time, today) {
  if (!place && !time) return true;
  const waiting = t.context === "waiting";
  const dueNow = waiting ? !!(t.due && t.due <= today) : !!(isDue(t, today) || t.pinned);
  if (!dueNow && (waiting || !t.context || !t.minutes)) return false;
  if (place && t.context && !waiting && !DEVICES[place].includes(t.context)) return false;
  return !(time && t.minutes && t.minutes > Number(time));
}

/** data = `task-session board`; returns { groups: [{name, tasks, more}], backlog: count }. */
export function view(data, choices, search, today, hidden = new Set()) {
  const cols = data.columns;
  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const wide = words.length > 0 || FILTERS.some((k) => choices[k]);
  const doing = new Set(cols.doing.map((t) => t.id));
  const found = (t) => words.every((w) => `${t.title} ${projectName(t)}`.toLowerCase().includes(w));
  // Family requests lead, whatever the place, time or snooze says.
  const family = [...cols.doing, ...cols.todo, ...cols.waiting, ...cols.backlog]
    .filter((t) => t.request && found(t)).sort((a, b) => a.n - b.n);
  const all = [...cols.doing, ...cols.todo, ...cols.waiting, ...(wide ? cols.backlog : [])]
    .filter((t) => !t.request && !hidden.has(t.id))
    .filter(found)
    .filter((t) => fits(t, choices.place, choices.time, today))
    .sort((a, b) => a.n - b.n);
  const out = { "From the family": family, Doing: [], Today: [], Paused: [], Next: [] };
  for (const t of all) {
    const name = doing.has(t.id) ? "Doing" : isDue(t, today) ? "Today" : macSession(t) ? "Paused" : "Next";
    out[name].push(t);
  }
  const more = wide ? 0 : Math.max(0, out.Next.length - NEXT_MAX);
  if (more) out.Next = out.Next.slice(0, NEXT_MAX);
  return {
    groups: Object.entries(out).filter(([, tasks]) => tasks.length)
      .map(([name, tasks]) => ({ name, tasks, more: name === "Next" ? more : 0 })),
    backlog: cols.backlog.length,
  };
}

export const REQUEST = [["do-it", "Do it"], ["not-now", "Not now"], ["done", "Done"], ["cant", "Can’t"]];

export function optionLabel(kind, value) {
  if (kind === "area") return value[0].toUpperCase() + value.slice(1);
  return { topic: "#", context: "@" }[kind] + value;
}

/** [value, label] pairs for a dropdown. A remembered choice that has vanished stays listed. */
export function options(kind, facets, chosen) {
  if (kind === "time") return TIMES;
  const list = (facets?.[`${kind}s`] ?? []).map((o) => (typeof o === "string"
    ? [o, optionLabel(kind, o)] : [o.value, o.label]));
  if (chosen && !list.some(([v]) => v === chosen)) list.push([chosen, chosen]);
  return [["", `Any ${kind}`], ...list];
}

export function meta(t, today) {
  const mins = t.minutes >= 240 ? "½ day" : t.minutes >= 60 ? `${t.minutes / 60} hr` : t.minutes ? `${t.minutes} min` : null;
  const days = t.due ? Math.round((Date.parse(today) - Date.parse(t.due)) / 86400000) : 0;
  const due = !t.due ? null : days > 0 ? `${days} day${days > 1 ? "s" : ""} late` : days === 0 ? "today" : t.due.slice(5);
  return { text: [mins, projectName(t), due].filter(Boolean).join(" · "), late: days > 0 };
}

export function age(ms) {
  const min = Math.floor(ms / 60000);
  return min < 1 ? "under a minute" : min < 60 ? `${min} min` : `${Math.floor(min / 60)} hr`;
}

/** What to try when the list cannot be loaded. */
export function loadHint(error) {
  return /No route to host/.test(error)
    ? "If a terminal can reach Hermes, macOS is blocking Herdr: System Settings → Privacy & Security → Local Network → turn on Herdr."
    : "To see the whole error, run in a terminal: task-session board";
}

// Snooze only hides a card in this panel: nothing is written to Todoist.
export const SNOOZES = [["1h", "1 hour", 3600000], ["1d", "Tomorrow", null], ["1w", "1 week", 7 * 86400000]];

/** "Tomorrow": 6:00 on the next local date, so a clock change can't shift it. */
export function tomorrow(now) {
  const d = new Date(now);
  d.setDate(d.getDate() + 1);
  return d.setHours(6, 0, 0, 0);
}

/** The snoozes still running: { id: { until, title } }. */
export function awake(snoozed, now) {
  return Object.fromEntries(Object.entries(snoozed).filter(([, s]) => s.until > now));
}

export function timeLeft(ms) {
  if (ms > 31 * 3600000) { const days = Math.ceil(ms / 86400000); return `${days} days left`; }
  return ms > 3600000 ? `${Math.ceil(ms / 3600000)} hr left` : ms === 3600000 ? "1 hr left" : `${Math.ceil(ms / 60000)} min left`;
}

// The add box uses the dashboard's capture route, so Hermes sorts the line like a voice capture.
// Where the server is, is `dashboard` in this Mac's settings, as in Overview. Nothing is built in.
export const SETTINGS = ".config/gi/settings.json";
export const NO_SERVER = `no \`dashboard\` in ~/${SETTINGS} (or it doesn't read)`;
export function dashboard(text) {
  try { const v = JSON.parse(text)?.dashboard; return typeof v === "string" && v.replace(/\/+$/, "") || null; } catch (e) { return null; }
}
export const SORTING = "Saved. Sorting, about 2 min.";
export const LATE = "Not sorted yet: still in the Inbox";
export const MAYBE = "May have been saved: check the Todoist Inbox before sending again.";
export const ADDED_SHOWN = 3;
export const GIVE_UP = 600000;

// --- the Projects tab ---------------------------------------------

export const TASKS_SHOWN = 8;
export const rowKey = (row) => row.id ?? row.name;
export const clip = (text, n) => (text.length > n ? `${text.slice(0, n - 1).trimEnd()}…` : text);
const capital = (word) => (word ? word[0].toUpperCase() + word.slice(1) : "");
export const rowArea = (row) => capital(row.area);
export const taskNote = (t) => (t.minutes ? `${t.minutes} min` : t.context ?? "");

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "12 min ago", "yesterday", a day and month. `last` is a local date, with or without a time. */
export function when(last, now) {
  if (!last) return "not worked on";
  const day = last.slice(0, 10);
  const days = Math.round((Date.parse(localDay(now)) - Date.parse(day)) / 86400000);
  if (days <= 0) {
    if (last.length === 10) return "today";
    const min = Math.max(1, Math.floor((now - new Date(last)) / 60000));
    return min < 60 ? `${min} min ago` : `${Math.floor(min / 60)} hr ago`;
  }
  if (days < 7) return days === 1 ? "yesterday" : `${days} days ago`;
  return `${MONTHS[Number(day.slice(5, 7)) - 1]} ${Number(day.slice(8))}`;
}

/** The task's own session goes through `continue`, which also hands over a held answer. */
export const sessionArgs = (s) => (s.task ? ["continue", s.task] : ["resume", s.id]);

export const whereOpen = (s) => (s.elsewhere === "app" ? "open in the Claude app" : "open elsewhere");

/** The one button of a row: Go to the session open in Herdr, else Resume the newest closed one, else start one.
 *  A session open outside Herdr can be neither shown nor resumed. */
export function rowButton(row) {
  const open = row.sessions.find((s) => s.open);
  if (open) return { label: "Go to session", args: sessionArgs(open) };
  const next = row.sessions.find((s) => !s.elsewhere);
  if (next) return { label: "Resume", args: sessionArgs(next) };
  return { label: "Start a session", args: ["begin", row.name] };
}

export const idle = (byArea) => Object.entries(byArea ?? {}).sort((a, b) => b[1] - a[1])
  .map(([area, n]) => `${capital(area)} ${n}`).join(" · ");
