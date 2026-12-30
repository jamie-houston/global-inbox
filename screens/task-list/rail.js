// "Buttons at the left" (a switch in Edit views): a narrow strip beside Overview's own panel, in place of the words on top. A button does
// what its word does; "Work" is all the tasks, or the picked project's. With "details" set it also shows again there what was open under it.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as ask from "./ask-box.js";
import * as lib from "./lib.js";
import * as pick from "./pick.js";

const buttons = (view) => [["topics", "Overview"], view.listSessions && ["sessions", "Sessions"], ["tasks", "Work"], ["messages", "Messages"], !view.alone && ["mail", "Mail"]].filter(Boolean);

/** The one button that is lit. A saved view stands under Overview, also one of tasks. */
export function lit(view) {
  if (view.word !== "topics") return view.word;
  const { topics, views } = view;
  if (topics.allTasks && !views.on) return "tasks";
  return views.there?.work && views.there.key === views.here?.project ? "tasks" : "topics";
}

/** The number under a button: what waits or is due in its list, within the pick. Messages and Mail have the word's own. */
function number(view, key) {
  if (key === "messages") return ask.newWords(view.data).trim();
  if (key === "mail") return view.mail.label.slice(4).trim();
  if (key === "sessions") return String(pick.sessions(view, view.allSessions.groups).find((g) => g.rows[0].state === "waits")?.rows.length || "");
  if (!view.data) return "";
  const p = view.picked;
  const all = lib.perDraw("rail.needs", () => (p ? lib.needsByLine(view.data, view.topics.data, { gone: (l) => view.gone(l) }).get(p) ?? [] : lib.needs(view.data))); // once for both buttons
  const n = key === "tasks" ? all.filter((l) => l.kind === "task").length : all.length;
  const short = key === "topics" && !p && Object.keys(view.data.failed ?? {}).length; // as the word: a list that didn't load
  return n || short ? `${n}${short ? "?" : ""}` : "";
}

/** What was open under a button, in Details again; one that is gone or answered opens nothing. */
function reopen(view, key) {
  const was = view.main && view.keptOpen[key];
  if (!was) return;
  if (was.pick) {
    if (lib.card(view.data, was.pick, null)) view.toDetails({ pick: was.pick, order: view.word === "topics" ? view.topics.ids() : [] });
  } else if (was.topic === lib.JOBS || was.topic?.startsWith(lib.TALKPAGE) || was.topic?.startsWith(lib.DEC) || lib.topicOf(view.topics.data, was.topic)) view.toDetails(was);
}

function press(view, key, cx) {
  if (Date.now() - view.railMoved < 500) return;
  const { views } = view, p = view.picked;
  if (views.there?.work) views.there = null;
  view.choose(key, cx);
  if (key === "tasks" && p) { // the table is of all projects: under a pick it is that project's page, with its tasks only
    views.there = { key: p, work: true };
    view.pick = null;
    views.prepare();
    view.settle(cx);
    view.save();
    cx.notify();
  }
  reopen(view, key);
}

/** The strip, and beside it what was drawn without it. */
export function draw(view, content) {
  const t = theme(), on = lit(view), list = buttons(view), keys = list.map(([k]) => k).join();
  if (view.railKeys !== undefined && view.railKeys !== keys) view.railMoved = Date.now(); // a press just then may have been meant for another
  view.railKeys = keys;
  const strip = v_flex().id("rail").w(58).flex_none().h_full().pt(8).px(3).gap(4).border_r(1).border_color(t.border);
  for (const [key, label] of list) {
    const n = number(view, key), lights = key === on;
    const b = v_flex().id(`rail-${key}`).w_full().h(40).flex_none().items_center().justify_center().rounded(6).cursor_pointer()
      .bg(lights ? t.selected : t.background).text_color(lights ? t.foreground : t.muted).hover((s) => s.bg(t.raised)).text_size(10.5)
      .child(div().child(label))
      .child(div().h(14).flex_none().font_semibold().text_color(key === "messages" ? t.accent : key === "mail" ? t.dim : t.blocked).child(n))
      .on_click((_e, cx) => press(view, key, cx));
    if (lights) b.font_semibold();
    strip.child(b);
  }
  return h_flex().size_full().bg(t.background).text_color(t.foreground).child(strip).child(v_flex().flex_1().min_w(0).h_full().child(content));
}
