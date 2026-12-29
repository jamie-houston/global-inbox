// What the pane shows of the recorded questions, with no UI and no Herdr in it.

/** Recorded questions under a filter: `{ task }` for one card's label. The Projects tab adds `project` here. */
export const matches = (q, filter) => !filter?.task || q.task === filter.task;

/** By task, in the order asked, then "Projects" for those with no task. */
export function groups(list, filter) {
  const byTask = new Map(), projects = [];
  for (const q of list.filter((x) => matches(x, filter))) {
    if (!q.task) { projects.push(q); continue; }
    if (!byTask.has(q.task)) byTask.set(q.task, { title: q.title ?? q.project ?? q.task, items: [] });
    byTask.get(q.task).items.push(q);
  }
  return [...byTask.values(), ...(projects.length ? [{ title: "Projects", items: projects }] : [])];
}

/** A prose question from a task's own session that is also recorded (`task-session ask`) is the same
 *  question: only the recorded card stays. */
export function unrecorded(asks, list, terminals) {
  const recorded = new Set(list.map((q) => q.task).filter(Boolean));
  const label = new Map(terminals.map((t) => [t.address, t.labels?.todoist]));
  return asks.filter((a) => !(a.delivery === "send" && !a.stopped && recorded.has(label.get(a.address))));
}

/** The buttons of a recorded question: [label on the button, what is saved]. */
export function answers(q) {
  if (q.kind === "yesno") return [["Yes", "yes"], ["No", "no"]];
  if (q.kind === "todo") return [["It works", "it works"]];
  if (q.kind === "choose") return q.choices.map((c) => [c, c]);
  return [];
}

/** Vault text on a card: `[[a note]]` and `[[a note|words]]` read as their words. */
export const plain = (s) => (s ?? "").replace(/\[\[(?:[^\]|]*\|)?([^\]]*)\]\]/g, "$1");

export const oneLine = (s, n = 90) => {
  const t = (s ?? "").replace(/\s+/g, " ").trim();
  return t.length > n ? `${t.slice(0, n - 1)}…` : t;
};
