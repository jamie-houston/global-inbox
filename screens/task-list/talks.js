// A talk looks like a chat (core/talks.py): yours right, replies left with a tile and a coloured edge. Cards, pages and messages draw it with this.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";

export const LONG = 1800; // letters a bubble shows before "All of it": a draw with long talks stays short

/** `x`: {key, mine, who, when, text, fresh}. `view`: for the text's size and what is unfolded. */
export function bubble(view, x) {
  const t = theme(), id = `b-${x.key}`, long = x.text.length > LONG && !view.unfolded.has(id);
  const words = v_flex().min_w(0).max_w(640).px(10).py(6).rounded(10).gap(1).bg(x.mine ? t.selected : t.raised)
    .child(div().text_size(view.big(11.5)).text_color(x.fresh ? t.accent : t.dim).child([x.who, x.when].filter(Boolean).join(" · ")));
  for (const line of (long ? `${x.text.slice(0, LONG)} …` : x.text).split("\n")) words.child(div().w_full().min_w(0).min_h(8).text_size(view.big(13)).child(line));
  if (long) words.child(div().id(id).cursor_pointer().text_size(view.big(12)).text_color(t.accent).child("All of it").on_click((_e, cx) => { view.unfolded.set(id, true); cx.notify(); }));
  if (x.mine) return h_flex().id(`m-${x.key}`).w_full().min_w(0).justify_end().pl(36).py(2).child(words.border_r(3).border_color(t.accent));
  return h_flex().id(`m-${x.key}`).w_full().min_w(0).items_start().gap(6).pr(24).py(2)
    .child(div().flex_none().w(26).h(26).rounded(7).bg(t.raised).border(1).border_color(t.done).text_size(11).font_semibold().text_color(t.done).pl(6).pt(4).child((x.who || "R").slice(0, 1).toUpperCase()))
    .child(words.border_l(3).border_color(t.done));
}

export const note = (view, words, color) => div().w_full().min_w(0).text_size(view.big(12)).text_color(color ?? theme().muted).child(words);

/** The line above what hasn't been read. */
export function freshLine() {
  const t = theme(), rule = () => div().flex_1().h(1).bg(t.accent);
  return h_flex().w_full().gap(8).items_center().child(rule()).child(div().text_size(11).font_semibold().text_color(t.accent).child("new")).child(rule());
}
