// How mail is grouped and worded, with no UI in it. Tested by tests/test_email.mjs. The old Email panel shows the same: its
// `groups.js` is a link to this file, until that panel goes.

// REC, APPROVE, OTHER, LEVELS and build() are copies of the Review page's (hermes/dashboard-build.py).
// tests/test_email.mjs runs both on one fixture, so a change there shows up here.
export const REC = { archive: "Archive", read: "I’ve read it, archive", trash: "Trash", task: "Make a task",
  keep: "Keep in inbox", made: "Keep the task" };
export const HINT = { done: "Already out of your inbox. This only clears the card.", read: "Worth reading first: click the title.",
  task: "Adds a backlog task. The email stays where it is.",
  made: "The task is already in Todoist. Drop closes it there as “dropped”, not done, and archives the email." };
export const APPROVE = { archive: "archive", read: "archive", trash: "trash", task: "task", keep: "keep", made: "ok" };
export const OTHER = [["archive", "Archive"], ["trash", "Trash"], ["task", "Make a task"], ["keep", "Keep in inbox"]];
export const LEVELS = [["now", "Now"], ["know", "Worth knowing"], ["routine", "Routine"]];
const RANK = { now: 0, know: 1, routine: 2 };

export const flatten = (data) => data.groups.flatMap((g) => g.items.map((i) => ({ ...i, group: g.group })));

/** Puts items back into the server's answer (an undo of mail a refresh has already dropped). */
export function restore(data, items) {
  return { ...data, groups: data.groups.map((g) => {
    const have = new Set(g.items.map((i) => i.id));
    return { ...g, items: [...g.items, ...items.filter((i) => i.group === g.group && !have.has(i.id))] };
  }) };
}

// Repeats share a card: one sender with the same subject (numbers and Re:/Fwd: ignored), or one thread. Routine mail
// from one sender with one recommendation shares one too. An email that already has its task is one card with it.
const subj = (t) => t.toLowerCase().replace(/^ *((re|fw|fwd) *: *)+/, "").replace(/[^a-z]+/g, " ").trim();

export function build(all) {
  const at = (i) => Date.parse(i.sent || i.added) || 0;
  const by = {}, dated = {};
  const items = [...all].sort((a, b) => RANK[a.level] - RANK[b.level] || at(b) - at(a));
  const cards = [];
  for (const i of items) if (i.group === "dated") cards.push(dated[i.id] = { items: [i] });
  for (const i of items) {
    if (i.group === "dated") continue;
    const own = dated["dated:" + i.id];
    if (own) { own.items.push(i); continue; }
    const s = subj(i.title), keys = ["thread " + i.link];
    if (i.addr && s) keys.push("subject " + i.addr + " " + s);
    if (i.addr && i.level === "routine") keys.push("routine " + i.addr + " " + i.rec);
    let c = keys.map((k) => by[k]).find(Boolean);
    if (c) c.items.push(i); else cards.push(c = { items: [i] });
    for (const k of keys) by[k] = by[k] || c;
  }
  const top = (c) => c.items[0];
  cards.sort((a, b) => RANK[top(a).level] - RANK[top(b).level] || at(top(b)) - at(top(a)));
  return cards;
}

export const TYPES = { receipt: "Receipts", delivery: "Deliveries", promo: "Promos", newsletter: "Newsletters",
  account: "Account notices" };

// One button may decide a card only when every email on it is the same type with the same archive or trash call.
function batchKey(card) {
  const [top] = card.items;
  if (top.level !== "routine" || !TYPES[top.type] || (top.rec !== "archive" && top.rec !== "trash")) return null;
  const same = card.items.every((i) => i.group !== "dated" && i.level === "routine" && i.type === top.type && i.rec === top.rec);
  return same ? `${top.type} ${top.rec}` : null;
}

/** [{ level, name, batches: [{key, name, action, label, items, cards}], cards }] for the levels that have mail.
 *  `later` lists item ids sent to the end of their level; `failed` cards stay out of batches so their error shows. */
export function sections(cards, later = [], failed = new Set()) {
  const turn = (c) => Math.max(-1, ...c.items.map((i) => later.indexOf(i.id)));
  return LEVELS.map(([level, name]) => {
    const mine = cards.filter((c) => c.items[0].level === level).sort((a, b) => turn(a) - turn(b));
    const found = new Map();
    for (const c of mine) {
      const key = !c.items.some((i) => failed.has(i.id)) && batchKey(c);
      if (key) found.set(key, [...(found.get(key) ?? []), c]);
    }
    const batches = [...found].filter(([, list]) => list.length > 1).map(([key, list]) => {
      const items = list.flatMap((c) => c.items);
      const { type, rec } = items[0];
      const done = rec === "archive" && items.every((i) => i.group === "archived");
      return { key, name: TYPES[type], action: APPROVE[rec], items, cards: list,
        label: done ? `Leave ${items.length} archived` : `${REC[rec]} ${items.length}` };
    });
    const inBatch = new Set(batches.flatMap((b) => b.cards));
    return { level, name, batches, cards: mine.filter((c) => !inBatch.has(c)) };
  }).filter((s) => s.batches.length || s.cards.length);
}

const done = (card) => card.items[0].rec === "archive" && card.items.every((i) => i.group === "archived");
export const primaryLabel = (card) => (done(card) ? "Leave archived" : REC[card.items[0].rec]);
/** The short line under the buttons, where a button's words aren't enough. */
export const hint = (card) => HINT[done(card) ? "done" : card.items[0].rec] ?? "";

/** The Gmail labels on any email of the card. */
export const chips = (card) => [...new Set(card.items.flatMap((i) => i.labels ?? []))].sort();

/** A choice other than the recommendation is logged as a one-off, and may be offered as a rule. */
export const overrides = (item, action) => item.group !== "dated" && !!item.addr && action !== APPROVE[item.rec];

export const PAST = { archive: "Archived", trash: "Trashed", task: "Made a task", keep: "Kept" };
export const ALWAYS = { archive: "Always archive", trash: "Always trash", task: "Always make a task for",
  keep: "Always keep" };

export function defaultSubject(title) {
  const t = title.replace(/^ *((re|fw|fwd) *: *)+/i, "");
  const head = t.split(/ *[^ ]*[0-9…]/)[0].trim();
  return head.length > 2 ? head : t.trim();
}

export const matching = (titles, mode, text) => (mode === "subject"
  ? titles.filter((t) => t.toLowerCase().includes(text.trim().toLowerCase())) : titles);

export const ruleOk = (mode, text, title) => mode === "sender"
  || (text.trim().length > 2 && title.toLowerCase().includes(text.trim().toLowerCase()));

// Mail text is untrusted: a link is opened only if it is one of these.
export const mailLink = (url) => (String(url ?? "").startsWith("https://mail.google.com/") ? url : null);
export const unsubLink = (url) => (/^(https:|mailto:)/.test(String(url ?? "")) ? url : null);

/** What the card offers for unsubscribing: {done} | {id} for one click | {url, label} | null. */
export function unsub(card) {
  const has = (kind) => card.items.find((i) => i.unsub && i.unsub.kind === kind);
  if (card.items.some((i) => i.unsub && i.unsub.done)) return { done: true };
  const one = has("oneclick");
  if (one) return { id: one.id };
  const link = has("page") || has("mail");
  const url = link && unsubLink(link.unsub.url);
  return url ? { url, label: link.unsub.kind === "mail" ? "Unsubscribe by email" : "Unsubscribe page ↗" } : null;
}

export function age(ms) {
  const min = Math.floor(ms / 60000);
  return min < 1 ? "under a minute" : min < 60 ? `${min} min` : `${Math.floor(min / 60)} hr`;
}
