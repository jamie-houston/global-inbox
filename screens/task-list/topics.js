// The Projects word of "Overview": at the left "All projects" and every project by where it stands, at the right
// all that needs the user, the picked project or one of its topics. `task-session projects-at-a-glance --json` works all of it out; this only
// draws, and its buttons run `task-session`. The cards are the tab's own (`fillCard`) and open in their place in the list. The two sides
// share only what is picked: the project (`proj`), All projects' half (`mode`), the topic (`open`) and the card (the tab's `pick`), which
// Herdr keeps with the view.
import { div } from "gpui-kit";
import { v_flex, h_flex, Input, ScrollHandle, TextView } from "gpui-base";
import { EVERY, itemsView, kept, pressArgs, pressSaid } from "./items.js";
import { exec, home, theme } from "herdr";
import * as lib from "./lib.js";
import { detailsPage, doneRow, fold } from "./page.js";
import * as pick from "./pick.js";
import * as rail from "./rail.js";
import { bubble, freshLine, note, said } from "./talks.js";

const LIT = 2000; // ms that the new thing gone to stands out

/** What is drawn into a list of its own first: a thing's place in it is what Herdr scrolls to. */
export const kidsOf = () => ({ kids: [], child(x) { this.kids.push(x); return this; } });

const idsOf = (entries) => entries.filter((x) => x.row).map((x) => x.row.id);

const THING_TALKS = 5; // lines in the foot of a card or an opened job: a draw has its time

export class Topics {
  constructor(view) {
    this.view = view;
    this.data = null; // the glance, read by the tab with the cards
    this.error = null; // why the last reading failed; the list before it stays
    this.proj = null; // the picked line's key ("area:home" by area, "" the topics without a project); null: All projects
    this.mode = "need"; // of All projects: "need" (everything, or the pressed view: list-views.js) or "tasks" (the table of tasks)
    this.trail = []; // the pages come through to this one, oldest first: where each stood (`mark`). Back goes there again, step by step
    this.open = null; // the opened topic's name, or `card:KEY` for an answer on no topic, `lib.TALKPAGE` and an id for a talk
    this.talkAt = new Map(); // talk id: where its line stood, for Back
    this.was = null; // {name, since}: when the user had looked at the opened topic before, so its new things stay marked
    this.putting = null; // the message on no topic that a topic is being picked for; "s:ID": the session a project is being picked for
    this.changing = null; // the old answer that a new one is being typed for
    this.more = null; // the topic whose "More" is unfolded, or `box:` and the project
    this.asking = null; // the topic whose "Put off" asks for how long
    this.news = false; // the list of topics with news is unfolded
    this.folds = new Set(); // what is unfolded: done topics, earlier sessions
    this.kept = new Set(); // the folds of pages that were left open, "name/fold": kept with the view
    this.busy = null; // the command that runs now
    this.signs = new Map(); // what was signed here, until the list is read again: its key and the reading it was in
    this.wrong = null; // the done topic whose "What isn't right?" is open
    this.told = ""; // what became of the last Not right
    this.sending = null; // {name, text} on its way to `task-session`, so it shows from the press on
    this.reading = null; // {key, text} of the note that is open under its line
    this.decided = new Map(); // a Decisions page's name -> {raw, got, error}: what was read of the project's decisions.md
    this.reads = new Set(); // the pages whose file is being read
    this.items = new Map(); // a topic's name -> {ids, at, got, error}: what was read of the issues and pull requests on it
    this.pressed = new Map(); // an item's id -> {busy} while its press is on its way, then what came of it (`pressSaid`)
    this.stale = new Set(); // keys of `reads`: something was changed there, so it is read once more
    this.page = ScrollHandle.new(); // where the right side is scrolled to
    this.deep = ScrollHandle.new(); // narrow: a topic's own, so its project's page keeps its place under it
    this.sideScroll = ScrollHandle.new(); // and the left side's, for when a page takes its place
    this.inside = false; // narrow: the page is showing, not the list of projects
    this.lit = null; // {name, key}: the new thing on a topic's page that was just gone to
    this.found = null; // the opened card's place in the list, {at, last}, until it has been brought into the window
  }

  get scroll() { return this.view.narrow && this.open ? this.deep : this.page; }

  /** Narrow, "‹ Back" on top: the page come from; with none, from a topic to the page under it, from a page to the projects. */
  back(cx) {
    if (this.trail.length) return this.stepBack(cx);
    if (this.open?.startsWith(lib.JOBS)) { this.open = null; this.inside = false; }
    else if (this.open) { this.look(this.open, cx); this.open = null; }
    else { this.lookOn(this.proj, cx); this.inside = false; if (this.view.picked) this.proj = null; } // "‹ Projects" ends a pick
    this.view.notice = null;
    this.view.save();
    cx.notify();
  }

  /** Where the screen is now, to come back to. Its scroll handles go along, so that the page comes back where it was left. */
  mark(at = 0) {
    const v = this.view, { word, sought, order, pick } = v, { proj, mode, open, inside, page, deep } = this, { on, draft, there } = v.views;
    return { word, sought, order, pick, proj, mode, open, inside, page, deep, on, draft, there, at };
  }

  /** Go somewhere by `go`, which may change the word or end a search on the way, and remember where from. */
  visit(go, here = this.mark()) {
    const was = this.trail;
    this.page = ScrollHandle.new(); // the one kept has the old page's place
    this.deep = ScrollHandle.new();
    go();
    this.trail = [...was, here].slice(-30);
  }

  stepBack(cx) {
    const v = this.view, to = this.trail.pop();
    this.look(this.open, cx);
    if (!this.open) this.lookOn(this.proj, cx);
    const { proj, mode, open, inside, page, deep } = to;
    Object.assign(this, { proj, mode, open, inside, page, deep, putting: null, told: "", news: false });
    v.word = to.word;
    Object.assign(v.views, { on: to.on, draft: to.draft, there: to.there });
    v.views.sync();
    if (to.sought) { v.searchBox.set_value(to.sought); v.seek(cx); }
    if (open) v.sayBox(open);
    v.projectBox(proj);
    v.open(to.pick, cx);
    v.order = to.order;
    if (to.at) this.scroll.scroll_to_item(to.at); // no jump when that line is in sight already
    v.notice = null;
    v.save();
    cx.notify();
  }

  /** The name of a page in the trail, as it is now. */
  placeName({ word, sought, pick, proj, open, inside }) {
    const v = this.view;
    if (open?.startsWith(lib.TALKPAGE)) return lib.clip(lib.talkView(this.data, open.slice(lib.TALKPAGE.length))?.rows[0]?.text ?? "Talk", 40);
    if (open?.startsWith(lib.JOBS)) return lib.clip(v.jobs.named(open.slice(lib.JOBS.length)), 40); // no topic, though its id stands where one's does
    if (open?.startsWith(lib.DEC)) return "Decisions";
    if (open?.startsWith(lib.SESSIONPAGE)) return lib.clip(lib.sessionView(this.data, open.slice(lib.SESSIONPAGE.length))?.name ?? "Session", 40);
    if (open) return lib.clip(lib.topicOf(this.data, open)?.title ?? "Back", 40);
    if (pick) return lib.clip(lib.card(v.data, pick, null)?.title.split("\n")[0] ?? "Back", 40);
    if (sought) return "Search";
    if (word !== "topics") return lib.words(true).find(([w]) => w === word)[1];
    if (proj !== null) return this.side().rows[proj]?.name || proj;
    return v.narrow && !inside ? "Projects" : "All projects";
  }

  /** The way back, one button: to the page come from, by its name; with none, `words` and `press`. */
  upBar(words, press) {
    const to = this.trail.at(-1);
    return h_flex().px(10).pt(10).child(this.view.button("topics-back", to ? `‹ ${this.placeName(to)}` : words, to ? (cx) => this.stepBack(cx) : press));
  }

  /** A made-up state for `herdr-app check`. */
  apply(s) { Object.assign(this, s, s.folds && { folds: new Set(s.folds) }, s.kept && { kept: new Set(s.kept) }, s.decided && { decided: new Map(Object.entries(s.decided)) },
    s.items && { items: new Map(Object.entries(s.items)) }, s.pressed && { pressed: new Map(Object.entries(s.pressed)) }); }

  /** The left side, as `lib.leftSide` lays it out. */
  side() { // asked many times in one draw, by each line that wants to know which project is picked
    const v = this.view;
    return lib.perDraw(`side:${this.proj}`, () => lib.leftSide(v.data ?? {}, this.data, { whose: v.whose, gone: (l) => v.gone(l), open: v.unfolded, pick: this.proj }));
  }

  /** The picked line's key; null for All projects, and when the picked one isn't there any more or Filter hides it. */
  key(side = this.side()) { return this.proj !== null && side.rows[this.proj] ? this.proj : null; }

  /** Is All projects at the right? */
  get allProjects() { return !this.opened && (this.proj === null || (!!this.data && this.key() === null)); }
  /** What it shows: everything or a view, or the table of tasks. */
  get needsMe() { return this.mode !== "tasks" && this.allProjects; }
  get allTasks() { return this.mode === "tasks" && this.allProjects; }

  /** The opened topic, or the answer on no topic, unless Filter hides its project. */
  get opened() {
    if (!this.open || !this.data) return this.open;
    if (this.open.startsWith("card:")) {
      const q = this.data.loose.find((x) => x.key === this.open.slice(5));
      return q && !this.view.shows(q.project) ? null : this.open;
    }
    const at = lib.topicOf(this.data, this.open);
    return at && !this.view.shows(at.project) ? null : this.open;
  }

  /** The lines at the right that open a card, in the order they show: the next card after an answer is taken from here. */
  ids() {
    const v = this.view;
    if (this.allTasks) return []; // there nothing opens by itself
    if (this.opened) return this.opened.startsWith("card:") ? [] : (lib.topicOf(this.data, this.opened)?.cards.filter((c) => c.needs || c.waits_for_reply) ?? []).map((c) => `c:${c.id}`);
    if (this.needsMe) return v.views.now ? v.views.ids() : v.one().ids;
    if (v.views.here && v.views.now) return v.views.ids();
    if (!this.data) return [];
    const side = this.side(), key = this.key(side);
    const need = lib.needsByLine(v.data, this.data, { whose: v.whose, gone: (l) => v.gone(l) }).get(key) ?? [];
    return this.needIds(this.needOn(key, need), this.others(key, need));
  }
  needIds({ asks, due }, others) { return [...asks.map((l) => l.id), ...others.map((c) => `c:${c.id}`), ...idsOf(due)]; }

  /** What needs the user on a project: {asks, due}, the lines of what is asked, and what is drawn of the tasks that are due. */
  needOn(key, need) {
    const due = need.filter((l) => l.kind === "task");
    return { asks: need.filter((l) => l.kind !== "task"), due: lib.dueFold(`due:${key}`, due, due.map((l) => lib.listRow(l)), this.view.unfolded) };
  }

  /** A card of the project on no topic that the number didn't count: it still shows. */
  others(key, need) {
    const there = new Set(need.map((l) => l.id));
    return lib.projectsShown(this.data, (p) => this.view.shows(p)).find((p) => (p.project ?? "") === key)?.cards.filter((c) => !there.has(`c:${c.id}`)) ?? [];
  }

  /** `proj`: the line picked at the left (null: All projects); `name`: a topic in it, or an answer on no topic. */
  show(name, cx, proj = this.proj, fresh = false, at = 0) {
    if (this.view.main && name && !name.startsWith("card:")) return this.view.toDetails({ topic: name, key: proj ?? "" });
    // `fresh`: picked in the list at the side, so there is nothing to go back through
    if (!fresh && (name !== this.open || proj !== this.proj)) return this.visit(() => this.show(name, cx, proj, true), this.mark(at));
    this.trail = [];
    if (this.open !== name) this.look(this.open, cx); // what came while it was open was in sight
    if (!this.open) this.lookOn(this.proj, cx);
    this.open = name;
    this.inside = true;
    this.putting = null;
    this.told = "";
    this.news = false;
    this.look(name, cx);
    if (name) this.view.sayBox(name); else this.lookOn(proj, cx);
    this.readDecided(cx);
    this.readItems(cx);
    if (!name?.startsWith(lib.JOBS)) this.proj = proj; // a job is of no project: the pick stays
    else this.view.jobs.shared.opened(name.slice(lib.JOBS.length), cx);
    this.view.projectBox(this.proj);
    this.view.pick = null;
    this.view.notice = null;
    this.scroll.scroll_to_item(0); // another page starts at its top
    this.view.settle(cx); // the first card at the right opens
    this.view.plans.read(cx);
    this.view.save();
    cx.notify();
  }

  /** From a card to its topic. */
  fromCard(topic, c, cx) {
    const v = this.view;
    this.visit(() => {
      if (!v.main && (v.word !== "topics" || v.sought)) v.choose("topics", cx);
      this.show(topic.name, cx, topic.project ?? "", true);
    });
  }

  /** From a line of Messages or the search to where it was written; Back comes to that list. `at`: `askedOn` of lib.js. */
  toAsked(at, cx) {
    const v = this.view, name = at.talk ? lib.TALKPAGE + at.talk : at.name;
    const unfold = at.name && !at.talk && !at.pick ? "talks" : null; // what was looked for is not left folded away
    if (unfold) this.kept.add(`${at.name}/${unfold}`);
    if (v.main && name) { // both stand where they were
      if (at.talk) this.readTalk(at.talk, cx);
      return v.toDetails({ topic: name, key: at.key ?? "", ...(unfold && { unfold }) });
    }
    this.visit(() => {
      v.choose("topics", cx);
      this.show(name, cx, at.key, true);
      if (at.talk) this.readTalk(at.talk, cx);
      if (at.pick && lib.card(v.data, at.pick, null)) v.show(at.pick, cx);
    }, { ...this.mark(), pick: null });
    v.save();
    cx.notify();
  }

  /** Say that the user has looked at a project's page, where a quick question got its reply. */
  lookOn(key, cx) {
    if (key && key === this.proj && rail.lit(this.view) === "tasks") return; // Work, a button at the left: only its tasks are in sight
    const p = key && this.data?.projects.find((p) => p.project === key);
    if (!p || !p.new && (p.since || !p.quick?.length)) return;
    if (this.wasOn?.key !== key || p.new) this.wasOn = { key, since: p.since };
    this.sawIt(`?${key}`, p.read, cx);
  }

  /** Say that the user has looked at this topic, where that ends something: `task-session` keeps the time, one for every screen. */
  look(name, cx) {
    const page = name && !name.startsWith("card:") ? lib.topicOf(this.data, name)?.page : null;
    if (!page) return;
    if (this.was?.name !== name || page.new) this.was = { name, since: page.since };
    if (page.since && !page.new && !page.unopened) return;
    this.sawIt(name, page.read, cx);
  }

  sawIt(name, read, cx) {
    cx.spawn(async (cx) => {
      // `read`: the time of the reading that was shown, so what came after it stays new
      try { if ((await this.view.session(["topic", "--until", String(read), "--", "seen", name], 90000)).code === 0) this.view.refresh(cx); } catch (e) { /* it stays new: the next opening says it again */ }
    });
  }

  run(args, cx, done, ms = 90000) {
    if (this.busy) return;
    this.busy = args[0];
    this.view.notice = null;
    this.told = "";
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        const r = await this.view.session(args, ms);
        if (r.code !== 0) this.view.notice = lib.plain((r.stderr || r.stdout).trim() || `task-session ${args[0]} exited ${r.code}`);
        else done?.(r.stdout.trim());
      } catch (e) {
        this.view.notice = lib.plain(e?.message ?? e);
      }
      this.busy = null;
      cx.notify();
      this.view.refresh(cx);
    });
  }

  /** OK, held back 4 seconds with Undo, as every answer is. `key`: what the button is of; `runs`: its commands, one after the other. */
  sign(key, runs, cx) {
    const send = ([first, ...rest]) => (cx) => {
      if (this.busy) return void this.view.holds.set(key, this.view.later(cx, 500, send([first, ...rest]))); // another one is being signed
      this.view.holds.delete(key);
      this.signs.set(key, this.data);
      this.run(first, cx, () => { if (rest.length) this.view.holds.set(key, this.view.later(cx, 500, send(rest))); });
    };
    this.view.hold(key, cx, send(runs));
  }

  /** The button that signs, or its Undo, or that it is on its way. */
  signButton(key, label, runs, strong) {
    if (this.view.holds.has(key)) return this.view.button(key, "Undo (OK in a moment)", (cx) => this.view.unhold(key, cx), true);
    if (this.signs.get(key) === this.data) return div().flex_none().py(3).text_size(12).text_color(theme().dim).child("OK, saving…");
    return this.view.button(key, label, (cx) => this.sign(key, runs, cx), strong);
  }

  /** The buttons of a topic that is done, the same wherever it is drawn: they are the server's (`buttons`), with their commands. */
  doneButtons(name, list) {
    return list.map((b) => (b.id === "ok" ? this.signButton(`ok:${name}`, b.label, [b.args], b.main) : b.words ? this.view.button(`wrong:${name}`, b.label, (cx) => this.askWrong(name, b, cx), this.wrong === name)
      : this.view.button(`${b.id}:${name}`, b.label, (cx) => this.run(b.args, cx), b.main)));
  }

  /** What isn't right? The box under it, and the button that sends the words. */
  askWrong(name, b, cx) {
    this.wrong = this.wrong === name ? null : name;
    this.view.box(`wrong:${name}`, b.words.ask, (cx) => this.notRight(name, cx));
    cx.notify();
  }

  wrongBox(name, list) {
    const b = list.find((b) => b.words), input = this.wrong === name && b && this.view.inputs.get(`wrong:${name}`);
    return input && h_flex().flex_wrap().gap(8).items_center().px(10).py(4)
      .child(div().flex_1().min_w(180).border(1).border_color(theme().accent).rounded(6).px(8).py(2).child(Input.new(input)))
      .child(this.view.button(`wrong-send:${name}`, this.busy ? "Working…" : b.words.send, (cx) => this.notRight(name, cx), true));
  }

  notRight(name, cx) {
    const input = this.view.inputs.get(`wrong:${name}`), text = input?.value().trim();
    if (!text) return;
    this.view.looked(cx); // Enter too
    // typing into a busy front desk can take minutes
    this.run(["topic", "--", "not-right", name, text], cx, (said) => { if (input.value().trim() === text) input.set_value(""); this.wrong = null; this.kept.add(`${name}/came`); this.told = `It is back under Planned. ${said}`; this.view.save(); }, 240000);
  }

  /** What is on its way for this topic, sent here or in the other copy, whose box has the same words until it is taken. */
  onItsWay(name) { return [this.sending, this.view.other?.topics.sending].find((s) => s?.name === name) ?? null; }

  /** Send what stands in a topic's box. The box keeps its words if it wasn't taken. */
  say(name, cx, words, done) {
    const input = this.view.inputs.get(`say:${name}`), text = (words ?? input?.value())?.trim();
    if (!text || this.sending || this.onItsWay(name)) return;
    this.view.looked(cx); // Enter too
    this.sending = { name, text };
    this.view.notice = null;
    cx.notify();
    cx.spawn(async (cx) => {
      try {
        const r = await this.view.session(lib.sayArgs(name, text, this.view.jobs.about(name)), 240000); // typing into a busy session can take minutes
        if (r.code !== 0) this.view.notice = lib.plain((r.stderr || r.stdout).trim() || `task-session topic exited ${r.code}`);
        else { done?.(); this.kept.add(`${name}/talks`); if (input && input.value().trim() === text) { input.set_value(""); this.view.save(); } }
      } catch (e) {
        this.view.notice = lib.plain(e?.message ?? e);
      }
      this.sending = null;
      cx.notify();
      this.view.refresh(cx);
    });
  }

  /** The box on a project's page: Ask a quick question (Enter too), add the words as a task, make a topic of them, or one that is looked at
   *  when there is room. */
  boxPress(key, what, cx) {
    const input = this.view.inputs.get(`box:${key}`), text = input?.value().trim();
    if (!text) return;
    this.view.looked(cx); // Enter too
    if (what === "task") return this.view.addTask(cx, key, input);
    // "NAME: what it is"; without a colon the words are both
    const args = what === "ask" ? ["topic", "--", "ask", key, text] : ["topic", "--project", key, "--", what === "room" ? "room" : "new", text.includes(":") ? text : `${text}: ${text}`];
    this.run(args, cx, () => { if (input.value().trim() === text) { input.set_value(""); this.view.save(); } });
  }

  /** A changed answer is held back 4 seconds, as every answer is, then sent. */
  change(id, cx) {
    const input = this.view.inputs.get(`change:${id}`), text = input?.value().trim();
    if (!text) return;
    const send = (cx) => {
      if (this.busy) return void this.view.holds.set(`change:${id}`, this.view.later(cx, 500, send));
      this.view.holds.delete(`change:${id}`);
      this.run(["topic", "--", "change", id, text], cx, () => { input.set_value(""); this.changing = null; });
    };
    this.view.hold(`change:${id}`, cx, send);
  }

  /** A note of the topic, opened under its line and closed by a second press. `args`: the command that gives another text than a note's. */
  read(name, note, cx, args = ["topic", "--", "note", name, note]) {
    const key = `${name}/${note}`;
    if (this.reading?.key === key) { this.reading = null; cx.notify(); return; }
    this.reading = { key, text: "Loading…", from: 0 };
    cx.notify();
    cx.spawn(async (cx) => {
      let text;
      try {
        const r = await this.view.session(args, 30000);
        text = r.code === 0 ? r.stdout.trim() : lib.plain((r.stderr || r.stdout).trim());
      } catch (e) {
        text = lib.plain(e?.message ?? e);
      }
      if (this.reading?.key === key) this.reading.text = text;
      cx.notify();
    });
  }

  draw(root) {
    const side = this.side(), view = this.view;
    const body = h_flex().flex_1().min_h(0);
    if (!view.narrow) return root.child(body.child(this.left(side)).child(this.right(side)));
    if (!this.inside) return root.child(body.child(this.left(side)));
    const under = this.opened && side.rows[this.key(side)];
    return root.child(view.backBar(this.trail.length ? `‹ ${this.placeName(this.trail.at(-1))}` : under ? `‹ ${under.name}` : view.picked && !this.open ? "‹ Projects" : "‹ Back", (cx) => this.back(cx))).child(body.child(this.right(side)));
  }

  head(box, words) {
    this.headAt = box.kids?.length;
    this.view.placed.push(words);
    return box.child(div().px(10).pt(10).pb(2).text_size(11.5).font_semibold().text_color(theme().dim).child(words));
  }

  left(side) {
    const t = theme(), view = this.view;
    // the column's width is on a box round the list: on the scrolled element itself, the lines filled only a part of it
    const list = v_flex().id("projects").size_full().overflow_y_scrollbar().track_scroll(this.sideScroll).pb(10);
    // boxed when whole: Herdr uses an element up
    const column = () => (view.narrow ? v_flex().id("left").flex_1().min_w(0) : v_flex().id("left").w("33%").min_w(280).max_w(480).flex_none()).h_full().min_h(0).child(list);
    const picked = this.opened?.startsWith("card:") ? undefined : this.key(side);
    const n = lib.counts(view.data, view.whose).needs;
    list.child(this.row("project-all", picked === null, "", "All projects", n || lib.stalled(view.data.glance, (p) => view.shows(p)).some((x) => globalThis.viewRules.listed(x) === "needs") ? "What needs you" : "Nothing needs you", "", (cx) => this.show(null, cx, null, true), 0, n));
    if (!this.data) {
      list.child(div().px(10).py(4).text_size(12).text_color(this.error ? t.blocked : t.dim).child(this.error ? `Can't read the projects: ${lib.plain(this.error, false)}` : "Loading…"));
      return column();
    }
    const line = (r) => list.child(this.row(`project-${r.key}`, picked === r.key, r.dot, r.name, r.line, r.back || r.side, (cx) => this.show(null, cx, r.key, true), 0, r.n));
    for (const g of side.states) {
      this.head(list, `${g.name} · ${g.n}`);
      g.rows.forEach(line);
      if (g.more) {
        const key = `st:${g.state}`;
        list.child(h_flex().px(10).py(2).child(view.button(`more-${key}`, g.more, (cx) => { view.unfolded.has(key) ? view.unfolded.delete(key) : view.unfolded.set(key, true); cx.notify(); })));
      }
    }
    if (side.areas.length) {
      this.head(list, "No project, by area");
      side.areas.forEach(line);
    }
    view.inBrowser.foot(list);
    if (view.alone && !side.states.length) list.child(div().px(10).py(6).w_full().min_w(0).text_size(12).text_color(t.dim).child("No project yet. A project is a note under areas/ in your notes folder (or where `project_folders` in your settings says) that begins with `type: project`. Ask Claude to make one: its skill `overview` says how."));
    return column();
  }

  /** A line of either side: a dot, a title over what is said of it, and a few words at the right. `n`: how much of it needs the user. `news`:
   *  of a topic, after what is said of it, or under it where both don't fit. */
  row(id, on, dot, title, line, side, press, nr, n, long, news) {
    const t = theme();
    this.view.rows += 2;
    this.view.placed.push(id);
    const name = h_flex().gap(6).items_center().w_full().min_w(0).child(div().min_w(0).truncate().text_size(13).font_semibold().text_color(t.foreground).child(title));
    if (n) name.child(div().flex_none().px(5).rounded(8).bg(t.selected).text_size(11.5).font_semibold().text_color(t.foreground).child(String(n)));
    const words = v_flex().flex_1().min_w(0).child(name);
    const said = line && div().text_size(12).text_color(long ? t.blocked : t.muted).truncate().child(line);
    if (news) words.child(h_flex().flex_wrap().w_full().min_w(0).gap_x(8).child(line ? said.min_w(0).max_w_full() : div()).child(div().min_w(0).text_size(12).text_color(t.dim).child(news)));
    else if (line) words.child(said.w_full());
    return h_flex().id(id).w_full().items_center().gap(8).px(10).py(5).cursor_pointer().bg(on ? t.selected : t.background).hover((s) => s.bg(on ? t.selected : t.raised))
      .child(div().w(lib.COLS.mark).flex_none().child(nr ? div().text_size(12).text_color(t.dim).child(String(nr)) : dot ? this.view.dot(dot) : div()))
      .child(words)
      .child(div().flex_none().text_size(12).text_color(t.dim).child(side))
      .on_click((e, cx) => { if (!(e?.click_count > 1)) press(cx); });
  }

  /** A topic's row as a bigger card; null: it stays a line, as a private or a done one does. `key`: its project's. */
  topicCard(name, key, { dot, title, line, side, on }) {
    const view = this.view;
    if (view.cardsDrawn >= view.cardsMost) return null;
    const all = lib.perDraw("cards.topics", () => new Map((this.data?.projects ?? []).flatMap((p) => p.topics.map((x) => [x.name, { ...x, project: p.project }]))));
    const found = all.get(name);
    if (!found || found.private !== false || found.state === "done" || !found.buttons?.show?.length) return null;
    view.cardsDrawn++;
    view.rows += 1;
    view.placed.push(`topic-${name}`);
    const t = theme(), open = (cx) => this.show(name, cx, key);
    const press = (b) => (cx) => {
      if (b.id === "more") return view.foldCard(`topic:${name}`, cx);
      if (b.id === "read") return open(cx);
      if (b.ask || b.words) { open(cx); this.asking = name; if (found.buttons.more.includes(b)) this.more = name; return cx.notify(); }
      if (this.busy) return;
      this.working = name;
      this.run(lib.topicCommand(found, b), cx);
    };
    const buttons = this.busy && this.working === name ? [div().py(3).text_size(12).text_color(t.working).child("Working…")]
      : view.unfoldedCard(`topic:${name}`, lib.cardButtons(found.buttons)).map((b) => view.cardButton(`topic:${name}`, b.id, b.label, press(b), b.main));
    return view.bigCard({ head: `topic-${name}`, dot: view.dot(dot), title, line, side, on, open, buttons });
  }

  /** The list scrolls; under it what stays in sight: the box to add a task, and a plan's button. */
  right(side) {
    const t = theme(), view = this.view;
    const out = v_flex().id("right").flex_1().min_w(0).h_full().min_h(0).border_color(t.border);
    if (!view.narrow) out.border_l(1);
    const opened = this.opened, key = this.key(side);
    // a card a link opened leads the list
    const lead = view.lead && view.lead.id === view.pick && !this.opened && key === null ? view.lead : null;
    const list = kidsOf();
    const all = !opened && key === null, tasks = all && this.mode === "tasks";
    if (all) out.child(view.halves());
    else if (view.views.here && !view.views.alone) out.child(view.views.pageRow());
    if (!tasks && this.data) this.newsBar(out, opened, key);
    // every other page has its own; `open`: a topic Filter shut, and this is its page
    if (this.trail.length && !view.narrow && (!this.open || opened?.startsWith(lib.JOBS))) list.child(this.upBar());
    if (tasks) view.taskHead(out);
    if (tasks) { this.nobody(list); view.taskRows(list); this.below(list); }
    else if (opened?.startsWith(lib.JOBS)) view.jobs.one(list, opened.slice(lib.JOBS.length));
    else if (opened?.startsWith("card:")) this.looseOne(list, opened.slice(5), !view.narrow);
    else if (opened) this.one(list, opened, !view.narrow); // narrow: "‹ Back" stands on top, outside what scrolls
    else if (key === null && view.views.now) { this.nobody(list); view.views.draw(list); this.below(list); }
    else if (key === null) this.all(list, lead?.id);
    else if (view.views.here && view.views.now) {
      list.child(div().px(10).pt(10).text_size(16).font_semibold().child(side.rows[key].name));
      view.views.draw(list);
    }
    else {
      const there = view.views.there; // a view's button, on a page it means nothing on
      if (view.railed && there?.key === key && view.views.onStrip(there.name)) list.child(div().w_full().min_w(0).px(10).pt(10).text_size(12).text_color(theme().dim).child(`“${lib.clip(there.name, 40)}” means nothing on ${side.rows[key].name}'s page.`));
      this.project(list, side.rows[key]);
    }
    const at = view.reveal && view.reveal === view.pick && view.inPlace ? list.kids.indexOf(view.cardEl) : -1;
    // under All tasks the card's line is above it, and both are wanted in sight
    this.found = at < 0 ? null : tasks ? { at: at - 1, last: at } : { at, last: list.kids.length - 1 };
    out.child(v_flex().id("rows").flex_1().min_h(0).overflow_y_scrollbar().track_scroll(this.scroll).gap(2).pb(12).children(list.kids));
    if (tasks) out.child(view.addRow());
    const bar = view.inPlace && view.planBar(view.inPlace);
    if (bar) out.child(bar);
    return out;
  }

  /** On top of the right side: the topics with something new, and the way to the next one. */
  newsBar(out, opened, key) {
    const t = theme(), view = this.view;
    const list = lib.newsList(this.data, (p) => view.shows(p), opened, key);
    if (!list.length && (!opened || opened.startsWith("card:") || opened.startsWith(lib.DEC) || opened.startsWith(lib.SESSIONPAGE))) return;
    const bar = h_flex().gap(8).items_center().px(10).py(4).border_b(1).border_color(t.border).child(div().flex_1());
    if (!list.length) return out.child(bar.child(div().text_size(12).text_color(t.dim).child(lib.topicOf(this.data, opened) ? "Nothing new on other topics" : "Nothing new")));
    bar.child(view.button("news-list", `${list.length} with news`, (cx) => { this.news = !this.news; cx.notify(); }, this.news))
      .child(view.button("news-next", "Next new ›", (cx) => this.show(list[0].name, cx, list[0].key), true));
    out.child(bar);
    if (this.news) {
      const news = v_flex().id("news");
      if (list.length > 5) news.h(260).overflow_y_scrollbar(); // Herdr's scrolling box takes its size from `h`, not from `max_h`
      out.child(news.children(list.map((x) => this.row(`news-${x.name ?? `?${x.key}`}`, false, x.dot, x.title, x.project, `${x.n} new`, (cx) => this.show(x.name, cx, x.key)))));
    }
  }

  /** The card that was opened is brought into the window, its top showing. Herdr scrolls the least it needs, which for a card taller
   *  than the window and below it would show its end: so the list goes to its end first, and from there to the card. */
  bring(cx) {
    const found = this.found;
    if (!found) return;
    this.found = this.view.reveal = null;
    this.byTheEnd(this.scroll, found.last, found.at, cx);
  }

  /** To the first new thing on a topic's page, by the same two steps, and it stands out for a moment: also when it was in sight already.
   *  `first`: {key, at}, the place among `kids` of its heading, or its own. */
  toNew(name, first, kids, scroll, cx) {
    if (!first) return;
    this.lit = { name, key: first.key };
    this.unlight?.cancel();
    this.unlight = cx.timer.after(LIT, (cx) => { this.lit = null; cx.notify(); });
    if (kids) this.byTheEnd(scroll, kids.length - 1, first.at, cx);
    cx.notify();
  }

  /** To `last`, the end of the list, and from there to `at`. Herdr takes only the last thing asked for before a frame, so the second
   *  step waits until the page has moved: else it stops at the window's lower edge. */
  byTheEnd(scroll, last, at, cx) {
    const from = scroll.offset().y;
    const back = (tries) => (cx) => {
      const y = scroll.offset().y, moved = y !== from || y + scroll.viewport_size().height >= scroll.content_size().height - 24; // the list's own foot isn't scrolled to
      if (!moved && tries) return void cx.timer.after(50, back(tries - 1));
      scroll.scroll_to_item(at);
      cx.notify();
    };
    scroll.scroll_to_item(last);
    cx.timer.after(50, back(20));
  }

  /** A picked card that no line of the list stands for: answered with words still in its box, or one that isn't due. */
  unlisted(box, ids) {
    const view = this.view, pick = view.pick;
    if (!pick || ids.includes(pick)) return;
    const c = lib.card(view.data, pick, view.thread);
    if (c && view.shows(c.project)) return box.child(view.cardBox(c));
    if (!c && (view.inputs.get(pick)?.value() || view.plans.typed(pick))) box.child(view.goneCard(v_flex().id("card").mx(10).my(3).gap(8).p(10).border(1).border_color(theme().border).rounded(6)));
  }

  /** Under a view, whatever it shows. */
  below(box) {
    const inMail = this.view.mail.needsLine();
    if (inMail) box.child(inMail);
    for (const x of this.view.views.under()) box.child(this.view.entry(x));
  }

  /** On top, whatever is pressed: the answers nobody took. */
  nobody(box) {
    const view = this.view, loose = this.data ? lib.looseAnswers(this.data, (p) => view.shows(p)) : [];
    if (loose.length) {
      this.head(box, "Answers nobody took");
      for (const q of loose) box.child(this.row(`loose-${q.key}`, false, "red", q.title, "", [q.project, q.when].filter(Boolean).join(" · "), (cx) => this.show(`card:${q.key}`, cx)));
    }
    for (const x of view.views.outside()) box.child(view.entry(x)); // what needs the user while a view is being shaped
  }

  /** Topics of every project that no card here says, under `name`, each with the way to open its session again. */
  stalledTopics(box, name, dot, stalled) {
    if (!stalled.length) return;
    this.head(box, `${name} · ${stalled.length}`);
    for (const x of stalled) {
      const on = this.view.there?.topic === x.name, key = x.project ?? "", title = x.title || x.name;
      // a bigger card has the server's buttons on it, that one among them
      const big = this.view.asCards && this.topicCard(x.name, key, { dot, title, line: x.line, side: [x.project, x.news].filter(Boolean).join(" · "), on });
      box.child(big || this.row(`topic-${x.name}`, on, dot, title, x.line, x.project ?? "", (cx) => this.show(x.name, cx, key), 0, 0, false, x.news));
      const back = !big && x.sessions.find((e) => e.button === "Reopen session" && e.args);
      if (back) this.openSessions(box, { live: [{ id: back.id, name: back.name, on: false, state: "ended", button: back.button, args: back.args }] });
    }
  }

  /** All projects with no view pressed: what needs the user, grouped by project; then a line each for every other task, what waits, finished,
   *  answered today and put off. */
  all(box, lead) {
    const t = theme(), view = this.view;
    const { groups, below, ids } = view.one(), tasks = lib.otherTasks(view.data, { whose: view.whose, keep: (l) => lib.visible(l, view.whose) && !view.gone(l), open: view.unfolded, pick: view.pick });
    this.unlisted(box, [...ids.filter((i) => i !== lead), ...idsOf(tasks)]);
    const rest = (list) => list.filter((x) => !lead || x.row?.id !== lead);
    this.nobody(box);
    const stopped = lib.stalled(this.data, (p) => view.shows(p));
    const mine = stopped.filter((x) => globalThis.viewRules.listed(x) === "needs"), desk = stopped.filter((x) => globalThis.viewRules.listed(x) !== "needs"); // whose turn it is, as `stands` said
    if (!groups.length && !stopped.length) box.child(div().p(14).text_size(13).text_color(t.dim).child(lib.emptyWords("needs", view.whoseWords)));
    for (const x of rest(groups)) box.child(view.entry(x));
    this.stalledTopics(box, "Needs you", "red", mine);
    this.stalledTopics(box, "With the desk", "yellow", desk);
    for (const x of rest(tasks)) box.child(view.entry(x));
    const inMail = view.mail.needsLine();
    if (inMail) box.child(inMail);
    for (const x of rest(below)) box.child(view.entry(x));
    return box;
  }

  /** One line of the left side: what needs the user in it, its topics, its tasks, and the sessions on no topic. */
  project(box, line) {
    const t = theme(), view = this.view, key = line.key;
    const own = this.data ? lib.projectView(this.data, key, (p) => view.shows(p)) : null;
    const need = lib.needsByLine(view.data, this.data, { whose: view.whose, gone: (l) => view.gone(l) }).get(key) ?? [];
    const others = this.others(key, need);
    const skip = new Set(need.map((l) => l.id.startsWith("c:t:") ? l.id.slice(4) : null));
    const open = lib.tasksOn(view.data, key, { skip, gone: (l) => view.gone(l) }), { asks, due } = this.needOn(key, need);
    const tasks = lib.projectTasks(key, open, view.unfolded, view.pick);
    this.unlisted(box, [...this.needIds({ asks, due }, others), ...idsOf(tasks)]);
    const head = h_flex().gap(8).items_center().px(10).pt(10).child(div().flex_1().min_w(0).text_size(16).font_semibold().child(line.name)).child(div().flex_none().text_size(12).text_color(t.muted).child(line.side));
    if (line.decisions) {
      const page = lib.DEC + key;
      head.child(view.button("decisions", "Decisions", (cx) => this.show(page, cx, key), view.there?.topic === page || this.open === page));
    }
    box.child(head);
    view.placed.push(!!this.busy);
    if (this.busy) box.child(div().px(10).text_size(12).text_color(t.working).child("Working…"));
    this.ask(box, line);
    if (key.startsWith("area:")) this.thingFoot(box, lib.onThing("area", key.slice(5)));
    if (line.state === "nothing") box.child(div().p(14).text_size(13).text_color(t.dim).child("Nothing open"));
    const topic = (r, { line = r.line, side = r.side } = {}) => {
      const on = view.there?.topic === r.name;
      box.child((view.asCards && this.topicCard(r.name, key, { dot: r.dot, title: r.title, line, side: [side, r.news].filter(Boolean).join(" · "), on }))
        || this.row(`topic-${r.name}`, on, r.dot, r.title, line, side, (cx) => this.show(r.name, cx, key), r.nr, 0, r.long, r.news));
      this.openSessions(box, r);
    };
    const groups = own?.groups ?? [], cards = new Set([...asks, ...others.map((c) => ({ id: `c:${c.id}` }))].map((l) => l.id)), at = lib.topicsOf(view.data, cards);
    const bare = groups.filter((g) => g.state === "needs").flatMap((g) => g.rows).filter((r) => !at.has(r.name) && !r.cards.some((id) => cards.has(id)));
    const n = need.length + others.length + bare.length;
    if (n) {
      this.head(box, `Needs you · ${n}`);
      for (const l of asks) box.child(view.entry(lib.listRow(l)));
      for (const c of others) this.card(box, c);
      for (const r of bare) topic(r); // one whose question stands here isn't said twice: the question has the way to it
      for (const x of due) box.child(view.entry(x));
    } else if (line.state !== "nothing") box.child(div().p(14).text_size(13).text_color(t.dim).child("Nothing needs you."));
    for (const g of groups.filter((g) => g.open && g.state !== "needs")) {
      this.head(box, `${g.name} · ${g.rows.length}`);
      for (const r of g.rows) topic(r);
    }
    const folded = (g) => {
      const fold = `state:${g.state}:${key}`, open = view.unfolded.has(fold);
      box.child(view.entry({ fold, name: g.name, n: g.n, tail: g.tail, open, rows: Math.min(2 * g.n, lib.OPEN_STEP) }));
      if (!open) return;
      const rows = new Map(g.rows.map((r) => [r.name, r]));
      const lines = view.unfolded.get(fold) ?? lib.OPEN_STEP, most = lines / 2; // a draw has a time limit, and a topic has two lines
      let left = most;
      for (const w of g.waits ? g.waits() : [{ rows: new Map(g.rows.map((r) => [r.name, {}])) }]) {
        if (left <= 0) break;
        if (w.name) box.child(view.entry({ sect: w.name, n: w.rows.size }));
        for (const [name, words] of [...w.rows].slice(0, left)) topic(rows.get(name), words);
        left -= w.rows.size;
      }
      if (g.n > most) box.child(view.entry({ more: fold, words: `${g.n - most} more`, to: lines + lib.OPEN_STEP }));
    };
    groups.filter((g) => !g.open).forEach(folded);
    for (const x of tasks) box.child(view.entry(x));
    if (own?.done) folded(own.done);
    this.offTopic(box, key);
    if (own?.loners.length) {
      this.head(box, "Worked on");
      for (const x of own.loners) {
        const row = h_flex().flex_wrap().gap(10).items_center().px(10).py(3).child(div().flex_1().min_w(120).truncate().text_size(13).child(x.name));
        if (x.button) row.child(view.button(`loner-${x.id}`, x.button, (cx) => this.run(x.args, cx)));
        else if (x.note) row.child(div().flex_none().text_size(12).text_color(t.dim).child(x.note));
        box.child(row);
      }
    }
    if (own && (own.sessions.live.length || own.sessions.earlier.length)) {
      this.head(box, "Sessions on no topic");
      this.sessions(box, `project:${key}`, own.sessions, key);
    }
    return box;
  }

  /** Under a project's name: the box, what became of lines added there, and the quick questions with their replies. */
  ask(box, line) {
    const view = this.view, t = theme(), key = line.key, input = view.inputs.get(`box:${key}`);
    if (!input || line.name !== line.key) return this.talkLines(box, key); // a label with no project note ("Credit cards") has nothing to ask or file under
    const row = h_flex().flex_wrap().gap(8).items_center().px(10).py(4)
      .child(div().flex_1().min_w(200).border(1).border_color(t.border).rounded(6).px(8).py(4).child(Input.new(input)));
    const { show = [], more = [] } = line.buttons ?? {}, press = (b) => row.child(view.button(`box-${b.id}`, b.label, (cx) => this.boxPress(key, b.id, cx), b.main));
    show.filter((b) => b.id).forEach(press);
    const open = this.more === `box:${key}`;
    if (more.length || view.page) row.child(this.moreButton("box-more", `box:${key}`));
    if (open) { more.forEach(press); if (view.page) row.child(view.copyButton("project", key)); }
    box.child(row);
    if (open && more.length) box.child(div().px(10).w_full().min_w(0).text_size(12).text_color(t.muted).child("Add as a task: Hermes picks the project, which may not be this one."));
    for (const x of lib.newTopics(this.data, key)) box.child(h_flex().px(10).child(view.button(`made-${x.name}`, x.words, (cx) => this.show(x.name, cx, key), true)));
    for (const a of view.added.filter((a) => a.project === key)) box.child(div().px(10).w_full().child(view.addedLine(a)));
    this.talkLines(box, key);
  }

  /** The talks of the foot, a line each: what it began with and the newest words. A project's, with those of its topics, or a topic's (`name`).
   *  The newest ten, then "N older", as far as a draw holds. `mark`: called before the first unread one. */
  talkLines(box, key, name, mark) {
    const t = theme(), view = this.view, p = this.data.projects.find((p) => (p.project ?? "") === (key ?? ""));
    const all = lib.footTalks(this.data, key, name, Date.now(), name ? (this.was?.name === name ? this.was.since : undefined) : this.wasOn?.key === key ? this.wasOn.since : undefined);
    const most = name ? Math.min(lib.ROWS_MOST, Math.max(10, all.findLastIndex((x) => x.fresh) + 1)) : 10; // on a topic nothing new is left out
    const fold = `talks:${name ?? key}`, older = all.length - most + (name ? 0 : p?.older_quick ?? 0);
    const shown = all.slice(0, this.folds.has(fold) ? lib.ROWS_MOST : most);
    for (const x of shown) {
      if (x.fresh) mark?.(`talk:${x.id}`);
      this.talkAt.set(x.id, box.kids?.length ?? 0);
      box.child(this.talkLine(this.light(name, `talk:${x.id}`, h_flex().id(`talk-${x.id}`)), x, (cx) => this.showTalk(x.id, key, cx)));
    }
    if (!this.folds.has(fold) && older > 0) box.child(h_flex().px(10).child(view.button(`talks-${name ?? key}`, `${older} older`, (cx) => { this.folds.add(fold); cx.notify(); })));
    if (this.folds.has(fold) && all.length > shown.length) box.child(div().px(10).text_size(12).text_color(t.dim).child(`${all.length - shown.length} older: in Messages, or Search`));
  }

  /** One talk as a line: a dot if it is new, what it began with, the newest words. */
  talkLine(row, x, press) {
    const t = theme(), view = this.view;
    return row.w_full().min_w(0).gap(8).px(10).py(3).cursor_pointer().hover((s) => s.bg(t.raised)).on_click((_e, cx) => press(cx))
      .child(div().flex_none().w(8).h(8).mt(5).rounded(4).border(1).border_color(x.fresh ? t.accent : t.border).bg(x.fresh ? t.accent : t.background))
      .child(v_flex().flex_1().min_w(0).child(div().w_full().min_w(0).truncate().text_size(view.big(13)).font_semibold().child(x.title))
        .child(div().w_full().min_w(0).truncate().text_size(12).text_color(t.muted).child([x.under, x.on, x.newest].filter(Boolean).join(" · "))))
      .child(div().flex_none().text_size(12).text_color(t.dim).child(x.when));
  }

  /** The foot of a result, a job or an area (`name`: `lib.onThing`): its newest talks and Ask. `beside`: the box that thing has already, so
   *  Ask takes the words from there and no second box stands under it. */
  thingFoot(box, name, beside) {
    const [, kind, id] = name.match(/^on:([a-z]+):(.*)$/s), all = lib.thingTalks(this.data, kind, id), t = theme();
    for (const x of all.slice(0, THING_TALKS)) box.child(this.talkLine(h_flex().id(`on-${x.id}`), x, (cx) => this.view.follow({ name: `talk/${x.id}` }, cx)));
    if (all.length > THING_TALKS) box.child(div().px(10).text_size(12).text_color(t.dim).child(`${all.length - THING_TALKS} older: in Messages, or Search`));
    if (!beside) this.writeBox(box, name, "Ask"); // a result's own box has Send feedback, and no Ask
  }

  /** Open a talk's own page; Back comes to where this was, with the line it was opened from in sight. */
  showTalk(id, key, cx) {
    this.readTalk(id, cx);
    this.show(lib.TALKPAGE + id, cx, key, false, this.talkAt.get(id) ?? 0);
  }

  /** Say that the user has opened this talk, where that ends something: read on one screen is read on both. */
  readTalk(id, cx) {
    this.readNew = null;
    const c = lib.talkView(this.data, id);
    if (c && (c.fresh || c.rows.some((x) => x.failed) || !c.rows.some((x) => x.read))) this.sawIt(`talk:${id}`, c.read, cx);
  }

  /** A talk's page: the chat, oldest on top, and the box. */
  talkPage(box, id, back) {
    const t = theme(), view = this.view, c = lib.talkView(this.data, id, Date.now(), this.wasOn?.since);
    if (c && this.readNew?.id !== id) this.readNew = { id, from: c.rows.find((x) => x.fresh)?.id };
    if (back) box.child(this.upBar("‹ Back", (cx) => this.show(null, cx, this.proj, true)));
    if (!c) return box.child(div().px(10).text_size(12.5).text_color(t.dim).child(this.data ? "That talk is gone from the list." : "Loading…"));
    if (c.topic) box.child(h_flex().px(10).child(view.button("talk-topic", `Topic: ${lib.clip(c.topic.title, 60)} ›`, (cx) => this.show(c.topic.name, cx, c.key))));
    else if (c.key) box.child(h_flex().flex_wrap().gap(8).px(10).child(view.button("talk-project", `Project: ${c.key} ›`, (cx) => this.show(null, cx, c.key)))
      .children(c.unfile ? [view.button("talk-unfile", "Not this project", (cx) => this.run(c.unfile, cx))] : []));
    let divided = false, after = false;
    const older = this.folds.has(`older:${id}`) ? 0 : Math.max(0, c.rows.length - 10); // a long talk: a draw has its time
    if (older) box.child(h_flex().px(10).child(view.button("talk-older", `${older} older`, (cx) => { this.folds.add(`older:${id}`); cx.notify(); })));
    for (const x of c.rows.slice(older)) {
      after ||= x.id === this.readNew.from;
      if ((x.fresh || after) && !divided) { divided = true; box.child(div().px(10).w_full().child(freshLine())); }
      this.said(box, after ? { ...x, fresh: true } : x);
    }
    this.writeBox(box, lib.TALKPAGE + id, "Ask");
    const send = c.rows[c.rows.length - 1].send, more = `more:${id}`, open = this.folds.has(more);
    const row = h_flex().flex_wrap().gap(8).px(10);
    if (send || view.page) row.child(view.button("talk-more", open ? "Less" : "More", (cx) => { open ? this.folds.delete(more) : this.folds.add(more); view.copied = null; cx.notify(); }));
    if (open && send) row.child(view.button("talk-desk", "Send to the front desk", (cx) => this.run(send, cx)));
    if (open && view.page) row.child(view.copyButton("talk", id));
    box.child(row);
    if (c.make) box.child(h_flex().px(10).child(view.button("talk-make", "Make it a topic", (cx) => this.run(c.make, cx))));
  }

  /** One thing the user wrote and its reply, as bubbles. */
  said(box, x) {
    const view = this.view, one = v_flex().px(10).w_full().min_w(0).gap(1);
    if (x.on) one.child(note(view, `On “${x.on.words}”`));
    if (x.on?.card) one.child(h_flex().child(view.button(`card-of-${x.id}`, "Open the card ›", (cx) => view.follow({ name: `card/${x.on.card}` }, cx))));
    one.child(bubble(view, { key: `${x.id}-you`, mine: true, who: "You", when: x.when, text: x.text }));
    if (x.reply) one.child(bubble(view, { key: `${x.id}-reply`, who: "Reply", when: x.replied, text: x.reply, fresh: x.fresh }));
    if (x.words) one.child(note(view, x.words));
    if (x.needs) one.child(note(view, x.needs, theme().working));
    (x.did ?? []).forEach((d, i) => one.child(h_flex().flex_wrap().gap(8).items_center().child(d.topic ? div().text_size(view.big(12)).text_color(theme().muted).child(d.words) : note(view, d.words))
      .child(d.topic ? view.button(`did-${x.id}-${i}`, `${lib.clip(d.title, 60)} ›`, (cx) => this.show(d.topic, cx, this.proj)) : div())));
    if (x.nothing && !x.start) one.child(note(view, x.nothing));
    const row = h_flex().flex_wrap().gap(8);
    if (x.again) row.child(view.button(`again-${x.id}`, "Send again", (cx) => this.run(x.again, cx)));
    if (x.start) row.child(view.button(`start-${x.id}`, "Start a session on it", (cx) => this.run(x.start, cx)));
    if (x.again || x.start) one.child(row);
    box.child(one);
  }

  /** The box under a chat, and what is on its way from it. */
  writeBox(box, name, label) {
    const t = theme(), view = this.view, input = view.inputs.get(`say:${name}`), way = this.onItsWay(name);
    if (way) box.child(div().px(10).w_full().min_w(0).child(bubble(view, { key: "way", mine: true, who: "You", when: "On its way…", text: way.text })));
    if (input) {
      box.child(h_flex().gap(8).items_center().px(10).py(4)
        .child(div().flex_1().min_w(0).border(1).border_color(t.border).rounded(6).px(8).py(4).child(Input.new(input)))
        .child(view.button("topic-say", label, (cx) => this.say(name, cx), true)));
    }
  }

  /** Answers and reports that name no topic, folded: each can be put in one. */
  offTopic(box, key) {
    const view = this.view, { answers, reports, older } = lib.offTopic(this.data, key);
    const n = answers.length + reports.length;
    if (!n) return;
    const fold = `off:${key}`, shown = this.folds.has(fold);
    box.child(h_flex().px(10).pt(8).child(this.fold("off-topic", fold, `On no topic · ${n + older}. ${shown ? "Hide" : "Show"}`)));
    if (!shown) return;
    for (const [name, list] of [["Your answers", answers], ["What came out", reports]]) {
      if (!list.length) continue;
      this.head(box, name);
      const most = view.unfolded.get(`off:${key}:${name}`) ?? lib.PAGE_SHOWN;
      for (const x of list.slice(0, most)) this.offLine(box, key, x);
      if (list.length > most) box.child(view.entry({ more: `off:${key}:${name}`, words: `${list.length - most} more`, to: most + lib.PAGE_SHOWN }));
    }
    if (older > 0) box.child(div().px(10).text_size(12).text_color(theme().dim).child(`${older} older reports are only in Messages and Search.`));
  }

  /** One thing on no topic, with "Put it in a topic"; pressed, the project's topics. */
  offLine(box, key, x) {
    const t = theme(), view = this.view, picking = this.putting === x.id;
    box.child(h_flex().flex_wrap().gap(8).items_center().px(10).py(2)
      .child(said(view, `off-${x.id}`, x.text).flex_1().min_w(160).text_size(13))
      .child(div().flex_none().text_size(12).text_color(t.dim).child(x.when))
      .child(view.button(`put-${x.id}`, "Put it in a topic", (cx) => { this.putting = picking ? null : x.id; cx.notify(); }, picking)));
    if (picking) this.picker(box, key, x.id);
  }

  /** The projects a session on no topic can be put in, less the one it is in. */
  projects(box, key, sid) {
    const row = h_flex().flex_wrap().gap(6).px(24).py(2);
    const file = (to) => (cx) => { this.putting = null; this.run(["file", sid, to], cx); };
    for (const l of this.data.lines ?? []) if (l.project && l.name === l.project && l.project !== key) row.child(this.view.button(`project-of-${l.project}`, l.name, file(l.project)));
    if (key) row.child(this.view.button("project-of-none", "No project", file("none")));
    box.child(row);
  }

  picker(box, key, id) {
    const found = lib.topicsFor(this.data, key), row = h_flex().flex_wrap().gap(6).px(24).py(2);
    const fold = `put-done:${key}`, done = this.folds.has(fold);
    for (const x of found.filter((x) => !x.done || done)) row.child(this.view.button(`into-${x.name}`, x.title, (cx) => { this.putting = null; this.run(["topic", "--", "put", id, x.name], cx); }));
    if (!done && found.some((x) => x.done)) row.child(this.fold("put-done", fold, "Done ones too"));
    box.child(found.length ? row : div().px(24).text_size(12).text_color(theme().dim).child("This project has no topic yet."));
  }

  /** An answer the search found, at the right: in its topic, else by itself with the way to its project. */
  answer(box, id, scroll) {
    const t = theme(), a = this.data?.answers?.find((x) => x.id === id);
    if (!a) return box.child(div().px(10).text_size(12.5).text_color(t.dim).child("That one is gone from the list."));
    if (a.topic) return this.one(box, a.topic, false, new Set(["answers"]), scroll);
    const key = a.project ?? "", words = (x, size = 13, color = t.foreground) => div().px(10).w_full().min_w(0).text_size(size).text_color(color).child(x);
    box.child(words("Your answer, on no topic", 16));
    if (a.about) box.child(words(said(this.view, `one-about-${a.id}`, a.about), 13, t.muted));
    box.child(words(said(this.view, `one-${a.id}`, a.text)));
    box.child(words([a.project ?? "No project", a.at && lib.ago(a.at)].filter(Boolean).join(" · "), 12, t.dim));
    const row = h_flex().flex_wrap().gap(8).px(10).pt(6)
      .child(this.view.button(`put-${a.id}`, "Put it in a topic", (cx) => { this.putting = this.putting === a.id ? null : a.id; cx.notify(); }, this.putting === a.id));
    if (this.data.lines?.some((l) => lib.lineKey(l) === key)) {
      row.child(this.view.button("answer-project", `Open on ${a.project ?? "No project"}`, (cx) => { this.view.endSearch(cx); this.folds.add(`off:${key}`); this.show(null, cx, key); }));
    }
    box.child(row);
    if (this.putting === a.id) this.picker(box, key, a.id);
    return box;
  }

  /** Under a topic of the list: its sessions that are open now, a narrow line each, with the way to them. A press there doesn't open the topic. */
  openSessions(box, r) {
    const t = theme();
    for (const e of r.live) {
      this.view.placed.push(e.id);
      const line = h_flex().flex_wrap().gap(8).items_center().pl(28).pr(10) // where it is narrow the button goes under
        .child(div().flex_none().child(this.view.dot(e.on ? "green" : "ring")))
        .child(this.sessionName(e, div().flex_1().min_w(80).truncate().text_size(12)))
        .child(div().flex_none().text_size(12).text_color(t.muted).child(e.state));
      if (e.button) line.child(this.view.button(`live-${e.id}`, e.button, (cx) => this.run(e.args, cx)));
      else if (e.note) line.child(div().min_w(0).truncate().text_size(12).text_color(t.dim).child(e.note));
      box.child(line);
    }
  }

  fold(id, key, words) {
    return this.view.button(id, words, (cx) => { this.folds.has(key) ? this.folds.delete(key) : this.folds.add(key); cx.notify(); }, this.folds.has(key));
  }

  /** A card: the picked one whole, with its buttons; another as a line that picks it. */
  card(box, x) {
    const t = theme(), view = this.view;
    // one that was put off isn't to be pressed: it has no buttons until it is due
    if (x.needs === false && !x.waits_for_reply) return box.child(h_flex().flex_wrap().gap(8).items_center().px(10).w_full().min_w(0)
      .child(div().flex_1().min_w(160).text_size(13).text_color(t.dim).child(`Put off${x.until ? ` until ${lib.dayWords(x.until)}` : ""}: ${x.text.split("\n")[0].replaceAll("**", "")}`))
      .child(div().flex_none().text_size(12).text_color(t.dim).child(lib.stampOf(x.at)))
      .child(view.button(`back-${x.id}`, lib.BRING_BACK, (cx) => this.run(["unsnooze", x.id], cx), true)));
    const full = view.pick === `c:${x.id}` && view.data ? lib.card(view.data, view.pick, null) : null;
    if (full) return box.child(view.cardBox(full));
    box.child(h_flex().gap(8).px(10).w_full().min_w(0).text_size(13).id(`card-${x.id}`).cursor_pointer().hover((s) => s.text_color(t.accent))
      .child(div().flex_1().min_w(0).child(view.data?.cards ? x.text.split("\n")[0].replaceAll("**", "") : x.text))
      .child(div().flex_none().text_size(12).text_color(t.dim).child(lib.stampOf(x.at)))
      .on_click((_e, cx) => view.open(`c:${x.id}`, cx)));
  }

  sessions(box, key, { live, earlier }, loose) {
    const t = theme(), view = this.view;
    const line = (e) => {
      const row = this.sessionLine(e, (cx) => this.run(e.args, cx));
      if (loose === undefined) return box.child(row);
      const picking = this.putting === `s:${e.id}`;
      row.child(this.view.button(`file-${e.id}`, "Put in a project", (cx) => { this.putting = picking ? null : `s:${e.id}`; cx.notify(); }, picking));
      box.child(row);
      if (picking) this.projects(box, loose, e.id);
    };
    live.forEach(line);
    if (!earlier.length) return;
    const fold = `earlier:${key}`, shown = this.folds.has(fold);
    if (shown) earlier.forEach(line);
    box.child(h_flex().px(10).pt(4).child(this.fold(`earlier-${key}`, fold, shown ? "Show less" : `${earlier.length} earlier`)));
  }

  /** One session of a list: its dot, name and words, and the button it has, which does `press`. */
  sessionLine(e, press, paged = true) {
    const t = theme(), view = this.view;
    const says = (x) => div().text_size(12).text_color(t.muted).child(x);
    view.placed.push(e.id);
    const row = h_flex().flex_wrap().gap(10).items_center().px(10).py(3)
      .child(div().flex_none().child(view.dot(e.on ? "green" : "ring")))
      .child(paged ? this.sessionName(e, div().flex_1().min_w(80).truncate().text_size(13)) : div().flex_1().min_w(80).truncate().text_size(13).child(e.name))
      .child(e.cache ? h_flex().min_w(0).gap(4).child(says(e.says).min_w(0).truncate()).child(says(`· ${e.cache}`).flex_none()) : says(e.words).min_w(0).truncate()); // too narrow: the step is cut off, not the time
    if (e.button) row.child(view.button(`session-${e.id}`, e.button, press));
    else if (e.note) row.child(div().flex_none().text_size(12).text_color(t.dim).child(e.note));
    if (view.asCards && e.button && !e.private && !/^a private /.test(e.name)) row.mx(6).my(3).py(6).border(1).border_color(t.border).rounded(8);
    return row;
  }

  /** A session's name in a line: a press on it opens the session's page. The line's button stays what it was. */
  sessionName(e, el) {
    const t = theme(), view = this.view;
    return el.id(`page-${e.id}`).cursor_pointer().hover((s) => s.text_color(t.accent)).child(e.name).on_click((_e, cx) => {
      if (Date.now() - view.shiftedAt < 500) return; // the list just moved: aimed at what stood there before
      const page = lib.SESSIONPAGE + e.id;
      // from the list of all sessions, which has no pages of its own
      if (!view.main && view.word !== "topics") return view.follow({ topic: page }, cx);
      this.show(page, cx);
    });
  }

  /** A session's page: why it is still there, the way to it, what is open on its topic and what it last reported. */
  sessionPage(box, id, back) {
    const t = theme(), view = this.view, c = lib.sessionView(this.data, id);
    if (back) box.child(this.upBar("‹ Back", (cx) => this.show(null, cx, this.proj, true)));
    if (!c) return box.child(div().px(10).text_size(12.5).text_color(t.dim).child(this.data ? "That session is gone from the list." : "Loading…"));
    const text = (x, color = t.foreground, size = 13) => div().px(10).w_full().min_w(0).text_size(view.big(size)).text_color(color).child(x);
    box.child(text(["Session", c.project, c.topic?.title].filter(Boolean).join(" · "), t.muted, 12));
    box.child(div().px(10).w_full().min_w(0).text_size(view.big(16)).font_semibold().child(c.name));
    if (this.told) box.child(text(this.told, t.working, 12));
    detailsPage(view, box, {
      top: c.top,
      needs: () => {
        box.child(text(c.words, t.muted, 12));
        if (this.busy) box.child(text("Working…", t.working, 12));
        else if (c.button) box.child(h_flex().px(10).py(2).child(view.button(`session-${id}`, c.button, (cx) => this.run(c.args, cx), true)));
        else if (c.note) box.child(text(c.note, t.dim, 12));
        if (c.topic) box.child(div().px(10).w_full().min_w(0).text_size(12).text_color(t.muted).id("session-topic").cursor_pointer().hover((s) => s.text_color(t.accent))
          .child(["Its topic", c.topic.turn].filter(Boolean).join(": ")).on_click((_e, cx) => this.show(c.topic.name, cx, c.key)));
      },
      next: () => {
        if (!c.next.length) return;
        this.head(box, "Next");
        for (const x of c.next) box.child(text(x));
      },
      done: () => {
        if (!c.report) return;
        this.head(box, "Done");
        doneRow(view, box, c.report);
        if (c.report.left) box.child(text(c.report.left, t.muted, 12));
      },
    });
    return box;
  }

  /** A session of `lib.sessionList` as a line, pressed to go there, and under it `about` and since when. A press just after the list moved
   *  isn't taken: it was aimed at what stood there before. */
  liveLine(e, about = []) {
    const t = theme(), view = this.view;
    const row = this.sessionLine(e, (cx) => {
      if (Date.now() - view.shiftedAt < 500) return;
      if (e.window) { if (view.liveSessions().live?.some((x) => x.address === e.at)) view.goWindow(e.at); } else this.run(e.args, cx);
    }, !!e.onPage);
    const words = [...about, e.since && !e.timed && lib.ago(new Date(e.since).toISOString())].filter(Boolean).join(" · ");
    return words ? row.gap_y(1).child(div().w_full().min_w(0).pl(18).text_size(12).text_color(t.dim).child(words)) : row;
  }

  /** The word "Sessions": every open one, under how it stands. A press just after the list moved was aimed at what stood there before. */
  drawSessions(root) {
    const t = theme(), view = this.view, box = v_flex().id("all-sessions").flex_1().min_h(0).w_full().overflow_y_scrollbar().pb(10);
    const words = (text) => div().px(10).py(6).text_size(12.5).text_color(t.dim).child(text);
    if (!this.data) return root.child(box.child(words(this.error ? "" : "Loading…")));
    const groups = pick.sessions(view, view.allSessions.groups);
    if (!groups.length) box.child(words(view.picked ? "No session of this project is open." : "No session is open."));
    for (const g of groups) {
      const draw = () => {
        for (const e of g.rows) {
          const why = ["desk", "waits", "finished"].includes(g.is) && e.kept;
          box.child(this.liveLine(e, [e.project && lib.place(view.data ?? {}, e.project).project, e.topic ?? "on no topic", why]));
        }
      };
      if (g.is === "finished") fold(view, box, "sessions/finished", "fold-finished", (open) => `${open ? "▾" : "▸"} ${g.name} · ${g.rows.length}`, draw);
      else { this.head(box, g.name); draw(); }
    }
    return root.child(box);
  }

  looseOne(box, key, back = true) {
    const t = theme(), q = lib.looseView(this.data, key);
    if (back) box.child(this.upBar("‹ Back", (cx) => this.show(null, cx, this.proj, true)));
    if (!q) return box.child(div().px(10).text_size(12.5).text_color(t.dim).child("That one is gone from the list."));
    box.child(div().px(10).text_size(16).font_semibold().child(q.title));
    box.child(div().px(10).text_size(12).text_color(t.muted).child([q.project, q.when].filter(Boolean).join(" · ")));
    for (const x of q.lines) box.child(div().px(10).w_full().min_w(0).text_size(13).child(x));
    return box;
  }

  /** The open Decisions page's file, read again: when the page opens, with Refresh, and every few seconds while it is open. A draw
   *  follows only when it says something else. */
  readDecided(cx) {
    const name = this.open;
    if (!name?.startsWith(lib.DEC) || this.reads.has(name)) return;
    this.reads.add(name);
    this.readAt = Date.now();
    cx.spawn(async (cx) => {
      const was = this.decided.get(name);
      let next;
      try {
        const r = await this.view.session(["decided", name.slice(lib.DEC.length), "--json"]);
        if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `task-session decided exited ${r.code}`);
        next = { raw: r.stdout, got: JSON.parse(r.stdout) };
      } catch (e) {
        next = { ...was, raw: undefined, error: lib.plain(e?.message ?? e) };
      }
      this.reads.delete(name);
      if (was && was.raw === next.raw && was.error === next.error) return;
      this.decided.set(name, next);
      cx.notify();
    });
  }

  /** What hangs on the topic whose page shows, also one the search found: when it opens, with Refresh (`force`), and every few minutes. */
  readItems(cx, force = false) {
    const pick = this.view.sought ? this.view.pick : null, name = pick?.startsWith("p:") ? pick.slice(2) : this.open;
    const ids = JSON.stringify((lib.topicOf(this.data, name)?.items ?? []).map((i) => i.ref)), was = this.items.get(name), key = `items:${name}`;
    if (ids === "[]" || this.reads.has(key) || (!force && !this.stale.has(key) && was?.ids === ids && Date.now() - was.at < EVERY)) return;
    force = this.stale.delete(key) || force;
    this.reads.add(key);
    const at = Date.now();
    cx.spawn(async (cx) => {
      let next;
      try {
        const r = await this.view.session(["topic-items", ...(force ? ["--now"] : []), "--", name], 100000); // a source has 30 s for each of its two answers
        if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `task-session topic-items exited ${r.code}`);
        next = { ids, at, got: kept(JSON.parse(r.stdout), was?.got) };
      } catch (e) {
        next = { ids, at, got: was?.got, error: lib.plain(e?.message ?? e) };
      }
      this.reads.delete(key);
      this.items.set(name, next);
      cx.notify();
      if (this.stale.has(key)) this.readItems(cx); // a press came while this one was on its way
    });
  }

  /** Close or reopen an issue, or undo that. Sent once; then the topic's items are read again, whatever came of it. */
  pressItem(name, press, cx) {
    if (this.pressed.get(press.ref)?.busy) return;
    this.pressed.set(press.ref, { busy: press.what === "done" ? "Closing…" : "Reopening…" });
    cx.notify();
    cx.spawn(async (cx) => {
      const r = await exec(`${home()}/.local/bin/items`, pressArgs(press, `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}`), { timeout: 150000 }).catch(() => undefined);
      const got = pressSaid(press, r);
      this.pressed.set(press.ref, { ...got, words: lib.plain(got.words) });
      this.stale.add(`items:${name}`);
      this.readItems(cx);
      cx.notify();
    });
  }

  /** One line each: what it is called, how it is, whose turn. A press opens it where it lives. */
  itemLines(box, name) {
    const t = theme(), v = itemsView(lib.topicOf(this.data, name)?.items, this.items.get(name));
    if (!v) return;
    box.child(h_flex().items_center().w_full().px(10).pt(10).pb(2).text_size(11.5).text_color(t.dim).child(div().flex_1().min_w(0).font_semibold().child("Issues and pull requests"))
      .child(div().flex_none().child(v.when)));
    for (const x of v.notes) box.child(div().px(10).w_full().min_w(0).text_size(12).text_color(t.muted).child(x));
    for (const x of v.rows) {
      const line = h_flex().id(`item-${x.ref}`).w_full().min_w(0).flex_wrap().items_center().gap(8).px(10).py(3).child(this.view.dot(x.dot))
        .child(div().flex_1().min_w(180).text_size(this.view.big(13)).font_semibold().child(x.title));
      if (x.says) line.child(div().min_w(0).text_size(this.view.big(12.5)).text_color(t.muted).child(x.says));
      if (x.id || x.when) line.child(div().min_w(0).text_size(12).text_color(t.dim).child([x.id, x.when].filter(Boolean).join(" · ")));
      // a card, with no button: not a private one, nor one that is done or gone
      if (this.view.asCards && x.open) line.mx(6).my(3).py(6).border(1).border_color(t.border).rounded(8);
      const row = x.url ? line.cursor_pointer().hover((s) => s.bg(t.raised)).on_click((_e, cx) => cx.spawn(async () => { await exec("open", [x.url]); })) : line;
      const done = this.pressed.get(x.ref), press = !done?.busy && x.press;
      // beside the line and not in it, so a press doesn't also open the page
      box.child(press || done?.busy ? h_flex().w_full().min_w(0).items_center().gap(6).pr(10).child(div().flex_1().min_w(0).child(row))
        .child(press ? this.view.button(`item-press-${x.ref}`, press.label, (cx) => this.pressItem(name, { ref: x.ref, ...press }, cx)) : div().flex_none().text_size(12).text_color(t.dim).child(done.busy)) : row);
      if (done?.words) {
        const note = h_flex().w_full().min_w(0).flex_wrap().items_center().gap(8).px(10).pb(4).child(div().min_w(0).text_size(12).text_color(done.bad ? t.blocked : t.muted).child(done.words));
        if (done.undo) note.child(this.view.button(`item-undo-${x.ref}`, "Undo", (cx) => this.pressItem(name, { ...done.undo }, cx)));
        box.child(note);
      }
    }
  }

  openNote(got, cx) {
    cx.spawn(async (cx) => {
      const r = await exec("open", [lib.obsidianUrl(got)]);
      if (r.code !== 0) { this.view.notice = `Obsidian didn't open: ${lib.plain(r.stderr || `open exited ${r.code}`)}`; cx.notify(); }
    });
  }

  /** A project's decisions, by subject: folds with the first one open, so a long file stays within Herdr's time for a draw. */
  decisions(box, name, back) {
    const t = theme(), view = this.view, key = name.slice(lib.DEC.length), now = this.decided.get(name), got = now?.got;
    const say = (x, color = t.dim) => div().px(10).w_full().min_w(0).text_size(view.big(12)).text_color(color).child(x);
    if (back) box.child(this.upBar(`‹ ${key}`, (cx) => this.show(null, cx, key, true)));
    const head = h_flex().flex_wrap().gap(10).items_center().px(10).pt(back ? 4 : 10)
      .child(div().flex_1().min_w(160).text_size(view.big(16)).font_semibold().child(`Decisions: ${key}`));
    if (got?.file) head.child(div().flex_none().text_size(12).text_color(t.dim).child(`${got.total} that count now`)).child(view.button("dec-obsidian", "Open in Obsidian", (cx) => this.openNote(got, cx)));
    box.child(head);
    if (now?.error) box.child(say(`Can't read the decisions: ${now.error}`, t.blocked));
    if (!got) return now?.error ? box : box.child(say("Loading…"));
    if (!got.file) return box.child(say("The file isn't there any more."));
    if (got.conflicts.length) box.child(say(`Syncthing kept two versions: ${got.conflicts.join(", ")}. The page shows the usual one.`, t.working));
    const input = view.inputs.get(`find:${name}`), find = input?.value().trim() ?? "";
    if (input) box.child(div().mx(10).my(4).border(1).border_color(t.border).rounded(6).px(8).py(4).child(Input.new(input))
      .on_key_down((e, cx) => { if (e.keystroke === "escape") { input.set_value(""); view.save(); cx.notify(); } }));
    const item = (id, x) => {
      if (x.smaller !== undefined) return div().px(10).pt(6).w_full().min_w(0).text_size(view.big(12)).font_semibold().text_color(t.muted).child(lib.shownText(x.smaller));
      if (x.text !== undefined && !/[[`*]|:\/\//.test(x.text)) return say(said(view, `said-${id}`, x.text)); // words with nothing to press or set are dim, as "who said it" is
      if (x.words === undefined) return div().px(10).w_full().min_w(0).text_color(x.rows ? t.foreground : t.dim).child(view.plans.text(id, x.rows ? lib.tableMarkdown(x) : x.text, find));
      const words = v_flex().flex_1().min_w(0).child(view.plans.text(id, x.words, find));
      const source = lib.wasWords(x);
      if (source) words.child(said(view, `was-${id}`, lib.shownText(source).replaceAll("`", ""), { plain: true }).text_size(view.big(11.5)).text_color(t.dim));
      const key2 = `dec:${id}`, open = this.more === key2, n = id.replace(/^(dec-)?/, "");
      const line = h_flex().gap(8).items_start().px(10).py(2).w_full().min_w(0).child(div().flex_none().text_size(view.big(13)).text_color(t.dim).child("•")).child(words);
      if (x.words === this.linkedLine) line.bg(t.raised);
      if (x.line || view.page) line.child(div().id(`dec-more-${n}`).flex_none().cursor_pointer().text_color(t.dim).hover((h) => h.text_color(t.accent)).child("⋯")
        .on_click((_e, cx) => { this.more = open ? null : key2; view.copied = view.linkOpen = null; cx.notify(); }));
      const menu = open && h_flex().gap(8).px(10);
      if (menu && x.line) menu.child(view.button(`dec-ask-${n}`, "Ask", (cx) => this.edit(name, "ask", id, x.line, "", cx)))
        .child(view.button(`dec-change-${n}`, "Change", (cx) => this.edit(name, "change", id, x.line, x.words, cx)));
      if (menu && view.page) menu.child(view.button(`dec-copy-${n}`, view.copied === ["decision", key, x.words].join("\n") ? "Copied" : "Copy link", (cx) => view.copyLink("decision", [key, x.words], cx)));
      return this.under(name, id, x.line, menu ? v_flex().w_full().child(line).child(menu) : line);
    };
    const table = (id, x) => {
      const words = lib.tableMarkdown(x).replace(/\s+/g, " ").trim(), n = id.replace(/^(dec-)?/, "");
      return this.under(name, id, words, v_flex().w_full().child(item(id, x))
        .child(h_flex().flex_wrap().gap(8).items_center().px(10).child(view.button(`dec-table-${n}`, "Ask about this table", (cx) => this.edit(name, "ask", id, words, "", cx)))
          .child(div().text_size(12).text_color(t.dim).child("It is changed in Obsidian."))));
    };
    const drawn = (id, x) => (x.rows ? table(id, x) : item(id, x));
    this.asked = Map.groupBy(lib.talksOn(this.data, key), (x) => x.line); // once a draw, not once a line
    const editing = this.editing?.name === name ? this.editing : null;
    // a line that was taken away under an open box: the box, with what was typed, stands on top
    if (editing && !got.subjects.some((s) => s.items.some((x) => this.lineOf(x) === editing.line))) box.child(this.editBox("That line isn't there any more. Your words are here."));
    if (find) {
      const { groups, more } = lib.decisionsFound(got, find);
      groups.forEach((g, i) => {
        if (g.name) box.child(say(lib.shownText(g.name), t.muted).pt(8).font_semibold());
        g.items.forEach((x, j) => box.child(drawn(`found-${i}-${j}`, x)));
      });
      if (!groups.length) box.child(say("No decision has that word."));
      if (more) box.child(say(`${more} more: type a longer word.`));
      return box;
    }
    if (!got.subjects.length) box.child(say("Nothing is written in it yet."));
    const first = got.subjects.findIndex((s) => s.name);
    got.subjects.forEach((s, i) => {
      let open = true;
      if (s.name) {
        const fold = `${name}:${i}:${s.name}`;
        open = view.unfolded.get(fold) ?? (i === first || !!this.linkedLine && s.items.some((x) => x.words === this.linkedLine));
        box.child(h_flex().id(`dec-fold-${i}`).gap(8).items_center().px(10).py(5).w_full().border_t(1).border_color(t.border).cursor_pointer().hover((h) => h.bg(t.raised))
          .child(div().w(12).flex_none().text_color(t.dim).child(open ? "▾" : "▸"))
          .child(div().flex_1().min_w(0).text_size(view.big(13)).font_semibold().child(lib.shownText(s.name)))
          .child(div().flex_none().text_size(12).text_color(t.dim).child(s.n ? String(s.n) : ""))
          .on_click((_e, cx) => { view.unfolded.set(fold, !open); view.save(); cx.notify(); }));
      }
      if (open) s.items.forEach((x, j) => box.child(drawn(`dec-${i}-${j}`, x)));
    });
    this.openQuestions(box, key);
    return box;
  }

  lineOf(x) { return x.rows ? lib.tableMarkdown(x).replace(/\s+/g, " ").trim() : x.line; }

  /** `el`, with what hangs under this line: the box that is open on it, and what was asked on it with the replies. */
  under(name, id, line, el) {
    if (!line) return el;
    const view = this.view, key = name.slice(lib.DEC.length), asked = this.asked.get(line) ?? [];
    const open = this.editing?.name === name && this.editing.line === line;
    if (!open && !asked.length) return el;
    const all = v_flex().w_full().min_w(0).child(el);
    for (const talk of asked) {
      all.child(v_flex().pl(12).w_full().min_w(0).child(this.talkLine(h_flex().id(`asked-${talk.id}`), talk, (cx) => this.showTalk(talk.id, key, cx))));
      const row = h_flex().flex_wrap().gap(8).pl(22);
      for (const r of talk.rows) if (r.again) row.child(view.button(`again-${r.id}`, "Send again", (cx) => this.run(r.again, cx)));
      all.child(row.child(view.button(`make-${talk.id}`, "Make it a topic", (cx) => this.run(["topic", "--", "make", talk.id], cx))));
    }
    if (open) all.child(this.editBox());
    return all;
  }

  /** Ask or Change was pressed on a line. Words typed on a line that has gone go along to the next one. */
  edit(name, mode, id, line, words, cx) {
    const view = this.view, box = `dec-${mode}:${name}`, was = this.editing;
    view.box(box, mode === "ask" ? "Your question" : "What counts now", (cx) => this.sendEdit(cx));
    const lost = was && was.name === name && was.mode === mode && was.lost;
    if (was?.name === name && was.line === line && was.mode === mode) this.editing = null;
    else {
      this.editing = { name, mode, id, line, words };
      if (!lost) view.inputs.get(box).set_value(words);
    }
    this.more = null;
    view.save();
    cx.notify();
  }

  editBox(gone) {
    const t = theme(), view = this.view, e = this.editing, box = `dec-${e.mode}:${e.name}`, input = view.inputs.get(box);
    const all = v_flex().w_full().min_w(0).px(10).py(3);
    e.lost = !!gone;
    if (gone) all.child(div().w_full().min_w(0).text_size(12).text_color(t.working).child(gone));
    const button = view.holds.has(box) ? view.button("dec-undo", "Undo (sending in a moment)", (cx) => view.unhold(box, cx), true)
      : this.sendingEdit ? div().flex_none().text_size(12).text_color(t.working).child(e.mode === "ask" ? "On its way…" : "Changing…")
        : gone ? null : view.button("dec-send", "Send", (cx) => this.sendEdit(cx), true);
    const row = h_flex().gap(8).items_center().w_full().child(div().flex_1().min_w(0).border(1).border_color(t.accent).rounded(6).px(8).py(2).child(Input.new(input)));
    if (button) row.child(button);
    return all.child(row);
  }

  /** Send a question at once; a change in 4 seconds, unless Undo is pressed. */
  sendEdit(cx) {
    const view = this.view, e = this.editing;
    if (!e || e.lost || this.sendingEdit) return;
    const box = `dec-${e.mode}:${e.name}`, text = view.inputs.get(box)?.value().trim(), key = e.name.slice(lib.DEC.length);
    if (!text || e.mode === "change" && text === e.words) return;
    const args = e.mode === "ask" ? ["topic", `--on=${e.line}`, "--", "ask", key, text] : ["decide", `--instead=${e.line}`, "--via", "screen", "--", key, text];
    const send = (cx) => this.sendNow(cx, e, box, text, args);
    if (e.mode === "ask") send(cx);
    else view.hold(box, cx, (cx) => { view.holds.delete(box); send(cx); });
  }

  sendNow(cx, e, box, text, args) {
    const view = this.view;
    this.sendingEdit = true;
    view.notice = null;
    cx.notify();
    cx.spawn(async (cx) => {
      let failed = null;
      try {
        const r = await view.session(args, 90000);
        if (r.code !== 0) failed = (r.stderr || r.stdout).trim() || `task-session ${args[0]} exited ${r.code}`;
      } catch (x) {
        failed = x?.message ?? x;
      }
      this.sendingEdit = false;
      if (failed) view.notice = lib.plain(failed);
      else {
        const input = view.inputs.get(box);
        if (input?.value().trim() === text) input.set_value("");
        if (this.editing === e) this.editing = null;
        view.save();
      }
      this.readDecided(cx);
      if (failed && e.mode === "change") cx.spawn((cx) => this.aimAgain(cx, e));
      cx.notify();
      view.refresh(cx);
    });
  }

  /** After a change that was refused: the box moves to the line that stands in the old one's place, if one clearly does, so that
   *  a second Send replaces that one. */
  async aimAgain(cx, e) {
    const r = await this.view.session(["decided", e.name.slice(lib.DEC.length), "--json"]).catch(() => null);
    if (r?.code !== 0 || this.editing !== e) return;
    const lines = JSON.parse(r.stdout).subjects.flatMap((s) => s.items).filter((x) => x.line);
    if (lines.some((x) => x.line === e.line)) return;
    const of = (words) => new Set(words.toLowerCase().match(/[\p{L}\p{N}]+/gu) ?? []), old = of(e.words);
    const near = (x) => { const now = of(x.words), same = [...old].filter((w) => now.has(w)).length; return same / (old.size + now.size - same); };
    const [best, next] = lines.map((x) => [x.was.includes(e.words) ? 1 : near(x), x]).sort((a, b) => b[0] - a[0]);
    if (!best || best[0] < 0.5 || next?.[0] === best[0]) return;
    this.editing = { ...e, line: best[1].line, words: best[1].words, lost: false };
    cx.notify();
  }

  /** The project's cards that wait for an answer: questions and plans, drawn as on its page. A private one is that word alone. */
  openQuestions(box, key) {
    const t = theme(), view = this.view;
    if (!this.data) return;
    const need = lib.needsByLine(view.data, this.data, { whose: view.whose, gone: (l) => view.gone(l) }).get(key) ?? [];
    const asks = (k) => k === "question" || k === "plan";
    const lines = this.needOn(key, need).asks.filter((l) => asks(l.kind));
    const others = this.others(key, need).filter((c) => asks(view.data?.cards?.items.find((i) => i.id === c.id)?.kind));
    if (!lines.length && !others.length) return;
    const marked = [...this.data.projects.flatMap((p) => [...p.cards, ...p.topics.flatMap((t) => t.cards ?? [])]), ...view.data?.cards?.items ?? []].filter((c) => c.private);
    const secret = new Set(marked.map((c) => c.id)), shut = (id) => secret.has(id.replace(/^c:/, ""));
    const hidden = (id) => h_flex().id(`secret-${id}`).px(10).py(3).w_full().cursor_pointer().text_size(13).child("Private").on_click((_e, cx) => view.open(id, cx));
    box.child(div().px(10).pt(10).w_full().border_t(1).border_color(t.border).text_size(view.big(13)).font_semibold().child("Open questions"));
    for (const l of lines) box.child(shut(l.id) ? hidden(l.id) : view.entry(lib.listRow(l)));
    for (const c of others) if (secret.has(c.id)) box.child(hidden(`c:${c.id}`)); else this.card(box, c);
  }

  /** How a done topic can be seen: its addresses pressed, everything else as it was typed. */
  seeWords(words) {
    const open = new Set(lib.addresses(words));
    if (!open.size) return said(this.view, "topic-see", words, { plain: true });
    return TextView.markdown("topic-see", lib.marked(words)).raw_html(false).selectable(true) // so an address can be copied
      .on_link_click((url, cx) => { const to = lib.openable(url); if (open.has(to)) this.view.mail.openUrl(to, cx); });
  }

  /** One topic, into `box`: on top where it stands, then steps and tasks beside your answers, then what came out. `back`: with the way
   *  back to its project, which a search result doesn't have. `whole`: the lists shown whole from the start. `scroll`: what `box` follows. */
  one(box, name, back = true, whole = new Set(), scroll = this.scroll) {
    if (name.startsWith(lib.DEC)) return this.decisions(box, name, back);
    if (name.startsWith(lib.TALKPAGE)) return this.talkPage(box, name.slice(lib.TALKPAGE.length), back);
    if (name.startsWith(lib.SESSIONPAGE)) return this.sessionPage(box, name.slice(lib.SESSIONPAGE.length), back);
    const t = theme(), all = new Set([...whole, ...["answers", "came"].filter((k) => this.folds.has(`${k}:${name}`))]);
    const c = lib.topicView(this.data, name, Date.now(), { was: this.was?.name === name ? this.was.since : undefined, all });
    if (!c) {
      if (back) box.child(this.upBar("‹ Back", (cx) => this.show(null, cx, this.proj, true)));
      return box.child(div().px(10).text_size(12.5).text_color(t.dim).child(this.data ? "That one is gone from the list." : "Loading…"));
    }
    if (back) box.child(this.upBar(`‹ ${c.project}`, (cx) => this.show(null, cx, c.key, true)));
    const text = (x, color = t.foreground, size = 13) => div().px(10).w_full().min_w(0).text_size(this.view.big(size)).text_color(color).child(x);
    box.child(h_flex().gap(8).items_center().px(10).pt(back ? 4 : 10).child(div().flex_1().min_w(0).text_size(this.view.big(16)).font_semibold().child(c.title)).child(div().flex_none().text_size(12).text_color(t.muted).child(c.count)));
    const count = (list) => list.filter((x) => !c.held.some((h) => h.id === x.id)).filter((x) => x.fresh || x.thread?.some((m) => m.fresh)).length;
    // a finished step that stands under Done isn't said a second time further down, unless something was said under it
    const inDone = new Set(c.finished.filter((x) => x.kind === "step" && !x.thread?.length).map((x) => x.id));
    const full = c.came.list.filter((x) => !inDone.has(x.id));
    const fresh = { answers: count(c.answers.list), came: count(full), talks: count(c.talk) }; // by fold: how much of it is new since the user looked
    let first = null; // the first new thing, once it is drawn
    const newSince = () => { if (c.news) box.child(h_flex().px(10).pt(2).child(this.view.button("new-here", `${c.news} new since you looked, ${c.looked} ↓`, (cx) => {
      const shut = Object.keys(fresh).filter((k) => fresh[k] && !this.kept.has(`${c.name}/${k}`));
      if (!shut.length) return this.toNew(c.name, this.drawn.first, this.drawn.kids, scroll, cx);
      for (const k of shut) this.kept.add(`${c.name}/${k}`);
      const was = this.drawn; // the places are known once the opened folds are drawn, which a busy Mac takes its time for
      const go = (tries) => (cx) => (this.drawn === was && tries ? void cx.timer.after(50, go(tries - 1)) : this.toNew(c.name, this.drawn.first, this.drawn.kids, scroll, cx));
      cx.notify();
      cx.timer.after(50, go(20));
    }))); };
    this.headAt = undefined;
    const mark = (key) => { const at = box.kids?.length; first ??= { key, at: this.headAt === at - 1 ? at - 1 : at }; }; // with its heading, if that is right above
    const needs = () => {
    if (!c.top) box.child(h_flex().gap(8).items_center().px(10).child(this.view.dot(c.dot)).child(div().flex_1().min_w(0).text_size(this.view.big(13)).child([c.state, c.line].filter(Boolean).join(". "))));
    if (c.see) box.child(text(this.seeWords(c.see), t.muted));
    if (this.told) box.child(text(this.told, t.working, 12));
    newSince();
    c.cards.forEach((x, i) => {
      if (i === c.asked) mark(`card:${x.id}`);
      const drawn = kidsOf();
      this.card(drawn, x);
      for (const el of drawn.kids) box.child(this.light(c.name, `card:${x.id}`, el));
    });
    if (c.close) {
      box.child(h_flex().flex_wrap().gap(8).items_center().px(10).py(3).child(div().flex_1().min_w(160).text_size(this.view.big(13)).child(c.close.words))
        .child(this.view.button(`close-task-${c.name}`, c.close.button, (cx) => this.run(c.close.args, cx))));
    }
    };
    const next = () => {
    if (c.ahead.length || c.tasks.length || c.holds.length || c.time) {
      this.head(box, "Next");
      for (const s of c.ahead) {
        box.child(h_flex().gap(8).px(10).py(1).child(div().w(lib.COLS.mark).flex_none().text_size(12).text_color(t.muted).child(s.mark))
          .child(div().flex_1().min_w(0).text_size(this.view.big(13)).child(s.name)).child(div().flex_none().text_size(12).text_color(t.dim).child(s.side)));
      }
      c.tasks.forEach((x, i) => box.child(text(said(this.view, `todo-${c.name}-${i}`, `For you to do: ${x}`))));
      for (const h of c.holds) box.child(div().px(10).w_full().min_w(0).text_size(12).text_color(t.muted).id(`holds-${h.name}`).cursor_pointer().hover((s) => s.text_color(t.accent))
        .child(`Holds up: ${h.title}`).on_click((_e, cx) => this.show(h.name, cx, c.key)));
      if (c.time) box.child(text(c.time, t.muted, 12));
    }
    };
    const done = () => {
    if (c.finished.length) {
      this.head(box, c.count ? `Done · ${c.count}` : "Done");
      for (const x of c.finished) {
        if (x.fresh && inDone.has(x.id)) mark(`came:${x.id}`);
        doneRow(this.view, box, { ...x, text: x.text.replace(/^✓ Step done: /, "") });
      }
    }
    };
    const answered = (answers, list) => {
      for (const a of list) {
        if (a.fresh) mark(`answer:${a.id}`);
        answers.child(this.light(c.name, `answer:${a.id}`, v_flex()).px(10).py(2).w_full()
          .child(said(this.view, `about-${a.id}`, a.about).text_size(12).text_color(t.muted))
          .child(h_flex().gap(8).w_full().child(said(this.view, `a-${a.id}`, a.text).flex_1().text_size(this.view.big(13)).font_semibold())
            .child(div().flex_none().text_size(12).text_color(a.fresh ? t.accent : t.dim).child(a.fresh ? `new · ${a.when}` : a.when))
            .child(this.view.button(`change-${a.id}`, "Change my answer", (cx) => { this.changing = this.changing === a.id ? null : a.id; this.view.box(`change:${a.id}`, "Your answer now"); cx.notify(); }, this.changing === a.id))));
        const input = this.changing === a.id && this.view.inputs.get(`change:${a.id}`);
        if (!input) continue;
        answers.child(div().px(10).w_full().min_w(0).text_size(12).text_color(t.muted).child("It undoes no work: what was done on the old answer stays."));
        answers.child(h_flex().gap(8).items_center().px(10).py(2).child(div().flex_1().min_w(0).border(1).border_color(t.accent).rounded(6).px(8).py(2).child(Input.new(input)))
          .child(this.view.holds.has(`change:${a.id}`) ? this.view.button("change-undo", "Undo (sending in a moment)", (cx) => this.view.unhold(`change:${a.id}`, cx), true)
            : this.view.button("change-send", "Send", (cx) => this.change(a.id, cx), true)));
      }
    };
    const folded = () => {
    if (c.held.length) {
      this.head(box, "What you wrote");
      answered(box, c.held);
    }
    const older = c.answers.list.filter((a) => !c.held.some((h) => h.id === a.id));
    const shut = (key, title, n, draw, tail = "") => {
      const at = `${c.name}/${key}`, news = fresh[key];
      if (news && !this.kept.has(at)) first ??= { key: `fold:${key}`, at: box.kids?.length }; // the heading, where what is new is shut away
      this.headAt = box.kids?.length;
      fold(this.view, box, at, `fold-${key}`, (open) => [`${open ? "▾" : "▸"} ${title}`, n, news && `${news} new`, tail].filter(Boolean).join(" · "), draw);
    };
    if (c.decided.length) shut("decided", "What you decided on", c.decided.length, () => { for (const x of c.decided) this.decision(box, name, x); });
    if (older.length || c.answers.more) shut("answers", "Your answers", older.length + c.answers.more, () => {
      this.earlier(box, "answers", name, c.answers.more);
      answered(box, older);
    });
    if (full.length || c.came.more) shut("came", "What came out, in full", full.length + c.came.more, () => {
      this.earlier(box, "came", name, c.came.more);
      let divided = false;
      for (const x of full) {
        if (x.fresh || x.thread?.some((m) => m.fresh)) mark(`came:${x.id}`);
        if (x.fresh && !divided) {
          divided = true;
          box.child(div().px(10).pt(4).text_size(11.5).font_semibold().text_color(t.accent).child("New since you looked"));
        }
        const row = this.light(c.name, `came:${x.id}`, v_flex()).px(10).py(2).w_full().child(h_flex().gap(10).w_full()
          .child(x.note ? div().flex_1().min_w(0).text_size(this.view.big(13)).id(x.id).cursor_pointer().hover((s) => s.text_color(t.accent)).child(x.text).on_click((_e, cx) => this.read(name, x.note, cx))
            : said(this.view, `came-${x.id}`, x.text).flex_1().text_size(this.view.big(13)))
          .child(div().flex_none().text_size(12).text_color(t.dim).child(x.when)));
        if (x.left) row.child(said(this.view, `left-${x.id}`, x.left).text_size(12).text_color(t.muted));
        for (const [i, m] of (x.thread ?? []).entries()) row.child(h_flex().gap(10).w_full().child(said(this.view, `thread-${x.id}-${i}`, m.text).flex_1().pl(12).text_size(this.view.big(12.5))).child(div().flex_none().text_size(12).text_color(m.fresh ? t.accent : t.dim).child(m.fresh ? `new · ${m.when}` : m.when)));
        if (x.note && this.reading?.key === `${name}/${x.note}`) this.noteText(row, this.reading.text);
        box.child(row);
      }
    });
    shut("about", "What it is, notes and issues", null, () => {
      if (c.description || c.about) box.child(text(said(this.view, `about-${c.name}`, c.description || c.about), t.muted));
      this.itemLines(box, c.name);
      for (const s of c.steps.filter((s) => s.mark === "✓" && !c.reported.some((x) => x.includes(s.name)))) box.child(text(`✓ ${s.name}`, t.muted, 12));
    });
    if (c.sessions.live.length || c.sessions.earlier.length) {
      const asks = c.sessions.live.filter((e) => e.asks).length;
      shut("sessions", "Who worked on it", c.sessions.live.length + c.sessions.earlier.length, () => this.sessions(box, `topic:${c.name}`, c.sessions), asks ? `${asks} waits for you` : "");
    }
    shut("talks", "Talks", c.talk.length, () => this.talkLines(box, c.key, c.name, mark));
    this.writeBox(box, c.name, "Ask");
    };
    detailsPage(this.view, box, { top: c.top, needs, next, done, folded });
    this.drawn = { first, kids: box.kids };
    if (this.busy) return box.child(text("Working…", t.working, 12));
    if (c.say) box.child(text(c.say, t.muted, 12).id("says"));
    const row = () => h_flex().flex_wrap().gap(8).px(10), press = (b) => this.view.button(`topic-${b.id}`, b.label, (cx) => {
      if (!b.ask) return this.run(b.args, cx);
      this.asking = this.asking === c.name ? null : c.name;
      cx.notify();
    }, b.main);
    const own = row().pt(10), open = this.more === c.name;
    if (c.over) for (const b of this.doneButtons(c.name, c.show)) own.child(b);
    else for (const b of c.show) own.child(press(b));
    if (c.more.length || this.view.page) own.child(this.moreButton("topic-more", c.name));
    if (open) { for (const b of c.more) own.child(press(b)); if (this.view.page) own.child(this.view.copyButton("topic", c.name)); }
    box.child(own);
    const wrong = c.over && this.wrongBox(c.name, c.show);
    if (wrong) box.child(wrong);
    const off = this.asking === c.name && [...c.show, ...(open ? c.more : [])].find((b) => b.ask);
    if (off) box.child(off.ask.reduce((list, b) => list.child(press(b)), row().pt(6)));
    return box;
  }

  /** `el`, with a ground of its own while it is the new thing just gone to. */
  light(name, key, el) { return this.lit?.key === key && this.lit.name === name ? el.bg(theme().selected) : el; }

  moreButton(id, key) {
    const open = this.more === key;
    return this.view.button(id, open ? "Less" : "More", (cx) => { this.more = open ? null : key; this.asking = null; this.view.copied = this.view.linkOpen = null; cx.notify(); });
  }

  /** The plan the user approved, which opens under its line, or the picture, which opens in the browser. */
  decision(box, name, x) {
    const t = theme(), opens = x.url || x.opens, line = div().flex_1().min_w(0).text_size(this.view.big(13)).child(x.head);
    if (opens) {
      line.id(`decided-${x.id}`).cursor_pointer().hover((s) => s.text_color(t.accent))
        .on_click((_e, cx) => (x.url ? this.view.mail.openUrl(lib.openable(x.url), cx) : this.read(name, x.id, cx, ["plan", "--", x.id])));
    }
    const row = v_flex().px(10).py(2).w_full().child(h_flex().gap(10).w_full().child(line).child(div().flex_none().text_size(12).text_color(t.dim).child(x.when)));
    if (x.sub) row.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(x.sub));
    if (this.reading?.key === `${name}/${x.id}`) this.wholeText(row);
    box.child(row);
  }

  /** The open text, two hundred lines at a time: it is no longer in the note as it was, so all of it must be readable here. */
  wholeText(box) {
    const { text, from } = this.reading, lines = text.split("\n"), left = lines.length - from - 200;
    this.noteText(box, lines.slice(from, from + 200).join("\n"));
    const to = (id, label, at) => this.view.button(id, label, (cx) => { if (this.reading) this.reading.from = at; cx.notify(); });
    const more = [...(from ? [to("text-back", "Back to the lines before", from - 200)] : []), ...(left > 0 ? [to("text-more", `${left} more lines`, from + 200)] : [])];
    if (more.length) box.child(h_flex().gap(8).py(4).children(more));
  }

  /** A note's lines, the first two hundred: more than that stops a draw. */
  noteText(box, words) {
    const t = theme(), lines = words.split("\n"), all = v_flex().w_full().min_w(0).mt(4).px(8).py(4).border_l(1).border_color(t.border);
    all.child(said(this.view, "note-text", lines.slice(0, 200).join("\n"), { plain: true }).text_size(12));
    if (lines.length > 200) all.child(div().text_size(12).text_color(t.dim).child(`${lines.length - 200} more lines: open it in Obsidian.`));
    box.child(all);
  }

  /** "N more", over a list that shows its newest ten. */
  earlier(box, what, name, more) {
    if (more) box.child(h_flex().px(10).child(this.view.button(`all-${what}`, `${more} more`, (cx) => { this.folds.add(`${what}:${name}`); cx.notify(); })));
  }
}
