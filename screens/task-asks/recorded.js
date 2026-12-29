// The recorded-question cards (inbox items and `Question:` lines), from the Questions cards.
// Everything goes through `task-session`; this file never talks to a session.
import { div } from "gpui-kit";
import { v_flex, h_flex, InputState, Input } from "gpui-base";
import { exec, home, theme } from "herdr";
import * as lib from "./lib.js";

const UNDO_MS = 5000;

export class Recorded {
  constructor(cx) {
    this.list = null; // null until the first load
    this.error = null;
    this.tried = 0;
    this.pending = new Map(); // key -> { label, timer }: not sent yet, Undo works
    this.busy = new Set();
    this.errors = new Map(); // key -> { msg, args } of an answer that did not save
    this.said = null; // what the last command reported
    this.box = null; // { id, mode: answer | wrong | talk }
    this.laterFor = null;
    this.input = InputState.new({ placeholder: "Type, then Enter" });
    this.input.on("submit", (_e, cx) => this.submit(cx));
    this.load(cx);
  }

  load(cx) {
    this.tried = Date.now();
    cx.spawn(async (cx) => { await this.fetch(); cx.notify(); });
  }

  async fetch() {
    try {
      const r = await exec(`${home()}/.local/bin/task-session`, ["questions"], { timeout: 40000 });
      if (r.code !== 0) throw new Error(r.stderr.trim() || `exit ${r.code}`);
      this.list = JSON.parse(r.stdout);
      this.error = null;
    } catch (e) {
      this.error = String(e.message ?? e).slice(0, 300); // the last list stays up
    }
  }

  queue(id, label, send, cx) {
    this.pending.get(id)?.timer.cancel();
    this.box = null;
    this.laterFor = null;
    this.input.set_value("");
    this.pending.set(id, { label, timer: cx.timer.after(UNDO_MS, (cx) => { this.pending.delete(id); send(cx); cx.notify(); }) });
    cx.notify();
  }

  command(key, args, cx) {
    if (this.busy.has(key)) return;
    this.busy.add(key);
    this.errors.delete(key);
    this.said = null;
    cx.notify();
    cx.spawn(async (cx) => {
      let msg = null;
      try {
        const r = await exec(`${home()}/.local/bin/task-session`, args, { timeout: 240000 });
        if (r.code !== 0) msg = (r.stderr || r.stdout).trim().replace(/^task-session: /, "") || `exit ${r.code}`;
        else this.said = r.stdout.trim() || null;
      } catch (e) {
        msg = String(e.message ?? e);
      }
      if (msg) this.errors.set(key, { msg: msg.slice(0, 300), args });
      await this.fetch();
      this.busy.delete(key);
      cx.notify();
    });
  }

  save(q, label, text, cx) {
    this.queue(q.key, label, (cx) => this.command(q.key, ["answer", q.key, text], cx), cx);
  }

  openBox(id, mode, cx) {
    this.box = this.box?.id === id && this.box.mode === mode ? null : { id, mode };
    this.input.set_value("");
    if (this.box) this.input.focus();
    cx.notify();
  }

  submit(cx) {
    const box = this.box, text = this.input.value().trim();
    const q = (this.list ?? []).find((x) => x.key === box?.id);
    if (!q || (!text && box.mode !== "talk")) return;
    if (box.mode === "talk") {
      this.box = null;
      this.input.set_value("");
      return this.command(q.key, ["talk", q.key, text], cx);
    }
    this.save(q, text, box.mode === "wrong" ? `something is wrong: ${text}` : text, cx);
  }

  button(id, label, onClick, strong) {
    const t = theme();
    return div().id(id).px(9).py(2).rounded(6).border(1).border_color(strong ? t.accent : t.border)
      .text_size(12).text_color(t.foreground).cursor_pointer().hover((s) => s.bg(t.raised)).child(label)
      // a double-click must not answer whatever moves under the pointer
      .on_click((e, cx) => { if (!(e?.click_count > 1)) onClick(cx); });
  }

  row(children) { return h_flex().flex_wrap().gap(6).items_center().children(children.filter(Boolean)); }

  card(q) {
    const t = theme();
    const id = q.key;
    const box = v_flex().id(`card-${id}`).w_full().flex_none().p(12).gap(8).rounded(10).bg(t.surface).border(1).border_color(t.border);
    if (this.pending.has(id)) {
      return box.child(h_flex().gap(8).items_center()
        .child(div().flex_1().min_w(0).text_color(t.muted).child(`Sending: ${lib.oneLine(this.pending.get(id).label)}`))
        .child(this.button(`undo-${id}`, "Undo", (cx) => {
          this.pending.get(id)?.timer.cancel();
          this.pending.delete(id);
          cx.notify();
        }, true)));
    }
    box.child(div().w_full().text_size(13).text_color(t.foreground).child(lib.plain(q.text)));
    for (const m of q.thread) {
      box.child(div().text_size(12).text_color(m.who !== "claude" ? t.muted : t.foreground).child(`${m.who !== "claude" ? "You" : "Claude"}: ${m.text}`));
    }
    if (this.busy.has(id)) return box.child(div().text_size(12).text_color(t.working).child("Saving…"));
    const error = this.errors.get(id);
    if (error) {
      box.child(div().text_size(12).text_color(t.blocked).child(error.msg))
        .child(this.row([this.button(`retry-${id}`, "Retry", (cx) => this.command(id, error.args, cx), true)]));
    }
    const buttons = lib.answers(q);
    if (q.kind === "choose") {
      box.children(buttons.map(([label, text], i) => v_flex().id(`opt-${id}-${i}`).w_full().px(10).py(6).rounded(8).border(1)
        .border_color(q.recommended === i ? t.accent : t.border).bg(t.background).text_size(12.5).cursor_pointer().hover((s) => s.bg(t.hover))
        .on_click((e, cx) => { if (!(e?.click_count > 1)) this.save(q, label, text, cx); })
        .child(div().child(`${i + 1}. ${label}${q.recommended === i ? " · recommended" : ""}`))));
    } else if (buttons.length) {
      box.child(this.row([
        ...buttons.map(([label, text], i) => this.button(`opt-${id}-${i}`, label, (cx) => this.save(q, label, text, cx), true)),
        q.kind === "todo" && this.button(`wrong-${id}`, "Something is wrong", (cx) => this.openBox(id, "wrong", cx)),
      ]));
    }
    if (this.box?.id === id) box.child(div().border(1).border_color(t.accent).rounded(8).px(8).py(2).child(Input.new(this.input)));
    if (this.laterFor === id) {
      const put = (when, label) => this.button(`${when}-${id}`, label, (cx) => this.queue(id, `later (${label.toLowerCase()})`,
        (cx) => this.command(id, ["later", id, when], cx), cx));
      box.child(this.row([put("tomorrow", "Tomorrow"), put("week", "Next week")]));
    }
    return box.child(this.row([
      q.kind !== "todo" && this.button(`other-${id}`, q.kind ? "Other answer" : "Answer", (cx) => this.openBox(id, "answer", cx)),
      this.button(`talk-${id}`, "Discuss", (cx) => this.openBox(id, "talk", cx)),
      this.box?.id === id && this.box.mode === "talk" && this.button(`send-talk-${id}`, "Send", (cx) => this.submit(cx), true),
      q.session && this.button(`go-${id}`, "Open terminal", (cx) => this.command(id, ["continue", q.task], cx)),
      this.button(`later-${id}`, "Later", (cx) => { this.laterFor = this.laterFor === id ? null : id; cx.notify(); }),
    ]));
  }
}
