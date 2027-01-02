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

/** The names of topics, plans and cards in a line, which can be pressed. */
function namesOn(view, line) {
  const here = view.topics?.open; // no link to the page that is open
  return globalThis.viewRules.namesIn(line, names(view)).map(([words, to]) => [words, to?.[1] === here || (to && `c:${to[1]}` === view.pick) ? null : to]);
}

/** Lines as one text that can be selected. `open`: the addresses that may be pressed; null for words that stay as typed. `named`: names are pressable. */
function selectable(view, id, lines, { open, named }) {
  const { markdown, pieces } = lib.linesMarkdown(lines, !!open, named ? (line) => namesOn(view, line) : null);
  let words = TextView.markdown(id, markdown).raw_html(false).selectable(true)
    .on_link_click((url, cx) => { // always taken: nothing opens but a name, or an address in `open`
      if (url.startsWith(lib.NAMED_AT)) { const to = pieces[url.slice(lib.NAMED_AT.length)]?.[1]; if (to) goTo(view, to, cx); }
      else if (open?.has(lib.openable(url))) view.mail.openUrl(lib.openable(url), cx);
    });
  if (open) for (const [from, to] of lib.boldRanges(markdown)) words = words.highlight_range(from, to, theme().border); // Herdr's font shows no bold
  return words;
}

/** A block of code: as it was typed, and with `copy` the one button that takes all of it. */
export function codeBox(view, id, text, copy) {
  const box = v_flex().w_full().min_w(0).gap(2).child(TextView.markdown(id, lib.fenced(text)).raw_html(false).selectable(true));
  const key = `block\n${id}\n${text}`;
  if (copy) box.child(h_flex().child(view.button(`copy-${id}`, view.copied === key ? "Copied" : "Copy", (cx) => { cx.write_to_clipboard(text); view.copied = key; cx.notify(); })));
  return box;
}

/** A text on a card or in Details, as what to draw: its words, which can be selected over several lines, and each ``` block as a box with Copy.
 *  `lines`: how a run of words is cut into lines. `plain`: ``` marks are words like any other (somebody else's words). */
export function written(view, id, text, { open = null, named = false, plain = false, lines = asTyped } = {}) {
  const parts = plain ? [{ code: false, text: String(text ?? "") }] : globalThis.planRules.blocks(text);
  return parts.map((p, i) => (p.code ? codeBox(view, `${id}-${i}`, p.text, true) : selectable(view, `${id}-${i}`, lines(p.text), { open, named })));
}

/** The same in one element, for a line that was a plain one. */
export const said = (view, id, text, opts) => v_flex().w_full().min_w(0).gap(4).children(written(view, id, text, opts));

const asTyped = (text) => text.split("\n").map((line) => (line.trim() ? { mark: "", text: line } : { gap: true }));

/** `x`: {key, mine, who, when, text, fresh}. `view`: for the text's size and what is unfolded. */
export function bubble(view, x) {
  const t = theme(), id = `b-${x.key}`, long = x.text.length > LONG && !view.unfolded.has(id) && !x.text.includes("```"); // a block is never cut: Copy takes all of it
  const words = v_flex().min_w(0).max_w(640).px(10).py(6).rounded(10).gap(1).bg(x.mine ? t.selected : t.raised)
    .child(div().text_size(view.big(11.5)).text_color(x.fresh ? t.accent : t.dim).child([x.who, x.when].filter(Boolean).join(" · ")));
  words.child(v_flex().w_full().min_w(0).gap(4).text_size(view.big(13)).children(written(view, id, long ? `${x.text.slice(0, LONG)} …` : x.text, { named: true })));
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
