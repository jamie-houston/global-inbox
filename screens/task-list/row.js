// One card after another, as on the phone: the rules and words are `row` in core/view.js, and this is what the Mac adds. A press on a view of what
// waits, or on a card in a list of Projects, starts a row: that list's cards in its order. An answer waits ten seconds for Undo while the
// next card is open already. It holds ids and what was done, never a card's words, and a private card is never brought up by it.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";
import * as lines from "./lines.js";

const { rules } = lines, rule = rules.row, ALL = new Map([["needs:all", Infinity]]);
const CARD = /^[cq]:/, NOT = ["task", "step", "request"]; // what is only due, and the family's, stay on the list

export class Row {
  constructor(view) {
    this.view = view;
    this.kept = null; // {from, ids, done, skipped, cur, place}; `ids` null: asked for before the lists were read
    this.sent = new Map(); // card id -> what was pressed on it in a row, until a reading that began after its command ended
    this.lost = new Map(); // card id -> {name, why}: its press wasn't saved
  }

  // --- what is in it ---

  /** The page it was started on: on another one it is over. */
  get place() {
    const { word, sought, topics, views, mod } = this.view;
    return mod === lib.DETAILS ? `details ${topics.open ?? ""}` : JSON.stringify([word, !!sought, topics.opened, topics.proj, topics.mode, views.now]);
  }

  /** The row that is being gone through; null when another card, or another page, is open. */
  get now() {
    const r = this.kept, { pick } = this.view;
    return r && (r.cur === "end" ? !pick : r.cur === pick) && r.place === this.place ? r : null;
  }

  /** The list that is on the screen, as `scope` reads it; null where a card stands alone: a topic, a search, Messages, the table of tasks. */
  get from() {
    const { word, sought, topics, views, mod } = this.view;
    if (mod === lib.DETAILS || word !== "topics" || sought || topics.opened || topics.allTasks) return null;
    if (views.now) return { at: "view", view: rules.tidy(views.now) };
    return topics.needsMe ? { at: "all" } : { at: "line", key: topics.key() };
  }

  /** Every card of that list, also those behind "N more", in the order it shows them. */
  scope(from) {
    const { view } = this, { data, whose, topics } = view, gone = (l) => view.gone(l);
    let ids;
    if (from.at === "all") ids = lib.oneList(data, { flat: true, whose, open: ALL, gone }).ids;
    else if (from.at === "line") {
      const need = lib.needsByLine(data, topics.data, { whose, gone }).get(from.key) ?? [];
      ids = topics.needIds(topics.needOn(from.key, need), topics.others(from.key, need));
    } else {
      const v = from.view, today = lib.localToday(), wide = { ...v, place: "", minutes: 0 };
      const all = lines.thingsOf(view.views.whole(), Date.now(), rules.kinds(v.what)).filter(view.views.seen()), fit = all.filter((x) => rules.fits(v, x, today));
      const missed = v.place || v.minutes ? all.filter((x) => !fit.includes(x) && rules.isDue(x, today) && rules.fits(wide, x, today)) : []; // on top, as in the list
      ids = [...missed, ...rules.arrange(v, fit, today).flatMap((g) => g.things)].map((x) => x.pick);
    }
    const { open, card } = this.at;
    return [...new Set(ids)].filter((id) => open(card(id)));
  }

  /** What the rules ask of a card. Worked out once for each reading. */
  get at() {
    const { data, topics } = this.view;
    if (this.known?.data !== data || this.known.glance !== topics.data) {
      const secret = new Set([...(data?.cards?.items ?? []), ...(topics.data?.projects ?? []).flatMap((p) => [...p.cards, ...p.topics.flatMap((t) => t.cards ?? [])])].filter((c) => c.private).map((c) => `c:${c.id}`));
      this.known = { data, glance: topics.data, secret, lines: new Map(data ? lib.needs(data).map((l) => [l.id, l]) : []) };
    }
    const { secret, lines: there } = this.known;
    return { held: (id) => this.sent.has(id) || !!this.view.other?.cardRow?.sent.has(id), card: (id) => there.get(id), off: () => false, lost: (id) => this.lost.has(id),
      open: (l) => !!l && CARD.test(l.id) && !NOT.includes(l.kind) && !secret.has(l.id) };
  }

  name(id) {
    if (this.at.card(id) && this.known.secret.has(id)) return "A private card"; // it turned private since
    return lib.clip(this.at.card(id)?.title ?? this.sent.get(id)?.name ?? this.lost.get(id)?.name ?? "", 60);
  }

  // --- how it goes ---

  /** `id` was opened from the list `from`. */
  begin(from, id) {
    this.kept = null;
    if (!from) return;
    const { data, topics } = this.view;
    const r = !data || !topics.data ? { from, ids: null, done: {}, skipped: [] } : rule.of(from, this.scope(from).filter((x) => x === id || !this.at.held(x)), id);
    if (r) this.kept = { ...r, cur: id, place: this.place };
  }

  /** A view was pressed on: its first card opens. `was`: the one last opened under its button, if it is still there. */
  start(cx, was) {
    const { view } = this, { from } = this, v = from?.view;
    if (!v || !view.data || !(v.status === "needs" || rules.ASKS.includes(v.what))) return false;
    const ids = this.scope(from).filter((id) => !this.at.held(id)), id = ids.includes(was) ? was : ids[0];
    if (!id) return false;
    view.open(id, cx);
    if (!view.main) view.movedAt = Date.now(); // the second half of a double-click presses nothing on it
    return true;
  }

  /** After each reading. true: what is open is the row's to say. */
  settle(cx) {
    const { view } = this, { data, topics } = view;
    if (!data) return false;
    for (const [id, x] of this.sent) if (x.ended && (view.began ?? 0) >= x.ended) this.sent.delete(id);
    const r = this.now;
    if (!r) return false;
    if (!topics.data || !data.cards || !data.questions) return true; // a list that wasn't read says of no card that it is gone
    if (!r.ids) { this.begin(r.from, r.cur); return !!this.kept; }
    rule.catchUp(r, r.cur, this.scope(r.from), this.at);
    if (r.cur !== "end" && !["open", "skipped"].includes(rule.standing(r, r.cur, this.at)) && !this.at.held(r.cur) && !this.typed(r.cur)) this.goTo(rule.next(r, r.cur, this.at), cx);
    else view.save();
    return true;
  }

  typed(id) { return this.view.inputs.get(id)?.value() || this.view.plans.typed(id); }

  goTo(id, cx) {
    const { view } = this, { notice } = view;
    this.kept.cur = id;
    view.show(id === "end" ? null : id, cx);
    view.notice = notice; // what a command said is about what was done, not about the card that opens now
    view.movedAt = Date.now();
    view.toTop(id);
  }

  /** May the answer on this card wait while the next one is open? */
  has(c) { return !!this.now?.ids && this.now.cur === c.pick; }

  /** Pressed on the row's card: the one before it goes out now, and the next one opens. `undo`: takes it back, `go`: sends it at once. */
  onwards(c, what, words, { undo, go }, cx) {
    this.release(cx);
    this.lost.delete(c.pick);
    this.sent.set(c.pick, { what, words, name: c.title, key: this.view.keyOf(c), undo, go });
    rule.did(this.kept, c.pick, what);
    this.goTo(rule.next(this.kept, c.pick, this.at), cx);
  }

  get held() { return [...this.sent].filter(([, x]) => !x.out); }
  release(cx) { for (const [, x] of this.held) { x.out = true; x.go(cx); } }

  /** What is kept for the next start: what still waits for Undo isn't done yet, as a window that is killed never sends it. */
  get saved() {
    const r = this.kept, held = new Set(this.held.map(([id]) => id));
    return r && { ...r, done: Object.fromEntries(Object.entries(r.done).filter(([id]) => !held.has(id))) };
  }

  /** Its command runs: too late for Undo. The line on top goes, which moves the card's buttons. */
  out(id) {
    const x = this.sent.get(id);
    if (!x) return;
    x.out = true;
    this.view.movedAt = Date.now();
    this.view.save();
  }
  /** It ended. `why`: it wasn't saved. */
  ended(id, why) {
    const x = this.sent.get(id);
    if (!x) return false;
    if (why === undefined) x.ended = Date.now();
    else { this.taken(id); this.lost.set(id, { name: x.name, why }); this.view.movedAt = Date.now(); }
    return why !== undefined;
  }
  /** Undo was pressed, here or on the card itself. */
  taken(id) {
    this.sent.delete(id);
    if (this.kept) delete this.kept.done[id];
  }

  again(id, cx) {
    const { view } = this;
    if (this.now?.ids?.includes(id)) return this.goTo(id, cx);
    if (view.word === "messages" || view.topics.open) view.choose("topics", cx); // no card shows there
    view.open(id, cx, true);
  }

  // --- drawing: all of it on top of the card or the list ---

  draw(root) {
    const { view } = this, r = this.now?.ids ? this.now : null, t = theme(), on = (press) => (cx) => { if (Date.now() - view.movedAt >= 500) press(cx); };
    const px = view.mod === lib.DETAILS ? 16 : 10;
    if (r) {
      const { cur } = r, back = rule.previous(r, cur, this.at), bar = h_flex().id("rowbar").w_full().flex_none().flex_wrap().gap(8).items_center().px(px).py(4).border_b(1).border_color(t.border);
      if (view.narrow || view.mod === lib.DETAILS) bar.child(view.button("back", "‹ List", (cx) => this.leave(cx)));
      bar.child(div().text_size(12).text_color(t.muted).child(rule.place(r, cur))).child(div().flex_1());
      if (back) bar.child(view.button("row-previous", rule.PREVIOUS, on((cx) => { r.skipped = r.skipped.filter((id) => id !== back); this.goTo(back, cx); })));
      if (cur !== "end") {
        const gone = !this.at.card(cur);
        bar.child(view.button("row-skip", gone ? rule.NEXT : rule.SKIP, on((cx) => { if (!gone) rule.skip(r, cur); this.goTo(rule.next(r, cur, this.at), cx); })));
      }
      root.child(bar);
    }
    const last = this.held.at(-1), lost = [...this.lost].at(-1);
    const strip = (words, color, button) => root.child(h_flex().id("row-strip").w_full().flex_none().gap(8).items_center().px(px).py(4).bg(t.surface)
      .child(div().flex_1().min_w(0).text_size(12).text_color(color).child(words)).children(button ? [button] : []));
    if (last) strip(`${rule.said(last[1].what, last[1].words)} · ${this.name(last[0])}`, t.muted, view.button("row-undo", "Undo", (cx) => { if (last[1].out || this.sent.get(last[0]) !== last[1]) return; last[1].undo(cx); this.again(last[0], cx); }, true)); // it may go out before this is drawn again
    else if (lost) {
      const [id, { why }] = lost, there = this.at.card(id) || this.typed(id); // answered elsewhere, with nothing typed: there is nothing to open
      strip(rule.lost(this.name(id), why), t.blocked, view.button(there ? "row-open" : "row-ok", there ? "Open" : "OK", (cx) => { this.lost.delete(id); if (there) this.again(id, cx); else cx.notify(); }));
    }
    if (r?.cur === "end") root.child(this.end(r, px));
    return r;
  }

  end(r, px) {
    const { view } = this, t = theme(), { left, head, again } = rule.ended(r, this.at);
    const box = v_flex().id("row-end").w_full().flex_none().gap(8).px(px).py(12).child(div().text_size(14).font_semibold().child(head));
    for (const id of left.slice(0, 12)) box.child(div().w_full().min_w(0).truncate().text_size(12.5).text_color(t.muted).child(this.name(id)));
    if (left.length > 12) box.child(div().text_size(12.5).text_color(t.dim).child(`${left.length - 12} more`));
    const buttons = h_flex().flex_wrap().gap(6);
    if (left.length) buttons.child(view.button("row-again", again, (cx) => { r.skipped = []; this.goTo(left[0], cx); }, true));
    return box.child(buttons.child(view.button("row-leave", rule.LEAVE, (cx) => this.leave(cx))));
  }

  leave(cx) {
    this.kept = null;
    this.view.leaveRow(cx);
  }
}
