// A talk looks like a chat (core/talks.py): yours right, replies left with a tile and a coloured edge. Cards, pages and messages draw it with this.
import { div } from "gpui-kit";
import { h_flex, v_flex, TextView } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";

export const LONG = 1800; // letters a bubble shows before "All of it": a draw with long talks stays short

/** What has a name that a message can say, and where each leads (core/view.js); worked out once in a draw. */
const names = (view) => lib.perDraw("names", () => {
  const cards = view.data?.cards ?? {}, seen = view.topics?.data?.projects ?? [];
  const secret = new Set(seen.flatMap((p) => [...(p.cards ?? []), ...p.topics.flatMap((t) => t.cards ?? [])]).filter((c) => c.private).map((c) => c.id));
  return globalThis.viewRules.linkNames(
    seen.flatMap((p) => p.topics.map((t) => ({ title: t.title, name: t.name, private: t.private, to: ["topic", t.name, p.project ?? ""] }))),
    [...(cards.items ?? []), ...(cards.snoozed ?? [])].filter((c) => ["question", "plan"].includes(c.kind)) // with no task its title is only its project's name
      .map((c) => ({ title: c.task ? c.title : null, short: c.short, private: c.private !== false || secret.has(c.id), to: ["card", c.id] }))); // not known to be ordinary: no link
});

/** Open what was named; Back comes to the message, where it was. */
function goTo(view, [kind, id, project], cx) {
  if (kind === "topic") return view.topics.fromCard({ name: id, project }, null, cx);
  const pick = `c:${id}`;
  if (view.main) return view.open(pick, cx);
  view.topics.visit(() => {
    view.topics.proj = null; // All projects, where every card is
    view.choose("topics", cx);
    view.topics.inside = true;
    view.want(pick, cx);
  });
}

/** One line of a message: as it was typed, the names of topics, plans and cards in it pressable. */
export function messageLine(view, id, line) {
  const here = view.topics?.open; // no link to the page that is open
  const pieces = globalThis.viewRules.namesIn(line, names(view)).map(([words, to]) => [words, to?.[1] === here || (to && `c:${to[1]}` === view.pick) ? null : to]);
  if (!pieces.some((p) => p[1])) return line;
  return TextView.markdown(id, lib.namedLine(pieces)).raw_html(false).selectable(true)
    .on_link_click((url, cx) => { const to = url.startsWith(lib.NAMED_AT) && pieces[url.slice(lib.NAMED_AT.length)]?.[1]; if (to) goTo(view, to, cx); });
}

/** `x`: {key, mine, who, when, text, fresh}. `view`: for the text's size and what is unfolded. */
export function bubble(view, x) {
  const t = theme(), id = `b-${x.key}`, long = x.text.length > LONG && !view.unfolded.has(id);
  const words = v_flex().min_w(0).max_w(640).px(10).py(6).rounded(10).gap(1).bg(x.mine ? t.selected : t.raised)
    .child(div().text_size(view.big(11.5)).text_color(x.fresh ? t.accent : t.dim).child([x.who, x.when].filter(Boolean).join(" · ")));
  (long ? `${x.text.slice(0, LONG)} …` : x.text).split("\n").forEach((line, i) => words.child(div().w_full().min_w(0).min_h(8).text_size(view.big(13)).child(messageLine(view, `${id}-${i}`, line))));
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
