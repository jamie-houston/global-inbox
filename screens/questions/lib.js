// What the Questions cards decide, with no UI and no Herdr in it.

/** A session started by another one, which is not itself an orchestrator: its questions go to its
 *  orchestrator, so it gets a card only for a permission dialog. */
export const isWorker = (t) => Boolean(t.parent) && !/(-orch|boss)$/i.test(t.name ?? "");

/** May this terminal's state become a card? `report` is its status report. */
export const wanted = (t, status, report) => !isWorker(t) || (status === "blocked" && report?.kind === "permission");

const OPEN = ["pending", "sending", "failed"];

/** Session cards that are waiting. A prose question from a task's own session that is also recorded
 *  (`task-session ask`) is the same question: only the recorded card stays. */
export function liveCards(asks, stored, terminals) {
  const recorded = new Set((stored ?? []).map((q) => q.task).filter(Boolean));
  const label = new Map(terminals.map((t) => [t.address, t.labels?.todoist]));
  return asks.filter((a) => OPEN.includes(a.state)
    && !(a.delivery === "send" && !a.stopped && recorded.has(label.get(a.address))));
}

export const count = (live, stored) => live.filter((a) => !a.folded).length + (stored?.length ?? 0);

/** The buttons of a recorded question: [label on the button, what is saved]. */
export function answers(q) {
  if (q.kind === "yesno") return [["Yes", "yes"], ["No", "no"]];
  if (q.kind === "todo") return [["It works", "it works"]];
  if (q.kind === "choose") return q.choices.map((c) => [c, c]);
  return [];
}

export const where = (q) => q.project ?? q.title ?? q.task ?? "";

/** Vault text on a card: `[[a note]]` and `[[a note|words]]` read as their words. */
export const plain = (s) => (s ?? "").replace(/\[\[(?:[^\]|]*\|)?([^\]]*)\]\]/g, "$1");

const one = (s) => (s ?? "").replace(/\s+/g, " ").trim();
export const oneLine = (s, n = 90) => { const t = one(s); return t.length > n ? `${t.slice(0, n - 1)}…` : t; };
