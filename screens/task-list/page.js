/** What the pages in Details are made of (plan 102): the strip, what is open for the user, Next, Done and folds. A page hands `detailsPage`
 *  the parts it has, and they are drawn in the order of `PAGE_ORDER` in `core/view.js`. `view`: Overview. */
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";

export function detailsPage(view, box, { top, needs, next, done, folded }) {
  const parts = { strip: top && (() => strip(view, box, top)), needs, next, done, folded };
  for (const part of globalThis.viewRules.PAGE_ORDER) parts[part]?.();
}

/** Who has to act, and the one next thing (`strip` in `core/view.js`). Red only for the user, green only for what runs. */
function strip(view, box, top) {
  const t = theme(), color = { you: t.blocked, desk: t.working, runs: t.ansi2, done: t.accent }[top.turn] ?? t.muted;
  const out = v_flex().id("strip").mx(10).my(4).px(10).py(6).border_l(4).border_color(color).bg(t.raised).rounded(6)
    .child(div().w_full().min_w(0).text_size(view.big(14)).font_semibold().text_color(color).child(top.head));
  if (top.sub) out.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(top.sub));
  box.child(out);
}

/** One thing under Done: what came out, and when. */
export function doneRow(view, box, x) {
  const t = theme();
  box.child(h_flex().gap(10).px(10).py(1).w_full().child(div().flex_1().min_w(0).text_size(view.big(13)).child(x.text))
    .child(div().flex_none().text_size(12).text_color(x.fresh ? t.accent : t.dim).child(x.fresh ? `new · ${x.when}` : x.when)));
}

/** A fold under the name `at`, which stays as it was left; `draw` puts what is in it into `box`. */
export function fold(view, box, at, id, words, draw) {
  const open = view.topics.kept.has(at);
  box.child(h_flex().px(10).pt(6).child(view.button(id, words(open), (cx) => {
    if (open) view.topics.kept.delete(at); else view.topics.kept.add(at);
    view.save();
    cx.notify();
  }, open)));
  if (open) draw();
}
