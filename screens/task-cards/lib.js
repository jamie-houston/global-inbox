// What the card panel shows, with no UI in it. Tested by tests/test_cards.mjs.
// Everything here only reshapes `task-session cards`: groups, counts and allowed actions are the router's.

export const GROUPS = [["blocked", "Blocked on you"], ["running", "Running"], ["touched", "Touched today"], ["history", "History"]];
export const ITEM_GROUPS = [["needs", "Needs you"], ["running", "Running"], ["done_today", "Done today"], ["other", "Other"]];
const KIND_WORDS = { question: "question", plan: "plan", step: "subtask for you", task: "task due", closed: "closed" };

export const chipText = (kind, n) => `${n} ${KIND_WORDS[kind] ?? kind}${n > 1 && !KIND_WORDS[kind]?.includes(" ") ? "s" : ""}`;
export const chips = (counts) => Object.entries(counts ?? {}).map(([k, n]) => chipText(k, n));

export const clip = (text, n) => (text.length > n ? `${text.slice(0, n - 1)}…` : text);

/** The dot's colour in Herdr's theme. The plain ANSI colours, so green is green: the theme's own `working` is amber here.
 *  Red stopped on the owner, green working, yellow idle, grey ended. */
export const DOT = { green: "ansi2", red: "ansi1", yellow: "ansi3", grey: "dim" };

/** The left panel: the front desk card, then four groups of small project cards. */
export function panel(data) {
  const byId = new Map(data.projects.map((p) => [p.id, p]));
  // a card whose group this panel doesn't know goes under History, never dropped
  const known = new Set(GROUPS.map(([key]) => key));
  const strays = Object.entries(data.groups).filter(([key]) => !known.has(key)).flatMap(([, ids]) => ids);
  const idsFor = (key) => [...(data.groups[key] ?? []), ...(key === "history" ? strays : [])];
  return {
    front: { id: data.front_desk.id, name: data.front_desk.name, needs: data.front_desk.needs, chips: chips(data.front_desk.chips), snoozed: data.front_desk.snoozed ?? 0 },
    groups: GROUPS.map(([key, title]) => ({
      key, title,
      cards: idsFor(key).map((id) => byId.get(id)).filter(Boolean).map((p) => ({
        id: p.id, name: p.name, needs: p.needs, chips: chips(p.chips), last: p.last_line ?? "", snoozed: p.snoozed ?? 0,
        dots: p.sessions.map((s) => s.dot),
      })),
    })).filter((g) => g.key !== "history" || g.cards.length),
    asOf: data.tasks_as_of,
  };
}

export const SNOOZES = [["1 hour", "hour"], ["Tomorrow", "day"], ["1 week", "week"], ["1 month", "month"]];

/** `task-session` arguments for each button a card can have. null: nothing to run from here.
 *  `choice` is a button's value, or the typed words for answer, change and discuss. */
export function command(item, action, choice) {
  const key = item.key, task = item.task;
  const words = typeof choice === "string" ? choice.trim() : "";
  switch (action) {
    case "snooze": return choice ? ["snooze", item.id, choice] : null;
    case "unsnooze": return ["unsnooze", item.id];
    case "backlog": return ["not-now", task]; // moves an undated task to the backlog; offered only where that works
    case "change": return words ? ["answer", key, `Change: ${words}`] : null;
    case "discuss": case "talk": // words to the session that asked (a question or plan) or to the task's own session
      return key ? ["talk", key, words] : task ? ["talk-task", task, words] : null; // words or none
    case "approve": return ["answer", key, "Approved"];
    case "answer": return words ? ["answer", key, words] : null; // a choice button or typed words
    case "go": return task ? ["continue", task] : null;
    case "done": return ["done", task];
    default: return null;
  }
}

/** The choices a question card shows as buttons. */
export function choices(item) {
  if (item.ask === "yesno") return [["Yes", "yes"], ["No", "no"]];
  if (item.ask === "todo") return [["It works", "it works"]];
  if (item.ask === "choose") return item.choices.map((c) => [c, c]);
  return [];
}

export const BUTTONS = { approve: "Approve", snooze: "Snooze", backlog: "Move to backlog", go: "Go to session", done: "Done" };

/** Does this item take a typed answer (a question or a plan)? Every open item can be discussed. */
export const takesAnswer = (item) => item.actions.some((a) => a === "answer" || a === "change");

/** The one card, whatever its kind: title, text, then three rows in a fixed order, fed only by the item's data.
 *  1. its own answers: a question's choices, Approve, It works, Done
 *  2. words: a box with Send (and Change on a plan), where an answer makes sense; the box also feeds Discuss
 *  3. the standard actions, always in this order and with these words: Discuss, Snooze, Go to session, Move to backlog
 *  The router decides which actions an item allows; this only orders and words them. A closed item has none. */
export function cardRows(item) {
  const has = (a) => item.actions.includes(a);
  const answers = [...choices(item).map(([label, value]) => ({ id: `c-${label}`, label, action: "answer", value, strong: true }))];
  if (has("approve")) answers.push({ id: "approve", label: "Approve", action: "approve", strong: true });
  if (has("done")) answers.push({ id: "done", label: "Done", action: "done" });
  const open = item.actions.length > 0;
  const words = open ? { send: takesAnswer(item), change: has("change") } : null;
  const standard = [];
  if (has("discuss") || has("talk")) standard.push({ id: "discuss", label: "Discuss", action: "discuss" });
  if (has("snooze")) standard.push({ id: "snooze", label: "Snooze", action: "snooze" });
  if (has("go")) standard.push({ id: "go", label: "Go to session", action: "go" });
  if (has("backlog")) standard.push({ id: "backlog", label: "Move to backlog", action: "backlog" });
  return { answers, words, standard };
}

/** The slide-out for one card. `id` of the front desk lists every project's items. */
export function pane(data, id) {
  const front = id === data.front_desk.id;
  const card = front ? null : data.projects.find((p) => p.id === id);
  if (!front && !card) return null;
  const mine = data.items.filter((i) => front || i.project === id);
  return {
    id, title: front ? data.front_desk.name : card.name,
    last: front ? "" : card.last_line ?? "",
    snoozed: (data.snoozed ?? []).filter((h) => front || h.project === id),
    sessions: front ? [] : card.sessions.map((s) => ({ id: s.id, title: s.title, dot: s.dot, task: s.task, open: s.open })),
    groups: ITEM_GROUPS.map(([key, title]) => ({ key, title, items: mine.filter((i) => i.group === key) }))
      .filter((g) => g.items.length),
  };
}
