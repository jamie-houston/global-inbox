// A plan's card by its parts, as on the phone's page: each part OK, Change or Ask, the choices, and one button that
// sends it all. What is marked and typed is kept by card (`marks`, saved with the view). The rules and the words of the answer are lib-plan.js.
import { div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input, TextView } from "gpui-base";
import { theme } from "herdr";
import * as lib from "./lib.js";

export class Plans {
  constructor(view) {
    this.view = view;
    this.marks = {}; // line id -> {parts: {key: {mark, sig, words}}, picks: {question: option}}
    this.texts = new Map(); // the card's record id -> {} while it is read, then {text, form} or {error}
    this.forms = new Map(); // line id -> the parts last read for it
    this.boxes = new Map(); // line id + part -> {line, part, mark, input}. Made when a mark is pressed or a text arrives, never while drawing
    this.folds = new Set(); // opened parts
  }

  /** The text of the picked card, if it is a plan's and isn't here yet. */
  read(cx) {
    const c = this.picked();
    if (!cx || !c) return;
    if (this.texts.has(c.record)) return this.ready(c);
    this.load(c.record, cx);
  }

  /** The picked card, if it is a plan's. */
  picked() {
    const v = this.view;
    const c = v.pick && v.data ? lib.card(v.data, v.pick, null) : null;
    return c?.record ? c : null;
  }

  /** A plan's text, read once: for its card, or for a search. */
  load(record, cx) {
    if (this.texts.has(record)) return;
    this.texts.set(record, {});
    cx.spawn(async (cx) => {
      try {
        const r = await this.view.session(["plan", record, "--json"]);
        if (r.code !== 0) throw new Error((r.stderr || r.stdout).trim() || `task-session plan exited ${r.code}`);
        this.put(record, JSON.parse(r.stdout));
        const c = this.picked(); // it may have been opened while this was on its way
        if (c?.record === record) this.ready(c);
      } catch (e) {
        this.texts.set(record, { error: lib.plain(e?.message ?? e) });
      }
      this.view.lookSoon(cx);
      cx.notify();
    });
  }

  put(record, got) { this.texts.set(record, got.error ? { error: got.error } : { text: got.plan, form: lib.planForm(got) }); }

  /** The card has its text: remember its parts, and make the boxes of what was marked before. */
  ready(c) {
    const form = this.texts.get(c.record)?.form;
    if (!form) return;
    this.forms.set(c.pick, form);
    for (const part of form.parts) this.makeBox(c.pick, part);
  }

  again(c, cx) { this.texts.delete(c.record); this.read(cx); }

  makeBox(line, part) {
    const mark = lib.markOf(this.marks[line], part);
    if (mark !== "Change" && mark !== "Ask") return;
    const id = `${line}\n${part.key}`, had = this.boxes.get(id);
    if (had?.mark === mark) return;
    const words = had ? had.input.value() : this.marks[line].parts[part.key].words;
    const input = InputState.new({ placeholder: mark === "Ask" ? "What do you want to know?" : "What should be different?" });
    if (words) input.set_value(words);
    input.on("change", () => this.view.save());
    this.boxes.set(id, { line, part: part.key, mark, input });
  }

  /** The box of a line's part, by its number. */
  box(line, i) { return this.boxes.get(`${line}\n${this.forms.get(line).parts[i].key}`)?.input; }

  wordsOf(line, key) { return this.boxes.get(`${line}\n${key}`)?.input.value() ?? this.marks[line]?.parts[key]?.words ?? ""; }

  /** What is typed at the parts marked Change or Ask: the words that are in sight. */
  typed(line) {
    const state = this.marks[line], form = this.forms.get(line);
    if (!state) return "";
    const keys = form ? form.parts.filter((p) => ["Change", "Ask"].includes(lib.markOf(state, p))).map((p) => p.key)
      : Object.keys(state.parts).filter((k) => ["Change", "Ask"].includes(state.parts[k].mark));
    return keys.map((k) => this.wordsOf(line, k).trim()).filter(Boolean).join("\n");
  }

  /** `marks` with what is in the boxes now, to be saved. */
  kept() {
    for (const b of this.boxes.values()) {
      const m = this.marks[b.line]?.parts[b.part];
      if (m) m.words = b.input.value();
    }
    return this.marks;
  }

  /** The marks of a line as the other copy left them; none: they are gone. */
  take(line, marks) {
    this.forget(line);
    if (marks) this.marks[line] = JSON.parse(JSON.stringify(marks));
    for (const part of this.forms.get(line)?.parts ?? []) this.makeBox(line, part);
  }

  forget(line) {
    delete this.marks[line];
    for (const [id, b] of this.boxes) if (b.line === line) this.boxes.delete(id);
  }

  /** Marks of a card that is gone go too, unless words were typed there or it is the open one. */
  prune(data) {
    if (!data.cards) return;
    const there = new Set([...(data.cards.items ?? []), ...(data.cards.snoozed ?? [])].map((x) => `c:${x.id}`));
    for (const line of Object.keys(this.marks)) if (!there.has(line) && line !== this.view.pick && !this.typed(line)) this.forget(line);
  }

  state(line) { return (this.marks[line] ??= { parts: {}, picks: {} }); }

  mark(c, part, word, cx) {
    const state = this.state(c.pick), off = lib.markOf(state, part) === word;
    state.parts[part.key] = { mark: off ? undefined : word, sig: part.sig, words: this.wordsOf(c.pick, part.key) };
    this.makeBox(c.pick, part);
    this.view.save();
    cx.notify();
  }

  pickChoice(c, question, option, cx) {
    this.state(c.pick).picks[question] = option;
    this.view.save();
    cx.notify();
  }

  /** `which`: "answer", the bar's own button, or "approve", the one beside it. */
  send(c, cx, which = "answer") {
    if (this.view.inputs.get(c.pick)?.value().trim()) { this.view.notice = lib.SEND_FIRST; return; }
    const form = this.texts.get(c.record)?.form;
    const reply = form ? this.reply(c.pick, form) : { answer: "Approved" };
    if (reply.missing) this.view.notice = reply.missing;
    else if (reply[which]) this.view.press("answer", cx, reply[which]);
  }

  reply(line, form) { return lib.planReply(form, this.marks[line], (i) => this.wordsOf(line, form.parts[i].key)); }

  /** The words and the one button that sends the plan's answer; null until the text is there: no yes to words nobody saw.
   *  `end`: the one inside the card, under the last choice; the other stays at the bottom of the side. */
  bar(c, end = "") {
    const got = c.record && this.texts.get(c.record);
    if (got?.text === undefined) return null;
    const t = theme();
    const r = got.form ? this.reply(c.pick, got.form) : { words: "Read it to the end, then approve", label: "Approve", notes: [] };
    // where it is narrow the words take a line of their own and the buttons go under them
    const bar = h_flex().flex_wrap().gap(8).items_center().w_full().px(12).py(8).border_t(1).border_color(t.border).bg(t.surface);
    const words = v_flex().flex_1().min_w(180);
    if (!end) words.child(div().w_full().min_w(0).truncate().text_size(12).font_semibold().text_color(t.foreground).child(c.title)); // which plan it approves
    words.child(div().w_full().min_w(0).text_size(12).text_color(t.muted).child(r.words));
    for (const note of r.notes) words.child(div().w_full().min_w(0).text_size(11).text_color(t.dim).child(note));
    bar.child(words).child(this.view.button(`plan-send${end}`, r.label, (cx) => this.send(c, cx), !r.lead));
    if (r.approve !== undefined) bar.child(this.view.button(`plan-approve${end}`, r.approveLabel, (cx) => this.send(c, cx, "approve"), !!r.lead));
    return bar;
  }

  text(id, words, find = "") {
    const plan = lib.planText(words), { text } = plan;
    const press = (url, cx) => { const to = lib.openable(url); if (plan.open.has(to)) this.view.mail.openUrl(to, cx); };
    let shown = TextView.markdown(id, text).raw_html(false).on_link_click(press);
    for (const [from, to] of lib.foundRanges(text, find)) shown = shown.highlight_range(from, to, theme().border);
    return div().w_full().min_w(0).text_size(this.view.big(13)).child(shown);
  }

  fold(id, label, key) {
    return div().id(id).text_size(12).text_color(theme().accent).cursor_pointer().child(label)
      .on_click((_e, cx) => { if (!this.folds.delete(key)) this.folds.add(key); cx.notify(); });
  }

  /** The plan itself, between the card's summary and its words box. */
  block(c) {
    const t = theme();
    const say = (x, color = t.dim) => div().w_full().min_w(0).text_size(this.view.big(12)).text_color(color).child(x);
    const head = (x) => div().pt(6).text_size(11.5).font_semibold().text_color(t.dim).child(x);
    const box = v_flex().w_full().min_w(0).gap(6);
    // which plan this is: its key never changes, and names its project
    const at = Date.parse(c.item?.at);
    if (c.key) box.child(div().w_full().min_w(0).text_size(11).text_color(t.dim).child([c.key, at && new Date(at).toLocaleDateString("en-US", { month: "short", day: "numeric" })].filter(Boolean).join(" · ")));
    const got = this.texts.get(c.record);
    if (got?.error) return box.child(say(`Can't read the plan: ${got.error}. You can approve it once it is read.`, t.blocked)).child(h_flex().child(this.view.button("plan-retry", "Try again", (cx) => this.again(c, cx))));
    if (got?.text === undefined) return box.child(say("Loading the plan… The button to approve it comes with it."));
    const form = got.form;
    const send = () => { const bar = this.view.planBar(c, "-end"); if (bar) box.child(bar); return box; };
    if (!form) { box.child(this.text(`text-${c.record}`, got.text)); return send(); }
    const state = this.marks[c.pick];
    box.child(head("What is in it"));
    form.parts.forEach((part, i) => {
      const key = `${c.record}:${i}`, open = this.folds.has(key), mark = lib.markOf(state, part);
      const row = h_flex().id(`part-${i}`).gap(8).items_center().w_full().cursor_pointer()
        .child(div().flex_none().text_size(12).text_color(t.dim).child(String(i + 1)))
        .child(div().flex_1().min_w(0).text_size(this.view.big(13)).font_semibold().child(part.name));
      if (part.asBefore) row.child(div().flex_none().text_size(11.5).text_color(t.dim).child("as before"));
      row.child(div().flex_none().text_size(12).text_color(t.dim).child(open ? "▴" : "▾"))
        .on_click((_e, cx) => { if (!this.folds.delete(key)) this.folds.add(key); cx.notify(); });
      const three = h_flex().gap(6);
      for (const word of ["OK", "Change", "Ask"]) {
        const b = this.view.button(`mark-${i}-${word}`, word, (cx) => this.mark(c, part, word, cx), mark === word, t);
        three.child(mark === word ? b.bg(t.selected) : b);
      }
      const one = v_flex().w_full().min_w(0).gap(4).py(4).border_b(1).border_color(t.border).child(row).child(three);
      const typed = (mark === "Change" || mark === "Ask") && this.boxes.get(`${c.pick}\n${part.key}`);
      if (part.was !== undefined) {
        const old = `${key}:was`;
        one.child(this.fold(`was-${i}`, this.folds.has(old) ? "Hide what it said before ▴" : "Changed. What it said before ▾", old));
        if (this.folds.has(old)) one.child(this.text(`was-${c.record}-${i}`, part.was));
      }
      if (typed) one.child(div().w_full().min_w(0).border(1).border_color(t.accent).rounded(6).px(8).py(2).child(Input.new(typed.input)));
      if (open) one.child(this.text(`text-${c.record}-${i}`, part.body));
      box.child(one);
    });
    // a newer version may have dropped or renamed a part somebody had typed at: those words stay in sight
    const names = new Set(form.parts.map((p) => p.key));
    const lost = Object.keys(state?.parts ?? {}).filter((k) => !names.has(k) && this.wordsOf(c.pick, k).trim());
    for (const k of lost) box.child(say(`You typed at “${k}”, which isn't in this version: ${this.wordsOf(c.pick, k)}`, t.blocked));
    if (form.choices.length) box.child(head("Choices for you"));
    form.choices.forEach((choice, i) => {
      const [question, options] = choice, picked = lib.chosenOf(state, choice);
      const row = h_flex().flex_wrap().gap(6);
      options.forEach((option, j) => {
        const b = this.view.button(`choice-${i}-${j}`, j ? option : `${option} · recommended`, (cx) => this.pickChoice(c, question, option, cx), picked === j, t);
        row.child(picked === j ? b.bg(t.selected) : b);
      });
      box.child(say(question, t.foreground)).child(row);
    });
    send();
    if (form.rest) {
      const key = `${c.record}:rest`;
      box.child(this.fold("plan-rest", this.folds.has(key) ? "Hide the rest of the plan" : "Read the rest of the plan", key));
      if (this.folds.has(key)) box.child(this.text(`text-${c.record}-rest`, form.rest));
    }
    return box.child(say("Or change the plan as a whole:"));
  }
}
