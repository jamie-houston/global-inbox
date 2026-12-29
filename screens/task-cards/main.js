// The card panel: the left column of cards. A card opens in the column, never as a split of a session's tab.
// A card opens in the column, with Back. It only draws: `task-session cards` is the whole answer and its buttons run
// `task-session`.
import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { exec, home, theme, window } from "herdr";
import * as lib from "./lib.js";


export default class Cards extends View {
  init(_props, cx) {
    this.id = null; // the card showing in place of the list
    this.snoozing = null; // the item whose snooze choices are showing
    this.showSnoozed = false;
    this.inputs = new Map(); // item id -> its words box
    this.data = null;
    this.error = null;
    this.busy = new Map(); // item id -> what is running
    this.notice = null;
    cx.timer.every(15000, (cx) => { if (window()?.visible) this.refresh(cx); });
    this.refresh(cx);
  }

  async session(args, timeout = 40000) {
    return exec(`${home()}/.local/bin/task-session`, args, { timeout });
  }

  refresh(cx) {
    cx.spawn(async (cx) => {
      try {
        const r = await this.session(["cards"]);
        if (r.code !== 0) throw new Error(r.stderr.trim() || `exit ${r.code}`);
        this.data = JSON.parse(r.stdout);
        // Herdr refuses InputState.new() while drawing, so every open item gets its box here, before the draw
        for (const i of this.data.items) if (i.actions.length) this.box(i);
        this.error = null;
      } catch (e) {
        this.error = String(e.message ?? e);
      }
      cx.notify();
    });
  }

  button(id, label, onClick, strong) {
    const t = theme();
    return div().id(id).px(9).py(2).rounded(6).border(1).border_color(strong ? t.accent : t.border)
      .text_size(12).text_color(t.foreground).cursor_pointer().hover((s) => s.bg(t.raised)).child(label)
      .on_click((e, cx) => { if (!(e?.click_count > 1)) onClick(cx); }); // a double-click must not press twice
  }

  run(item, args, cx) {
    if (!args || this.busy.has(item.id)) return;
    this.busy.set(item.id, args[0]);
    this.notice = null;
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        const r = await this.session(args, 90000);
        if (r.code !== 0) this.notice = r.stderr.trim() || `exit ${r.code}`;
      } catch (e) {
        this.notice = String(e.message ?? e);
      }
      this.busy.delete(item.id);
      this.refresh(cx);
    });
  }

  // The words box beside an item's buttons: Enter answers; Discuss and Change send what is typed.
  box(item) {
    if (!this.inputs.has(item.id)) {
      const input = InputState.new({ placeholder: "Type an answer, or what to discuss" });
      input.on("submit", (_e, cx) => this.words(item, "answer", cx));
      this.inputs.set(item.id, input);
    }
    return this.inputs.get(item.id);
  }

  words(item, action, cx) {
    const input = this.box(item);
    const args = lib.command(item, action, input.value());
    if (!args) return;
    input.set_value("");
    this.run(item, args, cx);
  }

  open(c, cx) {
    this.id = c.id;
    this.notice = null;
    cx.notify();
  }

  dot(name) {
    const t = theme();
    return div().w(9).h(9).rounded(5).flex_none().bg(t[lib.DOT[name]] ?? t.dim);
  }

  card(c, big) {
    const t = theme();
    const box = v_flex().id(`card-${c.id}`).gap(3).px(10).py(big ? 10 : 7).rounded(8).bg(big ? t.surface : t.background)
      .border(1).border_color(c.needs ? t.blocked : t.border).cursor_pointer().hover((s) => s.bg(t.raised))
      .on_click((e, cx) => { if (!(e?.click_count > 1)) this.open(c, cx); });
    const head = h_flex().gap(8).items_center()
      .child(div().flex_1().min_w(0).font_semibold().child(lib.clip(c.name, 40)));
    for (const d of c.dots?.slice(0, 4) ?? []) head.child(this.dot(d));
    if (c.needs) head.child(div().px(6).rounded(8).bg(t.blocked).text_size(11).text_color(t.background).child(String(c.needs)));
    box.child(head);
    if (c.chips.length) box.child(div().text_size(11.5).text_color(t.blocked).child(c.chips.join(" · ")));
    if (c.last) box.child(div().text_size(11.5).text_color(t.dim).child(lib.clip(c.last, 90)));
    if (c.snoozed) box.child(div().text_size(11).text_color(t.dim).child(`${c.snoozed} snoozed`));
    return box;
  }

  drawPanel() {
    const t = theme();
    const m = lib.panel(this.data);
    const list = v_flex().id("cards").flex_1().min_h(0).overflow_y_scrollbar().gap(6).px(8).pb(10);
    list.child(this.card({ ...m.front, last: "All projects", dots: [] }, true));
    for (const g of m.groups) {
      list.child(div().pt(8).text_size(12).font_semibold().text_color(t.muted).child(`${g.title} (${g.cards.length})`));
      for (const c of g.cards) list.child(this.card(c));
    }
    return list;
  }

  item(i) {
    const t = theme();
    const box = v_flex().id(`item-${i.id}`).w_full().min_w(0).gap(5).p(10).rounded(8).bg(t.surface).border(1)
      .border_color(i.needs ? t.blocked : t.border);
    // long titles and answers wrap; nothing is cut off
    box.child(div().w_full().min_w(0).text_size(13).font_semibold().child(i.title));
    if (i.text) box.child(div().w_full().min_w(0).text_size(12.5).child(i.text));
    for (const line of i.summary ?? []) box.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(`• ${line}`));
    if (i.file) box.child(div().w_full().min_w(0).text_size(12).text_color(t.dim).child(`Plan: ${i.file}`));
    if (i.due) box.child(div().text_size(11.5).text_color(t.dim).child(`Due ${i.due}`));
    const busy = this.busy.get(i.id);
    if (busy) return box.child(div().text_size(12).text_color(t.working).child("Working…"));
    const rows = lib.cardRows(i);
    const press = (r, cx) => {
      if (r.action === "snooze") { this.snoozing = this.snoozing === i.id ? null : i.id; cx.notify(); return; }
      if (r.action === "discuss") return this.words(i, "discuss", cx);
      this.run(i, lib.command(i, r.action, r.value), cx);
    };
    const line = (list) => {
      const row = h_flex().flex_wrap().gap(6);
      for (const r of list) row.child(this.button(`${r.action}-${i.id}-${r.id}`, r.label, (cx) => press(r, cx), r.strong));
      return row;
    };
    if (rows.answers.length) box.child(line(rows.answers));
    if (rows.words) {
      const words = h_flex().gap(6).items_center().w_full()
        .child(div().flex_1().min_w(0).border(1).border_color(t.accent).rounded(6).px(8).py(2).child(Input.new(this.box(i))));
      if (rows.words.change) words.child(this.button(`w-${i.id}-change`, "Change", (cx) => this.words(i, "change", cx)));
      if (rows.words.send) words.child(this.button(`w-${i.id}-send`, "Send", (cx) => this.words(i, "answer", cx), true));
      box.child(words);
    }
    if (rows.standard.length) box.child(line(rows.standard));
    if (this.snoozing === i.id) {
      const hide = h_flex().flex_wrap().gap(6).items_center().child(div().text_size(11.5).text_color(t.dim).child("Hide for"));
      for (const [label, when] of lib.SNOOZES) {
        hide.child(this.button(`z-${i.id}-${when}`, label, (cx) => { this.snoozing = null; this.run(i, lib.command(i, "snooze", when), cx); }));
      }
      box.child(hide);
    }
    return box;
  }

  drawPane() {
    const t = theme();
    const p = lib.pane(this.data, this.id);
    if (!p) return div().p(12).text_color(t.dim).child("That card is gone.");
    const body = v_flex().id("pane").flex_1().min_h(0).overflow_y_scrollbar().gap(8).p(10);
    if (p.last) body.child(div().text_size(12).text_color(t.muted).child(`Last: ${p.last}`));
    for (const s of p.sessions.slice(0, 6)) {
      body.child(h_flex().gap(8).items_center().child(this.dot(s.dot)).child(div().flex_1().min_w(0).text_size(12).child(s.title))
        .child(this.button(`s-${s.id}`, s.open ? "Go" : "Resume",
          (cx) => this.run({ id: s.id }, s.task ? ["continue", s.task] : ["resume", s.id], cx))));
    }
    for (const g of p.groups) {
      body.child(div().pt(6).text_size(12).font_semibold().text_color(t.muted).child(`${g.title} (${g.items.length})`));
      for (const i of g.items) body.child(this.item(i));
    }
    if (!p.groups.length) body.child(div().text_size(12).text_color(t.dim).child("Nothing open for this card."));
    if (p.snoozed.length) {
      body.child(h_flex().gap(8).items_center().pt(6).child(div().flex_1().text_size(12).text_color(t.dim).child(`${p.snoozed.length} snoozed`))
        .child(this.button("show-snoozed", this.showSnoozed ? "Hide" : "Show", (cx) => { this.showSnoozed = !this.showSnoozed; cx.notify(); })));
      if (this.showSnoozed) {
        for (const h of p.snoozed) {
          body.child(h_flex().gap(8).items_center().child(div().flex_1().min_w(0).text_size(12).child(`${h.title} · until ${new Date(h.until).toLocaleString()}`))
            .child(this.button(`wake-${h.id}`, "Wake", (cx) => this.run(h, lib.command(h, "unsnooze"), cx))));
        }
      }
    }
    // Back stays outside the scroll area, so a long title or a long list can't push it away.
    const bar = v_flex().gap(4).px(10).py(8).border_b(1).border_color(t.border)
      .child(this.button("back", "< All projects", (cx) => { this.id = null; cx.notify(); }))
      .child(div().w_full().min_w(0).text_size(15).font_semibold().child(p.title));
    return v_flex().size_full().min_h(0).child(bar).child(body);
  }

  render(_w, _cx) {
    const t = theme();
    const root = v_flex().size_full().bg(t.background).text_color(t.foreground).text_size(13);
    if (!this.data) {
      return root.child(div().p(12).text_color(t.dim).child(this.error ?? "Loading the cards…"));
    }
    root.child(h_flex().flex_none().w_full().px(10).pt(8).child(div().flex_1()).child(this.button("refresh", "Refresh", (cx) => this.refresh(cx))));
    if (this.error) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(`Can't refresh: ${this.error}`));
    if (this.data.tasks_as_of) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child("Hermes can't be reached: tasks are from the cache."));
    if (this.notice) root.child(div().px(10).py(4).text_size(12).text_color(t.blocked).child(this.notice));
    return root.child(this.id ? this.drawPane() : this.drawPanel());
  }
}
