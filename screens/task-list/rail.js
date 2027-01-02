// "Buttons at the left" (a switch on the Settings screen): a narrow strip beside Overview's own panel, in place of the words on top. Each button is a
// list that is always there or one of the saved views, in the order `gi buttons` keeps (none kept: the starting row). A button shows what its
// word or its view shows; "Tasks" is all the tasks, or the picked project's. With "details" set it also shows again there what was open under it.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as ask from "./ask-box.js";
import * as lib from "./lib.js";
import * as shape from "./list-shape.js";
import * as pick from "./pick.js";
import * as settingsPage from "./settings.js";

/** The one button that is lit. A saved view that has no button stands under Overview, also one of tasks. */
export function lit(view) {
  if (view.word !== "topics") return view.word;
  const { topics, views } = view, here = views.here?.project, mine = (name) => (name && views.onStrip(name) ? `view:${name}` : null);
  if (topics.allTasks && !views.on) return "tasks";
  if (here && views.there?.key === here) return views.there.work ? "tasks" : mine(views.there.name) ?? "topics";
  return (topics.allProjects && mine(views.on)) || "topics";
}

/** The buttons as they are drawn, [key, label]: without a list that isn't there today and a view that is gone. A list that was taken off and
 *  is open all the same stands at the foot until another is. */
function buttons(view) {
  const { views } = view, on = lit(view), there = { sessions: view.listSessions, mail: !view.alone };
  const out = (views.strip?.row ?? shape.START).flatMap((e) => (shape.FIXED.has(e) ? (there[e] ?? true ? [[e, shape.FIXED.get(e)]] : []) : views.onStrip(e) ? [[`view:${e}`, e]] : []));
  if (shape.FIXED.has(on) && !out.some(([key]) => key === on)) out.push([on, shape.FIXED.get(on)]);
  return out;
}

/** A name on a button: two lines of about nine letters, what is left of it cut. */
export function twoLines(name) {
  const words = String(name).split(/\s+/).filter(Boolean), out = [];
  for (const word of words) {
    if (out.length && `${out.at(-1)} ${word}`.length <= 9) out[out.length - 1] += ` ${word}`;
    else out.push(word);
  }
  const rest = out.length > 2 ? "…" : "";
  return out.slice(0, 2).map((line, n) => (line.length > 9 ? `${line.slice(0, 8)}…` : n && rest ? `${line.slice(0, 8)}…` : line));
}

/** The number under a button: what waits or is due in its list, within the pick. Messages and Mail have the word's own. */
function number(view, key) {
  if (key === "messages") return ask.newWords(view.data).trim();
  if (key === "mail") return view.mail.label.slice(4).trim();
  if (key === "jobs") return String(view.jobs.failed() || "");
  if (key === "sessions") return String(pick.sessions(view, view.allSessions.groups).find((g) => g.is === "you")?.rows.length || "");
  if (key.startsWith("view:")) return view.views.reds?.n[key.slice(5)] ?? "";
  if (!view.data) return "";
  const p = view.picked;
  const all = lib.perDraw("rail.needs", () => (p ? lib.needsByLine(view.data, view.topics.data, { gone: (l) => view.gone(l) }).get(p) ?? [] : lib.needs(view.data))); // once for both buttons
  const n = key === "tasks" ? all.filter((l) => l.kind === "task").length : all.length;
  const short = Object.keys(view.data.failed ?? {}).length; // as the word: a list that didn't load
  return n || short ? `${n}${short ? "?" : ""}` : "";
}

/** Can it be shown again? null: its list isn't read yet. A private one isn't: a button must not bring its words up by itself. */
function opens(view, { pick: id, topic }) {
  const { data } = view, glance = view.topics.data;
  if (id) {
    if (!data || !lib.wasRead(data, id)) return null;
    const marked = (glance?.projects ?? []).flatMap((p) => [...p.cards, ...p.topics.flatMap((t) => t.cards ?? [])]).some((c) => c.private && `c:${c.id}` === id);
    const c = lib.card(data, id, null);
    return !!c && !c.item?.private && !marked;
  }
  if (topic?.startsWith(lib.JOBS) || topic?.startsWith(lib.TALKPAGE) || topic?.startsWith(lib.DEC) || topic?.startsWith(lib.SESSIONPAGE)) return true;
  const t = glance && lib.topicOf(glance, topic);
  return glance ? !!t && !t.private : null;
}

/** After each reading: what is gone, answered or private now isn't kept any longer. */
export function forget(view) {
  const old = Object.entries(view.keptOpen).filter(([, was]) => opens(view, was) === false);
  for (const [key] of old) delete view.keptOpen[key];
  if (old.length) view.save();
}

/** What was open under a button, in Details again. */
function reopen(view, key) {
  const was = view.main && view.keptOpen[key];
  if (was && opens(view, was)) view.toDetails(was.pick ? { pick: was.pick, order: view.word === "topics" ? view.topics.ids() : [] } : was);
}

function press(view, key, cx) {
  if (Date.now() - view.railMoved < 500) return;
  if (key.startsWith("view:")) show(view, key.slice(5), cx);
  else go(view, key, cx);
  const was = view.main && view.keptOpen[key]?.pick;
  if (!(key.startsWith("view:") && view.cardRow.start(cx, was))) reopen(view, key);
}

/** A view's button: what the view shows. Under a picked project as on its page; a second press leaves it. */
function show(view, name, cx) {
  const { views } = view, p = view.picked;
  view.choose("topics", cx, p ? "" : name);
  if (p) {
    views.there = { key: p, name };
    view.pick = null;
  } else {
    view.topics.proj = null;
    view.topics.inside = true;
  }
  views.prepare();
  view.settle(cx);
  view.save();
  cx.notify();
}

/** Another project is picked, or none, while Tasks or a view's button is lit: it stays that. `on`: the button's key. */
export function repick(view, project, on, cx) {
  view.topics.proj = project;
  if (on !== "tasks") return show(view, on.slice(5), cx);
  view.views.there = project ? { key: project, work: true } : null;
  go(view, "tasks", cx);
}

function go(view, key, cx) {
  const { views } = view, p = view.picked, there = views.there;
  if ((key === "topics" || key === "tasks") && there && (there.work || views.onStrip(there.name))) views.there = null; // a view's button doesn't stay lit
  view.choose(key, cx);
  if (key === "tasks" && p) { // the table is of all projects: under a pick it is that project's page, with its tasks only
    views.there = { key: p, work: true };
    view.pick = null;
    views.prepare();
    view.settle(cx);
    view.save();
    cx.notify();
  }
}

/** The strip, and beside it what was drawn without it. Only the buttons scroll: "Edit" and the gear stay in sight under them. */
export function draw(view, content) {
  const t = theme(), open = view.views.shaping.box === "edit", on = open ? "" : lit(view), list = buttons(view), keys = list.map(([k]) => k).join("\n");
  if (view.railKeys !== undefined && view.railKeys !== keys) view.railMoved = Date.now(); // a press just then may have been meant for another
  view.railKeys = keys;
  const rows = v_flex().id("strip-list").w_full().flex_1().min_h(0).gap(4).overflow_y_scroll();
  const line = (words) => h_flex().w_full().flex_none().justify_center().overflow_hidden().child(div().min_w(0).truncate().child(words));
  for (const [key, name] of list) {
    const n = number(view, key), lights = key === on;
    const b = v_flex().id(`rail-${key}`).w_full().min_h(40).py(2).flex_none().items_center().justify_center().rounded(6).cursor_pointer()
      .bg(lights ? t.selected : t.background).text_color(lights ? t.foreground : t.muted).hover((s) => s.bg(t.raised)).text_size(10.5)
      .children(twoLines(name).map(line))
      .child(div().h(14).flex_none().font_semibold().text_color(key === "messages" ? t.accent : key === "mail" ? t.dim : t.blocked).child(n))
      .on_click((e, cx) => { if (!(e?.click_count > 1)) press(view, key, cx); });
    if (lights) b.font_semibold();
    rows.child(b);
  }
  const edit = h_flex().id("strip-edit").w_full().h(28).flex_none().justify_center().items_center().rounded(6).cursor_pointer().text_size(10.5).text_color(t.dim)
    .hover((s) => s.bg(t.raised)).child("Edit").on_click((e, cx) => { if (!(e?.click_count > 1)) view.editButtons(cx); });
  const gear = v_flex().id("gear").w_full().min_h(34).flex_none().justify_center().items_center().rounded(6).cursor_pointer().text_size(10.5)
    .bg(open ? t.selected : t.background).text_color(open ? t.foreground : t.dim).hover((s) => s.bg(t.raised))
    .child(div().text_size(13).child("⚙")).child(div().child("Settings")).on_click((e, cx) => { if (!(e?.click_count > 1)) settingsPage.press(view, cx); });
  const strip = v_flex().id("rail").w(58).flex_none().h_full().pt(8).pb(6).px(3).gap(4).border_r(1).border_color(t.border).child(rows);
  if (view.desk) strip.child(v_flex().id("front-desk").w_full().min_h(34).flex_none().justify_center().items_center().rounded(6).cursor_pointer().text_size(10.5)
    .border(1).border_color(t.border).text_color(t.foreground).hover((s) => s.bg(t.raised))
    .children(twoLines(view.desk).map(line)).on_click((e, cx) => { if (!(e?.click_count > 1)) view.openDesk(cx); }));
  strip.child(edit).child(gear);
  return h_flex().size_full().bg(t.background).text_color(t.foreground).child(strip).child(v_flex().flex_1().min_w(0).h_full().child(content));
}
