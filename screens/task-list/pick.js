// "Pick a project once" (a switch on the Settings screen): the project whose page is open (`topics.proj`) also counts under the other words.
// There is no second thing to keep: pressing a project picks it, and All projects, ✕ or "‹ Projects" clears it. Mail and Search stay whole.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";
import * as rail from "./rail.js";

/** The picked project's label, or null. A page of an area or of no project is no pick. Details narrows nothing. */
export function picked(view) {
  const p = view.topics.proj;
  return view.pickOne && view.mod !== lib.DETAILS && p && !p.startsWith("area:") && p !== "Private" ? p : null;
}

/** The "whose" Messages goes by under a pick. */
export const whoseOf = (view, p) => ({ kind: "project", value: lib.place(view.data ?? {}, p).projectId });

/** The projects of the left list, by the names they have there. */
const rows = (view) => lib.perDraw("pick.rows", () => Object.values(lib.leftSide(view.data ?? {}, view.topics.data, { gone: (l) => view.gone(l) }).rows).filter((r) => !r.byArea && r.key));
/** From the record's own lines: the left list is made only for one they don't have, or a draw would go through what waits twice over. */
const named = (view, p) => view.topics.data?.lines?.find((l) => l.project === p);
const nameOf = (view, p) => named(view, p)?.name ?? rows(view).find((r) => r.key === p)?.name ?? p;

/** A project chosen in Messages' Filter is the pick; anything else chosen there ends it. Gives back the "whose" to keep. */
export function fromWhose(view, w) {
  const found = w.kind === "project" && rows(view).find((r) => whoseOf(view, r.key).value === w.value);
  if (found) view.topics.proj = found.key;
  else if (picked(view)) view.topics.proj = null;
  return found ? lib.ALL : w;
}

/** Messages of the pick: Filter's "whose" lets a question from the box through until it is opened, here only one of no other project. */
export function messages(view, list) {
  const p = picked(view);
  if (!p) return list;
  const id = whoseOf(view, p).value;
  return list.filter((m) => !m.project || lib.place(view.data, m.project).projectId === id);
}

/** Sessions of the pick. A private one only if it stands on that project's page. */
export function sessions(view, groups) {
  const p = picked(view);
  if (!p) return groups;
  return groups.map((g) => ({ ...g, rows: g.rows.filter((e) => e.project === p && (!e.private || e.onPage)) })).filter((g) => g.rows.length);
}

/** How much in the open list is for the user and outside the pick. */
function more(view, p) {
  if (view.word === "sessions") {
    const mine = sessions(view, view.allSessions.groups).find((g) => g.rows[0].state === "waits")?.rows.length ?? 0;
    return view.allSessions.waits - mine;
  }
  if (view.word === "messages") {
    const fresh = (list) => globalThis.viewRules.talkHeads(list).filter((m) => m.fresh).length; // talks, as the list's blue dots
    return fresh(lib.messagesOf(view.data, view.talk, lib.ALL)) - fresh(view.messages());
  }
  let n = 0;
  for (const [key, list] of lib.needsByLine(view.data, view.topics.data, { gone: (l) => view.gone(l) })) if (key !== p) n += list.length;
  return n;
}

/** A project that is gone or renamed ends the pick, and says so. Only a whole reading can tell. */
export function check(view) {
  const p = picked(view), data = view.data, glance = view.topics.data;
  if (!p || !glance?.lines?.length || !data?.cards || view.topics.error || Object.keys(data.failed ?? {}).length) return;
  if (glance.lines.some((l) => l.project === p) || lib.leftSide(data, glance).rows[p]) return;
  view.topics.proj = null;
  view.topics.open = null;
  view.topics.inside = false;
  view.pickGone = p; // said in the line's second row, which is there already: nothing moves down under a press
  view.movedAt = view.shiftedAt = Date.now();
}

function set(view, key, cx) {
  view.choosingPick = false;
  view.pickGone = null;
  view.topics.open = null; // a topic of the last project doesn't stay under the new one
  const lit = view.railed && !view.sought ? rail.lit(view) : "";
  if (lit === "tasks" || lit.startsWith("view:")) return rail.repick(view, key, lit, cx);
  if (view.word === "topics" && !view.sought) view.topics.show(null, cx, key, true);
  else {
    view.topics.proj = key;
    view.save();
    cx.notify();
  }
}

/** The red line's press: everything, so an area in Messages' Filter and a view under Projects go too. */
function showAll(view, cx) {
  set(view, null, cx);
  if (view.word === "messages") view.setWhose(lib.ALL, cx);
  if (view.word !== "topics") return;
  view.choose("topics", cx);
  view.topics.inside = true; // narrow: all that waits, not the list of projects
  view.save();
}

/** The line under the words, and under it its second line, which keeps its room whatever it says: no list moves when the number does. */
export function line(view) {
  if (!view.pickOne || !view.data) return null;
  const t = theme(), p = picked(view), name = p && nameOf(view, p);
  if (p) view.pickGone = null; // the next pick, wherever it was made: that the last one is gone was said
  const box = v_flex().px(10).pb(4).gap(2);
  const top = h_flex().gap(6).items_center().w_full().min_w(0)
    .child(view.button("pick-open", p ? `Project: ${lib.clip(name, 30)} ▾` : "All projects ▾", (cx) => { view.choosingPick = !view.choosingPick; cx.notify(); }, !!view.choosingPick));
  if (p) top.child(view.button("pick-clear", "✕", (cx) => set(view, null, cx)));
  box.child(top);
  if (view.choosingPick) {
    const list = [...rows(view)].sort((a, b) => a.name.localeCompare(b.name)), keys = list.map((r) => r.key).join("\n");
    if (view.pickKeys !== undefined && view.pickKeys !== keys) view.pickMoved = Date.now();
    view.pickKeys = keys;
    const press = (key) => (cx) => { if (!(Date.now() - view.pickMoved < 500)) set(view, key, cx); };
    box.child(h_flex().flex_wrap().gap(6).child(view.button("pick-all", "All projects", press(null), !p))
      .children(list.map((r) => view.button(`pick-${r.key}`, lib.clip(r.name, 30), press(r.key), r.key === p))));
  } else view.pickKeys = undefined;
  const slot = h_flex().id("pick-else").h(24).flex_none().w_full().min_w(0).items_center();
  const says = (words) => slot.child(div().min_w(0).truncate().text_size(11.5).text_color(t.dim).child(words));
  if (p) {
    if (view.sought) says(`Search looks everywhere, not only in ${name}.`);
    else if (view.word === "mail") says("Mail belongs to no project, so all of it is here.");
    else if (view.word === "messages" ? view.data.said : view.topics.data) {
      const n = more(view, p);
      if (n) slot.child(view.button("pick-more", `${n} more for you ${view.narrow ? "elsewhere" : "in other projects"}. Show all`, (cx) => showAll(view, cx)).text_color(t.blocked));
      else if (!Object.keys(view.data.failed ?? {}).length) says("Nothing else waits for you in other projects."); // a list that didn't load may hold some
    }
  }
  else if (view.pickGone) says(`“${view.pickGone}” is gone or has another name, so no project is picked now.`);
  return box.child(slot);
}
