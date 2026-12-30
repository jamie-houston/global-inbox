// Move, in the queue list: the planned topics of all projects in one order, what another order changes before it is saved, and Save.
// core/view.js (`moving`) works it out; this draws it and runs `task-session topic order … --was …`, which refuses an order that changed.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as lines from "./lines.js";

const { rules } = lines;
const PAGE = 25, NAMED = 8; // a draw has a time limit

const topicsOf = (glance) => (glance?.projects ?? []).flatMap((p) => p.topics.map((t) => ({ id: t.id, title: t.title, state: t.state, place: t.place, walk: t.time?.walk, waiting: t.waiting, project: p.name })));

/** `move`: {was: null until the first draw with the topics, ops, pages}. */
export const starting = () => ({ was: null, ops: [], pages: 1 });

export function drawMove(views, box) {
  const t = theme(), view = views.view, move = views.move, topics = topicsOf(view.topics.data);
  const planned = topics.filter((x) => x.state === "planned").sort((a, b) => a.place - b.place);
  move.was ??= planned.map((x) => x.id);
  const got = rules.moving(topics, move, Date.now()), of = new Map(planned.map((x) => [x.id, x]));
  const say = (words, color = t.dim) => div().w_full().min_w(0).px(10).py(2).text_size(12).text_color(color).child(words);
  const redraw = (change) => (cx) => { change(); cx.notify(); };
  if (got.note) box.child(say(got.note, t.blocked));
  if (!got.changed) box.child(say("Move a topic. Here you see what it changes."));
  else if (!got.changes.length) box.child(say("The order changes; every day stays the same."));
  for (const c of got.changes.slice(0, NAMED)) box.child(say(`${c.title}: ${c.day}, was ${c.was}`, t.working));
  if (got.changes.length > NAMED) box.child(say(`and ${got.changes.length - NAMED} more`));
  for (const words of got.waits) box.child(say(words, t.working));
  const bar = h_flex().gap(6).px(10).py(4);
  if (got.note) bar.child(view.button("move-again", "Show it with my moves", redraw(() => { move.was = got.was; }), true));
  else if (got.changed) bar.child(view.button("move-save", "Save this order", (cx) => view.topics.run(["topic", `--was=${got.was.join()}`, "--", "order", ...got.order], cx, () => { views.move = null; }), true));
  box.child(bar.child(view.button("move-cancel", "Cancel", redraw(() => { views.move = null; }))));
  const press = (id, label, how) => view.button(`move-${how}-${id}`, label, redraw(() => move.ops.push([id, how])));
  for (const r of got.rows.slice(0, move.pages * PAGE)) {
    const words = [of.get(r.id).project, r.day && (r.day === r.was ? r.day : `${r.day}, was ${r.was}`)].filter(Boolean).join(" · ");
    box.child(h_flex().w_full().min_w(0).gap(6).px(10).py(3)
      .child(div().w(22).text_size(12).text_color(t.dim).child(`${r.nr}`))
      .child(v_flex().flex_1().min_w(0).child(div().w_full().truncate().text_size(13).text_color(r.moved ? t.working : t.foreground).child(of.get(r.id).title)).child(div().w_full().truncate().text_size(11).text_color(t.dim).child(words)))
      .child(press(r.id, "Top", "top")).child(press(r.id, "▲", "up")).child(press(r.id, "▼", "down")));
  }
  const rest = got.rows.length - move.pages * PAGE;
  if (rest > 0) box.child(h_flex().px(10).child(view.button("move-more", `${rest} more`, redraw(() => { move.pages += 1; }))));
}
