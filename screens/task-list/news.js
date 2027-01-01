// The line on top of Overview that says there is a newer version, and how an update went. `gi jobs` reads it with the jobs; the words are
// adapters/news_mac.py's, and so are the buttons that change the folder (`act`).
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";

export function newsLine(view, box) {
  const t = theme(), jobs = view.jobs, n = jobs.got?.news;
  if (!n) return;
  // as the mock-up has it: a bar whose colour says how it stands
  const bar = { failed: t.blocked, broken: t.blocked, done: t.ansi2, new: t.accent, settings: t.accent, busy: t.accent }[n.state] ?? t.ansi3;
  const out = v_flex().w_full().min_w(0).gap(4).px(10).py(7).border_l(3).border_color(bar).bg(t.raised);
  const say = (words, color = t.foreground) => out.child(div().w_full().min_w(0).text_size(12).text_color(color).child(words));
  say(n.head);
  say(n.said, t.dim);
  for (const words of n.more ?? []) say(words, n.copy ? t.foreground : t.dim); // with a command beside them they are what to do
  if (view.newsOpen) {
    for (const note of n.notes) {
      say(note.title);
      for (const words of note.lines) say(words, t.dim);
    }
  }
  const press = (id, words, what, strong) => view.button(id, words, (cx) => jobs.press(n.id, what, cx), strong);
  const copy = (strong) => press("news-copy", n.commands.length > 1 ? "Copy the two commands" : "Copy the command", "copy", strong);
  // Choose opens Settings, with the new settings on top: nothing is pressed
  const buttons = (n.act ?? []).map(([what, words], i) => what === "choose" ? view.button("news-do-0", words, (cx) => view.editButtons(cx), true) : press(`news-do-${i}`, words, what, i === 0));
  if (!n.act) buttons.push(n.commands.length ? copy(true) : press("news-run", "Run now", "run", true));
  else if (n.copy) buttons.push(copy(false));
  if (n.notes.length) buttons.splice(1, 0, view.button("news-open", view.newsOpen ? "Less" : "What's new", () => (view.newsOpen = !view.newsOpen)));
  // "Put off" and its choices as the cards and mail have them (core/buttons.py)
  if (n.off !== false) buttons.push(view.button("news-off", "Put off", () => (view.newsOff = !view.newsOff), view.newsOff));
  out.child(h_flex().gap(6).flex_wrap().children(buttons));
  if (view.newsOff && n.off !== false) {
    const off = (what, words) => view.button(`news-${what}`, words, (cx) => ((view.newsOff = false), jobs.press(n.id, what, cx)));
    out.child(h_flex().gap(6).flex_wrap().items_center().child(div().text_size(11.5).text_color(t.dim).child("Put off for"))
      .children([off("off-hour", "1 hour"), off("off-day", "Tomorrow"), off("off-next", "Until the next update")]));
  }
  const [answer, bad] = jobs.said[n.id] ?? [];
  if (answer && !["Put off", "Updating…", "OK"].includes(answer)) say(answer, bad ? t.blocked : t.dim); // it would still stand there when the line comes back
  box.child(div().w_full().px(10).pb(8).child(out));
}
