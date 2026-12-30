// The issues and pull requests on a topic's page. The topics' list has their ids only; `task-session topic-items NAME` says how they are, asked while the
// page is open. What it said stays here, in memory: a private source has no copy anywhere else.
import { ago } from "./lib.js";

export const EVERY = 5 * 60000; // ms between readings of an open page
const KINDS = { pr: "PR", issue: "Issue", task: "Task", story: "Story", mail: "Mail" };
const TURNS = { me: "your turn", other: "their turn" };

const MOST = 120; // characters of another's words on a line
const short = (words) => (words.length > MOST ? `${words.slice(0, MOST - 1)}…` : words);
/** The address to open, or "": only https, with no name or password in it. */
function opens(found) {
  try {
    const url = new URL(found);
    return url.protocol === "https:" && !url.username && !url.password ? url.href : "";
  } catch { return ""; }
}

/** What was read now, and of what couldn't be read the words of before, with their age. */
export function kept(got, before) {
  const old = new Map((before?.items ?? []).filter((i) => i.seen && got.problems.some((p) => i.ref.startsWith(`${p.source}:`))).map((i) => [i.ref, i]));
  return { ...got, items: got.items.map((i) => (i.seen ? i : old.get(i.ref) ?? i)) };
}

/** What the line of an issue can be pressed to do, or nothing: only an issue, and only what its source says may be done now. */
function pressOf(i) {
  const what = i.kind === "issue" && i.state !== "gone" && ["done", "reopen"].find((w) => Object.hasOwn(i.can ?? {}, w));
  return what ? { what, label: what === "done" ? "Close" : "Reopen", version: i.version } : undefined;
}

/** What `items` is called with for a press. `id`: of the press, so that the same one twice is done once. None of the issue's words goes along. */
export function pressArgs({ ref, what, value, version }, id) {
  return [what, ref, ...(value?.reason ? [`reason=${value.reason}`] : []), ...(version ? [`--version=${version}`] : []), `--press=${id}`, "--json"];
}

const UNSURE = "It isn't known whether this was done. The line shows what was read since; nothing is sent again by itself.";
const NOTHING = { "changed meanwhile": "it changed since this page read it. It is read again: look, and press again", "surely not sent": "it couldn't be reached" };

/** What to say under the line after a press, from what `items` gave: {words, bad, undo}. */
export function pressSaid(press, r) {
  let got = null;
  try { got = JSON.parse(r.stdout); } catch { /* it gave no answer of its own */ }
  if (got?.outcome === "done") return { words: press.what === "done" ? "Closed." : "Reopened.", bad: false, undo: got.undo ? { ref: press.ref, ...got.undo } : undefined };
  const other = got?.outcome === "surely not sent" && got.why && got.why !== "not reachable" ? got.why : ""; // such as "not signed in"
  if (got && got.outcome !== "unsure") return { words: `Nothing was changed: ${other || (NOTHING[got.outcome] ?? got.why ?? "it can't be done")}.`, bad: true };
  const own = String(r?.stderr ?? "").trim(); // `items` stopped before it sent anything
  return { words: !got && own.startsWith("Nothing was changed") ? own.split("\n")[0] : UNSURE, bad: true };
}

/** The list as it is drawn: null without items. `held`: the topic's ids; `got`: what was last read; `error`: why the command itself failed. */
export function itemsView(held, { got, error } = {}, now = Date.now()) {
  if (!held?.length) return null;
  const by = new Map((got?.items ?? []).map((i) => [i.ref, i])), said = held.map((h) => by.get(h.ref) ?? h), seen = said.filter((i) => i.seen).map((i) => i.seen);
  const when = (s) => { const a = ago(new Date(s * 1000).toISOString(), now); return a === "now" ? "read just now" : `read ${a} ago`; };
  const newest = Math.max(0, ...seen), one = new Set(seen.map(when)).size === 1; // one age stands in the head, several at their lines
  const rows = said.map((i) => {
    const id = i.ref.slice(i.ref.indexOf(":") + 1), url = opens(i.url);
    if (!i.seen) return { ref: i.ref, title: id, says: "", id: "", url, dot: "grey", when: "" };
    const gone = i.state === "gone", turn = TURNS[i.turn];
    const open = !gone && i.state !== "done" && !i.private && !held.find((h) => h.ref === i.ref)?.private;
    const press = pressOf(i);
    return { ref: i.ref, ...(open && { open }), ...(press && { press }), title: short(i.title || id), says: short([gone ? "Gone, or no longer visible to you" : i.says || i.state, [turn, i.why].filter(Boolean).join(": ")].filter(Boolean).join(" · ")),
      id: gone ? "" : `${KINDS[i.kind] ?? i.kind} ${id}`, url, dot: i.turn === "me" ? "red" : i.state === "done" || gone ? "ring" : "grey", when: one ? "" : when(i.seen) };
  });
  const notes = error ? [`These can't be read now: ${error}`] : (got?.problems ?? []).map((p) => `${p.source} can't be read now: ${p.why}.${rows.some((r) => r.says) ? " This is how it was." : ""}`);
  return { rows, notes, when: got || error ? (newest && one ? when(newest) : "") : "reading…" };
}
