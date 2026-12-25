// All projects' views: a button for each, and what a pressed one shows. `gi view` keeps them, core/view.js says what fits, lines.js makes the
// things. A view of tasks is the table of tasks with its filters set; any other is a list here. With none pressed, All projects shows everything (`all`
// in topics.js). "Filter" shapes one (list-shaping.js). A view only shows: nothing is answered or changed by one.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";
import * as lines from "./lines.js";
import * as shape from "./list-shape.js";
import { Shaping } from "./list-shaping.js";

const { rules } = lines;
const MORE = "view", LEFT = "outside"; // how many lines are shown, and what isn't in the picks, among what else is unfolded

export class Views {
  constructor(view) {
    this.view = view;
    this.list = null; // `gi view`: null until it is read
    this.error = null; // why it couldn't be read
    this.on = ""; // the pressed one's name
    this.draft = null; // what is picked in Filter and not kept: a view in full, without a name
    this.turn = 0; // changes made here: a reading of the list that began before one is old
    this.shaping = new Shaping(this);
    this.things = null; // {data, glance, what, all}: worked out once for each reading
    this.folded = null; // {key, data, list}: what is folded under it
    this.made = null; // {key, ...}: what the pressed one shows, worked out before the draw where it can be
  }

  /** The pressed view, as it is kept; null: none, or one that is gone. */
  get pressed() { return this.list?.find((v) => v.name === this.on) ?? null; }
  /** What is shown: the picks that aren't kept, else the pressed view; null: everything. */
  get shape() { return this.draft ?? this.pressed; }
  /** The same, if it is a list here and not the table of tasks. */
  get now() { return this.shape?.what === "task" ? null : this.shape; }
  /** The pressed view of tasks, which the worker can be started on: as it is kept, so not while its picks are changed. It knows no "active" project. */
  get worked() { const v = this.pressed; return v?.what === "task" && !this.draft && v.project !== rules.ACTIVE ? v : null; }

  lit(v) { return this.view.topics.allProjects && this.on === v.name; }

  /** After every change of the list, the pressed one or the picks: the table follows, and picks that change nothing are none. */
  sync() {
    if (this.draft && this.list && shape.same(this.draft, this.pressed ?? shape.PLAIN)) this.draft = null;
    const tasks = this.shape?.what === "task";
    this.view.topics.mode = tasks ? "tasks" : "need";
    this.view.query = tasks ? shape.queryOf(shape.full(this.shape)) : lib.PLAIN;
    this.shaping.boxes();
  }

  /** A reading of `gi view`, settled. */
  take(got) {
    if (got.status === "fulfilled") this.list = got.value;
    this.error = got.status === "fulfilled" ? null : String(got.reason?.message ?? got.reason);
    this.sync();
  }

  async read() { this.take((await Promise.allSettled([this.view.json(["view"])]))[0]); }

  /** What is shown is another: worked out before the draw. */
  changed(cx) {
    const view = this.view;
    this.sync();
    view.settle(cx);
    this.prepare();
    view.save();
    cx.notify();
  }

  /** Picks, kept by nobody yet. An open card closes; what was typed in it stays. */
  put(v, cx) {
    const view = this.view;
    this.draft = shape.full(v);
    view.pick = null;
    view.unfolded.delete(MORE);
    view.unfolded.delete("all");
    view.topics.scroll.scroll_to_item(0);
    this.changed(cx);
  }

  /** A second press shows everything again; with picks that aren't kept, the view as it was. */
  press(v, cx) {
    const view = this.view, off = this.lit(v) && !this.draft;
    view.unfolded.delete(MORE);
    view.choose("topics", cx, off ? "" : v.name);
    view.topics.inside = true;
    this.prepare();
    view.save();
  }

  /** All of them, on as many lines as it takes, and under them what is shown and the way to change it. */
  row() {
    const t = theme(), view = this.view;
    const row = h_flex().id("views").w_full().flex_wrap().gap(6).items_center().px(10).pt(6);
    (this.list ?? []).forEach((v, n) => row.child(view.button(`view-${n}`, lib.clip(v.name, 40), (cx) => this.press(v, cx), this.lit(v), t)));
    if (this.error) row.child(div().min_w(0).text_size(12).text_color(t.blocked).child(`Can't read your views: ${lib.plain(this.error, false)}`));
    const out = v_flex().w_full().flex_none().pb(4).border_b(1).border_color(t.border).child(row);
    this.shaping.draw(out);
    return out;
  }

  /** The projects that can be picked, worked out once for each reading. */
  projects() {
    const { data } = this.view, glance = this.view.topics.data;
    if (this.named?.data !== data || this.named.glance !== glance) this.named = { data, glance, all: data ? lines.projectsOf({ ...data, glance }) : [] };
    return this.named.all;
  }

  /** The table's lines for a view of tasks: whole, what is due and doesn't fit too. Worked out once for each reading and shape. */
  table() {
    const view = this.view, { data } = view, key = JSON.stringify([this.shape, view.whose, [...view.closed], view.pick, lib.localToday()]);
    if (this.rows?.key !== key || this.rows.data !== data || this.rows.status !== data.status) {
      const { groups } = lib.taskList(data, view.query, { keep: view.taskKeep(), open: new Map([["all", Infinity]]) });
      this.rows = { key, data, status: data.status, all: groups.flatMap((g) => g.rows), n: groups.reduce((n, g) => n + (g.name === lib.DUE_GROUP ? 0 : g.n), 0) };
    }
    return this.rows;
  }

  /** How many things are shown; null when that isn't said: with nothing picked, or nothing read. */
  count() { return !this.shape || !this.view.data ? null : this.now ? this.ready().d.n : this.table().n; }

  /** While picks aren't kept, no more than half a view: what needs the user and isn't in it, folded, on top. Together with what is in it, that is the number
   *  on Projects. */
  outside() {
    const view = this.view, { data } = view;
    if (!this.draft || !data) return [];
    const inside = this.now ? this.ready().inside : new Set(this.table().all.flatMap((l) => [l.id, `c:t:${l.ref}`]));
    const key = JSON.stringify([view.pick, view.whose, [...view.unfolded], [...view.closed]]);
    if (this.left?.key !== key || this.left.data !== data || this.left.inside !== (this.made ?? this.rows)) {
      const rows = lib.needs(data).filter((l) => lib.visible(l, view.whose) && !view.gone(l) && !inside.has(l.id)).map((l) => lib.listRow(l));
      this.left = { key, data, inside: this.made ?? this.rows, list: lib.folded(LEFT, "Waits for you or is due, and isn't in this", rows, view.unfolded, view.pick) };
    }
    return this.left.list;
  }

  /** What the pressed view shows: {d, top, byId, ids}. */
  ready() {
    const view = this.view, now = this.now, { data } = view, glance = view.topics.data;
    if (!now || !data) return (this.made = null);
    const v = rules.tidy(now), size = view.unfolded.get(MORE) ?? lines.SHOWN;
    const at = Date.now(), today = lib.localToday(new Date(at));
    const key = JSON.stringify([v, size, view.whose, [...view.closed], today]);
    if (this.made?.key === key && this.made.data === data && this.made.glance === glance) return this.made;
    const whole = { ...data, glance, alone: view.alone };
    if (this.things?.data !== data || this.things.glance !== glance || this.things.what !== v.what) this.things = { data, glance, what: v.what, all: lines.thingsOf(whole, at, rules.kinds(v.what)) };
    const places = new Map(), on = (p) => places.get(p) ?? places.set(p, lib.place(data, p)).get(p);
    const seen = this.things.all.filter((x) => lib.visible({ ...on(x.project), ...(x.area && { area: x.area }) }, view.whose) && !view.gone({ ref: x.what === "task" ? x.id.slice(5) : null, id: x.pick }));
    // narrowed by place or time: what is due but doesn't fit is said first, as in the table
    const wide = v.place || v.minutes ? { ...v, place: "", minutes: 0 } : null;
    const missed = wide ? seen.filter((x) => rules.isDue(x, today) && rules.fits(wide, x, today) && !rules.fits(v, x, today)) : [];
    const line = (x) => lines.lineOf(x, v, at, today);
    const d = lines.drawn(seen, v, { data: whole, now: at, today, size }), byId = new Map(seen.map((x) => [x.id, x]));
    const top = missed.length ? [{ sect: lib.DUE_GROUP, n: missed.length }, ...missed.map(line)] : [];
    return (this.made = { key, data, glance, d, top, byId, size, inside: new Set([...missed, ...seen.filter((x) => rules.fits(v, x, today))].map((x) => x.pick).filter(Boolean)), ids: [...top, ...d.rows].filter((r) => r.id).map((r) => byId.get(r.id).pick).filter(Boolean) });
  }

  /** Both worked out now, not in the draw, which Herdr stops if it takes long: after a reading, a press, and "N more". */
  prepare() {
    if (!this.view.data) return;
    if (this.ready()) this.under();
    else if (this.shape) this.table();
    this.outside();
  }

  /** Under a view: what waits for a reply, finished, answered today and put off, folded. Kept as `ready` is, and by which card is open. */
  under() {
    const view = this.view, { data } = view, key = JSON.stringify([view.pick, view.whose, [...view.unfolded], [...view.closed], this.now?.what]);
    if (this.folded?.key !== key || this.folded.data !== data) this.folded = { key, data, list: view.one(true).below.filter((x) => this.now?.what !== "result" || x.fold !== "finished") };
    return this.folded.list;
  }

  /** The lines that open a card, of a view of what waits for the user: there the first one opens by itself. */
  ids() {
    const got = this.ready();
    return got && rules.kinds(this.now.what).some((k) => k === "plan" || k === "question" || k === "try") ? got.ids : [];
  }

  draw(box) {
    const t = theme(), view = this.view, got = this.ready(), { d } = got;
    const say = (words, color = t.dim) => div().w_full().min_w(0).px(10).py(4).text_size(12).text_color(color).child(words);
    view.topics.unlisted(box, [...got.ids, ...this.outside().map((x) => x.row?.id), ...this.under().map((x) => x.row?.id)]);
    if (d.missing) box.child(say(d.missing, t.blocked));
    if (d.empty) {
      box.child(div().w_full().p(14).text_size(13).text_color(t.dim).child("Nothing here now. The line above says what this view looks for."));
      box.child(h_flex().gap(6).px(14).children(this.draft ? [] : [view.button("empty-filter", "Change the filter", () => { this.shaping.box = "filter"; })]).child(view.button("empty-all", "Show everything", (cx) => { view.choose("topics", cx); view.topics.inside = true; })));
    }
    for (const r of [...got.top, ...d.rows]) box.child(r.sect ? view.entry(r) : this.line(got.byId.get(r.id), r));
    if (d.n > got.size) box.child(view.entry({ more: MORE, words: `${d.n - got.size} more`, to: got.size + lib.OPEN_STEP }));
  }

  line(x, r) {
    const view = this.view, right = [r.on, r.side].filter(Boolean).join(" · ");
    if (x.open) return view.topics.row(`view-${x.id}`, false, lib.STAND_DOTS[x.status], r.title, r.sub, right, (cx) => view.topics.show(x.open.name, cx, x.open.key));
    const dot = x.what === "task" ? { works: "green", blocked: "yellow", needs: "red" }[x.status] ?? "grey" : x.what === "result" ? "green" : x.what === "message" ? "grey" : "red";
    return view.entry({ row: { id: x.pick, dot, title: r.title, sub: r.sub, right, late: r.late, closes: x.todoist && `t${x.todoist}` } });
  }
}
