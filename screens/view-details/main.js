// "Details": the one tab in the main pane where a question, plan, topic or task opens when the layout's option `details` says so.
// It is Overview's own panel (base.js, a link to task-list/main.js) with another way of drawing: one card or topic, wide, with the buttons in sight
// below. The list stays Overview's. What to open comes from there, or from a link in a chat (`opens` in lib.js), and what is open
// stands under `THERE`, for the list to mark. It reads nothing as long as Overview does, and never runs `presses` or `room`.
import { div } from "gpui-kit";
import { h_flex, v_flex, ScrollHandle } from "gpui-base";
import { checking, layoutOptions, panes, run, setShared, shared, spaces, theme, window } from "herdr";
import Overview from "./base.js";
import * as lib from "./lib.js";

const WIDE = 720; // the longest line, in px
const LATE = 25000; // Overview reads every ten seconds: one that is older than this isn't reading

export default class Details extends Overview {
  get mod() { return lib.DETAILS; }
  get title() { return "Details"; }
  get hands() { return false; }

  init(props, cx) {
    this.sheet = ScrollHandle.new();
    this.openAt = 0; // the last thing taken from `OPEN`, by its time
    this.openThere = null; // `THERE` as it was last written
    super.init(props, cx);
  }

  oneOverview() { return false; }

  begin(cx) {
    const was = shared(lib.THERE) ?? {}; // the tab comes back with the window, with what was open in it
    this.pick = was.pick ?? null;
    this.order = was.order ?? [];
    this.cardRow.kept = was.row ?? null;
    this.came = was.from ?? this.came;
    this.topics.open = was.topic ?? null;
    this.topics.proj = was.key ?? null;
    this.topics.kept = new Set(was.kept);
    cx.timer.every(2000, (cx) => { if (window()?.visible) this.tick(cx); });
    cx.timer.every(5000, (cx) => { if (this.inFront) this.watchSessions(cx); }); // the open one's window: Overview doesn't read that again
    this.tick(cx);
    this.follows(cx);
  }

  /** Overview's reading, once it has a newer one; its own when Overview has none (hidden, or shut). */
  tick(cx) {
    if (!lib.inMain(layoutOptions())) return this.leave(cx);
    if (!this.named && this.herd()[1]) { this.named = true; this.rename(); } // a pane just opened isn't listed yet
    if (!this.inFront && this.data) return;
    if (Date.now() - (this.topics.readAt ?? 0) >= 5000) this.topics.readDecided(cx);
    // the issues' lines, with their Close: only in sight, and not while one of them is on its way
    if (this.inFront && ![...this.topics.pressed.values()].some((x) => x.busy)) this.topics.readItems(cx);
    if (this.topics.open?.startsWith(lib.JOBS)) this.jobs.shared.ensure(this.topics.open.slice(lib.JOBS.length), cx);
    const from = this.other;
    if (from?.data && Date.now() - from.readAt < LATE) {
      if (from.began <= (this.began ?? 0) || from.data === this.taken) return; // one that began before an answer given here still has that card
      this.taken = from.data;
      this.data = { ...from.data, ...this.liveSessions() };
      this.began = from.began;
      this.topics.data = from.topics.data;
      if (!this.jobs.shared.pressedAt || from.jobs?.askedAt > this.jobs.shared.pressedAt) { // a job added or taken off here stays so
        this.jobs.got = from.jobs?.got; // at an install this may be the newer of the two
        [this.jobs.url, this.jobs.error] = [from.jobs?.url, from.jobs?.error]; // a press here goes where Overview's reading came from
      }
      for (const k of ["last", "boardError", "status", "alone", "page", "heard", "error"]) this[k] = from[k];
      // 0: a linked card that isn't in it may be newer than it; only a reading of its own says that it isn't there
      cx.spawn(async (cx) => { await this.arrived(0, cx); cx.notify(); });
    } else if (Date.now() - (this.askedAt ?? 0) >= 10000) {
      this.askedAt = Date.now();
      this.refresh(cx);
    }
  }

  /** The setting is Column again: the tab goes, once what was pressed here has gone out. */
  leave(cx) {
    if (this.holds.size || this.closing.size || this.busy.size || this.topics.busy || this.topics.sending) return;
    this.saveTyped();
    const own = panes().find((p) => p.mod === this.mod), back = lib.sessionButton(spaces(), this.came);
    if (!own) return;
    if (this.inFront && back.alive) run("tab.select", { id: back.id }); // else Herdr takes the tab at its right
    run("pane.close", { pane: own.pane });
  }

  async close(cx) {
    this.saveTyped();
    await super.close(cx);
  }

  get inFront() { const tab = this.herd()[1]; return spaces().find((s) => s.active)?.tabs.find((t) => t.active)?.id === tab; }

  save() {
    this.saveTyped();
    const now = JSON.stringify({ pick: this.pick, topic: this.topics.open, key: this.topics.proj, order: this.order, ...(this.cardRow.kept && { row: this.cardRow.saved }), from: this.came, kept: [...this.topics.kept] });
    if (now !== this.openThere) { this.openThere = now; setShared(lib.THERE, JSON.parse(now)); }
  }

  // --- what is open ---

  follows(cx) {
    super.follows(cx);
    const next = lib.inMain(layoutOptions()) && shared(lib.OPEN);
    if (!next || next.at === this.openAt) return;
    this.openAt = next.at;
    this.step(cx, (cx) => { setShared(lib.OPEN, null); this.take(next, cx); });
  }

  takes(link) { return lib.inMain(layoutOptions()) && !!link.name; }

  take({ pick, topic, key, order, row, from, unfold }, cx) {
    if (from) this.came = from;
    if (unfold) this.topics.kept.add(`${topic}/${unfold}`);
    this.linked = this.notice = null;
    const show = () => {
      this.order = order ?? [];
      if (topic) return this.topics.show(topic, cx, key, true);
      this.topics.open = this.topics.proj = null;
      this.open(pick, cx);
      this.cardRow.begin(row, pick);
      this.save();
    };
    // what stands here now is where this was come from
    if ((this.topics.open || this.pick) && (topic ? topic !== this.topics.open : pick !== this.pick)) return this.topics.visit(show);
    show();
  }

  async follow(link, cx) {
    if (link.from) this.came = link.from;
    this.order = [];
    await super.follow({ ...link, opened: false }, cx);
  }

  /** Beside what was given, everything that waits: where that ends, the next question is another project's. */
  open(id, cx) {
    const { order } = this;
    super.open(id, cx, true);
    this.order = [...new Set([...order, ...(this.data ? this.one().ids : [])])];
    this.sheet.scroll_to_item(0);
    this.save();
  }

  /** Another word, or the table of tasks: neither is here. */
  choose(_word, cx) {
    this.topics.open = this.topics.proj = this.pick = null;
    this.topics.trail = [];
    this.notice = this.linked = this.wanted = null;
    cx.notify();
  }

  /** What was pressed is shown, whatever Whose hides in the list. */
  shows() { return true; }

  /** A card that was answered gives way to the next one that waits; a task that wasn't among those to nothing. */
  settle(cx) {
    if (this.cardRow.settle(cx) || !this.data || (this.topics.open && !this.topics.data)) return;
    const { pick } = this;
    if (pick && (!lib.wasRead(this.data, pick) || lib.card(this.data, pick, null) || this.inputs.get(pick)?.value() || this.plans.typed(pick))) return;
    if (!pick && !this.topics.open) return;
    const ids = this.topics.open ? this.topics.ids() : this.one().ids, all = this.topics.open ? ids : this.order.filter((i) => i === pick || lib.card(this.data, i, null)), at = all.indexOf(pick);
    const next = this.topics.open ? ids[0] ?? null : at < 0 ? null : all.slice(at + 1)[0] ?? all.slice(0, at)[0] ?? null;
    if (next === pick) return;
    const { notice } = this; // what a command said is about what was done, not about the card that opens now
    this.show(next, cx);
    this.notice = notice;
    if (!pick) return;
    this.movedAt = Date.now();
    this.sheet.scroll_to_item(0);
  }

  toTop() { this.sheet.scroll_to_item(0); }

  // --- drawing ---

  big(px) { return Math.round(px * 2.4) / 2; } // 13 is 15.5, as in the picture that was picked

  screen() {
    const t = theme(), c = this.pick && this.data && !this.topics.open ? lib.card(this.data, this.pick, this.thread) : null;
    this.inPlace = null;
    const root = v_flex().id("details").size_full().bg(t.background).text_color(t.foreground).text_size(13);
    const back = lib.sessionButton(this.herd()[0], this.came);
    root.child(h_flex().flex_none().w_full().px(16).py(6).border_b(1).border_color(t.border).child(this.button("session", back.alive ? "‹ Back to your session" : back.label, (cx) => this.goSession(cx))).child(div().flex_1()).child(this.button("refresh", "Refresh", (cx) => this.refresh(cx, true))));
    if (this.linked) root.child(this.linkedBar());
    if (this.topics.trail.length) root.child(this.topics.upBar());
    for (const why of [this.error && `Can't read the queue: ${lib.plain(this.error, false)}`, this.data && lib.failedWords(this.data), this.notice]) if (why) root.child(div().w_full().px(16).py(4).text_size(12).text_color(t.blocked).child(why));
    // the scrolled box is as wide as the tab, and what is in it a line's length
    const sheet = (id, inside) => v_flex().id(id).flex_1().min_h(0).w_full().overflow_y_scrollbar().children(inside);
    const say = (words) => root.child(div().w_full().p(16).text_size(this.big(13)).text_color(t.dim).child(words));
    if (!this.data) return this.error ? root : say("Loading…");
    if (this.cardRow.draw(root)?.cur === "end") return root;
    if (this.topics.open) {
      const list = { kids: [], child(x) { this.kids.push(x); return this; } };
      if (this.topics.open.startsWith(lib.JOBS)) this.jobs.one(list, this.topics.open.slice(lib.JOBS.length));
      else this.topics.one(list, this.topics.open, false);
      root.child(sheet("rows", list.kids.map((x) => h_flex().w_full().child(v_flex().w_full().min_w(0).max_w(WIDE).pl(8).child(x)))).track_scroll(this.topics.scroll).gap(2).pb(12));
      return this.planFoot(root, this.inPlace);
    }
    if (!this.pick) return say(this.linked ? "" : "Press a question, plan, topic or task in the list to read it here.");
    const card = v_flex().id("card").w_full().max_w(WIDE).gap(8).px(16).py(12);
    if (!c) return root.child(sheet("rows", [this.goneCard(card)]).track_scroll(this.sheet));
    const foot = v_flex().w_full().max_w(WIDE).gap(8).px(16).py(8), under = v_flex().id("foot").flex_none().w_full().border_t(1).border_color(t.border).bg(t.surface);
    // so many answers that they would take the page: they scroll too. Not always, as a box that scrolls takes all the height it may have
    if (c.answers.reduce((n, a) => n + a.label.length + 6, 0) > 700) under.h("50%").overflow_y_scrollbar();
    root.child(sheet("rows", [this.fillCard(card, c, foot)]).track_scroll(this.sheet)).child(under.child(foot));
    return this.planFoot(root, c);
  }

  /** A plan's own button, below everything and as wide as its text. */
  planFoot(root, c) {
    const bar = c && this.planBar(c);
    return bar ? root.child(v_flex().flex_none().w_full().bg(theme().surface).child(v_flex().w_full().max_w(WIDE).child(bar))) : root;
  }
}
