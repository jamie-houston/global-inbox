// The email Review panel. It only draws; the dashboard server on Hermes does the work.
// Mail is kept in memory only: never put it in localStorage or shared state.
import { View, div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { exec, home, layout, props, run, shared, setShared, theme, window, readTextFile } from "herdr";
import * as lib from "./lib.js";

const COUNT = "email-review.count";
const find = (node, id) => (node?.id === id ? node
  : (node?.children ?? []).reduce((hit, c) => hit || find(c, id), null));
const activeTab = () => find(layout(), "tasks-panel")?.active;

export default class EmailReview extends View {
  init(_props, cx) {
    this.isHeader = !!props()?.header;
    this.data = null;
    this.at = null;
    this.fresh = false; // the last fetch worked
    this.error = null;
    this.seq = 0;
    this.gen = 0; // bumped by every decision: a list fetched before it is thrown away
    this.tried = 0;
    this.jobs = []; // decisions waiting to go, one at a time
    this.sending = false;
    this.checking = false;
    this.gone = new Set(); // ids decided here that the list still holds
    this.errors = new Map(); // id -> why it came back
    this.later = [];
    this.past = [];
    this.open = new Set(); // batches showing their cards
    this.unsubbing = new Set();
    this.asking = null; // the "Always…?" line
    this.note = null; // { text, tasks }
    this.talk = null; // the card with its comment box open
    this.talked = new Set(); // ids taken to the main session
    this.talking = false;
    this.picker = null; // { key, ids, labels, on, error, busy }: the open Label list
    if (!this.isHeader) {
      this.comment = InputState.new({ placeholder: "Comment or question (optional)" });
      this.comment.on("submit", (_e, cx) => this.sendDiscuss(cx));
      this.subject = InputState.new({ placeholder: "Subject contains" });
      this.subject.on("change", (_e, cx) => cx.notify());
    }
    cx.timer.every(5000, (cx) => {
      if (!window()?.visible) return;
      // the header counts while the Email tab is away, the list while it shows
      const active = activeTab();
      if (this.isHeader ? active === "email-tab" : active && active !== "email-tab") return;
      if (Date.now() - this.tried >= 55000) this.refresh(cx);
      else if (this.error) cx.notify(); // the list's age
    });
    this.refresh(cx);
  }

  /** The server's address, read once it is there; without it the panel says which setting is missing. */
  async address() {
    const found = lib.dashboard(await readTextFile(`${home()}/${lib.SETTINGS}`).catch(() => null));
    if (!found) throw new Error(lib.NO_SERVER);
    return (this.base = found);
  }

  // fetch has no timeout of its own, and one request that never answers would stop the queue.
  async request(cx, path, options, ms) {
    let timer;
    const late = new Promise((_, no) => { timer = cx.timer.after(ms, () => no(new Error("Hermes did not answer"))); });
    try {
      const r = await Promise.race([fetch((this.base ?? await this.address()) + path, options), late]);
      return { r, j: await Promise.race([r.json(), late]) };
    } finally {
      timer.cancel();
    }
  }

  post(cx, path, body) {
    // a batch is one Gmail call per email
    return this.request(cx, path, { method: "POST",
      headers: { "Content-Type": "application/json", "X-Dash": "1" }, body: JSON.stringify(body) }, 180000);
  }

  refresh(cx) {
    if (this.sending) return; // it runs again when the queue empties
    const seq = ++this.seq;
    const gen = this.gen;
    this.tried = Date.now();
    cx.spawn(async (cx) => {
      let data, error = null;
      try {
        const { r, j } = await this.request(cx, "/api/review?kind=email", undefined, 20000);
        if (!j.groups) throw new Error(j.error || `HTTP ${r.status}`);
        data = j;
      } catch (e) {
        error = String(e.message ?? e);
      }
      if (seq !== this.seq || gen !== this.gen) return;
      this.error = error;
      this.fresh = !error;
      if (data) {
        this.data = data;
        this.at = Date.now();
        this.gone.clear();
        this.count();
      }
      cx.notify();
    });
  }

  // "Check now": the cron's triage run, now. The queue refreshes the list when the run ends.
  checkNow(cx) {
    if (this.checking) return;
    this.checking = true;
    this.note = null;
    this.push(async (cx) => {
      try {
        const { r, j } = await this.post(cx, "/api/triage-now", {});
        if (!j.ok) throw new Error(j.error || `HTTP ${r.status}`);
      } catch (e) {
        this.say(`The check did not finish: ${String(e.message ?? e).slice(0, 300)}`);
      }
      this.checking = false;
    }, cx);
    cx.notify();
  }

  cards() {
    return this.data ? lib.build(lib.flatten(this.data).filter((i) => !this.gone.has(i.id))) : [];
  }

  count() {
    const n = this.cards().length;
    if (shared(COUNT) !== n) setShared(COUNT, n); // a number only
  }

  push(job, cx) {
    this.gen += 1;
    this.jobs.push(job);
    if (this.sending) return;
    this.sending = true;
    cx.spawn(async (cx) => {
      while (this.jobs.length) {
        await this.jobs.shift()(cx);
        this.count();
        cx.notify();
      }
      this.sending = false;
      this.refresh(cx);
    });
  }

  say(text, tasks = []) {
    this.note = { text, tasks };
  }

  decide(items, action, batch, cx) {
    const h = { items, action };
    const ids = items.map((i) => i.id);
    const [top] = items;
    const override = !batch && lib.overrides(top, action);
    this.past.push(h);
    this.note = null;
    this.asking = override && top.rec !== "made" ? { h, action, item: top, mode: "", titles: null, error: null } : null;
    for (const id of ids) { this.gone.add(id); this.errors.delete(id); }
    this.push((cx) => this.sendDecision(h, cx), cx);
    // logged right behind the decision: ignoring the question means "just this one"
    if (override) this.push((cx) => this.sendCorrection(h, cx), cx);
    this.count();
    cx.notify();
  }

  async sendDecision(h, cx) {
    const ids = h.items.map((i) => i.id);
    let failed = ids, msg = "";
    try {
      const { r, j } = await this.post(cx, "/api/review", { kind: "email", ids, action: h.action });
      if (j.failed) { failed = ids.filter((id) => j.failed.includes(id)); msg = j.errors.join("; "); }
      else msg = j.error || `HTTP ${r.status}`;
    } catch (e) {
      msg = String(e.message ?? e);
    }
    if (!failed.length) return;
    h.failed = failed.length === ids.length;
    if (h.undone) return;
    if (this.asking?.h === h && h.failed) this.asking = null;
    if (h.failed) this.past = this.past.filter((x) => x !== h);
    else h.items = h.items.filter((i) => !failed.includes(i.id));
    if (msg.startsWith("no open")) return this.say("Already dealt with elsewhere, so it was dropped.");
    for (const id of failed) { this.gone.delete(id); this.errors.set(id, msg); }
    this.say(`${failed.length} did not go through: ${msg}`);
  }

  async sendCorrection(h, cx) {
    if (h.failed) return;
    let msg = "";
    try {
      const { r, j } = await this.post(cx, "/api/review", { kind: "email", ids: h.items.map((i) => i.id), action: "correct" });
      if (!r.ok) msg = j.error || `HTTP ${r.status}`;
    } catch (e) {
      msg = String(e.message ?? e);
    }
    if (msg && !h.undone) this.say(`The correction was not logged: ${msg}`);
  }

  undo(cx) {
    const h = this.past.pop();
    if (!h) return;
    h.undone = true;
    this.asking = null;
    this.note = h.rule ? { text: "The rule stays. Remove it on the Review page (Rules ↗).", tasks: [] } : null;
    this.data = lib.restore(this.data, h.items);
    for (const i of h.items) this.gone.delete(i.id);
    this.push(async (cx) => {
      const ids = h.items.map((i) => i.id);
      let failed = ids, msg = "", tasks = [];
      try {
        const { r, j } = await this.post(cx, "/api/review", { kind: "email", ids, action: "undo" });
        if (j.failed) { failed = ids.filter((id) => j.failed.includes(id)); msg = j.errors.join("; "); tasks = j.tasks; }
        else msg = j.error || `HTTP ${r.status}`;
      } catch (e) {
        msg = String(e.message ?? e);
      }
      if (failed.length && !h.failed) {
        for (const id of failed) this.gone.add(id);
        this.say(`Undo failed: ${msg}`);
      }
      if (tasks.length) this.say("The task was not deleted.", tasks);
    }, cx);
    this.count();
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
        msg = String(e.message ?? e);
      }
      this.unsubbing.delete(id);
      if (msg) return this.say(msg);
      const all = lib.flatten(this.data);
      const who = all.find((i) => i.id === id)?.addr;
      for (const g of this.data.groups) {
        for (const i of g.items) if (i.id === id || (who && i.addr === who)) i.unsub = { ...i.unsub, done: true };
      }
    }, cx);
    cx.notify();
  }

  discuss(key, ids, cx) {
    this.picker = null;
    this.talk = this.talk?.key === key ? null : { key, ids };
    this.comment.set_value("");
    cx.notify();
  }

  // task-session types it into the main session and goes there. The card stays until decided.
  sendDiscuss(cx) {
    const t = this.talk;
    if (!t || this.talking) return;
    this.talking = true;
    this.note = null;
    const comment = this.comment.value().trim();
    cx.spawn(async (cx) => {
      let msg = "";
      try {
        const r = await exec(`${home()}/.local/bin/task-session`,
          ["discuss", ...t.ids, `--comment=${comment}`], { timeout: 240000 });
        if (r.code !== 0) msg = (r.stderr || r.stdout).trim().replace(/^task-session: /, "") || `exit ${r.code}`;
      } catch (e) {
        msg = String(e.message ?? e);
      }
      this.talking = false;
      if (msg) this.say(`Not sent: ${msg.slice(0, 300)}`);
      else {
        for (const id of t.ids) this.talked.add(id);
        if (this.talk === t) this.talk = null;
      }
      cx.notify();
    });
    cx.notify();
  }

  // Labels are not a decision: the card stays. The list is looked up when the button is pressed.
  pickLabel(key, ids, cx) {
    this.talk = null;
    if (this.picker?.key === key) {
      this.picker = null;
      return cx.notify();
    }
    const p = this.picker = { key, ids, labels: null, on: [], error: null, busy: true };
    cx.spawn(async (cx) => {
      try {
        const { j } = await this.request(cx, `/api/labels?ids=${encodeURIComponent(ids.join(","))}`, undefined, 30000);
        if (!j.labels) throw new Error(j.error || "no answer");
        p.labels = j.labels;
        p.on = j.on;
      } catch (e) {
        p.error = String(e.message ?? e);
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
      let msg = "";
      try {
        const { r, j } = await this.post(cx, "/api/labels", { ids: p.ids, label, on });
        if (!r.ok) msg = j.error || `HTTP ${r.status}`;
      } catch (e) {
        msg = String(e.message ?? e);
      }
      p.busy = false;
      if (msg) return this.say(`The label was not changed: ${msg}`);
      for (const g of this.data.groups) {
        for (const i of g.items) {
          if (!p.ids.includes(i.id)) continue;
          i.labels = on ? [...new Set([...(i.labels ?? []), label])] : (i.labels ?? []).filter((x) => x !== label);
        }
      }
      if (this.picker === p) this.picker = null;
    }, cx);
    cx.notify();
  }

  // "Always for …" was clicked: only now is the sender looked up.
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
          a.error = String(e.message ?? e);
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
      let msg = "";
      try {
        const { r, j } = await this.post(cx, "/api/rules", { id: a.item.id, action: a.action, subject });
        if (!r.ok) msg = j.error || `HTTP ${r.status}`;
      } catch (e) {
        msg = String(e.message ?? e);
      }
      if (msg) a.h.rule = false;
      if (msg) this.say(`The rule was not saved: ${msg}`);
      else if (!a.h.undone) this.say("Rule saved.");
    }, cx);
    cx.notify();
  }

  openUrl(url, cx) {
    if (url) cx.spawn(async () => { await exec("open", [url]); });
  }

  button(id, label, on, onClick, strong) {
    const t = theme();
    const b = div().id(id).px(9).py(2).rounded(6).border(1).border_color(strong ? t.accent : t.border)
      .text_size(12).child(label);
    if (!on) return b.text_color(t.dim);
    // a double-click must not decide whatever moves under the pointer
    return b.text_color(t.foreground).cursor_pointer().hover((s) => s.bg(t.raised))
      .on_click((e, cx) => { if (!(e?.click_count > 1)) onClick(cx); });
  }

  link(id, text, url) {
    const t = theme();
    return div().id(id).cursor_pointer().hover((s) => s.text_color(t.accent)).child(text)
      .on_click((_e, cx) => typeof url === "function"
        ? url().then((found) => this.openUrl(found, cx), (e) => { this.error = e.message; cx.notify(); })
        : this.openUrl(url, cx));
  }

  card(card, key) {
    const t = theme();
    const [top] = card.items;
    const dated = top.group === "dated";
    const many = card.items.length > 1 && !dated;
    const on = this.fresh;
    const when = top.sent ? new Date(top.sent).toLocaleDateString([], { month: "short", day: "numeric" }) : "";
    const who = top.sender || top.addr;
    const box = v_flex().id(`card-${key}`).gap(4).p(8).rounded(6).hover((s) => s.bg(t.surface))
      .child(div().text_size(12).text_color(t.dim).child([who, when].filter(Boolean).join(" · ")));
    const error = card.items.map((i) => this.errors.get(i.id)).find(Boolean);
    if (error) box.child(div().text_size(12).text_color(t.blocked).child(`That did not work: ${error}`));
    if (many) {
      box.child(div().text_color(t.foreground).child(`${who} · ${card.items.length}`))
        .child(v_flex().gap(2).text_size(12).children(card.items.map((i, n) =>
          this.link(`title-${key}-${n}`, `• ${i.title}`, lib.mailLink(i.link)))));
      if (top.summary) box.child(div().text_size(12).child(`Latest: ${top.summary}`));
    } else {
      box.child(this.link(`title-${key}`, top.title, lib.mailLink(top.link)).text_color(t.foreground));
      if (top.summary) box.child(div().text_size(12).child(top.summary));
      if (dated) box.child(div().text_size(12).child(top.detail));
    }
    if (top.why) box.child(div().text_size(12).text_color(t.muted).child(`Why: ${top.why}`));
    const chips = lib.chips(card);
    if (card.items.some((i) => this.talked.has(i.id))) chips.push("In the main session");
    if (chips.length) {
      box.child(h_flex().flex_wrap().gap(4).children(chips.map((c) =>
        div().px(6).rounded(9).border(1).border_color(t.border).text_size(11).text_color(t.muted).child(c))));
    }
    const ids = card.items.map((i) => i.id);
    const first = lib.APPROVE[top.rec];
    const act = (action) => (cx) => this.decide(card.items, action, false, cx);
    const actions = [
      this.button(`first-${key}`, lib.primaryLabel(card), on, act(first), true),
      ...(dated ? [this.button(`drop-${key}`, "Drop the task, archive", on, act("drop"))]
        : lib.OTHER.filter(([a]) => a !== first).map(([a, label]) => this.button(`${a}-${key}`, label, on, act(a)))),
      this.button(`later-${key}`, "Later", on, (cx) => {
        this.later = [...this.later.filter((id) => id !== top.id), top.id];
        cx.notify();
      }),
    ];
    const u = lib.unsub(card);
    if (u?.done) actions.push(div().text_size(12).text_color(t.muted).child("Unsubscribed"));
    else if (u?.id) {
      const busy = this.unsubbing.has(u.id);
      actions.push(this.button(`unsub-${key}`, busy ? "Unsubscribing…" : "Unsubscribe", on && !busy,
        (cx) => this.unsubscribe(u.id, cx)));
    } else if (u) actions.push(this.button(`unsub-${key}`, u.label, on, (cx) => this.openUrl(u.url, cx)));
    actions.push(this.button(`label-${key}`, "Label ▾", on, (cx) => this.pickLabel(key, ids, cx)),
      this.button(`discuss-${key}`, "Discuss", on, (cx) => this.discuss(key, ids, cx)));
    box.child(h_flex().flex_wrap().gap(6).pt(2).children(actions));
    const hint = lib.hint(card);
    if (hint) box.child(div().text_size(11).text_color(t.dim).child(hint));
    if (this.talk?.key === key) {
      box.child(h_flex().gap(6).items_center()
        .child(div().flex_1().min_w(0).border(1).border_color(t.input).rounded(6).px(6).child(Input.new(this.comment)))
        .child(this.button(`send-${key}`, this.talking ? "Sending…" : "Send", on && !this.talking,
          (cx) => this.sendDiscuss(cx), true)));
    }
    if (this.picker?.key === key) box.child(this.labelList(key, card));
    return box;
  }

  labelList(key, card) {
    const t = theme();
    const p = this.picker;
    const box = v_flex().gap(6).p(8).rounded(6).border(1).border_color(t.border).text_size(12);
    if (p.error) return box.child(div().text_color(t.blocked).child(`Could not load your labels: ${p.error}`));
    if (!p.labels) return box.child(div().text_color(t.dim).child("Looking…"));
    const many = card.items.length > 1 ? `Labels all ${card.items.length} emails. ` : "";
    return box.child(div().text_color(t.muted).child(`${many}Your Gmail labels:`))
      .child(h_flex().id(`labels-${key}`).flex_wrap().gap(6).max_h(180).overflow_y_scrollbar()
        .children(p.labels.map((l, n) => this.button(`tag-${n}`, p.on.includes(l) ? `✓ ${l}` : l,
          this.fresh && !p.busy, (cx) => this.setLabel(l, cx)))));
  }

  batch(b) {
    const t = theme();
    const id = b.key.replace(" ", "-");
    const shown = this.open.has(b.key);
    const box = v_flex().gap(2).child(h_flex().gap(8).px(8).py(4).items_center()
      .child(div().id(`batch-${id}`).flex_1().min_w(0).cursor_pointer().text_color(t.foreground)
        .child(`${shown ? "▾" : "▸"} ${b.name} · ${b.items.length}`)
        .on_click((_e, cx) => { if (!this.open.delete(b.key)) this.open.add(b.key); cx.notify(); }))
      .child(this.button(`all-${id}`, b.label, this.fresh, (cx) => this.decide(b.items, b.action, true, cx), true)));
    if (shown) box.child(v_flex().pl(10).gap(2).children(b.cards.map((c) => this.card(c, c.items[0].id))));
    return box;
  }

  question() {
    const t = theme();
    const a = this.asking;
    const verb = lib.ALWAYS[a.action];
    if (!a.mode) {
      return h_flex().flex_wrap().gap(6).items_center()
        .child(div().child(`${lib.PAST[a.action]}. ${verb}:`))
        .child(this.button("rule-sender", "this sender", this.fresh, (cx) => this.choose("sender", cx)))
        .child(this.button("rule-subject", "this subject…", this.fresh, (cx) => this.choose("subject", cx)));
    }
    const box = v_flex().gap(6)
      .child(div().text_color(t.foreground).child(`${verb} ${a.mode === "sender" ? "mail from" : "these from"} ${a.item.addr}?`));
    if (a.mode === "subject") {
      box.child(div().border(1).border_color(t.input).rounded(6).px(6).child(Input.new(this.subject)));
    }
    const text = a.mode === "subject" ? this.subject.value() : "";
    if (a.error) box.child(div().text_color(t.blocked).child(`Could not look up this sender: ${a.error}`));
    else if (!a.titles) box.child(div().text_color(t.dim).child("Looking…"));
    else {
      const hit = lib.matching(a.titles, a.mode, text);
      box.child(div().child(`Last 30 days: ${hit.length} of ${a.titles.length} reviewed from this sender match.`))
        .child(v_flex().id("preview").max_h(140).overflow_y_scrollbar().text_color(t.muted)
          .children(hit.map((title) => div().child(`• ${title}`))))
        .child(div().text_color(t.dim).child(`${a.mode === "sender" ? "Urgent mail and mail" : "Mail"} with a deadline still comes to you.`));
    }
    const ok = this.fresh && !!a.titles && lib.ruleOk(a.mode, text, a.item.title);
    return box.child(h_flex().gap(6)
      .child(this.button("rule-yes", "Yes, always", ok, (cx) => this.saveRule(cx), true))
      .child(this.button("rule-back", "Back", true, (cx) => { a.mode = ""; cx.notify(); })));
  }

  // Below the list, so that nothing that appears here moves a card.
  foot() {
    const t = theme();
    const box = v_flex().gap(6).p(8).border_t(1).border_color(t.border).text_size(12);
    if (this.note) {
      box.child(div().text_color(t.muted).child(this.note.text));
      if (this.note.tasks.length) {
        box.child(h_flex().flex_wrap().gap(6).children(this.note.tasks.map((id, n) =>
          this.button(`task-${n}`, "Open it", true,
            (cx) => this.openUrl(`https://app.todoist.com/app/task/${encodeURIComponent(id)}`, cx)))));
      }
    }
    if (this.asking) box.child(this.question());
    return box;
  }

  header() {
    const t = theme();
    const active = activeTab() ?? "tasks-tab";
    const n = shared(COUNT);
    const tabs = [["tasks-tab", "Tasks"], ["email-tab", n ? `Email (${n})` : "Email"]];
    // the Projects tab, between the two, if this layout has it
    if (find(layout(), "projects-tab")) tabs.splice(1, 0, ["projects-tab", "Projects"]);
    // the Questions tab, if this layout has it; its mod keeps the count
    if (find(layout(), "questions-tab")) {
      const q = shared("questions.count");
      tabs.push(["questions-tab", q ? `Questions (${q})` : "Questions"]);
    }
    return h_flex().id("email-tabs").w_full().h_full().px(8).gap(4).items_center().bg(t.chrome)
      .children(tabs.map(([id, label]) =>
        div().id(id).flex_1().h(24).flex().items_center().justify_center().rounded(6).text_size(12.5)
          .text_color(id === active ? t.foreground : t.muted).bg(id === active ? t.raised : t.chrome)
          .cursor_pointer().hover((s) => s.bg(t.raised)).child(label)
          .on_click(() => run("layout.select", { stack: "tasks-panel", child: id }))));
  }

  render() {
    if (this.isHeader) return this.header();
    const t = theme();
    const panel = v_flex().size_full().bg(t.background).text_size(13).text_color(t.foreground);
    if (!this.data) {
      const box = v_flex().gap(8).p(10);
      if (!this.error) return panel.child(box.child(div().text_color(t.dim).child("Loading…")));
      return panel.child(box.child(div().text_color(t.blocked).font_semibold().child("Couldn't load your mail"))
        .child(div().text_size(12).text_color(t.muted).child(this.error.slice(0, 300)))
        .child(h_flex().child(this.button("retry", "Retry", true, (cx) => this.refresh(cx), true))));
    }
    const cards = this.cards();
    const head = v_flex().gap(6).p(10).child(h_flex().gap(8).items_center()
      .child(div().flex_1().text_color(t.muted).child(`${cards.length} left`))
      .child(this.button("refresh", "Refresh", !this.sending, (cx) => this.refresh(cx)))
      .child(this.button("check", this.checking ? "Checking…" : "Check now", this.fresh && !this.checking && !this.sending, (cx) => this.checkNow(cx)))
      .child(this.button("undo", "Undo", this.fresh && this.past.length > 0, (cx) => this.undo(cx)))
      .child(this.link("rules", "Rules ↗", () => this.address().then(lib.page)).text_size(12).text_color(t.accent)));
    if (this.error) {
      head.child(div().id("offline").text_size(12).text_color(t.blocked)
        .child(`Can't reach Hermes. This list is ${lib.age(Date.now() - this.at)} old.`))
        .child(div().text_size(11).text_color(t.dim).child(this.error.slice(0, 200)));
    }
    const list = v_flex().id("list").flex_1().min_h(0).overflow_y_scrollbar().px(6).pb(10).gap(2);
    for (const s of lib.sections(cards, this.later, new Set(this.errors.keys()))) {
      list.child(div().px(8).pt(10).text_size(12).font_semibold()
        .text_color(s.level === "now" ? t.blocked : t.muted).child(s.name));
      for (const b of s.batches) list.child(this.batch(b));
      for (const c of s.cards) list.child(this.card(c, c.items[0].id));
    }
    if (!cards.length) list.child(div().px(8).pt(10).text_color(t.dim).child("All clear."));
    panel.child(head).child(list);
    return this.note || this.asking ? panel.child(this.foot()) : panel;
  }
}
