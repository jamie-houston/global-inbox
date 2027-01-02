// The Mail word of "Needs me": the emails that need a decision, as lines and one card.
// The dashboard server on Hermes has the list and does every action; `task-session` keeps what is snoozed. This only draws and asks.
// Everything here starts from the user's own click or Enter. Mail text is untrusted: it is drawn as plain text and never run.
// Mail stays in memory: never in shared state, localStorage or a file.
import { div } from "gpui-kit";
import { ScrollHandle, v_flex, h_flex, InputState, Input } from "gpui-base";
import { exec, theme } from "herdr";
import { COLS, SNOOZES, openable, saidOn } from "./lib.js";
import * as lib from "./mail-lib.js";
import { said as readable } from "./talks.js";
import { TODOIST } from "./link-todoist.js";

const AWAY = "Hermes can't be reached, so nothing was sent. Your words are kept.";
const DRAWN = 50; // lines at most: Herdr gives up on a draw of about 100
const PAGES = { rules: ["What Hermes has learned", "Made when you press “Always”. Without the rule, such mail comes to you again.", "No rules."],
  leave: ["Senders to leave", "Hermes archives their mail already. Open one in Gmail, unsubscribe there, then press Done.", "No senders left."] };
const BUCKETS = { archive: "Archive", delete: "Delete", flag: "Make a task", keep: "Keep" };
export { TODOIST };
const say = (e) => String(e?.message ?? e);
const bare = (id) => id.replace(/^dated:/, ""); // the email itself, on whichever list it stands

export class Mail {
  constructor(view) {
    this.view = view;
    this.scroll = ScrollHandle.new(); // the list's place, kept while a card takes it (narrow)
    this.data = null;
    this.at = null;
    this.fresh = false; // the last fetch worked
    this.error = null;
    this.seq = 0;
    this.gen = 0; // bumped by every decision and snooze: a list fetched before it is thrown away
    this.tried = 0;
    this.jobs = []; // decisions waiting to go, one at a time
    this.sending = false;
    this.checking = false;
    this.gone = new Set(); // ids decided here that the list still holds
    this.errors = new Map(); // id -> why it came back
    this.later = [];
    this.past = [];
    this.open = new Set(); // batches showing their lines
    this.unsubbing = new Set();
    this.asking = null; // the "Always…?" line
    this.note = null; // { text, tasks }
    this.talked = new Set(); // ids taken to the main session
    this.talks = {}; // { id: what was asked on that email and the replies }
    this.talking = false;
    this.picker = null; // { labels, ids, on, error, busy }: the open Label list
    this.pick = null; // an email's id: its card shows
    this.words = new Map(); // id -> what was half typed on that card
    this.snoozed = {}; // id -> until, ms
    this.snoozing = false; // the snooze choices are showing
    this.hiding = false;
    this.hiddenError = null;
    this.archivedToday = null;
    this.page = null; // "rules" or "leave", over the list: { name, list, error, sure }
    this.built = null; // the cards, only while drawing
    this.box = null; // the words box and the rule's box: made when data arrives, never while drawing
  }

  /** A made-up state for `herdr-app check`. */
  apply(s) {
    const { errors, open, talked, words, ...rest } = s;
    Object.assign(this, rest);
    this.errors = new Map(Object.entries(errors ?? {}));
    this.open = new Set(open ?? []);
    this.talked = new Set(talked ?? []);
    this.makeBoxes();
    if (words) this.box.set_value(words);
    if (this.asking?.mode === "subject") this.subject.set_value(lib.defaultSubject(this.asking.item.title));
  }

  makeBoxes() {
    if (this.box) return;
    this.box = InputState.new({ placeholder: "A question, or what to do instead" });
    this.box.on("submit", (_e, cx) => this.sendWords(cx));
    this.subject = InputState.new({ placeholder: "Subject contains" });
    this.subject.on("change", (_e, cx) => cx.notify());
  }

  // --- reading ---------------------------------------------------------------------------------------------------------

  request(cx, path, options, ms) { // `base` is read with each list; a click goes out at once
    const send = () => this.view.server(cx, this.base + path, options, ms);
    return this.base ? send() : this.view.address("dashboard").then((base) => { this.base = base; return send(); });
  }

  post(cx, path, body) { // a batch is one Gmail call per email
    return this.request(cx, path, { method: "POST",
      headers: { "Content-Type": "application/json", "X-Dash": "1" }, body: JSON.stringify(body) }, 180000);
  }

  tick(cx) { if (Date.now() - this.tried >= 55000) this.refresh(cx); }

  refresh(cx) {
    if (this.sending) return; // it runs again when the queue empties
    const seq = ++this.seq, gen = this.gen;
    this.tried = Date.now();
    cx.spawn(async (cx) => {
      if (await this.view.lookAlone()) return; // no server, so no mail
      const [list, aside] = await Promise.allSettled([this.list(cx), this.aside()]);
      if (seq !== this.seq || gen !== this.gen) return;
      this.takeAside(aside);
      this.error = list.status === "rejected" ? say(list.reason) : null;
      this.fresh = !this.error;
      if (this.fresh) {
        this.data = list.value;
        this.at = Date.now();
        this.gone.clear();
        this.makeBoxes();
      }
      cx.notify();
    });
  }

  async list(cx) {
    this.base = await this.view.address("dashboard");
    const { r, j } = await this.request(cx, "/api/review?kind=email", undefined, 20000);
    if (!j.groups) throw new Error(j.error || `HTTP ${r.status}`);
    return j;
  }

  /** What this Mac knows beside the list: the snoozed emails and today's archived count. */
  async aside() { return JSON.parse(await this.run(["mail"], 20000)); }

  takeAside(got) {
    this.hiddenError = got.status === "rejected" ? say(got.reason) : null;
    if (got.status === "fulfilled") { this.snoozed = got.value.snoozed; this.archivedToday = got.value.archived_today; this.talks = got.value.talks ?? {}; }
    if (got.value?.unsent === 0 && this.note?.text.includes("this Mac only")) this.note = null; // sent since
  }

  async run(args, timeout) {
    const r = await this.view.session(args, timeout);
    if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim().replace(/^task-session: /, "") || `task-session ${args[0]} exited ${r.code}`);
    return r.stdout;
  }

  // --- what shows ------------------------------------------------------------------------------------------------------

  every() {
    if (this.built) return this.built;
    return this.data ? lib.build(lib.flatten(this.data).filter((i) => !this.gone.has(i.id))) : [];
  }

  /** Group the list once for a whole draw: Herdr stops a draw that takes too long, and 150 emails grouped six times did. */
  drawing(draw) {
    this.built = this.every();
    try { return draw(); } finally { this.built = null; }
  }

  /** A card is hidden while every email on it is: a new one from the same thread brings it back. */
  asleep(card) { return card.items.every((i) => this.snoozed[i.id] > Date.now()); }

  cards() { return this.every().filter((c) => !this.asleep(c)); }

  hidden() { return this.every().filter((c) => this.asleep(c)); }

  sections() { return lib.sections(this.cards(), this.later, new Set(this.errors.keys())); }

  /** The cards that have a line of their own now, in the order they are drawn. */
  lines() {
    return this.sections().flatMap((s) => [...s.batches.flatMap((b) => (this.open.has(b.key) ? b.cards : [])), ...s.cards]);
  }

  picked() { return this.pick && this.cards().find((c) => c.items.some((i) => i.id === this.pick)); }

  get label() { return this.data ? `Mail ${this.cards().length}${this.fresh ? "" : "?"}` : this.error ? "Mail ?" : "Mail"; }

  // --- picking a line --------------------------------------------------------------------------------------------------

  show(id) {
    if (this.pick) this.words.set(this.pick, this.box.value());
    this.pick = id;
    this.picker = null;
    this.snoozing = false;
    const card = this.picked();
    this.box.set_value((card ? card.items.map((i) => this.words.get(i.id)).find(Boolean) : "") ?? "");
  }

  /** The line to show once these emails are off the list: the next one, else the one before. */
  after(items) {
    const ids = new Set(items.map((i) => i.id));
    const all = this.lines(), at = all.findIndex((c) => c.items.some((i) => ids.has(i.id)));
    return at < 0 ? null : (all[at + 1] ?? all[at - 1])?.items[0].id ?? null;
  }

  // --- decisions, one at a time and in order -----------------------------------------------------------------------------

  push(job, cx) {
    this.gen += 1;
    this.jobs.push(job);
    if (this.sending) return;
    this.sending = true;
    cx.spawn(async (cx) => {
      while (this.jobs.length) {
        await this.jobs.shift()(cx);
        cx.notify();
      }
      this.sending = false;
      this.refresh(cx);
    });
  }

  tell(text, tasks = []) { this.note = { text, tasks }; }

  /** Post one thing; "" when it worked, else why not. */
  async tryPost(cx, path, body) {
    try {
      const { r, j } = await this.post(cx, path, body);
      return r.ok ? "" : j.error || `HTTP ${r.status}`;
    } catch (e) {
      return say(e);
    }
  }

  /** Post an action on these emails: which ids did not go through and why, and the tasks an undo left. */
  async act(cx, ids, action) {
    try {
      const { r, j } = await this.post(cx, "/api/review", { kind: "email", ids, action });
      if (j.failed) return { failed: ids.filter((id) => j.failed.includes(id)), msg: j.errors.join("; "), tasks: j.tasks ?? [] };
      return { failed: ids, msg: j.error || `HTTP ${r.status}`, tasks: [] };
    } catch (e) {
      return { failed: ids, msg: say(e), tasks: [] };
    }
  }

  decide(items, action, batch, cx) {
    const h = { items, action, batch };
    const [top] = items;
    const override = !batch && lib.overrides(top, action);
    const holdsPick = items.some((i) => i.id === this.pick);
    const next = batch ? null : this.after(items);
    this.past.push(h);
    this.note = null;
    this.asking = override && top.rec !== "made" ? { h, action, item: top, mode: "", titles: null, error: null } : null;
    for (const { id } of items) { this.gone.add(id); this.errors.delete(id); }
    if (holdsPick) this.show(next);
    this.push((cx) => this.sendDecision(h, cx), cx);
    // logged right behind the decision: ignoring the question means "just this one"
    if (override) this.push((cx) => this.sendCorrection(h, cx), cx);
    cx.notify();
  }

  async sendDecision(h, cx) {
    const { failed, msg } = await this.act(cx, h.items.map((i) => i.id), h.action);
    if (!failed.length) return;
    h.failed = failed.length === h.items.length;
    if (h.undone) return;
    if (this.asking?.h === h && h.failed) this.asking = null;
    if (h.failed) this.past = this.past.filter((x) => x !== h);
    else h.items = h.items.filter((i) => !failed.includes(i.id));
    if (msg.startsWith("no open")) return this.tell("Already dealt with elsewhere, so it was dropped.");
    for (const id of failed) { this.gone.delete(id); this.errors.set(id, msg); }
    this.tell(`${failed.length} did not go through: ${msg}`);
  }

  async sendCorrection(h, cx) {
    if (h.failed) return;
    const msg = await this.tryPost(cx, "/api/review", { kind: "email", ids: h.items.map((i) => i.id), action: "correct" });
    if (msg && !h.undone) this.tell(`The correction was not logged: ${msg}`);
  }

  undo(cx) {
    const h = this.past.pop();
    if (!h) return;
    h.undone = true;
    this.asking = null;
    this.note = h.rule ? { text: "The rule stays. Remove it under What Hermes has learned.", tasks: [] } : null;
    this.data = lib.restore(this.data, h.items);
    for (const i of h.items) this.gone.delete(i.id);
    if (!h.batch) this.show(h.items[0].id);
    this.push(async (cx) => {
      const { failed, msg, tasks } = await this.act(cx, h.items.map((i) => i.id), "undo");
      if (failed.length && !h.failed) {
        for (const id of failed) this.gone.add(id);
        this.tell(`Undo failed: ${msg}`);
      }
      if (tasks.length) this.tell("The task was not deleted.", tasks);
    }, cx);
    cx.notify();
  }

  /** "Check now": the mail run that otherwise comes by itself. */
  checkNow(cx) {
    if (this.checking) return;
    this.checking = true;
    this.note = null;
    this.push(async (cx) => {
      try {
        const { r, j } = await this.post(cx, "/api/triage-now", {});
        if (!j.ok) throw new Error(j.error || `HTTP ${r.status}`);
      } catch (e) {
        this.tell(`The check did not finish: ${say(e).slice(0, 300)}`);
      }
      this.checking = false;
    }, cx);
    cx.notify();
  }

  unsubscribe(id, cx) {
    if (this.unsubbing.has(id)) return;
    this.unsubbing.add(id);
    this.note = null;
    this.push(async (cx) => {
      let msg = "";
      try {
        const { r, j } = await this.post(cx, "/api/review", { kind: "email", id, action: "unsub" });
        msg = j.error || (j.errors ?? []).join("; ") || (r.ok ? "" : `HTTP ${r.status}`);
      } catch (e) {
        msg = say(e);
      }
      this.unsubbing.delete(id);
      if (msg) return this.tell(msg);
      const who = lib.flatten(this.data).find((i) => i.id === id)?.addr;
      for (const i of this.data.groups.flatMap((g) => g.items)) if (i.id === id || (who && i.addr === who)) i.unsub = { ...i.unsub, done: true };
    }, cx);
    cx.notify();
  }

  // --- words, snooze, labels ---------------------------------------------------------------------------------------------

  /** Send feedback, and Enter: `task-session` takes the email and the words to the main session. Never a yes; the card stays. */
  sendWords(cx) {
    const card = this.picked();
    if (!card || this.talking) return;
    const text = this.box.value().trim(), pick = this.pick;
    if (!this.fresh || !text) {
      this.tell(this.fresh ? "Type something first." : AWAY);
      return cx.notify();
    }
    const ids = card.items.map((i) => i.id);
    this.talking = true;
    this.note = null;
    cx.spawn(async (cx) => {
      try {
        await this.run(["discuss", ...ids, `--comment=${text}`], 240000); // one argument: words can't become an option
        const said = { who: "you", text, at: Date.now() / 1000 };
        for (const id of ids) { this.talked.add(id); this.talks[bare(id)] = [...(this.talks[bare(id)] ?? []), said]; if (this.words.get(id)?.trim() === text) this.words.delete(id); }
        if (this.pick === pick && this.box.value().trim() === text) this.box.set_value("");
      } catch (e) {
        this.tell(`Not sent: ${say(e).slice(0, 300)}`);
      }
      this.talking = false;
      cx.notify();
    });
    cx.notify();
  }

  /** Hide these emails for `when`, or show them again (no `when`). Kept on this Mac, where every other snooze is. */
  snooze(items, when, cx) {
    if (this.hiding) return;
    const holdsPick = items.some((i) => i.id === this.pick), next = this.after(items);
    this.hiding = true;
    this.note = null;
    cx.spawn(async (cx) => {
      const item = `e:${items.map((i) => i.id).join(",")}`;
      try {
        const said = await this.run(when ? ["snooze", item, when] : ["unsnooze", item], 20000);
        if (said.includes("this Mac only")) this.tell(said.trim()); // Hermes didn't take it
        this.gen += 1;
        if (when && holdsPick && items.some((i) => i.id === this.pick)) this.show(next);
        this.takeAside((await Promise.allSettled([this.aside()]))[0]);
        if (!this.sending) this.refresh(cx);
      } catch (e) {
        this.tell(`${when ? "Not put off" : "Still put off"}: ${say(e).slice(0, 300)}`);
      }
      this.hiding = false;
      cx.notify();
    });
    cx.notify();
  }

  /** Labels are not a decision: the card stays. The list is looked up when the button is pressed. */
  pickLabel(ids, cx) {
    if (this.picker) { this.picker = null; return cx.notify(); }
    const p = this.picker = { ids, labels: null, on: [], error: null, busy: true };
    cx.spawn(async (cx) => {
      try {
        const { j } = await this.request(cx, `/api/labels?ids=${encodeURIComponent(ids.join(","))}`, undefined, 30000);
        if (!j.labels) throw new Error(j.error || "no answer");
        p.labels = j.labels;
        p.on = j.on;
      } catch (e) {
        p.error = say(e);
      }
      p.busy = false;
      cx.notify();
    });
    cx.notify();
  }

  setLabel(label, cx) {
    const p = this.picker;
    if (p.busy) return;
    p.busy = true;
    const on = !p.on.includes(label);
    this.note = null;
    this.push(async (cx) => {
      const msg = await this.tryPost(cx, "/api/labels", { ids: p.ids, label, on });
      p.busy = false;
      if (msg) return this.tell(`The label was not changed: ${msg}`);
      for (const i of this.data.groups.flatMap((g) => g.items)) {
        if (p.ids.includes(i.id)) i.labels = on ? [...new Set([...(i.labels ?? []), label])] : (i.labels ?? []).filter((x) => x !== label);
      }
      if (this.picker === p) this.picker = null;
    }, cx);
    cx.notify();
  }

  // --- "Always…?" --------------------------------------------------------------------------------------------------------

  /** "Always for …" was clicked: only now is the sender looked up. */
  choose(mode, cx) {
    const a = this.asking;
    a.mode = mode;
    if (mode === "subject") this.subject.set_value(lib.defaultSubject(a.item.title));
    if (!a.titles) {
      a.error = null;
      cx.spawn(async (cx) => {
        try {
          const { j } = await this.request(cx, `/api/rules?id=${encodeURIComponent(a.item.id)}`, undefined, 20000);
          if (!j.titles) throw new Error(j.error || "no answer");
          a.titles = j.titles;
        } catch (e) {
          a.error = say(e);
        }
        cx.notify();
      });
    }
    cx.notify();
  }

  saveRule(cx) {
    const a = this.asking;
    const subject = a.mode === "subject" ? this.subject.value().trim() : null;
    this.asking = null;
    this.note = null;
    a.h.rule = true;
    this.push(async (cx) => {
      const msg = await this.tryPost(cx, "/api/rules", { id: a.item.id, action: a.action, subject });
      if (msg) { a.h.rule = false; this.tell(`The rule was not saved: ${msg}`); }
      else if (!a.h.undone) this.tell("Rule saved.");
    }, cx);
    cx.notify();
  }

  openUrl(url, cx) { if (url) cx.spawn(async () => { if (!/^file:/i.test(url) || await this.isItself(url)) await exec("open", [url]); }); }

  /** A file may be a link on this Mac to another one: what it really is must be one that may be opened too. */
  async isItself(url) {
    const { code, stdout } = await exec("realpath", [decodeURIComponent(new URL(url).pathname)]);
    const real = stdout.replace(/\n$/, "");
    return code === 0 && !!real && !!openable(`file://${real.split("/").map(encodeURIComponent).join("/")}`);
  }

  // --- drawing -----------------------------------------------------------------------------------------------------------

  /** The view's button, which can be off (no click, dim) while Hermes can't be reached. */
  button(id, label, on, onClick, strong) {
    if (on) return this.view.button(id, label, onClick, strong);
    const t = theme();
    return div().id(id).px(10).py(3).rounded(6).border(1).border_color(t.border).text_size(12).text_color(t.dim).child(label);
  }

  link(id, text, url) {
    if (!url) return div().id(id).child(text);
    return div().id(id).cursor_pointer().hover((s) => s.text_color(theme().accent)).child(text).on_click((_e, cx) => this.openUrl(url, cx));
  }

  small(text, color) { return div().w_full().min_w(0).text_size(12).text_color(color ?? theme().muted).child(text); }

  /** Under the lines of "Needs you": mail has its own word and is not counted there. */
  needsLine() {
    const n = this.cards().length;
    if (!n && !this.error) return null;
    return div().id("in-mail").px(10).py(8).text_size(12.5).text_color(theme().muted).cursor_pointer().hover((s) => s.text_color(theme().accent))
      .child(this.data ? `And ${n} in Mail${this.fresh ? "" : " when it was last read"}` : "Mail couldn't be read")
      .on_click((_e, cx) => this.view.choose("mail", cx));
  }

  draw(root) {
    const t = theme();
    if (!this.data) {
      if (!this.error) return root.child(div().p(14).text_color(t.dim).child("Loading…"));
      return root.child(v_flex().gap(8).p(14).child(div().text_color(t.blocked).font_semibold().child("Couldn't load your mail"))
        .child(this.small(this.error.slice(0, 300)))
        .child(h_flex().child(this.button("retry", "Retry", true, (cx) => this.refresh(cx), true))));
    }
    root.child(h_flex().flex_wrap().gap(8).items_center().px(10).py(5).border_b(1).border_color(t.border)
      .child(div().flex_1().text_size(12).text_color(t.muted).child(`${this.cards().length} left`))
      .child(this.button("check", this.checking ? "Checking…" : "Check now", this.fresh && !this.checking && !this.sending, (cx) => this.checkNow(cx)))
      .child(this.button("undo", "Undo", this.fresh && this.past.length > 0, (cx) => this.undo(cx))));
    const warn = (id, text) => root.child(div().id(id).px(10).py(4).text_size(12).text_color(t.blocked).child(text));
    if (this.error) warn("offline", `Can't reach Hermes. This list is ${lib.age(Date.now() - this.at)} old, and nothing can be decided until it answers. (${this.error.slice(0, 200)})`);
    if (this.hiddenError) warn("hidden-error", `Can't read what you put off, so this may be out of date. (${this.hiddenError.slice(0, 200)})`);
    if (this.page) return root.child(this.view.backBar("‹ Mail", (cx) => { this.page = null; cx.notify(); })).child(this.overList());
    if (!this.view.narrow) return root.child(h_flex().flex_1().min_h(0).child(this.table()).child(this.card()));
    if (!this.picked()) return root.child(h_flex().flex_1().min_h(0).child(this.table()));
    root.child(this.view.backBar("‹ Back", (cx) => { this.show(null); cx.notify(); }))
      .child(h_flex().flex_1().min_h(0).child(this.card()));
    return this.note || this.asking ? root.child(this.foot()) : root; // what a decision said stays in sight
  }

  table() {
    const t = theme(), v = this.view;
    const head = h_flex().items_center().px(10).py(4).border_b(1).border_color(t.border)
      .child(div().w(COLS.mark).flex_none()).child(v.cell(COLS.who, "From", t.dim))
      .child(div().flex_1().min_w(0).text_size(12).text_color(t.dim).child("What"))
      .child(v.cell(COLS.project, "Kind", t.dim)).child(v.cell(COLS.what, "Hermes suggests", t.dim)).child(v.cell(COLS.when, "Sent", t.dim));
    const list = v_flex().id("mail-rows").flex_1().min_h(0).overflow_y_scrollbar().track_scroll(this.scroll);
    const sections = this.sections();
    if (!sections.length) list.child(div().p(14).text_size(13).text_color(t.dim).child("No mail to decide."));
    let left = DRAWN;
    const rows = (cards, inside) => {
      for (const c of cards.slice(0, left)) list.child(this.row(c, inside));
      left = Math.max(0, left - cards.length);
    };
    for (const s of sections) {
      if (!left) break;
      const n = s.cards.length + s.batches.reduce((k, b) => k + b.cards.length, 0);
      list.child(div().px(10).pt(8).pb(2).text_size(11.5).font_semibold().text_color(s.level === "now" ? t.blocked : t.dim).child(`${s.name} · ${n}`));
      for (const b of s.batches) {
        list.child(this.batch(b));
        if (this.open.has(b.key)) rows(b.cards, true);
      }
      rows(s.cards);
    }
    const below = this.lines().length - DRAWN;
    if (below > 0) list.child(div().px(10).py(8).text_size(12).text_color(t.dim).child(`And ${below} more, shown as you deal with these.`));
    const hidden = this.hidden();
    if (hidden.length) {
      list.child(h_flex().gap(8).items_center().px(10).py(8).child(div().text_size(12).text_color(t.dim).child(`${hidden.length} put off.`))
        .child(this.button("show-hidden", "Bring it back", !this.hiding, (cx) => this.snooze(hidden.flatMap((c) => c.items), null, cx))));
    }
    const n = this.archivedToday;
    if (n) list.child(div().px(10).py(8).text_size(12).text_color(t.dim).child(`Hermes archived ${n} ${n === 1 ? "email" : "emails"} today by itself.`));
    list.child(h_flex().flex_wrap().gap(8).px(10).py(8)
      .children(Object.entries(PAGES).map(([key, [name]]) => this.button(`page-${key}`, name, true, (cx) => this.openPage(key, cx)))));
    const box = v_flex().flex_1().min_w(0).size_full();
    if (!v.narrow) box.child(head);
    box.child(list);
    return this.note || this.asking ? box.child(this.foot()) : box; // below the lines, so nothing that appears moves one
  }

  // --- the learned rules and the senders to leave ----------------------------------------------------------------------

  openPage(name, cx) {
    this.page = { name, list: null, error: null, sure: null };
    this.note = null;
    this.readPage(cx);
    cx.notify();
  }

  readPage(cx) {
    const p = this.page;
    cx.spawn(async (cx) => {
      try {
        const { j } = await this.request(cx, p.name === "rules" ? "/api/rules" : "/api/review?kind=unsub", undefined, 20000);
        const list = p.name === "rules" ? j.rules : j.groups?.flatMap((g) => g.items);
        if (!list) throw new Error(j.error || "no answer");
        Object.assign(p, { list, error: null });
      } catch (e) {
        p.error = say(e);
      }
      cx.notify();
    });
  }

  /** Remove asks once more: the button says so, and the second click does it. */
  forget(rule, cx) {
    const p = this.page;
    if (p.sure !== rule.id) { p.sure = rule.id; return cx.notify(); }
    p.sure = null;
    this.push(async (cx) => {
      let msg = "";
      try {
        const { r, j } = await this.request(cx, `/api/rules/${rule.id}`, { method: "DELETE", headers: { "X-Dash": "1" } }, 20000);
        msg = r.ok ? "" : j.error || `HTTP ${r.status}`;
      } catch (e) {
        msg = say(e);
      }
      if (!msg) p.list = p.list.filter((x) => x.id !== rule.id);
      this.tell(msg ? `The rule was not removed: ${msg}` : "Rule removed.");
    }, cx);
    cx.notify();
  }

  leave(sender, action, cx) {
    const p = this.page;
    p.list = p.list.filter((x) => x.id !== sender.id);
    this.push(async (cx) => {
      const msg = await this.tryPost(cx, "/api/review", { kind: "unsub", id: sender.id, action });
      if (msg) p.list = [sender, ...p.list];
      this.tell(msg ? `Not saved: ${msg}` : `${sender.title}: ${action === "done" ? "done" : "skipped"}.`);
    }, cx);
    cx.notify();
  }

  overList() {
    const t = theme(), p = this.page, [name, words, none] = PAGES[p.name];
    const list = v_flex().id("mail-page").flex_1().min_h(0).overflow_y_scrollbar().gap(8).p(12)
      .child(div().w_full().min_w(0).text_size(15).font_semibold().child(name)).child(this.small(words, t.dim));
    const box = v_flex().flex_1().min_w(0).min_h(0).child(list);
    if (this.note) box.child(this.foot());
    if (p.error) list.child(this.small(`Couldn't load it: ${p.error}`, t.blocked));
    if (!p.list) { if (!p.error) list.child(this.small("Looking…", t.dim)); return box; }
    if (!p.list.length) list.child(this.small(none, t.dim));
    for (const x of p.list.slice(0, DRAWN / 2)) {
      const entry = v_flex().w_full().min_w(0).gap(3).pb(8).border_b(1).border_color(t.border);
      if (p.name === "rules") {
        entry.child(this.small([BUCKETS[x.bucket] ?? x.bucket, x.addr, x.subject_contains && `subject contains “${x.subject_contains}”`].filter(Boolean).join(" · "), t.foreground))
          .child(this.small([x.added?.slice(0, 10), x.example && `from “${x.example}”`].filter(Boolean).join(" · "), t.dim))
          .child(h_flex().child(this.button(`forget-${x.id}`, p.sure === x.id ? "Remove it?" : "Remove", this.fresh, (cx) => this.forget(x, cx))));
      } else {
        entry.child(this.link(`sender-${x.id}`, `${x.title} ↗`, lib.mailLink(x.link)))
          .child(this.small(x.id, t.dim))
          .child(h_flex().gap(6).child(this.button(`done-${x.id}`, "Done", this.fresh, (cx) => this.leave(x, "done", cx)))
            .child(this.button(`skip-${x.id}`, "Skip", this.fresh, (cx) => this.leave(x, "skip", cx))));
      }
      list.child(entry);
    }
    if (p.list.length > DRAWN / 2) list.child(this.small(`And ${p.list.length - DRAWN / 2} more, shown as you deal with these.`, t.dim));
    return box;
  }

  batch(b) {
    const t = theme(), id = b.key.replace(" ", "-");
    return h_flex().gap(8).px(10).py(4).items_center()
      .child(div().id(`batch-${id}`).flex_1().min_w(0).cursor_pointer().text_size(13).text_color(t.foreground).hover((s) => s.text_color(t.accent))
        .child(`${this.open.has(b.key) ? "▾" : "▸"} ${b.name} · ${b.items.length}`)
        .on_click((_e, cx) => { if (!this.open.delete(b.key)) this.open.add(b.key); cx.notify(); }))
      .child(this.button(`all-${id}`, b.label, this.fresh, (cx) => this.decide(b.items, b.action, true, cx), true));
  }

  row(c, inside) {
    const t = theme(), v = this.view;
    const [top] = c.items;
    const on = c.items.some((i) => i.id === this.pick), bad = c.items.some((i) => this.errors.has(i.id));
    const more = c.items.length > 1 && top.group !== "dated" ? ` (${c.items.length} emails)` : "";
    const press = (e, cx) => { if (!(e?.click_count > 1)) { this.show(top.id); cx.notify(); } };
    const line = h_flex().id(`mail-${top.id}`).items_center().px(10).pl(inside ? 26 : 10).py(5).cursor_pointer().bg(on ? t.selected : t.background)
      .hover((s) => s.bg(on ? t.selected : t.raised));
    if (v.narrow) { // mark, title and date; who and what is suggested go under the title
      return line.gap(6).child(v.mark(false, top.level !== "routine"))
        .child(v_flex().flex_1().min_w(0)
          .child(div().min_w(0).truncate().text_size(13).font_semibold().text_color(t.foreground).child(`${top.title}${more}`))
          .child(div().min_w(0).truncate().text_size(12).text_color(bad ? t.blocked : t.muted).child([top.sender || top.addr, bad ? "did not work" : lib.primaryLabel(c)].filter(Boolean).join(" · "))))
        .child(div().flex_none().text_size(12).text_color(t.dim).child(this.day(top)))
        .on_click(press);
    }
    return line
      .child(v.mark(false, top.level !== "routine")).child(v.cell(COLS.who, top.sender || top.addr || "", t.muted))
      .child(div().flex_1().min_w(0).truncate().text_size(13).font_semibold().text_color(t.foreground).child(`${top.title}${more}`))
      .child(v.cell(COLS.project, top.type || "", t.muted))
      .child(v.cell(COLS.what, bad ? "did not work" : lib.primaryLabel(c), bad ? t.blocked : t.muted))
      .child(v.cell(COLS.when, this.day(top), t.dim))
      .on_click(press);
  }

  day(i) { return i.sent ? new Date(i.sent).toLocaleDateString([], { month: "short", day: "numeric" }) : ""; }

  card() {
    const t = theme();
    const side = v_flex().id("mail-card").h_full().min_h(0).overflow_y_scrollbar().gap(8).p(12).border_color(t.border).bg(t.surface);
    if (this.view.narrow) side.flex_1().min_w(0);
    else side.w(400).flex_none().border_l(1);
    if (!this.pick) return side.child(this.small("Pick a line to see it here.", t.dim));
    const card = this.picked();
    if (!card) return side.child(this.small("That one is gone: it was dealt with or put off.", t.dim));
    const on = this.fresh, [top] = card.items, ids = card.items.map((i) => i.id);
    const dated = top.group === "dated", many = card.items.length > 1 && !dated;
    side.child(h_flex().gap(8).items_center().child(div().w(9).h(9).flex_none().rounded(2).bg(t.muted))
      .child(div().flex_1().min_w(0).text_size(12).text_color(t.muted).child([top.sender || top.addr, top.type, this.day(top)].filter(Boolean).join(" · "))));
    const error = ids.map((id) => this.errors.get(id)).find(Boolean);
    if (error) side.child(this.small(`That did not work: ${error}`, t.blocked));
    const big = (node) => side.child(node.w_full().min_w(0).text_size(15).font_semibold());
    if (many) {
      big(div().child(`${top.sender || top.addr} · ${card.items.length} emails`));
      side.child(v_flex().w_full().min_w(0).gap(2).text_size(12.5).children(card.items.map((i, n) => this.link(`title-${n}`, `• ${i.title}`, lib.mailLink(i.link)))));
    } else big(this.link("title", top.title, lib.mailLink(top.link)));
    const words = (part, text) => readable(this.view, `email-${part}-${top.id}`, text, { plain: true }); // selectable, and nothing in it to press
    if (top.summary) side.child(words("summary", many ? `Latest: ${top.summary}` : top.summary).text_size(13));
    if (dated) side.child(words("detail", top.detail).text_size(12).text_color(t.foreground));
    if (top.why) side.child(words("why", `Why: ${top.why}`).text_size(12).text_color(t.muted));
    const chips = lib.chips(card);
    if (ids.some((id) => this.talked.has(id))) chips.push("In the main session");
    if (chips.length) {
      side.child(h_flex().flex_wrap().gap(4).children(chips.map((c) =>
        div().px(6).rounded(9).border(1).border_color(t.border).text_size(11).text_color(t.muted).child(c))));
    }
    const first = lib.APPROVE[top.rec];
    const act = (action) => (cx) => this.decide(card.items, action, false, cx);
    side.child(h_flex().flex_wrap().gap(6).child(this.button("first", lib.primaryLabel(card), on, act(first), true))
      .children(dated ? [this.button("drop", "Drop the task, archive", on, act("drop"))]
        : lib.OTHER.filter(([a]) => a !== first).map(([a, label]) => this.button(`do-${a}`, label, on, act(a)))));
    const hint = lib.hint(card);
    if (hint) side.child(div().w_full().min_w(0).text_size(11.5).text_color(t.dim).child(hint));
    side.child(h_flex().gap(6).items_center().w_full()
      .child(div().flex_1().min_w(0).border(1).border_color(t.accent).rounded(6).px(8).py(2).child(Input.new(this.box)))
      .child(this.button("discuss", this.talking ? "Sending…" : "Send feedback", on && !this.talking, (cx) => this.sendWords(cx))));
    side.child(this.small("Not a yes. Your words go to the main session with the email; the email stays here.", t.dim));
    const said = this.talkOn(ids);
    if (said.length) this.view.cardEnd(side, { pick: `e:${top.id}`, standard: [], ...saidOn(said, Date.now()) });
    const row = [this.button("snooze", this.hiding ? "Putting off…" : "Put off", !this.hiding, (cx) => { this.snoozing = !this.snoozing; cx.notify(); })];
    const u = lib.unsub(card);
    if (u?.done) row.push(div().text_size(12).text_color(t.muted).child("Unsubscribed"));
    else if (u?.id) {
      const busy = this.unsubbing.has(u.id);
      row.push(this.button("unsub", busy ? "Unsubscribing…" : "Unsubscribe", on && !busy, (cx) => this.unsubscribe(u.id, cx)));
    } else if (u) row.push(this.button("unsub", u.label, on, (cx) => this.openUrl(u.url, cx)));
    row.push(this.button("label", "Label ▾", on, (cx) => this.pickLabel(ids, cx)));
    side.child(h_flex().flex_wrap().gap(6).items_center().children(row));
    if (this.snoozing) {
      side.child(h_flex().flex_wrap().gap(6).items_center().child(div().text_size(11.5).text_color(t.dim).child("Put off for"))
        .children(SNOOZES.map(([label, when]) => this.button(`z-${when}`, label, !this.hiding, (cx) => { this.snoozing = false; this.snooze(card.items, when, cx); })))
        .child(this.button("later", "Only to the end of the list", true, (cx) => {
          const next = this.after(card.items);
          this.snoozing = false;
          this.later = [...this.later.filter((id) => id !== top.id), top.id];
          this.show(next);
          cx.notify();
        })));
    }
    return this.picker ? side.child(this.labelList(card)) : side;
  }

  /** What was said of these emails, oldest first: words on a card of several are kept at each, and stand here once. */
  talkOn(ids) {
    const at = new Map(ids.flatMap((id) => this.talks[bare(id)] ?? []).map((m) => [`${m.at} ${m.who}`, m]));
    return [...at.values()].sort((a, b) => a.at - b.at);
  }

  labelList(card) {
    const t = theme(), p = this.picker;
    const box = v_flex().gap(6).p(8).rounded(6).border(1).border_color(t.border).text_size(12);
    if (p.error) return box.child(this.small(`Could not load your labels: ${p.error}`, t.blocked));
    if (!p.labels) return box.child(this.small("Looking…", t.dim));
    const many = card.items.length > 1 ? `Labels all ${card.items.length} emails. ` : "";
    return box.child(this.small(`${many}Your Gmail labels:`))
      .child(h_flex().id("labels").flex_wrap().gap(6).max_h(180).overflow_y_scroll()
        .children(p.labels.map((l, n) => this.button(`tag-${n}`, p.on.includes(l) ? `✓ ${l}` : l, this.fresh && !p.busy, (cx) => this.setLabel(l, cx)))));
  }

  question() {
    const t = theme(), a = this.asking, verb = lib.ALWAYS[a.action];
    if (!a.mode) {
      return h_flex().flex_wrap().gap(6).items_center().child(div().child(`${lib.PAST[a.action]}. ${verb}:`))
        .child(this.button("rule-sender", "this sender", this.fresh, (cx) => this.choose("sender", cx)))
        .child(this.button("rule-subject", "this subject…", this.fresh, (cx) => this.choose("subject", cx)));
    }
    const box = v_flex().gap(6).child(div().text_color(t.foreground).child(`${verb} ${a.mode === "sender" ? "mail from" : "these from"} ${a.item.addr}?`));
    if (a.mode === "subject") box.child(div().border(1).border_color(t.border).rounded(6).px(8).py(2).child(Input.new(this.subject)));
    const text = a.mode === "subject" ? this.subject.value() : "";
    if (a.error) box.child(this.small(`Could not look up this sender: ${a.error}`, t.blocked));
    else if (!a.titles) box.child(this.small("Looking…", t.dim));
    else {
      const hit = lib.matching(a.titles, a.mode, text);
      box.child(div().child(`Last 30 days: ${hit.length} of ${a.titles.length} reviewed from this sender match.`))
        .child(v_flex().id("preview").max_h(140).overflow_y_scroll().text_color(t.muted).children(hit.map((title) => div().child(`• ${title}`))))
        .child(this.small(`${a.mode === "sender" ? "Urgent mail and mail" : "Mail"} with a deadline still comes to you.`, t.dim));
    }
    const ok = this.fresh && !!a.titles && lib.ruleOk(a.mode, text, a.item.title);
    return box.child(h_flex().gap(6).child(this.button("rule-yes", "Yes, always", ok, (cx) => this.saveRule(cx), true))
      .child(this.button("rule-back", "Back", true, (cx) => { a.mode = ""; cx.notify(); })));
  }

  foot() {
    const t = theme();
    const box = v_flex().gap(6).px(10).py(8).border_t(1).border_color(t.border).text_size(12);
    if (this.note) {
      box.child(this.small(this.note.text));
      if (this.note.tasks.length) box.child(h_flex().flex_wrap().gap(6).children(this.note.tasks.map((id, n) =>
        this.button(`task-${n}`, "Open it", true, (cx) => this.openUrl(TODOIST + encodeURIComponent(id), cx)))));
    }
    return this.asking ? box.child(this.question()) : box;
  }
}
