// All projects' views: a button for each, and what a pressed one shows. `gi view` keeps them, core/view.js says what fits, lines.js makes the
// things. A view of tasks is the table of tasks with its filters set; any other is a list here. With none pressed, All projects shows everything (`all`
// in topics.js). "Filter" shapes one (list-shaping.js). A view only shows: nothing is answered or changed by one.
import { div } from "gpui-kit";
import { h_flex, v_flex } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";
import * as lines from "./lines.js";
import * as shape from "./list-shape.js";
import { Saved } from "./list-shaping.js";
import { drawMove, starting } from "./move.js";
import * as rail from "./rail.js";

const { rules } = lines;
const MORE = "view", SIGNED = "signed", LEFT = "outside", MISSED = "missed"; // how many lines are shown, and what isn't in the picks, among what else is unfolded

export class Views extends Saved {
  constructor(view) {
    super(view);
    this.things = null; // {data, glance, what, all}: worked out once for each reading
    this.folded = null; // {key, data, list}: what is folded under it
    this.made = null; // {key, ...}: what the pressed one shows, worked out before the draw where it can be
    this.move = null; // Move was pressed in the queue (move.js)
  }

  /** The same, if it is a list here and not the table of tasks. */
  get now() {
    const here = this.here;
    if (!here) return this.shape?.what === "task" ? null : this.shape;
    const v = this.there?.key === here.project && (this.there.work ? shape.TASKS : this.list?.find((x) => x.name === this.there.name)); // of a project's page: tasks too are lines there; `work`: the button at the left
    return v ? rules.inProject(v, here) : null;
  }

  /** Is a list of topics and sessions shown? Then Herdr's live list is read, also with the list of all sessions off. */
  get wantsLive() { return this.now?.what === "work" || !!this.view.railed && this.stripViews().some((v) => v.what === "work"); }

  // --- the buttons at the left. `strip`: `gi buttons`, null: not read, or a gi that has none: the starting row ---

  /** One that failed leaves the row as it was. */
  takeStrip(got) { if (got.status === "fulfilled") this.strip = Array.isArray(got.value?.row) ? got.value : null; }
  async readStrip() { this.takeStrip((await Promise.allSettled([this.view.rail ? this.view.json(["buttons"]) : null]))[0]); }
  async read() {
    await super.read();
    await this.readStrip();
  }
  /** The views that have a button. */
  stripViews() { return (this.strip?.row ?? []).map((e) => !shape.FIXED.has(e) && this.list?.find((v) => v.name === e)).filter(Boolean); }
  /** A view's button at the left is pressed: the page has no row of the other views. */
  get alone() { return !!this.view.railed && rail.lit(this.view).startsWith("view:"); }
  onStrip(name) { return this.stripViews().some((v) => v.name === name); }

  /** The red number of each view's button: what waits or is due among the things the view shows, counted as Overview's. Once for each reading. */
  countReds() {
    const { view } = this, { data } = view, glance = view.topics.data, on = view.railed ? this.stripViews() : [];
    if (!data || !on.length) return (this.reds = null);
    const at = Date.now(), today = lib.localToday(new Date(at)), p = view.picked;
    const key = JSON.stringify([on, view.whose, [...view.closed], p, today]);
    if (this.reds?.key === key && this.reds.data === data && this.reds.glance === glance) return;
    const n = {}, kinds = new Map(), whole = this.whole(), seen = this.seen(), place = p && this.projects().find((x) => x.project === p);
    const needs = lib.needs(data).filter((l) => lib.visible(l, view.whose) && !view.gone(l)), short = Object.keys(data.failed ?? {}).length;
    const waits = new Set(needs.map((l) => l.id)); // only what can be red is held against each view: Herdr stops what takes long
    // made at most three times, not for each kind of view: a task that is asked about is the question only where questions are, and sessions change their topic
    const sort = (what) => ["question", "session"].find((k) => rules.kinds(what).includes(k)) ?? "";
    const made = (key) => lines.thingsOf(whole, at, [...new Set(on.filter((v) => sort(v.what) === key).flatMap((v) => rules.kinds(v.what)))]).filter((x) => (x.status === "needs" || waits.has(x.pick)) && seen(x));
    const things = (what) => (kinds.get(sort(what)) ?? kinds.set(sort(what), made(sort(what))).get(sort(what))).filter((x) => rules.kinds(what).includes(x.what));
    for (const one of on) {
      const v = p ? rules.inProject(one, { project: p, area: place?.area ?? "", active: !!place?.active }) : rules.tidy(one);
      if (!v) { n[one.name] = ""; continue; } // it means nothing on that project's page
      let found = [], ids;
      if (v.what === "task" && !p) {
        const { groups } = lib.taskList(data, shape.queryOf(shape.full(one)), { keep: view.taskKeep(one), open: new Map([["all", Infinity]]) });
        const picks = new Map(things("task").map((x) => [x.id.slice(5), x.pick])); // a task of the list is named otherwise than its card
        ids = new Set(groups.flatMap((g) => g.rows).flatMap((l) => [l.id, `c:t:${l.ref}`, picks.get(l.ref)]));
      } else {
        const wide = v.place || v.minutes ? { ...v, place: "", minutes: 0 } : v; // what is due and doesn't fit the place or time is shown too
        found = things(v.what).filter((x) => rules.fits(v, x, today) || rules.isDue(x, today) && rules.fits(wide, x, today));
        ids = new Set(found.map((x) => x.pick).filter(Boolean));
      }
      const red = needs.filter((l) => ids.has(l.id)), counted = new Set(red.map((l) => l.id));
      const count = red.length + found.filter((x) => x.status === "needs" && !counted.has(x.pick)).length;
      n[one.name] = count || short ? `${count}${short ? "?" : ""}` : "";
    }
    this.reds = { key, data, glance, n };
  }

  /** The project whose own page is shown, {project, area, active}; null on any other page. */
  get here() {
    const { topics } = this.view, key = topics.proj;
    if (!key || key === "Private" || key.startsWith("area:") || topics.opened || topics.allProjects) return null;
    const p = this.projects().find((x) => x.project === key);
    return { project: key, area: p?.area ?? "", active: !!p?.active };
  }
  /** The pressed view of tasks, which the worker can be started on: as it is kept, so not while its picks are changed. It knows no "active" project. */
  get worked() { const v = this.pressed; return v?.what === "task" && !this.draft && v.project !== rules.ACTIVE ? v : null; }

  lit(v) { return this.here ? this.there?.key === this.here.project && this.there.name === v.name : this.view.topics.allProjects && super.lit(v); }

  /** The same views over a project's page. What is pressed there is kept nowhere, and All projects' own stays as it was. */
  pageRow() {
    const t = theme(), here = this.here, row = h_flex().id("views").w_full().flex_none().flex_wrap().gap(6).items_center().px(10).py(6);
    (this.list ?? []).forEach((v, n) => {
      if (rules.inProject(v, here) && !(this.view.railed && this.onStrip(v.name))) row.child(this.view.button(`view-${n}`, lib.clip(v.name, 40), (cx) => this.pressHere(v, here.project, cx), this.lit(v), t));
    });
    return row;
  }

  pressHere(v, key, cx) {
    const view = this.view;
    this.there = this.lit(v) ? null : { key, name: v.name };
    for (const k of [MORE, MISSED, SIGNED]) view.unfolded.delete(k);
    view.pick = null;
    view.topics.scroll.scroll_to_item(0);
    this.prepare();
    if (this.there) view.cardRow.start(cx);
    cx.notify();
  }

  /** The table follows too. */
  sync() {
    super.sync();
    const tasks = this.shape?.what === "task";
    this.view.topics.mode = tasks ? "tasks" : "need";
    this.view.query = tasks ? shape.queryOf(shape.full(this.shape)) : lib.PLAIN;
  }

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
    if (!off) view.cardRow.start(cx);
  }

  /** All of them, on as many lines as it takes, and under them what is shown and the way to change it. */
  row() {
    const out = v_flex().w_full().flex_none().pb(4).border_b(1).border_color(theme().border).child(this.buttons());
    if (this.view.railed && this.strip?.why) out.child(div().w_full().min_w(0).px(10).pt(4).text_size(12).text_color(theme().blocked).child(this.strip.why));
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

  /** How many tasks the table would have for these picks, without what is due and doesn't fit. */
  tasksIn(v) {
    const { view } = this, { groups } = lib.taskList(view.data, shape.queryOf(v), { keep: view.taskKeep(v), open: new Map([["all", Infinity]]) });
    return groups.reduce((n, g) => n + (g.name === lib.DUE_GROUP ? 0 : g.n), 0);
  }

  /** How many things are shown; null when that isn't said: with nothing picked, or nothing read. */
  count() { return !this.shape || !this.view.data ? null : this.now ? this.ready().d.n : this.table().n; }

  /** Under a view, or the table, with nothing in it: the topics that fit, if there are. Worked out once for each reading and shape. */
  topicsInstead() {
    const { data, whose, alone } = this.view, glance = this.view.topics.data, key = JSON.stringify([this.shape, whose, lib.localToday()]);
    if (!this.shape || !data) return null;
    if (this.others?.key !== key || this.others.data !== data || this.others.glance !== glance) {
      const keep = (x) => lib.visible({ ...lib.place(data, x.project), ...(x.area && { area: x.area }) }, whose);
      this.others = { key, data, glance, found: lines.instead(this.shape, { ...data, glance, alone, own: this.view.own }, { keep }) };
    }
    return this.others.found && this.topicsLine(this.others.found);
  }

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
    const v = rules.tidy(now), size = view.unfolded.get(MORE) ?? lines.SHOWN, signs = view.unfolded.get(SIGNED) || 0;
    const at = Date.now(), today = lib.localToday(new Date(at));
    const key = JSON.stringify([v, size, signs, view.unfolded.has(MISSED), [...view.unfolded].filter(([k]) => /^(queue|steps):/.test(k)), view.whose, [...view.closed], today]);
    const jobs = view.jobs?.got;
    if (this.made?.key === key && this.made.data === data && this.made.glance === glance && this.made.jobs === jobs) return this.made;
    const whole = this.whole();
    if (this.things?.data !== data || this.things.glance !== glance || this.things.what !== v.what) this.things = { data, glance, what: v.what, all: lines.thingsOf(whole, at, rules.kinds(v.what)) };
    const seen = this.things.all.filter(this.seen());
    // narrowed by place or time: what is due but doesn't fit is said first, as in the table
    const wide = v.place || v.minutes ? { ...v, place: "", minutes: 0 } : null;
    const missed = wide ? seen.filter((x) => rules.isDue(x, today) && rules.fits(wide, x, today) && !rules.fits(v, x, today)) : [];
    const line = (x) => lines.lineOf(x, v, at, today), paged = v.group !== "queue" && seen.some((x) => x.out && rules.fits(v, x, today)); // these are tall: a press shows the next ones in their place
    const d = lines.drawn(seen, v, { data: whole, now: at, today, open: view.unfolded, ...(paged ? { size: lines.DONE_SHOWN, page: size / lib.OPEN_STEP - 1 } : { size }), signs: Math.ceil(signs / lib.OPEN_STEP) }), byId = new Map(seen.map((x) => [x.id, x]));
    const many = missed.length > lib.DUE_SHOWN && { fold: MISSED, name: lib.DUE_GROUP, n: missed.length, open: view.unfolded.has(MISSED) };
    const top = !missed.length ? [] : [many || { sect: lib.DUE_GROUP, n: missed.length }, ...(many && !many.open ? [] : missed.map(line))];
    return (this.made = { key, data, glance, jobs, d, top, byId, size, paged, signs, inside: new Set([...missed, ...seen.filter((x) => rules.fits(v, x, today))].map((x) => x.pick).filter(Boolean)), ids: [...top, ...d.rows].filter((r) => r.id).map((r) => byId.get(r.id)?.pick).filter(Boolean) });
  }

  /** What the things of a list here are made of. */
  whole() { const { view } = this; return { ...view.data, glance: view.topics.data, jobs: view.jobs?.got, alone: view.alone, own: view.own }; }

  /** May this thing be seen: "Whose" lets it by, and it wasn't just closed. */
  seen() {
    const { view } = this, places = new Map(), on = (p) => places.get(p) ?? places.set(p, lib.place(view.data, p)).get(p);
    return (x) => lib.visible({ ...on(x.project), ...(x.area && { area: x.area }) }, view.whose) && !view.gone({ ref: x.what === "task" ? x.id.slice(5) : null, id: x.pick });
  }

  /** Both worked out now, not in the draw, which Herdr stops if it takes long: after a reading, a press, and "N more". */
  prepare() {
    if (!this.view.data) return;
    if (this.wantsLive && !("live" in this.view.data)) this.view.data = { ...this.view.data, ...this.view.liveSessions() };
    if (this.view.data.board) lib.taskGroups(this.view.data); // All projects counts every task, also folded: kept with the reading
    const got = this.ready();
    if (got) this.under();
    else if (this.shape) this.table();
    if (this.shape && !(got ? got.d.n : this.table().n)) this.topicsInstead();
    this.outside();
    this.shaping.number();
    this.countReds();
  }

  /** Under a view: what waits for a reply, finished, answered today and put off, folded. Kept as `ready` is, and by which card is open. */
  under() {
    const view = this.view, { data } = view, key = JSON.stringify([view.pick, view.whose, [...view.unfolded], [...view.closed], this.now?.what]);
    if (this.folded?.key !== key || this.folded.data !== data) this.folded = { key, data, list: view.one(true).below.filter((x) => !["result", "work"].includes(this.now?.what) || x.fold !== "finished") };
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
    const here = this.here;
    view.topics.unlisted(box, [...got.ids, ...(here ? [] : [...this.outside(), ...this.under()].map((x) => x.row?.id))]);
    if (d.missing) box.child(say(d.missing, t.blocked));
    if (d.empty && here) box.child(say("Nothing here now."));
    else if (d.empty) {
      box.child(div().w_full().p(14).text_size(13).text_color(t.dim).child("Nothing here now. The line above says what this view looks for."));
      const topics = this.topicsInstead();
      if (topics) box.child(topics);
      box.child(h_flex().gap(6).px(14).children(this.draft ? [] : [view.button("empty-filter", "Change the filter", () => { this.shaping.box = "filter"; })]).child(view.button("empty-all", "Show everything", (cx) => { view.choose("topics", cx); view.topics.inside = true; })));
    }
    if (view.topics.told) box.child(say(view.topics.told, t.working));
    const queued = !here && rules.tidy(this.now).group === "queue";
    if (queued && this.move) return drawMove(this, box);
    if (queued) box.child(h_flex().px(10).py(2).child(view.button("move", "Move", (cx) => { this.move = starting(); cx.notify(); })));
    if (d.why) box.child(say(d.why, t.dim));
    if (d.head) box.child(v_flex().w_full().px(10).py(4).child(say(d.head[0], t.foreground)).children(d.head[1] ? [say(d.head[1])] : []));
    for (const r of [...got.top, ...d.rows]) {
      const x = r.id && (got.byId.get(r.id) ?? d.runs?.get(r.id));
      if (r.wish) box.child(r.under ? div().w_full().min_w(0).pl(22).child(say(r.wish)) : say(r.wish));
      else if (r.jobs) box.child(this.tappable("open-jobs", h_flex().pl(32).py(4).text_size(12).text_color(t.accent).child(r.jobs), (cx) => view.choose("jobs", cx)));
      else if (r.job) box.child(this.tappable(`clock-${r.job}`, h_flex().w_full().min_w(0).gap(8).pl(32).pr(10).py(2).text_size(12).text_color(t.muted).child(div().flex_1().min_w(0).truncate().child(r.step)).child(div().flex_none().text_color(t.dim).child(r.side)), (cx) => this.openJob(r.job, cx)));
      else if (r.step) box.child(h_flex().w_full().min_w(0).gap(8).pl(32).pr(10).py(2).text_size(12).text_color(r.here ? t.foreground : t.dim).child(div().flex_1().min_w(0).truncate().child(r.step)).child(div().flex_none().child(r.side)));
      else if (r.page) { box.child(this.toPage(got.byId.get(r.page) ?? d.runs.get(r.page))); view.openHere?.add(`steps:${r.page}`); }
      else box.child(r.fold || r.more ? view.entry(r) : r.sect ? this.head(r) : this.line(x, r));
      for (const e of x?.sessions ?? []) box.child(div().w_full().min_w(0).pl(14).child(view.topics.liveLine(e))); // under its topic, for "work"
    }
    if (got.paged) this.pages(box, MORE, d.n, d.page + 1);
    else if (d.n - d.tucked > got.size) box.child(view.entry({ more: MORE, words: `${d.n - d.tucked - got.size} more`, to: got.size + lib.OPEN_STEP }));
    if (!d.signed) return;
    const open = view.unfolded.get(SIGNED);
    box.child(view.entry({ fold: SIGNED, name: rules.STATUS.signed, n: d.signed.n, open: !!open }));
    if (!open) return;
    for (const r of d.signed.rows) box.child(this.line(got.byId.get(r.id), r));
    this.pages(box, SIGNED, d.signed.n, got.signs / lib.OPEN_STEP);
  }

  /** The way to the next page of topics that are done, and back. `page`: from 1. */
  pages(box, key, n, page) {
    const left = n - page * lines.DONE_SHOWN;
    if (left > 0) box.child(this.view.entry({ more: key, words: `${left} more`, to: (page + 1) * lib.OPEN_STEP }));
    if (page > 1) box.child(this.view.entry({ more: key, back: true, words: "Back to the newer ones", to: (page - 1) * lib.OPEN_STEP }));
  }

  /** A group's name and number, and "OK to all" where it has more than one that is done and unsigned. */
  head(r) {
    const row = this.view.entry(r);
    if (!r.ok) return row;
    const { of } = r.ok, runs = of.map((p) => ["topic", "--project", p.project, "--until", String(p.until), "--", "ok", ...p.ids]);
    return h_flex().w_full().items_center().pr(10).child(div().flex_1().min_w(0).child(row)).child(this.view.topics.signButton(`ok-all:${of.map((p) => p.project).join()}`, r.ok.label, runs));
  }

  /** A topic that is done: what came out and how to see it, whole, and its buttons: beside it, or under it where it is narrow. */
  over(x, r, right) {
    const t = theme(), { topics, narrow } = this.view, on = !!x.open.name && this.view.there?.topic === x.open.name;
    const shown = x.buttons(), words = (s, color) => div().w_full().min_w(0).text_size(12).text_color(color).child(s);
    const body = v_flex().id(`view-${x.id}`).flex_1().min_w(0).cursor_pointer().hover((s) => s.bg(on ? t.selected : t.raised))
      .child(h_flex().gap(8).items_center().w_full().min_w(0).child(div().flex_1().min_w(0).truncate().text_size(13).font_semibold().text_color(t.foreground).child(r.title)).child(div().flex_none().text_size(12).text_color(t.dim).child(right)))
      .child(words(r.sub, t.muted)).children([r.see, r.kept].filter(Boolean).map((s) => words(s, t.dim)))
      .on_click((e, cx) => { if (!(e?.click_count > 1)) topics.show(x.open.name, cx, x.open.key); });
    const buttons = h_flex().gap(6).flex_none().children(topics.doneButtons(x.open.name, shown)), box = topics.wrongBox(x.open.name, shown);
    return v_flex().w_full().px(10).py(5).bg(on ? t.selected : t.background)
      .child(narrow ? v_flex().w_full().gap(4).child(h_flex().w_full().child(body)).child(buttons) : h_flex().w_full().gap(10).items_start().child(body).child(buttons)).children(box ? [box] : []);
  }

  /** A job from the line-up: in a narrow column, Back comes back here and not to the list of projects. */
  openJob(id, cx) {
    const view = this.view, go = () => view.jobs.open(id, cx);
    if (view.main) go(); else view.topics.visit(go);
  }

  /** A line that can be pressed. */
  tappable(id, line, go) {
    const t = theme();
    return div().id(id).w_full().min_w(0).cursor_pointer().hover((s) => s.bg(t.raised)).child(line).on_click((e, cx) => { if (!(e?.click_count > 1)) go(cx); });
  }

  /** Under a topic's steps, or what is known of a job's run, in the line-up: the way to its page. */
  toPage(x) {
    const t = theme();
    return div().id(`page-${x.id}`).pl(32).pr(10).py(4).cursor_pointer().text_size(12).text_color(t.accent).hover((s) => s.text_color(t.foreground)).child("Open its page")
      .on_click((e, cx) => { if (!(e?.click_count > 1)) (x.job ? this.openJob(x.job, cx) : this.view.topics.show(x.open.name, cx, x.open.key)); });
  }

  /** A press on a line of the line-up: what is under it, or away again. */
  unroll(r, cx) {
    const view = this.view;
    view.unfold(r.key, view.unfolded.has(r.key) ? null : r.steps, r.steps + 1, cx);
  }

  line(x, r) {
    const view = this.view, right = [r.on, r.side].filter(Boolean).join(" · ");
    if (x.run) { // a job unfolds; a test run and going live have nothing more to show
      const t = theme(), words = (s, color) => div().w_full().min_w(0).truncate().text_size(12).text_color(color).child(s);
      const row = h_flex().w_full().min_w(0).gap(8).px(10).py(5).items_center()
        .child(div().w(lib.COLS.mark).flex_none().child(view.dot(lib.STAND_DOTS[x.status])))
        .child(v_flex().flex_1().min_w(0).child(div().w_full().truncate().text_size(13).font_semibold().text_color(t.foreground).child(r.title)).children(r.sub ? [words(r.sub, r.long ? t.blocked : t.muted)] : []))
        .child(div().flex_none().text_size(12).text_color(r.long ? t.blocked : t.dim).child(r.side));
      return x.job ? this.tappable(`view-${x.id}`, row, (cx) => this.unroll(r, cx)) : row;
    }
    if (x.out && !r.flat) return this.over(x, r, right);
    if (x.what === "session") return view.topics.liveLine(x.session, [x.projectName, x.session.topic ?? "on no topic"]);
    if (x.open) {
      const on = !!x.open.name && view.there?.topic === x.open.name;
      return (view.asCards && x.what === "topic" && view.topics.topicCard(x.open.name, x.open.key, { dot: lib.STAND_DOTS[x.status], title: r.nr ? `${r.nr}. ${r.title}` : r.title, line: r.sub, side: right, on }))
        || view.topics.row(`view-${x.id}`, on, lib.STAND_DOTS[x.status], r.title, r.sub, right, (cx) => (r.key ? this.unroll(r, cx) : view.topics.show(x.open.name, cx, x.open.key)), r.nr, 0, r.long);
    }
    const dot = x.what === "task" ? { works: "green", blocked: "yellow", needs: "red" }[x.status] ?? "grey" : x.what === "result" ? "green" : x.what === "message" ? "grey" : "red";
    return view.entry({ row: { id: x.pick, dot, title: r.title, sub: r.sub, right, ...(x.size && { note: right }), late: r.late, closes: x.todoist && `t${x.todoist}` } });
  }
}
