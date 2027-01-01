// The line on top of Overview that says there is a newer version. `gi jobs` reads it with the jobs; the words are adapters/news_mac.py's.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";

export function newsLine(view, box) {
  const t = theme(), jobs = view.jobs, n = jobs.got?.news;
  if (!n) return;
  const out = v_flex().w_full().gap(4).px(10).pb(8);
  const say = (words, color = t.foreground) => out.child(div().w_full().min_w(0).text_size(12).text_color(color).child(words));
  say(n.head);
  say(n.said, t.dim);
  if (view.newsOpen) {
    for (const note of n.notes) {
      say(note.title);
      for (const words of note.lines) say(words, t.dim);
    }
  }
  const press = (id, words, what, strong) => view.button(id, words, (cx) => jobs.press(n.id, what, cx), strong);
  const buttons = [];
  if (n.commands.length) buttons.push(press("news-copy", n.commands.length > 1 ? "Copy the two commands" : "Copy the command", "copy", true));
  else buttons.push(press("news-run", "Run now", "run", true));
  if (n.notes.length) buttons.push(view.button("news-open", view.newsOpen ? "Less" : "What's new", () => (view.newsOpen = !view.newsOpen)));
  // "Put off" and its choices as the cards and mail have them (core/buttons.py)
  buttons.push(view.button("news-off", "Put off", () => (view.newsOff = !view.newsOff), view.newsOff));
  out.child(h_flex().gap(6).flex_wrap().children(buttons));
  if (view.newsOff) {
    const off = (what, words) => view.button(`news-${what}`, words, (cx) => ((view.newsOff = false), jobs.press(n.id, what, cx)));
    out.child(h_flex().gap(6).flex_wrap().items_center().child(div().text_size(11.5).text_color(t.dim).child("Put off for"))
      .children([off("off-hour", "1 hour"), off("off-day", "Tomorrow"), off("off-next", "Until the next update")]));
  }
  const [answer, bad] = jobs.said[n.id] ?? [];
  if (answer && answer !== "Put off") say(answer, bad ? t.blocked : t.dim); // it would still stand there when the line comes back
  box.child(out);
}
