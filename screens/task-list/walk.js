// The walk-through of a new install: a few pages, once, and again from "Show me around" on the Settings screen. `install.sh` leaves a mark on a
// first install only; it holds the page (0: not opened yet) until Done or Skip all. What can be picked here is drawn by the Settings screen's
// own parts, so there is one switch and one place its choice is kept. The examples are drawn and made up: nothing has to be cleaned up.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { home, readTextFile, theme } from "herdr";
import * as settingsPage from "./settings.js";

const MARK = ".local/share/overview/walk.json";

export const open = (view) => !!view.walk;

/** As Overview opens: the walk-through of a first install, where it was left. A first install starts with the buttons at the left. */
export function look(view, cx) {
  cx.spawn(async (cx) => {
    let page;
    try { page = JSON.parse(await readTextFile(`${home()}/${MARK}`))?.page; } catch { return; } // no mark: not a first install, or it ended
    if (!Number.isInteger(page)) return;
    await view.lookAlone(); // it says which pages there are
    if (!page) view.showRail(true, cx);
    show(view, cx, page || 1);
  });
}

export function show(view, cx, page = 1) {
  view.views.shaping.shut(cx);
  view.endSearch(cx, false);
  view.settingSaid = null;
  settingsPage.read(view, cx); // the folders
  turn(view, cx, page);
}

const pages = (view) => PAGES.filter(([, , only]) => !only || view.alone);

function turn(view, cx, page) {
  view.walk = { page: Math.min(Math.max(page, 1), pages(view).length) };
  view.views.shaping.said = null; // the last page's Undo
  view.notice = null;
  keep(view, cx, String(view.walk.page));
  cx.notify();
}

/** Into the mark, one write after the other. Without a mark (Show me around) nothing is written. */
function keep(view, cx, page) {
  view.walkKept = (view.walkKept ?? Promise.resolve()).then(() => view.session(["walk", page])).catch(() => {});
  cx.spawn(async () => { await view.walkKept; });
}

function end(view, cx) {
  view.walk = null;
  view.views.shaping.said = null;
  keep(view, cx, "done");
  cx.notify();
}

const para = (words, color) => {
  const p = div().w_full().min_w(0);
  return (color ? p.text_color(color) : p).child(words);
};

/** A drawn example: [title, what stands under it, its color]. */
function example(name, rows, t) {
  const box = v_flex().w_full().border(1).border_color(t.border).rounded(8).bg(t.surface)
    .child(div().w_full().px(10).py(4).text_size(11.5).text_color(t.dim).child(name));
  for (const [title, under, color] of rows) {
    box.child(v_flex().w_full().min_w(0).px(10).py(6).border_t(1).border_color(t.border)
      .child(div().w_full().font_semibold().child(title)).child(div().w_full().text_size(12).text_color(color ?? t.muted).child(under)));
  }
  return box;
}

const head = (box, words) => box.child(div().text_size(12).font_semibold().child(words));

const PAGES = [
  ["Your work, in one place", (view, t) => [
    para("A project is something you work on. A topic is one thing in it. Overview shows where each stands, so you don't have to remember it."),
    example("Overview", [["Garden shop", "2 topics · one works now"], ["Recipe box", "1 topic · planned"]], t),
  ]],
  ["What needs you comes to you", (view, t) => [
    para("When Claude needs a decision, it asks on a card and waits. Plans come the same way: you say yes, or what should be different, before anything is built."),
    example("Needs you", [["Which days is the shop closed?", "Garden shop · Sundays (recommended) · Sundays and Mondays", t.blocked], ["Plan: print a recipe", "Recipe box · 3 parts to read", t.blocked]], t),
  ]],
  ["You press Start", (view, t) => [
    para("A press on a topic starts a Claude session that does its next step. No work starts without a press of yours. Go to session shows you what it does."),
    example("Opening hours page", [["Works now", "Step 1: The page · 4 minutes", t.working], ["Then", "Step 2: Holidays"]], t),
  ]],
  ["Ask, find, and see what runs", (view, t) => [
    para("Ask answers a quick question about a project and changes nothing. Search finds your topics and your old answers. Jobs shows what runs by itself on this Mac."),
    example("Messages", [["You: what is left on the garden shop?", "Two topics. The opening hours page works now; search is planned."]], t),
  ]],
  ["Where are your things?", (view, t) => [
    para("Overview looks for your notes and your code here. Both can be changed later, in Settings."),
    settingsPage.folders(view, t),
  ]],
  ["How should it look?", (view, t) => {
    const parts = [para("Press and see: it changes at once."), settingsPage.railSwitch(view, t)];
    if (view.rail) {
      const which = v_flex().id("walk-buttons").w_full().gap(6);
      head(which, "Which ones");
      view.views.shaping.strip(which, head, t);
      parts.push(which);
    }
    parts.push(settingsPage.showAs(view, t), example("Overview", [["Garden shop", "2 topics"], ["Recipe box", "1 topic"]], t));
    return parts;
  }],
  ["A front desk, and how it talks", (view, t) => [
    para("One Claude session you talk to about everything: what waits, a new topic, a question. The Front desk button opens it."),
    settingsPage.frontDesk(view, v_flex().id("walk-desk").w_full().gap(6), t),
  ], "alone"], // with a server, the desk is not Overview's to offer
  ["That's all", (view, t) => [
    para("Start small: open a project, write what you want in one topic, press New topic, then Make a plan."),
    example("Your first project", [["First project", "Write, for example: a page with a poem about my cat"]], t),
    para("This is in Settings again, under Show me around.", t.dim),
  ]],
];

export function draw(view, root) {
  const t = theme(), all = pages(view), at = Math.min(view.walk.page, all.length), [title, parts] = all[at - 1], last = at === all.length;
  const page = v_flex().id(`walk-${at}`).flex_1().min_h(0).w_full().overflow_y_scrollbar().gap(10).px(12).py(8).pb(16)
    .child(div().w_full().text_size(12).text_color(t.dim).child(`${at} of ${all.length}`))
    .child(div().w_full().min_w(0).text_size(18).font_semibold().child(title));
  for (const part of parts(view, t)) page.child(part);
  if (view.notice) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(view.notice));
  view.views.shaping.foot(root, false); // what a change of the buttons did, with its Undo
  const bar = h_flex().id("walk-bar").w_full().flex_wrap().gap(8).items_center().px(10).py(8).border_t(1).border_color(t.border);
  if (at > 1) bar.child(view.button("walk-back", "Back", (cx) => turn(view, cx, at - 1), false, t));
  bar.child(view.button("walk-next", last ? "Done" : "Next", (cx) => (last ? end(view, cx) : turn(view, cx, at + 1)), true, t));
  if (!last) bar.child(div().flex_1()).child(view.button("walk-skip", "Skip all", (cx) => end(view, cx), false, t));
  return root.child(page).child(bar);
}
