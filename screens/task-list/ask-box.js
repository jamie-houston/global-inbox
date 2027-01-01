// The box on top of Messages: Ask (Enter too) and Add as a task. And what stands under a question from it until the talk is opened once.
// The words and when they show: `boxUnder` and `boxNew` in core/view.js, for the phone too.
import { div } from "gpui-kit";
import { Input, h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";
import { note } from "./talks.js";

export const ID = "ask"; // the box's, in `view.inputs`
const REPLY_LINES = 6, REPLY_LETTERS = 600;
export const UNDER_MOST = 4; // replies under their words on one page: a draw has its time

export function askPress(view, what, cx) {
  const input = view.inputs.get(ID), text = input?.value().trim();
  if (!text) return;
  view.looked(cx); // Enter too
  if (what === "task") return view.addTask(cx, undefined, input);
  view.topics.run(["topic", "--", "ask", "-", text], cx, () => { if (input.value().trim() === text) { input.set_value(""); view.save(); } });
}

/** The box, its two buttons, and what became of the tasks added. A Mac without a server has only Ask. */
export function askRow(view) {
  const t = theme(), box = v_flex().w_full().gap(4).px(10).py(6).border_b(1).border_color(t.border), input = view.inputs.get(ID);
  if (!input) return box;
  const row = h_flex().flex_wrap().gap(6).items_center()
    .child(div().flex_1().min_w(200).border(1).border_color(t.border).rounded(6).px(8).py(4).child(Input.new(input)))
    .child(view.button("ask-ask", "Ask", (cx) => askPress(view, "ask", cx), true));
  if (!view.alone) row.child(view.button("ask-task", "Add as a task", (cx) => askPress(view, "task", cx)));
  box.child(row);
  for (const a of view.added) box.child(view.addedLine(a, " — "));
  return box;
}

/** The number beside Messages, or "". */
export function newWords(data) {
  const n = globalThis.viewRules.boxNew(data?.said?.mine?.messages);
  return n ? ` ${n}` : "";
}

/** Under a line of Messages: the reply, up to six lines, or what became of the words. `r`: `lib.messageLine`'s, with `under`. */
export function underRow(view, r) {
  const t = theme(), { reply, words, again } = r.under;
  const open = v_flex().id(`under-${r.id}`).w_full().min_w(0).gap(1).cursor_pointer().on_click((_e, cx) => view.open(r.id, cx));
  const lines = String(reply ?? "").replace(/\*\*/g, "").split("\n").filter((l) => l.trim()).slice(0, REPLY_LINES);
  if (lines.length) {
    const said = v_flex().w_full().min_w(0).max_h(REPLY_LINES * 18).overflow_hidden().border_l(3).border_color(t.done).pl(8);
    for (const l of lines) said.child(div().w_full().min_w(0).line_height("18px").text_size(12.5).child(lib.clip(l, REPLY_LETTERS)));
    open.child(said);
  }
  if (words) open.child(note(view, words, again ? t.blocked : undefined));
  const box = v_flex().w_full().min_w(0).pl(28).pr(10).pb(6).gap(4).child(open);
  if (again) box.child(h_flex().child(view.button(`again-${r.id}`, "Send again", (cx) => view.topics.run(["topic", "--", "more", r.talk, r.said], cx))));
  return box;
}
