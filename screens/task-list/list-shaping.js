// The saved views, for Overview (list-views.js): which there are, which is pressed, and what is picked beside it.
// Under the views' buttons: what is shown in words, "Filter" with its drop-downs, "Save as a view", and "Edit views". Nothing is kept until a button
// here runs `gi view`; each one can be undone. What a pick means is core/view.js's, the words and commands list-shape.js's.
import { div } from "gpui-kit";
import { h_flex, v_flex, Input, InputState } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";
import * as shape from "./list-shape.js";

/** The saved views of a panel: the list `gi view` keeps, the pressed one and the picks that aren't kept. The panel's own class says what a change
 *  does to what it draws: `changed(cx)`, `press(v, cx)`, `projects()`, `count()`, `sync()`. `view`: the panel. */
export class Saved {
  constructor(view) {
    this.view = view;
    this.list = null; // `gi view`: null until it is read
    this.error = null; // why it couldn't be read
    this.on = ""; // the pressed one's name
    this.draft = null; // what is picked in Filter and not kept: a view in full, without a name
    this.turn = 0; // changes made here: a reading of the list that began before one is old
    this.shaping = new Shaping(this);
  }

  /** The pressed view, as it is kept; null: none, or one that is gone. */
  get pressed() { return this.list?.find((v) => v.name === this.on) ?? null; }
  /** What is shown: the picks that aren't kept, else the pressed view; null: everything. */
  get shape() { return this.draft ?? this.pressed; }

  lit(v) { return this.on === v.name; }

  /** After every change of the list, the pressed one or the picks: picks that change nothing are none. */
  sync() {
    if (this.draft && this.list && shape.same(this.draft, this.pressed ?? shape.PLAIN)) this.draft = null;
    this.shaping.boxes();
  }

  /** A reading of `gi view`, settled. */
  take(got) {
    if (got.status === "fulfilled") this.list = got.value;
    this.error = got.status === "fulfilled" ? null : String(got.reason?.message ?? got.reason);
    this.sync();
  }

  async read() { this.take((await Promise.allSettled([this.view.json(["view"])]))[0]); }

  /** A button for each. */
  buttons() {
    const t = theme(), row = h_flex().id("views").w_full().flex_wrap().gap(6).items_center().px(10).pt(6);
    (this.list ?? []).forEach((v, n) => {
      if (!(this.view.railed && this.onStrip?.(v.name))) row.child(this.view.button(`view-${n}`, lib.clip(v.name, 40), (cx) => this.press(v, cx), this.lit(v), t));
    });
    if (this.error) row.child(div().min_w(0).text_size(12).text_color(t.blocked).child(`Can't read your views: ${lib.plain(this.error, false)}`));
    return row;
  }

  /** The one line under an empty view: the topics that fit its other picks. `found`: `lines.instead`'s. */
  topicsLine(found) { return h_flex().px(14).py(4).child(this.view.button("show-topics", found.words, (cx) => this.put(found.view, cx), true)); }
}

export class Shaping {
  constructor(views) {
    this.views = views;
    this.box = ""; // what is open: "filter", "name" (of a view to save) or "edit"
    this.part = "views"; // of "edit": "views", or "buttons" for those at the left
    this.menu = ""; // the drop-down whose choices are showing
    this.showAll = false; // those with nothing in them too
    this.counts = null; // {key, data, menu, n}: the number of each choice, worked out before the draw
    this.input = null; // the name box
    this.names = new Map(); // Edit views: a view's name -> its box
    this.said = null; // what the last change did, with the way back: {words, back: [step]}
  }

  get view() { return this.views.view; }
  get list() { return this.views.list ?? []; }
  get now() { return shape.full(this.views.shape); }

  shut() { this.box = this.menu = ""; this.said = null; }

  /** The boxes to type a name in: made after a reading or a press, as Herdr refuses that while drawing. */
  boxes() {
    if (this.box !== "edit") return this.names.clear();
    for (const name of [...this.names.keys()]) if (!this.list.some((v) => v.name === name)) this.names.delete(name);
    for (const { name } of this.list) {
      if (this.names.has(name)) continue;
      const input = InputState.new({ placeholder: "Name" });
      input.set_value(name);
      input.on("submit", (_e, cx) => this.rename(cx));
      this.names.set(name, input);
    }
  }

  open(box) {
    this.box = this.box === box ? "" : box;
    this.part = "views";
    this.menu = "";
    this.boxes();
  }

  /** The numbers of the open drop-down's choices. The panel calls it wherever it works things out ahead of a draw. */
  number() {
    const { view, views } = this;
    if (this.box !== "filter" || !this.menu || !view.data) return;
    const v = this.now, data = views.whole(), key = JSON.stringify([this.menu, v, view.whose, [...view.closed], lib.localToday()]);
    if (this.counts?.key === key && this.counts.data === view.data && this.counts.glance === data.glance) return;
    const row = shape.picks(v, views.projects(), view.data.board).find((r) => r.key === this.menu);
    this.counts = row ? { key, data: view.data, glance: data.glance, menu: this.menu, n: shape.numbers(row, v, shape.counter(data, { seen: views.seen(), table: (w) => views.tasksIn(w) })) } : null;
  }

  // --- changing the list. A step: {args, after, undo, undone}: a command, what it means here, and the same to take it back ---

  /** One after the other; the first that is refused ends it, and what was done before it can be undone. `undoing`: what is being taken back; a
   *  part that is refused can be tried again. */
  run(steps, cx, words, undoing = null) {
    const { view, views } = this;
    if (view.busy.has("views")) return;
    view.busy.set("views", "view");
    view.notice = this.said = null;
    views.turn++; // a reading that began before this doesn't have it
    cx.notify();
    cx.spawn(async (cx) => {
      const did = [];
      let why = null;
      for (const s of steps) {
        const r = await view.gi(s.args[0] === "view" ? [s.args[0], "--on=mac", ...s.args.slice(1)] : s.args, 60000).catch((e) => ({ code: 1, stderr: String(e?.message ?? e) }));
        if (r.code !== 0) { why = lib.plain((r.stderr || r.stdout || "").trim() || `gi view exited ${r.code}`); break; }
        did.push(s);
      }
      views.turn++;
      await views.read();
      for (const s of did) s.after?.();
      const offer = did.at(-1)?.offer; // a view just made, which can have a button
      if (words && did.length) this.said = { words: why ? "Only a part of it is changed." : words, offer, back: did.reverse().map((s) => ({ args: s.undo, after: s.undone })) };
      if (undoing && why) this.said = { ...undoing, back: steps.slice(did.length) };
      view.busy.delete("views");
      views.changed(cx);
      if (why) view.notice = why;
      cx.notify();
    });
  }

  save(cx) {
    const { views } = this, v = this.now, from = views.on, names = this.list.map((x) => x.name);
    const name = shape.another(shape.nameOf(this.input.value()) || shape.suggest(v, views.projects(), names, this.view.data?.board), names);
    this.run([{ args: shape.makeArgs(name, v), undo: shape.removeArgs(name), offer: name,
      after: () => { if (views.on === from && views.draft && shape.same(views.draft, v)) { views.on = name; views.draft = null; this.box = ""; } },
      undone: () => { if (views.on === name && !views.draft) { views.on = from; views.draft = v; } } }], cx, `“${lib.clip(name, 60)}” is a view on this Mac now.`);
  }

  change(cx) {
    const { views } = this, was = views.pressed, v = this.now;
    this.run([{ args: shape.changeArgs(was.name, was, v), undo: shape.changeArgs(was.name, v, was),
      after: () => { if (views.on === was.name && views.draft && shape.same(views.draft, v)) { views.draft = null; this.box = this.menu = ""; } } }], cx, `“${lib.clip(was.name, 60)}” is changed.`);
  }

  /** Who works a view of tasks, picked on the worker's line. */
  agent(agent, cx) {
    const was = this.views.pressed, set = (from, to) => shape.changeArgs(was.name, { ...was, agent: from }, { ...was, agent: to });
    this.run([{ args: set(was.agent, agent), undo: set(agent, was.agent) }], cx, `“${lib.clip(was.name, 60)}” is changed.`);
  }

  /** Every name that was typed over. `shut`: Done was pressed. */
  rename(cx, shut = false) {
    const { views } = this, on = (from, to) => () => { if (views.on === from) views.on = to; };
    const steps = [...this.names].map(([from, input]) => [from, shape.nameOf(input.value())]).filter(([from, to]) => to && to !== from)
      .map(([from, to]) => ({ args: shape.renameArgs(from, to), after: on(from, to), undo: shape.renameArgs(to, from), undone: on(to, from) }));
    if (!steps.length) { if (shut) this.open("edit"); return cx.notify(); }
    if (shut) steps.at(-1).after = ((f) => () => { f(); this.box = ""; })(steps.at(-1).after);
    this.run(steps, cx, steps.length === 1 ? "The view has its new name." : `${steps.length} views have their new names.`);
  }

  move(v, by, cx) {
    const at = this.list.indexOf(v);
    this.run([{ args: shape.placeArgs(v.name, at + by), undo: shape.placeArgs(v.name, at) }], cx, `“${lib.clip(v.name, 60)}” is moved.`);
  }

  remove(v, cx) {
    const { views } = this, was = views.on === v.name, row = this.row, at = row.indexOf(v.name);
    const button = views.view.rail && views.onStrip?.(v.name) ? [{ args: shape.offArgs(v.name), undo: shape.buttonArgs(v.name, at) }] : [];
    this.run([...button, { args: shape.removeArgs(v.name), undo: shape.makeArgs(v.name, v, this.list.indexOf(v)), after: () => { if (views.on === v.name) views.on = ""; },
      undone: () => { if (was && !views.on && !views.draft) views.on = v.name; } }], cx, `View “${lib.clip(v.name, 60)}” is deleted. What was in it is still there.`);
  }

  // --- the buttons at the left (Overview) ---

  get row() { return this.views.strip?.row ?? shape.START; }

  /** A change of the row. `undo` takes back only this one: another window or `gi buttons` may have changed the row since. */
  buttons(args, undo, cx, words) {
    if (Date.now() - this.view.railMoved < 500) return; // the lines here just moved with it: the press may have been meant for another
    this.run([{ args, undo }], cx, words);
  }

  put(name, cx) { this.buttons(shape.buttonArgs(name), shape.offArgs(name), cx, `“${lib.clip(name, 60)}” is at the left.`); }

  strip(box, t) {
    const { view, views } = this, row = this.row;
    const head = (words) => box.child(div().text_size(12).font_semibold().child(words));
    head("Buttons at the left");
    const kept = v_flex().id("saved-buttons").w_full().gap(6);
    if (row.length > 5) kept.h(150).overflow_y_scrollbar();
    row.forEach((e, n) => {
      const name = shape.label(e), why = e === "sessions" && !view.listSessions ? " (shows when All live sessions is on)" : e === "mail" && view.alone ? " (needs a server)" : "";
      const line = h_flex().w_full().gap(6).items_center().child(div().flex_1().min_w(0).truncate().child(name + why));
      const move = (by) => (cx) => this.buttons(shape.buttonArgs(e, n + by), shape.buttonArgs(e, n), cx, `“${lib.clip(name, 60)}” is moved.`);
      if (n) line.child(view.button(`button-up-${n}`, "↑", move(-1), false, t));
      if (n < row.length - 1) line.child(view.button(`button-down-${n}`, "↓", move(1), false, t));
      if (e !== "topics") line.child(view.button(`button-off-${n}`, "Take off", (cx) => this.buttons(shape.offArgs(e), shape.buttonArgs(e, n), cx, `“${lib.clip(name, 60)}” is off. Nothing is deleted.`), false, t));
      kept.child(line);
    });
    box.child(kept);
    const names = [...shape.FIXED.values(), ...shape.FIXED.keys()];
    const offers = [...[...shape.FIXED].filter(([k]) => !row.includes(k) && !(k === "mail" && view.alone)),
      ...this.list.filter((v) => !row.includes(v.name) && !names.includes(v.name)).map((v) => [`view:${v.name}`, v.name])];
    if (offers.length) {
      head("Add");
      box.child(div().id("button-offers").w_full().max_h(90).overflow_y_scroll().child(h_flex().w_full().flex_wrap().gap(6)
        .children(offers.map(([key, name]) => view.button(`offer-${key}`, lib.clip(name, 40), (cx) => this.put(name, cx), false, t)))));
    }
    const foot = h_flex().w_full().flex_wrap().gap(6);
    if (views.strip?.own) foot.child(view.button("buttons-reset", "Back to the starting buttons", (cx) => this.buttons(["buttons", "--reset"], shape.rowArgs(row), cx, "These are the starting buttons."), false, t));
    box.child(foot.child(view.button("edit-done", "Done", () => { this.box = ""; }, true, t)));
  }

  // --- drawing ---

  draw(out) {
    const t = theme(), { view, views } = this, v = this.now, projects = views.projects(), n = views.count();
    const line = () => h_flex().w_full().flex_wrap().gap(6).items_center().px(10).py(4);
    const link = (id, words, press, lit) => view.button(id, words, press, lit, t);
    const says = line().child(div().flex_1().min_w(160).text_size(12).text_color(t.dim).child(`${shape.says(v, projects)}${n === null ? "" : ` · ${n}`}`));
    for (const b of this.kept()) says.child(b);
    out.child(says.child(link("shape-filter", this.box === "filter" ? "Close filter" : "Filter", () => this.open("filter"), this.box === "filter" || !!views.draft))
      .child(link("shape-edit", "Edit views", (cx) => (this.box === "edit" ? this.rename(cx, true) : this.open("edit")), this.box === "edit")));
    if (this.box === "filter") this.drops(out, v, projects, t);
    if (this.box === "edit") this.editor(out, t);
    this.foot(out);
  }

  /** Each filter that has no drop-down everywhere (priority, label, agent), with its ✕. */
  kept() {
    const { view, views } = this, v = this.now, t = theme();
    return v.filters.map(([k, value], i) => view.button(`kept-${i}`, `✕ ${lib.filterWords(view.data?.board, { filters: [[k, value]] })}`, (cx) => views.put({ ...v, filters: v.filters.filter((_, j) => j !== i) }, cx), true, t));
  }

  /** Under the picks: keep them, or put them back; and what the last change did, with its Undo. */
  foot(out) {
    const t = theme(), { view, views } = this;
    const line = () => h_flex().w_full().flex_wrap().gap(6).items_center().px(10).py(4);
    const link = (id, words, press, lit) => view.button(id, words, press, lit, t);
    this.saver(out, line, link, this.now, views.projects());
    if (view.busy.has("views")) out.child(line().child(div().text_size(12).text_color(t.working).child("Saving…")));
    const offer = this.said?.offer, put = offer && view.railed && views.onStrip && !this.row.includes(offer);
    if (this.said) out.child(line().child(div().flex_1().min_w(160).text_size(12).child(this.said.words))
      .children(put ? [link("shape-put", "Put it at the left", (cx) => this.put(offer, cx))] : [])
      .child(link("shape-undo", "Undo", (cx) => this.run(this.said.back, cx, "", this.said), true)).child(link("shape-ok", "OK", () => { this.said = null; })));
  }

  drops(out, v, projects, t) {
    const { view, views } = this, rows = shape.picks(v, projects, view.data?.board), open = rows.find((r) => r.key === this.menu);
    const box = v_flex().w_full().gap(6).px(10).py(6).bg(t.surface);
    box.child(h_flex().w_full().flex_wrap().gap(6).children(rows.map((r) => view.button(`drop-${r.key}`, `${r.name}: ${lib.clip(r.now, 40)} ${r === open ? "▴" : "▾"}`, () => { this.menu = r === open ? "" : r.key; this.showAll = false; this.number(); }, r === open || !r.plain, t))));
    if (open) {
      const { some, more } = shape.offered(open, this.counts?.menu === open.key ? this.counts.n : null, this.showAll);
      const choices = div().id("choices").w_full().max_h(170).overflow_y_scroll(); // not `…scrollbar()`, which needs a height: see the list of views below
      box.child(choices.child(h_flex().w_full().flex_wrap().gap(6)
        .children(some.map((o) => view.button(`choice-${o.i}`, o.label, (cx) => { this.menu = ""; views.put({ ...v, ...o.set }, cx); }, o.on, t)))
        .children(more ? [view.button("choices-all", "Show all", () => { this.showAll = true; }, false, t)] : [])));
    }
    out.child(box);
  }

  field(input) { return div().flex_1().min_w(140).border(1).border_color(theme().border).rounded(6).px(8).py(2).child(Input.new(input)); }

  /** Something is picked that isn't kept: change the pressed view, make a new one, or put it back. */
  saver(out, line, link, v, projects) {
    const { views } = this, was = views.pressed;
    if (!views.draft) return;
    const bar = line();
    if (this.box === "name") {
      return out.child(bar.child(div().text_size(12).child("Name of the view")).child(this.field(this.input))
        .child(link("shape-save", "Save", (cx) => this.save(cx), true)).child(link("shape-no-name", "Cancel", () => { this.box = "filter"; })));
    }
    const say = (words) => bar.child(div().flex_1().min_w(160).text_size(12).font_semibold().child(words));
    const twin = this.list.find((x) => (x.what ?? "") === v.what && shape.same(x, v)), back = (label) => link("shape-back", label, (cx) => views.put(was ?? shape.PLAIN, cx));
    if (twin) return out.child(say(`This is your view “${lib.clip(twin.name, 60)}”.`).child(link("shape-twin", "Open it", (cx) => views.press(twin, cx), true)).child(back("Cancel")));
    say(was ? `“${lib.clip(was.name, 60)}”, changed` : "Keep this as a view?");
    if (was) bar.child(link("shape-change", `Change “${lib.clip(was.name, 30)}”`, (cx) => this.change(cx), true));
    bar.child(link("shape-name", was ? "Save as a new view" : "Save as a view", () => {
      this.input = InputState.new({ placeholder: "Name of the view" });
      this.input.set_value(shape.suggest(v, projects, this.list.map((x) => x.name), this.view.data?.board));
      this.input.on("submit", (_e, cx) => this.save(cx));
      this.box = "name";
    }, !was));
    out.child(bar.child(back(was ? "Put back" : "Clear")));
  }

  editor(out, t) {
    const { view } = this, box = v_flex().id("edit-views").w_full().gap(6).px(10).py(6).bg(t.surface);
    const head = (words) => box.child(div().text_size(12).font_semibold().child(words));
    if (view.railed && this.views.onStrip) {
      const part = (id, words, key) => view.button(id, words, () => { this.part = key; this.boxes(); }, this.part === key, t);
      box.child(h_flex().flex_wrap().gap(6).child(part("part-views", "Views", "views")).child(part("part-buttons", "Buttons at the left", "buttons")));
      if (this.part === "buttons") { this.strip(box, t); return out.child(box); }
    }
    // The switches first, and only the list of views scrolls: below a long list they and Done were out of sight.
    // Herdr's scrolling box takes its size from `h`, not from `max_h`: with a most alone it is cut off and never moves.
    const saved = v_flex().id("saved-views").w_full().gap(6);
    if (this.list.length > 4) saved.h(150).overflow_y_scrollbar();
    head("Switches");
    const shows = (id, words, on) => view.button(id, words, (cx) => { view.asCards = on; view.save(); cx.notify(); }, !!view.asCards === on, t);
    box.child(h_flex().gap(6).items_center().child(div().text_size(12).text_color(t.dim).child("Show as")).child(shows("cards-off", "Lines", false)).child(shows("cards-on", "Cards", true)));
    const sessions = (id, words, on) => view.button(id, words, (cx) => view.showSessions(on, cx), !!view.listSessions === on, t);
    box.child(h_flex().flex_wrap().gap(6).items_center().child(div().text_size(12).text_color(t.dim).child("All live sessions")).child(sessions("sessions-off", "Off", false)).child(sessions("sessions-on", "On", true)));
    const once = (id, words, on) => view.button(id, words, (cx) => view.showPick(on, cx), !!view.pickOne === on, t);
    box.child(h_flex().flex_wrap().gap(6).items_center().child(div().text_size(12).text_color(t.dim).child("Pick a project once")).child(once("pick-off", "Off", false)).child(once("pick-on", "On", true)));
    const strip = (id, words, on) => view.button(id, words, (cx) => view.showRail(on, cx), !!view.rail === on, t);
    box.child(h_flex().flex_wrap().gap(6).items_center().child(div().text_size(12).text_color(t.dim).child("Buttons at the left")).child(strip("rail-off", "Off", false)).child(strip("rail-on", "On", true)));
    head("Views on this Mac");
    this.list.forEach((v, n) => {
      const input = this.names.get(v.name), row = h_flex().w_full().gap(6).items_center();
      row.child(input ? this.field(input) : div().flex_1().min_w(0).child(lib.clip(v.name, 60)));
      if (n) row.child(view.button(`up-${n}`, "↑", (cx) => this.move(v, -1, cx), false, t));
      if (n < this.list.length - 1) row.child(view.button(`down-${n}`, "↓", (cx) => this.move(v, 1, cx), false, t));
      saved.child(row.child(view.button(`delete-${n}`, "Delete", (cx) => this.remove(v, cx), false, t)));
    });
    box.child(saved);
    out.child(box.child(h_flex().child(view.button("edit-done", "Done", (cx) => this.rename(cx, true), true, t))));
  }
}
